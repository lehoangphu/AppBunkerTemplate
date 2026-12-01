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
agent guarantee. Legacy claims silent for 30 minutes are swept back to `ready`. Managed workers
instead use a durable, generation-fenced claim journal: expired execution becomes **paused**, still
`running`, until an operator explicitly resumes or releases it. A crash must not automatically
spend tokens or repeat shipping side effects.

A human **dashboard** at `/masterbuilder/` fills and watches the queue; the JSON **API** under
`/masterbuilder/api` is what agents talk to.

The dashboard has three tabs plus an admin-only **Users** tab. **Task builder** files one task: an **App name** picker and a **Task
instruction** box. The picker is **owner-scoped** — it lists only the apps the signed-in user owns
(from `registry.SUB_APPS`, filtered by `SubApp.owner == current_user().email`), plus a "Create a new
app…" choice that reveals a free-text field. **Admin accounts** (listed in
`masterbuilder.api.ADMIN_EMAILS`, currently `lehoangphu@gmail.com`, matched case-insensitively) are
the exception: they see **every** app in the picker, plus a hardcoded `AppBunker` option for generic
work spanning the platform, and may file a task against any of them. **Signed
out** (with Google sign-in configured) the
picker is empty and **the whole App name `<select>` is `disabled`/greyed**, the "Create a new app…"
option is `disabled`/greyed, the **Add task** button is disabled/greyed, and a note invites the user
to sign in. Disabled controls carry a `:disabled` style (reduced opacity, `not-allowed` cursor) so
they read as unclickable. When sign-in is **not configured at all**,
ownership cannot be enforced, so the picker falls back to every app (the check disables only itself).
On submit it POSTs `title = <app name>`, `payload = {app, instruction, model?, createApp?}` (`createApp:
true` only for a new app). The **App name picker is sticky**: the last-selected app is remembered in
`localStorage` under `mb-app-selected` and re-selected on the next page load — even after a browser
restart — and after a task is filed the picker **stays on the app just added** instead of snapping
back to the first app, since tasks are usually filed in batches for one app. `"__new__"` (Create a
new app…) is never persisted, so a reload never reopens the create field; a brand-new app is not yet
an option in the list, so the picker falls back to the first app while the name is remembered and
re-selected once that app exists. The server then stamps `payload.owner` with the **signed-in
creator's email** (read from the shared auth session, never the request body), so the app the task
builds is owned by whoever filed it, and stamps `payload.taskTitle` with an **auto-generated short
title** summarising the instruction (see [Auto-generated task titles](#auto-generated-task-titles)). The
final confirmation button disables itself and shows an animated spinner immediately while the task
POST is pending.
**Queue** shows **three tables — Pending, Running and Completed** — each
listing the latest 5 tasks with a **windowed** numbered pager at the bottom right; the Chat-style **tab
badge counts the pending tasks**. The panel carries **no heading of its own** — the selected tab
already says "Queue", so a second one was a word doing no work — and its **Refresh** button is pinned
to the card's top-right corner, out of flow, so the tables begin at the top of the card instead of
42px down it. Nothing can collide with it: the bulk-actions row is hidden until a row is selected,
the first table's head is a short "Pending 0" on the left, and both reserve a right gutter anyway.
Every visible row has a selection checkbox, and each table header can
select or clear the visible page. Selection is retained across pages. For a signed-in normal or admin user, selecting
one or more rows reveals an **Action** control with **Requeue**, **Mark as done** and **Remove** choices;
applying one action posts all selected ids together, then refreshes every table. Requeue resets a task
to `ready` and clears its run timestamps and measured usage; Mark as done sets `done` and stamps
completion; Remove permanently deletes the task and its attached files after confirmation. A managed
task can be removed only after its worker claim is paused: the same transaction first terminalises
that claim as a `released` replay tombstone, then deletes the task. Active or mismatched worker claims
refuse the entire selection, so dashboard removal cannot race live work and a retained supervisor can
reconcile that the removed task must never resume.
The pager shows the first page, the last page, the current page and
its immediate neighbours, with `…` standing in for each skipped run — **never more than seven
controls**, at any page count (see
[The pager is windowed because a flex row will not tell you it overflowed](#the-pager-is-windowed-because-a-flex-row-will-not-tell-you-it-overflowed)).
Agents still claim and complete work programmatically (`POST /api/tasks/claim`, `DELETE
/api/tasks/{taskId}`, `POST /api/tasks/{taskId}/complete`). Queue actions are restricted to an
authenticated normal/admin dashboard session or a direct bearer-token operator; same-origin browser fetches remain
authorised for reads even when a token is set. When Google sign-in is configured, the action controls
are available to signed-in normal/admin users; demo users can still view the queue but cannot mutate
it. When it is not configured, the existing open dashboard behavior remains.

The admin-only **admin** tab lists every persisted account and the pending upgrade requests. The
sole administrator (`lehoangphu@gmail.com`) can approve a pending request, atomically promoting its
demo account to normal; approved requests remain available through the admin API's audit response.

The columns per table are: **Pending** — Task, Owner, Added; **Running** — Task, Owner, Claimed;
**Completed** — Task, Owner, Completed, Running, Waiting, **Cost**. In **Pending** and **Running**
the timestamp cell stacks the local timestamp over the task's model name (or the any-model label for
legacy tasks) — there it says which model the task is filed against, and which one is holding it.
**Completed** does not, because its cost cell carries the model instead, where the name and the
number are worth reading together. The
**Task** cell shows a
single line: the **target app name in bold** (from `payload.app`, falling back to `title`), prefixed
in front of the auto-generated `payload.taskTitle`. Older tasks with no `taskTitle` show just the
bold app name. A **new app** task also carries a small "new app" badge. The instruction and short
task id are **not** shown in the cell. Timestamp columns (Added / Claimed /
Completed) render in the **viewer's local time** (`new Date(iso).toLocaleString()`). The two
duration columns are **computed client-side** from the stored timestamps: **Running** = `completed −
claimed` (how long it ran), **Waiting** = `claimed − created` (how long it waited before running),
formatted compactly (`8s`, `3m 12s`, `1h 5m`, `2d 3h`).

### The cost cell

Three stacked lines, and the order is the point:

```
$10.79 · 18,235,478 tokens     ← what it cost and what it used
1078.81 credits measured        ← only when the worker reported real spend
claude-opus-5                   ← which model actually ran it
```

The model comes from the completing agent's registration (`agentId` on `POST /complete`), so it is
the model that **did the work** rather than the one the task was filed against — the two differ
whenever a task is queued as "any model". A finished task with no model shows `—`, not the any-model
label: on a completed row that is not "any model would do", it is "the worker never said", and the
row has lost its audit trail.

A **measured** cost is shown exactly (`$10.79`); a **runtime-estimated** one is prefixed with `~`,
muted, and its tooltip says what it is an estimate *of*. That wording is deliberate. An unreported
task is priced `runtime_hours × MASTERBUILDER_COST_USD_PER_HOUR`, which is a **different quantity**,
not an approximation of the same one: measured on a real task, the estimate said **$1.91** where the
actual model spend was **$10.79**, because most of the wall clock was CI and deploys rather than
model calls. Calling that merely "estimated" invited it to be read as an approximate LLM bill.

The fix is for workers to report: `webapp/masterbuilder/tools/task_spend.py` sums the agent's own
usage from the local session store and prints the exact `complete` body, so there is no arithmetic
left to get wrong. See [Reporting Azure AI credit spend](docs/api.md) — §9.

**Stat** (to the right of Queue) is a read-only dashboard over the whole queue, served by one
`GET /api/stats` call. At the top, eight **summary cards**: total tasks, pending, running, completed,
distinct apps, distinct users, the average run time of completed tasks (`completed − claimed`), and
the **total USD cost** across every task (see [Task cost](#task-cost)). Below them, a **Tasks per
app** section draws one proportional bar per app — stacked done / running / pending segments —
labelled with the total, how many are done, **and that app's aggregated USD cost**, sorted by total
descending. A **segmented control** then switches a fourth view between **By day**, **By week** and
**By user**: the two time views draw one bar per bucket (created tasks as the main bar, completed as
a thin underline) so the same series reads as an activity timeline; the user view is one bar per
owner (total, the done count, **and that user's aggregated USD cost**). **Time buckets are keyed in
UTC** and a note says so. Everything is computed by a single pass over the tasks server-side
(`store.stats()`), so no backend-specific JSON operators are used and it behaves identically on any
database. The Stat tab loads when first opened and on its **Refresh** button; like the Queue, its
fetch is same-origin so it is authorised even when a token is set, and it degrades to an explanatory
error line when the database is down.

## Task cost

A task's USD cost comes from one of two sources, in order of preference.

**1. Measured spend (preferred).** When a worker completes a task it may report the Azure AI credit
spend it actually incurred: `POST /api/tasks/{id}/complete` accepts an optional
`{"creditsUsed": <number>}`, stored in the `credits_used` column. **1 Azure AI Credit = 1 cent**, so
cost is `credits × 0.01` used verbatim — runtime is ignored entirely for that task. The agent
measures it by summing its own `total_nano_aiu` from the local session store between claiming and
completing (`credits = total_nano_aiu / 1e9`); `docs/api.md` §7 is the agent-facing recipe and
`Q:\g\tools\task_spend.py` is the helper. The body is **optional**, so a worker that does not measure
keeps working unchanged and simply leaves `credits_used` NULL. That same completion call may also
carry the concrete model that actually finished the work (or just the agent id, from which the server
derives the registered model), so a task filed as "any model" still lands in Completed with the exact
model name that was used.

**2. Runtime estimate (fallback).** With no reported spend, the historical display uses elapsed
task runtime. This is **not an estimate of model tokens or actual AI billing**: waits, CI,
deployment and pauses can all extend wall time without a model call. Cost is `running_hours * rate`,
where `rate` is a flat USD/hour —
`6.0` by default, overridable with the **`MASTERBUILDER_COST_USD_PER_HOUR`** environment variable so
the operator can match a real machine/model bill without a code change. A **ready** task has not run
yet, so it costs `$0`; a **running** task accrues cost from when it was claimed up to now (so its
cost is live); a **completed** task's cost is fixed at its `claimed → completed` span.

`store._task_cost_usd` prices one task (measured first, else runtime) and `store.stats()` sums it
into `totals.costUsd` and into each `byApp[].cost` / `byUser[].cost`, all rounded to cents. The same
function also prices **every serialized task**: `store._row_to_task` adds a per-task **`costUsd`**
and a boolean **`costMeasured`** (true when priced from reported `credits_used`, false when estimated
from runtime) to the object returned by the list, board and claim endpoints, so the Queue's Completed
table can show each task's cost without a second call.
Timestamps are coerced to UTC before subtracting, so a naive/aware mismatch on any backend can never
raise. `totals.costRateUsdPerHour` echoes the rate in use, and **`totals.costMeasuredTasks`** counts
how many tasks were priced from real spend — the Stat tab's cost card labels itself "measured" or
"estimated" from it, because a total that mixes both is worth distinguishing.

**The per-task `costUsd` carries four decimals, not two, and the Completed table shows the credits
behind it.** Rounding to the cent server-side was actively misleading: 499.71 credits is $4.9971 and
400.37 credits is $4.0037, so two genuinely measured, genuinely different tasks appeared as a tidy
`$5.00` above `$4.00` and read as hardcoded placeholders — while a real 0.32-credit task came back as
`$0.00`, indistinguishable from spend that was never recorded at all. Four decimals keep the measured
figure intact for the client to round (and stop per-row costs drifting from the Stat tab's unrounded
total); `fmtUsdPrecise` in the front end prints cents normally but four decimals for an amount below a
cent, and a measured row renders a third muted line, `<credits> credits measured`, under the price.
An estimated row keeps its `~` prefix and muted styling instead. The cost is therefore auditable from
the table itself: `$5.00` is visibly 499.71 credits of recorded spend rather than a round number
somebody typed.

> **The one assumption:** that 1 AIU equals 1 Azure AI Credit. If the real Azure bill disagrees it is
> a single constant, `store.USD_PER_CREDIT`, to adjust.

## Completion reports — the dashboard is a second front door

The task AI writes one owner-readable report under `docs/execute.md`. The managed supervisor
submits that exact text to owner notification and queue completion; receipt metadata stays
separate. Accepted email is not proof of delivery. The dashboard retains the report independently.

So the report is stored and shown here too:

- **The supervisor sends it.** Managed `/complete` requires the same `report` as `/notify`.
  Legacy `POST /api/tasks/{id}/complete` still accepts an optional report. Two independently
  summarized accounts of one task must not replace a single authoritative report.
- **Double-click a Completed row** to read it. Only completed rows carry the affordance, because
  only they have a report; the row shows `cursor: pointer` and a tooltip, since a double-click with
  no visible cue is undiscoverable. It is also reachable by keyboard (the row is focusable, `Enter`
  or `Space` opens it) — a row that answers only to a double-click cannot be opened without a mouse.
- **The text is fetched on demand**, from `GET /api/tasks/{id}/report`. List and board responses
  carry only a `hasReport` boolean: a page can hold 50 rows, and shipping 50 free-form reports on
  every poll would put kilobytes on the wire to render a cursor change. That endpoint exists rather
  than reusing `GET /api/tasks/{id}` because the latter hydrates every attached file as a base64
  data URL — megabytes of image or audio to read a page of prose.
- **A task with no report explains itself.** Tasks completed before this existed, or by a worker
  that sent none, come back `200` with `report: null` and the panel says so. Returning `404` would
  make "no report" and "no such task" indistinguishable.
- **The report is rendered as text, never as HTML.** It is written by an agent, so treating it as
  markup would be an injection path straight into the operator's dashboard. `textContent` with
  `white-space: pre-wrap` preserves the headings and command output the agent wrote without
  interpreting any of it.
- **It is bounded** at `store.REPORT_MAX_CHARS` (200k), so a looping worker cannot write an
  unbounded blob into a row the dashboard fetches on a double-click.

### The stored report is the copy that cannot silently disappear

The dashboard copy was originally justified as a convenience for someone who would rather not open
their inbox. On 2026-08-18 it stopped being a convenience and became the reliable half of the pair.

An owner filed a task saying the system had not sent any email when a Fate Reader task finished. It
had: the worker's own session log shows two sends, at 16:32:53Z and 17:33:33Z, both returning ACS
`status: Succeeded` with message ids `a00f75ff-…` and `53569b8a-…`. Neither reached the owner.
Nothing in the platform could tell the two explanations apart, because:

- **The historical client sent outside MasterBuilder.** That has been replaced by server-side
  `mailer.py` and, for managed workers, journaled notification receipts.
- **ACS `Succeeded` means accepted, not delivered**, and the `ACSPAY` resource had no diagnostic
  settings and no Event Grid subscription, so nothing recorded delivery.
- **The sender is an Azure-managed test subdomain with no mailbox**, so a rejection bounces to
  nowhere and reaches no human.

Three layers of silence stacked on one another, and the visible result was an owner and a worker
holding contradictory accounts with no evidence between them. Two things came out of it:

1. **Diagnostic logging is enabled on `ACSPAY`** into Log Analytics, so per-recipient
   `DeliveryStatus` now exists. `AGENTS.md` has the query and the workspace id.
2. Managed claims retain the ACS message ID in **receipt metadata**, without changing the report
   shared by queue and email. Say *accepted*, not *delivered*, unless delivery was verified.

**What the new telemetry then showed, within the same hour:** a traced probe to the very address
that reported receiving nothing came back `DeliveryStatus: Delivered`, `IsHardBounce: false`, via
`aspmx.l.google.com`. The platform's mail is *accepted by the recipient's server*. So nothing was
lost in sending — the messages were filed somewhere the owner was not looking, which is the
ordinary fate of a `*.azurecomm.net` shared-reputation test sender carrying a `.zip` into Google
Workspace. **`Delivered` and "I never got it" are not a contradiction**, and the distinction was
invisible until there was a log to read.

The asymmetry is the point. An email can be filtered, quarantined, rejected or dropped by a party
none of this code controls; the stored report cannot. **When the two disagree, the dashboard is
right** — so a report that is merely a summary of the email, rather than the same text, throws away
the only account that is guaranteed to survive.

## The owner email is sent by this app now, over two ACS resources

`mailer.py` + `POST /api/tasks/{id}/notify`. This reverses the "MasterBuilder never sends email
itself" design noted above, and the reason is narrow enough to state in one sentence:

> **A fallback cannot be automatic while the send lives outside the app.**

The worker used to send the §6 notification with the machine's `send-email` skill, which reads a
single `ACS_EMAIL_CONNECTION_STRING`. It has one Azure Communication Services resource and no idea
that `ACS_EMAIL_BACKUP_CONNECTION_STRING` exists. So a resource-level outage — the ordinary kind
here, since the subscription holding `phublogACS2` is disabled and read-only — meant the
notification did not go out at all, and because the email is the *last* step of a task, nothing
downstream noticed. That is the same shape as every other failure in this app's history: a silence
with no observer.

Moving the send in here buys exactly one property, and it is the one the task asked for: **prefer the
primary, use the backup only when the primary is not working.** `mailer` is a thin layer over the
platform's `webapp/acs_pool.py`, so it inherits that behaviour rather than reimplementing it:

- **Preference is ordering, not stickiness.** The pool walks its resources in declared order —
  primary first — on *every* send. There is no "currently selected resource" to get stuck on, so a
  send never keeps using the backup once the primary is healthy again.
- **A failure is remembered for `acs_pool.COOLDOWN_SECONDS` (60 s), not rediscovered.** A dead
  primary is skipped for a minute instead of costing every subsequent send its timeout first. That
  matters more here than it looks: the App Service runs **one worker with 32 threads for the whole
  site**, so a resource that *hangs* rather than refusing would park threads every app shares.
- **The cooldown expiring is the entire fail-back mechanism.** There is no health check to run, no
  flag to flip and nothing to reset by hand — a minute after the primary recovers, the next send
  uses it again.
- **A caller error never fails over.** A missing recipient raises before the pool is entered, so one
  honest rejection does not become two round trips and the same rejection with both resources marked
  down.

**The connection string and the sender travel together.** ACS verifies a `From` against one
resource's own domain, so the backup has its own verified sender and borrowing the primary's would
be rejected every time. `acs_pool.from_env` drops a resource whose sender is missing, which means a
half-configured backup counts as **no backup** rather than as a broken one. Failing over is
invisible to the reader except for the `From` address, which necessarily changes.

**The failover is reported, because it is silent by construction.** A send that quietly moved to the
backup still arrives, so nothing about the mail itself would ever betray a primary that has been
dead for weeks — the same trap `aiBackup` exists for on the LLM side, one service over. So:

- `/config` publishes `email`, `emailBackup` and `emailResources` (name, role, endpoint, healthy,
  cooldownSeconds), computed from what real sends taught the pool — no probe is made;
- `GET /api/board` carries the same thing as `email:{configured, backup, degraded, serving,
  resources}` on the poll the dashboard already makes every 5 seconds, and a **banner appears above
  the Queue tables** naming the resource that is not answering and the one now serving. It sits
  beside the "nothing is listening" banner, and for the same reason: the state it describes reads as
  completely normal from every other surface;

- the notify response itself returns `resource`, `role` and `failedOver`, so a worker's report says
  *which* resource took its mail instead of assuming the primary did.

> **`serving` is the first *healthy* resource, and `null` when every resource is cooling down** —
> not "the one the pool would try next". `acs_pool` deliberately keeps trying a cooling resource
> (all-failed and nothing-configured are different states), so the obvious reading names the dead
> primary, and the banner then tells an operator their mail is going out through a resource that is
> down. `check_masterbuilder_email.py` asserts both halves of that.
**The reply says `accepted`, never `sent`.** ACS taking a message is not a statement that anyone
received it, so the endpoint returns `status: "accepted"` with the ACS
`messageId` — the handle that appears as `CorrelationId` in the Log Analytics
`ACSEmailStatusUpdateOperational` table, and the only way to find out later what actually happened
to the mail.

**Both failures are distinguishable, because the worker's response to them differs.** `503
email_unavailable` means no ACS email resource is configured on this deployment. Legacy clients may
use their established fallback; managed workers retain an `unavailable` receipt rather
than sending outside the journal. `502 email_failed` means every configured resource
was tried and none answered — the mail is not going out, and the worker must say so in its report
rather than claim an email that never happened. Collapsing those two into one status would put the
worker back to guessing, which is how this app got its email problem in the first place.

The body is the worker's report verbatim, in both `plainText` and an HTML `<pre>` — **escaped**,
exactly as the dashboard renders a report with `textContent`, because the text is written by an
agent and treating it as markup would be an injection path into the owner's inbox. It is truncated
at `mailer.BODY_MAX_CHARS` (60k) with a line saying so; the full text always survives on the
dashboard, which is the copy that cannot be filtered.



Every task filed through `POST /api/tasks` gets a short **`payload.taskTitle`** stamped by the
server so the Queue tab can represent each task at a glance rather than showing the app name three
times. When an instruction is present, `create_task` calls `llm.generate_title(instruction)`, which
asks **gpt-5.6-luna** for a single imperative line of **at most 9 words** and tidies the reply
(strips quotes/trailing period, clamps an over-long answer to the word cap with an ellipsis). It
lands in the payload — no schema change, since `payload` is already opaque JSON returned by every
endpoint — and the front end's `taskLabel` renders it after the bold app-name prefix in the Task cell.

Title generation **never blocks task creation**: `generate_title` catches `LLMError` and, when luna
is unconfigured or unreachable, falls back to `llm.fallback_title` — the leading words of the
instruction (capped, ellipsised). So a task filed with the model down still shows a readable title,
and the capability disables only itself, following the platform rule. The `_respond` helper luna
calls is shared with the Talk-to-edit formatter, so both features use the one v1 Responses API path.

## Talk to edit — dictate a task instruction

> **Where the code lives (changed).** The recogniser described in this section was moved out of
> `masterbuilder.js` into the platform module **`webapp/static/js/dictation.js`**, so Fate Reader's
> *Hỏi đáp với AI* box could run on the same engine instead of growing a second copy of it. Nothing
> below changed in behaviour: same continuous recognition, same 4-minute token re-mint, same
> English/Vietnamese identification, same headset preference and mid-dictation switch, same waveform
> and live transcript, same ids and same strings. This page is still the reference for *what* the
> engine does; the file it does it in is now shared.
>
> The argument for sharing it is the platform's own, one layer down: `speech_pool.py` exists because
> four apps each read `AZURE_SPEECH_KEY` themselves, so one dead resource silently took the voice out
> of all of them and each reported it as a local failure. A browser-side copy per app has exactly
> that shape — Fate Reader's V1 chat already carried a drifted partial copy of this engine, with no
> waveform, no live transcript and no headset handling, which is what that drift looks like.
>
> What stayed in this app is what is this app's: the button's copy, and what the words are *for* —
> `formatDictation()` posting the transcript to `POST /masterbuilder/api/format` and writing the
> result into the instruction box. The app passes the engine its elements, its `t()` and its
> `onFinal`; the engine owns the microphone, the token and the recognition.
>
> Guarded by **`tools/check_masterbuilder_talk.py`** (Playwright, dev-only), which presses the real
> button: the engine is loaded, the waveform is built by `prepare()`, pressing mints a Speech token
> and starts recognition, and pressing again stops and reports "no speech" **without** posting to
> `/api/format` — an empty transcript must never be able to overwrite the instruction box.

The Task builder has an optional **"Talk to edit"** control beneath the instruction box that lets a
user dictate instead of type. It has two moving parts, and both stay server-side for their secrets:

1. **Speech-to-text in the browser.** Pressing "Talk to edit" mints a short-lived **Azure Speech**
   token (`POST /masterbuilder/speech/token`), loads the Speech SDK, and runs continuous
   recognition with **automatic English/Vietnamese language detection**. The subscription key never
   reaches the browser — only the ~10-minute token does (the `webapp/vietnamese/speech.py` pattern).
   The button flips to **"Stop & format"** while listening, with a pulsing red dot and a live status
   line.

   **A live waveform confirms the active microphone and that recording is running.** While
   dictation is armed, the client opens a second `getUserMedia` stream on the **same selected
   microphone** (the explicit headset `deviceId` when one is chosen, otherwise the browser default)
   and feeds it into a Web Audio `AnalyserNode` (`fftSize` **2048**, a ~43ms window, so each
   animation frame sees most of the slice it is measuring).

   What it draws is a **scrolling history, not a level meter**. Every animation frame computes an RMS
   from the time-domain samples and keeps the loudest reading of the current slice; every
   `WAVE_SLOT_MS` (**~71ms**, i.e. `WAVE_HISTORY_MS` **4000** ÷ `WAVE_BAR_COUNT` **56**) that peak is
   pushed onto a fixed-length ring of samples and the strip is repainted. Bars run oldest on the left
   to newest on the right, are scaled about their centre so the shape is mirrored the way a recorded
   waveform is drawn, and fade with age so the strip reads as scrolling. `WAVE_FULL_SCALE_RMS`
   (**0.25**) is the RMS that fills the strip; `WAVE_MIN_SCALE` (**0.04**) means silence still draws
   a hairline down the middle, so "live but quiet" never looks like "off". If frames stop arriving —
   a backgrounded tab — the loop pushes empty slices for the real elapsed time, so the strip always
   spans the same four seconds rather than silently stretching.

   The overlay covers the **bottom half of the instruction textarea** — `top: calc(50% + 1rem)` to
   `bottom: 0.7rem`, the `1rem` being half the field's header row, which is what keeps the strip on
   the textarea's midline both in the ordinary layout and in the maximized editor — so it sits
   directly above the "Talk to edit" button and leaves the dictated text above it readable. It is
   `pointer-events: none`, so the textarea underneath still scrolls and takes the caret.

   **It is shown for the whole time the microphone is live**, from the moment recording starts until
   it stops, so it doubles as proof that recording is still running. (It previously appeared only
   above a speech threshold and lingered briefly after each phrase, which meant a user between words
   could not tell a listening app from a dead one.) Stopping dictation, canceling it, or switching
   microphones tears the meter stream down and hides the overlay immediately.

   **A live transcript sits directly below the waveform, so the pair reads as one recording HUD.**
   The bars answer "is my voice being captured"; they cannot answer "are the right words being
   heard", which is what actually decides whether a dictation is worth finishing. Continuous
   recognition already emits an interim hypothesis for the phrase in flight (`recognizing`) well
   before it settles it (`recognized`), so `#mb-talk-transcript` renders **finalised chunks in
   ordinary text followed by the in-flight hypothesis, muted and italic** — settled-looking text
   that rewrites itself under the reader looks like a bug rather than like speech recognition. The
   hypothesis is held in `talk.partial`, is replaced by the finalised chunk on `recognized`, is
   reset whenever a new recognizer is built (a microphone switch), and is **never pushed into
   `talk.chunks`**, so what goes to the formatter is still only what the service finalised. The
   separating space belongs to the hypothesis, so an empty one cannot leave a trailing space.

   It lives inside `#mb-instruction-group`, between the instruction field and the Talk row, which is
   what keeps it under the waveform **and** carries it into the maximized editor (that whole group is
   physically moved into the overlay). It is a **fixed-height scroller pinned to its newest line**
   (`max-height: 6.5rem`, `30vh` maximized) rather than a block that grows: a long dictation would
   otherwise push the "Stop & format" button off a phone screen — the one control needed to end the
   recording — and a panel that stayed where the user left it would show the oldest words while the
   newest scrolled out of sight. Its `margin-bottom: 0.3rem` exists solely to cancel
   `.mb-row-talk`'s `-0.3rem` pull-up, which would otherwise drag the button onto the panel's bottom
   border; a hidden panel is `display: none` and contributes no margin, so the idle layout is
   untouched. It appears when the microphone is being prepared, shows a translated hint until the
   first words land, and is cleared once the formatted instruction is written — but is **left on
   screen when formatting fails**, because it is then the only copy of what was said. It is
   deliberately **not** an aria-live region (interim text is rewritten several times a second, which
   would talk over the speaker); the status line beside the button stays the announced surface, and
   for the same reason it replaced the old "last 80 characters" echo in that status line.

   **The token is refreshed for the whole recording, so long dictations work.** The Speech
   authorization token lives only ~10 minutes and is minted once, when listening starts. A recording
   that outlives it — a multi-minute dictation, or even a short one begun a while after the token was
   minted (the mic-permission prompt, thinking pauses) — was dropped with an authentication error on
   the SDK's next internal reconnect, so "Talk to edit" failed on long input. While listening, the
   client now re-mints a fresh token every 4 minutes (`TOKEN_REFRESH_MS`, comfortably inside the
   10-minute lifetime) and assigns it to `recognizer.authorizationToken`, so recordings of **five
   minutes and beyond** keep going. The timer is cleared on stop and on a `canceled` event; a failed
   refresh is non-fatal because the still-valid token carries the session to the next attempt.

   **Bilingual recognition.** Rather than a single fixed `speechRecognitionLanguage`, the recognizer
   is built with an `AutoDetectSourceLanguageConfig.fromLanguages(["en-US", "vi-VN"])` and
   `SpeechServiceConnection_LanguageIdMode = "Continuous"`, via
   `SpeechRecognizer.FromConfig(config, autoDetect, audio)`. Continuous language identification lets
   the speaker dictate in either English or Vietnamese — or switch between them mid-dictation — and
   Azure recognises each utterance in the language actually spoken (up to four candidate languages are
   allowed in this mode; two are used). The transcript is then handed to the server's LLM unchanged;
   luna shapes speech in either language into a task instruction.

   The Speech SDK is **vendored** at `static/vendor/speech.sdk.bundle-min.js` and loaded on demand as
   a classic `<script>` that exposes `window.SpeechSDK` (the button's `data-sdk-url` points at it).
   It is deliberately **not** pulled from a third-party CDN at runtime: jsdelivr's ESM (`+esm`)
   transform of `microsoft-cognitiveservices-speech-sdk` was unreliable and failed with
   *"Failed to fetch dynamically imported module"*, which killed the feature. Serving our own copy
   removes that dependency. To update it, drop a newer browser bundle from the npm package
   (`distrib/browser/microsoft.cognitiveservices.speech.sdk.bundle-min.js`) into that folder.

   **AirPods (and any Bluetooth headset) are used automatically, and the button says so.** On a
   phone the user is usually wearing AirPods, and the microphone that should be listening is the one
   in their ears — not the one at the bottom of the handset. Two different things have to happen and
   which applies depends on the platform, so both are handled:

   - **iOS/macOS route audio at the system level.** `enumerateDevices` reports a single default-ish
     input already *named* after the headset, so there is nothing to select — the job is to notice
     and say so. The code deliberately passes **no** `deviceId` here; overriding the system route
     buys nothing and risks fighting it.
   - **Android and desktop Chrome enumerate the headset as its own `audioinput`**, while the default
     may still be the built-in mic. The job there is to pick the headset's `deviceId` explicitly, via
     `AudioConfig.fromMicrophoneInput(deviceId)` instead of `fromDefaultMicrophoneInput()`.

   Detection is by device **label** (`/airpod|beats|bluetooth|hands-free|headset|headphone|bt|wireless/i`),
   because that is the only signal a browser exposes — there is no "is this Bluetooth" flag on a
   `MediaDeviceInfo`. **Labels are blank until microphone permission has been granted**, which is why
   `startListening` calls `getUserMedia({audio:true})` itself first (`primeDeviceLabels`, the probe
   stream is stopped immediately) rather than letting the SDK raise the prompt: the choice of mic has
   to be made *before* the recogniser is built. Before permission has ever been granted there is
   nothing to detect and the indicator simply stays hidden — the feature disables only itself.

   **The indicator is correct on page load, before anything is pressed.** `initTalkToEdit` calls
   `refreshMic(true)`, and that `true` is a licence to probe: if `enumerateDevices()` comes back with
   inputs but no labels, `probeDeviceLabels()` opens a capture for a moment purely so the labels
   become readable, re-enumerates, and stops the stream in a `finally`. This is needed because
   **Safari (iOS especially) exposes device labels only while a capture is live** — a granted
   permission is not enough — so without it the list is a set of nameless inputs and the AirPods
   glyph could never appear until the user had already pressed the button once.

   The probe is gated on `navigator.permissions.query({name: "microphone"})` reporting **`granted`**,
   and on nothing else: `prompt` (or a browser that does not answer the query, or throws on the
   name — Safari only implemented it in 16) is treated as "do not look", so a first-time visitor is
   never met with a permission dialog they did not ask for. A single in-flight probe is shared, and
   the same permission status object is watched for `onchange`, so the moment the user grants
   permission during their first dictation the indicator re-resolves itself.

   **The switch also happens mid-dictation.** A `devicechange` listener re-reads the device list; if
   the preferred microphone has changed while listening, `switchMic` stops and closes the current
   recogniser and starts a new one on the new input, **keeping the transcript so far** (`talk.chunks`
   is untouched), and the status line says which mic it moved to. Putting AirPods in — or pulling
   them out — mid-sentence therefore moves the microphone with nothing for the user to press. The
   deliberate stop is not reported as an error (`canceled` ignores events while `talk.switching` is
   set, or from a recogniser that is no longer the current one), and if the user presses
   "Stop & format" during the reconnect the new recogniser is stopped rather than left running.

   The indicator itself is an inline **AirPods SVG glyph inside the Talk to edit button**
   (`#mb-talk-airpods`), drawn in `currentColor` so it inherits the button's state colour including
   the listening red, with a translated `title`/`aria-label` naming the device ("Using Phu's AirPods
   Pro for the microphone"). It is refreshed on load (so a returning user with permission already
   granted sees it before pressing anything), on every `devicechange`, and on the language toggle.
2. **LLM shaping on the server.** Pressing "Stop & format" stops recognition and POSTs the raw
   transcript to `POST /masterbuilder/api/format`, which asks **gpt-5.6-luna** (Azure OpenAI, v1
   Responses API) to turn it into a crisp task instruction, and drops the result back into the box.
   The behaviour depends on what is already there:
   - **Empty box** → the model **summarises** the dictation into a fresh task instruction.
   - **Existing text** → the current instruction is passed as **context** and the model **builds on
     top of it**, folding in the new dictation and returning the complete, updated instruction.

   **The instruction is written in the language that was spoken.** The browser weights each
   recognised chunk by the language Azure detected for it (via
   `AutoDetectSourceLanguageResult.fromResult`) and sends the dominant one as `language` (`"vi"` or
   `"en"`) alongside the transcript. `llm.format_instruction(transcript, existing, language)` appends
   a directive to the system prompt — *"Write the task instruction in Vietnamese (tiếng Việt)."* for a
   Vietnamese dictation, *"…in English."* for anything else (including an absent/unknown hint, which
   preserves the previous English default). So dictating in Vietnamese now yields a Vietnamese
   instruction, independent of the UI language toggle.

luna is chosen because its credentials are among the few set on the App Service, so the feature
works in production with no extra configuration. The whole control is gated behind a single
capability flag: `/config` reports `talkToEdit: true` only when **both** Speech and the LLM are
configured; otherwise the row stays hidden and everything else works unchanged.

### The LLM has a failover, and it is a different resource on purpose

`llm._respond` tries main luna, then `AZURE_OPENAI_LUNA_BACKUP_*`. Both call sites — the dictation
formatter and the task-title generator — go through it, so the failover is the transport's property
rather than something either has to remember. The two endpoints are byte compatible (same v1
Responses body, same deployment name), so failing over swaps endpoint and key and nothing else.

The distinction that matters: **the `AZURE_OPENAI_TERRA_*` names in `_ENDPOINT_VARS` are not a
failover.** They are the same endpoint and key on the same resource, kept only so a rename could land
gradually — and `_first_set` picks the first *configured* name, so with luna set it never tries them
anyway. That stopped being academic when the subscription holding main luna was disabled: main
shares one resource and one key with both realtime deployments and FLUX, every one of them returned
`401` at once, and this module lost dictation and titles while a healthy backup sat configured and
unused in another subscription.

Three rules the transport enforces:

- **A failover is logged at warning level, on every call.** A backup that answers silently is worse
  than no backup: the user sees a normal answer while an outage that ought to be fixed stays
  invisible for as long as the backup holds.
- **A malformed request never fails over** (`400`, `413`, `422`). The backup would reject it
  identically, so trying it only doubles the wait and hides our own bug behind a second failure.
- **A failed main is skipped for `_MAIN_COOLDOWN_SECONDS`**, so a dead resource is not re-timed-out
  on every call — but it stays in the list, because a preference that could *exclude* an endpoint
  would be able to turn a one-sided outage into a total one.

`is_enabled()` is keyed on "is there any usable endpoint", not on main specifically, so an outage on
the main resource degrades nothing while a backup is configured. `/config` publishes `aiBackup` so an
operator can tell "running on the backup" from "fine" — which look identical from the outside.

**Confirm overlay on "Add task".** The **Add task** button no longer files immediately. It opens a
modal overlay — *"Please confirm that you want to add this task."* — showing the target **App**, a
live **Model** picker (below) and the final **Task instruction**, with two choices: **Submit**
(actually POSTs to `/api/tasks`) or **Back to edit** (closes the overlay, keeping the form intact).
The backdrop and `Esc` also act as "Back to edit". This gives dictated instructions a final human
check before they enter the queue. The backdrop both dims *and* **blurs** the page behind it
(`backdrop-filter: blur(8px)`, with the `-webkit-` prefix for iOS Safari, since every app here is
installable as a PWA) so the dialog reads as a layer above the page rather than part of it.

### The model is chosen on the overlay, not just displayed there

`#mb-confirm-model` is a **`<select>`**, not a line of text. It was text, taken from the collapsed
**Advanced** section, and that combination made the routing decision effectively unreachable: nobody
opens a closed `<details>`, so tasks went to the queue as "any available model" while the last
screen before Submit stated a decision it offered no way to take. Now the confirmation card is where
the model is picked.

Four properties are load-bearing, and `webapp/tools/check_masterbuilder_confirm_model.py` drives a
real browser to pin every one of them:

- **It offers exactly what Advanced offers.** Both selects are built by one function,
  `fillModelSelect(select, models, preferred)`, from the same `models` list `GET /api/agents`
  returns, so they can never present different choices or label "any" differently. `openConfirm`
  seeds it from the last known list and *then* calls `loadAgents()`; `renderAgents` refills the
  overlay's copy only while it is open, and preserves the current selection, so a slow answer can
  never overwrite a choice made in the meantime.
- **It opens on whatever Advanced holds**, and a change made on the overlay is **mirrored back** into
  Advanced — the two are one decision, and the choice carries to the next task exactly as one made
  in Advanced would.
- **Changing it changes what is POSTed.** The `change` handler writes straight into
  `pendingTask.payload` — setting `model`, or `delete`-ing the key for "any available model" so the
  request never carries an empty string. A picker that only repaints is worse than no picker,
  because it reports a routing decision that did not happen; the check therefore asserts against the
  intercepted request body, not the DOM.
- **A chosen model survives its agent going offline.** `fillModelSelect` keeps the current selection
  on the list even when the refreshed `models` no longer contains it. `model` is a routing key, not
  a label — dropping it silently re-files the task as "any model", which is a different task,
  decided without telling anyone.

The overlay's picker is a full-width `.mb-input.mb-select` with its own `<label for>` and a hint,
rather than a `<dd>` in the compact `dl` the App line uses: the `dl` is a single flex row that a
real control would burst. It inherits `.mb-input`'s 16px floor, which is what keeps iOS from zooming
the page when it is focused (`AGENTS.md`, platform-wide).

> **Two deletions in `index.html` are load-bearing, and both have already happened once.**
> The overlay's wrapper element carries three separate jobs: `class="mb-overlay"` makes it
> `position: fixed`, `hidden` keeps it closed at rest, and `id="mb-confirm"` is what the script binds
> to. A commit editing the section above it dropped that one opening `<div …>` line while leaving its
> continuation line behind. The result looked like two unrelated bugs: the confirm card rendered
> inline at the bottom of the page **all the time**, and — because
> `confirmOverlay.addEventListener(…)` then threw on `null` at module scope — the script aborted
> *before* the Talk-to-edit button was wired, so dictation went dead too. Nothing logs a warning for
> this. If an unrelated control stops responding, check the browser console for a single
> `Cannot read properties of null` first: one missing element takes out every feature initialised
> after it.

**Full-screen instruction editor.** The instruction field carries a **maximize** button (⤢) in its
header. Pressing it opens a full-screen overlay (`#mb-fs`) for reviewing or editing a long
instruction; a **minimize** button (⤡), the backdrop and `Esc` all close it. Rather than duplicate
the textarea and re-wire dictation, the script **moves the whole instruction group** — the textarea
*and* the "Talk to edit" row — into the overlay while maximized and moves it back to its home in the
form when minimized, so the one textarea (and all its wiring) is reused and the **"Talk to edit"
button is available in full-screen mode** as required. In the normal (non-maximized) form the
textarea is taller (`rows="8"`, `min-height: 9rem`) and scrolls (`max-height: 60vh; overflow-y:
auto`); maximized, it grows to fill the overlay.

**Clearing the instruction.** Beside the maximize button sits a **clear** control (`#mb-clear`, ✕),
so a user can empty the box and refill it with a fresh dictation in one tap instead of select-all and
delete, which is fiddly on a phone and impossible one-handed. It is `hidden` while the textarea is
empty — `syncClearButton()` runs on every `input` and at the two places the script assigns the value
itself (after a task is filed, and after Talk-to-edit writes a formatted instruction) — so it never
sits in the header as dead chrome. Both header controls live in a `.mb-field-actions` flex row and
therefore travel into the maximized editor with the rest of the group.

It clears with `document.execCommand("insertText", false, "")` over a full selection rather than by
assigning `value`, because that keeps the deletion on the **browser's native undo stack**: a mistaken
clear is one ctrl/cmd-Z (or an iOS shake-to-undo) away from being recovered, where assigning `value`
would wipe the undo history and lose a long dictation outright. Assignment is the fallback for a
browser that refuses the command, and an `input` event is dispatched either way so the control
re-hides itself.

## Language toggle — English / Vietnamese

A small **segmented toggle at the top of the dashboard** (`English` | `Tiếng Việt`) switches the
entire UI between English and Vietnamese. It is **purely client-side** — there is no server round
trip and no new route — and the choice is remembered in `localStorage["mb-lang"]`, so it survives a
reload and applies the moment the page loads (before first paint of the translated strings).

How it works, all in `static/js/masterbuilder.js`:

- A single **`I18N = { en, vi }`** dictionary holds every user-facing string keyed by a short id
  (`btn.addTask`, `board.pending`, `talk.label`, …). `t(key, vars)` looks up the active language,
  falls back to English for any missing key, and interpolates `{name}` placeholders (used by
  `add.failure`, which carries the HTTP status).
- **Static text** in `templates/masterbuilder/index.html` carries `data-i18n="key"` (textContent),
  `data-i18n-placeholder="key"` (input/textarea placeholders), `data-i18n-title="key"` /
  `data-i18n-aria="key"` (the maximize/minimize buttons' `title` and `aria-label`) or
  `data-i18n-html="key"` (the API bearer-token note, whose translation keeps its `<code>` tags).
  `applyStaticI18n()` walks those attributes and also sets `<html lang>` to `en`/`vi`.
- **Dynamically built strings** — the Queue tables' *"Nothing
  here."* empty row, the "new app" badge, the board-unavailable and add-task notes, and every "Talk
  to edit" status line — are produced through `t()`, so switching language and re-rendering the board
  (`refresh()` is called on toggle when the Queue tab is open) relabels them too.
- The talk button's label tracks both language **and** listening state (`Talk to edit` ↔ `Nói để
  chỉnh sửa`, `Stop & format` ↔ `Dừng & định dạng`).

The toggle is styled `.mb-lang` / `.mb-lang-btn` in `masterbuilder.css` and sits left-aligned so it
never collides with the shared auth pill fixed to the shell's top-right. Adding a new visible string
means adding its key to **both** `en` and `vi` in the dictionary (the two key sets are kept
identical) and, for static text, tagging the element with the matching `data-i18n*` attribute.

**A missing key fails loudly in the UI and silently everywhere else.** `t()` falls back to English
and then to **the key itself**, so a string that is tagged `data-i18n` but absent from the dictionary
renders as the literal `talk.label` on the button. `applyStaticI18n()` overwrites the template's
own default text, so the sensible-looking fallback in the HTML does not save you. `talk.label` and
`talk.stop` were dropped from both languages by an unrelated commit and showed up exactly this way.
The check is mechanical — every `data-i18n*` value in the template plus every `t("…")` in the script
must exist in **both** `en` and `vi` — so run it after touching either file.

## App ownership

Every app has an **owner**: the Google account (email) responsible for it. `SubApp.owner` in
`registry.py` carries it. Apps built through MasterBuilder inherit the email of whoever filed the
task (captured in `payload.owner` and set on the new app's `SubApp`); every app that predates
ownership is grandfathered to `registry.GRANDFATHER_OWNER` (`lehoangphu@gmail.com`). When a worker
builds a new app from a task, it must set `owner=<payload.owner>` on the app's `SubApp`.

**`POST /api/tasks` enforces owner matching server-side** (in addition to the picker's client-side
scoping, which is convenience only). With Google sign-in configured:

- **not signed in** → `403 forbidden` ("Sign in to add a task.") — a task must have an owner;
- **an existing registry app** → the signed-in email must equal that app's `SubApp.owner` or be
  listed in `SubApp.admins`, else `403 forbidden` ("You can only add tasks for apps you own.", with `app` in the body).
  You cannot file work against an app you do not own or administer. App administrators (e.g.
  `Thainam83vn@gmail.com` and `Tazingdong@gmail.com` for `StockSim`, or `Peter.lethien@gmail.com` for `Music Note Learning` and `Reading grade 2`) see their administered apps in the picker and may file tasks to update them;
- **a new app** (`payload.createApp`) → always allowed; the signer becomes its owner.

**Admins bypass the app-match check.** An account in `masterbuilder.api.ADMIN_EMAILS`
(currently `lehoangphu@gmail.com`, matched case-insensitively via `api.is_admin`) may file a task
against **any** app. When an admin files against an existing app, `payload.owner` is stamped with
that **app's** registered owner (so the app owner is the one credited/notified), not the admin's
email; for a new or unknown app the admin becomes the owner. A signed-in admin also sees every app
in the Task builder picker (`__init__.index`). Admins are still required to be signed in.

The owner is read from the session, never the body, so it cannot be spoofed. When sign-in is not
configured, this check is skipped and creation stays open.


> **An idle agent is parked in the server, not looping in a client.** An interactive Copilot session
> does not wake itself up, so waiting is realised by a **blocking call the server holds open**
> (`POST /api/agents/{id}/wait`) which returns the moment work is filed — see
> [Dispatch](#dispatch--how-an-agent-is-given-work). The one-task-one-agent guarantee lives in the
> database, so any number of waiters is safe.

## File map

```
webapp/masterbuilder/
  __init__.py                        # blueprint (url_prefix=/masterbuilder), dashboard route, public docs routes, wires the API
  api.py                             # JSON contract: list / board / bulk actions / stats / create / claim-by-id / atomic claim / complete / inspect / config; speech token + format; token auth; 503 degradation
  speech.py                          # Azure Speech token minting for "Talk to edit" (key stays server-side)
  llm.py                             # gpt-5.6-luna (v1 Responses API) — shapes a dictated transcript into a task instruction
  mailer.py                          # compatibility exports for the shared webapp/platform_mailer.py implementation over acs_pool
  schema.py                          # masterbuilder_tasks + accounts/upgrade requests + masterbuilder_task_pictures tables, lazy-created, race-tolerant, ADD COLUMN migrations
  store.py                           # DB helpers: account roles/quota/approvals, list_tasks, counts, page_tasks, stats (per app/user/day/week), add_task, get_task (hydrates attached files), claim_by_id, claim_next, complete_task, normalise_files
  templates/masterbuilder/index.html # dashboard: inlined loading screen (critical CSS + #mb-loading + bootstrap) then language toggle + Task builder (+ Talk to edit, confirm overlay) + Queue (selectable Pending/Running/Completed with bulk actions) + Stat tabs; static text tagged data-i18n*
  templates/masterbuilder/docs.html  # public guides, rendered from docs/*.md (extends base.html)
  docs/api.md                        # agent-facing API reference, published at /masterbuilder/docs
  docs/agent.md                      # versioned tiny setup bootstrap at /masterbuilder/docs/agent.md
  agentdoc.py                        # reads docs/*.md and parses agent.md's "Instructions version: N" (cached on mtime)
  tools/check_agent_doc_version.py   # dev-only guard: bootstrap budget + agent/execute version bump
  docs/execute.md                    # pinned one-task contract, loaded only after claiming
  docs/worker.md                     # operator adapter/service/recovery guide
  worker/worker.py                   # direct Python 3 stdlib supervisor entry point
  worker/config.example.json         # non-secret operator configuration template
  worker/services/                   # launchd, systemd and Windows Task Scheduler templates
  worker_api.py                      # protocol 1 bearer-authenticated fenced worker routes
  worker_store.py                    # transactional acquisition journal and generation transitions
  static/css/masterbuilder.css       # app-specific styles only (.mb- prefix), incl. talk button + confirm overlay + language toggle (.mb-lang) + Stat cards/bars/segmented control
  static/js/masterbuilder.js         # EN/VI i18n dictionary + toggle, tab switching, task builder submit → confirm overlay, talk-to-edit (STT + format), selectable board tables + bulk actions + windowed pager + live refresh, agent directory refresh, Stat tab fetch + render
  static/vendor/speech.sdk.bundle-min.js  # vendored Azure Speech browser SDK (window.SpeechSDK) for "Talk to edit" — avoids a flaky CDN import
  masterbuilder.md                   # this file, mirrored to %OneDrive%\Phu\g\copilot\docs\masterbuilder.md

../tools/check_masterbuilder_layout.py  # dev-only Playwright check: the queue pager stays inside its card at every phone viewport and page count
../tools/check_masterbuilder_report.py  # dev-only Playwright check: double-clicking a Completed row opens the worker's report (and the keyboard path, and the no-report state)
../tools/check_masterbuilder_dispatch.py # dev-only: stall detection (stalled/unservedModels across every surface) + the claim-recovery response shape
../tools/check_masterbuilder_email.py   # dev-only Playwright check: the ACS email failover banner (healthy / failed over / all down), plus the server-side rule that `serving` is null when every resource is cooling
../tools/check_masterbuilder_loading.py # dev-only Playwright check: the loading screen paints with no stylesheet, animates, clears, and the second load is served entirely from the service worker's boot cache
../tools/check_masterbuilder_paint.py  # dev-only Playwright check: the app stylesheet is non-render-blocking, first paint beats it, the screen lifts only once it has applied, and the failsafe frees the app when it never arrives
../tools/check_masterbuilder_files.py  # dev-only: a task carries files of any type; `pictures` stays images-only for old clients; unknown types are named from the extension; the limits fit inside the 32 MB request cap
../tools/check_masterbuilder_confirm_model.py  # dev-only Playwright check: the confirmation overlay's model dropdown offers what Advanced offers, opens on it, mirrors back, files what it shows, and keeps a chosen model whose agent went offline
../static/sw.js                         # platform service worker — carries the opt-in `cache-boot-assets` message this app uses
```

Queue monitoring does not require a scheduled GitHub Actions workflow or Copilot automation.
The former **MasterBuilder queue watchdog** workflow was retired in October 2026: it repeatedly
failed, sending GitHub failure emails, for a task paused for review even when the queue had no
ready work and workers were listening. Queue/fleet diagnostics and explicit paused-task recovery
remain available through the existing dashboard, APIs and worker supervisor. The Azure
build/deployment workflow is separate and remains enabled.

## Public API documentation

Four guides live in `docs/` and are **published on the web** so any agent or operator
can read the contract without cloning the repo:

| File | Rendered | Raw | What it is |
| ---- | -------- | --- | ---------- |
| `docs/api.md` | `GET /masterbuilder/docs` and `/docs/api` | `GET /masterbuilder/docs/api.md` | The HTTP reference |
| `docs/agent.md` | `GET /masterbuilder/docs/agent` | `GET /masterbuilder/docs/agent.md` | Small setup bootstrap (≤4000 UTF-8 bytes, ≤600 words) |
| `docs/execute.md` | `GET /masterbuilder/docs/execute` | `GET /masterbuilder/docs/execute.md` | Pinned one-task execution contract |
| `docs/worker.md` | `GET /masterbuilder/docs/worker` | `GET /masterbuilder/docs/worker.md` | Operator configuration, supervision and recovery |

`agent.md` is fetched by URL at the start of every agent run, so its raw path is load-bearing —
do not rename it. Raw Markdown responses are sent with `Cache-Control: no-store`, so a worker never
receives a stale operating contract after a deployment. `_DOCS` in `__init__.py` is the allowlist:
a name not in it is a `404`, which is what keeps `/docs/<name>` from becoming a file-read primitive.

Rendering is server-side via the `Markdown` library (`fenced_code`, `tables`, `toc`, `sane_lists`),
template `templates/masterbuilder/docs.html`, which also renders cross-links between the
guides. All are **public on purpose** — they sit *outside* `/api`, so the bearer-token guard does
not apply, and neither names a secret. `_read_doc()` reads at request time (so edits show without a
redeploy) and refuses any path outside `docs/`.

### Versioned bootstrap and execution contract

`agent.md` carries `**Instructions version: 15**`; `agentdoc.py` parses the file (cached on
mtime+size), and `/config` and wait responses publish `agentDocVersion`. `/config` also publishes
`workerProtocolVersion: 1` and `workerInstructionsUrl` for `execute.md`.

The Python supervisor checks versions and caches the next task's execution contract without
invoking an AI. Already running tasks keep pinned instructions. A worker/protocol upgrade is an
explicit trusted-code operation, never execution of downloaded documentation.

Every behavioral edit to **either `agent.md` or `execute.md`** requires a strictly greater version.
`tools/check_agent_doc_version.py` compares both files against `HEAD` (or `--against <ref>`),
rejects unchanged/decreased versions, checks the bootstrap size, commands and local links, and
validates the separated task contract. It does not require the obsolete scheduled-worker lifecycle.

Wiring (per AGENTS.md):

- `webapp/app.py` — `from masterbuilder import bp as masterbuilder_bp` and
  `app.register_blueprint(masterbuilder_bp)`.
- `webapp/registry.py` — a `SubApp` (name `MasterBuilder`, url `/masterbuilder`, theme `#0f766e`,
  short_name `MasterBuilder`), so it auto-appears on the home launcher and is PWA-ready.
- `.env.example` — `MASTERBUILDER_API_TOKEN=` and `MASTERBUILDER_COST_USD_PER_HOUR=` (both blank)
  with explanatory comments.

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
  - `POST /api/tasks/claim` is the legacy atomic path: one statement picks *and* transitions
    the highest-priority ready row with `FOR UPDATE SKIP LOCKED`, so N agents draining the queue each
    get a different row and never contend.
  - Managed workers use `/api/workers/{agentId}/wait`, adding durable request replay and a fenced
    generation around task selection. Legacy APIs cannot mutate an active managed claim; the one
    operator-only exception is permanent removal after the managed claim is paused, which records a
    terminal release before deleting the task.
- **Degrade, never 500.** Every store call can fail three ways — no connection string
  (`RuntimeError` from `db.get_engine()`), a dropped connection (`OSError`), or a query error
  (`SQLAlchemyError`). All three mean "the queue is unavailable right now", which the API turns into
  a `503`. `/`, `/health` and the dashboard page stay green regardless.
- **Lazy, race-tolerant schema, with a migration.** `masterbuilder_tasks` is created on first use,
  not at import, so the app still starts when the database is down; a concurrent creator racing on
  the first request is treated as success. Because the `claimed_at`/`completed_at`/`credits_used`
  columns were added after the table first shipped, `ensure_schema` also runs idempotent
  `ALTER TABLE … ADD COLUMN IF NOT EXISTS` migrations (create_all never alters an existing table).

## Front end — every colour comes from the shared tokens

`static/css/masterbuilder.css` styles the dashboard, and **the one rule it must obey is that both
halves of a colour pair come from the same place**. The shared palette in
`webapp/static/css/style.css` flips six custom properties under `@media (prefers-color-scheme: dark)`:

| Token | Light | Dark | Used for |
| --- | --- | --- | --- |
| `--bg` | `#fbfbfa` | `#0d0d0d` | the page, and any *sunken* surface — input fields, table headers |
| `--surface` | `#ffffff` | `#141414` | raised surfaces — cards, buttons, pager |
| `--text` | `#0f0f0f` | `#f4f2ef` | primary text |
| `--muted` | `#737373` | `#8f8d89` | secondary text — labels, timestamps, ids, idle indicators |
| `--line` | `#e6e4e0` | `#262624` | every border |
| `--mb-raised` | `#f4f3f1` | `#22221f` | *app-local*, defined on `.mb`: the hover lift of a bordered control |

**The bug this table exists to prevent.** `.mb-input` originally read `background: #fbfbfa` with
`color: inherit`. Each half looks reasonable alone, and in light mode the pair is even correct —
`#fbfbfa` *is* what `--bg` resolves to. But `inherit` reaches `body`, which is `var(--text)`, so in
dark mode the fields painted `#f4f2ef` text on a pinned near-white box: a contrast ratio of
**1.08:1**, and the edit boxes were unreadable. `.mb-btn` and `.mb-page` had the identical defect at
**1.12:1** (`--text` on a pinned `#fff`), and the row's instruction cell had its mirror image — a
pinned dark `#4a4f55` on the dark card, **2.23:1**. That cell has since been renamed
`.mb-cell-title` and promoted from secondary text to the row's title, so it now simply inherits
`--text`; the point survives the rename, which is that it pinned one half of a pair.

Two consequences worth keeping:

- **`--border` was never a token, and a `var()` fallback is what hid that.** Eight rules said
  `var(--border, …)`, and because nothing defines `--border` every one of them silently used its
  fallback — three different ones (`#e6e4e0`, `#d9d7d2`, `#eeece8`), drawn as bright boxes on a dark
  card. The real token is **`--line`**. Since a fallback makes a typo'd token name indistinguishable
  from a working one, **no `var()` reference to a colour token carries a fallback**: a name that does
  not resolve fails loudly instead of quietly painting a light-mode colour. (A fallback on a
  *non-colour* token is fine and is used — `var(--safe-top, 0px)` on the overlay is correct, because
  the safe-area inset genuinely may not exist and `0px` is the right answer when it does not. The
  rule is about colour, where the fallback is a second, invisible palette.) The other ten fallbacks
  were dead anyway — `--surface` and `--muted` are always defined by the shared stylesheet, which
  `base.html` always loads. Unifying the three border fallbacks onto one token also makes the
  dashboard's borders consistent with the cards and tables elsewhere on the site.
- **`color-scheme: light dark` on `.mb-input` is load-bearing.** The caret, the `<select>` popup, the
  autofill wash and the textarea resize grip are native chrome; they follow `color-scheme`, not
  `color`, so without it a correctly-coloured dark field still drops a white popup list.

Only genuinely *tinted* values — the count and new-app chips, the amber warning note, the hover lift,
the `<select>` chevron (a `data:` URI, so its fill cannot inherit anything) and the dictation
button's recording red — are left to an explicit `@media (prefers-color-scheme: dark)` block at the
foot of the file. **Anything new that pins a colour belongs in that block or, better, in a token.**

**That block has to stay the last thing in the file, and this is not cosmetic.** A media query adds
no specificity, so between two rules with the same selector the *later* one wins. When the Talk-to-
edit and confirm-overlay styles were appended below the block, a dark override for
`.mb-btn-talk.is-listening` placed inside it would have been silently beaten by the pinned rule
underneath — the override would appear to do nothing, with no error and nothing wrong-looking in the
CSS. New component styles go **above** the block; the block stays at the foot.

The recording state is what proved it. `.mb-btn-talk.is-listening` pinned `#d1242f` for its text,
border and pulsing dot: **5.24:1 on white, 3.51:1 on `--surface` in dark mode** — below AA, and
invisible to anyone reviewing in light mode. Dark mode lifts it to `#ff6b5e` (**6.59:1**) rather than
tokenising it, because "recording" has to stay unmistakably red. The idle dot moved the other way,
from a pinned `#b7b4ae` (**2.07:1** on white, under even the 3:1 floor for a non-text indicator) to
`var(--muted)`.

`files/test_mb_contrast.py` is the check: it drives a real Chromium in both schemes, stubs
`/api/board` so every cell type and a multi-page pager render, resolves each element's *effective*
background by walking ancestors past the transparent ones, and asserts WCAG contrast. It measures the
rendered result rather than reading the stylesheet, which is the only way to catch "a token inherited
onto a hardcoded background", because the CSS reads fine either way. It also forces the states a
reviewer never sees — `.is-active` on the language toggle, `.is-listening` on the dictation button,
and the confirm overlay unhidden — since those are exactly where pinned colours survive.

### The pager is windowed because a flex row will not tell you it overflowed

`renderPager` drew **one button per page**. At three pages that is right; at twenty-eight it is a
row roughly 980px wide, and it was reported from an iPhone 15 Pro in landscape as the page numbers
running clean across the card border and off the left of the screen.

Two independent things made it possible, and both are the *same* CSS trap — **a flex item's
automatic minimum size is its content's**:

| Where | What it did |
| ----- | ----------- |
| `.mb-tablewrap` (flex item of `.mb-board`) | could not shrink below the pager's width, so the wrapper grew past the card |
| `.mb` (shrink-to-fit flex item of `.shell`) | took its **max-content** width, so on a 360px phone the whole app laid out at 596px and the page scrolled sideways at *any* page count |

**What makes this class of bug survive review is that the element you would measure looks fine.** A
flex container keeps its parent's width and lets its children spill out of it, so at 28 pages
`.mb-pager` measured a tidy **662px inside a 704px card** while its buttons ran to **x = −223px**.
Anything asserting on the container — or eyeballing the DOM inspector's box — sees no overflow at
all.

The fix is at the source, not in the stylesheet's ability to absorb it: `pageWindow(page, pages)`
returns first, last, current ± 1 and a `null` gap marker for each skipped run — at most **seven**
controls however many pages exist, and every page shown when there are few. A run of exactly one
skipped page is drawn rather than replaced, because `…` costs the same width as the number it hides.
The CSS then carries three safety nets so no future control can escape again: `flex-wrap: wrap` on
`.mb-pager`, `min-width: 0` on `.mb-tablewrap`, and `max-width: min(44rem, 100%)` on `.mb` — the
desktop measure is byte-identical (44rem), only the phone case collapses.

`tools/check_masterbuilder_layout.py` is the check, and it is **dev-only** — Playwright is
deliberately not in `requirements.txt`, the same rule as Pillow and `tools/generate_pwa_icons.py`.
It drives a real Chromium at three phone viewports × four page counts (1 / 3 / 28 / 400) × all three
boards, stubs `/api/board` so the count is chosen rather than whatever the dev database holds, and
asserts on the **controls' union rect**: inside the card's content box, no wrapper overflow, no
sideways document scroll, and the control count bounded. Reverting either fix fails it, naming the
−223px.

### The API guide at `/masterbuilder/docs` follows the same rule

`templates/masterbuilder/docs.html` styles rendered Markdown, which is a wider palette than a
dashboard needs — a link colour, an inline-code chip, a callout — so it declares **five app-local
tokens on `.mb-docs`** and flips them in one `@media (prefers-color-scheme: dark)` block at the foot
of the same style element. Everything else (`color`, every border) comes straight from the shared
tokens.

| Token | Light | Dark | Used for |
| --- | --- | --- | --- |
| `--mb-doc-link` | `#b3261e` | `#f0917f` | links, in the body and the top bar |
| `--mb-doc-code` | `#f3f1ee` | `#22221f` | the inline `<code>` chip, and `<th>` fill |
| `--mb-doc-quote-bg` | `#fbf7ea` | `#241f11` | the callout panel |
| `--mb-doc-quote-fg` | `#4a4636` | `#e6d8ab` | callout text |
| `--mb-doc-quote-rule` | `#d8b24a` | `#d8b24a` | the callout's left rule — the one deliberately *shared* value |

This page shipped with an **entire light palette hardcoded inline** — `color: #1c1b19` on a `--bg`
that goes `#0d0d0d`, plus the four tints above — so in dark mode it was near-black text on near-black
paper. It is the same defect as `.mb-input`, and it is worth noting that it reached `main` *while the
dashboard fix was being written*: a page composed entirely of hardcoded colours looks completely
correct to a reviewer in light mode.

**`<pre>` is the one thing that stays pinned in both schemes** — `#f4f2ef` on `#1c1b19`, 15.4:1
either way. A code block is a terminal, not prose; inverting it in light mode is the convention
every code-hosting site follows, and following the page's own scheme would make it disappear into
the callouts. It gains `border: 1px solid var(--line)` so it still separates from a dark page.

`run_docs()` in `files/test_mb_contrast.py` measures this page the same way as the dashboard — 16
further checks per scheme, plus a scan asserting the style block pins no light colour outside a
media query (`<pre>` excepted by name). 128 checks in total across the two pages.

## HTTP contract

### Account roles and demo allowance

When Google sign-in is configured, MasterBuilder persists one account per signed-in email in
`masterbuilder_users`. Existing task/app owners are grandfathered as `normal`; the existing
`lehoangphu@gmail.com` account is `admin`. Any other first-seen account is `demo` and may schedule
three lifetime tasks. The counter is not reduced when tasks are removed. A demo account at the limit
receives `403 upgrade_required`, may submit one pending request, and an administrator can approve it
to promote the account to `normal`. Bearer-token agent operations do not use account quotas. When
Google sign-in is unconfigured, the legacy anonymous/dev behavior remains open and quota-free.

Dashboard (human):

| Method & path | Purpose | Success |
| --- | --- | --- |
| `GET /masterbuilder/` | The dashboard page | `200` HTML |
| `GET /masterbuilder/config` | Capability flags the dashboard reads, and the agent-doc version a waiting agent watches | `200 {apiAuth, persists, talkToEdit, aiBackup, email, emailBackup, emailResources:[{name,role,endpoint,healthy,cooldownSeconds}], agentDocVersion, agentDocUrl, agentHeartbeatTimeoutSeconds, taskHeartbeatIntervalSeconds, taskStaleTimeoutSeconds, waitMaxSeconds, waitDefaultSeconds, maxWaiters, waiting, maxFiles, maxFileBytes, maxTotalFileBytes, queue:{ready, readyModels, readyOldestAgeSeconds, unservedModels, stalled}, fleet:{live:[model], dormant:[{model,silentSeconds}], dormantAfterSeconds}, account:null\|ACCOUNT, admin}` — `queue` degrades to nulls (never raises) so the tokenless stall signal survives a database outage; **`fleet` is the only signal here that does not require ready work to exist**, which is what makes a dead worker visible on an idle queue; `account` is the signed-in user's role/quota snapshot and `admin` controls the user tab; `emailResources` is what the pool learned from real sends, not a probe; the three `maxFile*` numbers are the attachment limits the Task builder enforces client-side so it refuses exactly what the server would |
| `GET /masterbuilder/api/account` | Signed-in account role, lifetime task usage and pending request | `200 {authenticated, account:{email,name,role,tasksUsed,taskLimit,upgradeRequested,…}}`; anonymous/unconfigured returns `account:null` |
| `POST /masterbuilder/api/upgrade-requests` | Demo user requests promotion. Body `{message?}` (max 2000 chars); duplicate pending requests are idempotent | `201 {requestId,status,account}` (or `200` for an existing/already-upgraded account) | `400`, `403`, `503` |
| `GET /masterbuilder/api/admin/users` | Admin-only users and upgrade-request audit list | `200 {users:[…], requests:[…]}` | `403`, `503` |
| `POST /masterbuilder/api/admin/upgrade-requests/{requestId}/approve` | Admin-only atomic approval and promotion | `200 {requestId,email,status:"approved",account}` | `400`, `403`, `404`, `503` |
| `POST /masterbuilder/speech/token` | Mint a short-lived Azure Speech token for in-browser dictation (same-origin/authorised) | `200 {token, region}`; `503`/`502` when Speech is unconfigured/unreachable |

### Managed-worker HTTP contract

Completion recovery (October 2026): the supervisor passes its trusted queue origin as
`MASTERBUILDER_PRODUCTION_URL`, so a scheduled service and its pinned shipping verifier agree on
the production host. The verifier retains the AppBunker default when a valid override is absent.
Fleet installation checks the bytes of all installed runtime files as well as the manifest, and
requires a stopped fleet with resolved claims before repairing drift. The adapter saves completed
responses to `pending-result.json` before independent verification and keeps bounded failure details
in `shipping-verification-error.log`. Its explicit `--recover-only` mode reuses retained output and
verifies PR/merge/deployment/live evidence without model inference; queue finalization still uses
the original fenced claim and notification journal. Unavailable runtime models remain configuration
failures, never inferred completions. See the operator guide for recovery prerequisites.
Deployment receipts may identify a later successful main-push production run that contains the
task merge. The helper verifies the exact run's workflow, branch, event, success, full revision and
GitHub ancestry before accepting it; a failed or unrelated workflow is not completion evidence.

`/config` additionally publishes `workerProtocolVersion: 1` and `workerInstructionsUrl` pointing
to `/masterbuilder/docs/execute.md`. See `docs/api.md` §2 for exact bodies/statuses.

| Path (under `/masterbuilder`) | Contract |
| --- | --- |
| `POST /api/workers/{agentId}/wait` | `{name,model,requestId,waitSeconds}` → `200 {reason,task,taskId,claim,agentDocVersion,workerProtocolVersion:1}`; durable same-ID replay; reasons `claimed/recovered/timeout/busy` |
| `GET /api/workers/{agentId}/claims/{requestId}` | `200 {claim,task}` for recovery; hydrate attachments through existing task GET |
| `POST /api/workers/{agentId}/claims/{requestId}/start` | `{leaseId}`; journal execution intent before AI launch |
| Same prefix + `/heartbeat` | `{leaseId}`; fenced execution liveness |
| Same prefix + `/pause` | `{leaseId,reason}`; retains task ownership |
| Same prefix + `/resume` | `{leaseId}`; rotate generation; no receipt→claimed, known receipt→finalizing without rerunning AI; unknown/sending→409 |
| Same prefix + `/release` | `{leaseId}`; paused→released requeues task; waiting with task:null→released cancels acquisition |
| Same prefix + `/notify` | `{leaseId,report}`; task owner only, journaled receipt |
| Same prefix + `/complete` | `{leaseId,report,creditsUsed?,tokensUsed?}`; same report, measured usage only, replay safe |

Claim fields are `{requestId,agentId,leaseId,taskId,state,reason,notification,report}`.
Conflicting/stale generations return `409`, invalid bodies `400`, missing claims `404`,
authentication failures `401`, unavailable storage `503`. Managed `running` rows expose
`workerState`/`workerReason`; paused rows are not ready work. `queue.managedPaused` on config/board
counts all paused notification work independently of ready-queue stalls, including rare interrupted
legacy sends. Unknown notification outcomes require operator review, not blind resend. Managed
routes require the configured bearer token even for a same-origin browser request.

Paused finalization retains `claim.report`. Resume with an `accepted`, `failed`, `unavailable` or
`no_recipient` receipt rotates the lease into `finalizing`, so recovery completes the stored report
without rerunning the AI or notifying again. With no receipt it returns `claimed`; an
`unknown`/`sending` receipt refuses with `409`. Legacy bulk actions reject live managed tasks;
only supervisor recovery may resume or release them.
The local supervisor requires its retained validated result to match canonical `claim.report`
before resuming finalization. Its idle `resume` reuses a pending `waiting` request ID without
treating a null task as a claim; idle `requeue` releases that request first.

An empty wait persists a `waiting` acquisition even though its task is null. GET the claim for its
lease and release it before abandoning the request or changing model/configuration. Fenced release
serializes against acquisition and retains a terminal tombstone, so an outstanding cancelled poll
cannot claim work afterwards.

### Legacy and dashboard JSON API

The following routes remain compatible for legacy claims. **Mutation routes cannot adopt, renew,
notify or complete managed tasks, and cannot bulk-modify active managed tasks**; use the managed
generation-fenced routes above. An operator may permanently remove a paused managed task as described
below.

| Method & path | Purpose | Success | Failure |
| --- | --- | --- | --- |
| `GET /api/tasks?limit=N&status=ready` | List tasks in a state (default `ready`), priority-first then oldest | `200 {tasks:[{taskId,title,payload,priority,status,createdAt,claimedAt,completedAt,heartbeatAt,agentId,staleCount,creditsUsed,costUsd,costMeasured}], count}` | `401`, `503` |
| `GET /api/board?perPage=5&pendingPage=&runningPage=&completedPage=` | One page of each table plus counts — powers the dashboard Queue view | `200 {counts:{ready,running,done}, pending:PAGE, running:PAGE, completed:PAGE, queue:{…}, waiting, email:{configured,backup,degraded,serving,resources:[…]}}` where `PAGE = {items:[…], total, page, pages, perPage}`, `queue` is the stall snapshot the Queue banner reads, and `email` is the ACS email pool's health the failover banner reads | `401`, `503` |
| `POST /api/tasks/bulk` | Dashboard action for selected tasks. Body `{taskIds:[…], action:"requeue"|"complete"|"remove"}`; `requeue` resets tasks to `ready`, `complete` marks them `done`, and `remove` permanently deletes them with their attached files. Removing a paused managed task first terminalises its matching worker claim as `released`; active or inconsistent managed claims refuse the atomic operation | `200 {action,count,tasks:[…]}` | `400 invalid_request`, `403 forbidden` (unsigned or demo dashboard session when auth is enabled), `401`, `503` |
| `GET /api/stats` | Aggregated statistics over the whole queue — powers the Stat tab | `200 {totals:{ready,running,done,total,apps,users,avgCompleteSeconds,costUsd,costRateUsdPerHour}, byApp:[{app,total,ready,running,done,cost}], byUser:[{user,total,done,cost}], byDay:[{date,created,completed}], byWeek:[{week,created,completed}]}`; `cost`/`costUsd` are USD priced from task runtime (see [Task cost](#task-cost)); time buckets are UTC (day series capped to the last 60, week series to the last 26) | `401`, `503` |
| `POST /api/tasks` | Create a task (optionally with attached files of any type) | `201 {taskId,title,payload,priority,status,createdAt,files:[…],pictures:[…],…}` | `400 invalid_request`, `401`, `403 forbidden` (owner mismatch / signed out), `403 upgrade_required` after three demo tasks, `413` (over the site-wide 32 MB request cap), `503` |
| `POST /api/format` | Shape a dictated transcript into a task instruction with the LLM. Body `{transcript, existing?, language?}`; with `existing` the model builds on top of it, else it summarises; `language` (`"vi"`/`"en"`, from the browser's detected dictation language) makes the instruction Vietnamese for Vietnamese speech, else English. Same-origin/authorised | `200 {instruction}` | `400 invalid_request`, `401`, `502`/`503 unavailable` (LLM unconfigured/unreachable) |
| `DELETE /api/tasks/{taskId}` | **Claim by id.** Atomic `ready → running`, returns the task | `200 {taskId, task:{…}}` | **`404 {error:"not_found", taskId}`** already claimed/gone; `401`, `503` |
| `POST /api/agents/{agentId}/wait` | **The agent's one call.** Upserts the registration, refreshes every task the agent holds, then **long-polls** until a claimable task exists and claims it atomically. Body `{name, model, waitSeconds?}` (`waitSeconds` clamped to `[0, waitMaxSeconds]`) | **Always `200`** `{agent, task\|null, taskId\|null, reason, ready, claimable, readyModels, readyOldestAgeSeconds, unservedModels, liveAgentModels, stalled, waiting, warning?, heartbeatEverySeconds, taskStaleTimeoutSeconds, agentDocVersion}`; `reason` ∈ `claimed`/`timeout`/`busy`/`no-wait` | `400 invalid_request` (missing `name`/`model`, non-numeric `waitSeconds`), `401`, `503` |
| `GET /api/agents/{agentId}/queue` | Read-only "is there work for me?" — the same counts without claiming | `200 {agentId, model, ready, claimable, readyModels, readyOldestAgeSeconds, unservedModels, liveAgentModels, stalled, waiting}` | `404 not_found` (unregistered), `401`, `503` |
| `POST /api/tasks/claim` | **Atomic "next task"** — server picks + transitions one. Body may carry `{agentId}` (or `X-MasterBuilder-Agent-ID`), which is stamped on the task and binds its liveness to that agent. Optional `waitSeconds` long-polls exactly like `/wait`. Runs the stale sweep first | `200 {taskId, task:{…}}`; **`204`** when the queue is empty | `401`, `503` |
| `POST /api/tasks/{taskId}/heartbeat` | **"Still working this."** Refreshes a **running** task's `heartbeat_at`; optional body `{agentId}` is recorded on the task | `200 {taskId, task:{…}}` | **`404`** if the task is not running (completed, or already requeued as stale — the worker must stop); `400 invalid_request` (bad `agentId`); `401`, `503` |
| `POST /api/tasks/reclaim-stale` | **Requeue abandoned tasks now.** Runs the stale sweep on demand; optional body `{timeoutSeconds}` (≥ one heartbeat interval) overrides the silence threshold | `200 {reclaimed:[{task}], count, timeoutSeconds}` | `400 invalid_request` (non-numeric or below one heartbeat interval); `401`, `503` |
| `POST /api/tasks/{taskId}/complete` | **Finish.** Atomic `running → done`; optional body `{creditsUsed, tokensUsed, report, model, agentId}` records real Azure AI spend, the worker's completion report, and the exact model that completed the task | `200 {taskId, task:{…}}` | `400 invalid_request` (bad `creditsUsed`/`tokensUsed`/`report`/`model`/`agentId`); **`403`** if the supplied model disagrees with the registered agent; **`404`** if it was not running (completed, gone, requeued as stale, or an unknown `agentId` was named); `401`, `503` |
| `GET /api/tasks/{taskId}/report` | The worker's completion report — what the dashboard shows on a double-click, so the email is not the only copy. Its own route because `GET /api/tasks/{id}` hydrates every attached file as base64 | `200 {taskId, title, app, owner, instruction, status, model, createdAt, claimedAt, completedAt, report\|null, hasReport}` | **`404`** no such task (a task with *no* report is a `200` with `report: null`); `401`, `503` |
| `POST /api/tasks/{taskId}/notify` | **Legacy owner email**, server-side through the ACS pool. Body `{report, subject?, to?}`; recipient defaults to `payload.owner` | `200 {taskId,to,subject,status:"accepted",messageId,resource,role,failedOver,email:{…}}`; `messageId` is the provider's `CorrelationId`, not proof of delivery | `400 invalid_request`, `400 no_recipient`, `404`, `409` for managed tasks, `503 email_unavailable`, `502 email_failed`, `401` |
| `GET /api/tasks/{taskId}` | Inspect without claiming — returns the task **with its description and every attached file** | `200 {taskId, task:{…, files:[{mimeType,filename,sizeBytes,dataUrl}], pictures:[…the image subset…]}}` | `404 not_found`, `401`, `503` |
| `GET /docs` | **Public** — the API reference rendered as HTML (no token) | `200 text/html` | `404` if the source is missing |
| `GET /docs/{name}` | **Public** — `<name>.md` serves raw Markdown, a bare `<name>` serves rendered HTML. Allowlisted to `api`, `agent`, `execute` and `worker` | `200 text/markdown` / `200 text/html` | `404` for anything not in the allowlist |

- **Error envelope:** `{error, message, taskId?}` with codes `not_found`, `unauthorized`,
  `invalid_request`, `upgrade_required`, `unavailable`.
- **Create validation:** `title` must be a non-empty string (trimmed, capped at 200 chars);
  `payload`, if present, must be a JSON object (defaults to `{}`); `priority`, if present, must be an
  integer (bools rejected; defaults to `0`). When `payload.instruction` is a non-empty string the
  server stamps `payload.taskTitle` with an auto-generated short title (see
  [Auto-generated task titles](#auto-generated-task-titles)). `files` (or its older name `pictures`),
  if present, must be a list (≤ 12) of base64 data URLs of **any type** — each a
  `data:<mime>;base64,…` string or a `{dataUrl, filename}` object, each under 16 MB decoded and
  20 MB in total — normalised by `store.normalise_files` (a bad file is a `400`, never a 500) and
  stored in the child attachments table.
- **Legacy semantics:** claiming is **at-most-once per transition**, and a claim is a **lease**. A worker
  must heartbeat every `taskHeartbeatIntervalSeconds` (10 min); a running task silent for
  `taskStaleTimeoutSeconds` (30 min) is swept back to `ready` for another agent — see
  [Task heartbeats and stale recovery](#task-heartbeats-and-stale-recovery). A crashed worker
  therefore no longer parks its task in `running` forever.

## Auth

Two optional env vars. The first, **`MASTERBUILDER_API_TOKEN`**, guards the API:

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

The second, **`MASTERBUILDER_COST_USD_PER_HOUR`**, sets the USD/hour rate the Stat tab prices task
runtime at (default `6.0`; see [Task cost](#task-cost)). It is blank in `.env.example` — unset falls
back to the default.

The third, **`MASTERBUILDER_TASK_STALE_TIMEOUT_SECONDS`**, sets how long a claimed task may go
without a heartbeat before it is requeued (default `1800`, i.e. 30 minutes; see
[Task heartbeats and stale recovery](#task-heartbeats-and-stale-recovery)). Values below one
heartbeat interval (600s) are ignored, because a healthy worker would then be reclaimed between its
own pings. Blank in `.env.example`.

## Database — `masterbuilder_tasks`

### Accounts — `masterbuilder_users` and `masterbuilder_upgrade_requests`

`masterbuilder_users` has `email` (PK), optional `google_sub` and `name`, `role` (`admin`, `normal`,
or `demo`), lifetime `task_count`, and `created_at`/`updated_at` UTC timestamps. New accounts start
as `demo`; legacy owners are inserted as `normal`, with the fixed admin email promoted to `admin`.
`masterbuilder_upgrade_requests` has `request_id` (PK), `email` (FK), optional `message`, `status`
(`pending`/`approved`), `created_at`, and nullable review fields. Schema creation and legacy
backfill are lazy and idempotent. Approval and quota reservation happen in one transaction; task
deletion never restores a demo slot.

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
| `credits_used` | `Float` NULL | Azure AI credits the worker reported spending on the task (1 credit = 1 cent). NULL means "not reported", so the Stat tab falls back to the runtime estimate for that task |
| `tokens_used` | `Integer` NULL | total LLM tokens the worker reported consuming for the task; NULL means usage was not reported |
| `report` | `Text` NULL | the worker's account of what it did, the same text it emails the owner. NULL means none was reported — a task finished before this column existed, or by a worker that sent none |
| `heartbeat_at` | `DateTime(timezone=True)` NULL, indexed | last "still working this" ping from the worker; stamped at claim time. The staleness clock reads this (falling back to `claimed_at`, then `created_at`) |
| `agent_id` | `String(128)` NULL, indexed | the registered agent holding the task, when the claimer identified itself. Lets an ordinary agent heartbeat keep its tasks alive |
| `stale_count` | `Integer` NOT NULL DEFAULT `0` | how many times the task has been requeued after its agent went silent; never reset |

Prefixed `masterbuilder_` so it never collides with other apps' tables. Created lazily and
race-tolerantly (`translator/schema.py` is the reference pattern). `claimed_at`/`completed_at`,
`model`, `credits_used`, `tokens_used`, `heartbeat_at`, `agent_id` and `stale_count` are added to an existing table
by idempotent `ADD COLUMN IF NOT EXISTS` migrations in `ensure_schema`, **each in its own
transaction** so one failing statement cannot roll back the ones that already applied.

### Managed claims — `masterbuilder_worker_claims`

Lazy, idempotent schema setup adds task columns `managed_request_id` (`String(64)`),
`worker_state` (`String(20)`), `worker_reason` (`String(1000)`) and `legacy_notification_at`
(nullable UTC timestamp). Legacy notify reserves this marker atomically, preventing stale reclaim
or managed acquisition during the send. If the server dies mid-send, expiry leaves the task's
`worker_state` paused for explicit dashboard recovery after delivery review, not blind resend.
Ordinary legacy behavior is unchanged. The claim journal is separate from attachments:

| Column | Type / purpose |
| --- | --- |
| `request_id` | `String(64)` PK; durable acquisition replay key |
| `agent_id` | `String(128)`, indexed; stable worker identity |
| `lease_id` | `String(64)`; generation fence, rotated on explicit resume |
| `model` | `String(200)`; actual configured routing key |
| `task_id` | nullable `String(64)`, indexed; null for no-task outcomes |
| `state` | `String(20)`; waiting acquisition, then claimed/executing/finalizing/paused/done/released |
| `reason` | nullable `String(1000)`; diagnostic |
| `notification` | nullable `Text`; JSON receipt including accepted/failed/unavailable/unknown/no_recipient and internal sending |
| `report` | nullable `Text`; pinned shared notification/completion report |
| `created_at`, `updated_at` | UTC timestamps; updated timestamp indexed |

Short transactions serialize one active claim per worker and assignment to a task. No transaction
is held over a long poll, AI execution or email send. Completion clears the journal's report copy
while preserving the task report. Terminal replay keys remain as small tombstones; deleting their
request identity would permit an old retry to acquire new work.

## Task heartbeats and stale recovery

Managed execution uses generation-fenced heartbeats. Expired claims **pause**, retaining ownership
until explicit recovery, instead of being automatically retried elsewhere. Legacy mutation paths
exclude managed rows, including agent-wide heartbeat renewal. The rules below describe **legacy
claims only**; their timeout remains the same.

| Knob | Value | Source |
| --- | --- | --- |
| Heartbeat interval a worker is asked to keep | 10 minutes | `store.TASK_HEARTBEAT_INTERVAL_SECONDS`, reported as `taskHeartbeatIntervalSeconds` |
| Silence that makes a running task stale | 30 minutes | `store.task_stale_timeout_seconds()`, env-overridable with `MASTERBUILDER_TASK_STALE_TIMEOUT_SECONDS`, reported as `taskStaleTimeoutSeconds` |
| Sweep throttle | 60 seconds | `store._STALE_SWEEP_MIN_INTERVAL_SECONDS` |

- **Two ways to prove liveness, either sufficient.** `POST /api/tasks/{taskId}/heartbeat` is
  explicit; `POST /api/agents/{agentId}/heartbeat` also refreshes every legacy running task stamped with
  that `agent_id` (`store.heartbeat_agent_tasks`). The second matters because workers already ping
  the agent directory every minute — wiring the two together means an existing worker is never
  reclaimed underneath it, and a new worker only has to remember one call. Going explicitly
  `available: false` deliberately does **not** count: a worker shutting down is not working its task.
- **Staleness is measured from the last sign of life** —
  `COALESCE(heartbeat_at, claimed_at, created_at) < now − timeout` — so a task claimed by a client
  that never heartbeats is still reclaimed 30 minutes after its claim, with no special case and no
  backfill migration needed.
- **Reclaiming restores a pending task exactly.** `store.reclaim_stale_tasks` is one
  `UPDATE … RETURNING` that sets `status='ready'` and clears `claimed_at`, `heartbeat_at` and
  `agent_id`, while incrementing `stale_count`. One statement, so two processes sweeping at once
  cannot reclaim the same row twice, and a worker completing at that instant either wins (its
  `running → done` lands first) or gets the `404` that tells it the task is no longer its own —
  there is no window where both happen.
- **There is no scheduler in the process** (one gunicorn worker, no background jobs), so the sweep is
  **lazy**: `store._maybe_reclaim_stale()` runs off ordinary queue traffic — `claim_next`,
  `claim_by_id`, `list_tasks`, `counts` (hence the dashboard board) — throttled process-wide to once
  a minute so a 5-second dashboard refresh does not become a write per request. It swallows every
  exception: housekeeping must never break a read of the queue. `POST /api/tasks/reclaim-stale`
  forces it immediately for an operator cleaning up after a crash.
- **Claiming sweeps first**, so a task abandoned by a dead agent is requeued and handed straight to
  the agent asking for work rather than waiting for the next caller.
- **The dashboard says so.** A task with `staleCount > 0` carries an amber "requeued ×N" badge in
  every table, and a running task whose last heartbeat is older than half the stale timeout carries a
  "no heartbeat" badge with a tooltip naming the minutes — so a task appearing to jump backwards from
  Running to Pending is explained before it happens. Both are i18n-tagged (EN/VI); the timeout the
  browser compares against comes from `/config`, not a hardcoded 30.

### Attached files — `masterbuilder_task_pictures`

A task can carry any number of **files of any type** (screenshots, mockups, a voice memo, a
specification PDF, a log) alongside its text description. They live in a **child table**, one row
per file, rather than in the JSON payload — that keeps the payload, and the list/board/claim
responses that echo it, small, while a blob is fetched only by the retrieval endpoint that asks for
it.

**The table is still named `…_task_pictures` because attachments began as images-only.** Renaming it
would mean migrating every existing row for a name only `store.py` ever spells, so the name stayed
and the meaning widened; `mime_type` is what tells a photo from an mp3. Nothing in the schema
changed when file support landed — the widening is entirely in validation and in what the API calls
things.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `Integer` PK (autoincrement) | surrogate key |
| `task_id` | `String(64)` NOT NULL, indexed | FK → `masterbuilder_tasks.task_id` `ON DELETE CASCADE` |
| `position` | `Integer` NOT NULL | preserves the order files were attached (default `0`) |
| `mime_type` | `String(128)` NOT NULL | any MIME type (default `application/octet-stream`) |
| `filename` | `String(255)` NULL | original **basename**, or `NULL` — any path is stripped on the way in |
| `data` | `Text` NOT NULL | file bytes, base64-encoded (no `data:` prefix), backend-neutral like `payload` |
| `created_at` | `DateTime(timezone=True)` NOT NULL | server time (UTC) when attached |

- **Ingestion.** `POST /api/tasks` accepts an optional `files` array — each item a
  `data:<mime>;base64,…` string or a `{dataUrl, filename}` object. `pictures` is the older name for
  the same field and is still accepted, so a client written before this keeps working.
  `store.normalise_files` validates them (**any type**, ≤ `MAX_FILES` 12, each < `MAX_FILE_BYTES`
  16 MB decoded, and < `MAX_TOTAL_FILE_BYTES` 20 MB decoded across the task; a `FileError` → `400`)
  and strips each to `{mimeType, filename, data(base64), sizeBytes}`. `store.add_task` writes the
  task and all of its files in **one transaction**, so a task never lands with a partial set — but
  as **one INSERT per file**, because the engine sets a 5 s `statement_timeout` and a dozen 16 MB
  attachments batched into a single statement would share one 5 s budget.
- **Why the type check went away.** The queue only stores an attachment and hands it back to the
  worker that claimed the task; the bytes are never executed or rendered by the server. Restricting
  them to images was the one thing stopping a task from carrying the recording or specification it
  is *about*, and the size caps — not the file type — are what keep it safe.
- **Two limits, and the second is not free to choose.** Attachments arrive base64-encoded inside one
  JSON body, which inflates them by 4/3, and `webapp/app.py` caps a request at 32 MB
  (`MAX_CONTENT_LENGTH`, a site-wide number this app does not own). The real ceiling on decoded
  bytes in one task is therefore ~24 MB; `MAX_TOTAL_FILE_BYTES` is **20 MB** so the limit this app
  states is one a caller can actually reach. Above it, Werkzeug 413s the request before any check
  here runs — the browser applies the same 20 MB total before uploading, and maps a `413` to the
  same "all files together must be under 20 MB" message, so the platform cap can never surface as
  an unexplained failure.
- **Unknown types are guessed from the extension.** A browser reports an empty type, or the generic
  `application/octet-stream`, for anything the OS has no association for — Chromium substitutes the
  latter — so both are treated as "unknown" and fall through to `mimetypes` plus a small table
  (`store._EXTRA_TYPES`) covering what the standard library misses (`.md`, `.m4a`, `.srt`, `.heic`,
  `.yaml`…). `mimetypes` reads the Windows registry, so without that table the same file identifies
  on one host and not another.
- **Retrieval.** `store.get_task` (behind `GET /api/tasks/{taskId}`) hydrates the task with a
  `files` list of `{mimeType, filename, sizeBytes, dataUrl}`, ordered by `position`, each `dataUrl` a
  browser-ready `data:<mime>;base64,<bytes>` URL rebuilt from the stored bytes. It **also** returns
  `pictures` — the *image subset* of that same list — so a reader written before general
  attachments sees exactly what it saw before, rather than being handed an mp3 it will try to render
  in an `<img>`. A task with no files returns `[]` for both. The list/board/claim responses
  deliberately omit the blobs.
- **Dashboard.** The Task builder has an "Add files" control (`<input type="file" multiple>`, with
  **no `accept` filter**); chosen files are read to base64 data URLs in the browser, shown as a
  removable tile strip — an image previews itself, anything else gets a glyph naming its type
  (`PDF`, `♪`, `ZIP`, the extension) plus its name and size — previewed the same way in the confirm
  overlay, and posted as the `files` array. The browser reads `maxFiles`, `maxFileBytes` and
  `maxTotalFileBytes` from `/config` rather than hardcoding them, so it refuses exactly what the
  server would. All static text is i18n-tagged (EN/VI).

**Verifying it** (24 assertions against the real routes and local Postgres, no browser needed):

```powershell
python app.py                                    # in another shell, e.g. PORT=9003
python tools\check_masterbuilder_files.py http://127.0.0.1:9003
```

It asserts the four ways widening this goes wrong: an old client posting `pictures` still works and
still gets images-only back; a browser's empty and `application/octet-stream` types both fall
through to the extension; the per-task total is small enough to be reachable inside the 32 MB
request cap once base64-inflated; and a filename with a path in it is reduced to its basename. It
creates its tasks and removes them again, so it leaves the queue as it found it.

## Degradation matrix (a missing capability disables only itself)

| Missing | Result |
| --- | --- |
| Database unreachable / unconfigured | `/api` returns `503 unavailable`; the dashboard shows an explanatory empty state; the app still imports and `/`, `/health` stay green. `RUNTIME_ERRORS = (SQLAlchemyError, OSError, RuntimeError)`. |
| Managed protocol absent / incompatible | Worker refuses legacy fallback and pauses; ordinary dashboard/legacy clients remain usable. |
| Worker auth/configuration invalid | Visible paused state; no model invocation and no hot retry. Fix configuration and explicitly recover. |
| Idle network failure or wait capacity reached | Bounded Python reconnect/backoff; zero AI calls; no normal idle deadline. |
| Adapter failure, missing/invalid result, execution timeout or uncertain launch | Stop child execution, retain evidence and pause across service restarts; explicit Codex usage-limit errors alone retry the same task hourly while heartbeating the claim. |
| Managed generation lost or renewal uncertain | Stop side effects and reconcile; never continue under the stable agent ID alone. |
| Managed notification failed/unavailable/no_recipient | Retain definite outcome; a shipped task may complete without a resend or additional AI call. |
| Managed notification unknown | Retain receipt and pause for operator review; no blind resend or separate email fallback. |
| Host sleep/shutdown or missing noninteractive launcher | No unattended liveness guarantee; OS service/host capability must be restored explicitly. |
| Azure Speech unconfigured (`AZURE_SPEECH_KEY`/`_REGION` unset) | `talkToEdit: false` → the "Talk to edit" row is hidden; `POST /speech/token` returns `503`. Typing still works. |
| No microphone permission yet, or a browser without `enumerateDevices` | Device labels are blank, so no wireless mic can be identified: the AirPods indicator stays hidden and recognition uses the default input. Dictation is unaffected. |
| LLM unconfigured (`AZURE_OPENAI_LUNA_*` **and** `AZURE_OPENAI_LUNA_BACKUP_*` unset) | `talkToEdit: false` → the control is hidden; `POST /api/format` returns `503`. Typing still works. |
| Main LLM resource down, backup configured | **No user-visible change.** `llm._respond` fails over to `AZURE_OPENAI_LUNA_BACKUP_*` and logs a warning on every call. `talkToEdit` stays `true`; `aiBackup` reports whether a backup exists at all. |
| `MASTERBUILDER_API_TOKEN` unset | API is open; `/config.apiAuth = false`. |
| ACS email unconfigured (`ACS_EMAIL_CONNECTION_STRING`/`ACS_EMAIL_SENDER` unset) | `email: false`; legacy notification returns `503 email_unavailable`. Managed notification journals `unavailable`; it never silently uses an unjournaled fallback. Other app features are untouched. |
| Backup email resource unconfigured, or configured without `ACS_EMAIL_BACKUP_SENDER` | `emailBackup: false`. Sends still go out on the primary; there is simply nothing to fail over to. A sender-less resource is dropped by `acs_pool.from_env`, so a half-configured backup is *no* backup rather than a broken one. |
| Primary ACS email resource down, backup configured | **The mail still arrives**, from the backup's `From` address. `email.degraded` goes true on `/config` and on the board poll, and the dashboard shows a banner naming the resource that is not answering — a failover that nothing reported would leave a dead primary invisible for weeks. The primary is retried automatically 60 s later. |
| Every ACS email resource down | `POST /api/tasks/{id}/notify` returns `502 email_failed` listing the resources tried. The task still completes and the report is still stored — the dashboard copy is the one that cannot disappear. |
| The stale sweep fails (DB blip mid-housekeeping) | Swallowed: `_maybe_reclaim_stale` never raises, so the read or claim it piggybacks on still succeeds. The task is simply reclaimed on a later call. |

## PWA / platform

Inherits the platform PWA automatically (manifest, service worker, theme colour from the registry
entry). Its distinctive building-block/spark artwork lives in `static/icons/icon.svg`;
regenerate favicon, Apple and PWA variants with the shared icon tooling. New apps created by
workers must follow the required [app icon standard](../../docs/engineering/platform-ui.md#distinctive-app-icons).

It also **opts in to the platform service worker's boot-asset cache** — the one thing here that is
not automatic. See the next section.

## The loading screen

`GET /masterbuilder` paints **"Master Builder Loading"**, animated, before anything else on the page
exists, and clears itself the moment the dashboard has booted.

It exists because this app's own payload is large — `masterbuilder.css` is 33 KB of
render-blocking stylesheet and `masterbuilder.js` is 109 KB — and both live under
`/masterbuilder/static/`, which the platform service worker deliberately leaves to the network so
app code stays fresh. On a phone that is a visible stretch of nothing.

### It is inlined, and that is the whole design

The screen's CSS and markup are **inlined in `templates/masterbuilder/index.html`**, not linked:

- the `<style>` block sits at the top of `{% block head %}`, before the stylesheet link;
- the `#mb-loading` overlay and its bootstrap `<script>` sit at the top of `{% block content %}`,
  before `<main class="mb">`.

Every value in that CSS is a literal or a `var()` with a literal fallback, so it renders correctly
on its own. **Do not move it into a file.** A linked stylesheet is one more round trip, and it is
precisely the round trip this screen was added to cover — the failure would be silent, because the
page still looks perfect once everything has loaded. `check_masterbuilder_loading.py` pins this by
aborting `masterbuilder.css` outright and asserting the screen still covers the viewport.

| Piece | What it is |
| ----- | ---------- |
| `.mb-loading` | `position: fixed; inset: 0`, opaque `--bg`, `z-index: 90`. Centred content, so nothing lands under the Dynamic Island and no `--safe-top` is needed. |
| `.mb-loading-ch` | One span **per character** of `Master Builder Loading`, each with its own `animation-delay` (`loop.index0 * 55ms`), riding a `mb-loading-wave` keyframe. That is the animation the task asked for; a letter is measured moving ~3 px in the check. |
| `.mb-loading-mark`, `.mb-loading-bar` | Three pulsing bricks and a sweeping progress bar. Decoration, `aria-hidden`. |
| `.mb-loading-sr` | The accessible name. The animated letters are `aria-hidden` so a screen reader is not read 22 separate characters; the container is `role="status"` and announces this once. |
| `prefers-reduced-motion` | Travel is dropped and the line breathes on opacity instead. Motion is the message here, so it is softened rather than removed. |

### Dismissal has one primary path and two backstops

`masterbuilder.js` calls `window.mbLoading.done()` as its last statement, which is the normal path.
The bootstrap also hides on `window.load` and on a **12 s failsafe timer**, because a loading screen
that outlives its app is strictly worse than no loading screen — a boot that throws halfway would
otherwise leave an opaque overlay over a working page with no way past it.

A `MIN_VISIBLE_MS` of 420 ms keeps it from flashing. Once the assets are local the screen would
otherwise be up for ~30 ms, which reads as a glitch rather than as loading.

### Caching the boot assets — an opt-in the platform service worker now supports

The screen is inline, so it never waits on an asset of its own. What it waits on is the
**render-blocking stylesheet**: nothing paints, this screen included, until `style.css` (shared,
already cached under `/static/`) and `masterbuilder.css` have arrived. So the second half of the job
is to make the app's own assets local.

`webapp/static/sw.js` gained an **opt-in boot cache** for exactly this:

```
page (after load)  ──postMessage {type:"cache-boot-assets", urls:[…]}──►  service worker
                                                                          cache.add(…) → proto-boot-v1
next load:  GET /masterbuilder/static/css/masterbuilder.css  ──►  answered from proto-boot-v1, instantly
```

- The URL list is built with `url_for` into `data-boot-assets` on `#mb-loading`, so it **cannot
  drift** from what the page actually links.
- It is posted **after `load`**, so it never competes with the very fetches it is caching.
- The worker only accepts same-origin URLs matching `/<app>/static/`, and **only ever answers a
  request from `proto-boot-v1` if that exact URL is already in it**. An asset nobody asked for is
  passed to the network and stored nowhere — the platform default ("app code is always fresh") is
  untouched for every other asset and every other app. The check asserts this by proving the
  vendored Speech SDK, which is never requested, is absent from the cache.
- A hit is answered instantly and revalidated in the background: the same one-load-stale trade the
  `/static/` rule has always made.
- `proto-boot-v1` is a **separate cache name** on purpose. `activate()` deletes every cache that is
  not the current `CACHE_VERSION`, so putting boot assets in the versioned cache would throw them
  away on the next `CACHE_VERSION` bump, silently returning the app to a cold second load.

Verified end to end by reloading with **every** `/masterbuilder/static/` request aborted at the
network: the stylesheet still applies, and clicking the Queue tab still opens its panel — which only
the 109 KB script can do.

### …and it was still not enough: a render-blocking stylesheet blocks the loading screen too

The section above names the real constraint — "nothing paints, this screen included, until
`masterbuilder.css` has arrived" — and then tries to solve it by making that stylesheet **local**.
That shortens the wait; it does not remove it, because **the paint is still gated on the
stylesheet**. It was reported as still taking about two seconds, and it was measured doing exactly
that: with the stylesheet stalled by 2 s, first contentful paint landed at **2064 ms**. The screen
was in the DOM, fully styled from inline CSS, and unpaintable — the browser had nowhere to draw it.

Caching cannot fix that, for three reasons that all bite on the open the user actually complains
about:

- the **first** load of a deployment is always a cache miss, and so is the first ever open;
- a cached answer still comes *through the service worker*, which has to boot first — which is why
  **navigation preload** is now enabled in `sw.js`;
- a render-blocking stylesheet blocks first paint whether it takes 800 ms or 8 ms.

So the stylesheet is now fetched **without blocking rendering**:

```html
<link rel="stylesheet" media="print" onload="this.media='all'" href="…/masterbuilder.css" />
<noscript><link rel="stylesheet" href="…/masterbuilder.css" /><style>.mb-loading{display:none!important}</style></noscript>
```

`media="print"` is how a stylesheet is fetched at normal priority without blocking rendering; the
`onload` handler promotes it to `all` the moment it lands. The `<noscript>` copy keeps the app styled
with JavaScript off, where that handler never runs — and hides the loading screen there, since
nothing would ever lift it.

**That inverts what the loading screen is for, and the dismissal had to follow.** It is no longer
just covering a slow boot; it is covering the *unstyled* page that a non-blocking stylesheet
necessarily exposes. So `hide()` no longer clears the screen when the app has booted — it waits
until the stylesheet has **genuinely applied**. `masterbuilder.css` sets `--mb-css: 1` on `:root` and
the bootstrap polls for it (with `setTimeout`, not `requestAnimationFrame`, which does not fire in a
background tab). That sentinel is the honest test: true only once the CSSOM really contains those
rules, whether they came from the network or from `proto-boot-v1`.

Waiting on a stylesheet creates one new way to fail, so note which backstop does what:

| Path | Waits for the stylesheet? |
| ---- | ------------------------- |
| `window.mbLoading.done()` (masterbuilder.js) | yes, up to `STYLE_WAIT_MS` (5 s) |
| `window.load` | yes, same ceiling |
| **12 s failsafe** | **no — it calls `finish()` directly** |

The failsafe deliberately bypasses the wait. A hard release that could itself be held up waiting for
a stylesheet that is never coming is not a hard release, and a loading screen must never be able to
become the outage.

Measured with the stylesheet stalled by 2 s: the screen is on glass while it is still in flight, and
first paint beats it by **~1916 ms**. Reverting only the `media="print"` attribute puts first paint
straight back to 2064 ms, which is the counterfactual worth keeping in mind before anyone "tidies"
that link back to an ordinary one.

### Verifying it

```powershell
pip install playwright && playwright install chromium   # dev-only, not in requirements.txt
python app.py                                           # in another shell, e.g. PORT=9021
python tools\check_masterbuilder_loading.py http://127.0.0.1:9021
python tools\check_masterbuilder_paint.py   http://127.0.0.1:9021
```

`check_masterbuilder_loading.py` — 15 assertions across four claims: it renders with no stylesheet at
all, it is up while the script is still in flight, the text really moves and the screen really
clears, and the second load touches the network for nothing.

`check_masterbuilder_paint.py` — the half above: with the stylesheet stalled 2 s the screen covers
the viewport and its animated wordmark is rendered, `renderBlockingStatus` is **not** `blocking`,
first paint beats the stylesheet, the screen lifts only once `--mb-css` is set, and — with the
stylesheet **aborted outright** — the 12 s failsafe still frees the app.

Run both against `http://127.0.0.1` — a service worker needs a secure context, and a LAN address is
not one.

## Dispatch — how an agent is given work

**Python waits; the task AI does not.** An independently supervised process reconnects finite
HTTP long polls indefinitely while its host is available:

```
human files a task ─► store.add_task commits ─► _announce_task() bumps a generation counter
   and notifies a condition variable ─► managed claim journal commits ─► supervisor persists claim
   ─► isolated worktree + task files ─► one configured task AI ─► result + process exit
   ─► journaled notify + complete ─► supervisor returns to wait
```

The setup AI ends after verifying independent listening; the task AI ends after writing its result.
Neither must keep a host turn open. Normal empty waits, reconnects, backpressure, heartbeats and
instruction checks make **zero AI invocations**. This is not an absolute token estimate: initial
setup, execution and runtime-injected repository context still cost tokens.

`docs/agent.md` is the public small bootstrap; `docs/execute.md` is the one-task contract and
`docs/worker.md` owns operator configuration. The worker is Python 3 standard-library code,
invoked directly at `worker/worker.py`, avoiding Flask package initialization and full webapp
dependency installation. Setup never pulls `main` or overwrites `.env`.

### Durability before autonomous execution

The acquisition request ID is persisted **before** `/wait`. The server transaction journals its
outcome, so a lost response cannot strand one task and acquire another on retry. One active claim
per stable worker ID, an OS-backed local singleton lock and atomic private checkpoints protect
identity. A distinct `leaseId` fences start, heartbeat, pause, resume, release, notify and complete.

Handoff intent is durable before spawn. Restart reconciles local state, the server journal and any
surviving child; uncertain launch or execution pauses instead of rerunning. Expired managed work
stays paused across the fleet; legacy stale recovery cannot adopt it. Resume/requeue are explicit
operator decisions after reviewing existing PR/deployment/email effects.

For an uncertain launch with no recorded PID or unresolved Windows survivors, local recovery
requires `--confirm-child-stopped` only after independent verification that all descendants have
stopped. It never bypasses a known-live POSIX process group and is unnecessary for children the
supervisor already verified as reaped.

Only a claimed task triggers workspace preparation, attachment hydration and the configured
argument-array adapter. `shell=True` and task-text command interpolation are forbidden. The adapter
gets `MB_TASK_FILE`, `MB_PROMPT_FILE`, `MB_RESULT_FILE`; it must exit and leave validated shipping
evidence (`report`, HTTPS `prUrl`/`deploymentUrl`/`liveUrl`, full 40–64 hexadecimal `mergeCommit`),
not merely print success. Execution has a watchdog independent of unlimited idle wait.
Ownership loss stops child side effects; transport uncertainty is not permission to continue.

The supervisor finalizes with the same report for queue/email and a separate notification receipt.
Unknown mail outcomes pause for review rather than blind resend. Accepted is not delivered, and no
exactly-once guarantee is made for arbitrary external side effects.

### The pieces

| Piece | Where | Why it is like that |
| ----- | ----- | ------------------- |
| `_dispatch` condition + `_dispatch_generation` | `store.py` | A counter, not a bare `Event`. The waiter reads its mark *before* its first claim attempt, so a task filed during that attempt still moves the counter and the waiter re-checks instead of sleeping through the very task it wanted. A plain `Event` loses exactly that race. |
| `_announce_task()` | called by `add_task` **after commit**, and by `reclaim_stale_tasks` | Waking before the commit would have waiters claim against an invisible row, find nothing, and spend their wakeup. A requeued task is new work to an idle agent, so the sweep announces too. |
| `WAIT_MAX_SECONDS = 170` | `store.py` | Infrastructure, not preference: Azure App Service drops an idle connection at ~230 s, and a silently cut request is indistinguishable from a hung agent. Staying under it means every wait ends in a real answer. |
| `_WAIT_RECHECK_SECONDS = 30` | `store.py` | Safety net. The signal is in-process, which is sound here because the platform runs **one worker on one instance** — but if a wakeup were ever missed, this degrades the design to ordinary polling instead of a hang. |
| `MAX_WAITERS = 6` | `store.py` | A parked wait holds a gunicorn thread, and those 32 threads serve **every app in the process**, meeting rooms included. Over the cap, `/wait` answers immediately with `reason: "busy"`, so an agent fleet can never starve the platform. |
| `touch_agent()` each cycle | `store.py` | **Waiting is the heartbeat.** A parked agent is provably alive — the server is holding its connection — so it needs no heartbeat daemon while idle. Verified: parked 70 s with no daemon and still `available` (the freshness window is 120 s). |

No database connection is held while parked: each cycle is a short claim transaction, then a sleep
on the condition variable. Holding one across a 170-second sleep would exhaust the pool and take the
rest of the site down with it.

### An empty answer must explain itself

Legacy `/api/agents/{id}/wait` returns `200` with a body. Its `reason` distinguishes
`claimed` / `timeout` / `busy` / `no-wait`, and `ready` vs
`claimable` separates *"the queue is empty"* from *"the queue is full of work you are not eligible
for"*. Those demand opposite responses and used to be the same `204`.

When `ready > claimable` the response carries an explicit `warning` naming the mismatch and the
models actually queued. Managed `/api/workers/{id}/wait` instead uses
`claimed` / `recovered` / `timeout` / `busy` and includes the durable claim.
That condition is always a model mismatch, and it is the one that let a full
queue sit untouched while an agent reported no work. The warning also reports how long the oldest
ready task has waited, and names any `unservedModels` (below).

### A stranded queue is a fact, not an inference

`queue_snapshot()` also answers the question one level up — **is anything actually listening?** —
because "there is work for you" and "there is work and nobody alive to take it" looked identical from
every surface we had.

| Field | Source |
| ----- | ------ |
| `readyOldestAgeSeconds` | `min(created_at)` over `ready` rows. |
| `unservedModels` | Ready models whose normalised key is not in `_live_agent_model_keys()` — agents whose `last_seen_at` is within `HEARTBEAT_TIMEOUT_SECONDS`. |
| `liveAgentModels` | That live key set. |
| `stalled` | `unservedModels` non-empty, **or** ready rows exist with no live agent at all (which strands untargeted tasks too). |

`_model_key()` is the third member of the `_normalise_model` / `_MODEL_KEY_SQL` family and must fold
identically to both — a stall computed on a different folding would be a false alarm, and a false
alarm on this banner is worse than none.

### Every signal above needs ready work to exist, so an idle queue hid a dead fleet

The table's blind spot is structural rather than a bug: `stalled`, `unservedModels` and
`readyOldestAgeSeconds` are all conditioned on there *being* ready rows. With `ready = 0` they are
quiet by construction. Before independent fleet diagnostics existed, the former scheduled watchdog
read those fields and printed "Queue healthy" even when a worker had died.

That is measured, not hypothesised. **Two of five scheduled workers were dead for 63 and 37 hours**
— `claude-haiku-4.5` and `gpt-5.6-luna` — behind a queue reading `ready=0, stalled=false,
waiting=3`, while the watchdog reported healthy every 15 minutes throughout. The symptom that
surfaced it was a human noticing the Task builder no longer offered Haiku as a model.

`store.fleet_snapshot()` answers fleet liveness *independently of whether there is work*:

| Field | Meaning |
| ----- | ------- |
| `live` | Models whose newest heartbeat is within `HEARTBEAT_TIMEOUT_SECONDS`. |
| `dormant` | `[{model, silentSeconds}]` — models last served between `FLEET_DORMANT_AFTER_SECONDS` (3 h) and `FLEET_RETENTION_SECONDS` (7 d) ago, worst first. |
| `dormantAfterSeconds` | The threshold, published so the reader need not hardcode it. |

Four decisions make it usable rather than noisy:

- **Grouped by model, never by `agent_id`.** Every run registers a fresh id, so per-id tracking
  would report every past run as a corpse. The model is the thing that is supposed to stay served.
- **Three hours is the historical fleet alarm threshold**, not a managed worker's idle budget.
  Managed workers have no deliberate listening gap. Inspect their current state and last queue
  contact rather than waiting for this coarse legacy fleet alarm.
- **Seven-day retention.** Without an upper bound every model ever trialled is reported dead
  forever, and an alarm that lists permanent history gets muted.
- **No `agent_id` in the payload.** Ids embed the worker's machine name and this rides the
  tokenless endpoint. Labels are also whitespace-collapsed and length-capped by `_fleet_label()`,
  because the value is agent-supplied and appears in public diagnostics.

It rides `GET /masterbuilder/config` for exactly the reason `queue` does: the failure it reports is
one where no worker is left holding a token. A database outage degrades it to *nothing known*
(`live: []`, `dormant: []`) rather than to *nothing dormant* — an outage must not be able to read
as a healthy fleet.

**This also fixed a wrong diagnosis.** `stalled` with agents parked used to be reported as "the task
names a model no workflow runs — re-file it". When the real cause was a stopped worker that advice
sent people to re-file a perfectly good task instead of reviving the worker meant to run it. The
operator should check `dormant` first and *not re-file* in that case.

It is surfaced in four places, deliberately:

- **`GET /config`** — inside a `queue` object, and this endpoint takes **no token**. The failure it
  exists to expose is every worker having died, and in that state there may be nobody left holding a
  token to ask on the queue's behalf. It degrades to `null`s rather than raising, because `/config`
  must answer with the database down.
- **`GET /api/board`** — the dashboard already polls this every 5 s, so the banner costs no extra
  request.
- **`POST /api/agents/{id}/wait`** and **`GET /api/agents/{id}/queue`** — inline, so a live agent can
  report a peer's death.

> **Why it exists.** A worker parked on `/wait` inside a process its host later destroyed left no
> trace: it stopped heartbeating and dropped out of the directory 120 s later. Pending rows sitting
> in a table are exactly what a *healthy* queue looks like, so a claimable task aged for over an hour
> and the only reason anyone noticed was a human re-reading the dashboard. Worse, the dead waiter had
> already **claimed** a task, so the work left the ready queue entirely and burned the full 30-minute
> stale timeout before being requeued. Managed request journaling and OS supervision address that
> client failure; `stalled` remains the external ready-queue signal. Paused work needs its own state
> display because it is absent from the ready queue.

### Model names are matched normalised

`_normalise_model()` folds a model name to a comparison key — lowercased, trimmed, runs of
whitespace/underscores collapsed to `-`. `Claude Opus 4.5`, `claude-opus-4.5` and `claude_opus 4.5`
are all the same key.

Model strings reach the queue from two independent places (an agent's registration and a task's
target) and nothing forces them to be spelled alike. Comparing them raw turned a punctuation
difference into a permanently unclaimable task that reported as an empty queue.

> `_MODEL_KEY_SQL` is the SQL twin of `_normalise_model`, used by `claim_next`'s raw statement.
> **They must change together** — if one folds differently from the other, tasks silently stop being
> claimable. They are kept adjacent in `store.py` for exactly that reason.

### A heartbeat can always heal itself

`heartbeat_agent()` re-registers when the row is gone **and** the call carried `name` and `model`.
Previously a dropped registration made every subsequent heartbeat `404` forever, with the only cure
being a call the agent was not making — so one late ping meant permanent invisibility while the
agent kept running. A heartbeat that carries its own identity cannot get stuck. A heartbeat
*without* identity still `404`s, because there is nothing to rebuild the registration from.

One legacy agent ping also refreshes its legacy running tasks (`heartbeat_agent_tasks`).
Managed tasks require their own fenced heartbeat.

### Handing the prompt to a new session

Point the session at `https://appbunker.org/masterbuilder/docs/agent.md` and let it follow that
document. N sessions can run concurrently and safely: the claim is an atomic status transition, so
no two workers ever get the same task.

### What starts and keeps the worker alive

The operator's OS service owns the Python supervisor: launchd on macOS, systemd on Linux, or a
persistent Task Scheduler task on Windows. Foreground `run` is development mode; a shell command
attached to an AI host is not independent supervision. Resolve the installed Python and adapter
executables and provide authenticated service-account access.

The fleet entry point is `python webapp/masterbuilder/worker/fleet.py`: `doctor` is read-only;
`up --pool <name> --runtime <codex|copilot|antigravity> --model <key> --workers <n>` reconciles
stable OS-supervised slots; `scale`, `status`, `stop --drain`, `resume` and `requeue` manage them.
No command invokes a model except a claimed task's adapter. The queue admits at most six simultaneous
waiters across all clients. Each task uses a fresh CLI process and isolated Git worktree, then the
supervisor returns to waiting after verified completion.
Pool slots may point at separate local clones through the pool's `workerRepos` map or repeated
`up --worker-repo <worker-id>=<absolute-path>` options. Unmapped slots use the fleet-level
`repoPath`; `status` reports the resolved path for each slot. A provisioned slot keeps its clone
assignment because its durable identity includes `repoPath`; allocate another slot to use another
clone.

Readiness requires registration plus a real queue wait/contact, not merely a PID. Runtime state is
`starting`, `waiting`, `preparing`, `executing`, `finalizing`, `paused` or `stopping`; the local drain
marker is separately reported. Durable state records queue contact, claim, child PID and diagnostic
evidence. A persisted pause survives OS restart.
`status.ready` requires recent successful waiting in the current process. Task instructions are
fetched only after claiming and pinned by version/SHA-256. Windows suspended launch plus a
kill-on-close Job Object contains adapter descendants; that path needs target-OS validation.

`status.executionHeartbeatSeconds` is the minimum of configured `heartbeatSeconds`, half the
server's `agentHeartbeatTimeoutSeconds` and half `taskHeartbeatIntervalSeconds` (20 seconds with
the 20/120/600 defaults), keeping both execution and directory liveness fresh.

Git preparation happens only after a claim. By default `gitRef=origin/main`, `gitRemote=origin`
and `gitPinned=false`: fetch into a task-specific ref, resolve a commit, create the isolated
worktree, then remove only that temporary ref. Never advance or reset the operator's checkout.
Explicit `gitPinned=true` requires a full locally available commit ID and disables fetching.
`gitTimeoutSeconds` defaults to 120 per command; preparation renews the lease, honors stop and
cleans up its process tree. HTTP response bodies are bounded at 64 MiB to accommodate the
20 MiB attachment allowance duplicated as base64 in `files` and legacy `pictures`.

`adapter.py` invokes one authenticated noninteractive AI CLI only after the worker has claimed work;
it captures bounded private diagnostics, parses a common JSON result (accepting raw JSON or extracting
conventional fences even when conversational preamble is present) and records usage only when the
runtime reports it. Codex and Antigravity support an explicit effort setting here. Copilot reasoning
effort stays in its user settings, so the fleet rejects an `--effort` value for that runtime rather
than silently ignoring it. The shipping helper persists its verified JSON evidence in the task
directory, and the adapter reconciles completed result fields against that artifact before running
the independent verifier. This repairs a model-typed live route (for example, a repeated path
segment) while still rejecting contradictory PR, merge or deployment evidence. Doctor checks GitHub
CLI availability/authentication without starting an AI invocation.

`ship.py` holds a per-user OS file lock while it waits for PR checks, merges one task PR to `main`,
and deploys fresh main directly to AppBunker2 using `scripts/deploy_azure.py`. Direct Azure CLI deployment
is the standard production shipping path; GitHub Actions credit is exhausted and Actions runs are manual-only.
The direct path requires Azure CLI login with production subscription access and a validation Python runtime
selected by `APPBUNKER_VALIDATION_PYTHON`. It runs backend validation, retains the scheduled WebJob,
and verifies the live revision and health before reporting success. GitHub deployment records
with method `azure-cli`, the exact AppBunker2 subscription and a successful status (including when subsequent
deployments mark an earlier status inactive) are accepted by the independent shipping verifier alongside legacy
successful Actions runs. Instructions version 21 documents direct Azure CLI deployment (`ship.py ship --deployment direct`
or default direct mode) across `agent.md` and `execute.md`, bypassing GitHub Actions so deployment is never blocked
by exhausted Actions credits. The
packaged `/static/release.json` must contain the deployed source SHA. The lock serializes workers
on one host; cross-host gate ownership is not implemented. The helper rejects production rollback
and main changing during validation. Actions is manual-only; `--deployment actions` explicitly
selects its legacy verification path. See the engineering deployment guide for setup.

Shell access alone does not imply a way to resume a terminated chat. A host-only chat without a
launcher or wake API is unsupported for unattended operation.

There is no normal idle deadline and no scheduled AI replacement. `busy`, timeout and transient
network failures reconnect with bounded backoff/jitter in Python, not by waking a model.
Machine sleep, shutdown, logout policy and unavailable credentials still limit liveness. Existing
board/config/health surfaces complement, not replace, OS supervision. There is no scheduled
off-machine watchdog or recurring GitHub failure email; an outage while nobody is inspecting
those surfaces is not proactively reported.

### Migration and recovery

Ship managed-server protocol support first. Configure and test one real adapter, then verify the
independent service is listening before retiring its corresponding old AI automation. Let held
legacy work finish; **`ready = 0` never proves a worker is idle**. No documentation update installs
a service or changes a live automation by itself.

Keep the legacy bounded waiter/scheduler until replacement listening is confirmed; publication of
version 17 is not a fleet shutdown signal. Legacy waiting still incurs host/model costs. Codex was
available on the implementation host PATH; Copilot and Antigravity were not. The three command
adapters and OS service definitions have local contract checks, but no real authenticated task or
all-platform service pilot was run. `doctor` and one controlled task remain the operator's first
runtime validation before retiring a legacy worker.

The former objection to a daemon was an unjournaled claim handoff plus invisible process death.
The managed journal, generation fencing, persistent pause and an OS service address those specific
risks without a new cloud dispatcher or changes to the one-worker/one-instance platform invariant.
They do not make arbitrary external effects exactly once. Operator review remains necessary before
resume/requeue, especially after uncertain launch, merge, deployment or email.

## Verification

- Managed worker checks are local and require no model calls:
  `python webapp/masterbuilder/tools/check_worker_runtime.py` exercises a fake HTTP queue and
  adapter; `check_worker_protocol.py` exercises the Flask protocol in an isolated SQLite database;
  `check_worker_integration.py` runs the actual supervisor against that protocol with disposable
  Git worktrees and a fake adapter. The integration covers two task cycles, idle periods, failure,
  restart, explicit recovery, and fetching a newly merged source revision without changing the
  operator's checkout. These fixtures never contact production or send email.
- `check_worker_adapter.py`, `check_worker_fleet.py` and `check_worker_ship.py` validate CLI argv,
  private result handling, profile limits, stable runtime copies, OS service definitions, drain intent,
  same-host serialization, read-only shipping-evidence checks, adapter recovery from verified shipping evidence
  when an AI runtime process fails at turn end, and multi-runtime quota exhaustion detection.
  They mock all GitHub operations and do not install services, call a model, merge a PR or deploy.
- Adapter recovery: when an AI CLI (Codex, Antigravity, or Copilot) exits with non-zero code or invalid output
  after having successfully executed `ship.py ship`, the adapter synthesizes a completed result from
  `shipping-evidence.json` and independently verifies it against GitHub and the live revision via `ship.py verify`.
- Worker heartbeats: execution and quota-wait loops retry transient HTTP/transport errors (502, 503, 504, 500, 408, 429, timeout)
  up to 5 attempts before raising, preventing transient container recycling during App Service deployments from pausing workers.
- `python webapp/masterbuilder/tools/check_agent_doc_version.py` enforces the 4,000-byte /
  600-word bootstrap ceiling, the short root `AGENTS.md` budget, cross-runtime entry points and
  versioning of both bootstrap and execution instructions.
- `import app` resolves the WSGI callable; all MasterBuilder routes register; `/health` reports the
  app.
- `/masterbuilder/` and `/masterbuilder/config` return `200` at `http://127.0.0.1:9001` (IPv4).
- Create → claim-by-id (`200`, status `running`) → second delete of the same id returns `404` (the
  race, proven) → complete (`200`, status `done`).
- `GET /api/board` reports `counts.{ready,running,done}` and pages each table 5 at a time
  (`total`, `page`, `pages`); the tab badge tracks `counts.ready`.
- `GET /api/stats` returns `totals`, `byApp`, `byUser`, `byDay`, `byWeek`; per-app rows carry
  `ready/running/done` plus `cost`, per-user rows carry `cost`, `totals` carries `costUsd` and
  `costRateUsdPerHour`, time buckets carry `created/completed`, and totals are internally consistent
  (`ready + running + done == total`). The Stat tab renders cards (incl. total cost), the per-app
  bars (with per-app cost) and the day/week/user views (user rows show per-user cost), and re-renders
  on a language toggle.
- `POST /api/tasks/claim` drains in priority order and returns `204` when empty; concurrent claimers
  get unique ids (no double-work) via `FOR UPDATE SKIP LOCKED`.
- Token auth: no token / wrong token → `401`; correct bearer → `200`; same-origin dashboard fetch →
  `200` without a token; `/config.apiAuth` true when set.
- **AirPods microphone** (22 assertions in a real Chromium, `navigator.mediaDevices` and
  `window.SpeechSDK` stubbed so no Azure minutes are spent and the recogniser's audio input can be
  observed): no icon with only a built-in mic; the icon appears on `devicechange` when a headset
  connects, names the device in its `title` and `aria-label`, and sits inside the button; starting a
  dictation builds the recogniser on the headset's `deviceId` (`device:bt-9`, not the phone mic);
  pulling the headset out mid-dictation rebuilds on the default input, stops **and closes** the old
  recogniser, hides the icon and stays listening; putting it back switches to it again; the iOS shape
  (system-routed, headset *is* the default) is detected but passes **no** `deviceId`; unlabelled
  devices (no permission) claim nothing and show nothing; the tooltip translates; no uncaught page
  errors throughout.
- **Task heartbeats / stale recovery** (33 assertions, all passing against local Postgres through the
  real Flask routes): `/config` reports `taskHeartbeatIntervalSeconds: 600` and
  `taskStaleTimeoutSeconds: 1800`; a claim stamps `heartbeatAt`, records `agentId` and starts at
  `staleCount: 0`; `POST /api/tasks/{id}/heartbeat` moves the stamp forward; a task silent 20 minutes
  is left running while one silent 40 minutes is requeued (`status: ready`, `staleCount: 1`,
  `claimedAt`/`heartbeatAt`/`agentId` cleared); heartbeat and complete on a requeued task both `404`;
  the requeued task is claimable again and keeps its `staleCount`; an **agent** heartbeat refreshes
  that agent's running task; `reclaim-stale` rejects `timeoutSeconds` below one heartbeat interval
  with `400`; completing still records `creditsUsed`. Separately, an ordinary `GET /api/board`
  (no reclaim call at all) requeues a 45-minute-old task, and the 60-second throttle suppresses the
  next sweep.
- **Dispatch, stall detection and claim recovery** (31 assertions against local Postgres through the
  real Flask routes): `python tools/check_masterbuilder_dispatch.py http://127.0.0.1:9007`. Ready
  work with no live agent is `stalled` and names its `unservedModels`; a *wrong-model* live agent
  still counts as stalled; a **differently-spelled** live registration (`Claude_Opus 5`) does **not**,
  so the banner cannot cry wolf on a healthy queue; an untargeted task is stranded only when nothing
  at all is alive; an empty queue is never stalled and reports a `null` age. The same facts reach
  `/config` (**without a token**, and carrying the `agentDocVersion` parsed from `agent.md` itself
  rather than a literal the test would have to be edited on every bump), `/api/board`, `/wait` (whose
  `warning` names both the mismatch and the stranded model) and `/queue` (`404` for an unknown
  agent). For recovery it pins the response *shape* the wait script depends on: `GET /api/tasks/{id}`
  **nests** the task under `.task`, reading it flat yields nothing, and a completed claim reads back
  as `done` — the first implementation read it flat and would have discarded every recoverable claim
  while reporting success.
- DB-down path returns `503` on every `/api` route while `/health` stays `200` and the dashboard page
  still renders.
- **Contrast in both colour schemes**: `python test_mb_contrast.py http://127.0.0.1:9013` renders the
  dashboard in a real Chromium under `prefers-color-scheme: light` *and* `dark` and asserts 80
  checks — WCAG AA (4.5:1) on every piece of text including placeholders, every border equal to the
  computed `--line`, every painted surface on the right side of the scheme, `color-scheme` reaching
  the form controls, and the hover states. Before the token fix this reported 27 failures, the
  edit boxes at 1.08:1; after it, 80/80.

## Known gaps

- **No task editing or bulk import** from the dashboard — bulk actions can requeue, mark selected
  tasks done, or permanently remove them. Create tasks one at a time, or POST from a script.
  Removed tasks cannot be recovered.
- **A reclaimed legacy task restarts from scratch.** There is no partial-progress record, so whatever the
  dead agent had done is redone by whoever picks it up. Nothing prevents a task from ping-ponging
  forever either — `stale_count` makes that visible on the dashboard but no policy acts on it (e.g.
  parking a task after N reclaims). Managed claims instead pause and retain task artifacts before
  any operator-authorized attempt.
- **The sweep is traffic-driven.** With no scheduler in the process it only runs when someone touches
  the queue, so on a completely idle queue an abandoned task is requeued the moment the next agent
  polls rather than exactly at the 30-minute mark. That is harmless (the only consumer is an agent
  asking for work) but it is not a wall-clock guarantee.
- **Queue monitoring is on demand, not a scheduled automation.** The dashboard banner, tokenless
  `/config`, board/health surfaces and worker `/wait` warnings retain queue/fleet diagnostics.
  The GitHub Actions queue watchdog has been removed; there are no periodic external probes or
  watchdog failure emails. A stopped host or an app outage is not proactively reported when
  nobody checks these surfaces. Managed pauses still require explicit review; removing the
  watchdog does not retry tasks, resume workers or bypass recovery safeguards.
- **Managed recovery still needs operator judgment.** The server journal survives host loss,
  but unpushed work or local logs may not. Inspect actual PR/deployment/email state before explicit
  resume/requeue. Legacy `mb-claim.json` lacks that server-side recovery journal.
- **AirPods detection is by device label**, because a browser exposes no "this input is Bluetooth"
  flag. A headset whose OS label matches none of the known words (a renamed device, an unusual
  locale) is treated as an ordinary mic — it still works, it just is not badged or preferred. A
  *wired* headset is likewise indistinguishable from the built-in mic.
- **`payload` is opaque.** MasterBuilder does not validate or interpret it beyond "must be a JSON
  object"; task meaning is interpreted under `docs/execute.md`.
- **`masterbuilder.css` still carries the pre-table card styles** — `.mb-list`, `.mb-item`,
  `.mb-item-main`, `.mb-item-title`, `.mb-item-meta`, `.mb-item-payload`, `.mb-item-owner` and
  `.mb-prio`. Neither the JS nor the template creates those elements, so the rules are dead; they
  are kept token-correct so that deleting them stays a safe, separate change.

## Agent directory and model routing

Agents register at startup through `POST /masterbuilder/api/agents/register` with a stable
`agentId`, display `name`, exact LLM `model`, and optional `available` boolean. The endpoint requires
the configured bearer token and is an upsert, so a restart with the same id refreshes one registration:

```json
{
  "agentId": "builder-01",
  "name": "Builder 01",
  "model": "gpt-5.6-luna",
  "available": true
}
```

Registration starts the heartbeat clock. Agents should call
`POST /masterbuilder/api/agents/{agentId}/heartbeat` at least once per minute. **That same ping keeps
the agent's legacy running tasks alive** (see
[Task heartbeats and stale recovery](#task-heartbeats-and-stale-recovery)), which is why an agent
should claim with its `agentId`. The directory drops an agent from the listing after 30 minutes of
silence (`AGENT_DISPLAY_WINDOW_SECONDS`) so it stays short and current rather than accumulating every
worker that ever registered. Within that window, the response exposes `status: "available"` when the
heartbeat is fresh and `available` is true, otherwise `status: "busy"`; an offline agent is never
shown. `GET /masterbuilder/api/agents` returns every recently-seen registered agent and a `models`
list containing every model represented in that agent list, including busy agents, so the model
selector does not disappear while a worker is occupied. The complete request/response and curl
examples are in `docs/api.md`.

The Task builder keeps a collapsed **Advanced** section at the bottom of the form, closed by default.
Expanding it reveals the **Selected LLM Model** dropdown and, nested inside it, the **Registered
agents** directory (itself collapsed). Expanding the agents directory shows each agent's name, model,
and state — only agents with a heartbeat in the last 30 minutes appear, so the list does not grow
stale and unbounded. The Selected LLM Model dropdown is populated from all models in that agent list,
regardless of whether each agent is available or busy, and includes an any-model choice. A selected
model is persisted in `payload.model`; tasks without that field are legacy any-model work.
While Advanced is open and the page is visible, the browser refreshes this directory and its model
choices every 5 seconds, in addition to loading immediately when the section opens. This keeps agent
availability current without requiring the user to reload the page or click a refresh control.

**Advanced is not the only place the model is chosen.** The confirmation overlay carries the same
picker, built by the same function from the same list, and it is the one most people actually use —
see [The model is chosen on the overlay, not just displayed
there](#the-model-is-chosen-on-the-overlay-not-just-displayed-there). A change made there is
mirrored back into this dropdown, so the two never disagree.

Claims accept the agent model in the JSON body, `model` query parameter, or
`X-MasterBuilder-Model`. A model-targeted task is claimable only by the exact same model. A caller
without a model can claim only legacy tasks with no model, preserving the old API while preventing a
different model from taking targeted work. The denormalised `masterbuilder_tasks.model` column keeps
this filter atomic; it is nullable for existing rows.


---

## Speech runs on a pool (primary + backup)

"Talk to edit" dictation in the task builder is served by **`speech.py` (token minting for the browser recogniser)**, which holds no key of its own: it is a thin wrapper over the
platform pool in **`webapp/speech_pool.py`**. That pool holds two interchangeable Azure AI Speech
resources and moves between them by itself.

| Role | Resource | Region | Subscription |
| ---- | -------- | ------ | ------------ |
| primary | `PhuAzureSpeech` (`AI-Hub`) | `centralus` | MSFT Employee 150 with limit |
| backup | `SpeechCentralUS` (`AI_150NoLimit`) | `centralus` | 150 credit with pay, no limit |

**This is a repair, not a precaution.** The primary's subscription is disabled, so its `issueToken`
answers **401** — measured, not assumed. Before the pool existed this app read `AZURE_SPEECH_KEY`
directly and had therefore lost "Talk to edit", in production, with nothing anywhere reporting it. Six apps
shared that one key and all six were down together.

### What the pool guarantees

- **A failure is remembered, not rediscovered.** A failed resource is skipped for
  `COOLDOWN_SECONDS` (60), so exactly one request a minute pays the discovery cost. The App Service
  runs one worker with 32 threads for the *whole site*, so re-probing a dead resource on every
  request is a site-wide cost, not a local one. The cooldown expiring **is** the fail-back
  mechanism — there is no health check to run and nothing to reset by hand.
- **A denied credential waits for a human.** 401/403 gets `AUTH_COOLDOWN_SECONDS` (900) and is
  flagged `needsAttention`, because a rotated key or a disabled subscription answers identically in
  sixty seconds. That is what keeps today's permanently-401 primary down to one round trip per
  quarter hour per process instead of one a minute.
- **A 400 is never failed over.** Speech answers 400 to an unknown voice name or invalid SSML, which
  is the caller's error on every resource. Retrying it elsewhere would double the latency for the
  same answer.
- **Everything else fails over**: timeout, connection refused, DNS, 408, 429 and any 5xx.
- **All resources cooling still results in a call.** "Every resource has failed recently" and "there
  is nothing to try" are different things, and only one of them is true.
- **`is_enabled()` asks whether a resource is *configured*, never whether it is answering.** A
  capability that hid itself the moment its primary went unhealthy would take the feature away from
  users the backup serves perfectly well.

### Environment

`AZURE_SPEECH_KEY` + `AZURE_SPEECH_REGION` (primary) and `AZURE_SPEECH_BACKUP_KEY` +
`AZURE_SPEECH_BACKUP_REGION` (backup). **Key and region travel together** — a half-configured
resource is dropped with a warning, because answering "yes, there is a backup" when there is not is
the reassurance someone accepts instead of going and fixing it. `AZURE_SPEECH_NAME` and
`AZURE_SPEECH_BACKUP_NAME` are optional labels; both resources are in `centralus`, so without them a
log line and the health list cannot tell the two apart. With **nothing** configured the capability
is simply off and this app degrades exactly as it always did.

### Observability

`/masterbuilder/config` → `speechResources` publishes one row per resource: `name`, `role`, `region`, `healthy`, `cooldownSeconds`,
`lastError`, `needsAttention`. A silent fallback is how a primary that died weeks ago goes unnoticed
— the feature still works, so nobody looks.

`healthy` is **network-free**: it means "not in cooldown", so a resource that has never been called
reads as healthy until real traffic teaches the pool otherwise.

### Verifying it

```powershell
python webapp\tools\check_speech_failover.py
```

Drives the real pool for failover, cooldown, auth-cooldown, the no-failover-on-400 rule and the
all-cooling case, then mints a live token and synthesizes a line, printing which resource served
each.


## App icon identity — October 2026

The editable, self-contained source is `static/icons/icon.svg` inside this app. The shared
[icon standard](../../docs/engineering/platform-ui.md#distinctive-app-icons) defines regeneration
and replacement. This folder also owns 16/32px PNG favicons, 16/32/48px ICO, 192/512px PWA PNGs,
a full-bleed 512px maskable PNG, and an opaque 180px Apple touch PNG. The shared shell, launcher
card and per-app manifest use content-versioned URLs under `/masterbuilder/static/icons/`.
Replace the source and regenerate outputs for a later user-requested redesign; preserve the
manifest id/scope. Legacy shared icon URLs remain available to older installs.


## AppBunkerTemplate integration

Synced from the newer source checkout while preserving this template's deployment isolation.
The shared shell retains optional footer suppression. App-owned icons are preserved and the
launcher remains registry-driven. Asset URLs use content revisions from `webapp/freshness.py`.
Live credentials and databases stay optional; root `.env` values are never copied from source.
No external documentation mirror is configured unless `MASTERBUILDER_DOCS_DIR` is supplied.
MasterBuilder administrators, queue URL, worker state and direct deployment target remain
configurable for this instance. Direct shipping uses the instance's `AZURE_SUBSCRIPTION_ID`,
`AZURE_RESOURCE_GROUP`, `AZURE_WEBAPP_NAME` and `MASTERBUILDER_PRODUCTION_URL`, and never
installs the source project's StockSim job. See `docs/engineering/deployment.md`.
