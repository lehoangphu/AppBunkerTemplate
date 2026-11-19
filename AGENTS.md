# Repository guide for coding agents

This repository is a Flask web-app template. The deployable application lives under `webapp/` and
is deployed as one Azure App Service package. Add new products as blueprints inside that package;
do not create a second top-level service for an app.

## Repository layout

```text
webapp/
  app.py                 # WSGI entry point; exports app
  db.py                  # PostgreSQL connection helpers
  registry.py            # canonical list of apps shown by the launcher
  catalog.py             # launcher catalog and open counts
  realtime_pool.py       # shared realtime-model failover
  speech_pool.py         # shared Speech failover
  requirements.txt       # dependencies for the complete deployment
  templates/             # shared Jinja shell and launcher
  static/                # shared CSS, JavaScript, icons and PWA assets
  <app_name>/            # one self-contained app folder per product
.env.example             # local configuration template; secrets stay in .env
.github/workflows/       # CI/CD workflows
```

All app-specific files belong under `webapp/<app_name>/`. Keep `.env` at the repository root. It is
git-ignored and must never be placed inside `webapp/`, because everything under `webapp/` is shipped
to the server. Every new app must also have a distinctive, purpose-specific icon family; initials or
a shared placeholder are not finished app artwork. Keep its editable source and generated app assets
inside that app, and wire them into the browser, Apple touch and installable PWA experiences.

The home page is a launcher. It lists registered apps and frames a selected app in an iframe. An app
must also work when opened directly at its own URL, so app templates extend the bare shared shell and
do not add site navigation or a second masthead.

## Build a new app

Design every app to feel like a polished native phone app, adapting the pattern to the app’s purpose
and the shared shell.

- Give each main task a focused screen. Use a small, stable tab bar for primary experiences and
  dedicated pages or dismissible sheets for details and settings. Keep navigation predictable,
  support Back, and preserve task state when switching screens.
- Minimize scrolling. Fit primary controls and navigation within the phone’s visible viewport,
  preferring focused screens over one long dashboard. Use bounded scrolling for genuinely long
  lists, chat, text and settings; never clip content or make required actions unreachable to force
  a no-scroll layout.
- Design for touch. Use clearly labeled controls with touch targets of at least 44 by 44 CSS pixels,
  space adjacent actions, and keep frequent actions easy to reach with one hand. Show pressed,
  selected, disabled and loading states; do not depend on hover.
- Use coordinated colors, balanced spacing and readable typography. Maintain readable contrast and
  communicate status with text or icons as well as color.
- Handle safe areas, dynamic viewport height, the software keyboard, portrait and landscape, and
  installed PWA mode. Keep the layout usable on desktop and with enlarged text, keyboard navigation
  and screen readers; manage and restore focus when opening and closing sheets.
- Review the main task, navigation, empty/loading/error states and recovery at small phone sizes.
  Check horizontal overflow, unnecessary document scrolling, hidden controls and awkward tap
  targets. Document the app’s screen flow and UX decisions in its rebuild specification.

Use a lowercase slug with underscores for spaces. For an app named `xyz`:

| Concern | Location or value |
| --- | --- |
| App folder | `webapp/xyz/` |
| URL | `/xyz` |
| Blueprint | `xyz` |
| Templates | `webapp/xyz/templates/xyz/` |
| App assets | `webapp/xyz/static/` |
| Tables | Prefix every table with `xyz_` |
| Documentation | `webapp/xyz/xyz.md` |
| Launcher entry | `SubApp` in `webapp/registry.py` |

### 1. Create the blueprint

Create `webapp/xyz/__init__.py`:

```python
from flask import Blueprint, render_template

bp = Blueprint(
    "xyz",
    __name__,
    url_prefix="/xyz",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("xyz/index.html")
```

`strict_slashes=False` serves both `/xyz` and `/xyz/` without a redirect. Put all routes and logic
owned by the app in this package. Add shared dependencies to the single `webapp/requirements.txt`.

### 2. Add the template

Create `webapp/xyz/templates/xyz/index.html`:

```jinja
{% extends "base.html" %}

{% block title %}Xyz{% endblock %}

{% block content %}
<main>
  <section class="hero hero-sub">
    <h1>Xyz</h1>
    <p class="lede">One short sentence describing the app.</p>
  </section>
</main>
{% endblock %}
```

