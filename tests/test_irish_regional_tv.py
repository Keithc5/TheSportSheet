import datetime as dt
import unittest
from unittest.mock import patch
import secondary_audit as audit

NOW=dt.datetime(2026,12,30,10,tzinfo=dt.timezone.utc)
HEADER="Football TV Schedules in Ireland. There are 2 football matches on TV in Ireland on Wednesday, December 30, 2026: "
TEXT=HEADER+"Fulham vs Arsenal will be shown live on NOW ROI, Sky Sports+ app, Sky Sports Football, Sky Sports UHD 2, with kick-off at 19:30. Ipswich Town vs Chelsea will be shown live on Sky Sports+ app, Sky Sports Cricket, NOW ROI, with kick-off at 20:15. Leagues on TV this week"
def event(name,time,channel):
    return dict(id=name,category="soccer-eng.1",sport="Football",name=name,start="2026-12-30T"+time+":00+00:00",channel=channel,tv_verification="cross-checked-dated-irish-listing")
class RegionalTVTests(unittest.TestCase):
 def test_irish_summary_date_and_explicit_stream_distinction(self):
    rows=audit.fotmob_today(TEXT,NOW)
    self.assertEqual(len(rows),2)
    self.assertEqual(rows[0]["channels"],["Sky Sports+ (stream)","Sky Sports Football"])
    self.assertEqual(audit.fotmob_today(TEXT.replace("Ireland","United Kingdom"),NOW),[])
    self.assertEqual(audit.fotmob_today(TEXT,NOW+dt.timedelta(days=1)),[])
    self.assertEqual(audit.fotmob_today(TEXT.replace("Sky Sports+ app","Sky Sports+ HD"),NOW)[0]["channels"][0],"Sky Sports+")
 def test_regional_confirmation_retains_unconfirmed_extra(self):
    es=[event("Fulham vs Arsenal","19:30","Sky Sports Football / Sky Sports+ (stream)"),event("Ipswich Town vs Chelsea","20:15","Sky Sports+ (stream)")]
    report=audit.regional_tv_audit(es,TEXT,NOW)
    self.assertEqual(report["confirmed_existing"],2)
    self.assertEqual(len(report["additional_unconfirmed"]),1)
    self.assertEqual(report["additional_unconfirmed"][0]["channels"],["Sky Sports Cricket"])
    self.assertEqual(es[1]["channel"],"Sky Sports+ (stream)")
    self.assertEqual(report["updated_channels"],0)
 def test_ambiguous_or_mismatched_time_is_not_confirmation(self):
    e=event("Fulham vs Arsenal","19:30","Sky Sports Football")
    self.assertEqual(audit.regional_tv_audit([e,{**e,"id":"duplicate"}],TEXT,NOW)["confirmed_existing"],0)
    self.assertEqual(audit.regional_tv_audit([{**e,"start":"2026-12-30T19:31:00+00:00"}],TEXT,NOW)["confirmed_existing"],0)
 def test_order_is_not_channel_conflict(self):
    e=event("Fulham vs Arsenal","19:30","Sky Sports Main Event / Sky Sports Football")
    row=dict(category="soccer-eng.1",name=e["name"],date="2026-12-30",time="19:30",channels=["Sky Sports Main Event","Sky Sports Football"])
    sky=dict(date=row["date"],time=row["time"],teams=list(audit.pair(e)),channels=["Sky Sports Football","Sky Sports Main Event"])
    with patch.object(audit,"irish_tv",return_value=[row]),patch.object(audit.fetch,"_sky_guide_entries",return_value=[sky]):
        changed,r=audit.tv_audit([e],NOW,lambda url:"")
    self.assertEqual(changed,0);self.assertEqual(r["conflicts"],[])
    self.assertNotEqual(audit.channel_set("Sky Sports+"),audit.channel_set("Sky Sports+ (stream)"))

 def test_only_exact_regional_confirmation_reclassifies_disagreement(self):
    e=event("Fulham vs Arsenal","19:30","Sky Sports Football / Sky Sports+ (stream)")
    reg=audit.regional_tv_audit([e],TEXT,NOW)
    c=dict(name=e["name"],category=e["category"],date="2026-12-30",time="19:30",confirmed=e["channel"],candidate="Sky Sports Main Event")
    report=audit.categorise_regional_disagreements(dict(status="partial",conflicts=[c,{**c,"date":"2027-01-03"}]),reg)
    self.assertEqual(len(report["regional_confirmed_disagreements"]),1)
    self.assertEqual(len(report["conflicts"]),1)
    self.assertEqual(report["status"],"partial")
 def test_blocked_snooker_source_is_not_retried(self):
    calls=[]
    def fetch(url):calls.append(url);return ""
    previous={"checks":{"snooker_masters":{"status":"error","message":"robots contains undecodable directive","checked_at":"2026-12-30T09:00:00+00:00"}}}
    e=dict(category="snooker-masters",name="A vs B",start="2027-01-10T13:00:00+00:00")
    _,r=audit.run([e],NOW,fetcher=fetch,previous=previous)
    self.assertNotIn(audit.snooker_results.URL,calls)
    record=r["checks"]["snooker_masters"]
    self.assertEqual(record["status"],"blocked")
    self.assertTrue(record["access_recheck_required"])
    self.assertEqual(record["checked_at"],"2026-12-30T09:00:00+00:00")
