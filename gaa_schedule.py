"""Advance the confirmed GAA club football finals only from sourced final scores."""
import datetime as dt
import json
import re
from pathlib import Path
import score_merge as merge
ROOT=Path(__file__).resolve().parent

def winner(event,competition,now):
    if (event.get("category")!="gaa" or event.get("competition")!=competition or event.get("completed") is not True
        or merge.STOP.search(str(event.get("match_status",""))) or not merge.kickoff(event)
        or merge.kickoff(event)>now or not str(event.get("result_source","")).startswith("https://")
        or not any(str(s.get("url","")).startswith("https://") for s in event.get("result_sources",[]))):
        return None
    parts=re.split(r"\s+vs\s+",event["name"],flags=re.I)
    values=merge.scores(event.get("result"),"gaa")
    if len(parts)!=2 or not values or not all(isinstance(v,str) for v in values):return None
    a,b=(sum(int(n)*m for n,m in zip(v.split("-"),(3,1))) for v in values)
    if a==b:return None
    return parts[0 if a>b else 1]

def reconcile(events,now,days,previous=(),slots=None):
    if slots is None:
        path=ROOT/"data"/"gaa-final-slots.json"
        slots=json.loads(path.read_text()) if path.exists() else []
    by_id={e["id"]:e for e in previous if e.get("id")}
    by_id.update({e["id"]:e for e in events if e.get("id")})
    current={e["id"]:e for e in events if e.get("id")}
    changed=0
    for slot in slots:
        when=merge.timestamp(slot["start"])
        if not when or when.astimezone(merge.TZ).date() not in days:continue
        ident=slot["id"];semis=slot["semifinal_ids"]
        predecessors=[by_id.get(s,{}) for s in semis]
        names=[winner(e,slot["competition"],now) for e in predecessors]
        # Never invent a team from one completed semi-final or a drawn score.
        if not all(names) or len(set(names))!=2:
            # When the semi-finals have rolled off, retain an already derived
            # published final with the exact commissioned slot and predecessor IDs.
            prior=by_id.get(ident,{})
            if (ident not in current and not any(predecessors) and prior.get("gaa_predecessors")==semis
                and prior.get("start")==slot["start"] and prior.get("competition")==slot["competition"]
                and prior.get("category")=="gaa" and prior.get("winner_evidence")):
                events.append(dict(prior));changed+=1
            continue
        name=" vs ".join(names)
        if ident in current:continue
        prior=by_id.get(ident,{})
        if prior.get("completed") and prior.get("name")!=name:continue
        evidence=[{"fixture_id":e["id"],"result":e["result"],"url":e["result_source"]} for e in predecessors]
        row={"id":ident,"category":"gaa","sport":"GAA","competition":slot["competition"],"name":name,
             "start":slot["start"],"start_time":slot["start"],"start_source":slot["sources"][0]["url"],
             "channel":slot["channel"],"tv_source":slot["sources"][0]["url"],"tv_verification":"dated-irish-listing",
             "verification":"cross-referenced","detail":"Final · Croke Park","sources":slot["sources"],
             "gaa_predecessors":semis,"winner_evidence":evidence}
        if prior.get("completed") and prior.get("name")==name:merge.attach_score(row,prior,now)
        events.append(row);changed+=1
    return changed
