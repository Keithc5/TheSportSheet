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
import fetch
import rugby_fallback
import snooker_results
from rugby_fallback import Text, UA

FOOTBALL="https://www.skysports.com/football-scores-fixtures/"
NFL="https://www.skysports.com/nfl/fixtures-results"
IRISH_TV="https://footballontv.com/competitions?competition=Premier+League&country=IE&sport=football"
SKY_TV="https://www.skysports.com/watch/football-on-sky/competitions/premier-league"
# Explicit aliases observed in the first actual dual-source audit. No fuzzy matching.
ALIASES={"sint truidense vv":"sint truidense","genk":"racing genk","lommel":"lommel sk",
 "aa gent":"kaa gent","mechelen":"kv mechelen","nacional":"c d nacional",
 "casa pia ac":"casa pia","sporting lisbon":"sporting cp"}
BELGIAN_ALIASES={"royal charleroi sc":"charleroi","oh leuven":"oud heverlee leuven",
                 "kvc westerlo":"westerlo","raal la louvi re":"la louviere",
                 "raal la louviere":"la louviere","union st gilloise":"union saint gilloise"}
# Exact aliases from the expanded Jan 2–4 live comparison, scoped to the league.
LEAGUE_ALIASES={
    "soccer-bel.1":BELGIAN_ALIASES,
    "soccer-esp.1":{"atl tico madrid":"atletico madrid","m laga":"malaga",
                    "deportivo":"deportivo la coruna","alav s":"alaves"},
    "soccer-ita.1":{"as roma":"roma","internazionale":"inter milan"},
    "soccer-fra.1":{"aj auxerre":"auxerre","as monaco":"monaco","stade rennais":"rennes",
                    "le havre ac":"le havre","rc lens":"lens"},
    "soccer-por.1":{"vit ria de guimaraes":"vitoria de guimaraes"},
    "soccer-ger.1":{"fc cologne":"cologne","schalke 04":"schalke",
                    "vfb stuttgart":"stuttgart","sv 07 elversberg":"sv elversberg",
                    "borussia m nchengladbach":"m nchengladbach","hamburg sv":"hamburg"},
}
FOOTBALL_PARSER_VERSION=4
def pair(row):
    if row.get("category","").startswith("soccer-"):
        parts=tuple(ALIASES.get(n,n) for n in fetch._fixture_parts(row))
        # The women’s league has its own category; only there is the provider suffix redundant.
        if row["category"]=="soccer-wsl":
            parts=tuple(fetch._club_key(n.removesuffix(" women")) for n in parts)
        aliases=LEAGUE_ALIASES.get(row["category"],{})
        return tuple(aliases.get(n,n) for n in parts)
    return merge.names(row)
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
        if tag=="h5":self.parts.append("\n@subheading\n")
        if not self.skip:
            label=dict(attrs).get("aria-label","")
            if "Kick-off at" in label or "Full time" in label:self.parts.extend(["\n",label,"\n"])
def robots_lines(raw):
    # Legacy robots files sometimes have non-UTF-8 comments. Keep ASCII rules
    # intact; fail closed if an undecodable byte occurs in an actual directive.
    decoded=raw.decode("utf-8-sig",errors="replace")
    rules=[line.split("#",1)[0] for line in decoded.splitlines()]
    if any("\ufffd" in rule for rule in rules):raise PermissionError("robots contains undecodable directive")
    return rules

