const test=require('node:test');
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {createClient,atLeast,preservesFinals}=require('../app/r2-snapshot.js');
const now=Date.parse('2026-12-31T00:30:00Z');
const iso=n=>new Date(now+n).toISOString();
function fixture(offset=0){
 const generation=(offset?'b':'a').repeat(64),version=[iso(-3600000),iso(-1800000),iso(-1000+offset)].join('|');
 const [updated,dartsResultsUpdated,dataRevision]=version.split('|');
 const bodies={'events.json':{updated,dartsResultsUpdated,dataRevision,events:[{id:'one',category:'darts',completed:true,result:'4–2'}]},'competitions.json':{tables:{},darts:{}},'data-health.json':{},'score-version.json':{version}};
 const files={},payload={};
 for(const [name,value] of Object.entries(bodies)){
  const path='snapshots/'+generation+'/'+name,raw=JSON.stringify(value);
  files[name]={path,sha256:createHash('sha256').update(raw).digest('hex'),bytes:Buffer.byteLength(raw)};
  payload[path]=raw;
 }
 return {manifest:{schema:1,generation,scoreVersion:version,publishedAt:iso(0),files},payload};
}
function fake(initial=fixture()){
 let current=initial,clock=now,requests=[],fault;
 const fetcher=async url=>{
  const path=new URL(url).pathname.slice(1);requests.push(path);
  if(fault?.(path))throw Error('offline');
  return new Response(path==='current.json'?JSON.stringify(current.manifest):current.payload[path],{status:path==='current.json'||path in current.payload?200:404});
 };
 return {client:createClient({fetcher,clock:()=>clock}),requests,set:x=>current=x,advance:x=>clock+=x,fail:f=>fault=f};
}
test('pins four validated files and reuses unchanged generation',async()=>{
 const f=fake(),a=await f.client.load(),b=await f.client.load();
 assert.equal(a,b);assert.equal(f.requests.length,6);assert.equal(a.files['events.json'].events.length,1);
});
test('new generation is fetched once for concurrent callers',async()=>{
 const f=fake();await f.client.load();f.set(fixture(100));
 const [a,b]=await Promise.all([f.client.load(),f.client.load()]);
 assert.equal(a,b);assert.equal(a.manifest.generation,'b'.repeat(64));assert.equal(f.requests.length,10);
});
test('wrong path, missing file, old publication and invalid schema reject before downloads',async()=>{
 for(const mutate of [m=>m.files['events.json'].path='https://evil.example/data',m=>delete m.files['score-version.json'],m=>m.publishedAt=iso(-86400000),m=>m.schema=2]){
  const x=fixture();mutate(x.manifest);const f=fake(x);
  await assert.rejects(f.client.load());assert.deepEqual(f.requests,['current.json']);
 }
});
test('corrupt body rejected atomically; last-good retained; later recovery',async()=>{
 const f=fake(),old=await f.client.load(),x=fixture(100);
 x.payload[x.manifest.files['events.json'].path]+=' ';
 f.set(x);await assert.rejects(f.client.load(),/integrity/);assert.equal(f.client.current(),old);
 const n=f.requests.length;await assert.rejects(f.client.load(),/backoff/);assert.equal(f.requests.length,n);
 f.advance(15001);f.set(fixture(100));assert.notEqual(await f.client.load(),old);
});
test('unavailable immutable object rejects complete generation',async()=>{
 const x=fixture();delete x.payload[x.manifest.files['competitions.json'].path];
 const f=fake(x);await assert.rejects(f.client.load(),/404/);assert.equal(f.client.current(),null);
});
test('refuses older Pages floor and component regressions even with a newer revision',async()=>{
 const f=fake();await assert.rejects(f.client.load(fixture(100).manifest.scoreVersion),/downgrade/);
 const a=[iso(-100),iso(-200),iso(0)].join('|'),b=[iso(-200),iso(-200),iso(100)].join('|');
 assert.equal(atLeast(b,a),false);
});
test('no downgrade from completed to live',()=>{
 const e={events:[{id:'a',completed:true,result:'4-2'}]};
 assert.equal(preservesFinals({events:[{id:'a',completed:false}]},e),false);
 assert.equal(preservesFinals(e,e),true);
});
test('offline manifest does not replace last-good generation',async()=>{
 const f=fake(),old=await f.client.load();f.fail(()=>true);
 await assert.rejects(f.client.load(),/offline/);assert.equal(f.client.current(),old);
});
