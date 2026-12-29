"""Regression cases for the publicly listed 29 December 2026 sessions."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import darts_results
import fetch_competitions as competitions
import knockout_fixtures
import pdc_order

ROOT=Path(__file__).resolve().parents[1]
SEED=json.loads((ROOT/'data/darts-draw-seed.json').read_text())
DRAW=competitions.merge_draw_results(SEED,json.loads((ROOT/'data/competitions.json').read_text())['darts'])
NOW=dt.datetime(2026,12,29,16,15,tzinfo=dt.timezone.utc)
# Factual named order from the official Day 16 schedule; not archived page HTML.
TODAY="""2026/27 World Championship
Tuesday December 29
Afternoon Session (1230 GMT)
Round Three x3
Cam Crabtree v Man Lok Leung
Max Hopp v Dave Chisnall
Stephen Bunting v Raymond van Barneveld
Evening Session (1900 GMT)
Round Three x1
Michael van Gerwen v Ryan Joyce
Round Four x2
Beau Greaves v Rob Cross
Luke Littler v Cor Dekker
Wednesday December 30
Afternoon Session (1230 GMT)
Round Four x3
Evening Session (1900 GMT)
Round Four x3"""

class DayOrder(unittest.TestCase):
    def test_complete_real_fixture_order_and_placeholders(self):
        rows=pdc_order.parse(TODAY,DRAW)
        self.assertEqual(len(rows),6)
        self.assertEqual([r['round'] for r in rows],[3,3,3,3,4,4])
        self.assertEqual([r['match_order'] for r in rows],[1,2,3,1,2,3])
        self.assertTrue(all(r['session_start'].startswith('2026-12-29') for r in rows))
        partial=TODAY.replace('Luke Littler v Cor Dekker','')
        self.assertEqual(len(pdc_order.parse(partial,DRAW)),3)
        wrong=TODAY.replace('Round Three x1','Round Four x1')
        self.assertEqual(len(pdc_order.parse(wrong,DRAW)),3)
    def test_duplicate_session_conflicts_and_duplicate_pair(self):
        copy=TODAY.replace('Cam Crabtree v Man Lok Leung\nMax Hopp v Dave Chisnall',
                           'Max Hopp v Dave Chisnall\nCam Crabtree v Man Lok Leung')
        self.assertEqual(len(pdc_order.parse(TODAY+'\n'+TODAY,DRAW)),6)
        self.assertEqual(len(pdc_order.parse(TODAY+'\n'+copy,DRAW)),3)
        duplicate=TODAY.replace('Michael van Gerwen v Ryan Joyce','Cam Crabtree v Man Lok Leung')
        self.assertEqual(pdc_order.parse(duplicate,DRAW),[])
    def test_official_fallback_does_not_ignore_denial_or_call_other_season(self):
        with tempfile.TemporaryDirectory() as work, patch.object(pdc_order,'STATE',Path(work)/'order.json'):
            page='<article>'+TODAY.replace('\n','<br>')+'</article>'
            with patch.object(pdc_order,'download',side_effect=['<html>shell</html>',page,'<html></html>']) as download:
                state=pdc_order.fetch_order(DRAW,NOW)
                self.assertEqual(len(state['rows']),6)
                self.assertTrue(all(r['source']==pdc_order.PDC_ARTICLES['2026-12-29'] for r in state['rows']))
                self.assertEqual(state['attempts']['pdc_article']['rows'],6)
                self.assertEqual(download.call_count,3)
            with patch.object(pdc_order,'download') as download:
                other=pdc_order.fetch_order({**SEED,'season':'2027/28'},NOW)
                self.assertEqual(other['rows'],[])
                download.assert_not_called()
        with tempfile.TemporaryDirectory() as work, patch.object(pdc_order,'STATE',Path(work)/'order.json'):
            with patch.object(pdc_order,'download',side_effect=[PermissionError('robots denied'),'<html></html>']) as download:
                state=pdc_order.fetch_order(DRAW,NOW)
                self.assertNotIn('pdc_article',state['attempts'])
                self.assertEqual(download.call_count,2)
            with patch.object(pdc_order,'download',return_value='<html></html>') as download:
                pdc_order.fetch_order(DRAW,NOW+dt.timedelta(hours=1))
                download.assert_called_once_with(pdc_order.VENUE)
    def test_curated_finals_advance_only_known_pair(self):
        draw=DRAW
        rows=[{"category":"darts","competition":"PDC World Championship","name":name,
               "start":"2026-12-29T12:45:00+00:00","detail":"Round Three"}
              for name in ("Cam Crabtree vs Man Lok Leung","Max Hopp vs Dave Chisnall")]
        self.assertEqual(darts_results.apply_darts_results(rows,draw,NOW),2)
        final={e['name']:e.get('result') for e in rows if e.get('category')=='darts'}
        self.assertEqual(final['Cam Crabtree vs Man Lok Leung'],'4 – 2')
        self.assertEqual(final['Max Hopp vs Dave Chisnall'],'2 – 4')
        knockout_fixtures.reconcile(rows,draw,NOW)
        new=[e for e in rows if e.get('name')=='Alan Soutar vs Cam Crabtree' or e.get('name')=='Cam Crabtree vs Alan Soutar']
        self.assertEqual(len(new),1)
        self.assertTrue(new[0]['time_tbc'])
        self.assertIsNone(new[0]['start_time'])
        self.assertEqual(new[0]['start'][:10],'2026-12-30')
        self.assertFalse(any('Dave Chisnall' in e['name'] and e.get('bracket_round')==4 for e in rows))
