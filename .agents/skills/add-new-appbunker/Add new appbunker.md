---
name: add-new-appbunker
description: Provision and deploy a new AppBunker instance on Azure and GitHub. Use whenever the user asks to create, duplicate, provision, or add a new AppBunker webapp (e.g. given a name like "AppBunkerPeter" or "AppBunkerXYZ"). Creates the GitHub repository from template repo AppBunkerTemplate, registers it in AppBunkerTemplate for automatic AGENTS.md push sync, creates the Azure Web App under plan <app-service-plan>, creates a matching PostgreSQL database on <database-server>, configures connection strings, copies environment variables from the reference webapp, configures GitHub Actions OIDC deployment, and verifies the live webapp.
---

# Add New AppBunker Instance Runbook

This skill provisions a complete, independent AppBunker instance from the **`AppBunkerTemplate`** template repository (`lehoangphu/AppBunkerTemplate`), deployed to Azure App Service with its own PostgreSQL database, cloned environment variables, and automated GitHub Actions CI/CD.

It also registers the new repository in `AppBunkerTemplate/.github/sync-targets.json` so updates to `AGENTS.md` in `AppBunkerTemplate` are automatically pushed to this instance.

## Inputs & Naming Conventions

Given a new AppBunker name (e.g. `<NewAppName>`, such as `AppBunkerPeter`):

| Variable | Value / Formula | Example |
|---|---|---|
| `APP_NAME` | Given name | `AppBunkerPeter` |
| `TEMPLATE_REPO` | `lehoangphu/AppBunkerTemplate` | `lehoangphu/AppBunkerTemplate` |
| `GH_REPO` | `lehoangphu/<APP_NAME>` | `lehoangphu/AppBunkerPeter` |
| `DB_NAME` | `<lower_case_app_name>database` | `appbunkerpeterdatabase` |
| `RESOURCE_GROUP` | `<resource-group>` | `<resource-group>` |
| `LOCATION` | `westus3` | `westus3` |
| `APP_SERVICE_PLAN` | `<app-service-plan>` | `<app-service-plan>` |
| `DB_SERVER` | `<database-server>` | `<database-server>` |
| `DB_USER` | `<database-user>` | `<database-user>` |
| `DB_PASS` | `<database-password>` | `<database-password>` |
| `REF_APP` | `AppBunkerTemplate` | `AppBunkerTemplate` |
| `MANAGED_IDENTITY` | `<APP_NAME>-identity` | `AppBunkerPeter-identity` |

---

## Step 1: Create GitHub Repository & Register for Auto-Sync

1. **Verify GitHub CLI authentication**:
   ```powershell
   gh auth status
   ```

2. **Create the private repository from `AppBunkerTemplate`**:
   ```powershell
   gh repo create "lehoangphu/$APP_NAME" --template "lehoangphu/AppBunkerTemplate" --private
   ```

3. **Clone locally to dedicated folder** (e.g. `Q:\g\Agent\AntiGravity\<APP_NAME>`):
   ```powershell
   git clone "https://github.com/lehoangphu/$APP_NAME.git" "Q:\g\Agent\AntiGravity\$APP_NAME"
   ```

4. **Register in `AppBunkerTemplate/.github/sync-targets.json` for automated `AGENTS.md` sync**:
   Ensure the new repository receives continuous updates whenever `AGENTS.md` is updated in `AppBunkerTemplate`:
   ```powershell
   $templateDir = "Q:\g\Agent\AntiGravity\AppBunkerTemplate"
   if (-not (Test-Path -LiteralPath $templateDir)) {
       git clone "https://github.com/lehoangphu/AppBunkerTemplate.git" $templateDir
   }
   git -C $templateDir pull origin main

   $targetsFile = Join-Path $templateDir ".github\sync-targets.json"
   $targets = Get-Content -Raw -LiteralPath $targetsFile | ConvertFrom-Json
   $repoFullName = "lehoangphu/$APP_NAME"

   if ($targets -notcontains $repoFullName) {
       $targets += $repoFullName
       $targets | ConvertTo-Json | Set-Content -LiteralPath $targetsFile -Encoding UTF8
       git -C $templateDir add .github/sync-targets.json
       git -C $templateDir commit -m "Register $repoFullName for automated AGENTS.md sync"
       git -C $templateDir push origin main
   }
   ```