def download(url):
    host=urlsplit(url)
    robot=urllib.robotparser.RobotFileParser(f"{host.scheme}://{host.netloc}/robots.txt")
    with urllib.request.urlopen(urllib.request.Request(robot.url,headers={"User-Agent":UA}),timeout=10) as r:
        robot.parse(robots_lines(r.read(300000)))
    if not robot.can_fetch(UA,url):raise PermissionError("robots denied source")
    if robot.crawl_delay(UA) or robot.request_rate(UA):raise PermissionError("source requests explicit crawl pacing; not enabled")
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":UA}),timeout=15) as r:
        raw=r.read(3_000_001)
        encoding=getattr(r.headers,"get_content_charset",lambda:None)() or "utf-8"
    if len(raw)>3_000_000:raise ValueError("oversized source")
    p=snooker_results.Table() if url==snooker_results.URL else Visible()
    p.feed(raw.decode(encoding,errors="replace"));return "".join(p.parts)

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
    return list({(r["category"],r["date"],pair(r),r.get("start"),r.get("result")):r for r in rows if pair(r)}.values())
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
def reconcile(events,rows,url,now,requested_dates=(),requested_categories=None):
    """Match only unique competition/date/team pairs; never invent a kickoff."""
    index=defaultdict(list)
    for e in events:
        t=merge.kickoff(e);names=pair(e)
        if t and names:index[(e.get("category"),str(t.astimezone(merge.TZ).date()),frozenset(names))].append(e)
    source_index=defaultdict(list)
    for r in rows:source_index[(r["category"],r["date"],frozenset(pair(r)))].append(r)
    result={"matched":0,"missing_from_sheet":[],"unmatched_sheet":0,"conflicts":[],"recovered_finals":0,"categories":{},"official_schedule_disagreements":[]}
    covered={(r["category"],r["date"]) for r in rows}
    for key,rs in source_index.items():
        targets=index.get(key,[])
        if len(targets)!=1 or len(rs)!=1:
            if not targets:
                nearby=[e for k,es in index.items() if k[0]==key[0] and k[2]==key[2] and abs((dt.date.fromisoformat(k[1])-dt.date.fromisoformat(key[1])).days)<=1 for e in es]
                if len(nearby)==1:
                    disagreement={"name":rs[0]["name"],"reason":"date disagreement; possible reschedule","sheet":nearby[0]["start"],"source":rs[0].get("start") or key[1]}
                    official=key[0]=="football-nfl" and not rs[0].get("result") and any(
                        x.get("provider")=="independent-inventory-nfl17-finalized" and x.get("url")=="https://www.nfl.com/news/week-17-schedule-change" and x.get("field")=="start_time" for x in nearby[0].get("sources",[]))
                    if official:
                        disagreement["reason"]="Dated league schedule confirmed; secondary guide differs"
                        result["official_schedule_disagreements"].append(disagreement)
                    else:result["conflicts"].append(disagreement)
                else:result["missing_from_sheet"].append({"category":key[0],"date":key[1],"name":rs[0]["name"]})
            else:result["conflicts"].append({"name":rs[0]["name"],"reason":"ambiguous duplicate"})
            continue
        e=targets[0];r=rs[0];result["matched"]+=1
        counts=result["categories"].setdefault(key[0],{"matched":0,"finals_verified":0});counts["matched"]+=1
        if r.get("start") and abs(merge.kickoff(e)-merge.timestamp(r["start"]))>dt.timedelta(minutes=1):
            result["conflicts"].append({"name":e["name"],"reason":"kickoff disagreement","sheet":merge.kickoff(e).isoformat(),"source":r["start"]});continue
        if r.get("result") and not merge.STOP.search(str(e.get("match_status",""))):
            values=merge.scores(r["result"])
            if not values:continue
            if pair(r)!=pair(e):values=values[::-1]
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
    # Compute denominator by competition/date. An absent category in a parsed
    # page is unobserved, not a zero-event confirmation.
    scoped_categories=set(LEAGUES.values() if requested_categories is None else requested_categories)
    scopes=covered|{key[:2] for key in index if key[0] in scoped_categories and key[1] in requested_dates}
    coverage=[]
    for category,date in sorted(scopes):
        a={k:v for k,v in source_index.items() if k[:2]==(category,date)}
        b={k:v for k,v in index.items() if k[:2]==(category,date)}
        common=[k for k in a.keys()&b.keys() if len(a[k])==len(b[k])==1]
        timed=[k for k in common if a[k][0].get("start")]
        exact=sum(abs(merge.kickoff(b[k][0])-merge.timestamp(a[k][0]["start"]))<=dt.timedelta(minutes=1) for k in timed)
        finals=[k for k in common if a[k][0].get("result")]
        verified=0
        for k in finals:
            row,event=a[k][0],b[k][0]
            values=merge.scores(row["result"])
            if values and pair(row)!=pair(event):values=values[::-1]
            if values and event.get("completed") and merge.scores(event.get("result"))==values:verified+=1
        coverage.append({"category":category,"date":date,"source_rows":sum(map(len,a.values())),
                         "sheet_rows":sum(map(len,b.values())),"matched_unique":len(common),
                         "source_pairs":len(a),"source_timed":sum(bool(r.get("start")) for rs in a.values() for r in rs),"matched_timed":len(timed),"exact_start_times":exact,
                         "source_finals":sum(bool(r.get("result")) for rs in a.values() for r in rs),"source_finals_matched":len(finals),"finals_verified":verified,
                         "recall_pct":round(100*len(common)/len(a),1) if a else None,
                         "status":"unobserved-source" if not a else "checked-window" if len(common)==len(a)==len(b) and all(len(v)==1 for v in b.values()) and exact==len(timed) and verified==len(finals) else "partial"})
    result["coverage"]=coverage
    return result

