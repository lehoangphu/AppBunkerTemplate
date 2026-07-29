# Repository guide for coding agents

Prototype repo containing a Flask web app deployed to Azure App Service.

## Where web app code goes

**All web app code lives under `webapp/` at the repo root. Never place web app source files at the
repo root.**

```
webapp/                   # the main web app — this folder IS the deployment package
  app.py                  # WSGI entry point, exposes the module-level `app` object
  registry.py             # list of apps shown on the home page
  requirements.txt        # Python dependencies for the whole web app
  templates/              # shared Jinja templates (`base.html` holds the shared shell)
    index.html            # home page — the app directory
  static/                 # shared CSS and other static assets
    css/style.css
  translator/             # an app (see the pattern below)
    __init__.py
    templates/translator/index.html
.github/workflows/        # CI/CD
.gitignore                # repo-wide, stays at root
README.md                 # repo-wide, stays at root
```

- `webapp/` holds **one main web app**. Its entry point is `webapp/app.py`, and its home page is a
  directory of the apps on offer.
- Each app lives in its own folder at `webapp/<app_name>/` and is served at `/<app_name>`. Apps
  belong to the same main web app — they are not separate deployments.
- Implement each app as a Flask blueprint and register it in `webapp/app.py`. Add any new
  dependencies to the single `webapp/requirements.txt`.

## Adding a new app

When asked to "create a new webapp `xyz`", follow this pattern exactly. Everything is derived from
the app name, lowercased with underscores for spaces (`xyz`):

| Thing            | Value                                        |
| ---------------- | -------------------------------------------- |
| Folder           | `webapp/xyz/`                                |
| URL path         | `/xyz`                                       |
| Blueprint name   | `xyz`                                        |
| Templates        | `webapp/xyz/templates/xyz/index.html`        |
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

```powershell
cd webapp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Serves on <http://localhost:8000>; override with the `PORT` environment variable.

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
