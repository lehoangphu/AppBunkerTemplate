# Repository guide for coding agents

Prototype repo containing a Flask web app deployed to Azure App Service.

## Where web app code goes

**All web app code lives under `webapp/` at the repo root. Never place web app source files at the
repo root.**

```
webapp/                   # the main web app — this folder IS the deployment package
  app.py                  # WSGI entry point, exposes the module-level `app` object
  db.py                   # database engine and connection helpers
  registry.py             # list of apps shown on the home page
  requirements.txt        # Python dependencies for the whole web app
  templates/              # shared Jinja templates (`base.html` holds the shared shell)
    index.html            # home page — the app directory
  static/                 # shared CSS and other static assets
    css/style.css
  translator/             # an app — everything it owns lives in here
    __init__.py           # its blueprint and routes
    templates/translator/ # its pages, namespaced by app name
      index.html
    static/               # optional, only for assets unique to this app
.env.example              # template for local settings; `.env` is git-ignored
.github/workflows/        # CI/CD
.gitignore                # repo-wide, stays at root
README.md                 # repo-wide, stays at root
```

- `webapp/` holds **one main web app**. Its entry point is `webapp/app.py`, and its home page is a
  directory of the apps on offer.
- **Every app gets its own folder at `webapp/<app_name>/`, served at `/<app_name>`.** Everything
  the app owns goes inside it: the blueprint, its routes, any logic modules, its templates, and any
  assets unique to it.
- **Never put app-specific files at the `webapp/` root.** That level is reserved for what *every*
  app shares — `app.py`, `db.py`, `registry.py`, `requirements.txt`, `templates/base.html` and
  `static/`. A file like `webapp/translator_client.py` is wrong; it belongs at
  `webapp/translator/client.py`.
- Apps are part of the same main web app and the same deployment — they are not separate services.
- Implement each app as a Flask blueprint and register it in `webapp/app.py`. Add any new
  dependencies to the single `webapp/requirements.txt`.
- Local-only development tooling (`.env`, `.env.example`) stays at the **repo root**, never inside
  `webapp/`, because everything under `webapp/` is deployed to Azure.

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
| Home page entry  | a `SubApp` in `webapp/registry.py`           |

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
Extend the shared shell so every app inherits the same look:

```jinja
{% extends "base.html" %}

{% block title %}Xyz — Prototype{% endblock %}

{% block content %}
<main>
  <nav class="crumb">
    <a href="{{ url_for('index') }}">&larr; All applications</a>
  </nav>

  <section class="hero">
    <p class="eyebrow">Application</p>
    <h1>Xyz</h1>
    <p class="lede">One short sentence on what it does.</p>
  </section>
</main>
{% endblock %}
```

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
    ),
]
```

### Notes

- Keep descriptions to a single short sentence — the layout is deliberately minimal.
- Reuse the shared stylesheet at `webapp/static/css/style.css` so apps stay visually consistent.
  Only add `webapp/<app_name>/static/` for assets genuinely specific to that app, and give the
  blueprint `static_folder="static"` plus a `static_url_path` if you do.
- `base.html` gets `python_version` and `flask_version` from a context processor in `app.py`, so
  app pages never need to pass them.
- Always finish by confirming the app appears on the home page and its route returns 200.

## Deployment constraints — read before restructuring

The contents of `webapp/` are zipped **from inside the folder**, so `app.py` and `requirements.txt`
end up at the root of the deployment package. Azure's Oryx build system requires
`requirements.txt` at the package root, so:

- Do **not** move `app.py` or `requirements.txt` out of `webapp/`, and do not nest them deeper.
- Do **not** change the workflow to zip the repo root — the build would stop installing
  dependencies and the app would fail at startup with an import error.
- Keep the WSGI object in `app.py` named `app`. Oryx auto-detects `app:app`, which is why no
  startup command is configured. Renaming it requires setting an explicit startup command
  (`gunicorn --bind=0.0.0.0 --timeout 600 app:app`).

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
Database for PostgreSQL flexible server `phuprototype-database` in Azure.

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
web app **PhuPrototype** (Linux, Python 3.14) on every push to `main`.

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

## Conventions

- Never commit secrets, publish profiles, or credentials.
- Verify changes before considering them done: install dependencies, confirm `import app` resolves
  the WSGI callable, and exercise the endpoints.
- The app currently exposes `/` (Hello World page) and `/health` (JSON health check). Keep
  `/health` working — it is the quickest way to confirm a deployment succeeded.
