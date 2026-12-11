const CACHE='ecolift-static-v0.8.0';
const STATIC=['/offline','/static/css/main.css','/static/css/accessibility.css','/static/js/main.js','/static/icons/brand-logo.webp','/static/icons/app-192.png','/static/icons/app-512.png','/static/icons/apple-touch-icon.png','/static/icons/favicon.svg'];
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(c=>c.addAll(STATIC)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('ecolift-static-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{const r=event.request;const url=new URL(r.url);if(r.method!=='GET'||url.origin!==self.location.origin)return;if(r.mode==='navigate'){event.respondWith(fetch(r).catch(()=>caches.match('/offline')));return;}if(STATIC.includes(url.pathname)){event.respondWith(caches.match(url.pathname).then(c=>c||fetch(r)));}});
