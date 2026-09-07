# Repository guide for coding agents

Prototype repo containing a Flask web app deployed to Azure App Service.

Two top-level code homes: **`webapp/`** holds the web app (below), and **`mobileapp/`** holds native
mobile apps that wrap the deployed site. Each mobile app is a thin native shell (WebView + native
glue such as Google Sign-In and device permissions), one folder per app at `mobileapp/<app_name>/`,
each with its own `README.md`. Backend capabilities a mobile app needs live in `webapp/` and are
documented there. See [`mobileapp/README.md`](mobileapp/README.md); the first app is
`mobileapp/appbunker/` (Android).

## Where web app code goes

**All web app code lives under `webapp/` at the repo root. Never place web app source files at the
repo root.**

```
webapp/                   # the main web app — this folder IS the deployment package
  app.py                  # WSGI entry point, exposes the module-level `app` object
  db.py                   # database engine and connection helpers
  registry.py             # canonical code list of apps (a SubApp per app)
  catalog.py              # DB-backed home catalog: first-seen dates + open counts
  acs_pool.py             # ACS primary/backup failover shared by every app that uses ACS
  realtime_pool.py        # Azure OpenAI realtime primary/backup failover, shared by the voice apps
  requirements.txt        # Python dependencies for the whole web app
  templates/              # shared Jinja templates
    base.html             # the bare standalone shell every app extends (no masthead)
    index.html            # home launcher — masthead + app directory + iframe framing
  static/                 # shared CSS and other static assets
    css/style.css
    js/launcher.js        # home launcher: iframe router + Latest/Popular + search
  translator/             # an app — everything it owns lives in here
    __init__.py           # its blueprint and routes
    languages.py          # its own logic modules
    translator.md         # how it works — the rebuild spec, named after the app
    templates/translator/ # its pages, namespaced by app name
      index.html
    static/               # optional, only for assets unique to this app
      css/translator.css
      js/translator.js
.env                      # local secrets — repo root only, git-ignored, never inside webapp/
.env.example              # template for local settings; `.env` is git-ignored
.github/workflows/        # CI/CD
.gitignore                # repo-wide, stays at root
README.md                 # repo-wide, stays at root
```

- `webapp/` holds **one main web app**. Its entry point is `webapp/app.py`. Its home page (`/`) is
  a **launcher**: a directory of the apps on offer that opens the chosen app in an **iframe** below
  a pinned masthead, without navigating away.
- **Apps render standalone.** `base.html` is a bare shell with **no masthead** — an app opened
  directly at `/<app_name>` shows only itself, with no "Prototype" banner and no sibling discovery.
  Only the home launcher (`index.html`) carries the masthead and back nav; it frames the same bare
  `/<app_name>` URL in an iframe (same origin, so no `X-Frame-Options`/CSP to configure). This lets
  each app be shared and loaded by its own URL as an independent app.
- **Every app gets its own folder at `webapp/<app_name>/`, served at `/<app_name>`.** Everything
  the app owns goes inside it: the blueprint, its routes, any logic modules, its templates, and any
  assets unique to it.
- **Never put app-specific files at the `webapp/` root.** That level is reserved for what *every*
  app shares — `app.py`, `db.py`, `registry.py`, `catalog.py`, `requirements.txt`,
  `templates/base.html`, `templates/index.html` and `static/`. A file like
  `webapp/translator_client.py` is wrong; it belongs at `webapp/translator/client.py`.
- Apps are part of the same main web app and the same deployment — they are not separate services.
- Implement each app as a Flask blueprint and register it in `webapp/app.py`. Add any new
  dependencies to the single `webapp/requirements.txt`.
- **Every database table an app creates is prefixed with the app name** — see
  [Database](#database).
- Local-only development tooling (`.env`, `.env.example`) stays at the **repo root**, never inside
  `webapp/`, because everything under `webapp/` is deployed to Azure.
- **All secrets live in the repo-root `.env` and nowhere else.** Never create a second env file
  inside `webapp/` — it would be deployed, and `load_dotenv()` would not read it anyway. `.gitignore`
  covers `.env` and `.env.*` while keeping `.env.example` trackable.

## Adding a new app

When asked to "create a new webapp `xyz`", follow this pattern exactly. Everything is derived from
the app name, lowercased with underscores for spaces (`xyz`):

| Thing            | Value                                        |
| ---------------- | -------------------------------------------- |
| Folder           | `webapp/xyz/`                                |
| URL path         | `/xyz`                                       |
| Blueprint name   | `xyz`                                        |
| Templates        | `webapp/xyz/templates/xyz/index.html`        |
| Logic modules    | inside the folder, e.g. `webapp/xyz/service.py` |
| Static assets    | `webapp/xyz/static/`, served at `/xyz/static/…` |
| Database tables  | prefixed `xyz_`, e.g. `xyz_items`            |
| Home page entry  | a `SubApp` in `webapp/registry.py`           |
| Documentation    | `webapp/xyz/xyz.md`, mirrored to `%OneDrive%\Phu\g\copilot\docs\xyz.md` |

### 1. Create the blueprint — `webapp/xyz/__init__.py`

```python
from flask import Blueprint, render_template

bp = Blueprint(
    "xyz",
    __name__,
    url_prefix="/xyz",
    template_folder="templates",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("xyz/index.html")
```

`strict_slashes=False` makes both `/xyz` and `/xyz/` serve the page directly, with no redirect.

### 2. Add the page — `webapp/xyz/templates/xyz/index.html`

Templates are namespaced in a `templates/<app_name>/` subfolder so app templates never collide.
Extend the bare shell — the app renders **standalone**, with no masthead of its own. The home
launcher supplies the masthead and back nav when it frames the app:

```jinja
{% extends "base.html" %}

{% block title %}Xyz — Prototype{% endblock %}

{% block content %}
<main>
  <section class="hero hero-sub">
    <h1>Xyz</h1>
    <p class="lede">One short sentence on what it does.</p>
  </section>
</main>
{% endblock %}
```

`hero-sub` tightens the hero's top padding for a sub-app page (the home page keeps the airy
default). Do **not** add a masthead or a "← All applications" link to an app page — that lives only
in the home launcher, so an app opened directly by its URL stays clean and self-contained.

### 3. Register the blueprint in `webapp/app.py`

```python
from xyz import bp as xyz_bp

app.register_blueprint(xyz_bp)
```

### 4. Add the home page entry in `webapp/registry.py`

```python
SUB_APPS: list[SubApp] = [
    SubApp(
        name="Xyz",
        description="One short sentence on what it does.",
        url="/xyz",
        tag="In development",  # optional; drop it once the app is real
        owner="creator@gmail.com",  # the Google account that owns the app
    ),
]
```

