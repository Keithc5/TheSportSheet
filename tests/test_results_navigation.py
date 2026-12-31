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
const tv=require('./app/tv-channels.js');
let now=Date.parse('2026-12-23T12:00:00Z');
class FixedDate extends Date { constructor(...args){super(...(args.length?args:[now]))} static now(){return now} }
function harness(path){
 const nodes=new Map();
 function el(id){if(!nodes.has(id))nodes.set(id,{dataset:{},innerHTML:'',value:'',selectedOptions:[{textContent:'Ireland / Dublin'}],classList:{toggle(){}},setAttribute(){},addEventListener(){},querySelectorAll(){return []},replaceChildren(){}});return nodes.get(id)}
 const doc={getElementById:el,querySelectorAll(){return []},addEventListener(){}};
 const browser={SportSheetTVChannels:tv,SportSheetCompetitionLinks:{...api,mount(){}},history:{state:null,replaceState(s){this.state=s},pushState(s){this.state=s}},addEventListener(){},scrollTo(){},scrollY:0};
 const ctx=vm.createContext({document:doc,window:browser,localStorage:{getItem(){return null},setItem(){}},Date:FixedDate,Intl,navigator:{},fetch:()=>new Promise(()=>{}),setInterval(){}});
 vm.runInContext(fs.readFileSync(path,'utf8').match(/<script>([\s\S]+)<\/script>/)[1],ctx);
 return {el,run:code=>vm.runInContext(code,ctx)};
}
const sample=[
 {id:'sun',category:'darts',sport:'Darts',competition:'PDC World Championship',name:'Sunday A v Sunday B',start:'2026-12-20T15:00:00Z',completed:true,result:'3-1'},
 {id:'mon',category:'darts',sport:'Darts',competition:'PDC World Championship',name:'Monday A v Monday B',start:'2026-12-21T15:00:00Z',completed:true,result:'3-2'},
 {id:'future',category:'darts',sport:'Darts',competition:'PDC World Championship',name:'Future A v Future B',start:'2026-12-24T15:00:00Z'},
 {id:'second-weekend',category:'darts',sport:'Darts',competition:'PDC World Championship',name:'Second weekend A v Second weekend B',start:'2027-01-03T15:00:00Z'}
];
const nfl={id:'nfl',category:'football-nfl',sport:'NFL',competition:'NFL',name:'Buffalo Bills vs Chicago Bears',start:'2026-12-20T15:00:00Z',completed:true,result:'34 – 28'};
const soccer={id:'football',category:'soccer-eng.1',sport:'Football',competition:'Premier League',name:'Liverpool vs Tottenham Hotspur',start:'2026-12-20T17:00:00Z',completed:true,result:'2 – 1'};
function assertCentred(html,first,score,second){
 assert.ok(html.indexOf(first)>=0&&html.indexOf(first)<html.indexOf('>'+score+'</span>')&&html.indexOf('>'+score+'</span>')<html.indexOf(second),html);
 assert.equal((html.match(/class="fixture-final-score"/g)||[]).length,1);
 assert.doesNotMatch(html,/Final [0-9]/);
}
let desktop=harness('index.html');
desktop.run('events='+JSON.stringify(sample)+'; fixtureDay="2027-01-03"; render()');
assert.equal(desktop.run('calendarDates()[0]'),'2026-12-23');
assert.equal(desktop.run('calendarDates().at(-1)'),'2027-01-03');
assert.match(desktop.el('days').innerHTML,/data-day="2027-01-03" aria-pressed="true"/);
assert.match(desktop.el('events').innerHTML,/Second weekend A/);
assert.doesNotMatch(desktop.el('days').innerHTML,/data-week|2027-01-04/);
desktop.run('competitionNavigation.goView("results")');
assert.equal(desktop.el('days').hidden,false);
assert.equal(desktop.run('selectedDate()'),'2026-12-23');
assert.equal(desktop.run('calendarDates(true)[0]'),'2026-12-14');
assert.doesNotMatch(desktop.el('days').innerHTML,/2026-12-24|disabled/);
desktop.run('resultDay="2026-12-21"; render()');
assert.match(desktop.el('events').innerHTML,/Monday A/);
assert.doesNotMatch(desktop.el('events').innerHTML,/Sunday A|Future A/);
desktop.run('resultDay="2026-12-20";render()');
assert.match(desktop.el('events').innerHTML,/Sunday A/);
assert.doesNotMatch(desktop.el('events').innerHTML,/Monday A/);
desktop.run('activeSport="Rugby";render()');
assert.match(desktop.el('events').innerHTML,/No results or past events/);
desktop.run('activeSport="";competitionNavigation.goView("fixtures")');
assert.equal(desktop.run('selectedDate()'),'2027-01-03');
desktop.run('displayZone="Australia/Sydney";resultDay="2026-12-23";competitionNavigation.goView("results")');
assert.match(desktop.el('days').innerHTML,/data-day="2026-12-23"/);
desktop.run('resultDay="2026-12-24";render()');assert.equal(desktop.run('selectedDate()'),'2026-12-23');
for(const [e,first,second] of [[nfl,'Buffalo Bills','Chicago Bears'],[soccer,'Liverpool','Tottenham Hotspur']]){
 const html=desktop.run('renderCompactEvent('+JSON.stringify(e)+',Date.now())');assertCentred(html,first,e.result,second);
 const upcoming=desktop.run('renderCompactEvent('+JSON.stringify({...e,completed:false})+',Date.now())');assert.match(upcoming,/>VS<\/span>/);assert.doesNotMatch(upcoming,/fixture-final-score/);assert.match(upcoming,/Score not yet confirmed/);
 const future=desktop.run('renderCompactEvent('+JSON.stringify({...e,start:'2026-12-24T15:00:00Z',completed:false})+',Date.now())');assert.doesNotMatch(future,/Score not yet confirmed/);
 const unknown=desktop.run('renderCompactEvent('+JSON.stringify({...e,result:null})+',Date.now())');assert.match(unknown,/score not confirmed/);
 const cached=desktop.run('renderCompactEvent('+JSON.stringify({...e,verification:'stale-source-fallback',data_warning:'Source request failed'})+',Date.now())');assertCentred(cached,first,e.result,second);assert.match(cached,/Last known data/);
}

