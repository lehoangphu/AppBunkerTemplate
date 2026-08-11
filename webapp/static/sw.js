/*
 * Prototype platform service worker (root scope "/").
 *
 * Deliberately minimal and safe for a set of network-heavy, realtime apps. It exists to make the
 * apps installable and a little more resilient — NOT to cache dynamic data. The rules:
 *
 *   - Non-GET (POST, etc.), WebSocket upgrades and anything that is not a navigation or a static
 *     asset are passed straight through, untouched. Realtime voice/chat/audio never hit the cache.
 *   - Navigations (HTML) are network-first; only if the network fails do we show the offline page.
 *   - Files under /static/ use stale-while-revalidate: instant from cache, refreshed in the
 *     background. This covers shared CSS/JS/icons and each app's own /<app>/static assets are left
 *     to the network (they are not under /static/), which keeps app code always fresh.
 *
 * Bump CACHE_VERSION to invalidate everything on the next visit.
 */

const CACHE_VERSION = "proto-pwa-v1";
const OFFLINE_URL = "/static/offline.html";
const PRECACHE = [OFFLINE_URL];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_VERSION)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => k !== CACHE_VERSION).map((k) => caches.delete(k)))
      )
      .then(() => self.clients.claim())
  );
});

function staleWhileRevalidate(request) {
  return caches.open(CACHE_VERSION).then((cache) =>
    cache.match(request).then((cached) => {
      const network = fetch(request)
        .then((response) => {
          if (response && response.ok) cache.put(request, response.clone());
          return response;
        })
        .catch(() => cached);
      return cached || network;
    })
  );
}

function networkFirstNavigation(request) {
  return fetch(request).catch(() => caches.match(OFFLINE_URL));
}

self.addEventListener("fetch", (event) => {
  const request = event.request;

  // Only ever touch GETs; everything else is the browser's problem.
  if (request.method !== "GET") return;

  // Same-origin only — never intercept cross-origin (e.g. esm.sh, Azure) requests.
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === "navigate") {
    event.respondWith(networkFirstNavigation(request));
    return;
  }

  if (url.pathname.startsWith("/static/")) {
    event.respondWith(staleWhileRevalidate(request));
    return;
  }

  // Everything else (APIs, per-app assets, audio) is left to the network untouched.
});
