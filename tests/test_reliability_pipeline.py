import datetime as dt
import json
import unittest
from unittest.mock import patch
from pathlib import Path
import fetch, score_results, knockout_fixtures, pdc_order, rugby_fallback, fixture_reconcile
NOW=dt.datetime(2026,12,28,23,tzinfo=dt.timezone.utc)
ROOT=Path(__file__).resolve().parents[1]
class Reliability(unittest.TestCase):
 def test_dated_knockout_pairs_without_guessed_session(self):
    draw={"season":"2026/27","results":[]}
    events=[]
    rounds=[[],[],[],[ (["Luke Humphries","Jermaine Wattimena"],None), (["Luke Littler","Cor Dekker"],None) ]]
    with patch.object(knockout_fixtures.competitions,"advance",return_value=rounds):
        n=knockout_fixtures.reconcile(events,draw,NOW)
        self.assertEqual(n,1)
        self.assertTrue(all(e['time_tbc'] and e['start_time'] is None for e in events))
        self.assertEqual(knockout_fixtures.reconcile(events,draw,NOW),0)
        self.assertNotIn('Luke Littler vs Cor Dekker',[e['name'] for e in events])
        fetch.validate_output(events)
 def test_old_missing_result_still_eligible(self):
    e={'id':'r','category':'rugby-urc','name':'A vs B','start':'2026-12-26T15:00:00+00:00'}
    self.assertTrue(score_results.pending(e,NOW))
    self.assertFalse(score_results.pending(e,NOW,6))
 def test_rugby_independent_explicit_full_time_and_date(self):
    e={'id':'r','category':'rugby-top14','name':'RC Vannes vs La Rochelle','start':'2026-12-27T15:00:00+00:00'}
    text='December 2026\nSunday 27th December\nVannes 32 30 15:00 La Rochelle FT'
    r=rugby_fallback.parse(text,[e],NOW)
    self.assertEqual(r[0]['result'],'32 – 30')
    self.assertEqual(rugby_fallback.parse(text.replace('FT','HT'),[e],NOW),[])
 def test_incremental_after_result_discovers_new_future_fixture(self):
    e={'id':'soccer-eng.1-test','category':'soccer-eng.1','name':'A vs B','start':'2026-12-29T19:00:00+00:00'}
    def fake(job):return ([e] if job[1]==dt.date(2026,12,29) else []),{'status':'ok'}
    rows=[]
    self.assertEqual(fixture_reconcile.check(rows,NOW,['soccer-eng.1'],fake)[0],1)
    self.assertEqual(fixture_reconcile.check(rows,NOW,['soccer-eng.1'],fake)[0],0)
 def test_retained_alias_final_does_not_duplicate_curated_fixture(self):
    row={'id':'verified-rugby','category':'rugby-top14','name':'Racing 92 vs Stade Francais','start':'2026-12-27T17:05:00+00:00','completed':True,'result':'37 – 39'}
    previous={**row,'id':'espn-1','name':'Racing 92 vs Stade Francais Paris'}
    events=[row]
    fetch.retain_final_scores(events,[previous],[dt.date(2026,12,27)])
    self.assertEqual(len(events),1)
 def test_pdc_partial_session_not_accepted(self):
    draw=json.loads((ROOT/'data/competitions.json').read_text())['darts']
    text='Tuesday December 29\nEvening Session (1900 GMT)\nRound Four x2\nBeau Greaves v Rob Cross'
    self.assertEqual(pdc_order.parse(text,draw),[])
if __name__=='__main__':unittest.main()
