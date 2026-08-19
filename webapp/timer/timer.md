# Timer — how it works

A chain of countdowns that run one after another. You build a list of timers, adjust each one with
its `+` / `−` buttons, optionally type an **introduction** to be read aloud first, press **Start**
once, and the app reads the introduction and then walks the chain: each timer is **announced out
loud** as it begins, **its own introduction is read slowly**, and when it runs out a **temple bell
rings for ten seconds** to close it before the next one starts. Chains can be saved by purpose —
yoga, meditation, a workout — reopened later, and **browsed**: **Của bạn / Yours** is what you made
and may change, **Khám phá / Explore** is what everybody made and may only be used, ordered by
**Mới nhất / Latest** or **Phổ biến / Popular**.

Built for the phone: the run controls stick to the top, the **add timer** button is pinned to the
bottom of the screen, and the whole interface is bilingual (Vietnamese by default, English on a
toggle).

**There are two introductions and they are different things.** The *chain's* is typed once above
the list and read before anything runs, and the first countdown waits for it. A *timer's* is typed
on that timer's own card and read as that timer starts, while it counts down.

---

## File map

```
webapp/timer/
  __init__.py                 blueprint (url_prefix=/timer, own static folder), registers the API
  api.py                      the JSON endpoints and the capability flags
  schema.py                   the two tables, created lazily
  store.py                    queries over them: yours / everyone's / upsert / delete / load counts
  timer.md                    this file
  templates/timer/index.html  the page
  static/css/timer.css        every rule prefixed `tm-`
  static/js/timer.js          the whole app: chain editing, the run engine, Yours and Explore
```

