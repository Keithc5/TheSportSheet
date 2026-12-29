"""Read the PDC's official session order conservatively, with cached last-good data.
The official page may be client-rendered; an unsuccessful parse is not an empty schedule.
"""
import datetime as dt
import email.utils
import hashlib
import json
import re
import urllib.request
import urllib.error
import urllib.robotparser
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin
import fetch_competitions as competitions
import knockout_fixtures as knockout
from rugby_fallback import Text, UA
from score_merge import timestamp
ROOT=Path(__file__).resolve().parent
STATE=ROOT/"sources/pdc-order-state.json"
MONTH={"December":12,"January":1}
VENUE="https://www.alexandrapalace.com/blog/all-you-need-to-know-world-darts-championship/"
# Dated, manually discovered official article; never construct unpublished URLs.
# The static tournament tab may return only a JavaScript shell.
PDC_ARTICLES={
    "2026-12-29":"https://www.pdc.tv/news/2026/december/29/2026-27-paddy-power-world-darts-championship---day-16-latest/",
}
# Separate public match-centre schedule, discovered directly in the public
# official index. Only try if the main official tab is unparsed, not denied.
MATCH_CENTRE="https://matchcentre.pdc.tv/tournaments/paddy-power-world-darts-championship"
PDC_NEWS="https://www.pdc.tv/news/"
CURATED=ROOT/"data/pdc-verified-order.json"
PARSER_VERSION=7
ROUND_LABELS={"round three":3,"round four":4,"quarter finals":5,"semi finals":6,"final":7}

def official_source(url):
    return url in (knockout.PDC,MATCH_CENTRE) or article_date(url) is not None

def article_date(url):
    """Only public canonical daily reports for this tournament, not arbitrary URLs."""
    parsed=urlsplit(str(url or ""))
    if parsed.scheme!="https" or parsed.netloc!="www.pdc.tv" or parsed.query or parsed.fragment:return None
    match=re.fullmatch(r"/news/(2026|2027)/(december|january)/(\d{1,2})/2026-27-paddy-power-world-darts-championship-+day-\d{1,2}-latest/?",parsed.path)
    if not match:return None
    try:day=dt.date(int(match[1]),MONTH[match[2].title()],int(match[3]))
    except ValueError:return None
    return day.isoformat() if dt.date(2026,12,27)<=day<=dt.date(2027,1,3) else None

class ArticleLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.links=set()
    def handle_starttag(self,tag,attrs):
        if tag!="a":return
        href=dict(attrs).get("href")
        if not href:return
        url=urljoin(PDC_NEWS,href)
        if article_date(url):self.links.add(url.rstrip("/")+"/")

def discover_articles(html,day):
    parser=ArticleLinks();parser.feed(html)
    links=sorted(x for x in parser.links if article_date(x)==day)
    # A conflicting set of reports is never resolved by guesswork.
    return links if len(links)==1 else []


def rounds_for(day):
    if day.month==12:
        return (3,4) if day.day==29 else (3,) if day.day<29 else (4,)
    return (5,) if day.day==1 else (6,) if day.day==2 else (7,)
