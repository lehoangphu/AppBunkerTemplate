# prototype

Flask web app deployed to the Azure App Service web app **AppBunker2** (Python 3.14 runtime
stack). The home page is a minimal directory of every app on offer.

Live at **<https://appbunker.org>**.

## Layout

```
webapp/                 # the Flask application (deployment package root)
  app.py                # WSGI entry point, exposes `app`
  db.py                 # database engine and connection helpers
  registry.py           # apps listed on the home page
  requirements.txt      # Python dependencies
  templates/            # shared Jinja templates
  static/               # shared CSS and other assets
  translatordemo/       # an app — self-contained, served at /translatordemo
    languages.py        #   the language table
    speech.py           #   Azure Speech config and token minting
    schema.py           #   its own translatordemo_* tables
    store.py            #   ephemeral relay storage
    api.py              #   its JSON endpoints
    static/             #   its own CSS and JS
    templates/          #   its pages
  vietnamese/           # the Vietnamese-first translator, served at /vietnamese
.env.example            # template for local settings
.github/workflows/      # CI/CD
```

See [AGENTS.md](AGENTS.md) for the conventions coding agents should follow in this repo, including
the pattern for adding a new app.

## Endpoints

| Route              | Description                                                     |
| ------------------ | --------------------------------------------------------------- |
| `/`                | Home page listing every app on offer                            |
| `/robots.txt`      | Crawler policy — see `SEARCH_INDEXING` in `.env.example`        |
| `/translatordemo`  | TranslatorDemo — live speech translation, two engines, two modes |
| `/vietnamese`      | Translator for Vietnamese — GPT realtime only, bilingual UI     |
| `/health`          | JSON health check, including the registered app count           |
| `/health/db`       | Database connectivity check — 200 when reachable, 503 otherwise |

## TranslatorDemo

Live speech translation, in two flavours, each usable two ways.

|                 | **In person** (one device, two people) | **Online meeting** (many devices) |
| --------------- | -------------------------------------- | --------------------------------- |
| **Azure Speech** | Two languages, one microphone. Speech detects which of the two is being spoken and replies in the other. | A shared room. Each person picks one language and hears everyone in it. |
| **GPT realtime** | The model listens and answers in the target language, in its own voice. Needs no Speech credentials at all. | The model translates for every language in the room; playback uses Azure neural voices. |

Pick an engine and a mode with the tabs at the top of the page. The two engines write to the
same room, so a meeting can mix them — one participant on Speech and another on GPT still hear
each other.

**Rooms.** Meeting mode is scoped by a room code, so several meetings can run at once. Codes fold
to a canonical key (`Team 42`, `TEAM--42` and `team_42` are all `team-42`), and the page offers a
share link. Omitting the code lands you in `main`.

### How each mode moves audio

- **Azure Speech (both modes)** — no audio ever crosses the server. Each browser recognises its
  own microphone with the Speech SDK and, in meeting mode, POSTs only text; every listener
  synthesises locally.
- **GPT in person** — the browser captures one utterance as PCM and POSTs it; the server runs the
  realtime model and returns the translated speech as WAV. The model does the whole job, so this
  mode works even when `AZURE_SPEECH_KEY` is unset.
- **GPT meeting** — same capture and POST, but the server returns *text* for every language in the
  room and playback uses Azure neural voices. Synthesising N languages server-side per utterance
  would be slow and costly; this keeps the fan-out cheap.

Other behaviour:

- **Live captions** appear as people speak, then settle into the transcript when a sentence
  finishes. GPT captions show as pending until the model answers.
- **Voice matching** — the speaker's voice gender and pitch travel with the text, so each listener
  hears a similar-sounding voice in their own language. `Auto` estimates it from the microphone.
- **Ephemeral by design.** Utterances live 30s, presence 12s, live captions 6s. Rows are pruned
  opportunistically on write, so there is no cron job and nothing to clean up.
- Capture pauses while translated audio plays, so the microphone does not hear the translation.

