# Anle — a personal media wall

Anle is a personal website: **anyone** can browse a wall of images, audio and video, and the site's
single **admin** signs in with Google to upload media and rearrange the layout and text. It is one
Flask blueprint on the shared platform, served at `/anle`, and stores everything in Postgres so the
media survives a redeploy.

This document describes the app **in enough detail to rebuild it from scratch**.

## File map

```
webapp/anle/
  __init__.py            # blueprint + index route, registers the API
  access.py              # who is the admin (Google email) vs a guest
  schema.py              # the two anle_* tables, created lazily
  store.py               # DB access: media rows + settings key/value store
  api.py                 # all HTTP routes (config, settings, media CRUD, raw bytes with Range)
  anle.md                # this file (mirrored to %OneDrive%\Phu\g\copilot\docs\anle.md)
  templates/anle/
    index.html           # the single page (public wall + admin edit chrome)
  static/
    css/anle.css         # all styling, classes prefixed `an-`
    js/anle.js           # the whole front end
```

## Architecture and why it is shaped this way

- **One page, two modes.** The public sees a gallery. The admin gets an *edit mode* layered on the
  same page — inline-editable title/intro, a layout/columns/accent toolbar, per-item caption editing,
  drag-to-reorder, upload and delete. There is no separate admin page; the controls are revealed only
  when `/anle/config` reports `isAdmin: true`, and every mutation is re-checked server-side.
- **Server is the source of truth for access.** The front end hides controls for a guest, but
  `access.is_admin()` is what actually enforces editing. A hand-made request from a non-admin gets
  `403`. Admin identity is the signed-in Google email compared to the configured admin address —
  never anything in the request body, so it cannot be spoofed.
- **Media bytes live in the database.** App Service's filesystem is ephemeral (wiped on redeploy)
  and the platform runs a single instance, so storing uploads as `bytea` in Postgres is what makes
  them durable and visible to every request. Bytes are served on demand from a dedicated route with
  **HTTP Range support**, so browsers can seek within video and scrub audio.
- **Settings are a key/value store**, so adding a new editable knob later is an `INSERT`, not a
  schema migration. `store.get_settings()` always returns the full set with defaults filled in, so a
  fresh install renders a complete page before the admin touches anything.

## Routes

All paths are under the `/anle` blueprint prefix. Mutating routes require the admin (`403` otherwise).

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `/anle/` (and `/anle`) | public | The page. `strict_slashes=False` so both forms serve directly. |
| GET | `/anle/config` | public | `{ persists, signIn, authEnabled, isAdmin, adminEmail, maxUploadBytes }`. `adminEmail` is only non-empty for the admin. |
| GET | `/anle/api/settings` | public | `{ settings: {title, intro, layout, columns, accent} }`. Falls back to defaults with `persists:false` if the DB is down. |
| PUT/PATCH | `/anle/api/settings` | admin | Upsert known setting keys. `400` for an unknown `layout` or non-numeric `columns` (clamped 1–6). → `{ settings }`. |
| GET | `/anle/api/media` | public | `{ media: [ item… ] }` in admin-chosen order (`position`, then `created_at`). Never returns bytes. |
| POST | `/anle/api/media` | admin | Multipart upload (`file`, optional `kind`/`title`/`caption`). `201 { item }`. `400` empty/bad type, `413` over `MAX_UPLOAD_BYTES`, `503` no DB. |
| GET | `/anle/api/media/<id>/raw` | public | The stored bytes with the item's MIME. Honours `Range:` → `206` partial + `Content-Range`; `200` + `Accept-Ranges: bytes` otherwise. `416` for an unsatisfiable range. `404` if gone. |
| PATCH | `/anle/api/media/<id>` | admin | Edit `title`/`caption`. `400` if neither given, `404` if gone. → `{ item }`. |
| DELETE | `/anle/api/media/<id>` | admin | Remove an item. `404` if gone. → `{ ok: true }`. |
| POST | `/anle/api/media/reorder` | admin | Body `{ order: [id…] }`. Sets `position` to match; ids omitted keep a stable order after the listed ones. → `{ media }`. |

A media **item** is `{ id, kind, title, caption, mime, sourceName, byteSize, position, createdAt, url }`
where `kind ∈ {image, audio, video}` and `url` is the item's `/raw` path.

## Database tables

Both prefixed `anle_`, created lazily on first use (`schema.ensure_schema()`), tolerant of a
concurrent creator and of an unreachable DB at import time.

### `anle_media`
| Column | Type | Notes |
| ------ | ---- | ----- |
| `id` | varchar(32) PK | random hex |
| `kind` | varchar(16) | `image` \| `audio` \| `video` |
| `title` | varchar(300) | editable caption title |
| `caption` | text | editable caption body |
| `mime` | varchar(128) | stored MIME, used when serving bytes |
| `source_name` | varchar(300) | original filename |
| `byte_size` | integer | length of `data` |
| `data` | bytea | the raw media bytes |
| `position` | integer | admin-chosen wall order (indexed) |
| `uploaded_by` | varchar(320) | admin email at upload time |
| `created_at` | timestamptz | upload time |

### `anle_settings`
| Column | Type | Notes |
| ------ | ---- | ----- |
| `key` | varchar(64) PK | one of `title`, `intro`, `layout`, `columns`, `accent` |
| `value` | text | the value |
| `updated_at` | timestamptz | last write |

Only keys present in `store.DEFAULT_SETTINGS` are ever written; anything else is ignored.

## Environment variables

| Variable | Required | Purpose |
| -------- | -------- | ------- |
| `ANLE_ADMIN_EMAIL` | optional | The Google account allowed to edit. Defaults to `lequocan2001@gmail.com` (`access.DEFAULT_ADMIN_EMAIL`). Blank disables editing for everyone. |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | for editing | Platform Google sign-in. Without them nobody can be identified, so the site is read-only. |
| `DATABASE_URL` (or the Azure connection string) | for persistence | Where media and settings are stored. Without it the page still loads and explains storage is unconfigured. |

No app-specific secret is introduced; Anle reuses the platform database and the shared Google
sign-in. `MAX_UPLOAD_BYTES` (32 MB) mirrors the app-wide `MAX_CONTENT_LENGTH`.

## Degradation matrix

| Capability missing | Flag | Effect |
| ------------------ | ---- | ------ |
| No database | `persists: false` | Wall is empty, uploads/edits return `503`; the page still loads. |
| No Google sign-in | `signIn: false` | Nobody is the admin, so the site is read-only. Viewing is unaffected. |
| Signed in but not the admin | `isAdmin: false` | No edit controls; every mutating request is refused with `403`. |

Each failure disables only itself; the public gallery always renders.

## Known gaps / notes

- Uploads are capped at 32 MB per file (the platform request-body limit). Larger video would need
  external blob storage and chunked upload — deliberately out of scope for a single-instance app.
- Media bytes are read fully into memory to serve a Range slice; fine at this size ceiling, but a
  future move to object storage would stream instead.
- Reordering is drag-and-drop on desktop; on touch the admin can still delete/re-upload to reorder.
- There is one admin. Multi-editor ownership is not modelled.
