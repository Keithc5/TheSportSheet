import datetime as dt
import unittest
import secondary_audit as audit
NOW=dt.datetime(2026,12,29,tzinfo=dt.timezone.utc)
EXAMPLES=[
("soccer-esp.1","Rayo Vallecano vs Atlético Madrid","Rayo Vallecano vs Atletico Madrid"),
("soccer-ita.1","AS Roma vs Frosinone","Roma vs Frosinone"),
("soccer-fra.1","Lorient vs AJ Auxerre","Lorient vs Auxerre"),
("soccer-fra.1","AS Monaco vs Nice","Monaco vs Nice"),
("soccer-fra.1","Troyes vs Stade Rennais","Troyes vs Rennes"),
("soccer-esp.1","Málaga vs Elche","Malaga vs Elche"),
("soccer-esp.1","Celta Vigo vs Deportivo","Celta Vigo vs Deportivo La Coruna"),
("soccer-ita.1","Internazionale vs Sassuolo","Inter Milan vs Sassuolo"),
("soccer-fra.1","Paris FC vs Le Havre AC","Paris FC vs Le Havre"),
("soccer-fra.1","Lens vs Paris Saint-Germain","RC Lens vs Paris Saint-Germain"),
("soccer-por.1","Vitória de Guimaraes vs Rio Ave","Vitoria de Guimaraes vs Rio Ave"),
("soccer-esp.1","Real Betis vs Alavés","Real Betis vs Alaves")]
class EuropeanAliases(unittest.TestCase):
 def test_all_twelve_actual_mismatch_pairs_reconcile_with_exact_kickoff(self):
    day="2027-01-02";start=day+"T15:00:00+00:00"
    events=[dict(id=str(i),category=c,name=a,start=start,start_time=start) for i,(c,a,b) in enumerate(EXAMPLES)]
    source=[dict(category=c,name=b,date=day,start=start) for c,a,b in EXAMPLES]
    r=audit.reconcile(events,source,audit.FOOTBALL,NOW)
    self.assertEqual(r["matched"],12)
    self.assertFalse(r["missing_from_sheet"]);self.assertFalse(r["conflicts"])
    self.assertEqual(r["unmatched_sheet"],0)
    self.assertTrue(all(c["status"]=="checked-window" for c in r["coverage"]))
 def test_no_alias_cross_league_or_kickoff_conflict_masking(self):
    c,a,b=EXAMPLES[6]
    self.assertNotEqual(audit.pair({"category":"soccer-por.1","name":a}),audit.pair({"category":"soccer-por.1","name":b}))
    r=audit.reconcile([{"category":c,"name":a,"start":"2027-01-02T15:00:00+00:00"}],[{"category":c,"name":b,"date":"2027-01-02","start":"2027-01-02T18:00:00+00:00"}],audit.FOOTBALL,NOW)
    self.assertEqual(len(r["conflicts"]),1)
 def test_three_known_partial_dates_rechecked_once_after_parser_fix(self):
    dates=["2027-01-02","2027-01-03","2027-01-04"]
    prev={"checks":{"football/"+day:{"checked_at":NOW.isoformat(),"status":"partial","parser_version":2} for day in dates}}
    selected=audit.football_audit_dates([],NOW,prev)
    self.assertEqual(len(selected),7)
    self.assertEqual({str(d) for d in selected[-3:]},set(dates))
    for r in prev["checks"].values():r["parser_version"]=3
    self.assertEqual(len(audit.football_audit_dates([],NOW,prev)),6)