class VenueTable(HTMLParser):
    """Only dated table rows; no guesses from prose or a draw listing."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=="tr":self.row=[];self.cell=None
        elif tag in ("td","th") and self.row is not None:self.cell=[]
        elif tag=="br" and self.cell is not None:self.cell.append(" ")
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ("td","th") and self.cell is not None and self.row is not None:
            self.row.append(" ".join(" ".join(self.cell).split()));self.cell=None
        elif tag=="tr" and self.row is not None:
            self.rows.append(self.row);self.row=None;self.cell=None
def parse_venue(html,draw):
    if draw.get("season")!="2026/27":return []
    names={}
    for rnd,matches in enumerate(competitions.advance(draw,draw["results"])):
        for slot,(players,winner) in enumerate(matches,1):
            if all(players):names[competitions.pair_key(players)]=(rnd+1,slot,players)
    parser=VenueTable();parser.feed(html);sessions={}
    for cells in parser.rows:
        if len(cells)!=3:continue
        date=re.fullmatch(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) (\d{1,2}) (December|January) (2026|2027)",cells[0],re.I)
        clock=re.fullmatch(r"(\d{1,2})(?:[.:](\d{2}))?\s*(am|pm)",cells[1],re.I)
        if not date or not clock:continue
        try:
            day=dt.date(int(date[3]),MONTH[date[2].title()],int(date[1]))
            if not dt.date(2026,12,27)<=day<=dt.date(2027,1,2):continue
            hour=int(clock[1]);minute=int(clock[2] or 0)
            if not 1<=hour<=12 or minute>=60:continue
            when=dt.datetime.combine(day,dt.time(hour%12+(12 if clock[3].lower()=="pm" else 0),minute),dt.timezone.utc)
        except ValueError:continue
        expected=3 if day.month==12 else 2
        pairs=cells[2].split("/")
        if len(pairs)!=expected:continue
        matches=[]
        for pair in pairs:
            pair=re.sub(r"\(\d{1,2}\)\s*","",pair).strip()
            parts=re.split(r"\s+v(?:s\.?)?\s+",pair,flags=re.I)
            key=competitions.pair_key(parts) if len(parts)==2 else None
            if key is None or key not in names:break
            rnd,slot,players=names[key]
            allowed=rounds_for(day)
            if rnd not in allowed:break
            matches.append((key,rnd,slot,players))
        if len(matches)!=expected or len({m[0] for m in matches})!=expected:continue
        # A conflicting duplicate row is not a verified session.
        sessions.setdefault(when,[]).append(matches)
    out=[]
    for when,variants in sessions.items():
        if len(variants)!=1:continue
        rows=variants[0]
        for n,(_,rnd,slot,players) in enumerate(rows,1):
            start=when+dt.timedelta(minutes=15+90*(n-1))
            out.append({"players":players,"round":rnd,"slot":slot,"session_start":when.isoformat(),
                        "match_order":n,"session_match_count":len(rows),"start":start.isoformat(),"source":VENUE})
    # Reject duplicate pairings across sessions, not just within a row.
    keys=[competitions.pair_key(r["players"]) for r in out]
    bad_sessions={r["session_start"] for r in out if keys.count(competitions.pair_key(r["players"]))>1}
    return [r for r in out if r["session_start"] not in bad_sessions]
def download(url):
    host=urlsplit(url)
    robot=urllib.robotparser.RobotFileParser(f"{host.scheme}://{host.netloc}/robots.txt")
    with urllib.request.urlopen(urllib.request.Request(robot.url,headers={"User-Agent":UA}),timeout=10) as r:
        robot.parse(r.read(300000).decode("utf-8").splitlines())
    if not robot.can_fetch(UA,url):raise PermissionError("robots denied schedule")
    if robot.crawl_delay(UA) or robot.request_rate(UA):raise PermissionError("source requires explicit crawl pacing; not enabled")
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":UA}),timeout=12) as r:
        if urlsplit(r.geturl()).hostname!=host.hostname:raise PermissionError("unexpected schedule redirect host")
        raw=r.read(3_000_001)
    if len(raw)>3_000_000:raise ValueError("schedule response oversized")
    return raw.decode("utf-8",errors="replace")
def parse(text,draw):
    if draw.get("season")!="2026/27":return []
    names={}
    for rnd,matches in enumerate(competitions.advance(draw,draw["results"])):
        for slot,(players,winner) in enumerate(matches,1):
            if all(players):names[competitions.pair_key(players)]=(rnd+1,slot,players)
    # Flatten visible DOM whitespace: the PDC may split a date, session,
    # round label and even the separator between names across elements.
    flat=" ".join(text.split())
    date_pattern=r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(December|January)\s+(\d{1,2})\b"
    session_pattern=r"\b(Afternoon|Evening)\s+Session\s*\(\s*(\d{1,2}):?(\d{2})\s*GMT\s*\)"
    block_pattern=r"\b(Round\s+(?:Three|Four)|Quarter[- ]Finals|Semi[- ]Finals|Final)\s*[x×]\s*(\d)\b"
    groups={}
    dates=list(re.finditer(date_pattern,flat,re.I))
    for k,date in enumerate(dates):
        month=MONTH[date[1].title()]
        try:day=dt.date(2026 if month==12 else 2027,month,int(date[2]))
        except ValueError:continue
        if not dt.date(2026,12,27)<=day<=dt.date(2027,1,3):continue
        section=flat[date.end():dates[k+1].start() if k+1<len(dates) else len(flat)]
        # Late rounds have a single session time on the date heading itself,
        # e.g. Saturday January 2 (1930 GMT), rather than "Evening Session".
        if day.month==1 and day.day in (2,3):
            special=re.match(r"\s*\(\s*(\d{1,2}):?(\d{2})\s*GMT\s*\)\s*(Semi[- ]Finals|Final)\b",section,re.I)
            if special:
                label=special[3].lower().replace("-"," ")
                expected_label="semi finals" if day.day==2 else "final"
                if label==expected_label:
                    count=2 if day.day==2 else 1
                    # The count follows the published knockout format; both
                    # exact bracket pairings must still be explicitly named.
                    tail=section[special.end():]
                    published_count=re.match(r"^\s*[x×]\s*(\d)\b",tail,re.I)
                    if published_count:
                        if int(published_count[1])!=count:continue
                        tail=tail[published_count.end():]
                    section=f"Evening Session ({special[1]}:{special[2]} GMT) {special[3]} x{count} "+tail
        sessions=list(re.finditer(session_pattern,section,re.I))
        for n,sm in enumerate(sessions):
            h,m=int(sm[2]),int(sm[3])
            if not (0<=h<24 and 0<=m<60):continue
            session=f"{day}T{h:02}:{m:02}:00+00:00"
            body=section[sm.end():sessions[n+1].start() if n+1<len(sessions) else len(section)]
            body=re.split(r"\b(?:Draw Bracket|Prize Money|Ticket Information|Tournament Format)\b",body,maxsplit=1,flags=re.I)[0]
            blocks=list(re.finditer(block_pattern,body,re.I))
            rows=[];valid=True
            for i,block in enumerate(blocks):
                label=" ".join(block[1].lower().replace("-"," ").split())
                rnd=ROUND_LABELS[label]; count=int(block[2])
                if rnd not in rounds_for(day) or not 1<=count<=4:
                    valid=False;break
                part=body[block.end():blocks[i+1].start() if i+1<len(blocks) else len(body)]
                matches=[]
                for key,info in names.items():
                    a,b=(re.escape(player) for player in info[2])
                    sep=r"\s+(?:v(?:s\.?)?|\d{1,2}\s*[-–]\s*\d{1,2})\s+"
                    hits=list(re.finditer(rf"(?<!\w)(?:{a}{sep}{b}|{b}{sep}{a})(?!\w)",part,re.I))
                    if hits and (len(hits)!=1 or info[0]!=rnd):
                        valid=False;break
                    if hits:matches.append((hits[0].start(),key,info))
                if not valid or len(matches)!=count:
                    valid=False;break
                rows.extend((key,info) for _,key,info in sorted(matches))
            if valid and 1<=len(rows)<=4 and len({key for key,_ in rows})==len(rows):
                groups.setdefault(session,[]).append(rows)
    # Identical repeated DOM copies are harmless; contradictory copies or
    # pairings listed in two different sessions invalidate both sessions.
    out=[]
    for session,variants in groups.items():
        rows=variants[0]
        if any(other!=rows for other in variants[1:]):continue
        for n,(_, (rnd,slot,players)) in enumerate(rows,1):
            start=dt.datetime.fromisoformat(session)+dt.timedelta(minutes=15+90*(n-1))
            out.append({"players":players,"round":rnd,"slot":slot,"session_start":session,"match_order":n,
                        "session_match_count":len(rows),"start":start.isoformat()})
    keys=[competitions.pair_key(r["players"]) for r in out]
    bad_sessions={r["session_start"] for r in out if keys.count(competitions.pair_key(r["players"]))>1}
    return [r for r in out if r["session_start"] not in bad_sessions]

def attempt_order(url,draw,now,previous,parser_func):
    """Bound retries; an access denial is not permission to try another URL."""
    retry=timestamp(previous.get("next_attempt"))
    if retry and now<retry:return [],previous
    try:
        rows=parser_func(download(url),draw)
        return rows,{"status":"ok" if rows else "empty-or-unparsed","rows":len(rows),
                     "source":url,"checked_at":now.isoformat()}
    except Exception as exc:
        delayed=isinstance(exc,PermissionError) or (isinstance(exc,urllib.error.HTTPError) and exc.code in (401,403,404,410,429,451))
        delay=dt.timedelta(hours=24 if delayed else 1)
        if isinstance(exc,urllib.error.HTTPError) and exc.headers:
            value=exc.headers.get("Retry-After")
            if value:
                try:delay=max(delay,dt.timedelta(seconds=int(value)))
                except (ValueError,TypeError,OverflowError):
                    try:delay=max(delay,email.utils.parsedate_to_datetime(value)-now)
                    except (ValueError,TypeError,OverflowError):pass
        record={"status":"error","message":str(exc)[:180],"source":url,"checked_at":now.isoformat(),
                "next_attempt":(now+delay).isoformat()}
        if delayed:record["blocked"]=True
        return [],record

def parse_html(html,draw):
    parser=Text();parser.feed(html)
    visible="".join(parser.parts)
    if not re.search(r"2026\s*[/–-]\s*(?:20)?27",visible):return []
    return parse(visible,draw)

def merge_session_rows(primary,other):
    """Never blend an incomplete or conflicting session with another source."""
    sessions={r["session_start"] for r in primary}
    pairs={competitions.pair_key(r["players"]) for r in primary}
    blocked={r["session_start"] for r in other if r["session_start"] in sessions or competitions.pair_key(r["players"]) in pairs}
    return primary+[r for r in other if r["session_start"] not in blocked]

def curated_source(url,day):
    if url==knockout.PDC:return True
    parsed=urlsplit(str(url or ""))
    if parsed.scheme!="https" or parsed.netloc!="www.pdc.tv" or parsed.query or parsed.fragment:return False
    match=re.fullmatch(r"/news/(2026|2027)/(december|january)/(\d{1,2})/[a-zA-Z0-9-]+/?",parsed.path)
    if not match:return False
    try:published=dt.date(int(match[1]),MONTH[match[2].title()],int(match[3]))
    except ValueError:return False
    return dt.timedelta(0)<=day-published<=dt.timedelta(days=2)

def read_curated(draw,now):
    """Independently verified official facts, explicitly not a live parser result.

    Accept all and only the bracket-validated names in a complete official
    session. A reviewer/monitor supplies sources, not arbitrary kickoff times.
    """
    try:raw=CURATED.read_bytes()
    except OSError:return [],None
    digest=hashlib.sha256(raw).hexdigest()
    try:
        document=json.loads(raw)
        if document.get("season")!=draw.get("season") or draw.get("season")!="2026/27":return [],digest
        sessions=document["sessions"]
        if not isinstance(sessions,list):return [],digest
    except (ValueError,TypeError,KeyError,AttributeError):return [],digest
    names={}
    for rnd,matches in enumerate(competitions.advance(draw,draw["results"]),1):
        for slot,(players,_) in enumerate(matches,1):
            if all(players):names[competitions.pair_key(players)]=(rnd,slot,players)
    out=[];seen=set();pairs=set()
    for session in sessions:
        try:
            when=timestamp(session["session_start"]);checked=timestamp(session["checked_at"]);url=session["source"]
            if not when or not checked or checked>now or when.utcoffset()!=dt.timedelta(0) or when.second or when.microsecond:return [],digest
            day=when.date();hour=when.strftime("%H:%M")
            if not dt.date(2026,12,27)<=day<=dt.date(2027,1,3):return [],digest
            if not curated_source(url,day):return [],digest
            if day.month==12:
                if hour not in ("12:30","19:00"):return [],digest
                rounds=[3,3,3] if day.day<29 or (day.day==29 and hour=="12:30") else [3,4,4] if day.day==29 else [4,4,4]
            elif day.day==1 and hour in ("12:30","19:00"):rounds=[5,5]
            elif day.day==2 and hour=="19:30":rounds=[6,6]
            elif day.day==3 and hour=="20:00":rounds=[7]
            else:return [],digest
            matches=session["matches"]
            if when in seen or not isinstance(matches,list) or [m["round"] for m in matches]!=rounds:return [],digest
            seen.add(when)
            for index,m in enumerate(matches,1):
                players=m["players"]
                if not isinstance(players,list) or len(players)!=2 or not all(isinstance(p,str) for p in players):return [],digest
                key=competitions.pair_key(players)
                if key in pairs or key not in names or names[key][0]!=m["round"]:return [],digest
                pairs.add(key);rnd,slot,players=names[key]
                start=when+dt.timedelta(minutes=15+90*(index-1))
                if rnd==7:start=when
                out.append({"players":players,"round":rnd,"slot":slot,"session_start":when.isoformat(),
                            "match_order":index,"session_match_count":len(matches),"start":start.isoformat(),
                            "source":url,"verification_mode":"curated-official","checked_at":checked.isoformat()})
        except (ValueError,KeyError,TypeError,AttributeError):return [],digest
    return out,digest

def fetch_order(draw,now,force=False):
    state=json.loads(STATE.read_text()) if STATE.exists() else {}
    if draw.get("season")!="2026/27":return {"status":"unsupported-season","rows":[]}
    curated,digest=read_curated(draw,now)
    last=timestamp(state.get("last_attempt"))
    if state.get("parser_version")==PARSER_VERSION and state.get("curated_digest")==digest and last and now-last<dt.timedelta(minutes=15 if force else 60):return state
    attempts={};prior=state.get("attempts",{})
    official,attempts["pdc"]=attempt_order(knockout.PDC,draw,now,prior.get("pdc",{}),parse_html)
    official=[{**r,"source":knockout.PDC} for r in official]
    day=now.astimezone(knockout.TZ).date().isoformat()
    article=PDC_ARTICLES.get(day)
    today_sessions={r["session_start"] for r in official if r["session_start"][:10]==day}
    # Discover future daily reports from actual public links, rather than
    # hardcoding each day's slug or constructing unpublished article URLs.
    previous_news=prior.get("pdc_news",{})
    if not article and len(today_sessions)<(1 if day in ("2027-01-02","2027-01-03") else 2) and not attempts["pdc"].get("blocked") and not (prior.get("pdc_article",{}).get("blocked") and timestamp(prior["pdc_article"].get("next_attempt")) and now<timestamp(prior["pdc_article"].get("next_attempt"))):
        remembered=state.get("discovered_articles",{}).get(day)
        if remembered and article_date(remembered)==day:
            article=remembered
        else:
            news_last=timestamp(previous_news.get("checked_at"))
            if not news_last or now-news_last>=dt.timedelta(hours=1):
                links,attempts["pdc_news"]=attempt_order(PDC_NEWS,draw,now,previous_news,
                    lambda html,_:discover_articles(html,day))
                if links:
                    article=links[0];state.setdefault("discovered_articles",{})[day]=article
            else:attempts["pdc_news"]=previous_news
    elif previous_news:attempts["pdc_news"]=previous_news
    # The dated official news article is a fallback for an unparsed/incomplete
    # tournament tab, not a way around an access denial on the same host.
    if article and len(today_sessions)<(1 if day in ("2027-01-02","2027-01-03") else 2) and not attempts["pdc"].get("blocked") and not attempts.get("pdc_news",{}).get("blocked"):
        previous=prior.get("pdc_article",{})
        if previous.get("source")!=article and not previous.get("blocked"):previous={}
        article_last=timestamp(previous.get("checked_at"))
        if not article_last or now-article_last>=dt.timedelta(hours=6 if previous.get("status")=="empty-or-unparsed" else 1):
            extra,attempts["pdc_article"]=attempt_order(article,draw,now,previous,parse_html)
            extra=[{**r,"source":article} for r in extra if r["session_start"][:10]==day]
            official=merge_session_rows(official,extra)
        else:attempts["pdc_article"]=previous
    elif article and "pdc_article" in prior:attempts["pdc_article"]=prior["pdc_article"]
    today_sessions={r["session_start"] for r in official if r["session_start"][:10]==day}
    previous_centre=prior.get("match_centre",{})
    centre_last=timestamp(previous_centre.get("checked_at"))
    if (len(today_sessions)<2 and not attempts["pdc"].get("blocked")
            and not attempts.get("pdc_article",{}).get("blocked")
            and not attempts.get("pdc_news",{}).get("blocked")
            and (not centre_last or now-centre_last>=dt.timedelta(hours=6 if previous_centre.get("status")=="empty-or-unparsed" else 1))):
        extra,attempts["match_centre"]=attempt_order(MATCH_CENTRE,draw,now,previous_centre,parse_html)
        official=merge_session_rows(official,[{**r,"source":MATCH_CENTRE} for r in extra])
    elif previous_centre:attempts["match_centre"]=previous_centre
    venue=[]
    venue_last=timestamp(state.get("venue_last_attempt"))
    if not venue_last or now-venue_last>=dt.timedelta(hours=1):
        venue,attempts["venue"]=attempt_order(VENUE,draw,now,prior.get("venue",{}),parse_venue)
        state["venue_last_attempt"]=now.isoformat()
    else:attempts["venue"]=prior.get("venue",{"status":"not due"})
    # Preserve last-known complete official sessions against later partial
    # venue data; a newly verified official session replaces its previous rows.
    cached=state.get("rows",[])
    known_official=[r for r in cached if official_source(r.get("source",knockout.PDC)) and r.get("verification_mode")!="curated-official"]
    official_all=merge_session_rows(official,known_official)
    retained_curated=[r for r in cached if r.get("verification_mode")=="curated-official"] if not curated else []
    fresh=merge_session_rows(merge_session_rows(official_all,curated or retained_curated),venue)
    cached_venue=[r for r in cached if r.get("source")==VENUE]
    combined=merge_session_rows(fresh,cached_venue)
    if official or venue or curated:
        state.update(rows=combined,status="ok" if official else "verified-curated" if curated else "partial-venue",last_success=now.isoformat())
        state.pop("message",None)
        state["last_successful_sources"]=[name for name,rows_ in (("pdc",official),("curated-official",curated),("venue",venue)) if rows_]
    else:state.update(status="degraded",message="Neither page returned a newly verified complete named session; retaining last-known order")
    state["curated_digest"]=digest;state["curated_rows"]=len(curated);state["curated_current_day_rows"]=sum(r["session_start"][:10]==day for r in curated);state["attempts"]=attempts;state["parser_version"]=PARSER_VERSION;state["last_attempt"]=now.isoformat()
    STATE.write_text(json.dumps(state,indent=2)+"\n")
    return state

def apply(events,draw,state,now):
    if draw.get("season")!="2026/27":return 0
    by_pair={}
    for e in events:
        if e.get("category")=="darts" and e.get("competition")=="PDC World Championship" and not e.get("session"):
            p=re.split(r"\s+(?:vs\.?|v\.?|versus)\s+",e["name"],flags=re.I)
            if len(p)==2:by_pair[competitions.pair_key(p)]=e
    changed=0
    for row in state.get("rows",[]):
        e=by_pair.get(competitions.pair_key(row["players"]))
        if not e or e.get("completed") or (e.get("bracket_round")==7 and not e.get("time_tbc")):continue
        # The current tournament's curated named fixtures and generated rows
        # can both be updated, but never touch an unrelated tournament/season.
        if not e.get("bracket_generated") and not e.get("estimated_start"):continue
        if not str(e.get("start","")).startswith(("2026-12-","2027-01-")):continue
        if not (official_source(row.get("source",knockout.PDC)) or row.get("verification_mode")=="curated-official") and not e.get("bracket_generated"):continue
        fields={k:row[k] for k in ("start","session_start","match_order","session_match_count")}
        fields.update(start_time=row["start"],time_tbc=False,estimated_start=True,verification="estimated",
                      detail=f'{e["detail"].split(" · ")[0]} · Match {row["match_order"]} of {row["session_match_count"]} · Estimated start',
                      start_source=row.get("source",knockout.PDC))
        if any(e.get(k)!=v for k,v in fields.items()):
            e.update(fields);e.pop("data_warning",None)
            evidence={"provider":"pdc-official-curated" if row.get("verification_mode")=="curated-official" else "pdc-official" if official_source(row.get("source",knockout.PDC)) else "alexandra-palace-venue","url":fields["start_source"],"field":"session_order"}
            if evidence not in e.setdefault("sources",[]):e["sources"].append(evidence)
            changed+=1
    return changed
