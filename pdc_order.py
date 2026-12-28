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
    day=None;session=None;groups={};expected={}
    for line in (" ".join(l.split()) for l in text.splitlines() if l.strip()):
        date=re.fullmatch(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) (December|January) (\d{1,2})",line,re.I)
        if date:
            month=MONTH[date[1].title()];day=dt.date(2026 if month==12 else 2027,month,int(date[2]));session=None;continue
        if not day:continue
        session_match=re.fullmatch(r"(Afternoon|Evening) Session(?:\s*\((\d{4})\s*GMT\))?",line,re.I)
        if session_match:
            if not session_match[2]:session=None;continue
            h=session_match[2];session=f"{day}T{h[:2]}:{h[2:]}:00+00:00";groups.setdefault(session,[]);continue
        if not session:continue
        count=re.fullmatch(r"(?:Round (?:Three|Four)|Quarter-Finals|Semi-Finals|Final)\s*x(\d)",line,re.I)
        if count:expected[session]=expected.get(session,0)+int(count[1]);continue
        pair=re.fullmatch(r"(.+?)\s+v(?:s\.?)?\s+(.+)",line,re.I)
        if pair:
            key=competitions.pair_key(pair.groups())
            if key in names and key not in [r[0] for r in groups[session]]:groups[session].append((key,names[key]))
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
    if last and now-last<dt.timedelta(minutes=15 if force else 60):return state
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
        if not rows:raise ValueError("No complete named sessions parsed; retain verified order")
        existing={competitions.pair_key(r["players"]):r for r in state.get("rows",[])}
        existing.update({competitions.pair_key(r["players"]):r for r in rows})
        state.update(rows=list(existing.values()),status="ok",last_success=now.isoformat())
    except Exception as exc:state.update(status="degraded",message=str(exc)[:180])
    state["last_attempt"]=now.isoformat();STATE.write_text(json.dumps(state,indent=2)+"\n")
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
