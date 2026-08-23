# Translator for Vietnamese

**Talk in your language. Everyone else hears theirs — Vietnamese first.**

Live at <https://appbunker.org/vietnamese> · source in `webapp/vietnamese/`

This document describes how the app works today, in enough detail to rebuild it from scratch. It is
the specification, not a tour — where a number or a name is load-bearing, it says so.

> **Keep this file current.** Any change to how this app behaves must be reflected here and mirrored
> to `%OneDrive%\Phu\g\copilot\docs\vietnamese.md`.

---

## 1. What it is

Translator for Vietnamese is a **Vietnamese-first sibling of the TranslatorDemo app**. It shares
TranslatorDemo's entire architecture and almost all of its code — read
[`translatordemo.md`](../translatordemo/translatordemo.md) for the full picture of the engines,
capture pipeline, relay and realtime client. This file only records where the two **differ**.

The three deliberate differences:

1. **One engine, not two.** The Azure Speech / GPT realtime *engine selector* is gone. Every session
   runs on the **GPT realtime** model. A static line — *"Powered by the GPT realtime LLM model."* —
   sits where the engine tabs used to be. (Azure neural voices are still used under the hood to read
   meeting translations aloud; that is a capability, not a user-facing engine choice.)

   Because there is no Azure Speech fallback here, **which model answers matters more than it does
   in TranslatorDemo**: every translation runs on Azure's purpose-built `gpt-realtime-translate`
   deployment, with the conversational `gpt-realtime-2.1` as an automatic fallback. The two speak
   different protocols on different WebSocket paths — see *Path A* and the seven findings in
   [`translatordemo.md`](../translatordemo/translatordemo.md) §6, which `webapp/vietnamese/realtime.py`
   implements byte-identically.
2. **Vietnamese defaults.** The in-person pane labels the first speaker **"Your language"** and
   defaults it to **Vietnamese**; the second speaker (**"The other speaks"**) defaults to
   **English**. TranslatorDemo defaults both to the first language in the list (English).
3. **Bilingual interface toggle.** A **Tiếng Việt | English** segmented control localises the whole
   interface. It defaults to **Vietnamese** and is remembered in a cookie. It only translates the
   *interface chrome* — the language dropdown names people translate between are unchanged.

Everything else — both **In person** and **Online meeting** modes, the relay, presence, captions,
voice matching — is identical to TranslatorDemo.

---

## 2. Where everything lives

```
webapp/vietnamese/
  __init__.py                    blueprint + the page route; imports api last
  api.py                         every JSON endpoint (identical to TranslatorDemo)
  realtime.py                    Azure OpenAI realtime client (server-side); translations path first, conversational fallback
  stream.py                      the simultaneous in-person bridge (WebSocket)
  room.py                        the live meeting hub (WebSocket) — fan-out to N participants
  speech.py                      Azure AI Speech config + token minting
  store.py                       relay reads/writes, input cleaning, TTL pruning
  schema.py                      the three tables, created lazily — prefixed vietnamese_
  languages.py                   the language table — the single source of truth
  vietnamese.md                  this document
  templates/vietnamese/
    index.html                   the whole page; extends the bare base.html (renders standalone)
  static/css/
    translator.css               all styling, every class prefixed .tr- (shared with the sibling)
  static/js/
    i18n.js                      the bilingual layer: dictionaries, t()/tf(), applyStatic()
    translator.js                entry point: boot, mode tabs, language toggle, session lifecycle
    shared.js                    BASE, wsUrl, cookies, fetch wrappers, the one AudioContext
    ui.js                        the only module that touches the DOM
    speech.js                    Speech SDK loading, token refresh, TTS queue
    capture.js                   microphone → utterance segmentation (one-shot fallback)
    stream-capture.js            microphone → continuous PCM frames (live path)
    pcm-worklet.js               AudioWorklet: frames + loudness, nothing else
    player.js                    gap-free scheduled playback of streaming PCM
    voice.js                     male/female pitch estimate for voice matching
    meeting.js                   engine-agnostic room half: presence, polling, playback
    gpt-engine.js                GPT realtime engine: simultaneous() + meetingLive() + inPerson() + meeting()
```

`stream.py`, `room.py`, `stream-capture.js`, `player.js` and `meeting.js` are **byte-identical to
TranslatorDemo's**, as are `api.py`, `realtime.py`, `speech.py`, `store.py` and `languages.py`. Only
the i18n-bearing modules (`translator.js`, `gpt-engine.js`) differ, and only in their user-visible
strings.

**There is no `azure-engine.js`** — it was removed, since the Azure Speech engine is not selectable
here. `translator.css` and `translator.js` keep their filenames (only the app folder differs), so
each app page loads its own copy and the shared `.tr-` classes never collide.

