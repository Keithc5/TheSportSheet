import datetime as dt
import unittest
import pipeline
NOW=dt.datetime(2026,12,29,12,tzinfo=dt.timezone.utc)
CATEGORY="soccer-eng.1"
ROWS=[{"category":CATEGORY,"start":"2026-12-29T20:00:00+00:00"},{"category":CATEGORY,"start":"2026-12-30T20:00:00+00:00"}]
class HealthEvidence(unittest.TestCase):
 def test_reference_not_a_pass_and_empty_observation_not_coverage(self):
    report={"inventory":{"independent_expected_groups":[{"group":"a","category":CATEGORY,"expected":2,"matched":1,"exact_start_times":1,"missing":[{}]}]}}
    out=pipeline.fixture_evidence(ROWS,[CATEGORY],report,{},NOW)
    self.assertEqual(out["dated_groups_passed"],0)
    self.assertEqual(out["dated_failures"],["a"])
    self.assertEqual(out["fixture_scopes_unobserved"],2)
    self.assertEqual(out["independently_checked_categories"],0)
 def test_dated_pass_distinct_from_current_live_scope(self):
    report={"inventory":{"independent_expected_groups":[{"group":"a","category":CATEGORY,"expected":2,"matched":2,"exact_start_times":2}]}}
    scope={"category":CATEGORY,"date":"2026-12-29","status":"checked-window","source_rows":1}
    audit={"checks":{"fresh":{"checked_at":NOW.isoformat(),"coverage":[scope]},"old":{"checked_at":(NOW-dt.timedelta(days=2)).isoformat(),"coverage":[{**scope,"date":"2026-12-30"}]}}}
    out=pipeline.fixture_evidence(ROWS,[CATEGORY],report,audit,NOW)
    self.assertEqual(out["dated_groups_passed"],1)
    self.assertEqual(out["live_scopes_passed"],1)
    self.assertEqual(out["fixture_scopes_unobserved"],1)
 def test_partial_live_scope_not_pass(self):
    audit={"checked_at":NOW.isoformat(),"checks":{"fresh":{"coverage":[{"category":CATEGORY,"date":"2026-12-29","source_rows":1,"status":"partial"}]}}}
    out=pipeline.fixture_evidence(ROWS,[CATEGORY],{},audit,NOW)
    self.assertEqual(out["live_scopes_partial"],1)
    self.assertEqual(out["live_scopes_passed"],0)
