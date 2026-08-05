# MeetingApp

A mobile-Microsoft-Teams-style **Chat** and **Calendar**, gated behind Google sign-in, with real
functionality underneath the visuals: a **single shared tenant directory** where every signed-in user
can search and find everyone else, **real 1:1 chat** and **1:1 voice calling** — both powered by Azure
Communication Services (ACS).

Served at `/meetingapp`. Blueprint name `meetingapp`. Owns four tables, all prefixed `meetingapp_`:
`meetingapp_people` (the directory), `meetingapp_acs_users` (person → ACS identity),
`meetingapp_threads` and `meetingapp_thread_members` (deduplicated 1:1 chat threads).

## What it does, and what is real

Three things are genuinely functional; the Calendar remains a visual shell.

1. **Directory** — signing in (Google, platform-wide) records you in `meetingapp_people`. The People
   search (`/api/people`) is a live substring search over the whole tenant — **only real people**:
   every human who has ever signed in, in one flat directory, with no fabricated colleagues ever
   seeded. Any Google account is allowed; there is no domain restriction and no per-tenant
   partitioning.
2. **Chat** — from a People search result you can **Message** someone. That gets-or-creates a
   deduplicated 1:1 ACS chat thread and opens a conversation with real send/receive (the client polls
   the server every 2.5 s). Messaging is **server-proxied**: the browser calls Flask, which calls ACS
   with the sender's minted token — see [Why chat is server-proxied](#why-chat-is-server-proxied).
3. **Calling** — from a People result or the conversation header you can **Call** someone: a real 1:1
   voice call over WebRTC using the `@azure/communication-calling` browser SDK, with mute and hang-up,
   and an incoming-call surface for the callee.

The **Calendar** keeps the Teams-mobile layout (day timeline, week strip) but shows the **real current
week/month client-side with no events** — an honest empty shell awaiting a real backend. `fixtures.py`
holds its (empty) event data.

## File map

