"""Collect weekend fixtures with provenance, conservative validation and source health.
Run with Python 3.12. No third-party dependencies. Never infer missing start times.
"""
import concurrent.futures
import datetime as dt
import json
import pathlib
import os
import re
import urllib.request
import urllib.error
from urllib.parse import urlparse
import time
import random
from html.parser import HTMLParser
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo
from darts_results import apply_darts_results, load_draw
import knockout_fixtures
import gaa_schedule
import snooker_schedule
from score_merge import same_match, attach_score, names as score_names, kickoff as score_kickoff, scores as score_values, STOP as score_stop

ROOT = pathlib.Path(__file__).parent
TZ = ZoneInfo("Europe/Dublin")
ESPN = "https://site.api.espn.com/apis/site/v2/sports"
LEAGUES = {
 "golf-pga": ("golf","pga","Golf","PGA Tour"),
 "golf-euro": ("golf","eur","Golf","DP World Tour"),
 "golf-lpga": ("golf","lpga","Golf","LPGA"),
 "soccer-eng.1": ("soccer","eng.1","Football","Premier League"),
 "soccer-uefa.champions": ("soccer","uefa.champions","Football","Champions League"),
 "soccer-fifa.world": ("soccer","fifa.world","Football","International"),
 "soccer-nations": ("soccer","uefa.nations","Football","UEFA Nations League"),
 "football-nfl": ("football","nfl","NFL","NFL"),
 "rugby": ("rugby","180659","Rugby","Six Nations"),
 "rugby-urc": ("rugby","270557","Rugby","URC"),
 "rugby-autumn": ("rugby","international","Rugby","International Rugby"),
 "rugby-nations": ("rugby","nations-championship","Rugby","Nations Championship"),
 "rugby-premiership": ("rugby","267979","Rugby","Premiership Rugby"),
 "rugby-top14": ("rugby","270559","Rugby","Top 14"),
 "rugby-champions": ("rugby","271937","Rugby","Champions Cup"),
 "soccer-esp.1": ("soccer","esp.1","Football","La Liga"),
 "soccer-ger.1": ("soccer","ger.1","Football","Bundesliga"),
 "soccer-ita.1": ("soccer","ita.1","Football","Serie A"),
 "soccer-fra.1": ("soccer","fra.1","Football","Ligue 1"),
 "soccer-por.1": ("soccer","por.1","Football","Primeira Liga"),
 "soccer-ned.1": ("soccer","ned.1","Football","Eredivisie"),
 "soccer-bel.1": ("soccer","bel.1","Football","Belgian Pro League"),
 "soccer-wsl": ("soccer","eng.w.1","Football","Women’s Super League"),
 "soccer-eng.2": ("soccer","eng.2","Football","Championship"),
 "soccer-uefa.europa": ("soccer","uefa.europa","Football","Europa League"),
 "racing-f1": ("racing","f1","Formula 1","Formula 1"),
}
def weekend():
 today = dt.datetime.now(TZ).date()
 friday = today + dt.timedelta(days=(4-today.weekday())%7)
 if today.weekday() in (5,6): friday = today-dt.timedelta(days=today.weekday()-4)
 return [friday+dt.timedelta(days=i) for i in range(3)]

def collection_days(today=None):
 # Current and previous Monday–Sunday weeks for results; retain the next-week fixture horizon.
 today = today or dt.datetime.now(TZ).date()
 monday = today - dt.timedelta(days=today.weekday())
 first = monday - dt.timedelta(days=7)
 return [first + dt.timedelta(days=i) for i in range(21)]

def valid_start(value, day):
 """Require a timezone-aware, plausible kickoff/session time on the Irish display day."""
 try:
  parsed=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
  return parsed.tzinfo is not None and parsed.astimezone(TZ).date()==day
 except (ValueError,AttributeError,TypeError): return False

F1_DISPLAY_SESSIONS = frozenset(("Qualifying", "Sprint Qualifying", "Sprint", "Race"))

def official_f1_sessions(days):
 """Load individually timed official F1 sessions; never interpret weekend starts as race starts."""
 path=ROOT/"data"/"official-f1-sessions.json"
 if not path.exists(): return [],[]
 result=[];issues=[]
 for row in json.loads(path.read_text()):
  try:
   start=dt.datetime.fromisoformat(row["start"].replace("Z","+00:00"))
   if start.tzinfo is None: raise ValueError("Timezone missing")
   if start.astimezone(TZ).date() not in days: continue
   if row["session"] in ("Practice 1","Practice 2","Practice 3"): continue
   if row["session"] not in F1_DISPLAY_SESSIONS: raise ValueError("Invalid session")
   if not row["source"].startswith("https://www.formula1.com/"): raise ValueError("Not an official F1 source")
   result.append({"id":"racing-f1-"+row["event_id"]+"-"+re.sub(r"[^a-z0-9]+","-",row["session"].lower()).strip("-"),"category":"racing-f1","sport":"Formula 1","competition":"Formula 1","name":row["grand_prix"]+" — "+row["session"],"session":row["session"],"start":start.isoformat(),"start_time":start.isoformat(),"start_source":row["source"],"sources":[{"provider":"formula1-official","url":row["source"],"field":"session_start"}],"verification":"official-schedule","detail":row["session"],"channel":""})
  except (KeyError,ValueError,TypeError,AttributeError) as exc: issues.append({"record":str(row)[:100],"reason":str(exc)})
 return result,issues

def nfl_overtime(status):
 """Only use explicit final OT metadata or a completed extra period."""
 state=status.get("type") or {}
 if state.get("completed") is not True: return False
 detail=" ".join(str(state.get(k,"")) for k in ("detail","shortDetail","description"))
 period=status.get("period")
 return bool(re.search(r"\b(?:[2-9]?OT|overtime)\b",detail,re.I) or
             (type(period) is int and period>4))

