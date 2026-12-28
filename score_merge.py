"""Conservative score-only reconciliation; never change schedule/TV/fixture IDs."""
import datetime as dt
import re
import unicodedata
from zoneinfo import ZoneInfo

TZ=ZoneInfo("Europe/Dublin")
STOP=re.compile(r"postpon|cancel|abandon|suspend",re.I)
RUGBY_ALIASES={
    "northampton":"northampton saints","quins":"harlequins",
    "bath rugby":"bath","bristol":"bristol bears","bristol rugby":"bristol bears","gloucester rugby":"gloucester",
    "sale":"sale sharks","exeter":"exeter chiefs","leicester":"leicester tigers",
    "newcastle":"newcastle red bulls","newcastle falcons":"newcastle red bulls",
    "benetton treviso":"benetton","benetton rugby":"benetton","glasgow":"glasgow warriors",
    "edinburgh rugby":"edinburgh","cardiff rugby":"cardiff","cardiff blues":"cardiff","ospreys rugby":"ospreys",
    "scarlets rugby":"scarlets","dragons rfc":"dragons","stormers":"dhl stormers",
    "bulls":"vodacom bulls","sharks":"hollywoodbets sharks","lions":"emirates lions",
    "zebre parma":"zebre","zebre rugby":"zebre","stade toulousain":"toulouse",
    "stade rochelais":"la rochelle","asm clermont auvergne":"clermont","clermont auvergne":"clermont",
    "castres olympique":"castres","bordeaux":"bordeaux begles",
    "racing 92":"racing 92","montpellier herault rugby":"montpellier","montpellier herault":"montpellier",
    "aviron bayonnais":"bayonne","rc vannes":"vannes","stade francais paris":"stade francais",
    "dragons rugby":"dragons","newcastle red bulls":"newcastle red bulls",
}
def timestamp(value):
    try:
        when=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
        return when if when.tzinfo else None
    except (AttributeError,TypeError,ValueError):
        return None

def names(row):
    parts=re.split(r"\s+(?:vs\.?|v\.?|versus)\s+",row.get("name",""),flags=re.I)
    if len(parts)!=2:return ()
    norm=lambda s:re.sub(r"[^a-z0-9]+"," ",unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode().lower()).strip()
    out=tuple(norm(x) for x in parts)
    if row.get("category","").startswith("rugby"):
        out=tuple(RUGBY_ALIASES.get(x,x) for x in out)
    return out if all(out) and len(set(out))==2 else ()

def kickoff(row):
    return timestamp(row.get("start_time") or row.get("start"))

def same_match(a,b):
    if a.get("category")!=b.get("category"):return False
    x,y=names(a),names(b);t,u=kickoff(a),kickoff(b)
    if not x or not y or set(x)!=set(y) or not t or not u:return False
    # Stable provider ID permits kickoff adjustments; otherwise require close
    # kickoff and same Dublin date so repeat club fixtures cannot be confused.
    if a.get("id") and a["id"]==b.get("id"):return t.astimezone(TZ).date()==u.astimezone(TZ).date()
    return t.astimezone(TZ).date()==u.astimezone(TZ).date() and abs(t-u)<=dt.timedelta(minutes=30)

def scores(text,category=None):
    if not isinstance(text,str):return None
    if category=="gaa":
        match=re.fullmatch(r"\s*(\d{1,2}-\d{1,2})\s+[–—]\s+(\d{1,2}-\d{1,2})\s*",text)
        if match:return match.groups()
    match=re.fullmatch(r"\s*(\d{1,3})\s*[-–—:]\s*(\d{1,3})\s*",text)
    return tuple(map(int,match.groups())) if match else None

def attach_score(target, source, now):
    """Update an unambiguously matched existing row with an explicit score state."""
    if not same_match(target,source):return False
    if STOP.search(str(target.get("match_status",""))):return False
    if target.get("completed") is True and target.get("result"):return False
    before=dict(target)
    if STOP.search(str(source.get("match_status",""))):
        target.update(completed=False,match_status=source["match_status"])
        for k in ("live","live_score","score_checked_at","result"):target.pop(k,None)
        return before!=target
    final=source.get("completed") is True
    live=source.get("live") is True and not final
    values=scores(source.get("result") if final else source.get("live_score"),target.get("category"))
    if not values or not (final or live):return False
    stamp=kickoff(target)
    if not stamp or stamp>now:return False
    if names(target)!=names(source):values=values[::-1]
    result=" – ".join(map(str,values))
    url=source.get("result_source") or source.get("start_source")
    if not isinstance(url,str) or not url.startswith("https://"):return False
    checked=source.get("result_checked_at") if final else source.get("score_checked_at")
    checked_time=timestamp(checked)
    if not checked_time or checked_time>now+dt.timedelta(seconds=5):checked=now.isoformat()
    prior=timestamp(target.get("score_checked_at"))
    if live and prior and timestamp(checked)<prior:return False
    if final:
        target.update(completed=True,result=result,match_status=source.get("match_status") or "STATUS_FINAL",
                      result_source=url,result_checked_at=checked,result_verification=source.get("result_verification") or "provider-confirmed-final")
        if source.get("result_sources"):target["result_sources"]=source["result_sources"]
        else:target["result_sources"]=[{"provider":"espn","url":url,"field":"final_score"}]
        for k in ("live","live_score","score_checked_at"):target.pop(k,None)
        if target.get("category")=="football-nfl" and source.get("overtime") is True:target["overtime"]=True
    else:
        target.update(completed=False,live=True,live_score=result,score_checked_at=checked,
                      match_status=source.get("match_status") or "STATUS_IN_PROGRESS",score_source=url)
    return before!=target

def apply_batch(events, rows, now):
    changed=0;matched=0
    for target in events:
        candidates=[r for r in rows if same_match(target,r)]
        if len(candidates)!=1:continue
        matched+=1
        changed+=attach_score(target,candidates[0],now)
    return changed,matched
