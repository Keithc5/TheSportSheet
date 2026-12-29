import datetime as dt
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import fetch, secondary_audit
ROOT=Path(__file__).resolve().parents[1]
NOW=dt.datetime(2026,12,29,tzinfo=dt.timezone.utc)
def event(row,category="soccer-eng.1"):
    return {"id":row.get("id","test-"+row["name"]),"category":category,"name":row["name"],"start":row["kickoff"],"start_time":row["kickoff"],"channel":""}
class TVResolution(unittest.TestCase):
    def test_december_conflicts_resolved_and_january_added(self):
        rows=json.loads((ROOT/"data/premier-league-tv-verified.json").read_text())
        selected=[r for r in rows if r["date"] in ("2026-12-30","2027-01-02","2027-01-03")]
        events=[event(r) for r in selected];health=fetch.attach_premier_league_tv(events)
        self.assertEqual(health["matched_fixtures"],12)
        by_name={e["name"]:e for e in events}
        for name,channel in [("Fulham vs Arsenal","Sky Sports Football"),("Manchester United vs Sunderland","Sky Sports Main Event"),("Newcastle United vs Nottingham Forest","Sky Sports+"),("Aston Villa vs Liverpool","Sky Sports Premier League"),("Liverpool vs Coventry City","Premier Sports 1")]:
            self.assertEqual(by_name[name]["channel"].split(" / ")[0],channel)
        self.assertEqual(by_name["Ipswich Town vs Chelsea"]["channel"],"Sky Sports+ (stream)")
        self.assertEqual(len(fetch.expected_reference()["tv_resolved_conflicts"]),4)
    def test_protect_cross_checked_listing_from_conflicting_recurring_guide(self):
        row=next(r for r in json.loads((ROOT/"data/premier-league-tv-verified.json").read_text()) if r["date"]=="2026-12-30" and r["name"]=="Newcastle United vs Nottingham Forest")
        e=event(row);fetch.attach_premier_league_tv([e]);before=e["channel"]
        ireland="Ireland TV guide\nWednesday, 30 December\n19:30\nPremier League\nNewcastle United v Nottingham Forest\nSky Sports+ Plus Sky Sports Cricket"
        official=[{"date":"2026-12-30","time":"19:30","teams":["newcastle united","nottingham forest"],"channels":["Sky Sports Cricket"]}]
        with patch.object(secondary_audit.fetch,"_sky_guide_entries",return_value=official):
            changed,report=secondary_audit.tv_audit([e],NOW,lambda url:ireland)
        self.assertEqual(changed,0);self.assertEqual(e["channel"],before)
        self.assertEqual(len(report["conflicts"]),1)
    def test_championship_stream_only_specific_fixture_match(self):
        rows=json.loads((ROOT/"data/championship-tv-verified.json").read_text())
        self.assertEqual(len(rows),24)
        events=[event(r,"soccer-eng.2") for r in rows];unrelated=event(rows[0],"soccer-eng.1");events.append(unrelated)
        health=fetch.attach_championship_tv(events)
        self.assertEqual(health["matched_fixtures"],24)
        self.assertEqual(unrelated["channel"],"")
        self.assertTrue(all("Sky Sports+ (stream)" in e["channel"] for e in events[:-1]))
        self.assertEqual(next(e for e in events if e["name"]=="Bristol City vs Stoke City")["channel"],"Sky Sports+ (stream)")
        wrong=event(rows[0],"soccer-eng.2");wrong["start"]="2026-12-29T18:05:00+00:00"
        self.assertEqual(fetch.attach_championship_tv([wrong])["matched_fixtures"],0)
if __name__=="__main__":unittest.main()
