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
def fixture_evidence(rows,categories,report,audit,now):
    """Report observed evidence, never present the existence of a reference as a passed check."""
    categories=set(categories)
    groups=[g for g in report.get("inventory",{}).get("independent_expected_groups",[])
            if g.get("category") in categories and g.get("expected",0)>0]
    def group_pass(g):
        return (g.get("expected")==g.get("matched") and
                g.get("expected")==g.get("exact_start_times",0)+g.get("matched_estimated_slots",0)
                and not (g.get("missing") or g.get("time_mismatches") or g.get("ambiguous")))
    # Full inventory reports are dated comparisons, not live coverage for all dates.
    passed=[g for g in groups if group_pass(g)]
    active={(e["category"],str(merge.kickoff(e).astimezone(fetch.TZ).date())) for e in rows
            if merge.kickoff(e) and not e.get("time_tbc")}
    live={}
    for record in audit.get("checks",{}).values():
        stamp=merge.timestamp(record.get("checked_at") or audit.get("checked_at"))
        if not stamp or now-stamp>dt.timedelta(hours=24):continue
        for c in record.get("coverage",[]):
            key=(c.get("category"),c.get("date"))
            if key[0] not in categories or not c.get("source_rows"):continue
            if key not in live or stamp>live[key][0]:live[key]=(stamp,c)
    valid={k for k,(_,c) in live.items() if c.get("status")=="checked-window"}
    partial={k for k,(_,c) in live.items() if c.get("status")!="checked-window"}
    return {"dated_groups_passed":len(passed),"dated_groups_checked":len(groups),
            "live_scopes_passed":len(valid & active),"live_scopes_partial":len(partial & active),
            "fixture_scopes":len(active),"fixture_scopes_unobserved":len(active-set(live)),
            "independently_checked_categories":len({g["category"] for g in passed}|{k[0] for k in valid}),
            "pending_kickoffs":sum(bool(e.get("time_tbc")) for e in rows),
            "last_live_check":max((t.isoformat() for t,_ in live.values()),default=None),
            "dated_failures":[g["group"] for g in groups if not group_pass(g)]}

def schedule_evidence(report,now):
    """Actual observed hosted scheduling starts, not cron declarations."""
    starts=sorted({t for r in report.get("workflow_runs",[]) if r.get("event")=="schedule"
                   and r.get("conclusion")!="cancelled"
                   and (t:=merge.timestamp(r.get("run_started_at"))) and t<=now})
    if not starts:return {"status":"unobserved","target_minutes":5}
    gaps=[round((b-a).total_seconds()/60,1) for a,b in zip(starts,starts[1:])]
    age=round((now-starts[-1]).total_seconds()/60,1)
    return {"status":"delayed" if age>15 or any(g>15 for g in gaps) else "observed",
            "target_minutes":5,"sample_count":len(starts),"last_scheduled_start":starts[-1].isoformat(),
            "age_minutes":age,"longest_gap_minutes":max(gaps,default=None),
            "latest_gap_minutes":gaps[-1] if gaps else None,"gaps_over_15_minutes":sum(g>15 for g in gaps),
            "observed_at":now.isoformat()}

def queue_final_categories(state,before,after):
    pending=set(state.get("pending_final_categories",[]))
    old=final_ids(before);new=final_ids(after)
    pending.update(cat for ident,cat in new.items() if ident not in old)
    state["pending_final_categories"]=sorted(pending)
    return pending

def publish_metadata(feed,state,now,force=False):
    write(STATE,state)
    version="|".join(str(feed.get(key) or "") for key in ("updated","dartsResultsUpdated","dataRevision"))
    write(DATA/"score-version.json",{"version":version})
    previous=read(DATA/"data-health.json")
    if force or due(previous.get("updated"),now,15):
        write(DATA/"data-health.json",health(feed,state,now))