Wired into the platform by exactly five lines outside this folder: `from vietnamese import bp …`,
`app.register_blueprint(vietnamese_bp)`,
`register_vietnamese_stream(sock, "/vietnamese/gpt/stream")` and
`register_vietnamese_room(sock, "/vietnamese/gpt/room")` in `webapp/app.py`, and a `SubApp`
entry in `webapp/registry.py`.

### Blueprint wiring

```python
# webapp/vietnamese/__init__.py
bp = Blueprint("vietnamese", __name__, url_prefix="/vietnamese",
               template_folder="templates", static_folder="static")

@bp.route("/", strict_slashes=False)          # both /vietnamese and /vietnamese/ serve the page
def index():
    return render_template("vietnamese/index.html")

from .api import register_api                  # deferred: the blueprint must exist first
register_api(bp)
```

---

## 3. Routes

Identical shape to TranslatorDemo, under the `/vietnamese` prefix:

| Method | Path | Purpose | Status |
| --- | --- | --- | --- |
| GET | `/vietnamese` (or `/vietnamese/`) | the page (standalone shell) | 200 |
| GET | `/vietnamese/speech/config` | Speech capability + language list | 200 |
| GET | `/vietnamese/speech/token` | short-lived Azure Speech token | 200 / 503 |
| GET | `/vietnamese/gpt/config` | GPT realtime capability flags | 200 |
| WS | `/vietnamese/gpt/stream` | in person, live: PCM up, translated speech down | — |
| WS | `/vietnamese/gpt/room` | meeting, live: PCM up, everyone else's translated speech down | — |
| POST | `/vietnamese/gpt/translate?source=&target=` | one-shot PCM → translated speech | 200 |
| POST | `/vietnamese/gpt/utterance?room=&lang=&clientId=&name=` | meeting fan-out, one shot | 201 |
| GET | `/vietnamese/voice/utterances` | relay poll — returns a **bare array** | 200 |
| POST | `/vietnamese/voice/partial` · GET `/voice/partials` | live partials | 200 |
| POST | `/vietnamese/voice/presence` · POST `/voice/leave` | roster | 200 |

The config payloads carry the same `enabled` (Speech), `realtime` (Azure OpenAI), `simultaneous`
(the `gpt-realtime-translate` deployment), `relay` (database) and `speaks` flags as TranslatorDemo.
Languages ship inside the config, not as a route. The `/gpt/stream` and `/gpt/room` protocols are
specified in [`translatordemo.md`](../translatordemo/translatordemo.md) §4 and their server halves
in §6.

---

## 4. Database

Three tables, all prefixed **`vietnamese_`** per the repo-wide rule that every app namespaces its
tables: `vietnamese_utterances`, `vietnamese_presence`, `vietnamese_partials`. They are created
lazily on first use (tolerant of a down or racing database) on a `MetaData` owned by
`schema.py`. Structure and TTL pruning are identical to TranslatorDemo — only the prefix differs.

---

## 5. The bilingual interface (`i18n.js`)

This is the one piece of machinery TranslatorDemo does not have.

- **Two dictionaries**, `vi` and `en`, keyed by short string ids (`hero.title`, `btn.start`,
  `note.meetingNeedsSpeech`, …). `vi` is the source of truth for what strings exist; `en` mirrors it.
- **Cookie `vi_uilang`**, values `vi` | `en`, `max-age` one year, `path=/`. Default when unset or
  invalid: **`vi`**.
- **`getLang()` / `setLang(lang)`** read and write the cookie and set `document.documentElement.lang`.
- **`t(key)`** returns the string for the current language, falling back to the key itself so a
  missing id is visible rather than blank.
- **`tf(key, params)`** is `t()` plus `{name}` placeholder substitution — used for runtime strings
  that embed a language label (e.g. *"Speak {a} or {b} …"*).
- **`applyStatic(root=document)`** fills every element carrying a `data-i18n` attribute
  (`textContent`) and every `data-i18n-ph` attribute (`placeholder`). Safe to call repeatedly; it
  runs once at boot and again on every toggle.

**Markup contract.** Static text in `index.html` carries `data-i18n="<key>"` (or
`data-i18n-ph="<key>"` for input placeholders) and ships its Vietnamese default as the literal
element text, so the page reads correctly even before JavaScript runs.

**Runtime strings** — status labels, notes, button toggles ("Mute"/"Unmute"), "(you)", "You:",
"Connecting…", "Copied", the engine prompts and the disabled/offline reasons — go through `t()` /
`tf()` in `translator.js`, `ui.js`, `gpt-engine.js` and `speech.js` rather than being written in
English.

