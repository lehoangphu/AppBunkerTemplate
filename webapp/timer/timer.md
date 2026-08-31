# Timer — how it works

A chain of countdowns that run one after another. You build a list of timers, adjust each one with
its `+` / `−` buttons, optionally type an **introduction** to be read aloud first, press **Start**
once, and the app reads the introduction and then walks the chain: each timer is **announced out
loud** as it begins, **its own introduction is read slowly**, and **ten seconds before it runs out
it plays a sound** — a recorded temple bell by default, choosable per timer, and switchable off. When the
last timer runs out the chain ends on **closing words** you typed, shown on the run head and read
aloud. Chains can
be saved by purpose — yoga, meditation, a workout — reopened later, and **browsed**: **Của bạn /
Yours** is what you made and may change, **Khám phá / Explore** is what everybody made and may only
be used, ordered by **Mới nhất / Latest** or **Phổ biến / Popular**.

**Somebody else's chain opens read-only, and every chain can be shared.** A chain loaded from
Explore, from a favourite or from a shared link fills the editor as **text** — no editable boxes, no
dials, no Save — with a banner naming its owner and one button that takes an editable copy. Every
card carries a share button that opens a full-screen **QR code** plus **Sao chép đường dẫn / Copy
link**; the link is `/timer?chain=<id>` and opens that chain for whoever follows it. See
[Somebody else's chain is read-only on screen](#somebody-elses-chain-is-read-only-on-screen) and
[Sharing a chain: a link and a QR code](#sharing-a-chain-a-link-and-a-qr-code).

Built for the phone: the run controls stick to the top, the **add timer** button is pinned to the
bottom of the screen, and the whole interface is bilingual (Vietnamese by default, English on a
toggle).

Signed-in users also get a red **Tạo mới / Add new** button beside Explore. It starts a fresh editable
draft with one 60-second timer, clears the prior name, purpose, introduction, translations, closing
words and borrowed-chain read-only marker, and never writes over the previous saved chain. If Google
sign-in is configured but the visitor is signed out, pressing it opens the shared sign-in flow and
returns to Timer; when sign-in is not configured, the button is hidden.

**There are two introductions and they are different things.** The *chain's* is typed once above
the list and read before anything runs, and the first countdown waits for it. A *timer's* is typed
on that timer's own card and read as that timer starts, while it counts down.

**The closing words are a third box, and they read like the other two.** They sit below the chain,
are typed exactly as either introduction is, and are shown and spoken once *every* timer has
finished. They used to be *chosen* from ready-made lines and arranged with arrows; that chooser is
gone, and an ending saved by it is carried into the box. See
[The closing words](#the-closing-words).

**Everything spoken is Azure AI Speech**, synthesised on the server and played as audio, with the
browser's own voice kept as a per-utterance fallback — see
[The voice is Azure's, not the device's](#the-voice-is-azures-not-the-devices).

---

## File map

```
webapp/timer/
  __init__.py                 blueprint, API registration, and the content hash for shell assets
  api.py                      the JSON endpoints and the capability flags
  diagnostics.py              validates content-free installed-introduction trace points
  translate.py                lazy Vietnamese/English text translation through Luna
  voice.py                    Azure AI Speech: SSML, the voices, the retry and the in-process cache
  share.py                    the share link for a chain, and that link as a QR code
  schema.py                   the three tables, created lazily
  store.py                    queries over them: yours / everyone's / one by id / favourites / upsert / delete / load counts
  timer.md                    this file
  templates/timer/index.html  the page; loads CSS/JS through content-addressed URLs
  static/css/timer.css        every rule prefixed `tm-`
  static/js/timer.js          the whole app: chain editing, the run engine, Yours and Explore
  static/audio/temple-bell.mp3  the recorded đại hồng chung the default cue plays (94 KB, 10.008 s)
```

**There is no `presets.py`.** Timer used to ship seven built-in chains in code; they were removed
along with the Library tab. See [Yours and Explore](#yours-and-explore).

The CSS and JavaScript URLs carry `?v=<12 hex chars>`, derived in `__init__.py` from the UTF-8
contents of both files after universal-newline normalization (so Windows CRLF and App Service LF
produce the same version). Installed PWAs and the native WKWebView keep persistent WebKit stores
separate from Safari's, so an unversioned `/timer/static/js/timer.js` could remain an old runtime even
after Safari had revalidated its own copy. Any CSS or JavaScript edit now changes both URLs. The
service worker's persistent `proto-boot-v1` cache is matched by the complete URL, so an old
unversioned entry cannot answer the new request. A document already suspended in memory still needs
one navigation or reload; after that, deployments cannot alias a new Timer runtime to its old cached
URL.

Verified by dev-only checks, none of them in `requirements.txt`:

| Tool | Covers | Driver |
| ---- | ------ | ------ |
| `webapp/tools/check_timer_name.py` | the **chain's name**: one box and no second control, it being visibly larger and bolder than the ordinary fields, the placeholder saying what it is in the current language, editing after focus, the edit reaching `localStorage` only when focus leaves, the confirmation appearing only on a real change, Enter committing, the name surviving a reload, and Save committing a pending edit before it reads it | Playwright |
| `webapp/tools/check_timer_intro.py` | the **chain's** introduction: the chain waiting for it, Skip, Reset, a silent engine, no engine at all, and (§8) that neither introduction has a length limit — 5,600 characters typed, reloaded and still 5,600, with no `maxlength` on either box | Playwright |
| `webapp/tools/check_timer_bell.py` | the **timer's** introduction and the **closing sound**: the reading order and rates, the sound landing ten seconds before the end and only once, `none` being silent, a different choice being a different sound, no stacked sounds after a long sleep, Reset silencing it, the choice surviving a reload — and that the temple cue is the **recording** (one buffer source, no oscillators) while a blocked fetch still rings the **synthesised** bell (18 oscillators) with no error | Chrome over the DevTools protocol |
| `webapp/tools/check_timer_voice.py` | the **Azure voice**: the chain gating on the audio, the next sentence prefetched, repeated 502s standing Azure down without retrying every sentence, no engine at all — plus both installed-WebKit callback losses: an Azure clip that loses `ended` still advances once, and a single failed Azure chunk whose device fallback loses `onend` advances on engine-idle within four seconds while timer 1's guidance retries and keeps Azure | Playwright |
| `webapp/tools/check_timer_speed.py` | the **reading-speed control**: both controls present and stopping at the ends of the range, the pace surviving a reload, `speed=` reaching `/api/tts` for introductions and `0` for announcements, the device voice's `rate` dropping, a mid-reading nudge NOT rewriting what the chain is saved as, and a fresh run starting at the chain's configured pace | Playwright |
| `webapp/tools/check_timer_ios_audio.py` | the **installed iOS paths**: content-addressed CSS/JS bypassing a stale unversioned service-worker entry; the `playback` session claimed on Start; a real interruption falling back to the device voice; a healthy context staying Azure; resume on return/tap; an interrupted started clip falling back within five seconds; an audibly finished clip advancing as Azure even when installed WebKit omits `ended` and stops its audio clock; and a content-free diagnostic trace spanning Start through first-timer dispatch | Playwright |
| `webapp/tools/check_timer_fullscreen.py` | **full-screen editing** of both introduction boxes: the overlay filling the viewport and covering the pinned chrome, what is typed being saved, Exit and Escape restoring the page, a redraw never stranding the scroll lock, the label following the language, and the safe-area insets | Playwright |
| `webapp/tools/check_timer_translation.py` | loading Vietnamese-authored text while English is selected: the chain introduction, timer labels, timer introductions **and custom closing words** all translate, both when the saved chain carries `language: "vi"` and when a legacy row returns `language: null` with a mixture of empty and Vietnamese-only translation caches; a pending translation debounce from the previous chain cannot relabel the loaded closing | Playwright |
| `webapp/tools/check_timer_sort.py` | **Explore's ordering**: Latest by default, an unknown sort falling back to it, Popular ordered by load count, a load counted through the endpoint, loads surviving an overwrite and cleared by a delete | the Flask test client and a real database |
| `webapp/tools/check_timer_closing.py` | the **closing words**: one box and none of the old chooser's controls, the default wording following the interface language, typed Vietnamese translating to English with both variants cached, surviving a reload, the line shown on the run head **and spoken** at the reading pace, an empty box staying empty, and an ending arranged by the **old** page being carried into the box | Chrome over the DevTools protocol |
| `webapp/tools/check_timer_closing_store.py` | the closing words **through the database**: absent vs empty, an unknown id dropped rather than defaulted, custom `{vi,en}` caches cleaned and retained, the order and ceilings surviving, and the `closing` column being added to an already-deployed table | `store.py` and a real database |
| `webapp/tools/check_timer_favourites.py` | **favourites through the database**: a star being per reader and not leaking between them, a signed-out visitor still getting Explore, your own chain kept out of your own favourites, starring twice storing one star, un-starring what was never starred not being an error, starring a chain that does not exist, and a deleted chain taking everybody's stars with it | `store.py` and a real database |
| `webapp/tools/check_timer_stars.py` | the **star on the page**: where it is offered, starring not asking, un-starring asking **and a dismissed confirm sending nothing**, confirming clearing it from both lists at once, the empty state naming where the star is, and no stars at all when signed out | Playwright |
| `webapp/tools/check_timer_share.py` | **sharing, and read-only**: the QR code decoded back to exactly the link it is shown with, its quiet zone and the three finder patterns, the page and the server agreeing on the `?chain=` parameter, a chain read by id, a 404 for one that has gone, Explore not being shadowed by the new route — then in a real browser: a shared link opening read-only with the banner, every box read-only and drawn as text, the dials, Add and Save gone, typing changing nothing, "make a copy" restoring all of it, the QR dialog drawing an image the browser really decoded, and Escape closing it | `zxing-cpp` + the Flask test client + Playwright |
| `webapp/tools/check_timer_savebar.py` | the **pinned action bar**: Save inside it and to the right of Add, the two sharing one row, the bar staying one row and neither label clipping at 320px in both languages, Save on screen with no scrolling and still there — unmoved — at the foot of a twelve-timer chain, nothing trapped underneath it, and the status line living in the bar, collapsing when empty, opening above the row without moving the buttons | Playwright |

**The two browser checks above `check_timer_voice.py` force `voice: false` on `/timer/config`**, by
routing the response (Playwright) or wrapping `fetch` (CDP). That is not a fiction invented for
them: it is what the app really does wherever Speech is unconfigured, and the device voice they were
written to pin down is now the *fallback*. Without it their `speechSynthesis` stubs would never be
reached and every utterance assertion would quietly become a no-op — a passing suite that tests
nothing.

Registered in `webapp/app.py` (`app.register_blueprint(timer_bp)`), listed in `webapp/registry.py`
as a `SubApp` owned by `lequocan2001@gmail.com`, and given the PWA initials `TM` in `webapp/pwa.py`
with the accent `#0e7490`.

---

## Architecture, and why it is shaped this way

**The countdown is entirely client-side.** A chain of timers needs no server to tick, and putting
the clock on the server would make every step boundary depend on a round trip. So `timer.js` owns
the whole run, and the server stores chains explicitly saved by the user or automatically saved after
an edit. That is also what makes the two capabilities degrade cleanly — with no database and no
sign-in the app still runs timers perfectly.

**A chain is a flat list of steps**, `{label, seconds, intro, sound, translations}`. `translations`
holds optional per-field Vietnamese/English values so switching language does not overwrite the
author's text; the series name is separate and is never translated. Interval training (Tabata,
HIIT, Pomodoro) is built as that flat list rather than modelled as a loop, because the flat list is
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

### Installed introduction diagnostics

The iPhone defect reproduced in standalone PWA and native WKWebView but not Safari, and neither
Chromium nor code inspection can expose which WebKit callback disappears on the real device.
`timer.js` therefore emits a bounded operational trace **only** when
`navigator.standalone`/`display-mode: standalone` identifies a PWA or the native
`timerNative` message handler identifies the shell. An ordinary browser sends nothing.

One chain introduction gets an opaque random `trace`, monotonically increasing `seq`, and at most
`INTRO_DIAGNOSTIC_MAX_EVENTS` (48) points. The first 40 slots cover run/session/chunk start, Azure
buffer and context readiness, source start, non-running audio-context transitions, Azure completion
or fallback reason, device fallback start/end and chunk advance. Eight slots are reserved for
session finish/cancel, the intro callback's serial guard, skip/reset/no-engine outcomes,
`chain_started`, and `first_timer_dispatched`, so a long healthy introduction cannot consume the
budget immediately before its decisive handoff. Every point also carries elapsed milliseconds, the
content-addressed asset version, runtime category, visibility, run status/serial/index and
AudioContext state. Sequence—not database arrival order—is authoritative because the requests are
fire-and-forget and may arrive out of order.

**No content, device identifier or signed-in user key leaves the page.** Introduction text and timer
labels are represented only by character/chunk counts. `diagnostics.py` accepts a fixed stage/reason
vocabulary and bounded scalar fields; extra keys are discarded, and it explicitly records the row
anonymously even when the shared session cookie identifies a signed-in user. The endpoint queues one
`home_events` row named `timer.intro_trace` through the platform telemetry writer and never waits for
the database. The opaque trace exists only to join one run's rows and cannot identify a device or
survive into the next run.

#### One step, one deadline — and a latch for the sound

`advanceOnce()` crosses exactly one step boundary: to the next timer, or to `done` for the last one.
`tick()` calls it until the deadline is in the future again.

**The closing sound is not a phase.** It used to be: `run.phase` was `"step"` or `"bell"`, the bell
was a ten-second span with a deadline of its own, and the next timer did not start until it had rung
out. That made the bell an **item in the chain** — the run head announced it, the timer that had just
ended went grey while it played, and the chain total had to carry a second number for it. What was
wanted was a sound the timer makes as it runs out, so the phase is gone and the sound is played
*inside* the timer it belongs to, `CUE_SECONDS` = **10** seconds before its deadline. A chain now
takes exactly as long as its timers add up to.

`run.cued` is the latch that makes it happen once. The display repaints five times a second, so
"is there under ten seconds left" is true for fifty consecutive frames; `maybeCue()` therefore tests
the latch first, sets it, and plays. **`advanceOnce()` resets the latch when it moves to a new
timer** — that placement is what makes a chain of ten timers sound ten times while a chain walked
through in one throttled tick sounds *at most once*: the steps the loop skipped never have their
latch tested, because `maybeCue()` runs after the loop, on the step it landed in.

**`advanceOnce()` is deliberately silent** — it returns which boundary it crossed and makes no sound.
`tick()` then announces, or cues, for the step it *landed* on. That is the whole reason the split
exists: a tab throttled through four steps fires four transitions, and only the last one is real.

A timer **shorter than ten seconds** never has ten seconds left, so it cues at its start rather than
not at all — "as it runs out" is the promise, and for a five-second timer the whole of it is running
out. `beginChain()` calls `maybeCue()` directly for the same reason, so a short *first* timer does
not wait up to 200 ms for the next repaint.

A zero-second step cannot spin the `while` loop: each pass increments `run.index`, so it walks to
the end of the chain rather than round in circles.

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
* `.tm-addbar` is **fixed to the bottom of the screen**, as the app was asked for. It holds the two
  actions performed on a chain while it is being built — **`＋ Thêm hẹn giờ` on the left and
  `Lưu chuỗi` on the right**, two equal halves of one row — plus the save status line above them.
  `.tm` reserves `7rem + var(--safe-bottom)` of bottom padding so the last timer is never trapped
  under it, and the bar itself carries `--safe-bottom` so it clears the home indicator.
* Countdowns and dial values use `font-variant-numeric: tabular-nums`; without it the clock jitters
  as digit widths change, which is the most noticeable flaw a clock built from a proportional font
  can have.
* **The last ten seconds of a timer are marked**: `.tm-run` carries `is-closing` from the moment the
  timer enters that window — the moment its sound plays, when it has one — and the clock and the
  progress bar turn the accent colour. A timer with the sound set to `none` still gets the marker,
  because it is the same fact said again for anyone with the volume down. It is a colour change
  rather than a flash or a pulse: this is watched from a mat with eyes half shut. The run head keeps
  saying *"Bước n/N · {timer}"* throughout, because the timer really is still running.
* The chain total is **one** number, the timers' own total. It named two while the bell was a phase
  of its own and a thirty-step chain was five minutes longer than the sum of its timers; now it is
  not, and a second number would be a lie.
* **The chain panel is ordered by what a chain *is*, then what it *says*, then what it *does*:**
  `.tm-name` (the name box) → `.tm-intro` → the timer list → `.tm-closing`. The name sits above the
  introduction because it identifies the chain, whereas the introduction is only the first thing it
  says; both are filled in before a single timer is added. `.tm-name` carries **no border and no
  background** — it is one input, and a card drawn around a single bordered box is only a second
  frame — while `.tm-intro` stays a card, because it is a heading, a hint, a box and a toggle.
* **Saving is pinned beside Add, not parked at the foot of the panel.** `#tm-save` is a
  `tm-btn-primary` — the same `--accent` red and white label as Start — and it now lives **inside
  `.tm-addbar`, to the right of `#tm-add`**, sharing that row as an equal half.

  It used to close the chain panel, below the timer list and the closing words, on the reasoning
  that "saving is the last thing that happens". That is true of the *order* and false of the
  *reach*: on any chain long enough to be worth saving the button was below the fold, so finishing
  meant scrolling the whole chain back down to find it, and the two things done to a chain being
  built — add another timer, save it — were at opposite ends of the page. They are the same kind of
  action, so they share the one bar that never moves.

  Three properties of the bar are load-bearing and are checked by `check_timer_savebar.py`:

  * **One row.** `flex: 1 1 0` on both buttons, with `padding-inline` and a `font-size` step at
    ≤380px, because `＋ Thêm hẹn giờ` is fourteen characters and half of a 320px row is not enough
    for it at the shared button size. A wrapped label makes a *fixed* bar taller, which moves the
    thing it was pinned to keep still.
  * **The status line came with it.** `#tm-save-note` is the only thing that says *Đã lưu*, *Hãy
    đăng nhập* or why a save was refused; left where the button used to be it would have been a
    reply that needs scrolling to read, which reads as no reply at all. It sits **above** the row
    inside the bar, and `:empty { display: none }` keeps the bar one row tall the rest of the time.
  * **The row does not move when the note appears.** The bar is anchored by its bottom edge, so a
    message grows it upwards. A button that jumps out from under the finger that just pressed it is
    a misfire waiting to happen — on the retry the user makes because they think they missed.

  The reserved padding under the bar (`7rem`) is sized for the bar **with** its status line, not
  without: reserving for the short state traps the foot of the chain precisely when a message is on
  screen saying something is wrong with it.

  A borrowed chain hides the whole bar (`.tm.is-readonly .tm-addbar`), which now takes Save with it
  — there is nothing to add to and nothing to save while the chain is not yours, and the copy button
  in the banner is the only way forward.
* Each timer's card carries its **closing sound** on one row between the total and the introduction:
  a `<select>` and a `▶` preview button. It is one line, so it goes above the introduction, which is
  the only field in a card that can run to several lines.
* **Both introduction boxes share their label's row with a full-screen toggle**, so the control costs
  no vertical space in a card that is already several controls tall. See
  [Writing either introduction full screen](#writing-either-introduction-full-screen); the overlay it
  opens is the only surface in this app that escapes `.shell`, so it is also the only one that has to
  apply the safe-area insets itself.
* Every text input is **≥16 px**, or iOS zooms the page on focus regardless of the platform-wide
  viewport lock.
* **The closing words sit below the chain**, mirroring the introduction above it: the order on
  screen is the order in time. It is the same box as either introduction — a `.tm-input.tm-textarea`
  in a bordered card — so the three of them read as one family. The card used to carry a chip row, an
  arranged list and its `↑` / `↓` / `✕` buttons; all of it is gone, and so are its rules.
* **A finished run head shows the closing line**, which is several sentences rather than a status, so
  `.tm-run.is-done .tm-now-label` is given a larger size and line height and is allowed to wrap. It
  is clipped nowhere: being read is the whole point of it.

### The chain's name is one box, and it saves itself

The top of the chain panel is a **single text box** — `#tm-save-name` — and nothing else. It used to
be a bordered card holding a heading (*Tên chuỗi / Chain name*), a labelled **Tên / Name** field and
a second **Mục đích / Purpose** field with a suggestion list. Three controls asked what is really one
question, and the heading and the label said the same word twice.

* **Empty, it says what it is.** The placeholder *and* the `aria-label` are both `name.heading` —
  *Tên chuỗi* / **Chain name** — so the box is self-labelling and the label can never drift out of
  step with the heading above it, because there is no longer a heading above it. Both follow a
  language switch, through `data-i18n-placeholder` and `data-i18n-aria`.
* **Focus it and type; leave it and it is saved.** `blur` runs `commitName()`, which trims what is
  there, writes it back into the box so the user sees exactly what was stored, persists it to
  `localStorage["timer-name"]`, and writes *Đã lưu tên. / Name saved.* into `#tm-name-note`.
* **The confirmation only appears on a real change.** `commitName` compares against `committedName`,
  the last value it committed — **not** against the box's own value a moment earlier, which by then
  it has already decided and which can therefore only ever answer "unchanged". Focusing the box
  clears the note again, so the line is never stale.
* **Enter is the same door.** It `preventDefault`s and calls `blur()` rather than committing in
  place, because a phone's "done" key *is* a blur and the two must not behave differently.
* **Saving the chain commits first.** `saveChain()` calls `commitName()` before it reads the name:
  the save button is a click, so the box may still hold focus and an uncommitted edit, and writing a
  name to the database that differs from the one on screen is the one failure here that is worse
  than losing it.
* **Hiding the page persists too.** A tab closed or a phone locked with the box still focused may
  never fire `blur`, so `pagehide` and a `hidden` `visibilitychange` both call `persistName()`. That
  is the exact case the box exists to survive.

**Why blur is "save" at all:** there is no rename endpoint. A chain reaches the database through
`POST /timer/api/chains` when the save button is pressed, and until then the browser copy *is* the
name — kept beside the working chain and its introduction, for the same reason those are.

### Text edits save the latest chain and voice

Every editable textbox persists its current value to `localStorage` immediately. When the editor has a
name, at least one positive-duration timer, an authenticated user and a working database, the same
edit schedules a server upsert after **700 ms** without further typing. The debounce turns a sentence
into one request rather than one request per keystroke; edits made while a request is in flight are
queued and saved after it finishes. Unsigned, unnamed, borrowed or database-less drafts remain local
and keep the existing Save/sign-in flow.

The chain introduction, each timer introduction and the closing words also call `prefetchEditedVoice`
with the current text when the audio context and Azure voice are available. The voice URL includes
the exact text, language, style and speed, so a new edit gets a distinct cache entry and the next
reading cannot reuse audio for an older sentence. Server voice failures still use the existing
device-voice fallback.

#### It is the loudest thing on the panel, and that took a specificity fix

The name is what the chain *is*, so it is set at **1.45 rem and bold** — a step and a half above the
1 rem `.tm-input` gives every other field, and bold where none of them are. Without that it read as
the first of a column of identical boxes rather than as the title of the thing being built. The
placeholder is stepped back down to 1.05 rem and normal weight: at the box's own weight an empty box
looks like a filled-in name. The same treatment reaches `.tm-card h3`, which is the same name again
in Yours and Explore, and which was previously barely a step above the `5 bước · 12:00` line under
it.

**The rule is written `.tm-name .tm-name-input`, and that is not decoration.** `.tm-input` is
declared *later* in `timer.css` with `font-size: 1rem`, and one class does not beat one class — so
the plain `.tm-name-input { font-size: 1.1rem }` that lived here before never applied to anything,
and the box had been rendering at 1 rem for its whole life with a declaration in the stylesheet
saying otherwise. That is the kind of thing no page shows you, so `check_timer_name.py` now measures
the box **against the field below it** and against `fontWeight`, rather than trusting that a
declaration means a pixel.

**The name box stays the largest thing anyone taps here**, which also keeps it well clear of the
16 px floor below which iOS zooms the page on focus — see `AGENTS.md`.

**The purpose box is gone, and the value is not.** Nothing collects a purpose any more, but a chain
loaded from Explore or Yours keeps the one it was filed under in `loadedPurpose`, and saving sends
it — a copy that quietly dropped it would empty the Explore filter one save at a time. It is held in
memory only and never persisted: a value nobody can see or edit must not outlive the chain it came
from.

### Sound and screen

**Ten seconds before a timer runs out it plays a sound**, so someone on a mat with their eyes shut
knows to start finishing. The sound is **per timer and optional**, and there are several to choose
from — one fixed sound is either right for what you are doing or an irritation for a whole session:

| id | Vietnamese | English | What it is |
| -- | ---------- | ------- | ---------- |
| `none` | Không có | None | Silence, and **no vibration either** |
| `temple` | Chuông chùa | Temple bell | The default, and the one sound that is a **recording**: a ten-second **đại hồng chung** supplied by the app's owner. Its decay ends on the finish |
| `bowl` | Chuông xoay | Singing bowl | 320 Hz, nine seconds, near-harmonic, slow swell, almost no strike |
| `handbell` | Chuông nhỏ | Small bell | 660 Hz, three seconds. The one for a timer a ten-second tail would outlast |
| `chime` | Chuông gió | Wind chime | Four tubes struck in turn over 1.3 s, pentatonic so no two clash |
| `beep` | Tiếng bíp | Beeps | Three plain 880 Hz tones. For a kitchen, where a bell reads as decoration |

The choice lives on the step (`step.sound`), so it is saved with the chain, restored from
`localStorage`, and carried through the API. `soundId()` answers `temple` for anything it does not
recognise — including a step that has no `sound` at all, which is every chain saved before this
existed, and the temple bell is exactly what those chains used to play.

The picker sits on the timer's card with a **`▶` preview**, and changing it plays the new choice
immediately. That is not only for choosing: a click is the gesture a browser needs before it will
let a page make any noise, so previewing usually unlocks the `AudioContext` before Start is pressed.

The `AudioContext` is otherwise created on the **Start click**, never at load: a browser will not let
a page make noise before a gesture, and a context built at load time stays `suspended`, giving a
chain that runs in complete silence. It is also re-checked whenever the page becomes visible again
and on any tap while a chain is speaking, because iOS *interrupts* the context rather than merely
suspending it — see [On an iPhone, "play it" is not enough](#on-an-iphone-play-it-is-not-enough--and-this-is-what-made-the-app-silent-there).
A screen wake lock is requested while running and released on pause, finish or reset.

**The same intent is also sent to a native shell when one is hosting the page.**
`acquireWakeLock`/`releaseWakeLock` post `{type: "wakeLock", on}` to the
`window.webkit.messageHandlers.timerNative` handler if it exists. This is not a duplicate of the
Web API — it is the only thing that works inside the iOS app, where the Screen Wake Lock API is not
available at all and `navigator.wakeLock` is `undefined`, so the branch above returns immediately and
the screen would sleep part-way through a countdown. The shell holds `isIdleTimerDisabled` instead.
The handler is absent in every browser, so the call is a no-op on the web and the page never depends
on a shell being there. See [`mobileapp/timer`](../../mobileapp/timer).

`navigator.vibrate` is fired alongside each sound, with its own pattern — and **not at all** for
`none`, because a "silent" timer that buzzes is not silent.

#### One of them is a recording; the other five are synthesised

**The temple bell plays `static/audio/temple-bell.mp3`.** Every other voice is built in Web Audio.
That split is not an inconsistency — it is what each case is actually worth:

| | The recording | The synthesis |
| - | ------------- | ------------- |
| What it is | 94 KB, 10.008 s, stereo 48 kHz, peak 0.48, struck 200 ms in | a partial series rendered on the fly, nothing to fetch |
| Why | it is the sound that was asked for, and no model of a bell is the bell | five more recordings would be the best part of a megabyte for sounds nobody asked to be exact |

`SAMPLES` in `timer.js` names the recorded voices — today, one — as `{url, gain}`. `playSound()`
tries `playSample()` first and falls straight through to the synthesised voice when there is nothing
decoded to play, so the two paths differ only in what they build:

| | Oscillators | Buffer sources |
| - | ----------- | -------------- |
| the recording | 0 | 1 |
| the synthesised temple bell | 18 | 1 (the strike transient) |

That is exactly how `check_timer_bell.py` tells them apart from outside the page, and why it also
counts `stop()` on a **buffer source** — otherwise "Reset silences a sound that is still ringing"
would keep passing while meaning nothing.

##### Three measured facts are why the swap costs nothing

* **10.008 s long** — the cue's lead time to within 8 ms, so the tail still lands on the finish,
  which is the property the synthesised voice's per-partial decay shares were built to produce. The
  strike is 200 ms into the file and nothing is trimmed: clipping the onset of a struck bell is
  audible, and 200 ms of lead is not.
* **Peak 0.48**, so it is played at `gain: 1.5` — about the ceiling a synthesised strike reaches,
  rather than being the one sound anybody has to change the volume for. Per-second RMS falls
  0.075 → 0.008, i.e. it is still audible at the finish, which is the whole point of a ten-second
  cue.
* **94 KB.** The argument for synthesising was never about one file.

##### Getting it there in time, and what happens when it is not

The cue can fire **immediately** — a five-second timer is already inside the ten-second lead when it
starts — so the recording cannot be fetched at the moment it is needed. Three things carry it:

1. **Fetched once the page has settled** (`load`, then `requestIdleCallback`). Deliberately not
   inline at load: the chain, the config and the saved lists are what the screen is waiting on.
2. **Decoded on the first gesture**, from `ensureAudio()` — which is also where an iOS interruption
   is recovered, so a context that comes back gets the bell back with it. `decodeAudioData`
   *detaches* the buffer it is handed, so it is given a copy; otherwise one failed decode would lose
   the recording for the rest of the session.
3. **Kept by the service worker.** `/timer/static/**` is left to the network by design so app code
   is never a version behind — right for code, wrong for a bell. The URLs are posted to the worker
   as `{type: "cache-boot-assets"}` **from `SAMPLES` itself**, so what is cached cannot drift from
   what is played.

**The synthesised temple voice is kept, not replaced**, and it is what rings when none of that
worked: a page opened offline before the worker had it, a fetch still in flight, a browser that will
not decode mp3. A cue that is a slightly different bell is still a cue; a cue that is silence is the
feature gone, and this is a sound someone lying on a mat with their eyes shut is relying on.
`check_timer_bell.py` §16 blocks the fetch and proves the fallback still rings, with no error.

#### The synthesised voices

A struck bronze bell is a set of **inharmonic** partials over a long decay, so each voice is built
as one: a fundamental, a list of `{ratio, gain, decay}` partials, an attack, and a short filtered
noise burst for the strike. `strikeVoice()` builds one strike; `playSound()` schedules the voice's
`strikes` (one for a bell, four for the chime, three for the beeps) into a shared master gain.

Four details are load-bearing, and each is a way the same ten seconds can sound wrong:

* **Two oscillators per partial, a fraction of a hertz apart.** Real bells beat slowly as their modes drift
  against each other; one oscillator per partial is a synthesiser holding a chord. The gap is
  **per partial** (`beat`, default 0.6 Hz), because on a bell this size the hum warbles about once a
  second while the bright partials are a rough cluster — one rate for both is neither. The pair is
  **72/28, not even**: two equal sines cancel completely at every null, which on a partial that ends
  up ringing alone is a bell that stops and restarts.
* **The strike transient.** Without it a bell fades in rather than being hit, which is the
  difference between a bell and a drone. A bowl is *rubbed* and a beep is not struck at all, so both
  ask for almost none of it — that, plus the 350 ms attack, is what makes the bowl a bowl. Its
  length and bandwidth are per voice too (`strikeSeconds`, `strikeQ`): a temple bell's clang is
  broad and lasts half a second, a handbell's is a tick.
* **A single sine with a slow release is not a bell at all** — that was the first thing tried.
* **Each partial gets its own share of the total decay**, so the bright ones fall away first and the
  low hum is what rings on. A partial may also take its own `attack`, and **the attack is spent out
  of that share rather than added to it** — so a voice still lasts exactly `seconds` however slowly
  its partials come in, and the temple bell's tail still lands on the finish rather than a sixth of
  a second past it. It may also take an **`end`**, the level its decay ramp finishes on: an
  exponential ramp is a straight line in decibels, so the endpoint is what sets the rate, and the
  fixed `0.0001` every partial used to ramp to spends 64 dB — a bell nobody can hear for the last
  third of its life.

They are synthesised rather than shipped as audio files because five more ten-second recordings
would be close to a megabyte fetched over the network at exactly the moment the app must not be
waiting for anything. One 94 KB file, warmed while the page is idle and kept by the service worker,
is a different proposition — see above.

##### The temple bell used to be modelled on the recording; now it *is* the recording

The bell was asked for by name: **Âm Thanh 1 Tiếng Chuông Chùa (Nhịp Nhanh – 10 Giây)**, one strike
of a Vietnamese **đại hồng chung** lasting ten seconds — which is exactly the shape of this cue, and
the reason the default sound is ten seconds long.

For a while the app could only *approximate* it. The reference was a third party's upload on
YouTube, and extracting audio from it would have been an infringement whatever it improved, so the
synthesised voice below was tuned against what it sounds like — which costs nothing and is not
anyone's property.

**The app's owner has since supplied the recording as a file**, through MasterBuilder, asking for it
to be used, and `static/audio/temple-bell.mp3` is that upload byte for byte. The provenance of the
asset is therefore the owner's, not this app's — and that is worth writing down rather than assuming,
because the file arrived carrying the same title as the video the voice was modelled on. **If it
turns out not to be licensed for redistribution, delete the mp3 and nothing else breaks**: the
synthesised voice below is still in the code, still tested, and becomes the cue again the moment the
file is not there. That is the property to preserve if this section is ever revisited.

The tuning table is kept because the fallback is still what it describes:

| Heard in the reference | What it is in the synthesised voice |
| ---------------------- | ----------------------------------- |
| A note far lower than a hand bell, and one that keeps ringing on its own after the clang | Hum at **0.5 × 196 = 98 Hz**, the loudest partial and the only one given the whole ten seconds; the prime is down to 7.2 s and everything above it under 4.2 s |
| Bright for an instant, dark for the rest | Four upper inharmonic partials (2.55–6.20) at low gain, all gone inside 1.5 s |
| The bell *blooms* — the low note swells in the moment after the hit rather than with it | Per-partial `attack`: 50 ms on the hum, 25 ms on the prime, 10–15 ms above, against 8 ms for the strike |
| A slow warble under a sustained note | `beat` 0.9 Hz on the hum, widening to 6 Hz on the top partial |
| A broad bronze clang rather than a click | `strikeSeconds` 0.6 with `strikeQ` 0.5, centred at 3.6 × the fundamental |
| Still ringing when the timer runs out | `end` — the floor each ringing partial decays *to* (see above), which is what makes the last four seconds audible at all |

The earlier voice was a 220 Hz bell with a 7-partial series, a 12 ms attack on everything and a
250 ms strike — a good small bell, and audibly a *small* one. Measured against it, the new tail is
5–20× louder from four seconds on, and the strike is still the loudest moment of the ten seconds.
**If the fallback is ever re-tuned again, tune it against the recording by ear and change
`check_timer_bell.py`'s `TEMPLE_OSCILLATORS` with it** (two oscillators per partial, so nine
partials is 18): that count is what §16 uses to prove the fallback rang rather than the recording,
and a partial added without it turns a passing test into a failing one for no reason anybody will
remember.

##### Two things about the envelope that were wrong for every voice, not just this one

Both were found by rendering the voices offline and measuring them, and both had been inaudible
problems hiding behind a bell that was simply short:

* **An exponential ramp is a straight line in decibels, so its *endpoint* sets the decay rate.**
  Every partial used to ramp to a fixed `0.0001` — from a peak of 0.17 that is 64 dB spent over ten
  seconds, so the bell was 40 dB down by six and inaudible well before the finish. A partial that is
  meant to ring on now names its own `end` floor, and the "ten-second bell" is one for the first
  time. It is clamped below the peak, because a floor above it would invert the ramp into a swell.
* **Two equal sines a beat apart cancel completely twice per cycle.** For the first seven seconds
  other partials cover the nulls; after that the hum is alone and the bell *stopped and came back*
  about once a second — the quietest 100 ms of the tail measured a twentieth of the loudest. The
  pair is now split **72/28**, which leaves a warble about 7 dB deep with a floor under it. Real
  modes are never evenly matched either.

`stopSound()` ramps the whole voice down over 180 ms and stops its nodes, and is called by **pause**
and **reset**: a ten-second tail that outlives the run it belongs to is the one way this could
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
  `vi → vi-VN` and `en → en-US`, and the same code selects the Azure voice server-side.
* **The voice is Azure AI Speech, synthesised on the server.** See
  [The voice is Azure's, not the device's](#the-voice-is-azures-not-the-devices) — this is the one
  thing about the spoken side that changed, and it changed everything about how it sounds.
* **The device's own voice is the fallback**, per utterance. When it is used, `voiceScore()` ranks
  the candidates for that language and puts a voice whose name contains *Natural*, *Neural*,
  *Premium* or *Enhanced* above even an exact region match, then a non-`localService` voice above a
  device one. A voice is only forced when the engine actually has one for that language; assigning a
  wrong-language voice makes it read Vietnamese with English phonetics, which is worse than letting
  `utterance.lang` steer the default. `getVoices()` is asked for once at load and again on
  `voiceschanged`, because most engines return an empty list until they have loaded.
* **Speaking starts from inside the Start click.** For the device voice that click is what unlocks
  speech on a phone; for the server voice it is `ensureAudio()` at the top of `startRun()` that does
  it, and the first fetch begins in the same tick. Either way every later announcement comes from a
  timer with no gesture behind it and would be blocked had nothing been played first.
* A `cancel()` immediately followed by `speak()` is dropped by Chrome, so when the *device* voice is
  already talking the new utterance is queued **80 ms** later; audio needs no such beat, and is
  superseded by stopping its buffer. The closing sound does **not** stop a reading — it plays
  *inside* the timer, ten seconds before the end, and a timer whose introduction is still being read
  then has not finished with it. A reading is superseded by the **next timer's announcement**, which
  is where it belongs.
* **There are two teardowns, and using the wrong one is silent either way.** A chunked reading on the
  device voice is driven by each utterance's `onend`, and `synth.cancel()` *fires* `onend` on the
  utterance it cancels — so cancelling alone does not stop a reading, it advances it, and the
  abandoned introduction keeps arriving one sentence at a time over whatever replaced it.
  * `abandonIntro()` marks the session cancelled and clears its timeouts, and **leaves the device
    engine talking** — but does stop any Azure buffer, which has no such quirk and which nothing
    later would silence. `announceStart()` calls it, unconditionally, before either branch: the
    cancel then happens inside `say()` / `speakChunks()`, which know to re-queue 80 ms behind it.
    Silencing the engine here instead would make `synth.speaking` read false, that re-queue never
    happen, and the new announcement be the one Chrome drops.
  * `stopIntro()` is that plus `stopSpeech()`, for **pause, reset and skip** — where nothing is
    going to be said next and the reading must simply stop.

  This only became load-bearing when the closing bell stopped being a phase. The bell used to call
  `stopIntro()` at the end of every timer, which ended the reading ten seconds before the next
  announcement, so nothing was ever superseding anything in the same tick.
* Speech is a nicety and never load-bearing: every call is wrapped, and a browser with no
  `speechSynthesis` and no reachable Speech runs exactly as before.

#### The voice is Azure's, not the device's

Timer's announcements and both introductions are synthesised by **Azure AI Speech neural TTS** in
`webapp/timer/voice.py` and played as ordinary audio through the same `AudioContext` the closing
sound uses.
The subscription key never leaves the server — the browser only ever talks to us and receives MP3
bytes — and which Speech resource answers is `speech_pool`'s decision, so an unhealthy primary costs
a moment rather than a silent session.

It used to be the browser's own `speechSynthesis`, and the trade was written down here at the time:
no network, no key, no latency, at the cost of "whatever voice the device happens to have". **That
cost turned out to be the whole feature.** A chain is listened to with the screen face-down, so for
those minutes the voice is the only thing the app is — and on most phones the default is the old
formant synthesiser, which reads a paragraph of Vietnamese in a flat robotic register. An
introduction someone wrote to set the tone of a session was being read by the worst voice on the
device.

**Which voices, and what "the latest model" actually means here.** Measured against the pool, not
assumed:

* The **HD tier** (`en-US-Ava:DragonHDLatestNeural` and its siblings) is **not served by either
  pooled resource**. Both live in `centralus`, and every HD name is refused there with a bare `400` —
  through the Speech resources and through a multi-service AI Foundry resource in the same region.
  The region's voice list returns 556 voices and not one of them is HD.
* So the newest generation actually reachable is **multilingual neural** for English
  (`en-US-AvaMultilingualNeural`) and **native neural** for Vietnamese (`vi-VN-HoaiMyNeural`).
  BookReader measured the multilingual voices at 94% intelligibility on Vietnamese against 93.5% for
  the native ones, so they are the same tier of model; Vietnamese takes the native voice because
  accent is the point of a native voice, not intelligibility.
* Both defaults are overridable by `TIMER_VOICE_VI` / `TIMER_VOICE_EN` **for exactly that reason**:
  the day a pooled resource serves HD, adopting it is a setting rather than a deploy. The page also
  offers a fixed allowlist of standard neural voices per language, including the deep Vietnamese male
  `vi-VN-NamMinhNeural`; a selection is kept in `localStorage["timer-voice-<lang>"]`.

Five details are load-bearing:

* **The fallback is per utterance, not per session.** A reading that starts on Azure and loses the
  network finishes in the device's voice instead of stopping mid-sentence. Speech unconfigured, a
  502 or a dead network must cost the listener the *timbre* of the voice and nothing else — a chain
  that stops talking is a chain someone stops trusting.
* **Two consecutive playback failures stand the server voice down for `VOICE_STANDDOWN_MS` (60 s).**
  One failure is an utterance failure, not proof the service is gone: that line uses the device and
  the next line retries Azure. This distinction is load-bearing at the chain/timer boundary — a
  failed final introduction chunk must not force timer 1's guidance onto the device voice. A second
  consecutive failure is enough evidence of a real outage and prevents adding a bounded-but-real
  fetch to every remaining sentence. Any decoded Azure response clears the failure count, and a
  rejection from a cancelled/superseded reading is ignored so a stale request cannot downgrade the
  run that replaced it.
* **The fetch is bounded** (`VOICE_FETCH_TIMEOUT_MS`, 12 s, via `AbortController`) and the per-chunk
  watchdog is given that bound on top when the server voice is in play, because its silence can be a
  request still in flight rather than an engine that died.
* **An audible Azure clip does not depend only on `BufferSource.onended` or the audio clock.**
  Installed WebKit can play a source to its audible end, omit that callback, and auto-suspend the
  context before `AudioContext.currentTime` reaches the exact decoded duration. `playServerVoice()`
  therefore records a monotonic wall-clock deadline and watches the context's `statechange` events.
  After the duration plus `VOICE_END_GRACE_MS` (750 ms), elapsed time means the line completed as
  Azure unless the context reported a non-running state more than
  `VOICE_INTERRUPTION_EARLY_MS` (150 ms) before the expected end. Only that explicit early
  interruption takes the device fallback. The generic per-chunk watchdog asks the same playback
  record before it may fall back, so a delayed timer cannot misclassify already-finished audio.
* **An audible device fallback does not depend only on `SpeechSynthesisUtterance.onend`.** The two
  production PWA traces from 2026-08-27 both showed the same sequence: Azure completed chunks 1–2,
  chunk 3 got `SpeechCentralUS returned no audio`, device speech audibly completed but emitted no
  `onend`, and the generic watchdog held the chain in `intro` for about 16 seconds. While a device
  utterance is active, `speakChunks()` now polls `speechSynthesis.speaking/pending` every
  `DEVICE_IDLE_POLL_MS` (100 ms) with `setTimeout`; after speech has first been observed busy, two
  consecutive idle observations complete it as `device_idle`. Requiring observed activity and two
  polls prevents an engine that has not started yet from being mistaken for finished. The generic
  per-chunk watchdog remains the hard release if WebKit's state is stuck as well.
* **The next sentence is fetched while the current one plays**, so the gap between them stays the
  breath it is meant to be rather than a round trip. Decoded audio is cached in the page
  (`VOICE_CACHE_MAX`, 60 entries, keyed by request URL) and on the server
  (`voice.CACHE_MAX_ENTRIES`, 300, keyed by voice+style+text), and the response carries
  `Cache-Control: private, max-age=604800`. A chain says the same things on every run, so the second
  run speaks with no network at all.
* **`private`, not `public`.** The audio depends on `TIMER_VOICE_*`, which is not in the URL, so a
  shared cache keyed on the URL alone would keep serving the old voice for a week after an operator
  changed it.

The two paces are the same instruction in each engine's units: the device voice reads an
introduction at `INTRO_RATE` (0.78) and the server voice at SSML `rate="-12%"`. A neural voice does
not need slowing as far to stay clear, and below about -20% it drags rather than enunciates. Both
are then scaled by whatever the reader has set the **reading speed** to — see that section; the two
numbers here are step 0, the pace the app reads at when nobody has touched it.

The first call of a process is the slow one — measured **2.0 s**, including failing over from the
primary Speech resource, then **1.2 s** warm and **0.25 s** from the cache. So the very first
announcement a listener ever hears arrives about a second later than a device voice would have. That
is the whole cost, it is paid once, and it buys a voice people will listen to for twenty minutes.

#### On an iPhone, "play it" is not enough — and this is what made the app silent there

Moving the voice onto the `AudioContext` bought the good timbre and, on iOS only, cost the whole
feature a second time. The app was reported as **completely silent on iPhone while the same chain on
Android was fine**, and the reason is that on iOS a sound is not just a sound, it belongs to an
**audio session** — a concept Android has no equivalent of, which is why nothing about the change
looked wrong on the platform it was developed on.

Two of that session's behaviours were biting at once:

1. **The Ring/Silent switch mutes Web Audio.** WebKit gives a page that only uses the Web Audio API
   the *ambient* session, and ambient audio is **silenced by the hardware switch**. A media element
   is not — which is exactly why BookReader, which narrates through an `<audio>` element, was never
   affected, and why Timer only lost its voice when announcements moved off `speechSynthesis` (also
   unaffected) and onto a buffer source. **A phone kept on silent is the normal state of a phone**,
   so this was not an edge case: it was every announcement of every run, for every user who had not
   flipped the switch.
2. **The session is interrupted, not merely suspended.** Locking the screen, a call arriving or
   another app taking the session **stops the context, and it does not come back on its own**. This
   app is used with the screen face-down on a mat, so that is its *ordinary* path, not a rare one.

The fix is three things in `timer.js`, and all of them live in or beside `ensureAudio()` because
every noise the app makes — the bells as much as the voice — goes through that one function:

* **`navigator.audioSession.type = "playback"`** (`claimPlaybackSession()`), claimed before the
  context is created and again on every resume, because an interruption can hand the session back
  as ambient. `playback` is the **only** type that ignores the switch — `ambient`, `transient` and
  `transient-solo` all respect it — and it is the honest description rather than merely the
  effective one: a timer whose entire purpose is to be heard is playback, the same way an alarm is.
  It does mean the chain **interrupts** music the listener had playing, which is the correct trade
  for a voice they pressed Start to hear. Safari 16.4+; see the gap below.
* **Resume on the way back in.** `ensureAudio()` now tests `state !== "running"` rather than
  `state === "suspended"` — `interrupted` is iOS's own state and is **not in the specification**, so
  the old test silently skipped the one case it was there for — and it is called again on
  `visibilitychange` and on any `pointerdown` while a chain is speaking. A tap is the one thing an
  iPhone always accepts as permission to restart audio, and someone who cannot hear their chain
  taps the screen.
* **Never hand a line to a context that cannot play it.** `audioRunning()` resolves true only when
  the context is really running, and `playServerVoice()` checks it *late* — after the audio is
  fetched, immediately before starting the source — then falls back to the device voice if it is
  not. On iOS the device voice is on the media session rather than the muted one, so it is heard
  where a buffer would not be.
* **Do not equate a missing `onended` or stopped audio clock with failed playback.** Once a source
  has started, `playServerVoice()` schedules a duration-based wall-clock check and separately
  records any context transition that happened meaningfully before the expected end. Elapsed
  duration with no early interruption is proof the Azure line completed even if installed WebKit
  lost the callback and auto-suspended its clock; an early `suspended`/`interrupted` event takes the
  bounded device fallback. This distinction prevents an audibly completed chain introduction from
  being repeated in the device voice and leaves timer 1 on the selected Azure voice.

That last point is the one worth keeping if the others are ever revisited. **A `BufferSource`
started on a stopped context throws nothing, plays nothing, and never fires `onended` either**, so
the failure is invisible from inside the page: even the per-chunk watchdog learns nothing, because
from its point of view a line that was never heard and a line that played perfectly look identical.
That is what turned a wrong audio session into *silence with no fallback* rather than a worse voice.
The fallback deliberately **does not** set `serverVoiceFailedAt`: a stopped context is not Azure's
failure, so the next line tries the good voice again rather than standing it down for a minute.

`onFail` is made once-only (`fallBack()`) because both the fetch failure and the stopped-context
path can reach it, and calling it twice would speak the same line twice.

`webapp/tools/check_timer_ios_audio.py` holds this down. Run against the unfixed file it fails six
assertions, including the report itself: two announcements started on a stopped context, nothing
spoken by the device, and nobody would have heard either one.

### Reading speed — the +/− control

Every reading in the app runs at a pace the reader can move: the chain's introduction, each timer's
own, and the closing words. There are **two controls, for two different facts**, and keeping them
apart is the whole design.

| | Where | What it does | Saved |
| - | ----- | ------------ | ----- |
| **Setup** (`#tm-speed-setup`) | in the introduction panel, under the box | where **this chain's** readings begin | with the chain (`introSpeed`) and in `localStorage["timer-intro-speed"]` |
| **Run** (`#tm-speed-run`) | on the run head, while a run is under way | the pace of the reading **being heard** | nowhere — it lasts the run |

The run one is on the run head rather than beside each box because that is where the reader is
looking when they decide it is too fast, and because a timer's own introduction is read *while the
chain runs*, so it has nowhere of its own to be adjusted from. One control paces all of them. It is
hidden while the run is idle or done: a control that cannot change anything you are hearing is
noise.

**A nudge during a reading does not rewrite what the chain is saved as**, and `startRun` sets
`runSpeed = chainSpeed` on every run. Collapsing the two is the obvious wrong implementation and it
is wrong in a way nobody would report: speeding one reading up because you are in a hurry this once
would quietly become how that chain sounds forever.

**Five steps, not a slider.** `voice.SPEEDS` — `{-2: 0.8, -1: 0.9, 0: 1.0, 1: 1.15, 2: 1.3}` — and
the stored and transmitted value is the **signed step**, not the factor. Three reasons: the server
is what honours it on the Azure path, so two independent notions of "1.15×" would drift; a chain
saved today still means the same thing if the factors are ever retuned; and a control pressed
mid-session on a phone should be hittable without looking. `/timer/config` publishes the table as
`readingSpeeds`, and the client falls back to a built-in copy of it so the buttons work even when
that call fails — a control that renders but does nothing is worse than a slower voice.

**Both engines, in their own units.** The device voice gets `rate = INTRO_RATE × factor`, floored at
0.5 because most device voices stop enunciating below that and some refuse the utterance outright.
The server voice gets `speed=` on `/timer/api/tts`, and `voice.prosody_rate(style, speed)` composes
it with the base rate into one SSML percentage — composed rather than tabulated, so there is no
table of pairs to keep true by hand, and clamped because Azure answers 400 to a wild one, which
would be silence mid-reading with nothing on screen to explain it.

**Speed is part of the audio cache key**, on the server (`(name, style, speed, text)`) and in the
URL the browser caches by. Leaving it out would serve whichever pace was asked for first and make
the buttons do nothing at all for every line already cached — a bug that looks exactly like the
control not being wired up.

**It applies to introductions, not to announcements.** "Bước một, 1 phút 30 giây bắt đầu" is a cue
to act on rather than prose to listen to, it is two seconds long, and the device path speaks it at
its own rate 1 regardless — so pacing it on the server only would make the two engines disagree
about the one line they both say on every timer.

**The watchdogs move with it, and this is the part that silently breaks.** `speakingBudgetMs` is
divided by the factor in force, because a reading slowed to 0.8× genuinely takes a quarter longer
and every watchdog in `speakChunks` is sized from it. Without that division the per-chunk watchdog
fires while the engine is still mid-sentence, cuts the chunk off and advances — so *slowing the
reading down would make it skip*, in a feature the speed control never appears to touch.

**A change takes effect on the next chunk, not the current one.** The audio for a chunk is already
synthesised at its pace, and restarting the reading would repeat a sentence the listener has just
heard on every press. A chunk is one sentence or about 120 characters, so it arrives within a few
seconds, and the label moves at once — which is what tells them the press registered.

`check_timer_speed.py` guards all of it: the range and its ends, the pace surviving a reload,
`speed=` reaching `/api/tts` for introductions and `0` for announcements, the device rate dropping,
the nudge not rewriting the chain, and a fresh run starting at the chain's configured pace.

---

### Each timer's own introduction

Every timer card carries a free-text **introduction** — what that timer is for, in the user's own
words — read aloud **as that timer starts**, right after the announcement and at `INTRO_RATE`. It has
**no length limit**: no `maxlength` on the box, no `.slice()` on the way in or out, and nothing on
the server that shortens it.

**It used to be capped at 500 characters, and the chain's at 2000.** The reasoning was sound as an
observation — a timer's introduction opens a countdown that is *already running*, so a passage
longer than about a minute would still be being read when the timer it introduces has finished — and
wrong as a rule. How long an introduction should be is the decision of the person writing it, and a
timer long enough to want three paragraphs of guidance is a timer they set. The cap is gone from
both.

**What actually made it a defect was where it was enforced.** There were two ceilings, not one: a
`maxlength` that stopped the keyboard, which is at least visible, and a `.slice()` applied on
*every* read and write of the box — `introText`, `setIntro`, `persistIntro`, `restoreIntro`, the
import path and `clean_intro` on the server. So text that arrived by paste, by import or from a
browser copy written before the cap existed was still on screen when it was typed and shortened the
next time the page merely looked at it. Silent loss, after the fact, of somebody's own words.
`check_timer_intro.py` §8 pins exactly that: it types 5,600 characters, reloads, and asserts all
5,600 came back — the same test reports `2000 of 5600` against the code before this change.

**One bound remains, and it has a different job.** `store.MAX_TEXT_ABSOLUTE` (100,000 characters —
roughly 20,000 words) is a safety valve rather than an editing ceiling, and `POST /timer/api/chains`
**refuses** past it with a `400` naming the field, never trimming to fit. It cannot simply be
dropped: Explore is public and returns up to `MAX_PUBLIC` chains with their introductions in one
payload, so an unbounded row is not only its author's problem, and `steps` is one JSON text column,
so 60 unbounded timer introductions are one row. `/timer/config` publishes it as `maxTextAbsolute`,
and reports `maxIntro` and `maxStepIntro` as **`null`** — a statement that there is no editing
ceiling, rather than a gap.

**The reading watchdog had to move with it, and this is the part that would have quietly re-imposed
the limit.** The whole-reading ceiling is `Math.max(45 s, 3 × the estimate + 20 s)`. The short floor
keeps a lost first audio completion from leaving a short introduction stuck for minutes, while the
estimate still gives genuinely long readings enough time. The per-chunk watchdogs (75 s each, at
about 120 characters a chunk) remain the normal recovery path, so a silent engine still cannot hold
the session.

Nothing else needed raising. The introduction is split into `INTRO_MAX_CHARS` (120) chunks before it
reaches any engine, so `voice.MAX_CHARS` (600) was never a bound on its length, and the `intro`
column is `Text`.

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

Above the chain there is a **textarea for an introduction**, directly below the chain's name card.
Type something into it and pressing Start reads it out loud, slowly, and the first countdown only
begins **once the reading has finished**. Leave it empty and Start behaves exactly as it always did.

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

* **Slower than the step announcements** — `INTRO_RATE = 0.78` for the device voice, SSML
  `rate="-12%"` for Azure's. An introduction is *listened to*, not glanced at. Below about 0.7 most
  device engines slur instead of enunciating, and a neural voice drags below about -20%, so neither
  is turned down further.
* **Sentence by sentence, with a pause between** (`INTRO_GAP_MS` 320 ms, `INTRO_PARAGRAPH_GAP_MS`
  750 ms after a line break). One long utterance is read as a single flat breathless run; separate
  utterances give the engine a real sentence boundary to intone, and the gap is the breath a person
  takes. It is also what makes prefetching possible: the next sentence is synthesised while this one
  plays, so the breath stays a breath rather than becoming a round trip. **There is no gap after the
  final chunk**: completion calls the run handoff synchronously, because a trailing `setTimeout` is
  not a pause between sentences and WKWebView may throttle it at exactly the intro-to-timer boundary.
* **Chunks are capped at `INTRO_MAX_CHARS` (120).** Chrome stops speaking a single utterance after
  roughly 15 seconds and simply fires `onend` early, so long text has to be split regardless; 120
  characters at 0.78 is comfortably inside that. The cap is no longer *needed* for the Azure path —
  audio has no such limit — but the chunking is kept because it is what gives the reading its
  phrasing, and because the fallback still has the bug. Long sentences are broken at a clause
  boundary first, then any word boundary, and only mid-word as a last resort.
* **Nothing may be able to hold the timers back.** Neither ending is guaranteed — `onend` from a
  throttled tab, an engine that drops its queue, a voice that never loads; or, on the Azure path, a
  fetch that never answers — and a chain that never starts is worse than no introduction at all,
  because the user is left on a screen that says it is about to begin. So every chunk carries a
  watchdog (`2.5 ×` its estimated speaking time `+ 4 s`, plus the 12 s fetch bound when the server
  voice is in play, capped at 75 s) and the whole reading carries a ceiling of `3 ×` the estimate
  `+ 20 s`, with a **floor** of 45 seconds. If Azure audio stalls, the same chunk is replayed once
  through the device voice before the reader advances; a late Azure completion remains harmless.
* **The first utterance is still started synchronously inside the Start click** — the gesture that
  unlocks the device voice on a phone, and the same one that resumes the `AudioContext` the server
  voice plays through.
* **A wake lock is held during the reading too**, and re-acquired on `visibilitychange`, so a long
  introduction cannot be cut short by the screen sleeping.
* **The session is cancellable.** Skip and Reset both cancel it *before* starting or stopping the
  run, and each run has a monotonically increasing `serial`. The completion callback re-checks both
  `run.status === "intro"` and the captured serial, so an abandoned reading can never start a
  skipped, reset or replacement run behind the user a few seconds later.

#### Where it is stored

`localStorage["timer-intro"]`, beside the working chain, so it is not retyped after a reload. The
per-language cache in `localStorage["timer-intro-translations"]` stores Vietnamese and English text.
Switching language uses a cached translation when present; otherwise it lazily calls
`POST /timer/api/translate` for every timer label, instruction and custom closing part. On initial load, the saved
translation cache identifies a field's source language; when that cache is absent, the saved chain's
`language` identifies the primary wording instead. Missing fields are translated into the selected
language before the restored chain is displayed. Rows written before `language` existed default to
Vietnamese even when they serialize as `language: null` and carry a mixture of empty and
Vietnamese-only translation caches, matching the app's original single-language content. Editing either language replaces that
entry, invalidates the opposite-language entry, and queues an independent debounced translation per
field so editing a label and its instruction together saves both counterparts. Translation failure
leaves the edited source text visible and the timer usable; the source-language cache is still retained,
so the missing counterpart can be regenerated on a later language switch or reload.

The introduction and cache are also **part of a saved chain** (`intro` and `introTranslations` on
`timer_chains`): a warm-up routine and a meditation want different words said before them, so the
introduction belongs to the chain rather than to the user. Loading a chain replaces both with the
steps; a chain saved without one clears them.

If the browser can reach neither Azure nor a `speechSynthesis` engine, the chain starts immediately
and the page says why (*"Trình duyệt này không đọc được văn bản, nên chuỗi sẽ chạy ngay."*). A
capability may only ever disable itself.

### The closing words

Below the chain there is a **Lời kết thúc / Closing words** card. It is what the chain ends *on*:
when the last timer runs out, what is in it is shown on the run head, in place of the bare *"Đã xong
toàn bộ chuỗi"* status, and read aloud.

**It is one text box**, the same shape as a timer's own *lời hướng dẫn* — type the ending, and that
is the whole of the interaction. It saves itself on every keystroke, like the introduction above it;
there is no button to press.

#### It used to be a chooser, and that is why the storage format looks the way it does

The card previously offered six ready-made lines as chips, an arranged list of what had been chosen
with `↑` / `↓` / `✕` on every row, a separate box and button for a line of your own, a preview and an
empty-state note. Seven controls to say one sentence — and anyone who wanted their own words had to
type them into a box that was already sitting there, which made the chooser a detour around the
answer. The owner asked for the box and nothing else, so the box is all that is left.

**The outer wire format did not change with it.** A chain still stores a *list of parts*:

* `{"id": "custom", "text": "…", "translations": {"vi": "…", "en": "…"}}` — authored words,
  with either or both cached language variants; a legacy custom part may have only `id` and `text`;
* `{"id": "seeYou"}` — a ready-made line, carried by older chains and by an untouched default.

That is what lets this ship without a migration, without a second column, and without a window
during a rollout where two versions of the page disagree about what a chain means.

**Reading an old ending is a real path, not a courtesy.** `partsToText` flattens the stored parts —
resolving each id through the page's string table — and joins them with a **space** into the box.
`check_timer_closing.py` §11 drives exactly that, from a `localStorage` copy written in the old
shape. The structured parts stay in client state while the box is unedited, so phrase ids continue
to follow the interface language and custom parts use their selected-language cache. The first edit
intentionally collapses the displayed sentence into one custom part: from that point it is authored
text and follows the same automatic translation rules as an introduction.

`store.CLOSING_PHRASES` therefore still exists and is still accepted, `clean_closing` still drops an
unknown id rather than substituting one, and `/timer/config` still publishes the list. Nothing writes
new chooser arrangements, but an untouched default retains its ids so it remains localisable.

#### Custom words translate with the rest of a restored chain

On chain load, each custom part is matched against its nested `translations` cache. If there is no
cache — the shape used by every older custom ending — the chain's authored `language` identifies the
source. A missing or null legacy language means Vietnamese, exactly as it does for the introduction
and timer fields. If the selected language is missing, the page calls `POST /timer/api/translate`,
keeps the source visible while it waits, stores the result beside it, then redraws the box and run
head. Ready-made phrase ids use the local string table and never spend a model call.

Typing replaces the part with the current-language text, invalidates the old opposite variant and
debounces regeneration of that variant by 500 ms. A revision token prevents an older response from
overwriting newer typing or a later language switch. A failed translation leaves the source words
visible and cached; switching language or reloading can retry later. Both variants travel inside
`closing`, so reopening the chain does not repeatedly translate the same ending and an older client
can still display the top-level `text`.

#### The default is wording the app wrote, so it follows the language — until it doesn't

An untouched box reads *"Đã xong toàn bộ chuỗi. Bạn đã làm rất tốt."* — the sentence the run head has
always ended on, plus the one that makes a session feel finished rather than merely stopped.

`closingDefaulted` is the only state here that is not the box's value, and it carries two rules:

* **While it is true the box is re-worded by the language buttons.** It is the app's wording, so
  switching to English must switch it, exactly as every other label switches.
* **While it is true nothing is written to `localStorage`.** Storing our own default would freeze it
  into whichever language happened to be on screen the first time the page was opened — and it would
  then never move again, because a stored value is by definition the user's.

The first keystroke sets it false for good, and from that moment the text is treated as authored
content: language buttons select or generate its cached counterpart rather than replacing it with
the app default. Loading a chain sets it from what the chain carries: absent (a chain saved before
the closing words existed) is the default, an explicit list — including an empty one — is not.

#### Absent and empty are different, on both sides

`null`/absent means "this predates the feature" and answers the single line the app always showed;
`[]` means "say nothing at the end", which is a real choice and is honoured. Collapsing the two would
either take the closing line away from every existing chain, or make "nothing" impossible to express.
`store.clean_closing` and the client's `cleanClosing` draw the same distinction and both checks pin
it. An empty box is sent as `[]`, and a **missing** `closing` key is what a client with no closing
words at all looks like.

The server also cleans **what it reads back out of the column**, not only what it is sent: the column
outlives the code, and a phrase retired in a later deployment must not be handed to a client that has
no wording for it.

`MAX_CLOSING_TEXT` is **500**, not the 200 a single chosen sentence used to be. One box now holds the
entire ending, so an old chain with several lines arranged has to flatten into it without losing a
word; 500 is about a minute of speech, which is what an ending is. (It was originally set by
reference to a timer's introduction ceiling; that reference point has gone, since the introductions
are no longer capped, so the number now stands on its own.) `MAX_CLOSING_PARTS` stays at 8 for
reading such a chain back whole.

#### Speaking it

`speakClosing()` runs from the one place a run becomes `done` (`tick()`, on `landed === "done"`), so
there is a single path to get wrong. It reuses the introduction's chunked reader at the same slower
`INTRO_RATE` — these are words to land on, not a cue to act on — which also means a long ending is
read sentence by sentence with a breath between, and inherits every watchdog that reader carries.

One detail that is easy to get wrong: **`abandonIntro()` first, never `stopIntro()`.** The last
timer's own introduction may still be being read, and a chunked reading is ended by marking its
session cancelled rather than by cancelling an utterance. Silencing the engine here would make Chrome
drop the closing line queued behind the cancel — the same trap `announceStart` documents.

The screen and the speech now say the identical string, because there is only one. The old middle-dot
separator is gone with the arranged list, which removes the hazard it existed for — some engines read
`·` out loud as a word. Stored parts are joined with a plain space for the same reason.

With no engine at all the line is still *shown*; nothing else changes. A capability disables only
itself.

#### Where it is stored

`localStorage["timer-closing"]`, beside the working chain and its introduction, and **on the chain**
as `closing` on `timer_chains`. Both, on purpose: the browser copy answers "I set this up and closed
the tab", and the chain copy answers "this chain ends with these words, whoever runs it". Loading a
chain from Yours or Explore adopts its ending along with its steps. A browser copy written by the old
page is flattened into the box on the next load, so an upgrade never silently loses an ending.

### Writing either introduction full screen

Both introduction boxes carry a toggle beside their label — **Toàn màn hình / Full screen** — that
expands *that* box to the whole viewport and turns into **Thoát / Exit**, which puts it back. They
are the two free-text fields in the app — and, since neither is length-limited any more, the two
that can hold a genuinely long passage — while both normally sit in a box two or three lines tall,
which is a poor place to write a paragraph on a phone. Nothing else about either field changes: it
is the same element, the same `input` handler and
the same storage, so what is typed while expanded is saved exactly as it always was.

**It is a CSS overlay, not the Fullscreen API, and that is the load-bearing decision.** The home
launcher frames every app in an iframe, and a framed document may only go fullscreen if the
iframe's `allow` list permits it — `#app-iframe` grants `geolocation`, `screen-wake-lock`,
`microphone`, `autoplay` and `web-share`, and nothing else. `requestFullscreen()` there rejects its
promise and **nothing happens on screen**, so the button would be dead for everyone who opened Timer
from the home page and perfect for anyone who opened `/timer` directly — the worst possible split.
An overlay fills whatever viewport the app was given, which is the frame when framed and the window
when not, and asks no permission at all.

What the implementation has to get right, in `timer.js` and `timer.css`:

* **`z-index: 60`.** The page already positions three things that would otherwise draw over it: the
  sticky run head (`3`), the pinned add bar (`4`) and the shared sign-in pill (`50`, in
  `webapp/static/css/style.css`). The check asserts the textarea is what `elementFromPoint` finds at
  its own centre, rather than trusting the number.
* **`min-height: 0` on the expanded textarea.** A flex item defaults to `min-height: auto`, so
  without it the box's own minimum wins and it refuses to shrink to a short viewport; its normal
  `min-height` would equally stop it growing. `resize` is turned off — a drag handle inside
  something already full screen can only make it worse.
* **`body.tm-fullscreen-open { overflow: hidden }`**, or the page scrolls underneath the overlay and
  the user can drag the editor half off the screen.
* **The safe-area insets.** The platform viewport is `viewport-fit=cover`, so an `inset: 0` surface
  is drawn *under* the Dynamic Island and the home indicator. `.shell` holds ordinary content clear;
  a fixed overlay escapes it and pays that itself, with `calc(0.8rem + var(--safe-top))` and the
  matching bottom. The token, never a bare `env()` — Chromium reports the inset as `0`, so only a
  variable can be overridden and measured by a test.
* **A redraw must not strand the page.** Every card is rebuilt by `renderList()` whenever the
  language changes, a timer is added or removed, or a chain is loaded — which throws away the very
  textarea the overlay is wrapped around. `renderList()` therefore closes an overlay anchored inside
  the list *first*; otherwise `tm-fullscreen-open` outlives the thing it was protecting and the page
  is left scroll-locked with nothing on top of it. That is the one failure here that is worse than
  not having the feature.
* **Escape exits**, because it is what everyone tries first and a full-screen editor with no
  keyboard way out is a trap on a laptop.
* **The labels come from state, not `data-i18n`**, since the text depends on whether the box is
  expanded. `applyStaticI18n()` ends by re-labelling every `.tm-fs-toggle` from its own
  `aria-pressed`, so a language switch relabels an *open* overlay without collapsing it — the
  chain's panel is static markup, so nothing else would ever redraw it.

Focus is deliberate at both ends: expanding focuses the box and puts the caret after what is already
written, and Exit returns focus to the same box rather than dropping it on the document, so the
place someone was editing is never lost.

---

## Routes

All under `/timer`. Everything returns JSON except the page itself.

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/timer` | The page (also `/timer/`, no redirect — `strict_slashes=False`). |
| `GET` | `/timer/config` | Capabilities and the editor's ceilings. |
| `GET` | `/timer/api/tts` | One spoken line as MP3, in the interface language. |
| `POST` | `/timer/api/intro-diagnostics` | One validated, content-free point in an installed introduction trace. |
| `POST` | `/timer/api/translate-intro` | Backward-compatible alias for one text translation. |
| `POST` | `/timer/api/translate` | Translate one chain or timer text between `vi` and `en`, server-side and lazily. |
| `GET` | `/timer/api/chains` | **Yours** — the signed-in user's saved chains, newest first. |
| `GET` | `/timer/api/chains/explore` | **Explore** — every chain in the system, newest or most-used first (`?sort=`). |
| `GET` | `/timer/api/chains/<chain_id>` | One chain by id — what a shared link resolves. No sign-in. |
| `GET` | `/timer/api/chains/<chain_id>/share` | The link to that chain **and** the same link as a QR code. |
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
  "maxIntro": null,           // no editing ceiling on the chain's spoken introduction
  "maxStepIntro": null,       // …nor on each timer's own
  "maxTextAbsolute": 100000,  // the safety valve: a save past this is REFUSED, never trimmed
  "closingPhrases": [         // ids an *older* client's chain may carry; nothing writes them now
    "done", "wellDone", "breathe", "stretch", "gratitude", "seeYou"
  ],
  "maxClosingParts": 8,       // how many such lines one may carry
  "maxClosingText": 500,      // …and how long the closing words box may be
  "voice": true,              // a Speech resource is configured — the page uses the Azure voice
  "translation": true,        // Luna is configured for lazy text translation
  "voiceMaxChars": 600,       // the ceiling /timer/api/tts enforces
  "voiceOptions": {           // fixed choices for the language selector
    "vi": [{"id": "vi-VN-HoaiMyNeural", "label": {"vi": "Hoài My (nữ)", "en": "Hoài My (female)"}},
           {"id": "vi-VN-NamMinhNeural", "label": {"vi": "Nam Minh (nam trầm)", "en": "Nam Minh (deep male)"}}],
    "en": [{"id": "en-US-AvaMultilingualNeural", "label": {"vi": "Ava (nữ)", "en": "Ava (female)"}},
           {"id": "en-US-GuyNeural", "label": {"vi": "Guy (nam trầm)", "en": "Guy (deep male)"}},
           {"id": "en-US-DavisNeural", "label": {"vi": "Davis (nam)", "en": "Davis (male)"}}]
  },
  "voiceDefaults": {"vi": "vi-VN-HoaiMyNeural", "en": "en-US-AvaMultilingualNeural"},
  "readingSpeeds": [          // the +/- control's steps, and what each is shown as
    {"step": -2, "factor": 0.8}, {"step": -1, "factor": 0.9}, {"step": 0, "factor": 1.0},
    {"step": 1, "factor": 1.15}, {"step": 2, "factor": 1.3}
  ],
  "defaultReadingSpeed": 0,
  "voiceResources": [         // per-resource health, so a dead primary is visible
    {"name": "PhuAzureSpeech", "role": "primary", "region": "centralus",
     "healthy": true, "needsAttention": false, "cooldownSeconds": 0, "lastError": null}
  ]
}
```

Always `200`. It carries **no chains** — there are no built-in ones, and both lists are fetched
separately so a database that is slow or down cannot delay the editor appearing.

`voice` reports whether Speech is *configured*, never whether it is currently answering: a
capability that hid itself the moment its primary went unhealthy would take the better voice away
from users the backup serves perfectly well. `voiceResources` is what makes an unhealthy resource
visible, because a silent fallback is how a primary that died weeks ago goes unnoticed.
`voiceOptions` and `voiceDefaults` drive the selector; they contain only voice names and bilingual
labels. The selector is hidden when Azure Speech is unavailable, and the device voice fallback remains
unchanged.

`closingPhrases` carries **ids and no wording**, because the wording is the page's and follows the
interface language. The editor is one text box now and never sends them, but the server still accepts
them and still stores them for every chain saved before that change, so the list stays: it is what a
client needs to word an old ending. See [The closing words](#the-closing-words).

### `POST /timer/api/translate`

Accepts `{ "text": "...", "source": "vi|en", "target": "vi|en" }` and returns
`200 { "text": "...", "source": "...", "target": "..." }`. Only the two supported languages and
different source/target pairs are accepted. Empty, over-limit, malformed, or unsupported input
returns `400`; an unconfigured or failed Luna request returns `503`. The browser calls this only on
a language switch when the opposite-language cache is missing. `/timer/api/translate-intro` is an
identical backward-compatible alias.

### `GET /timer/api/tts`

`?text=<line>&lang=vi|en&style=announce|intro&speed=-2..2&voice=<allowlisted voice id>` → `200` with `audio/mpeg` and
`Cache-Control: private, max-age=604800`.

A `GET` with the text in the query on purpose: the browser's own HTTP cache then replays a repeated
announcement with no request at all. `lang`, `style` and `speed` are validated against fixed sets and
fall back rather than erroring — an unknown one is not worth a 400 to a page that is mid-chain.
`speed` and `voice` are part of the cache key on both sides, because the same sentence at two paces
or in two voices is different audio. An unknown voice id falls back to the configured default rather
than reaching Azure unchecked.

| Status | When |
| ------ | ---- |
| `400 invalid_request` | Empty `text`, or longer than `voice.MAX_CHARS` (600). |
| `503 unavailable` | No Speech resource is configured. Not an error the page shows — it falls back to the device's own voice. |
| `502 speech_failed` | Every pooled resource was tried and none answered. Same fallback. |

A `400` from Speech itself (an unknown voice name) is retried **once** against
`voice.FALLBACK_VOICES` for that language and never failed over, because an unknown voice is refused
identically by every resource.

### `POST /timer/api/intro-diagnostics`

The standalone PWA/native client sends one JSON object per state transition:

```json
{
  "trace": "32 lowercase hex characters",
  "stage": "azure_complete",
  "seq": 6,
  "elapsedMs": 4312,
  "runtime": "pwa",
  "asset": "12 lowercase hex characters",
  "visibility": "visible",
  "runStatus": "intro",
  "runSerial": 2,
  "timerIndex": 0,
  "contextState": "suspended",
  "engine": "azure",
  "reason": "duration_elapsed",
  "chunkIndex": 0,
  "chunkCount": 1,
  "clipMs": 3500,
  "remainingMs": -812,
  "interrupted": false
}
```

Only fields relevant to that stage are present. `trace`, `stage`, `seq` and `elapsedMs` are required;
the body is capped at 4096 bytes while reading the stream, including requests without a
`Content-Length`. `diagnostics.STAGES`, its enum sets and numeric bounds are the exact allowlist.
Valid input returns `204` after queueing `timer.intro_trace`; an invalid content type, body, trace,
stage, enum, required number, or oversized request returns `400 invalid_request`. The route does not
require sign-in because the failing installed run may be anonymous, and every trace is recorded
without identity or content.

Read recent rows with production database variables loaded:

```powershell
python tools\read_timer_intro_traces.py --hours 6
```

The tool reads the already-sanitised `home_events.meta`, groups by opaque trace, and sorts by `seq`.
It does not write or delete telemetry.

### `GET /timer/api/chains`

`200 { "chains": [ {id, name, purpose, intro, introTranslations, language, closing, steps, owner, loads, mine, starred,
createdAt, updatedAt} ], "favourites": [ {…same shape…} ], "canSave": bool }`.

`closing` is the closing words as a list of parts — `[{"id": "custom", "text": "…"}]` from the box,
or the arranged `[{"id": "done"}, …]` of a chain saved by the older page, in the order they are said
in. A chain saved before the feature existed reads back as `[{"id": "done"}]`, which is the line the
app always showed.

A signed-out visitor gets `{"chains": [], "favourites": [], "canSave": false}` rather than a `401`:
to the page, "nothing saved" and "cannot save" are the same empty state, and looking is not an error.
`503` when the database is unreachable.

`loads` is on **your** chains too, not only on Explore's, so an owner can see whether anybody picked
theirs up.

**`favourites` is in the same answer on purpose.** Yours draws the two lists as one screen — the
user's own chains, then their favourites underneath — so two endpoints would mean two round trips
and a window in which the page had one half of a section and not the other. They are ordered by
**when they were starred**, newest first, because that is a list the reader built and the order they
built it in is the one that means something to them. **Their own chains are excluded from it**: a
chain in both lists would be the same card twice on one screen, with different buttons on each.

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

### `GET /timer/api/chains/<chain_id>`

`200 { "chain": {…same shape as a row in Explore…} }` · `404 not_found` · `503 unavailable` with no
database.

**What a shared link resolves.** `/timer?chain=<id>` opens the page, and the page fetches this.

* **No sign-in, and no owner scope.** A link is handed to somebody who does not own the chain and
  usually is not signed in at all, so scoping this to an owner would make every share fail for
  exactly the people it was sent to. `store.get_chain` therefore looks a chain up by id alone.
* `mine` is still filled in for whoever is asking, and is what the page reads to decide whether the
  editor opens editable or read-only — a **hint for drawing**, never a permission. Every write
  endpoint still carries the owner in its own `WHERE` clause.
* **The route is dynamic on the same path as `/api/chains/explore`.** Werkzeug prefers the static
  rule, so Explore is not shadowed; `check_timer_share.py` asserts it rather than trusting it,
  because getting that wrong would break the busiest list in the app with no error anywhere.

### `GET /timer/api/chains/<chain_id>/share`

`200 { "chainId": "...", "name": "...", "url": "https://…/timer/?chain=…",
"qr": "data:image/svg+xml;base64,…" }` · `404 not_found` · `503 unavailable` with no database.

**One answer carries both the link and the picture of it, and that is the point.** They are the same
thing shown two ways — the QR someone scans and the text they copy — so they are generated from one
string, once, on the server. Building the link in the browser from `location.origin` would work and
is still wrong: the code would then be made from one string and the copy button would offer another,
and nothing anywhere would ever report that they had drifted.

* `share_url()` uses `url_for("timer.index", _external=True)`, so the link carries the host the
  request actually arrived on. In production that is `https://appbunker.org` **only because
  `auth.init_app` installs `ProxyFix`** — without it App Service's TLS-terminating proxy would leave
  every shared link saying `http://`.
* The chain is looked up **first**, so a card the browser is still showing for a chain somebody has
  since deleted answers `404` rather than handing out a link that opens nothing.
* The QR is an **SVG in a `data:` URI**, delivered inside the JSON. It is rendered by the page as an
  `<img src>`, never as inlined markup: an image element renders SVG sandboxed, with no script and no
  external loads, so nothing about this can become a way into the page.
* Three properties of the picture are load-bearing, and each is a way a QR fails while looking
  perfectly fine — see `share.py`: it is drawn **dark-on-white explicitly** (Timer follows the
  platform's dark scheme, and an inherited light-on-dark code is one scanners may refuse, with no
  stylesheet able to reach an image and correct it); the **four-module quiet zone is inside the
  `viewBox`**, so no layout can crop the margin the specification requires; and it is sized in
  modules with `shape-rendering="crispEdges"`, so the finder patterns stay square at whatever size
  the screen gives it.
* Error correction is level **M**. A share URL is short, so M costs a version or two of size and buys
  tolerance of a screen photographed at an angle or half-shadowed by a finger.

**`qrcode==8.2`** is the only new dependency — a pure-Python encoder with no runtime dependencies of
its own. Only its encoder is used, not its image backends: their SVG factories size the picture in
millimetres, which is meaningless for something scaled by CSS.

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

### `POST|DELETE /timer/api/chains/<chain_id>/favourite`

`200 { "chainId": "...", "starred": true|false }` · `403 forbidden` signed out ·
`503 unavailable` no database · `404 not_found` on **POST** for a chain that does not exist.

Star or un-star one chain for the signed-in reader. **This needs an identity where `…/load` next
door deliberately does not**, and the difference is what a favourite is: a load is an anonymous
tally, a star is a list somebody owns and will come back to.

* **Both verbs answer the same shape**, so the page sets the button from the reply rather than from
  what it hoped would happen. It never has to infer the outcome from the method it sent.
* **`POST` is idempotent.** The pair is the table's primary key, so starring something already
  starred is a no-op that answers `200`. A star is a toggle somebody can double-tap; "you already
  did that" is never worth telling them.
* **`DELETE` answers `200` even when there was nothing to remove.** The page asks the user to
  confirm before calling it, and 404-ing somebody who has just confirmed they want the star gone
  would be the app arguing with an outcome it already agrees with.
* **`POST` for a missing chain is still a `404`**, because that is a card the browser is showing for
  something since deleted, and storing a star for it would put a dead card in their list.
* Deleting a chain deletes **everybody's** stars for it, in `delete_chain`'s own transaction.

### The star, on the page

The control is one **toggle** with `aria-pressed`, not two buttons that swap places — a control that
moves under the finger is one people mis-tap. It is offered in **Explore** only, and only on a card
that is not yours: your own chains are already in Yours above the favourites, so starring one would
put the same chain on that screen twice.

**Un-starring asks for confirmation; starring does not**, and the asymmetry is the whole point.
Adding a star is free to undo; removing one destroys a list built by hand with no way back to it. A
confirm on both would be a dialog in the way of the cheap direction. A **dismissed** confirm sends
nothing at all — a request that goes anyway and is merely not drawn is a star the reader loses on
their next visit, which is why `check_timer_stars.py` asserts the network log and not just the
button.

Three smaller things are load-bearing:

* **The button is disabled while a request is in flight.** A second tap would send the opposite
  request and let the two land in either order, leaving the star showing the loser.
* **The state comes from the server's reply, never from the wish.** Filling the star because the tap
  happened, when the server never agreed, is how somebody loses a favourite without being told; a
  failure leaves the star as it was and says so.
* **`syncStar` copies the new state to the same chain in the other lists.** The same chain is a
  separate object in Explore and in Favourites, so without it one screen shows two different answers
  about one chain, which reads as the app losing the change.

### `POST /timer/api/chains`

Body `{ "name": "...", "purpose": "...", "intro": "...", "language": "vi",
        "introTranslations": {"vi": "...", "en": "..."},
        "closing": [{"id": "done"}, {"id": "custom", "text": "Hẹn gặp lại."}],
        "steps": [{"label": "...", "intro": "...",
                   "translations": {"label": {"vi": "...", "en": "..."},
                                    "intro": {"vi": "...", "en": "..."}},
                   "sound": "temple", "seconds": 300}] }`.

`intro` is optional and defaults to `""` — a chain with nothing to say simply starts. Anything that
is not a string is stored as `""` rather than rejected, because an absent introduction and an
unusable one are the same thing to the page. The same is true of each step's own `intro`.
`language` is the language of the primary `intro`, step labels and step introductions. It accepts
`vi` or `en` and defaults unknown, absent and legacy values to `vi`; per-field translation caches
remain authoritative when they identify their own source.

`purpose` is optional and the endpoint is unchanged, but **nothing in the page types one any more**:
the box was removed with the rest of the naming controls, and the browser now sends the purpose of
the chain it loaded, or `""`. It is still stored, still shown on a card and still what the Explore
filter is built from.

`closing` is optional, and **absent is not the same as `[]`**: a missing key is a client that
predates the feature and becomes `[{"id": "done"}]`, while an explicit empty list means "say nothing
at the end" and is stored as such. Each item is `{"id": …}`, or `{"id": "custom", "text": …}` for a
line the user typed; a bare string is accepted as an id. **An id this deployment does not know is
dropped** — unlike `sound`, there is no obviously-correct substitute, and a line with no wording
would render as a blank slot. Capped at **8** lines and `MAX_CLOSING_TEXT` (**500**) characters of
custom text, and the order is preserved exactly, because the order is the feature.

`sound` is one of `none`, `temple`, `bowl`, `handbell`, `chime`, `beep`, and **anything else — an
unrecognised id, or no `sound` key at all — becomes `temple`**. It is not rejected, because a client
from a newer or older deployment is not a reason to refuse a whole chain, and because `temple` is
what every step saved before this existed used to play.

* `201 { "chain": {...} }`
* `400 invalid_request` — empty name, no step with a positive duration, or an introduction (the
  chain's or a timer's) longer than `store.MAX_TEXT_ABSOLUTE`. That last one is a **refusal, not a
  trim**: the route used to accept an over-long introduction and store a shortened one, so the save
  reported success and the words were gone.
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

Three tables, all prefixed with the app name like every app's:

**`timer_chains`** — `chain_id` (PK), `owner_email` (indexed), `name`, `purpose`, `intro` (the
spoken introduction, `''` when there is none), `intro_translations` (JSON text containing cached
`vi`/`en` text), `language` (`vi` or `en`, the primary authored-text language; legacy default `vi`),
`closing` (the closing words as JSON text — one
`custom` part from the box with an optional nested `{vi,en}` translation cache, or the phrase ids
of an untouched default/chain saved by the older page; `''` on a row written before the feature
existed), `steps` (JSON text), `created_at`, `updated_at`
(indexed).

**`timer_chain_loads`** — `id` (PK), `chain_id` (indexed), `loaded_at`. **One row per load of a
chain from Explore**, and the only thing "popular" is computed from.

**`timer_favourites`** — `owner_email` + `chain_id` (**composite PK**), `created_at`. One row per
chain a person has starred in Explore.

*Why a table and not a column on the chain:* a favourite belongs to the **reader**, not to the
chain. The same chain is starred independently by different people, and getting that backwards is
the one mistake that looks most like the feature working — one person's star would fill everybody's.
Everything else follows from it: `starred` is computed **per viewer**, which is why
`store._chains_with_loads` takes the viewer and outer-joins this table scoped to them.

*Why the pair is the primary key:* starring is a button somebody can double-tap on a phone, and two
rows for one pair would show the chain twice in their list and make un-starring appear not to work.
The key makes that unrepresentable, so `store.add_favourite` is plainly idempotent rather than
guarding. *Why no foreign key:* the same two reasons as `timer_chain_loads` — creatable on an
already-deployed database with no lock on `timer_chains`, and `store.delete_chain` clears the rows
in its own transaction. **Orphans matter more here than for loads**: a stale row puts a card in
somebody's favourites whose Load 404s, and a reused id would hand them a stranger's chain under the
name they starred.

*Why `starred` is a literal `false` for a signed-out viewer* rather than a join that cannot match:
an empty viewer would otherwise join on `owner_email = ''` on every row of the busiest query in the
app — and, more importantly, the column has to be in the result either way, because `_row_to_chain`
reads it for every caller. A query whose **shape** changes with who is asking is how a signed-out
visit gets a 500 on Explore.

*Why `list_favourite_chains` does not join the table again:* `_chains_with_loads(owner)` has already
outer-joined it scoped to that owner, so requiring `favourites.chain_id IS NOT NULL` is what turns
that into an inner join. Joining it a second time is the obvious way to write it and is an outright
error — Postgres rejects the duplicate alias — which is a good deal better than the silent cross
product it could have been. It was written the obvious way first and `check_timer_favourites.py`
caught it on the first run.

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
would buy nothing and cost a join on every read. Each step is `{label, intro, sound, seconds}`, and
that is why a **timer's** introduction and its **closing sound** needed no migration at all while
the **chain's** introduction did: those are more keys inside that JSON blob, the other is a column.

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

**Each column is checked on its own, and that matters.** The first version gated the whole function
on `intro` and returned early, which was correct while there was exactly one added column and
silently wrong the moment there were two: a database that already had `intro` — which is every
deployed one — would never have been offered `closing`, and the failure would have landed on the
first read of a chain rather than at deploy time. `_migrate` now walks a map of added columns and
adds whichever are missing — `intro`, `closing`, `intro_speed` (`INTEGER NOT NULL DEFAULT 0`),
`intro_translations` (`TEXT NOT NULL DEFAULT '{}'`) and `language`
(`VARCHAR(2) NOT NULL DEFAULT 'vi'`). A chain saved before those columns existed reads back at step 0,
with no translation cache, and as Vietnamese-authored. Those are the pace and source language the app
originally used, so old chains can now regenerate English introduction, timer and custom closing
text without changing how they read in Vietnamese. Closing translations need no column migration:
they are optional keys inside the existing `closing` JSON.

Ceilings enforced in `store.py` (and mirrored in the client): **60** steps, **86399** seconds per
step, 120-character names, 80-character labels, and **8** closing lines of which any typed one is
capped at **500** characters. **Neither introduction is capped for editing** — the chain's and each
timer's are stored exactly as typed; the only bound is `MAX_TEXT_ABSOLUTE` (100,000), which
`create_chain` answers with a `400` naming the field rather than trimming to fit.
`store.clean_steps` drops anything unusable — a non-integer duration, zero or negative
seconds, a non-object — normalises the closing sound with `clean_sound`, and a chain that ends up
with no steps is rejected as a client bug rather than stored. `store.clean_closing` drops an
unknown phrase id and an empty custom line for the same reason, preserves only `vi`/`en` custom
translation keys, and applies the same 500-character ceiling to each cached variant.

---

## Environment variables

| Variable | Required | Meaning |
| -------- | -------- | ------- |
| `TIMER_VOICE_VI` | no | The server-configured default Vietnamese Azure voice. Unset → `vi-VN-HoaiMyNeural`; visitors may choose from the page allowlist. |
| `TIMER_VOICE_EN` | no | The server-configured default English Azure voice. Unset → `en-US-AvaMultilingualNeural`; visitors may choose from the page allowlist. |

**Neither is a key and neither is required.** Synthesis rides on the platform's Speech pool
(`AZURE_SPEECH_KEY` / `AZURE_SPEECH_BACKUP_KEY` via `webapp/speech_pool.py`), so this app adds no
credential of its own; with Speech unset the page falls back to the device's voice. The two names
exist so that adopting an HD voice the day a pooled resource serves one is a setting rather than a
deploy — see [The voice is Azure's](#the-voice-is-azures-not-the-devices). Both are listed in
`.env.example`; neither needs to be set on the App Service for the app to speak.

Otherwise it uses the platform's `DATABASE_URL` through `webapp/db.py` and the platform's Google
sign-in through `webapp/auth.py`.

---

## Degradation matrix

| Capability | Flag | Missing → what the user sees |
| ---------- | ---- | ---------------------------- |
| Database | `persists` | Saving is unavailable and says so, and **both Yours and Explore are empty** — there are no built-in chains to fall back on any more. Favourites go with them: there is nowhere to keep a star, so none is offered. **Every timer, the editor and the whole run engine still work**; they never touch the database. |
| Google sign-in | `signIn` / `signedIn` | Saving is closed ("sign in to save a chain") and Yours says so instead of listing. **No star is offered and no favourites section is drawn** — a favourite belongs to a person, and there is nobody to keep one for. **Explore still works** — reading everyone's chains needs no identity, and every card simply draws no star. Nothing else changes. |
| Web Audio | — | No closing sound, **and no Azure voice** — playback and the closing sound share one `AudioContext`, so the page falls back to the device's own `speechSynthesis` for everything spoken. Nothing else changes: the sound is played inside the timer, so the chain's timing does not depend on it, and the run head still marks the last ten seconds with `is-closing`. The picker still works and still saves the choice. |
| `static/audio/temple-bell.mp3` | — | Offline before the service worker kept it, a fetch still in flight when the cue fires, a browser that will not decode mp3, or the file simply removed: the **synthesised** temple voice rings in its place. Nothing on screen changes, nothing is logged as an error, and the cue is still ten seconds long ending on the finish. Every other sound is unaffected because none of them is a file. |
| Azure Speech | `voice` | Announcements, both introductions and the closing words are read by the **device's own voice** instead, exactly as the app sounded before. Nothing on screen changes and nothing is lost but the timbre. One failed request falls back for that utterance and the next line retries Azure; two consecutive playback failures stand it down for 60 s. |
| Luna translation | `translation` | Language switching still works, but a missing opposite-language introduction remains in the source wording until translation is configured or available. Cached translations continue to work. |
| Web Speech | — | Nothing to fall back *to*. With Azure working, no difference at all. With **both** gone there is no spoken announcement, **neither introduction** and no spoken ending — the chain starts immediately and the page says why. The closing sound, the display and the run are unchanged, both introductions are still saved and still shown on screen, and **the closing words are still shown on the run head**. |
| A natural device voice | — | Only reachable once Azure is already unavailable: whatever voice the engine has for the language is used, and both introductions and the closing words are still read, still slowly, just in a flatter voice. |
| Screen Wake Lock | — | The screen may sleep during a run or a reading; the deadline-based clock is still correct when it wakes. |
| iOS audio session (`navigator.audioSession`, Safari 16.4+) | — | On **older iOS only**, the page cannot ask for the playback session, so Web Audio stays on the ambient one and **the voice and the closing sound are silenced whenever the Ring/Silent switch is on** — with the switch off, everything works. There is no way to detect the switch, so nothing can be said on screen. Turning the ringer on is the whole workaround. Every other iOS version, and every other platform, is unaffected. |
| A running `AudioContext` | — | A context iOS has interrupted (screen lock, an incoming call, another app taking the session) that does not come back within `AUDIO_RESUME_WAIT_MS` (400 ms) sends that line to the **device's own voice** instead of playing it into nothing. The listener loses the timbre for that line only; the server voice is deliberately **not** stood down, so the next line tries Azure again. |
| `localStorage` | — | The working chain, its name, the introduction, the closing words and the language choice are not remembered between visits; everything else is unaffected, and the closing words box falls back to its default wording. **A borrowed chain also forgets that it was borrowed**, so it comes back editable — saving it still writes a copy under the person who saved it, exactly as the server has always enforced. |
| Clipboard API | — | **Sao chép đường dẫn** falls back to `execCommand("copy")`, and says so if that fails too. The link is on screen and selectable either way, so a share can always be completed by hand. |

The chain being edited is kept in `localStorage["timer-chain"]`, its name in
`localStorage["timer-name"]`, its introduction in `localStorage["timer-intro"]`, its closing words
in `localStorage["timer-closing"]` and — when it came from somebody else — where it came from in
`localStorage["timer-source"]`, so closing
the tab mid-build does not throw any of them away. That is
deliberately separate from the **saved** chains, which are the user's named, deliberate, reopenable
ones. The language lives in `localStorage["timer-lang"]`.

---

## Yours and Explore

The page has three tabs: **Chuỗi hẹn giờ / Timer chain** (the editor), **Của bạn / Yours** and
**Khám phá / Explore**. The last two replaced a single **Thư viện / Library** tab, and the change
was as much a deletion as an addition.

### The timers belong to the chain tab, and to no other

Yours and Explore are libraries of **chains**. A card in either names a chain and says how many
steps it has; the steps themselves are the chain tab's business. Both tabs were nevertheless showing
the whole timer list, and the markup gave no hint why — a stray `</section>` closed
`#tm-panel-chain` before the list, so `#tm-list`, its empty state, the total and the closing words
were **siblings** of the panel rather than children of it. `showTab` hid the panel exactly as it was
written to; the timers stayed on screen because nothing was ever hiding them.

That is the kind of defect a diff cannot show and the JS cannot explain, so the property is now
asserted against the rendered DOM rather than against the template (`check_timer_tabs.py`,
check 1): the list, the empty state, the total and the closing words are *inside* the panel.

**The pinned add/save bar is the same rule in the one place a panel cannot reach.** `.tm-addbar` is
`position: fixed`, so it can never be inside the panel and has to be hidden by hand — `showTab`
does it. Left on, "＋ Thêm hẹn giờ" appended a timer to a chain the reader could not see and
"Lưu chuỗi" saved a chain they were not looking at. It also needs its own `[hidden]` rule, because
`display: flex` beats the browser's `[hidden] { display: none }` — the same trap `.tm-borrowed` and
`.tm-share` are already annotated for, and the reason hiding it in JS alone would have looked
correct and done nothing.

Returning to the chain tab restores the chain unchanged: nothing here clears state, it only decides
what is on screen.

### The running timer is brought on screen as the chain moves

The countdown never leaves — the run head is `position: sticky`. The **list** is where a reader sees
*which* timer that is, what it says and what is coming next, and on any chain longer than a screen
the `is-current` highlight walks off the bottom and stays there. The chain then advanced silently
below the fold, and following it meant scrolling by hand every few minutes, which is the one thing a
hands-free timer exists not to make you do.

`revealCurrent` is driven from `syncItemStates` — the single function that decides which item is
current — so the scroll cannot drift from the highlight it is chasing. Three details are
load-bearing:

* **It fires on a change of step, not on every render.** `revealedIndex` remembers what was last
  revealed; without it the page would fight any attempt to scroll away, several times a second, for
  the whole length of the chain.
* **It aligns the item's top just under the run head**, rather than centring it. Centring reads well
  until a timer is taller than the band between the sticky head and the pinned bar — one with a long
  introduction easily is — and then its *start*, the label and the countdown a reader is looking
  for, sits above the fold behind the head. The browser clamps at the end of the page, so the last
  timer of a chain simply lands as high as it can.
* **It does nothing on the other two tabs.** Scrolling a hidden element still moves the page, so
  without that guard a chain running in the background would drag the library the reader is actually
  reading.

`prefers-reduced-motion: reduce` turns the smooth scroll into a jump, and an engine that rejects the
options object falls back to the two-argument form — a timer that cannot scroll must still run.

Verified in a real browser by `check_timer_autoscroll.py`, which patches `Date.now` from an init
script and walks a ten-minute chain one step at a time: each step is asserted individually (a scroll
that happens once and then stops is the regression to catch), the item's start must clear both the
head and the bar, and the page must actually have moved. Without the reveal it fails 7 of 11 with
`scrollY` flat at 0 while the current timer sits 2661px down a 720px screen.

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
| Shows | the chains this account saved, then the ones it has **starred** | every chain in the system, capped at 200 |
| Needs sign-in to view | yes (it is defined by your identity) | no |
| Buttons on a card | **Sử dụng / Load**, **Chia sẻ / Share**, **Xoá / Delete** — and on a favourite, **Load**, **Share** and the **star** | **Sử dụng / Load**, **Chia sẻ / Share**, and the **star** on anything that is not yours |
| Credit line | purpose · steps · duration · uses | purpose · `của <who>` / `by <who>` · steps · duration · uses |
| Order | most recently updated first; favourites by when they were starred | **Mới nhất / Latest** (default) or **Phổ biến / Popular** |
| Counts a load | no | yes |

**Starring happens in Explore; favourites are *kept* in Yours.** That split is deliberate: Explore is
where you meet somebody else's chain, and Yours is where the things you have chosen live. The star
is never offered on your own chain — it is already in Yours, above the favourites, and a chain in
both lists is the same card twice on one screen. Un-starring asks first, wherever it is done; see
[The star, on the page](#the-star-on-the-page).

**"Only you can edit yours" is enforced by the queries, not by the buttons.** `save_chain` is keyed
on `(owner, name)` and `delete_chain` carries `owner_email` in its `WHERE` clause, so there is no
request a client can make that edits or deletes a row it does not own — the missing Delete button on
an Explore card is a courtesy, not the control. Loading someone else's chain fills the editor and
says so (*"lưu lại sẽ tạo bản sao của riêng bạn" / "saving it makes your own copy"*), and saving it
creates a new row owned by the person who saved it.

### Somebody else's chain is read-only on screen

The paragraph above was true and was **not visible**. The editor stayed as editable as ever with a
borrowed chain in it, so someone could rename it, retime every step and press Save, and the only sign
that they had made a copy rather than changed the original was one line of grey text under the
button. The server was never at risk; the user's understanding was.

So the whole chain panel now goes read-only whenever the chain in it came from somebody else:

| | Your own chain | Somebody else's |
| - | -------------- | --------------- |
| Name, both introductions, the closing words, every timer's label | editable | `readonly`, drawn as plain text — no border, no fill, no placeholder |
| The dials | +/− buttons | the numbers only; the buttons are removed and the dial leaves the tab order |
| The end-of-timer sound | a `select` | the chosen sound as text (`disabled`, styled back to ordinary text) |
| Remove a timer, **＋ Thêm hẹn giờ**, **Lưu chuỗi** | offered | not offered |
| Preview the sound, **Bắt đầu**, **Đặt lại**, full-screen reading | offered | **offered** |
| Banner above the panel | — | *"Đây là chuỗi của {who}. Bạn chạy được nhưng không sửa được."* + **Tạo bản sao để sửa** |

Six details are deliberate:

* **`readonly`, not `disabled`, everywhere it is possible.** A read-only field stays selectable,
  focusable and readable by a screen reader; a disabled one is skipped by both — and somebody looking
  at a borrowed chain is *reading* it. The one exception is the sound `select`, which has no
  read-only state, so it is disabled and then styled back to plain text: greying it out would say
  "broken" where everything else says "somebody else's".
* **The box has to stop looking like a box.** `readonly` alone keeps the border and the fill, so the
  page would still be inviting a tap that does nothing — which is worse than either a plain editor or
  plain text. `.tm.is-readonly` strips the chrome and hides the placeholders, the resize grips and
  the two hints that are addressed to an editor.
* **Running it is untouched.** That is what the reader opened it for, and the run engine never writes
  to the database.
* **There is a way out, and it is a button.** *Tạo bản sao để sửa* releases the chain as the reader's
  own draft — same steps, now editable, and saving writes a new row under their account exactly as it
  always did. Without it, read-only would have removed the ability to adapt somebody else's chain,
  which is what Explore is *for*.
* **It survives a reload.** The chain itself is restored from `localStorage["timer-chain"]` on the
  next visit, so the source is kept beside it in `localStorage["timer-source"]` (`{id, name, owner}`,
  absent for your own work). Without that, a borrowed chain would come back fully editable and the
  whole thing would be undone by pressing F5. It is read **only when a chain was actually restored**,
  or the two starter timers a first visit is given would open read-only and credited to a stranger.
* **`isLocked()` is the single gate.** The chain was already locked while running and while the
  introduction is read; "borrowed" is a third reason for the same answer, so the dials, the remove
  button and Add consult one function rather than three. Save additionally refuses in code, because
  "the button was hidden" is not a rule.

### Sharing a chain: a link and a QR code

Every card in **Của bạn** and **Khám phá** — and every favourite — carries a share button beside
Load. It opens a full-screen dialog holding the chain's name, a large QR code, the link as text, and
**Sao chép đường dẫn / Copy link**. Anyone who scans the code or follows the link lands on that
chain, ready to run.

* **The link is `https://appbunker.org/timer?chain=<id>`**, built by the server
  (`share.share_url`). The parameter name is spelled once in `share.py` and once in `timer.js`;
  `check_timer_share.py` fails if they ever disagree, because a drifted name would open the app with
  nothing loaded and no error anywhere.
* **Following it loads the chain exactly as pressing Load would** — read-only when it is not yours,
  and it counts a load for the same reason Explore does: a link followed is a chain used. It is
  allowed to replace whatever was in the editor, because following a link to a chain is an
  unambiguous request to open *that* chain.
* **The parameter is then removed from the address bar** (`history.replaceState`). Otherwise a reload
  would reopen the shared chain over work the reader had since started — most likely the editable
  copy they took from it, which is the one thing here that cannot be recovered by following the link
  again. A link that **fails** keeps its parameter, deliberately: it is the only thing the reader
  could show somebody when asking why.
* **Sharing needs neither sign-in nor ownership.** The link opens a chain anyone can already see on
  the very list the button sits in, so requiring an account to hand it on would protect nothing.
* **Copying falls back rather than failing silently.** `navigator.clipboard` needs a secure context
  and can reject outright, so a rejection drops to the old `execCommand` path, and if that fails too
  the note says so — with the link on screen and `user-select: all`, so it can always be copied by
  hand.
* **The dialog is a fixed overlay, not `<dialog>`.** `showModal()` is unevenly supported inside an
  iframe and the home launcher frames every app. It closes on Escape, on the Đóng button and on a tap
  outside the card, and it is drawn at `z-index: 70` — above the full-screen introduction editor
  (60), the pinned add bar (4) and the shared sign-in pill (50). As an `inset: 0` surface it escapes
  `.shell`, so it carries `--safe-top` / `--safe-bottom` itself; under `viewport-fit=cover` it would
  otherwise be drawn under the Dynamic Island and over the home indicator.
* **It blurs the page behind it, not only dims it** (`backdrop-filter: blur(8px)`, with the
  `-webkit-` prefix for Safari). The blur has to sit on the overlay: a `filter` on the page would
  make that element the containing block for `position: fixed` descendants, and the dialog is a
  descendant of `main`, so it would be dragged out of the viewport and blurred along with everything
  else. The dim behind it is the fallback — `rgba(0, 0, 0, 0.55)` where `backdrop-filter` is
  unsupported, lightened to `0.4` inside the `@supports` block where the blur is doing the
  separating, since stacked they flatten the page to near-black and throw away the context the blur
  exists to keep.
* **A second card tapped while the first request is in flight cannot win.** The dialog carries a
  token, and a late answer for a chain the user is no longer looking at is dropped.

### The purpose filter now comes from the data

The filter chips above Explore are built from the purposes people actually used — the built-in list
that used to feed them is gone, and so is the **Mục đích / Purpose** box that used to be typed into
(see [The chain's name](#the-chains-name-is-one-box-and-it-saves-itself)). The only source of new
purposes now is a chain that already had one being loaded and saved again, which carries its
original through. The chips are **not drawn at all when fewer than two purposes exist**, because a
filter over one value can only ever be a no-op, and `.tm-purpose-filter:empty` drops its margin so
the hidden control leaves no gap behind.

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
python tools\check_timer_name.py                     # the chain's name box (Playwright)
python tools\check_timer_intro.py                    # the chain's introduction (Playwright)
python tools\check_timer_voice.py                    # the Azure voice (Playwright)
python tools\check_timer_ios_audio.py               # the iOS audio session (Playwright)
python tools\check_timer_bell.py http://localhost:8000/timer   # a timer's, and the sound (CDP)
python tools\check_timer_closing.py http://localhost:8000/timer # the closing words (CDP)
python tools\check_timer_fullscreen.py               # full-screen editing of both boxes (Playwright)
python tools\check_timer_sort.py                     # Explore's Latest/Popular ordering
python tools\check_timer_closing_store.py            # the closing words through the database
python tools\check_timer_favourites.py              # favourites through the database
python tools\check_timer_stars.py                   # the star on the page (Playwright)
py -3.11 tools\check_timer_share.py                 # sharing + read-only (zxing-cpp, Flask, Playwright)
python tools\check_timer_savebar.py                 # the pinned Add/Save bar (Playwright)
python tools\check_telemetry.py                     # route validation + central telemetry contract
python tools\read_timer_intro_traces.py --hours 6   # inspect real installed traces (read-only)
```

`check_timer_savebar.py` is geometry, not markup, because every way "put Save beside Add and fix it
there" can go wrong is invisible in the template. It reads real rectangles from a real layout: that
the two share a row and Save starts where Add ends; that the bar is one button tall (a wrapped label
in a *fixed* bar moves the thing that was pinned to stay still, so it also measures `scrollWidth`
against `clientWidth` at **320px in both languages** — `＋ Thêm hẹn giờ` is the long one); that with a
twelve-timer chain Save is on screen before any scrolling and still at the *same* y after scrolling
to the bottom; that the closing words are not trapped under the bar; and that the status line lives
in the bar, takes no room while empty, and opens **above** the row without moving the buttons — a
button that jumps out from under the finger that just pressed it invites a second, unintended press.
It reserves against the bar's **tall** state on purpose: the padding under it has to cover the bar
*with* a message showing, or the foot of the chain becomes unreachable exactly when something has
gone wrong with it.

`check_timer_share.py` is the one that **decodes the picture back**. A QR of the wrong link looks
exactly like a QR of the right one, so it parses the SVG the server actually returns, rasterises it
and reads it with an independent decoder (`zxing-cpp`), then insists the text is character-for-
character the `url` in the same answer. It also checks the quiet zone survived and that the finder
patterns are at three corners and *not* the fourth — a transposed matrix still draws three finders,
so the fourth corner is what catches it. The decoder is optional and skipped with a note when it is
not installed; so is the browser half, which needs `python app.py` running.

`check_timer_name.py` is mostly about *not* being able to tell from the screen. It pins that the
section holds exactly one field and no heading, label, purpose box or
suggestion list; that the empty box carries the placeholder **and** the `aria-label` and both follow
a language switch; that the typed name is **not** in `localStorage` while the box still has focus and
**is** the moment it loses it; that the confirmation appears on a real change and stays silent
otherwise; that Enter both saves and releases focus; that the name survives a reload; and that
pressing Save with the box still focused commits the pending edit rather than saving a stale name.

Its two exceptions are deliberately *about* the screen: the box's **computed** font size measured
against the field below it, and its **computed** weight. They are computed rather than read out of
the stylesheet because the rule that was there before lost a cascade fight it looked like it was
winning — see [It is the loudest thing on the panel](#it-is-the-loudest-thing-on-the-panel-and-that-took-a-specificity-fix).

`check_timer_sort.py` needs **no server** — it drives the Flask test client — but it does need a
**real database**, because the whole point is the SQL ordering. It writes chains under the purpose
`zz-check-timer-sort` and sweeps them (and any left by an earlier failed run) at both ends, so run
it against the local PostgreSQL and not against production data.

`check_timer_bell.py` drives the page in headless Chrome and asserts the things that cannot be
checked by reading the code and that all fail quietly: a timer's introduction is read **after** its
announcement and **at 0.78**; the closing sound lands **ten seconds before** the timer ends and
**exactly once**, with the timer still running and the next one not started; a timer set to `none`
is genuinely silent; a different choice really is a different sound (they are told apart by how many
oscillators the voice builds — 14 for the temple bell, 32 for the wind chime); a timer shorter than
the lead time sounds at its start; a tab asleep through the whole chain stacks **no** sounds; Reset
silences one still ringing; and the choice survives a reload. Its last section re-checks that the
*chain's* introduction still gates the chain, because both readings now share `speakChunks()`.

`check_timer_fullscreen.py` covers the two full-screen toggles, and every one of its assertions is
something invisible in the markup: the overlay really fills the viewport and really is the topmost
thing at its own centre (`elementFromPoint`, not a reading of `z-index`); the textarea grows to most
of that height rather than staying at its collapsed minimum; what is typed while expanded reaches
`localStorage`; Exit and Escape both restore the page **and release the scroll lock**; a language
switch under an open per-timer overlay leaves nothing stranded; and the safe-area padding really
moves when `--safe-top`/`--safe-bottom` are overridden — which is only measurable because the CSS
uses the tokens rather than an inline `env()`, since Chromium reports every inset as `0`.

`check_timer_voice.py` covers the Azure path, and stubs **both** engines for opposite reasons.
`speechSynthesis` is stubbed because a headless Chromium has no voices and because anything it
records is the *signal that the fallback fired* — so an empty list is how "Azure served every chunk"
is stated. `/timer/api/tts` is stubbed with a generated WAV of an exact length, because the thing
under test is sequencing rather than pronunciation, and because a real synthesis costs a second a
chunk and would make "did the chain wait?" untestable. `decodeAudioData` sniffs the container and
ignores the declared MIME type, which is why silence in a WAV stands in for Azure's MP3 with no
binary fixture in the repository. Its browser contexts block service workers so those route stubs
cannot be bypassed after a reload, and every Azure-path case waits until the intercepted
`/timer/config` response has actually enabled the server voice before pressing Start. Without both,
the same check passes locally and reports device fallback against production for a harness race.

Chrome is driven straight over the DevTools protocol rather than through Playwright because this
machine's npm registry needs credentials; `websockets` is already a dependency. The page's clock is
**frozen and moved forward by the test**, not offset from the real one: the round trips between
steps are worth a second or two, and adding them to the deadline the page is counting to makes a
correct bell look short.

Chrome is driven straight over the DevTools protocol rather than through Playwright because this
machine's npm registry needs credentials; `websockets` is already a dependency. The page's clock is
**frozen and moved forward by the test**, not offset from the real one: the round trips between
steps are worth a second or two, and adding them to the deadline the page is counting to makes a
correct cue look early.

`check_timer_closing.py` uses the same harness, with one difference worth knowing before it wastes
an hour: **freezing `Date.now` does not freeze `setTimeout`**, and the chunked reader puts a real
320 ms between sentences. So it waits for the utterance count to stop moving (`settle_speech`) rather
than sleeping a fixed amount — a fixed sleep either flakes or is far longer than it needs to be, and
the first version of it reported a three-line closing as two because the third had not been spoken
yet. It also reconfigures `sys.stdout` to UTF-8 in `__main__`: the output is Vietnamese, a Windows
console defaults to cp1252, and setting `PYTHONIOENCODING` from inside the process is too late to
have any effect, so an encoding slip aborts the run at the first PASS line instead of showing a
result.

`check_timer_closing_store.py` needs **no server** and no browser — it calls `store.py` directly
against a real database, which is the only way to prove the `closing` column really is added to an
already-deployed `timer_chains` and that absent, empty and unknown ids stay distinguishable through
a round trip. It cleans up the chain it writes at both ends.

`check_timer_favourites.py` is the same shape and exists because a star **looks** like a boolean on
a card, which is exactly the misreading it prevents: it is a boolean *per reader*, so it uses two
throwaway accounts and asserts that one person's star does not fill the other's. It also covers the
three things that are invisible from any page — a signed-out visitor still getting Explore at all
(the query is a different SQL shape for them), a double tap storing one row rather than two, and a
deleted chain taking everybody's stars with it. It caught a real bug on its first run: the favourites
listing joined `timer_favourites` a second time on top of the join `_chains_with_loads` already
makes.

`check_timer_stars.py` covers the half of the feature that only exists in the browser, with every
endpoint stubbed — which is also what lets "signed in" be a state the check asserts into rather than
an OAuth round trip. Its most important assertion is the negative one: a **dismissed** confirm must
send *nothing*, because a request that goes anyway and is merely not drawn is a star the reader
loses on their next visit. Like `check_timer_ios_audio.py` it blocks service workers, for the reason
given there.

`check_timer_ios_audio.py` covers the audio *session*, which is the part of playback that has no
Android equivalent and therefore no natural way of being noticed. Chromium has no
`navigator.audioSession` at all, so the check installs one and asserts the app sets it to
`playback` on the Start gesture — **that is the honest limit of it: it proves the app asks WebKit
for the right session, not that WebKit grants it.** Only a real iPhone can say the latter. What it
proves properly is the behaviour underneath: it patches `AudioContext.prototype.state` to return
`interrupted` and makes `resume()` return a promise that **never settles**, which is precisely what
iOS does while a session is interrupted, and then asserts the announcements come out of the *device*
voice and that **nothing is started on the stopped context**. It also asserts the opposite — that a
healthy context still uses Azure — because a fallback that fired when it should not would quietly
cost every listener the good voice, and would look like a pass.

It also drops the `ended` callback from a started Azure introduction. One case dispatches an early
`interrupted` state transition and freezes the fake AudioContext clock, proving a genuinely
interrupted source reaches the device fallback and starts the timer within five seconds. Another
waits until the clip has audibly ended, then simulates installed WebKit auto-suspending with a
stopped clock: the chain must advance without touching the device voice. `check_timer_voice.py`
keeps the ordinary lost-callback case and proves exact-once advancement plus timer 1 guidance using
the same selected Azure voice, `style=intro` and selected `speed`.

The same check runs one service-worker-enabled case instead of blocking the worker: it seeds
`proto-boot-v1` with a deliberately stale unversioned Timer script, reloads, and proves the page
requests the current content hash for both JS and CSS and never executes the stale entry. The
speech-stub cases still block service workers because Playwright routing does not see requests the
worker handles.

Its final installed-PWA case intercepts `/timer/api/intro-diagnostics` and requires one trace to
cover `run_start` through `first_timer_dispatched`, including the Azure completion decision and
intro callback. It also proves every point has one opaque trace id, contiguous sequence numbers and
no `text` or `label` key. `check_telemetry.py` independently drives the real Flask endpoint, verifies
the elapsed value and state shape reach the queue, rejects an unknown stage, and proves an extra
content-shaped key is not stored.

`check_timer_voice.py` also reproduces the exact two-trace production signature without calling
Speech: the third introduction chunk returns 502 twice (prefetch and playback), the device voice
reports `speaking` and audibly finishes while dropping `onend`, and the test requires the chain to
leave `intro` within four seconds rather than the old ~16-second watchdog. It then requires timer
1's own guidance to be requested from Azure and proves only the failed chunk reached the device.

Two details in it are load-bearing. Only buffers that came from `decodeAudioData` are counted as
speech: the closing bell's strike transient is a buffer source too, and a chain short enough to
observe is already inside its closing window, so counting every source measures the bell and calls
it speech. And the `visibilitychange` assertions read the resume counter **inside the same
`evaluate` as the dispatch**, because a listener runs synchronously during `dispatchEvent` while
anything read in a second call could have been bumped in between by the chain's own next
announcement.

Run against the file as it was before the fix, it fails six assertions — including the user's report
verbatim: two announcements started on a stopped context, nothing spoken by the device, and nobody
would have heard either one.

**It blocks service workers, and that is not tidiness.** The app registers a root-scoped worker on
`load`, so from the reload onward the page is controlled by it — and **a request that goes through a
service worker is not seen by `page.route`**. The stubs then silently stop firing: `/timer/config`
never reaches the handler, the page never learns it has a server voice, and the check either hangs
or "proves" a fallback that was only ever a missing stub. It is a race between the worker taking
control and the reload, so it appears against a deployment and never on localhost. Any future
browser check that stubs a route here wants `service_workers="block"` for the same reason.

It also **waits for `/timer/config` before clicking Start** in the two tests that tell Azure and the
device apart. That is not a workaround for a bug: Timer only offers the server voice once the config
has landed, and clicking before then correctly falls back to the device voice — over a network that
is a coin toss which reads as "the fallback is over-eager". The two tests that do not care say so,
because a check that fails for a reason it is not about is one people learn to re-run rather than
read.

---

## Known gaps

* **No reordering.** Timers can be added, edited and removed, but not dragged into a different
  order; rebuilding a step is the workaround.
* **The lead time is fixed at ten seconds.** It is per-timer *which* sound plays, and whether one
  plays at all, but not *when*. A timer that wants thirty seconds of warning cannot ask for it.
* **There is no chain-wide default.** Setting the same sound on thirty timers is thirty changes; a
  new timer is always created with the temple bell.
* **A sound interrupted by Pause does not play again on Resume**, and Resume does not re-arm it: the
  latch is already set, so a timer paused inside its last ten seconds finishes them silently. The
  chain's timing is unchanged.
* **A long introduction on a short timer over-runs it**, and is cut off by the *next* timer's
  announcement rather than by the end of its own. A timer's introduction is meant to open it, not to
  fill it.
* **No spoken announcement on resume.** Only a *start* is announced — the first step on Start and
  each later step as the chain reaches it. Resuming after a pause is not a start, so it is silent.
* **Nothing *sounds* at the end of the chain.** The last timer's closing sound is ten seconds
  *before* it finishes, so the finish itself has no bell — the **closing words** now mark it instead,
  spoken and shown, but there is still no chime on the last second. When the bell was a phase after
  each timer, the chain ended on one.
* **There are no ready-made closing lines to pick from any more.** The chooser was replaced by one
  text box at the owner's request, so a blank ending is now typed rather than assembled, and the six
  phrases in `store.CLOSING_PHRASES` survive only to word a chain saved before that change. The
  default wording is the only thing offered, and it stops following the interface language the moment
  the box is edited — a typed sentence is the user's and cannot be re-translated under them.
* **Loading an old chain flattens its ending irreversibly.** Its arranged ids become one sentence in
  the box, so saving it again stores that sentence and the chain no longer follows the reader's
  language. Nothing warns about this, and there is no way back to the ids from the page.
* **No repeat/loop step.** Interval chains are expanded into flat steps, so a 30-round chain is 60
  rows.
* **No notification when the tab is closed.** The clock is in the page; if the browser evicts it
  entirely, nothing fires. The wake lock and the deadline-based clock cover sleeping and
  backgrounding, not termination.
* **On iOS before 16.4 the Ring/Silent switch still silences everything.** `navigator.audioSession`
  is the only way to ask for a session the switch does not mute, and it does not exist there, so a
  chain on an older iPhone is inaudible with the ringer off and perfectly normal with it on. **The
  switch cannot be read from a page**, so the app cannot even say what is wrong — it looks like a
  broken app rather than a muted phone. Routing the voice through an `<audio>` element the way
  BookReader does would fix it on every iOS version, at the cost of that element's own quirks and a
  second playback path to keep in step; the closing sounds go through Web Audio too — the recorded
  temple bell as much as the five synthesised voices — and would still be muted.
* **A locked iPhone runs nothing at all.** iOS freezes the page's timers while the screen is locked
  or Safari is backgrounded, so announcements for steps that elapse in the meantime are not spoken
  late — they are not spoken. The deadline-based clock means the *time* is still right on return and
  the chain lands on the correct step, but a chain listened to with the phone locked is a chain
  heard only at its start. The wake lock is what normally prevents this, and it is a request the
  system may refuse.
* **The temple bell is a supplied file, and its licence is not something this repo can verify.** The
  mp3 came from the app's owner through MasterBuilder, carrying the same title as the YouTube upload
  the synthesised voice had been tuned against, and it is shipped byte for byte on the owner's say-so.
  If it turns out not to be licensed for redistribution the fix is one deletion — the synthesised
  voice is still there, still tested, and becomes the cue again with no other change.
* **Every saved chain is public.** Saving publishes to Explore; there is no private or unlisted
  option, and no way to remove one from Explore except by deleting it. A per-chain visibility flag is
  the obvious next thing to want. **The share link inherits this exactly** — it is a link to
  something that was already public, so it grants nothing that browsing Explore did not, and equally
  it cannot be revoked without deleting the chain.
* **A shared link that is followed replaces the editor's contents.** Whatever was being built is
  overwritten by the shared chain — it is still in the database if it was saved, and gone if it was
  not. Nothing warns first. The address bar is cleaned afterwards, so a reload does not do it twice,
  but the first one is not undoable.
* **A copy taken from a borrowed chain keeps its name.** Saving it with the name untouched creates a
  chain of your own with the same title as somebody else's, which is legal (`save_chain` is keyed on
  `(owner, name)`) and reads as a duplicate in Explore. The name box is focused on taking the copy,
  which is a nudge and not a rule.
* **The QR is generated per request and never cached.** It is a few milliseconds and ~3 KB, so this
  costs nothing today; a chain shared repeatedly re-renders the same picture every time.
* **Favourites are not counted or shown to the chain's author.** A person can see how many times
  their chain was *loaded* but not how many people kept it, and there is no "most starred" order in
  Explore beside Latest and Popular. Both are one query away; neither was asked for.
* **Un-starring uses `window.confirm`.** It is the same dialog Delete uses, so the two are at least
  consistent, but it is the browser's own — unstyled, untranslatable beyond the message text, and
  impossible to make match the rest of the app. A dialog of the app's own would be the improvement,
  and would want to cover both.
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
* **A chain cannot be renamed where it lives.** The name box edits the chain *being built*; renaming
  a chain already in **Yours** means loading it, changing the name and saving, which writes a second
  row under the new name rather than moving the old one. There is no rename endpoint — `save_chain`
  is keyed on `(owner, name)`, so the name *is* the identity.
* **A purpose can no longer be set, only inherited.** The box was removed, so a brand-new chain has
  no purpose and nothing in the page can give it one; only a chain loaded from Explore or Yours
  carries its original through. The Explore filter therefore stops gaining new values, and will fall
  below its two-purpose threshold and disappear if the chains that have one are deleted.
* **The author's local part is shown to everyone.** `demo@example.com` appears as `demo`. It is not
  a mailable address, but it is not anonymity either, and there is no display name to set instead.
* **The voice now needs the network.** Azure is synthesised per utterance, so a chain started
  offline speaks in the device's own voice — which is the old behaviour, not a failure, but it does
  mean how it sounds is no longer constant. There is no pre-synthesis of a whole chain before Start,
  which is what would make an offline run sound the same as an online one.
* **The very first announcement of a process is about a second late**, because nothing is cached
  yet and the primary Speech resource may have to be failed over first. Cached and repeated lines
  are instant; the cost is paid once and is not recovered.
* **No HD voices.** HD (`…:DragonHDLatestNeural`) is refused in `centralus`, where both pooled Speech
  resources live, so adopting it means a Speech resource in another region — a platform change, not a
  Timer one. The page's choices are the fixed standard-neural allowlist published by `/timer/config`.
* **The introduction is not read again on Resume**, and there is no way to replay it without
  resetting the run — same rule as the step announcements: only a start is spoken.
* **A watchdog can cut a very slow voice short.** The per-chunk ceiling is 2.5× an estimate based on
  characters, plus the fetch bound when the server voice is in play, which is generous for every
  language the app speaks — but an unusually slow voice on an unusually long sentence would be moved
  on before it finished. Starting the timers late is the one failure this feature may not have, so
  the trade goes that way on purpose.
