/* Shared Sky Stream / Sky Glass Ireland labels for desktop and installed app.
 * EPG mapping retained from the existing desktop guide, checked 2026-12-28.
 * A web/app-only stream is not a numbered linear channel. */
(function(root,factory){
 const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.SportSheetTVChannels=api;
})(typeof globalThis==='object'?globalThis:this,function(){
 'use strict';
 const h=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const skyStreamIrelandChannels=Object.freeze({
 'sky sports main event':401,'sky sports premier league':402,'sky sports football':403,
 'sky sports+':404,'sky sports cricket':405,'sky sports golf':406,'sky sports f1':407,
 'sky sports darts':407,'sky sports tennis':408,'sky sports news':409,
 'sky sports action':410,'sky sports nfl':410,'sky sports racing':411,'sky sports mix':412,
 'tnt sports 1':413,'tnt sports 2':414,'tnt sports 3':415,'tnt sports 4':416,
 'premier sports 1':417,'premier sports 2':418,'tnt sports ultimate':493,
 'rté one':101,'rté2':102,'rté 2':102,'tg4':104
});
 function channels(value){
  if(typeof value!=='string')return [];
  const seen=new Set(),rows=[];
  for(const raw of value.split(/\s*\/\s*/)){
   const channel=raw.trim(),normalized=channel.toLowerCase().replace(/\s+/g,' ');
   const key=normalized==='sky sports+ (stream)'?'sky sports+ stream':normalized;
   if(!key||seen.has(key))continue;
   seen.add(key);
   const number=Object.hasOwn(skyStreamIrelandChannels,normalized)?skyStreamIrelandChannels[normalized]:null;
   const isStream=normalized==='sky sports+ (stream)'||normalized==='sky sports+ stream';
   const label=isStream?'Sky Sports+ stream':channel;
   const brand=normalized.includes('sky')?'sky':normalized.includes('rté')||normalized.includes('rte')?'rte':normalized.includes('bbc')?'bbc':normalized.includes('tnt')?'tnt':normalized.includes('itv')?'itv':'generic';
   rows.push({label,number,isStream,brand});
  }
  return rows;
 }
 function render(event){
  const list=channels(event?.channel);
  if(!list.length)return '<span class="broadcaster broadcaster-unconfirmed" title="No independently verified Irish broadcast listing yet">TV not confirmed</span>';
  return list.map(({label,number,isStream,brand})=>'<span class="broadcaster broadcaster-'+brand+(isStream?' broadcaster-stream':'')+'"'+(number?' title="Sky Stream Ireland · channel '+number+'"':'')+'>'+(number?'<span class="channel-number">'+number+'</span>':'')+'<span class="channel-name">'+h(label)+'</span></span>').join('');
 }
 return Object.freeze({channels,render});
});
