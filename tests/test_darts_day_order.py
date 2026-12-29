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
# Freeze the bracket at the evidence cutoff. Later live evening finals must
# not invalidate this historical regression and stop the scheduled collector.
CURRENT=competitions.merge_draw_results(SEED,json.loads((ROOT/'data/competitions.json').read_text())['darts'])
ROUND3_PENDING={competitions.pair_key(p) for p in (("Stephen Bunting","Raymond van Barneveld"),("Michael van Gerwen","Ryan Joyce"))}
EARLY_KEYS={competitions.pair_key(p) for rnd in competitions.advance(CURRENT,CURRENT['results'])[:3] for p,w in rnd if w and all(p)}-ROUND3_PENDING
DRAW={**CURRENT,'results':[r for r in CURRENT['results'] if competitions.pair_key(r['players']) in EARLY_KEYS]}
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
    def setUp(self):
        patcher=patch.object(pdc_order,'CURATED',ROOT/'tests/nonexistent-curated-order.json')
        patcher.start();self.addCleanup(patcher.stop)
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

    def test_match_centre_fallback_and_empty_cooldown(self):
        with tempfile.TemporaryDirectory() as work, patch.object(pdc_order,'STATE',Path(work)/'order.json'):
            page='<article>'+TODAY.replace('\n','<br>')+'</article>'
            with patch.object(pdc_order,'download',side_effect=['shell','shell',page,'shell']) as download:
                state=pdc_order.fetch_order(DRAW,NOW)
                self.assertEqual(len(state['rows']),6)
                self.assertTrue(all(r['source']==pdc_order.MATCH_CENTRE for r in state['rows']))
                self.assertEqual(download.call_count,4)
        with tempfile.TemporaryDirectory() as work, patch.object(pdc_order,'STATE',Path(work)/'order.json'):
            with patch.object(pdc_order,'download',return_value='shell'):
                pdc_order.fetch_order(DRAW,NOW)
            with patch.object(pdc_order,'download',return_value='shell') as download:
                pdc_order.fetch_order(DRAW,NOW+dt.timedelta(hours=1))
                self.assertEqual([c.args[0] for c in download.call_args_list],[knockout_fixtures.PDC,pdc_order.VENUE])

    def test_compact_final_weekend_named_session_only(self):
        rounds=[[],[],[],[],[],[(['A Player','B Player'],None),(['C Player','D Player'],None)],[]]
        page='Saturday January 2 (1930 GMT) Semi-Finals A Player v B Player C Player v D Player'
        with patch.object(pdc_order.competitions,'advance',return_value=rounds):
            rows=pdc_order.parse(page,DRAW)
            self.assertEqual(len(rows),2)
            self.assertTrue(all(r['session_start']=='2027-01-02T19:30:00+00:00' for r in rows))
            self.assertEqual(pdc_order.parse(page.replace('C Player v D Player',''),DRAW),[])
            self.assertEqual(pdc_order.parse(page.replace('Semi-Finals','Semi-Finals x3'),DRAW),[])

    def test_other_tournament_pair_cannot_prevent_worlds_advancement(self):
        rows=[{'category':'darts','competition':'Premier League Darts','name':'Alan Soutar vs Cam Crabtree','start':'2027-01-01T19:00:00+00:00'}]
        knockout_fixtures.reconcile(rows,DRAW,NOW)
        worlds=[e for e in rows if e.get('competition')=='PDC World Championship' and e['name']=='Alan Soutar vs Cam Crabtree']
        self.assertEqual(len(worlds),1)
        self.assertTrue(worlds[0]['time_tbc'])

    def test_discover_published_article_only(self):
        day='2026-12-30'
        link='/news/2026/december/30/2026-27-paddy-power-world-darts-championship---day-17-latest/'
        page=f'<a href="{link}">Day 17</a><a href="https://example.org{link}">external</a><a href="{link}?x=1">query</a>'
        self.assertEqual(pdc_order.discover_articles(page,day),['https://www.pdc.tv'+link])
        self.assertEqual(pdc_order.discover_articles(page,'2027-01-01'),[])
        self.assertFalse(pdc_order.official_source('https://example.org'+link))
        self.assertTrue(pdc_order.official_source('https://www.pdc.tv'+link))
        with tempfile.TemporaryDirectory() as work, patch.object(pdc_order,'STATE',Path(work)/'order.json'):
            # No hard-coded Day 17 URL: discover from link, validate the article,
            # and retain the actual URL even when the article is not yet complete.
            when=NOW+dt.timedelta(days=1)
            with patch.object(pdc_order,'download',side_effect=['shell',page,'shell','shell','shell']) as download:
                state=pdc_order.fetch_order(DRAW,when)
                self.assertEqual(state['discovered_articles'][day],'https://www.pdc.tv'+link)
                self.assertEqual(download.call_args_list[1].args[0],pdc_order.PDC_NEWS)
                self.assertEqual(download.call_args_list[2].args[0],'https://www.pdc.tv'+link)
                self.assertEqual(state['rows'],[]) if 'rows' in state else None


    def test_curated_current_official_order_is_distinct_from_live_retrieval(self):
        # Freeze the original day's input; future reviewed sessions can be added
        # without making this historical test depend on later bracket results.
        doc=json.loads((ROOT/'data/pdc-verified-order.json').read_text())
        doc['sessions']=[r for r in doc['sessions'] if r['session_start'][:10]=='2026-12-29']
        for session in doc['sessions']:session['checked_at']='2026-12-29T16:44:29+00:00'
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'verified.json';path.write_text(json.dumps(doc))
            with patch.object(pdc_order,'CURATED',path):
                rows,digest=pdc_order.read_curated(DRAW,NOW+dt.timedelta(hours=1))
                self.assertEqual(len(rows),6)
                self.assertTrue(digest)
                self.assertTrue(all(r['verification_mode']=='curated-official' for r in rows))
                with patch.object(pdc_order,'STATE',Path(work)/'order.json'), patch.object(pdc_order,'download',return_value='shell'):
                    state=pdc_order.fetch_order(DRAW,NOW+dt.timedelta(hours=1))
                    self.assertEqual(state['status'],'verified-curated')
                    self.assertEqual(state['attempts']['pdc']['rows'],0)
                    self.assertEqual(state['curated_rows'],len(rows))
            doc['sessions'][0]['matches'].pop()
            path.write_text(json.dumps(doc))
            with patch.object(pdc_order,'CURATED',path):
                self.assertEqual(pdc_order.read_curated(DRAW,NOW+dt.timedelta(hours=1))[0],[])