Every app has an **owner** — the Google account (email) responsible for it, carried by
`SubApp.owner`. An app built through **MasterBuilder** inherits the email of whoever filed the task
(the task's `payload.owner`); set that as the new `SubApp`'s `owner`. Apps that predate ownership are
grandfathered to `registry.GRANDFATHER_OWNER`.

`registry.py` stays the canonical code list — adding an app is adding a `SubApp` plus its
blueprint. The home launcher's DB catalog syncs itself from this list (see
[The home launcher and app catalog](#the-home-launcher-and-app-catalog)); a new app **auto-appears**
on the home page and is stamped with a `first_seen_at` the first time `/` is served after it ships.
Nothing else to wire up for it to show, sort or be searchable.

### 5. Document it — `webapp/xyz/xyz.md`

Every app owns a markdown file named after it, describing how it works **in enough detail to
rebuild it from scratch**: file map, architecture and why it is shaped that way, every route with
exact parameters and status codes, database tables, environment variables, the degradation matrix,
and known gaps.

The file lives in two places and they must stay identical:

| # | Location | Purpose |
| - | -------- | ------- |
| 1 | `webapp/xyz/xyz.md` | Source of truth, tracked in git |
| 2 | `%OneDrive%\Phu\g\copilot\docs\xyz.md` | Machine-wide mirror, outside any repo |

```powershell
Copy-Item -LiteralPath webapp\xyz\xyz.md -Destination "$env:OneDrive\Phu\g\copilot\docs\xyz.md" -Force
```

Resolve that folder rather than pasting it — see [The docs mirror](#the-docs-mirror-lives-beside-it).

**Update both whenever the app's behaviour changes** — a route, a parameter, a status code, a
table, an environment variable, a capability flag, or a load-bearing constant. Refactors that
leave the contract intact do not need it. The user-scope `app-docs` skill covers this; see
`webapp/translatordemo/translatordemo.md` for the reference example.

### Notes

- Keep descriptions to a single short sentence — the layout is deliberately minimal.
- Reuse the shared stylesheet at `webapp/static/css/style.css` so apps stay visually consistent.
  Only add `webapp/<app_name>/static/` for assets genuinely specific to that app. To enable it, give
  the blueprint `static_folder="static"`; assets then serve from `/<app_name>/static/…` and are
  referenced with `url_for('<app_name>.static', filename='css/<app_name>.css')`.
- `base.html` provides `{% block head %}` for per-app stylesheets and `{% block scripts %}` for
  per-app scripts, so an app never has to duplicate the shared shell.
- Prefix app-specific CSS classes with the app name (`.tr-…` for Translator) so styles cannot leak
  between apps, and build on the shared design tokens rather than redefining colours.
- `base.html` has **no footer**. The old `.colophon` strap ("Flask x · Python y · Azure App Service")
  and the `inject_runtime` context processor that fed it were removed platform-wide: it cost vertical
  space on a phone for information no user of an app wants. Version information still lives on
  `/health`. Do not reintroduce a shared footer — an app that genuinely needs one (LegalRally's
  mandatory `© HERE` attribution) owns it itself.
- `base.html` has **no masthead** — it is a bare shell. Do not add site chrome to an app template;
  the masthead and back nav belong to the home launcher alone (see the next section).
- The new app is **automatically an installable PWA** (see [Progressive Web App support](#progressive-web-app-support)).
  Optionally set `short_name`/`theme_color` on its `SubApp` and add its icon initials to
  `pwa.INITIALS`, then regenerate icons with `python tools\generate_pwa_icons.py` and commit the new
  `webapp/static/icons/<app_name>/` PNGs.
- Always finish by confirming the app appears on the home page and its route returns 200.

## The home launcher and app catalog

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

## Progressive Web App support

Every app — and the launcher — is an installable **Progressive Web App**: an iPhone or Android user
can open it in the browser and "Add to Home Screen" to get a home-screen icon that launches the app
standalone (no browser chrome), with its own name, colour and icon. It is driven entirely from
`registry.py`, so **a new app is PWA-ready with zero extra wiring** — it inherits sensible defaults
and only optionally sets its own colour/short name/icon initials.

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
  each with a theme colour, short name and icon initials.
- **`registry.py` carries the identity.** `SubApp` has optional `short_name` and `theme_color`
  (empty falls back to the app name and `pwa.DEFAULT_THEME`). Icon initials live in `pwa.INITIALS`
  (default: derived from the name).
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
- `/static/**` → stale-while-revalidate.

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

Those URLs go into the **separate `proto-boot-v1` cache** and are afterwards answered from it
instantly, revalidated in the background. Three properties are load-bearing:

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
Accept the usual stale-while-revalidate trade before opting in: a deploy is picked up on the
*next* load, so do not opt in an asset that must never be one version behind.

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

### Icons are generated, not hand-drawn

`webapp/tools/generate_pwa_icons.py` is a **dev-only** Pillow script (Pillow is **not** a runtime
dependency — do not add it to `requirements.txt`). It renders each app's initials on its accent
colour into `webapp/static/icons/<slug>/`: `icon-192.png` and `icon-512.png` (rounded tiles, purpose
`any`), `icon-maskable-512.png` (full-bleed, initials inside the safe zone) and `apple-touch-icon.png`
(180×180, full-bleed, no transparency — iOS rounds it itself). Run it and **commit the PNGs** whenever
an app is added, renamed, recoloured, or its initials change:

```powershell
cd webapp
pip install pillow                 # dev-only
python tools\generate_pwa_icons.py
```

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
- **Templates see the user everywhere.** `auth.init_app` registers a context processor exposing
  `current_user` (the dict or `None`) and `auth_enabled` (bool), so any template can react to sign-in.
- **Session cookie config.** `init_app` sets `app.secret_key` from `FLASK_SECRET_KEY` (random
  per-process fallback for local dev), and `SESSION_COOKIE_HTTPONLY=True`, `SAMESITE="Lax"` (Lax so
  the cookie survives the top-level redirect back from Google), and `SECURE=True` **only in
  production** (keyed off App Service's `WEBSITE_HOSTNAME`; Secure would drop the cookie on local
  http). It also wraps the app in `ProxyFix(x_proto=1, x_host=1)` so `url_for(_external=True)` builds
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
view. `lehoangphu@gmail.com` is the seeded first admin.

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

## Deployment constraints — read before restructuring

The contents of `webapp/` are zipped **from inside the folder**, so `app.py` and `requirements.txt`
end up at the root of the deployment package. Azure's Oryx build system requires
`requirements.txt` at the package root, so:

- Do **not** move `app.py` or `requirements.txt` out of `webapp/`, and do not nest them deeper.
- Do **not** change the workflow to zip the repo root — the build would stop installing
  dependencies and the app would fail at startup with an import error.
- Keep the WSGI object in `app.py` named `app`. Oryx auto-detects `app:app`; renaming it would
  require editing the startup command below.
- An explicit **startup command is configured** and must stay:

  ```
  gunicorn --bind=0.0.0.0 --timeout 600 --workers 1 --threads 32 --access-logfile '-' --error-logfile '-' app:app
  ```

  The default is a **single sync worker**, which serialises every request. The translators' GPT
  endpoints block for 2–4s calling the realtime model, so one translation would stall polling for
  everyone else in the meeting. `--threads` switches gunicorn to the `gthread` worker class, giving
  32 concurrent requests — the workload is I/O-bound, so threads are the right lever. Reverting
  to no startup command reintroduces the stall.

  **`--workers` must stay at 1.** A live meeting room lives in the memory of whichever process
  serves it (`webapp/<app>/room.py`), so a second worker would put two participants in different
  processes and neither half of the room would hear the other. The thread count carries the
  concurrency instead. For the same reason the App Service must stay on **one instance** — scaling
  out splits rooms exactly the same way. Moving rooms to a shared backplane (Redis pub/sub) is the
  only way to lift that.

  **A second app now depends on that too.** LegalRally keeps live run state — decoded route geometry,
  distance travelled, the speeding accumulator and the clock — in `webapp/legalrally/api.py`'s
  in-process caches, because re-reading and re-decoding the route on every GPS fix would be absurd. A
  second worker would put `POST /api/runs` and `POST /api/runs/<id>/samples` in different processes
  and every drive would 410 mid-journey. Treat one worker, one instance as a **platform invariant**,
  not a Translator detail.

  **WebSockets must stay enabled** on the web app (`az webapp config set --web-sockets-enabled true`)
  or the upgrade is rejected at Azure's front end and every live path silently falls back to the
  batch one. **Always On** is enabled too, so the process is not unloaded while a room is idle.

## Local development

The database runs as the `postgresql-x64-18` Windows service and starts with the machine, so
normally only the app needs starting:

```powershell
Copy-Item .env.example .env   # first time only

cd webapp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Serves on <http://localhost:8000>; override with the `PORT` environment variable.

## Database

PostgreSQL 18 in both environments: installed natively on the development machine, and Azure
Database for PostgreSQL flexible server `phuwebappdatabase` in Azure.

- **Use a native install locally, not a container.** Install with
  `winget install -e --id PostgreSQL.PostgreSQL.18`, then create the `prototype` role and database
  that `.env.example` expects. README.md has the exact commands.
- **Never hardcode credentials.** `webapp/db.py` reads them from the environment, checking
  `DATABASE_URL`, then `AZURE_POSTGRESQL_CONNECTIONSTRING`, then
  `CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING`. Azure supplies a `Key=Value;` string rather
  than a URL, so both shapes are parsed and `sslmode` defaults to `require`.
- Get a connection with `db.get_engine()`; it is a lazily created, pooled SQLAlchemy engine using
  psycopg 3 (`postgresql+psycopg`).

  ```python
  from sqlalchemy import text

  import db

  with db.get_engine().connect() as connection:
      rows = connection.execute(text("select 1")).all()
  ```

### Every app prefixes its tables with the app name

**All apps share the one database, so every table an app creates must start with its app name** —
the same name as its folder, URL path and blueprint. `webapp/translator/` owns
`translator_utterances`, `translator_presence` and `translator_partials`.

The prefix is what keeps apps' data from mixing and makes ownership obvious from the table name
alone. A bare table like `sessions` is wrong; it belongs as `<app_name>_sessions`.

The home launcher follows the same rule with the reserved `home_` prefix: `webapp/catalog.py` owns
`home_apps` and `home_app_opens` (see
[The home launcher and app catalog](#the-home-launcher-and-app-catalog)).

- Define tables in the app's own `schema.py`, on a `MetaData` owned by that app.
- Create them **lazily on first use** and cache the result, rather than at import time, so the app
  still starts and serves pages when the database is unreachable.
- Tolerate a concurrent creator — several workers can race on first request, so treat "already
  exists" as success.
- `db.check_connection()` powers `/health/db`, which returns 200 when the database is reachable
  and 503 otherwise. Use it to confirm a deployment can actually talk to the database.
- The Azure server allows connections through a single "Allow Azure services" firewall rule. If
  connectivity breaks after infrastructure changes, check the firewall rules first — an empty rule
  list blocks everything, even with a valid connection string.
- Keep the database dependency optional at import time. The app must still start and serve pages
  when the database is unreachable; only `/health/db` should fail.
- The engine sets a short `connect_timeout` and `statement_timeout`. Without them an unreachable
  server makes requests hang on the OS TCP timeout instead of failing fast — keep them in place.

## CI/CD and Azure

`.github/workflows/azure-webapps-python.yml` builds `webapp/` and deploys to the Azure App Service
web app **AppBunker2** (Linux, Python 3.14) on every push to `main`.

**Where the production web resources live — every App Service `az` command below needs this:**

| | |
| - | - |
| Subscription | **`MSFT Employee 150 with limit`** (`c26d79bc-20d9-42e9-990a-b2eafa48007f`) |
| Resource group | `PhuWebApp` |
| Contents | `AppBunker2` (web app), `ASP-PhuWebApp-b74c` (plan), `phuwebappdatabase` (PostgreSQL), and `protfeedbackmedia` (Blob storage) |

The `appbunker.org` DNS zone remains in resource group `prototype` under
`150 credit with pay, no limit`; the active App Service certificates are in `PhuWebApp`. AI resources span several subscriptions, including the App Service
subscription, so always pass both the resource group and subscription for the resource being changed.
Assuming the web app is in the DNS or database resource group is the natural mistake, and it fails
confusingly: `az webapp show` against the wrong subscription exits non-zero and app-settings queries
can look empty. For App Service commands, pass `--resource-group PhuWebApp --subscription
"MSFT Employee 150 with limit"`; use the DNS subscription only for DNS resources.

> `az` on this machine is 32-bit Python and prints a `UserWarning` to **stderr**, which corrupts
> `-o json` if you merge the streams. Use `2>$null`, never `2>&1`, when piping to `ConvertFrom-Json`.

- Authentication uses **OIDC federated credentials** via `azure/login@v2`. The `deploy` job needs
  `id-token: write` permission.
- Do **not** introduce publish profiles or deployment passwords. SCM basic authentication is
  disabled on the web app by design, so publish-profile deployment would fail with 403.
- The repo secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, and `AZURE_SUBSCRIPTION_ID` are
  identifiers, not credentials.
- The federated credentials are registered for both the legacy and immutable GitHub subject
  formats. If OIDC login starts failing with `AADSTS700213`, read the actual `subject claim` value
  from the workflow log and add a matching federated credential.
- The app setting `SCM_DO_BUILD_DURING_DEPLOYMENT=true` makes App Service run the Oryx build and
  install `requirements.txt` during deployment. It must stay enabled.

### Custom domain and TLS

The site is served at **`appbunker.org`** and **`www.appbunker.org`**, alongside the original
`*.azurewebsites.net` hostname. None of this lives in the repo, so it is easy to break by accident.

- DNS is an **Azure DNS zone** (`appbunker.org`, resource group `prototype`): an `A` record on the
  apex to the app's inbound IP, a `CNAME` on `www` to the default hostname, and an
  `asuid.<host>` `TXT` record on each holding the app's `customDomainVerificationId`. **The `asuid`
  records must stay** — they prove ownership, and certificate renewal fails without them.
- Each hostname has its own **free App Service managed certificate**, bound as **SNI SSL**. They
  renew automatically while the hostname binding and DNS are intact, so there is nothing to rotate.
- Free managed certificates require **Basic (B1) or higher** — they are unavailable on Free/Shared.
  Downgrading the plan would break HTTPS.
- A certificate covers exactly one hostname; managed certificates are not wildcards. **Adding a new
  hostname means issuing and binding another certificate**, otherwise browsers get
  `ERR_CERT_COMMON_NAME_INVALID` — Azure falls back to its own `*.azurewebsites.net` certificate,
  which does not match, and the browser shows a full-page "Your connection isn't private" warning.

  ```powershell
  $sub = 'MSFT Employee 150 with limit'   # the web app's subscription, not the AI one
  az webapp config ssl create --resource-group PhuWebApp --name AppBunker2 --subscription $sub --hostname <host>
  # wait for issuance, then bind by thumbprint
  az webapp config ssl bind --resource-group PhuWebApp --name AppBunker2 --subscription $sub `
    --certificate-thumbprint <thumbprint> --ssl-type SNI --hostname <host>
  ```

  Newly created certificates may not appear in `az webapp config ssl list` right away; check with
  `az webapp config ssl show --certificate-name <host>` instead.
- `httpsOnly` is enabled, so plain HTTP 301-redirects to HTTPS. A missing certificate therefore
  breaks *every* visit rather than just HTTPS ones.

## The golden env file

Outside any repo, this machine keeps one **golden env file** holding the real values for every
service the apps use. It is what the repo-root `.env` of a fresh worktree gets seeded from, and
what the `sync-service-secret` and `send-email` skills read and write.

It currently lives at:

```
%OneDrive%\Phu\g\copilot\.env      →  C:\Users\phle\OneDrive - Microsoft\Phu\g\copilot\.env
```

**Resolve it; never hardcode it.** It has already moved twice — `Q:\g\.env`, then
`Q:\g\prototype_agent\.env`, now the OneDrive path above — and a stale path fails *silently* in
both directions: a reader gets an empty dict that is indistinguishable from a missing variable,
and a writer happily creates an orphan file that nothing ever reads while reporting success.

```powershell
$golden = @(
  $env:COPILOT_ENV_FILE,
  (Join-Path $env:OneDrive 'Phu\g\copilot\.env'),
  'Q:\g\prototype_agent\.env',
  'Q:\g\.env'
) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
```

Use **`-LiteralPath`** everywhere — the path contains a space and a hyphen
(`OneDrive - Microsoft`). If more than one candidate exists, hash them before writing: two
surviving copies can drift, and picking one silently loses the other's edits. Set
`COPILOT_ENV_FILE` to override the search entirely.

### The docs mirror lives beside it

`Q:\g\documentation\` — the machine-wide mirror of every app's rebuild spec — **has now moved into
that same folder**:

```
%OneDrive%\Phu\g\copilot\docs\   →  C:\Users\phle\OneDrive - Microsoft\Phu\g\copilot\docs\
```

Resolve it the same way, with one difference: the mirror is a **write** target, so *create* the
folder rather than searching for an older copy. Falling back to a previous location would split the
mirror in two and leave half the specs stale.

```powershell
$docs = if ($env:COPILOT_DOCS_DIR) { $env:COPILOT_DOCS_DIR }
        elseif ($env:OneDrive)     { Join-Path $env:OneDrive 'Phu\g\copilot\docs' }
        else                       { 'Q:\g\documentation' }   # legacy, pre-OneDrive machines only
if (-not (Test-Path -LiteralPath $docs)) { New-Item -ItemType Directory -Force -Path $docs | Out-Null }
```

Note the create step uses **`-Path`**: `New-Item` has no `-LiteralPath` parameter, so the
`-LiteralPath` habit that the rest of this section insists on will throw there.

`Q:\g\documentation\` still holds the copy taken at the time of the move, so **anything left there
is stale by definition** — never read from it, and never write to it on a machine where OneDrive
resolves. Set `COPILOT_DOCS_DIR` to override the whole thing.

## Conventions

- Never commit secrets, publish profiles, or credentials. Secrets belong in the repo-root `.env`.
- **Adding or changing an environment variable means updating `.env.example` in the same change.**
  It is the only list of what the app can be configured with that a fresh clone can see, so a
  missing entry means a capability nobody knows exists. Names, regions, API versions and deployment
  names go in filled; keys and endpoints stay blank.
- Prefer the standard library and dependencies already present over adding new ones.
- Verify changes before considering them done: install dependencies, confirm `import app` resolves
  the WSGI callable, and exercise the endpoints.
- The app currently exposes `/` (the app directory), `/health` (JSON health check) and `/health/db`
  (database check), plus the Translator's own routes under `/translator/`. Keep `/health` working —
  it is the quickest way to confirm a deployment succeeded.
- **A capability that is unavailable must disable only itself.** Report it through the app's
  `…/config` endpoint as a flag and let the page explain precisely what is missing. The Translator
  returns `enabled` (Speech), `realtime` (Azure OpenAI) and `relay` (database) separately, so
  losing the database disables meeting mode while in-person keeps working.
- **Catch `RuntimeError` around database access, not just `SQLAlchemyError`.** `db.get_engine()`
  raises `RuntimeError` when no connection string is configured, so a narrow `except` turns a
  missing database into a 500 HTML page — which breaks JSON clients and violates the rule above.
  `webapp/translator/api.py` uses `RELAY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)`.
- **Changing how an app behaves means updating its `webapp/<app_name>/<app_name>.md` in the same
  change, and mirroring it to `%OneDrive%\Phu\g\copilot\docs\<app_name>.md`.** These files are the
  rebuild specs; a stale one is worse than none.

## Available Azure services and AI models

These Azure resources are already provisioned and wired into the repo-root `.env` (and, where an
app needs them at runtime, into the App Service app settings). Build new apps on top of them rather
than standing up new services. `.env.example` lists every variable below with the non-secret values
already filled in, so start there. **Every variable below is read server-side only** — mint
short-lived tokens or proxy calls through the backend, and never send a key or connection string to
the browser. Treat each service as optional at import time: an app whose credentials are unset must
still load and degrade to an explanatory empty state (see the pattern in the next section).

### Second Brain cloud prerequisites

The Second Brain optional storage and OCR resources live in the `PhuWebApp` resource group in
subscription `c26d79bc-20d9-42e9-990a-b2eafa48007f` (`MSFT Employee 150 with limit`):

| Capability | Resource | Tier | Region | Configuration |
| ---------- | -------- | ---- | ------ | ------------- |
| Blob storage | `phusbrainstg` | Standard LRS, StorageV2, Hot | `westus3` | `SECONDBRAIN_BLOB_CONTAINER=secondbrain`, `SECONDBRAIN_BLOB_CONNECTION_STRING` |
| OCR | `phu-secondbrain-ocr` | Document Intelligence F0 | `westus3` | `SECONDBRAIN_OCR_ENDPOINT=https://phu-secondbrain-ocr.cognitiveservices.azure.com/`, `SECONDBRAIN_OCR_KEY` |

Keys and connection strings belong only in the repo-root `.env`, the machine golden env file, and
AppBunker2 app settings; never put them in this document. The current Second Brain upload and OCR
pipelines are not enabled yet, so provisioning these resources does not change route behavior.

### AI models

| Model | Kind | Deployment | Env vars |
| ----- | ---- | ---------- | -------- |
| **gpt-5.6-luna** | Azure OpenAI — text (v1 Responses API) | `gpt-5.6-luna` | `AZURE_OPENAI_LUNA_ENDPOINT`, `AZURE_OPENAI_LUNA_KEY`, `AZURE_OPENAI_LUNA_DEPLOYMENT` |
| **gpt-5.6-luna (backup)** | Azure OpenAI — text (v1 Responses API), failover for the above on an independent resource **and subscription** | `gpt-5.6-luna` | `AZURE_OPENAI_LUNA_BACKUP_ENDPOINT`, `AZURE_OPENAI_LUNA_BACKUP_KEY`, `AZURE_OPENAI_LUNA_BACKUP_DEPLOYMENT` |
| **gpt-5-mini** | Azure OpenAI — text, reasoning (v1 Responses API) | `gpt-5-mini` | `AZURE_OPENAI_GPT5_MINI_ENDPOINT`, `AZURE_OPENAI_GPT5_KEY`, `AZURE_OPENAI_GPT5_API_VERSION`, `AZURE_OPENAI_GPT5_MINI_DEPLOYMENT` |
| **Phi-4-reasoning** | Foundry — text, reasoning (chat completions) | `Phi-4-reasoning` | `AZURE_PHI4_ENDPOINT`, `AZURE_PHI4_API_KEY`, `AZURE_PHI4_API_VERSION`, `AZURE_PHI4_DEPLOYMENT` |
| **DeepSeek-V4-Flash** | Foundry — text (chat completions), **billed pay-as-you-go, not credits** | `DeepSeek-V4-Flash` | `AZURE_DEEPSEEK_ENDPOINT`, `AZURE_DEEPSEEK_KEY`, `AZURE_DEEPSEEK_DEPLOYMENT` |
| **grok-4.3** | Foundry — text, reasoning (chat completions), **billed pay-as-you-go, not credits** | `grok-4.3` | `AZURE_GROK_ENDPOINT`, `AZURE_GROK_KEY`, `AZURE_GROK_DEPLOYMENT` |
| **GPT realtime** | Azure OpenAI — realtime speech-to-speech (voice) | `gpt-realtime-2.1` | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION` (`2025-04-01-preview`), `AZURE_OPENAI_REALTIME_DEPLOYMENT` |
| **GPT realtime (backup)** | Azure OpenAI — realtime speech-to-speech, failover for the above on an independent resource **and subscription** | `gpt-realtime-2.1` | `AZURE_OPENAI_BACKUP_ENDPOINT`, `AZURE_OPENAI_BACKUP_KEY`, `AZURE_OPENAI_BACKUP_REALTIME_DEPLOYMENT` |
| **GPT realtime translate** | Azure OpenAI — realtime speech translation (voice), on its own `/openai/v1/realtime/translations` path | `gpt-realtime-translate` | shares `AZURE_OPENAI_ENDPOINT` / `AZURE_OPENAI_API_KEY` (takes **no** api-version); deployment name in `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` |
| **FLUX.2-pro** | Foundry — text-to-image generation (Black Forest Labs) | `FLUX.2-pro` | `AZURE_FLUX_ENDPOINT`, `AZURE_FLUX_KEY`, `AZURE_FLUX_DEPLOYMENT` |
| **MAI-Image-2.5-Flash** | Foundry — text-to-image generation (Microsoft), on its own `/mai/v1/images/generations` path | `MAI-Image-2.5-Flash` | `AZURE_MAI_IMAGE_ENDPOINT`, `AZURE_MAI_IMAGE_KEY`, `AZURE_MAI_IMAGE_DEPLOYMENT` |

- The two realtime deployments **share one Azure OpenAI resource**, so they reuse the same
  `AZURE_OPENAI_ENDPOINT` / `AZURE_OPENAI_API_KEY` / `AZURE_OPENAI_API_VERSION` and differ only by
  deployment name.
- **Realtime has a backup on an independent resource and subscription**, `AZURE_OPENAI_BACKUP_*`
  → `phu150uscentral-resource` (`AI_150NoLimit`) — the same resource as the Luna backup, so
  `AZURE_OPENAI_BACKUP_KEY` and `AZURE_OPENAI_LUNA_BACKUP_KEY` hold the identical value. It carries
  **only `gpt-realtime-2.1`, not `gpt-realtime-translate`**, which is why
  `AZURE_OPENAI_BACKUP_REALTIME_TRANSLATE_DEPLOYMENT` is deliberately blank; see
  [Realtime runs on a pool](#realtime-runs-on-a-pool-not-an-endpoint--webapprealtime_poolpy) for what
  that does and does not buy.
- **`gpt-5.6-luna` is on that same resource**, not a separate one: `AZURE_OPENAI_LUNA_KEY` holds
  the identical value to `AZURE_OPENAI_API_KEY`, and `AZURE_OPENAI_LUNA_ENDPOINT` is just
  `AZURE_OPENAI_ENDPOINT` plus the `/openai/v1/responses` path. They are kept as separate variables
  so an app can be pointed elsewhere later, but **rotating that one key takes out the Translator,
  luna and FLUX.2-pro together**. gpt-5-mini and Phi-4 each live on their own resource, so those
  keys really are distinct — don't cross them.
- **luna replaced `gpt-5.6-terra`, which is still deployed on the same resource.** Same endpoint,
  same key, same API shape — only the deployment name differs, so it is a drop-in either way. The
  two `llm.py` modules therefore read `AZURE_OPENAI_LUNA_*` and **fall back to
  `AZURE_OPENAI_TERRA_*`**, which is what lets the switch land in code, the App Service and each
  worktree's `.env` in any order without a window where the reading layer silently disappears. Both
  sets are currently configured. Once nothing sets the old names, delete the fallback in
  `webapp/fate_reader/llm.py` and `webapp/masterbuilder/llm.py` and drop the `TERRA_*` block from
  `.env.example` — a fallback nobody needs is just a second thing to keep true.
- **`gpt-5.6-luna` has a backup deployment, and it is the one entry here that is deliberately
  independent.** `AZURE_OPENAI_LUNA_BACKUP_*` points at `phu150uscentral-resource` (`AI_150NoLimit`,
  `centralus`), which is a different resource in a *different subscription* with its own key —
  **that separation is the entire point**. Main Luna shares one key and one resource with realtime,
  terra and FLUX, so a key rotation, a quota exhaustion or a regional outage there takes all four
  down at once; the backup survives all three. Same wire protocol, same `gpt-5.6-luna` deployment
  name and the same capacity (500), so failing over is only a swap of endpoint + key — **never
  point the backup at the main resource**, which would silently reduce it to a second name for the
  same single point of failure. Use it only when main fails; it is not a load-balancing partner.
- **`FLUX.2-pro` is on that same resource too** — a fourth deployment alongside the two realtime
  ones and luna, so `AZURE_FLUX_KEY` is again the identical value. `AZURE_FLUX_ENDPOINT` is
  `AZURE_OPENAI_ENDPOINT` plus `/providers/blackforestlabs/v1/flux-2-pro`; it is **not** an Azure
  OpenAI path, so none of the `/openai/…` conventions apply to it.
- **`MAI-Image-2.5-Flash` is the exception: it lives on a resource of its own**,
  `phucredituswest-resource` in `westus`, so `AZURE_MAI_IMAGE_KEY` is a genuinely distinct value and
  rotating it takes out nothing else. Its path is `/mai/v1/images/generations` — a third shape again,
  neither `/openai/…` nor the Black Forest Labs one. **Two image models now exist**: reach for
  FLUX.2-pro when you want its look or a JPEG, and MAI-Image-2.5-Flash when you want PNG or a
  non-square aspect ratio (FLUX ignores size; this one honours `width`/`height`).
- **`DeepSeek-V4-Flash` and `grok-4.3` are the two models that cost real money.** Both sit on
  `phupaygo-centralus` (`AI-PayGo`, `centralus`) in the **`Phu Pay As You Go`** subscription — a
  third subscription, billed per token rather than drawn from a credit grant. Everything else here
  spends credits, so the usual "just try it" instinct is wrong for these two: prefer `gpt-5.6-luna`
  unless one of them is specifically wanted, never point a poll loop or a retry storm at them, and
  keep `max_tokens` tight. **They are one deployment apart on one resource, so
  `AZURE_DEEPSEEK_KEY` and `AZURE_GROK_KEY` hold the identical value** — rotating that key takes
  both out at once, and it takes out nothing else.
- **`grok-4.3` is a reasoning model, and `max_tokens` does not cap the reasoning — that is the
  cost trap.** Measured: `"Say OK"` with `max_tokens: 16` returned one token of content and billed
  **255 reasoning tokens**; a one-line bat-and-ball question billed **716**. So `max_tokens` bounds
  what you *read*, not what you *pay for*, which is exactly backwards from the intuition on the one
  model where that matters. See [Calling grok-4.3](#calling-grok-43--reasoning-text-findings-do-not-re-probe).

  | Variable | Resource | Resource group | Subscription |
  | -------- | -------- | -------------- | ------------ |
  | `AZURE_SPEECH_KEY` | `PhuAzureSpeech` | `AI-Hub` | MSFT Employee 150 with limit |
  | `AZURE_SPEECH_BACKUP_KEY` | `SpeechCentralUS` | `AI_150NoLimit` | 150 credit with pay, no limit |
  | `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_LUNA_KEY`, `AZURE_OPENAI_TERRA_KEY`, `AZURE_FLUX_KEY` | `phucredituscentral-resource` | `AI-Hub` | MSFT Employee 150 with limit |
  | `AZURE_MAI_IMAGE_KEY` | `phucredituswest-resource` | `AI-Hub` | MSFT Employee 150 with limit |
  | `AZURE_OPENAI_LUNA_BACKUP_KEY`, `AZURE_OPENAI_BACKUP_KEY` | `phu150uscentral-resource` | `AI_150NoLimit` | 150 credit with pay, no limit |
  | `AZURE_OPENAI_GPT5_KEY` | `phuopenai-resource` | `AI_150NoLimit` | 150 credit with pay, no limit |
  | `AZURE_PHI4_API_KEY` | `FoundryNoLimit` | `AI_150NoLimit` | 150 credit with pay, no limit |
  | `AZURE_DEEPSEEK_KEY`, `AZURE_GROK_KEY` | `phupaygo-centralus` | `AI-PayGo` | **Phu Pay As You Go** |

  They are spread across three subscriptions, so `az cognitiveservices account keys list` finds only
  some of them until you `az account set --subscription` to the right one.

  **None of these is the subscription the web app is in.** `AppBunker2`, its plan, the database
  and the DNS zone are split across subscriptions and resource groups — see
  [CI/CD and Azure](#cicd-and-azure). Reading a key and setting it on the App Service are often two
  commands in two different subscriptions, which is exactly the step that silently half-works.
- **Only `AZURE_OPENAI_*` (realtime, main and backup), `AZURE_OPENAI_TERRA_*`,
  `AZURE_OPENAI_LUNA_*` (main and backup), `AZURE_FLUX_*`, `AZURE_MAI_IMAGE_*`,
  `AZURE_DEEPSEEK_*`, `AZURE_GROK_*`, `AZURE_SPEECH_*` (primary and backup),
  `COMMUNICATION_SERVICES_*` (primary and backup) and
  `ACS_EMAIL_*` (primary and backup) are set on the App Service.** gpt-5-mini and Phi-4 are
  configured for local development only, so an app that ships using them must have its variables
  added to the web app first or it will work locally and fail in production:

  ```powershell
  az webapp config appsettings set --resource-group PhuWebApp --name AppBunker2 `
    --subscription 'MSFT Employee 150 with limit' `
    --settings AZURE_PHI4_ENDPOINT=<...> AZURE_PHI4_API_KEY=<...>
  ```
- Realtime models pin behaviour to a dated `AZURE_OPENAI_API_VERSION`. Use the one already set
  rather than inventing a newer one.

#### Calling the realtime models — findings, do not re-probe

These were established empirically and cost a lot of time; `webapp/vietnamese/realtime.py` is the
working reference implementation.

##### Realtime runs on a pool, not an endpoint — `webapp/realtime_pool.py`

Four apps speak to a realtime model — `vietnamese`, `translatordemo`, `bookreader` and
`voiceassistant` — and none of them holds an endpoint and a key any more. Each builds a
`realtime_pool.Pool` of a **primary and a backup resource** and asks it what to try. Same cooldown
mechanics as `acs_pool` (60 s, and the cooldown expiring *is* the fail-back), for the same reason:
one worker, 32 threads, whole site.

**The unit is an (resource, deployment) pair, not a resource — that is the whole design.** The two
realtime models are separate deployments, and a backup resource is not obliged to carry both. The
one in use today (`phu150uscentral-resource`, the same resource as the Luna backup) carries
`gpt-realtime-2.1` and **not** `gpt-realtime-translate`. So:

- `Pool.attempts(translate=False)` yields pairings on **both** resources;
- `Pool.attempts(translate=True)` yields pairings on the **primary only**, because only it carries
  that model.

A resource that cannot serve a request is *absent from the list*, never tried and refused. That is
not tidiness — the live simultaneous-interpretation path opens a session **per speaker per
language** and reopens them as people join, mute and leave, so trying a resource that cannot serve
it would spend `CONNECT_TIMEOUT` (15 s) rediscovering a permanent fact, over and over, for the
length of the meeting.

Consequences worth knowing before changing any of it:

- **Face-to-face and meeting translation do not fail over today**, because the backup has no
  translation deployment. They already degrade the right way — `realtime.py` falls back to
  `gpt-realtime-2.1`, which *is* on the backup — so the failover shows up there instead, one rung
  down. Deploying `gpt-realtime-translate` to the backup is the whole fix; set
  `AZURE_OPENAI_BACKUP_REALTIME_TRANSLATE_DEPLOYMENT` and nothing else changes.
- **Leave that variable unset unless the model is genuinely deployed there.** Setting it "for
  completeness" is what reintroduces the per-session timeout above.
- **A backup pointed at the primary is refused and logged.** Same host means one point of failure
  wearing two names; `from_env` drops it rather than pretending there is redundancy.
- **Only a connect/transport failure fails over.** A `RealtimeError` — the service answered and
  refused the request — is raised, because another resource would refuse it identically.
- Every app reports `realtimeResources` (BookReader: `discussionResources`) from its `…/config`,
  listing each resource's health *and what it carries*. Without it, "the backup cannot translate"
  is invisible.

##### The primary realtime resource is currently dead

`phucredituscentral-resource` returns **401 on both realtime paths**, because its subscription
(`MSFT Employee 150 with limit`) is disabled and read-only — see the ACS section for why
`az account list` still reports it `Enabled`. Realtime was therefore broken in production across all
four apps, exactly as ACS was. Measured after wiring the pool: the 401 comes back in ~1.7 s, the
backup then answers, and the next call skips the dead primary entirely (8.5 s → 4.3 s).

**Both deployments are model version `2026-07-07`**, so the protocol is identical and the session
shape the apps already send (`{"type": "realtime", …}`) is accepted unchanged. `session.type` is
mandatory on that version — omitting it returns `Missing required parameter: 'session.type'` — which
is worth knowing only because a hand-written probe that leaves it out will look like a broken
backup when it is nothing of the kind.

- **The browser cannot reach Azure realtime on this resource at all.** WebSocket subprotocol auth
  returns 401, and WebRTC with a freshly minted ephemeral client secret *and* a valid SDP offer
  also returns 401. An earlier 400 (`Offer did not have an audio media section`) was misleading —
  SDP validation runs *before* auth, so a malformed offer masks the 401. **Call realtime from the
  server**, as `realtime.py` does: the browser POSTs raw PCM and gets audio or text back.
- Server-side connection: `wss://{host}/openai/v1/realtime?model={deployment}` with an `api-key`
  header holding the real key.
- **`gpt-realtime-translate` answers on a path of its own — `/openai/v1/realtime/translations`.**
  It is fully working; see the dedicated section below. The long-standing note that it was "not
  callable" was wrong: `400 OperationNotSupported` on the ordinary realtime path is what a
  **translation** model returns there, not evidence of a missing capability. `realtime.py` prefers
  it and keeps `gpt-realtime-2.1` as the fallback. Don't remove the fallback.
- **Match event names by suffix**, not equality (`endswith("audio.delta")`,
  `"audio_transcript.done"`, `"input_audio_transcription.completed"`). The prefixes change between
  API versions; tolerant matching is what makes it work across them.
- **Never trust the conversational model to emit well-formed structured text.** Asked for a
  minified JSON object, the same prompt returned `({"vi":"…"})` on some calls and `vi":"…` — no
  opening brace at all — on roughly a quarter of them. This is a speech-first model. Ask for **one
  `code: value` line per item** and parse defensively; `_parse_translations` also accepts JSON when
  it arrives intact and salvages a line that lost its leading characters. That took the meeting
  fan-out from 75% to 12/12. The translation model removes the problem entirely — one language per
  session, nothing to parse — which is why it is now preferred.
- **The input transcript arrives on its own schedule.** Whisper's
  `input_audio_transcription.completed` is independent of the response and can land *after*
  `response.done`, so breaking out on `response.done` loses it — most often on fast replies. Keep
  the short grace read (`_await_transcript`), bounded because a silent clip never produces the
  event at all.
- A session needs `audio.input.turn_detection: null` when you commit turns manually, PCM at
  24 kHz mono, and `output_modalities` of `["audio"]` or `["text"]`.
- Budget **2–4s per call**. That is why the App Service startup command runs threaded workers.

#### `gpt-realtime-translate` — a different path and a different protocol

Verified working end to end against both realtime resources, with real speech in and real
translated speech out. It is **not** reachable through the ordinary realtime API and does not
speak the conversational protocol. Everything below was measured, not inferred.

- **URL:** `wss://{host}/openai/v1/realtime/translations?model={deployment}`, `api-key` header,
  **no `api-version`** (the `v1` path replaces it). The ordinary `/openai/v1/realtime` path
  returns `400 OperationNotSupported` for this model — that is the expected answer for a
  translation model, not a fault.
- **Session:** `{"type": "session.update", "session": {"audio": {"input": {"transcription":
  {"model": "whisper-1"}}, "output": {"language": "<ISO 639-1>"}}}}`. There are **no**
  `instructions`, no `voice`, no `output_modalities` and no `turn_detection`.
  `audio.input.language` and `audio.output.voice` are rejected as unknown parameters, and
  `audio.output.language` must be a **single** code — an array is refused. The source language is
  detected automatically. **58 target languages** are accepted, covering all eight the apps offer.
  The default target if you never send `session.update` is `es`.
- **Audio in:** `{"type": "session.input_audio_buffer.append", "audio": "<base64 PCM16>"}` — note
  the `session.` prefix; the ordinary `input_audio_buffer.append` is a different event. 24 kHz
  mono. There is no `commit` and no `response.create`; translation is continuous.
- **Events out:** `session.input_transcript.delta` (what was said),
  `session.output_transcript.delta` (the translation) and `session.output_audio.delta` (the
  translation spoken, PCM16 24 kHz mono). Each carries `elapsed_ms`, a position on the input
  timeline. **There are no `.done` events of any kind.**
- **Ending a turn is the one genuinely tricky part.** The model works off the audio timeline, so
  it only flushes its final segment once it has *heard* silence past the end of the utterance.
  Appending trailing silence is the lever; waiting longer on our side does nothing. Measured on a
  7.8s clip: 2.5s of tail completed the sentence 1 time in 3, 4s completed it 3 times in 3, and
  an 8s idle window with a short tail was still truncated. `realtime.py` scales the tail with the
  clip (half its length, clamped to 1.5–4s) and then ends on `elapsed_ms` reaching what was sent
  plus a 1s quiet gap.
- **A session whose target is the language being spoken returns the transcript and no translation
  at all.** That is what makes two-way in-person mode work without guessing: run both directions
  concurrently and the one that produced text is the right one.
- **Fan out with one session per language, concurrently** — four targets measured at 3.8s wall
  clock against 3.3s for one. This replaces asking a conversational model for several
  translations in a single reply, which was the least reliable thing in the app.
- Latency is comparable to `gpt-realtime-2.1` (~2s floor, ~4–5s typical), and the translations are
  markedly better.
- **Only output events carry `elapsed_ms`** — `session.created`, `session.updated` and
  `session.input_transcript.delta` never do. Keying the end-of-turn test off the presence of that
  field is therefore both correct and immune to a prefix change.
- **Budget for roughly one miss in a hundred.** Measured 40/40 good on isolated calls, with 2
  anomalies across ~200 interactions: a long clip losing its tail, or a session returning the
  transcript with no translation. `realtime.py` falls through to `gpt-realtime-2.1` and **logs a
  warning** — keep that log, because the fallback answers rather than erroring, so a rising miss
  rate is otherwise invisible. Note the fallback translates less well and, face to face,
  occasionally replies in the wrong language.
- **Text and audio are separate streams with their own `elapsed_ms`, so wait for the slowest.**
  Ending the turn on a single combined position lets a finished transcript cut off audio that is
  still arriving — you get a good translation with nothing to play, and no error anywhere. It
  costs nothing to do properly: audio normally leads text, so the wait is unchanged (~5.1s
  median either way).

##### Streaming it continuously — simultaneous interpretation

Everything above describes calling it **one utterance at a time**, which is why the reply only
starts after the speaker stops. That pause is a property of how it is called, not of the model.
Fed a continuously paced stream it interprets instead, and `webapp/vietnamese/stream.py` is the
working reference. Measured, not inferred:

- **Output begins while input is still arriving.** First audio delta at `elapsed_ms=200` on a
  paced 25s clip; the English rendering of Vietnamese speech starting at t=0.5s began at
  **t=3.5s, with the speaker still talking**, and held roughly three seconds behind for the rest.
  End to end through our own socket, first audio at 2.4s against a speaker who carried on to 8.8s.
- **Pace the input at 1×.** Dumping a whole clip up the socket at once measures nothing — the
  model has the entire utterance before it answers, which is exactly the case being avoided.
- **Two sessions on the same stream self-route.** Because a session whose target is the language
  being spoken emits no audio, running one session per direction over the same microphone gives
  **perfectly complementary, non-overlapping output tracks** — measured with zero overlap. Neither
  the server nor the browser ever detects the spoken language, and there is nothing to switch.
- **Both sessions emit a continuous full-length track and 58–70% of it is digital silence.**
  Forwarding it verbatim costs ~100 KB/s to say nothing and replays dead air over the other
  speaker. Drop deltas whose peak sample is below ~200/32767, accumulate the duration, and send a
  short `gap` marker instead — clamped (400 ms in `stream.py`), and never before a session's first
  word. A session that never speaks then sends literally nothing, which is what makes the
  self-routing free.
- **Nothing else about the session changes** — same `session.update`, same
  `session.input_audio_buffer.append`, no commit, no `response.create`, no `.done` events. Only
  the pacing and the fact that you never stop.
- **Serving it needs WebSockets enabled on the App Service** (`az webapp config set
  --web-sockets-enabled true`) and threaded gunicorn workers, since each live session holds a
  request thread for its whole duration.
- **flask-sock names the route endpoint after the decorated function**, so a second app
  registering a socket with the same function name makes Flask refuse to start
  (`View function mapping is overwriting an existing endpoint function`). Pass an explicit
  `endpoint=` derived from the path.
- **`ws.receive(timeout=…)` returns `None` on timeout but *raises* on close**, which is what lets
  a single-threaded read loop notice an upstream close. Conversely `websockets`' client `recv()`
  *raises* `TimeoutError` on timeout — a test reader that treats that as "hung up" collects
  nothing and makes a working bridge look completely dead.
- **A translate session that is left idle too long loses its voice — permanently and silently.**
  This is the single most important finding about this model. The session works off the audio
  timeline, so if too much wall-clock passes between `session.update` and the first
  `session.input_audio_buffer.append`, it **stops producing `session.output_audio.delta` for the
  rest of its life**. It still
  transcribes and still translates — `session.input_transcript.delta` and
  `session.output_transcript.delta` arrive exactly as usual — and **there is no error of any kind**.
  Captions scroll and nobody ever hears a word. Measured seven ways: 0/1/2/3/4/6/8/9 s of idle all
  spoke; **10, 11, 12 and 14 s never did**. A sharp cutoff at **10 s**, and not a concurrency limit
  (6 sessions fed immediately gave 5/6).
  **Filling the gap with digital silence prevents it completely** (4/4 spoke, first delta 0.2 s).
  `stream.py` owns the primitive: `_Timeline.feed()` stamps every real frame, `_Timeline.fill()`
  appends `min(gap, WARM_MAX_SECONDS)` of zeros once the gap reaches `WARM_AFTER`, and a warmer
  thread ticks every `WARM_TICK`. **Never open a session before you can feed it**, or warm it until
  you can. This bit the shipped face-to-face bridge too: the `getUserMedia` permission prompt sits
  between the socket opening and capture starting, so anyone slow to click "Allow" got a translator
  that captioned but never spoke. Warming costs input-audio tokens while a participant is silent or
  muted; correctness is worth it.
- **Muting must not create a hole.** A muted participant is still warmed, otherwise unmuting after
  ten seconds returns them to a session that has gone quiet for good.

##### Live meeting rooms — one hub, N participants

`webapp/<app>/room.py` extends the same idea to a whole room: each participant holds **one**
WebSocket carrying their microphone up and everyone else's translated voice down.

- **One session per _(speaker, other language present in the room)_ pair**, opened and closed as
  people join and leave, capped by `MAX_SESSIONS`. A speaker never opens a session for their own
  language, so nobody hears themselves.
- **Frames down the socket are `struct.pack("<I", speakerId)` + PCM16.** Four bytes, not two — it
  keeps `new Int16Array(buffer, 4)` aligned in the browser, and lets a listener keep concurrent
  speakers on separate playback queues. Verified with two people talking at once.
- **Only the alphabetically-first session per speaker reports the input transcript**, else the
  "heard" line is duplicated once per target language.
- **Utterance boundaries come from idle timers**, since the protocol has no end-of-turn event:
  `IDLE_FLUSH_MS` server-side, `CAPTION_IDLE_MS` in the browser.
- The room also **writes each finished utterance to the relay tables**, so participants on the Azure
  Speech engine — who are not on the socket — still receive it. That is why live meetings still
  report `needsSpeech`.
- **A room is bigger than its sockets.** The language set is the union of the socket participants
  *and* `store.room_languages(code)` — the presence rows. Leave the database half out and a mixed
  room is silently **one-way**: an Azure Speech participant is heard and never answered, because no
  session targets their language and nothing is ever written back to the relay.
- **Join and leave are one decision under one lock, in one order: `_rooms_lock` then the room's
  own lock.** The last participant leaving deletes the room and stops its housekeeping threads, so
  a joiner that fetched the room a moment earlier lands in an orphan that never opens a session and
  never makes a sound. Measured at **8 orphaned seats in 720 concurrent joins** with the two halves
  under different locks. Reconnects make this the normal path.
- **Nothing that blocks may share a thread with warming, and warming is per participant.**
  `_open_translation` can block for `realtime.CONNECT_TIMEOUT` (15 s) — *longer than the 10 s mute
  cliff above* — so one slow connect on a shared loop costs everyone already in the room their
  voice, permanently and silently. But warming itself blocks too: `timeline.fill()` ends in
  `socket.sendall()` with no timeout, so a room-wide warmer lets one backpressured Azure socket
  starve everybody. Give **each participant** its own warm thread. A failed open stands off for
  `OPEN_RETRY_SECONDS` instead of retrying every tick.
- **Never make a network call while holding a lock.** Because `remove()` takes the process-wide
  `_rooms_lock` and *then* the room lock, anything slow under the room lock blocks joins to every
  room in the process — and the browser gives up at `OPEN_TIMEOUT_MS`, so unrelated meetings
  silently drop to the one-utterance fallback. `websockets`' `close()` defaults to a **10 s**
  `close_timeout`, which is exactly that: decide under the lock, close after releasing it, and pass
  a short `close_timeout` so no close site can take ten. Check it by walking the AST for a
  `close`/`send`/`recv` inside a `with …lock…`, not by reading — the offending line sits one indent
  below the `with`.
- **Bound the sends to the model with `SO_SNDTIMEO`, never `settimeout()`.** Frames go up on the
  gunicorn worker thread and `websockets` leaves the socket blocking with no timeout, so a peer
  that stops reading parks a request thread for good — and those 32 threads serve every app in the
  process, not just the meeting. `settimeout()` is the trap: `websockets` reads the same socket on
  its own thread, so it kills any session that goes quiet for that long. Measured both ways on a
  real socket pair.
- **A pump must close its own model connection in its `finally`.** Two paths break out of a live
  socket, and on both the pump removes itself from the roster before the teardown's snapshot sees
  it. An abandoned `websockets` connection is not collected — its reader thread keeps it alive —
  so the leak is a socket to Azure plus a thread, per departure.
- **The relay-language read catches bare `Exception`, deliberately.** It runs first in the reconcile
  cycle, so anything it lets escape lands in the blanket catch and skips the *whole* cycle — no
  sessions opened for anyone, every cycle, in silence. This is the one place where the usual
  `RELAY_ERRORS` tuple is not enough, because no database is a supported state that must never be
  able to cost the socket participants their meeting.
- **Fan-out must not block on one listener.** `_Client` enqueues and a per-client writer thread does
  the send, because `ws.send` blocks on a full TCP buffer and the room fans out serially from one
  thread. A client `MAX_PENDING` frames behind is dropped rather than allowed to stall the room.
  `close(timeout)` drains first, or the explanatory error frame never reaches the browser.
- **Rooms are process-local.** See the App Service startup command above: one worker, one instance.

#### The v1 Responses API models

- **gpt-5.6-luna** uses the newer **v1 Responses API** — its `AZURE_OPENAI_LUNA_ENDPOINT` already
  ends in `/openai/v1/responses`, so it takes **no** `*_API_VERSION` (the `v1` path replaces the
  dated `api-version` query param). Don't append one. Its **backup**, **gpt-5.6-terra** and
  **gpt-5-mini** are the same shape; **Phi-4** and **DeepSeek-V4-Flash** are the chat-completions
  variant, their endpoints already ending in `/openai/v1/chat/completions`. For all of them, POST to
  the endpoint exactly as configured — appending `/openai/deployments/<name>/…` returns
  `404 Resource not found`. Authenticate with an `api-key` header.
- The request body needs `model` (the **deployment name**) and `input`; the reply carries the text in
  `output[].content[].text` where `type == "output_text"`, with `status` `completed` or `incomplete`.
- The two text reasoning models spend `max_output_tokens` on reasoning before they emit any text, so
  a small budget comes back `"status": "incomplete"` with nothing to show. Give them room.
- **Failing over Luna is a swap of endpoint + key and nothing else** — `AZURE_OPENAI_LUNA_BACKUP_*`
  is byte-compatible with the main one, same deployment name and same body. Both were verified
  answering (~0.9 s main, ~1.7 s backup). Treat a failover as a fallback only, and **log it**, or a
  main-resource outage becomes invisible.

#### Calling DeepSeek-V4-Flash — findings, do not re-probe

Verified end to end against the live deployment. A **chat-completions** model, so the body and
reply are the ordinary `messages` / `choices[].message.content` shape, **not** the Responses API's
`input` / `output[]`. It is also the **only model here billed pay-as-you-go**, so probe it sparingly.

- **URL:** `AZURE_DEEPSEEK_ENDPOINT` exactly as configured —
  `https://phupaygo-centralus.services.ai.azure.com/openai/v1/chat/completions`. Auth is an
  **`api-key` header**. **No `api-version`**, and do not append `/openai/deployments/<name>/…`.
- **`model` is mandatory** — omitting it returns `400 {"error":{"message":"Missed model deployment"}}`.
  Unlike FLUX.2-pro it is **case-insensitive**: `deepseek-v4-flash` and `DEEPSEEK-V4-FLASH` both
  work. Don't carry the FLUX casing habit across, and don't carry this one back.
- Minimal working body: `{"model": "DeepSeek-V4-Flash", "messages": [...], "max_tokens": N}`.
  `max_tokens` is honoured and truncation reports `finish_reason: "length"`.
- **There is no separate reasoning channel.** Despite being a reasoning-capable family, the reply
  carries only `content` — no `reasoning_content` field, even on a deliberately counter-intuitive
  prompt. Whatever thinking it does is not billed to you as visible output tokens: a bat-and-ball
  question came back as `'0.05'` for 4 completion tokens.
- The non-streaming reply's `usage` is `{prompt_tokens, completion_tokens, total_tokens,
  audio_prompt_tokens}` — note `audio_prompt_tokens`, which implies audio input is accepted. That is
  **untested**; don't build on it without checking.
- Generation itself is fast: **~68 tokens/sec**, and a warm short call is **~0.7 s**.

##### It stalls silently under load, and never returns 429 — this is the thing to design around

**Deployed capacity is only 20**, and when it is exceeded the request simply *hangs* instead of
failing. Measured over ~70 calls:

| Call pattern | Success | Stalled |
| ------------ | ------- | ------- |
| back to back | 10/25 | **15/25 (60%)** |
| spaced 3 s apart | 9/10 | 1/10 |
| `stream: true`, first byte | 9/10 | 1/10 |

- **No HTTP error is ever returned** — not `429`, not `503`, nothing. A stalled call sat past a
  **240 s** client timeout still waiting. That is the trap: every rate-limit reflex you have (catch
  the 429, read `Retry-After`, back off) is dead code here, because the failure has no status code
  to catch. **Always set an explicit client timeout**; without one the call hangs indefinitely.
- **This matters more than it looks.** The App Service runs **one worker with 32 threads for the
  whole site** (see the startup command above), so an un-timed-out DeepSeek call parks one of those
  32 threads — and they serve every app, not just the caller. A handful of concurrent stalls is a
  site-wide outage sourced from an app nobody thinks is important.
- **A short timeout plus one retry is the fix, and it works: 4/4 retries succeeded**, in 0.5–0.8 s.
  Budget ~10 s, retry once, then degrade. Do not retry in a tight loop — this is the model that
  charges real money.
- **Prefer `stream: true` for anything user-facing.** First byte arrived in **0.5 s median** and it
  largely sidesteps the stall, because you find out immediately whether the request is moving.
  **Two parsing traps in the stream:** the chunk immediately before the `data: [DONE]` sentinel has
  an **empty `choices` list** — indexing `choices[0]` unguarded raises `IndexError` — and that same
  chunk is where `usage` lives, so skipping it blind is how you lose your token counts. Its
  `usage` also carries a `reasoning_tokens` field (`0` in every call measured), which is the only
  place reasoning is accounted for at all.
- **Auth failures fail fast, capacity stalls do not** — a bad key returns `401` in **0.2 s**. So a
  hang is never a credentials problem, and a fast error is never a capacity one. That distinction is
  worth keeping in the error handling, because the two want opposite responses: retry the hang,
  never retry the 401.
- Cold start is real and separate from all of the above: the **first** call after a long idle took
  **25–42 s**. Warm it, or don't put it on a page's critical path.

#### Calling grok-4.3 — reasoning text, findings, do not re-probe

Verified end to end against the live deployment. A **chat-completions** model sharing the endpoint,
the key and the pay-as-you-go subscription with DeepSeek-V4-Flash, so everything in the section
above about *where* it lives applies unchanged — but it behaves differently in the ways that cost
money, and those differences are the point of this section.

- **URL:** `AZURE_GROK_ENDPOINT` exactly as configured —
  `https://phupaygo-centralus.services.ai.azure.com/openai/v1/chat/completions`, the **same URL as
  DeepSeek**; only `model` selects between them. Auth is an **`api-key` header**. **No
  `api-version`**, and do not append `/openai/deployments/<name>/…`.
- **`model` is mandatory and case-insensitive** — `grok-4.3` and `Grok-4.3` both work, while
  `grok-4-3` returns `404 DeploymentNotFound`. The dot is load-bearing; the case is not.
- Minimal working body: `{"model": "grok-4.3", "messages": [...], "max_tokens": N}`.

##### It always reasons, and `max_tokens` does not bound what you pay for

This is the one finding worth the section. Reasoning is not optional and not requested — it happens
on every call, and it is billed:

| Prompt | `max_tokens` | `completion_tokens` | `reasoning_tokens` | `total_tokens` |
| ------ | ------------ | ------------------- | ------------------ | -------------- |
| "Say OK" | 16 | 1 | **255** | 262 |
| bat-and-ball, "answer with just the number" | 2048 | 3 | **716** | 757 |

- **`max_tokens: 16` did not stop it spending 255 tokens thinking.** `max_tokens` caps the visible
  answer, so on this model the usual "keep `max_tokens` tight to control cost" reflex controls
  almost nothing. The only real levers are prompting for less deliberation and not calling it.
- **`completion_tokens` excludes the reasoning; `total_tokens` includes it.** A cost estimate built
  on `completion_tokens` — the obvious field — is wrong by two orders of magnitude here. Read
  `usage.completion_tokens_details.reasoning_tokens`, and log it, or the expensive part of the bill
  is invisible in your own telemetry. (Contrast DeepSeek, where that same field measured `0`.)
- **You pay for the thinking and never see it.** There is no `reasoning_content` on the message —
  the reply carries only `role` and `content` — so the tokens cannot be inspected, cached or reused.
- **Budget on wall clock too:** ~3–4 s for a trivial answer, **8.6 s** for the one-line reasoning
  question, because the latency tracks the hidden reasoning rather than the visible answer. A short
  reply is not a fast one, so keep it off a request's critical path or stream it.
- **Deployed capacity is 50**, against DeepSeek's 20 on the same resource — so it tolerates
  concurrency better, but it shares that resource, and the DeepSeek section's **silent stall with no
  `429`** is a property worth assuming here too until measured otherwise. Set an explicit client
  timeout regardless: an un-timed-out call parks one of the App Service's 32 shared threads.
- The reply's `usage` also carries `audio_prompt_tokens`, `prompt_tokens_details.image_tokens` and
  `num_sources_used`, implying image input and some retrieval capability. All **untested** — don't
  build on them without checking.

#### Calling FLUX.2-pro — image generation, findings, do not re-probe

Verified end to end against the live deployment. It is a **Black Forest Labs** model on Foundry,
**not** an Azure OpenAI one, so none of the `/openai/…` or `api-version` conventions apply.

- **URL:** `AZURE_FLUX_ENDPOINT` exactly as configured —
  `https://phucredituscentral-resource.services.ai.azure.com/providers/blackforestlabs/v1/flux-2-pro`.
  Auth is an **`api-key` header** (`Authorization: Bearer <key>` also works). **No `api-version`.**
- **`model` and `prompt` are both mandatory** in the body. Omitting `model` returns
  `400 no_model_name`; omitting `prompt` returns `422 Invalid input`.
- **The casing trap, and the single biggest time-waster here: the URL path is lowercase
  `flux-2-pro`, but `model` must be the deployment name `FLUX.2-pro`** — capitalised, with a dot.
  The lowercase form returns `404 DeploymentNotFound`, which reads like a broken deployment.
- Minimal working body: `{"model": "FLUX.2-pro", "prompt": "..."}`.
- **Size is `width` / `height`, as integers.** `size: "1344x768"` and `aspect_ratio: "16:9"` are
  **accepted and then silently ignored** — you get 1024×1024 back and no error at all. Likewise `n`
  is ignored: `data` always holds exactly **one** image. Assume **unknown parameters are silently
  dropped rather than rejected**, so verify the output rather than trusting a 200.
- **Response:** `{"created": <ts>, "data": [{"b64_json": "<base64>"}], "request_meta": {...}}`.
  The bytes are **JPEG by default, not PNG** — pass `output_format: "png"` if you need PNG. Default
  is 1024×1024 (~236 KB).
- `request_meta` carries `cost` (a flat **3.0 per image**, regardless of size) plus `output_mp` /
  `total_pixels`, which do track the real size — 512×512 reports `output_mp` 0.25.
- **Budget ~9s** for a 1024×1024 image, so call it off the request thread or warn the user.
- `seed` does not give byte-identical repeats. The output embeds C2PA provenance metadata with a
  timestamp, so bytes differ regardless; whether `seed` steers the *pixels* is **untested** — don't
  build on it without checking.
- The key is shared with realtime and luna (see the resource table above), so an image feature
  failing on auth means the Translator is about to fail too.

#### Calling MAI-Image-2.5-Flash — image generation, findings, do not re-probe

Verified end to end against the live deployment. A **Microsoft** image model on Foundry, on a third
URL shape again — neither `/openai/…` nor the Black Forest Labs path — so no `api-version` applies.

- **URL:** `AZURE_MAI_IMAGE_ENDPOINT` exactly as configured —
  `https://phucredituswest-resource.services.ai.azure.com/mai/v1/images/generations`. Auth is an
  **`api-key` header**. **No `api-version`.**
- **`model` and `prompt` are both mandatory.** Omitting `model` returns `no_model_name`; omitting
  `prompt` returns `invalid_request` ("Prompt must be provided, and must be a non empty string").
- Minimal working body: `{"model": "MAI-Image-2.5-Flash", "prompt": "..."}`.
- **The model name is case-insensitive here** — `mai-image-2.5-flash` works. This is the *opposite*
  of FLUX.2-pro, whose lowercase form 404s, so don't carry that habit across.
- **Size is `width` / `height` as integers, and unlike FLUX they are genuinely honoured.** The
  `size: "1792x1024"` string and `n` are **accepted and silently ignored** (you always get exactly
  one 1024×1024 image and no error), so verify the bytes rather than trusting a 200.
- **Total pixels may not exceed 1056768**, and oversize is a real `unsupported_request_value` error
  rather than a silent downgrade. The error helpfully names the ceilings: 1024×1024, or 1366×768
  for 16:9.
- **Dimensions snap to a multiple of 16** — asking for 1366×768 returns **1360×768**. Round the
  request yourself if the exact size matters downstream.
- **Response:** `{"created": <ts>, "data": [{"b64_json": "<base64>"}], "model", "size", "usage"}`,
  where `usage` is `{num_output_tokens, num_input_text_tokens, num_input_image_tokens}`. That last
  field implies image *input* is supported; it is **untested** — don't build on it without checking.
- **The bytes are PNG by default** (FLUX returns JPEG), roughly 1.1–2.0 MB at 1024×1024.
- **Budget ~12s** (11–16s measured), so call it off the request thread or warn the user.
- **Deployed capacity is only 2**, which is very easy to exhaust: firing probes back to back
  returned `RateLimitReached` for four calls in a row. **Serialise calls** and space them, or raise
  the deployment capacity first. This is the failure you will hit before any other.
- The key is **not** shared with anything else (own resource, `westus`), so unlike FLUX an auth
  failure here says nothing about the Translator.

### Platform services

| Service | Purpose | Env vars |
| ------- | ------- | -------- |
| **Azure AI Speech** | Speech-to-text, translation, neural TTS. Runs on a **pool** (primary + backup) | `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` (`centralus`), `AZURE_SPEECH_ENDPOINT`, `AZURE_SPEECH_NAME`, `AZURE_SPEECH_BACKUP_KEY`, `AZURE_SPEECH_BACKUP_REGION`, `AZURE_SPEECH_BACKUP_NAME` |
| **Azure Communication Services** | Voice, chat, telephony, SMS | `COMMUNICATION_SERVICES_CONNECTION_STRING`, `COMMUNICATION_SERVICES_BACKUP_CONNECTION_STRING` |
| **Azure Communication Services — email** | Transactional email (needs a verified sender domain) | `ACS_EMAIL_CONNECTION_STRING`, `ACS_EMAIL_SENDER`, `ACS_EMAIL_BACKUP_CONNECTION_STRING`, `ACS_EMAIL_BACKUP_SENDER` |

- **Azure AI Speech** backs six apps. **Never read `AZURE_SPEECH_KEY` directly** — go through
  `webapp/speech_pool.py` (below): the key stays server-side and the browser receives only a
  ~10-minute token minted from the `issueToken` endpoint.
- Anything reachable through the SDKs for the above (e.g. Communication Services calling/chat) is
  fair game; add the client library to `webapp/requirements.txt` and read its connection string
  from the environment — never inline it.

#### Speech runs on a pool too — `webapp/speech_pool.py`

Every Speech capability — the two translator demos' browser recognition, Fate Reader's dictation,
MasterBuilder's "Talk to edit", BookReader's narration and LegalRally's turn-by-turn voice — reads
this pool, not a key. Six apps, one primary (`PhuAzureSpeech`, `AI-Hub`, MSFT Employee 150 with
limit) and one backup (`SpeechCentralUS`, `AI_150NoLimit`, `150 credit with pay, no limit`, S0,
`centralus`). The design is `acs_pool.py`'s, and its reasoning transfers verbatim: a failure is
remembered for `COOLDOWN_SECONDS` (60) rather than rediscovered, and the cooldown expiring **is**
the fail-back mechanism.

**This was not a precaution — it was a repair.** `PhuAzureSpeech` sits in the disabled subscription,
so its `issueToken` answers **401** (measured). All six apps had lost their voice in production and
each reported it as its own local failure. With the pool, every one of them is served by the backup.

- **A 401/403 gets `AUTH_COOLDOWN_SECONDS` (900) and is flagged `needsAttention`**, for the same
  reason as ACS: a denied key answers identically in sixty seconds, so the ordinary cooldown just
  charges users for a resource that cannot recover on its own. That is what makes the *current*
  state — a primary in permanent 401 — cost one round trip per quarter hour per process instead of
  one per minute.
- **A 400 is never failed over.** Speech answers 400 to an unknown voice name or invalid SSML, which
  is the caller's error on every resource. Failing it over would double the latency for the same
  answer *and* break LegalRally's deliberate "retry once with a known-good voice", which keys off
  exactly that status. Everything else — timeout, network, 401/403, 408, 429, 5xx — fails over.
- **A token is scoped to the region that minted it.** `mint_token()` returns `(token, region)`
  together and every browser client takes its region from that reply rather than from `/config`,
  which is what makes a cross-region failover invisible to the page. Do not "simplify" that by
  reading the region from the bootstrap payload.
- **KEY and REGION travel together.** A half-configured backup is dropped with a warning, because
  answering "yes, there is a backup" when there is not is the reassurance someone accepts instead of
  going and fixing it. `AZURE_SPEECH[_BACKUP]_NAME` is optional and only labels the resource — both
  resources are in `centralus`, so without it the two are indistinguishable in a log line.
- **Every app reports per-resource health** through its own `…/config` payload —
  `speechResources` (translator demos, MasterBuilder), `voiceResources` (Fate Reader, LegalRally),
  `narrationResources` (BookReader). `healthy` is network-free: it means "not in cooldown", so a
  resource that has never been called reads as healthy until real traffic teaches the pool
  otherwise. A silent fallback is how a primary that died weeks ago goes unnoticed.
- **`is_enabled()` asks whether a resource is *configured*, never whether it is answering.** A
  capability that hid itself the moment its primary went unhealthy would take the feature away from
  users the backup serves perfectly well.

Verify it with `python webapp\tools\check_speech_failover.py` — it drives the real pool for the
failover, cooldown and no-failover-on-400 rules, then mints a live token and synthesizes a line,
printing which resource served each.

#### ACS runs on a pool, not a connection string — `webapp/acs_pool.py`

Every ACS capability is backed by a **primary and a backup resource**. `acs_pool.Pool` picks one,
remembers which have failed, and moves back on its own. Three modules use it — MeetingApp
(`meetingapp/acs.py`, identities/tokens/chat), Fate Reader (`fate_reader/mailer.py`, email) and
MasterBuilder (`masterbuilder/mailer.py`, the owner notification) — and a fourth must use it too
rather than reading a connection string directly.

- **A failure is remembered for `COOLDOWN_SECONDS` (60), not rediscovered.** A dead resource retried
  on every request costs every caller its latency first, and the App Service runs **one worker with
  32 threads for the whole site** — the same reason DeepSeek needs an explicit timeout. Exactly one
  request per minute pays the discovery cost; the cooldown expiring *is* the fail-back mechanism, so
  there is no health check to run and nothing to reset by hand.
- **`run()` takes a callable that receives the resource, so a logical unit runs entirely on one.**
  This is correctness, not tidiness — see the identity-scoping rule below.
- **Only service failures fail over.** `FAILOVER_ERRORS = (AzureError, OSError, ValueError)`. A
  caller's own `PermissionError` or a validation `ValueError` must be raised **before** entering
  `run()`, or one honest rejection becomes two round trips and the same rejection.
- **Every ACS client must be built with `acs_pool.client_kwargs()`.** This is the one failure the
  pool could not previously survive: failover triggers on an *error*, and a resource that accepts the
  connection then goes quiet produces none. azure-core's default read timeout is **300 seconds** —
  measured against a black-hole socket, not guessed — so one sick resource could park request threads
  for five minutes each. With 32 threads shared by the whole site, that takes MeetingApp, Fate Reader
  and MasterBuilder down together. Worse, the cooldown could not help: a resource is only marked
  failed once the call *returns*, so for those five minutes every new request queued behind the same
  hang instead of skipping it. Bounding the call turns a hang into a `ServiceResponseTimeoutError`,
  which is an `AzureError` and therefore already fails over — verified end to end in
  `webapp/tools/check_acs_failover.py` (5s to fail over, then 0.00s once the cooldown is set).
- **Bound a long-running operation with `acs_pool.await_operation(poller)`, never a bare
  `poller.result()`.** It returns `(result, settled)`. `LROPoller.result(timeout=…)` does *not* raise
  when the wait expires — it returns the last poll, which for an email send is an ordinary body with
  a non-terminal status like `Running`. Treating that as a failure would fail over and send the
  message **a second time**, from the backup, for one the primary had already accepted: the owner
  gets two copies and the logs show a failover that never happened. A *settled* non-success is a real
  failure and should fail over; an *unsettled* result means "accepted, still in flight" and must not.
- **An authentication failure is durable, and is treated differently.** `AUTH_ERRORS`
  (`ClientAuthenticationError`) gets `AUTH_COOLDOWN_SECONDS` (900) instead of 60, and is reported as
  `needsAttention` with the `lastError` that caused it. A denied credential answers the same way in
  sixty seconds, so the ordinary cooldown just charges users for a resource no amount of waiting can
  fix — and leaves it reported as healthy in between, which is exactly how a *configured* backup gets
  mistaken for a *working* one.
- **`has_backup()` counts resources that can actually serve, not connection strings.** A backup whose
  subscription has been disabled is still configured and still listed; answering "yes, there is a
  backup" in that state is worse than answering no, because it is the reassurance someone accepts
  instead of going and fixing it.
- **Both pools report per-resource health** through their app's `…/config` endpoint
  (`acsResources`, `emailResources`). A silent fallback is how a primary that died weeks ago goes
  unnoticed — the feature still works, so nobody looks. That is not hypothetical; see below.
  **`healthy` is network-free** — it means "not in cooldown", so a resource that has never been
  called reads as healthy even when its subscription is disabled. It becomes true only once the pool
  has learned something from real traffic.

##### An ACS identity is scoped to the resource that minted it — failover is not a key swap

The single fact that shapes all of this: **a user id minted on one ACS resource is a 401 on any
other, and a chat thread created on one does not exist on any other.** Pointing the same database
rows at a backup resource does not degrade, it breaks — silently, with 401s and 404s about threads
the user can plainly see.

So `meetingapp_acs_users` and `meetingapp_threads` both carry a **`resource` column** (the endpoint's
first host label, e.g. `acspay`), and:

- identities are keyed `(google_sub, resource)`, so failing over mints a fresh identity on the backup
  and failing back finds the original rather than orphaning it;
- threads are deduplicated on `(resource, pair_key)`, and an **existing thread is pinned** — read and
  written with `Pool.run_on`, never failed over, because retrying elsewhere turns an outage into a
  confusing 404;
- anything needing two identities to see each other (creating a thread, placing a call) resolves both
  inside **one** `Pool.run`, so a failover retries the whole unit instead of stranding the two
  participants on different resources.

`schema.py` migrates an existing database in `ensure_schema` (the presence of the column is the gate,
every statement is `IF [NOT] EXISTS`), backfilling old rows with the primary's name — where they were
in fact minted.

##### Email: the connection string and the sender are one unit

ACS verifies a `From` address against **one resource's own domain**, so the backup needs its own
verified sender — the primary's is rejected there. `acs_pool.from_env` therefore **drops a resource
whose sender is missing**, treating a half-configured backup as no backup rather than a broken one.
Failing over is invisible to the reader except for the `From` address, which necessarily changes.

##### An accepted email is not a delivered one, and that used to be unobservable

`begin_send(...).result()` returning `Succeeded` means **ACS accepted the message**. It says nothing
about arrival, and until 2026-08-18 nothing on this platform recorded what happened next: the
`ACSPAY` resource had **no diagnostic settings and no Event Grid subscription**, so the entire
post-acceptance life of every message was invisible. A MasterBuilder worker emailed an app owner
twice, got `Succeeded` and a message id both times, and neither mail arrived — the owner reported
that the system "did not send any email", and there was no evidence anywhere that could agree or
disagree with them.

**Diagnostic logging is now enabled on `ACSPAY`** (`EmailSendMailOperational`,
`EmailStatusUpdateOperational`, `EmailUserEngagementOperational`) into the Log Analytics workspace
**`phu150canadacentral-resource-logs`** (workspace id `a148b7fd-d636-4b16-be69-027f5cd18233`,
resource group `ACSPay`, subscription `150 credit with pay, no limit` — the same one the web app is
in). Per-recipient `DeliveryStatus` is what tells you the truth:

```powershell
az monitor log-analytics query --workspace a148b7fd-d636-4b16-be69-027f5cd18233 `
  --subscription '150 credit with pay, no limit' -o table --analytics-query `
  "ACSEmailStatusUpdateOperational | where TimeGenerated > ago(1d) | where isnotempty(DeliveryStatus) | project TimeGenerated, CorrelationId, RecipientId, DeliveryStatus, IsHardBounce, RecipientMailServerHostName"
```

Two things about that query are worth not rediscovering. **The message id the sender printed is
`CorrelationId`; there is no `MessageId` column**, and Kusto's `project` of a missing column yields
a blank rather than an error — so the wrong query looks like it worked and tells you nothing. And
the setting must be **resource-specific** (`--export-to-resource-specific true`, i.e.
`logAnalyticsDestinationType: Dedicated`) for the `ACSEmail*` tables to exist at all; the CLI
default is the legacy `AzureDiagnostics` blob, which these queries would silently miss.

Two properties of the setup make this worth keeping rather than treating as a one-off diagnosis:

- **Both resources send from an Azure-managed subdomain** (`DoNotReply@<guid>.azurecomm.net`), which
  is a shared-reputation *test* domain with **no mailbox behind it**. There is therefore no bounce
  path at all — a rejection by the receiving server reaches nobody, and the log is the only place it
  can ever show up.
- **Ingestion lags.** The status update follows the send by up to a few minutes and Log Analytics
  adds its own; allow ~10 minutes before reading a missing row as an answer.

Anything that reports on an email it sent must say **accepted** and quote the message id, not claim
delivery. `webapp/masterbuilder/docs/agent.md` §6.1 makes that a rule for every worker agent.

##### Why this exists: both primaries were already dead

Discovered while building it, not predicted. The subscription **`MSFT Employee 150 with limit`** is
**disabled and read-only** — and `az account list` still reports it `Enabled`, so the only way to see
it is a write call (`az communication list-key` → `ReadOnlyDisabledSubscription`) or a data-plane
401. Everything in it is down:

| Down (that subscription) | Serving the platform |
| ------------------------ | -------------------- |
| `PhuAzureSpeech` — Speech (both translator demos, Fate Reader dictation, MasterBuilder Talk to edit, BookReader TTS, LegalRally voice) | `SpeechCentralUS` carries all six |
| `phucredituscentral-resource` — realtime, **Luna main**, terra, FLUX.2-pro | realtime and Luna backups carry theirs; FLUX has none |
| `phucredituswest-resource` — MAI-Image-2.5-Flash | — no backup |
| `phublogACS2` — ACS chat/calling **and** email | ACSPAY carries both |

MeetingApp chat/calling and Fate Reader's email share had therefore been **broken in production**
with nothing reporting it, and so had **every Speech capability on the site** until
`webapp/speech_pool.py` was added. Restoring that subscription un-breaks the image models by
itself; the ACS and Speech pools then fail back with no edit.

**Speech keeps `PhuAzureSpeech` first, unlike the ACS pools.** The two cases look alike and are not.
ACS reordered because an identity is *scoped to the resource that minted it*, so a resource ordering
that flips later strands stored rows — the cost of leading with a dead resource there was paid
against a permanent, stateful hazard. A Speech token is stateless and lives ten minutes, so nothing
is stranded by failing over and back; the only cost is one 401 per `AUTH_COOLDOWN_SECONDS` (900) per
process, which is a few hundred milliseconds a quarter of an hour. That buys automatic, unattended
fail-back the moment the subscription is restored, and `needsAttention` in every `/config` payload
in the meantime, so the dead primary is *visible* rather than quietly demoted.

**Both pools now lead with `ACSPAY`, the resource that actually answers.** Chat used to lead with
`phublogACS2` on the reasoning that the original arrangement would then restore itself, but leading
with a resource that is known to be denied means every cold call pays a failure before it can
succeed — which is a user-visible cost paid to preserve a cosmetic ordering. Fail-back is not lost:
when the subscription is restored, `phublogACS2` simply becomes a healthy backup again. Leading with
the working resource also avoids a subtler trap the module warns about — an ACS identity is scoped
to the resource that minted it, so an ordering that flips back later would start minting identities
on a *different* resource from the ones already stored. (Verified safe to change at the time:
`meetingapp_acs_users` and `meetingapp_threads` were both empty, so nothing was stranded.)

**A denied resource is now remembered for 15 minutes, not 60 seconds** (`acs_pool.AUTH_COOLDOWN_SECONDS`).
A `ClientAuthenticationError` — a disabled subscription, a rotated key — will answer exactly the same
way in a minute, so retrying it on the ordinary cooldown just charges users for a resource that
cannot recover on its own. It is also flagged `needsAttention` in every `/config` payload, because
"unhealthy" reads like a blip and gets ignored, while "this will not fix itself" does not.

### Mapping, routing and navigation — HERE, not Google

| Service | Purpose | Env vars |
| ------- | ------- | -------- |
| **HERE Routing v8 + Autosuggest** | Traffic-aware car routes, per-segment legal speed limits, place search | `HERE_API_KEY` (**server-side only**) |
| **HERE Maps API for JavaScript 3.2** | Map tiles in the browser | `HERE_MAPS_JS_KEY` (domain-restricted) |
| — | The origin the server declares to HERE | `HERE_REFERER` (`https://appbunker.org/`) |

**Use HERE for anything map- or navigation-shaped, and do not reach for Google.** This is a
licensing decision taken against primary sources, not a preference:

- Google Maps Platform ToS **§3.2.3(d)** ("No Re-Creating Google Products or Features") forbids
  apps "substantially similar to… another Google product" and names real-time navigation as the
  example, and there is **no web Navigation SDK** — Navigation is Android/iOS only.
- HERE Platform Terms (Sept 2023) **§6.3(a)** bans integrating into a vehicle system but states in
  terms that "a mobile device that is connected to a vehicle for the purpose of projecting… **is not
  an integration**" — which is exactly a phone in a windscreen mount.
- **Never mix providers.** Google requires Directions results be shown on a Google map; HERE has its
  own content rules. One provider end to end.
- **Attribution is mandatory** (HERE §13.1): display `© HERE` wherever their data appears.

**Two keys, because only one of them may reach the browser.** Map tiles are fetched by the browser
and cannot be proxied cheaply, so the "never send a service key to the browser" rule is honoured by
splitting the key rather than breaking it: `HERE_API_KEY` does routing and search and never leaves
the process, and `HERE_MAPS_JS_KEY` can only fetch tiles and is restricted in the HERE console to
`appbunker.org`, `www.appbunker.org` and `localhost`. Never use the routing key in a template.

**Both keys are live** in the repo-root `.env`, the golden env file and the App Service, so
LegalRally does real routing in production. **Both are restricted in the HERE console to
`appbunker.org` and `www.appbunker.org`** — and that has a consequence worth knowing before it
costs you an hour:

- **A restricted key rejects a request that carries no `Referer`**, with
  `401 "The request is not from an authorized source"` — which reads exactly like a bad key. Every
  server-side call has no `Referer`, so a naive `requests.get()` 401s with a perfectly good key.
  `here.py` therefore sends `Referer: $HERE_REFERER` (default `https://appbunker.org/`) on every
  call, and maps 401/403 to a message naming the allowlist rather than "invalid credentials".
- **The check is on that header alone**, not the source IP, which is why local development works
  against the production allowlist with no `localhost` entry — and equally why the restriction is
  worth little on a key that never reaches the browser. It matters greatly on `HERE_MAPS_JS_KEY`,
  which is public by nature. **Removing the restriction from the routing key is safe and would
  simplify this**; keep it on the tile key.

```powershell
az webapp config appsettings set --resource-group PhuWebApp --name AppBunker2 `
  --subscription 'MSFT Employee 150 with limit' `
  --settings HERE_API_KEY=<...> HERE_MAPS_JS_KEY=<...> HERE_REFERER=https://appbunker.org/
```

`webapp/legalrally/here.py` is the reference client, and its docstring records the parameter facts
that are easy to get wrong. The important ones, verified against the live OpenAPI spec (v8.160.0) —
**do not re-derive them**:

- Auth is an **`apiKey=` query param**, not a header.
- **Traffic is on by default and there is no `departureTime=now`** — *omitting* `departureTime` is
  how you ask for now. `departureTime=any` disables time-aware routing entirely.
- Speed limits come from **`spans=maxSpeed`** (`speedLimit` is deprecated) and are in **m/s**. Any
  `spans` requires `return=polyline`.
- Highway avoidance is **`avoid[features]=controlledAccessHighway`** — there is no `motorway` value.
- `alternatives` is an integer capped at **6**.
- Geometry is HERE **flexible polyline**, not Google's encoding — `webapp/legalrally/polyline.py`
  decodes it with no new dependency.
- **A routing outage must not fall back to synthesised geometry.** LegalRally returns 502/429 and
  says so. Inventing roads for someone at a wheel is the one failure a navigation app must not have;
  its demo route is gated to test drives for exactly this reason.

## Third-party service credentials

Apps that call an Azure service follow the same shape as the Translator's Speech integration:

- Name variables `AZURE_<SERVICE>_KEY` / `AZURE_<SERVICE>_REGION`, read them **server-side only**,
  and set them both in the repo-root `.env` and as App Service app settings
  (`az webapp config appsettings set`). Never commit them and never inline them in a template.
- **Never send a service key to the browser.** Expose a small endpoint that mints a short-lived
  token instead, and let the client refresh it on a timer.
- Expose a `…/config` endpoint returning an `enabled` flag plus non-secret settings, and have the
  page degrade to an explanatory empty state when it is false. An app missing its credentials must
  never break the page or the rest of the site.

## Feedback media storage

The shared feedback widget stores private media in Azure Blob account `protfeedbackmedia` (West US 3, resource group `PhuWebApp`) and container `feedback-media`. Runtime configuration uses `AZURE_BLOB_STORAGE_CONNECTION_STRING` (secret), `AZURE_BLOB_STORAGE_ACCOUNT=protfeedbackmedia`, `AZURE_BLOB_STORAGE_CONTAINER=feedback-media` and `FEEDBACK_MEDIA_RETENTION_DAYS=30`. GitHub Issue delivery uses the server-side `GITHUB_APP_ID`, `GITHUB_APP_INSTALLATION_ID` and `GITHUB_APP_PRIVATE_KEY` settings; the GitHub App is installed only for `lehoangphu/prototype` with Issues read/write and Metadata read-only permissions. The container is private and its lifecycle policy deletes objects after 30 days; reviewer routes require an existing AppBunker platform-admin session.