GAA="https://www.gaa.ie/fixtures-results"
GAA_INDEX="https://www.gaa.ie/fixtures-results/index"
GAA_CLUB_ALIASES={"Uibh Laoire":("Iveleary",),"Tooreen":("Tuairín",)}
def gaa_audit(events,text,now,source=GAA):
    # The official month selector may be client-rendered. A blank/partial
    # page is not evidence that fixtures do not exist.
    targets=[e for e in events if e.get("category")=="gaa" and merge.kickoff(e) and now-dt.timedelta(days=14)<=merge.kickoff(e)<=now+dt.timedelta(days=8)]
    flat=" ".join(text.split())
    pattern=r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\b"
    headings=list(re.finditer(pattern,flat,re.I));sections=defaultdict(list)
    for i,m in enumerate(headings):
        try:
            month=dt.datetime.strptime(m[2],"%B").month
            date=min([dt.date(y,month,int(m[1])) for y in (now.year-1,now.year,now.year+1)],key=lambda x:abs(x-now.date()))
        except ValueError:continue
        sections[date].append(flat[m.end():headings[i+1].start() if i+1<len(headings) else len(flat)])
    matched=0;changed=0;conflicts=[]
    for e in targets:
        start=merge.kickoff(e).astimezone(merge.TZ);sections_today=sections[start.date()]
        names=re.split(r"\s+vs\s+",e["name"],flags=re.I)
        comp=e.get("competition","").lower()
        level=next((x for x in ("senior","intermediate","junior") if x in comp),None)
        sport=next((x for x in ("football","hurling") if x in comp),None)
        if len(names)!=2 or not level or not sport:continue
        # Require the matching competition before both teams. Limit the
        # venue/referee text between the final scores and away team.
        values=set()
        for section in sections_today:
            for c in re.split(r"(?=AIB GAA (?:Football|Hurling) All-Ireland)",section,flags=re.I):
                if not re.match(rf"AIB GAA {sport} All-Ireland {level} Club Championship",c,re.I):continue
                def club_pattern(name):
                    return "(?:"+"|".join(re.escape(n) for n in (name,*GAA_CLUB_ALIASES.get(name,())))+")"
                a,b=map(club_pattern,names)
                for home,away,reverse in ((a,b,False),(b,a,True)):
                    expression=rf"(?<!\w){home}\s+(?:Semi[- ]?Final|Quarter[- ]?Final|Final|Round\s+\d+)\s+(\d{{1,2}}-\d{{1,2}})\s+(\d{{1,2}}-\d{{1,2}})\s+Venue:\s+[^@]{{1,180}}?\s+{away}(?!\w)"
                    for r in re.finditer(expression,c,re.I):
                        if merge.STOP.search(r[0]):continue
                        values.add(r.groups()[::-1] if reverse else r.groups())
        if start+dt.timedelta(hours=2)>now:continue
        if len(values)>1:
            conflicts.append({"name":e["name"],"reason":"ambiguous official score rows"});continue
        if len(values)!=1:continue
        if values=={("0-0","0-0")}:continue
        score=" – ".join(values.pop());matched+=1
        if e.get("completed") and e.get("result") and e["result"]!=score:
            conflicts.append({"name":e["name"],"reason":"official GAA score disagreement","sheet":e["result"],"source":score})
        elif merge.attach_score(e,{**e,"completed":True,"result":score,"match_status":"STATUS_FINAL","result_source":source,"result_verification":"official-gaa-final","result_sources":[{"provider":"gaa-official","url":source,"field":"final_score"}]},now):changed+=1
    return changed,{"status":"partial" if conflicts or matched else "empty-or-unparsed" if targets else "no-current-targets","source":source,"matched":matched,"targets":len(targets),"date_sections":len(headings),"conflicts":conflicts}

