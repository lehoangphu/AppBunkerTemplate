# MasterBuilder — a task queue agent sessions pull work from

MasterBuilder stores a queue of tasks and exposes an HTTP contract so an **agent session in another
window can pull a task, claim it (which removes it), and work it**. The load-bearing property is
that **claiming is atomic**: a claim is a conditional delete of the task's row, so when two agents
race for the same task exactly one wins and the other is told `404 not_found`. The database, not the
application, arbitrates — there is no list-then-delete window in which two callers both believe they
own the same row.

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
owned by whoever filed it. **Queue** lists the ready tasks (newest-priority first), showing the
owner, and a Claim button that deletes by id. The dashboard's own fetches are same-origin, so they
are authorised even when a token is set.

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
  __init__.py                        # blueprint (url_prefix=/masterbuilder), dashboard route, wires the API
  api.py                             # JSON contract: list / create / claim-by-delete / atomic claim / inspect / config; token auth; 503 degradation
  schema.py                          # masterbuilder_tasks table, lazy-created, race-tolerant
  store.py                           # DB helpers: list_tasks, add_task, get_task, claim_by_id, claim_next
  templates/masterbuilder/index.html # dashboard: Task builder + Queue tabs
  static/css/masterbuilder.css       # app-specific styles only (.mb- prefix)
  static/js/masterbuilder.js         # tab switching, task builder submit, queue list + live refresh
  masterbuilder.md                   # this file, mirrored to Q:\g\documentation\masterbuilder.md
```

Wiring (per AGENTS.md):

- `webapp/app.py` — `from masterbuilder import bp as masterbuilder_bp` and
  `app.register_blueprint(masterbuilder_bp)`.
- `webapp/registry.py` — a `SubApp` (name `MasterBuilder`, url `/masterbuilder`, theme `#0f766e`,
  short_name `MasterBuilder`), so it auto-appears on the home launcher and is PWA-ready.
- `.env.example` — `MASTERBUILDER_API_TOKEN=` (blank) with an explanatory comment.

## Architecture and why it is shaped this way

- **A claim is a delete.** The queue *is* the set of rows present in `masterbuilder_tasks`. Claiming
  removes the row, so "is this task still available?" and "claim it" are the same indivisible
  operation. Both claim paths use `DELETE … RETURNING`: the caller whose delete returns the row owns
  the task; everyone else's delete returns nothing. This is what makes concurrent pullers correct
  without any application-level locking.
- **Two claim paths, same guarantee.**
  - `DELETE /api/tasks/{taskId}` matches the human "list, pick, delete" model — an agent lists ids,
    then deletes each in turn, skipping the `404`s.
  - `POST /api/tasks/claim` is the recommended atomic path: one statement picks *and* removes the
    highest-priority ready row with `FOR UPDATE SKIP LOCKED`, so N agents draining the queue each
    get a different row and never contend.
- **Degrade, never 500.** Every store call can fail three ways — no connection string
  (`RuntimeError` from `db.get_engine()`), a dropped connection (`OSError`), or a query error
  (`SQLAlchemyError`). All three mean "the queue is unavailable right now", which the API turns into
  a `503`. `/`, `/health` and the dashboard page stay green regardless.
- **Lazy, race-tolerant schema.** `masterbuilder_tasks` is created on first use, not at import, so
  the app still starts when the database is down; a concurrent creator racing on the first request is
  treated as success ("already exists" is not an error).

## HTTP contract

Dashboard (human):

| Method & path | Purpose | Success |
| --- | --- | --- |
| `GET /masterbuilder/` | The dashboard page | `200` HTML |
| `GET /masterbuilder/config` | Capability flags the dashboard reads | `200 {apiAuth, persists}` |

JSON API under `/masterbuilder/api` (all JSON):

