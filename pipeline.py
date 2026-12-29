"""Single scheduled collection owner. No self-dispatch chains or competing writers."""
import argparse
import datetime as dt
import json
from pathlib import Path
import fetch, fetch_competitions, score_results, darts_results, fixture_reconcile, secondary_audit, f1_results
import score_merge as merge
import gaa_schedule
import snooker_schedule
ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"
STATE=ROOT/"sources/pipeline-state.json"
def read(path,default=None):
    try:return json.loads(path.read_text())
    except (OSError,ValueError):return default if default is not None else {}
def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n")
def due(value,now,minutes):
    t=merge.timestamp(value);return not t or now-t>=dt.timedelta(minutes=minutes)
def final_ids(events):
    return {e["id"]:e["category"] for e in events if e.get("completed") and e.get("result")}
def health(feed,state,now):
    report=read(DATA/"source-health.json");scores=read(ROOT/"sources/score-refresh-state.json")
    order=read(ROOT/"sources/pdc-order-state.json")
    draw=read(ROOT/"sources/darts-refresh-state.json")
    sports={}
    expected=read(DATA/"expected-fixtures.json").get("groups",[])
    checked={g["category"] for g in expected if g["window_start"]<=str(now.astimezone(fetch.TZ).date())<=g["window_end"]}
    labels=("Football","NFL","Rugby","Darts","GAA","Golf","Formula 1","Snooker")
    for label in labels:
        rows=[e for e in feed["events"] if e.get("sport")==label]
        categories=sorted({e["category"] for e in rows})
        overdue=[e["name"] for e in rows if score_results.pending(e,now) and
                 now-merge.kickoff(e)>=dt.timedelta(hours=6)]
        overdue.extend(e["name"] for e in rows if e.get("bracket_generated") and not e.get("completed") and e.get("time_tbc") and merge.timestamp(e.get("earliest_session_start")) and now-merge.timestamp(e["earliest_session_start"])>=dt.timedelta(hours=6))
        groups=[v for k,v in scores.get("groups",{}).items() if k.split("/")[0] in categories]
        failures=[k for k in categories if report.get("failed_sources",{}).get(k)]
        checked_count=len(set(categories)&checked)
        sports[label]={"fixtures":len(rows),"finals":sum(bool(e.get("completed") and e.get("result")) for e in rows),
           "unresolved":overdue,"tv_unconfirmed":sum(not e.get("channel") for e in rows),
           "categories":categories,"independently_checked_categories":checked_count,
           "last_score_check":max((g.get("last_success") or "" for g in groups),default="") or (draw.get("last_success") if label=="Darts" else None),
           "failed_sources":failures,"status":"degraded" if overdue or failures else
               "coverage-unverified" if not categories or checked_count<len(categories) or label in ("GAA","Golf","Formula 1","Snooker") else "checked-window",
           "result_collection":"official public fallback; coverage unverified" if label=="GAA" else "automatic classification source; race-window coverage unverified" if label=="Formula 1" else "manual/verified only" if label in ("Golf","Snooker") else "automatic primary; coverage varies"}
    return {"independent_audit":read(DATA/"independent-audit.json"),"updated":now.isoformat(),"fixture_snapshot":feed.get("updated"),"last_full_check":state.get("full"),"last_full_attempt":state.get("full_attempt"),
       "last_incremental_check":state.get("incremental"),"sports":sports,"pdc_order_status":order.get("status","not checked"),
       "darts_result_status":draw.get("status","not checked"),"rugby_fallback":scores.get("rugby_fallback",{}),
       "fixture_requests_failed":report.get("failed_requests"),"fixture_validation":report.get("inventory",{}).get("validation_status","unknown"),
       "incremental_issues":state.get("incremental_issues",[]),"full_error":state.get("full_error")}
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--full",action="store_true");args=parser.parse_args()
    now=dt.datetime.now(dt.timezone.utc);state=read(STATE);before=read(DATA/"events.json",{"events":[]})
    # Scores first so knockout advancement is not delayed behind 500+ requests.
    score_results.refresh();darts_results.refresh_current_results()
    feed=read(DATA/"events.json");new=final_ids(feed["events"]);old=final_ids(before["events"])
    cats={cat for ident,cat in new.items() if ident not in old}
    if due(state.get("incremental"),now,60):cats.update(fetch.LEAGUES);state["incremental"]=now.isoformat()
    knockout_changed=gaa_schedule.reconcile(feed["events"],now,fetch.collection_days(now.astimezone(fetch.TZ).date()))
    knockout_changed+=snooker_schedule.reconcile(feed["events"],now,fetch.collection_days(now.astimezone(fetch.TZ).date()))
    if knockout_changed:
        fetch.attach_gaa_crests(feed["events"])
        fetch.validate_output(feed["events"])
        feed["events"].sort(key=lambda e:e.get("start_time") or e.get("coverage_time") or e["start"])
        feed["dataRevision"]=now.isoformat();write(DATA/"events.json",feed)
    if cats:
        changed,checks=fixture_reconcile.check(feed["events"],now,cats)
        state["incremental_issues"]=[h for h in checks if h.get("status")!="ok" or h.get("ambiguous")]
        if changed:
            fetch.validate_output(feed["events"]);feed["events"].sort(key=lambda e:e.get("start_time") or e.get("coverage_time") or e["start"])
            feed["dataRevision"]=now.isoformat();write(DATA/"events.json",feed)
    if args.full or (due(state.get("full"),now,240) and due(state.get("full_attempt"),now,15)) or (state.get("full_error") and due(state.get("full_attempt"),now,15)):
        state["full_attempt"]=now.isoformat()
        try:
            fetch_competitions.main([]);fetch.main()
            # Reapply cached order and date-only bracket fixtures after rebuild.
            darts_results.refresh_current_results()
            state["full"]=now.isoformat();state.pop("full_error",None)
        except (Exception,SystemExit) as exc:
            state["full_error"]=str(exc)[:500]
            print("::warning::Full fixture refresh degraded:",str(exc)[:500])
    if args.full or due(state.get("secondary"),now,60):
        current=read(DATA/"events.json")
        old_finals=final_ids(current["events"])
        previous=read(DATA/"independent-audit.json")
        changed,audit=secondary_audit.run(current["events"],now,previous=previous)
        # No repeated off-season API polling; race-week result recovery can
        # run hourly. Retain the last source report for mobile settings.
        f1_active=any(e.get("category")=="racing-f1" and not e.get("completed") and merge.kickoff(e) and now-dt.timedelta(days=14)<=merge.kickoff(e)<=now for e in current["events"])
        if due(state.get("f1"),now,60 if f1_active else 1440):
            n,record=f1_results.run(current["events"],now);changed+=n
            state["f1"]=now.isoformat()
            audit["checks"]["f1"]=record
        elif "f1" in previous.get("checks",{}):
            audit["checks"]["f1"]=previous["checks"]["f1"]
        write(DATA/"independent-audit.json",audit)
        state["secondary"]=now.isoformat()
        changed+=gaa_schedule.reconcile(current["events"],now,fetch.collection_days(now.astimezone(fetch.TZ).date()))
        changed+=snooker_schedule.reconcile(current["events"],now,fetch.collection_days(now.astimezone(fetch.TZ).date()))
        if changed:
            fetch.attach_gaa_crests(current["events"])
            cats={cat for ident,cat in final_ids(current["events"]).items() if ident not in old_finals}
            if cats:fixture_reconcile.check(current["events"],now,cats)
            fetch.validate_output(current["events"])
            current["events"].sort(key=lambda e:e.get("start_time") or e.get("coverage_time") or e["start"])
            current["dataRevision"]=now.isoformat();write(DATA/"events.json",current)
    write(STATE,state)
    current=read(DATA/"events.json")
    version="|".join(str(current.get(key) or "") for key in ("updated","dartsResultsUpdated","dataRevision"))
    write(DATA/"score-version.json",{"version":version})
    prior_health=read(DATA/"data-health.json")
    if args.full or state.get("secondary")==now.isoformat() or current.get("updated")!=before.get("updated") or due(prior_health.get("updated"),now,15) or final_ids(current["events"])!=final_ids(before["events"]) or current.get("dataRevision")!=before.get("dataRevision"):
        write(DATA/"data-health.json",health(current,state,now))
if __name__=="__main__":main()
