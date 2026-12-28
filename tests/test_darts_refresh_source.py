import copy
import datetime as dt
import json
import pathlib
import unittest
import urllib.error
from unittest.mock import patch
import darts_refresh_source as s
import fetch_competitions as f
from darts_results import eligible_pairs, apply_darts_results, followup_due

ROOT=pathlib.Path(__file__).resolve().parents[1]
SEED=json.loads((ROOT/'data/darts-draw-seed.json').read_text())
DRAW=json.loads((ROOT/'data/competitions.json').read_text())['darts']
NOW=dt.datetime(2026,12,28,15,40,tzinfo=dt.timezone.utc)
PAIR=f.pair_key(['Archie Self','Andrew Gilding'])
# Recorded prior scores plus the confirmed final pair; simulated change only.
BASE={**DRAW,'results':[r for r in DRAW['results'] if f.pair_key(r['players'])!=PAIR]}
HTML='<h1>2026/27 World Championship</h1>'+''.join('<a>'+r['players'][0]+' '+str(r['scores'][0])+' '+r['players'][1]+' '+str(r['scores'][1])+'</a>' for r in BASE['results'])+'<a>Archie Self 2 28 Andrew Gilding 4</a>'
READY={'robots_checked_at':NOW.isoformat(),'robots_allowed':True,'robots_delay_seconds':0}

def match(**kw):
    return {'category':'darts','competition':'PDC World Championship','name':'Archie Self vs Andrew Gilding','start':'2026-12-28T14:15:00+00:00','estimated_start':True,'session_start':'2026-12-28T12:30:00+00:00','detail':'Round Three',**kw}

class DartsRapidTests(unittest.TestCase):
    def test_final_published_once_and_conditional_check(self):
        with patch.object(s,'request',return_value=(HTML,{'ETag':'"revision"'})) as req:
            draw,state=s.check(SEED,BASE,{PAIR},READY,NOW)
            self.assertEqual(req.call_count,1)
            self.assertEqual(state['new_finals'],1)
            self.assertEqual(state['status'],'ok')
            e=match()
            self.assertEqual(apply_darts_results([e],draw,NOW),1)
            self.assertEqual(e['result'],'2 – 4')
            self.assertTrue(e['completed'])
            self.assertEqual(e['result_source'],s.URL)
            self.assertNotIn('live_score',e)
            self.assertEqual(s.check(SEED,draw,{PAIR},state,NOW+dt.timedelta(minutes=5)),(draw,state))
            self.assertEqual(req.call_count,1)
        not_modified=urllib.error.HTTPError(s.URL,304,'Not modified',{},None)
        with patch.object(s,'request',side_effect=not_modified) as req:
            newer,new_state=s.check(SEED,draw,{PAIR},state,NOW+dt.timedelta(minutes=10))
            self.assertEqual(newer,draw)
            self.assertEqual(new_state['status'],'not-modified')
            self.assertEqual(new_state['new_finals'],0)
            req.assert_called_once_with(s.URL,{'If-None-Match':'"revision"'})
    def test_candidate_set_change_forces_fresh_read(self):
        old={**READY,'eligible_keys':[['other','pair']],'season':SEED['season'],'etag':'"old"'}
        with patch.object(s,'request',return_value=(HTML,{})) as req:
            draw,state=s.check(SEED,BASE,{PAIR},old,NOW)
            req.assert_called_once_with(s.URL,{})
            self.assertEqual(state['new_finals'],1)
    def test_idle_early_and_late(self):
        rows=[match(),match(completed=True),match(match_status='postponed')]
        self.assertEqual(eligible_pairs(rows,BASE,NOW),{PAIR})
        self.assertEqual(eligible_pairs(rows,BASE,NOW-dt.timedelta(hours=4)),set())
        self.assertEqual(eligible_pairs(rows,BASE,NOW+dt.timedelta(hours=7)),{PAIR})
        self.assertEqual(eligible_pairs(rows,BASE,NOW+dt.timedelta(days=15)),set())
        with patch.object(s,'request') as req:
            self.assertEqual(s.check(SEED,BASE,set(),{},NOW),(BASE,{}))
            req.assert_not_called()
    def test_bounded_followup_stops_after_result_or_long_backoff(self):
        soon={'next_attempt':(NOW+dt.timedelta(minutes=10)).isoformat()}
        self.assertTrue(followup_due([match()],BASE,soon,NOW))
        self.assertFalse(followup_due([match(completed=True)],DRAW,soon,NOW))
        later={'next_attempt':(NOW+dt.timedelta(hours=1)).isoformat()}
        self.assertFalse(followup_due([match()],BASE,later,NOW))
    def test_robots_and_rate_limit_backoff(self):
        with patch.object(s,'request',return_value=('User-agent: *\nDisallow: /darts/\n',{})) as req:
            draw,state=s.check(SEED,BASE,{PAIR},{},NOW)
            self.assertEqual(draw,BASE)
            self.assertEqual(state['status'],'robots-disallowed')
            req.assert_called_once_with(s.ROBOTS)
            self.assertFalse(s.due(state,NOW+dt.timedelta(hours=1)))
        denied=urllib.error.HTTPError(s.URL,429,'Rate limited',{'Retry-After':'7200'},None)
        with patch.object(s,'request',side_effect=denied):
            draw,state=s.check(SEED,BASE,{PAIR},READY,NOW)
            self.assertEqual(BASE,draw)
            self.assertEqual(state['status'],'error')
            self.assertFalse(s.due(state,NOW+dt.timedelta(minutes=60)))
            self.assertTrue(s.due(state,NOW+dt.timedelta(hours=2)))
        denied=urllib.error.HTTPError(s.URL,403,'Forbidden',{},None)
        with patch.object(s,'request',side_effect=denied):
            _,state=s.check(SEED,BASE,{PAIR},READY,NOW)
            self.assertFalse(s.due(state,NOW+dt.timedelta(hours=23)))
    def test_invalid_markup_and_noneligible_results(self):
        with patch.object(s,'request',return_value=('<h1>2025/26</h1>',{})):
            draw,state=s.check(SEED,BASE,{PAIR},READY,NOW)
            self.assertEqual(draw,BASE)
            self.assertEqual(state['status'],'error')
            self.assertFalse(s.due(state,NOW+dt.timedelta(minutes=10)))
        other=f.pair_key(['Justin Hood','Gary Anderson'])
        with patch.object(s,'request',return_value=(HTML,{})):
            draw,state=s.check(SEED,BASE,{other},READY,NOW)
            self.assertEqual(draw,BASE)
            self.assertEqual(state['new_finals'],0)
    def test_no_change_does_not_change_draw_timestamp(self):
        with patch.object(s,'request',return_value=(HTML,{})):
            draw,state=s.check(SEED,DRAW,{PAIR},READY,NOW)
            self.assertEqual(draw,DRAW)
            self.assertEqual(state['new_finals'],0)
