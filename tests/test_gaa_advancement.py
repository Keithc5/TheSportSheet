import datetime as dt
import json
from pathlib import Path
import unittest
import fetch, gaa_schedule, secondary_audit
ROOT=Path(__file__).resolve().parents[1]
NOW=dt.datetime(2027,1,3,20,tzinfo=dt.timezone.utc)
DAYS=fetch.collection_days(dt.date(2027,1,4))
class GAAAdvancement(unittest.TestCase):
    def setUp(self):
        self.slot=json.loads((ROOT/"data/gaa-final-slots.json").read_text())[0]
        self.semis=[]
        for n,i in enumerate(self.slot["semifinal_ids"]):
            e=next(e for e in json.loads((ROOT/"data/verified-fixtures.json").read_text()) if e["id"]==i)
            e.update(completed=True,result="1-10 – 0-15" if n==0 else "2-11 – 0-16",match_status="STATUS_FINAL",
                result_source="https://www.gaa.ie/fixtures-results",result_sources=[{"url":"https://www.gaa.ie/fixtures-results","field":"final_score"}])
            self.semis.append(e)
    def test_goals_points_and_winner_order(self):
        events=list(self.semis)
        self.assertEqual(gaa_schedule.reconcile(events,NOW,DAYS,slots=[self.slot]),1)
        self.assertEqual(events[-1]["name"],"Ardagh vs Curraha")
        self.assertEqual(events[-1]["start"],"2027-01-16T15:15:00+00:00")
        self.assertEqual(events[-1]["channel"],"TG4")
        self.assertEqual(gaa_schedule.reconcile(events,NOW,DAYS,slots=[self.slot]),0)
        fetch.attach_gaa_crests(events)
        self.assertEqual(events[-1]["team_counties"],["Mayo","Meath"])
    def test_no_final_from_partial_tied_or_unsourced_result(self):
        for alteration in ({"completed":False},{"result":"1-10 – 0-13"},{"result_source":None},{"match_status":"STATUS_POSTPONED"}):
            events=[self.semis[0],{**self.semis[1],**alteration}]
            self.assertEqual(gaa_schedule.reconcile(events,NOW,DAYS,slots=[self.slot]),0)
        self.assertEqual(gaa_schedule.reconcile([self.semis[0]],NOW,DAYS,slots=[self.slot]),0)
    def test_rebuild_keeps_already_derived_final_after_semis_roll_off(self):
        old=list(self.semis);gaa_schedule.reconcile(old,NOW,DAYS,slots=[self.slot])
        prior=old[-1];fresh=[]
        self.assertEqual(gaa_schedule.reconcile(fresh,NOW,DAYS,[prior],slots=[self.slot]),1)
        self.assertEqual(fresh[0],prior)
    def test_named_hurling_finals_and_coverage(self):
        dates=[dt.date(2027,1,10),dt.date(2027,1,17)]
        fixtures,_=fetch.curated_fixtures(dates)
        rows=[e for e in fixtures if e["id"].startswith("verified-gaa-2027-hurling")]
        self.assertEqual(len(rows),3)
        self.assertTrue(all(e["channel"]=="TG4" and fetch.independent_start_evidence(e) for e in rows))
        fetch.attach_gaa_crests(rows)
        self.assertTrue(all(all(e["team_counties"]) for e in rows))
        report=next(r for r in fetch.audit_expected(rows,dates,fetch.expected_reference()) if r["group"]=="gaa-hurling-finals-2027")
        self.assertEqual((report["matched"],report["exact_start_times"]),(3,3))
    def test_no_early_or_placeholder_gaa_final(self):
        e={"category":"gaa","name":"Ballygunner vs Loughrea","competition":"All-Ireland Senior Club Hurling","start":"2027-01-03T19:00:00+00:00"}
        text="Sunday 3 January\nAIB GAA Hurling All-Ireland Senior Club Championship\nBallygunner Semi-Final 0-23 1-19 Venue: FBD Semple Stadium Loughrea"
        self.assertEqual(secondary_audit.gaa_audit([e],text,NOW)[0],0)
        self.assertEqual(secondary_audit.gaa_audit([e],text.replace("0-23 1-19","0-0 0-0"),NOW+dt.timedelta(hours=3))[0],0)
if __name__=="__main__":unittest.main()