**The toggle.** A `#vi-uilang` segmented control (reusing the shared `.tr-tabs` / `.tr-tab` classes)
holds two buttons, `data-uilang="vi"` and `data-uilang="en"`. Clicking one calls `setLang`, repaints
the `is-on` state, calls `applyStatic()`, and re-renders the runtime strings currently on screen (the
status line if a session is live, otherwise the mode pane and any capability note). At boot the app
calls `applyStatic()` and paints the toggle before the room is shown, so the first paint is already
in the saved language.

### Vietnamese-first defaults (`translator.js` → `restoreChoices`)

The in-person speakers default to **Vietnamese** (`sideA`) and **English** (`sideB`) when those codes
exist in the language list, still honouring the `tr_side_a` / `tr_side_b` cookies a returning visitor
set. The meeting-mode "Your language" select defaults the same way via `tr_lang`.

### GPT-only (`translator.js`, `gpt-engine.js`)

`ENGINES` contains only `gpt`; `state.engine` is fixed to `"gpt"` and there is no engine tab row or
blurb element, and no saved-engine restore. `needsSpeech(engine, mode)` still returns `false` only
for GPT in person, so:

| | In person | Online meeting |
| --- | --- | --- |
| **Needs Azure Speech?** | no (model hears and speaks) | yes (neural voices read translations aloud) |
| **Needs database (relay)?** | no | yes |
| **Needs Azure OpenAI (realtime)?** | yes | yes |

`unavailableReason()` maps a missing capability to a localised note: `note.gptOff` (no realtime),
`note.meetingNeedsSpeech` (meeting without Speech), `note.meetingNeedsDb` (meeting without database).

### Simultaneous — face to face *and* in a meeting

Both modes use a **live WebSocket** so the translated voice starts while you are still talking
rather than after you stop: `stream.py` + `WS /gpt/stream` face to face, and `room.py` +
`WS /gpt/room` in a meeting, where each participant's voice reaches everyone else in their own
language. The mechanism is TranslatorDemo's and is specified there — §3 (the flows), §4 (both
socket protocols), §6 (`stream.py`, `room.py`) and §7 (the `simultaneous()` / `meetingLive()`
engine exports and the shared `startLive()` fallback).

Only the strings differ here: `startInPerson()` and `startMeeting()` report a fallback through
`i18n.t("note.liveFallback")` / `i18n.t("note.liveMeetingFallback")`, and the live engines read
their caption labels and status lines from the dictionaries. The keys the live paths add, which
must exist in **both** `vi` and `en`:

| Key | Used for |
| --- | --- |
| `caption.heard` | the row showing what the microphone heard |
| `caption.interpreter` | the row showing the translation |
| `caption.someone` | a speaker whose name has not arrived on the roster yet |
| `status.listening` · `status.speaking` | the live status line |
| `note.liveFallback` | the in-person bridge failed; dropped to the one-shot path |
| `note.liveMeetingFallback` | the live room failed; dropped to the one-shot path |
| `note.streamEnded` | the in-person socket closed mid-session |
| `note.meetingEnded` | the room socket closed mid-session |
| `engine.speakLive` | the "just talk, both of you" note, formatted with both language labels |
| `engine.speakLiveRoom` | the same note for a live meeting |
| `engine.aloneLive` | you are the only one in the room yet |

This matters more here than in TranslatorDemo: with no Azure Speech engine to switch to, the live
socket and the one-shot path are the app's *only* two options in either mode.

A live meeting **still reports `needsSpeech: true`**, even though the socket half needs no Speech at
all. The room also writes every utterance to the relay so that participants using TranslatorDemo's
Azure Speech engine in the same room still hear it, and reading *their* utterances aloud needs a
Speech token. See TranslatorDemo §7 and §11.

**Mixed rooms need the database in both directions.** `room.py` builds its language set from the
union of the socket participants *and* `store.room_languages(code)`, so a participant who is only a
presence row still gets a session aimed at their language. This app is the likelier half of a mixed
room — a Vietnamese speaker here and an English speaker on TranslatorDemo's Azure Speech engine —
and without that union the pair is **one-way**: the Azure side is heard and never answered. With
the database down the union degrades to socket participants only, which is exactly the GPT-to-GPT
case, so nothing breaks that was working. That degradation catches bare `Exception` rather than
this repo's usual `RELAY_ERRORS` tuple, because it runs first in the reconcile cycle and anything
escaping it would skip the whole cycle — no sessions for anyone, silently. See TranslatorDemo §6.

---

## 6. Degradation

- **Realtime unconfigured** → the whole app shows the "not configured" empty state (`#tr-disabled`),
  itself localised.