**There is no `presets.py`.** Timer used to ship seven built-in chains in code; they were removed
along with the Library tab. See [Yours and Explore](#yours-and-explore).

Verified by three dev-only checks, none of them in `requirements.txt`:

| Tool | Covers | Driver |
| ---- | ------ | ------ |
| `webapp/tools/check_timer_intro.py` | the **chain's** introduction: the chain waiting for it, Skip, Reset, a silent engine, no engine at all | Playwright |
| `webapp/tools/check_timer_bell.py` | the **timer's** introduction and the **closing bell**: the reading order and rates, the ten-second wait, one bell after a long sleep, Reset silencing it | Chrome over the DevTools protocol |
| `webapp/tools/check_timer_sort.py` | **Explore's ordering**: Latest by default, an unknown sort falling back to it, Popular ordered by load count, a load counted through the endpoint, loads surviving an overwrite and cleared by a delete | the Flask test client and a real database |

Registered in `webapp/app.py` (`app.register_blueprint(timer_bp)`), listed in `webapp/registry.py`
as a `SubApp` owned by `lequocan2001@gmail.com`, and given the PWA initials `TM` in `webapp/pwa.py`
with the accent `#0e7490`.

---

## Architecture, and why it is shaped this way

**The countdown is entirely client-side.** A chain of timers needs no server to tick, and putting
the clock on the server would make every step boundary depend on a round trip. So `timer.js` owns
the whole run, and the server only ever stores the chains people save and hands them back. That is
also what makes the two capabilities degrade cleanly — with no database and no sign-in the app still
runs timers perfectly.

**A chain is a flat list of steps**, `{label, seconds, intro}`. Interval training (Tabata, HIIT,
Pomodoro) is built as that flat list rather than modelled as a loop, because the flat list is
exactly what the user edits and reorders on screen; a loop would be a second concept to explain and
to render.

### The run engine is deadline-based, not a decremented counter

`run.endsAt` is a wall-clock instant. Every repaint recomputes `endsAt - Date.now()`; nothing is
decremented. This matters because the app's whole job is to be right after the phone has been in a
pocket:

* a counter decremented on a timer drifts a little every tick and **stops entirely** in a
  backgrounded tab, so a 20-minute meditation would still be running when the user came back;
* the display loop is a 200 ms `setInterval` purely so the seconds digit never looks late — the
  clock does not depend on it firing.

`tick()` advances with a **`while` loop, not an `if`**: a tab that was throttled for a minute can
come back with several short steps already elapsed, and each has to be walked through. Each
advance sets `endsAt += next.seconds * 1000` — carried from the previous deadline rather than from
"now" — so the whole chain is drift-free rather than accumulating the overshoot of every step.

On `visibilitychange` back to visible, `tick()` runs immediately and the wake lock is re-acquired
(the system drops it when the page is hidden).

#### A run has two phases, and one deadline covers both

`run.phase` is which half of a step the deadline belongs to: `"step"` is the timer itself, `"bell"`
is the ten-second closing bell that follows it. `advanceOnce()` crosses exactly one boundary —
step → bell → next step, or step → bell → done for the last one — and `tick()` calls it until the
deadline is in the future again.

Putting the bell **on the same deadline** rather than on a `setTimeout` is what makes the pause as
drift-free as the countdown, and what makes a phone that was asleep for two minutes walk out of it
correctly instead of waking into a bell that should have finished long ago.

**`advanceOnce()` is deliberately silent** — it returns which boundary it crossed and makes no
sound. `tick()` then rings, or announces, for the boundary it *landed* on. That is the whole reason
the split exists: a tab throttled through four steps used to fire four transitions, which with a
ten-second bell would mean four bells struck on top of each other the instant a pocketed phone woke
up. Only the last one is real, and only the last one is heard.

A zero-second step cannot spin that loop, because the bell always adds ten seconds to the deadline.

### The dials

Hours, minutes and seconds are three identical `.tm-dial` controls per timer.

* **`+` / `−` buttons are the only pointer way to change a value**, one unit per tap. Arrow keys
  work on the dial itself (`role="spinbutton"`, `tabIndex = 0`).
* **Press and hold either button to repeat**: `HOLD_DELAY_MS` = **450 ms** before the repeat starts
  (long enough that an ordinary tap is never read as a hold), then one unit every `HOLD_REPEAT_MS`
  = **90 ms**. Without it a 45-minute step would cost 45 separate taps. The repeat passes
  `skipPersist` to `afterEdit`, and the chain is written to `localStorage` once, when the finger
  lifts — not eleven times a second.
* **The trailing `click` after a hold is swallowed.** `pointerup` fires before `click`, so a hold
  that already applied its own units would otherwise add one more.
* `contextmenu` is prevented on the buttons, or a long press on a phone raises the text-selection
  callout mid-hold; the buttons also carry `touch-action: manipulation` and
  `-webkit-touch-callout: none`.
* **There is deliberately no finger drag on the dial body, and it must not come back.** A vertical
  drag used to set the value, but it required `touch-action: none` on a control that fills most of a
  timer row: that swallows the page scroll over the whole chain and steals any press-and-hold that
  starts on a dial. Removing it is what this app was explicitly asked for, and the CSS no longer
  sets `touch-action` or `cursor: ns-resize` on `.tm-dial`.
* The chain is **read-only while running** (`isLocked()`), because editing a step mid-countdown
  would move the finish line under the user and change what Reset restores. The hold checks
  `isLocked()` on every tick, not just at `pointerdown`.

### Layout

* `.tm-run` (Start/Reset + the current countdown) is **sticky**, and stops at
  `calc(3.2rem + var(--safe-top))` rather than at the top of the viewport. The shared sign-in pill
  is `position: fixed` at `0.7rem + safe-top` with `z-index: 50`, so it wins against any app chrome;
  a head parked at the top slides underneath it and puts **Reset behind the avatar**.
* `.tm-addbar` is **fixed to the bottom of the screen**, as the app was asked for — adding a timer
  is the action reached over and over while building a chain. `.tm` reserves
  `5.5rem + var(--safe-bottom)` of bottom padding so the last timer is never trapped under it, and
  the bar itself carries `--safe-bottom` so it clears the home indicator.
* Countdowns and dial values use `font-variant-numeric: tabular-nums`; without it the clock jitters
  as digit widths change, which is the most noticeable flaw a clock built from a proportional font
  can have.
* **The closing bell reads as a pause, not a step**: `.tm-run` carries `is-bell`, which drops the
  clock back to the ordinary text colour and fills the progress bar in a muted accent, and the run
  head says *"Chuông kết thúc · {timer}"*. The timer that just ended shows as done and nothing is
  marked current, because the bell sits between two timers rather than inside either. Without that,
  ten seconds of bell look exactly like a ten-second step.
* The chain total names **both** numbers — the timers' own total and the total including one bell
  after each of them. A thirty-step chain is five minutes longer than the sum of its timers, and
  that is the number someone plans a session around.
* Every text input is **≥16 px**, or iOS zooms the page on focus regardless of the platform-wide
  viewport lock.

### Sound and screen

Every timer is closed by a **temple bell that rings for ten seconds**, and the next timer only
starts once it has rung out — the chain deliberately has that pause in it. It replaced the two short
beeps that used to mark a step boundary and the three that marked the end of the chain: a beep
followed by a ten-second bell is clutter, and the bell *is* the boundary now. The last timer is
closed by one too; the chain simply finishes when it ends.

The `AudioContext` is created on the **Start click**, never at load: a browser will not let a page
make noise before a gesture, and a context built at load time stays `suspended`, giving a chain that
runs in complete silence. A screen wake lock is requested while running and released on pause,
finish or reset.

#### The bell is synthesised, not a file

A struck bronze bell is a set of **inharmonic** partials over a long decay, so `ringBell()` builds
one: seven partials at the classic bell ratios (`0.5, 1, 1.19, 1.5, 2, 2.66, 3.42` × 220 Hz), each
with its own decay so the bright ones fall away first and the low hum is what rings on, plus a short
filtered noise burst for the strike itself.

Three details are load-bearing, and each is a way the same ten seconds can sound wrong:

* **Two oscillators per partial, ±0.6 Hz apart.** Real bells beat slowly as their modes drift
  against each other; one oscillator per partial is a synthesiser holding a chord.
* **The strike transient.** Without it the bell fades in rather than being hit, which is the
  difference between a bell and a drone.
* **A single sine with a slow release is not a bell at all** — that was the first thing tried.

It is synthesised rather than shipped as an audio file because a ten-second recording is a few
hundred KB fetched over the network at exactly the moment the app must not be waiting for anything,
and because the app has no other assets to keep in step with a cache version.

`stopBell()` ramps the whole voice down over 180 ms and stops its nodes, and is called by **pause**
and **reset**: a ten-second tail that outlives the run it belongs to is the one way this sound could
become annoying.

### Saying the start of every timer

A chain is watched from a mat, a kitchen or a treadmill, where the screen is usually not being
looked at, so **the start of every timer is also spoken** — the first one on the Start click, and
each later one as the chain advances to it.

* **What is said** is `speak.start`, built from three things the listener needs: the timer's name,
  its length in hours/minutes/seconds, and that it is starting.
  * Vietnamese: `"{name}, {duration} bắt đầu."` → *"Timer 1, 7 phút bắt đầu."*
  * English: `"{name}, {duration}, starting."` → *"Timer 1, 1 hour 1 minute 5 seconds, starting."*
  * The name is the step's own label, falling back to `step.default` (*"Hẹn giờ 3"* / *"Timer 3"*).
  * `spokenDuration()` omits empty units — 90 s is *"1 phút 30 giây"*, not *"0 giờ 1 phút 30 giây"* —
    and always says something, so a 0-second step is still *"0 giây"*. English pluralises
    (`speak.hour` vs `speak.hours`).
* **The language is the interface language**, not the browser's or the device's: `SPEECH_LANG` maps
  `vi → vi-VN` and `en → en-US`. A voice is only forced when the engine actually has one for that
  language; assigning a wrong-language voice makes it read Vietnamese with English phonetics, which
  is worse than letting `utterance.lang` steer the default.
* **A natural voice is preferred.** `voiceScore()` ranks the candidates for that language and puts a
  voice whose name contains *Natural*, *Neural*, *Premium* or *Enhanced* above even an exact region
  match, then a non-`localService` voice above a device one. The older formant voices read a
  paragraph of Vietnamese in a flat, robotic register, which is precisely what an introduction must
  not sound like — and both introductions go through the same picker, so the chain's benefits too.
* **Web Speech, not a server voice.** It needs no network, no key and no latency. `getVoices()` is
  asked for once at load and again on `voiceschanged`, because most engines return an empty list
  until they have loaded and the *first* announcement is the one that matters most.
* **The first utterance is spoken from inside the Start click**, which is what unlocks speech on a
  phone; every later announcement comes from a timer with no gesture behind it and would be blocked
  had the engine never been used.
* A `cancel()` immediately followed by `speak()` is dropped by Chrome, so when something is already
  talking the new utterance is queued **80 ms** later. Pause and Reset call `stopIntro()`, and so
  does the start of a bell — the timer is over, so an introduction still being read is over with it,
  and the bell should not have to compete with the tail of a long one.
* Speech is a nicety and never load-bearing: every call is wrapped, and a browser with no
  `speechSynthesis` runs exactly as before.

### Each timer's own introduction

Every timer card carries a free-text **introduction** — what that timer is for, in the user's own
words — read aloud **as that timer starts**, right after the announcement and at `INTRO_RATE`. It is
capped at **500 characters** (`store.MAX_STEP_INTRO`, mirrored as `MAX_STEP_INTRO` in `timer.js`
and published as `maxStepIntro` on `/timer/config`).

**It is shorter than the chain's 2000 on purpose.** The chain's introduction is a welcome someone
sits and listens to before anything runs; a timer's opens a countdown that is *already running*, so
a passage longer than about a minute would still be being read when the timer it introduces has
finished.

**The announcement and the introduction are one reading, not two.** `announceStart()` builds a
single chunk list — the announcement first at rate 1, then `chunkIntro()` of the introduction at
`INTRO_RATE` — and hands it to `speakChunks()`, the same machinery the chain's introduction uses.
That matters for a reason that is easy to miss: **a chunk's watchdog starts when its utterance is
queued**, so an introduction started alongside the announcement would spend the announcement's
several seconds counting down its own patience and could cancel itself mid-sentence. Chained, each
chunk is spoken only once the one before it has ended.

The field sits at the bottom of its card because it is the only one that can run to several lines,
and putting it above the dials would push the control reached most often off the bottom of a phone
screen. It is saved with the chain — in `localStorage` while it is being edited, and in the stored
steps when the chain is saved — so a chain reopened next week still explains itself.

### Reading an introduction before the chain

Above the chain there is a **textarea for an introduction**. Type something into it and pressing
Start reads it out loud, slowly, and the first countdown only begins **once the reading has
finished**. Leave it empty and Start behaves exactly as it always did.

The run gains a fourth status for this — `idle → **intro** → running → paused → done`. While it is
`intro`:

* the run head says *"Đang đọc lời giới thiệu…"*, and the big number shows the **first step's
  length**, dimmed, because it is not a clock that is ticking;
* **Start becomes Skip**: the introduction is a courtesy, never a gate, and someone who has heard it
  twice must be able to get straight to the timers;
* **Reset stops everything** and returns to idle;
* the chain is read-only, exactly as while running — the first step is already committed by then.

`beginChain()` is the single place a run actually starts, called either directly (no introduction)
or from the reading's completion callback, so there is only one path to get wrong.

#### Why it is chunked, slowed, and watched

* **Slower than the step announcements** — `INTRO_RATE = 0.78`. An introduction is *listened to*,
  not glanced at. Below about 0.7 most engines slur instead of enunciating, which is worse than a
  normal pace, so it is not turned down further.
* **Sentence by sentence, with a pause between** (`INTRO_GAP_MS` 320 ms, `INTRO_PARAGRAPH_GAP_MS`
  750 ms after a line break). One long utterance is read as a single flat breathless run; separate
  utterances give the engine a real sentence boundary to intone, and the gap is the breath a person
  takes. This is the whole of what "natural" means here — the voice itself is the platform's.
* **Chunks are capped at `INTRO_MAX_CHARS` (120).** Chrome stops speaking a single utterance after
  roughly 15 seconds and simply fires `onend` early, so long text has to be split regardless; 120
  characters at 0.78 is comfortably inside that. Long sentences are broken at a clause boundary
  first, then any word boundary, and only mid-word as a last resort.
* **Nothing may be able to hold the timers back.** `onend` is *not* guaranteed — a throttled tab, an
  engine that drops its queue, a voice that never loads — and a chain that never starts is worse
  than no introduction at all, because the user is left on a screen that says it is about to begin.
  So every chunk carries a watchdog (`2.5 ×` its estimated speaking time `+ 4 s`, capped at 60 s)
  and the whole reading carries a hard ceiling (`3 ×` the estimate `+ 20 s`, capped at 20 minutes).
  Both paths are idempotent, so a late `onend` after a watchdog fired changes nothing.
* **The first utterance is still spoken synchronously inside the Start click**, which is what
  unlocks speech on a phone — the introduction now takes that job over from the step announcement.
* **A wake lock is held during the reading too**, and re-acquired on `visibilitychange`, so a long
  introduction cannot be cut short by the screen sleeping.
* **The session is cancellable.** Skip and Reset both cancel it *before* starting or stopping the
  run, and the completion callback re-checks `run.status === "intro"`, so an abandoned reading can
  never start a chain behind the user a few seconds later.

#### Where it is stored

`localStorage["timer-intro"]`, beside the working chain, so it is not retyped after a reload. It is
also **part of a saved chain** (`intro` on `timer_chains`): a warm-up routine and a meditation want
different words said before them, so the introduction belongs to the chain rather than to the user.
Loading a chain from Yours or Explore replaces the introduction along with the steps — a chain saved
without one clears it.

If the browser has no `speechSynthesis` at all, the chain starts immediately and the page says why
(*"Trình duyệt này không đọc được văn bản, nên chuỗi sẽ chạy ngay."*). A capability may only ever
disable itself.

---

## Routes

All under `/timer`. Everything returns JSON except the page itself.

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/timer` | The page (also `/timer/`, no redirect — `strict_slashes=False`). |
| `GET` | `/timer/config` | Capabilities and the editor's ceilings. |
| `GET` | `/timer/api/chains` | **Yours** — the signed-in user's saved chains, newest first. |
| `GET` | `/timer/api/chains/explore` | **Explore** — every chain in the system, newest or most-used first (`?sort=`). |
| `POST` | `/timer/api/chains/<chain_id>/load` | Count one load of a chain from Explore — what **popular** is made of. |
| `POST` | `/timer/api/chains` | Save (or update) a chain of your own. |
| `DELETE` | `/timer/api/chains/<chain_id>` | Delete one of your own chains. |

### `GET /timer/config`

```json
{
  "persists": true,           // a database is configured
  "signIn": true,             // Google sign-in is configured
  "signedIn": false,          // this visitor is signed in
  "maxSteps": 60,
  "maxSeconds": 86399,
  "maxIntro": 2000,           // characters of the chain's spoken introduction
  "maxStepIntro": 500         // …and of each timer's own
}
```

Always `200`. It carries **no chains** — there are no built-in ones, and both lists are fetched
separately so a database that is slow or down cannot delay the editor appearing.

### `GET /timer/api/chains`

`200 { "chains": [ {id, name, purpose, intro, steps, owner, loads, mine, createdAt, updatedAt} ],
"canSave": bool }`.

A signed-out visitor gets `{"chains": [], "canSave": false}` rather than a `401`: to the page,
"nothing saved" and "cannot save" are the same empty state, and looking is not an error. `503` when
the database is unreachable.

`loads` is on **your** chains too, not only on Explore's, so an owner can see whether anybody picked
theirs up.

### `GET /timer/api/chains/explore`

`200 { "chains": [ {…same shape…} ], "sort": "latest" | "popular" }`, capped at **200**
(`store.MAX_PUBLIC`).

**`?sort=` picks the order and defaults to `latest`.**

| `sort` | Order | |
| ------ | ----- | - |
| `latest` (default) | `updated_at` descending | Newest first. |
| `popular` | load count descending, then `updated_at` descending | Most-loaded first, ties broken by newest. |

* **An unknown value falls back to `latest` rather than erroring** (`store.clean_sort`), and the
  answer **always names the sort it actually used**. The client adopts that value, so a control can
  never end up claiming one order while the list under it is in another — a `400` here would only
  turn an out-of-date client or a hand-typed URL into a broken section for no gain.
* **The cap is applied after ordering, in SQL.** Sorting the newest 200 client-side would have made
  "popular" mean "the most-loaded of the newest 200", which is a different and wrong answer the
  moment the system holds more than 200 chains.
* **Popular tie-breaks on `updated_at`.** Every chain has zero loads on a fresh install, so without
  the tie-break Popular would show whatever order the database felt like — the reason the *default*
  is Latest is the same one.

**No sign-in required, deliberately.** Explore is the app's only browsable content now that the
built-in chains are gone, so requiring an account to *look* would leave a first visit staring at an
empty screen. Editing is what needs an identity, and that is enforced on the write endpoints.

* `owner` is **only the part before the `@`** of the saving account (`store.display_owner`). Explore
  is a public page, and a full address on a public page is a mailable address; the credit line only
  ever needed to answer "who made this".
* `loads` is how many times the chain has been loaded from Explore, `0` for one nobody has picked up.
* `mine` is `true` for the rows belonging to whoever is asking, and is a **hint for the client's
  buttons, never a permission** — the server re-derives ownership on every write.
* `{"chains": [], "sort": …}` when there is no database, rather than a `503`: the section is
  genuinely empty in that state and the page says so. A real failure while reading still returns
  `503 unavailable`, and the client keeps those apart — "nobody has made a chain yet" is the one
  wrong thing to say about a request that failed.

### `POST /timer/api/chains/<chain_id>/load`

`200 { "loads": <new total>, "counted": true }` · `404 not_found` when there is no such chain.

**This is the entire definition of "popular".** It is called when somebody presses **Sử dụng /
Load** on an **Explore** card, and nowhere else:

* **Loading from Yours is not counted.** That is a person reopening their own work, and counting it
  would let an owner rank their own chain by pressing a button.
* **No sign-in required**, for the same reason Explore needs none: half the people this ordering is
  for are signed out, and nothing is attributed to anybody, so there is nothing an identity would
  protect.
* **A store failure answers `200 {"loads": null, "counted": false}`, not `503`.** The chain is
  already open in the editor by the time this fires, so a `503` would put a red message on the
  screen about something that plainly worked. A missed tally leaves the ordering one load stale,
  which is the correct price.
* The existence check and the insert share **one transaction**, so a load can never be counted
  against a chain being deleted underneath it.

The client is fire-and-forget: it refreshes the count on the card, but **does not reorder the list
somebody is looking at**. A reshuffle arrives with the next load of the section, where it is
expected rather than startling.

### `POST /timer/api/chains`

Body `{ "name": "...", "purpose": "...", "intro": "...",
        "steps": [{"label": "...", "intro": "...", "seconds": 300}] }`.

`intro` is optional and defaults to `""` — a chain with nothing to say simply starts. Anything that
is not a string is stored as `""` rather than rejected, because an absent introduction and an
unusable one are the same thing to the page. The same is true of each step's own `intro`.

* `201 { "chain": {...} }`
* `400 invalid_request` — empty name, or no step with a positive duration
* `403 forbidden` — not signed in
* `503 unavailable` — no database, or it is unreachable

**Saving is an upsert keyed on (owner, name)**, so pressing Save twice with the same name updates
the chain the user is looking at instead of quietly filling their list with duplicates — which is
what "save this layout so I can reopen it" means in practice. It is also what makes **using someone
else's chain safe**: the key starts with the owner, so loading a chain from Explore and saving it
writes a new row under the person who saved it and can never touch the original.

### `DELETE /timer/api/chains/<chain_id>`

`200 { "deleted": id }` · `403` not signed in · `404` not yours or gone · `503` unavailable. The
owner is part of the `WHERE` clause rather than checked first, so there is no window in which a
chain could change hands between the check and the delete. **The chain's rows in
`timer_chain_loads` go in the same transaction** — there is no foreign key to cascade for us, and an
orphaned count would resurrect itself if a chain id were ever reused.

---

## Database

Two tables, both prefixed with the app name like every app's:

**`timer_chains`** — `chain_id` (PK), `owner_email` (indexed), `name`, `purpose`, `intro` (the
spoken introduction, `''` when there is none), `steps` (JSON text), `created_at`, `updated_at`
(indexed).

**`timer_chain_loads`** — `id` (PK), `chain_id` (indexed), `loaded_at`. **One row per load of a
chain from Explore**, and the only thing "popular" is computed from.

*Why a row per event rather than a counter column on the chain:* a counter would make every load a
write to the chain row itself, contending with the owner's own saves for a number nobody is reading
transactionally. It is the same shape as the home launcher's `home_app_opens`, for the same reason.
*Why no foreign key:* the table has to be creatable on an already-deployed database without taking a
lock on `timer_chains`, and `store.delete_chain` clears the rows itself. `store._load_counts` is a
**grouped subquery** joined once per listing — one aggregate scan for the whole list, where a
correlated count would be one scan per row — and it is an **outer** join with a coalesce, because a
chain nobody has loaded has no rows here at all and an inner join would silently drop it.

The steps are JSON rather than a child table on purpose: a chain is only ever read, written and
deleted **whole** — nothing ever asks "which chains contain a 90-second step" — so a child table
would buy nothing and cost a join on every read. Each step is `{label, intro, seconds}`, and that is
why a **timer's** introduction needed no migration at all while the **chain's** did: one is another
key inside that JSON blob, the other is a column.

`schema.ensure_schema()` creates it **lazily on first use** and caches the result, so the app still
starts and serves pages when the database is unreachable, and treats "already exists" as success so
concurrent threads can race on the first request. `create_all(checkfirst=True)` is what brings
`timer_chain_loads` into an already-deployed database — a whole *table* needs no migration, only a
new *column* does.

**`_migrate()` runs in the same place, and exists because `create_all` only ever creates whole
tables.** `intro` was added after `timer_chains` had already been deployed, so it existed in the
model and not in the database — every read of it would have failed at runtime rather than at deploy
time. The presence of the column is the gate and the statement is `ADD COLUMN IF NOT EXISTS`, so it
is safe on every start and safe for two workers to run at once; existing rows backfill to `''`.

Ceilings enforced in `store.py` (and mirrored in the client): **60** steps, **86399** seconds per
step, 120-character names, 80-character labels, a **2000**-character chain introduction (roughly
three minutes of speech at the rate the page reads it) and a **500**-character introduction per
timer. `store.clean_steps` drops anything unusable — a non-integer duration, zero or negative
seconds, a non-object — and a chain that ends up with no steps is rejected as a client bug rather
than stored.

---

## Environment variables

**None of its own.** It uses the platform's `DATABASE_URL` through `webapp/db.py` and the
platform's Google sign-in through `webapp/auth.py`. There is nothing to add to `.env.example` or to
the App Service for this app.

---

## Degradation matrix

| Capability | Flag | Missing → what the user sees |
| ---------- | ---- | ---------------------------- |
| Database | `persists` | Saving is unavailable and says so, and **both Yours and Explore are empty** — there are no built-in chains to fall back on any more. **Every timer, the editor and the whole run engine still work**; they never touch the database. |
| Google sign-in | `signIn` / `signedIn` | Saving is closed ("sign in to save a chain") and Yours says so instead of listing. **Explore still works** — reading everyone's chains needs no identity. Nothing else changes. |
| Web Audio | — | No closing bell. **The ten-second pause between timers still happens** — it is part of the chain's timing, not of the sound — and the run head still shows it counting down. |
| Web Speech | — | No spoken announcement when a timer starts, and **neither introduction** — the chain starts immediately and the page says why. The bell, the display and the run are unchanged, and both introductions are still saved and still shown on screen. Also the case on a browser that has voices but none for the interface language — it then reads in whatever the default voice is. |
| A natural voice | — | Whatever voice the engine has for the language is used; both introductions are still read, still slowly, just in a flatter voice. |
| Screen Wake Lock | — | The screen may sleep during a run or a reading; the deadline-based clock is still correct when it wakes. |
| `localStorage` | — | The working chain, the introduction and the language choice are not remembered between visits; everything else is unaffected. |

The chain being edited is kept in `localStorage["timer-chain"]` and its introduction in
`localStorage["timer-intro"]`, so closing the tab mid-build does not throw either away. That is
deliberately separate from the **saved** chains, which are the user's named, deliberate, reopenable
ones. The language lives in `localStorage["timer-lang"]`.

---

## Yours and Explore

The page has three tabs: **Chuỗi hẹn giờ / Timer chain** (the editor), **Của bạn / Yours** and
**Khám phá / Explore**. The last two replaced a single **Thư viện / Library** tab, and the change
was as much a deletion as an addition.

### The built-in chains were removed

`presets.py` held seven bilingual chains in code — Yoga flow, Meditation sit, Pomodoro ×4, Tabata ×8,
HIIT ×6, Evening stretch, Tea brewing — and they are **gone, along with the module and the `presets`
key in `/config`**. What the app offers to browse is now only what people actually made.

That is a real trade, and it is worth being plain about which way it went:

* a starter set nobody wrote is not a library, and with Explore listing everything, seven synthetic
  chains would have sat permanently at the top of everybody's browsing;
* the cost is that **with no database there is nothing to browse at all**. The old presets were the
  one thing that survived a missing database. The editor and the run engine still do — which is the
  part that matters, since the app's job is running timers — but a storage-less deployment now has
  two empty tabs rather than a filled one.

There is nothing to purge from the database: the presets only ever existed in code, so removing the
module removed them entirely. `timer_chains` has only ever held rows people saved.

### Who may change what

| | Yours | Explore |
| - | ----- | ------- |
| Shows | the chains this account saved | every chain in the system, capped at 200 |
| Needs sign-in to view | yes (it is defined by your identity) | no |
| Buttons on a card | **Sử dụng / Load**, **Xoá / Delete** | **Sử dụng / Load** |
| Credit line | purpose · steps · duration · uses | purpose · `của <who>` / `by <who>` · steps · duration · uses |
| Order | most recently updated first | **Mới nhất / Latest** (default) or **Phổ biến / Popular** |
| Counts a load | no | yes |

**"Only you can edit yours" is enforced by the queries, not by the buttons.** `save_chain` is keyed
on `(owner, name)` and `delete_chain` carries `owner_email` in its `WHERE` clause, so there is no
request a client can make that edits or deletes a row it does not own — the missing Delete button on
an Explore card is a courtesy, not the control. Loading someone else's chain fills the editor and
says so (*"lưu lại sẽ tạo bản sao của riêng bạn" / "saving it makes your own copy"*), and saving it
creates a new row owned by the person who saved it.

### The purpose filter now comes from the data

The filter chips above Explore, and the suggestions in the **Mục đích / Purpose** box, are built
from the purposes people actually used — the built-in list that used to feed them is gone. The chips
are **not drawn at all when fewer than two purposes exist**, because a filter over one value can
only ever be a no-op, and `.tm-purpose-filter:empty` drops its margin so the hidden control leaves
no gap behind.

Both lists are refreshed together after a save or a delete: a saved chain is public the moment it
exists, and a deleted one must not linger in Explore offering a Load that would 404.

### Sorting Explore: Latest and Popular

Two chips above the purpose filter — **Mới nhất / Latest** and **Phổ biến / Popular** — and
**Latest is the default**.

* **Latest is the default because it is the only order that is right on a system with no history.**
  Before anyone has loaded anything every chain is equally unpopular, so a popular-by-default
  Explore would show an arbitrary order and read as broken. Latest always says something true.
* **The choice is remembered** in `localStorage["timer-explore-sort"]`, so the default applies to a
  first visit rather than to every visit. An unrecognised stored value falls back to `latest`, and
  `localStorage` being unavailable is not an error — it just means the default every time.
* **The reorder is a refetch, not a client-side shuffle**, because the server holds the counts and
  the 200-chain cap has to be applied after ordering (see the endpoint above). It is the one place
  this differs from the home launcher's Latest/Popular toggle, which reorders `<li>`s in the page —
  the launcher's whole list is already on the page, and Explore's deliberately is not.
* **The chips are drawn only when there are chains to order**, on the same reasoning as the purpose
  filter: a live control above an empty list reads as a fault. `.tm-sort:empty` drops its margin so
  the hidden control leaves no gap.
* **A card shows its use count only once it has one.** A grid of "0 lượt dùng" would say nothing
  except that the feature is new. The count is shown in *both* sections and in *both* orders,
  because it is the number Popular is made of — hiding it unless Popular is selected would leave the
  ordering unexplained.

**What "popular" counts is one specific act: somebody loading the chain from Explore.** Not runs,
not saves, not views. It is the only thing the server can observe a person do with somebody else's
chain, and — unlike a view — it means they chose it. Loading your own chain from **Yours** is
excluded so an owner cannot rank their own chain by pressing a button. See
`POST /timer/api/chains/<chain_id>/load`.

---

## Verifying it

```powershell
cd webapp
python app.py                                        # in one shell
python tools\check_timer_intro.py                    # the chain's introduction (Playwright)
python tools\check_timer_bell.py http://localhost:8000/timer   # a timer's, and the bell (CDP)
python tools\check_timer_sort.py                     # Explore's Latest/Popular ordering
```

`check_timer_sort.py` needs **no server** — it drives the Flask test client — but it does need a
**real database**, because the whole point is the SQL ordering. It writes chains under the purpose
`zz-check-timer-sort` and sweeps them (and any left by an earlier failed run) at both ends, so run
it against the local PostgreSQL and not against production data.

`check_timer_bell.py` drives the page in headless Chrome and asserts the things that cannot be
checked by reading the code and that all fail quietly: a timer's introduction is read **after** its
announcement and **at 0.78**, each timer is followed by a **ten-second bell** the next timer waits
for, and a tab asleep through the whole chain lands on **one** bell rather than one per step. Its
last section re-checks that the *chain's* introduction still gates the chain, because both readings
now share `speakChunks()`.

Chrome is driven straight over the DevTools protocol rather than through Playwright because this
machine's npm registry needs credentials; `websockets` is already a dependency. The page's clock is
**frozen and moved forward by the test**, not offset from the real one: the round trips between
steps are worth a second or two, and adding them to the deadline the page is counting to makes a
correct bell look short.

---

## Known gaps

* **No reordering.** Timers can be added, edited and removed, but not dragged into a different
  order; rebuilding a step is the workaround.
* **The bell cannot be turned off or shortened.** Ten seconds after every timer is the app's
  behaviour, so a 30-round interval chain gains five minutes of bells. A per-chain switch is the
  obvious next thing to want.
* **A bell interrupted by Pause does not ring again on Resume.** The remaining seconds of the pause
  still elapse — the chain's timing is unchanged — they are simply silent, because restarting a
  ten-second bell with three seconds left would ring straight over the next timer.
* **A long introduction on a short timer is cut off**, by the bell that ends that timer. A timer's
  introduction is meant to open it, not to fill it.
* **No spoken announcement on resume.** Only a *start* is announced — the first step on Start and
  each later step as the chain reaches it. Resuming after a pause is not a start, so it is silent.
* **Nothing is spoken when the chain finishes.** The end is the last timer's bell and the done
  state; only starts are said aloud.
* **No repeat/loop step.** Interval chains are expanded into flat steps, so a 30-round chain is 60
  rows.
* **No notification when the tab is closed.** The clock is in the page; if the browser evicts it
  entirely, nothing fires. The wake lock and the deadline-based clock cover sleeping and
  backgrounding, not termination.
* **Every saved chain is public.** Saving publishes to Explore; there is no private or unlisted
  option, and no way to remove one from Explore except by deleting it. A per-chain visibility flag is
  the obvious next thing to want.
* **Explore is capped at 200 chains and has no paging or search.** Latest pushes older chains off
  the end of a busy system with no way to reach them; Popular does the same to unpopular ones. The
  purpose chips and the sort are the only ways to narrow it.
* **"Popular" is loads, all-time, and unguarded.** There is no time window, so an old chain with a
  long tail outranks a new one everybody is loading this week — the launcher's Popular has the same
  property. And nothing stops the same person loading a chain repeatedly, or a script POSTing to
  `/load`: the endpoint needs no sign-in by design, so the count is a signal, not an audit. A
  window (`loaded_at` is stored, so this is a `WHERE` clause away), a per-visitor dedupe, or rate
  limiting are each the obvious next thing to want, in that order.
* **Nothing is copied on Load.** Using someone else's chain fills the editor, and it only becomes
  yours when you press Save; navigating away first loses it, exactly as with any other edit.
* **The author's local part is shown to everyone.** `demo@example.com` appears as `demo`. It is not
  a mailable address, but it is not anonymity either, and there is no display name to set instead.
* **The introduction is read by the device's own voice**, so how natural it sounds is whatever the
  browser has installed. The app controls only pace, phrasing and pauses; it deliberately does not
  call a server voice, which would trade a hard dependency (network, key, latency, cost) for a
  better timbre on a feature that must keep working offline.
* **The introduction is not read again on Resume**, and there is no way to replay it without
  resetting the run — same rule as the step announcements: only a start is spoken.
* **A watchdog can cut a very slow voice short.** The per-chunk ceiling is 2.5× an estimate based on
  characters, which is generous for every language the app speaks, but an unusually slow voice on an
  unusually long sentence would be moved on before it finished. Starting the timers late is the one
  failure this feature may not have, so the trade goes that way on purpose.