def fetch_one(item):
 category,day = item
 sport,league,label,competition=LEAGUES[category]
 url=f"{ESPN}/{sport}/{league}/scoreboard?dates={day:%Y%m%d}&limit=250"
 try:
  req=urllib.request.Request(url,headers={"User-Agent":"TheSportSheet/1.1 (public fixture research)","Accept":"application/json"})
  for attempt in range(3):
   try:
    with urllib.request.urlopen(req,timeout=12) as resp: payload=json.load(resp)
    if not isinstance(payload.get("events"),list): raise ValueError("No events array")
    break
   except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
    # Retrying a permanent 400/404 wastes requests and can amplify rate limiting.
    if isinstance(error,urllib.error.HTTPError) and error.code in (400,401,403,404,410,429,451): raise
    if attempt==2: raise
    time.sleep((0.5 * (2 ** attempt)) + random.uniform(0,0.25))
 except Exception as exc:
  return [],{"source":category,"date":str(day),"status":"error","message":str(exc)[:180],"count":0,
             **({"retry_after":exc.headers.get("Retry-After")} if isinstance(exc,urllib.error.HTTPError) and exc.headers and exc.headers.get("Retry-After") else {})}
 result=[]
 for event in payload["events"]:
  try:
   start=dt.datetime.fromisoformat(event["date"].replace("Z","+00:00"))
   if category=="football-nfl":
    # US Sunday night games fall on Monday in Ireland; the ESPN scoreboard
    # can attach them to the preceding US calendar date.
    local_day=start.astimezone(TZ).date()
    if local_day not in collection_days(): continue
    if local_day!=day and local_day!=day+dt.timedelta(days=1):continue
   elif start.astimezone(TZ).date()!=day: continue
   if category.startswith("golf-"): continue  # Tournament start is not a TV coverage time; use dated golf coverage only
   if category=="racing-f1": continue  # ESPN event.date is a meeting start, NOT a race/session time
   if not event.get("id"): continue
   match=(event.get("competitions") or [{}])[0]
   competitors=match.get("competitors") or []
   teams=[c.get("team",{}).get("displayName") or c.get("athlete",{}).get("displayName") for c in competitors]
   teams=[t for t in teams if t]
   name=" vs ".join(teams[:2]) if len(teams)==2 else event.get("name") or event.get("shortName") or competition
   if not name: continue
   status=event.get("status") or match.get("status") or {}
   state=status.get("type") or {}
   completed=state.get("completed") is True
   scores=[]
   live=not completed and state.get("state")=="in"
   if (completed or live) and len(competitors)==2:
    for team in competitors[:2]:
     value=team.get("score")
     if isinstance(value,dict): value=value.get("displayValue") or value.get("value")
     if value is None or str(value).strip()=="": scores=[];break
     scores.append(str(value))
   result_text=" – ".join(scores) if len(scores)==2 else None
   team_logos=[]
   if category.startswith("soccer-") and len(competitors)==2:
    for competitor in competitors[:2]:
     logo=(competitor.get("team") or {}).get("logo") or ""
     team_logos.append(logo if isinstance(logo,str) and logo.startswith("https://a.espncdn.com/i/teamlogos/soccer/") else "")
   league_logos=(payload.get("leagues") or [{}])[0].get("logos") or []
   league_logo=next((logo.get("href") for logo in league_logos if isinstance(logo,dict) and str(logo.get("href","")).startswith("https://a.espncdn.com/")),"") if category.startswith("soccer-") else ""
   result.append({"id":f'{category}-{event["id"]}',"category":category,"sport":label,
    "competition":competition,"name":name,"start":start.isoformat(),"start_time":start.isoformat(),
    "start_source":url,"sources":[{"provider":"espn","url":url,"field":"start_time"}],
    "verification":"single-source","detail":"","channel":"",
    "completed":completed,"result":result_text if completed else None,
    **({"result_source":url,"result_checked_at":dt.datetime.now(dt.timezone.utc).isoformat(),"result_verification":"provider-confirmed-final","result_sources":[{"provider":"espn","url":url,"field":"final_score"}]} if completed and result_text else {}),
    **({"live":True,"live_score":result_text,"score_checked_at":dt.datetime.now(dt.timezone.utc).isoformat()} if live and result_text else {}),
    **({"overtime":True} if category=="football-nfl" and completed and nfl_overtime(status) else {}),
    **({"match_status":state.get("name")} if state.get("name") else {}),
    **({"team_logos":team_logos,"competition_logo":league_logo} if category.startswith("soccer-") else {})})
  except (KeyError,TypeError,ValueError,AttributeError): continue
 return result,{"source":category,"date":str(day),"status":"ok","count":len(result),"url":url}

def norm(name):
 return re.sub(r"[^a-z0-9]+"," ",name.casefold()).strip()
# Broadcaster discovery: Irish football TV, independent of ESPN fixture data.
# Match only an exact local date, kickoff time and BOTH club names; otherwise leave unconfirmed.
BROADCAST_GUIDES = [
 ("Sky Sports","https://www.skysports.com/watch/football-on-sky/competitions/premier-league","soccer-eng.1"),
]
SOCCER_ALIASES={"man utd":"manchester united","man united":"manchester united",
 "man city":"manchester city","spurs":"tottenham hotspur",
 "nott'm forest":"nottingham forest","nottm forest":"nottingham forest","nott m forest":"nottingham forest",
 "brighton and hove albion":"brighton hove albion",
 "bournemouth":"afc bournemouth","wolves":"wolverhampton wanderers","brighton":"brighton hove albion","hull":"hull city","coventry":"coventry city","leeds":"leeds united","newcastle":"newcastle united","ipswich":"ipswich town"}
def _club_key(value):
 value=norm(value).replace(" fc "," ").removesuffix(" fc")
 return SOCCER_ALIASES.get(value,value)
def _fixture_parts(event):
 parts=re.split(r"\s+(?:vs\.?|v\.?|versus)\s+",event.get("name",""),flags=re.I)
 return [_club_key(p) for p in parts] if len(parts)==2 else []

def _sky_guide_entries(text, today=None):
 """Parse separate match blocks; never borrow channels from the next fixture."""
 entries=[];date=None
 today=today or dt.datetime.now(TZ).date()
 month_names={m.lower():i for i,m in enumerate(("January","February","March","April","May","June","July","August","September","October","November","December"),1)}
 lines=[re.sub(r"\s+"," ",x).strip() for x in text.splitlines() if x.strip()]
 for i,line in enumerate(lines):
  day=re.fullmatch(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)(?:\s+(\d{4}))?",line,re.I)
  if day and day.group(2).lower() in month_names:
   month=month_names[day.group(2).lower()]
   year=int(day.group(3)) if day.group(3) else today.year+(1 if month<today.month-6 else -1 if month>today.month+6 else 0)
   try:date=dt.date(year,month,int(day.group(1)))
   except ValueError:date=None
   continue
  if date is None or i<1 or i+2>=len(lines):continue
  if not re.fullmatch(r"\d{1,2}:\d{2}",line):continue
  home,away=lines[i-1],lines[i+1]
  # The channel line must immediately follow this match's metadata, not
  # another clock/team, and must explicitly identify the Premier League.
  offset=i+2
  while offset<len(lines) and lines[offset].casefold() in ("match preview","remote record"):offset+=1
  if offset>=len(lines) or not lines[offset].casefold().startswith("premier league,"):continue
  channels=list(dict.fromkeys(re.findall(r"Sky Sports(?: Main Event| Premier League| Football| Action| Arena| Cricket| Tennis| Golf|\+)",lines[offset],re.I)))
  if channels:entries.append({"date":date.isoformat(),"time":line.zfill(5),"teams":[_club_key(home),_club_key(away)],"channels":channels})
 return entries

