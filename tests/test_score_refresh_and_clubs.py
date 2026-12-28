import datetime as dt
import json
import pathlib
import subprocess
import shutil
import unittest
import fetch

class ScoreAndClubTests(unittest.TestCase):
 def test_nfl_overtime_requires_explicit_final(self):
  for status,expected in [
   ({'period':5,'type':{'completed':True}},True),
   ({'type':{'completed':True,'shortDetail':'Final/OT'}},True),
   ({'type':{'completed':True,'detail':'Final/2OT'}},True),
   ({'period':4,'type':{'completed':True,'detail':'Final'}},False),
   ({'period':5,'type':{'completed':False,'detail':'OT'}},False)]:
   self.assertEqual(fetch.nfl_overtime(status),expected)
 def test_preserve_final_not_overwrite_new_result(self):
  old={'id':'football-nfl-test','category':'football-nfl','name':'A vs B','start':'2026-12-27T18:00:00+00:00','completed':True,'result':'23 – 20','overtime':True}
  days=[dt.date(2026,12,27)]
  for new in [[],[{**old,'completed':False,'result':None}]]:
   self.assertEqual(fetch.retain_final_scores(new,[old],days),[old['id']])
   self.assertEqual(new[0]['result'],old['result'])
   self.assertTrue(new[0]['overtime'])
   self.assertEqual(new[0]['verification'],'stale-source-fallback')
  updated=[{**old,'result':'24 – 20'}]
  self.assertEqual(fetch.retain_final_scores(updated,[old],days),[])
  self.assertEqual(updated[0]['result'],'24 – 20')
  cancelled=[{**old,'completed':False,'result':None,'match_status':'STATUS_POSTPONED'}]
  self.assertEqual(fetch.retain_final_scores(cancelled,[old],days),[])
  self.assertEqual(fetch.retain_final_scores([], [old], [dt.date(2027,1,1)]),[])
 def test_six_club_semifinals_and_durable_ot(self):
  rows=json.loads((fetch.ROOT/'data/verified-fixtures.json').read_text())
  matches=[e for e in rows if e['category']=='gaa' and 'Club Football' in e['competition'] and e['start'][:10] in ('2027-01-02','2027-01-03')]
  self.assertEqual(len(matches),6)
  fetch.attach_gaa_crests(matches)
  for e in matches:
   self.assertEqual(len(e['team_counties']),2)
   self.assertTrue(all(e['team_counties']))
   self.assertTrue(all(e['team_colours']))
  other={'category':'gaa','competition':'Other Club Football','id':'different','name':'Milltown vs Ardagh'}
  fetch.attach_gaa_crests([other])
  self.assertEqual(other['team_counties'],['',''])
  e={'id':'football-nfl-401873149','category':'football-nfl','name':'Baltimore Ravens vs Cleveland Browns','start':'2026-12-27T18:00:00+00:00','completed':True,'result':'23 – 20'}
  fetch.attach_verified_overtime([e])
  self.assertTrue(e['overtime'])
  wrong={**e,'result':'20 – 23'};wrong.pop('overtime')
  fetch.attach_verified_overtime([wrong]);self.assertNotIn('overtime',wrong)
 def test_verified_missing_final_fills_only_matching_fixture(self):
  e={'id':'football-nfl-401873154','name':'Dallas Cowboys vs Jacksonville Jaguars','category':'football-nfl','start':'2026-12-28T01:20:00+00:00','completed':False,'result':None,'live':True,'live_score':'24 – 27'}
  fetch.attach_verified_overtime([e])
  self.assertTrue(e['completed'])
  self.assertEqual(e['result'],'24 – 30')
  self.assertNotIn('live_score',e)
  self.assertEqual(e['result_verification'],'cross-referenced-final')
  conflicting={**e,'result':'27 – 30'}
  fetch.attach_verified_overtime([conflicting]);self.assertEqual(conflicting['result'],'27 – 30')
 @unittest.skipUnless(shutil.which('node'),'Node not installed')
 def test_dummy_polling_transitions(self):
  code=r"""
const assert=require('node:assert/strict');
const api=require('./app/competition-links.js');
let now=Date.parse('2026-12-27T18:00:00Z'), visible=true, online=true, calls=0, fail=false;
const start=new Date(now).toISOString();
let rows=[{category:'football-nfl',start,completed:false}];
assert.equal(api.nextRefreshMs(rows,now),30000);
const refresh=api.createScoreRefresh({load:async()=>{calls++;return !fail},events:()=>rows,visible:()=>visible,online:()=>online,now:()=>now});
(async()=>{
 await refresh.check(true);assert.equal(calls,1);
 now+=15000;await refresh.check();assert.equal(calls,1);
 now+=15000;rows[0].live=true;rows[0].live_score='7 – 0';await refresh.check();assert.equal(calls,2);
 assert.equal(api.fixtureResult(rows[0]),'7 – 0');assert.equal(api.nextRefreshMs(rows,now),15000);
 now+=15000;rows[0]={...rows[0],completed:true,result:'23 – 20',overtime:true};await refresh.check();
 assert.equal(api.fixtureResult(rows[0]),'23 – 20 (OT)');assert.equal(api.nextRefreshMs(rows,now),300000);
 visible=false;now+=300000;await refresh.check();assert.equal(calls,3);
 visible=true;online=false;await refresh.check(true);assert.equal(calls,3);
 online=true;fail=true;await refresh.check(true);assert.equal(calls,4);
 now+=15000;await refresh.check();assert.equal(calls,4);
 now+=15000;await refresh.check();assert.equal(calls,5);
 now+=30000;await refresh.check();assert.equal(calls,5);
 now+=30000;fail=false;await refresh.check();assert.equal(calls,6);
 const v=api.snapshotVersion({updated:'2026-12-28',dataRevision:'x'});
 const marker=async()=>({ok:true,json:async()=>({version:v})});
 assert.equal(await api.shouldFetchSnapshot('marker',v,now,marker,now),false);
 assert.equal(await api.shouldFetchSnapshot('marker',v,now,marker,now+300000),true);
 assert.equal(await api.shouldFetchSnapshot('marker','old',now,marker,now),true);
 assert.ok(api.snapshotTime({updated:'2026-12-27'})<api.snapshotTime({updated:'2026-12-28'}));
 assert.equal(api.snapshotTime({updated:'2026-12-28T15:00:00Z',dataRevision:'2026-12-28T21:00:00Z'}),Date.parse('2026-12-28T21:00:00Z'));
 const teams=api.gaaMatch({category:'gaa',name:'A vs B',team_counties:['Galway','Cork'],team_colours:[['#ffffff','#123456'],[]]});
 assert.match(api.gaaMark(teams[0]),/linear-gradient/);
 assert.match(api.gaaName(teams[0]),/\(Galway\)/);
})().catch(err=>{console.error(err);process.exit(1)});
"""
  subprocess.run(['node','-e',code],cwd=fetch.ROOT,check=True)
