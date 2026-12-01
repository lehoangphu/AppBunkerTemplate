# Repository instruction extraction inventory

The detailed requirements formerly loaded together from the root `AGENTS.md` are preserved in topic guides below. Read only the guide needed for the task. The root file keeps cross-cutting requirements and this map.

| Former section | New location |
| --- | --- |
| ## Where web app code goes | `docs/engineering/app-development.md` |
| ## Adding a new app | `docs/engineering/app-development.md` |
| ### 1. Create the blueprint — `webapp/xyz/__init__.py` | `docs/engineering/app-development.md` |
| ### 2. Add the page — `webapp/xyz/templates/xyz/index.html` | `docs/engineering/app-development.md` |
| ### 3. Register the blueprint in `webapp/app.py` | `docs/engineering/app-development.md` |
| ### 4. Add the home page entry in `webapp/registry.py` | `docs/engineering/app-development.md` |
| ### 5. Document it — `webapp/xyz/xyz.md` | `docs/engineering/app-development.md` |
| ### Notes | `docs/engineering/app-development.md` |
| ## The home launcher and app catalog | `docs/engineering/platform-ui.md` |
| ### Isolation via iframe framing | `docs/engineering/platform-ui.md` |
| ### DB-backed catalog — `webapp/catalog.py` | `docs/engineering/platform-ui.md` |
| ## Progressive Web App support | `docs/engineering/platform-ui.md` |
| ### How it fits together | `docs/engineering/platform-ui.md` |
| ### The service worker is deliberately minimal (safe for realtime apps) | `docs/engineering/platform-ui.md` |
| #### An app can opt individual boot assets in — nothing is cached behind its back | `docs/engineering/platform-ui.md` |
| #### Caching that stylesheet is not enough — a render-blocking `<link>` blocks the loading screen too | `docs/engineering/platform-ui.md` |
| ## Distinctive app icons | `docs/engineering/platform-ui.md` |
| ### iOS specifics (the reason this exists) | `docs/engineering/platform-ui.md` |
| ## Search engines and scrapers — the whole site is `noindex` | `docs/engineering/platform-ui.md` |
| ### `Disallow: /` does not deindex anything — this is the whole design | `docs/engineering/platform-ui.md` |
| ### Two things are never refused, and both are load-bearing | `docs/engineering/platform-ui.md` |
| ### What is deliberately *not* on the deny list | `docs/engineering/platform-ui.md` |
| ## Platform sign-in — Google OAuth shared across every app | `docs/engineering/platform-ui.md` |
| ## The admin console — one platform role, separate from every app's own | `docs/engineering/platform-ui.md` |
| ### Telemetry — declared centrally, never scattered through the apps | `docs/engineering/platform-ui.md` |
| ## Deployment constraints — read before restructuring | `docs/engineering/deployment.md` |
| ## Local development | `docs/engineering/deployment.md` |
| ## Database | `docs/engineering/database.md` |
| ### Every app prefixes its tables with the app name | `docs/engineering/database.md` |
| ## CI/CD and Azure | `docs/engineering/deployment.md` |
| ### Custom domain and TLS | `docs/engineering/deployment.md` |
| ## The golden env file | `docs/engineering/host-configuration.md` |
| ### The docs mirror lives beside it | `docs/engineering/host-configuration.md` |
| ## Conventions | `docs/engineering/app-development.md` |
| ## Available Azure services and AI models | `docs/engineering/services/ai.md` |
| ### Second Brain cloud prerequisites | `docs/engineering/services/ai.md` |
| ### AI models | `docs/engineering/services/ai.md` |
| #### Calling the realtime models — findings, do not re-probe | `docs/engineering/services/ai.md` |
| ##### Realtime runs on a pool, not an endpoint — `webapp/realtime_pool.py` | `docs/engineering/services/ai.md` |
| ##### The primary realtime resource is currently dead | `docs/engineering/services/ai.md` |
| #### `gpt-realtime-translate` — a different path and a different protocol | `docs/engineering/services/ai.md` |
| ##### Streaming it continuously — simultaneous interpretation | `docs/engineering/services/ai.md` |
| ##### Live meeting rooms — one hub, N participants | `docs/engineering/services/ai.md` |
| #### The v1 Responses API models | `docs/engineering/services/ai.md` |
| #### Calling DeepSeek-V4-Flash — findings, do not re-probe | `docs/engineering/services/ai.md` |
| ##### It stalls silently under load, and never returns 429 — this is the thing to design around | `docs/engineering/services/ai.md` |
| #### Calling grok-4.3 — reasoning text, findings, do not re-probe | `docs/engineering/services/ai.md` |
| ##### It always reasons, and `max_tokens` does not bound what you pay for | `docs/engineering/services/ai.md` |
| #### Calling FLUX.2-pro — image generation, findings, do not re-probe | `docs/engineering/services/ai.md` |
| #### Calling MAI-Image-2.5-Flash — image generation, findings, do not re-probe | `docs/engineering/services/ai.md` |
| ### Platform services | `docs/engineering/services/ai.md` |
| #### Speech runs on a pool too — `webapp/speech_pool.py` | `docs/engineering/services/ai.md` |
| #### ACS runs on a pool, not a connection string — `webapp/acs_pool.py` | `docs/engineering/services/ai.md` |
| ##### An ACS identity is scoped to the resource that minted it — failover is not a key swap | `docs/engineering/services/ai.md` |
| ##### Email: the connection string and the sender are one unit | `docs/engineering/services/ai.md` |
| ##### An accepted email is not a delivered one, and that used to be unobservable | `docs/engineering/services/ai.md` |
| ##### Why this exists: both primaries were already dead | `docs/engineering/services/ai.md` |
| ### Mapping, routing and navigation — HERE, not Google | `docs/engineering/services/ai.md` |
| ## Third-party service credentials | `docs/engineering/services/platform-integrations.md` |
| ## Feedback media storage | `docs/engineering/services/platform-integrations.md` |
\n