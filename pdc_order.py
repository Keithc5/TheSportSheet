"""Read the PDC's official session order conservatively, with cached last-good data.
The official page may be client-rendered; an unsuccessful parse is not an empty schedule.
"""
import datetime as dt
import json
import re
import urllib.request
import urllib.robotparser
from pathlib import Path
import fetch_competitions as competitions
import knockout_fixtures as knockout
from rugby_fallback import Text, UA
from score_merge import timestamp
ROOT=Path(__file__).resolve().parent
STATE=ROOT/"sources/pdc-order-state.json"
MONTH={"December":12,"January":1}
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
    if state.get("parser_version")==2 and last and now-last<dt.timedelta(minutes=15 if force else 60):return state
    try:
        robot=urllib.robotparser.RobotFileParser("https://www.pdc.tv/robots.txt")
        with urllib.request.urlopen(urllib.request.Request(robot.url,headers={"User-Agent":UA}),timeout=10) as r:
            robot.parse(r.read(300000).decode("utf-8").splitlines())
        if not robot.can_fetch(UA,knockout.PDC):raise PermissionError("PDC robots disallow")
        if robot.crawl_delay(UA) and robot.crawl_delay(UA)>60:raise PermissionError("PDC crawl delay")
        with urllib.request.urlopen(urllib.request.Request(knockout.PDC,headers={"User-Agent":UA}),timeout=12) as r:
            raw=r.read(3_000_001)
        if len(raw)>3_000_000:raise ValueError("PDC response oversized")
        parser=Text();parser.feed(raw.decode("utf-8",errors="replace"))
        rows=parse("".join(parser.parts),draw)
        if not rows:
            flat=" ".join("".join(parser.parts).split())
            raise ValueError(f"No complete named sessions parsed (date headings: {len(re.findall(r'(?:December|January) [0-9]{1,2}',flat,re.I))}, session headings: {len(re.findall(r'(?:Afternoon|Evening) Session',flat,re.I))}); retain verified order")
        existing={competitions.pair_key(r["players"]):r for r in state.get("rows",[])}
        existing.update({competitions.pair_key(r["players"]):r for r in rows})
        state.update(rows=list(existing.values()),status="ok",last_success=now.isoformat());state.pop("message",None)
    except Exception as exc:state.update(status="degraded",message=str(exc)[:180])
    state["parser_version"]=2;state["last_attempt"]=now.isoformat();STATE.write_text(json.dumps(state,indent=2)+"\n")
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
                      start_source=knockout.PDC)
        if any(e.get(k)!=v for k,v in fields.items()):
            e.update(fields);e.pop("data_warning",None);changed+=1
    return changed