---

## Step 2: Provision Azure PostgreSQL Database

1. **Create the new database on the flexible server**:
   ```powershell
   az postgres flexible-server db create `
     --resource-group <resource-group> `
     --server-name <database-server> `
     --database-name $DB_NAME
   ```

2. **Formulate the connection string**:
   ```text
   Server=<database-server>.postgres.database.azure.com;Database=<DB_NAME>;Port=5432;User Id=<database-user>;Password=<database-password>
   ```

---

## Step 3: Create and Configure Azure Web App

1. **Create the Linux App Service web app**:
   ```powershell
   az webapp create `
     --name $APP_NAME `
     --plan <app-service-plan> `
     --resource-group <resource-group> `
     --runtime "PYTHON:3.14"
   ```

2. **Configure runtime settings**:
   - Gunicorn startup command: `gunicorn --bind=0.0.0.0 --timeout 600 --workers 1 --threads 32 --access-logfile '-' --error-logfile '-' app:app`
   - Always On: `true`
   - FTPS state: `FtpsOnly`
   - Min TLS version: `1.2`
   - Health check path: `/health`

   ```powershell
   az webapp config set `
     --resource-group <resource-group> `
     --name $APP_NAME `
     --always-on true `
     --ftps-state FtpsOnly `
     --min-tls-version 1.2 `
     --startup-file "gunicorn --bind=0.0.0.0 --timeout 600 --workers 1 --threads 32 --access-logfile '-' --error-logfile '-' app:app" `
     --generic-configurations '{\"healthCheckPath\":\"/health\"}'
   ```

3. **Set the database connection string** (type `Custom`):
   ```powershell
   if (-not $env:APPBUNKER_DB_USER -or -not $env:APPBUNKER_DB_PASSWORD) {
       throw "Load APPBUNKER_DB_USER and APPBUNKER_DB_PASSWORD from your credential store first."
   }
   $connStr = "Server=<database-server>.postgres.database.azure.com;Database=$DB_NAME;Port=5432;User Id=$env:APPBUNKER_DB_USER;Password=$env:APPBUNKER_DB_PASSWORD"
   az webapp config connection-string set `
     --resource-group <resource-group> `
     --name $APP_NAME `
     --connection-string-type Custom `
     --settings "AZURE_POSTGRESQL_CONNECTIONSTRING=$connStr"
   ```

---

## Step 4: Copy Application Settings & Secrets

1. **Export settings from the reference web app (`AppBunkerTemplate`) and apply to `<APP_NAME>`**:
   Run a short Python script to fetch settings, sanitize database references, and apply them:
   ```python
   import json, subprocess

   raw = subprocess.check_output(
       ["az.cmd", "webapp", "config", "appsettings", "list", "--resource-group", "<resource-group>", "--name", "AppBunkerTemplate", "--output", "json"],
       text=True
   )
   settings = json.loads(raw)

   payload = []
   for s in settings:
       name = s["name"]
       val = s["value"]
       if name in {"DATABASE_URL", "AZURE_POSTGRESQL_CONNECTIONSTRING", "CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING"}:
           continue
       payload.append({"name": name, "value": val, "slotSetting": False})

   with open("temp_settings.json", "w", encoding="utf-8") as f:
       json.dump(payload, f)

   subprocess.run(
       ["az.cmd", "webapp", "config", "appsettings", "set", "--resource-group", "<resource-group>", "--name", target_app_name, "--settings", "@temp_settings.json"],
       check=True
   )
   ```
2. Delete `temp_settings.json` immediately afterwards.

---

## Step 5: Configure GitHub Actions CI/CD (OIDC)

1. **Create User-Assigned Managed Identity**:
   ```powershell
   $identityJson = az identity create --name "$APP_NAME-identity" --resource-group <resource-group> --location westus3 --output json | ConvertFrom-Json
   $clientId = $identityJson.clientId
   $principalId = $identityJson.principalId
   $tenantId = $identityJson.tenantId
   ```

2. **Assign `Website Contributor` Role on the Web App**:
   ```powershell
   $subId = (az account show --query id -o tsv)
   $scope = "/subscriptions/$subId/resourceGroups/<resource-group>/providers/Microsoft.Web/sites/$APP_NAME"

   az role assignment create `
     --assignee-object-id $principalId `
     --assignee-principal-type ServicePrincipal `
     --role "Website Contributor" `
     --scope $scope
   ```