let mobile=harness('app/index.html');
mobile.run('events='+JSON.stringify(sample)+';selectedDay="2027-01-03";render()');
assert.equal(mobile.run('days()[0]'),'2026-12-23');
assert.equal(mobile.run('days().at(-1)'),'2027-01-03');
assert.match(mobile.el('days').innerHTML,/data-day="2027-01-03" aria-pressed="true"/);
assert.match(mobile.el('fixtures').innerHTML,/Second weekend A/);
assert.doesNotMatch(mobile.el('days').innerHTML,/data-week|2027-01-04/);
mobile.run('competitionNavigation.goView("results")');
assert.equal(mobile.run('selectedDay'),'2026-12-23');
assert.equal(mobile.run('days()[0]'),'2026-12-14');
assert.doesNotMatch(mobile.el('days').innerHTML,/2026-12-24|disabled|data-week/);
mobile.run('selectedDay="2026-12-21";render()');
assert.match(mobile.el('fixtures').innerHTML,/Monday A/);
assert.doesNotMatch(mobile.el('fixtures').innerHTML,/Sunday A|Future A/);
mobile.run('selectedDay="2026-12-20";render()');
assert.match(mobile.el('fixtures').innerHTML,/Sunday A/);
assert.doesNotMatch(mobile.el('fixtures').innerHTML,/Monday A/);
mobile.run('competitionNavigation.goView("fixtures")');assert.equal(mobile.run('selectedDay'),'2027-01-03');
mobile.run('competitionNavigation.goView("results")');assert.equal(mobile.run('selectedDay'),'2026-12-20');
mobile.run('selectedDay="2026-12-06";render()');assert.equal(mobile.run('selectedDay'),'2026-12-23');
for(const [e,first,second] of [[nfl,"Buffalo Bills","Chicago Bears"],[soccer,"Liverpool","Tottenham Hotspur"]]){
 mobile.run("events="+JSON.stringify([e])+";selectedDay=\"2026-12-20\";render()");assertCentred(mobile.el("fixtures").innerHTML,first,e.result,second);
 mobile.run('events='+JSON.stringify([{...e,completed:false}])+';render()');assert.match(mobile.el('fixtures').innerHTML,/Score not yet confirmed/);assert.doesNotMatch(mobile.el('fixtures').innerHTML,/fixture-final-score/);
 mobile.run('events='+JSON.stringify([{...e,verification:'stale-source-fallback',data_warning:'Source request failed'}])+';render()');assertCentred(mobile.el('fixtures').innerHTML,first,e.result,second);assert.match(mobile.el('fixtures').innerHTML,/Last known data/);
}
// Seven results under one competition heading, with the original TV and favourites.
const seven=Array.from({length:7},(_,i)=>({...soccer,id:'pl-'+i,channel:'Sky Sports Main Event / Sky Sports+ (stream)'}));
mobile.run('events='+JSON.stringify(seven)+';selectedDay="2026-12-20";render()');
let slim=mobile.el('fixtures').innerHTML;
assert.equal((slim.match(/class="phone-competition-heading"/g)||[]).length,1);
assert.equal((slim.match(/class="fixture football fixture-finished"/g)||[]).length,7);
assert.equal((slim.match(/class="fixture-final-score"/g)||[]).length,7);
assert.equal((slim.match(/class="channel-number">401<\/span>/g)||[]).length,7);
assert.equal((slim.match(/Sky Sports\+ stream/g)||[]).length,7);
assert.equal((slim.match(/data-fav="pl-/g)||[]).length,7);
assert.equal((slim.match(/data-competition="soccer-eng.1"/g)||[]).length,1);
assert.doesNotMatch(slim,/class="meta"/);
mobile.run('events='+JSON.stringify([...seven,nfl])+';render()');
assert.equal((mobile.el('fixtures').innerHTML.match(/class="phone-competition-heading"/g)||[]).length,2);

for(const [date,end] of [['2026-12-28','2027-01-10'],['2026-12-31','2027-01-10'],['2027-01-03','2027-01-10'],['2027-01-04','2027-01-17']]){
 now=Date.parse(date+'T12:00:00Z');
 desktop.run('displayZone="Europe/Dublin";activeView="fixtures";fixtureDay=null;render()');
 mobile.run('zone="Europe/Dublin";view="fixtures";selectedDay=dayKey(new Date());render()');
 assert.equal(desktop.run('calendarDates()[0]'),date);assert.equal(desktop.run('calendarDates().at(-1)'),end);
 assert.equal(mobile.run('days()[0]'),date);assert.equal(mobile.run('days().at(-1)'),end);
}
now=Date.parse('2026-12-31T23:30:00Z');
desktop.run('displayZone="Australia/Sydney";render()');mobile.run('zone="Australia/Sydney";render()');
assert.equal(desktop.run('calendarDates()[0]'),'2027-01-01');assert.equal(mobile.run('days()[0]'),'2027-01-01');
assert.equal(desktop.run('calendarDates().at(-1)'),'2027-01-10');assert.equal(mobile.run('days().at(-1)'),'2027-01-10');

"""
  subprocess.run(['node','-e',script],cwd=ROOT,check=True)

