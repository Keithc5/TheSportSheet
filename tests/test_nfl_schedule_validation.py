import datetime as dt
import unittest
from unittest.mock import patch
import fetch, fixture_reconcile, secondary_audit
NOW=dt.datetime(2027,1,8,12,tzinfo=dt.timezone.utc)
PLACEHOLDER="2027-01-10T05:00:00+00:00"
REAL="2027-01-09T21:30:00+00:00"
class NFLValidation(unittest.TestCase):
 def setUp(self):
    self.ref=fetch.expected_reference()
    self.pending=next(x for x in self.ref["pending_kickoffs"] if x["id"]=="football-nfl-401873181")
    self.row={"id":self.pending["id"],"category":"football-nfl","name":self.pending["name"],"start":PLACEHOLDER,"start_time":PLACEHOLDER,"verification":"single-source"}
 def check(self,events,row):
    def fake(job):return ([row] if job[1]==NOW.date() else []),{"status":"ok"}
    return fixture_reconcile.check(events,NOW,["football-nfl"],fake)[0]
 def test_week18_all_sixteen_placeholders(self):
    rows=[r for r in self.ref["pending_kickoffs"] if r["placeholder"]==PLACEHOLDER]
    self.assertEqual(len(rows),16)
    events=[{**r,"start":PLACEHOLDER,"start_time":PLACEHOLDER} for r in rows]
    self.assertEqual(len(fetch.mark_pending_kickoffs(events,self.ref)),16)
    self.assertTrue(all(x["time_tbc"] and x["start_time"] is None for x in events))
    fetch.validate_output(events)
 def test_incremental_placeholder_is_idempotent_and_real_time_releases(self):
    events=[]
    self.assertEqual(self.check(events,self.row),1)
    self.assertIsNone(events[0]["start_time"])
    self.assertEqual(self.check(events,self.row),0)
    self.assertGreater(self.check(events,{**self.row,"start":REAL,"start_time":REAL}),0)
    self.assertFalse(events[0].get("time_tbc"))
    self.assertEqual(events[0]["start_time"],REAL)
    self.assertEqual(self.check(events,self.row),0)
    self.assertEqual(events[0]["start_time"],REAL)
 def test_week17_official_schedule_and_stale_secondary(self):
    group=next(r for r in self.ref["groups"] if r["id"]=="nfl17-finalized")
    self.assertEqual(len(group["events"]),16)
    e=next(r for r in group["events"] if "49ers" in r["name"])
    game={**e,"id":"a","category":"football-nfl","start_time":e["start"],"verification":"single-source","sources":[{"provider":"espn","url":"https://espn.com/nfl","field":"start_time"}]}
    stale={"category":"football-nfl","name":e["name"],"date":"2027-01-04","start":"2027-01-04T01:20:00+00:00"}
    self.assertEqual(len(secondary_audit.reconcile([game],[stale],secondary_audit.NFL,NOW)["conflicts"]),1)
    report=fetch.audit_expected([game],[dt.date(2027,1,3)],self.ref)
    self.assertEqual(next(r for r in report if r["group"]==group["id"])["exact_start_times"],1)
    r=secondary_audit.reconcile([game],[stale],secondary_audit.NFL,NOW)
    self.assertFalse(r["conflicts"]);self.assertEqual(len(r["official_schedule_disagreements"]),1)
