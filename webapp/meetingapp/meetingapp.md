# MeetingApp

A mobile-Microsoft-Teams-style meeting client, gated behind Google sign-in, with real functionality
underneath the visuals: a **single shared tenant directory**, **real 1:1 chat** and **1:1 voice
calling**, and a complete **meeting lifecycle** — schedule, join code, prejoin, lobby, group call,
roster, hands, reactions and meeting chat. Everything real is powered by PostgreSQL plus Azure
Communication Services (ACS).

Served at `/meetingapp`. Blueprint name `meetingapp`. Owns **nine** tables, all prefixed
`meetingapp_`: `meetingapp_people` (the directory), `meetingapp_acs_users` (person → ACS identity),
`meetingapp_threads` + `meetingapp_thread_members` (deduplicated 1:1 chat threads), and
`meetingapp_meetings`, `meetingapp_meeting_members`, `meetingapp_lobby_requests`,
`meetingapp_meeting_messages`, `meetingapp_meeting_events` (the meeting domain).

## What it does, and what is real

Four things are genuinely functional.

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
4. **Meetings** — the whole lifecycle, and the reason most of this document exists. Schedule a
   meeting (or "Meet now"), invite people from the directory, share a `xxx-xxxx-xxx` join code or a
   link, join through a **prejoin** screen, wait in a **lobby** until an organizer admits you, then
   sit in a real **ACS group call** with a live roster, presence, raised hands, reactions and
   in-meeting chat. The **Calendar** is now backed by those real meetings (Day timeline and Agenda),
   not by fixtures.