| File | Owns |
| ---- | ---- |
| `__init__.py` | Blueprint + the single page route. Upserts the caller into the directory, then renders the shell. Registers the API last. |
| `identity.py` | Who is signed in. Wraps `auth.current_user()` and adds the **production-inert local preview** (see Configuration). Every route reads identity through here. |
| `api.py` | The JSON API: `/config`, `/api/me`, `/api/people`, `/api/chats`, `/api/calendar`, and the ACS endpoints (`/api/acs/token`, `/api/acs/identity`, `/api/threads` [GET/POST], `/api/threads/<id>/messages` [GET/POST]). |
| `acs.py` | All Azure Communication Services logic: connection-string parsing, identity minting/mapping, token issuance (chat+voip), 1:1 thread get-or-create with dedupe, and server-proxied message list/send. |
| `directory.py` | The directory feature: `remember()` (upsert on visit) and `search()` (tenant search over real users only; returns nothing when the DB is down). |
| `schema.py` | The four tables + lazy `ensure_schema()`. |
| `fixtures.py` | Calendar data for the API. Currently **empty** (`CALENDAR_EVENTS = []`); `CHATS` is retained empty for the legacy `/api/chats` endpoint but chat now comes from ACS. |
| `templates/meetingapp/index.html` | The whole shell: SVG sprite, sign-in gate, Chat view, Calendar view, placeholder views, bottom tab bar, and the **conversation** and **call** overlays. Server decides gate-vs-app via `data-*` on `.ma-root`. |
| `static/css/meetingapp.css` | `.ma-`-prefixed Teams-mobile styling, incl. conversation and call overlays. Uses `:has(.ma-root)` to make `.shell` full-bleed and hide shared chrome on this page only. |
| `static/js/meetingapp.js` | Client: boot/gate logic, tab hash-routing, directory/thread/calendar rendering, the conversation (poll/send) and the calling flow (lazy-loaded ACS SDK). |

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
  API -->|/api/threads, /api/*/messages, token, identity| ACS[acs.py]
  ACS --> Ident[(meetingapp_acs_users)]
  ACS --> Thr[(meetingapp_threads + thread_members)]
  ACS -->|CommunicationIdentityClient / ChatClient| Azure[(Azure Communication Services)]
  Browser -.->|voip token + WebRTC| Azure
```

Sign-in is **not** owned by this app. The platform provides Google OIDC once at the site root
(`webapp/auth.py`, routes under `/auth/*`), and the session cookie set at `/` is sent to every app.
MeetingApp only *reads* identity (`auth.current_user()`), never authenticates itself — which is why
there are no `/meetingapp/auth/*` routes. `identity.py` is the single choke point that decides who
the caller is, so the local preview is honoured consistently across the page and every endpoint.

The page route is intentionally thin: upsert the caller into the directory (best-effort), render one
template. Everything dynamic is fetched by the client from the JSON API.

### Why chat is server-proxied

The `@azure/communication-chat` browser SDK **does not load from a CDN** in this no-build app: via
`esm.sh` its transitive `@azure/communication-signaling` dependency fails to resolve an export
(`CommunicationSignalingClient`), which aborts the module. Rather than add a bundler, chat runs
**server-side** through the Python `azure-communication-chat` SDK: Flask holds each sender's minted
token, sends/lists on their behalf, and the browser polls. Calling has **no** server SDK (it is
WebRTC), so `@azure/communication-calling` — which *does* load cleanly from `esm.sh` — runs in the
browser with a `voip`-scoped token. The access **key** never reaches the browser either way.

## HTTP API

Routes live under `/meetingapp`. Data endpoints refuse a signed-out caller with `401` rather than
leak content. ACS endpoints additionally return `503 {"error":"chat unavailable"|"calling unavailable"}`
when ACS or the database is missing (never `500`), and `403 {"error":"forbidden"}` when a caller
touches a thread they are not a member of.

| Route | Method | Auth | Response |
| ----- | ------ | ---- | -------- |
| `/meetingapp/` | GET | none | `200` HTML shell. Signed out → sign-in gate; Google unconfigured → "sign-in unavailable" gate; signed in → the app. |
| `/meetingapp/config` | GET | none | `{ "enabled": bool, "signedIn": bool, "persists": bool, "chat": bool, "calling": bool }` |
| `/meetingapp/api/me` | GET | required | `{ sub, name, given_name, email, picture }`, or `401` |
| `/meetingapp/api/people?q=` | GET | required | `{ query, people: [ {id, name, email, given_name, picture, is_sample} ] }`. Excludes the caller. `401` when signed out. |
| `/meetingapp/api/chats` | GET | required | `{ pinned: [], recent: [] }` — legacy/unused; chat now comes from ACS. `401` when signed out. |
| `/meetingapp/api/calendar?date=` | GET | required | `{ label, events: [] }` — `events` empty, `label` blank (`date` accepted but ignored). `401` when signed out. |
| `/meetingapp/api/acs/token` | GET | required | `{ userId, token, expiresOn, endpoint }` — a short-lived ACS token scoped **chat + voip** for the caller's minted identity. `503` when ACS unavailable. |
| `/meetingapp/api/acs/identity` | POST | required | Body `{ id }` (a directory id `g-<sub>`). → `{ acsUserId }` for that person (minted if new), used to place a call. `400` invalid target, `503` when ACS unavailable. |
| `/meetingapp/api/threads` | GET | required | `{ threads: [ {threadId, topic, other:{id,name,email,picture}} ] }`, newest first. Returns `{threads:[]}` (not an error) when ACS/DB unavailable. |
| `/meetingapp/api/threads` | POST | required | Body `{ id }` (target directory id). Gets-or-creates the deduped 1:1 thread. → `{ threadId, topic, other }`. `400` invalid/missing target, `503` when ACS unavailable. |
| `/meetingapp/api/threads/<thread_id>/messages` | GET | required | `{ messages: [ {id, content, senderId, senderDisplayName, createdOn, mine} ] }`, oldest first. `403` if not a member, `503` when ACS unavailable. |
| `/meetingapp/api/threads/<thread_id>/messages` | POST | required | Body `{ content }`. Sends as the caller. → `201 { id }`. `400` empty, `403` if not a member, `503` when ACS unavailable. |
| `/meetingapp/static/<path>` | GET | none | Static assets. |

`<thread_id>` uses a `path` converter (ACS thread ids contain `:` and `@`); the client
`encodeURIComponent`s it.

`/config` flags are independent and each capability disables only itself:

- `enabled` — `identity.is_enabled()`: Google configured **or** local preview active. False → gate shows "sign-in unavailable".
- `signedIn` — `identity.current_user() is not None`.
- `persists` — `db.is_configured()`: false → real people are not remembered and search returns nothing.
- `chat` / `calling` — `acs.is_configured()`: false → the Message/Call buttons are not rendered and the chat list stays empty.

### Response shapes (calendar item schema, for when data returns)

The Calendar list is empty today, but the client renders this shape when events exist:

- **Calendar event**: `{ id, title, subtitle, category, start, end, tentative, column, columns }`. `start`/`end` are decimal hours; `column`/`columns` place side-by-side events; `tentative` draws the hatched fill; `subtitle` renders e.g. "Microsoft Teams Meeting".

## Database

Four tables, all `meetingapp_`-prefixed, on one `MetaData`, created together lazily on first use and
tolerant of a down or racing database.

### `meetingapp_people`

| Column | Type | Notes |
| ------ | ---- | ----- |
| `id` | `String(64)` PK | Real people: `g-{google_sub}`. |
| `google_sub` | `String(255)` unique | Stable Google account id and the upsert key for a real person. |
| `email` | `String(320)` | Searched. |
| `name` | `String(200)` | Searched. |
| `given_name` | `String(120)` | For greetings. |
| `picture_url` | `String(1024)` | Avatar; UI falls back to coloured initials when empty. |
| `is_sample` | `Boolean` | Retained for compatibility; always `false`. |
| `first_seen_at` | `DateTime(tz)` | Set once; never moved. |
| `last_seen_at` | `DateTime(tz)` | Bumped on every sign-in. |

Indexes on `name` and `email`. Upsert on `google_sub`; `search()` caps at `SEARCH_LIMIT = 50` and an
empty query returns the whole (capped) directory.

### `meetingapp_acs_users`

Maps a person to a stable ACS identity so chat history and call reachability persist across sessions.

| Column | Type | Notes |
| ------ | ---- | ----- |
| `google_sub` | `String(255)` PK | The person. |
| `acs_user_id` | `String(512)` | Their ACS communication user id (`8:acs:…`). Minted once via `CommunicationIdentityClient`. |
| `created_at` | `DateTime(tz)` | When minted. |

Race-tolerant: concurrent callers may both mint an ACS identity, but the unique `google_sub` means one
is stored and the other becomes an unused orphan; the winning id is returned to both.

### `meetingapp_threads` and `meetingapp_thread_members`

A 1:1 conversation is created once and reused, keyed by `pair_key`.

| `meetingapp_threads` | Type | Notes |
| ------ | ---- | ----- |
| `thread_id` | `String(512)` PK | The ACS chat thread id. |
| `pair_key` | `String(600)` unique | The two participants' subs sorted and `\|`-joined — the dedupe key (null reserved for future group threads). |
| `topic` | `String(400)` | Thread topic (the other person's name). |
| `created_by` | `String(255)` | Creator's sub. |
| `created_at` | `DateTime(tz)` | Newest-first ordering for the thread list. |

| `meetingapp_thread_members` | Type | Notes |
| ------ | ---- | ----- |
| `thread_id` | `String(512)` PK¹ | Composite PK with `google_sub`. |
| `google_sub` | `String(255)` PK¹ | A member of the thread. Indexed for "my threads". |

Membership is the authorization gate for messages: `list_messages`/`send_message` raise
`PermissionError` (→ `403`) unless the caller is in `thread_members`.

## Server modules

- **`identity.py`** — `current_user() -> dict|None`, `is_enabled() -> bool`, `dev_preview_active() -> bool`. Preview stand-in `{sub:"dev-preview", email:"preview@meetingapp.local", name:"Preview User"}`.
- **`directory.py`** — `remember(user)` (idempotent upsert, best-effort), `search(query)` (real users only; `[]` when the DB is unreachable). `DIRECTORY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)`.
- **`acs.py`** — `is_configured()`, `endpoint()`, `get_or_create_identity(sub)`, `issue_token(sub)` (chat+voip), `get_or_create_thread(me_sub, other_directory_id)` (dedup on `pair_key`, creates the ACS thread server-side as the caller with both participants), `list_threads(me_sub)`, `list_messages(me_sub, thread_id)` and `send_message(me_sub, thread_id, content, display_name)` (both membership-gated). `ACS_ERRORS = (AzureError, SQLAlchemyError, OSError, RuntimeError, ValueError)`; connection string parsed for `endpoint`/`accesskey`; `TOKEN_SCOPES = [CHAT, VOIP]`.
- **`schema.py`** — the four tables, `ensure_schema()` (lazy, lock-guarded, concurrent-creator tolerant), `TABLE_PREFIX = "meetingapp_"`.
- **`fixtures.py`** — `CHATS = {pinned:[], recent:[]}` (legacy), `CALENDAR_DAY_LABEL = ""`, `CALENDAR_EVENTS = []`.

## Client modules

`meetingapp.js` (ES module) reads server-decided state from `data-*` on `.ma-root`, reveals the gate
or the app, hydrates the current-user avatars, and wires the six bottom tabs (hash routing). It:

- fetches `/config` to learn `chat`/`calling` availability, and (if calling) brings up the ACS
  **call agent** ~1.2 s after paint so incoming calls are received, without prompting for the mic
  until a call is placed/answered;
- renders the **thread list** from `/api/threads` (or a "No chats yet." empty state), and runs the
  debounced People search against `/api/people`, each result carrying **Message** and **Call**
  buttons (gated on the `chat`/`calling` flags);
- **Message** → `POST /api/threads` → opens the **conversation overlay**, then polls
  `GET …/messages` every 2.5 s and sends via `POST …/messages`; messages render right/left by the
  `mine` flag;
- **Call** → `POST /api/acs/identity` to resolve the target, lazily `import()`s
  `@azure/communication-calling` + `@azure/communication-common` from `esm.sh`, builds an
  `AzureCommunicationTokenCredential` with a `tokenRefresher` (re-fetches `/api/acs/token`), and
  `startCall`s; the **call overlay** shows Calling/Ringing/Connected with mute and hang-up, and an
  accept button for incoming calls;
- builds the **real current week** and month via `buildWeek()` and lays out the calendar timeline
  lazily (`CAL_START_HOUR = 8`..`CAL_END_HOUR = 20`).

CDN module URLs are pinned: `@azure/communication-common@2.3.1` and
`@azure/communication-calling@1.34.1` from `esm.sh`. CSS uses `:has(.ma-root)` to scope shared-shell
overrides to this page; all classes are `.ma-`-prefixed.

**Mobile viewport lock (phone-style, non-zooming).** The app is a fixed phone column, not a
scrollable document, so two things are pinned:

- The zoom-locked viewport (`maximum-scale=1, user-scalable=no, viewport-fit=cover`) is emitted by
  `base.html` for **every** app platform-wide (a hard requirement — see AGENTS.md; `pwa.VIEWPORT`),
  so there is no per-page `<meta name="viewport">` override here.
  Combined with **16 px** `.ma-search-input` / `.ma-composer-input` font sizes, this stops mobile
  Safari zooming when a field is focused. Inputs below 16 px are what trigger the focus-zoom, so keep
  them ≥16 px.
- `html`/`body` are `overflow:hidden` (scoped via `:has(.ma-root)`) and the phone column (`.ma-root`)
  is `position:fixed` and sized/anchored to the **visual viewport**, not `100dvh`.
  `syncViewportHeight()` writes `visualViewport.height` into `--ma-vh` and `visualViewport.offsetTop`
  into `--ma-vtop` (applied as `height: var(--ma-vh)` + `transform: translateY(var(--ma-vtop))`) on
  every `visualViewport` resize/scroll, on `orientationchange`, and a few times after any input gains
  focus (iOS settles `offsetTop` a beat late). Both fall back to a static full-height layout without
  JS. When the on-screen keyboard opens it shrinks **and shifts** the visual viewport; iOS ignores
  `overflow:hidden` and scrolls the document to lift the focused field above the keyboard, so tracking
  `offsetTop` and translating the fixed app by it keeps the app aligned to the visible area — the
  header and tab bar stay pinned (both `flex-shrink:0`) and only `.ma-msgs` scrolls, so the top never
  gets cut off while typing.
- **The safe-area inset goes on the header and the gate, never on `.ma-root`.** The platform viewport
  sets `viewport-fit=cover` (see AGENTS.md), so the page starts at the physical top of the display and
  `.ma-root` — `position: fixed; top: 0` — puts the conversation header under the Dynamic Island.
  Padding `.ma-root` itself would **overflow**: its children are sized against the fixed `--ma-vh`
  above, so any padding is added to that height rather than absorbed by it, and the tab bar goes off
  the bottom of the screen. So `.ma-head` takes `padding-top: calc(0.55rem + var(--safe-top))` and the
  sign-in gate (`.ma-gate`, a full-bleed flex box that is not inside `.ma-root`) takes
  `padding: calc(2rem + var(--safe-top)) 2rem calc(2rem + var(--safe-bottom))`. Use the `--safe-top`
  token rather than a bare `env()` — Chromium resolves the `env()` to `0`, so an inline one cannot be
  checked, whereas a test can override the token and measure the shift (`check_safearea.py`).

## Configuration

MeetingApp reuses the platform's `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `FLASK_SECRET_KEY` and
`DATABASE_URL`, plus one platform service:

| Variable | Effect |
| -------- | ------ |
| `COMMUNICATION_SERVICES_CONNECTION_STRING` | ACS connection string (`endpoint=…;accesskey=…`). Enables real chat and calling. Unset → `chat`/`calling` report `false` and those features hide. Set in the repo-root `.env` **and** on App Service. |
| `MEETINGAPP_DEV_PREVIEW` | `=1` signs you in as a synthetic **Preview User** so the UI can be viewed without Google credentials. Production-inert (see below). |

Python deps: `azure-communication-identity==1.5.0` (identity + tokens) and
`azure-communication-chat==1.3.0` (server-side threads/messages) in `webapp/requirements.txt`. Pin
identity at ≥1.1.0 — the older `1.0.1` imports the removed `six` module and fails at import.

**The preview is production-inert.** `dev_preview_active()` returns true only when **all three** hold:
`MEETINGAPP_DEV_PREVIEW=1`, `auth.is_configured()` is **False**, and `WEBSITE_HOSTNAME` is **unset**
(App Service always sets it). In production Google is configured and `WEBSITE_HOSTNAME` is set, so the
preview can never activate on a deployed host. While active it also writes a `g-dev-preview` row.

## Degradation

| Missing | Result |
| ------- | ------ |
| Google credentials | `enabled:false`; the gate shows "sign-in unavailable"; the rest of the site is unaffected. |
| Signed out | `signedIn:false`; the gate shows the sign-in screen; data endpoints return `401`. |
| Database | `persists:false`; real people are not remembered; `search()` returns nothing; ACS thread/token endpoints degrade (`/api/threads` → `{threads:[]}`, token → `503`) since identities/threads live in the DB. `RuntimeError` from an unconfigured engine is caught, not surfaced. |
| ACS connection string | `chat:false`, `calling:false`; the Message/Call buttons are not rendered, the chat list stays empty, and ACS endpoints return `503` (or `{threads:[]}` for the list). Directory and Calendar are unaffected. |
| Non-member touches a thread | `403 {"error":"forbidden"}` — membership in `meetingapp_thread_members` is enforced server-side before any ACS call. |

## Deployment

To work in production on App Service (**PhuPrototype**), the platform must have `FLASK_SECRET_KEY`,
`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `COMMUNICATION_SERVICES_CONNECTION_STRING` set (the ACS
string is already an App Service setting per the repo guide), and the Google OAuth client must list the
redirect URI `https://appbunker.org/auth/callback`. Oryx installs the two `azure-communication-*` deps
from `requirements.txt`. `MEETINGAPP_DEV_PREVIEW` must stay unset in production (and is inert there).

## Rebuild order

1. `schema.py` — the four tables + `ensure_schema()`. Verify `import app` still resolves the WSGI callable.
2. `directory.py` — `remember()`/`search()`, real-only.
3. `identity.py` — identity + preview.
4. `acs.py` — connection parsing, identity/token, thread get-or-create, message list/send. Verify with two synthetic people: mint tokens, create a 1:1 thread, send/read a message, confirm dedupe and that a non-member is blocked.
5. `api.py` — all endpoints; confirm `401` signed out, `503` when ACS off, `403` for non-members.
6. `__init__.py` — blueprint + page route; register in `app.py`; add the `SubApp` to `registry.py`.
7. Template, CSS, JS — the shell, conversation overlay, call overlay, and behaviour. Verify the ACS SDKs import from `esm.sh` in a real browser (chat SDK does **not** — that is why chat is server-proxied).
8. Verify end to end: signed-out endpoints `401`; with `MEETINGAPP_DEV_PREVIEW=1`, `/config` shows `chat/calling:true`; People search shows Message/Call; Message opens a conversation and a sent message renders; Call opens the call overlay after resolving the ACS id.

## Known gaps

- **Real audio calling is not verified end to end here.** Token scope, SDK load, agent creation,
  identity resolution, `startCall` and the overlay are all verified in a real browser, but a headless
  environment cannot complete a two-party audio call. Incoming-call handling is wired but only
  smoke-tested. Caller name on an incoming call shows a generic "Incoming call" (the ACS id is not
  mapped back to a directory name on the client).
- **Chat is poll-based (2.5 s), not push.** The `@azure/communication-chat` realtime signaling SDK
  does not load via `esm.sh` (broken `communication-signaling` export), so there are no live
  notifications; new messages appear on the next poll. Read receipts, typing indicators, unread
  counts, attachments, and group (3+) threads are not implemented — threads are strictly 1:1.
- **The Chat tab badge** (`#ma-chat-badge`) is present but never populated — there is no unread-count
  source yet.
- **Calendar is an empty shell** — real current week/month, no events; `?date=` is accepted but ignored.
- **The real Google sign-in flow has not been exercised end to end locally** (no OAuth client on the
  dev machine); verified via an injected test-client session and the local preview. Directory upsert,
  cross-user search, ACS thread/message flow *are* verified against local Postgres + the live ACS
  resource.
- **The People directory starts empty** and grows one row per real sign-in; a lone user sees nobody
  (they are excluded from their own results).
- **`:has()` CSS** is relied on for shell scoping — fine for a prototype, assumes a modern browser.
- The preview writes a `g-dev-preview` person row (and, on first chat/call, a `dev-preview` ACS
  identity) to whatever database is configured locally.
