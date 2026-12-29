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

 def test_scheduler_uses_actual_starts_not_claimed_cadence(self):
    report={'workflow_runs':[
        {'event':'schedule','run_started_at':'2026-12-29T04:43:35+00:00'},
        {'event':'push','run_started_at':'2026-12-29T10:00:00+00:00'},
        {'event':'schedule','conclusion':'cancelled','run_started_at':'2026-12-29T11:00:00+00:00'},
        {'event':'schedule','run_started_at':'2026-12-29T13:09:16+00:00'}]}
    out=pipeline.schedule_evidence(report,NOW+dt.timedelta(hours=2))
    self.assertEqual(out['sample_count'],2)
    self.assertAlmostEqual(out['longest_gap_minutes'],505.7,places=1)
    self.assertEqual(out['status'],'delayed')
    self.assertEqual(pipeline.schedule_evidence({},NOW)['status'],'unobserved')

 def test_pending_categories_survive_score_checkpoint_retry(self):
    state={'pending_final_categories':['darts']}
    before=[{'id':'a','category':'soccer-eng.1','completed':False}]
    after=[{**before[0],'completed':True,'result':'1 – 0'}]
    self.assertEqual(pipeline.queue_final_categories(state,before,after),{'darts','soccer-eng.1'})
    self.assertEqual(pipeline.queue_final_categories(state,after,after),{'darts','soccer-eng.1'})
