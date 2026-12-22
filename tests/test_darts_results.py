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
"""
        subprocess.run(['node','-e',script],cwd=ROOT,check=True)
