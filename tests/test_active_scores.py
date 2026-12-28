import datetime as dt
import unittest
from unittest.mock import patch
import fetch
import score_merge as merge
import score_results as scores

NOW=dt.datetime(2026,12,28,21,30,tzinfo=dt.timezone.utc)
START="2026-12-28T19:00:00+00:00"
URL="https://site.api.espn.com/apis/site/v2/sports/rugby/267979/scoreboard"
def fixture(**kw):
    return {**{"id":"verified-rugby-1","category":"rugby-premiership","name":"Harlequins vs Northampton Saints",
            "competition":"Premiership Rugby","start":START,"start_time":START,
            "channel":"TNT Sports 1","completed":False},**kw}
def provider(**kw):
    return fixture(**{"id":"rugby-premiership-123","name":"Northampton vs Harlequins",
                   "start_source":URL,**kw})

class ActiveScores(unittest.TestCase):
    def test_polls_once_per_active_league_date_and_keeps_fixture_metadata(self):
        rows=[fixture(),fixture(id="other",name="Bath vs Bristol Bears"),
              fixture(id="future",name="Sale Sharks vs Saracens",start="2026-12-29T19:00:00Z",start_time="2026-12-29T19:00:00Z"),
              fixture(id="completed",name="Exeter vs Gloucester",completed=True,result="10 – 20")]
        calls=[]
        def get(job):
            calls.append(job)
            return [provider(completed=True,result="40 – 35",match_status="STATUS_FINAL")],{"status":"ok"}
        changed,state,again=scores.collect(rows,{},NOW,get)
        self.assertEqual(len(calls),1)
        self.assertEqual(changed,1)
        self.assertEqual(rows[0]["result"],"35 – 40")
        self.assertEqual(rows[0]["id"],"verified-rugby-1")
        self.assertEqual(rows[0]["channel"],"TNT Sports 1")
        self.assertEqual(rows[0]["result_source"],URL)
        self.assertTrue(again)
        self.assertEqual(scores.collect(rows,state,NOW+dt.timedelta(minutes=1),get)[0],0)
        self.assertEqual(len(calls),1)
    def test_no_guessing_or_ambiguous_match(self):
        row=fixture()
        self.assertEqual(merge.apply_batch([row],[provider(completed=True,result="40 – 35"),provider(completed=True,result="35 – 34")],NOW),(0,0))
        self.assertFalse(merge.attach_score(row,provider(completed=False,result="40 – 35"),NOW))
        self.assertFalse(merge.attach_score(row,provider(completed=True,result="TBC"),NOW))
        self.assertFalse(merge.attach_score(row,provider(completed=True,result="40 – 35",start="2026-12-27T19:00:00Z",start_time="2026-12-27T19:00:00Z"),NOW))
    def test_live_final_and_failures(self):
        row=fixture()
        self.assertTrue(merge.attach_score(row,provider(live=True,live_score="30 – 20"),NOW))
        self.assertEqual(row["live_score"],"20 – 30")
        self.assertTrue(merge.attach_score(row,provider(completed=True,result="40 – 35"),NOW))
        self.assertNotIn("live_score",row)
        self.assertFalse(merge.attach_score(row,provider(live=True,live_score="0 – 0"),NOW))
        row=fixture()
        def bad(job):return [],{"status":"error","message":"HTTP Error 429: Too Many Requests"}
        _,state,again=scores.collect([row],{},NOW,bad)
        self.assertFalse(again)
        self.assertFalse(row["completed"])
        self.assertEqual(state["groups"]["rugby-premiership/2026-12-28"]["status"],"error")
    def test_overnight_nfl_and_unsupported_gaa(self):
        game=fixture(category="football-nfl",id="football-nfl-x",name="A vs B",
                     start="2026-12-28T01:20:00Z",start_time="2026-12-28T01:20:00Z")
        now=dt.datetime(2026,12,28,3,30,tzinfo=dt.timezone.utc)
        self.assertIn(("football-nfl",dt.date(2026,12,27)),scores.jobs([game],now))
        gaa=fixture(category="gaa")
        self.assertFalse(scores.jobs([gaa],NOW))
        _,state,_=scores.collect([gaa],{},NOW,lambda job: self.fail("unauthorized request"))
        self.assertEqual(state["unsupported_active"][0]["category"],"gaa")
    def test_curated_score_retention_and_gaa_notation(self):
        curated=fixture()
        events=[provider(completed=True,result="40 – 35")]
        fetch.merge_curated(events,[curated],NOW)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["result"],"35 – 40")
        row=fixture(category="gaa",name="A vs B")
        result=fixture(category="gaa",name="A vs B",completed=True,result="1-13 – 2-10",
                       result_source="https://www.gaa.ie/fixtures-results",result_verification="official-final")
        self.assertTrue(merge.attach_score(row,result,NOW))
        self.assertEqual(row["result"],"1-13 – 2-10")
    def test_prestart_recovery_no_request(self):
        upcoming=fixture(start="2026-12-28T21:40:00Z",start_time="2026-12-28T21:40:00Z")
        _,_,again=scores.collect([upcoming],{},NOW,lambda job:self.fail("premature request"))
        self.assertTrue(again)

if __name__=="__main__":unittest.main()
