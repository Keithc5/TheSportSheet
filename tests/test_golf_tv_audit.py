import datetime as dt
import unittest
import secondary_audit as audit

NOW=dt.datetime(2026,12,30,10,tzinfo=dt.timezone.utc)
class GolfAndRobots(unittest.TestCase):
 def test_robots_legacy_non_ascii_comment_only(self):
    self.assertEqual(audit.robots_lines(b"# legacy \xc5\nUser-agent: *\nDisallow: /private\n"),["","User-agent: *","Disallow: /private"])
    with self.assertRaises(PermissionError):audit.robots_lines(b"Disallow: /priv\xc5te")
 def test_live_coverage_and_unconfirmed_delayed_listings(self):
    text="""Sun 3rd January
TGL: The Bay vs New York
Men's TMRW Golf League,, Sky Sports Golf (18:00)
Wed 6th January
TGL: Atlanta Drive vs The Bay
Men's TMRW Golf League,, Sky Sports Golf (17:00)
Sun 10th January
TGL: Motor City v Jupiter Links
TGL: Motor City v Jupiter Links, Sky Sports Golf (21:00)
"""
    events=[dict(id="a",category="golf-tgl",name="The Bay vs New York",start="2027-01-03T18:00:00+00:00"),dict(id="b",category="golf-tgl",name="Motor City vs Jupiter Links",start="2027-01-10T21:00:00+00:00")]
    report=audit.golf_tv_audit(events,text,NOW)
    self.assertEqual(report["matched"],2)
    self.assertEqual(len(report["unverified_listings"]),1)
    self.assertEqual(report["unverified_listings"][0]["name"],"Atlanta Drive vs The Bay")
    self.assertEqual(len(events),2)
 def test_no_channel_borrowing_or_highlights(self):
    text="Sun 3rd January\nTGL: The Bay vs New York\nHighlights, Sky Sports Golf (18:00)\nTGL: Motor City vs Jupiter Links\n@heading\nGolf tournament, Sky Sports Golf (21:00)"
    self.assertEqual(audit.golf_tv_audit([],text,NOW)["source_rows"],0)
