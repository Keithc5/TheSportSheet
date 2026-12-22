"""Offline regression tests for the dated independent fixture audit."""
import datetime as dt
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch
import fetch

class FestiveAuditTests(unittest.TestCase):
 def test_both_club_aliases_and_whitespace(self):
  self.assertEqual(fetch._fixture_parts({"name":"Man Utd v Nott'm Forest"}),["manchester united","nottingham forest"])
  self.assertEqual(fetch._fixture_parts({"name":"Hull City vs Liverpool"}),["hull city","liverpool"])

 def test_sky_channels_cannot_leak_to_next_match(self):
  text="""Sat 26th December
Hull City
17:30
Liverpool
Match Preview
Premier League, Sky Sports Main Event (17:00), Sky Sports Premier League (17:00)
Newcastle United
20:00
Manchester City
Match Preview
Premier League, Sky Sports Tennis (19:45)
Sun 3rd January
Chelsea
14:00
Newcastle United
Match Preview
Premier League, Sky Sports Golf (13:30)
"""
  rows=fetch._sky_guide_entries(text,dt.date(2026,12,22))
  self.assertEqual(len(rows),3)
  self.assertEqual(rows[0]["channels"],["Sky Sports Main Event","Sky Sports Premier League"])
  self.assertEqual(rows[1]["channels"],["Sky Sports Tennis"])
  self.assertEqual(rows[2]["date"],"2027-01-03")
  self.assertEqual(rows[2]["channels"],["Sky Sports Golf"])

 def test_curated_irish_tv_rejects_wrong_time_and_ignores_archives(self):
  row={"date":"2026-12-26","name":"Hull vs Liverpool","channels":["Sky Sports Main Event"],"territory":"IE","source":"https://example.org/tv","kickoff":"2026-12-26T17:30:00+00:00"}
  archive={**row,"date":"2026-11-26"}
  event={"id":"a","category":"soccer-eng.1","name":"Hull City vs Liverpool","start":"2026-12-26T17:30:00+00:00","channel":""}
  with tempfile.TemporaryDirectory() as work:
   root=pathlib.Path(work);(root/"data").mkdir()
   p=root/"data/premier-league-tv-verified.json";p.write_text(json.dumps([row,archive]))
   with patch.object(fetch,"ROOT",root):
    h=fetch.attach_premier_league_tv([event],[dt.date(2026,12,26)])
    self.assertEqual(h["matched_fixtures"],1);self.assertEqual(h["verified_listings"],1)
    event["start"]="2026-12-26T18:30:00+00:00";event["channel"]=""
    h=fetch.attach_premier_league_tv([event],[dt.date(2026,12,26)])
    self.assertEqual(h["matched_fixtures"],0);self.assertEqual(len(h["time_conflicts"]),1)
    self.assertEqual(event["channel"],"")

 def test_start_evidence_requires_same_field_and_independent_provider(self):
  event={"sources":[{"provider":"official","url":"https://official.example/1","field":"start_time"},{"provider":"tv","url":"https://tv.example/schedule","field":"channel"}]}
  self.assertFalse(fetch.independent_start_evidence(event))
  event["sources"].append({"provider":"official","url":"https://official.example/2","field":"start_time"})
  self.assertFalse(fetch.independent_start_evidence(event))
  event["sources"].append({"provider":"reference","url":"https://other.example/fixtures","field":"start_time"})
  self.assertTrue(fetch.independent_start_evidence(event))
  event["estimated_start"]=True
  self.assertFalse(fetch.independent_start_evidence(event))

 def test_inventory_detects_missing_events_time_conflicts_and_outside_window(self):
  day=dt.date(2026,12,26)
  when="2026-12-26T15:00:00+00:00"
  group={"id":"test","category":"rugby-urc","competition":"URC","source":"https://other.example/fixtures","checked_at":"2026-12-22","window_start":str(day),"window_end":str(day),"events":[{"name":"Dragons vs Cardiff","start":when},{"name":"Ospreys vs Scarlets","start":when}]}
  event={"id":"a","category":"rugby-urc","name":"Dragons vs Cardiff","start":when,"start_time":when}
  report=fetch.audit_expected([event],[day],{"groups":[group]})[0]
  self.assertEqual(report["recall_pct"],50);self.assertEqual(report["exact_start_times"],1)
  self.assertEqual(report["missing"][0]["name"],"Ospreys vs Scarlets")
  event["start_time"]="2026-12-26T16:00:00+00:00"
  report=fetch.audit_expected([event],[day],{"groups":[group]})[0]
  self.assertEqual(report["exact_start_times"],0);self.assertEqual(len(report["time_mismatches"]),1)
  self.assertFalse(fetch.audit_expected([event],[day+dt.timedelta(days=1)],{"groups":[group]}))

 def test_pending_nfl_placeholder_keeps_fixture_and_clears_time_only(self):
  when="2027-01-03T05:00:00+00:00"
  row={"id":"x","category":"football-nfl","placeholder":when,"source":"https://nfl.example/schedule","reason":"date and time TBD"}
  event={"id":"x","category":"football-nfl","name":"Team A vs Team B","start":when,"start_time":when}
  self.assertEqual(fetch.mark_pending_kickoffs([event],{"pending_kickoffs":[row]}),["x"])
  self.assertIsNone(event["start_time"]);self.assertTrue(event["time_tbc"])
  fetch.validate_output([event])
  event={"id":"x","category":"football-nfl","name":"Team A vs Team B","start":"2027-01-03T18:00:00+00:00","start_time":"2027-01-03T18:00:00+00:00"}
  self.assertFalse(fetch.mark_pending_kickoffs([event],{"pending_kickoffs":[row]}))
  self.assertFalse(event.get("time_tbc"))

 def test_festive_reference_inventory_and_verified_supplement(self):
  root=pathlib.Path(fetch.__file__).parent
  dates=[dt.date(2026,12,22)+dt.timedelta(days=i) for i in range(13)]
  records,issues=fetch.curated_fixtures(dates)
  self.assertFalse(issues)
  self.assertEqual(len({r["id"] for r in records}),len(records))
  self.assertTrue(any(r["category"]=="rugby-urc" for r in records))
  self.assertTrue(any(r.get("session")=="Final" and r["start_time"]=="2027-01-03T20:00:00+00:00" for r in records))
  # Validate the fixture supplement against the independent rugby and darts inventory.
  reference=json.loads((root/"data"/"expected-fixtures.json").read_text())
  reports=fetch.audit_expected(records,dates,reference)
  for report in reports:
   if report["category"] in ("rugby-urc","rugby-premiership","rugby-top14","darts","gaa"):
    self.assertEqual(report["expected"],report["exact_start_times"]+report["matched_estimated_slots"],report)
    self.assertFalse(report["missing"])
  fetch.validate_output(records)

 def test_darts_match_level_inventory_and_estimated_times(self):
  dates=[dt.date(2026,12,22),dt.date(2026,12,23)]
  rows,issues=fetch.curated_fixtures(dates)
  self.assertFalse(issues)
  darts=[e for e in rows if e["category"]=="darts"]
  self.assertEqual(len(darts),16)
  self.assertTrue(all(" vs " in e["name"] and e.get("estimated_start") and e["verification"]=="estimated" and not e.get("session") for e in darts))
  sessions={}
  for e in darts:sessions.setdefault(e["session_start"],[]).append(e["match_order"])
  self.assertEqual(len(sessions),4)
  self.assertTrue(all(sorted(order)==[1,2,3,4] for order in sessions.values()))
  ref=fetch.expected_reference()
  group=next(g for g in ref["groups"] if g["id"]=="darts-round2-matches")
  report=fetch.audit_expected(darts,dates,{"groups":[group]})[0]
  self.assertEqual(report["matched"],16)
  self.assertEqual(report["matched_estimated_slots"],16)
  self.assertEqual(report["exact_start_times"],0)
  broken=[dict(e) for e in darts]
  broken[0]["estimated_start"]=False
  report=fetch.audit_expected(broken,dates,{"groups":[group]})[0]
  self.assertEqual(report["matched_estimated_slots"],15)
  self.assertEqual(len(report["time_mismatches"]),1)
  report=fetch.audit_expected(darts[1:],dates,{"groups":[group]})[0]
  self.assertEqual(report["matched"],15)
  self.assertEqual(len(report["missing"]),1)

if __name__=="__main__":unittest.main()
