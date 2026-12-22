/* Curated live information links, shared by desktop and installable mobile app.
   These are source-owned pages, not scraped or cached standings/results. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.SportSheetCompetitionLinks=api;
})(typeof globalThis==='object'?globalThis:this,function(){
 'use strict';
 const tables=Object.freeze({
  'soccer-eng.1':{name:'Premier League',group:'Domestic leagues',provider:'Premier League',url:'https://www.premierleague.com/en/tables/premier-league'},
  'soccer-eng.2':{name:'EFL Championship',group:'Domestic leagues',provider:'Sky Sports',url:'https://www.skysports.com/championship-table'},
  'soccer-esp.1':{name:'La Liga',group:'Domestic leagues',provider:'La Liga',url:'https://www.laliga.com/en-GB/laliga-easports/standing'},
  'soccer-ger.1':{name:'Bundesliga',group:'Domestic leagues',provider:'Bundesliga',url:'https://www.bundesliga.com/en/bundesliga/table'},
  'soccer-ita.1':{name:'Serie A',group:'Domestic leagues',provider:'Sky Sports',url:'https://www.skysports.com/serie-a-table'},
  'soccer-fra.1':{name:'Ligue 1',group:'Domestic leagues',provider:'Sky Sports',url:'https://www.skysports.com/ligue-1-table'},
  'soccer-por.1':{name:'Primeira Liga',group:'Domestic leagues',provider:'Liga Portugal',url:'https://www.ligaportugal.pt/competicao/liga-portugal-betclic/classificacao'},
  'soccer-ned.1':{name:'Eredivisie',group:'Domestic leagues',provider:'Sky Sports',url:'https://www.skysports.com/eredivisie-table'},
  'soccer-bel.1':{name:'Belgian Pro League',group:'Domestic leagues',provider:'Flashscore',url:'https://www.flashscore.com/football/belgium/jupiler-pro-league/standings/'},
  'soccer-uefa.champions':{name:'UEFA Champions League',group:'European & international',provider:'UEFA',url:'https://www.uefa.com/uefachampionsleague/standings/'},
  'soccer-uefa.europa':{name:'UEFA Europa League',group:'European & international',provider:'UEFA',url:'https://www.uefa.com/uefaeuropaleague/standings/'},
  'soccer-nations':{name:'UEFA Nations League',group:'European & international',provider:'UEFA',url:'https://www.uefa.com/uefanationsleague/standings/'},
  'soccer-fifa.world':{name:'FIFA World Cup (group tables)',group:'European & international',provider:'Flashscore',url:'https://www.flashscore.com/football/world/world-championship/standings/'},
  'soccer-wsl':{name:'Women’s Super League',group:'Women’s football',provider:'WSL Football',url:'https://www.wslfootball.com/standings/wsl'}
 });
 const darts=Object.freeze({name:'PDC World Championship',group:'Darts',provider:'Flashscore',url:'https://www.flashscore.com/darts/world/pdc-world-championship/draw/',type:'draw',
  alternatives:Object.freeze([
   {label:'Bracket paths',provider:'Dave Sport',url:'https://dave.sport/darts/world-darts-championship/draw/'},
   {label:'Official draw',provider:'PDC',url:'https://www.pdc.tv/tournaments/paddy-power-world-darts-championship'}
  ])});
 const h=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 function forEvent(event){
  const category=String(event?.category||'');
  // Never send another darts tournament to the Worlds bracket.
  if(category==='darts')return /^(?:pdc |paddy power )?world (?:darts )?championship$/i.test(String(event.competition||'').trim())?darts:null;
  // This category has historically been labelled "International"; only link a
  // World Cup event to World Cup group tables, never a generic friendly.
  if(category==='soccer-fifa.world'&&!/world cup/i.test(String(event.competition||'')))return null;
  return Object.prototype.hasOwnProperty.call(tables,category)?tables[category]:null;
 }
 function anchor(item,label,competitionName,css='competition-link'){
  return '<a class="'+h(css)+'" href="'+h(item.url)+'" target="_blank" rel="noopener noreferrer" aria-label="'+h(label+' for '+competitionName+' on '+item.provider+' (opens in a new tab)')+'" title="'+h(item.provider+' · Opens in a new tab')+'">'+h(label)+' <span aria-hidden="true">↗</span></a>';
 }
 function eventLink(event){
  const item=forEvent(event);
  return item?anchor(item,item.type==='draw'?'View draw':'Table',item.name):'';
 }
 function renderDirectory(){
  const groups=['Domestic leagues','European & international','Women’s football','Darts'];
  const rows=[...Object.values(tables),darts];
  return '<div class="competition-directory"><p class="competition-intro">Open up-to-date standings and tournament draws at their source. Links open in a new tab.</p>'+groups.map(group=>{
   return '<section class="competition-section"><h3>'+h(group)+'</h3><div class="competition-grid">'+rows.filter(item=>item.group===group).map(item=>{
    const alt=(item.alternatives||[]).map(a=>anchor(a,a.label,item.name,'competition-secondary')).join('');
    return '<article class="competition-card"><div class="competition-card-title"><strong>'+h(item.name)+'</strong><small>'+h(item.provider)+'</small></div><div class="competition-actions">'+anchor(item,item.type==='draw'?'View live draw':'View standings',item.name)+alt+'</div></article>';
   }).join('')+'</div></section>';
  }).join('')+'</div>';
 }
 return Object.freeze({tables,darts,forEvent,eventLink,renderDirectory});
});
