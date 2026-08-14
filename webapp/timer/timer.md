# Timer — how it works

A chain of countdowns that run one after another. You build a list of timers, adjust each one with
your finger, press **Start** once, and the app walks the chain: when a timer reaches zero it sounds
and the next one begins. Chains can be saved by purpose — yoga, meditation, a workout — and
reopened later.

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

### The finger dials

Hours, minutes and seconds are three identical `.tm-dial` controls per timer.

* **Vertical drag** changes the value, up for more, at `PIXELS_PER_UNIT` = **12 px per unit**. The
  drag is tracked against the value it *started* from, not accumulated per event, so dragging back
  to where the finger began lands exactly on the original number.
* `touch-action: none` on the dial is load-bearing: without it the browser claims the gesture as a
  page scroll and the first `pointermove` never arrives.
* **`+` / `−` buttons** sit inside each dial, and arrow keys work on it (`role="spinbutton"`),
  because a drag is undiscoverable with a mouse and impossible with a keyboard.
* **A press that starts on one of those buttons must not start a drag.** `pointerdown` bubbles from
  the button to the dial, and if the dial captures the pointer there, `pointerup` is retargeted to
  the dial — so the browser dispatches the `click` to the dial and **the buttons silently stop
  working**. The handler therefore returns early for a `pointerdown` inside `.tm-dial-step`. This
  was a real bug, and its symptom is exactly "nothing happens", with no error anywhere.
* The chain is **read-only while running** (`isLocked()`), because editing a step mid-countdown
  would move the finish line under the user and change what Reset restores.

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
  "presets": [ { "id": "yoga", "nameEn": …, "nameVi": …, "purposeEn": …, "purposeVi": …,
                 "steps": [ {"labelEn": …, "labelVi": …, "seconds": 300} ], "totalSeconds": 2280 } ]
}
```

The presets ride along with the config so a cold start is one request, and so the purpose list can
render before any storage call has been attempted. Always `200`.

### `GET /timer/api/chains`

`200 { "chains": [ {id, name, purpose, steps, createdAt, updatedAt} ], "canSave": bool }`.

A signed-out visitor gets `{"chains": [], "canSave": false}` rather than a `401`: to the page,
"nothing saved" and "cannot save" are the same empty state, and looking is not an error. `503` when
the database is unreachable.

### `POST /timer/api/chains`

Body `{ "name": "...", "purpose": "...", "steps": [{"label": "...", "seconds": 300}] }`.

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

**`timer_chains`** — `chain_id` (PK), `owner_email` (indexed), `name`, `purpose`, `steps` (JSON
text), `created_at`, `updated_at` (indexed).

The steps are JSON rather than a child table on purpose: a chain is only ever read, written and
deleted **whole** — nothing ever asks "which chains contain a 90-second step" — so a child table
would buy nothing and cost a join on every read.

`schema.ensure_schema()` creates it **lazily on first use** and caches the result, so the app still
starts and serves pages when the database is unreachable, and treats "already exists" as success so
concurrent threads can race on the first request.

Ceilings enforced in `store.py` (and mirrored in the client): **60** steps, **86399** seconds per
step, 120-character names, 80-character labels. `store.clean_steps` drops anything unusable — a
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
| Screen Wake Lock | — | The screen may sleep during a run; the deadline-based clock is still correct when it wakes. |
| `localStorage` | — | The working chain and the language choice are not remembered between visits; everything else is unaffected. |

The chain being edited is kept in `localStorage["timer-chain"]` so closing the tab mid-build does
not throw the layout away. That is deliberately separate from the **saved** chains, which are the
user's named, deliberate, reopenable ones. The language lives in `localStorage["timer-lang"]`.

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
* **No repeat/loop step.** Interval chains are expanded into flat steps, so a 30-round chain is 60
  rows.
* **No notification when the tab is closed.** The clock is in the page; if the browser evicts it
  entirely, nothing fires. The wake lock and the deadline-based clock cover sleeping and
  backgrounding, not termination.
* **Saved chains are private to their owner** and cannot be shared or exported.
