"""Named Masters quarter-finals from two dated draws and confirmed frame results."""
import json
import re
from pathlib import Path
import score_merge as merge
ROOT=Path(__file__).resolve().parent
CATEGORY="snooker-masters"
RIGHTS="https://www.wst.tv/news/2026/july/20/WST-Extends-Partnership-With-TNT-Sports-Until-2031/"
def winner(event,now,best_of=11):
    if (event.get("category")!=CATEGORY or event.get("completed") is not True
        or merge.STOP.search(str(event.get("match_status",""))) or not merge.kickoff(event)
        or merge.kickoff(event)>now or not str(event.get("result_source","")).startswith("https://")
        or not any(str(s.get("url","")).startswith("https://") for s in event.get("result_sources",[]))):
        return None
    participants=re.split(r"\s+vs\s+",event["name"],flags=re.I)
    values=merge.scores(event.get("result"))
    target=best_of//2+1
    if len(participants)!=2 or not values or max(values)!=target or min(values)>=target:return None
    return participants[0 if values[0]>values[1] else 1]
def reconcile(events,now,days,previous=(),slots=None):
    if slots is None:
        p=ROOT/"data/snooker-quarterfinal-slots.json"
        slots=json.loads(p.read_text()) if p.exists() else []
    by_id={e["id"]:e for e in previous if e.get("id")}
    by_id.update({e["id"]:e for e in events if e.get("id")})
    current={e["id"]:e for e in events if e.get("id")}
    changed=0
    for slot in slots:
        ident=slot["id"];when=merge.timestamp(slot["start"]);ids=slot["predecessors"]
        if not when or when.astimezone(merge.TZ).date() not in days or ident in current:continue
        parents=[by_id.get(i,{}) for i in ids];names=[winner(e,now) for e in parents]
        previous_final=by_id.get(ident,{})
        if not all(names) or len(set(names))!=2:
            if (not any(parents) and previous_final.get("snooker_predecessors")==ids
              and previous_final.get("start")==slot["start"] and previous_final.get("category")==CATEGORY
              and previous_final.get("winner_evidence")):
                events.append(dict(previous_final));changed+=1
            continue
        name=" vs ".join(names)
        if previous_final.get("completed") and previous_final.get("name")!=name:continue
        row=dict(id=ident,category=CATEGORY,sport="Snooker",competition="The Masters",name=name,
                 start=slot["start"],start_time=slot["start"],start_source=slot["sources"][0]["url"],
                 detail="Quarter-final · Best of 11 frames",best_of=slot["best_of"],
                 verification="cross-referenced",channel="TNT Sports (channel TBC)",tv_source=RIGHTS,tv_verification="competition-rights-confirmed-channel-pending",
                 sources=slot["sources"]+[dict(provider="world-snooker-tour-rights",url=RIGHTS,field="channel")],
                 snooker_predecessors=ids,winner_evidence=[dict(fixture_id=e["id"],result=e["result"],url=e["result_source"]) for e in parents])
        if previous_final.get("completed") and previous_final.get("name")==name:merge.attach_score(row,previous_final,now)
        events.append(row);changed+=1
    return changed
