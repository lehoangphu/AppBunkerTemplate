# Feedback widget — how it works

The platform feedback widget is rendered by the shared Flask shell on every page. It is visible only to a Google-authenticated user and submits bounded text plus optional browser-captured media for review by AppBunker platform admins. Delivery is server-side to a GitHub Issue in the configured server-side repository; media stays in a private Azure Blob container and is served only through an admin-gated route.

## File map

```
webapp/feedback/
  __init__.py                 blueprint, validation, CSRF, idempotency, persistence and delivery
  schema.py                   lazy feedback_submissions and feedback_attachments tables
  storage.py                  private Azure Blob upload/download and retention limits
  github.py                   restricted GitHub App JWT/installation-token issue delivery
webapp/templates/_feedback.html   shared-shell widget markup included by base.html
  static/feedback.css         fixed trigger, dialog and annotation overlay styling
  static/feedback.js          screenshot, annotation, recording, voice, element and submit UX
  feedback.md                 this rebuild specification
```

`webapp/app.py` registers the blueprint once. `webapp/templates/base.html` loads the assets and includes the partial, so launcher pages and every app that extends the base shell receive the same control. `webapp/templates/index.html` grants the iframe `display-capture` in addition to the existing powerful browser permissions.

## Architecture

A signed-in browser requests `/feedback/config`, captures optional media locally, then sends a multipart `POST /feedback/submit`. The server validates same-origin plus a session CSRF token, validates bounded metadata and media signatures, writes the submission and attachment metadata lazily to PostgreSQL, uploads blobs privately, and creates one Issue through the fixed GitHub App installation. The browser never receives a GitHub token, App private key, storage credential, or SAS URL. Admins fetch media through Flask, which checks `admins.is_admin()` on every request.

GitHub is intentionally optional: until all three App settings exist, submit returns `503 setup_required` and does not create an Issue. Azure media is also optional; text-only operation remains possible, while media requests fail safely if storage is unavailable. If persistence fails after one or more uploads, the server makes a best-effort deletion pass without masking the original failure.

## HTTP API

| Route | Method | Contract and outcomes |
| ----- | ------ | --------------------- |
| `/feedback/config` | `GET` | JSON `{enabled, authenticated, media, maxText, maxFiles, maxFileBytes}`. `enabled` requires a signed-in user and configured GitHub App; `media` additionally requires Blob SDK/credentials. |
| `/feedback/submit` | `POST` | Same-origin `Origin` (or same-origin `Referer`) and `X-CSRF-Token` matching the session token are required. Multipart field `payload` is JSON `{text, page_url, page_title, element, annotations}` and repeated `media` files are optional. `Idempotency-Key` is required. Returns `201` delivered, `202` delivery uncertain, `200` for an already-seen key, `401` sign-in required, `403` CSRF failure, `429` rate limit, `503` setup/provider/database/media failure. |
| `/feedback/media/<attachment_id>` | `GET` | UUID attachment id. Existing platform admins receive private bytes with `Cache-Control: private, no-store`; anonymous and non-admin callers receive `404` whether or not the id exists. Storage/database failures also become `404`. |

Text is trimmed, required, and capped at 12,000 characters. Page metadata is reduced to a same-origin path. Element and annotation JSON are capped at 4,000 and 20,000 characters. At most eight files are accepted, each at most 10 MiB and all together at most 25 MiB. Supported types are PNG/JPEG/WebP/GIF, WebM/MP4, WebM/OGG/WAV/MP3, PDF and plain text; images and PDFs receive basic signature checks.

The in-process per-user limit is five submissions per 3,600-second window. Idempotency keys are 1–80 characters matching `[A-Za-z0-9._:-]+` and are unique per Google `sub` in the database. An uncertain GitHub request is never automatically retried, preventing duplicate Issues.

## Database

`feedback_submissions` columns: `id` UUID string primary key; `idempotency_key`; `user_sub`; `user_email`; `text`; `page_url`; `page_title`; `element`; `annotations`; `status`; nullable `github_issue_number`; nullable `github_issue_url`; nullable `error_code`; `created_at`; `updated_at`. A unique constraint covers `(user_sub, idempotency_key)`.

