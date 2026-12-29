import datetime as dt
import unittest
import fetch, score_merge, secondary_audit
NOW=dt.datetime(2026,12,28,23,tzinfo=dt.timezone.utc)
START="2026-12-27T15:00:00+00:00"
def match(name, category="rugby-top14", id="a", start=START, **fields):
    return dict(name=name,category=category,id=id,start=start,start_time=start,competition=category,**fields)
class RugbyIdentity(unittest.TestCase):
    def test_real_provider_identity_pairs(self):
        for a,b,category in [
            ("Dragons vs Cardiff Blues","Dragons vs Cardiff Rugby","rugby-urc"),
            ("Bristol Rugby vs Newcastle Falcons","Bristol Bears vs Newcastle Red Bulls","rugby-premiership"),
            ("Montpellier Herault vs Bayonne","Montpellier vs Bayonne","rugby-top14"),
            ("Perpignan vs Bordeaux","Bordeaux-Begles vs Perpignan","rugby-top14"),
            ("Castres Olympique vs Bordeaux-Begles","Castres vs Bordeaux-Begles","rugby-top14"),
            ("Pau vs Clermont Auvergne","Pau vs ASM Clermont Auvergne","rugby-top14")]:
            x=match(a,category,"primary");y=match(b,category,"verified")
            self.assertTrue(score_merge.same_match(x,y),a)
            self.assertEqual(fetch._inventory_name(x),fetch._inventory_name(y))
            x.update(completed=True,result="10 – 20",result_source="https://example.com/result")
            events=[x];fetch.merge_curated(events,[y],NOW)
            self.assertEqual(len(events),1)
            self.assertEqual(events[0]["id"],"verified")
            self.assertEqual(events[0]["result"],"10 – 20" if score_merge.names(x)==score_merge.names(y) else "20 – 10")
            self.assertEqual(fetch.retain_final_scores(events,[x],[dt.date(2026,12,27)]),[])
            self.assertEqual(len(events),1)
    def test_three_way_duplicate_requires_independent_exact_order(self):
        actual="2027-01-02T15:35:00+00:00"
        a=match("Perpignan vs Bordeaux",id="espn-old",start="2027-01-02T15:30:00+00:00")
        b=match("Bordeaux Begles vs Perpignan",id="espn-new",start=actual)
        verified=match("Bordeaux-Begles vs Perpignan",id="verified",start=actual,sources=[
            {"provider":"official","url":"https://official.example/schedule","field":"start_time"},
            {"provider":"independent","url":"https://other.example/schedule","field":"start_time"}])
        rows=[a,b];fetch.merge_curated(rows,[verified],NOW)
        self.assertEqual(rows,[verified])
        rows=[a,b];fetch.merge_curated(rows,[{**verified,"sources":[]}],NOW)
        self.assertEqual(len(rows),3)
        rows=[{**a,"match_status":"STATUS_POSTPONED"},b];fetch.merge_curated(rows,[verified],NOW)
        self.assertEqual(len(rows),3)
        rows=[{**a,"completed":True,"result":"10 – 20"},{**b,"completed":True,"result":"21 – 10"}]
        fetch.merge_curated(rows,[verified],NOW)
        self.assertEqual(len(rows),3)
    def test_inventory_recognizes_aliases_but_checks_home_away_and_dupes(self):
        day=dt.date(2026,12,27)
        rows=[match("Dragons vs Cardiff Blues","rugby-urc")]
        reference={"groups":[{"id":"test","category":"rugby-urc","competition":"URC","source":"https://example.com/","checked_at":str(day),"window_start":str(day),"window_end":str(day),"events":[{"name":"Dragons vs Cardiff Rugby","start":START}]}]}
        report=fetch.audit_expected(rows,[day],reference)[0]
        self.assertEqual(report["exact_start_times"],1)
        rows[0]["name"]="Cardiff Blues vs Dragons"
        self.assertEqual(fetch.audit_expected(rows,[day],reference)[0]["time_mismatches"][0]["reason"],"Home/away order disagreement")
        rows.append(match("Dragons vs Cardiff Rugby","rugby-urc","b"))
        self.assertEqual(len(fetch.audit_expected(rows,[day],reference)[0]["ambiguous"]),1)
    def test_repeat_fixture_not_collapsed(self):
        x=match("Dragons vs Cardiff Blues","rugby-urc")
        y=match("Dragons vs Cardiff Rugby","rugby-urc","b",start="2027-01-03T15:00:00+00:00")
        self.assertFalse(score_merge.same_match(x,y))
    def test_rugby_audit_reports_unique_and_missing_matches(self):
        text="December 2026\nSunday 27th December\nCastres 17 45 15:00 Bordeaux-Begles FT\nMontpellier 27 13 15:00 Bayonne FT"
        a=match("Castres Olympique vs Bordeaux-Begles",completed=True,result="17 – 45")
        b=match("Montpellier Herault vs Bayonne",id="b",completed=True,result="27 – 13")
        c=match("Perpignan vs Lyon",id="c")
        changed,r=secondary_audit.rugby_audit([a,b,c],text,NOW)
        self.assertEqual((changed,r["matched"],r["targets"],r["status"]),(0,2,3,"partial"))
        self.assertEqual(r["unmatched"][0]["name"],c["name"])
        self.assertEqual(r["categories"]["rugby-top14"]["finals_verified"],2)
        duplicate=match("Castres vs Bordeaux-Begles",id="d")
        _,r=secondary_audit.rugby_audit([a,duplicate,b],text,NOW)
        self.assertEqual(r["matched"],1)
        self.assertEqual(len(r["conflicts"]),2)
        self.assertEqual(r["status"],"partial")
    def test_final_disagreement_is_not_ok(self):
        a=match("Castres Olympique vs Bordeaux-Begles",completed=True,result="17 – 40")
        _,r=secondary_audit.rugby_audit([a],"December 2026\nSunday 27th December\nCastres 17 45 15:00 Bordeaux-Begles FT",NOW)
        self.assertEqual(r["status"],"partial")
        self.assertEqual(a["result"],"17 – 40")
if __name__=="__main__":unittest.main()
