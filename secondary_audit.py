"""Independent, bounded schedule and result checks. No access denial bypass.
Only exact dated competition/team matches can repair a missing final.
Disagreement and unmatched records remain visible instead of overwriting data.
"""
import datetime as dt
import re
import urllib.request
import urllib.robotparser
from urllib.parse import urlsplit
from collections import defaultdict
import score_merge as merge
import rugby_fallback
from rugby_fallback import Text, UA

FOOTBALL="https://www.skysports.com/football-scores-fixtures/"
NFL="https://www.skysports.com/nfl/fixtures-results"
LEAGUES={
    "Premier League":"soccer-eng.1", "EFL Championship":"soccer-eng.2",
    "Spanish La Liga":"soccer-esp.1", "Italian Serie A":"soccer-ita.1",
    "German Bundesliga":"soccer-ger.1", "French Ligue 1":"soccer-fra.1",
    "Dutch Eredivisie":"soccer-ned.1", "Portuguese Primeira Liga":"soccer-por.1",
    "Belgian Pro League Football":"soccer-bel.1",
    "FA Women's Super League":"soccer-wsl", "Women's Super League":"soccer-wsl",
}
class Visible(Text):
    def handle_starttag(self,tag,attrs):
        super().handle_starttag(tag,attrs)
        if tag in ("h2","h3","h4"):self.parts.append("\n@heading\n")
        if not self.skip:
            label=dict(attrs).get("aria-label","")
            if "Kick-off at" in label or "Full time" in label:self.parts.extend(["\n",label,"\n"])
def download(url):
    host=urlsplit(url)
    robot=urllib.robotparser.RobotFileParser(f"{host.scheme}://{host.netloc}/robots.txt")
    with urllib.request.urlopen(urllib.request.Request(robot.url,headers={"User-Agent":UA}),timeout=10) as r:
        robot.parse(r.read(300000).decode("utf-8").splitlines())
    if not robot.can_fetch(UA,url):raise PermissionError("robots denied source")
    if robot.crawl_delay(UA) or robot.request_rate(UA):raise PermissionError("source requests explicit crawl pacing; not enabled")
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":UA}),timeout=15) as r:
        raw=r.read(3_000_001)
    if len(raw)>3_000_000:raise ValueError("oversized source")
    p=Visible();p.feed(raw.decode("utf-8",errors="replace"));return "".join(p.parts)

def clock(text,day):
    m=re.fullmatch(r"(\d{1,2})(?:[.:](\d{2}))?\s*(am|pm)",text,re.I)
    if not m:return None
    h=int(m[1]);minute=int(m[2] or 0)
    if not 1<=h<=12 or minute>=60:return None
    return dt.datetime.combine(day,dt.time(h%12+(12 if m[3].lower()=="pm" else 0),minute),merge.TZ)
def lines(text):return [" ".join(s.split()) for s in text.splitlines() if s.strip()]
def football(text,day):
    date_pattern=rf"{day.strftime('%A')}\s+0?{day.day}(?:st|nd|rd|th)?\s+{day.strftime('%B')}(?:\s+{day.year})?"
    category=None;active=False;out=[]
    entries=lines(text)
    for i,line in enumerate(entries):
        if re.fullmatch(date_pattern,line,re.I):active=True;category=None;continue
        if not active:continue
        if line=="@heading":category=None;continue
        if line in LEAGUES:category=LEAGUES[line];continue
        if re.match(r"View full .+ table",line,re.I):category=None;continue
        if not category:continue
        fixture=re.match(r"(.+?) vs (.+?) Kick-off at (\d{1,2}(?:[.:]\d{2})?\s*(?:am|pm))\b",line,re.I)
        result=re.match(r"(.+?),\s*(\d{1,2})\.\s*(.+?),\s*(\d{1,2})\.\s*Full time\b",line,re.I)
        if fixture:
            when=clock(fixture[3],day)
            if when:out.append({"category":category,"name":fixture[1]+" vs "+fixture[2],"date":str(day),"start":when.isoformat()})
        elif result and not re.search(r"cancel|postpon|abandon"," ".join(entries[i:i+4]),re.I):
            out.append({"category":category,"name":result[1]+" vs "+result[3],"date":str(day),"result":f"{result[2]} – {result[4]}"})
    return dedup(out)
def dedup(rows):
    return list({(r["category"],r["date"],merge.names(r),r.get("start"),r.get("result")):r for r in rows if merge.names(r)}.values())
