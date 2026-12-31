"""Standings coverage, data validation and native competition navigation."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest
from unittest.mock import patch
import fetch_competitions as f

ROOT=pathlib.Path(__file__).resolve().parents[1]
DATA=json.loads((ROOT/'data/competitions.json').read_text())
SEED=json.loads((ROOT/'data/darts-draw-seed.json').read_text())

class CompetitionTests(unittest.TestCase):
 def test_both_views_use_native_shared_view(self):
  for page, prefix in ((ROOT/'index.html','./app/'),(ROOT/'app/index.html','./')):
   text=page.read_text()
   self.assertIn('href="'+prefix+'competition-links.css?v=13"',text)
   version=14 if page==ROOT/'index.html' else 13
   self.assertIn('src="'+prefix+f'competition-links.js?v={version}"',text)
   self.assertIn('data-view="competitions"',text)
   self.assertIn('SportSheetCompetitionLinks?.mount(',text)
   self.assertIn('SportSheetCompetitionLinks?.eventLink(',text)
   self.assertIn('data-competition-select',text)
  self.assertIn('/data/competitions.json',(ROOT/'app/sw.js').read_text())

 def test_all_14_tables_complete(self):
  desktop=(ROOT/'index.html').read_text()
  keys=set(re.findall(r"\['(soccer-[^']+)'\s*,",desktop))
  source=(ROOT/'app/competition-links.js').read_text()
  self.assertEqual(keys,set(re.findall(r"'(soccer-[^']+)'\s*:\s*\{",source)))
  self.assertEqual(keys,set(DATA['tables']))
  self.assertEqual(len(keys),14)
  for _,(key,sizes) in f.LEAGUES.items():
   f.validate_table(DATA['tables'][key],sizes)

 def test_integrity_and_failure_fallback(self):
  old=DATA['tables']['soccer-eng.1']
  bad=json.loads(json.dumps(old))
  bad['groups'][0]['rows'][0]['p']+=1
  with self.assertRaises(ValueError): f.validate_table(bad,[20])
  with patch.object(f,'get',side_effect=OSError('unavailable')):
   key,table=f.refresh_table(('eng.1',f.LEAGUES['eng.1']), DATA['tables'])
  self.assertTrue(table['stale'])
  self.assertEqual(table['groups'],old['groups'])

 def test_bracket_complete_and_confirmed(self):
  f.validate_seed(SEED)
  rounds=f.advance(SEED, SEED['results'])
  self.assertEqual([len(x) for x in rounds],[64,32,16,8,4,2,1])
  self.assertEqual(sum(m[1] is not None for r in rounds for m in r),len(SEED['results']))
  self.assertEqual(rounds[2][0][0],['Luke Littler','Scott Williams'])
  # A live tournament seed advances; check the pending state on a fixed R1/R2 snapshot.
  pending=f.advance(SEED,[r for r in SEED['results'] if max(r['scores'])==3])
  self.assertIsNone(pending[2][0][1])
  self.assertIsNone(pending[-1][0][1])
  self.assertEqual(rounds[1][16][0],['Gian van Veen','Henry Coates'])

 def test_parse_darts_result_only_with_exact_pair_and_final_score(self):
  # Use a fixed pre-result snapshot rather than rely on the current tournament state.
  target=f.pair_key(['Gian van Veen','Henry Coates'])
  invalid=f.pair_key(['Daryl Gurney','Mensur Suljovic'])
  prior=[r for r in SEED['results'] if max(r['scores'])==3 and f.pair_key(r['players']) not in {target,invalid}]
  links=''.join('<a>'+r['players'][0]+' '+str(r['scores'][0])+' '+r['players'][1]+' '+str(r['scores'][1])+'</a>' for r in prior)
  page='<h1>World Championship 2026/27</h1>'+links+'<a>Gian van Veen 3 Henry Coates 0</a><a>Daryl Gurney 2 Mensur Suljovic 1</a>'
  results=f.result_candidates(page,SEED,prior)
  self.assertEqual(len(results),len(prior)+1)
  self.assertEqual(f.result_index(results)[target]['scores'],[3,0])
  self.assertNotIn(invalid,f.result_index(results))
  self.assertEqual(f.advance(SEED,results)[2][8][0][0],'Gian van Veen')
  with self.assertRaises(ValueError): f.result_candidates('<h1>2026/27</h1>',SEED,prior)
  with self.assertRaises(ValueError): f.result_candidates(page+'<a>Gian van Veen 3 Henry Coates 1</a>',SEED,prior)

 @unittest.skipUnless(shutil.which('node'),'Node not installed')
 def test_actual_rendered_views(self):
  script="""