def attach_broadcaster_tv(events):
 """Use the Sky guide to cross-check kickoff, not assume UK TV = Irish TV."""
 health=[]
 for provider,url,category in BROADCAST_GUIDES:
  try:
   entries=_sky_guide_entries(_sky_text(url, separate_blocks=True))
   matched=0;channel_gaps=[]
   for e in events:
    if e.get("category")!=category:continue
    parts=_fixture_parts(e)
    if len(parts)!=2:continue
    start=dt.datetime.fromisoformat(e["start"]).astimezone(TZ)
    matches=[x for x in entries if x["date"]==start.date().isoformat() and x["time"]==start.strftime("%H:%M") and x["teams"]==parts]
    if len(matches)!=1:continue
    row=matches[0]
    e.setdefault("sources",[]).append({"provider":provider,"url":url,"field":"start_time"})
    if e.get("verification")=="single-source" and independent_start_evidence(e):e["verification"]="cross-referenced"
    # This page is Sky UK. Keep territory-specific curated channels unchanged;
    # record UK-only candidates for a subsequent Irish listings check.
    if not e.get("channel"):channel_gaps.append({"id":e["id"],"candidate_channels":row["channels"]})
    matched+=1
   health.append({"provider":provider,"status":"ok" if entries else "empty-unverified","parsed":len(entries),"matched":matched,"irish_tv_gaps":channel_gaps,"url":url})
  except Exception as exc:
   health.append({"provider":provider,"status":"error","message":str(exc)[:160],"url":url})
 return health

def attach_verified_football_tv(events, days, category, filename):
 """Apply date + competition + both clubs + known kickoff with missing/conflict counts."""
 path=ROOT/"data"/filename
 if not path.exists():return {"verified_listings":0,"matched_fixtures":0,"missing_fixture_ids":[]}
 records=json.loads(path.read_text())
 relevant_days={str(day) for day in days} if days is not None else set()
 index=defaultdict(list)
 for e in events:
  if e.get("category")==category:
   date=dt.datetime.fromisoformat(e["start"]).astimezone(TZ).date().isoformat()
   index[date].append(e)
   if days is None:relevant_days.add(date)
 matched=set();missing=[];conflicts=[];active=0
 for row in records:
  date=row.get("date")
  if date not in relevant_days or row.get("category",category)!=category or row.get("territory")!="IE" or not row.get("channels") or not row.get("source","").startswith("https://"):continue
  active+=1
  parts=_fixture_parts(row)
  candidates=[e for e in index[date] if len(parts)==2 and _fixture_parts(e)==parts]
  if row.get("id"):
   exact=[e for e in candidates if e.get("id")==row["id"]]
   if exact:candidates=exact
  label=row.get("id") or row.get("name")
  if len(candidates)!=1:
   missing.append(label);continue
  e=candidates[0]
  if row.get("kickoff"):
   try:
    kickoff=dt.datetime.fromisoformat(row["kickoff"].replace("Z","+00:00"))
    event_time=dt.datetime.fromisoformat(e["start"].replace("Z","+00:00"))
    if kickoff.tzinfo is None or kickoff!=event_time:raise ValueError("kickoff mismatch")
   except (ValueError,TypeError):
    conflicts.append({"id":e["id"],"listing":row.get("kickoff"),"fixture":e.get("start")});continue
  e["channel"]=" / ".join(row["channels"])
  e["tv_source"]=row["source"]
  e["tv_verification"]=row.get("confirmation") or "fixture-specific-irish-listing"
  if row.get("checked_at"):e["tv_checked_at"]=row["checked_at"]
  e.setdefault("sources",[]).append({"provider":"irish-tv-guide","url":row["source"],"field":"channel"})
  if row.get("secondary_source","").startswith("https://"):
   e["sources"].append({"provider":"secondary-tv-reference","url":row["secondary_source"],"field":"channel"})
  for url in row.get("additional_sources",[]):
   if isinstance(url,str) and url.startswith("https://"):
    e["sources"].append({"provider":"additional-tv-reference","url":url,"field":"channel"})
  matched.add(e["id"])
 return {"verified_listings":active,"archived_or_out_of_window_listings":len(records)-active,"matched_fixtures":len(matched),"missing_fixture_ids":missing,"time_conflicts":conflicts}

def attach_premier_league_tv(events,days=None):
 return attach_verified_football_tv(events,days,"soccer-eng.1","premier-league-tv-verified.json")

def attach_championship_tv(events,days=None):
 return attach_verified_football_tv(events,days,"soccer-eng.2","championship-tv-verified.json")

def attach_tv(events,days):
 """Only exact-name, exact-date matches are safe. Never guess from a broadcast title."""
 index=defaultdict(list)
 for event in events:
  key=(event["category"],norm(event["name"]),event["start"][:10])
  index[key].append(event)
 unmatched=[]
 p=ROOT/"data"/"verified-tv-2026-11-13.json"
 if not p.exists(): return unmatched
 for tv in json.loads(p.read_text()):
  try: date=dt.datetime.fromisoformat(tv["start"]).astimezone(TZ).date()
  except (KeyError,ValueError): continue
  if date not in days: continue
  tv=dict(tv)
  tv.setdefault("coverage_time",tv["start"] if not tv.get("start_time") else None)
  tv.setdefault("start_time",None)
  tv.setdefault("coverage_source",tv.get("source") if tv.get("coverage_time") else None)
  tv.setdefault("start_source",None)
  tv["verification"]="single-source" if tv.get("start_time") else "coverage-only"
  tv["sources"]=[{"provider":"editorial-tv","url":tv.get("source"),"field":"coverage_time"}]
  if tv.get("start_source"):
   tv["sources"].append({"provider":"official-or-broadcaster","url":tv["start_source"],"field":"start_time"})
   tv["verification"]="cross-referenced"
  matches=index.get((tv["category"],norm(tv["name"]),str(date)),[])
  if len(matches)==1:
   target=matches[0]
   target["channel"]=tv.get("channel") or target["channel"]
   target["coverage_time"]=tv.get("coverage_time")
   target["coverage_source"]=tv.get("coverage_source")
   target["sources"]+=tv["sources"]
   if tv.get("start_time") and tv["start_time"]!=target["start_time"]:
    target["time_conflict"]={"fixture":target["start_time"],"secondary":tv["start_time"]}
    target["verification"]="conflict"
   elif tv.get("start_time"): target["verification"]="cross-referenced"
  else: unmatched.append(tv)
 return unmatched


