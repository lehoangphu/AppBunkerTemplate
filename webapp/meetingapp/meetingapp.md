# MeetingApp

A mobile-Microsoft-Teams-style **Chat** and **Calendar**, gated behind Google sign-in, with one
genuinely functional feature underneath the visuals: a **single shared tenant directory** where
every signed-in user can search and find everyone else.

Served at `/meetingapp`. Blueprint name `meetingapp`. Owns one table, `meetingapp_people`.

## What it does, and what is real

The Chat and Calendar screens keep the Teams-mobile **layout** (search, filters, day timeline, week
strip) but start **empty** — there is no fabricated content: no fake conversations, no fake meetings,
no fake people. They are honest empty shells awaiting real backends. The Calendar shows the **real
current week and month**, client-side. `fixtures.py` holds the (currently empty) chat/event data.

The **one real feature** is identity + directory:

- Signing in (Google, platform-wide) records you in `meetingapp_people`.
- The People search (`/api/people`) is a live substring search over the whole tenant — **only real
  people**: every human who has ever signed in, in one flat directory, with no fabricated colleagues
  ever seeded. Any Google account is allowed; there is no domain restriction and no per-tenant
  partitioning.

So the directory is empty until the first person signs in, and grows by exactly one row per real
user. The moment a second colleague signs in, each can find the other.

## File map

| File | Owns |
| ---- | ---- |
| `__init__.py` | Blueprint + the single page route. Upserts the caller into the directory, then renders the shell. Registers the API last. |
| `identity.py` | Who is signed in. Wraps `auth.current_user()` and adds the **production-inert local preview** (see Configuration). Every route reads identity through here. |
| `api.py` | The JSON API: `/config`, `/api/me`, `/api/people`, `/api/chats`, `/api/calendar`. |
| `directory.py` | The real feature: `remember()` (upsert on visit) and `search()` (tenant search over real users only; returns nothing when the DB is down). |
| `schema.py` | The one table `meetingapp_people` + lazy `ensure_schema()`. |
| `fixtures.py` | Chat/Calendar data for the API. Currently **empty** (`CHATS = {pinned:[], recent:[]}`, `CALENDAR_EVENTS = []`) — no fabricated content. Where real backends would surface later. |
| `templates/meetingapp/index.html` | The whole shell: SVG sprite, sign-in gate, Chat view, Calendar view, placeholder views, bottom tab bar. Server decides gate-vs-app via `data-*` on `.ma-root`. |
| `static/css/meetingapp.css` | `.ma-`-prefixed Teams-mobile styling. Uses `:has(.ma-root)` to make `.shell` full-bleed and hide shared chrome on this page only. |
| `static/js/meetingapp.js` | Client: boot/gate logic, tab hash-routing, chat/people/calendar rendering. |

## Architecture

```mermaid
flowchart TD
  Browser -->|GET /meetingapp| Page[index route]
  Page -->|identity.current_user| Identity[identity.py]
  Identity -->|auth.current_user| Auth[platform auth.py]
  Identity -.->|local preview only| Preview[synthetic Preview User]
  Page -->|remember| Dir[directory.py]
  Dir --> Tbl[(meetingapp_people)]
  Browser -->|fetch| API[api.py]
  API --> Identity
  API -->|/api/people| Dir
  API -->|/api/chats /api/calendar| Fix[fixtures.py]
```

Sign-in is **not** owned by this app. The platform provides Google OIDC once at the site root
(`webapp/auth.py`, routes under `/auth/*`), and the session cookie set at `/` is sent to every app.
MeetingApp only *reads* identity (`auth.current_user()`), never authenticates itself — which is why
there are no `/meetingapp/auth/*` routes. `identity.py` is the single choke point that decides who
the caller is, so the local preview is honoured consistently across the page and every endpoint.

The page route is intentionally thin: upsert the caller into the directory (best-effort), render one
template. Everything dynamic is fetched by the client from the JSON API.

## HTTP API

All routes are `GET` and live under `/meetingapp`. Data endpoints refuse a signed-out caller with
`401` rather than leak sample content.

