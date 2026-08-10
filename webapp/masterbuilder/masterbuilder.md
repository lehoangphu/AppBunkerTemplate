# MasterBuilder — a task queue agent sessions pull work from

MasterBuilder stores a queue of tasks and exposes an HTTP contract so an **agent session in another
window can pull a task, claim it, and work it**. The load-bearing property is that **claiming is
atomic**: a claim is a conditional `UPDATE` that moves a task from `ready` to `running`, so when two
agents race for the same task exactly one wins and the other is told `404 not_found`. The database,
not the application, arbitrates — there is no read-then-write window in which two callers both
believe they own the same row.

Tasks are **not** deleted when claimed. A task moves through a lifecycle — **pending → running →
completed** (`ready → running → done`) — so the dashboard can show all three states, not just the
pending queue. Claiming only ever transitions a `ready` row, which is what keeps the one-task-one-
agent guarantee.

A human **dashboard** at `/masterbuilder/` fills and watches the queue; the JSON **API** under
`/masterbuilder/api` is what agents talk to.

The dashboard has two tabs. **Task builder** files one task: an **App name** picker and a **Task
instruction** box. The picker is **owner-scoped** — it lists only the apps the signed-in user owns
(from `registry.SUB_APPS`, filtered by `SubApp.owner == current_user().email`), plus a "Create a new
app…" choice that reveals a free-text field. **Signed out** (with Google sign-in configured) the
picker is empty, the "Create a new app…" option is `disabled`/greyed, the **Add task** button is
disabled, and a note invites the user to sign in. When sign-in is **not configured at all**,
ownership cannot be enforced, so the picker falls back to every app (the check disables only itself).
On submit it POSTs `title = <app name>`, `payload = {app, instruction, createApp?}` (`createApp:
true` only for a new app). The server then stamps `payload.owner` with the **signed-in creator's
email** (read from the shared auth session, never the request body), so the app the task builds is
owned by whoever filed it. **Queue** shows **three tables — Pending, Running and Completed** — each
listing the latest 5 tasks with a numbered pager (1, 2, …) at the bottom right; the Chat-style **tab
badge counts the pending tasks**. Pending rows have a **Claim** button (→ running); running rows have
a **Mark done** button (→ completed). The dashboard's own fetches are same-origin, so they are
authorised even when a token is set.

The columns per table are: **Pending** — Task, Owner, Added; **Running** — Task, Owner, Claimed;
**Completed** — Task, Owner, Completed, Running, Waiting. Timestamp columns (Added / Claimed /
Completed) render in the **viewer's local time** (`new Date(iso).toLocaleString()`). The two
duration columns are **computed client-side** from the stored timestamps: **Running** = `completed −
claimed` (how long it ran), **Waiting** = `claimed − created` (how long it waited before running),
formatted compactly (`8s`, `3m 12s`, `1h 5m`, `2d 3h`).

## App ownership