SKY_NFL_GUIDE = "https://www.skysports.com/nfl/news/13582747/nfl-2026-season-live-on-sky-sports-fixtures-kick-off-times-tv-channel-for-games-this-week-and-weekend"
SKY_NFL_TV = "https://www.skysports.com/watch/nfl-on-sky"
class _Text(HTMLParser):
 def __init__(self): super().__init__();self.parts=[];self.skip=0
 def handle_starttag(self,tag,attrs):
  if tag in ("script","style"): self.skip+=1
  if tag in ("p","h2","h3","li","br") or (getattr(self,"separate_blocks",False) and tag in ("div","span","h4","section","article")): self.parts.append("\n")
 def handle_endtag(self,tag):
  if tag in ("script","style") and self.skip:self.skip-=1
  if tag in ("p","h2","h3","li") or (getattr(self,"separate_blocks",False) and tag in ("div","span","h4","section","article")):self.parts.append("\n")
 def handle_data(self,data):
  if not self.skip:self.parts.append(data)
def _sky_text(url, separate_blocks=False):
 req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; TheSportSheet/1.0)","Accept":"text/html"})
 with urllib.request.urlopen(req,timeout=16) as response:
  parser=_Text();parser.separate_blocks=separate_blocks;parser.feed(response.read(2_000_000).decode("utf-8","replace"))
 return re.sub(r"[ \t]+"," ","".join(parser.parts))
def _nfl_pair(name):
 parts=re.split(r"\s+(?:@|vs\.?|v\.?|at|versus)\s+",name,flags=re.I)
 return frozenset(norm(x) for x in parts) if len(parts)==2 else frozenset()
def _sky_channels(text):
 channels=[]
 for c in ("Sky Sports NFL","Sky Sports Main Event","Sky Sports+"):
  if re.search(re.escape(c).replace(r"\+","\s*\+"),text,re.I):channels.append(c)
 return channels
def sky_nfl_listings():
 """Parse broadcaster's dated weekly article; do not infer Sky from NFL Game Pass."""
 try: raw=_sky_text(SKY_NFL_GUIDE)
 except Exception as exc:return [],{"status":"error","message":str(exc)[:180]}
 listings=[]
 # Match lines are explicitly dated within the WEEK section, not generic article prose.
 day=None
 for line in raw.splitlines():
  line=line.strip()
  matchday=re.search(r"^(?:Thursday|Friday|Saturday|Sunday|Monday|Tuesday|Wednesday)\s+(?:November|December|January|February|September|October)\s+(\d{1,2})",line,re.I)
  if matchday:
   month=re.search(r"(November|December|January|February|September|October)",line,re.I).group(1)
   year=2026 if month in ("September","October","November","December") else 2027
   day=dt.date(year,dt.datetime.strptime(month,"%B").month,int(matchday.group(1)))
   continue
  m=re.search(r"([A-Za-z .'-]+?)\s+@\s+([A-Za-z .'-]+?)\s+-\s+KO\s+",line,re.I)
  if not m or not day:continue
  pair=frozenset((norm(m.group(1)),norm(m.group(2))))
  channels=_sky_channels(line)
  if channels:listings.append({"day":day,"pair":pair,"channels":channels,"source":SKY_NFL_GUIDE})
 return listings,{"status":"ok","count":len(listings),"source":SKY_NFL_GUIDE}
def attach_nfl_tv(events):
 """Match both teams and Irish game date, never assign channels by kickoff slot."""
 listings,health=sky_nfl_listings()
 curated_path=ROOT/"data"/"nfl-tv-verified.json"
 if curated_path.exists():
  for row in json.loads(curated_path.read_text()):
   try:
    listings.append({"day":dt.date.fromisoformat(row["date"]),"pair":frozenset(norm(t) for t in row["teams"]),"channels":row["channels"],"source":row["source"],"coverage_time":row.get("coverage_time"),"provider":row.get("provider","verified-tv-listing")})
   except (KeyError,ValueError,TypeError):continue
 updated=0
 for e in events:
  if e.get("category")!="football-nfl":continue
  pair=_nfl_pair(e.get("name",""))
  if not pair:continue
  day=dt.datetime.fromisoformat(e["start"]).astimezone(TZ).date()
  matches=[x for x in listings if x["day"]==day and x["pair"]==pair]
  if not matches:continue
  # Curated verified rows override the live article when both exist.
  listing=matches[-1]
  e["channel"]=" / ".join(listing["channels"])
  e["tv_source"]=listing["source"]
  e["tv_verification"]="broadcaster-confirmed"
  if listing.get("coverage_time"):e["coverage_time"]=listing["coverage_time"];e["coverage_source"]=listing["source"]
  e.setdefault("sources",[]).append({"provider":listing.get("provider","sky-sports"),"url":listing["source"],"field":"channel"})
  updated+=1
 health["matched_fixtures"]=updated
 return health

def attach_gaa_crests(events):
 """Attach verified county/colour metadata for exact club names; never invent crests."""
 path=ROOT/"data"/"gaa-crests.json"
 if not path.exists():return {"matched":0,"missing":[]}
 clubs=json.loads(path.read_text()).get("clubs",{})
 aliases={alias.casefold():key for key,info in clubs.items() for alias in [key]+info.get("aliases",[])}
 matched=coloured=counties=0;missing=set()
 for e in events:
  if e.get("category")!="gaa" or "club" not in e.get("competition","").lower():continue
  names=re.split(r"\s+(?:vs\.?|v\.?|versus)\s+",e.get("name",""),flags=re.I)
  if len(names)!=2:continue
  logos=[];colours=[];county_names=[]
  for name in names:
   info=clubs.get(aliases.get(name.strip().casefold(),"")) or {}
   # Ambiguous club names are scoped to this verified fixture pair, not every county.
   if info.get("fixture_ids") and e.get("id") not in info["fixture_ids"]:info={}
   asset=info.get("asset","")
   if asset and re.fullmatch(r"assets/gaa/[a-z0-9_-]+\.(?:png|webp|svg)",asset) and (ROOT/asset).is_file():
    logos.append(asset);matched+=1
   else:logos.append("");missing.add(name)
   palette=info.get("colours",[])
   valid=bool(palette and len(palette)<=3 and all(isinstance(c,str) and re.fullmatch(r"#[0-9a-fA-F]{6}",c) for c in palette))
   colours.append(palette if valid else [])
   county_names.append(info.get("county",""))
   coloured+=int(valid);counties+=int(bool(county_names[-1]))
  e["team_logos"]=logos
  e["team_colours"]=colours
  e["team_counties"]=county_names
 return {"matched_team_appearances":matched,"colour_team_appearances":coloured,"county_team_appearances":counties,"missing_clubs":sorted(missing)}

