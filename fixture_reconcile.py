"""Incremental upcoming-fixture checks after finals and on an hourly heartbeat."""
import concurrent.futures
import datetime as dt
from collections import defaultdict
import fetch
import score_merge as merge

def check(events,now,categories,fetcher=None):
    fetcher=fetcher or fetch.fetch_one
    supported=set(categories)&{k for k in fetch.LEAGUES if k.startswith("soccer-") or k=="football-nfl" or k in
                ("rugby","rugby-urc","rugby-premiership","rugby-top14","rugby-champions")}
    today=now.astimezone(fetch.TZ).date()
    jobs=[(cat,today+dt.timedelta(days=i)) for cat in sorted(supported) for i in range(3)]
    changed=0;health=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for (cat,day),(rows,status) in zip(jobs,pool.map(fetcher,jobs)):
            health.append(status)
            if status.get("status")!="ok":continue
            for row in rows:
                when=merge.kickoff(row)
                if when is None or when<now or row.get("completed"):continue
                same=[x for x in events if x["id"]==row["id"] or merge.same_match(x,row)]
                if len(same)>1:continue
                if not same:
                    # Do not duplicate a curated match whose kickoff was moved;
                    # surface an ambiguity instead of guessing its identity.
                    candidates=[x for x in events if x.get("category")==cat and
                        set(merge.names(x))==set(merge.names(row)) and not x.get("completed")
                        and merge.kickoff(x) and abs(merge.kickoff(x)-when)<=dt.timedelta(days=2)]
                    if candidates:
                        status.setdefault("ambiguous",[]).append(row["name"]);continue
                    events.append(row);changed+=1
                else:
                    existing=same[0]
                    if existing.get("completed") or existing.get("verification") in ("official-schedule","cross-referenced"):continue
                    if existing.get("id")==row.get("id"):
                        for field in ("start","start_time","match_status"):
                            if row.get(field) is not None and existing.get(field)!=row.get(field):
                                existing[field]=row[field];changed+=1
    return changed,health