The meeting features are the *MVP vertical slice* of a much larger specification. What was
deliberately left out — captions, recording, an AI assistant, guest invites — is listed under
[Known gaps](#known-gaps) and reported as `false` by `/config` rather than silently omitted.

## File map

| File | Owns |
| ---- | ---- |
| `__init__.py` | Blueprint + the single page route. Upserts the caller into the directory, then renders the shell. Registers the API last. |
| `identity.py` | Who is signed in. Wraps `auth.current_user()` and adds the **production-inert local preview**, including the `?dev_as=` second identity (see Configuration). Every route reads identity through here. |
| `api.py` | The JSON API: `/config`, `/api/me`, `/api/people`, `/api/chats`, `/api/calendar`, the 16 `/api/meetings*` routes, and the ACS endpoints (`/api/acs/token`, `/api/acs/identity`, `/api/threads` [GET/POST], `/api/threads/<id>/messages` [GET/POST]). Thin by design — all meeting authorization lives in `meetings.py`. |
| `meetings.py` | **The meeting domain.** Lifecycle state machine, roles and capabilities, join codes, the lobby, the ACS join grant, presence, hands, reactions, meeting chat, the event stream, and the calendar-day projection. ~1190 lines; the largest and most load-bearing module. |
| `errors.py` | `AppError` + the `CATALOG` of 17 stable error codes → `(status, retryable, message)`, and the blueprint error handler. The client branches on `code`, never on prose. |
| `acs.py` | All Azure Communication Services logic: identity minting/mapping **scoped per resource**, token issuance (chat+voip), 1:1 thread get-or-create with dedupe, and server-proxied message list/send — all driven by the shared `acs_pool.Pool` so a dead resource fails over to the backup. |
| `directory.py` | The directory feature: `remember()` (upsert on visit) and `search()` (tenant search over real users only; returns nothing when the DB is down). |
| `schema.py` | The nine tables + lazy `ensure_schema()`. |
| `fixtures.py` | Legacy holder for the old `/api/chats` payload (`CHATS`, empty). The calendar no longer reads it. |
| `templates/meetingapp/index.html` | The whole shell: SVG sprite, sign-in gate, Chat/Calendar/Meet views, bottom tab bar, and the overlays — conversation, call, **sheet**, **prejoin**, **stage**, **roster panel**, **meeting-chat panel**, **toast**. Server decides gate-vs-app via `data-*` on `.ma-root`. |
| `static/css/meetingapp.css` | `.ma-`-prefixed Teams-mobile styling (~1680 lines), incl. every overlay and the video-tile rules. Uses `:has(.ma-root)` to make `.shell` full-bleed and hide shared chrome on this page only. |
| `static/js/meetingapp.js` | Client (~1880 lines): boot/gate logic, tab hash-routing, directory/thread/calendar rendering, the conversation (poll/send), the calling flow, and the whole meetings client (schedule, join, prejoin, stage, state polling, roster, hands, reactions, meeting chat). `boot()` is deliberately the **last statement** in the file. |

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
  API -->|/api/meetings*, /api/calendar| Meet[meetings.py]
  Meet --> MTbl[(meetings + members + lobby + messages + events)]
  Meet -->|join grant only| ACS
  API -->|/api/threads, /api/*/messages, token, identity| ACS[acs.py]
  ACS --> Ident[(meetingapp_acs_users)]
  ACS --> Thr[(meetingapp_threads + thread_members)]
  ACS -->|CommunicationIdentityClient / ChatClient| Azure[(Azure Communication Services)]
  Browser -.->|voip token + WebRTC group call| Azure
```

Sign-in is **not** owned by this app. The platform provides Google OIDC once at the site root
(`webapp/auth.py`, routes under `/auth/*`), and the session cookie set at `/` is sent to every app.
MeetingApp only *reads* identity (`auth.current_user()`), never authenticates itself — which is why
there are no `/meetingapp/auth/*` routes. `identity.py` is the single choke point that decides who
the caller is, so the local preview is honoured consistently across the page and every endpoint.

The page route is intentionally thin: upsert the caller into the directory (best-effort), render one
template. Everything dynamic is fetched by the client from the JSON API.

### The four decisions that shape the meeting domain

These were taken deliberately and are the things most likely to be re-litigated by someone rebuilding
this. Each has a real cost, recorded honestly.

| Decision | What was chosen | Why, and what it costs |
| -------- | --------------- | ---------------------- |
| **Stack** | The existing Flask app, one blueprint, no build step | The source specification proposed a TypeScript monorepo. This repo's whole premise is one Flask process serving many apps, and a second stack would buy nothing here. |
| **Identity** | Platform Google OIDC, one global tenant, no guest invites | The user's explicit constraint. Everyone who can sign in is a member of the one tenant, so "invite" means *pick a person from the directory* — there is no email-invite or anonymous-guest path at all. |
| **Call topology** | A plain **ACS group call**, keyed by a server-generated GUID | ACS *Rooms* is the right answer and was rejected: its Call Automation transcription was preview, and the house rule forbids a preview capability becoming a production dependency. **The cost is real and is not hidden:** a group-call GUID is a *bearer capability*. Anyone who obtains it can enter the media session even if they were never admitted, and `remove_member` cannot eject them from ACS — it only removes them from *our* roster. Moving to Rooms is the only real fix. |
| **Event transport** | Database-backed polling with `BIGSERIAL` cursors, 2.5 s | No WebSocket fan-out and no Redis. Acceptable **only** because AGENTS.md declares the one-worker / one-instance invariant, which also makes the in-process reaction rate limiter correct. Under two workers the polling still works; the rate limiter silently doubles. |

### Authorization, in one sentence

**Role is read from `meetingapp_meeting_members`, never from request JSON**, and every mutating call
goes through `capabilities_for(role)`. That is the entire authorization model; there is no second
path.

### Meeting lifecycle

`status` stores only four values. **`open` is derived, never stored** — a meeting is joinable while
its status is `scheduled` or `in_progress` *and* `now <= ends_at + JOIN_GRACE` (4 h), so a meeting
that overruns does not lock its participants out and no background job is needed to "open" anything.

```mermaid
stateDiagram-v2
  [*] --> scheduled: create
  scheduled --> in_progress: first member joins
  scheduled --> cancelled: cancel (organizer)
  in_progress --> ended: end (organizer/co-organizer)
  cancelled --> [*]
  ended --> [*]
```

Ending is idempotent — re-ending an ended meeting succeeds rather than conflicting, because two
organizers pressing End at once is normal.

### Admission and the lobby

```mermaid
stateDiagram-v2
  [*] --> waiting: request_join, policy says wait
  [*] --> admitted: request_join, policy lets you straight in
  waiting --> admitted: organizer admits
  waiting --> denied: organizer denies
  admitted --> [*]: join-grants -> in the call
  denied --> [*]: LOBBY_DENIED
```

`admission` is one of `everyone` (nobody waits), `invited` (members skip the lobby, strangers wait —
the default), or `organizer` (only the organizer skips). The lobby row's primary key is
`(meeting_id, google_sub)`, so **admit/deny is idempotent by construction**: two organizers racing
produce one terminal result, and the loser is told `decided: false`.

**A person waiting in the lobby must not see the room.** `state()` therefore has an access ladder:

| Caller | Gets |
| ------ | ---- |
| Removed member | `AUTH_FORBIDDEN` |
| No role, no lobby row | `AUTH_FORBIDDEN` |
| No role, has a lobby row | A **minimal waiting-room projection**: the meeting plus their own `lobbyState`, with empty roster, lobby, events and messages |
| Has a role | The full projection |

Separately, events that carry lobby identities are marked `privileged` in the database and **removed**
from a non-privileged viewer's projection rather than merely hidden client-side — a single broadcast
payload must never contain data a subscriber is not allowed to see. `lobbyCount` is still truthful for
everyone; only the identities are withheld.

### Why `join-requests` and `join-grants` are two routes

Asking to join and being handed the media locator are different authority decisions, so they are
different routes. `POST …/join-requests` answers `admitted` / `waiting` / `denied` and **never**
returns a token. `POST …/join-grants` is the *only* place the ACS group id leaves the server, and it
runs the admission check again at the moment of issue. A client that polls the lobby therefore cannot
accumulate a grant it was not entitled to.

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
leak content.

**Two error conventions coexist**, and that is deliberate rather than accidental. The older
directory/chat/calling endpoints return a plain `{"error": "…"}` with a status. Every
`/api/meetings*` route instead returns the **typed envelope** from `errors.py`, so the client branches
on a stable code:

```json
{ "error": { "code": "LOBBY_DENIED", "message": "You were not admitted to the meeting.",
             "retryable": false, "correlationId": "9f2c1ab77e40" } }
```

The private `detail` is logged and **never** serialised. The full catalog:

| Code | Status | Retryable | Meaning |
| ---- | ------ | --------- | ------- |
| `AUTH_REQUIRED` | 401 | no | Not signed in. |
| `AUTH_FORBIDDEN` | 403 | no | Not a participant, or removed. |
| `ROLE_FORBIDDEN` | 403 | no | Signed in and present, but the role lacks the capability. |
| `MEETING_NOT_FOUND` | 404 | no | Unknown id or join code. |
| `MEETING_CANCELLED` | 409 | no | — |
| `MEETING_ENDED` | 409 | no | — |
| `LOBBY_DENIED` | 403 | no | An organizer denied admission. |
| `LOBBY_TIMEOUT` | 408 | yes | Nobody admitted you in time. |
| `VALIDATION_FAILED` | 400 | no | Bad title, times, admission policy, role or reaction. |
| `CONFLICT` | 409 | yes | Optimistic-concurrency clash on `version`. |
| `RATE_LIMITED` | 429 | yes | Reactions faster than `REACTION_INTERVAL`. |
| `ACS_TOKEN_FAILED` | 503 | yes | ACS could not mint a token for the join grant. |
| `CALL_CONNECT_FAILED` | 502 | yes | Reserved for the client's call-failure reporting. |
| `DEPENDENCY_UNAVAILABLE` | 503 | yes | The database (or another dependency) is unreachable. |
| `CAPTIONS_UNAVAILABLE` | 503 | no | Deferred feature. |
| `RECORDING_UNAVAILABLE` | 503 | no | Deferred feature. |
| `AI_UNAVAILABLE` | 503 | no | Deferred feature. |

### Page, config and directory

| Route | Method | Auth | Response |
| ----- | ------ | ---- | -------- |
| `/meetingapp/` | GET | none | `200` HTML shell. Signed out → sign-in gate; Google unconfigured → "sign-in unavailable" gate; signed in → the app. |
| `/meetingapp/config` | GET | none | `{ enabled, signedIn, persists, chat, calling, meetings, meetingMedia, captions, recording, assistant }` — all booleans. |
| `/meetingapp/api/me` | GET | required | `{ sub, name, given_name, email, picture }`, or `401` |
| `/meetingapp/api/people?q=` | GET | required | `{ query, people: [ {id, name, email, given_name, picture, is_sample} ] }`. Excludes the caller. `401` when signed out. |
| `/meetingapp/api/chats` | GET | required | `{ pinned: [], recent: [] }` — legacy/unused; 1:1 chat comes from ACS. `401` when signed out. |
| `/meetingapp/static/<path>` | GET | none | Static assets. |

### Meetings

Every route requires a signed-in caller. `<meeting_id>` is a 32-hex id; `<target_sub>` is a Google
`sub`. Bodies are JSON.

| Route | Method | Body / params | Success | Notable errors |
| ----- | ------ | ------------- | ------- | -------------- |
| `/api/meetings` | GET | `?days=` (1–60, default 7) | `200 {meetings: [meeting]}` — window is *yesterday* → `now + days`; **cancelled meetings are excluded**. Each carries `_time`-free raw fields. DB down → `{meetings: []}`, not an error. | — |
| `/api/meetings` | POST | `{title, startsAt, endsAt, admission, invitees: [sub\|g-sub], instant}` | `201 {meeting…}` | `VALIDATION_FAILED` (empty/300+ title, end ≤ start, unknown admission) |
| `/api/meetings/resolve` | **POST** | `{code}` | `200 {meeting…}` | `MEETING_NOT_FOUND` |
| `/api/meetings/<id>` | GET | — | `200 {meeting…}` | `MEETING_NOT_FOUND`, `AUTH_FORBIDDEN` |
| `/api/meetings/<id>` | PATCH | `{version, title?, admission?, startsAt?, endsAt?}` | `200 {meeting…}` | `CONFLICT` on a stale `version`, `ROLE_FORBIDDEN` (needs `meeting.edit`) |
| `/api/meetings/<id>/cancel` | POST | — | `200 {meeting…}` | `ROLE_FORBIDDEN` (organizer only) |
| `/api/meetings/<id>/end` | POST | — | `200 {meeting…}`; idempotent | `ROLE_FORBIDDEN` (organizer/co-organizer) |
| `/api/meetings/<id>/state` | GET | `?since=`&`?msgSince=` | `200` the full projection (below) | `AUTH_FORBIDDEN` |
| `/api/meetings/<id>/join-requests` | POST | — | `200 {state: "admitted"\|"waiting"\|"denied", meeting}` | `MEETING_ENDED`, `MEETING_CANCELLED` |
| `/api/meetings/<id>/join-grants` | POST | — | `200 {groupId, token, userId, endpoint, expiresOn}` | `LOBBY_DENIED`, `AUTH_FORBIDDEN`, `ACS_TOKEN_FAILED` |
| `/api/meetings/<id>/lobby/<sub>` | POST | `{decision: "admit"\|"deny"}` | `200 {state, sub, decided}` | `VALIDATION_FAILED` (other decision), `ROLE_FORBIDDEN` (needs `lobby.decide`) |
| `/api/meetings/<id>/leave` | POST | — | `200 {left: true}`; idempotent | — |
| `/api/meetings/<id>/hand` | **PUT** | `{raised: bool}` | `200 {handRaised: bool}` | `AUTH_FORBIDDEN` |
| `/api/meetings/<id>/reactions` | POST | `{reaction}` | `200 {reaction}` | `VALIDATION_FAILED` (unknown), `RATE_LIMITED` |
| `/api/meetings/<id>/messages` | POST | `{body, clientKey?}` | `201 {seq, duplicate}` | `VALIDATION_FAILED` (empty or >4000 chars) |
| `/api/meetings/<id>/members/<sub>` | PATCH | `{role}` | `200 {sub, role}` | `ROLE_FORBIDDEN` (needs `member.role`), `VALIDATION_FAILED` (unknown role, or the organizer) |
| `/api/meetings/<id>/members/<sub>` | DELETE | — | `200 {sub, removed: true}` | `ROLE_FORBIDDEN` (needs `member.remove`), `VALIDATION_FAILED` (the organizer cannot be removed) |
| `/api/calendar` | GET | `?date=YYYY-MM-DD`&`?offset=` | `200 {date, label, events: [calendar event]}` | DB down → an empty day, not an error |

`offset` is the browser's `Date.getTimezoneOffset()` — **minutes west of UTC**, so `420` is UTC−7.
The server normalises every stored timestamp to UTC before applying it; see the note under
[Known gaps](#known-gaps) about the bug this replaced.

### Response shapes

- **meeting** — `{ id, code, title, startsAt, endsAt, status, open, admission, version,
  organizer: {sub, name} }`. `startsAt`/`endsAt` are ISO-8601 **with offset**. `open` is derived.
- **member** — `{ sub, name, email, picture, role, state, present, handRaised, handRaisedAt }`.
  `present` means `state == "joined"` **and** a heartbeat within `PRESENCE_TTL` (45 s).
- **message** — `{ seq, sub, name, body, at, mine }`. The field is **`body`**, not `text`.
- **event** — `{ seq, type, actor: {sub, name}, payload, at }`.
- **calendar event** — `{ id, meetingId, code, title, subtitle, category, status, open, start, end,
  tentative, column, columns }`. `start`/`end` are `"H:MM"` on a **24-hour** clock, measured from the
  local day's start (so a meeting clipped at midnight reads `24:00`, not `0:00`); `column`/`columns`
  place overlapping meetings side by side; `category` is `live` while in progress, else `meeting`.
- **state** — one poll for the whole screen:

  ```json
  { "meeting": {…}, "me": { "sub", "name", "role", "state", "lobbyState", "handRaised",
                            "capabilities": ["chat.post", …] },
    "roster": [member], "presentCount": 3,
    "lobby": [ {sub, name, email, picture, requestedAt} ], "lobbyCount": 1,
    "events": [event], "seq": 128,
    "messages": [message], "messageSeq": 44 }
  ```

  **Capabilities are a list inside `me`**, not a top-level map. Cursors are `seq` / `messageSeq` and
  are echoed back as `?since=` / `?msgSince=`; when a page is empty the previous cursor is returned
  unchanged so a client never rewinds.

### Roles and capabilities

Four roles, eleven capabilities. This table *is* `CAPABILITIES` in `meetings.py`.

| Capability | organizer | co-organizer | presenter | attendee |
| ---------- | :-------: | :----------: | :-------: | :------: |
| `meeting.edit` | ✅ | | | |
| `meeting.cancel` | ✅ | | | |
| `meeting.end` | ✅ | ✅ | | |
| `lobby.view` | ✅ | ✅ | | |
| `lobby.decide` | ✅ | ✅ | | |
| `member.role` | ✅ | | | |
| `member.remove` | ✅ | ✅ | | |
| `content.share` | ✅ | ✅ | ✅ | |
| `chat.post` | ✅ | ✅ | ✅ | ✅ |
| `hand.raise` | ✅ | ✅ | ✅ | ✅ |
| `reaction.send` | ✅ | ✅ | ✅ | ✅ |

Exact spellings matter and are easy to get wrong: the admission policies are
`everyone | invited | organizer` (**not** `organizer_only`), the reactions are
`like | love | applause | laugh | surprised | sad` (**`love`, not `heart`**), and the lobby capability
is **`lobby.decide`**, not `lobby.admit`.

### Event stream

Twelve types, all appended to `meetingapp_meeting_events` and returned by `state()`:
`meeting.created`, `meeting.updated`, `meeting.cancel`, `meeting.end`, `member.joined`,
`member.left`, `member.removed`, `member.role`, `hand.raised`, `hand.lowered`, `reaction`, and the
three lobby types `lobby.waiting`, `lobby.admitted`, `lobby.denied`. The lobby types are written with
`privileged=True`.

### ACS (1:1 chat and calling)

ACS endpoints return `503 {"error":"chat unavailable"|"calling unavailable"}` when ACS or the
database is missing (never `500`), and `403 {"error":"forbidden"}` when a caller touches a thread they
are not a member of.

| Route | Method | Auth | Response |
| ----- | ------ | ---- | -------- |
| `/meetingapp/api/acs/token` | GET | required | `{ userId, token, expiresOn, endpoint, resource }` — a short-lived ACS token scoped **chat + voip** for the caller's minted identity. `endpoint`/`resource` name the ACS resource that actually minted it, which is not necessarily the configured primary. `503` when ACS unavailable. |
| `/meetingapp/api/acs/identity` | POST | required | Body `{ id }` (a directory id `g-<sub>`). → `{ acsUserId }` for that person (minted if new), used to place a call. `400` invalid target, `503` when ACS unavailable. |
| `/meetingapp/api/threads` | GET | required | `{ threads: [ {threadId, topic, other:{id,name,email,picture}} ] }`, newest first. Returns `{threads:[]}` (not an error) when ACS/DB unavailable. |
| `/meetingapp/api/threads` | POST | required | Body `{ id }` (target directory id). Gets-or-creates the deduped 1:1 thread. → `{ threadId, topic, other }`. `400` invalid/missing target, `503` when ACS unavailable. |
| `/meetingapp/api/threads/<thread_id>/messages` | GET | required | `{ messages: [ {id, content, senderId, senderDisplayName, createdOn, mine} ] }`, oldest first. `403` if not a member, `503` when ACS unavailable. |
| `/meetingapp/api/threads/<thread_id>/messages` | POST | required | Body `{ content }`. Sends as the caller. → `201 { id }`. `400` empty, `403` if not a member, `503` when ACS unavailable. |

`<thread_id>` uses a `path` converter (ACS thread ids contain `:` and `@`); the client
`encodeURIComponent`s it.

`/config` flags are independent and each capability disables only itself:

- `enabled` — `identity.is_enabled()`: Google configured **or** local preview active. False → gate shows "sign-in unavailable".
- `signedIn` — `identity.current_user() is not None`.
- `persists` — `db.is_configured()`: false → real people are not remembered and search returns nothing.
- `chat` / `calling` — `acs.is_configured()`: false → the Message/Call buttons are not rendered and the chat list stays empty. True when **either** the primary or the backup ACS resource is configured.
- `acsResources` — one entry per configured ACS resource: `{name, role, endpoint, healthy, cooldownSeconds}`. Purely diagnostic, and the only way a silent failover becomes visible; no key is ever exposed, and the endpoint is already handed to the browser with every minted token.
- `meetings` — `db.is_configured()`: false → the Meet tab explains that meetings need the database.
- `meetingMedia` — database **and** ACS: false → a meeting can still be scheduled and its lobby run, but the join grant reports `ACS_TOKEN_FAILED`.
- `captions` / `recording` / `assistant` — always `false` today. **Declared rather than omitted**, so a stale client cannot read silence as "yes".

### Load-bearing constants

| Constant | Value | Why |
| -------- | ----- | --- |
| `JOIN_GRACE` | 4 h | A meeting that overruns must not lock people out; `open` stays true this long past `ends_at`. |
| `PRESENCE_TTL` | 45 s | ~18× the 2.5 s poll — long enough to survive a missed poll or a backgrounded tab, short enough that a closed laptop drops off the roster. A `leave` request is never guaranteed to arrive. |
| `REACTION_INTERVAL` | 0.7 s | Per-person floor between reactions. Enforced in an in-process dict, so it is exactly correct under one worker and only approximate under more. |
| `INSTANT_DURATION` | 1 h | The window given to a "Meet now" meeting. |
| `MAX_TITLE` / `MAX_MESSAGE` | 300 / 4000 chars | Matches the column widths. |
| `MAX_PAGE` | 200 | Caps roster, events and message pages so one poll cannot return an unbounded body. |
| `STATE_POLL_MS` (client) | 2500 | The event transport. Paired with the cursors so each poll returns only the delta. |
| `CAL_START_HOUR` … `CAL_RIGHT_PAD` | 8, 20, 60 px/h, 52, 12 | The Day timeline's geometry, shared by the server layout and the client renderer. |

## Database

Nine tables, all `meetingapp_`-prefixed, on one `MetaData`, created together lazily on first use and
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
| `google_sub` | `String(255)` PK¹ | The person. |
| `resource` | `String(64)` PK¹ | Which ACS resource minted the id — the endpoint's first host label (`acspay`). |
| `acs_user_id` | `String(512)` | Their ACS communication user id (`8:acs:…`). Minted once **per resource** via `CommunicationIdentityClient`. |
| `created_at` | `DateTime(tz)` | When minted. |

¹ Composite primary key. **`resource` is part of the key because an ACS identity is only valid on the
resource that minted it** — a primary-issued id is a 401 on the backup. Each resource therefore keeps
its own row, so failing over mints a fresh identity and failing back finds the original rather than
orphaning it. `schema.ensure_schema` migrates a pre-failover database in place (gate: the column is
absent), backfilling existing rows with the pool's primary, where they were in fact minted.

Race-tolerant: concurrent callers may both mint an ACS identity, but the unique `(google_sub,
resource)` means one is stored and the other becomes an unused orphan; the winning id is returned to
both.

### `meetingapp_threads` and `meetingapp_thread_members`

A 1:1 conversation is created once and reused, keyed by `pair_key` **within a resource**.

| `meetingapp_threads` | Type | Notes |
| ------ | ---- | ----- |
| `thread_id` | `String(512)` PK | The ACS chat thread id. |
| `pair_key` | `String(600)` | The two participants' subs sorted and `\|`-joined — the dedupe key (null reserved for future group threads). |
| `resource` | `String(64)` | Which ACS resource the thread lives on. Unique index `ux_meetingapp_threads_resource_pair` on `(resource, pair_key)`. |
| `topic` | `String(400)` | Thread topic (the other person's name). |
| `created_by` | `String(255)` | Creator's sub. |
| `created_at` | `DateTime(tz)` | Newest-first ordering for the thread list. |

| `meetingapp_thread_members` | Type | Notes |
| ------ | ---- | ----- |
| `thread_id` | `String(512)` PK¹ | Composite PK with `google_sub`. |
| `google_sub` | `String(255)` PK¹ | A member of the thread. Indexed for "my threads". |

Membership is the authorization gate for messages: `list_messages`/`send_message` raise
`PermissionError` (→ `403`) unless the caller is in `thread_members`.

**A thread is pinned to its resource.** It exists on the one that created it and nowhere else, so
reads and writes use `acs_pool.Pool.run_on` with no failover — retrying elsewhere would turn a plain
outage into a 404 about a thread the user can see in their list. `list_threads` is a pure database
read (so it works during an outage) and omits threads whose resource is no longer configured, rather
than listing entries that cannot be opened.

### `meetingapp_meetings`

| Column | Type | Notes |
| ------ | ---- | ----- |
| `id` | `String(40)` PK | 32-hex, server-generated. |
| `code` | `String(16)` unique | The human join code, `xxx-xxxx-xxx`. |
| `organizer_sub` | `String(255)` | Indexed. |
| `organizer_name` | `String(200)` | Denormalised so a meeting renders without a directory join. |
| `title` | `String(300)` | |
| `starts_at`, `ends_at` | `DateTime(tz)` | `starts_at` indexed — the range query drives every list. |
| `status` | `String(20)` | `scheduled \| in_progress \| ended \| cancelled`. **`open` is not stored.** |
| `admission` | `String(20)` | `everyone \| invited \| organizer`. |
| `acs_group_id` | `String(64)` | The group-call GUID. Released only by `join_grant()`. |
| `version` | `Integer` | Optimistic concurrency; a stale `PATCH` gets `CONFLICT`. |
| `created_at`, `updated_at`, `started_at`, `ended_at` | `DateTime(tz)` | The last two are null until they happen. |

### `meetingapp_meeting_members`

Who belongs to a meeting and with what authority. **The server reads role from here, never from
request JSON** — that is the whole authorization model. Name, email and picture are denormalised so
the roster renders without a directory join, and still renders for someone since removed from it.

| Column | Type | Notes |
| ------ | ---- | ----- |
| `meeting_id` + `google_sub` | PK | Composite. `google_sub` also indexed for "my meetings". |
| `role` | `String(20)` | `organizer \| coorganizer \| presenter \| attendee`. |
| `state` | `String(20)` | `invited \| joined \| left \| removed`. |
| `display_name`, `email`, `picture_url` | | Denormalised. |
| `invited_at`, `joined_at`, `left_at` | `DateTime(tz)` | |
| `hand_raised_at` | `DateTime(tz)` | **Non-null means the hand is up**; the timestamp orders the queue. |
| `seen_at` | `DateTime(tz)` | Presence heartbeat, written by `state()` only when already `joined`. |

`_upsert_member` is deliberately **non-destructive** — joining must never demote an organizer back to
attendee.

### `meetingapp_lobby_requests`

One row per person per meeting, so admit/deny is idempotent by construction.

| Column | Type | Notes |
| ------ | ---- | ----- |
| `meeting_id` + `google_sub` | PK | Composite — the idempotency mechanism. |
| `display_name`, `email`, `picture_url` | | Taken from the **authenticated** identity; a client-supplied name is ignored. |
| `state` | `String(20)` | `waiting \| admitted \| denied \| cancelled`. Indexed with `meeting_id`. |
| `requested_at`, `decided_at`, `decided_by` | | Who decided, and when. |

### `meetingapp_meeting_messages`

| Column | Type | Notes |
| ------ | ---- | ----- |
| `seq` | `BigInteger` PK | **BIGSERIAL** — monotonic, so a client resumes from the last one it accepted. |
| `meeting_id`, `sender_sub`, `sender_name` | | Indexed `(meeting_id, seq)`. |
| `body` | `Text` | |
| `client_key` | `String(64)` | **Unique with `meeting_id`** — a retried send is idempotent, not a duplicate. One is generated when the client omits it. |
| `created_at` | `DateTime(tz)` | |

### `meetingapp_meeting_events`

The meeting's event stream. Meeting *content* (chat bodies) deliberately lives in its own table with
its own retention, never in here.

| Column | Type | Notes |
| ------ | ---- | ----- |
| `seq` | `BigInteger` PK | **BIGSERIAL**, same resume semantics. Indexed `(meeting_id, seq)`. |
| `type` | `String(48)` | One of the twelve types listed above. |
| `actor_sub`, `actor_name` | | Who caused it. |
| `payload` | `Text` | A small JSON blob. |
| `privileged` | `Boolean` | True for lobby identities. **Filtered out of a non-privileged viewer's projection before serialisation**, not merely hidden client-side. |
| `created_at` | `DateTime(tz)` | |

## Server modules

- **`identity.py`** — `current_user() -> dict|None`, `is_enabled() -> bool`, `dev_preview_active() -> bool`. Preview stand-in `{sub:"dev-preview", email:"preview@meetingapp.local", name:"Preview User"}`; `?dev_as=<name>` yields the stable synthetic `{sub:"dev-<name>", …}`.
- **`meetings.py`** — the domain. Public surface: `create`, `update_meeting`, `cancel`, `end`, `resolve_code`, `get`, `list_range`, `calendar_day`, `request_join`, `decide`, `join_grant`, `leave`, `set_role`, `remove_member`, `set_hand`, `react`, `post_message`, `state`, `capabilities_for`, `purge` (test/ops helper), plus `ROLES`, `ADMISSION_POLICIES`, `REACTIONS`, `CAPABILITIES`, `MEETING_ERRORS`. `MEETING_ERRORS = (SQLAlchemyError, OSError, RuntimeError)` — **`RuntimeError` matters**: `db.get_engine()` raises it when no connection string is configured, so a narrow `except SQLAlchemyError` would turn a missing database into a 500 HTML page.
- **`errors.py`** — `AppError(code, message="", *, detail="")`, `to_dict()`, `response()`, `register_error_handler(bp)`, `CATALOG`. Each error carries a 12-hex `correlation_id` that is returned to the client *and* logged with the private detail, so a user-reported id can be found in the log.
- **`directory.py`** — `remember(user)` (idempotent upsert, best-effort), `search(query)` (real users only; `[]` when the DB is unreachable). `DIRECTORY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)`.
- **`acs.py`** — `is_configured()`, `endpoint()`, `pool()`, `resource_status()`, `primary_resource_name()`, `get_or_create_identity(sub)`, `issue_token(sub)` (chat+voip), `get_or_create_thread(me_sub, other_directory_id)` (dedup on `(resource, pair_key)`, creates the ACS thread server-side as the caller with both participants), `list_threads(me_sub)`, `list_messages(me_sub, thread_id)` and `send_message(me_sub, thread_id, content, display_name)` (both membership-gated). `ACS_ERRORS = (AzureError, SQLAlchemyError, OSError, RuntimeError, ValueError)`; `TOKEN_SCOPES = [CHAT, VOIP]`. Every ACS call goes through `acs_pool` — `Pool.run` for work that may fail over (identity, token, thread creation), `Pool.run_on` for work pinned to an existing thread's resource. Validation errors are raised **before** entering the pool so a caller's mistake is not retried on the backup.
- **`schema.py`** — the nine tables, `ensure_schema()` (lazy, lock-guarded, concurrent-creator tolerant), `TABLE_PREFIX = "meetingapp_"`.
- **`fixtures.py`** — `CHATS = {pinned:[], recent:[]}`, retained only for the legacy `/api/chats` endpoint.

### Join codes

Format `xxx-xxxx-xxx` drawn from an **ambiguity-free alphabet** —
`abcdefghjkmnpqrstuvwxyz23456789`, with `i`, `l`, `o`, `0` and `1` removed — because the code is read
aloud and typed by hand. Resolution is forgiving: case is ignored and dashes and spaces are stripped,
so `ABC DEFG HIJ` resolves the same as `abc-defg-hij`. Generation retries on collision against the
unique index.

`lobby` is `[]` for anyone without `lobby.view`, while `lobbyCount` stays truthful for everyone — the
count is not sensitive, the identities are.

## Client modules

`meetingapp.js` (ES module) reads server-decided state from `data-*` on `.ma-root`, reveals the gate
or the app, hydrates the current-user avatars, and wires the bottom tabs (hash routing). It:

- fetches `/config` to learn `chat`/`calling`/`meetings`/`meetingMedia` availability, and (if calling)
  brings up the ACS **call agent** ~1.2 s after paint so incoming calls are received, without
  prompting for the mic until a call is placed/answered;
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
- renders the **Meet** tab from `/api/meetings`, with **Meet now** (`POST /api/meetings` with
  `instant:true` — there is no `/instant` route), **Schedule** (the sheet), and **Join with a code**
  (`POST /api/meetings/resolve`);
- drives the meeting surfaces: the **sheet** (schedule form → meeting detail with code and link), the
  **prejoin** screen (mic/camera preview, which degrades to an explanatory state when there is no
  device), the **stage** (ACS group call, tiles, timer), the **roster panel** (presence, hands, lobby
  admit/deny for those with `lobby.decide`) and the **meeting-chat panel**;
- polls `GET …/state` every `STATE_POLL_MS` (2500) carrying `?since=`/`?msgSince=`, and applies the
  delta — roster, lobby, hands, reactions, chat and lifecycle all come from that one response;
- renders the **Calendar** from `/api/calendar`, both the Day timeline (`CAL_START_HOUR = 8` ..
  `CAL_END_HOUR = 20`) and the Agenda list; `fmtHM()` converts the server's 24-hour `"H:MM"` into the
  viewer's locale format so the Agenda matches every other surface.

**`boot()` is the last statement in the file, deliberately.** The meetings client is appended after
the original module body and declares `const`/`let` at top level; calling `boot()` from the middle of
the file hits the temporal dead zone and the whole module throws before anything renders.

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
- **The meeting overlays need the same treatment, and the lint will not tell you so.** `.ma-stage`
  and `.ma-prejoin` are `position: absolute; inset: 0` *inside* `.ma-root`, so they cover the header
  that was holding the inset and their own heads land under the island — but `check_safearea.py`'s
  CSSOM lint only walks `position: fixed` rules, so it sees nothing. `.ma-stage-head` therefore takes
  `calc(0.6rem + var(--safe-top))` and `.ma-prejoin-head` `calc(0.7rem + var(--safe-top))`. The same
  argument runs the other way at the bottom: `.ma-sheet-card` and `.ma-panel` slide over the tab bar
  that carries `--safe-bottom`, so each takes `padding-bottom: var(--safe-bottom)` of its own (and
  the ≥720px right-rail variant of `.ma-panel`, which sets its own `top: 0`, takes `--safe-top`).

## Configuration

MeetingApp reuses the platform's `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `FLASK_SECRET_KEY` and
`DATABASE_URL`, plus one platform service:

| Variable | Effect |
| -------- | ------ |
| `COMMUNICATION_SERVICES_CONNECTION_STRING` | ACS connection string (`endpoint=…;accesskey=…`). Enables real chat and calling. Set in the repo-root `.env` **and** on App Service. |
| `COMMUNICATION_SERVICES_BACKUP_CONNECTION_STRING` | A second ACS resource. `acs_pool` fails over to it when the primary stops answering and fails back after a 60 s cooldown. Unset → no failover, exactly as before. |
| `MEETINGAPP_DEV_PREVIEW` | `=1` signs you in as a synthetic **Preview User** so the UI can be viewed without Google credentials. Production-inert (see below). |

`chat`/`calling` report `false` only when **neither** resource is configured; with either one present
the features work. Failover is otherwise invisible to the client, because the token response carries
the endpoint of whichever resource minted it — see `meetingapp_acs_users` above for why an identity
cannot simply move between resources, and `AGENTS.md` → *ACS runs on a pool* for the shared
machinery.

Python deps: `azure-communication-identity==1.5.0` (identity + tokens) and
`azure-communication-chat==1.3.0` (server-side threads/messages) in `webapp/requirements.txt`. Pin
identity at ≥1.1.0 — the older `1.0.1` imports the removed `six` module and fails at import.

**The meetings feature adds no new environment variable.** It uses the same `DATABASE_URL` engine and
the same ACS connection string as 1:1 chat and calling, so `.env.example` needs no change for it.

**The preview is production-inert.** `dev_preview_active()` returns true only when **all three** hold:
`MEETINGAPP_DEV_PREVIEW=1`, `auth.is_configured()` is **False**, and `WEBSITE_HOSTNAME` is **unset**
(App Service always sets it). In production Google is configured and `WEBSITE_HOSTNAME` is set, so the
preview can never activate on a deployed host. While active it also writes a `g-dev-preview` row.

**A second preview identity, for testing multi-person features.** Lobby admission, roles and the
roster cannot be exercised at all with one fixed user, so under the *same three conditions* the
preview also accepts `?dev_as=<name>` (or an `X-Dev-User` header). The name is lowercased and stripped
to `[a-z0-9]`, capped at 24 chars, and mapped to a stable synthetic identity
`{sub: "dev-<name>", email: "<name>@meetingapp.local", name: "<Name> (preview)"}` — the same name
always means the same person, so two browser profiles can hold a real meeting locally. It is
unreachable in production for exactly the same reasons as the preview itself.

## Degradation

| Missing | Result |
| ------- | ------ |
| Google credentials | `enabled:false`; the gate shows "sign-in unavailable"; the rest of the site is unaffected. |
| Signed out | `signedIn:false`; the gate shows the sign-in screen; data endpoints return `401` (`AUTH_REQUIRED` for meetings). |
| Database | `persists:false` and `meetings:false`. Real people are not remembered; `search()` returns nothing; `/api/meetings` returns `{meetings:[]}` and `/api/calendar` an empty day (**not** errors, so the shell still renders); every *mutating* meeting route returns a typed `DEPENDENCY_UNAVAILABLE` (503, retryable) rather than a 500. ACS thread/token endpoints degrade too, since identities and threads live in the DB. `RuntimeError` from an unconfigured engine is caught everywhere, not surfaced. |
| ACS connection string | `chat:false`, `calling:false`, `meetingMedia:false`. The Message/Call buttons are not rendered and the chat list stays empty. **Meetings still work as a scheduling and lobby product** — create, invite, share a code, admit — only the join grant fails, with `ACS_TOKEN_FAILED`. |
| Non-member touches a thread | `403 {"error":"forbidden"}` — membership in `meetingapp_thread_members` is enforced server-side before any ACS call. |
| Non-participant polls a meeting | `AUTH_FORBIDDEN`. Someone with a lobby row instead gets the minimal waiting-room projection. |
| Captions / recording / assistant | Reported `false` by `/config`; the UI renders an explicit "not available" state rather than a broken control. |

## Deployment

To work in production on App Service (**PhuPrototype**), the platform must have `FLASK_SECRET_KEY`,
`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `COMMUNICATION_SERVICES_CONNECTION_STRING` set (the ACS
string is already an App Service setting per the repo guide), and the Google OAuth client must list the
redirect URI `https://appbunker.org/auth/callback`. Oryx installs the two `azure-communication-*` deps
from `requirements.txt`. `MEETINGAPP_DEV_PREVIEW` must stay unset in production (and is inert there).

**MeetingApp depends on the platform's one-worker / one-instance invariant** for one thing only: the
`REACTION_INTERVAL` rate limiter is an in-process dict. Everything else — meetings, lobby, roster,
presence, chat, the event stream — is in PostgreSQL and would survive being scaled out. That is the
opposite of Translator and LegalRally, whose live state is in process memory, so scaling out would
degrade MeetingApp's rate limiting but not break its meetings.

## Rebuild order

1. `schema.py` — the nine tables + `ensure_schema()`. Verify `import app` still resolves the WSGI callable.
2. `directory.py` — `remember()`/`search()`, real-only.
3. `identity.py` — identity, preview, and the `?dev_as=` second identity.
4. `acs.py` — the `acs_pool` wiring, identity/token, thread get-or-create, message list/send. Verify with two synthetic people: mint tokens, create a 1:1 thread, send/read a message, confirm dedupe and that a non-member is blocked. **Then verify failover explicitly** — break the primary's credentials, confirm the backup serves and the identity row records the resource that minted it, and confirm the second call skips the cooling primary entirely.
5. `errors.py` — `AppError` + `CATALOG` + the blueprint handler. Verify an unknown code raises rather than serialising, and that `detail` never reaches the body.
6. `meetings.py` — the domain, in this order: create/get/list → codes and `resolve_code` → roles and `capabilities_for` → `request_join`/`decide`/`join_grant` → presence, hands, reactions, messages → `state()` and its access ladder → `calendar_day`. **Test this layer directly against a real database before writing a single route** — it is where every rule lives, and a domain test is far cheaper to iterate than an HTTP one. Assert the lobby projection specifically: someone waiting must not receive the roster.
7. `api.py` — the 16 meeting routes plus `/api/calendar`; confirm `AUTH_REQUIRED` signed out, `DEPENDENCY_UNAVAILABLE` with the DB down, `ROLE_FORBIDDEN` for an attendee attempting an organizer action.
8. `__init__.py` — blueprint + page route; register in `app.py`; add the `SubApp` to `registry.py`.
9. Template, CSS, JS — the shell and every overlay. Verify the ACS SDKs import from `esm.sh` in a real browser (the chat SDK does **not** — that is why chat is server-proxied). Keep `boot()` last.
10. Verify end to end **with two identities**: `MEETINGAPP_DEV_PREVIEW=1` plus `?dev_as=alice` / `?dev_as=bob`. Schedule → share code → resolve → prejoin → knock → admit → both on the stage → hand → reaction → meeting chat → leave → end. Then check the Calendar Day and Agenda views show the same wall-clock times.

## Known gaps

### Meetings

- **The group-call id is a bearer capability.** This is the most important limitation in the app.
  `join_grant()` only hands the GUID to an admitted member, but ACS itself does not enforce that:
  anyone who obtains the GUID by any means can enter the media session, and `remove_member` removes
  someone from *our* roster without ejecting them from the ACS call. The lobby is therefore a
  **product** control, not a security boundary. ACS Rooms is the only real fix; it was rejected
  because its transcription was preview at the time.
- **Guest invites are deliberately absent.** The single-tenant constraint means "invite" is "pick a
  person from the directory", so there is no email-invite, no anonymous join and no external guest.
  Someone can still be handed the join code out of band and will land in the lobby.
- **Captions, recording and the AI assistant are not implemented.** `/config` reports them `false`
  and the error catalog reserves `CAPTIONS_UNAVAILABLE`, `RECORDING_UNAVAILABLE` and `AI_UNAVAILABLE`
  so a future implementation does not change the contract shape.
- **Events are polled, not pushed.** 2.5 s, DB-backed. A reaction can appear up to ~2.5 s late, and a
  busy meeting costs one query per participant per interval. There is no fan-out, no WebSocket, and
  no backpressure.
- **The reaction rate limiter is in-process.** Correct under the one-worker invariant; under more
  workers each worker would allow its own reaction every 0.7 s.
- **Presence can be stale by up to `PRESENCE_TTL` (45 s).** Someone who closes a laptop stays on the
  roster until their heartbeat expires. This is a deliberate trade against flapping.
- **Screen sharing is not wired.** `content.share` exists in the capability matrix and is returned to
  the client, but no UI or ACS call consumes it yet.
- **No meeting-level notifications.** Nothing tells you a meeting is starting, and nothing tells an
  organizer someone is in the lobby unless they have the meeting open.
- **Recurring meetings do not exist.** Every meeting is a single occurrence.
- **Video is verified only in one direction locally.** Remote tiles, renderer creation and disposal
  are implemented and code-reviewed, but a headless environment cannot complete a two-party video
  session, so multi-party video layout is smoke-tested rather than proven.
- **A fixed calendar bug worth remembering:** `_meeting_dict` serialises timestamps with the *server's*
  offset, so applying the browser's `getTimezoneOffset()` to the parsed value shifted them **twice**
  (15:30 rendered as 8:30). `calendar_day` now normalises to UTC before applying the viewer offset.
  Anything else that converts a meeting time must do the same.

### Chat, calling and the rest

- **Real audio calling is not verified end to end here.** Token scope, SDK load, agent creation,
  identity resolution, `startCall` and the overlay are all verified in a real browser, but a headless
  environment cannot complete a two-party audio call. Incoming-call handling is wired but only
  smoke-tested. Caller name on an incoming call shows a generic "Incoming call" (the ACS id is not
  mapped back to a directory name on the client).
- **1:1 chat is poll-based (2.5 s), not push.** The `@azure/communication-chat` realtime signaling SDK
  does not load via `esm.sh` (broken `communication-signaling` export), so there are no live
  notifications; new messages appear on the next poll. Read receipts, typing indicators, unread
  counts, attachments, and group (3+) threads are not implemented — 1:1 threads are strictly 1:1.
- **Unread badges are not populated.** There is no unread-count source for either the Chat or the
  Activity tab.
- **The real Google sign-in flow has not been exercised end to end locally** (no OAuth client on the
  dev machine); verified via an injected test-client session and the local preview. Directory upsert,
  cross-user search, ACS thread/message flow and the whole meeting lifecycle *are* verified against
  local Postgres + the live ACS resource.
- **The People directory starts empty** and grows one row per real sign-in; a lone user sees nobody
  (they are excluded from their own results).
- **`:has()` CSS** is relied on for shell scoping — fine for a prototype, assumes a modern browser.
- The preview writes a `g-dev-preview` person row (and, on first chat/call, a `dev-preview` ACS
  identity) to whatever database is configured locally. `?dev_as=` writes one row per distinct name.
- **`localhost` vs `127.0.0.1` when testing locally.** `localhost` resolves `::1` first and the Flask
  dev server is IPv4-only, so every request pays a ~2 s IPv6-refusal timeout and the app looks
  catastrophically slow. Use `http://127.0.0.1:<port>`; real latency is 16–31 ms.