Eight languages ship today (English, Vietnamese, Spanish, French, Chinese, Japanese, Korean,
German). Adding one is a single row in `webapp/translatordemo/languages.py`.

The microphone requires a **secure context** — `localhost` or HTTPS.

### Configuration

Set these in the repo-root `.env` locally, and as App Service app settings in Azure:

```
AZURE_SPEECH_KEY=<key>
AZURE_SPEECH_REGION=centralus

# Optional second Speech resource. Every app reads the pool in webapp/speech_pool.py,
# so when the primary stops answering recognition, dictation, narration and guidance
# all move here automatically and move back on their own.
AZURE_SPEECH_BACKUP_KEY=<key>
AZURE_SPEECH_BACKUP_REGION=centralus

AZURE_OPENAI_ENDPOINT=<https://…services.ai.azure.com>
AZURE_OPENAI_API_KEY=<key>
AZURE_OPENAI_API_VERSION=2025-04-01-preview
AZURE_OPENAI_REALTIME_DEPLOYMENT=gpt-realtime-2.1
AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT=gpt-realtime-translate
```

No key ever reaches the browser. `POST /translatordemo/speech/token` mints a ~10 minute Speech token
that the client refreshes on a timer, and the realtime key is used only by the server.

**Each capability degrades on its own** — the page reports exactly what is missing rather than
failing whole:

| Missing | Effect |
| --- | --- |
| `AZURE_SPEECH_KEY` **and** `AZURE_SPEECH_BACKUP_KEY` | Both Azure Speech modes and GPT meeting playback are disabled. **GPT in person still works.** Either one alone is enough — the pool uses whichever answers. |
| Azure OpenAI vars | Both GPT modes are disabled; Azure Speech is unaffected. |
| `DATABASE_URL` | Meeting mode is disabled for both engines (it needs the relay). **In-person still works** for both. |

`GET /translatordemo/speech/config` returns `enabled` (Speech), `realtime` (Azure OpenAI) and `relay`
(database). `GET /translatordemo/gpt/config` returns the same three facts from its own side as
`enabled` (Azure OpenAI), `speaks` (Speech, needed only for meeting playback) and `relay`. Between
them the page can say exactly which of the four engine/mode combinations are available.

| Endpoint                              | Purpose                                            |
| ------------------------------------- | -------------------------------------------------- |
| `GET /translatordemo/speech/config`       | Non-secret bootstrap: `enabled`, region, languages |
| `POST /translatordemo/speech/token`       | Short-lived Speech token                           |
| `GET /translatordemo/gpt/config`          | Realtime availability and languages                |
| `POST /translatordemo/gpt/translate`      | PCM body in, translated speech out (in person)     |
| `POST /translatordemo/gpt/utterance`      | PCM body in, text for every room language out      |
| `POST /translatordemo/voice/utterances`   | One finished utterance                             |
| `GET /translatordemo/voice/utterances`    | Rows newer than `?after=<id>`                      |
| `POST /translatordemo/voice/partial`      | Upsert the caller's live caption                   |
| `GET /translatordemo/voice/partials`      | Everyone's live captions                           |
| `POST /translatordemo/voice/presence`     | Heartbeat; returns the roster                      |
| `POST /translatordemo/voice/leave`        | Leave the room                                     |

Every relay endpoint takes an optional `?room=<code>`; omitting it uses the default room.

> **Note.** The GPT engine uses **`gpt-realtime-translate`**, a purpose-built speech-translation
> model reached on its own WebSocket path (`/openai/v1/realtime/translations`) with a protocol of
> its own — one target language per session, source detected automatically, translated text *and*
> speech streamed back. In-person mode runs both directions at once and keeps whichever produced a
> translation; meeting mode opens one session per language in the room. `gpt-realtime-2.1` remains
> as an automatic fallback. See AGENTS.md for the full protocol notes.

## Run locally

