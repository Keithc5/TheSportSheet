/* Opt-in reader for immutable R2 generations; no writes or credentials. */
(function(root,factory){
 const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.SportSheetR2=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 const ORIGIN='https://the-sport-sheet-data.keith-cunniffe.workers.dev';
 const FILES=['events.json','competitions.json','data-health.json','score-version.json'];
 const HASH=/^[a-f0-9]{64}$/;
 const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
 const require=(ok,msg)=>{if(!ok)throw Error(msg)};
 const parts=v=>{if(typeof v!=='string')return null;const p=v.split('|');if(p.length!==3||!p[0]||p.some(x=>x&&!Number.isFinite(Date.parse(x))))return null;return p.map(x=>x?Date.parse(x):0)};
 const version=d=>[d.updated,d.dartsResultsUpdated,d.dataRevision].map(x=>x||'').join('|');
 function atLeast(candidate,baseline){
  const a=parts(candidate),b=parts(baseline);
  return !!a&&(!b||a.every((t,i)=>t>=b[i]));
 }
 function manifest(m,now,maxAge){
  require(object(m)&&m.schema===1&&HASH.test(m.generation)&&object(m.files),'Invalid manifest');
  const times=parts(m.scoreVersion),published=Date.parse(m.publishedAt);
  require(times&&Number.isFinite(published)&&published<=now+120000&&now-published<=maxAge,'Stale manifest');
  require(Math.max(...times)<=now+120000&&now-Math.max(...times)<=maxAge,'Stale score version');
  require(Object.keys(m.files).length===FILES.length,'Unexpected files');
  for(const name of FILES){
   const f=m.files[name];
   require(object(f)&&f.path==='snapshots/'+m.generation+'/'+name&&HASH.test(f.sha256)&&Number.isSafeInteger(f.bytes)&&f.bytes>0&&f.bytes<=10000000,'Invalid file descriptor');
  }
  return m;
 }
 async function digest(bytes){return Array.from(new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('')}
 function validateBundle(m,files){
  const e=files['events.json'],c=files['competitions.json'],h=files['data-health.json'],v=files['score-version.json'];
  require(object(e)&&Array.isArray(e.events)&&e.events.length>0&&version(e)===m.scoreVersion,'Invalid events');
  const ids=new Set();
  for(const row of e.events){require(object(row)&&typeof row.id==='string'&&row.id&&typeof row.category==='string'&&!ids.has(row.id),'Invalid or duplicate event');ids.add(row.id)}
  require(object(c)&&object(c.tables)&&object(c.darts)&&object(h)&&object(v)&&v.version===m.scoreVersion,'Invalid bundle');
 }
 function preservesFinals(next,previous){
  if(!previous)return true;
  const old=new Map(previous.events.filter(e=>e.completed&&e.result).map(e=>[e.id,e]));
  return next.events.every(e=>!old.has(e.id)||(e.completed&&e.result));
 }
 function createClient({fetcher=globalThis.fetch.bind(globalThis),clock=Date.now,maxAge=21600000,timeout=5000}={}){
  let current=null,pending=null,retryAfter=0,failures=0;
  async function get(path,immutable=false,decode=r=>r.json()){
   const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeout);
   try{const res=await fetcher(ORIGIN+'/'+path,{cache:immutable?'default':'no-store',signal:controller.signal,credentials:'omit',redirect:'error'});require(res.ok,'HTTP '+res.status);return await decode(res)}
   finally{clearTimeout(timer)}
  }
  async function read(floor){
   const m=manifest(await get('current.json'),clock(),maxAge);
   require(atLeast(m.scoreVersion,floor)&&atLeast(m.scoreVersion,current?.manifest.scoreVersion),'Version downgrade');
   if(current?.manifest.generation===m.generation){require(current.manifest.scoreVersion===m.scoreVersion,'Generation version mismatch');return current}
   const files=Object.fromEntries(await Promise.all(FILES.map(async name=>{
    const f=m.files[name];
    const value=await get(f.path,true,async res=>{
     const bytes=await res.arrayBuffer();
     require(bytes.byteLength===f.bytes&&await digest(bytes)===f.sha256,'Snapshot integrity failure');
     return JSON.parse(new TextDecoder().decode(bytes));
    });
    return [name,value];
   })));
   validateBundle(m,files);
   require(preservesFinals(files['events.json'],current?.files['events.json']),'Final score regression');
   current={manifest:m,files};return current;
  }
  return {current:()=>current,load(floor=''){
   if(!pending&&clock()<retryAfter)return Promise.reject(Error('R2 backoff'));
   if(!pending)pending=read(floor).then(x=>{failures=0;retryAfter=0;return x}).catch(e=>{failures++;retryAfter=clock()+Math.min(300000,15000*2**Math.min(failures-1,5));throw e}).finally(()=>pending=null);
   return pending.then(x=>{require(atLeast(x.manifest.scoreVersion,floor),'Concurrent version downgrade');return x});
  }};
 }
 return Object.freeze({createClient,atLeast,version,preservesFinals});
});
