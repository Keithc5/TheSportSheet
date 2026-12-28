const assert=require('node:assert/strict');
const fs=require('node:fs');
const api=require('../app/rugby-badges.js');
const teams=[
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Dragons vs Cardiff Rugby"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Bristol Bears vs Newcastle Red Bulls"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Ospreys vs Scarlets"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Sale Sharks vs Gloucester"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Pau vs Clermont Auvergne"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Benetton vs Zebre"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Edinburgh vs Glasgow Warriors"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Castres Olympique vs Bordeaux-Begles"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Montpellier vs Bayonne"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Perpignan vs Lyon"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "RC Vannes vs La Rochelle"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Exeter Chiefs vs Saracens"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Racing 92 vs Stade Francais"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Ulster vs Connacht"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Bath vs Leicester Tigers"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Munster vs Leinster"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Toulouse vs Toulon"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Harlequins vs Northampton Saints"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Gloucester vs Bristol Bears"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "La Rochelle vs Pau"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Sharks vs Lions"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Zebre vs Glasgow Warriors"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Scarlets vs Dragons"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Saracens vs Bath"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Bordeaux-Begles vs Perpignan"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Clermont Auvergne vs RC Vannes"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Lyon vs Racing 92"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Stade Francais vs Castres Olympique"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Connacht vs Munster"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Edinburgh vs Benetton"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Cardiff Rugby vs Ospreys"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Leicester Tigers vs Exeter Chiefs"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Newcastle Red Bulls vs Harlequins"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Leinster vs Ulster"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Bayonne vs Toulouse"
  },
  {
    "sport": "Rugby",
    "category": "rugby-urc",
    "name": "Stormers vs Bulls"
  },
  {
    "sport": "Rugby",
    "category": "rugby-premiership",
    "name": "Northampton Saints vs Sale Sharks"
  },
  {
    "sport": "Rugby",
    "category": "rugby-top14",
    "name": "Toulon vs Montpellier"
  }
];
const known=new Set();
for(const e of teams){const match=api.match(e);assert.equal(match.length,2,e.name);for(const team of match){assert.match(team.logo,/^https:\/\//,team.name);known.add(team.logo);}}
assert.equal(known.size,40);
const unknown=api.match({category:'rugby',name:'Unknown XV vs Ireland'});assert.equal(unknown[0].logo,'');assert.match(api.crest(unknown[0],x=>x),/🏉/);
assert.match(api.match({category:'rugby-top14',name:'Union Bordeaux-Bègles vs Stade Français Paris'})[0].logo,/bordeaux-begles/);
assert.notEqual(api.match({category:'rugby-urc',name:'Sharks vs Sale Sharks'})[0].logo,api.match({category:'rugby-urc',name:'Sharks vs Sale Sharks'})[1].logo);
assert.equal(api.match({category:'soccer-eng.1',name:'Leinster vs Munster'}),null);
let esc=s=>s.replaceAll('&','&amp;').replaceAll('"','&quot;');
let badge=api.crest(api.match({category:'rugby-urc',name:'Connacht vs Leinster'})[0],esc);
assert.match(badge,/class="rugby-crest"/);assert.match(badge,/aria-hidden="true" hidden/);assert.match(badge,/nextElementSibling.hidden=false/);
console.log('PASS: 40 distinct crests, exact aliases, rugby fallback, football isolation and image error handler');

const vm=require('node:vm');
const rootHtml=fs.readFileSync(require('node:path').join(__dirname,'../index.html'),'utf8');
const mobileHtml=fs.readFileSync(require('node:path').join(__dirname,'../app/index.html'),'utf8');
const context=vm.createContext({window:{SportSheetRugbyBadges:api,SportSheetCompetitionLinks:require('../app/competition-links.js')},esc,escapeHtml:esc,primaryTime:e=>e.start,coverageStart:()=>null,eventAge:()=>0,clock:()=> '19:45',primaryLabel:()=> 'Kick-off',broadcasterBadge:()=>'',golfWatchLinks:()=>'',favouriteButton:()=>'',nflMatchTeams:()=>null,nflTeamPanel:()=>'',soccerMatch:()=>null,gaaMatch:()=>null});
const line=(html,name)=>{const start=html.indexOf('\nfunction '+name+'(');assert.ok(start>=0);const tail=html.slice(start+1);const next=tail.indexOf('\nfunction ');return next>=0?tail.slice(0,next):tail;};
vm.runInContext(line(rootHtml,'rugbyTeamPanel').split('\n')[0]+'\n'+line(rootHtml,'renderCompactEvent').split('\n')[0]+'\n'+line(mobileHtml,'teamFixtureMatchup'),context);
const example={category:'rugby-urc',sport:'Rugby',name:'Munster vs Leinster',start:'2026-12-27T19:45:00Z',completed:true,result:'21 – 17'};
const rootRow=context.renderCompactEvent(example,Date.now()),mobileRow=context.teamFixtureMatchup(example,example.result);
for(const row of [rootRow,mobileRow]){assert.match(row,/Munster-Rugby.svg/);assert.match(row,/Leinster.svg/);assert.match(row,/Final score 21 – 17/);assert.match(row,/Munster/);assert.match(row,/Leinster/);}
assert.match(context.renderCompactEvent({...example,completed:false,result:null},Date.now()),/nfl-versus/);
console.log('PASS: desktop and mobile match rows show both official crests and a centred final score');
