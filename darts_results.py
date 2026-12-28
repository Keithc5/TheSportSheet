"""Attach only bracket-validated PDC final scores to their dated fixture rows."""
import datetime as dt
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo
import fetch_competitions as competitions
import darts_refresh_source as source
import knockout_fixtures
import pdc_order

ROOT=Path(__file__).resolve().parent
EVENTS=ROOT/'data'/'events.json'
TZ=ZoneInfo('Europe/Dublin')

def fixture_pair(event, draw, now):
    if event.get('category')!='darts' or event.get('competition')!='PDC World Championship' or event.get('session'):
        return None
    season=re.fullmatch(r'(\d{4})[/–-](?:20)?(\d{2})',str(draw.get('season','')))
    if not season or int(season[2])!=(int(season[1])+1)%100:
        return None
    try:
        start=dt.datetime.fromisoformat((event.get('start_time') or event['start']).replace('Z','+00:00'))
        if start.tzinfo is None:
            return None
        day=start.astimezone(TZ).date()
        if not dt.date(int(season[1]),12,1)<=day<=dt.date(int(season[1])+1,1,31):
            return None
        # Order-of-play estimates are not actual starts. A verified final may
        # arrive before its estimated kickoff, but never before its session.
        gate=start
        if event.get("time_tbc") and event.get("earliest_session_start"):
            gate=dt.datetime.fromisoformat(event["earliest_session_start"])
        if event.get('estimated_start') is True and event.get('session_start'):
            session=dt.datetime.fromisoformat(event['session_start'].replace('Z','+00:00'))
            if session.tzinfo is not None and session<=start and session.astimezone(TZ).date()==day:
                gate=session
        if gate>now:
            return None
    except (ValueError,TypeError,KeyError,AttributeError):
        return None
    names=re.split(r'\s+(?:vs\.?|v\.?|versus)\s+',event.get('name',''),flags=re.I)
    if len(names)!=2 or not all(competitions.norm(n) for n in names):
        return None
    return names,gate

def apply_darts_results(events, draw, now=None):
    """Match the exact pair and tournament season; use only confirmed bracket winners."""
    if not draw:
        return 0
    now=now or dt.datetime.now(dt.timezone.utc)
    competitions.validate_seed(draw)
    results=competitions.result_index(draw['results'])
    confirmed={}
    for round_index,round_matches in enumerate(competitions.advance(draw,draw['results'])):
        for players,winner in round_matches:
            if winner:
                key=competitions.pair_key(players)
                if key in confirmed:
                    raise ValueError('Ambiguous pair in confirmed draw')
                confirmed[key]=(results[key],round_index,winner)
    count=0
    for event in events:
        pair=fixture_pair(event,draw,now)
        if not pair:
            continue
        names,_=pair
        known=confirmed.get(competitions.pair_key(names))
        if not known:
            continue
        result,round_index,_winner=known
        # A labelled round must agree with the verified bracket. Never use a
        # similarly named session or a result from another tournament/season.
        detail=str(event.get('detail','')).lower()
        match=re.search(r'\bround\s+(one|two|three|four|[1-4])\b',detail)
        if match and {'one':0,'two':1,'three':2,'four':3,'1':0,'2':1,'3':2,'4':3}[match[1]]!=round_index:
            continue
        source_names=[competitions.norm(n) for n in result['players']]
        scores=[result['scores'][source_names.index(competitions.norm(n))] for n in names]
        update={'completed':True,'result':' – '.join(map(str,scores)),'result_scores':scores,
                'result_winner':names[scores.index(max(scores))],
                'result_source':result.get('source') or competitions.DAVES_DRAW,'result_verification':'bracket-validated-final'}
        if result.get('sources'):
            update['result_sources']=result['sources']
        if result.get('checked_at'):
            update['result_checked_at']=result['checked_at']
        if any(event.get(k)!=v for k,v in update.items()) or any(k in event for k in ('live','live_score','score_checked_at')):
            event.update(update)
            event.setdefault('result_checked_at',draw.get('checkedAt'))
            for key in ('live','live_score','score_checked_at'):
                event.pop(key,None)
            count+=1
    return count

def load_draw():
    return json.loads(competitions.DATA.read_text()).get('darts') if competitions.DATA.exists() else None

def eligible_pairs(events,draw,now):
    # Poll only named fixtures following the official session start, with a
    # six-hour grace period after their estimated start for overruns/outages.
    eligible=set()
    for event in events:
        pair=fixture_pair(event,draw,now)
        if not pair or event.get('completed') or re.search(r'postpon|cancel|abandon|suspend',str(event.get('match_status','')),re.I):
            continue
        start=dt.datetime.fromisoformat((event.get('start_time') or event['start']).replace('Z','+00:00'))
        if now-start<=dt.timedelta(days=14):
            eligible.add(competitions.pair_key(pair[0]))
    return eligible

def followup_due(events,draw,state,now):
    # A bounded second attempt covers dropped cron triggers. Do not retry
    # a denied/long-backoff source or sleep once all named finals are present.
    next_attempt=source.timestamp(state.get('next_attempt'))
    return bool(eligible_pairs(events,draw,now)) and (
        next_attempt is None or next_attempt<=now+dt.timedelta(minutes=12))

def refresh_current_results():
    """Lightweight scheduled refresh only around known, started PDC fixtures."""
    if not EVENTS.exists() or not competitions.DATA.exists():
        return
    feed=json.loads(EVENTS.read_text())
    data=json.loads(competitions.DATA.read_text())
    old=data.get('darts')
    if not old:
        return
    now=dt.datetime.now(dt.timezone.utc)
    # First attach any already validated scores, including after deployment.
    seed=json.loads(competitions.DRAW.read_text())
    merged=competitions.merge_draw_results(seed,old)
    changed=knockout_fixtures.reconcile(feed['events'],merged,now)
    changed+=apply_darts_results(feed['events'],merged,now)
    eligible=eligible_pairs(feed['events'],merged,now)
    state=source.load_state()
    draw,next_state=source.check(seed,merged,eligible,state,now)
    if next_state!=state:
        source.save_state(next_state)
    active=bool(eligible)
    print(f'Darts source status: {next_state.get("status","idle")}; eligible pairs: {len(eligible)}; next request: {next_state.get("next_attempt","not scheduled")}')
    if draw!=old:
        data['darts']=draw
        competitions.DATA.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    changed+=knockout_fixtures.reconcile(feed['events'],draw,now)
    changed+=apply_darts_results(feed['events'],draw,now)
    if any(e.get('category')=='darts' and e.get('session') for e in feed['events']):
        order=pdc_order.fetch_order(draw,now,force=bool(changed))
        changed+=pdc_order.apply(feed['events'],draw,order,now)
    if changed:
        # Keep the overall schedule timestamp unchanged; only results were checked.
        feed['dartsResultsUpdated']=now.isoformat()
        feed['events'].sort(key=lambda e:e.get('start_time') or e.get('coverage_time') or e['start'])
        EVENTS.write_text(json.dumps(feed,ensure_ascii=True,indent=2)+'\n')
    print(f'Attached {changed} verified darts results (active match check: {active})')
    return followup_due(feed['events'],draw,next_state,now)

if __name__=='__main__':
    follow_up=refresh_current_results()
    # Optional GitHub Actions output; command also works locally.
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as output:
            output.write('follow_up='+('true' if follow_up else 'false')+'\n')
