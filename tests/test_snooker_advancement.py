import datetime as dt
import json
from pathlib import Path
import unittest
import fetch,snooker_schedule
ROOT=Path(__file__).resolve().parents[1]
NOW=dt.datetime(2027,1,13,22,tzinfo=dt.timezone.utc)
DAYS=fetch.collection_days(NOW.date())
class SnookerAdvancement(unittest.TestCase):
    def setUp(self):
        self.rows=json.loads((ROOT/"data/snooker-verified-fixtures.json").read_text())
        self.slots=json.loads((ROOT/"data/snooker-quarterfinal-slots.json").read_text())
        for n,e in enumerate(self.rows):
            e.update(completed=True,result="6 – 3" if n%2==0 else "4 – 6",result_source="https://www.wst.tv/matches",result_sources=[{"url":"https://www.wst.tv/matches","field":"final_score"}],match_status="STATUS_FINAL")
    def test_exact_draw_order_and_four_times(self):
        events=list(self.rows)
        self.assertEqual(snooker_schedule.reconcile(events,NOW,DAYS,slots=self.slots),4)
        self.assertEqual([e["name"] for e in events[-4:]],["Xiao Guodong vs Mark Selby","Chang Bingyu vs Wu Yize","Chris Wakelin vs Judd Trump","Ronnie O'Sullivan vs Shaun Murphy"])
        self.assertEqual([e["start"] for e in events[-4:]],[s["start"] for s in self.slots])
        self.assertEqual(snooker_schedule.reconcile(events,NOW,DAYS,slots=self.slots),0)
    def test_no_fake_final_frames(self):
        for result in ("5 – 4","6 – 6","7 – 0"):
            rows=[dict(e) for e in self.rows];rows[3]["result"]=result
            self.assertEqual(snooker_schedule.reconcile(rows,NOW,DAYS,slots=self.slots),3)
        rows=[dict(e) for e in self.rows];rows[3]["result_source"]=None
        self.assertEqual(snooker_schedule.reconcile(rows,NOW,DAYS,slots=self.slots),3)
    def test_previous_confirmed_quarter_final_survives_rollover(self):
        rows=list(self.rows);snooker_schedule.reconcile(rows,NOW,DAYS,slots=self.slots)
        fresh=[];self.assertEqual(snooker_schedule.reconcile(fresh,NOW,DAYS,previous=rows[-4:],slots=self.slots),4)
        self.assertEqual(fresh,rows[-4:])
if __name__=="__main__":unittest.main()
