"""Exercise date navigation with the actual desktop and mobile inline scripts."""
import pathlib
import shutil
import subprocess
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]

class ResultsNavigationTests(unittest.TestCase):
 @unittest.skipUnless(shutil.which('node'),'Node not installed')
 def test_results_date_navigation(self):
  script=r"""
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const api=require('./app/competition-links.js');
const now=Date.parse('2026-12-23T12:00:00Z');
class FixedDate extends Date { constructor(...args){super(...(args.length?args:[now]))} static now(){return now} }
function harness(path){
 const nodes=new Map();
 function el(id){if(!nodes.has(id))nodes.set(id,{dataset:{},innerHTML:'',value:'',selectedOptions:[{textContent:'Ireland / Dublin'}],classList:{toggle(){}},setAttribute(){},addEventListener(){},querySelectorAll(){return []},replaceChildren(){}});return nodes.get(id)}
 const doc={getElementById:el,querySelectorAll(){return []},addEventListener(){}};
 const browser={SportSheetCompetitionLinks:{...api,mount(){}},history:{state:null,replaceState(s){this.state=s},pushState(s){this.state=s}},addEventListener(){},scrollTo(){},scrollY:0};
 const ctx=vm.createContext({document:doc,window:browser,localStorage:{getItem(){return null},setItem(){}},Date:FixedDate,Intl,navigator:{},fetch:()=>new Promise(()=>{}),setInterval(){}});
 vm.runInContext(fs.readFileSync(path,'utf8').match(/<script>([\s\S]+)<\/script>/)[1],ctx);
 return {el,run:code=>vm.runInContext(code,ctx)};
}
const sample=[
 {id:'sun',category:'darts',sport:'Darts',competition:'PDC World Championship',name:'Sunday A v Sunday B',start:'2026-12-20T15:00:00Z',completed:true,result:'3-1'},
 {id:'mon',category:'darts',sport:'Darts',competition:'PDC World Championship',name:'Monday A v Monday B',start:'2026-12-21T15:00:00Z',completed:true,result:'3-2'},
 {id:'future',category:'darts',sport:'Darts',competition:'PDC World Championship',name:'Future A v Future B',start:'2026-12-24T15:00:00Z'}
];
let desktop=harness('index.html');
desktop.run('events='+JSON.stringify(sample)+'; selectWeek(true); competitionNavigation.goView("results")');
assert.equal(desktop.el('days').hidden,false);
assert.equal(desktop.el('resultsWeekNavigation').hidden,false);
assert.equal(desktop.el('weekNavigation').hidden,true);
assert.match(desktop.el('days').innerHTML,/data-day="3" aria-pressed="false" disabled/);
desktop.run('resultChosen=0; render()');
assert.match(desktop.el('events').innerHTML,/Monday A/);
assert.doesNotMatch(desktop.el('events').innerHTML,/Sunday A|Future A/);
desktop.el('previousResultsWeek').onclick();
assert.match(desktop.el('events').innerHTML,/Sunday A/);
assert.doesNotMatch(desktop.el('events').innerHTML,/Monday A/);
desktop.run('activeSport="Rugby";render()');
assert.match(desktop.el('events').innerHTML,/No results or past events/);
desktop.run('activeSport="";competitionNavigation.goView("fixtures")');
assert.equal(desktop.run('nextWeekSelected'),true);
assert.equal(desktop.el('resultsWeekNavigation').hidden,true);
desktop.run('competitionNavigation.goView("results");displayZone="Australia/Sydney";selectResultsWeek(0)');
assert.match(desktop.el('days').innerHTML,/Wed,? 23 Dec/);
assert.equal(desktop.el('nextResultsWeek').disabled,true);

let mobile=harness('app/index.html');
mobile.run('events='+JSON.stringify(sample)+'; view="results";dayOffset=1;selectedDay="2026-12-28";render()');
assert.equal(mobile.run('selectedDay'),'2026-12-23');
assert.match(mobile.el('days').innerHTML,/data-day="2026-12-24" aria-pressed="false" disabled/);
mobile.run('selectedDay="2026-12-21";render()');
assert.match(mobile.el('fixtures').innerHTML,/Monday A/);
assert.doesNotMatch(mobile.el('fixtures').innerHTML,/Sunday A|Future A/);
mobile.run('dayOffset=-1;selectedDay="2026-12-20";render()');
assert.match(mobile.el('fixtures').innerHTML,/Sunday A/);
assert.doesNotMatch(mobile.el('fixtures').innerHTML,/Monday A/);
"""
  subprocess.run(['node','-e',script],cwd=ROOT,check=True)
