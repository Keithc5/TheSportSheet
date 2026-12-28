"""Low-volume final-result checks with persistent backoff and HTTP validators.

Only new scores for named, bracket-validated fixtures are retained. Never archive
provider markup, scrape PDC Europe, fetch live scores, or bypass a denial.
"""
import datetime as dt
import email.utils
import json
import urllib.error
import urllib.request
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlsplit
import fetch_competitions as competitions

ROOT = Path(__file__).resolve().parent
STATE = ROOT / 'sources' / 'darts-refresh-state.json'
URL = competitions.DAVES_DRAW
ROBOTS = 'https://dave.sport/robots.txt'
AGENT = 'TheSportSheet/1.1 (+https://github.com/Keithc5/TheSportSheet)'
MIN_INTERVAL = dt.timedelta(minutes=10)
MAX_BACKOFF = dt.timedelta(hours=6)
MAX_RESPONSE = 3_000_000

def timestamp(value):
    try:
        d=dt.datetime.fromisoformat(str(value).replace('Z','+00:00'))
        return d if d.tzinfo else None
    except (ValueError,TypeError):
        return None

def load_state(path=STATE):
    if not path.exists():
        return {}
    value=json.loads(path.read_text())
    if not isinstance(value,dict):
        raise ValueError('Invalid darts refresh state')
    return value

def save_state(state,path=STATE):
    path.write_text(json.dumps(state,indent=2,sort_keys=True)+'\n')

def due(state,now):
    last=timestamp(state.get('last_attempt'))
    retry=timestamp(state.get('next_attempt'))
    return (last is None or now>=last+MIN_INTERVAL) and (retry is None or now>=retry)

def request(url,headers=None):
    req=urllib.request.Request(url,headers={'User-Agent':AGENT,'Accept':'text/html,text/plain;q=0.9',**(headers or {})})
    with urllib.request.urlopen(req,timeout=20) as res:
        if urlsplit(res.geturl()).hostname != urlsplit(url).hostname:
            raise ValueError('Unexpected redirect host')
        raw=res.read(MAX_RESPONSE+1)
        if len(raw)>MAX_RESPONSE:
            raise ValueError('Source response too large')
        return raw.decode('utf-8',errors='replace'),res.headers

def robots_policy(state,now):
    checked=timestamp(state.get('robots_checked_at'))
    if checked and now-checked<dt.timedelta(hours=24):
        return state.get('robots_allowed') is True, int(state.get('robots_delay_seconds',0))
    try:
        body,_=request(ROBOTS)
    except urllib.error.HTTPError as err:
        if err.code not in (404,410):
            raise
        body=''  # no published robots rules
    # A HTML challenge/error page is not a robots policy. Fail closed.
    if '<html' in body.lower() or '<!doctype' in body.lower():
        raise ValueError('Unexpected robots response')
    parser=urllib.robotparser.RobotFileParser()
    parser.parse(body.splitlines())
    allowed=parser.can_fetch(AGENT,URL)
    delay=parser.crawl_delay(AGENT) or 0
    rate=parser.request_rate(AGENT)
    if rate and rate.requests>0:
        delay=max(delay,(rate.seconds+rate.requests-1)//rate.requests)
    state.update(robots_checked_at=now.isoformat(),robots_allowed=allowed,robots_delay_seconds=delay)
    return allowed,delay

def retry_delay(error,failures,now):
    delay=min(MAX_BACKOFF,MIN_INTERVAL*2**min(failures,5))
    if isinstance(error,urllib.error.HTTPError):
        if error.code in (401,403,451):
            delay=max(delay,dt.timedelta(hours=24))
        if error.code==429:
            delay=max(delay,dt.timedelta(hours=1))
        value=error.headers.get('Retry-After') if error.headers else None
        if value:
            try: delay=max(delay,dt.timedelta(seconds=max(0,int(value))))
            except ValueError:
                try: delay=max(delay,email.utils.parsedate_to_datetime(value)-now)
                except (ValueError,TypeError,OverflowError): pass
    return delay

def check(seed,draw,eligible,state,now):
    """Return updated draw/state; never mutate source state on idle/cooldown."""
    if not eligible or not due(state,now):
        return draw,state
    state=dict(state)
    state.update(last_attempt=now.isoformat(),source=URL,status='checking')
    try:
        allowed,delay=robots_policy(state,now)
        if not allowed:
            state.update(status='robots-disallowed',new_finals=0,next_attempt=(now+dt.timedelta(days=1)).isoformat())
            return draw,state
        # The provider's published crawl delay supersedes our normal cadence.
        interval=max(MIN_INTERVAL,dt.timedelta(seconds=delay))
        # Wait after robots access if a nontrivial crawl delay is specified.
        if delay and state.get('robots_checked_at')==now.isoformat():
            state.update(status='robots-checked',new_finals=0,next_attempt=(now+interval).isoformat())
            return draw,state
        headers={}
        # A previous response may have contained a not-yet-eligible result.
        # Re-read on a new set of candidates or a season change.
        keys=[list(key) for key in sorted(eligible)]
        if state.get('eligible_keys')==keys and state.get('season')==seed.get('season'):
            if state.get('etag'): headers['If-None-Match']=state['etag']
            if state.get('last_modified'): headers['If-Modified-Since']=state['last_modified']
        try:
            body,resp=request(URL,headers)
        except urllib.error.HTTPError as err:
            if err.code!=304 or not headers:
                raise
            state.update(status='not-modified',last_success=now.isoformat(),failures=0,
                         next_attempt=(now+interval).isoformat(),new_finals=0)
            state.pop('error',None)
            return draw,state
        results=competitions.result_candidates(body,seed,draw['results'],eligible=eligible)
        known=competitions.result_index(draw['results'])
        added=0
        for r in results:
            if competitions.pair_key(r['players']) not in known:
                r.update(source=URL,checked_at=now.isoformat(),
                         sources=[{'provider':'dave-sport','url':URL,'field':'final_score'}])
                added+=1
        state.update(status='ok',last_success=now.isoformat(),failures=0,new_finals=added,
                     eligible_keys=keys,season=seed.get('season'),
                     next_attempt=(now+interval).isoformat())
        state.pop('error',None)
        for key,header in (('etag','ETag'),('last_modified','Last-Modified')):
            if resp.get(header): state[key]=resp[header]
            else: state.pop(key,None)
        # No-change checks update health only; don't trigger a Pages deploy.
        if added:
            draw=dict(draw,results=results,checkedAt=now.isoformat(),source='PDC official draw; Dave.Sport results')
            draw.pop('stale',None)
        return draw,state
    except Exception as error:
        failures=int(state.get('failures',0))+1
        state.update(status='error',error=f'{type(error).__name__}: {error}'[:250],failures=failures,
                     next_attempt=(now+retry_delay(error,failures,now)).isoformat(),new_finals=0)
        return draw,state
