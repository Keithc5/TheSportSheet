import datetime as dt
import unittest
import secondary_audit as audit

NOW=dt.datetime(2027,1,3,20,tzinfo=dt.timezone.utc)
def event(name):
    return {"id":name,"category":"gaa","name":name,"competition":"All-Ireland Intermediate Club Football","start":"2027-01-02T14:30:00+00:00"}
def page(row):
    return "Saturday 2 January\nAIB GAA Football All-Ireland Intermediate Club Championship\n"+row
class GAASourceIdentity(unittest.TestCase):
 def test_observed_official_name_alias_and_orientation(self):
    e=event("Uibh Laoire vs Caherlistrane")
    changed,report=audit.gaa_audit([e],page("Caherlistrane Semi-Final 2-10 1-12 Venue: FBD Semple Stadium Iveleary"),NOW,source=audit.GAA_INDEX)
    self.assertEqual(changed,1)
    self.assertEqual(e["result"],"1-12 – 2-10")
    self.assertEqual(e["result_source"],audit.GAA_INDEX)
    self.assertEqual(report["source"],audit.GAA_INDEX)
    self.assertEqual(e["name"],"Uibh Laoire vs Caherlistrane")
 def test_conflicting_official_rows_do_not_publish(self):
    e=event("Uibh Laoire vs Caherlistrane")
    text=page("Iveleary Semi-Final 1-12 2-10 Venue: FBD Semple Stadium Caherlistrane\n@heading\nIveleary Semi-Final 2-12 2-10 Venue: FBD Semple Stadium Caherlistrane")
    changed,report=audit.gaa_audit([e],text,NOW)
    self.assertEqual(changed,0)
    self.assertEqual(len(report["conflicts"]),1)
    self.assertFalse(e.get("completed"))
 def test_cancelled_and_wrong_competition_rejected(self):
    e=event("Uibh Laoire vs Caherlistrane")
    text=page("Iveleary Semi-Final 1-12 2-10 Venue: Postponed FBD Semple Stadium Caherlistrane")
    self.assertEqual(audit.gaa_audit([e],text,NOW)[0],0)
    self.assertEqual(audit.gaa_audit([e],text.replace("Intermediate","Senior"),NOW)[0],0)
 def test_index_fallback_only_for_empty_primary_with_overdue_target(self):
    e=event("Uibh Laoire vs Caherlistrane")
    calls=[]
    def fetch(url):
        calls.append(url)
        if url==audit.GAA_INDEX:return page("Iveleary Semi-Final 1-12 2-10 Venue: FBD Semple Stadium Caherlistrane")
        return ""
    _,report=audit.run([e],NOW,fetcher=fetch)
    self.assertIn(audit.GAA_INDEX,calls)
    self.assertEqual(report["checks"]["gaa"]["primary_status"],"empty-or-unparsed")
    self.assertEqual(e["result_source"],audit.GAA_INDEX)
    calls.clear()
    def denied(url):
        calls.append(url)
        if url==audit.GAA:raise PermissionError("robots denied")
        return ""
    audit.run([event("Uibh Laoire vs Caherlistrane")],NOW,fetcher=denied)
    self.assertNotIn(audit.GAA_INDEX,calls)
