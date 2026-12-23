// Cache only the static page, never camera responses or files.
const CACHE='lytro-a1-pages-v3-'+self.registration.scope;
const INDEX=new URL('./index.html',self.registration.scope).href;
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.add(INDEX)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||e.request.mode!=='navigate')return;const u=new URL(e.request.url);if(u.origin!==self.location.origin||!(u.href.split(/[?#]/)[0]===INDEX||u.href.split(/[?#]/)[0]===self.registration.scope))return;e.respondWith(fetch(e.request).then(async r=>{if(r.ok){const c=await caches.open(CACHE);await c.put(INDEX,r.clone());}return r;}).catch(()=>caches.match(INDEX)));});