def attach_verified_overtime(events):
 """Apply dated verified NFL final/OT facts, guarded by exact event identity."""
 path=ROOT/"data"/"nfl-result-overrides.json"
 if not path.exists():return
 rows=json.loads(path.read_text())
 for e in events:
  row=rows.get(e.get("id"),{})
  if not (e.get("category")=="football-nfl" and e.get("name")==row.get("name")
          and e.get("start","")[:10]==row.get("date")):continue
  if e.get("completed") is True and e.get("result") and e["result"]!=row.get("result"):continue
  if re.search(r"postpon|cancel|abandon|suspend",str(e.get("match_status","")),re.I):continue
  if row.get("confirmed_final") is True:
   e.update(completed=True,result=row["result"],result_verification="cross-referenced-final",result_checked_at=row["checked_at"])
   e.pop("live",None);e.pop("live_score",None);e.pop("score_checked_at",None)
   if e.get("match_status"):e["match_status"]="STATUS_FINAL"
   for url in row["sources"]:
    source={"provider":"verified-nfl-result","url":url,"field":"result","checked_at":row["checked_at"]}
    if source not in e.setdefault("sources",[]):e["sources"].append(source)
  if e.get("completed") is True and e.get("result")==row.get("result") and row.get("overtime") is True:
   e["overtime"]=True
   for url in row["sources"]:
    source={"provider":"verified-nfl-result","url":url,"field":"overtime","checked_at":row["checked_at"]}
    if source not in e.setdefault("sources",[]):e["sources"].append(source)

def retain_final_scores(events, previous, days):
 """An incomplete/empty later response must not erase a last verified final.
 Explicit cancellation/postponement and new valid final score always take precedence.
 """
 by_id={e["id"]:e for e in events}
 retained=[]
 for old in previous:
  if old.get("category") not in set(LEAGUES)|{"gaa","snooker-masters"} or old.get("completed") is not True or not old.get("result"):continue
  try:
   if dt.datetime.fromisoformat(old["start"]).astimezone(TZ).date() not in days:continue
  except (ValueError,TypeError,KeyError):continue
  cur=by_id.get(old["id"])
  if cur is None:
   equivalent=[e for e in events if same_match(e,old)]
   if len(equivalent)>1:continue
   if len(equivalent)==1:
    cur=equivalent[0]
    if cur.get("completed") and cur.get("result"):continue
    if attach_score(cur,old,dt.datetime.now(dt.timezone.utc)):
     cur["data_warning"]="Last confirmed final retained by stable participant identity"
     retained.append(old["id"])
    continue
  if cur is not None:
   if cur.get("name")!=old.get("name") or cur.get("start")!=old.get("start"):continue
   if re.search(r"postpon|cancel|abandon|suspend",str(cur.get("match_status","")),re.I):continue
   if cur.get("completed") is True and cur.get("result"):continue
   for source in old.get("sources",[]):
    if source not in cur.setdefault("sources",[]):cur["sources"].append(source)
   for k in ("result","completed","overtime","result_source","result_sources","result_checked_at","result_verification","match_status","result_attribution"):
    if k in old:cur[k]=old[k]
   cur.pop("live",None);cur.pop("live_score",None);cur.pop("score_checked_at",None)
  else:
   if any(e.get("category")==old.get("category") and e.get("name")==old.get("name") and e.get("start")==old.get("start") for e in events):continue
   cur=dict(old);events.append(cur)
  cur["data_warning"]="Last confirmed final retained; latest response omitted the result"
  cur["previous_verification"]=cur.get("verification")
  cur["verification"]="stale-source-fallback"
  retained.append(old["id"])
 return retained

def verified_golf_coverage(days):
 """Dated broadcast sessions; coverage start is NOT a tournament tee time."""
 path=ROOT/"data"/"golf-tv-sessions.json"
 if not path.exists():return []
 rows=[]
 for item in json.loads(path.read_text()):
  try:
   when=dt.datetime.fromisoformat(item["coverage_time"].replace("Z","+00:00"))
   if when.tzinfo is None or when.astimezone(TZ).date() not in days:continue
   rows.append({"id":item["id"],"category":item["category"],"sport":"Golf",
    "competition":item["competition"],"name":item["name"],"start":when.isoformat(),
    "start_time":None,"coverage_time":when.isoformat(),"coverage_source":item["source"],
    "start_source":None,"channel":item.get("channel",""),
    "watch_url":item.get("watch_url",""),"streaming_note":item.get("streaming_note",""),
    "sources":[{"provider":"dated-golf-broadcast","url":item["source"],"field":"coverage_time"}],
    "verification":"coverage-only","detail":"TV coverage, not tee time"})
   if item.get("secondary_source","").startswith("https://"):
    rows[-1]["sources"].append({"provider":"irish-golf-guide","url":item["secondary_source"],"field":"coverage_time","checked_at":item.get("checked_at")})
   if item.get("event_time_source","").startswith("https://"):
    rows[-1]["sources"].append({"provider":"independent-event-time","url":item["event_time_source"],"field":"live_event_time_reference","checked_at":item.get("checked_at")})
  except (KeyError,ValueError,TypeError):continue
 return rows

def curated_fixtures(days):
 """Load dated, source-attributed verified fixtures; never invent future matches."""
 rows=[]
 for filename in ("verified-fixtures.json","snooker-verified-fixtures.json","gaa-verified-fixtures.json"):
  path=ROOT/"data"/filename
  if path.exists():rows.extend(json.loads(path.read_text()))
 result=[];issues=[]
 for row in rows:
  try:
   start=dt.datetime.fromisoformat(row["start"].replace("Z","+00:00"))
   if start.tzinfo is None: raise ValueError("Missing timezone")
   if start.astimezone(TZ).date() not in days: continue
   if not row.get("start_source","").startswith("https://"): raise ValueError("Missing source")
   entry=dict(row)
   entry.setdefault("category","rugby")
   entry.setdefault("sport","Rugby")
   entry.setdefault("detail","")
   entry.setdefault("channel","")
   entry["start"]=start.isoformat()
   entry["start_time"]=start.isoformat()
   entry["verification"]="estimated" if entry.get("estimated_start") else ("cross-referenced" if independent_start_evidence(entry) else "official-schedule")
   entry.setdefault("sources",[{"provider":"verified-schedule","url":entry["start_source"],"field":"start_time"}])
   result.append(entry)
  except (KeyError,ValueError,TypeError,AttributeError) as exc:
   issues.append({"record":str(row)[:100],"reason":str(exc)})
 return result,issues

