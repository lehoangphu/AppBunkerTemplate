/* LegalRally service worker.
 *
 * Served from /legalrally/sw.js rather than from static/, because a worker's default scope is the
 * directory it is served from — from static/ it would only ever control the assets, not the app.
 *
 * It caches the app shell so the page opens in a tunnel or a dead spot, and nothing else. Routing
 * responses carry a live traffic estimate; a cached one would be a lie, and this app is built on
 * that estimate being true at the moment you lock it in.
 */

const CACHE = "legalrally-v1";
const SHELL = [
  "{{ shell }}",
  "{{ url_for('legalrally.static', filename='css/legalrally.css') }}",
  "{{ url_for('legalrally.static', filename='js/legalrally.js') }}",
  "{{ url_for('legalrally.static', filename='icons/icon.svg') }}",
  "{{ url_for('static', filename='css/style.css') }}",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  // Never serve a stale route, run or leaderboard. Live data or nothing.
  if (url.pathname.indexOf("/legalrally/api/") === 0) return;
  if (url.pathname === "/legalrally/config") return;

  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response && response.ok && SHELL.indexOf(url.pathname) !== -1) {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy));
        }
        return response;
      })
      .catch(() => caches.match(request).then((hit) => hit || caches.match("{{ shell }}")))
  );
});
