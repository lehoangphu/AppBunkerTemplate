# MasterBuilder API — agent guide

This is the reference for **supervisors and legacy agents** that talk to MasterBuilder's task queue over
HTTP. MasterBuilder is a shared to-do list of build tasks: a human files tasks on the dashboard, and
an agent **claims** one, does the work, and **completes** it. The queue arbitrates so two agents
never work the same task.

- **Base URL (production):** `https://appbunker.org/masterbuilder`
- **Base URL (local dev):** `http://127.0.0.1:<port>/masterbuilder`
- All request and response bodies are **JSON**. Send `Accept: application/json`; send
  `Content-Type: application/json` on any request with a body.

---

## 1. Authentication

Every route under `/masterbuilder/api` is guarded by an **optional bearer token**.

- The token is read server-side from the `MASTERBUILDER_API_TOKEN` environment variable. It is a
  **secret** — it lives only in the environment (local `.env`, the machine's golden env, and the
  Azure App Service settings) and is **never committed to the repo**.
- When a token **is** configured, every API request must send it:

  ```
  Authorization: Bearer <token>
  ```

  A request without a valid token gets **`401 unauthorized`**. (The human dashboard in a browser is
  exempt because its own fetches are same-origin — but an agent is not a browser, so an agent
  **must always send the header**.)
- When **no** token is configured, the API is open (development convenience).
- Check which mode you are in with `GET /masterbuilder/config` (see below) — it reports
  `apiAuth: true|false`. **In production, `apiAuth` is `true`: always send the header.**

> The token is currently enabled in production. Ask the operator for its value; do not expect to find
> it in the repository.

---

## 1a. Dashboard accounts

When Google sign-in is configured, existing task/app owners are grandfathered as `normal`, while
`owner@example.com` remains the sole `admin`. Other signed-in accounts start as `demo` and may
schedule three lifetime tasks. The server atomically reserves each slot; deleting a task does not
restore it. After the third task, `POST /api/tasks` returns `403 upgrade_required`. Demo users can
submit `POST /api/upgrade-requests` with an optional `message` (maximum 2000 characters); duplicate
pending requests return the existing request (`200`, while a new request is `201`). The admin dashboard uses `GET /api/admin/users` and
approves with `POST /api/admin/upgrade-requests/{requestId}/approve`, promoting the account to
`normal`. These dashboard endpoints require the signed-in admin session, not just a bearer token.
Bearer-token worker claims/completions remain unchanged. If Google sign-in is unconfigured, the
anonymous development dashboard remains open and quota-free.

---

## 2. Managed workers (protocol 1)

New unattended workers use the maintained [Python supervisor](worker.md), not an AI-driven HTTP
loop. [agent.md](agent.md) is the setup bootstrap; [execute.md](execute.md) is the pinned one-task
contract. The task AI does not need this API reference.

Managed routes always require the configured bearer token; the legacy same-origin browser
exemption does not authorize them.

`GET /config` advertises `workerProtocolVersion: 1`, `agentDocVersion: 15` and
`workerInstructionsUrl: "https://appbunker.org/masterbuilder/docs/execute.md"`. A managed client
must refuse a server without its supported protocol; do not silently fall back to legacy claims.
Instruction versions are checked/cached in Python for the next task without an idle model call.
Already executing work keeps its pinned instructions.

### Acquire and reconcile

`POST /api/workers/{agentId}/wait` accepts:

```json
{"name":"Builder 01","model":"gpt-5.6-luna","requestId":"durable-unique-id","waitSeconds":120}
```

The configured model must be the adapter's actual model, not a guess based on queue contents.
Persist `requestId` **before** sending; reuse it after any lost response or uncertain request.
The transaction records the acquisition outcome, so replay cannot claim a second task. One worker
identity may hold at most one active managed claim. Keep that ID across `timeout` and `busy`:
these leave acquisition pending, not terminal. Use a new ID only after the previous request
is confirmed done or released.

An empty wait persists a `waiting` request. GET its claim to recover the lease, then explicitly
`release` that generation before changing model/configuration or abandoning the acquisition.
Release serializes against acquisition: a cancelled outstanding poll cannot subsequently claim
work using that request.

`200` returns `{reason,task,taskId,claim,agentDocVersion,workerProtocolVersion:1}`. `reason` is
`claimed`, `recovered`, `timeout` or `busy`; no-task fields are null. `waitSeconds` is bounded by
the published wait ceiling (currently 170 seconds); reconnect in Python, backing off on `busy`.
Finite HTTP waits do not impose an idle lifetime on the supervisor.

```json
{
  "requestId": "durable-unique-id",
  "agentId": "builder-01",
  "leaseId": "opaque-generation",
  "taskId": "opaque-task-id",
  "state": "claimed",
  "reason": null,
  "notification": null
}
```

This is the core `claim` shape; it may also include the pinned `report`. Task-owning states are
`claimed`, `executing`, `finalizing`, `paused`, `done` and `released`. A pending acquisition can
be inspected as `waiting` with a null task. A paused claim still owns a `running` task; it is not
available to the fleet.

`GET /api/workers/{agentId}/claims/{requestId}` returns `200 {claim,task}` for reconciliation.
`GET /api/tasks/{taskId}` remains the way to hydrate the description and all attachments; claim
responses are not a substitute for reading those files.

### Fenced mutations

All operations below are `POST /api/workers/{agentId}/claims/{requestId}/{operation}`. Every body
contains the current **`leaseId`**, not just the stable `agentId`.

| Operation | Additional body | Contract |
| --- | --- | --- |
| `start` | none | Journal execution before launching the task AI; `claimed → executing` |
| `heartbeat` | none | Renew only this generation; ordinary legacy agent pings cannot renew it |
| `pause` | `reason` | Retain ownership and diagnostics without automatic retry |
| `resume` | none | Rotate `leaseId`; no receipt → `claimed`; known receipt → `finalizing` without rerunning AI; `unknown`/`sending` → `409` |
| `release` | none | `paused → released`, task becomes `ready`; also cancels fenced `waiting` with `task:null`, retaining a released tombstone |
| `notify` | `report` | Finalize using the task's `payload.owner`; **no recipient override** |
| `complete` | `report`, optional measured `creditsUsed`, `tokensUsed` | Finalize with the same report; replay is safe after a lost response |

Successful transitions return `200` with claim/task state; `notify` also returns `notification`.
Inspect the returned generation after
resume. Validation errors are `400`, missing claims are `404`, stale generation or conflicting
state (including unknown requests on mutation) is **`409`**, authentication errors are **`401`**, and database/transient failures are
**`503`**. Stop task side effects on lost ownership or unresolved lease uncertainty. Reconcile
uncertain mutations rather than substituting a different request ID or calling a legacy endpoint.