const assert=require('node:assert/strict');
const api=require('./app/competition-links.js');
const data=require('./data/competitions.json');
const dir=api.renderDirectory();
assert.equal(Object.keys(api.tables).length,14);
assert.ok(!dir.includes('target="_blank"')&&!dir.includes('href='));
for(const [k,v] of Object.entries(api.tables)){
 const detail=api.renderDetail(k,data);
 assert(detail.includes('<table'));
 assert(detail.includes('<th scope="col" title="Team" class="team-col">Team</th><th scope="col" title="Points" class="standings-points">Pts</th>'));
 assert.match(detail, /<col class="rank-col"><col class="team-width"><col class="points-col">/);
 assert.equal((detail.match(/<td class="standings-points">/g)||[]).length,data.tables[k].groups.reduce((n,g)=>n+g.rows.length,0));
 assert.equal((detail.match(/<th scope="row"/g)||[]).length,data.tables[k].groups.reduce((n,g)=>n+g.rows.length,0));
 assert.ok(api.eventLink({category:k,competition:k==='soccer-fifa.world'?'FIFA World Cup':v.name}).includes('data-competition="'+k+'"'));
}
const bracket=api.buildBracket(data.darts);
assert.deepEqual(bracket.map(r=>r.length),[64,32,16,8,4,2,1]);
assert.equal(bracket[2][0].slots[0].name,'Luke Littler');
assert.equal(bracket[2][0].slots[1].name,'Scott Williams');
// The production draw advances during the tournament. Test the live winner
// against the recorded score, and the pending branch on a deterministic
// first-two-rounds-only snapshot (those rounds end at three sets).
const result=data.darts.results.find(r=>r.players.includes('Luke Littler')&&r.players.includes('Scott Williams'));
if(result){
 const winner=result.players[result.scores.indexOf(Math.max(...result.scores))];
 assert.equal(bracket[3][0].slots[0].name,winner);
}
const pendingData={...data,darts:{...data.darts,results:data.darts.results.filter(r=>Math.max(...r.scores)===3)}};
const pending=api.buildBracket(pendingData.darts);
assert.equal(pending[3][0].slots[0].name,null);
assert.deepEqual(pending[3][0].slots[0].possible,['Luke Littler','Scott Williams']);
assert.ok(api.renderDetail('darts-world',pendingData,{round:2,half:'top'}).includes('Luke Littler / Scott Williams'));
assert.ok(api.renderDetail('darts-world',data,{round:1,half:'bottom'}).includes('Gian van Veen'));
assert.ok(api.eventLink({category:'darts',competition:'PDC World Championship'}).includes('data-competition="darts-world"'));
assert.equal(api.eventLink({category:'darts',competition:'Premier League Darts'}),'');
assert.equal(api.eventLink({category:'soccer-fifa.world',competition:'International friendly'}),'');
assert.equal(api.eventLink({category:'__proto__'}),'');
"""
  subprocess.run(['node','-e',script],cwd=ROOT,check=True)
 @unittest.skipUnless(shutil.which('node'),'Node not installed')
 def test_contextual_back_and_browser_history(self):
  script="""
