import datetime as dt
import unittest
import f1_results
NOW=dt.datetime(2027,3,14,23,tzinfo=dt.timezone.utc)
class F1(unittest.TestCase):
 def test_explicit_classification(self):
    e={"name":"Bahrain Grand Prix — Race","category":"racing-f1","session":"Race","start":"2027-03-14T15:00:00+00:00"}
    r={"raceName":"Bahrain Grand Prix","round":"1","date":"2027-03-14","time":"15:00:00Z"}
    rows=[{"position":str(i),"status":"Finished","Driver":{"givenName":"Test","familyName":str(i)}} for i in range(1,21)]
    def get(url):return [{**r,"Results":rows}] if "results.json" in url else [r]
    self.assertEqual(f1_results.run([e],NOW,get)[0],1)
    self.assertEqual(e["result"],"Winner: Test 1")
    self.assertIn("CC BY-NC-SA",e["result_attribution"])
 def test_mismatched_times_do_not_change_fixture(self):
    e={"name":"Bahrain Grand Prix — Race","category":"racing-f1","session":"Race","start":"2027-03-14T15:00:00+00:00"}
    r={"raceName":"Bahrain Grand Prix","round":"1","date":"2027-03-14","time":"16:00:00Z"}
    self.assertEqual(f1_results.run([e],NOW,lambda url:[r])[0],0)
    self.assertNotIn("completed",e)
if __name__=="__main__":unittest.main()
