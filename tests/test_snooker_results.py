import datetime as dt
import unittest
import snooker_results as s
NOW=dt.datetime(2027,1,13,22,tzinfo=dt.timezone.utc)
def table(rows):
    p=s.Table()
    p.feed("<h1>Masters</h1><p>10-17 Jan 2027</p><table>"+"".join("<tr>"+"".join("<td>"+c+"</td>" for c in r)+"</tr>" for r in rows)+"</table>")
    return "".join(p.parts)
def event(name,start,detail="First round · Best of 11 frames"):
    return dict(id=name,category="snooker-masters",name=name,start=start,detail=detail)
class MastersResults(unittest.TestCase):
 def test_dated_named_fixture_and_exact_start(self):
    text=table([["Round 1(Last 16; Best of 11)"],["4","","Judd Trump [4]","","v","","","Mark J Williams [9]","","2027-01-11 13:00:00Z"]])
    e=event("Judd Trump vs Mark Williams","2027-01-11T13:00:00+00:00")
    changed,a=s.audit([e],text,NOW)
    self.assertEqual(changed,0);self.assertEqual(a["exact_start_times"],1)
 def test_completed_score_reversed_attached_only_to_correct_round(self):
    text=table([["Round 1(Last 16; Best of 11)"],["4","Mark J Williams [9]","6","-","4","Judd Trump [4]"]])
    e=event("Judd Trump vs Mark Williams","2027-01-11T13:00:00+00:00")
    changed,a=s.audit([e],text,NOW)
    self.assertEqual(changed,1);self.assertEqual(e["result"],"4 – 6")
    self.assertEqual(e["result_source"],s.URL)
    f=event("Judd Trump vs Mark Williams","2027-01-15T13:00:00+00:00","Quarter-final · Best of 11 frames")
    self.assertEqual(s.audit([f],text,NOW)[0],0)
 def test_unfinished_frames_and_placeholders_never_published(self):
    text=table([["Round 1(Last 16; Best of 11)"],["Judd Trump [4]","5","-","3","Mark J Williams [9]"],
                ["To be decided","v","To be decided","2027-01-13 13:00:00Z"]])
    self.assertEqual(s.parse(text),[])
    self.assertEqual(s.parse(text.replace("2027","2026")),[])
 def test_duplicate_rows_and_conflicts_do_not_publish(self):
    row=["Judd Trump","6","-","3","Mark J Williams"]
    text=table([["Round 1(Last 16; Best of 11)"],row,row])
    e=event("Judd Trump vs Mark Williams","2027-01-11T13:00:00+00:00")
    n,a=s.audit([e],text,NOW)
    self.assertEqual(n,0);self.assertEqual(len(a["conflicts"]),1)
