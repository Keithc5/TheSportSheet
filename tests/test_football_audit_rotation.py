import datetime as dt
import unittest
from unittest.mock import patch
import secondary_audit as audit
NOW=dt.datetime(2026,12,29,1,tzinfo=dt.timezone.utc)
def match(date,category="soccer-eng.1",name="A vs B"):
    return {"id":name+date,"name":name,"category":category,"start":date+"T15:00:00+00:00"}
class FootballRotation(unittest.TestCase):
    def test_rotation_keeps_core_and_uses_oldest_unchecked_fixture_dates(self):
        dates=[dt.date(2027,1,3),dt.date(2027,1,4),dt.date(2027,1,5)]
        events=[match(str(d)) for d in dates]
        first=audit.football_audit_dates(events,NOW,{})
        self.assertEqual(len(first),6);self.assertEqual(first[-2:],dates[:2])
        previous={"checked_at":NOW.isoformat(),"checks":{"football/"+str(d):{"checked_at":NOW.isoformat()} for d in first}}
        second=audit.football_audit_dates(events,NOW+dt.timedelta(hours=1),previous)
        self.assertIn(dates[2],second[-2:]);self.assertEqual(first[:4],second[:4])
    def test_competition_date_denominators_are_not_false_zero(self):
        day="2026-12-29"
        e=match(day);other=match(day,"soccer-eng.2","C vs D");unmatched=match(day,"soccer-eng.1","E vs F")
        rows=[{"name":"A vs B","category":"soccer-eng.1","date":day,"start":day+"T15:00:00+00:00"}]
        r=audit.reconcile([e,other,unmatched],rows,audit.FOOTBALL,NOW,requested_dates=[day])
        groups={x["category"]:x for x in r["coverage"]}
        self.assertEqual((groups["soccer-eng.1"]["source_pairs"],groups["soccer-eng.1"]["sheet_rows"],groups["soccer-eng.1"]["exact_start_times"]),(1,2,1))
        self.assertEqual(groups["soccer-eng.1"]["status"],"partial")
        self.assertEqual(groups["soccer-eng.2"]["status"],"unobserved-source")
        self.assertIsNone(groups["soccer-eng.2"]["recall_pct"])
    def test_belgian_aliases_from_actual_audit_and_one_time_recheck(self):
        day="2026-12-26"
        names=[("Club Brugge vs Royal Charleroi SC","Club Brugge vs Charleroi"),
               ("OH Leuven vs KVC Westerlo","Oud-Heverlee Leuven vs Westerlo"),
               ("RAAL La Louvière vs Waasland-Beveren","La Louviere vs Waasland Beveren"),
               ("Standard Liege vs Union St.-Gilloise","Standard Liege vs Union Saint-Gilloise")]
        events=[{**match(day,"soccer-bel.1",a),"completed":True,"result":"1 – 2"} for a,b in names]
        source=[{"category":"soccer-bel.1","date":day,"name":b,"result":"1 – 2"} for a,b in names]
        report=audit.reconcile(events,source,audit.FOOTBALL,NOW)
        self.assertEqual(report["matched"],4)
        self.assertEqual(report["coverage"][0]["finals_verified"],4)
        prior={"checked_at":NOW.isoformat(),"checks":{"football/"+day:{"checked_at":NOW.isoformat(),"status":"partial","parser_version":1}}}
        dates=audit.football_audit_dates(events,NOW,prior)
        self.assertIn(dt.date.fromisoformat(day),dates[-2:])
    def test_retained_date_reports_keep_original_timestamp(self):
        day="2027-01-03";previous={"checked_at":"2026-12-28T22:00:00+00:00","checks":{"football/"+day:{"matched":2,"checked_at":"2026-12-28T21:00:00+00:00"}}}
        with patch.object(audit,"football_audit_dates",return_value=[dt.date(2026,12,29)]):
            _,r=audit.run([],NOW,fetcher=lambda url:"",previous=previous)
        self.assertTrue(r["checks"]["football/"+day]["retained"])
        self.assertEqual(r["checks"]["football/"+day]["checked_at"],"2026-12-28T21:00:00+00:00")
        self.assertFalse(r["checks"]["football/2026-12-29"]["retained"])
if __name__=="__main__":unittest.main()