Every app has an **owner**: the Google account (email) responsible for it. `SubApp.owner` in
`registry.py` carries it. Apps built through MasterBuilder inherit the email of whoever filed the
task (captured in `payload.owner` and set on the new app's `SubApp`); every app that predates
ownership is grandfathered to `registry.GRANDFATHER_OWNER` (`lehoangphu@gmail.com`). When a worker
builds a new app from a task, it must set `owner=<payload.owner>` on the app's `SubApp`.

**`POST /api/tasks` enforces owner matching server-side** (in addition to the picker's client-side
scoping, which is convenience only). With Google sign-in configured:

- **not signed in** → `403 forbidden` ("Sign in to add a task.") — a task must have an owner;
- **an existing registry app** → the signed-in email must equal that app's `SubApp.owner`, else
  `403 forbidden` ("You can only add tasks for apps you own.", with `app` in the body). You cannot
  file work against someone else's app;
- **a new app** (`payload.createApp`) → always allowed; the signer becomes its owner.

The owner is read from the session, never the body, so it cannot be spoofed. When sign-in is not
configured, this check is skipped and creation stays open.


> **"Polling when idle" is not automatic.** An interactive Copilot session does not wake itself up.
> "Poll for work" is realised by *running the pull prompt in a session* (optionally wrapped in a
> scheduled workflow), which loops the claim call. The one-task-one-agent guarantee lives in the
> database, so any number of pullers is safe.

## File map

```
webapp/masterbuilder/
  __init__.py                        # blueprint (url_prefix=/masterbuilder), dashboard route, public docs routes, wires the API
  api.py                             # JSON contract: list / board / create / claim-by-id / atomic claim / complete / inspect / config; token auth; 503 degradation
  schema.py                          # masterbuilder_tasks table, lazy-created, race-tolerant, ADD COLUMN migrations
  store.py                           # DB helpers: list_tasks, counts, page_tasks, add_task, get_task, claim_by_id, claim_next, complete_task
  templates/masterbuilder/index.html # dashboard: Task builder + Queue (Pending/Running/Completed) tabs
  templates/masterbuilder/docs.html  # public API guide, rendered from docs/api.md (extends base.html)
  docs/api.md                        # agent-facing API guide, published at /masterbuilder/docs (see below)
  static/css/masterbuilder.css       # app-specific styles only (.mb- prefix)
  static/js/masterbuilder.js         # tab switching, task builder submit, board tables + pager + live refresh
  masterbuilder.md                   # this file, mirrored to Q:\g\documentation\masterbuilder.md
```

## Public API documentation

The agent-facing API guide lives at `docs/api.md` and is **published on the web** so any agent or
operator can read the contract without cloning the repo:

- `GET /masterbuilder/docs` — the guide rendered as a styled HTML page (server-side, via the
  `Markdown` library with the `fenced_code`, `tables`, `toc`, `sane_lists` extensions; template
  `templates/masterbuilder/docs.html`).
- `GET /masterbuilder/docs/api.md` — the raw Markdown source (`text/markdown`), for tools that want
  it verbatim.

Both are **public on purpose** — they sit *outside* `/api`, so the bearer-token guard does not apply.
The guide names no secrets, so publishing it is safe. `_read_doc()` reads the file at request time
(so edits show without a redeploy) and refuses any path outside the `docs/` directory. Rendering
requires the runtime dependency **`Markdown`** in `requirements.txt`.

Wiring (per AGENTS.md):

- `webapp/app.py` — `from masterbuilder import bp as masterbuilder_bp` and
  `app.register_blueprint(masterbuilder_bp)`.
- `webapp/registry.py` — a `SubApp` (name `MasterBuilder`, url `/masterbuilder`, theme `#0f766e`,
  short_name `MasterBuilder`), so it auto-appears on the home launcher and is PWA-ready.
- `.env.example` — `MASTERBUILDER_API_TOKEN=` (blank) with an explanatory comment.

## Architecture and why it is shaped this way

- **A claim is a status transition, not a delete.** Claiming moves a row from `ready` to `running`
  with an atomic conditional `UPDATE … WHERE status = 'ready' … RETURNING`: the caller whose update
  moves the row owns the task; everyone else's update matches nothing and returns nothing. The row
  survives as `running` (and later `done`), which is what lets the dashboard show running and
  completed work — while the concurrency guarantee is unchanged, because only one caller can ever
  transition a given `ready` row.
- **Lifecycle: `ready → running → done`.** `add_task` inserts `ready`; a claim sets `running` and
  stamps `claimed_at`; `complete_task` sets `done` and stamps `completed_at`. Each dashboard table
  orders by the relevant moment, newest first (pending by `created_at`, running by `claimed_at`,
  completed by `completed_at`).
- **Two claim paths, same guarantee.**
  - `DELETE /api/tasks/{taskId}` matches the human "list, pick, claim" model — an agent lists ids,
    then claims each in turn, skipping the `404`s. (It is a `DELETE` verb by REST convention for
    "remove from the pending queue"; it transitions the row to `running` rather than deleting it.)
  - `POST /api/tasks/claim` is the recommended atomic path: one statement picks *and* transitions
    the highest-priority ready row with `FOR UPDATE SKIP LOCKED`, so N agents draining the queue each
    get a different row and never contend.
- **Degrade, never 500.** Every store call can fail three ways — no connection string
  (`RuntimeError` from `db.get_engine()`), a dropped connection (`OSError`), or a query error
  (`SQLAlchemyError`). All three mean "the queue is unavailable right now", which the API turns into
  a `503`. `/`, `/health` and the dashboard page stay green regardless.
- **Lazy, race-tolerant schema, with a migration.** `masterbuilder_tasks` is created on first use,
  not at import, so the app still starts when the database is down; a concurrent creator racing on
  the first request is treated as success. Because the `claimed_at`/`completed_at` columns were added
  after the table first shipped, `ensure_schema` also runs idempotent
  `ALTER TABLE … ADD COLUMN IF NOT EXISTS` migrations (create_all never alters an existing table).

## HTTP contract

Dashboard (human):

| Method & path | Purpose | Success |
| --- | --- | --- |
| `GET /masterbuilder/` | The dashboard page | `200` HTML |
| `GET /masterbuilder/config` | Capability flags the dashboard reads | `200 {apiAuth, persists}` |

JSON API under `/masterbuilder/api` (all JSON):

| Method & path | Purpose | Success | Failure |
| --- | --- | --- | --- |
| `GET /api/tasks?limit=N&status=ready` | List tasks in a state (default `ready`), priority-first then oldest | `200 {tasks:[{taskId,title,payload,priority,status,createdAt,claimedAt,completedAt}], count}` | `401`, `503` |
| `GET /api/board?perPage=5&pendingPage=&runningPage=&completedPage=` | One page of each table plus counts — powers the dashboard Queue view | `200 {counts:{ready,running,done}, pending:PAGE, running:PAGE, completed:PAGE}` where `PAGE = {items:[…], total, page, pages, perPage}` | `401`, `503` |
| `POST /api/tasks` | Create a task | `201 {taskId,title,payload,priority,status,createdAt,…}` | `400 invalid_request`, `401`, `403 forbidden` (owner mismatch / signed out), `503` |
| `DELETE /api/tasks/{taskId}` | **Claim by id.** Atomic `ready → running`, returns the task | `200 {taskId, task:{…}}` | **`404 {error:"not_found", taskId}`** already claimed/gone; `401`, `503` |
| `POST /api/tasks/claim` | **Atomic "next task"** — server picks + transitions one | `200 {taskId, task:{…}}`; **`204`** when the queue is empty | `401`, `503` |
| `POST /api/tasks/{taskId}/complete` | **Finish.** Atomic `running → done` | `200 {taskId, task:{…}}` | **`404`** if it was not running; `401`, `503` |
| `GET /api/tasks/{taskId}` | Inspect without claiming | `200 {taskId, task}` | `404 not_found`, `401`, `503` |
| `GET /docs` | **Public** — the agent API guide rendered as HTML (no token) | `200 text/html` | `404` if the source is missing |
| `GET /docs/api.md` | **Public** — the raw Markdown source (no token) | `200 text/markdown` | `404` if the source is missing |

- **Error envelope:** `{error, message, taskId?}` with codes `not_found`, `unauthorized`,
  `invalid_request`, `unavailable`.
- **Create validation:** `title` must be a non-empty string (trimmed, capped at 200 chars);
  `payload`, if present, must be a JSON object (defaults to `{}`); `priority`, if present, must be an
  integer (bools rejected; defaults to `0`).
- **Semantics:** claiming is **at-most-once per transition**. A crashed worker leaves its task stuck
  in `running` rather than re-queued (no lease/visibility-timeout in v1); the `status` column and the
  `claimed_at` timestamp are what a future reaper would use to time it out.

## Auth

One optional env var, **`MASTERBUILDER_API_TOKEN`**:

- **Unset (default):** the `/api` endpoints are open (dev convenience) and `/config` reports
  `apiAuth: false`.
- **Set:** every `/api` route requires `Authorization: Bearer <token>` and answers `401` without it.
  `/config` reports `apiAuth: true`.
- **The dashboard is never locked out.** A same-origin browser fetch (the human board) is authorised
  even when a token is set, via the browser-set `Sec-Fetch-Site: same-origin` header, which page
  script cannot forge cross-site. So setting a token protects the API from outside callers without
  the operator having to paste the token into their own browser.

The token is only pushed to the App Service if the app is shipped and production protection is
wanted; locally and in `.env.example` it is blank (open).

## Database — `masterbuilder_tasks`

| Column | Type | Notes |
| --- | --- | --- |
| `task_id` | `String(64)` PK | opaque short id (uuid4 hex); doubles as the claim key |
| `title` | `String(200)` NOT NULL | short label (the app name) |
| `payload` | `Text` NOT NULL | the opaque work spec the agent acts on, JSON serialised to text (default `"{}"`) |
| `priority` | `Integer` NOT NULL, indexed | higher first (default `0`) |
| `status` | `String(16)` NOT NULL, indexed | lifecycle state: `'ready'` (pending), `'running'`, `'done'` |
| `created_at` | `DateTime(timezone=True)` NOT NULL, indexed | server time (UTC) when filed |
| `claimed_at` | `DateTime(timezone=True)` NULL, indexed | set when `ready → running`; orders the Running table |
| `completed_at` | `DateTime(timezone=True)` NULL, indexed | set when `running → done`; orders the Completed table |

Prefixed `masterbuilder_` so it never collides with other apps' tables. Created lazily and
race-tolerantly (`translator/schema.py` is the reference pattern). `claimed_at`/`completed_at` are
added to an existing table by idempotent `ADD COLUMN IF NOT EXISTS` migrations in `ensure_schema`.

## Degradation matrix (a missing capability disables only itself)

| Missing | Result |
| --- | --- |
| Database unreachable / unconfigured | `/api` returns `503 unavailable`; the dashboard shows an explanatory empty state; the app still imports and `/`, `/health` stay green. `RUNTIME_ERRORS = (SQLAlchemyError, OSError, RuntimeError)`. |
| `MASTERBUILDER_API_TOKEN` unset | API is open; `/config.apiAuth = false`. |

## PWA / platform

Inherits the platform PWA automatically (manifest, service worker, theme colour from the registry
entry). Optional polish: add icon initials `MB` to `pwa.INITIALS` and regenerate icons with the
dev-only Pillow script (`python tools\generate_pwa_icons.py`), then commit the PNGs. Not required for
function.

## The pull prompt (hand this to a new session)

Point it at the base URL — `http://127.0.0.1:9003/masterbuilder` locally, or
`https://appbunker.org/masterbuilder` once shipped. If a token is set, add
`Authorization: Bearer <token>` to every request.

```
You are a MasterBuilder worker. BASE = http://127.0.0.1:9001/masterbuilder

Loop until the queue is empty, then stop:
  1. POST {BASE}/api/tasks/claim
     - 200 -> you now own task.payload; do exactly the work it describes, then
       POST {BASE}/api/tasks/{taskId}/complete to move it to Completed, and continue the loop.
     - 204 -> the queue is empty; stop.
  (Alternatively: GET {BASE}/api/tasks?limit=20, then for each taskId
   DELETE {BASE}/api/tasks/{taskId} — 200 means you claimed it (it is now Running),
   404 means another agent already took it so skip to the next id. Call
   .../complete when the work is done.)

N sessions can run this at once safely: the claim is an atomic status transition, so
no two workers ever get the same task.
```

For hands-off polling, wrap the prompt in a **scheduled workflow** (`save_workflow`, an interval or
cron schedule). Because the claim is atomic, running the workflow in several sessions concurrently is
safe.

## Verification

- `import app` resolves the WSGI callable; all MasterBuilder routes register; `/health` reports the
  app.
- `/masterbuilder/` and `/masterbuilder/config` return `200` at `http://127.0.0.1:9001` (IPv4).
- Create → claim-by-id (`200`, status `running`) → second delete of the same id returns `404` (the
  race, proven) → complete (`200`, status `done`).
- `GET /api/board` reports `counts.{ready,running,done}` and pages each table 5 at a time
  (`total`, `page`, `pages`); the tab badge tracks `counts.ready`.
- `POST /api/tasks/claim` drains in priority order and returns `204` when empty; concurrent claimers
  get unique ids (no double-work) via `FOR UPDATE SKIP LOCKED`.
- Token auth: no token / wrong token → `401`; correct bearer → `200`; same-origin dashboard fetch →
  `200` without a token; `/config.apiAuth` true when set.
- DB-down path returns `503` on every `/api` route while `/health` stays `200` and the dashboard page
  still renders.

## Known gaps

- **No visibility timeout.** A worker that claims a task and then crashes leaves it stuck in
  `running`; nothing re-queues it. `status` + `claimed_at` are what a future reaper would use.
- **No task editing, deletion or bulk import** from the dashboard — create one at a time, or POST
  from a script. Completed tasks accumulate (there is no purge).
- **`payload` is opaque.** MasterBuilder does not validate or interpret it beyond "must be a JSON
  object"; the meaning is entirely between the task author and the worker prompt.
- **Not deployed to production** unless explicitly shipped; the pull prompt targets localhost until
  then.
