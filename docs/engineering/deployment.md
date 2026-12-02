# Template deployment

The deployable package is the contents of `webapp/`, with `app.py`, `requirements.txt` and the
module-level WSGI `app` at its root. Keep the current single-worker threaded startup and Oryx
build automation. This template's GitHub Actions workflow remains available.

## Direct deployment from GitHub main

Use `scripts/deploy_azure.py --repo . --python /absolute/path/to/python` to validate a fresh
`origin/main` snapshot and deploy using Azure CLI authentication. It never deploys uncommitted
files. Set `AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, and `AZURE_WEBAPP_NAME` for this
instance. The default app name is AppBunkerTemplate. Credentials are not copied or changed.
The helper checks existing Oryx, single-worker startup and WebSocket settings, packages the app,
records deployment evidence in GitHub, and verifies the exact revision at the App Service hostname.
If the CLI ZIP operation fails, it retries through Kudu using the existing Entra bearer token;
basic authentication stays disabled. It does not provision resources or install source-project scheduled jobs.

MasterBuilder shipping uses `webapp/masterbuilder/worker/ship.py ship --deployment direct`.
Set `APPBUNKER_VALIDATION_PYTHON` to an environment with the shared requirements installed and
`MASTERBUILDER_PRODUCTION_URL` to this instance’s queue URL. It merges the task PR, deploys main,
and returns verified canonical evidence. Never point a copied worker at the source queue.
