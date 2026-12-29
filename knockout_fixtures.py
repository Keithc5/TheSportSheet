"""Reconcile confirmed knockout winners with verified calendar dates.

Never infer an afternoon/evening assignment from bracket order. The current
Worlds calendar is season-specific; other tournaments need their own mapping.
"""
import datetime as dt
import re
from zoneinfo import ZoneInfo
import fetch_competitions as competitions

TZ=ZoneInfo("Europe/Dublin")
PDC="https://www.pdc.tv/tournaments/paddy-power-world-darts-championship?tab-403e8df0=2026-event-info"
CALENDAR={
    3:("2026-12-30", "12:30", "Round Four"), # Dec 29's two R4 matches already announced
    4:("2027-01-01", "12:30", "Quarter-Finals"),
    5:("2027-01-02", "19:30", "Semi-Finals"),
    6:("2027-01-03", "20:00", "Final"),
}
RESERVED={competitions.pair_key(p) for p in (["Beau Greaves","Rob Cross"],["Luke Littler","Cor Dekker"])}
def reconcile(events,draw,now):
    if not draw or draw.get("season")!="2026/27":return 0
    known={}
    for e in events:
        if e.get("category")!="darts" or e.get("competition")!="PDC World Championship" or e.get("session"):continue
        if not str(e.get("start","")).startswith(("2026-12-","2027-01-")):continue
        parts=re.split(r"\s+(?:vs\.?|v\.?|versus)\s+",e.get("name",""),flags=re.I)
        if len(parts)==2:known[competitions.pair_key(parts)]=e
    added=0
    for rnd,matches in enumerate(competitions.advance(draw,draw["results"])):
        if rnd not in CALENDAR:continue
        day,earliest,label=CALENDAR[rnd]
        if dt.date.fromisoformat(day)<now.astimezone(TZ).date()-dt.timedelta(days=14):continue
        for slot,(players,winner) in enumerate(matches,1):
            if not all(players):continue
            key=competitions.pair_key(players)
            if key in known or (rnd==3 and key in RESERVED):continue
            gate=dt.datetime.fromisoformat(day+"T"+earliest+":00").replace(tzinfo=TZ).isoformat()
            # Date anchor is not a kickoff; single final has a confirmed time.
            exact=rnd==6
            entry={"id":f"bracket-worlds-2026-r{rnd+1}-{slot}","category":"darts","sport":"Darts",
                   "competition":"PDC World Championship","name":" vs ".join(players),
                   "start":gate if exact else dt.datetime.fromisoformat(day+"T00:00:00").replace(tzinfo=TZ).isoformat(),
                   "start_time":gate if exact else None,"earliest_session_start":gate,
                   "time_tbc":not exact,"data_warning":"Both players confirmed by bracket; session/order not confirmed",
                   "verification":"official-schedule" if exact else "bracket-confirmed-date",
                   "detail":label+" · "+("Confirmed final session" if exact else "Players confirmed; session/time TBC"),
                   "channel":"Sky Sports Darts","start_source":PDC,
                   "sources":[{"provider":"pdc-official","url":PDC,"field":"session_calendar"},
                              {"provider":"validated-bracket","url":draw.get("sourceUrl") or PDC,"field":"fixture_pair"}],
                   "bracket_generated":True,"bracket_round":rnd+1,"bracket_slot":slot}
            events.append(entry);known[key]=entry;added+=1
    # Keep session broadcasts but make clear these are not additional matches.
    for e in events:
        if e.get("category")=="darts" and e.get("session") and any(
            x.get("bracket_generated") and x["start"][:10]==e["start"][:10] for x in events):
            e["detail"]="Session coverage · confirmed pairings listed separately; order of play pending"
    return added
