/* Native, shared competition views. Data is refreshed with the fixture feed. */
(function(root,factory){
 const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.SportSheetCompetitionLinks=api;
})(typeof globalThis==='object'?globalThis:this,function(){
 'use strict';
 const tables=Object.freeze({
  'soccer-eng.1':{name:'Premier League',group:'Domestic leagues'},
  'soccer-eng.2':{name:'EFL Championship',group:'Domestic leagues'},
  'soccer-esp.1':{name:'La Liga',group:'Domestic leagues'},
  'soccer-ger.1':{name:'Bundesliga',group:'Domestic leagues'},
  'soccer-ita.1':{name:'Serie A',group:'Domestic leagues'},
  'soccer-fra.1':{name:'Ligue 1',group:'Domestic leagues'},
  'soccer-por.1':{name:'Primeira Liga',group:'Domestic leagues'},
  'soccer-ned.1':{name:'Eredivisie',group:'Domestic leagues'},
  'soccer-bel.1':{name:'Belgian Pro League',group:'Domestic leagues'},
  'soccer-uefa.champions':{name:'UEFA Champions League',group:'European & international'},
  'soccer-uefa.europa':{name:'UEFA Europa League',group:'European & international'},
  'soccer-nations':{name:'UEFA Nations League',group:'European & international'},
  'soccer-fifa.world':{name:'FIFA World Cup (group tables)',group:'European & international'},
  'soccer-wsl':{name:'Women’s Super League',group:'Women’s football'}
 });
 const darts=Object.freeze({name:'PDC World Championship',group:'Darts',type:'draw'});
 const catalog={...tables,'darts-world':darts};
 const h=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 // The fixture sheet keeps the whole selected local day, including final scores.
 function fixtureVisible(e,age,sameDay){return Number.isFinite(age)&&(sameDay||(e.completed!==true&&age<=10800000))}
 function resultVisible(e,age){return e.completed===true||(Number.isFinite(age)&&age>10800000)}
 function fixtureResult(e){
  const value=e.completed===true?(e.result??e.score??e.final_score):e.live===true?e.live_score:null;
  const score=typeof value==='string'?value.trim():typeof value==='number'?String(value):'';
  return score&&e.category==='football-nfl'&&e.completed===true&&e.overtime===true?score+' (OT)':score;
 }
 // A live label requires both an explicit provider state and a fresh score.
 const LIVE_SCORE_MAX_AGE=120000;
 function liveScoreFresh(checkedAt,now=Date.now()){
  const time=Date.parse(checkedAt||'');
  return Number.isFinite(time)&&time<=now&&now-time<=LIVE_SCORE_MAX_AGE;
 }
 function liveStatusLabel(e,now=Date.now()){
  return e.live===true&&e.completed!==true&&fixtureResult(e)?(liveScoreFresh(e.score_checked_at,now)?'LIVE':'Last reported'):'';
 }
 function scoreCentre(e,versus='darts-fixture-versus',now=Date.now(),finalPrefix=''){
  const score=fixtureResult(e);
  if(!score)return '<span class="'+h(versus)+'">'+(versus==='nfl-versus'?'VS':'vs')+'</span>';
  if(e.completed===true)return '<span class="fixture-final-score" aria-label="Final score '+h(score)+'">'+h(finalPrefix+score)+'</span>';
  const label=liveStatusLabel(e,now),fresh=label==='LIVE';
  return '<span class="fixture-live-score" data-score-checked-at="'+h(e.score_checked_at||'')+'"><span class="fixture-live-status'+(fresh?' is-live':'')+'" title="'+(fresh?'Recently checked live score':'Score may be out of date')+'">'+label+'</span><strong aria-label="Reported score '+h(score)+'">'+h(score)+'</strong></span>';
 }
 function refreshLiveIndicators(root,now=Date.now()){
  for(const el of root.querySelectorAll('[data-score-checked-at]')){
   const fresh=liveScoreFresh(el.dataset.scoreCheckedAt,now),status=el.querySelector('.fixture-live-status');
   if(!status)continue;
   const label=fresh?'LIVE':'Last reported';
   if(status.textContent!==label){status.textContent=label;status.classList.toggle('is-live',fresh);status.title=fresh?'Recently checked live score':'Score may be out of date'}
  }
 }
 // Faster checks of the published feed only; never poll third-party providers from a device.
 function nextRefreshMs(events,now=Date.now()){
  let delay=300000;
  for(const e of events){
   if(e.completed===true||e.session||e.time_tbc||/postpon|cancel|abandon|suspend/i.test(e.match_status||''))continue;
   const start=Date.parse(e.start_time||e.start||'');
   if(!Number.isFinite(start))continue;
   const session=e.category==='darts'&&e.estimated_start===true?Date.parse(e.session_start||''):NaN;
   const age=now-(Number.isFinite(session)&&session<=start?session:start);
   if(e.live===true&&age>=-1800000&&age<=21600000)return 15000;
   if(age>=-1800000&&age<=14400000)delay=30000;
  }
  return delay;
 }
 function createScoreRefresh({load,events,visible,online,now=Date.now}){
  let due=0,busy=false,failures=0,lastAttempt=-Infinity;
  async function check(force=false){
   if(busy||!visible()||!online()||(!force&&now()<due)||(force&&now()-lastAttempt<2000))return false;
   busy=true;lastAttempt=now();
   try{const ok=await load();if(ok===false)throw Error('Refresh failed');failures=0;return true}
   catch{failures=Math.min(5,failures+1);return false}
   finally{busy=false;due=now()+(failures?Math.min(300000,30000*2**(failures-1)):nextRefreshMs(events(),now()))}
  }
  return {check};
 }
 function snapshotVersion(d){return String(d.updated||'')+'|'+String(d.dartsResultsUpdated||'')+'|'+String(d.dataRevision||'')}
 async function shouldFetchSnapshot(url,version,lastFull,fetcher,now=Date.now()){
  // Read a ~100B Pages-generated edition marker. Periodically revalidate the
  // full snapshot even if a stale CDN marker has not caught up.
  if(!version||now-lastFull>=300000)return true;
  try{const response=await fetcher(url,{cache:'no-cache'});if(!response.ok)return true;
   const marker=await response.json();return typeof marker.version!=='string'||marker.version!==version;
  }catch{return true}
 }
 function snapshotTime(d){return Math.max(0,Date.parse(d.updated)||0,Date.parse(d.dartsResultsUpdated)||0,Date.parse(d.dataRevision)||0)}
 function gaaMatch(e){
  if(e.category!=='gaa')return null;
  const names=String(e.name||'').split(/\s+(?:vs\.?|v\.?|versus)\s+/i);
  if(names.length!==2)return null;
  return names.map((name,i)=>({name,logo:e.team_logos?.[i]||'',county:e.team_counties?.[i]||'',colours:e.team_colours?.[i]||[]}));
 }
 function gaaMark(team,prefix=''){
  const url=String(team.logo||'');
  if(/^assets\/gaa\/[a-z0-9_-]+\.(?:png|webp|svg)$/i.test(url))
   return '<img src="'+h(prefix+url)+'" alt="" loading="lazy" onerror="this.hidden=true">';
  const colours=Array.isArray(team.colours)?team.colours.filter(c=>/^#[0-9a-f]{6}$/i.test(c)).slice(0,3):[];
  if(!colours.length)return '<span class="gaa-crest-fallback" aria-hidden="true">GAA</span>';
  const bands=colours.map((c,i)=>c+' '+(100*i/colours.length)+'% '+(100*(i+1)/colours.length)+'%').join(',');
  return '<span class="gaa-crest-fallback gaa-colours" role="img" aria-label="'+h(team.name+' club colours')+'" style="background:linear-gradient(135deg,'+bands+')"></span>';
 }
 function gaaName(team){return '<span class="gaa-club-name">'+h(team.name)+(team.county?'<small class="gaa-county">('+h(team.county)+')</small>':'')+'</span>'}
 function dartsFixtureMatchup(e,now=Date.now()){
  if(e.category!=='darts'||e.session)return '';
  const parts=String(e.name||'').split(/\s+(?:vs\.?|v\.?|versus)\s+/i);
  if(parts.length!==2)return '';
  const score=fixtureResult(e),scores=e.result_scores;
  const winner=e.completed===true&&score&&Array.isArray(scores)&&scores.length===2&&scores.every(Number.isInteger)&&scores[0]!==scores[1]?(scores[0]>scores[1]?0:1):-1;
  return '<div class="darts-fixture-matchup"><span class="darts-fixture-player'+(winner===0?' fixture-winner':'')+'">'+h(parts[0])+'</span>'+scoreCentre(e,'darts-fixture-versus',now)+'<span class="darts-fixture-player'+(winner===1?' fixture-winner':'')+'">'+h(parts[1])+'</span></div>';
 }
 function resultBadge(e){
  if(e.completed!==true)return e.live===true&&fixtureResult(e)?scoreCentre(e):'';
  const score=fixtureResult(e);
  return score?scoreCentre(e,'darts-fixture-versus',Date.now(),'Final ')+(e.result_attribution?' <small><a href="https://github.com/jolpica/jolpica-f1" target="_blank" rel="noopener">Jolpica F1</a> · <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/" target="_blank" rel="noopener">CC BY-NC-SA 4.0</a></small>':''):'<span class="fixture-result-pending">Final · score not confirmed</span>';
 }
 function keyForEvent(e){
  const k=String(e?.category||'');
  if(k==='darts')return /^(?:pdc |paddy power )?world (?:darts )?championship$/i.test(String(e.competition||'').trim())?'darts-world':null;
  if(k==='soccer-fifa.world'&&!/world cup/i.test(String(e.competition||'')))return null;
  return Object.prototype.hasOwnProperty.call(tables,k)?k:null;
 }
 function forEvent(e){return catalog[keyForEvent(e)]||null}
 function button(key,label,cls='competition-link'){return '<button type="button" class="'+cls+'" data-competition="'+h(key)+'">'+h(label)+'</button>'}
 function eventLink(e){const k=keyForEvent(e);return k?button(k,k==='darts-world'?'View draw':'Table'):''}
 function renderDirectory(){
  return '<div class="competition-directory"><p class="competition-intro">League standings and tournament draws, updated with The Sport Sheet.</p>'+['Domestic leagues','European & international','Women’s football','Darts'].map(group=>'<section class="competition-section"><h3>'+h(group)+'</h3><div class="competition-grid">'+Object.entries(catalog).filter(([,v])=>v.group===group).map(([k,v])=>'<button type="button" class="competition-card competition-option" data-competition="'+h(k)+'"><span class="competition-card-title"><strong>'+h(v.name)+'</strong><small>'+(v.type==='draw'?'Tournament bracket':'Standings')+'</small></span><span class="competition-chevron" aria-hidden="true">›</span></button>').join('')+'</div></section>').join('')+'</div>';
 }
 function timestamp(x){if(!x)return 'Unknown';const d=new Date(x);return isNaN(d)?h(x):h(new Intl.DateTimeFormat('en-IE',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Dublin'}).format(d))}
 function meta(data){return '<div class="competition-meta"><span>'+h(data.season||'')+'</span><span>Source: '+h(data.source||'')+'</span><span>Checked '+timestamp(data.checkedAt)+' (Ireland)</span>'+(data.sourceUpdate?'<span>Source update: '+h(data.sourceUpdate)+'</span>':'')+(data.stale?'<span class="competition-warning">Last verified data · latest refresh unavailable</span>':'')+'</div>'}
 // Points sit directly beside the team so the key league information stays
 // visible on a phone; the remaining seven stats are still available.
 const standingsColumns=[['rank','#','Position'],['team','Team','Team'],['pts','Pts','Points'],['p','P','Played'],['w','W','Won'],['d','D','Drawn'],['l','L','Lost'],['gf','GF','Goals for'],['ga','GA','Goals against'],['gd','GD','Goal difference']];
 // Season-specific baseline positions, not predictions or confirmed qualification.
 // See README for the official format and UEFA allocation references.
 const zoneLabels=Object.freeze({
  ucl:['Champions League','CL'],uclq:['Champions League qualifying','CL qual.'],
  uel:['Europa League','EL'],uecl:['Conference League','Conf.'],
  possible:['Possible extra European place','Europe?'],europeplay:['European play-offs','Euro play-off'],
  promote:['Automatic promotion','Promotion place'],playoff:['Promotion play-offs','Play-off'],
  relplay:['Relegation play-off','Rel. play-off'],relegate:['Relegation','Relegation'],
  wcl:['Women’s Champions League','UWCL'],wec:['Women’s Europa Cup','WEC'],
  knockout:['Direct knockout qualification','Knockout place'],knockplay:['Knockout play-off','Play-off'],
  eliminated:['Elimination','Eliminated'],third:['Possible qualification (best third-placed teams)','Possible'],
  crosssafe:['Stay or relegation play-off','Stay / play-off'],crossdrop:['Relegation or relegation play-off','Drop / play-off']
 });
 const topFour=[[1,4,'ucl'],[5,5,'uel'],[6,6,'uecl'],[7,7,'possible']];
 const bottomThree=[[18,20,'relegate']];
 const bottomTwoPlay=[[16,16,'relplay'],[17,18,'relegate']];
 const seasonZones=Object.freeze({
  'soccer-eng.1':[20,[[1,4,'ucl'],[5,5,'uel'],[6,7,'possible'],...bottomThree]],
  'soccer-eng.2':[24,[[1,2,'promote'],[3,8,'playoff'],[22,24,'relegate']]],
  'soccer-esp.1':[20,[...topFour,...bottomThree]],
  'soccer-ita.1':[20,[...topFour,...bottomThree]],
  'soccer-ger.1':[18,[...topFour,...bottomTwoPlay]],
  'soccer-fra.1':[18,[[1,3,'ucl'],[4,4,'uclq'],[5,5,'uel'],[6,6,'uecl'],[7,7,'possible'],...bottomTwoPlay]],
  'soccer-por.1':[18,[[1,2,'ucl'],[3,3,'uclq'],[4,4,'uel'],[5,5,'uecl'],[6,6,'possible'],...bottomTwoPlay]],
  'soccer-ned.1':[18,[[1,1,'ucl'],[2,2,'uclq'],[3,3,'uel'],[4,7,'europeplay'],...bottomTwoPlay]],
  'soccer-bel.1':[18,[[1,1,'ucl'],[2,2,'uclq'],[3,3,'uel'],[4,4,'uecl'],[5,5,'possible'],[17,18,'relegate']]],
  'soccer-wsl':[14,[[1,3,'wcl'],[13,13,'relplay'],[14,14,'relegate']]],
  'soccer-uefa.champions':[36,[[1,8,'knockout'],[9,24,'knockplay'],[25,36,'eliminated']]],
  'soccer-uefa.europa':[36,[[1,8,'knockout'],[9,24,'knockplay'],[25,36,'eliminated']]]
 });
 function zoneRules(key,data,g){
  const n=g.rows.length;
  if(key==='soccer-fifa.world'&&data.season==='2026'&&n===4)return [[1,2,'knockout'],[3,3,'third'],[4,4,'eliminated']];
  if(data.season!=='2026/27')return [];
  if(key==='soccer-nations'){
   const league=/^Group ([ABCD])[1-4]$/.exec(g.name)?.[1];
   if(league==='A'&&n===4)return [[1,2,'knockout'],[3,3,'crosssafe'],[4,4,'crossdrop']];
   if(league==='B'&&n===4)return [[1,1,'promote'],[2,2,'playoff'],[4,4,'relplay']];
   if(league==='C'&&n===4)return [[1,1,'promote'],[2,2,'playoff']];
   if(league==='D'&&n===3)return [[1,3,'promote']];
   return [];
  }
  const spec=seasonZones[key];return spec&&spec[0]===n?spec[1]:[];
 }
 function zoneAt(rules,rank){return rules.find(([lo,hi])=>rank>=lo&&rank<=hi)?.[2]||''}
 function zoneLegend(key,data){
  const ids=[...new Set(data.groups.flatMap(g=>zoneRules(key,data,g).map(r=>r[2])))];
  if(!ids.length)return '';
  let note='';
  if(key==='soccer-eng.2')note='2026/27: 1–2 go up automatically; 3–8 enter the expanded promotion play-offs.';
  else if(key==='soccer-nations')note='League A: group places 3 and 4 also depend on comparison with other groups. All League D teams move up for the next edition.';
  else if(key==='soccer-fifa.world')note='The eight best third-placed teams advance; the remaining four are eliminated.';
  else if(key==='soccer-wsl')note='European positions are standard entries; qualifying routes and additional places may change. Relegation rules reflect the 14-team league.';
  else if(tables[key]?.group==='Domestic leagues')note='Standard 2026/27 positions for 2027/28 Europe; cup winners, UEFA performance places and titleholders can shift the cut-offs. Not confirmation of qualification.'+(key==='soccer-ned.1'?' European play-offs normally cover 4–7; cup outcomes can shift the range.':'');
  return '<div class="standings-zones" aria-label="Standings position key">'+ids.map(id=>'<span class="standings-zone-key"><i class="zone-'+id+'" aria-hidden="true"></i>'+h(zoneLabels[id][0])+'</span>').join('')+'</div>'+(note?'<p class="zone-note">'+h(note)+'</p>':'');
 }
 function zoneRow(rules,r){
  const id=zoneAt(rules,r.rank);
  return id?{cls:' class="zone-'+id+'"',rank:' title="'+h(zoneLabels[id][0])+'"',label:'<small class="standings-zone-label">'+h(zoneLabels[id][1])+'</small>'}:{cls:'',rank:'',label:''};
 }
 function table(key,data){
  return meta(data)+zoneLegend(key,data)+'<p class="standings-swipe">Swipe horizontally for all statistics.</p>'+data.groups.map(g=>{const rules=zoneRules(key,data,g);return '<section class="standings-group">'+(data.groups.length>1?'<h3>'+h(g.name)+'</h3>':'')+'<div class="standings-scroll" tabindex="0" role="region" aria-label="'+h(g.name)+' standings"><table class="standings-table"><colgroup><col class="rank-col"><col class="team-width"><col class="points-col">'+ '<col class="stat-col">'.repeat(7)+'</colgroup><thead><tr>'+standingsColumns.map(([k,label,description])=>'<th scope="col" title="'+h(description)+'"'+(k==='team'?' class="team-col"':k==='pts'?' class="standings-points"':'')+'>'+h(label)+'</th>').join('')+'</tr></thead><tbody>'+g.rows.map(r=>{const z=zoneRow(rules,r);return '<tr'+z.cls+'><td'+z.rank+'>'+h(r.rank)+'</td><th scope="row" class="team-col">'+h(r.team)+z.label+'</th>'+standingsColumns.slice(2).map(([k])=>'<td'+(k==='pts'?' class="standings-points"':'')+'>'+h(k==='gd'&&r[k]>0?'+'+r[k]:r[k]??'–')+'</td>').join('')+'</tr>'}).join('')+'</tbody></table></div></section>'}).join('')+'<p class="competition-footnote">Pts points · P played · W won · D drawn · L lost · GF goals for · GA goals against · GD goal difference. Provider ranking and points deductions are preserved.</p>';
 }
 const roundNames=['Round 1','Round 2','Round 3','Round 4','Quarter-finals','Semi-finals','Final'];
 const roundWins=[3,3,4,4,5,6,7];
 function buildBracket(draw){
  const norm=s=>String(s||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^a-z0-9]/g,'');
  const resultMap=new Map((draw.results||[]).map(r=>[r.players.map(norm).sort().join('|'),r]));
  let rounds=[];
  for(let r=0;r<7;r++){
   const prev=rounds[r-1],len=64/(2**r);
   let matches=[];
   for(let i=0;i<len;i++){
    const source=r===0?draw.matches[i]:null;
    const feeders=r===0?[]:[prev[2*i],prev[2*i+1]];
    const slots=r===0?source.players.map((name,j)=>({name,seed:j===0?source.seed:null,possible:[name]})):feeders.map(m=>m.winner?{...m.winner,possible:[m.winner.name]}:{name:null,possible:m.slots.flatMap(s=>s.possible),from:m.id});
    let scores=null,winner=null;
    if(slots.every(s=>s.name)){const result=resultMap.get(slots.map(s=>norm(s.name)).sort().join('|'));if(result){let v=slots.map(s=>result.scores[result.players.findIndex(n=>norm(n)===norm(s.name))]);if(v.every(n=>Number.isInteger(n)&&n>=0)&&Math.max(...v)===roundWins[r]&&Math.min(...v)<roundWins[r]){scores=v;winner=slots[v[0]>v[1]?0:1]}}}
    matches.push({id:'R'+(r+1)+' · '+(i+1),slots,scores,winner,round:r,index:i});
   }rounds.push(matches);
  }return rounds;
 }
 function drawView(draw,state){
  const rounds=buildBracket(draw),r=state.round??(rounds.findIndex(ms=>ms.some(m=>!m.winner))<0?6:rounds.findIndex(ms=>ms.some(m=>!m.winner))),half=state.half||'top';
  const options=roundNames.map((name,i)=>'<button type="button" class="competition-tab" data-round="'+i+'" aria-pressed="'+(i===r)+'">'+h(name)+'</button>').join('');
  const total=rounds.flat().filter(m=>m.winner).length;
  function card(m){
   const next=m.round<6?'R'+(m.round+2)+' · '+(Math.floor(m.index/2)+1):'Champion';
   return '<article class="draw-match"><div class="draw-match-heading"><span>'+h(m.id)+'</span><span>'+h(m.winner?'Final':m.slots.every(s=>s.name)?'Scheduled / pending':'To be decided')+'</span></div>'+m.slots.map((s,j)=>'<div class="draw-player '+(m.winner?.name===s.name?'draw-winner':'')+'"><div>'+(s.name?(s.seed?'<small class="draw-seed">'+h(s.seed)+'</small> ':'')+h(s.name):'<span class="draw-tbd">'+h('Winner '+s.from)+'</span>'+(s.possible.length<=4?'<small class="draw-possible">'+s.possible.map(h).join(' / ')+'</small>':''))+'</div><b>'+h(m.scores?.[j]??'–')+'</b></div>').join('')+'<small class="draw-path">'+(m.round<6?'Winner advances to '+next:'Tournament final')+'</small></article>';
  }
  const visible=r===6?[6]:[r,r+1,...(r<5?[r+2]:[])];
  // Every visible match in the first column owns one shared grid row.
  // A later match spans precisely the rows of its two feeder matches.
  // The final spans the visible half only; its other feeder is on the other half.
  const rowCount=Math.max(1,rounds[r].length/2);
  const displayed=visible.map((i,column)=>{
   let ms=rounds[i];if(i<6)ms=half==='top'?ms.slice(0,ms.length/2):ms.slice(ms.length/2);
   const span=Math.min(rowCount,2**(i-r));
   return '<section class="draw-round" style="--draw-column:'+(column+1)+'"><h3>'+h(roundNames[i])+' <small>First to '+roundWins[i]+' sets</small></h3><div class="draw-matches">'+ms.map((m,j)=>{
    const row=j*span+1,feed=column===visible.length-1?'none':i===5?'direct':j%2===0?'upper':'lower';
    return '<div class="draw-slot" data-match="'+h(m.id)+'" data-feed="'+feed+'"'+(column?' data-incoming':'')+' style="--draw-row:'+row+';--draw-span:'+span+'">'+card(m)+(feed==='none'?'':'<span class="draw-connector" aria-hidden="true"></span>')+'</div>';
   }).join('')+'</div></section>';
  }).join('');
  return meta(draw)+'<div class="draw-toolbar"><div class="draw-summary"><strong>'+total+' / 127</strong> matches completed <span>·</span> 128 players</div><div class="draw-halves" aria-label="Draw half">'+['top','bottom'].map(v=>'<button type="button" class="competition-tab" data-half="'+v+'" aria-pressed="'+(half===v)+'">'+(v==='top'?'Top half':'Bottom half')+'</button>').join('')+'</div></div><div class="draw-round-picker" aria-label="Select round">'+options+'</div><p class="competition-footnote">Scroll across to follow the bracket. Match references connect winners to their next opponent; unconfirmed slots show possible players, not predictions.</p><div class="draw-board" style="--draw-columns:'+visible.length+';--draw-rows:'+rowCount+'" role="region" aria-label="Tournament draw" tabindex="0">'+displayed+'</div>';
 }
 // Keep navigation and the originating fixture context in browser history.
 // Both desktop and mobile supply their own screen capture/restore functions.
 function createNavigation(browser,capture,restore){
  const slot='sportSheetScreenV1';
  let origin=null,hasBackEntry=false,returning=false;
  const snapshot=()=>({...capture(),origin,hasBackEntry});
  function replace(screen){
   try{browser.history.replaceState({...browser.history.state,[slot]:screen},'');return true}catch{return false}
  }
  function apply(screen){
   origin=screen.origin||null;
   hasBackEntry=!!screen.hasBackEntry;
   restore(screen);
  }
  function push(next){
   const before=snapshot();
   let tracked=false;
   if(replace(before)){
    try{browser.history.pushState({[slot]:next},'');tracked=true}catch{}
   }
   if(!tracked){next={...next,hasBackEntry:false};replace(next)}
   apply(next);
  }
  const labels={fixtures:'Fixtures',results:'Results',favourites:'Favourites',competitions:'Tables & draws',settings:'Settings'};
  function backLabel(){return 'Back to '+(labels[origin?.view]||'Tables & draws')}
  function goView(view){
   const before=snapshot();
   if(before.view===view&&!before.competition)return;
   push({...before,view,competition:'',drawState:{},scrollY:0,origin:null,hasBackEntry:false});
  }
  function open(competition){
   if(!Object.prototype.hasOwnProperty.call(catalog,competition))return;
   const before=snapshot();
   if(before.view==='competitions'&&before.competition){
    // Changing the dropdown/navigating to another table retains the original
    // return destination, rather than producing a stack of tables.
    const next={...before,competition,drawState:{},scrollY:0};
    replace(next);apply(next);return;
   }
   push({...before,view:'competitions',competition,drawState:{},scrollY:0,
    origin:{...before,origin:null,hasBackEntry:false},hasBackEntry:true});
  }
  function back(){
   if(origin&&hasBackEntry){if(returning)return;returning=true;replace(snapshot());browser.history.back();return}
   const previous=origin||{...snapshot(),view:'competitions',competition:'',drawState:{},scrollY:0,origin:null,hasBackEntry:false};
   replace(previous);apply(previous);
  }
  browser.addEventListener('popstate',event=>{
   returning=false;
   const screen=event.state?.[slot];
   if(screen)apply(screen);
  });
  // This is a new document: start with the actual current screen, not an
  // obsolete state from a previous page load.
  replace(snapshot());
  try{browser.history.scrollRestoration='manual'}catch{}
  return Object.freeze({open,goView,back,backLabel});
 }
 function backButton(label){return '<button type="button" class="competition-back" data-competition-back><span aria-hidden="true">←</span> '+h(label)+'</button>'}
 function competitionBody(key,data,state){
  const info=key==='darts-world'?data?.darts:data?.tables?.[key];
  return (!info?'<div class="competition-empty">No verified data available yet. Please try again after the next refresh.</div>':key==='darts-world'?drawView(info,state):table(key,info));
 }
 function renderDetail(key,data,state={},backLabel='Back to Tables & draws'){
  const item=catalog[key];
  if(!item)return renderDirectory();
  return '<div class="competition-detail"><div class="competition-detail-nav">'+backButton(backLabel)+'<label>Competition <select data-competition-select aria-label="Choose competition">'+Object.entries(catalog).map(([k,v])=>'<option value="'+h(k)+'"'+(k===key?' selected':'')+'>'+h(v.name)+'</option>').join('')+'</select></label></div><h2>'+h(item.name)+'</h2>'+'<div data-competition-content>'+competitionBody(key,data,state)+'</div>'+'<div class="competition-back-footer">'+backButton(backLabel)+'</div></div>';
 }
 let cached=null,cachedAt=0,pending=null;
 function loadData(url){
  if(cached&&Date.now()-cachedAt<120000)return Promise.resolve(cached);
  if(!pending)pending=fetch(url,{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('HTTP '+r.status);return r.json()}).then(data=>{cached=data;cachedAt=Date.now();return data}).finally(()=>pending=null);
  return pending;
 }
 // Mount after the host switches its normal navigation to the competitions view.
 function mount(element,key,url,state={},backLabel='Back to Tables & draws',snapshot=null){
  const token=String(Math.random());element.dataset.competitionRender=token;
  if(!key){element.innerHTML=renderDirectory();return}
  if(snapshot){element.innerHTML=renderDetail(key,snapshot,state,backLabel);return}
  const initial=cached;
  element.innerHTML=renderDetail(key,initial,state,backLabel);
  const content=element.querySelector('[data-competition-content]');
  if(!initial)content.innerHTML='<div class="competition-empty">Loading latest verified competition data…</div>';
  // Keep the Back button and selector mounted while data loads. Replacing
  // them during a tap could swallow the click, especially on mobile.
  const update=data=>{if(element.dataset.competitionRender===token&&(data!==initial||!initial))content.innerHTML=competitionBody(key,data,state)};
  loadData(url).then(update).catch(()=>update(cached));
 }
 return Object.freeze({tables,darts,forEvent,eventLink,renderDirectory,renderDetail,zoneRules,zoneAt,buildBracket,mount,createNavigation,fixtureVisible,resultVisible,fixtureResult,dartsFixtureMatchup,resultBadge,scoreCentre,liveStatusLabel,refreshLiveIndicators,nextRefreshMs,createScoreRefresh,snapshotVersion,snapshotTime,shouldFetchSnapshot,gaaMatch,gaaMark,gaaName});
});