const assert=require('node:assert/strict');
const api=require('./app/competition-links.js');
let screen={view:'fixtures',competition:'',drawState:{},chosen:4,nextWeekSelected:true,activeSport:'Football',scrollY:540,groups:[['football',true]]};
const saved=structuredClone(screen);
let entries=[null],index=0,listener;
const history={get state(){return entries[index]},replaceState(s){entries[index]=structuredClone(s)},pushState(s){entries=entries.slice(0,index+1);entries.push(structuredClone(s));index++},back(){if(index){index--;listener({state:entries[index]})}},forward(){if(index+1<entries.length){index++;listener({state:entries[index]})}}};
const browser={history,addEventListener(type,fn){assert.equal(type,'popstate');listener=fn}};
const nav=api.createNavigation(browser,()=>({...screen}),s=>{screen={...s}});
nav.open('soccer-eng.1');
assert.equal(screen.view,'competitions');
assert.equal(nav.backLabel(),'Back to Fixtures');
nav.open('soccer-esp.1');
assert.equal(index,1);
assert.equal(screen.competition,'soccer-esp.1');
nav.back();
assert.equal(index,0);
for(const [k,v] of Object.entries(saved))assert.deepEqual(screen[k],v);
history.forward();
assert.equal(screen.competition,'soccer-esp.1');
history.back();
assert.equal(screen.view,'fixtures');
nav.goView('competitions');
nav.open('darts-world');
assert.equal(nav.backLabel(),'Back to Tables & draws');
nav.back();
assert.equal(screen.competition,'');
assert.equal(screen.view,'competitions');
nav.goView('results');
nav.open('soccer-eng.1');
assert.equal(nav.backLabel(),'Back to Results');
history.back();
assert.equal(screen.view,'results');
const html=api.renderDetail('soccer-eng.1',null,{},'Back to Fixtures');
assert.equal((html.match(/data-competition-back/g)||[]).length,2);
assert.equal((html.match(/Back to Fixtures/g)||[]).length,2);
"""
  subprocess.run(['node','-e',script],cwd=ROOT,check=True)
 @unittest.skipUnless(shutil.which('node'),'Node not installed')
 def test_loading_preserves_back_controls(self):
  script="""
const assert=require('node:assert/strict');
const api=require('./app/competition-links.js');
const data=require('./data/competitions.json');
let writes=0,html='',resolve;
const content={innerHTML:''};
const root={dataset:{},get innerHTML(){return html},set innerHTML(value){html=value;writes++},querySelector(selector){assert.equal(selector,'[data-competition-content]');return content}};
global.fetch=()=>new Promise(r=>resolve=r);
(async()=>{
 api.mount(root,'soccer-eng.1','data/competitions.json',{},'Back to Fixtures');
 assert.equal(writes,1);
 assert.match(html,/Back to Fixtures/);
 assert.match(content.innerHTML,/Loading/);
 resolve({ok:true,json:async()=>data});
 await new Promise(setImmediate);
 assert.equal(writes,1,'Async refresh must not replace the navigation controls');
 assert.match(content.innerHTML,/<table/);
})().catch(err=>{console.error(err);process.exitCode=1});
"""
  subprocess.run(['node','-e',script],cwd=ROOT,check=True)
 @unittest.skipUnless(shutil.which('node'),'Node not installed')
 def test_draw_grid_alignment_all_rounds_and_halves(self):
  script="""
