import datetime as dt
import json
import pathlib
import subprocess
import shutil
import unittest
from unittest.mock import patch
from darts_results import apply_darts_results, fixture_pair

ROOT=pathlib.Path(__file__).resolve().parents[1]
DRAW=json.loads((ROOT/'data'/'competitions.json').read_text())['darts']
NOW=dt.datetime(2026,12,22,16,tzinfo=dt.timezone.utc)

def fixture(name='Luke Littler vs Christian Kist',**changes):
    return {'category':'darts','competition':'PDC World Championship','name':name,
            'start':'2026-12-13T19:00:00+00:00','detail':'Round One',**changes}

class DartsResultTests(unittest.TestCase):
    def test_exact_pair_final_score_and_orientation(self):
        a,b=fixture(),fixture('Christian Kist vs Luke Littler')
        self.assertEqual(apply_darts_results([a,b],DRAW,NOW),2)
        self.assertEqual(a['result_scores'],[3,0])
        self.assertEqual(b['result_scores'],[0,3])
        self.assertEqual(b['result_winner'],'Luke Littler')
        self.assertTrue(a['completed'])
        self.assertEqual(apply_darts_results([a,b],DRAW,NOW),0)

    def test_no_guessing_or_cross_season_scores(self):
        rows=[fixture('Luke Littler vs Unknown Opponent'),fixture(session='Afternoon'),
              fixture(competition='Premier League Darts'),fixture(start='2027-12-13T19:00:00+00:00'),
              fixture(detail='Round Two'),fixture(start='2026-12-23T19:00:00+00:00')]
        self.assertEqual(apply_darts_results(rows,DRAW,NOW),0)
        self.assertTrue(all('completed' not in e for e in rows))
        bad=json.loads(json.dumps(DRAW))
        for result in bad['results']:
            if set(result['players'])=={'Luke Littler','Christian Kist'}:
                result['scores']=[2,1]
        a=fixture()
        self.assertEqual(apply_darts_results([a],bad,NOW),0)

    def test_early_result_after_official_session_start(self):
        now=dt.datetime(2026,12,28,13,50,tzinfo=dt.timezone.utc)
        e=fixture('Alan Soutar vs Niko Springer',detail='Round Three',
                  start='2026-12-28T14:00:00+00:00',estimated_start=True,
                  session_start='2026-12-28T12:30:00+00:00',
                  live=True,live_score='3 – 1',score_checked_at=now.isoformat())
        self.assertEqual(apply_darts_results([e],DRAW,now),1)
        self.assertEqual(e['result'],'4 – 1')
        self.assertTrue(e['completed'])
        self.assertEqual(e['result_source'],'https://www.pdc-europe.tv/darts-wm')
        self.assertEqual(len(e['result_sources']),2)
        self.assertNotIn('live_score',e)
        self.assertNotIn('score_checked_at',e)
        self.assertEqual(apply_darts_results([e],DRAW,now),0)
        future=fixture('Alan Soutar vs Niko Springer',detail='Round Three',
                       start='2026-12-28T19:00:00+00:00',estimated_start=True,
                       session_start='2026-12-28T19:00:00+00:00')
        self.assertEqual(apply_darts_results([future],DRAW,now),0)
        future['session_start']='2026-12-27T12:30:00+00:00'
        self.assertEqual(apply_darts_results([future],DRAW,now),0)

    @unittest.skipUnless(shutil.which('node'),'Node not installed')
    def test_today_visibility_and_score_display(self):
        script="""
const assert=require('node:assert/strict');
const api=require('./app/competition-links.js');
const game={category:'darts',name:'Daryl Gurney vs Mensur Suljovic',completed:true,result:'3 – 2',result_scores:[3,2]};
const yesterday=36*60*60*1000;
assert.equal(api.fixtureVisible(game,yesterday,true),true);
assert.equal(api.fixtureVisible(game,yesterday,false),false);
assert.equal(api.fixtureVisible({...game,completed:false},yesterday,true),true);
assert.equal(api.fixtureVisible({...game,completed:false},-3600000,false),true);
assert.equal(api.resultVisible(game,1000),true);
const html=api.dartsFixtureMatchup(game);
assert.match(html,/fixture-winner">Daryl Gurney/);
assert.match(html,/3 – 2/);
assert.match(html,/Final score 3 – 2/);
assert(!api.dartsFixtureMatchup({...game,completed:false}).includes('3 – 2'));
assert.equal(api.fixtureResult({...game,completed:false}),'');
assert.match(api.resultBadge({completed:true,result:'2 – 1'}),/Final 2 – 1/);
const now=Date.parse('2026-12-28T13:49:00Z');
const live={...game,completed:false,live:true,live_score:'2 – 1',score_checked_at:new Date(now).toISOString()};
const current=api.dartsFixtureMatchup(live,now);
assert.match(current,/is-live/);assert.match(current,/LIVE/);assert.match(current,/2 – 1/);
assert(!current.includes('Final score'));assert(!current.includes('fixture-winner'));
const stale=api.dartsFixtureMatchup(live,now+120001);
assert.match(stale,/Last reported/);assert(!stale.includes('is-live'));assert.match(stale,/2 – 1/);
assert(!api.dartsFixtureMatchup({...live,score_checked_at:undefined},now).includes('is-live'));
assert(!api.dartsFixtureMatchup({...live,completed:true},now).includes('is-live'));
const domStatus={textContent:'LIVE',classList:{toggle:(key,value)=>assert.equal(value,false)}};
api.refreshLiveIndicators({querySelectorAll:()=>[{dataset:{scoreCheckedAt:live.score_checked_at},querySelector:()=>domStatus}]},now+120001);
assert.equal(domStatus.textContent,'Last reported');
assert.equal(api.nextRefreshMs([],now),300000);
"""
        subprocess.run(['node','-e',script],cwd=ROOT,check=True)