- **Server unreachable at boot** → the "can't reach the server" state (`#tr-offline`) with a retry.
- **Speech configured but database down** → in-person works; meeting mode is disabled with
  `note.meetingNeedsDb`. A capability that is unavailable disables only itself.
- **No `gpt-realtime-translate`, or WebSockets blocked** → `simultaneous` comes back false (or the
  socket refuses), and **both** modes silently drop to the one-shot path with a
  `note.liveFallback` / `note.liveMeetingFallback`. Translation still works; it just waits for you
  to finish.
- **More than one gunicorn worker, or more than one App Service instance** → a live meeting room
  splits across processes and neither half hears the other, with no error anywhere. The startup
  command therefore runs `--workers 1 --threads 32`. See TranslatorDemo §9.

No new environment variables of its own. The app reuses the shared `AZURE_OPENAI_*` (realtime),
`AZURE_SPEECH_*` and `DATABASE_URL` already set for TranslatorDemo.
Both `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` and `AZURE_OPENAI_REALTIME_DEPLOYMENT` name
deployments on the same resource; either alone enables the app, but with only the translate
deployment set there is no fallback, so a model failure surfaces as `502`.

**Realtime runs on a primary/backup pool** (`AZURE_OPENAI_BACKUP_*`), shared verbatim with
TranslatorDemo — `realtime.py`, `stream.py` and `api.py` are byte-identical between the two apps
and must stay that way. The backup carries only the conversational deployment, so the live
translate path does not fail over to it; see TranslatorDemo §*Resource failover, and the one thing
it does not cover* for the full behaviour table.

---

## 7. Known gaps

- The browser capture/playback half is untested against real microphones (no headless audio here) —
  same caveat as TranslatorDemo.
- **Echo is unmeasured.** The live paths keep the microphone open while the interpreter
  speaks, so they depend on the browser's echo cancellation; without headphones the opposite session
  may hear the translation and translate it back. A live meeting is worse, since several voices may
  be playing at once. See TranslatorDemo §11.
- **A translation session left idle more than ~10 s goes permanently mute** — it keeps captioning
  and never speaks again, with no error. `stream.py`'s `_Timeline` prevents it by filling the gap
  with silence, which costs input-audio tokens while nobody is talking. See TranslatorDemo §6,
  finding 6.
- **Rooms live in process memory**, so the deployment cannot scale out. See §6 and
  TranslatorDemo §9.
- **A participant who is only in the database is picked up on a 2 s poll**, not a notification
  (`RELAY_LANGS_TTL`), so a mixed room takes a moment plus one session open to start flowing both
  ways. See TranslatorDemo §6.
- **A listener that falls more than `MAX_PENDING` frames behind is dropped, not resynchronised** —
  the browser has to reconnect. Right for audio, hard on a briefly terrible connection. See
  TranslatorDemo §6.
- **One participant's backpressured model socket stops *their own* other sessions being warmed**,
  so those can cross the 10 s cliff. Warming runs per participant, which contains the damage to
  one person, and `SEND_TIMEOUT` bounds it rather than letting it run indefinitely. See
  TranslatorDemo §11, gap 18.
- The `en` dictionary must be kept in step with `vi`; a key added to one and not the other falls back
  to the raw key id on screen.
- Long single-breath clips (over ~7 s) can lose their last few words on the translation model, and
  about one call in a hundred falls through to the conversational fallback — which, with no Azure
  Speech engine to switch to here, is the only safety net. See TranslatorDemo §11. VAD-cut
  utterances are unaffected.


---

## Speech runs on a pool (primary + backup)

Browser speech recognition and translation is served by **`speech.py` (token minting for the Azure engine)**, which holds no key of its own: it is a thin wrapper over the
platform pool in **`webapp/speech_pool.py`**. That pool holds two interchangeable Azure AI Speech
resources and moves between them by itself.

| Role | Resource | Region | Subscription |
| ---- | -------- | ------ | ------------ |
| primary | `PhuAzureSpeech` (`AI-Hub`) | `centralus` | MSFT Employee 150 with limit |
| backup | `SpeechCentralUS` (`AI_150NoLimit`) | `centralus` | 150 credit with pay, no limit |

**This is a repair, not a precaution.** The primary's subscription is disabled, so its `issueToken`
answers **401** — measured, not assumed. Before the pool existed this app read `AZURE_SPEECH_KEY`
directly and had therefore lost its Azure recognition engine, in production, with nothing anywhere reporting it. Six apps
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

`/vietnamese/speech/config` → `speechResources` publishes one row per resource: `name`, `role`, `region`, `healthy`, `cooldownSeconds`,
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