| Method & path | Purpose | Success | Failure |
| --- | --- | --- | --- |
| `GET /api/tasks?limit=N` | List claimable tasks, highest priority first then oldest | `200 {tasks:[{taskId,title,payload,priority,status,createdAt}], count}` | `401`, `503` |
| `POST /api/tasks` | Create a task | `201 {taskId,title,payload,priority,status,createdAt}` | `400 invalid_request`, `401`, `403 forbidden` (owner mismatch / signed out), `503` |
| `DELETE /api/tasks/{taskId}` | **Claim by removing.** Atomic conditional delete, returns the task | `200 {taskId, task:{…}}` | **`404 {error:"not_found", taskId}`** already claimed/gone; `401`, `503` |
| `POST /api/tasks/claim` | **Atomic "next task"** — server picks + removes one | `200 {taskId, task:{…}}`; **`204`** when the queue is empty | `401`, `503` |
| `GET /api/tasks/{taskId}` | Inspect without claiming | `200 {taskId, task}` | `404 not_found`, `401`, `503` |

- **Error envelope:** `{error, message, taskId?}` with codes `not_found`, `unauthorized`,
  `invalid_request`, `unavailable`.
- **Create validation:** `title` must be a non-empty string (trimmed, capped at 200 chars);
  `payload`, if present, must be a JSON object (defaults to `{}`); `priority`, if present, must be an
  integer (bools rejected; defaults to `0`).
- **Semantics:** claim-by-delete is **at-most-once** (a claimed task is gone; if the agent crashes,
  the work is not re-queued). A lease / visibility-timeout variant would give at-least-once — the
  `status` column is reserved for exactly that future lease state — but v1 only ever writes `ready`.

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
| `title` | `String(200)` NOT NULL | short label |
| `payload` | `Text` NOT NULL | the opaque work spec the agent acts on, JSON serialised to text (default `"{}"`) |
| `priority` | `Integer` NOT NULL, indexed | higher first (default `0`) |
| `status` | `String(16)` NOT NULL, indexed | reserved for a future lease state; v1 always `'ready'` |
| `created_at` | `DateTime(timezone=True)` NOT NULL, indexed | server time (UTC) |

Prefixed `masterbuilder_` so it never collides with other apps' tables. Created lazily and
race-tolerantly (`translator/schema.py` is the reference pattern).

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
You are a MasterBuilder worker. BASE = http://127.0.0.1:9003/masterbuilder

Loop until the queue is empty, then stop:
  1. POST {BASE}/api/tasks/claim
     - 200 -> you now own task.payload; do exactly the work it describes, then continue the loop.
     - 204 -> the queue is empty; stop.
  (Alternatively: GET {BASE}/api/tasks?limit=20, then for each taskId
   DELETE {BASE}/api/tasks/{taskId} — 200 means you own it, 404 means another
   agent already took it so skip to the next id.)

N sessions can run this at once safely: the claim is an atomic delete, so no two
workers ever get the same task.
```

For hands-off polling, wrap the prompt in a **scheduled workflow** (`save_workflow`, an interval or
cron schedule). Because the claim is atomic, running the workflow in several sessions concurrently is
safe.

## Verification (all passing)

- `import app` resolves the WSGI callable; all MasterBuilder routes register; `/health` reports the
  app.
- `/masterbuilder/` and `/masterbuilder/config` return `200` at `http://127.0.0.1:9003` (IPv4).
- Create → list → inspect → claim-by-delete (`200`) → second delete of the same id returns `404`
  (the race, proven).
- 20 concurrent deletes of one id → exactly **one `200`, nineteen `404`**.
- `POST /api/tasks/claim` drains in priority order (9, 5, 1); returns `204` when empty; 12 concurrent
  claimers draining 30 tasks get **30 unique** ids (no double-work) via `FOR UPDATE SKIP LOCKED`.
- Token auth: no token / wrong token → `401`; correct bearer → `200`; same-origin dashboard fetch →
  `200` without a token; `/config.apiAuth` true when set.
- DB-down path returns `503` on every `/api` route while `/health` stays `200` and the dashboard page
  still renders.

## Known gaps

- **At-most-once only.** A crashed worker's task is lost, not re-queued. The `status` column is
  reserved for a lease/visibility-timeout variant that would give at-least-once; not built in v1.
- **No task editing or bulk import** from the dashboard — create one at a time, or POST from a
  script.
- **`payload` is opaque.** MasterBuilder does not validate or interpret it beyond "must be a JSON
  object"; the meaning is entirely between the task author and the worker prompt.
- **Not deployed to production** unless explicitly shipped; the pull prompt targets localhost until
  then.