`feedback_attachments` columns: `id` UUID string primary key; `submission_id` (foreign key to `feedback_submissions.id`, cascading on deletion); unique `blob_name`; `original_name`; `content_type`; `size`; `sha256`; `status`; `created_at`; `expires_at`. Tables are created lazily with `checkfirst=True`; an unavailable database never prevents app import. `expires_at` is bounded to 1–365 days and defaults to 30 days. Azure lifecycle deletion must be configured for the same retention period outside this code; expired rows/blobs are refused by the media route even before lifecycle cleanup.

## Server modules

- `auth.current_user()` supplies the Google session identity; missing `sub` or `email` is refused.
- `admins.is_admin()` is the only media authorization gate; app-specific roles do not grant access.
- `github.create_issue()` signs a short-lived RS256 App JWT, exchanges it for the configured installation token, and posts only to the fixed repository. Network timeouts are 5 seconds connect and 15 seconds read; transport uncertainty is persisted as `delivery_unknown`.
- `storage.upload()` and `storage.download()` use the private configured container and enforce a 25 MiB ceiling. No public access or browser SAS token is generated.

## Client module

The partial provides text, screenshot, screen-recording, voice-note, element-selection, annotation and file controls. `feedback.js` uses `getDisplayMedia`, `getUserMedia` and `MediaRecorder` when available. Screenshots can be marked with a red pointer-drawn annotation on a canvas before submission. Cancelling or a failed request leaves the draft in the dialog. A stable idempotency key is reused across retries and reset only after a successful save.

## Configuration

| Variable | Purpose | Missing value |
| -------- | ------- | ------------- |
| `AZURE_BLOB_STORAGE_CONNECTION_STRING` | server-side access to account `your-storage-account` | media disabled |
| `AZURE_BLOB_STORAGE_ACCOUNT` | documented storage account identity | not required when the connection string is valid |
| `AZURE_BLOB_STORAGE_CONTAINER` | private container, default `feedback-media` | default used |
| `FEEDBACK_MEDIA_RETENTION_DAYS` | expiry metadata, default 30, bounded 1–365 | default used |
| `GITHUB_FEEDBACK_REPOSITORY` | private issue destination in `owner/repository` form | Issue delivery disabled |
| `GITHUB_APP_ID` | restricted GitHub App id | Issue delivery disabled |
| `GITHUB_APP_INSTALLATION_ID` | installation allowed to access the target repository | Issue delivery disabled |
| `GITHUB_APP_PRIVATE_KEY` | PEM key, with `\\n` allowed in `.env` | Issue delivery disabled |

The GitHub App must have repository **Issues: Read and write** plus the usual **Metadata: Read-only** permission, with no webhook required. Install it only on `example-owner/feedback-repo`; use the installation id from that repository-scoped installation. The private key and all three GitHub settings are server-side only.

## Degradation and security

| Missing or failing dependency | Result |
| ----------------------------- | ------ |
| Google auth | Widget is not rendered; direct submit is `401`. |
| GitHub App configuration | Config reports `enabled: false`; submit is `503 setup_required`; no live Issue is created. |
| Blob configuration | Text delivery can work; media is disabled and media persistence fails closed. |
| Database | Existing pages still load; feedback persistence and media access return stable `503`/`404` responses. |
| Browser capture API | Text and ordinary file upload remain available; the unsupported capture control explains the limitation. |
| Non-admin media request | Always `404`, without existence disclosure. |

## Rebuild and verification

1. Install `webapp/requirements.txt`, import `app:app`, and confirm the feedback routes are in the URL map.
2. Render `/` and a representative app while signed out and signed in; verify the shared widget only appears for the latter.
3. Run `python tools\\check_feedback.py` for the offline contract check (anonymous refusal, signed-in rendering, CSRF refusal, setup-disabled delivery and route registration). Extend the Flask test-client coverage with malformed metadata/media, idempotency and admin-only media access when a test database and private Blob stub are available.
4. Configure a test database and private Blob emulator or stub to verify lazy tables, upload metadata and retention timestamps. Do not configure a live GitHub App or create a live Issue as part of routine checks.

## Known gaps

- Azure Blob lifecycle deletion is an infrastructure setting and must be verified on the `feedback-media` container; the database `expires_at` value alone does not delete bytes.
- Rate limiting is process-local. A multi-instance deployment would need a shared limiter; the current platform invariant is one App Service instance.
- Provider configuration is deliberately absent until the restricted GitHub App is created. Delivery cannot be end-to-end tested without creating that external integration.