def nfl(text,now):
    if not re.search(r"NFL.{0,80}(?:2026|2027)|(?:2026|2027) NFL season",text,re.I):return []
    day=None;out=[]
    for line in lines(text):
        d=re.fullmatch(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(\w+)\s+(\d{1,2})",line,re.I)
        if d:
            try:
                month=dt.datetime.strptime(d[1],"%B").month
                candidates=[dt.date(y,month,int(d[2])) for y in (now.year-1,now.year,now.year+1)]
                day=min(candidates,key=lambda x:abs(x-now.date()))
            except ValueError:day=None
            continue
        if not day or abs((day-now.date()).days)>14:continue
        match=re.fullmatch(r"(.+?)\s+(?:(\d{1,3})\s*[-–]\s*(\d{1,3})|@|vs)\s+(.+?)(\s+\(OT\))?\s+-\s+(\d{1,2}(?:[.:]\d{2})?\s*(?:am|pm))(?:\s+-.*)?",line,re.I)
        if not match:continue
        when=clock(match[6],day)
        if not when:continue
        row={"category":"football-nfl","name":match[1]+" vs "+match[4],"date":str(day),"start":when.isoformat()}
        if match[2] is not None:row.update(result=f"{match[2]} – {match[3]}",overtime=bool(match[5]))
        out.append(row)
    return dedup(out)
def reconcile(events,rows,url,now):
    """Match only unique competition/date/team pairs; never invent a kickoff."""
    index=defaultdict(list)
    for e in events:
        t=merge.kickoff(e);names=merge.names(e)
        if t and names:index[(e.get("category"),str(t.astimezone(merge.TZ).date()),frozenset(names))].append(e)
    source_index=defaultdict(list)
    for r in rows:source_index[(r["category"],r["date"],frozenset(merge.names(r)))].append(r)
    result={"matched":0,"missing_from_sheet":[],"unmatched_sheet":0,"conflicts":[],"recovered_finals":0,"categories":{}}
    covered={(r["category"],r["date"]) for r in rows}
    for key,rs in source_index.items():
        targets=index.get(key,[])
        if len(targets)!=1 or len(rs)!=1:
            if not targets:result["missing_from_sheet"].append({"category":key[0],"date":key[1],"name":rs[0]["name"]})
            else:result["conflicts"].append({"name":rs[0]["name"],"reason":"ambiguous duplicate"})
            continue
        e=targets[0];r=rs[0];result["matched"]+=1
        counts=result["categories"].setdefault(key[0],{"matched":0,"finals_verified":0});counts["matched"]+=1
        if r.get("start") and abs(merge.kickoff(e)-merge.timestamp(r["start"]))>dt.timedelta(minutes=1):
            result["conflicts"].append({"name":e["name"],"reason":"kickoff disagreement","sheet":merge.kickoff(e).isoformat(),"source":r["start"]});continue
        if r.get("result") and not merge.STOP.search(str(e.get("match_status",""))):
            values=merge.scores(r["result"])
            if not values:continue
            if merge.names(r)!=merge.names(e):values=values[::-1]
            score=" – ".join(map(str,values))
            if e.get("completed") and e.get("result"):
                if merge.scores(e["result"])!=values:result["conflicts"].append({"name":e["name"],"reason":"final score disagreement","sheet":e["result"],"source":score})
                else:
                    counts["finals_verified"]+=1
                    if r.get("overtime") and not e.get("overtime"):
                        e["overtime"]=True;result["recovered_finals"]+=1
            elif merge.kickoff(e)<=now and merge.attach_score(e,{**e,"completed":True,"result":score,"match_status":"STATUS_FINAL","overtime":r.get("overtime",False),"result_source":url,"result_verification":"independent-provider-final","result_sources":[{"provider":"sky-independent","url":url,"field":"final_score"}]},now):
                result["recovered_finals"]+=1
    result["unmatched_sheet"]=sum(len(v) for key,v in index.items() if key[:2] in covered and key not in source_index)
    return result

def run(events,now,fetcher=download):
    report={};changed=0
    day=now.astimezone(merge.TZ).date()
    # Four short dated pages, one league-independent NFL page, one rugby page.
    for offset in (-1,0,1,2):
        date=day+dt.timedelta(days=offset);url=FOOTBALL+str(date)
        try:
            rows=football(fetcher(url),date)
            record=reconcile(events,rows,url,now);changed+=record["recovered_finals"]
            record.update(status="partial" if record["conflicts"] or record["missing_from_sheet"] or record["unmatched_sheet"] else "ok" if rows else "empty-or-unparsed",source=url,source_rows=len(rows))
        except Exception as exc:record={"status":"error","source":url,"message":str(exc)[:180]}
        report["football/"+str(date)]=record
    try:
        rows=nfl(fetcher(NFL),now);record=reconcile(events,rows,NFL,now);changed+=record["recovered_finals"]
        record.update(status="partial" if record["conflicts"] or record["missing_from_sheet"] or record["unmatched_sheet"] else "ok" if rows else "empty-or-unparsed",source=NFL,source_rows=len(rows))
    except Exception as exc:record={"status":"error","source":NFL,"message":str(exc)[:180]}
    report["nfl"]=record
    try:
        targets=[e for e in events if e.get("category","").startswith("rugby") and merge.kickoff(e) and now-dt.timedelta(days=3)<=merge.kickoff(e)<=now-dt.timedelta(hours=2)]
        rows=rugby_fallback.parse(fetcher(rugby_fallback.URL),targets,now)
        record={"status":"ok" if rows and len(rows)==len(targets) else "partial" if rows else "empty-or-unparsed","source":rugby_fallback.URL,"matched":len(rows),"targets":len(targets),"conflicts":[]}
        for row in rows:
            matches=[e for e in targets if merge.same_match(e,row)]
            if len(matches)!=1:continue
            e=matches[0]
            if e.get("completed") and merge.scores(e.get("result"))!=merge.scores(row["result"]):record["conflicts"].append({"name":e["name"],"reason":"final score disagreement"})
            elif merge.attach_score(e,row,now):changed+=1
    except Exception as exc:record={"status":"error","source":rugby_fallback.URL,"message":str(exc)[:180]}
    report["rugby"]=record
    return changed,{"checked_at":now.isoformat(),"checks":report}
