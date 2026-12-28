import datetime as dt
import json
import unittest
from unittest.mock import patch
from pathlib import Path
import fetch, pdc_order
UTC=dt.timezone.utc
ROOT=Path(__file__).resolve().parents[1]
def row(date, clock, body):
    return f"<tr><td>{date}</td><td>{clock}</td><td>{body}</td></tr>"
class TournamentCoverage(unittest.TestCase):
    def test_venue_actual_named_session(self):
        draw={"season":"2026/27","results":[]}
        rounds=[[],[],[ (["Cam Crabtree","Man Lok Leung"],None),(["Max Hopp","Dave Chisnall"],None),(["Stephen Bunting","Raymond van Barneveld"],None)]]
        html="<table>"+row("Tuesday 29 December 2026","12.30pm","Cam Crabtree vs Man Lok Leung / Max Hopp vs Dave Chisnall / (10) Stephen Bunting vs Raymond van Barneveld")+row("Tuesday 29 December 2026","7pm","(6) Michael van Gerwen vs (27) Ryan Joyce / Round Four x2")+"</table>"
        with patch.object(pdc_order.competitions,"advance",return_value=rounds):
            actual=pdc_order.parse_venue(html,draw)
            self.assertEqual(len(actual),3)
            self.assertEqual(actual[0]["session_start"],"2026-12-29T12:30:00+00:00")
            self.assertEqual(actual[2]["match_order"],3)
            self.assertEqual(actual[2]["players"],["Stephen Bunting","Raymond van Barneveld"])
            self.assertEqual(actual[0]["source"],pdc_order.VENUE)
            self.assertEqual(pdc_order.parse_venue(html.replace("Max Hopp vs Dave Chisnall","Round Three"),draw),[])
            self.assertEqual(pdc_order.parse_venue(html.replace("Max Hopp vs Dave Chisnall","Cam Crabtree vs Man Lok Leung"),draw),[])
    def test_conflicting_venue_rows_rejected(self):
        draw={"season":"2026/27","results":[]}
        rounds=[[],[],[ (["A","B"],None),(["C","D"],None),(["E","F"],None)]]
        a=row("Monday 28 December 2026","7pm","A vs B / C vs D / E vs F")
        b=row("Monday 28 December 2026","7pm","C vs D / E vs F / A vs B")
        with patch.object(pdc_order.competitions,"advance",return_value=rounds):self.assertEqual(pdc_order.parse_venue("<table>"+a+b+"</table>",draw),[])
    def test_masters_complete_first_round_verified_source(self):
        days=[dt.date(2027,1,d) for d in range(10,14)]
        rows,_=fetch.curated_fixtures(days)
        matches=[e for e in rows if e["category"]=="snooker-masters"]
        self.assertEqual(len(matches),8)
        self.assertEqual(len(set(e["id"] for e in matches)),8)
        self.assertTrue(all(fetch.independent_start_evidence(e) for e in matches))
        results=fetch.audit_expected(matches,days,fetch.expected_reference())
        report=next(r for r in results if r["group"]=="snooker-masters-first-round-2027")
        self.assertEqual(report["expected"],8)
        self.assertEqual(report["matched"],8)
        self.assertEqual(report["exact_start_times"],8)
    def test_tgl_coverage_only_not_replays(self):
        days=[dt.date(2027,1,d) for d in range(3,11)]
        rows=[e for e in fetch.verified_golf_coverage(days) if e["category"]=="golf-tgl"]
        self.assertEqual(len(rows),2)
        self.assertTrue(all(e["start_time"] is None and e["coverage_time"] and e["channel"]=="Sky Sports Golf" for e in rows))
        self.assertTrue(all(e["coverage_time"][:10]!="2027-01-06" for e in rows))
if __name__=="__main__":unittest.main()
