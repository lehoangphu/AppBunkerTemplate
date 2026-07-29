# prototype

Flask web app deployed to the Azure App Service web app **PhuPrototype** (Python 3.14 runtime
stack). The home page is a minimal directory of every app on offer.

## Layout

```
webapp/                 # the Flask application (deployment package root)
  app.py                # WSGI entry point, exposes `app`
  db.py                 # database engine and connection helpers
  registry.py           # apps listed on the home page
  requirements.txt      # Python dependencies
  templates/            # shared Jinja templates
  static/               # shared CSS and other assets
  translator/           # an app, served at /translator
docker-compose.yml      # local Postgres, dev only — never deployed
.env.example            # template for local settings
.github/workflows/      # CI/CD
```

See [AGENTS.md](AGENTS.md) for the conventions coding agents should follow in this repo, including
the pattern for adding a new app.

## Endpoints

| Route         | Description                                                     |
| ------------- | --------------------------------------------------------------- |
| `/`           | Home page listing every app on offer                            |
| `/translator` | Translator app (scaffold — details to be defined)                |
| `/health`     | JSON health check, including the registered app count           |
| `/health/db`  | Database connectivity check — 200 when reachable, 503 otherwise |

## Run locally

Start the database first, then the app:

```powershell
docker compose up -d
Copy-Item .env.example .env

cd webapp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Then browse to <http://localhost:8000>. Set `PORT` to use a different port.

Stop the database with `docker compose down`; add `-v` to also drop its data volume.

## Database

PostgreSQL 18 in both environments — a container locally, and Azure Database for PostgreSQL
flexible server `phuprototype-database` in Azure.

Connection details are always read from the environment, never from source. `webapp/db.py` checks
these in order:

1. `DATABASE_URL` — a standard URL, what `.env` sets for local development
2. `AZURE_POSTGRESQL_CONNECTIONSTRING` — App Service application setting
3. `CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING` — the same value stored as an App Service
   *connection string* of type `Custom`, which is how it is configured today

Azure supplies a `Key=Value;` string rather than a URL, so both shapes are parsed, and `sslmode`
defaults to `require` for the Azure server.

Use the engine from application code like this:

```python
from sqlalchemy import text

import db

with db.get_engine().connect() as connection:
    rows = connection.execute(text("select 1")).all()
```

## Deploy to Azure App Service

Only the contents of `webapp/` are deployed, so `app.py` and `requirements.txt` sit at the root of
the deployment package where Oryx expects them. The app exposes a module-level WSGI object named
`app` in `app.py`, which is the layout Azure's Oryx build system auto-detects, so no startup command
is required. If you ever need to set one explicitly (App Service → Configuration → General settings
→ Startup Command), use:

```
gunicorn --bind=0.0.0.0 --timeout 600 app:app
```

Deploy manually with:

```powershell
cd webapp
az webapp up --name PhuPrototype --runtime "PYTHON:3.14"
```

### GitHub Actions

`.github/workflows/azure-webapps-python.yml` builds `webapp/` and deploys it on every push to
`main`. It authenticates to Azure with **OIDC federated credentials**, so no publishing passwords or
publish profiles are stored in the repo, and SCM basic authentication stays disabled on the web app.

The following are already configured:

- An Entra app registration with federated credentials trusting
  `repo:lehoangphu/prototype` (the `Production` environment and the `main` branch)
- The `Website Contributor` role granted to that identity, scoped to the `PhuPrototype` web app only
- Repo secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, and `AZURE_SUBSCRIPTION_ID` (identifiers, not
  credentials)
- The app setting `SCM_DO_BUILD_DURING_DEPLOYMENT=true`, so App Service runs the Oryx build and
  installs `requirements.txt` during deployment