"""Read the PDC's official session order conservatively, with cached last-good data.
The official page may be client-rendered; an unsuccessful parse is not an empty schedule.
"""
import datetime as dt
import json
import re
import urllib.request
import urllib.robotparser
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit
import fetch_competitions as competitions
import knockout_fixtures as knockout
from rugby_fallback import Text, UA
from score_merge import timestamp
ROOT=Path(__file__).resolve().parent
STATE=ROOT/"sources/pdc-order-state.json"
MONTH={"December":12,"January":1}
VENUE="https://www.alexandrapalace.com/blog/all-you-need-to-know-world-darts-championship/"
class VenueTable(HTMLParser):
    """Only dated table rows; no guesses from prose or a draw listing."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=="tr":self.row=[];self.cell=None
        elif tag in ("td","th") and self.row is not None:self.cell=[]
        elif tag=="br" and self.cell is not None:self.cell.append(" ")
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ("td","th") and self.cell is not None and self.row is not None:
            self.row.append(" ".join(" ".join(self.cell).split()));self.cell=None
        elif tag=="tr" and self.row is not None:
            self.rows.append(self.row);self.row=None;self.cell=None
def parse_venue(html,draw):
    if draw.get("season")!="2026/27":return []
    names={}
    for rnd,matches in enumerate(competitions.advance(draw,draw["results"])):
        for slot,(players,winner) in enumerate(matches,1):
            if all(players):names[competitions.pair_key(players)]=(rnd+1,slot,players)
    parser=VenueTable();parser.feed(html);sessions={}
    for cells in parser.rows:
        if len(cells)!=3:continue
        date=re.fullmatch(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) (\d{1,2}) (December|January) (2026|2027)",cells[0],re.I)
        clock=re.fullmatch(r"(\d{1,2})(?:[.:](\d{2}))?\s*(am|pm)",cells[1],re.I)
        if not date or not clock:continue
        try:
            day=dt.date(int(date[3]),MONTH[date[2].title()],int(date[1]))
            if not dt.date(2026,12,27)<=day<=dt.date(2027,1,2):continue
            hour=int(clock[1]);minute=int(clock[2] or 0)
            if not 1<=hour<=12 or minute>=60:continue
            when=dt.datetime.combine(day,dt.time(hour%12+(12 if clock[3].lower()=="pm" else 0),minute),dt.timezone.utc)
        except ValueError:continue
        expected=3 if day.month==12 else 2
        pairs=cells[2].split("/")
        if len(pairs)!=expected:continue
        matches=[]
        for pair in pairs:
            pair=re.sub(r"\(\d{1,2}\)\s*","",pair).strip()
            parts=re.split(r"\s+v(?:s\.?)?\s+",pair,flags=re.I)
            key=competitions.pair_key(parts) if len(parts)==2 else None
            if key is None or key not in names:break
            rnd,slot,players=names[key]
            allowed=(3,4) if day==dt.date(2026,12,29) else (3,) if day.month==12 and day.day<29 else (4,) if day.month==12 else (5,) if day.day==1 else (6,)
            if rnd not in allowed:break
            matches.append((key,rnd,slot,players))
        if len(matches)!=expected or len({m[0] for m in matches})!=expected:continue
        # A conflicting duplicate row is not a verified session.
        sessions.setdefault(when,[]).append(matches)
    out=[]
    for when,variants in sessions.items():
        if len(variants)!=1:continue
        rows=variants[0]
        for n,(_,rnd,slot,players) in enumerate(rows,1):
            start=when+dt.timedelta(minutes=15+90*(n-1))
            out.append({"players":players,"round":rnd,"slot":slot,"session_start":when.isoformat(),
                        "match_order":n,"session_match_count":len(rows),"start":start.isoformat(),"source":VENUE})
    # Reject duplicate pairings across sessions, not just within a row.
    keys=[competitions.pair_key(r["players"]) for r in out]
    return [r for r in out if keys.count(competitions.pair_key(r["players"]))==1]
def download(url):
    host=urlsplit(url)
    robot=urllib.robotparser.RobotFileParser(f"{host.scheme}://{host.netloc}/robots.txt")
    with urllib.request.urlopen(urllib.request.Request(robot.url,headers={"User-Agent":UA}),timeout=10) as r:
        robot.parse(r.read(300000).decode("utf-8").splitlines())
    if not robot.can_fetch(UA,url):raise PermissionError("robots denied schedule")
    if robot.crawl_delay(UA) or robot.request_rate(UA):raise PermissionError("source requires explicit crawl pacing; not enabled")
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":UA}),timeout=12) as r:
        raw=r.read(3_000_001)
    if len(raw)>3_000_000:raise ValueError("schedule response oversized")
    return raw.decode("utf-8",errors="replace")
def parse(text,draw):
    if draw.get("season")!="2026/27":return []
    names={}
    for rnd,matches in enumerate(competitions.advance(draw,draw["results"])):
        for slot,(players,winner) in enumerate(matches,1):
            if all(players):names[competitions.pair_key(players)]=(rnd+1,slot,players)
    # Flatten visible DOM whitespace: the PDC may split a date, session,
    # round label and even the separator between names across elements.
    flat=" ".join(text.split())
    date_pattern=r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(December|January)\s+(\d{1,2})\b"
    session_pattern=r"\b(Afternoon|Evening)\s+Session\s*\(\s*(\d{1,2}):?(\d{2})\s*GMT\s*\)"
    count_pattern=r"\b(?:Round\s+(?:Three|Four)|Quarter[- ]Finals|Semi[- ]Finals|Final)\s*[x×]\s*(\d)\b"
    groups={};expected={}
    dates=list(re.finditer(date_pattern,flat,re.I))
    for k,date in enumerate(dates):
        month=MONTH[date[1].title()]
        try:day=dt.date(2026 if month==12 else 2027,month,int(date[2]))
        except ValueError:continue
        if not dt.date(2026,12,27)<=day<=dt.date(2027,1,3):continue
        section=flat[date.end():dates[k+1].start() if k+1<len(dates) else len(flat)]
        sessions=list(re.finditer(session_pattern,section,re.I))
        for n,sm in enumerate(sessions):
            h,m=int(sm[2]),int(sm[3])
            if not (0<=h<24 and 0<=m<60):continue
            session=f"{day}T{h:02}:{m:02}:00+00:00"
            body=section[sm.end():sessions[n+1].start() if n+1<len(sessions) else len(section)]
            body=re.split(r"\b(?:Draw Bracket|Prize Money|Ticket Information|Tournament Format)\b",body,maxsplit=1,flags=re.I)[0]
            total=sum(int(c) for c in re.findall(count_pattern,body,re.I))
            if not 1<=total<=4:continue
            matches=[]
            for key,info in names.items():
                rnd,slot,players=info
                a,b=(re.escape(player) for player in players)
                sep=r"\s+(?:v(?:s\.?)?|\d{1,2}\s*[-–]\s*\d{1,2})\s+"
                hits=list(re.finditer(rf"(?<!\w)(?:{a}{sep}{b}|{b}{sep}{a})(?!\w)",body,re.I))
                if len(hits)==1:matches.append((hits[0].start(),key,info))
            if len(matches)==total:
                groups[session]=[(key,info) for _,key,info in sorted(matches)]
                expected[session]=total
    out=[]
    for session,rows in groups.items():
        total=expected.get(session)
        if not total or len(rows)!=total or total>4:continue
        for n,(_, (rnd,slot,players)) in enumerate(rows,1):
            start=dt.datetime.fromisoformat(session)+dt.timedelta(minutes=15+90*(n-1))
            out.append({"players":players,"round":rnd,"slot":slot,"session_start":session,"match_order":n,
                        "session_match_count":total,"start":start.isoformat()})
    return out
def fetch_order(draw,now,force=False):
    state=json.loads(STATE.read_text()) if STATE.exists() else {}
    last=timestamp(state.get("last_attempt"))
    if state.get("parser_version")==3 and last and now-last<dt.timedelta(minutes=15 if force else 60):return state
    attempts={};official=[];venue=[]
    try:
        parser=Text();parser.feed(download(knockout.PDC))
        official=parse("".join(parser.parts),draw)
        attempts["pdc"]={"status":"ok" if official else "empty-or-unparsed","rows":len(official),"source":knockout.PDC}
    except Exception as exc:attempts["pdc"]={"status":"error","message":str(exc)[:180],"source":knockout.PDC}
    # Independent venue is a public, factual schedule; it may still be
    # incomplete. Fetch only once per hour even when post-result forced.
    venue_last=timestamp(state.get("venue_last_attempt"))
    if not venue_last or now-venue_last>=dt.timedelta(hours=1):
        try:
            venue=parse_venue(download(VENUE),draw)
            attempts["venue"]={"status":"ok" if venue else "empty-or-unparsed","rows":len(venue),"source":VENUE}
        except Exception as exc:attempts["venue"]={"status":"error","message":str(exc)[:180],"source":VENUE}
        state["venue_last_attempt"]=now.isoformat()
    else:attempts["venue"]=state.get("attempts",{}).get("venue",{"status":"not due"})
    # Official complete sessions take precedence over a stale venue listing.
    # Do not combine parts of two incomplete sessions.
    official_sessions={r["session_start"] for r in official}
    official_pairs={competitions.pair_key(r["players"]) for r in official}
    blocked_venue_sessions={r["session_start"] for r in venue if r["session_start"] in official_sessions or competitions.pair_key(r["players"]) in official_pairs}
    venue=[r for r in venue if r["session_start"] not in blocked_venue_sessions]
    rows=[{**r,"source":knockout.PDC} for r in official]+venue
    if rows:
        existing={competitions.pair_key(r["players"]):r for r in state.get("rows",[])}
        # Do not replace a prior complete PDC session with venue data.
        for r in rows:
            key=competitions.pair_key(r["players"])
            old=existing.get(key,{})
            if r.get("source")==VENUE and old and old.get("source",knockout.PDC)==knockout.PDC:continue
            existing[key]=r
        state.update(rows=list(existing.values()),status="ok" if official else "partial-venue",last_success=now.isoformat());state.pop("message",None)
        state["last_successful_sources"]=[name for name,rows_ in (("pdc",official),("venue",venue)) if rows_]
    else:state.update(status="degraded",message="Neither page returned a newly verified complete named session; retaining last-known order")
    state["attempts"]=attempts;state["parser_version"]=3;state["last_attempt"]=now.isoformat();STATE.write_text(json.dumps(state,indent=2)+"\n")
    return state

def apply(events,draw,state,now):
    if draw.get("season")!="2026/27":return 0
    by_pair={}
    for e in events:
        if e.get("category")=="darts" and not e.get("session"):
            p=re.split(r"\s+(?:vs\.?|v\.?|versus)\s+",e["name"],flags=re.I)
            if len(p)==2:by_pair[competitions.pair_key(p)]=e
    changed=0
    for row in state.get("rows",[]):
        e=by_pair.get(competitions.pair_key(row["players"]))
        if not e or e.get("completed") or not e.get("bracket_generated"):continue
        fields={k:row[k] for k in ("start","session_start","match_order","session_match_count")}
        fields.update(start_time=row["start"],time_tbc=False,estimated_start=True,verification="estimated",
                      detail=f'{e["detail"].split(" · ")[0]} · Match {row["match_order"]} of {row["session_match_count"]} · Estimated start',
                      start_source=row.get("source",knockout.PDC))
        if any(e.get(k)!=v for k,v in fields.items()):
            e.update(fields);e.pop("data_warning",None)
            evidence={"provider":"pdc-official" if row.get("source",knockout.PDC)==knockout.PDC else "alexandra-palace-venue","url":fields["start_source"],"field":"session_order"}
            if evidence not in e.setdefault("sources",[]):e["sources"].append(evidence)
            changed+=1
    return changed