def merge_curated(events, curated, now=None):
 """Curated fixture takes precedence; remove same-day duplicate provider entries."""
 for row in curated:
  matches=[e for e in events if same_match(row,e) and e.get("competition")==row.get("competition")]
  if len(matches)==1:
   attach_score(row,matches[0],now or dt.datetime.now(dt.timezone.utc))
   events.remove(matches[0])
  elif len(matches)>1 and row.get("category","").startswith("rugby") and independent_start_evidence(row):
   # An independently dated fixture can resolve multiple primary aliases
   # only if at least one exactly agrees with both time and home/away, and
   # no candidate has a contradictory final or cancellation.
   exact=[e for e in matches if score_kickoff(e)==score_kickoff(row) and score_names(e)==score_names(row)]
   finals=[];unsafe=any(score_stop.search(str(e.get("match_status",""))) for e in matches)
   for e in [row]+matches:
    if not e.get("completed"):continue
    values=score_values(e.get("result"),e.get("category"))
    if not values:unsafe=True;continue
    if score_names(e)!=score_names(row):values=values[::-1]
    finals.append((values,e))
   if exact and not unsafe and len({v for v,_ in finals})<=1:
    if finals:attach_score(row,finals[0][1],now or dt.datetime.now(dt.timezone.utc))
    for e in matches:events.remove(e)
  events.append(row)

def independent_start_evidence(event):
 """Two distinct providers and hosts for the START field, not two TV links."""
 if event.get("estimated_start") or event.get("time_conflict") or event.get("time_tbc"):return False
 pairs=set()
 for source in event.get("sources",[]):
  if source.get("field") not in ("start_time","session_start"):continue
  host=(urlparse(source.get("url") or "").hostname or "").removeprefix("www.")
  provider=source.get("provider")
  if host and provider:pairs.add((provider,host))
 return any(a[0]!=b[0] and a[1]!=b[1] for a in pairs for b in pairs)

def expected_reference():
 path=ROOT/"data"/"expected-fixtures.json"
 if not path.exists():return {}
 return json.loads(path.read_text())

def _inventory_name(event):
 category=event.get("category")
 if category.startswith("soccer-"):
  return tuple(_fixture_parts(event)) or (norm(event.get("name","")),)
 if category=="football-nfl":
  return tuple(sorted(_nfl_pair(event.get("name","")))) or (norm(event.get("name","")),)
 if category.startswith("rugby"):
  return tuple(sorted(score_names(event))) or (norm(event.get("name","")),)
 return (norm(event.get("name","")),)

def audit_expected(events, days, reference):
 """Check known independently enumerated windows. No denominator for unchecked dates."""
 dayset=set(days);reports=[]
 by_key=defaultdict(list)
 for event in events:
  try:
   date=dt.datetime.fromisoformat(event["start"]).astimezone(TZ).date()
   by_key[(event.get("category"),date,_inventory_name(event))].append(event)
  except (KeyError,ValueError,TypeError):continue
 for group in reference.get("groups",[]):
  missing=[];mismatches=[];ambiguous=[];matched=0;exact=0;estimated=0;expected=0
  category=group["category"]
  start=dt.date.fromisoformat(group["window_start"]);end=dt.date.fromisoformat(group["window_end"])
  covered=sorted(dayset.intersection(start+dt.timedelta(days=i) for i in range((end-start).days+1)))
  if not covered:continue
  for row in group["events"]:
   when=dt.datetime.fromisoformat(row["start"].replace("Z","+00:00"))
   if when.tzinfo is None:raise ValueError("Naive independent fixture time")
   day=when.astimezone(TZ).date()
   if day not in covered:continue
   expected+=1
   key=(category,day,_inventory_name({"category":category,"name":row["name"]}))
   found=by_key.get(key,[])
   if not found:missing.append(row);continue
   if len(found)!=1:ambiguous.append(row);continue
   matched+=1
   event=found[0]
   value=event.get("start_time")
   if category.startswith("rugby") and score_names(event)!=score_names({"category":category,"name":row["name"]}):
    mismatches.append({"name":row["name"],"expected":row["start"],"actual":value,"reason":"Home/away order disagreement"})
    continue
   if row.get("estimated_start"):
    # A match order and estimated slot are not an independently verified kickoff.
    if (event.get("estimated_start") is True and event.get("match_order")==row.get("match_order")
        and event.get("session_start")==row.get("session_start") and value
        and dt.datetime.fromisoformat(value.replace("Z","+00:00"))==when):
     estimated+=1
    else:mismatches.append({"name":row["name"],"expected":row["start"],"actual":value,"reason":"Estimated slot, session or match order mismatch"})
    continue
   if value and not event.get("estimated_start") and dt.datetime.fromisoformat(value.replace("Z","+00:00"))==when:
    exact+=1
    event=found[0]
    if event.get("verification")=="single-source" and group.get("source","").startswith("https://"):
     event.setdefault("sources",[]).append({"provider":"independent-inventory-"+group["id"],"url":group["source"],"field":"start_time","checked_at":group["checked_at"]})
     if independent_start_evidence(event):event["verification"]="cross-referenced"
   else:mismatches.append({"name":row["name"],"expected":row["start"],"actual":value})
  reports.append({"group":group["id"],"category":category,"competition":group["competition"],"source":group["source"],"checked_at":group["checked_at"],"covered_dates":[str(d) for d in covered],"expected":expected,"matched":matched,"exact_start_times":exact,"matched_estimated_slots":estimated,"recall_pct":round(100*matched/expected,1) if expected else None,"missing":missing,"time_mismatches":mismatches,"ambiguous":ambiguous})
 return reports

def mark_pending_kickoffs(events, reference):
 """Retain the fixture but suppress a dated, externally verified placeholder time."""
 pending={row["id"]:row for row in reference.get("pending_kickoffs",[])}
 marked=[]
 for event in events:
  row=pending.get(event.get("id"))
  if not row or event.get("category")!=row["category"] or event.get("completed"):continue
  when=event.get("start_time") or event.get("start")
  if not when or dt.datetime.fromisoformat(when.replace("Z","+00:00"))!=dt.datetime.fromisoformat(row["placeholder"]):continue
  event["start_time"]=None
  event["time_tbc"]=True
  event["verification"]="pending-kickoff"
  event["data_warning"]=row["reason"]
  event.setdefault("sources",[]).append({"provider":"nfl-official","url":row["source"],"field":"pending_kickoff"})
  marked.append(event["id"])
 return marked

