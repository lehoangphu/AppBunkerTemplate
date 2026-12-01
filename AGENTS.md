# Repository guide for coding agents

AppBunkerTemplate is a Flask application deployed from `webapp/`, with thin native shells under `mobileapp/`. Preserve the existing app architecture and production behavior.

This root guide is the canonical contract for Codex, GitHub Copilot and Antigravity. Their tool-specific instruction entry points should remain short pointers to this file.

## Rules for every task

- Keep web application code and app-specific assets inside `webapp/<app>/`; keep native wrappers in their existing `mobileapp/<app>/` folders.
- Give every new app a distinctive, simple icon representing its purpose, with browser favicon, Apple touch and installable PWA variants. Keep its editable source inside the app, support later user-requested replacement, and follow the [app icon standard](docs/engineering/platform-ui.md#distinctive-app-icons).
- Build and verify every web app with a mobile-first phone UX. Follow the [phone UX standard](docs/engineering/platform-ui.md#phone-ux-standard-for-all-future-apps):
  - The app owns the full viewport without document scroll leaks (`body:has(.app-root) .shell { width: 100%; max-width: none; padding: 0; margin: 0; height: 100dvh; min-height: 0; display: flex; flex-direction: column; }` and `body:has(.app-root) { overflow: hidden; background: ...; }`).
  - Suppress default fixed outer chrome (`{% block auth_chrome %}{% endblock %}`, `{% block site_footer %}{% endblock %}`) whenever it overlays or collides with the app UI; integrate account/sign-in and privacy links seamlessly inside header pills, sheets, or settings views.
  - Ensure zero horizontal overflow: never allow unconstrained rows, wide tab bars, or fixed-width containers to exceed mobile viewports (375px–430px). Use thumb-reachable bottom navigation or compact adaptive controls.
  - Minimize vertical scrolling: keep primary controls within the visible `100dvh` viewport; bound scrolling to dedicated scrollable containers (`overflow-y: auto; -webkit-overflow-scrolling: touch;`).
  - Design for touch: touch targets must be ≥44×44px, text inputs must be ≥16px (to prevent iOS auto-zoom), and safe areas (`--safe-top`, `--safe-bottom`) must be respected.
  - Always validate the UI layout on mobile viewports (375px–430px wide) before shipping.
- Prefix application-owned database tables with the app name and use the existing shared database helpers.
- Preserve unrelated user changes. Inspect the working tree before editing and never reset, clean, or overwrite work you did not create.
- Resolve Azure resources from this deployment’s server-side configuration. Never inherit a source checkout’s subscription, resource group, endpoint, or credentials.
- Before provisioning an LLM deployment, check existing deployments on the configured provider resources, including primary and backup resources. Reuse an existing deployment that supports the required model and API. Create a new deployment only when no compatible existing deployment can be used.
- Keep secrets in the ignored repository-root `.env` or the configured credential store. Never commit secrets or place local-only credentials under the deployed `webapp/` package.
- When app behavior changes, update its rebuild specification and the configured machine-wide docs mirror as required by the host guide.
- Validate the affected behavior with the narrowest relevant checks, then run repository CI checks required for shipping. Report what was tested and any unverified live behavior.
- Use direct Azure CLI deployment for production shipping. Run `ship.py ship --deployment direct` with an Azure login that can access this template’s configured App Service and `APPBUNKER_VALIDATION_PYTHON` pointing to a Python environment with `webapp/requirements.txt` installed. See [deployment](docs/engineering/deployment.md#direct-deployment-from-github-main). Direct deployment is available when Actions billing blocks the existing workflow; do not change the workflow merely to sync these apps. Recognize when a GitHub Action fails because it has run out of credits (billing limit reached or runner minutes exhausted); in that event, perform the deployment manually from GitHub directly to the Azure Web App (via `ship.py ship --deployment direct` or `scripts/deploy_azure.py`), bypassing the GitHub Action so deployment is not blocked.
- When a task ships through MasterBuilder, copy the exact `pullRequest`, `mergeCommit`, `deploymentUrl` and `liveUrl` values printed by `ship.py ship` into the final JSON result. Do not construct a live route by appending or repeating path segments; the worker persists and independently verifies the helper's canonical evidence.
- Treat purely analytical or question-only requests as read-only. When asked to fix, modify, implement, or update code or documentation, always complete the full shipping cycle without waiting for separate confirmation: run validation checks, push a task branch, open a pull request, and ship/merge to main. Always execute shipping helpers (`ship.py ship`) synchronously to completion within the turn; never launch them into the background or exit the turn with interim progress updates. In headless worker execution, the final turn response must strictly be the JSON result object adhering to `result.schema.json`.

## Read the relevant guide

- All future apps must follow the source project’s native phone UX pattern: feel like a native phone app, minimize scrolling through focused screens and tabs, use large touch controls, and use a polished, coordinated color palette. Follow the [phone UX standard](docs/engineering/platform-ui.md#phone-ux-standard-for-all-future-apps).

- New or changed app, templates, registry, or repository layout: [app development](docs/engineering/app-development.md).
- Launcher, shared UI, authentication, admin, PWA, or telemetry: [platform UI](docs/engineering/platform-ui.md).
- Schema, SQL, database connections, or persistence: [database](docs/engineering/database.md).
- Azure packaging, startup, deployment workflow, or local app setup: [deployment](docs/engineering/deployment.md).
- `.env`, host paths, or docs mirror: [host configuration](docs/engineering/host-configuration.md).
- Model APIs or realtime AI: [AI services](docs/engineering/services/ai.md). Email, speech, maps, credentials, or media storage: [platform integrations](docs/engineering/services/platform-integrations.md).
- For image generation in new apps, prefer `gpt-image-2.5-flare`; see the AI services guide for its endpoint and environment variables.
- MasterBuilder task execution or worker protocol: [operator guide](webapp/masterbuilder/docs/worker.md), [one-task contract](webapp/masterbuilder/docs/execute.md), and [MasterBuilder rebuild specification](webapp/masterbuilder/masterbuilder.md).

## Deployment isolation

This template has its own launcher registry, queue, database configuration and Azure App Service.
Set `MASTERBUILDER_PRODUCTION_URL` for this deployment and use a unique worker pool per machine.
Starting a server does not authorize starting a worker or processing queued tasks. Follow the
worker guide for setup and confirm a current queue wait before reporting a listener active.
Keep `.env` at the repository root; never copy credentials from the source checkout.