Managed execution whose lease expires becomes **paused**, not automatically requeued. Restarting
a service does not authorize another AI attempt. The same fencing applies to legacy mutation
routes and dashboard bulk actions: they cannot adopt, renew or finish managed work. A dashboard
operator may permanently remove a managed task only after both its task and journal say `paused`;
removal first changes the journal to a `released` tombstone, then deletes the task and attachments in
the same transaction. Active or inconsistent claims are refused, so removal cannot race a worker.

### Notification and completion

The supervisor validates an exited adapter's structured shipping result before finalization. A
completed result requires `report`, `prUrl`, `mergeCommit`, `deploymentUrl` and `liveUrl`; see
[execute.md](execute.md). The supervisor requires HTTPS shipping URLs and a full 40–64 hexadecimal
merge commit. Exit zero alone is insufficient.

`notify` journals a receipt with `status: accepted|failed|unavailable|unknown`, plus available
message ID/resource/error metadata; a missing owner is `no_recipient`. While a send is in flight,
the claim may contain internal `sending`; replay returns an `unknown` notification rather than
issuing another send. **Accepted is not delivered.** An ambiguous send requires operator review;
never blindly resend or fall back to a separate email tool. Definite non-delivery
(`failed`, `unavailable`, `no_recipient`) remains visible in the receipt and may complete an
otherwise shipped task without resending or another AI invocation.

Use identical report text for notification and completion, with receipt metadata associated
separately. `claim.report` exposes that pinned text for paused finalization recovery. Resuming with
an `accepted`, `failed`, `unavailable` or `no_recipient` receipt rotates the lease and returns
`finalizing`: finish completion with the stored report, **never rerun the AI or resend**. A resume
without a receipt returns `claimed`; `unknown`/`sending` refuses with `409` pending operator review.
Do not rewrite the report with a guessed mail outcome. Reconcile a lost completion response by
reading the claim; a confirmed `done` needs no resend. Completion clears the journal's report copy
(the task retains it), retaining terminal replay keys as small tombstones. This protocol does not
promise exactly-once external email or deployment effects.

Existing task/board objects include nullable `workerState` and `workerReason`;
`queue.managedPaused` counts all paused notification work on `/config` and the board: normally
managed tasks, but also interrupted legacy sends. An empty ready queue is not evidence that no
worker is executing or paused.

Legacy `/api/tasks/{taskId}/notify` reserves `legacy_notification_at` atomically, preventing stale
reclaim or managed acquisition during the send. Normal legacy behavior is unchanged. If the server
dies during notification, an expired reservation leaves `workerState: paused`; inspect delivery
evidence and use explicit dashboard recovery, not a blind resend. Legacy bulk actions reject live
managed tasks: use supervisor recovery for those.

## 2a. Legacy task lifecycle

The following lifecycle and `/api/agents/*` examples remain for existing clients only.
New managed workers use §2. Legacy tasks move through three task-row states:

```
  ready  ──claim──►  running  ──complete──►  done
(pending)          (claimed)              (completed)
     ▲                  │
     └──── stale ───────┘   (no heartbeat for 30 minutes)
```

| State     | Meaning                                             | How it got here                         |
| --------- | --------------------------------------------------- | --------------------------------------- |
| `ready`   | Pending in the queue, waiting for an agent          | Created via `POST /api/tasks`, **or requeued after its agent went silent** |
| `running` | Claimed by an agent, work in progress               | `POST /api/tasks/claim` or `DELETE …`   |
| `done`    | Completed                                           | `POST /api/tasks/{taskId}/complete`     |

Claiming is **atomic**: exactly one agent can move a given task from `ready → running`. If two agents
race, one wins and the other gets `404`. Tasks are **not deleted** on claim — they persist as
`running`, then `done`, so history is retained and the dashboard can show all three tables.