Templates are namespaced to prevent collisions. Reuse `webapp/static/css/style.css` and prefix new
CSS classes with the app slug. Use `{% block head %}` and `{% block scripts %}` for app resources.
Do not add a masthead or an “all applications” link; the launcher owns that chrome.

### 3. Register the blueprint

In `webapp/app.py`:

```python
from xyz import bp as xyz_bp

app.register_blueprint(xyz_bp)
```

Keep the module-level WSGI object named `app`.

### 4. Register the launcher entry

In `webapp/registry.py`, add a `SubApp`:

```python
SubApp(
    name="Xyz",
    description="One short sentence describing the app.",
    url="/xyz",
    tag="In development",       # omit when no tag is needed
    short_name="Xyz",           # optional PWA home-screen label
    theme_color="#4b4ea3",      # optional PWA accent
    owner="owner@example.com",  # responsible Google account
)
```

The registry is the source of truth. The launcher catalog automatically records first-seen dates
and opens, and provides Latest, Popular and search views. Do not add a second app list elsewhere.

### 5. Create a distinctive app icon family

Every app needs a clean, recognizable mark that communicates its purpose. Use one simple pictogram
and a coordinated, high-contrast palette. Avoid generic initials, shared placeholder marks, fine
detail, and text that becomes illegible at favicon size. Preserve user-selected artwork unless the
user asks to replace it; keep the editable source at `webapp/xyz/static/icons/icon.svg` and all app
icon assets inside `webapp/xyz/`.

Generate and use a complete family: `favicon.ico` (16/32/48), `favicon-16.png`, `favicon-32.png`,
`icon-192.png`, `icon-512.png`, `icon-maskable-512.png`, and opaque `apple-touch-icon.png` (180×180).
Keep the important mark within the central mask-safe area (about 40% radius); maskable and Apple
artwork needs a full-bleed opaque background. Make the app's browser favicon, Apple touch icon, and
PWA manifest refer to these app-owned assets. Do not rely on the shared initials generator or leave a
later generic favicon tag overriding the app's icon. If the shared PWA wiring does not serve the
app-owned files yet, update it as part of adding the app rather than adding unused artwork. A later
user-requested icon replacement should update the source and every generated variant without
changing the app's manifest identity or scope.

Verify the actual icon URLs through the app's static route and its manifest; inspect the mark at 16px,
32px, installed-app size, and within maskable/Apple crops. Confirm that direct app pages and launcher
navigation keep the correct app identity.

### 6. Add the rebuild document

Create `webapp/xyz/xyz.md` with the app’s file map, architecture, routes and exact parameters,
status codes, tables, environment variables, capability flags, degradation behaviour and known
gaps. Keep the external documentation mirror identical when the app contract changes.

### 7. Verify the app

Run the checks appropriate to the change:

```powershell
cd webapp
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
python -c "import app; print(app.app)"
python app.py
```

Confirm `/health`, `/`, `/xyz`, and `/xyz/` respond successfully. Confirm the app also renders
without optional credentials and that any app-specific `/config` endpoint reports disabled features
instead of returning a server error.

## Shared platform capabilities

### Start a MasterBuilder worker

This deployment has its own queue at `/masterbuilder`. When asked to start a listener on a new
machine, follow `webapp/masterbuilder/docs/worker.md#from-a-fresh-clone` and
`webapp/masterbuilder/docs/agent.md`. Obtain this deployment's URL and queue token from its owner,
configure the ignored root `.env`, and use a unique pool name per machine. Confirm a current queue
wait with `fleet.py status --json` before reporting that the worker is listening. Cloning alone
does not authorize starting services or processing tasks.
If the queue URL is unknown, ask the user for the domain where the web app is deployed. Use
`https://<domain>/masterbuilder`, verify its `/config` endpoint, and obtain the queue token separately.

Every app can use the shared Flask shell, Google sign-in, PostgreSQL helpers, launcher catalog,
installable PWA support, feedback widget, admin/telemetry hooks, and the health endpoints. These are
platform features, not separate app deployments.

