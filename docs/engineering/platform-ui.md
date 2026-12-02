# Shared platform UI and identity

Detailed UI, authentication and launcher behavior moved from the former root `AGENTS.md`. Load the relevant subsection when changing these shared surfaces.

## Phone UX standard for all future apps

Use the current [BookReader experience](../../webapp/bookreader/bookreader.md#native-style-library-and-listening-ux--october-2026)
as the interaction and visual-quality reference for every future app. Inspect its
[`experience.css`](../../webapp/bookreader/static/css/experience.css),
[`experience.js`](../../webapp/bookreader/static/js/experience.js) and
[UX study](../../webapp/bookreader/ux-study.md) before designing a new app.
Adapt the pattern to the app's purpose and existing shared shell.

- **Feel like a native phone app.** Give each main task a focused screen. Use a small,
  stable tab bar for primary experiences and dedicated pages or dismissible sheets for
  details and settings. Keep navigation predictable, support Back, and preserve task
  state when switching screens.
- **Own the viewport and prevent chrome collisions.** The default `base.html` styles `.shell`
  with desktop measure and 1.5rem padding, and fixes `auth-fixed` ("Sign in with Google") at the top-right.
  Phone apps must take full viewport ownership:
  `body:has(.my-app) .shell { width: 100%; max-width: none; padding: 0; margin: 0; height: 100dvh; min-height: 0; display: flex; flex-direction: column; }`
  and `body:has(.my-app) { overflow: hidden; }`.
  Suppress fixed outer collisions via `{% block auth_chrome %}{% endblock %}` and `{% block site_footer %}{% endblock %}`;
  integrate authentication and privacy links cleanly inside header pills, modal sheets, or settings views.
- **Strictly eliminate horizontal overflow.** Long horizontal button bars or unconstrained rows force
  mobile browsers into horizontal scrolling, clipping titles and controls. Keep all containers within
  the mobile viewport (375px–430px), using bottom thumb navigation or flexible scroll strips.
- **Minimize scrolling.** Fit the primary controls and navigation within the phone's
  visible viewport. Prefer focused screens over one long dashboard. Use bounded
  scrolling for genuinely long lists, chat, text and settings; never clip content or
  make required actions unreachable to force a no-scroll layout.
- **Design for touch.** Use large, clearly labeled buttons with touch targets at least
  44 by 44 CSS pixels and enough space between adjacent actions. Keep frequent actions
  easy to reach with one hand. Provide obvious pressed, selected, disabled and loading
  states; do not depend on hover.
- **Use beautiful, coordinated colors.** Start from the app's theme colors and shared
  design tokens. Use deliberate accents, balanced spacing, readable typography and
  cohesive surfaces, drawing on BookReader's navy/blue/amber treatment where appropriate.
  Maintain readable contrast and communicate status with text or icons as well as color.
- **Handle real phone conditions.** Account for safe areas, dynamic viewport height,
  the software keyboard, portrait and landscape, and installed PWA mode. Keep the
  layout usable on desktop and with enlarged text, keyboard navigation and screen readers.
  Sheets must manage and restore focus.
- **Review and iterate before shipping.** Walk through the main task, navigation,
  empty/loading/error states and recovery at small phone sizes. Check for horizontal
  overflow, unnecessary document scrolling, hidden controls and awkward tap targets.
  Use Chromium and WebKit for relevant browser checks; record what was tested, improve
  usability issues found, and identify any physical-device behavior still unverified.
  Document the app's screen flow and UX decisions in its rebuild specification.

## The home launcher and app catalog

### Platform introduction

The launcher links to the public visual introduction at `/about`. This is a platform page,
not a registry subapp. Its nine-slide deck and `/about/download` export serve the same
self-contained HTML, with embedded assets, phone/keyboard navigation and print support.
It performs no database or model calls. See [the presentation specification](../../webapp/about/about.md).

The platform feedback widget is disabled globally. The shared shell intentionally does not include
`_feedback.html` or load its CSS/JavaScript, so no launcher, admin, or app page extending `base.html`
shows feedback controls. The service blueprint and protected API routes remain registered; see
`webapp/feedback/feedback.md` for its service contract.

The home page (`webapp/templates/index.html` + `webapp/static/js/launcher.js`) is a single-page
launcher, and `webapp/catalog.py` is the DB layer behind it. Together they give app isolation and a
dynamic, DB-backed directory.

### Isolation via iframe framing

- Apps extend the bare `base.html`, so `/<app>` renders standalone. The launcher is the only page
  with a masthead.
- **Progressive enhancement.** Each app card is a real `<a href="/<app>">`. `launcher.js` adds an
  `html.js` flag and intercepts clicks: instead of navigating, it sets `location.hash = "#<slug>"`
  and loads the app into `#app-iframe` beneath the pinned masthead, revealing the "← All
  applications" back link and hiding the launcher's own footer. With **JS off**, the card is just a
  link to the standalone app — nothing is lost. Modified clicks (ctrl/meta/shift/alt/middle) are
  left alone so "open in new tab" still works.
- **Hash routing.** `#<slug>` frames that app; an empty hash shows the directory. Deep-linking to
  `/#<slug>` frames it on load; the back link uses `history.pushState` to drop the hash without a
  reload. Same-origin iframe, so there is no `X-Frame-Options`/CSP to set.
- The fill-viewport chain is `.shell` (`min-height:100vh`, flex column) → `main.launcher` (`flex:1`)
  → `.app-frame` (`flex:1`) → `iframe` (`flex:1`, `min-height:32rem`). Keep it intact or the framed
  app collapses.
- **Powerful browser features must be delegated to the frame or they are denied outright.**
  `#app-iframe` carries `allow="geolocation; screen-wake-lock; microphone; autoplay; web-share"`.
  Permissions
  Policy defaults to `self` for the top document only, so a framed app asking for geolocation gets a
  silent denial with no prompt and no error worth reading. Add to that list when an app needs a new
  capability; there is no per-app opt-in. `web-share` is on the list because Fate Reader hands the
  native share sheet a generated PDF **file** — sharing a `blob:` URL instead gives a messaging app a
  dead link, which is the whole reason a file-sharing app must never fall back to one.
- **Install prompts and OAuth navigations only work top-level.** That is what the "Full view" button
  (`#app-open`) is for — a PWA cannot be installed from inside the frame, and Google's sign-in page
  refuses to render in one (hence `target="_top"` on the auth control).

### DB-backed catalog — `webapp/catalog.py`

Two platform-owned tables, prefixed `home_` (the launcher owns them), created lazily and tolerant of
a down/racing DB exactly like `translator/schema.py`:

| Table | Columns | Drives |
| ----- | ------- | ------ |
| `home_apps` | `slug` (PK), `name`, `description`, `url`, `tag`, `first_seen_at` | **Latest** (newest `first_seen_at` first) |
| `home_app_opens` | `id` (PK), `slug`, `opened_at` — one row per open | **Popular** (`COUNT(*)` per slug) |

- **`registry.py` is the source of truth for metadata; the DB augments it** with `first_seen_at` and
  open counts. On every `/`, `catalog.list_apps(SUB_APPS)` upserts the registry into `home_apps`
  (inserting new apps with `first_seen_at = now()`, updating name/desc/url/tag for existing ones —
  `first_seen_at` never moves), then returns only apps still in the registry, newest-first, each with
  its `opens` count. A retired app vanishes from the home page but keeps its history.
- **Open counting** is an `@app.after_request` hook (`_track_app_open`) in `app.py`: on a `200` HTML
  `GET` whose path exactly matches a registered app root (`_APP_PATHS`), it calls
  `catalog.record_open(slug)`. It counts both direct loads and iframe framing (the iframe loads
  `/<app>` too), and matches only the app root — not sub-routes, assets or `/health`. Apps stay fully
  decoupled from tracking.
- **Degradation.** `CATALOG_ERRORS = (SQLAlchemyError, OSError, RuntimeError)` — `RuntimeError`
  matters because `db.get_engine()` raises it when no connection string is configured. If the DB is
  unreachable, `list_apps()` falls back to the static registry (opens `0`, Latest = registry order)
  and `record_open()` silently no-ops, so the home page always renders and `/` stays `200`.
- **Front end (`launcher.js`).** The grid is server-rendered in Latest order with
  `data-slug/name/desc/opens/first-seen` on each `<li>`. The **Latest/Popular** toggle reorders those
  `<li>`s client-side (Popular = `data-opens` desc, tie-break newest first) and persists the choice in
  `localStorage["home-sort"]`; the **search** box substring-matches name+description, toggling
  `hidden`, updating the count, and showing a "no matches" state. Both controls are gated behind
  `html.js`, so no-JS still gets a usable Latest grid.
- Uses `DATABASE_URL` (the same engine as every other app) — no new environment variable.

## Native AppBunker on iOS

The iPhone/iPad shell in [`mobileapp/appbunker/ios`](../../mobileapp/appbunker/ios/README.md)
uses one persistent, canonical-origin webview with on-use system media permissions, native
file/photo selection, share/export handling and a searchable native subapp switcher.
The Apps chooser opens full-screen with search, recents and Done, keeping the
underlying page attached. Cold launch restores the last successfully opened subapp
by its catalog ID and entry point, not a full browsing/auth URL. Explicit home
navigation clears this choice; unknown saved IDs fall back to home.
The webview fills the window edge-to-edge. A bottom-left floating ellipsis menu holds
Apps and the existing utility/account actions, with no reserved native toolbar or
standalone Back/Apps buttons. The overlay respects safe areas and the keyboard and
floats above app bottom controls rather than covering navigation/composer actions;
web content owns its existing CSS safe-area padding, and swipe-back stays available.
The web platform publishes `/native/catalog` from the registry and progressively adapts
the launcher only when the versioned native bridge exists. Native mode opens subapps as
top-level documents; browser/PWA/Android framing stays unchanged. Native grants never
bypass iOS consent and never extend to external frames/sites.
The native bridge resets WebKit's audio-session override to `auto` at each trusted
top-level document start so a playback-only subapp cannot block the next app's microphone.
This does not request capture or override an app's own subsequent playback choices.
See [the integration spec](../../webapp/native_shell/native_shell.md) for routes,
authentication configuration, UX and validation/physical-device limits.

## Progressive Web App support

Every app — and the launcher — is an installable **Progressive Web App**: an iPhone or Android user
can open it in the browser and "Add to Home Screen" to get a home-screen icon that launches the app
standalone (no browser chrome), with its own name, colour and icon. It is driven entirely from
`registry.py`, so **a new app is PWA-ready with zero extra wiring** — it inherits sensible defaults
and sets its own colour/short name plus the required app-owned artwork described below.

### How it fits together

```
request "/<slug>/…"  -> inject_pwa() (context processor, keyed on request.path)
                         |- <link rel=manifest href="/<slug>/manifest.webmanifest">  (scope /<slug>/)
                         |- <meta theme-color = app accent>
                         |- Apple standalone meta + apple-touch-icon
                         \- registers /sw.js  (one root-scoped worker for the whole origin)
request "/" (launcher) -> site "Prototype" manifest at /manifest.webmanifest  (scope /)
```

- **`webapp/pwa.py` is the single source of PWA truth.** `manifest_for(slug|None)` builds each web
  manifest (None = the launcher; an unknown slug returns None so the route can 404); `pwa_context(path)`
  returns the per-request `<head>` values (`manifest_url`, `theme_color`, `title`, `icon_slug`,
  `status_bar_style`) that `base.html` renders. It reads `SUB_APPS` from `registry.py` and augments
  each with a theme colour, short name and content-versioned icon URLs.
- **`registry.py` carries the identity.** `SubApp` has optional `short_name` and `theme_color`
  (empty falls back to the app name and `pwa.DEFAULT_THEME`). Artwork lives in each app's `static/icons/` folder.
- **`app.py` wires three routes** — `GET /manifest.webmanifest` (site), `GET /<slug>/manifest.webmanifest`
  (per app, validated against the registry → 404 for unknown), and `GET /sw.js`. The service worker
  **must** be served from the root with `Service-Worker-Allowed: /` (a worker's default scope is the
  directory it is served from), so `/sw.js` is its own route, not a `/static/` file. `inject_pwa` is
  a context processor, so PWA tags reach every page that extends `base.html` — health/JSON routes
  don't render it, so nothing leaks into them.
- **`base.html`** renders the manifest link, `theme-color`, the Apple standalone meta
  (`apple-mobile-web-app-capable`, `-status-bar-style`, `-title`), `apple-touch-icon` and
  `mobile-web-app-capable`, plus `viewport-fit=cover` on the shared viewport and a tiny SW-registration
  script. **These live in an overridable `{% block pwa %}`** — an app that ships its own manifest and
  icons (LegalRally does) overrides that block so it isn't given two manifests or a wrong status bar.

### The service worker is deliberately minimal (safe for realtime apps)

`webapp/static/sw.js` exists to make apps installable and a little more resilient — **not** to cache
dynamic data. Several apps stream realtime audio/chat, so the worker never touches that traffic:

- non-GET, cross-origin, and anything that isn't a navigation or a `/static/` asset → **passed
  through untouched** (APIs, POST, WebSocket, audio never hit the cache);
- navigations (HTML) → network-first, falling back to the precached `static/offline.html` only when
  offline (pages themselves are never cached, so app code stays fresh);
- `/static/**` → network-first with HTTP revalidation; cached copies are used only after a network failure.

**Navigation preload is enabled**, so the browser starts the page request in parallel with booting
the worker instead of after it. Without it a cold PWA launch pays the worker's own startup *before*
the request is even made — and the boot cache below makes that worse rather than better, because
every app asset is then answered by a worker that has to be running first.

Bump `CACHE_VERSION` in `sw.js` to invalidate everything on the next visit.

#### An app can opt individual boot assets in — nothing is cached behind its back

`/<app>/static/**` is left to the network by that third rule, which keeps app code fresh but means a
render-blocking app stylesheet is refetched on every visit — and **nothing paints until it lands**,
including a loading screen. So the worker takes one message:

```js
// from the page, after `load` so it never competes with the fetches it is caching
navigator.serviceWorker.ready.then((reg) =>
  reg.active.postMessage({ type: "cache-boot-assets", urls: ["/xyz/static/css/xyz.css"] }));
```

Those URLs go into the **separate `proto-boot-v2` cache** and become offline fallbacks.
Online requests always revalidate against the server before using a cached copy. Three properties are load-bearing:

- **Only URLs already in that cache are ever served from it.** An asset nobody opted in is fetched
  and stored nowhere, so the default is unchanged for every other asset and every other app.
- **Only same-origin `/<app>/static/` URLs are accepted**, so the message cannot be used to cache a
  page, an API response or a third-party script.
- **It is a different cache name from `CACHE_VERSION` on purpose.** `activate()` deletes every cache
  that is not the current version, so boot assets kept in the versioned cache would be thrown away
  by the next bump — silently returning every opted-in app to a cold second load.

Build the URL list with `url_for` and hand it to the page in a data attribute, so it cannot drift
from what the template actually links. MasterBuilder is the reference (`webapp/masterbuilder/
templates/masterbuilder/index.html`, verified by `webapp/tools/check_masterbuilder_loading.py`).
Online refreshes must never show one-load-old code. `freshness.py` gives server-rendered static
URLs a content-based `rev` query parameter and sets HTML to `private, no-cache`, static responses
to `no-cache`, and the deployment release marker to `no-store`. Existing `no-store` policies remain
stronger and are preserved. The root worker revalidates static and opted-in boot URLs with
`cache: "no-cache"`, retaining cached copies only as offline fallbacks. Cache generations are
`proto-pwa-v2` and `proto-boot-v2`; activation removes obsolete generations. Registration uses
`updateViaCache: "none"` and explicitly checks for a worker update on page load. It never forces
a mid-session reload, interrupts recording, or clears localStorage/IndexedDB.

Apps using ES modules must also version transitive imports: Presentation1 emits an import map
covering every local module, so changing a dependency invalidates its URL independently of its
parent. The launcher and embedded app HTML both revalidate when refreshed.

#### Caching that stylesheet is not enough — a render-blocking `<link>` blocks the loading screen too

This is the trap the paragraph above walks right up to and does not close, and it cost a second
round of work. **A render-blocking stylesheet blocks first paint for the whole document**, so an
inlined, asset-free loading screen is still unpaintable until it lands. Caching shortens that wait
and cannot remove it: the first load of a deployment is always a miss, a cached answer still comes
*through* the worker, and blocking is blocking whether it takes 800 ms or 8 ms. MasterBuilder shipped
an inlined loading screen, cached its boot assets, and was still measured painting at **2064 ms**.

An app that wants a loading screen must therefore also stop its stylesheet blocking:

```html
<link rel="stylesheet" media="print" onload="this.media='all'" href="…/xyz.css" />
<noscript><link rel="stylesheet" href="…/xyz.css" /><style>.xyz-loading{display:none!important}</style></noscript>
```

That inverts what the loading screen is for — it now covers the *unstyled* page a non-blocking
stylesheet necessarily exposes — so **do not clear it when the app has booted; clear it when the
stylesheet has applied**. Have the stylesheet set a sentinel custom property (`--xyz-css: 1`) and
poll for it with `setTimeout`, not `requestAnimationFrame`, which does not fire in a background tab.

Then give the screen a **hard release that does not wait on the stylesheet at all** — MasterBuilder's
12 s failsafe calls the hide path directly, while the ordinary paths poll with a 5 s ceiling. A
release that can itself be held up by a stylesheet that is never coming is not a release, and a
loading screen must never be able to become the outage.

## Distinctive app icons

Every new app must ship a distinctive, clean, simple mark that communicates its actual purpose.
Use one recognizable pictogram and a coordinated, high-contrast palette. Avoid generic initials,
shared placeholders, fine detail and text that disappears at 16px. Preserve existing user-selected
artwork unless the user asks to replace it. Users may request a different icon later; replace the
source and regenerate the variants, without changing the app identity, manifest id or scope.

**Source:** `webapp/<slug>/static/icons/icon.svg`. Keep app assets inside their app. The launcher
alone uses `webapp/static/icons/prototype/`. Use simple vector shapes for pictograms; if keeping
owner-selected raster art, embed it in the SVG and keep `icon-maskable-source.png` for its opaque
full-bleed variant. Source artwork must be local and self-contained, with no scripts, fonts or
external resources. Leave the important mark inside the central mask-safe circle (radius 40%);
use a full-bleed opaque background for maskable/Apple artwork. Inspect circle/squircle crops.

**Committed outputs:** `favicon.ico` (16/32/48), `favicon-16.png`, `favicon-32.png`, `icon-192.png`,
`icon-512.png`, `icon-maskable-512.png`, and opaque `apple-touch-icon.png` (180). The shared shell
emits SVG, PNG and ICO favicons plus the Apple PNG. Manifests use separate `any` and `maskable`
PNGs. LegalRally retains its own manifest/status-bar settings while using the same PNG family.
The launcher displays each icon and switches its tab favicon when framing that app, restoring the
launcher icon on return. No shared trailing favicon may override an app's identity.

**Regeneration from the repository root (development dependencies only):**

```powershell
npm install --prefix "$env:TEMP/appbunker-icon-tools" --registry https://registry.npmjs.org @resvg/resvg-js@2.6.2
$env:NODE_PATH = "$env:TEMP/appbunker-icon-tools/node_modules"
# Pillow must be available in the development Python environment; no runtime dependency.
python webapp/tools/generate_pwa_icons.py
python webapp/tools/check_app_icons.py
```

The Python wrapper invokes the SVG renderer and writes multi-resolution ICO files with Pillow.
It never recreates or overwrites authored SVG sources. Commit sources and outputs together;
`pwa.icon_identity()` hashes source content into URLs so replacements refresh cached assets after
deployment/restart. Unknown/empty catalog slugs use the launcher identity; a registered app must
still supply its own source and output variants. Browser test fixtures inject this same identity.
Old `webapp/static/icons/<slug>/` assets remain for existing installations and
legacy URLs, but new head/manifest references use app-owned assets. Do not regenerate old monograms.
Installed home-screen icons may remain cached by the OS until it refreshes or the user reinstalls.

**Verification:** `check_app_icons.py` runs in CI, enumerates the registry, rejects duplicate or
missing artwork, verifies dimensions/ICO entries and serves every head/manifest icon through real
Flask static routes without using a database. Review a contact sheet at 16px, 32px and app size;
check real app pages, the launcher/embedded-app/back transitions, and Apple/maskable variants.
Update the app rebuild spec and configured docs mirror when its identity changes.

### iOS specifics (the reason this exists)

- Install is **manual via the Share sheet** — iOS has no `beforeinstallprompt`, so there is no
  in-page "Install" button to offer.
- `apple-mobile-web-app-capable=yes` launches standalone; `apple-mobile-web-app-title` sets the
  home-screen label (older iOS ignores the manifest's `short_name`); `apple-touch-icon` must be a
  full-bleed PNG with no transparency.
- `viewport-fit=cover` lets standalone apps use `env(safe-area-inset-*)`. No splash screen or push
  without extra work. MeetingApp already handles the on-screen-keyboard/visual-viewport case itself.
- **`viewport-fit=cover` also draws the page *under* the Dynamic Island, so anything anchored to
  the top of the viewport must add the inset back — use the `--safe-top` / `--safe-bottom` tokens.**
  They are defined once on `:root` in `static/css/style.css` as
  `env(safe-area-inset-top|bottom, 0px)`, and `.shell` already applies `--safe-top` to its
  `padding-top`, so ordinary in-flow app pages need nothing. Only a surface that **escapes
  `.shell`** has to do it itself: a `position: fixed` element with its own `top`, an `inset: 0`
  overlay, or a rule that replaces `.shell`'s `padding` shorthand outright. Today that is
  `.auth-fixed`, `.lr-consent`, `.shell:has(.lr[data-screen="drive"])`, `.ma-head`, `.ma-gate`,
  `.ma-stage-head`, `.ma-prejoin-head` and `.br-rm-top`.

  **An `inset: 0` overlay inside an already-fixed root counts, and the CSSOM lint cannot see it.**
  The lint walks `position: fixed` rules, so a full-screen overlay declared `position: absolute`
  inside a fixed, top-anchored parent — which is how MeetingApp's call stage and prejoin screens are
  built — is top-anchored in every way that matters and passes the lint regardless. When you add a
  surface that fills its parent, ask where that parent's top edge lands on glass, not what the
  `position` keyword says.

  The mirror image applies at the bottom: a bottom-anchored overlay covers the tab bar that was
  holding the home indicator clear, so it inherits that job (`.ma-sheet-card`, `.ma-panel` and
  `.ma-tabbar` all carry `--safe-bottom`).

  Write `calc(<base> + var(--safe-top))`, never a bare `env()`. **Chromium reports
  `env(safe-area-inset-*)` as `0` because there is no device to ask**, so an inline `env()` is
  invisible to every check we can run, whereas a test can override the token and measure that the
  surface really moved. `check_safearea.py` (**44**) does exactly that, and its last part is a lint
  over the CSSOM that fails if any `position: fixed` rule sets its own non-zero `top` without the
  token — so a new top-anchored surface cannot quietly reintroduce the bug.

  This was not theoretical: the sign-in pill sat at `top: 0.7rem`, i.e. y=11–42 on an iPhone 15
  Pro, entirely inside the island's own 11–48 band. The drive screen's exit button, the consent
  gate, the MeetingApp header and the reader's close button were all behind the camera too.
- **Pinch-zoom is disabled platform-wide — this is a hard requirement.** Every app and the launcher
  render the single locked viewport `width=device-width, initial-scale=1, maximum-scale=1,
  user-scalable=no, viewport-fit=cover` (`pwa.VIEWPORT`, emitted by `base.html`). These are
  phone-style, app-like PWAs, not scrollable documents, so pinch-zoom and the iOS tap/focus-zoom are
  always off. iOS honours the lock **only for installed PWAs** — Safari tabs ignore
  `user-scalable=no` by design — while Android honours it everywhere. **Do not add a per-page
  `<meta name="viewport">` override, and do not re-enable zoom for an individual app.** For this to
  actually suppress the iOS focus-zoom, **every text input must be ≥16 px** — a sub-16px input still
  zooms on focus regardless of the viewport lock, so keep search boxes, composers and fields at
  16 px or larger.

## Search engines and scrapers — the whole site is `noindex`

`webapp/robots.py` is the one place that decides who may fetch what, wired into `app.py` once so it
covers every blueprint, every template and every static asset. **appbunker.org is a personal
prototype and is not meant to be a search result**, so a new app inherits the policy with zero
wiring — there is no per-app opt-in and there must not be one.

Three levers, in increasing order of force:

| Lever | Where | What it does |
| ----- | ----- | ------------ |
| `X-Robots-Tag: noindex, nofollow, noarchive, nosnippet, noimageindex, …` | an `after_request` on **every** response | The deindexing signal. A header, not a tag, because a manifest, a stylesheet or a generated PDF is indexable on its own and cannot carry a `<meta>`. |
| `<meta name="robots">` | `templates/base.html`, from the `robots_meta` context value | Belt to the header's braces, for anything that reads HTML but not headers. Sits **outside** `{% block pwa %}`, so an app that overrides that block (LegalRally) still gets it. |
| `GET /robots.txt` | a route, generated per mode | Asks well-behaved crawlers not to fetch, and names the AI-training tokens in their own groups. |
| `403` at the door | a `before_request` gate | For user agents that identify as AI/SEO/archive scrapers. Politeness files are advisory; this is not. |

### `Disallow: /` does not deindex anything — this is the whole design

The obvious implementation (`User-agent: * / Disallow: /` and nothing else) is **worse than doing
nothing** for a site already in an index. A crawler that is disallowed never fetches the page, so it
never reads `noindex`, so the URL stays indexed — as a bare, snippet-less result — indefinitely.
Google documents this outright: for a page to be *dropped*, it must be **crawlable** so the
`noindex` can be read.

So the default mode is `deindex`, not `block`, and the modes are switchable with the single
environment variable `SEARCH_INDEXING` (unset ⇒ `deindex`, so production needs no app setting):

| `SEARCH_INDEXING` | Search engines that honour `noindex` | Everyone else | AI/SEO/archive scrapers |
| ----------------- | ------------------------------------ | ------------- | ----------------------- |
| `deindex` (default) | may crawl, and are told `noindex` on every response | `Disallow: /` | `403` |
| `block` | `Disallow: /` **and** `403` | `Disallow: /` | `403` |
| `allow` | ordinary site — no headers, no meta, no restrictions | — | — |

`deindex` is the state that makes the site *disappear*. `block` is the state that stops it being
*fetched*, and is only the right answer once the index is already empty — flip to it later with an
app setting, not a code change.

### Two things are never refused, and both are load-bearing

- **`/robots.txt` itself.** Google treats a `403` on `robots.txt` as *"no crawl restrictions
  known"* — the exact opposite of what the status code looks like it is saying. Refusing the file
  is how you accidentally invite the crawl you were trying to prevent.
- **`/health` and `/health/db`.** They are how a deploy is proved to be up; a probe with an odd user
  agent must never be turned away by a policy about search engines.

### What is deliberately *not* on the deny list

`curl`, `python-requests`, Playwright and headless Chromium. Every tool in `webapp/tools`, the
MasterBuilder worker agents and the deployment checks talk to this site with them, and a headless
browser is how half the `check_*.py` files work. A user-agent deny list only ever catches crawlers
that are honest about being crawlers, so blocking an ambiguous agent costs a real caller and buys
nothing against anyone who simply changes their string.

Verify the whole policy — all three modes, no browser, no network — with:

```powershell
cd webapp
python tools\check_robots.py
```

## Platform sign-in — Google OAuth shared across every app

`webapp/auth.py` adds one Google login for the whole site. Because every app is a blueprint on the
**one Flask process and one origin**, a single signed session cookie set at `/` is sent to every app
path automatically — so a user signs in once and stays signed in across all apps. There is no
per-app login.

- **The button lives in the shared shell, so it appears on every app.** `templates/_auth.html` is the
  control (Google button when signed out; avatar + name + Sign out when signed in). `base.html`
  renders it in a fixed top-right pill via `{% block auth_chrome %}`, so **every** app that extends
  `base.html` shows it with zero per-app work. The home launcher blanks that block and instead
  `{% include "_auth.html" %}` inside its masthead (`.masthead-right`), next to the Live status.
- **Breaking out of the iframe.** The launcher frames apps in an iframe, and Google's sign-in page
  refuses to render in a frame (`X-Frame-Options`). Both the login link and the logout form therefore
  carry `target="_top"`, so the OAuth navigation happens in the top window. Harmless standalone.
- **Routes** (blueprint `auth`, prefix `/auth`): `GET /auth/login` (stashes a sanitised `next`, then
  `authorize_redirect`), `GET /auth/callback` (exchanges the code, stores `sub`/`email`/`name`/
  `picture` in `session["user"]`, returns to `next`), `POST|GET /auth/logout` (drops the session),
  `GET /auth/me` (JSON `{enabled, authenticated, user}` for client-side use). `_safe_next()` allows
  only same-site relative paths, so `next` can never be an open redirect.
- **Native apps sign in through `POST /auth/native`.** Google refuses to run its OAuth inside an
  embedded WebView (`disallowed_useragent`), so neither the AppBunker Android app
  (`mobileapp/appbunker/`) nor the Timer iOS app (`mobileapp/timer/`) can use `/auth/login`. Each
  signs in natively, then posts the resulting Google **ID token** here. `native()` verifies it via
  Google's tokeninfo endpoint — issuer must be Google, an unverified email is rejected, and the
  audience must be **one of this project's own OAuth client ids** — then sets exactly the same
  `session["user"]` the web callback does. The app's WebView shares that one cookie, so the whole
  site is signed in. Returns `503` when Google is unconfigured, like the rest of `/auth/*`.
- **The audience is a set, and that is not a loosening.** An ID token's `aud` names the client the
  sign-in was configured against, and the platforms disagree: Android's Credential Manager addresses
  it to the **web** client (`GOOGLE_CLIENT_ID`), while an iOS build addresses it to the web client
  when a `serverClientID` is set and to its **own** client otherwise. Google's documented rule is to
  check `aud` is "one of your app's client ids", which is what `auth._native_audiences()` does —
  `GOOGLE_CLIENT_ID` plus the optional `GOOGLE_IOS_CLIENT_ID`. Both are clients of the same Google
  Cloud project, so a token addressed to either was still issued to us; anybody else's client is
  still refused, and that refusal is the property the check exists for. Neither is a secret — a
  client id is public, and an iOS client has no secret at all. Leaving `GOOGLE_IOS_CLIENT_ID` unset
  changes nothing for the web and Android flows.
- **Additional native Apple apps** use the existing `/auth/apple/native` token-verification
  flow. Preserve `APPLE_CLIENT_ID` for the original app and explicitly add provisioned bundle
  identifiers to `APPLE_ADDITIONAL_CLIENT_IDS` (comma-separated). AppBunker iOS uses
  `org.appbunker.app`; it is not implicitly trusted without that configuration.
- **Templates see the user everywhere.** `auth.init_app` registers a context processor exposing
  `current_user` (the dict or `None`) and `auth_enabled` (bool), so any template can react to sign-in.
- **Session cookie config.** `init_app` sets `app.secret_key` from `FLASK_SECRET_KEY` (random
  per-process fallback for local dev), and `SESSION_COOKIE_HTTPONLY=True`, `SAMESITE="Lax"` (Lax so
  the cookie survives the top-level redirect back from Google), and `SECURE=True` **only in
  production** (keyed off App Service's `WEBSITE_HOSTNAME`; Secure would drop the cookie on local
  http). Authenticated sessions are permanent with a **30-day rolling lifetime**, so closing and
  reopening the browser does not require a fresh Google login; `current_user()` promotes older
  active sessions on their next request. `SESSION_REFRESH_EACH_REQUEST=True` extends that window
  while the user remains active. It also wraps the app in `ProxyFix(x_proto=1, x_host=1)` so
  `url_for(_external=True)` builds
  an `https://appbunker.org/auth/callback` redirect URI behind App Service's TLS-terminating proxy —
  without it the callback URL comes back `http://` and no longer matches what Google has registered.
- **Degradation.** With `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` unset, `is_configured()` is false:
  the button is hidden (`auth_enabled` false), `/auth/login` and `/auth/callback` return `503`, and
  every app loads exactly as before. Sign-in is purely additive — nothing else depends on it, and the
  existing anonymous per-app `listenerId` identity is untouched.
- **Configuration.** Uses `Authlib` (OIDC discovery) + `requests`. Env vars `GOOGLE_CLIENT_ID`,
  `GOOGLE_CLIENT_SECRET`, `FLASK_SECRET_KEY` — plus the optional `GOOGLE_IOS_CLIENT_ID` for the iOS
  shell — set in the repo-root `.env`, the machine's golden
  env file (see [The golden env file](#the-golden-env-file)), and on the
  App Service. In Google Cloud Console the OAuth client must register a redirect URI **per host and
  port** it runs on: `http://localhost:{8000,9002,9003}/auth/callback` for dev and
  `https://appbunker.org/auth/callback`, `https://www.appbunker.org/auth/callback`,
  `https://appbunker2-d4dcdwa3hncbaadb.westus3-01.azurewebsites.net/auth/callback` for prod.

## The admin console — one platform role, separate from every app's own

`webapp/admins.py` owns the **AppBunker platform admin** role, and `webapp/admin/` is the console it
unlocks at `/admin`: usage across every app, with day/week/month/all filters and a per-app detail
view. `owner@example.com` is the seeded first admin.

- **Platform admin is not app admin, and must not be merged with one.** MasterBuilder has its own
  (`masterbuilder_users.role`, plus an `ADMIN_EMAILS` frozenset) and Anle has `ANLE_ADMIN_EMAIL` for
  a different person entirely. Folding them together would mean granting someone the right to edit
  one app's content also handed them everybody else's usage data — a different decision that
  deserves to be made separately. **Adding an app admin is that app's business; adding a platform
  admin is `home_admins`.**
- **The role is a table, `home_admins`**, in the platform-owned `home_` namespace beside
  `home_apps` — so the set can grow without a deploy. `APPBUNKER_ADMIN_EMAILS` (comma-separated) is
  honoured on top of it and persisted into it on the next start.
- **A database outage falls back to the seed list rather than denying everyone.** Denying looks like
  the safe default and is the wrong one: it locks the admin out of the console at exactly the moment
  something is broken and they need to look. The fallback is the built-in address plus the
  environment — both server-side, neither reachable by a caller — so it costs nothing an attacker
  can use. `is_admin()` also answers `False` outside a request context instead of raising, since
  "there is no request" plainly means "nobody is signed in".
- **The button in the masthead is a display decision, never the gate.** Every `/admin` route checks
  the role server-side and returns `403` — the same `403` whether the caller is anonymous or a
  signed-in non-admin, so poking at the URL confirms nothing.
- **The console is deliberately not a registry app.** It is not in `SUB_APPS`, so it never appears on
  the launcher, is never framed, gets no PWA manifest, and — the one that would actually corrupt
  something — is not counted by `_track_app_open`, so the console cannot pollute the numbers it
  reports.
- **An em dash is not a zero.** Opens are recorded for every app, but per-app scenario telemetry and
  unique users are being rolled out app by app; the table shows `—` for "not instrumented" and a
  number only when it was really measured. Collapsing the two would quietly turn "we do not know"
  into "nobody used it". The boundary is `scenarios.py`: an app declared there with no traffic shows
  a real `0`, because we are watching and nothing happened.
- Verify with `python webapp\tools\check_admin.py` — it drives the refusals, the button's presence
  and absence, the outage fallback and the period arithmetic.

### Telemetry — declared centrally, never scattered through the apps

`webapp/telemetry.py` owns `home_events` (one row per completed scenario) and
`webapp/scenarios.py` maps `(method, route rule) -> (slug, event, value)`. An `after_request` hook
records the match, so **no app imports telemetry** — the same arrangement `_track_app_open` uses for
opens, and it means an app's behaviour can never change because of instrumentation.

**Instrumenting a new app is two edits, and the second is not optional:** add its routes to
`SCENARIOS` in `scenarios.py`, and add those events to `CATALOGUE` in `admin/catalogue.py` with a
label and a unit. Then run `python webapp\tools\check_telemetry.py`.

- **Only a 2xx is recorded.** A 4xx is the user being refused and a 5xx is the app failing; counting
  either as usage overstates exactly the features that are broken.
- **Never instrument a per-tick route.** LegalRally's GPS batches, the translators' partial phrases
  and MasterBuilder's agent heartbeats fire continuously and would swamp the table while saying
  nothing. **A drive is one `run_started` and one `run_finished`, not four hundred sample rows.**
  The check asserts those specific routes stay out.
- **Record shape, never content.** An app's own data — birth dates, addresses, transcripts — stays
  in that app's tables under that app's consent story. `value` is a count/duration/size; `meta` is
  categories and flags. Identity is a **salted** one-way `user_key`: an unsalted hash of an email is
  an email in a costume.
- **The unit must match what is recorded.** The first draft labelled `book_uploaded` "blocks" while
  it records milliseconds — a confidently wrong word next to a real number. The check compares the
  catalogue against the route map in both directions and fails on any mismatch, including a
  catalogued event nothing can emit.
- **Recording must never block or raise.** One worker, 32 threads, remote database: `record()`
  queues and a background thread writes. A full queue **drops**, and failures are not retried — a
  retry queue grows during an outage and eventually pushes the failure back onto the request path.
- **A check tool must not manufacture usage.** `check_telemetry.py` drains its queue rather than
  flushing; an earlier version left 51 synthetic rows in the table it exists to verify.

\n


### Explicit Google account selection

`/auth/login?choose_account=1` adds Google's fixed `prompt=select_account` option. Meet Map uses this for Gmail invitation matching and switching accounts. All callers without this flag retain their existing sign-in behavior; scopes and token verification are unchanged. Invitations return to the original same-site app URL after sign-in and are never accepted by a GET link.