def health(feed,state,now):
    report=read(DATA/"source-health.json");scores=read(ROOT/"sources/score-refresh-state.json")
    order=read(ROOT/"sources/pdc-order-state.json")
    draw=read(ROOT/"sources/darts-refresh-state.json")
    sports={}
    audit=read(DATA/"independent-audit.json")
    labels=("Football","NFL","Rugby","Darts","GAA","Golf","Formula 1","Snooker")
    for label in labels:
        rows=[e for e in feed["events"] if e.get("sport")==label]
        categories=sorted({e["category"] for e in rows})
        overdue=[e["name"] for e in rows if score_results.pending(e,now) and
                 now-merge.kickoff(e)>=dt.timedelta(hours=6)]
        overdue.extend(e["name"] for e in rows if e.get("bracket_generated") and not e.get("completed") and e.get("time_tbc") and merge.timestamp(e.get("earliest_session_start")) and now-merge.timestamp(e["earliest_session_start"])>=dt.timedelta(hours=6))
        groups=[v for k,v in scores.get("groups",{}).items() if k.split("/")[0] in categories]
        enabled=set(categories)|{k for k,v in fetch.LEAGUES.items() if v[2]==label}
        failures=[k for k in sorted(enabled) if report.get("failed_sources",{}).get(k)]
        evidence=fixture_evidence(rows,enabled,report,audit,now)
        checked_count=evidence["independently_checked_categories"]
        # Even all observed active windows cannot prove no omitted category/date fixtures.
        status=("degraded" if overdue or failures or evidence["dated_failures"] else
                "partial-validation" if checked_count or evidence["live_scopes_partial"] else "coverage-unverified")
        sports[label]={"fixtures":len(rows),"finals":sum(bool(e.get("completed") and e.get("result")) for e in rows),
           "unresolved":overdue,"tv_unconfirmed":sum(not e.get("channel") for e in rows),
           "categories":categories,"independently_checked_categories":checked_count,
           "last_score_check":max((g.get("last_success") or "" for g in groups),default="") or (draw.get("last_success") if label=="Darts" else None),
           "failed_sources":failures,"status":status,"fixture_audit":evidence,
           "result_collection":"official public fallback; coverage unverified" if label=="GAA" else "automatic classification source; race-window coverage unverified" if label=="Formula 1" else "manual/verified only" if label in ("Golf","Snooker") else "automatic primary; coverage varies"}
    return {"independent_audit":audit,"updated":now.isoformat(),"fixture_snapshot":feed.get("updated"),"last_full_check":state.get("full"),"last_full_attempt":state.get("full_attempt"),
       "last_incremental_check":state.get("incremental"),"scheduler":state.get("scheduler",{}),"sports":sports,"pdc_order_status":order.get("status","not checked"),
       "darts_result_status":draw.get("status","not checked"),"rugby_fallback":scores.get("rugby_fallback",{}),
       "fixture_requests_failed":report.get("failed_requests"),"fixture_validation":report.get("inventory",{}).get("validation_status","unknown"),
       "incremental_issues":state.get("incremental_issues",[]),"full_error":state.get("full_error")}
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--full",action="store_true")
    parser.add_argument("--phase",choices=("all","scores","maintenance"),default="all")
    parser.add_argument("--schedule-report",type=Path);args=parser.parse_args()
    now=dt.datetime.now(dt.timezone.utc);state=read(STATE);before=read(DATA/"events.json",{"events":[]})
    if args.phase in ("all","scores"):
        # Publish this checkpoint before slow fixture, table and audit requests.
        # The pending reconciliation queue survives a crash or writer retry.
        score_results.refresh();darts_results.refresh_current_results()
        feed=read(DATA/"events.json");cats=queue_final_categories(state,before["events"],feed["events"])
        if args.schedule_report and due(read(DATA/"data-health.json").get("updated"),now,15):
            state["scheduler"]=schedule_evidence(read(args.schedule_report),now)
            if state["scheduler"]["status"]=="delayed":
                print("::warning::GitHub scheduled starts exceeded the best-effort 5-minute target:",state["scheduler"])
        if args.phase=="scores":
            publish_metadata(feed,state,now, bool(cats) or feed.get("dataRevision")!=before.get("dataRevision") or feed.get("dartsResultsUpdated")!=before.get("dartsResultsUpdated"))
            return
    else:
        feed=before;cats=set(state.get("pending_final_categories",[]))
    hourly=due(state.get("incremental"),now,60)
    if hourly:cats.update(fetch.LEAGUES)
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
        if hourly:state["incremental"]=now.isoformat()
        # The affected competitions were checked; the normal hourly recovery
        # window retries any source-level errors without flooding upstream.
        state["pending_final_categories"]=[]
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
            audit["checks"]["f1"]={**record,"checked_at":now.isoformat(),"retained":False}
        elif "f1" in previous.get("checks",{}):
            audit["checks"]["f1"]={**previous["checks"]["f1"],"checked_at":previous["checks"]["f1"].get("checked_at") or state.get("f1"),"retained":True}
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
    current=read(DATA/"events.json")
    publish_metadata(current,state,now,args.full or state.get("secondary")==now.isoformat() or current.get("updated")!=before.get("updated") or final_ids(current["events"])!=final_ids(before["events"]) or current.get("dataRevision")!=before.get("dataRevision"))
if __name__=="__main__":main()