def validate_inventory(events, curated, days):
 """Detect omitted fixtures and coverage gaps without treating empty feeds as proof of no games."""
 by_id={e.get("id"):e for e in events}
 missing=[r["id"] for r in curated if r["id"] not in by_id]
 missing_channels=[r["id"] for r in curated if r.get("channel") and not by_id.get(r["id"],{}).get("channel")]
 rugby_days={str(day):{"total":0,"with_tv":0,"without_tv":0} for day in days}
 for e in events:
  if e.get("sport")!="Rugby": continue
  try: day=str(dt.datetime.fromisoformat(e["start"]).astimezone(TZ).date())
  except (ValueError,TypeError,KeyError): continue
  if day not in rugby_days: continue
  rugby_days[day]["total"]+=1
  rugby_days[day]["with_tv" if e.get("channel") else "without_tv"]+=1
 return {"missing_curated":missing,"missing_curated_channels":missing_channels,
         "rugby_by_day":rugby_days,
         "no_rugby_dates":[d for d,v in rugby_days.items() if v["total"]==0]}

def validate_output(events):
 """Reject malformed events and duplicate IDs before overwriting published data."""
 seen=set()
 for event in events:
  identifier=event.get("id")
  if not identifier or identifier in seen: raise ValueError("Missing/duplicate fixture ID: "+str(identifier))
  seen.add(identifier)
  if not event.get("name") or not event.get("category"): raise ValueError("Incomplete fixture "+identifier)
  if not event.get("start_time") and not event.get("coverage_time") and not (event.get("time_tbc") and event.get("category") in ("football-nfl","darts") and event.get("data_warning")):
   raise ValueError("No usable time for "+identifier)
  value=event.get("start_time") or event.get("coverage_time") or event.get("start")
  if dt.datetime.fromisoformat(value.replace("Z","+00:00")).tzinfo is None:
   raise ValueError("Naive time for "+identifier)

def preserve_failed_source_fixtures(events, health, days):
 """Retain previously published future fixtures and completed scores on failed dates.

 A source omission/outage is not a cancellation or a correction. Keep known
 fixtures and confirmed finals in the collection window, including unresolved past games.
 Never replace freshly retrieved records.
 """
 failed={(h["source"],h["date"]) for h in health if h["status"]=="error"}
 checked={(h["source"],h["date"]) for h in health}
 previous=ROOT/"data"/"events.json"
 if not previous.exists(): return []
 try:
  rows=json.loads(previous.read_text()).get("events",[])
 except (ValueError,OSError,TypeError):
  return []
 known={e.get("id") for e in events}
 now=dt.datetime.now(dt.timezone.utc)
 carried=[]
 for row in rows:
  if row.get("id") in known or row.get("category") not in LEAGUES: continue
  start=row.get("start_time") or row.get("start")
  try:
   instant=dt.datetime.fromisoformat(start.replace("Z","+00:00"))
   if instant.tzinfo is None: continue
   # Keep published unresolved matches in the rolling results window for recovery; never infer a score.
  except (ValueError,AttributeError,TypeError): continue
  # Match both the ESPN query date and Irish-local day; NFL can cross midnight.
  local_day=instant.astimezone(TZ).date()
  if local_day not in days: continue
  query_days={str(local_day)}
  if row.get("category")=="football-nfl":
   query_days.add(str(instant.astimezone(ZoneInfo("America/New_York")).date()))
  if not any((row["category"],d) in checked for d in query_days): continue
  if any(same_match(row,e) for e in events): continue
  copy=dict(row)
  copy["data_warning"]="Retained from last successful refresh; fixture omitted or source request failed"
  copy.setdefault("previous_verification",row.get("verification"))
  copy["verification"]="stale-source-fallback"
  events.append(copy)
  known.add(copy["id"])
  carried.append(copy["id"])
 return carried

def update_source_reliability(health, today, previous=None):
 """Track calendar-day availability, not consecutive individual requests.

 A day with any successful response is not a full-day failure; empty 2xx
 responses are not proof of fixture completeness. Missing days break a streak.
 Ten consecutive fully failed days flag a retirement candidate, not an
 automatic deletion of a competition or source.
 """
 previous=previous or {}
 groups=defaultdict(list)
 for row in health: groups[row["source"]].append(row)
 records={}
 cutoff=today-dt.timedelta(days=29)
 for source, rows in groups.items():
  history={}
  for day in previous.get(source,{}).get("daily",[]):
   try:
    date=dt.date.fromisoformat(day["date"])
    if cutoff<=date<=today: history[date]=dict(day)
   except (ValueError,TypeError,KeyError): continue
  current=history.get(today,{"date":str(today),"requests":0,"errors":0,"nonempty_responses":0})
  current["requests"]+=len(rows)
  current["errors"]+=sum(r["status"]=="error" for r in rows)
  current["nonempty_responses"]+=sum(r["status"]=="ok" and r.get("count",0)>0 for r in rows)
  if current["errors"]==current["requests"]: current["status"]="failed"
  elif current["errors"]: current["status"]="partial"
  elif current["nonempty_responses"]: current["status"]="available"
  else: current["status"]="empty"
  history[today]=current
  streak=0; cursor=today
  while history.get(cursor,{}).get("status")=="failed":
   streak+=1; cursor-=dt.timedelta(days=1)
  records[source]={"daily":[history[k] for k in sorted(history)],
                   "consecutive_failed_days":streak,
                   "retirement_candidate":streak>=10}
 return records

def load_source_reliability():
 try:
  previous=json.loads((ROOT/"data"/"source-health.json").read_text())
  return previous.get("source_reliability",{})
 except (OSError,ValueError,TypeError,AttributeError): return {}

