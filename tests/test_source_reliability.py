"""Daily health history: distinguish outages from empty/partial responses."""
import datetime as dt
import unittest
import fetch

class SourceReliabilityTests(unittest.TestCase):
    def test_ten_days_not_ten_requests(self):
        day=dt.date(2026,12,17); prev={}
        failures=[dict(source='rugby',status='error',count=0)]*21
        for _ in range(10):
            prev=fetch.update_source_reliability(failures,day,prev)
        self.assertEqual(prev['rugby']['consecutive_failed_days'],1)
        self.assertFalse(prev['rugby']['retirement_candidate'])
        for d in range(1,10):
            prev=fetch.update_source_reliability(failures,day+dt.timedelta(days=d),prev)
        self.assertEqual(prev['rugby']['consecutive_failed_days'],10)
        self.assertTrue(prev['rugby']['retirement_candidate'])
        # Recovery later the same day overrides an earlier all-failed run.
        prev=fetch.update_source_reliability([dict(source='rugby',status='ok',count=0)],day+dt.timedelta(days=9),prev)
        self.assertEqual(prev['rugby']['daily'][-1]['status'],'partial')
        self.assertEqual(prev['rugby']['consecutive_failed_days'],0)
        self.assertFalse(prev['rugby']['retirement_candidate'])

    def test_gap_and_empty_success(self):
        day=dt.date(2026,12,20)
        fail=[dict(source='a',status='error',count=0)]
        prev=fetch.update_source_reliability(fail,day)
        prev=fetch.update_source_reliability(fail,day+dt.timedelta(days=2),prev)
        self.assertEqual(prev['a']['consecutive_failed_days'],1)
        prev=fetch.update_source_reliability([dict(source='a',status='ok',count=0)],day+dt.timedelta(days=3),prev)
        self.assertEqual(prev['a']['daily'][-1]['status'],'empty')
        self.assertEqual(prev['a']['consecutive_failed_days'],0)
        prev=fetch.update_source_reliability([dict(source='a',status='ok',count=2)],day+dt.timedelta(days=31),prev)
        self.assertEqual(prev['a']['daily'][-1]['status'],'available')
        self.assertEqual(len(prev['a']['daily']),3)

    def test_transient_retry_and_permanent_failure(self):
        import json
        import urllib.error
        from unittest.mock import patch
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self): return b'{"events":[]}'
        day=dt.date(2026,12,27)
        url='https://example.test'
        def error(code): return urllib.error.HTTPError(url,code,'test error',{},None)
        with patch.object(fetch.urllib.request,'urlopen',side_effect=[error(503),error(503),Response()]) as request, patch.object(fetch.time,'sleep') as sleep:
            _, status=fetch.fetch_one(('soccer-eng.1',day))
        self.assertEqual(status['status'],'ok')
        self.assertEqual(request.call_count,3)
        self.assertEqual(sleep.call_count,2)
        with patch.object(fetch.urllib.request,'urlopen',side_effect=error(400)) as request, patch.object(fetch.time,'sleep') as sleep:
            _, status=fetch.fetch_one(('rugby-urc',day))
        self.assertEqual(status['status'],'error')
        self.assertEqual(request.call_count,1)
        self.assertEqual(sleep.call_count,0)
