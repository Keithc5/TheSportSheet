"""Poll only due active scoreboard leagues/dates; publish scores, not schedules."""
import concurrent.futures
import datetime as dt
import json
import email.utils
import os
from collections import defaultdict
from pathlib import Path
import fetch
import score_merge as merge
import darts_results
import rugby_fallback
import snooker_schedule

ROOT=Path(__file__).resolve().parent
EVENTS=ROOT/"data/events.json"
HEALTH=ROOT/"sources/score-refresh-state.json"
ACTIVE_HOURS=6
RECOVERY_HOURS=14*24
INTERVAL=dt.timedelta(minutes=5)
BACKOFF_MAX=dt.timedelta(hours=6)
# The remaining two rugby league identifiers are not verified; do not repeatedly
# hit their known-invalid endpoints. GAA needs an authorized results provider.
SUPPORTED={k for k in fetch.LEAGUES if k.startswith("soccer-") or k=="football-nfl" or k in
           ("rugby","rugby-urc","rugby-premiership","rugby-top14","rugby-champions")}

def pending(event,now,hours=RECOVERY_HOURS):
    if event.get("completed") and event.get("result"):return False
    if event.get("session") or event.get("time_tbc") or event.get("coverage_time") and not event.get("start_time"):return False
    if merge.STOP.search(str(event.get("match_status",""))):return False
    start=merge.kickoff(event)
    return bool(start and dt.timedelta(0)<=now-start<=dt.timedelta(hours=hours))

def jobs(events,now):
    groups=defaultdict(list)
    for e in events:
        if e.get("category") not in SUPPORTED or not pending(e,now):continue
        day=merge.kickoff(e).astimezone(fetch.TZ).date()
        if e["category"]=="football-nfl":
            # ESPN uses the US local date; an Irish early-morning kickoff can
            # belong to yesterday's US scoreboard.
            day=merge.kickoff(e).astimezone(merge.ZoneInfo("America/New_York")).date()
        groups[(e["category"],day)].append(e)
    return groups

def collect(events,state,now,fetcher=None):
    allow_fallback=fetcher is None
    fetcher=fetcher or fetch.fetch_one
    groups=jobs(events,now)
    prior=state.get("groups",{})
    # Bound state to recent dates. Do not repeatedly hit permanent failures.
    records={k:dict(v) for k,v in prior.items() if (merge.timestamp(v.get("last_attempt")) or now)>=now-dt.timedelta(days=15)}
    due=[]
    for category,day in groups:
        key=f"{category}/{day}"
        until=merge.timestamp(records.get(key,{}).get("next_attempt"))
        if until is None or until<=now:due.append((category,day))
    changed=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for (category,day),(rows,health) in zip(due,pool.map(fetcher,due)):
            key=f"{category}/{day}";previous=records.get(key,{})
            record={"last_attempt":now.isoformat(),"status":health.get("status"),"count":len(rows)}
            if health.get("status")=="ok":
                count,matched=merge.apply_batch(groups[(category,day)],rows,now)
                changed+=count
                record.update(last_success=now.isoformat(),matched=matched,changed=count,failures=0,unresolved=sum(pending(e,now) for e in groups[(category,day)]))
                if matched<len(groups[(category,day)]):record["status"]="partial-or-unmatched"
                delay=INTERVAL if any(pending(e,now,ACTIVE_HOURS) for e in groups[(category,day)]) else dt.timedelta(hours=1)
            else:
                failures=int(previous.get("failures",0))+1
                message=health.get("message","")
                record.update(failures=failures,message=message,last_success=previous.get("last_success"))
                delay=min(BACKOFF_MAX,INTERVAL*2**min(failures,6))
                if any(code in message for code in ("HTTP Error 400","HTTP Error 401","HTTP Error 403","HTTP Error 404","HTTP Error 429")):
                    delay=max(delay,dt.timedelta(hours=1))
                retry=health.get("retry_after")
                if retry:
                    try:delay=max(delay,dt.timedelta(seconds=max(0,int(retry))))
                    except (ValueError,TypeError,OverflowError):
                        try:delay=max(delay,email.utils.parsedate_to_datetime(retry)-now)
                        except (ValueError,TypeError,OverflowError):pass
            record["next_attempt"]=(now+delay).isoformat();records[key]=record
    fallback=dict(state.get("rugby_fallback",{}))
    old_rugby=[e for e in events if str(e.get("category","")).startswith("rugby") and pending(e,now)
              and now-merge.kickoff(e)>=dt.timedelta(hours=2)]
    last=merge.timestamp(fallback.get("last_attempt"))
    if allow_fallback and old_rugby and (not last or now-last>=dt.timedelta(hours=1)):
        try:
            rows=rugby_fallback.parse(rugby_fallback.get(),old_rugby,now)
            n,_=merge.apply_batch(old_rugby,rows,now);changed+=n
            fallback={"last_attempt":now.isoformat(),"status":"ok" if rows else "empty-or-unmatched","matched":len(rows),"changed":n}
        except Exception as exc:
            fallback={"last_attempt":now.isoformat(),"status":"error","message":str(exc)[:180]}
    remaining=jobs(events,now)
    followup=any((merge.timestamp(records.get(f"{cat}/{day}",{}).get("next_attempt")) or now)<=now+dt.timedelta(minutes=12)
                 for cat,day in remaining)
    # A scheduler run just before kickoff can bootstrap the next check even
    # if GitHub drops the next cron opportunity.
    followup=followup or any(e.get("category") in SUPPORTED and not e.get("completed")
        and not e.get("time_tbc") and not e.get("session")
        and not merge.STOP.search(str(e.get("match_status","")))
        and merge.kickoff(e) and now<merge.kickoff(e)<=now+dt.timedelta(minutes=15)
        for e in events)
    unresolved=[{"id":e.get("id"),"category":e.get("category"),"name":e.get("name")}
                for e in events if pending(e,now) and e.get("category") in {"gaa","rugby-autumn","rugby-nations"}]
    return changed,{"checked_at":now.isoformat(),"groups":records,"unsupported_active":unresolved,"rugby_fallback":fallback},followup

