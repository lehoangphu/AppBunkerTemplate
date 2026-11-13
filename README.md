# AppBunkerTemplate

This repository is a clean starting point for building small Flask apps on the shared AppBunker
platform. The deployment package lives under `webapp/`; shared services such as authentication,
database access, Azure Speech and realtime pools, feedback, telemetry, PWA support, and the admin
surface stay at that level.

MasterBuilder is included as the first product blueprint. It provides the task queue and dashboard
at `/masterbuilder`; its worker fleet reads `MASTERBUILDER_PRODUCTION_URL` from the selected env
file when it needs the deployed queue endpoint. To create another app, follow the complete workflow
in [`AGENTS.md`](AGENTS.md): create `webapp/<app_name>/`, implement a Flask blueprint and namespaced
templates, register it in `webapp/app.py`, and add its `SubApp` metadata to `webapp/registry.py`.
Every app must include distinctive, purpose-specific browser and install icons—not generated initials
or a shared placeholder. Keep app-specific code, icon artwork, tables, and documentation inside the
new app folder.

Worker fleets and OS services are isolated per checkout. Configure `MASTERBUILDER_PRODUCTION_URL`
in the local `.env` before starting a fleet, and set the matching GitHub repository Actions variable
to enable its queue watchdog. Existing configurations that target another queue are rejected.

To connect a worker from a newly cloned machine, follow the
[fresh-clone setup](webapp/masterbuilder/docs/worker.md#from-a-fresh-clone), then the
[worker bootstrap](webapp/masterbuilder/docs/agent.md). You need the deployment's queue URL and
token, plus a locally authenticated coding CLI; cloning does not copy credentials or start services.

The root `AGENTS.md` is part of the template and must remain available to future coding agents.