Set up the database once (see [Database](#database)), then:

```powershell
Copy-Item .env.example .env   # first time only

cd webapp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Then browse to <http://localhost:8000>. Set `PORT` to use a different port.

## Database

PostgreSQL 18 in both environments — installed natively on the development machine, and Azure
Database for PostgreSQL flexible server `phuwebappdatabase` in Azure.

### Local setup

Install the server, which registers a `postgresql-x64-18` Windows service that starts
automatically:

```powershell
winget install -e --id PostgreSQL.PostgreSQL.18 --override "--mode unattended --unattendedmodeui none --superpassword postgres --serverport 5432 --enable-components server,commandlinetools"
```

Then create the role and database that `.env.example` expects:

```powershell
$bin = "$env:ProgramFiles\PostgreSQL\18\bin"
$env:PGPASSWORD = 'postgres'
& "$bin\psql.exe" -U postgres -h localhost -d postgres -c "CREATE ROLE prototype LOGIN PASSWORD 'prototype'"
& "$bin\psql.exe" -U postgres -h localhost -d postgres -c "CREATE DATABASE prototype OWNER prototype"
```

These credentials are local-only; the server listens on localhost. Manage the service with
`Start-Service postgresql-x64-18` / `Stop-Service postgresql-x64-18`.

### Configuration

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
`app` in `app.py`, which is the layout Azure's Oryx build system auto-detects. The App Service startup
command is explicitly configured for the app's in-process live state and I/O-bound realtime routes:

```
gunicorn --bind=0.0.0.0 --timeout 600 --workers 1 --threads 32 --access-logfile '-' --error-logfile '-' app:app
```

Keep one worker and one App Service instance; live rooms and LegalRally runs are process-local.

Deploy manually with:

```powershell
cd webapp
az webapp up --name AppBunker2 --runtime "PYTHON:3.14"
```

### GitHub Actions

`.github/workflows/azure-webapps-python.yml` builds `webapp/` and deploys it on every push to
`main`. It authenticates to Azure with **OIDC federated credentials**, so no publishing passwords or
publish profiles are stored in the repo, and SCM basic authentication stays disabled on the web app.

The following are already configured:

- An Entra app registration with federated credentials trusting
  `repo:lehoangphu/prototype` (the `Production` environment and the `main` branch)
- The `Website Contributor` role granted to that identity, scoped to the `AppBunker2` web app only
- Repo secrets `AZUREAPPSERVICE_CLIENTID_C65754D2B5C44A8BAEE1A31C8160CFD7`,
  `AZUREAPPSERVICE_TENANTID_C8CA25C98C274CFD9F2E204D62152F7E`, and
  `AZUREAPPSERVICE_SUBSCRIPTIONID_D306781841A646C2BA261B433F041BAE` (identifiers, not credentials)
- The app setting `SCM_DO_BUILD_DURING_DEPLOYMENT=true`, so App Service runs the Oryx build and
  installs `requirements.txt` during deployment

### Custom domain

The site is served at `appbunker.org` and `www.appbunker.org`, with the original
`*.azurewebsites.net` hostname still working.

DNS is an Azure DNS zone in the `prototype` resource group: an `A` record on the apex pointing at
the app's inbound IP, a `CNAME` on `www`, and an `asuid.<host>` `TXT` record for each carrying the
app's `customDomainVerificationId`. **Leave the `asuid` records in place** — they prove ownership,
and certificate renewal depends on them.

Each hostname has its own free App Service managed certificate bound as SNI SSL. They renew
automatically, so there is nothing to rotate. They do require the plan to stay at **Basic (B1) or
higher**, and each covers exactly one hostname — a new hostname needs its own certificate:

```powershell
$sub = 'MSFT Employee 150 with limit'
az webapp config ssl create --resource-group PhuWebApp --name AppBunker2 --subscription $sub --hostname <host>
az webapp config ssl bind --resource-group PhuWebApp --name AppBunker2 --subscription $sub `
  --certificate-thumbprint <thumbprint> --ssl-type SNI --hostname <host>
```

Without a matching certificate Azure serves its own `*.azurewebsites.net` certificate and browsers
show a full-page "Your connection isn't private" warning. Because `httpsOnly` is on and HTTP
301-redirects to HTTPS, that breaks every visit, not just HTTPS ones.