def refresh():
    now=dt.datetime.now(dt.timezone.utc);feed=json.loads(EVENTS.read_text())
    old=json.loads(HEALTH.read_text()) if HEALTH.exists() else {}
    # Manual verified results may be added for any sport without changing the
    # published fixture; GAA scores retain goals-points notation.
    verified=[]
    for filename in ("verified-fixtures.json","gaa-verified-fixtures.json","snooker-verified-fixtures.json"):
        path=ROOT/"data"/filename
        if path.exists():verified.extend(json.loads(path.read_text()))
    manual={r["id"]:r for r in verified if r.get("completed") is True
            and r.get("result_source") and r.get("result_sources")
            and (r.get("category")!="snooker-masters" or snooker_schedule.winner(r,now,r.get("best_of",11)) is not None)}
    manual_changes=sum(merge.attach_score(e,manual[e["id"]],now)
                       for e in feed["events"] if e["id"] in manual)
    changed,state,followup=collect(feed["events"],old,now)
    changed+=manual_changes
    if state!=old:HEALTH.write_text(json.dumps(state,indent=2)+"\n")
    if changed:
        fetch.attach_verified_overtime(feed["events"])
        fetch.validate_output(feed["events"])
        feed["dataRevision"]=dt.datetime.now(dt.timezone.utc).isoformat()
        EVENTS.write_text(json.dumps(feed,ensure_ascii=False,indent=2)+"\n")
    for key,record in state["groups"].items():
        if record.get("status") in ("error","partial-or-unmatched") and record.get("last_attempt")==now.isoformat():
            print("::warning::Score source",key,record.get("status"),record.get("message",""))
    for item in state["unsupported_active"]:
        print("::warning::No authorized automatic score feed for",item["category"],item["name"])
    print(f"Score refresh: {changed} rows changed, {len(state['groups'])} recent scoreboard checks")
    return followup

if __name__=="__main__":
    general=refresh()
    darts=darts_results.refresh_current_results()
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as out:
            out.write("follow_up="+("true" if general or darts else "false")+"\n")
