import datetime as dt
import unittest
from unittest.mock import patch
import secondary_audit as audit
import pdc_order
NOW=dt.datetime(2026,12,28,23,tzinfo=dt.timezone.utc)
class Independent(unittest.TestCase):
    def test_football_scope(self):
        text="Tuesday 29th December\nPremier League\nHull City vs Leeds United Kick-off at 7:30pm View fixture\nView full Premier League table\nEFL League One\nA vs B Kick-off at 7:30pm"
        rows=audit.football(text,dt.date(2026,12,29))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["start"],"2026-12-29T19:30:00+00:00")
        self.assertEqual(audit.football(text,dt.date(2026,12,30)),[])
    def test_football_explicit_score_recovery(self):
        rows=audit.football("Sunday 27th December\nPremier League\nCoventry City, 1. Chelsea, 3. Full time View fixture",dt.date(2026,12,27))
        e={"id":"test","category":"soccer-eng.1","name":"Coventry City vs Chelsea","start":"2026-12-27T14:00:00+00:00"}
        report=audit.reconcile([e],rows,audit.FOOTBALL,NOW)
        self.assertEqual(report["recovered_finals"],1)
        self.assertEqual(e["result"],"1 – 3")
        e["result"]="0 – 3"
        self.assertEqual(len(audit.reconcile([e],rows,audit.FOOTBALL,NOW)["conflicts"]),1)
        self.assertEqual(e["result"],"0 – 3")
    def test_nfl_overtime_and_date(self):
        text="NFL fixtures and schedule 2026\nSunday December 27\nCleveland Browns 20-23 Baltimore Ravens (OT) - 6pm"
        rows=audit.nfl(text,NOW);self.assertEqual(len(rows),1)
        self.assertTrue(rows[0]["overtime"])
        e={"id":"n","category":"football-nfl","name":"Baltimore Ravens vs Cleveland Browns","start":"2026-12-27T18:00:00+00:00"}
        self.assertEqual(audit.reconcile([e],rows,audit.NFL,NOW)["recovered_finals"],1)
        self.assertEqual(e["result"],"23 – 20")
        self.assertTrue(e["overtime"])
    def test_pdc_split_dom_and_result_rows(self):
        draw={"season":"2026/27","results":[]}
        rounds=[[],[],[ (["First Player","Second Player"],None),(["Third Player","Fourth Player"],None)]]
        text="Tuesday\nDecember 29\nAfternoon\nSession (12:30 GMT)\nRound\nThree x2\nFirst Player\n4-2\nSecond Player\nThird Player v Fourth Player"
        with patch.object(pdc_order.competitions,"advance",return_value=rounds):
            rows=pdc_order.parse(text,draw)
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[1]["match_order"],2)
            self.assertEqual(pdc_order.parse(text.replace("x2","x3"),draw),[])
if __name__=="__main__":unittest.main()
