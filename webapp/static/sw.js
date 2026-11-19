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
 *   - An app may *opt in* to keeping named boot assets locally by posting
 *     {type: "cache-boot-assets", urls: [...]} — see the App boot assets section below. Nothing
 *     under /<app>/static/ is ever cached unless the app asked for that exact URL.
 *
 * Bump CACHE_VERSION to invalidate everything on the next visit.
 */

const CACHE_VERSION = "proto-pwa-v1";
const OFFLINE_URL = "/static/offline.html";
const PRECACHE = [OFFLINE_URL];

// Opted-in per-app boot assets live in their own cache so the activate() sweep below, which drops
// every cache that is not the current CACHE_VERSION, cannot take them with it.
const BOOT_CACHE = "proto-boot-v1";
const APP_STATIC = /^\/[^/]+\/static\//;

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
    Promise.all([
      // Navigation preload lets the browser start the page request in parallel with booting this
      // worker. Without it a cold PWA launch pays the worker's own startup *before* the request is
      // even made — and the boot cache below makes that worse, not better, because every app asset
      // is then answered by a worker that has to be running first.
      self.registration.navigationPreload
        ? self.registration.navigationPreload.enable().catch(() => {})
        : Promise.resolve(),
      caches
        .keys()
        .then((keys) =>
          Promise.all(
            keys
              .filter((k) => k !== CACHE_VERSION && k !== BOOT_CACHE)
              .map((k) => caches.delete(k))
          )
        ),
    ]).then(() => self.clients.claim())
  );
});

/* --- App boot assets (opt-in) ---------------------------------------------------------------
 *
 * A page whose first paint is blocked by its own stylesheet cannot show anything — including a
 * loading screen — until that stylesheet arrives. MasterBuilder's is 33 KB and lives under
 * /masterbuilder/static/, which the rules above deliberately leave to the network.
 *
 * So an app opts in for the specific URLs it needs at boot, by posting them here once it has
 * loaded. Only URLs that are *already in* BOOT_CACHE are ever answered from it, which is what
 * keeps the "app code is always fresh" default intact for every other asset and every other app:
 * nothing is cached behind an app's back, and an app that never posts is unaffected.
 */

self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type !== "cache-boot-assets" || !Array.isArray(data.urls)) return;

  const urls = data.urls.filter((raw) => {
    try {
      const url = new URL(raw, self.location.origin);
      return url.origin === self.location.origin && APP_STATIC.test(url.pathname);
    } catch (err) {
      return false;
    }
  });
  if (!urls.length) return;

  event.waitUntil(
    caches.open(BOOT_CACHE).then((cache) =>
      Promise.all(
        // `cache: "reload"` so a stale HTTP-cache copy is not what gets stored for the long term.
        // One failure must not lose the rest, hence the per-URL catch.
        urls.map((url) => cache.add(new Request(url, { cache: "reload" })).catch(() => {}))
      )
    )
  );
});

function bootAsset(request) {
  return caches.open(BOOT_CACHE).then((cache) =>
    cache.match(request).then((cached) => {
      // Not opted in: pass straight through, exactly as before, and store nothing.
      if (!cached) return fetch(request);
      // Opted in: answer instantly and refresh in the background, so a deploy is picked up on the
      // next load — the same one-load-stale trade the /static/ rule already makes.
      fetch(request)
        .then((response) => {
          if (response && response.ok) cache.put(request, response.clone());
        })
        .catch(() => {});
      return cached;
    })
  );
}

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

function networkFirstNavigation(event) {
  // event.preloadResponse is undefined when navigation preload is unsupported, and resolves to
  // undefined when it is enabled but did not run — both fall through to an ordinary fetch.
  return Promise.resolve(event.preloadResponse)
    .catch(() => null)
    .then((preloaded) => preloaded || fetch(event.request))
    .catch(() => caches.match(OFFLINE_URL));
}

self.addEventListener("fetch", (event) => {
  const request = event.request;

  // Only ever touch GETs; everything else is the browser's problem.
  if (request.method !== "GET") return;

  // Same-origin only — never intercept cross-origin (e.g. esm.sh, Azure) requests.
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === "navigate") {
    event.respondWith(networkFirstNavigation(event));
    return;
  }

  if (url.pathname.startsWith("/static/")) {
    event.respondWith(staleWhileRevalidate(request));
    return;
  }

  // Per-app assets: answered from BOOT_CACHE only if the app opted that URL in (see above),
  // otherwise passed to the network untouched.
  if (APP_STATIC.test(url.pathname)) {
    event.respondWith(bootAsset(request));
    return;
  }

  // Everything else (APIs, audio, realtime traffic) is left to the network untouched.
});
