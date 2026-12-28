const CACHE = 'newsinshorts-ai-6';
const ASSETS = ['./','index.html','style.css','app.js','foryou.js','logo.svg','manifest.json'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(ASSETS)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(
  keys.filter(k=>k!==CACHE && k.startsWith('newsinshorts-ai-')).map(k=>caches.delete(k))
)).then(()=>self.clients.claim())));
self.addEventListener('fetch', e=>{
  const req=e.request, url=new URL(req.url);
  if (req.method!=='GET'||req.headers.has('range')|| !ASSETS.some(a=>new URL(a,self.registration.scope).pathname===url.pathname && url.origin===location.origin)) return;
  e.respondWith((async()=>{
    const cache=await caches.open(CACHE);
    try {
      const r=await fetch(req);
      if (r.ok) await cache.put(req,r.clone());
      return r;
    } catch {return await cache.match(req,{ignoreSearch:true}) || Response.error()}
  })());
});
