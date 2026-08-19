# Timer — how it works

A chain of countdowns that run one after another. You build a list of timers, adjust each one with
its `+` / `−` buttons, optionally type an **introduction** to be read aloud first, press **Start**
once, and the app reads the introduction and then walks the chain: when a timer reaches zero it
sounds, the next one begins and is **announced out loud**. Chains can be saved by purpose — yoga,
meditation, a workout — and reopened later.

Built for the phone: the run controls stick to the top, the **add timer** button is pinned to the
bottom of the screen, and the whole interface is bilingual (Vietnamese by default, English on a
toggle).

---

## File map

```
webapp/timer/
  __init__.py                 blueprint (url_prefix=/timer, own static folder), registers the API
  api.py                      the JSON endpoints and the capability flags
  presets.py                  the built-in chains, in code, bilingual
  schema.py                   the one table, created lazily
  store.py                    queries over it: list / upsert / delete
  timer.md                    this file
  templates/timer/index.html  the page
  static/css/timer.css        every rule prefixed `tm-`
  static/js/timer.js          the whole app: chain editing, the run engine, the library
```

Verified by `webapp/tools/check_timer_intro.py` — dev-only, drives a real Chromium through
Playwright (**not** in `requirements.txt`). See
[Reading an introduction before the chain](#reading-an-introduction-before-the-chain).

Registered in `webapp/app.py` (`app.register_blueprint(timer_bp)`), listed in `webapp/registry.py`
as a `SubApp` owned by `lequocan2001@gmail.com`, and given the PWA initials `TM` in `webapp/pwa.py`
with the accent `#0e7490`.

---

## Architecture, and why it is shaped this way

**The countdown is entirely client-side.** A chain of timers needs no server to tick, and putting
the clock on the server would make every step boundary depend on a round trip. So `timer.js` owns
the whole run, and the server only ever does two things: hand out the built-in chains, and store
the ones a signed-in user saves. That is also what makes the two capabilities degrade cleanly — with
no database and no sign-in the app still runs timers perfectly.

**A chain is a flat list of steps**, `{label, seconds}`. Interval training (Tabata, HIIT, Pomodoro)
is expanded into that flat list by `presets._round` rather than modelled as a loop, because the flat
list is exactly what the user edits and reorders on screen; a loop would be a second concept to
explain and to render.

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
* Every text input is **≥16 px**, or iOS zooms the page on focus regardless of the platform-wide
  viewport lock.

### Sound and screen

The end of a step is audible (two short beeps; three at the end of the chain) and vibrates where
supported. The `AudioContext` is created on the **Start click**, never at load: a browser will not
let a page make noise before a gesture, and a context built at load time stays `suspended`, giving a
chain that runs in complete silence. A screen wake lock is requested while running and released on
pause, finish or reset.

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
* **Web Speech, not a server voice.** It needs no network, no key and no latency. `getVoices()` is
  asked for once at load and again on `voiceschanged`, because most engines return an empty list
  until they have loaded and the *first* announcement is the one that matters most.
* **The first utterance is spoken from inside the Start click**, which is what unlocks speech on a
  phone; every later announcement comes from a timer with no gesture behind it and would be blocked
  had the engine never been used.
* A `cancel()` immediately followed by `speak()` is dropped by Chrome, so when something is already
  talking the new utterance is queued **80 ms** later. Pause and Reset call `stopSpeech()`, so a
  step that has been abandoned does not keep talking.
* Speech is a nicety and never load-bearing: every call is wrapped, and a browser with no
  `speechSynthesis` runs exactly as before.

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
Loading anything from the Library replaces the introduction along with the steps — a built-in chain
has none, so it clears.

If the browser has no `speechSynthesis` at all, the chain starts immediately and the page says why
(*"Trình duyệt này không đọc được văn bản, nên chuỗi sẽ chạy ngay."*). A capability may only ever
disable itself.

---

## Routes

All under `/timer`. Everything returns JSON except the page itself.

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/timer` | The page (also `/timer/`, no redirect — `strict_slashes=False`). |
| `GET` | `/timer/config` | Capabilities + the built-in chains. |
| `GET` | `/timer/api/chains` | The signed-in user's saved chains, newest first. |
| `POST` | `/timer/api/chains` | Save (or update) a chain. |
| `DELETE` | `/timer/api/chains/<chain_id>` | Delete one of your own chains. |

### `GET /timer/config`

```json
{
  "persists": true,           // a database is configured
  "signIn": true,             // Google sign-in is configured
  "signedIn": false,          // this visitor is signed in
  "maxSteps": 60,
  "maxSeconds": 86399,
  "maxIntro": 2000,           // characters of spoken introduction
  "presets": [ { "id": "yoga", "nameEn": …, "nameVi": …, "purposeEn": …, "purposeVi": …,
                 "steps": [ {"labelEn": …, "labelVi": …, "seconds": 300} ], "totalSeconds": 2280 } ]
}
```

The presets ride along with the config so a cold start is one request, and so the purpose list can
render before any storage call has been attempted. Always `200`.

### `GET /timer/api/chains`

`200 { "chains": [ {id, name, purpose, intro, steps, createdAt, updatedAt} ], "canSave": bool }`.

A signed-out visitor gets `{"chains": [], "canSave": false}` rather than a `401`: to the page,
"nothing saved" and "cannot save" are the same empty state, and looking is not an error. `503` when
the database is unreachable.

### `POST /timer/api/chains`

Body `{ "name": "...", "purpose": "...", "intro": "...", "steps": [{"label": "...", "seconds": 300}] }`.

`intro` is optional and defaults to `""` — a chain with nothing to say simply starts. Anything that
is not a string is stored as `""` rather than rejected, because an absent introduction and an
unusable one are the same thing to the page.

* `201 { "chain": {...} }`
* `400 invalid_request` — empty name, or no step with a positive duration
* `403 forbidden` — not signed in
* `503 unavailable` — no database, or it is unreachable

**Saving is an upsert keyed on (owner, name)**, so pressing Save twice with the same name updates
the chain the user is looking at instead of quietly filling their list with duplicates — which is
what "save this layout so I can reopen it" means in practice.

### `DELETE /timer/api/chains/<chain_id>`

`200 { "deleted": id }` · `403` not signed in · `404` not yours or gone · `503` unavailable. The
owner is part of the `WHERE` clause rather than checked first, so there is no window in which a
chain could change hands between the check and the delete.

---

## Database

One table, prefixed with the app name like every app's:

**`timer_chains`** — `chain_id` (PK), `owner_email` (indexed), `name`, `purpose`, `intro` (the
spoken introduction, `''` when there is none), `steps` (JSON text), `created_at`, `updated_at`
(indexed).

The steps are JSON rather than a child table on purpose: a chain is only ever read, written and
deleted **whole** — nothing ever asks "which chains contain a 90-second step" — so a child table
would buy nothing and cost a join on every read.

`schema.ensure_schema()` creates it **lazily on first use** and caches the result, so the app still
starts and serves pages when the database is unreachable, and treats "already exists" as success so
concurrent threads can race on the first request.

**`_migrate()` runs in the same place, and exists because `create_all` only ever creates whole
tables.** `intro` was added after `timer_chains` had already been deployed, so it existed in the
model and not in the database — every read of it would have failed at runtime rather than at deploy
time. The presence of the column is the gate and the statement is `ADD COLUMN IF NOT EXISTS`, so it
is safe on every start and safe for two workers to run at once; existing rows backfill to `''`.

Ceilings enforced in `store.py` (and mirrored in the client): **60** steps, **86399** seconds per
step, 120-character names, 80-character labels, **2000**-character introduction (roughly three
minutes of speech at the rate the page reads it). `store.clean_steps` drops anything unusable — a
non-integer duration, zero or negative seconds, a non-object — and a chain that ends up with no
steps is rejected as a client bug rather than stored.

---

## Environment variables

**None of its own.** It uses the platform's `DATABASE_URL` through `webapp/db.py` and the
platform's Google sign-in through `webapp/auth.py`. There is nothing to add to `.env.example` or to
the App Service for this app.

---

## Degradation matrix

| Capability | Flag | Missing → what the user sees |
| ---------- | ---- | ---------------------------- |
| Database | `persists` | Saving and the saved list are unavailable and say so. **Every timer, the built-in chains, and the whole run engine still work** — they never touch the database. |
| Google sign-in | `signIn` / `signedIn` | Saving is closed ("sign in to save a chain"); the library still offers the built-in chains. Nothing else changes. |
| Web Audio | — | No beeps; the chain still advances and the display still updates. |
| Web Speech | — | No spoken announcement when a timer starts, and **no introduction** — the chain starts immediately and the page says why. The beeps, the display and the run are unchanged. Also the case on a browser that has voices but none for the interface language — it then reads in whatever the default voice is. |
| Screen Wake Lock | — | The screen may sleep during a run or a reading; the deadline-based clock is still correct when it wakes. |
| `localStorage` | — | The working chain, the introduction and the language choice are not remembered between visits; everything else is unaffected. |

The chain being edited is kept in `localStorage["timer-chain"]` and its introduction in
`localStorage["timer-intro"]`, so closing the tab mid-build does not throw either away. That is
deliberately separate from the **saved** chains, which are the user's named, deliberate, reopenable
ones. The language lives in `localStorage["timer-lang"]`.

---

## The built-in chains

Seven, in `presets.py`, each carrying both languages so a preset never appears half-translated:
**Yoga flow**, **Meditation sit**, **Pomodoro ×4**, **Tabata ×8**, **HIIT ×6**, **Evening stretch**
and **Tea brewing**. Their purposes (Yoga, Meditation, Focus, Workout, Stretching, Kitchen) become
the filter chips in the Library tab and the suggestions in the Purpose field.

They ship in code, not in the database, for two reasons: they are the same for everybody, and they
must still be there when there is no database — a first-time visitor with no storage configured
should still be able to pick "Meditation" and press Start.

---

## Known gaps

* **No reordering.** Timers can be added, edited and removed, but not dragged into a different
  order; rebuilding a step is the workaround.
* **No spoken announcement on resume.** Only a *start* is announced — the first step on Start and
  each later step as the chain reaches it. Resuming after a pause is not a start, so it is silent.
* **Nothing is spoken when the chain finishes.** The end is three beeps and the done state; only
  starts are said aloud.
* **No repeat/loop step.** Interval chains are expanded into flat steps, so a 30-round chain is 60
  rows.
* **No notification when the tab is closed.** The clock is in the page; if the browser evicts it
  entirely, nothing fires. The wake lock and the deadline-based clock cover sleeping and
  backgrounding, not termination.
* **Saved chains are private to their owner** and cannot be shared or exported.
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