def irish_tv(text,now):
    if "Ireland TV guide" not in text:return []
    entries=lines(text);date=None;out=[];current=None;time=None
    for line in entries:
        d=re.fullmatch(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s*(\d{1,2})\s+(\w+)",line,re.I)
        if d:
            if current:out.append(current);current=None
            try:
                month=dt.datetime.strptime(d[2],"%B").month
                date=min([dt.date(y,month,int(d[1])) for y in (now.year-1,now.year,now.year+1)],key=lambda x:abs(x-now.date()))
            except ValueError:date=None
            time=None;continue
        if not date:continue
        if re.fullmatch(r"\d{2}:\d{2}",line):
            if current:out.append(current);current=None
            time=line;continue
        if time and re.fullmatch(r".+?\s+v(?:s\.?)?\s+.+",line,re.I):
            if current:out.append(current)
            current={"category":"soccer-eng.1","name":line,"date":str(date),"time":time,"channels":[]}
            time=None;continue
        if current:
            found=re.findall(r"Sky Sports(?:\+ Plus|\+| Main Event Ultra HD| Main Event| Premier League| Football| Cricket| Golf| Tennis| Mix)",line,re.I)
            for name in found:
                name=name.replace("Sky Sports+ Plus","Sky Sports+")
                if name not in current["channels"]:current["channels"].append(name)
    if current:out.append(current)
    return [r for r in out if r["channels"]]

FOTMOB_IE="https://www.fotmob.com/en-GB/tv-guide/ie"
# Keep numbered linear Sky Sports+ distinct from the app-only stream.
def channel_set(value):
    return {re.sub(r"\s+"," ",part.strip()).casefold() for part in (value or "").split("/") if part.strip()}

def fotmob_today(text,now):
    flat=" ".join(text.split())
    today=now.astimezone(merge.TZ).date()
    if "Football TV Schedules in Ireland" not in flat:return []
    label=today.strftime("%A, %B ")+str(today.day)+", "+str(today.year)
    header=re.search(r"There (?:are|is) \d+ football match(?:es)? on TV in Ireland on "+re.escape(label)+r":",flat,re.I)
    if not header:return []
    body=flat[header.end():].split("Leagues on TV this week",1)[0].split("Available channels",1)[0]
    allowed={c.casefold():c for c in ("Sky Sports Main Event","Sky Sports Premier League","Sky Sports Football","Sky Sports Cricket","Sky Sports Golf","Sky Sports Tennis","Sky Sports Mix","Sky Sports Action","Sky Sports+ HD","Sky Sports+ app")}
    allowed.update({"sky sports+ hd":"Sky Sports+","sky sports+ app":"Sky Sports+ (stream)"})
    rows=[]
    for m in re.finditer(r"(?:^|(?<=\.))\s*([^.!?]{1,100}?)\s+vs\s+([^.!?]{1,100}?)\s+will be shown live on\s+(.+?),\s+with kick-off at\s+(\d{2}:\d{2})\s*\.",body,re.I):
        channels=list(dict.fromkeys(allowed[c.strip().casefold()] for c in m[3].split(",") if c.strip().casefold() in allowed))
        if not channels:continue
        rows.append(dict(name=m[1].strip()+" vs "+m[2].strip(),time=m[4],date=str(today),channels=channels))
    return list({(r["name"],r["date"],r["time"],tuple(sorted(r["channels"]))):r for r in rows}.values())

def regional_tv_audit(events,text,now):
    """Regional evidence audit only. Do not copy UK or unclear listings into the Irish sheet."""
    rows=fotmob_today(text,now)
    matched=0;confirmed=0;conflicts=[];unmatched=[];extra=[];verified=[]
    for row in rows:
        if sum((r["name"].casefold(),r["date"],r["time"])==(row["name"].casefold(),row["date"],row["time"]) for r in rows)!=1:
            conflicts.append(dict(name=row["name"],reason="ambiguous Irish channel listings"));continue
        possible=[]
        for e in events:
            when=merge.kickoff(e)
            if not when or when<=now or e.get("sport")!="Football":continue
            local=when.astimezone(merge.TZ)
            if (str(local.date()),local.strftime("%H:%M"))!=(row["date"],row["time"]):continue
            category=e.get("category")
            # Full fixture identity/time must be unique across enabled competition rows.
            if pair({**row,"category":category})==pair(e):possible.append(e)
        if len(possible)!=1:
            unmatched.append(dict(name=row["name"],reason="unmatched or ambiguous Irish listing"));continue
        e=possible[0];matched+=1
        existing=channel_set(e.get("channel"));regional=channel_set(" / ".join(row["channels"]))
        if existing and existing<=regional:
            confirmed+=1
            verified.append(dict(name=e["name"],category=e["category"],date=row["date"],time=row["time"],channels=e["channel"]))
        elif existing:
            conflicts.append(dict(name=e["name"],category=e["category"],confirmed=e["channel"],candidate=" / ".join(row["channels"]),reason="Irish guide does not corroborate all displayed channels"))
        if regional-existing:
            extra.append(dict(name=e["name"],category=e["category"],channels=[c for c in row["channels"] if c.casefold() not in existing]))
    return dict(status="empty-or-unparsed" if not rows else "partial" if conflicts or unmatched or extra else "ok",
                source=FOTMOB_IE,source_rows=len(rows),matched=matched,confirmed_existing=confirmed,verified=verified,
                conflicts=conflicts,unmatched=unmatched,additional_unconfirmed=extra,updated_channels=0)


def categorise_regional_disagreements(primary,regional):
    """Preserve disagreement evidence; a corroborated Irish listing is not a missing channel."""
    verified={(r["name"],r["category"],r["date"],r["time"]):channel_set(r["channels"])
              for r in regional.get("verified",[])}
    still=[];confirmed=[]
    for c in primary.get("conflicts",[]):
        key=tuple(c.get(k) for k in ("name","category","date","time"))
        if c.get("confirmed") and verified.get(key)==channel_set(c["confirmed"]):
            confirmed.append({**c,"regional_source":regional["source"],"resolution":"Displayed Irish channels independently corroborated; other channel assignments unconfirmed"})
        else:still.append(c)
    primary["conflicts"]=still
    primary["regional_confirmed_disagreements"]=confirmed
    # Preserve partial status while listing territory ambiguities or incomplete windows.
    return primary

def tv_audit(events,now,fetcher):
    irish=irish_tv(fetcher(IRISH_TV),now)
    sky=fetch._sky_guide_entries(fetcher(SKY_TV),today=now.astimezone(merge.TZ).date())
    changed=0;matched=0;conflicts=[]
    for e in events:
        if e.get("category")!="soccer-eng.1" or not merge.kickoff(e) or merge.kickoff(e)<now:continue
        start=merge.kickoff(e).astimezone(merge.TZ);day=str(start.date());clock=start.strftime("%H:%M")
        matches=[r for r in irish if r["date"]==day and r["time"]==clock and pair(r)==pair(e)]
        official=[r for r in sky if r["date"]==day and r["time"]==clock and r["teams"]==list(pair(e))]
        if len(matches)!=1 or len(official)!=1:continue
        match=matches[0];broad=official[0];common=[c for c in broad["channels"] if c in match["channels"]]
        if not common:
            conflicts.append({"name":e["name"],"reason":"Irish and broadcaster channel disagreement","irish":match["channels"],"broadcaster":broad["channels"]});continue
        matched+=1
        # The Irish source corroborates streaming; require the primary listed channel from both.
        if "Sky Sports+" in match["channels"] and "Sky Sports+" not in common:common.append("Sky Sports+ (stream)")
        channel=" / ".join(common)
        if channel_set(e.get("channel"))==channel_set(channel):continue
        if e.get("tv_verification")=="cross-checked-dated-irish-listing":
            conflicts.append({"name":e["name"],"category":e["category"],"date":day,"time":clock,"reason":"Dated cross-checked Irish listing retained; recurring guide disagrees","confirmed":e.get("channel"),"candidate":channel})
            continue
        e.update(channel=channel,tv_source=IRISH_TV,tv_verification="cross-checked-irish-broadcaster")
        for provider,url in (("irish-guide",IRISH_TV),("sky-broadcaster",SKY_TV)):
            evidence={"provider":provider,"url":url,"field":"channel"}
            if evidence not in e.setdefault("sources",[]):e["sources"].append(evidence)
        changed+=1
    return changed,{"status":"partial" if conflicts else "ok" if matched else "empty-or-unparsed","source":IRISH_TV,"secondary_source":SKY_TV,"matched":matched,"updated_channels":changed,"conflicts":conflicts,"irish_rows":len(irish),"broadcaster_rows":len(sky)}


RUGBY_FIXTURES="https://www.skysports.com/rugby-union/fixtures"
RUGBY_CHAMPIONS_FIXTURES="https://www.skysports.com/rugby-union/competitions/investec-champions-cup/fixtures"
RUGBY_FIXTURE_LEAGUES={
    "Gallagher Prem":"rugby-premiership",
    "United Rugby Championship":"rugby-urc",
    "Top 14":"rugby-top14",
    "Investec Champions Cup":"rugby-champions",
}
def rugby_fixtures(text,now,category_hint=None):
    """Parse independently listed future matches only, never 0-0 as a final."""
    month_pat=r"January|February|March|April|May|June|July|August|September|October|November|December"
    day=None;year=None;category=None;rows=[]
    # The league-specific page has no repeated competition headings. Require its title.
    if category_hint=="rugby-champions" and "Investec Champions Cup" not in text:return []
    today=now.astimezone(merge.TZ).date()
    horizon=set(fetch.collection_days(today))
    entries=lines(text)
    for i,line in enumerate(entries):
        if line in ("@heading","@subheading"):
            category=None;continue
        month=re.fullmatch(rf"({month_pat})\s+(20\d\d)",line,re.I)
        if month:
            year=int(month[2]);day=None;category=None;continue
        d=re.fullmatch(rf"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(\d{{1,2}})(?:st|nd|rd|th)?\s+({month_pat})(?:\s+(20\d\d))?",line,re.I)
        if d:
            category=category_hint
            try:day=dt.date(int(d[3] or year),dt.datetime.strptime(d[2],"%B").month,int(d[1]))
            except (TypeError,ValueError):day=None
            continue
        if line in RUGBY_FIXTURE_LEAGUES:
            category=RUGBY_FIXTURE_LEAGUES[line]
            if category_hint and category!=category_hint:category=None
            continue
        if line in ("Rugby Champ","Allianz Premier 15s","European Rugby Challenge Cup","Six Nations","Women's Six Nations","International Match","Women's Internationals","Premiership Rugby Cup","The Rugby Championship","Rugby World Cup","Women's World Cup","Currie Cup","Bunnings NPC","Super Rugby","British and Irish Lions"):
            category=None;continue
        if not category or not day or day<today or day not in horizon:continue
        fixture=re.fullmatch(r"(.+?)\s+0\s+0\s+(\d{2}:\d{2})\s+(.+)",line)
        if not fixture and i+1<len(entries) and re.fullmatch(r"[^\d@]+(?:\s+\d+)?",line) and re.match(r"^0(?:\s|$)",entries[i+1]):
            # Nested score cells can split the five visible fields across lines.
            for size in range(2,6):
                block=entries[i:i+size]
                if len(block)!=size or any(x.startswith("@") for x in block):break
                fixture=re.fullmatch(r"(.+?)\s+0\s+0\s+(\d{2}:\d{2})\s+(.+)"," ".join(block))
                if fixture:break
        if not fixture:continue
        a,clock_text,b=fixture.groups()
        if any(not re.search(r"[A-Za-z]",team) or "@" in team or merge.STOP.search(team) or re.search(r"\bFT\b|\bTBC\b|\bTBD\b|to be decided",team,re.I) for team in (a,b)):continue
        try:when=dt.datetime.combine(day,dt.time.fromisoformat(clock_text),merge.TZ)
        except ValueError:continue
        if when<=now:continue
        rows.append({"category":category,"name":a+" vs "+b,"date":str(day),"start":when.isoformat()})
    return dedup(rows)

def rugby_fixture_audit(events,text,now,source=RUGBY_FIXTURES,category_hint=None):
    rows=rugby_fixtures(text,now,category_hint)
    categories={category_hint} if category_hint else set(RUGBY_FIXTURE_LEAGUES.values())
    dates=sorted({r["date"] for r in rows})
    future=[e for e in events if e.get("category") in categories
            and merge.kickoff(e) and merge.kickoff(e)>now and not e.get("completed")
            and not merge.STOP.search(str(e.get("match_status","")))]
    report=reconcile(future,rows,source,now,requested_dates=dates,
                     requested_categories=categories)
    report.update(source=source,source_rows=len(rows),observed_dates=dates,
                  status="empty-or-unparsed" if not rows else "partial" if report["conflicts"] or report["missing_from_sheet"] or report["unmatched_sheet"] or any(g["status"]!="checked-window" for g in report["coverage"]) else "ok")
    return report


GOLF_TV="https://www.skysports.com/watch/golf-on-sky"
def golf_tv_audit(events,text,now):
    """Check only named TGL programmes against previously verified live coverage."""
    day=None;name=None;rows=[]
    today=now.astimezone(merge.TZ).date()
    horizon=set(fetch.collection_days(today))
    for line in lines(text):
        heading=re.fullmatch(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)(?:\s+(20\d\d))?",line,re.I)
        if heading:
            name=None
            try:
                month=dt.datetime.strptime(heading[2],"%B").month
                day=dt.date(int(heading[3]),month,int(heading[1])) if heading[3] else min([dt.date(y,month,int(heading[1])) for y in (today.year-1,today.year,today.year+1)],key=lambda d:abs(d-today))
            except ValueError:day=None
            continue
        if line.startswith("@"):name=None;continue
        if not day or day not in horizon:continue
        if not name:
            match=re.fullmatch(r"TGL:\s*(.+?)\s+v(?:s\.?)?\s+([^(),]+)",line,re.I)
            if match:name=match[1]+" vs "+match[2]
            continue
        # A channel must be on the immediately following listing line, not
        # borrowed from a neighbouring programme. Coverage isn't a tee time.
        listing=re.search(r"(?:^|,\s*)Sky Sports Golf\s*\((\d{2}:\d{2})\)\s*$",line,re.I)
        if listing and not re.search(r"replay|highlights|repeat",line,re.I):
            try:when=dt.datetime.combine(day,dt.time.fromisoformat(listing[1]),merge.TZ)
            except ValueError:name=None;continue
            if when>now:rows.append(dict(category="golf-tgl",name=name,date=str(day),start=when.isoformat(),channel="Sky Sports Golf"))
        name=None
    rows=dedup(rows)
    targets=[e for e in events if e.get("category")=="golf-tgl" and merge.kickoff(e) and merge.kickoff(e)>now]
    report=reconcile(targets,rows,GOLF_TV,now)
    # A new broadcast slot, e.g. a delayed replay, cannot be published without
    # separately confirmed event time. The audit never creates a fixture.
    report["unverified_listings"]=report.pop("missing_from_sheet")
    report.update(source=GOLF_TV,source_rows=len(rows),status="empty-or-unparsed" if not rows else "partial" if report["conflicts"] or report["unverified_listings"] or report["unmatched_sheet"] else "ok")
    return report

def rugby_audit(events,text,now):
    """Report *unique* comparisons, not parsed rows that can match duplicates."""
    targets=[e for e in events if e.get("category","").startswith("rugby") and merge.kickoff(e)
             and now-dt.timedelta(days=3)<=merge.kickoff(e)<=now-dt.timedelta(hours=2)]
    rows=rugby_fallback.parse(text,targets,now)
    record={"source":rugby_fallback.URL,"matched":0,"targets":len(targets),"conflicts":[],
            "unmatched":[],"categories":{}}
    changed=0
    for target in targets:
        counts=record["categories"].setdefault(target["category"],{"targets":0,"matched":0,"finals_verified":0})
        counts["targets"]+=1
        candidates=[r for r in rows if merge.same_match(target,r)]
        other_targets=[t for t in targets if merge.same_match(target,t)]
        if len(other_targets)!=1 or len(candidates)>1:
            record["conflicts"].append({"name":target["name"],"reason":"ambiguous duplicate fixture","start":target["start"]})
            continue
        if not candidates:
            record["unmatched"].append({"name":target["name"],"category":target["category"],"start":target["start"]})
            continue
        row=candidates[0];record["matched"]+=1;counts["matched"]+=1
        if target.get("completed"):
            if merge.scores(target.get("result"))!=merge.scores(row["result"]):
                record["conflicts"].append({"name":target["name"],"reason":"final score disagreement","sheet":target.get("result"),"source":row["result"]})
            else:counts["finals_verified"]+=1
        elif merge.attach_score(target,row,now):
            changed+=1;counts["finals_verified"]+=1
    record["status"]=("no-current-targets" if not targets else "partial" if record["conflicts"] or (record["matched"] and record["unmatched"])
                      else "ok" if record["matched"]==len(targets) else "empty-or-unparsed")
    return changed,record

def football_audit_dates(events,now,previous):
    day=now.astimezone(merge.TZ).date()
    window=fetch.collection_days(day)
    base=[day+dt.timedelta(days=offset) for offset in (-1,0,1,2)]
    candidates=[d for d in window if d not in base]
    old=previous.get("checks",{})
    active={merge.kickoff(e).astimezone(merge.TZ).date() for e in events
            if e.get("category") in LEAGUES.values() and merge.kickoff(e)}
    # Two rotating slots prioritise fixture days and never-checked/oldest dates.
    # No repeated retry storm on an empty page or failed request.
    def key(d):
        record=old.get("football/"+str(d),{})
        checked=merge.timestamp(record.get("checked_at") or previous.get("checked_at")) if record else None
        retry_after_fix=record.get("status")=="partial" and record.get("parser_version",1)<FOOTBALL_PARSER_VERSION
        return (not retry_after_fix,checked or dt.datetime.min.replace(tzinfo=dt.timezone.utc),d not in active,abs((d-day).days),d)
    # At most one extra date after a parser correction: promptly revalidate
    # up to three previously partial windows without growing normal polling.
    stale_partial=sum(not key(d)[0] for d in candidates)
    return base+sorted(candidates,key=key)[:3 if stale_partial>=3 else 2]

def run(events,now,fetcher=download,previous=None):
    report={};changed=0
    day=now.astimezone(merge.TZ).date()
    previous=previous or {}
    dates=football_audit_dates(events,now,previous)
    window={str(d) for d in fetch.collection_days(day)}
    for key,record in previous.get("checks",{}).items():
        if key.startswith("football/") and key.split("/",1)[1] in window:
            report[key]={**record,"checked_at":record.get("checked_at") or previous.get("checked_at"),"retained":True}
    # Four urgent dated pages plus two rotating checks (three only after a parser correction).
    for date in dates:
        url=FOOTBALL+str(date)
        try:
            rows=football(fetcher(url),date)
            record=reconcile(events,rows,url,now,requested_dates=[str(date)]);changed+=record["recovered_finals"]
            record.update(status="partial" if rows and (record["conflicts"] or record["missing_from_sheet"] or record["unmatched_sheet"] or any(g["status"]!="checked-window" for g in record["coverage"])) else "ok" if rows else "empty-or-unparsed",source=url,source_rows=len(rows))
        except Exception as exc:record={"status":"error","source":url,"message":str(exc)[:180]}
        record.update(checked_at=now.isoformat(),retained=False,parser_version=FOOTBALL_PARSER_VERSION)
        report["football/"+str(date)]=record
    try:
        rows=nfl(fetcher(NFL),now);record=reconcile(events,rows,NFL,now);changed+=record["recovered_finals"]
        record.update(status="partial" if record["conflicts"] or record["missing_from_sheet"] or record["unmatched_sheet"] else "ok" if rows else "empty-or-unparsed",source=NFL,source_rows=len(rows))
    except Exception as exc:record={"status":"error","source":NFL,"message":str(exc)[:180]}
    report["nfl"]=record
    try:
        n,record=rugby_audit(events,fetcher(rugby_fallback.URL),now);changed+=n
    except Exception as exc:record={"status":"error","source":rugby_fallback.URL,"message":str(exc)[:180]}
    report["rugby"]=record
    try:record=rugby_fixture_audit(events,fetcher(RUGBY_FIXTURES),now)
    except Exception as exc:record={"status":"error","source":RUGBY_FIXTURES,"message":str(exc)[:180]}
    report["rugby_fixtures"]=record
    # The aggregate source exposes only the next few fixture dates. A separate
    # competition page covers the next Champions Cup rounds within our window.
    if any(e.get("category")=="rugby-champions" and merge.kickoff(e) and merge.kickoff(e)>now for e in events):
        try:record=rugby_fixture_audit(events,fetcher(RUGBY_CHAMPIONS_FIXTURES),now,source=RUGBY_CHAMPIONS_FIXTURES,category_hint="rugby-champions")
        except Exception as exc:record={"status":"error","source":RUGBY_CHAMPIONS_FIXTURES,"message":str(exc)[:180]}
        report["rugby_champions_fixtures"]=record
    try:
        n,record=tv_audit(events,now,fetcher);changed+=n
    except Exception as exc:record={"status":"error","source":IRISH_TV,"message":str(exc)[:180]}
    report["irish_tv"]=record
    try:report["irish_tv_regional"]=regional_tv_audit(events,fetcher(FOTMOB_IE),now)
    except Exception as exc:report["irish_tv_regional"]={"status":"error","source":FOTMOB_IE,"message":str(exc)[:180]}
    categorise_regional_disagreements(report["irish_tv"],report["irish_tv_regional"])
    try:
        n,record=gaa_audit(events,fetcher(GAA),now);changed+=n
        # The public index is independently discoverable; do not retry an access denial.
        past_targets=any(e.get("category")=="gaa" and not e.get("completed") and merge.kickoff(e) and now-dt.timedelta(days=14)<=merge.kickoff(e)<=now-dt.timedelta(hours=2) for e in events)
        if record["status"]=="empty-or-unparsed" and past_targets:
            n,fallback=gaa_audit(events,fetcher(GAA_INDEX),now,source=GAA_INDEX);changed+=n
            fallback["primary_source"]=GAA;fallback["primary_status"]=record["status"];record=fallback
    except Exception as exc:record={"status":"error","source":GAA,"message":str(exc)[:180]}
    report["gaa"]=record
    if any(e.get("category")=="golf-tgl" and merge.kickoff(e) and merge.kickoff(e)>now for e in events):
        try:report["golf_tgl_tv"]=golf_tv_audit(events,fetcher(GOLF_TV),now)
        except Exception as exc:report["golf_tgl_tv"]={"status":"error","source":GOLF_TV,"message":str(exc)[:180]}
    if any(e.get("category")=="snooker-masters" for e in events):
        prior=previous.get("checks",{}).get("snooker_masters",{})
        if prior.get("status")=="blocked" or (prior.get("status")=="error" and "robots" in prior.get("message","").casefold()):
            record={**prior,"status":"blocked","source":snooker_results.URL,"access_recheck_required":True,"retained":True}
        else:
            try:n,record=snooker_results.audit(events,fetcher(snooker_results.URL),now);changed+=n
            except PermissionError as exc:record={"status":"blocked","source":snooker_results.URL,"message":str(exc)[:180],"access_recheck_required":True}
            except Exception as exc:record={"status":"error","source":snooker_results.URL,"message":str(exc)[:180]}
        report["snooker_masters"]=record
    for key,record in report.items():
        if not key.startswith("football/") and not record.get("retained"):record.update(checked_at=now.isoformat(),retained=False)
    return changed,{"checked_at":now.isoformat(),"checks":report,"football_window":{"dates":sorted(window),"fresh_checks":[str(d) for d in dates],"previously_checked_dates":sorted(k.split("/",1)[1] for k,v in report.items() if k.startswith("football/") and v.get("retained"))}}
