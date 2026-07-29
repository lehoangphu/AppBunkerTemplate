# prototype

Hello World web app built with [Flask](https://flask.palletsprojects.com/), deployed to the
Azure App Service web app **PhuPrototype** (Python 3.14 runtime stack).

## Endpoints

| Route     | Description                                     |
| --------- | ----------------------------------------------- |
| `/`       | Hello World page with Python and Flask versions |
| `/health` | JSON health check                               |

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Then browse to <http://localhost:8000>. Set `PORT` to use a different port.

## Deploy to Azure App Service

The app exposes a module-level WSGI object named `app` in `app.py`, which is the layout Azure's
Oryx build system auto-detects, so no startup command is required. If you ever need to set one
explicitly (App Service → Configuration → General settings → Startup Command), use:

```
gunicorn --bind=0.0.0.0 --timeout 600 app:app
```

Deploy the repo with either of these:

```powershell
# Zip deploy with Oryx remote build
az webapp up --name PhuPrototype --runtime "PYTHON:3.14"

# Or configure GitHub deployment from the Azure portal (Deployment Center)
```

### GitHub Actions

`.github/workflows/azure-webapps-python.yml` builds and deploys on every push to `main`. It
authenticates to Azure with **OIDC federated credentials**, so no publishing passwords or publish
profiles are stored in the repo, and SCM basic authentication stays disabled on the web app.

The following are already configured:

- An Entra app registration with federated credentials trusting
  `repo:lehoangphu/prototype` (the `Production` environment and the `main` branch)
- The `Website Contributor` role granted to that identity, scoped to the `PhuPrototype` web app only
- Repo secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, and `AZURE_SUBSCRIPTION_ID` (identifiers, not
  credentials)
- The app setting `SCM_DO_BUILD_DURING_DEPLOYMENT=true`, so App Service runs the Oryx build and
  installs `requirements.txt` during deployment