"""Regression: failures must not erase known final scores in the results window."""
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import fetch

class FailedSourceHistoryTests(unittest.TestCase):
    def test_outage_and_window(self):
        now=dt.datetime(2026,12,27,10,tzinfo=dt.timezone.utc)
        class Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return now.astimezone(tz) if tz else now.replace(tzinfo=None)
        def row(id, date, completed=True, result='2 – 1', category='soccer-eng.1'):
            return dict(id=id,category=category,name='A vs B',start=date,start_time=date,
                        verification='single-source',completed=completed,result=result,
                        sources=[{'provider':'espn','field':'start_time','url':'https://example.test/scoreboard'}])
        before=[
            row('final','2026-12-26T14:00:00Z'),
            row('past-unfinished','2026-12-26T15:00:00Z',False,None),
            row('no-score','2026-12-26T16:00:00Z',True,None),
            row('future','2026-12-28T15:00:00Z',False,None),
            row('outside-window','2026-12-13T15:00:00Z'),
            row('fresh','2026-12-26T17:00:00Z'),
            row('healthy','2026-12-25T18:00:00Z'),
            row('nfl','2026-12-14T01:20:00Z',True,'10 – 17','football-nfl')]
        fresh=row('fresh','2026-12-26T17:00:00Z',True,'3 – 2')
        health=[dict(source='soccer-eng.1',date=d,status='error') for d in
                ('2026-12-13','2026-12-26','2026-12-28')]
        health.append(dict(source='football-nfl',date='2026-12-13',status='error'))
        health.append(dict(source='soccer-eng.1',date='2026-12-25',status='ok'))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'data').mkdir()
            (root/'data/events.json').write_text(json.dumps({'events':before}))
            events=[fresh]
            with patch.object(fetch,'ROOT',root),patch.object(fetch.dt,'datetime',Clock):
                retained=fetch.preserve_failed_source_fixtures(events,health,fetch.collection_days(now.date()))
            self.assertEqual(set(retained),{'final','future','nfl','past-unfinished','no-score','healthy'})
            by_id={e['id']:e for e in events}
            self.assertEqual(by_id['fresh']['result'],'3 – 2')
            self.assertEqual(by_id['final']['result'],'2 – 1')
            self.assertEqual(by_id['nfl']['result'],'10 – 17')
            self.assertEqual(by_id['final']['verification'],'stale-source-fallback')
            self.assertEqual(by_id['final']['previous_verification'],'single-source')
            self.assertEqual(by_id['final']['sources'],before[0]['sources'])
            self.assertIn('source request failed',by_id['final']['data_warning'])
            fetch.validate_output(events)