An optional capability must fail independently. Expose an `enabled` or capability-specific flag from
the app’s `/config` endpoint, return a useful empty state when it is unavailable, and catch database
configuration failures (`SQLAlchemyError`, `OSError`, and `RuntimeError`) around optional database
work. Never let a missing credential break the launcher or another app.

### GPT-5.6 Luna

Azure OpenAI text generation through the v1 Responses API. Use it for text features that need a
general model. It has an independent backup deployment.

Configuration is server-side only:

- Primary: `AZURE_OPENAI_LUNA_ENDPOINT`, `AZURE_OPENAI_LUNA_KEY`,
  `AZURE_OPENAI_LUNA_DEPLOYMENT`.
- Backup: `AZURE_OPENAI_LUNA_BACKUP_ENDPOINT`, `AZURE_OPENAI_LUNA_BACKUP_KEY`,
  `AZURE_OPENAI_LUNA_BACKUP_DEPLOYMENT`.

The endpoint already ends in `/openai/v1/responses`. Send an `api-key` header and a body containing
the deployment name in `model` and the request in `input`; do not append a dated API version or a
deployment URL segment. Use the backup only after a service/transport failure and log the failover.

### GPT realtime 2.1 mini

Realtime speech-to-speech through a primary resource and an independent backup resource.

- Primary: `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`,
  `AZURE_OPENAI_REALTIME_DEPLOYMENT`.
- Backup: `AZURE_OPENAI_BACKUP_ENDPOINT`, `AZURE_OPENAI_BACKUP_KEY`,
  `AZURE_OPENAI_BACKUP_REALTIME_DEPLOYMENT`.

Use `webapp/realtime_pool.py` for selection, cooldown and recovery. Calls use the server-side
`/openai/v1/realtime?model={deployment}` WebSocket path. Never send an Azure key to the browser.
The backup must be a different resource from the primary so it is a real failover.

### GPT realtime translate

A dedicated realtime speech-translation deployment used by translation flows. It uses the primary
realtime resource and falls back to general realtime where supported.

- Shared endpoint and key: `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`.
- Deployment: `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT`.
- Optional backup deployment: `AZURE_OPENAI_BACKUP_REALTIME_TRANSLATE_DEPLOYMENT`.

The protocol is `/openai/v1/realtime/translations?model={deployment}` with an `api-key` header and
no dated API version. A resource without the translation deployment must not be tried for this path;
leave the backup translation variable empty unless it is genuinely deployed there.

### Azure AI Speech

Speech recognition, speech translation and neural text-to-speech. It is available through primary and
backup resources and is shared by any app that needs voice.

- Primary: `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`, optional `AZURE_SPEECH_NAME`.
- Backup: `AZURE_SPEECH_BACKUP_KEY`, `AZURE_SPEECH_BACKUP_REGION`, optional
  `AZURE_SPEECH_BACKUP_NAME`.

Use `webapp/speech_pool.py`; do not read a key directly in an app. The browser receives only a
short-lived token and its matching region. Keep each key and region pair together. Authentication
failures receive a longer cooldown; invalid caller requests are not retried on the backup.

## Configuration and secrets

`.env.example` is the complete configuration index. Add every new environment variable there in the
same change that introduces it. Keep secret values blank in the example. Read secrets only on the
server, and expose non-secret status through `/config`.

The deployment workflow packages the contents of `webapp/` from inside that directory and enables
`SCM_DO_BUILD_DURING_DEPLOYMENT=1` so App Service's Oryx build installs the Python requirements.
Keep `requirements.txt` and `app.py` at that package root, keep the WSGI object as `app`, and do not
move app code to the repository root. The production process uses one worker with threads because
in-process realtime state must stay together; do not change that concurrency model without moving
state to a shared backplane first.

## Database rules

Use `db.get_engine()` and SQLAlchemy with the shared PostgreSQL connection. Create tables lazily so a
database outage does not prevent the page from loading. Every app table must start with the app slug
(`xyz_…`). Never hardcode credentials, connection strings or resource identifiers.

## App documentation and code hygiene

Keep app-specific CSS, JavaScript, templates, schemas and documentation inside the app folder.
Update the app rebuild document whenever a route, parameter, status code, table, environment variable,
capability flag or load-bearing constant changes. Do not copy credentials, deployment names tied to a
particular environment, personal account names or cloud resource identifiers into source or docs.