const assert=require('node:assert/strict');
const api=require('./app/competition-links.js');
const data=require('./data/competitions.json');
for(const half of ['top','bottom']){
 for(let round=0;round<7;round++){
  const html=api.renderDetail('darts-world',data,{round,half});
  const rows=Math.max(1,32/(2**round));
  assert.ok(html.includes('--draw-rows:'+rows+'"'));
  const slots=[...html.matchAll(/class="draw-slot" data-match="R(\\d+) · (\\d+)" data-feed="([^"]+)"( data-incoming)? style="--draw-row:(\\d+);--draw-span:(\\d+)"/g)].map(m=>({round:+m[1],id:+m[2],feed:m[3],incoming:!!m[4],row:+m[5],span:+m[6]}));
  const columns=Math.min(3,7-round);
  assert.ok(html.includes('--draw-columns:'+columns+';'));
  const group=i=>slots.filter(s=>s.round===i+1);
  for(let col=0;col<columns;col++){
   const current=group(round+col);
   assert.equal(current.length,Math.max(1,rows/(2**col)));
   assert.equal(current.reduce((n,s)=>n+s.span,0),rows);
   assert.ok(current.every((s,j)=>s.row===1+j*s.span));
   for(const s of current){
    assert.equal(s.incoming,col>0);
    if(col===columns-1){assert.equal(s.feed,'none');continue;}
    const parent=group(round+col+1).find(p=>p.id===Math.ceil(s.id/2));
    assert.ok(parent,'actual parent match exists in the visible next column');
    assert.ok(s.row>=parent.row&&s.row+s.span<=parent.row+parent.span);
    if(round+col===5){
     assert.equal(s.feed,'direct');assert.equal(s.row,parent.row);assert.equal(s.span,parent.span);
    }else{
     assert.equal(s.feed,s.id%2===1?'upper':'lower');
     assert.equal(parent.span,2*s.span);
     assert.equal(s.row,parent.row+(s.id%2===1?0:s.span));
    }
   }
  }
 }
}
"""
  subprocess.run(['node','-e',script],cwd=ROOT,check=True)
  css=(ROOT/'app/competition-links.css').read_text()
  self.assertIn('grid-template-rows:subgrid',css)
  self.assertNotIn('.draw-round:nth-child(2) .draw-matches',css)
if __name__=='__main__':unittest.main()

class StandingsZoneTests(unittest.TestCase):
 @unittest.skipUnless(shutil.which('node'),'Node not installed')
 def test_season_specific_zones_and_rendering(self):
  script="""
const assert=require('node:assert/strict');
const api=require('./app/competition-links.js'), data=require('./data/competitions.json');
function z(key,rank,group=0){const t=data.tables[key];return api.zoneAt(api.zoneRules(key,t,t.groups[group]),rank)}
const cases=[
 ['soccer-eng.1',1,'ucl'],['soccer-eng.1',5,'uel'],['soccer-eng.1',7,'possible'],['soccer-eng.1',17,''],['soccer-eng.1',18,'relegate'],
 ['soccer-eng.2',2,'promote'],['soccer-eng.2',3,'playoff'],['soccer-eng.2',8,'playoff'],['soccer-eng.2',9,''],['soccer-eng.2',22,'relegate'],
 ['soccer-esp.1',18,'relegate'],['soccer-ita.1',18,'relegate'],
 ['soccer-ger.1',16,'relplay'],['soccer-fra.1',4,'uclq'],['soccer-fra.1',16,'relplay'],
 ['soccer-por.1',3,'uclq'],['soccer-por.1',4,'uel'],['soccer-por.1',16,'relplay'],
 ['soccer-ned.1',2,'uclq'],['soccer-ned.1',3,'uel'],['soccer-ned.1',7,'europeplay'],['soccer-ned.1',8,''],
 ['soccer-bel.1',16,''],['soccer-bel.1',17,'relegate'],['soccer-wsl',13,'relplay'],['soccer-wsl',14,'relegate'],
 ['soccer-uefa.champions',8,'knockout'],['soccer-uefa.champions',9,'knockplay'],['soccer-uefa.europa',25,'eliminated'],
 ['soccer-fifa.world',3,'third']
];
for(const [key,rank,expected] of cases)assert.equal(z(key,rank),expected,key+' '+rank);
assert.equal(z('soccer-nations',3,0),'crosssafe');assert.equal(z('soccer-nations',4,4),'relplay');assert.equal(z('soccer-nations',3,12),'promote');
const old={...data.tables['soccer-eng.2'],season:'2025/26'};
assert.equal(api.zoneRules('soccer-eng.2',old,old.groups[0]).length,0);
const missing={...data.tables['soccer-eng.2'].groups[0],rows:[]};
assert.equal(api.zoneRules('soccer-eng.2',data.tables['soccer-eng.2'],missing).length,0);
const html=api.renderDetail('soccer-eng.2',data);
assert.equal((html.match(/<tr class="zone-playoff">/g)||[]).length,6);
assert.equal((html.match(/<tr class="zone-promote">/g)||[]).length,2);
assert.equal((html.match(/<tr class="zone-relegate">/g)||[]).length,3);
assert(html.includes('Automatic promotion')&&html.includes('3–8 enter'));
"""
  subprocess.run(['node','-e',script],cwd=ROOT,check=True)
