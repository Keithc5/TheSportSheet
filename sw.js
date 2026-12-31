const CACHE='sport-sheet-pwa-v10';
const root=new URL('./',self.location.href);
const shell=['./','./index.html','./app/competition-links.js?v=14','./app/r2-snapshot.js?v=1','./app/rugby-badges.js?v=1','./app/competition-links.css?v=13','./app/football-clock-180.png','./app/football-clock-192.png','./app/football-clock-512.png','./manifest.webmanifest'];
const datasets=['data/events.json','data/competitions.json'];
async function refreshData(c,path,request){const res=await fetch(request,{cache:'no-cache'});if(!res.ok)throw Error('Network response');const body=await res.clone().json();if(!body||typeof body!=='object'||(path==='data/events.json'&&!Array.isArray(body.events)))throw Error('Invalid data');await c.put(new URL(path,root).href,res.clone());return res;}
self.addEventListener('install',e=>e.waitUntil((async()=>{const c=await caches.open(CACHE);await c.addAll(shell.map(path=>new Request(new URL(path,root),{cache:'reload'})));await Promise.allSettled(datasets.map(p=>refreshData(c,p,new URL(p,root).href)));await self.skipWaiting();})()));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('sport-sheet-pwa-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url);
 if(e.request.method!=='GET'||u.origin!==root.origin||!u.pathname.startsWith(root.pathname))return;
 const path=u.pathname.slice(root.pathname.length),data=datasets.includes(path);
 if(!data&&e.request.mode!=='navigate'&&!shell.some(s=>new URL(s,root).pathname===u.pathname))return;
 const key=data?new URL(path,root).href:e.request.mode==='navigate'?root.href:e.request;
 e.respondWith((async()=>{const c=await caches.open(CACHE);try{if(data)return await refreshData(c,path,e.request);const res=await fetch(e.request,{cache:'no-cache'});if(!res.ok)throw Error('Network response');await c.put(key,res.clone());return res;}catch{const saved=await c.match(key);return saved||new Response('Offline; no saved copy available',{status:503});}})());
});