def main():
 days=collection_days()
 jobs=[(cat,day) for cat in LEAGUES for day in days if cat not in {"rugby-autumn","rugby-nations"} and not cat.startswith(("golf-","racing-"))]
 # Earliest Irish Monday can contain a Sunday-night US kickoff.
 jobs.append(("football-nfl",days[0]-dt.timedelta(days=1)))
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  batches=list(pool.map(fetch_one,jobs))
 events=list({e["id"]:e for batch,_ in batches for e in batch}.values())
 f1,official_issues=official_f1_sessions(days)
 events.extend(f1)
 golf_coverage=verified_golf_coverage(days)
 events.extend(golf_coverage)
 curated,curated_issues=curated_fixtures(days)
 merge_curated(events,curated)
 health=[h for _,h in batches]
 source_reliability=update_source_reliability(health,dt.datetime.now(TZ).date(),load_source_reliability())
 if not any(x["status"]=="ok" for x in health):
  raise SystemExit("All sources failed; preserving previously published fixtures")
 carried=preserve_failed_source_fixtures(events,health,days)
 events=list({e["id"]:e for e in events}.values())  # ESPN US/Irish date overlap must not duplicate events
 try: previous=json.loads((ROOT/"data"/"events.json").read_text()).get("events",[])
 except (OSError,ValueError,TypeError):previous=[]
 retained_scores=retain_final_scores(events,previous,days)
 gaa_schedule.reconcile(events,dt.datetime.now(dt.timezone.utc),days,previous)
 snooker_schedule.reconcile(events,dt.datetime.now(dt.timezone.utc),days,previous)
 attach_verified_overtime(events)
 tv=attach_tv(events,days)
 premier_league_tv_health=attach_premier_league_tv(events,days)
 championship_tv_health=attach_championship_tv(events,days)
 broadcaster_tv_health=attach_broadcaster_tv(events)
 nfl_tv_health=attach_nfl_tv(events)
 events.extend(tv)
 gaa_crest_health=attach_gaa_crests(events)
 unique={e["id"]:e for e in events}
 events=sorted(unique.values(),key=lambda e:e.get("start_time") or e.get("coverage_time") or e["start"])
 reference=expected_reference()
 pending=mark_pending_kickoffs(events,reference)
 draw=load_draw()
 knockout_fixtures.reconcile(events,draw,dt.datetime.now(dt.timezone.utc))
 darts_results_count=apply_darts_results(events,draw)
 validate_output(events)
 inventory=validate_inventory(events,curated,days)
 expected_reports=audit_expected(events,days,reference)
 inventory["independent_expected_groups"]=expected_reports
 inventory["validation_status"]="degraded" if any(r["missing"] or r["time_mismatches"] or r["ambiguous"] for r in expected_reports) else "checked-windows-pass"
 inventory["pending_kickoff_ids"]=pending
 inventory["tv_conflicts"]=[r for r in reference.get("tv_conflicts",[]) if dt.date.fromisoformat(r["date"]) in days]
 inventory["tv_resolved_conflicts"]=[r for r in reference.get("tv_resolved_conflicts",[]) if dt.date.fromisoformat(r["date"]) in days]
 if inventory["missing_curated"] or inventory["missing_curated_channels"]:
  raise SystemExit("Curated fixtures or broadcasters lost; refusing to overwrite published feed: "+str(inventory))
 counts=dict(Counter(e["category"] for e in events))
 now=dt.datetime.now(dt.timezone.utc).isoformat()
 audit={"updated":now,"collection_dates":[str(d) for d in days],
  "total_events":len(events),"by_category":counts,
  "failed_sources":dict(Counter(h["source"] for h in health if h["status"]=="error")),
  "failed_source_dates":[{"source":h["source"],"date":h["date"],"message":h.get("message","")} for h in health if h["status"]=="error"],
  "carried_forward_fixtures":carried,
  "retained_final_scores":retained_scores,
  "source_reliability":source_reliability,
  "retirement_candidates":[name for name,record in source_reliability.items() if record["retirement_candidate"]],
  "gaa_crest_source":gaa_crest_health,
  "source_requests":health,"successful_requests":sum(x["status"]=="ok" for x in health),
  "failed_requests":sum(x["status"]=="error" for x in health),
  "empty_successful_requests":sum(x["status"]=="ok" and not x["count"] for x in health),
  "timestamped_start_times":sum(bool(e.get("start_time")) for e in events),
  "verified_start_times":sum(bool(e.get("start_time")) and e.get("verification") in ("cross-referenced","official-schedule") for e in events),
  "coverage_only":sum(not e.get("start_time") and bool(e.get("coverage_time")) for e in events),
  "pending_kickoffs":len(pending),
  "estimated_match_starts":sum(e.get("estimated_start") is True for e in events),
  "darts_verified_results_attached":darts_results_count,
  "darts_sessions_awaiting_order_of_play":[{"name":e["name"],"start":e["start"]} for e in events if e.get("category")=="darts" and e.get("session")],
  "cross_referenced":sum(e.get("verification")=="cross-referenced" for e in events),
  "official_schedule_issues":official_issues+curated_issues,
  "curated_fixtures":len(curated),
  "inventory":inventory,
  "tv_confirmed":sum(bool(e.get("channel")) for e in events),
  "nfl_tv_source":nfl_tv_health,
  "premier_league_tv_source":premier_league_tv_health,
  "championship_tv_source":championship_tv_health,
  "broadcaster_tv_source":broadcaster_tv_health,
  "tv_unconfirmed":sum(not e.get("channel") for e in events),
  "f1_official_sessions":len(f1),
  "golf_verified_coverage_sessions":len(golf_coverage),
  "unverified_start_times":sum(e.get("verification")=="single-source" for e in events),
  "conflicts":[{"id":e["id"],"name":e["name"],"times":e["time_conflict"]} for e in events if e.get("time_conflict")],
  "limitations":["Empty API results do not prove no events are scheduled.",
  "ESPN endpoints are unofficial; successful HTTP responses may omit competitions.",
  "F1 sessions are included only when independently listed in the curated official Formula 1 timetable; ESPN meeting dates are rejected.",
  "Official F1 timetable must be refreshed as each new Grand Prix approaches.",
  "Single-source ESPN fixture times are provisional, not independently confirmed.",
  "NFL Sky Sports broadcast selections are refreshed from the dated weekly Sky guide with verified fallback records; unlisted games are not assumed to be on Sky.",
  "Coverage is measured only for dated independent inventory windows; all other competition/date coverage is unknown.",
  "Darts individual match starts are estimates unless explicitly confirmed; sessions without announced order of play remain placeholders.",
  "TV channels are only confirmed when supplied by a verified, dated source; blank means unconfirmed, not unavailable."]}
 out=ROOT/"data";out.mkdir(exist_ok=True)
 (out/"events.json").write_text(json.dumps({"updated":now,"events":events},indent=2)+"\n")
 (out/"source-health.json").write_text(json.dumps(audit,indent=2)+"\n")
 for report in expected_reports:
  if report["missing"] or report["time_mismatches"] or report["ambiguous"]:
   print("::warning::Independent inventory gap: %s (%d/%d matched, %d exact kickoff)" % (report["group"],report["matched"],report["expected"],report["exact_start_times"]))
 if audit["failed_requests"]:
  print("::warning::Fixture retrieval degraded: %d/%d source requests failed; %d fixtures/results retained from previous data" % (audit["failed_requests"],len(health),len(carried)))
  for source,count in sorted(audit["failed_sources"].items(),key=lambda item:-item[1]):
   print("::warning::%s: %d failed requests" % (source,count))
 for name,record in source_reliability.items():
  if record["retirement_candidate"]: print("::warning::Review source %s: %d consecutive fully failed days; retain until replacement or validated retirement" % (name,record["consecutive_failed_days"]))
 print("Fixtures",len(events),"verified starts",audit["verified_start_times"],
       "coverage only",audit["coverage_only"],"failed requests",audit["failed_requests"])
if __name__=="__main__":main()
