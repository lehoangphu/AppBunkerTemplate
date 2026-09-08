# Vy Email System

## What it does

Vy Email System is a review-first research workspace for `vy@doventures.vc`. A visitor enters a company name; the server searches public web results for a founder or CEO, LinkedIn profile, and business email lead. A signed-in user may send a test message to a reviewed candidate and may mark the address validated only after explicitly confirming that the message was received.

The app deliberately distinguishes a public lead, ACS acceptance, and confirmed receipt. It never claims that an accepted outbound message proves delivery.

## File map

| File | Responsibility |
| --- | --- |
| `__init__.py` | Flask blueprint at `/vy_email_system` and page route. |
| `api.py` | Capability, research, contact-list, test-email, and confirmation routes. |
| `research.py` | DuckDuckGo HTML search, conservative name/email extraction, source retention. |
| `schema.py` | Lazy SQLAlchemy metadata for the app-prefixed tables. |
| `repository.py` | Inserts and reads research/contact records and validation state transitions. |
| `templates/vy_email_system/index.html` | Standalone page and review-first UI. |
| `static/js/vy_email_system.js` | Fetches the JSON API, renders escaped candidate/source data, and requires explicit clicks for email actions. |
| `static/css/vy_email_system.css` | App-scoped responsive styles. |

## Architecture

```mermaid
flowchart LR
  Browser -->|POST company| Research[DuckDuckGo public HTML search]
  Research --> Extract[Conservative lead extraction]
  Extract -->|candidate + source URLs| Browser
  Extract -->|when DB configured| PostgreSQL[(vy_email_system tables)]
  Browser -->|signed-in explicit test click| API
  API --> ACS[MasterBuilder ACS email pool]
  ACS -->|accepted + message id| PostgreSQL
  Browser -->|user confirms receipt| PostgreSQL
```

Search is server-side so no provider key is sent to the browser and the provider can be changed without changing the page. Search results are stored with each candidate because a human must review evidence before sending. ACS is reached through MasterBuilder's process-wide primary/backup pool; the recipient is always read from the stored candidate, never accepted from the test request body.

## HTTP API

All JSON routes use the `/vy_email_system` prefix. JSON errors use `{error, message}` where a message is available.

| Method and path | Request | Success | Errors |
| --- | --- | --- | --- |
| `GET /` | none | `200` HTML page | — |
| `GET /config` | none | `200` with `{enabled, database, research, email, signedIn, emailResources, policy}` | — |
| `POST /research` | JSON `{company}`; trimmed length 2–240 | `200` with `{company, domain, candidates, sources, notice, searchId, persisted}`. Each candidate includes `personName`, `role`, `linkedinUrl`, `email`, `emailSource`, `confidence`, and `sources`. | `400 invalid_company`; `200 persisted:false` when the DB is unavailable (the public research result remains usable). |
| `GET /contacts` | signed-in session | `200` with `{contacts}` | `401 authentication_required`; `503 database_unavailable`. |
| `POST /contacts/<contact_id>/test` | signed-in session; body ignored | `202` with `{status:"accepted", messageId, resource, contact}` after ACS accepts the message | `401 authentication_required`; `404 not_found`; `400 email_missing`; `409 already_validated`; `503 email_unavailable` or `database_unavailable`. |
| `POST /contacts/<contact_id>/confirm` | signed-in session; body ignored | `200` with `{status:"validated", contact}` | `401 authentication_required`; `404 not_found`; `409 test_required`; `503 database_unavailable`. |

`accepted` means the ACS service accepted the outbound request. It is not a delivery receipt. Only the explicit confirmation route changes `validation_status` to `validated`.

## Database

Tables are created lazily on first database use. `DATABASE_URL`, `AZURE_POSTGRESQL_CONNECTIONSTRING`, or `CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING` must be configured for persistence.

### `vy_email_system_searches`

- `id` (string primary key), `company` (string, required), `created_at` (timestamp, required).

### `vy_email_system_contacts`

- `id` (string primary key)
- `search_id` (string, required)
- `company` (string, required)
- `person_name`, `role`, `linkedin_url`, `email`, `email_source`
- `confidence` (integer percentage-like score; heuristic, not a probability)
- `sources_json` (JSON text containing public result `{title,url,snippet}` objects)
- `validation_status` (`unverified`, `accepted`, or `validated`)
- `last_tested_at`, `validation_message_id`, `created_at`
- unique constraint on `(search_id, person_name, email)`

There is no retention job or automatic TTL. No inbound mailbox is read; confirmation is a user assertion after checking the mailbox.

## Server and client contracts

`research.research_company(company)` returns a JSON-ready dictionary and never raises for a failed public search; an empty provider response produces an honest no-candidate result. Email addresses found in source text are marked `public source`; generated name/domain combinations are marked `inferred` and remain unverified.

`repository.update_validation` is the only state transition writer. `mailer.send` uses the existing ACS pool, returns the ACS message id and serving resource, and raises a configured mail error if every resource fails.

The browser escapes all rendered values and opens sources with `noopener noreferrer`. It renders test/confirm controls only for persisted contacts and does not send a candidate email in the request body.

## Configuration and degradation

| Dependency/configuration | Effect when missing |
| --- | --- |
| `DATABASE_URL` (or Azure connection-string alternatives) | Public research and review page still load; search returns `persisted:false`; saved contacts and validation return `503`. |
| `ACS_EMAIL_CONNECTION_STRING` + `ACS_EMAIL_SENDER` (and optionally backup equivalents) | Research and saved leads work; test-email capability is false and test requests return `503`. |
| Public DuckDuckGo HTML endpoint | Search returns no candidates/sources; the page remains `200` and asks for another company name. |
| Google sign-in | Public research works; saved contacts, test email, and confirmation require sign-in and return `401`. |

No provider API key or email address is sent to the browser as configuration. The `/config` response reports only booleans and non-secret resource health metadata from the ACS pool.

## Deployment and rebuild order

1. Add the blueprint, schema, repository, research module, template, JS, and CSS.
2. Register the blueprint in `webapp/app.py` and add the owned `SubApp` entry in `registry.py`.
3. Configure the existing PostgreSQL and ACS email settings; no new dependency is required.
4. Import `app`, inspect the URL map, and request `/vy_email_system`.
5. POST a company to `/vy_email_system/research`, review the returned sources, then sign in and test a stored address in a non-production mailbox before confirming receipt.

## Known gaps

- DuckDuckGo result markup and availability are external and can change; extraction is intentionally conservative and may miss a real founder or LinkedIn page.
- This version does not use a paid company-data provider, LinkedIn API, SMTP `VRFY`, or inbound mailbox webhook. It cannot independently prove delivery; confirmation is intentionally explicit.
- Name/domain email inference is a lead-generation heuristic and may produce a wrong address. The UI labels it as inferred and requires review.
- Search and email test work synchronously in the request thread. The existing platform thread pool and ACS client timeouts bound the work, but a future high-volume version should queue research and validation jobs.