3. **Create Federated Identity Credential**:
   > [!IMPORTANT]
   > In Microsoft Entra tenants with GitHub account ID mapping enabled, GitHub Actions presents assertions formatted with user/repo IDs:
   > `repo:<username>@<userId>/<repo>@<repoId>:ref:refs/heads/main`
   > Always query GitHub API for exact user and repo IDs to construct the subject!

   ```powershell
   $userId = (gh api user --jq .id)
   $repoId = (gh api "repos/lehoangphu/$APP_NAME" --jq .id)
   $subjectWithIds = "repo:lehoangphu@${userId}/${APP_NAME}@${repoId}:ref:refs/heads/main"
   $subjectStd = "repo:lehoangphu/${APP_NAME}:ref:refs/heads/main"

   # Create primary credential with account IDs
   az identity federated-credential create `
     --name "gh-actions-main" `
     --identity-name "$APP_NAME-identity" `
     --resource-group <resource-group> `
     --issuer "https://token.actions.githubusercontent.com" `
     --subject $subjectWithIds `
     --audiences "api://AzureADTokenExchange"

   # Also add standard subject
   az identity federated-credential create `
     --name "gh-actions-main-std" `
     --identity-name "$APP_NAME-identity" `
     --resource-group <resource-group> `
     --issuer "https://token.actions.githubusercontent.com" `
     --subject $subjectStd `
     --audiences "api://AzureADTokenExchange"
   ```

4. **Set GitHub Repository Secrets**:
   ```powershell
   gh secret set AZURE_CLIENT_ID --repo "lehoangphu/$APP_NAME" --body $clientId
   gh secret set AZURE_TENANT_ID --repo "lehoangphu/$APP_NAME" --body $tenantId
   gh secret set AZURE_SUBSCRIPTION_ID --repo "lehoangphu/$APP_NAME" --body $subId
   gh secret set AZUREAPPSERVICE_CLIENTID_C65754D2B5C44A8BAEE1A31C8160CFD7 --repo "lehoangphu/$APP_NAME" --body $clientId
   gh secret set AZUREAPPSERVICE_TENANTID_C8CA25C98C274CFD9F2E204D62152F7E --repo "lehoangphu/$APP_NAME" --body $tenantId
   gh secret set AZUREAPPSERVICE_SUBSCRIPTIONID_D306781841A646C2BA261B433F041BAE --repo "lehoangphu/$APP_NAME" --body $subId
   ```

5. **Update `.github/workflows/azure-webapps-python.yml` in the cloned repo**:
   - Change `name` to: `Build and deploy Python app to Azure Web App - <APP_NAME>`
   - Change `AZURE_WEBAPP_NAME` to: `<APP_NAME>`
   - Remove `CUSTOM_URL: https://appbunker.org` and `warm "$CUSTOM_URL/"` line so warmup tests only the new app URL.
   - Commit and push to `main`:
     ```powershell
     git add .github/workflows/azure-webapps-python.yml
     git commit -m "Configure GitHub Actions deployment for $APP_NAME"
     git push origin main
     ```

6. **Register Source Control Link in Azure**:
   ```powershell
   az webapp deployment source config `
     --name $APP_NAME `
     --resource-group <resource-group> `
     --repo-url "https://github.com/lehoangphu/$APP_NAME" `
     --branch main `
     --manual-integration
   ```

---

## Step 6: Verify Deployment and Hand Over URL

1. **Monitor the GitHub Actions run**:
   ```powershell
   gh run list --repo "lehoangphu/$APP_NAME"
   gh run watch --repo "lehoangphu/$APP_NAME"
   ```

2. **Verify live endpoints**:
   ```powershell
   $appUrl = "https://$($APP_NAME.ToLower()).azurewebsites.net"
   curl.exe -i -L "$appUrl/health"
   curl.exe -I -L "$appUrl/"
   ```
   Ensure `/health` returns `200 OK` with `{"status": "ok", "database": "configured"}`.

3. **Deliver URL**:
   Provide `https://<APP_NAME.ToLower()>.azurewebsites.net/` to the user for testing.
