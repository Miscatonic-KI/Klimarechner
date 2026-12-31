const C='klimarechner-v2';
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(['./index.html','./manifest.json','./icon.png','./icon-192.png'])));self.skipWaiting()});
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
// erst Netz (Updates kommen an), offline aus dem Speicher
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!='GET'||new URL(r.url).origin!=location.origin)return;
e.respondWith(fetch(r).then(a=>{if(a.ok){const k=a.clone();caches.open(C).then(c=>c.put(r,k))}return a}).catch(()=>caches.match(r,{ignoreSearch:true})))});
