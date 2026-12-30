import datetime as dt
import unittest
import secondary_audit as audit

NOW=dt.datetime(2026,12,30,10,tzinfo=dt.timezone.utc)
# Recorded display structure and fixture examples from the public fixture page.
TEXT="""
January 2027
Friday 1st January
@subheading
Gallagher Prem
Gloucester 0 0 19:45 Bristol Bears
@subheading
Rugby Champ
Bedford 0 0 15:00 Richmond
Saturday 2nd January
@subheading
United Rugby Championship
Scarlets
0
0
15:00
Dragons
Connacht 0 0 17:15 Munster
@subheading
Allianz Premier 15s
Ealing Trailfinders Women 0 0 15:00 Saracens Women
@subheading
Top 14
Clermont Auvergne 0 0 15:35 Vannes
Toulon 0 0 25:05 Montpellier
Racing 92 0 0 15:35 Lyon POSTPONED
@subheading
Unknown league
A 0 0 15:00 B
Sunday 3rd January
@subheading
Gallagher Prem
Northampton 0 0 15:00 Sale Sharks
"""
class RugbyFixtureTests(unittest.TestCase):
 def test_dated_fixture_only(self):
    rows=audit.rugby_fixtures(TEXT,NOW)
    self.assertEqual(len(rows),5)
    self.assertEqual([r["category"] for r in rows],["rugby-premiership","rugby-urc","rugby-urc","rugby-top14","rugby-premiership"])
    self.assertFalse(any("result" in r or "completed" in r for r in rows))
    self.assertEqual(rows[1]["start"],"2027-01-02T15:00:00+00:00")
 def test_missing_and_kickoff_conflict_reported(self):
    rows=audit.rugby_fixtures(TEXT,NOW)
    events=[dict(id=str(i),category=r["category"],name=r["name"],start=r["start"]) for i,r in enumerate(rows)]
    events[3]["name"]="Clermont Auvergne vs RC Vannes"
    events[2]["start"]="2027-01-02T18:15:00+00:00"
    r=audit.rugby_fixture_audit(events[:-1],TEXT,NOW)
    self.assertEqual(r["matched"],4)
    self.assertEqual(len(r["missing_from_sheet"]),1)
    self.assertEqual(len(r["conflicts"]),1)
    self.assertEqual(r["status"],"partial")
    self.assertTrue(any(g["category"]=="rugby-urc" and g["status"]=="partial" for g in r["coverage"]))
    self.assertFalse(any(e.get("completed") for e in events))
 def test_empty_source_is_not_confirmation(self):
    r=audit.rugby_fixture_audit([],"January 2027",NOW)
    self.assertEqual(r["status"],"empty-or-unparsed")
    self.assertEqual(r["source_rows"],0)
 def test_html_headings_are_visible(self):
    p=audit.Visible()
    p.feed("<h3>January 2027</h3><h4>Saturday 2nd January</h4><h5>United Rugby Championship</h5><div>Connacht 0 0 17:15 Munster</div>")
    self.assertEqual(len(audit.rugby_fixtures("".join(p.parts),NOW)),1)

 def test_champions_cup_page_without_repeated_league_headings(self):
    text="""Investec Champions Cup Fixtures
January 2027
@heading
Friday 8th January
Glasgow Warriors 0 0 20:00 Leicester Tigers
@heading
Saturday 9th January
Gloucester 0 0 13:00 Stormers
TBC 0 0 15:00 TBC
"""
    rows=audit.rugby_fixtures(text,NOW,"rugby-champions")
    self.assertEqual(len(rows),2)
    self.assertTrue(all(r["category"]=="rugby-champions" for r in rows))
    self.assertEqual(audit.rugby_fixtures(text.replace("Investec Champions Cup","Different cup"),NOW,"rugby-champions"),[])
    report=audit.rugby_fixture_audit([dict(id="a",category="rugby-champions",name="Glasgow Warriors vs Leicester Tigers",start="2027-01-08T20:00:00+00:00")],text,NOW,source=audit.RUGBY_CHAMPIONS_FIXTURES,category_hint="rugby-champions")
    self.assertEqual(report["matched"],1)
    self.assertEqual(len(report["missing_from_sheet"]),1)
    self.assertEqual(report["status"],"partial")
