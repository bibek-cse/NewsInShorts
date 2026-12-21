// Keeps the app shell ready so it opens at once, even on a weak connection. Videos and the feed always come fresh.
const C = 'shell-17', SHELL = ['puja-quote.png','Caveat.ttf', './', 'fonts/Anton.ttf', 'fonts/InterDisplay-Medium.otf', 'fonts/InterDisplay-SemiBold.otf', 'logo-192.png', 'agent.js', 'topics.webp', 'launch.jpg', 'stars.webp', 'isro.jpg', 'nasa.jpg', 'clock.jpg', 'focus.jpg', 'satellite.jpg', 'resolution.jpg'];
self.addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== C).map(x => caches.delete(x)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.headers.has('range') || e.request.method !== 'GET' || u.origin !== location.origin || /\/media\/|feed\.json/.test(u.pathname)) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const k = r.clone(); caches.open(C).then(c => c.put(e.request, k)); } return r; }).catch(() => caches.match(e.request, {ignoreSearch: true})));
});