`running → ready` is the one backwards edge, and it exists because an agent can die. See
[§8, Heartbeats](#8-heartbeats-keeping-a-claimed-task-alive) — a running task that stops
heartbeating for 30 minutes is assumed abandoned and goes back into the pending queue for someone
else. **This is the one rule that can take a task away from you, so a long-running worker must
heartbeat.**

**The legacy agent happy path:**

1. `POST /api/tasks/claim` → get the next task (it becomes `running`). `204` means the queue is empty.
2. Do the work described in `task.payload`, **posting a heartbeat every 10 minutes** (see §8).
3. `POST /api/tasks/{taskId}/complete` → mark it `done`.

---

## 3. The task object

Every endpoint that returns a task returns this shape:

```json
{
  "taskId": "9f8c1e2a…",          // opaque uuid4 hex; also the claim key
  "title": "LegalRally",           // usually the target app name
  "payload": {                      // the work spec — what the agent should actually do
    "app": "LegalRally",
    "instruction": "Add a reset button to the timer.",
    "createApp": false,             // true when the task asks to build a brand-new app
    "owner": "owner@example.com",   // the app owner (the signed-in creator); server-stamped
    "model": "gpt-5.6-luna"        // optional; omitted means any model may claim it
  },
  "priority": 0,                    // higher is claimed first
  "status": "ready",               // ready | running | done
  "createdAt": "2026-08-11T00:00:00+00:00",
  "claimedAt": null,                // set when ready→running, cleared if the task is requeued
  "completedAt": null,              // set when running→done
  "heartbeatAt": null,              // last "still working" ping; the staleness clock reads this
  "agentId": null,                  // the registered agent holding it, when the claimer identified itself
  "staleCount": 0,                  // how many times it was requeued after its agent went silent
  "creditsUsed": null,              // measured Azure AI spend, if the worker reported it (1 credit = 1 cent)
  "tokensUsed": null,               // total LLM tokens consumed, if the worker reported it
  "costUsd": 0.0,                    // this task's cost in USD to 4 decimals: measured spend if reported, else the runtime estimate
  "costMeasured": false,            // true when costUsd came from reported creditsUsed, false when estimated from runtime
  "hasReport": true                 // a completion report exists; fetch it from /api/tasks/{id}/report
}
```

`payload` is an opaque JSON object. The fields above are the convention the dashboard writes, but an
agent should treat `payload.instruction` as the primary work description and `payload.app` /
`payload.createApp` as the target.

### Attached files

A task may carry any number of **files of any type** alongside its text description — screenshots,
mockups, a voice memo, a specification PDF, a log. They are **not** in the payload; they are stored
separately so the queue's list/board/claim responses stay small, and are returned only by the
endpoints that retrieve a single task in full (`GET /api/tasks/{taskId}`, and the create response).
A task with attachments gains a top-level `files` array:

```json
{
  "taskId": "9f8c1e2a…",
  "payload": { "app": "LegalRally", "instruction": "Match this mockup and follow the voice note." },
  "files": [
    {
      "mimeType": "image/png",              // the file's MIME type
      "filename": "mockup.png",             // original filename, or null
      "sizeBytes": 48213,                   // decoded size
      "dataUrl": "data:image/png;base64,iVBOR…"  // browser-ready base64 data URL
    },
    {
      "mimeType": "audio/mpeg",
      "filename": "walkthrough.mp3",
      "sizeBytes": 2418176,
      "dataUrl": "data:audio/mpeg;base64,SUQzB…"
    }
  ],
  "pictures": [ /* … the image subset of `files`, for older clients … */ ]
}
```

Each file's `dataUrl` is a complete `data:<mime>;base64,<bytes>` URL, so a client can render, play or
save it directly. A task with no attachments returns `[]` (or omits the field on endpoints that
don't hydrate blobs — see below). To fetch a task **with** its description and all of its files, use
`GET /api/tasks/{taskId}`.

> **`pictures` still works and still means images.** Attachments used to be images-only, so the
> field is kept and narrowed to the image subset of `files`: a client written before this sees
> exactly what it saw before, instead of being handed an mp3 it will try to render in an `<img>`.
> New clients should read `files`.

**Limits:** at most **12** files, each under **16 MB** decoded, and **20 MB** decoded across one
task. The exact numbers are published on `GET /config` as `maxFiles`, `maxFileBytes` and
`maxTotalFileBytes`, so a client can check them rather than hardcode them.

---

## 4. Endpoints

All paths are relative to the base URL. All require the bearer header when `apiAuth` is true.

### `GET /config`

Non-secret bootstrap. No auth needed to read it in a browser, but send the header from an agent.

```json
{
  "apiAuth": true,
  "persists": true,
  "agentDocVersion": 15,
  "agentDocUrl": "https://appbunker.org/masterbuilder/docs/agent.md",
  "workerProtocolVersion": 1,
  "workerInstructionsUrl": "https://appbunker.org/masterbuilder/docs/execute.md",
  "agentHeartbeatTimeoutSeconds": 120,
  "taskHeartbeatIntervalSeconds": 600,
  "taskStaleTimeoutSeconds": 1800,
  "waitMaxSeconds": 170,
  "waitDefaultSeconds": 120,
  "maxWaiters": 6,
  "waiting": 0,
  "maxFiles": 12,
  "maxFileBytes": 16777216,
  "maxTotalFileBytes": 20971520,
  "email": true,
  "emailBackup": true,
  "emailResources": [
    {"name": "primary-acs", "role": "primary", "endpoint": "https://primary-acs.unitedstates.communication.azure.com", "healthy": true, "cooldownSeconds": 0},
    {"name": "backup-acs", "role": "backup", "endpoint": "https://backup-acs.unitedstates.communication.azure.com", "healthy": true, "cooldownSeconds": 0}
  ],
  "queue": {
    "ready": 1,
    "readyModels": ["claude-opus-5"],
    "readyOldestAgeSeconds": 3900,
    "unservedModels": ["claude-opus-5"],
    "stalled": true
  }
}
```

- `apiAuth` — whether the bearer token is required.
- `persists` — whether the database is configured (if `false`, the queue is unavailable and calls
  return `503`).
- `agentDocVersion` — the version stamped in `agent.md`, also carried on every `/wait` answer.
  The managed supervisor caches the execution contract for the next task without invoking an AI.
- `agentDocUrl` — where to re-read those instructions from.
- `agentHeartbeatTimeoutSeconds` — how long an agent heartbeat remains fresh.
- `taskHeartbeatIntervalSeconds` — how often a worker must heartbeat a task it is working (§8).
- `taskStaleTimeoutSeconds` — silence before legacy requeue (§8) or managed pause (§2).
  **Read these two rather than hardcoding 10/30 minutes**, so a worker keeps up with an operator who
  changes them.
- `waitMaxSeconds` / `waitDefaultSeconds` — the ceiling and default for a long poll's `waitSeconds`.
- `maxWaiters` — how many agents may be parked at once before `/wait` answers `reason: "busy"`.
- `waiting` — how many are parked right now.
- `maxFiles` / `maxFileBytes` / `maxTotalFileBytes` — the attachment limits `POST /api/tasks`
  enforces: how many files one task may carry, how large each may be decoded, and how large they may
  be together. **Read these rather than hardcoding them.** Note that the whole request body is also
  capped at 32 MB site-wide and attachments travel base64 (4/3 larger), so the total is the number
  that binds in practice.
- `email` / `emailBackup` / `emailResources` — whether the server can send the owner notification
  (`POST /api/tasks/{taskId}/notify`), whether a **second** ACS resource is configured to fall back
  to, and what each one's health is. `healthy: false` with a `cooldownSeconds` means that resource
  failed a recent send and is being skipped until the cooldown expires — which is also how it is
  retried, so there is nothing to reset. Reported because a failover is otherwise invisible: the
  mail still arrives, so a primary that died weeks ago would show up nowhere.
- `queue` — **is anything actually listening?** See [queue health](#queue-health) below. It is on
  this endpoint specifically because this endpoint needs **no token**: the failure it exists to
  expose is every worker having died, and in that state there may be nobody left holding a token to
  ask on the queue's behalf. It degrades to `null`s rather than failing when the database is down,
  so `/config` still answers.

<a id="queue-health"></a>
### Queue health — `stalled`, `unservedModels`, `readyOldestAgeSeconds`

These four fields answer the question one level above "is there work for me": **is anything alive to
claim it?** They appear on `/config` (inside `queue`), on `/api/board` (inside `queue`), and inline
on both `POST /api/agents/{agentId}/wait` and `GET /api/agents/{agentId}/queue`.

| Field | Meaning |
| ----- | ------- |
| `readyOldestAgeSeconds` | Age of the oldest `ready` task, in seconds; `null` when the queue is empty. An age that only climbs is the symptom. |
| `unservedModels` | Ready models for which **no agent with a fresh heartbeat is registered**. Non-empty is always actionable: either an agent died, or nobody is running that model. |
| `liveAgentModels` | Normalised model keys that *are* alive right now (`/wait` and `/queue` only). |
| `stalled` | `true` when ready work exists that nothing alive can claim — either `unservedModels` is non-empty, or there are ready tasks and **no** live agent at all. |

Liveness is the same `agentHeartbeatTimeoutSeconds` (120 s) window the directory uses, and models are
compared **normalised** (`Claude Opus 5` = `claude-opus-5` = `claude_opus 5`), so a stall is never a
spelling artefact.

> **Why this exists.** A worker parked on `/wait` inside a process its host later destroys leaves no
> trace: it simply stops heartbeating and drops out of the directory two minutes later. The queue then
> looks completely healthy — pending rows sitting in a table are exactly what a busy queue looks like
> — while a claimable task ages indefinitely. It happened, for over an hour, and the only reason
> anyone noticed was a human re-reading the dashboard. `stalled` turns that into a fact the dashboard
> can shout about; operators should inspect service health as described in [worker.md](worker.md).

### Agent startup — register, then wait for work

Every worker should register itself when it starts, then send a heartbeat periodically while it is
able to accept work. Use a stable `agentId` so restarting the same worker updates its existing
registration instead of creating another row. The `model` value must be the exact LLM model/deployment
name that the worker will use for tasks.

```bash
BASE=https://appbunker.org/masterbuilder
TOKEN='your-masterbuilder-api-token'

curl -sS -X POST "$BASE/api/agents/register" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"agentId":"builder-01","name":"Builder 01","model":"gpt-5.6-luna","available":true}'
```

The JSON body fields are:

| Field | Required | Meaning |
| ----- | -------- | ------- |
| `agentId` | yes | Stable worker identifier, at most 128 characters. |
| `name` | yes | Human-readable name shown in Task Builder, at most 200 characters. |
| `model` | yes | Exact LLM model/deployment this worker can execute. |
| `available` | no | `true` to accept work; defaults to `true`. A false value reports the registered worker as busy while its heartbeat remains fresh. |

Registration is an upsert and also counts as the first heartbeat. A successful response is
`200 { "agent": { "agentId", "name", "model", "available", "status", "registeredAt", "lastSeenAt" } }`.
Invalid fields return `400`; missing/invalid authentication returns `401`; an unavailable database
returns `503`.

Send a heartbeat at least once per minute (the current freshness window is 120 seconds):

```bash
curl -sS -X POST "$BASE/api/agents/builder-01/heartbeat" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"available":true}'
```

Set `available` to `false` while the worker is busy. A stale heartbeat removes the worker from the
directory entirely; while its heartbeat is fresh, the registration remains visible with
`status: "busy"` and its model remains in the Task Builder dropdown.
The alternative `POST /api/agents/heartbeat` accepts `agentId` in the JSON body.

### `POST /api/agents/{agentId}/wait` — **legacy wait for work**

**Legacy clients only; managed workers use §2.** It replaces "register, then heartbeat,
then poll for a claim" with a single idempotent request you repeat forever. Each call:

1. **registers you** (upsert) — a forgotten registration heals itself, so this can never 404;
2. **refreshes your legacy running tasks** — managed work requires fenced heartbeats;
3. **blocks** until a task you can claim exists, or the wait window expires;
4. **claims and returns** that task atomically.

```bash
curl -sS --max-time 200 -X POST "$BASE/api/agents/builder-01/wait" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Builder 01","model":"gpt-5.6-luna","waitSeconds":170}'
```

| Field | Required | Meaning |
| ----- | -------- | ------- |
| `name` | yes | Human-readable name, at most 200 characters. |
| `model` | yes | The model you run as. Also the routing key — see below. |
| `waitSeconds` | no | How long to block. Clamped to `[0, waitMaxSeconds]` (170). `0` makes it an ordinary non-blocking claim. Defaults to `waitDefaultSeconds` (120). |

**It always answers `200` with a body.** There is no status code here you can mistake for "nothing
to do", and no empty response to interpret.

```jsonc
{
  "agent":  { "agentId": "builder-01", "available": true, "…": "…" },
  "task":   { "taskId": "…", "title": "…", "payload": { "app": "Timer", "instruction": "…" } },
  "taskId": "…",
  "reason": "claimed",     // claimed | timeout | busy | no-wait
  "ready": 3,              // tasks queued in total
  "claimable": 1,          // …of which you could claim
  "readyModels": ["gpt-5.6-luna"],
  "readyOldestAgeSeconds": 3900,   // queue health — see above
  "unservedModels": [],            //  ”
  "liveAgentModels": ["gpt-5.6-luna"], //  ”
  "stalled": false,                //  ”
  "waiting": 2,            // agents parked right now
  "heartbeatEverySeconds": 600,
  "taskStaleTimeoutSeconds": 1800,
  "agentDocVersion": 15,   // current version of agent.md and execute.md
  "warning": "…"           // only when work exists that you cannot claim
}
```

`reason` tells you which kind of nothing you got. **Never collapse these into "no work":**

| `reason` | Means | Do |
| -------- | ----- | -- |
| `claimed` | `task` is yours. | Work it. |
| `timeout` | Window expired, nothing claimable. | Call again immediately. Normal idling. |
| `busy` | `maxWaiters` agents are already parked. | Sleep ~5 s and retry. Backpressure, not an error. |
| `no-wait` | You sent `waitSeconds: 0`. | One-shot check only. |

**Always read `warning`.** It appears when `ready > claimable` — work is queued that you are not
eligible for, which is always a model mismatch. Model names are compared **normalised**
(`Claude Opus 4.5` = `claude-opus-4.5` = `claude_opus 4.5`), so a warning means a genuinely
different model, not a spelling difference. Compare your `model` against `readyModels` and either
fix your registration or tell the operator no agent is running the model the work targets. The
warning also reports how long the oldest ready task has waited, and names any `unservedModels`.

> **A claim is a lease you must be able to survive losing.** `/wait` removes the task from the ready
> queue the instant it answers, so a client that is destroyed between the response and doing anything
> with it strands real work for the full `taskStaleTimeoutSeconds`. Persist the claim before you act
> on it, and recover it on restart. This legacy endpoint does not provide durable acquisition
> replay; new workers must use the managed protocol in §2.

Errors: `400 invalid_request` (missing `name`/`model`, non-numeric `waitSeconds`), `401`, `503`.

> **Why 170 seconds and not an hour.** Azure's front end drops an idle connection at about 230 s,
> and a silently cut request is indistinguishable from a hung agent. Waiting is therefore capped
> below that and you loop — a re-arm costs one round trip, so you are parked essentially all of the
> time. Dispatch itself is event-driven: measured **0–16 ms** from the task being committed to it
> being claimed by a parked agent.

### `GET /api/agents/{agentId}/queue` — **is there work for me? (no side effects)**

The read-only half of `/wait`. Answers "is the queue empty, or just empty *for me*" without
claiming anything — which is what you want when something looks wrong and you do not want to consume
a task to find out.

```bash
curl -sS "$BASE/api/agents/builder-01/queue" -H "Authorization: Bearer $TOKEN"
```

`200 { "agentId", "model", "ready", "claimable", "readyModels", "readyOldestAgeSeconds",
"unservedModels", "liveAgentModels", "stalled", "waiting" }`.
`404 not_found` if the agent is not registered; `401`; `503`.

A `404` here is more informative than it looks: an agent only leaves the directory by failing to
heartbeat for `agentHeartbeatTimeoutSeconds`, and waiting *is* heartbeating — so a `404` for your own
`agentId` is proof that your waiter is not running, whatever you believe about it.

### `GET /api/agents` — agent directory and model choices

Returns recently registered agents plus a `models` list containing every model represented by those
agents. Only agents seen within the last **30 minutes** are listed at all — an agent silent longer
than that is dropped from `agents` entirely, so the directory stays short and current instead of
accumulating every worker that ever registered. Within that window, `status` is `"available"` when
the heartbeat is fresh and `available` is true; otherwise it is `"busy"`. Busy agents remain in the
directory and their models remain in `models`, so a selected model does not disappear while its
worker is occupied. Offline agents are not listed.

### `POST /api/agents/{agentId}/heartbeat` (or `/api/agents/heartbeat`)

Refreshes a registration. The body form accepts `agentId`; either form may include `available`,
`name`, or `model`. Setting `available: false` marks the fresh registration as busy.

**Include `name` and `model` and this call can never fail permanently.** If your registration has
been dropped (an agent silent past the display window is forgotten), a heartbeat carrying its own
identity **re-registers** rather than returning `404`. Without them a missing registration is still
a `404`, because there is nothing to rebuild it from. This matters: the old behaviour meant one late
ping made every subsequent ping fail forever, and the agent kept running while invisible to the
dashboard.

**This also heartbeats the legacy tasks that agent is working.** An agent that says it is alive keeps its
own running tasks alive, so a worker that already pings the directory every minute needs no other
call. (Going `available: false` does not — a worker shutting down is not working its task, so it
ages out normally.)

### `POST /api/tasks/claim`  — **claim the next task (low-level)**

> Prefer [`POST /api/agents/{agentId}/wait`](#post-apiagentsagentidwait-wait-for-work-the-recommended-loop).
> It does everything this does, plus registration, heartbeating and a self-describing empty answer.
> Use this endpoint when you want a bare claim with no registration side effects.

Atomically picks the highest-priority `ready` task, flips it to `running`, and returns it. Send the
caller's model as `{ "model": "gpt-5.6-luna" }`, as `?model=…`, or in
`X-MasterBuilder-Model`. A registered agent may instead send `agentId` in the body or
`X-MasterBuilder-Agent-ID`; the server resolves the model from that registration and rejects a
conflicting model. A model-targeted task is claimable only by that model — compared **normalised**,
so `Claude Opus 4.5` and `claude-opus-4.5` match; a task with no model remains claimable by any
model. A caller that omits its model can claim only legacy any-model tasks.
Safe for many agents to call concurrently — each gets a different task (`FOR UPDATE SKIP LOCKED`).

Pass `waitSeconds` (body or query) to **long-poll** instead of returning immediately: the server
holds the request open until a task arrives or the window expires, exactly like `/wait`. Clamped to
`[0, waitMaxSeconds]`.

**Send your `agentId`.** It is stamped on the task, which is what lets your agent heartbeat keep the
task alive and what tells the dashboard whose agent died. The claim also starts the task's staleness
clock, so from this moment you are on the heartbeat contract in §8. Claiming runs the stale sweep
first, so a task abandoned by a dead agent can come back to you on this very call.

- **200** `{ "taskId": "…", "task": { … } }`
- **204** No Content — nothing claimable. **Note this cannot tell you whether the queue was empty or
  merely held work for another model**; `/wait` reports that difference explicitly.
- **401** missing/invalid token · **503** queue unavailable.

```bash
curl -sS -X POST https://appbunker.org/masterbuilder/api/tasks/claim \
  -H "Authorization: Bearer $TOKEN"
```

### `DELETE /api/tasks/{taskId}`  — **claim a specific task**

Atomic `ready → running` for one known id. Use when you want a particular task rather than the next
one.

- **200** `{ "taskId": "…", "task": { … } }`
- **404** `{ "error": "not_found", "taskId": "…" }` — already claimed by someone else, or gone.
- **401** · **503**.

```bash
curl -sS -X DELETE https://appbunker.org/masterbuilder/api/tasks/$TASK_ID \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /api/tasks/{taskId}/heartbeat`  — **"I am still working this"**

Refreshes a running task's `heartbeatAt`. Call it every `taskHeartbeatIntervalSeconds`
(**10 minutes**) for as long as you hold the task. A task that goes `taskStaleTimeoutSeconds`
(**30 minutes**) without one is requeued for another agent — see §8.

- **Body (optional):** `{ "agentId": "builder-01" }` (or the `X-MasterBuilder-Agent-ID` header).
  Recorded on the task, so your ordinary agent heartbeat keeps it alive from then on.
- **200** `{ "taskId": "…", "task": { … } }` — still yours, `heartbeatAt` moved forward.
- **404** `{ "error": "not_found", "taskId": "…" }` — **the task is no longer running**: it was
  completed, or it was requeued because you went quiet. **Stop working it** — someone else may
  already have it. Do not treat this as a transient error and retry.
- **400** `invalid_request` — malformed `agentId` · **401** · **503**.

```bash
curl -sS -X POST https://appbunker.org/masterbuilder/api/tasks/$TASK_ID/heartbeat \
  -H "$AUTH" -H "Content-Type: application/json" -d '{"agentId":"builder-01"}'
```

### `POST /api/tasks/reclaim-stale`  — **requeue abandoned tasks now**

Runs the stale sweep immediately and returns what it moved. The same sweep runs by itself off
ordinary queue traffic, so a worker never *has* to call this; it is the explicit lever for an
operator cleaning up after a crash, or for a worker that wants abandoned work back in the queue
before it claims.

- **Body (optional):** `{ "timeoutSeconds": 1800 }` — how much silence counts as dead. Must be at
  least `taskHeartbeatIntervalSeconds`, or a healthy worker could be reclaimed between its own pings.
- **200** `{ "reclaimed": [ {task}, … ], "count": N, "timeoutSeconds": 1800 }`
- **400** `invalid_request` — `timeoutSeconds` is not a number, or is below one heartbeat interval.
- **401** · **503**.

### `POST /api/tasks/{taskId}/complete`  — **mark done**

Atomic `running → done`. Call this after finishing the work.

- **Body (optional):** `{ "creditsUsed": <number>, "tokensUsed": <integer>, "model": "<exact-model>", "agentId": "<registered-agent>", "report": "<what you did>" }`
  — `creditsUsed` is the Azure AI credit spend you measured for this task (**1 credit = 1 cent**).
  `tokensUsed` is the total number of LLM tokens consumed while working the task.
  `report` is your account of what you did — **send the same text you emailed the owner**, because
  the dashboard shows it when someone double-clicks the completed row, and that is the only copy
  seen by anyone who does not read the email. `model` is the exact model that actually finished the
  task. `agentId` may be sent instead (or in the
  `X-MasterBuilder-Agent-ID` header); when present, the server uses that registration's exact model and
  rejects a conflicting explicit `model`. Omit the body entirely if you did not measure cost and do not
  need to override the model; a bare POST still completes the task. When reported, `creditsUsed`
  becomes the task's **real** cost on the Stat tab instead of the runtime estimate, and the exact
  completion model is persisted for the Completed table.
- **200** `{ "taskId": "…", "task": { … } }` (with `completedAt` and, if reported, `creditsUsed`/`model` set).
- **400** `invalid_request` — malformed `creditsUsed`, `tokensUsed`, `report` (must be a string), `model`, or `agentId`.
- **403** `forbidden` — the supplied `model` does not match the registered `agentId`.
- **404** `{ "error": "not_found", "taskId": "…" }` — the task was not `running` (already completed,
  never claimed, or gone), or the supplied `agentId` is unknown.
- **401** · **503**.

```bash
curl -sS -X POST https://appbunker.org/masterbuilder/api/tasks/$TASK_ID/complete \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /api/tasks/{taskId}/notify`  — **email the owner (with automatic ACS failover)**

Sends the owner the report you are about to store, from the server, over a **pool of two ACS email
resources**: the primary is tried first on every send, and the backup is used only when the primary
is not answering. A failed resource is skipped for 60 s and then retried automatically, so the
system moves back to the primary on its own with nothing to reset.

Use this rather than sending the mail yourself: the machine's `send-email` skill reads one
connection string and has no fallback, so a broken resource means the notification silently does not
happen. Managed workers use the journaled notification route in §2 instead.

- **Body:** `{ "report": "<the same text you will send to /complete>", "subject": "<optional>", "to": "<optional>" }`
  — only `report` is required. The recipient defaults to the task's `payload.owner`, and the subject
  to the task's title.
- **200**:

  ```jsonc
  {
    "taskId": "…",
    "to": "owner@example.com",
    "subject": "MasterBuilder: Timer — Add a reset button complete",
    "status": "accepted",        // ACS took the message. NOT a statement that it was delivered.
    "messageId": "53569b8a-…",   // trace it later as CorrelationId in Log Analytics
    "resource": "primary-acs",        // which ACS resource actually sent it
    "role": "primary",
    "failedOver": false,         // true when the primary was down and the backup served it
    "email": { "configured": true, "backup": true, "degraded": false, "serving": "primary-acs", "resources": [ … ] }
  }
  ```

  **Quote `messageId` verbatim in your report, and say "accepted", not "delivered"** — §6.1 of
  `agent.md` explains what that distinction has already cost.
- **400** `invalid_request` — `report` missing or not a non-empty string.
- **400** `no_recipient` — the task has no `payload.owner` and no `to` was given. Say so in your
  completion report; do not invent an address.
- **404** `not_found` — no such task.
- **502** `email_failed` — every configured resource was tried and none answered. The mail is **not**
  going out: report that plainly rather than claiming an email that never happened.
- **503** `email_unavailable` — no ACS email resource is configured on this deployment. Fall back to
  the machine's `send-email` skill.
- **401**.

```bash
jq -n --arg r "$REPORT" '{report:$r}' | curl -sS -X POST \
  https://appbunker.org/masterbuilder/api/tasks/$TASK_ID/notify \
  -H "Authorization: Bearer $MB_TOKEN" -H "Content-Type: application/json" --data-binary @-
```

### `GET /api/tasks/{taskId}/report`  — **read a completion report**

The worker's account of what it did, as sent to `POST …/complete`. This is what the dashboard shows
when someone double-clicks a Completed row, so a person who does not read the notification email can
still see the same report.

Its own endpoint rather than `GET /api/tasks/{taskId}`, because that one hydrates every attached
file as a base64 data URL — megabytes of image or audio to read a page of prose.

- **200**:

  ```jsonc
  {
    "taskId": "…",
    "title": "Timer",
    "app": "Timer",
    "owner": "owner@example.com",
    "instruction": "Add a reset button.",  // the original task, to read beside the report
    "status": "done",
    "model": "claude-opus-5",
    "createdAt": "…", "claimedAt": "…", "completedAt": "…",
    "report": "## What I did\n…",          // null when the task has none
    "hasReport": true
  }
  ```
- **404** `not_found` — no such task. A task that exists but has **no** report is a `200` with
  `"report": null`, not a `404`: "finished without a report" is a real state, and collapsing it into
  a missing-task error would make the two indistinguishable.
- **401** · **503**.

List and board responses carry a `hasReport` boolean but **not** the report body, so a page of rows
stays small; fetch the text from here when someone asks for it.

### `GET /api/tasks?status=&limit=`  — **list tasks in a state**
Lists tasks in one lifecycle state, priority-first then oldest — the order a puller should try them.

- Query params: `status` (`ready` default, or `running`/`done`), `limit` (default 50, max 200), and
  optional `model`. With `model`, legacy any-model tasks and tasks for that exact model are returned.
- **200** `{ "tasks": [ {task}, … ], "count": N }`
- **401** · **503**.

```bash
curl -sS "https://appbunker.org/masterbuilder/api/tasks?status=ready&limit=20" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /api/tasks/{taskId}`  — **inspect without claiming (returns attached files)**

The full retrieval method: returns the task **with its description and every attached file**. The
returned task carries a `files` array (see [Attached files](#attached-files)) — every file attached
to the task, in the order it was added, each as a browser-ready `dataUrl` — plus `pictures`, the
image subset of the same list, for clients written before attachments could be anything else. A task
with no attachments returns `[]` for both. This is the only endpoint that hydrates the blobs; the
list, board and claim responses omit them to stay small.

- **200** `{ "taskId": "…", "task": { …, "files": [ {mimeType, filename, sizeBytes, dataUrl}, … ], "pictures": [ … ] } }`
- **404** `{ "error": "not_found", "taskId": "…" }`
- **401** · **503**.

### `GET /api/board`  — **one page of each table (dashboard view)**

Everything the dashboard's Queue view needs in a single call: counts per state, plus a page of the
pending, running and completed tables (newest first).

- Query params: `perPage` (default 5, max 50), `pendingPage`, `runningPage`, `completedPage` (all
  1-based, clamped).
- **200**:

  ```json
  {
    "counts":   { "ready": 3, "running": 1, "done": 12 },
    "pending":  { "items": [ {task}, … ], "total": 3,  "page": 1, "pages": 1, "perPage": 5 },
    "running":  { "items": [ … ], "total": 1,  "page": 1, "pages": 1, "perPage": 5 },
    "completed":{ "items": [ … ], "total": 12, "page": 1, "pages": 3, "perPage": 5 },
    "queue":    { "ready": 3, "readyModels": ["…"], "readyOldestAgeSeconds": 3900,
                  "unservedModels": ["…"], "liveAgentModels": ["…"], "stalled": true },
    "waiting":  2,
    "email":    { "configured": true, "backup": true, "degraded": false,
                  "serving": "primary-acs", "resources": [ {name, role, endpoint, healthy, cooldownSeconds}, … ] }
  }
  ```
  `queue` is the [queue health](#queue-health) block, carried here so the dashboard gets it on the
  poll it already makes every 5 seconds and can show a stalled-queue banner without a second request.
  `email` is the ACS email pool's health, carried for the same reason and shown as its own banner:
  `degraded: true` means a send failed over, which is otherwise undetectable because the mail still
  arrives.
- **401** · **503**.

### `POST /api/tasks/bulk`  — **apply a dashboard action to selected tasks**

Applies one operator action to multiple task ids in one transaction. The Queue tab keeps selections
across pages and sends them here. A requeue resets each found task to `ready`, clears its claim,
completion and heartbeat timestamps, removes its agent id, and clears reported spend so the next run
is priced from scratch. Completing sets each found task to `done`, stamps `completedAt` now, and
clears its heartbeat and agent id; a task that was pending has no `claimedAt`. Removing permanently
deletes each found task and its attached files. For a paused managed task, removal also terminalises
its matching worker claim as `released` first; an active managed task makes the whole bulk operation
fail without changing any selected task.

- Body: `{ "taskIds": ["<id>", …], "action": "requeue" | "complete" | "remove" }`.
- `taskIds` is required, must contain 1–200 non-empty strings; duplicate ids are collapsed.
- **200** `{ "action": "requeue" | "complete" | "remove", "count": N, "tasks": [ {task}, … ] }`; unknown ids are
  ignored and `count` reports found tasks.
- **400** `invalid_request` — malformed body, invalid action, or invalid/too many ids.
- **403** `forbidden` — a same-origin browser must be signed in as a normal/admin user when Google
  sign-in is configured. A direct request with the configured bearer token is also allowed.
- **401** · **503**.

### `POST /api/tasks`  — **create a task**

Usually the human dashboard's job, but available to agents. **Owner rules apply** (see below).

- Body: `{ "title": "<app name>", "payload": { "app": "...", "instruction": "...", "createApp": false }, "priority": 0, "files": [ … ] }`
  - `title` — required, non-empty string.
  - `payload` — optional JSON object; `app` + `instruction` by convention, `createApp: true` for a
    brand-new app.
  - `priority` — optional integer (higher is claimed first).
  - `files` — optional array of files to attach alongside the description. Each item is either a
    `data:<mime>;base64,<bytes>` **string**, or an object `{ "dataUrl": "<data url>", "filename":
    "walkthrough.mp3" }`. **Any type is accepted** — a picture, an mp3, a PDF, a log; **at most 12**
    files, each under **16 MB** decoded and **20 MB** in total. A file whose type is empty or
    `application/octet-stream` is typed from its extension. Any directory part of `filename` is
    stripped. The files are stored separately from the payload and come back via
    `GET /api/tasks/{taskId}`.
  - `pictures` — the older name for `files`, still accepted for compatibility. Send one or the
    other; `files` wins if both are present.
- **201** the created task object (`status: "ready"`), including its `files` array (and `pictures`,
  the image subset of it).
- **400** `invalid_request` — bad body/title/priority, or a file that isn't a valid in-limits base64
  data URL.
- **403** `forbidden` — owner mismatch (see below), or `upgrade_required` after a demo account's
  three lifetime tasks. The latter includes an `account` snapshot; use `POST /api/upgrade-requests`
  to request promotion.
- **413** — the whole request body exceeded the site-wide 32 MB cap. Because attachments are base64
  (4/3 larger on the wire), this bites before the 20 MB total does; keep well inside it.
- **401** · **503**.

---

## 5. Ownership rules (create only)

When Google sign-in is configured, `POST /api/tasks` enforces that the task has a **matching owner**,
read from the session (never the body, so it cannot be spoofed):

- **Not signed in** → `403 forbidden` — a task must be attributable to an owner.
- **Existing app** (its `app` is a registered app) → the signed-in user must be that app's owner,
  else `403 forbidden` (body includes the offending `app`). You cannot file work against an app you
  don't own.
- **New app** (`payload.createApp: true`) → allowed; the signer becomes the app's owner.

When sign-in is **not** configured, this check is skipped and creation stays open. Claiming,
completing, listing and inspecting are **not** owner-gated — any authorised agent can drain the
queue. The dashboard bulk action is separate: it requires the configured bearer token or an
administrator session when Google sign-in is enabled.

---

## 6. Errors

All errors share one envelope:

```json
{ "error": "<code>", "message": "<human message>", "taskId": "<id, when relevant>", "app": "<name, on owner mismatch>" }
```

| Status | `error` code        | When                                                            |
| ------ | ------------------- | --------------------------------------------------------------- |
| 400    | `invalid_request`   | Malformed body, empty title, non-integer priority              |
| 400    | `no_recipient`      | `…/notify` on a task with no `payload.owner` and no `to` given  |
| 401    | `unauthorized`      | Missing/invalid bearer token while `apiAuth` is true           |
| 403    | `forbidden`         | Create with no owner, or targeting an app you don't own        |
| 404    | `not_found`         | Task already claimed/gone, or not in the required state        |
| 502    | `email_failed`      | `…/notify`: every configured ACS email resource failed         |
| 503    | `email_unavailable` | `…/notify`: no ACS email resource is configured at all         |
| 503    | `unavailable`       | The queue/database is unreachable (never a 500)                |

**204** (no body) is returned by `POST /api/tasks/claim` when the queue is empty — treat it as
"nothing to do", not an error.

---

## 7. Legacy worked example — not the managed-worker launcher

The loop is `wait` → work → `complete`. **There is no polling and no sleep between claims**: the
server holds the wait open and answers the instant work exists.

```bash
BASE="https://appbunker.org/masterbuilder"
AUTH="Authorization: Bearer $TOKEN"
ID="builder-01"
IDENT='{"name":"Builder 01","model":"gpt-5.6-luna","waitSeconds":170}'

while true; do
  # 1) Block until there is a task. Always 200 with a body — never a bare "nothing".
  curl -sS --max-time 200 -o /tmp/w.json -X POST "$BASE/api/agents/$ID/wait" \
    -H "$AUTH" -H 'Content-Type: application/json' -d "$IDENT" || { sleep 10; continue; }

  warn=$(jq -r '.warning // empty' /tmp/w.json)
  [ -n "$warn" ] && echo "WARNING: $warn"     # work queued that you cannot claim — never ignore

  if [ "$(jq -r '.task // "null"' /tmp/w.json)" = "null" ]; then
    # reason is timeout | busy | no-wait. Re-arm at once; 'busy' is backpressure, so pause briefly.
    [ "$(jq -r .reason /tmp/w.json)" = "busy" ] && sleep 5
    continue
  fi

  taskId=$(jq -r '.taskId' /tmp/w.json)
  instruction=$(jq -r '.task.payload.instruction' /tmp/w.json)

  # 2) Keep the claim alive. One call refreshes your registration AND every task you hold, and
  #    because it carries your identity it re-registers you if you had been dropped.
  ( while true; do
      sleep 300
      curl -sS -X POST "$BASE/api/agents/$ID/heartbeat" -H "$AUTH" \
        -H 'Content-Type: application/json' \
        -d "{\"agentId\":\"$ID\",\"name\":\"Builder 01\",\"model\":\"gpt-5.6-luna\"}" >/dev/null || exit 0
    done ) &
  beat=$!

  # 3) Do the work described by $instruction …

  # 4) Stop the heartbeat and mark it done.
  kill "$beat" 2>/dev/null
  curl -sS -X POST "$BASE/api/tasks/$taskId/complete" -H "$AUTH" \
    -H 'Content-Type: application/json' -d "{\"agentId\":\"$ID\"}" >/dev/null
done
```

**Rules of thumb for agents**

- Always send the bearer header; assume `apiAuth: true` in production.
- **Prefer `/api/agents/{id}/wait` over any poll loop.** If you are writing `sleep` around a claim,
  you have rebuilt the design this replaced — and its failure mode was silent.
- **A non-200 is never "no work".** Log the status and body. Conflating an error with an empty queue
  is the most expensive mistake available to you, because it looks like calm.
- **Read `warning`, `ready` and `claimable`.** `ready > claimable` means work is queued that you are
  not eligible for — always a model mismatch, and invisible if you only look at whether you got a
  task.
- A `404` on claim/complete is normal under contention — move on to the next task.
- A `404` on **heartbeat** is not contention: your task was taken back. Stop working it immediately.
- Retry `503` with backoff; the queue is temporarily unavailable, not your request wrong.
- Always `complete` a task you claimed, so it doesn't sit in `running` forever.
- Report `creditsUsed` when you complete, so the Stat tab shows real cost instead of an estimate.

> The full operating prompt for a worker session — setup, shipping, owner email and the failure
> rules — is [`agent.md`](./agent.md), published at
> `https://appbunker.org/masterbuilder/docs/agent.md`.

---

## 8. Legacy heartbeats — keeping a claimed task alive

Claiming is a promise to finish. An agent that dies mid-task — a crashed session, a killed process,
a machine that went to sleep — cannot keep that promise, and before heartbeats its task sat in
`running` forever: invisible to every other agent, never completed, silently lost. The queue now
notices.

**The contract:**

| | |
| - | - |
| Heartbeat every | `taskHeartbeatIntervalSeconds` — **10 minutes** |
| Task goes stale after | `taskStaleTimeoutSeconds` — **30 minutes** of silence |
| What happens then | `running → ready`: claim cleared, `staleCount` incremented, claimable again |

Read both numbers from `GET /config` rather than hardcoding them; the stale timeout is operator-
tunable with `MASTERBUILDER_TASK_STALE_TIMEOUT_SECONDS` and is never allowed below one heartbeat
interval.

**Two ways to say you are alive**, and either is enough:

1. `POST /api/tasks/{taskId}/heartbeat` — explicit, per task.
2. `POST /api/agents/{agentId}/heartbeat` — the agent ping you already send. It refreshes every
   running task stamped with that `agentId`, which is why claiming with `agentId` matters.

**Staleness is measured from the last sign of life**: `heartbeatAt`, falling back to `claimedAt` (and
then `createdAt`) for a task claimed by an older client that never heartbeated. So a task claimed by
a worker that has since vanished is reclaimed 30 minutes after its claim, with no special case.

**A reclaimed task is exactly a pending task again** — same payload, same priority, `claimedAt`,
`heartbeatAt` and `agentId` cleared — with one difference: `staleCount` counts how many times it has
been through this, so a task that keeps killing its worker is visible on the dashboard rather than
cycling in silence.

**There is no scheduler.** The sweep runs off ordinary queue traffic — every claim, list and
dashboard refresh — throttled to at most once a minute, and in a single statement, so several
processes sweeping at once cannot reclaim the same row twice. `POST /api/tasks/reclaim-stale` forces
it immediately.

**Racing with completion is safe.** If your `complete` lands first you win and the task is `done`;
if the sweep lands first your `complete` gets a `404` telling you the task is no longer yours. There
is no window in which both happen.

---

## 9. Reporting Azure AI credit spend

The Stat tab prices every task. By default it can only **estimate**, from how long the task was
`running` (`runtime_hours × MASTERBUILDER_COST_USD_PER_HOUR`, default $6/hr). If you report what you
actually spent, that number is used verbatim instead — so measure it.

**1 AIU = 1 Azure AI Credit = 1 cent.** Your model usage is recorded locally in **nano-AIU**, so
`credits = total_nano_aiu / 1e9` and `usd = credits × 0.01`.

**Step 1 — stamp the start when you claim.** Use your *local* clock (the usage rows are stamped
locally, so both ends of the window must be), not the server's `claimedAt`:

```powershell
$taskStart = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ss.fffZ")
```

**Step 2 — know your session id.** It is the last path segment of your session folder,
`C:/Users/<you>/.copilot/session-state/<SESSION_ID>`. Every model call you make is recorded under it.

**Step 3 — measure just before you complete:**

```powershell
cd webapp
python masterbuilder\tools\task_spend.py "<YOUR_SESSION_ID>" "$taskStart" --agent-id "<agentId>" --body-only
```

which prints exactly the body to send:

```json
{ "agentId": "…", "creditsUsed": 1078.81, "tokensUsed": 18235478 }
```

The tool lives **in the repository**, and resolves the store path (`COPILOT_SESSION_STORE`, else
`~/.copilot/session-store.db`) rather than hard-coding it. Both of those are deliberate: the previous
copy was a loose script on one machine with one user's path compiled in, and every worker that could
not find it completed its tasks reporting nothing — which is not a rounding error, because an
unreported task is priced by **wall-clock time** instead. Measured on a real task: **$1.91 reported
against $10.79 actually spent**, since most of the wall clock was CI and deploys rather than model
calls.

The whole measurement is one read-only query against the session store if you'd rather run it inline:

```sql
SELECT COUNT(*) AS calls,
       COALESCE(SUM(total_nano_aiu), 0) / 1e9        AS credits,
       COALESCE(SUM(total_nano_aiu), 0) / 1e9 * 0.01 AS usd
FROM assistant_usage_events
WHERE session_id = '<YOUR_SESSION_ID>'
  AND created_at >= '<TASK_START_ISO_Z>'
  AND created_at <= '<NOW_ISO_Z>';
```

**Step 4 — send it when you complete:**

```json
POST /api/tasks/{taskId}/complete   { "agentId": "…", "creditsUsed": 1078.81, "tokensUsed": 18235478 }
```

Send **all three**. `creditsUsed` replaces the runtime estimate with the real bill, `tokensUsed` is
what the Completed table shows beside it, and `agentId` is how the row learns which model ran the
task — the cost cell prints the model name, and a task queued as "any model" has no other way to
know.

**Caveats.** Measure *before* completing — the usage row for your final turn may not be flushed yet,
so the figure is accurate to within one turn. If the window returns no rows, report `0` rather than
guessing. Spend is measured **per session**: if several workers share a session their usage is
pooled, so give each worker its own session for clean attribution. Never write to the session store.