| Route | Auth | Response |
| ----- | ---- | -------- |
| `/meetingapp/` | none | `200` HTML shell. Signed out → sign-in gate; Google unconfigured → "sign-in unavailable" gate; signed in → the app. |
| `/meetingapp/config` | none | `{ "enabled": bool, "signedIn": bool, "persists": bool }` |
| `/meetingapp/api/me` | required | `{ sub, name, given_name, email, picture }`, or `401 {"error":"not signed in"}` |
| `/meetingapp/api/people?q=` | required | `{ query, people: [ {id, name, email, given_name, picture, is_sample} ] }`. Excludes the caller. `401` when signed out. |
| `/meetingapp/api/chats` | required | `{ pinned: [...], recent: [...] }` — currently both empty. `401` when signed out. |
| `/meetingapp/api/calendar?date=` | required | `{ label, events: [...] }` — currently `events` empty and `label` blank (`date` accepted but ignored). `401` when signed out. |
| `/meetingapp/static/<path>` | none | Static assets. |

`/config` flags are independent and each capability disables only itself:

- `enabled` — `identity.is_enabled()`: Google is configured **or** the local preview is active. False → the gate shows "sign-in unavailable".
- `signedIn` — `identity.current_user() is not None`.
- `persists` — `db.is_configured()`: false → real people are not remembered and search returns nothing (the directory has no content of its own).

### Response shapes (chat/calendar item schema, for when data returns)

The lists are empty today, but the client renders these shapes when items exist:

- **Chat item** (`pinned`/`recent`): `{ id, kind, title, preview, time, unread, color, presence, muted, meeting, mentioned }` (some items also carry an `attachment` flag). `kind` is `pinned` or `recent`; `presence` is a Teams presence string; `color` seeds the initials avatar.
- **Calendar event**: `{ id, title, subtitle, category, start, end, tentative, column, columns }`. `start`/`end` are decimal hours; `column`/`columns` place side-by-side events; `tentative` draws the hatched fill; `subtitle` renders e.g. "Microsoft Teams Meeting".

## Database — `meetingapp_people`

One table, lazily created on first use, tolerant of a down or racing database.

| Column | Type | Notes |
| ------ | ---- | ----- |
| `id` | `String(64)` PK | Real people: `g-{google_sub}`. (`is_sample`/synthetic-id rows are never written — the directory is real-only.) |
| `google_sub` | `String(255)` unique | Stable Google account id and the upsert key for a real person. |
| `email` | `String(320)` | Searched. |
| `name` | `String(200)` | Searched. |
| `given_name` | `String(120)` | For greetings. |
| `picture_url` | `String(1024)` | Avatar; UI falls back to coloured initials when empty. |
| `is_sample` | `Boolean` | Retained for compatibility; always `false` — the directory no longer seeds demo people. |
| `first_seen_at` | `DateTime(tz)` | Set once; never moved. |
| `last_seen_at` | `DateTime(tz)` | Bumped on every sign-in. |

Indexes on `name` and `email`. Real people upsert on `google_sub` with `ON CONFLICT DO UPDATE`; no
sample rows are ever written. `search()` caps at `SEARCH_LIMIT = 50` and an empty query returns the
whole (capped) directory so the People screen opens populated.

## Server modules

- **`identity.py`** — `current_user() -> dict|None`, `is_enabled() -> bool`, `dev_preview_active() -> bool`. The preview stand-in is `{sub:"dev-preview", email:"preview@meetingapp.local", name:"Preview User"}`.
- **`directory.py`** — `remember(user)` (idempotent upsert, best-effort), `search(query)` (tenant search over real users only; returns `[]` when the DB is unreachable). `DIRECTORY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)` — `RuntimeError` matters because `db.get_engine()` raises it when no connection string is set.
- **`schema.py`** — `people` table, `ensure_schema()` (lazy, lock-guarded, concurrent-creator tolerant), `TABLE_PREFIX = "meetingapp_"`.
- **`fixtures.py`** — `CHATS = {pinned:[], recent:[]}`, `CALENDAR_DAY_LABEL = ""`, `CALENDAR_EVENTS = []`. All empty — no fabricated content anywhere.

## Client modules

`meetingapp.js` (ES module) reads server-decided state from `data-*` on `.ma-root`, reveals the gate
or the app, hydrates the current-user avatars, wires the six bottom tabs (hash routing `#chat`,
`#calendar`, …), renders the chat list (Pinned/Recent with All/Unread/@Mentions/Meetings filters, or a
"No chats yet." empty state), runs the debounced People search against `/api/people`, builds the
**real current week** (Sunday–Saturday containing today, today marked) and current month label via
`buildWeek()`, and lays out the calendar timeline lazily (only when the Calendar tab is first shown,
because it needs a non-zero width) and on resize. The visible day window is `CAL_START_HOUR = 8` to
`CAL_END_HOUR = 20`.

