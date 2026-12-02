# App development and repository layout

Detailed rules moved from the former root `AGENTS.md`. Read this file for app structure, naming, registration, rebuild specs and repository conventions.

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

Design every new app using the [phone UX standard](platform-ui.md#phone-ux-standard-for-all-future-apps),
with the current BookReader experience as the reference for focused screens, minimal scrolling,
large touch controls and coordinated theme colors.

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
        owner="owner@example.com",  # the Google account that owns the app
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
- The new app is **automatically an installable PWA**, but must ship its own distinctive icon.
  Follow the [app icon standard](platform-ui.md#distinctive-app-icons): author
  `webapp/<app_name>/static/icons/icon.svg`, generate all favicon/Apple/PWA variants,
  and run `python webapp/tools/check_app_icons.py`. Initials and shared placeholder marks do not
  satisfy this requirement. Keep `short_name` and `theme_color` appropriate to its identity.
- Always finish by confirming the app appears on the home page and its route returns 200.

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

\n
