# Repository guide for coding agents

Prototype repo containing a Flask web app deployed to Azure App Service.

## Where web app code goes

**All web app code lives under `webapp/` at the repo root. Never place web app source files at the
repo root.**

```
webapp/                   # the main web app — this folder IS the deployment package
  app.py                  # WSGI entry point, exposes the module-level `app` object
  registry.py             # list of sub-apps shown on the home page
  requirements.txt        # Python dependencies for the whole web app
  templates/              # Jinja templates (`base.html` holds the shared shell)
  static/                 # CSS and other static assets
  <sub_app_name>/         # sub-apps providing specific functionality
.github/workflows/        # CI/CD
.gitignore                # repo-wide, stays at root
README.md                 # repo-wide, stays at root
```

- `webapp/` holds **one main web app**. Its entry point is `webapp/app.py`.
- A piece of functionality that warrants its own module gets a **sub-app folder** at
  `webapp/<sub_app_name>/`. Sub-apps belong to the same main web app — they are not separate
  deployments.
- Implement sub-apps as Flask blueprints and register them in `webapp/app.py`. Add any new
  dependencies to the single `webapp/requirements.txt`.

## Listing a sub-app on the home page

The home page renders whatever is in `SUB_APPS` in `webapp/registry.py`. It is empty by design
until the first sub-app ships, and the page shows an empty state in that case. After adding a
sub-app, append an entry so it appears:

```python
SUB_APPS: list[SubApp] = [
    SubApp(
        name="Example",
        description="One short sentence on what it does.",
        url="/example",
        tag="Utility",  # optional
    ),
]
```

Keep descriptions to a single short sentence — the layout is deliberately minimal.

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