CSS uses `:has(.ma-root)` to scope shared-shell overrides (full-bleed, hidden footer/auth chrome) to
this page only. All classes are `.ma-`-prefixed so nothing leaks between apps.

## Configuration

MeetingApp adds **no environment variables of its own** for the real flow — it reuses the platform's
`GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `FLASK_SECRET_KEY` and `DATABASE_URL`. One optional
local-only toggle exists:

| Variable | Effect |
| -------- | ------ |
| `MEETINGAPP_DEV_PREVIEW` | `=1` signs you in as a synthetic **Preview User** so the Chat/Calendar UI can be viewed without Google credentials. |

**The preview is production-inert.** `dev_preview_active()` returns true only when **all three** hold:
`MEETINGAPP_DEV_PREVIEW=1`, `auth.is_configured()` is **False** (real sign-in unavailable, so nothing
is bypassed), and `WEBSITE_HOSTNAME` is **unset** (App Service always sets it). In production Google is
configured and `WEBSITE_HOSTNAME` is set, so the preview can never activate on a deployed host no
matter what the opt-in says. While active it also causes `remember()` to write a `g-dev-preview` row
to the local directory — expected, and visible as "Preview User".

## Degradation

| Missing | Result |
| ------- | ------ |
| Google credentials | `enabled:false`; the gate shows "sign-in unavailable"; the rest of the site is unaffected. |
| Signed out | `signedIn:false`; the gate shows the sign-in screen; data endpoints return `401`. |
| Database | `persists:false`; real people are not remembered; `search()` and the People screen return nothing (the directory is real-only, with no seeded content to fall back to); Chat and Calendar render their empty states. `RuntimeError` from an unconfigured engine is caught, not surfaced. |

## Deployment

To work in production on App Service (**PhuPrototype**), the platform must have `FLASK_SECRET_KEY`,
`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` set, and the Google OAuth client must list the redirect
URI `https://appbunker.org/auth/callback` (platform-wide callback, **not** an app-specific one). No
MeetingApp-specific settings are required. `MEETINGAPP_DEV_PREVIEW` must stay unset in production (and
is inert there regardless).

## Rebuild order

1. `schema.py` — the table + `ensure_schema()`. Verify `import app` still resolves the WSGI callable.
2. `fixtures.py` — empty `CHATS`/`CALENDAR_EVENTS` (no fabricated content).
3. `directory.py` — `remember()`/`search()`, real-only. Verify search returns `[]` with the DB unreachable, and finds a real user once one has signed in.
4. `identity.py` — identity + preview. Verify `dev_preview_active()` is False when `WEBSITE_HOSTNAME` is set.
5. `api.py` — the five endpoints; confirm `401` when signed out, `200` when signed in.
6. `__init__.py` — blueprint + page route; register in `app.py` and add the `SubApp` to `registry.py`.
7. Template, CSS, JS — the shell and its behaviour.
8. Verify: signed-out endpoints `401`; with `MEETINGAPP_DEV_PREVIEW=1`, `/config` `enabled:true`/`signedIn:true`, page renders the app, People search finds a second signed-in user.

## Known gaps

- **Chat and Calendar are empty, non-functional shells.** No real messages, no real events, no
  writes, and no seeded content — the lists render their empty states. The Calendar shows the real
  current week/month but no events; `?date=` on `/api/calendar` is accepted but ignored.
- **Visual fidelity to the screenshots is verified structurally, not pixel-compared.** The Chat/Calendar
  chrome (search, filters, day timeline, week strip) matches the reference but was not diffed against
  the originals.
- **The real Google sign-in flow has not been exercised end to end locally** (no OAuth client on the
  dev machine); it was verified via an injected test-client session and the local preview. The
  directory upsert + cross-user search *are* verified against local Postgres.
- **The People directory starts empty** and grows one row per real sign-in. Until a second person
  signs in, a signed-in user's search returns nobody (they are excluded from their own results) — the
  `#ma-people-empty` state. This is intended: no fabricated colleagues are ever shown.
- **`:has()` CSS** is relied on for shell scoping — fine for a prototype, but assumes a modern browser.
- The preview writes a `g-dev-preview` person row to whatever database is configured locally.
