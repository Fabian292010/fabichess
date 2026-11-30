// FabiChess service worker: cache the app shell so the board loads offline.
// Analysis still needs the server; the UI says so instead of spinning.

const CACHE = 'fabichess-v1';
const SHELL = [
  '/',
  '/static/app.js',
  '/static/manifest.json',
  '/static/vendor/chessground/chessground.base.css',
  '/static/vendor/chessground/chessground.brown.css',
  '/static/vendor/chessground/chessground.cburnett.css',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (url.pathname.startsWith('/api/')) return; // never cache API calls
  event.respondWith(
    caches.match(event.request).then(
      (cached) => cached || fetch(event.request).then((res) => {
        if (!res.ok) return res; // never cache error responses
        const copy = res.clone();
        caches.open(CACHE).then((cache) => cache.put(event.request, copy));
        return res;
      })
    )
  );
});
