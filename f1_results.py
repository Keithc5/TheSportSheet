"""Non-commercial Formula 1 result collection via Jolpica F1 (CC BY-NC-SA 4.0).
Official fixture times are authoritative; this source never changes kickoffs.
"""
import datetime as dt
import json
import urllib.request
from pathlib import Path
import score_merge as merge
from rugby_fallback import UA
BASE="https://api.jolpi.ca/ergast/f1"
LICENSE="https://creativecommons.org/licenses/by-nc-sa/4.0/"
ATTRIBUTION="Jolpica F1 • CC BY-NC-SA 4.0"
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"application/json"}),timeout=15) as r:
        raw=r.read(1_000_001)
    if len(raw)>1_000_000:raise ValueError("oversized F1 response")
    return json.loads(raw)["MRData"]["RaceTable"]["Races"]
def timestamp(row):
    return merge.timestamp(row.get("date","")+"T"+row.get("time",""))
def run(events,now,fetcher=get):
    # At most two schedules per run; only request results for completed
    # published sessions with a uniquely matching race/date/round.
    targets=[e for e in events if e.get("category")=="racing-f1" and e.get("session") in ("Race","Qualifying","Sprint") and merge.kickoff(e) and now-dt.timedelta(days=14)<=merge.kickoff(e)<=now+dt.timedelta(days=14)]
    years=sorted({merge.kickoff(e).year for e in targets} or {now.year+1 if now.month==12 else now.year})
    matched=0;changed=0;conflicts=[];errors=[];count=0
    endpoints={"Race":("results","Results"),"Qualifying":("qualifying","QualifyingResults"),"Sprint":("sprint","SprintResults")}
    for year in years[:2]:
        try:races=fetcher(f"{BASE}/{year}.json?limit=100");count+=len(races)
        except Exception as exc:errors.append(str(exc)[:180]);continue
        for e in targets:
            start=merge.kickoff(e)
            if start.year!=year:continue
            session=e["session"];name=e["name"].split(" — ")[0].casefold()
            candidates=[]
            for row in races:
                if row.get("raceName","").casefold()!=name:continue
                when=timestamp(row if session=="Race" else row.get(session,{}))
                if when==start:candidates.append(row)
            if len(candidates)!=1:
                conflicts.append({"name":e["name"],"reason":"F1 source race/session/time not uniquely matched"});continue
            matched+=1
            if e.get("completed") or start>now-dt.timedelta(hours=3):continue
            endpoint,field=endpoints[session];round_=candidates[0].get("round")
            if not str(round_).isdigit():continue
            url=f"{BASE}/{year}/{round_}/{endpoint}.json?limit=100"
            try:
                rows=fetcher(url)
                if len(rows)!=1 or rows[0].get("round")!=round_ or rows[0].get("raceName","").casefold()!=name:continue
                results=rows[0].get(field,[])
                leaders=[r for r in results if r.get("position")=="1"]
                if len(results)<10 or len(leaders)!=1:continue
                lead=leaders[0]
                if session!="Qualifying" and lead.get("status")!="Finished":continue
                driver=lead.get("Driver",{});full=" ".join([driver.get("givenName",""),driver.get("familyName","")]).strip()
                if not driver.get("givenName") or not driver.get("familyName"):continue
                e.update(completed=True,result=("Pole: " if session=="Qualifying" else "Winner: ")+full,match_status="STATUS_FINAL",
                         result_source=url,result_checked_at=now.isoformat(),result_verification="provider-classification",
                         result_sources=[{"provider":"Jolpica F1","url":url,"field":"classification","license":LICENSE}],
                         result_attribution=ATTRIBUTION)
                changed+=1
            except Exception as exc:errors.append(str(exc)[:180])
    return changed,{"status":"error" if errors else "partial" if conflicts else "ok" if matched else "schedule-available/no-current-targets" if count else "empty-or-unparsed","source":BASE,"matched":matched,"source_rows":count,"conflicts":conflicts,"errors":errors,"attribution":ATTRIBUTION,"license":LICENSE}
