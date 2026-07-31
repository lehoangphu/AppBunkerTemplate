# TranslatorDemo

**Talk in your language. Everyone else hears theirs.**

Live at <https://appbunker.org/translatordemo> · source in `webapp/translatordemo/`

This document describes how the app works today, in enough detail to rebuild it from
scratch. It is the specification, not a tour — where a number or a name is load-bearing, it
says so.

> **Keep this file current.** Any change to how the TranslatorDemo behaves must be reflected
> here and mirrored to `Q:\g\documentation\translatordemo.md`. See
> [Keeping this document honest](#keeping-this-document-honest).

---

## 1. What it does

Two people who don't share a language can talk, either sitting at one device or joining a
room from anywhere in the world. Two independent engines do the translating, and each works
in both situations — four combinations in all.

|  | **In person** — one device, two people | **Online meeting** — many devices, many people |
|---|---|---|
| **Azure Speech** | One recognizer auto-detects which of the two chosen languages is being spoken and speaks the other back. | Everyone joins a room code, speaks their own language, and hears everyone else in theirs. |
| **GPT realtime** | A live bridge translates **while you are still talking**, like a human interpreter. | The model translates each utterance into every language present; the relay carries text and each browser reads it aloud. |

The two engines are genuinely different trade-offs, which is why both exist:

- **Azure Speech** is fast (sub-second) and no audio ever leaves the browser — only text
  crosses the server. It translates literally.
- **GPT realtime** handles idiom, register and tone far better. Face to face it is
  **simultaneous** — the translated voice starts roughly three seconds behind you and stays
  there, rather than waiting for you to finish. In a meeting it works an utterance at a time and
  costs 2–4 seconds, because the relay carries whole translated utterances to every language.

Both engines write into **the same room-scoped relay**, so a meeting can mix them: one
participant on Azure Speech and another on GPT realtime still see and hear each other.

The page renders **standalone** — it extends the bare `base.html`, so opening
`https://appbunker.org/translatordemo` directly shows only the TranslatorDemo, with no site masthead or
sibling navigation. The home launcher (`/`) embeds this same URL in an iframe beneath its masthead
and counts each load in the `home_app_opens` table; both are external to the app and require nothing
from it. See the repo's `AGENTS.md` ("The home launcher and app catalog").

---

## 2. Where everything lives

```
webapp/translatordemo/
  __init__.py                    blueprint + the page route; imports api last
  api.py                         every JSON endpoint
  realtime.py                    Azure OpenAI realtime client (server-side)
  stream.py                      the simultaneous in-person bridge (WebSocket)
  speech.py                      Azure AI Speech config + token minting
  store.py                       relay reads/writes, input cleaning, TTL pruning
  schema.py                      the three tables, created lazily
  languages.py                   the language table — the single source of truth
  translatordemo.md                  this document
  templates/translatordemo/
    index.html                   the whole page; extends the bare base.html (renders standalone)
  static/css/
    translator.css               all styling, every class prefixed .tr-
  static/js/
    translator.js                entry point: boot, tabs, session lifecycle
    shared.js                    BASE, wsUrl, cookies, fetch wrappers, the one AudioContext
    ui.js                        the only module that touches the DOM
    speech.js                    Speech SDK loading, token refresh, TTS queue
    capture.js                   microphone → utterance segmentation (GPT batch path)
    stream-capture.js            microphone → continuous PCM frames (GPT live path)
    pcm-worklet.js               AudioWorklet: frames + loudness, nothing else
    player.js                    gap-free scheduled playback of streaming PCM
    voice.js                     male/female pitch estimate for voice matching
    meeting.js                   engine-agnostic room half: presence, polling, playback
    azure-engine.js              Azure Speech engine: inPerson() + meeting()
    gpt-engine.js                GPT realtime engine: simultaneous() + inPerson() + meeting()
```

Nothing else in the repo is TranslatorDemo-specific except three lines in `webapp/app.py`
(`app.register_blueprint(translatordemo_bp)` and the `register_stream(sock, …)` call, plus the
`Sock(app)` the whole site shares), one entry in `webapp/registry.py`, and `websockets==17.0`
plus `flask-sock==0.7.0` in `webapp/requirements.txt`.

### Blueprint wiring

```python
# webapp/translatordemo/__init__.py
bp = Blueprint("translatordemo", __name__, url_prefix="/translatordemo",
               template_folder="templates", static_folder="static")

@bp.route("/", strict_slashes=False)          # both /translatordemo and /translatordemo/ serve the page
def index():
    return render_template("translatordemo/index.html")

from .api import register_api                  # deferred: the blueprint must exist first
register_api(bp)
```

The `from .api import register_api` sits at the **bottom of the file on purpose**. `api.py`
imports nothing from `__init__`, but the deferred import keeps the ordering obvious and stops
a future edit from creating a cycle.

---

## 3. Architecture

### The shape of it

```mermaid
flowchart TB
    subgraph B["Browser"]
        UI["translator.js — tabs, lifecycle"]
        AZ["azure-engine.js"]
        GP["gpt-engine.js"]
        CAP["capture.js + pcm-worklet.js"]
        STC["stream-capture.js + player.js"]
        SPK["speech.js — SDK, token, TTS queue"]
        MTG["meeting.js — presence + polling"]
    end

    subgraph S["Flask server"]
        API["api.py"]
        STR["stream.py"]
        RT["realtime.py"]
        SP["speech.py"]
        ST["store.py → schema.py"]
    end

    subgraph A["Azure"]
        SPEECH["AI Speech — STT / translate / neural TTS"]
        OAI["Azure OpenAI realtime — WebSocket"]
        PG[("PostgreSQL — 3 ephemeral tables")]
    end

    UI --> AZ & GP
    AZ -->|"SDK, browser-side"| SPEECH
    GP --> CAP & STC
    CAP -->|"raw PCM16 24 kHz"| API
    STC <-->|"WebSocket: PCM up, PCM down"| STR
    STR -->|"2 translation sessions"| OAI
    API --> RT -->|"wss + api-key"| OAI
    SPK -->|"token"| API --> SP -->|"issueToken"| SPEECH
    SPK -->|"synthesize"| SPEECH
    AZ & GP --> MTG -->|"poll 250 ms"| API --> ST --> PG
```

### Why the GPT path runs on the server

This is the single most important design constraint, and it was established the hard way.

**The browser cannot reach Azure realtime on this resource at all.**

- WebSocket with subprotocol authentication → **401**.
- WebRTC with a freshly minted ephemeral client secret *and* a valid SDP offer → **401**.

An earlier attempt returned `400 Offer did not have an audio media section`, which was
misleading: SDP validation runs *before* authentication, so a malformed offer masks the 401.
Once the offer was valid, the 401 appeared.

Only the real subscription key is accepted, and that key must never reach a browser. So the
browser's job is reduced to cutting the microphone into whole utterances and POSTing them;
`realtime.py` makes the model call. **Do not re-probe this** — it cost a lot of time to
establish.

### The four flows

**Azure Speech, in person** — everything happens in the browser. One
`TranslationRecognizer` is configured with both languages as targets and
`AutoDetectSourceLanguageConfig` over both locales, with continuous language identification.
When a phrase finalises, the detected locale decides direction, the opposite language's
translation is read out of the result, and `speech.js` synthesises it. The server is never
called except to mint a token.

**Azure Speech, meeting** — one recognizer with the speaker's locale as source and *every
other language* as a target. Interim results are throttled to `/voice/partial`; final results
POST to `/voice/utterances` carrying all translations at once. Everyone polls, picks the
translation for their own language, and speaks it.

**GPT realtime, in person** — a **live WebSocket bridge**, `stream.py`. `stream-capture.js`
streams the microphone up continuously as PCM frames; the server holds **two** translation
sessions, one per direction, and feeds both the same audio; translated speech comes back down the
same socket and `player.js` schedules it gap-free. **The translation starts while the person is
still talking** — measured at 2.4 s into a clip whose speaker carried on to 8.8 s. Nothing is
segmented on the client, because segmenting is precisely what used to make it wait.

If the bridge cannot be opened (no `gpt-realtime-translate` deployment, WebSockets blocked by a
proxy, the model refusing the session), the client falls back to the **one-shot** path below, so
this combination never simply stops working. **This combination needs no Azure Speech at all** —
the model both hears and speaks.

**GPT realtime, in person (fallback)** — `capture.js` cuts an utterance and POSTs raw PCM to
`/gpt/translate?source=A&target=B`. Because both languages are named, the server translates in
whichever direction was actually spoken. It answers with **audio**, returned as base64 WAV and
played directly. The microphone is paused while the answer plays, or the reply would be captured
as a new utterance. This is what shipped first, and it is why the reply used to arrive only after
you stopped speaking.

**GPT realtime, meeting** — the same capture, POSTed to `/gpt/utterance`. The server
heartbeats presence (so the speaker never expires while the model is thinking), works out
which languages the room needs, translates into each of them, stores the result in the
relay, and returns it. Playback uses **Azure neural voices**, not the model — synthesising N
languages server-side per utterance would be slow and expensive.

---

## 4. HTTP API

Everything is under `/translatordemo`. There is no authentication — anyone with the URL can use
it, which is a deliberate simplification for a prototype and a real consideration before wider
release.

| Method | Path | Purpose |
|---|---|---|
| GET | `/translatordemo/` | The page |
| GET | `/translatordemo/speech/config` | Page bootstrap — **all five capability flags** |
| POST | `/translatordemo/speech/token` | Mint a ~10 minute Speech token |
| GET | `/translatordemo/gpt/config` | GPT capability report |
| WS | `/translatordemo/gpt/stream` | In person, live: PCM up, translated **speech** down, both directions |
| POST | `/translatordemo/gpt/translate` | In person, one shot: PCM in, translated **speech** out |
| POST | `/translatordemo/gpt/utterance` | Meeting: PCM in, fan out to every language, relay it |
| POST | `/translatordemo/voice/utterances` | Relay a finished utterance |
| GET | `/translatordemo/voice/utterances` | Poll utterances after a cursor |
| POST | `/translatordemo/voice/partial` | Upsert this client's live phrase |
| GET | `/translatordemo/voice/partials` | Poll everyone's live phrases |
| POST | `/translatordemo/voice/presence` | Heartbeat, returns the roster |
| POST | `/translatordemo/voice/leave` | Leave immediately (`sendBeacon`) |
| GET | `/translatordemo/static/<path>` | App assets |

### `GET /speech/config`

Despite the name this is **the page's bootstrap**, and the client fetches nothing else at
boot. It carries every capability flag:

```json
{
  "enabled": true,          // Azure Speech key + region are set
  "region": "centralus",    // null when disabled
  "realtime": true,         // Azure OpenAI endpoint + key + a deployment are set
  "simultaneous": true,     // the gpt-realtime-translate deployment specifically
  "relay": true,            // a database connection string is configured
  "defaultRoom": "main",
  "languages": [ { "code": "en", "label": "English", "locale": "en-US",
                   "translation": "en",
                   "voices": { "default": "...", "female": "...", "male": "..." } } ]
}
```

`simultaneous` is `realtime.translates()` — deliberately narrower than `realtime`, because the
live bridge needs the **translation** model and the one-shot path is happy with either. It is what
`startInPerson()` checks before trying the socket.

> **Note.** `/gpt/config` exists to satisfy the repo convention that every app reports its own
> capabilities, and it is what health checks should hit. The page itself does **not** call it —
> `realtime` on `/speech/config` is what drives the GPT tab. If you rebuild this, either keep
> both or collapse them into one `/config`; don't leave the client reading a flag from an
> endpoint whose name implies a different engine.

### `POST /speech/token`

No body. `200 {"token": "...", "region": "centralus"}`, or `503` when Speech is unconfigured,
or `502` when the upstream token service fails. The subscription key never leaves the server;
the browser refreshes this every 8 minutes against a ~10 minute lifetime.

### `GET /gpt/config`

```json
{ "enabled": true, "speaks": true, "simultaneous": true, "relay": true,
  "defaultRoom": "main", "languages": [...] }
```

`enabled` is the realtime model; **`speaks` is Azure Speech**, because GPT meeting mode needs a
neural voice to read translations aloud; `simultaneous` is the translation deployment on its own.
They are separate so losing one doesn't disable the others.

### `WS /gpt/stream` — in person, live

The simultaneous path. A WebSocket, not HTTP, because the audio has to flow in both directions at
once for the whole conversation.

**Up the socket**

| Frame | Meaning |
|---|---|
| `{"type":"start","source":"<code>","target":"<code>"}` | Must be first. Anything else and the socket is dropped. |
| binary | Raw PCM16 @ 24 kHz mono, ~100 ms per frame |
| `{"type":"stop"}` | End the session (closing the socket does the same) |

**Down the socket**

| Frame | Meaning |
|---|---|
| `{"t":"ready","targets":["en","vi"]}` | Both sessions are live — do not send audio before this |
| binary | PCM16 @ 24 kHz mono to play immediately |
| `{"t":"gap","ms":n}` | Leave a pause this long before the next audio |
| `{"t":"heard","text":"…"}` | What the microphone heard, in whatever language it was said |
| `{"t":"said","lang":"en","text":"…"}` | A translation, delta by delta, as it is spoken |
| `{"t":"error","error":"…"}` | Fatal — the client falls back to `/gpt/translate` |

Errors are reported as an `error` frame and then the socket closes; there is no status code to
return. Refusals: an unknown `target`, no `gpt-realtime-translate` deployment, or the model
declining the session. `source` may be omitted or equal to `target`, in which case **one** session
opens instead of two.

The bridge is stateless and unauthenticated, so it is bounded: frames larger than
`MAX_FRAME_BYTES` (2 s of PCM) are dropped, and a session is cut at `MAX_SESSION_SECONDS`
(15 minutes). See §6 (`stream.py`).

### `POST /gpt/translate` — in person

The one-shot fallback for the socket above. Body is **raw 24 kHz mono PCM16**,
`Content-Type: application/octet-stream`. No transcoding happens on either side; this is the
format the model wants.

| Query | Required | Meaning |
|---|---|---|
| `target` | yes | Language code to answer in. Unknown → `400` |
| `source` | no | The other language. Supplying it enables bidirectional mode |
| `voice` | no | Model voice, default `alloy`. **Only used by the fallback model** — `gpt-realtime-translate` has no voice parameter |

When `source` is present and differs from `target`, bidirectional mode is on, so the translation
happens in whichever direction was actually spoken — exactly what two people sharing a device
need. On `gpt-realtime-translate` that means two concurrent sessions, one per direction, and the
one that produced text wins; on the fallback model the instructions name both languages instead.

```json
{ "heard": "Good morning everyone.",
  "text":  "Buenos días a todos.",
  "audio": "<base64 WAV>", "mime": "audio/wav", "deployment": "gpt-realtime-translate" }
```

`deployment` reports which model actually answered — `gpt-realtime-translate` normally,
`gpt-realtime-2.1` when the translation model was unavailable or refused the language.

`503` when realtime is unconfigured, `502` when the model call fails, `413` over 32 MB.

### `POST /gpt/utterance` — meeting

Same raw PCM body. **Returns `201`, not `200`.**

| Query | Meaning |
|---|---|
| `room` | Room code — folded server-side |
| `clientId` | This browser's id, so it can skip its own utterance on poll |
| `name` | Display name |
| `lang` | The **speaker's** language code |
| `voiceGender` | `male` \| `female`, carried to listeners |
| `pitchPct` | −30…30, carried to listeners |

Order of work matters: presence heartbeat **first** (its return value is the roster, so the
speaker cannot expire while the model is thinking), then compute targets, then call the model,
then store. The model call opens **one translation session per language in the room**, all at
once, so a four-language room costs about the same as a two-language one.

Returns the stored row plus `roster`. If nothing was recognised it returns
`200 {"skipped": true, "roster": [...]}` instead — a `200` here means *heard nothing*, which
is why the success case is `201`.

### The shared relay

Both engines use these, which is what lets a room mix engines.

**`POST /voice/utterances`** — JSON body `{clientId, fromName, sourceLang, sourceText,
translations, voiceGender, pitchPct, room}`. `sourceText` is required (`400` without it).
Returns `201` and the stored row.

**`GET /voice/utterances?after=<id>&room=<code>`** — returns a **bare JSON array**, not a
wrapped object. Oldest first, max 50, only rows newer than the cursor and inside the TTL.

**`POST /voice/partial`** → `204`. Empty `sourceText` **clears** the row rather than storing a
blank. **`GET /voice/partials?room=`** → bare array.

**`POST /voice/presence`** — `{clientId, name, lang, room}` → `{"roster": [{clientId, name,
lang}]}`. Prunes stale rows in the same transaction.

**`POST /voice/leave`** → `204`, always, even on failure — it is called via `sendBeacon` and
the response is never read.

### Errors

| Status | When |
|---|---|
| `400` | Unknown target language; missing `sourceText` |
| `413` | Body over `MAX_CONTENT_LENGTH` (32 MB) — **returned as JSON**, not Flask's HTML page |
| `502` | Speech token service or the realtime model failed |
| `503` | A capability is unconfigured, or the database is unreachable |

`RELAY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)` — **the `RuntimeError` is
essential.** `db.get_engine()` raises it when no connection string is set, so catching only
SQLAlchemy errors turns a missing database into a 500 HTML page from every relay route, which
breaks JSON clients.

---

## 5. Database

Three tables, all prefixed `translatordemo_` per the repo-wide rule that every app namespaces its
tables. Nothing here is durable history.

```mermaid
erDiagram
    translatordemo_utterances {
        int id PK "autoincrement — doubles as the poll cursor"
        string room "indexed"
        string client_id "so a client can skip its own row"
        string from_name
        string source_lang
        text source_text
        text translations "JSON as text, portable across backends"
        string voice_gender
        int pitch_pct
        datetime created_at "indexed, TTL 30s"
    }
    translatordemo_presence {
        int id PK
        string room
        string client_id
        string name
        string lang
        datetime last_seen "TTL 12s"
    }
    translatordemo_partials {
        int id PK
        string room
        string client_id "one row per client"
        string from_name
        string source_lang
        text source_text
        text translations
        datetime updated_at "TTL 6s"
    }
```

### Two design rules that matter

**Every write prunes expired rows in the same transaction.** There is no cron job, no
background worker and nothing to coordinate between gunicorn workers. Rows simply stop being
returned and get deleted by whoever writes next.

**The schema is created lazily and tolerates a race.** `ensure_schema()` runs on the first API
call, not at import, so the app still starts and serves pages when the database is
unreachable. Several workers can race on first request, so a `SQLAlchemyError` from
`create_all` is swallowed if the tables now exist.

### TTLs

| Constant | Value | Why |
|---|---|---|
| `UTTERANCE_TTL` | 30 s | Long enough to survive a slow poll, short enough that a late joiner isn't buried |
| `PRESENCE_TTL` | 12 s | 4× the 3 s heartbeat, so one dropped beat doesn't evict anyone |
| `PARTIAL_TTL` | 6 s | Live text is worthless once stale; ghosts must disappear quickly |
| `UTTERANCE_PAGE_SIZE` | 50 | Bounds a poll after a stall |

Input caps: name 40, lang 16, text 2000, clientId 64, room 24, pitch ±30.

### Room codes — both sides must fold identically

```python
_ROOM_SEPARATORS = re.compile(r"[^a-z0-9]+")
code = _ROOM_SEPARATORS.sub("-", value.strip().lower()).strip("-")
return code[:MAX_ROOM].strip("-") or DEFAULT_ROOM
```

```javascript
const code = raw.replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
return code.slice(0, 24).replace(/-+$/, "") || state.config.defaultRoom;
```

`Team 42`, `TEAM--42` and `team_42` all fold to `team-42`. **Each run of unsafe characters
collapses to a single hyphen** — an earlier version replaced characters one-for-one, so
`TEAM--42` became `team--42` and the share link pointed at a different room than the one the
request landed in. The trailing `.strip("-")` after truncation matters too: a code cut at 24
characters can end on a hyphen.

If you change one side, change the other, and test them against each other with the same
inputs.

---

## 6. Server modules

### `speech.py`

Reads `AZURE_SPEECH_KEY` / `SPEECH_KEY` and `AZURE_SPEECH_REGION` / `SPEECH_REGION`.
`is_enabled()` requires **both**. `mint_token()` POSTs to
`https://{region}.api.cognitive.microsoft.com/sts/v1.0/issueToken` with the key in
`Ocp-Apim-Subscription-Key` and returns the token — valid roughly ten minutes. Raises
`SpeechError` on any failure; the API layer turns that into a `502`.

### `languages.py`

The single source of truth. Adding a language is a one-line change to `_TABLE` and nothing
else.

```python
# code, label, recognition locale, translation target, female voice, male voice
("en", "English",            "en-US", "en",      "en-US-JennyNeural",   "en-US-GuyNeural"),
("vi", "Vietnamese",         "vi-VN", "vi",      "vi-VN-HoaiMyNeural",  "vi-VN-NamMinhNeural"),
("es", "Spanish",            "es-ES", "es",      "es-ES-ElviraNeural",  "es-ES-AlvaroNeural"),
("fr", "French",             "fr-FR", "fr",      "fr-FR-DeniseNeural",  "fr-FR-HenriNeural"),
("zh", "Chinese (Mandarin)", "zh-CN", "zh-Hans", "zh-CN-XiaoxiaoNeural","zh-CN-YunxiNeural"),
("ja", "Japanese",           "ja-JP", "ja",      "ja-JP-NanamiNeural",  "ja-JP-KeitaNeural"),
("ko", "Korean",             "ko-KR", "ko",      "ko-KR-SunHiNeural",   "ko-KR-InJoonNeural"),
("de", "German",             "de-DE", "de",      "de-DE-KatjaNeural",   "de-DE-ConradNeural"),
```

**Four identifiers per language, and they genuinely differ.** Chinese recognises as `zh-CN`
but translates to `zh-Hans`. Do not collapse them: `code` is our canonical key everywhere,
`locale` goes to the recognizer, `translation` goes to `addTargetLanguage()` *and* is the key
results come back under.

`targets_for(codes, exclude)` returns de-duplicated `(code, label)` pairs for a room minus the
speaker — this is what decides which languages the model is asked for.

### `realtime.py`

The whole GPT integration. **Two different Azure models, two different protocols.** The
purpose-built translation model is preferred; the conversational one is the fallback.

| Function | Purpose |
|---|---|
| `is_enabled()` | endpoint + key + at least one deployment (either kind) |
| `translates()` | endpoint + key + the translation deployment specifically |
| `deployments()` | the conversational fallback deployments |
| `translate_deployment()` | the `gpt-realtime-translate` deployment name |
| `translate_to_speech(pcm, *, target_label, source_label, pair_label, voice, target_code, source_code)` | one target, audio + text back |
| `translate_to_texts(pcm, *, targets, source_code)` | many targets, text only |
| `wav_bytes(pcm)` | wrap PCM16 in a WAV header so the browser can `decodeAudioData` it |
| `active_deployment()` | which deployment last worked |

Both public functions try the translation model first and fall through to the conversational
model on **any** failure — unless no conversational deployment is configured, in which case the
error is raised. The fall-through is **logged at warning level**: the caller still gets an
answer, so a transient failure would otherwise degrade translation quality silently, and face to
face the fallback occasionally replies in the wrong language. Audio bounds are checked before
either path: minimum 200 ms (below that there is no speech), maximum 30 s.

#### Path A — `gpt-realtime-translate` (preferred)

Connection: `wss://{host}/openai/v1/realtime/translations?model={deployment}`, real key in an
`api-key` header, **no `api-version`**. This is *not* the ordinary realtime path, which rejects
this model with `400 OperationNotSupported`.

Session shape — far smaller than the conversational one:

```python
{ "audio": { "input":  { "transcription": {"model": "whisper-1"} },
             "output": { "language": "<ISO 639-1>" } } }
```

There are **no** `instructions`, no `voice`, no `output_modalities`, no `turn_detection`. The
source language is detected automatically — `audio.input.language` is rejected as an unknown
parameter, as is `audio.output.voice`. `audio.output.language` must be a **single** code; an array
is refused. 58 targets are accepted, covering all eight languages the app offers.

Flow: `session.update` → repeated `session.input_audio_buffer.append` (note the `session.` prefix —
a different event from the conversational `input_audio_buffer.append`) → read until the turn ends.
There is no commit and no `response.create`; translation is continuous.

Events back, all `session.`-prefixed and **none of them `.done`**:

| Event | Carries |
|---|---|
| `session.input_transcript.delta` | what was said, in the source language |
| `session.output_transcript.delta` | the translation |
| `session.output_audio.delta` | the translation spoken, PCM16 24 kHz mono |

Each output event carries `elapsed_ms`, a position on the *input* timeline.

#### Path B — `gpt-realtime-2.1` (fallback)

Connection: `wss://{host}/openai/v1/realtime?model={deployment}` with the real key in an
`api-key` header.

Session shape:

```python
{ "type": "realtime",
  "instructions": "...",
  "output_modalities": ["audio"] | ["text"],
  "audio": { "input": { "format": {"type": "audio/pcm", "rate": 24000},
                        "turn_detection": None,                       # we commit turns ourselves
                        "transcription": {"model": "whisper-1"} },
             "output": { "format": {...}, "voice": "alloy" } } }        # only when audio_out
```

Then: `session.update` → chunked `input_audio_buffer.append` → `input_audio_buffer.commit` →
`response.create` → read events until `response.done`.

#### Seven findings that the implementation depends on

These were established empirically and are expensive to rediscover.

**1. Match event names by suffix, never equality.** The prefixes change between API versions.
The code matches `endswith("audio.delta")`, `endswith("audio_transcript.done")`,
`endswith("input_audio_transcription.completed")`. Tolerant matching is what makes it work
across versions.

**2. The transcript arrives on its own schedule (path B).** Whisper's
`input_audio_transcription.completed` is independent of the response and can land *after*
`response.done` — fast replies routinely win that race. Breaking out on `response.done` loses
it, and the utterance gets reported as unrecognisable when it was heard perfectly.
`_await_transcript()` does a bounded 5 s grace read, bounded because a genuinely silent clip
never produces the event at all.

**3. The conversational model does not reliably emit valid JSON.** Asked for a minified JSON
object, the same prompt returned `({"vi":"…"})` on some calls and `vi":"…` — *no opening brace at
all* — on roughly a quarter. This was confirmed by dumping the raw event stream, so it is the
model's output and not delta loss. It is a speech-first model; never depend on a leading token
from it.

The fix: ask for **one `code: value` line per language** and parse defensively.
`_parse_translations()` tries JSON first (in case it arrives intact), then line-by-line, then
salvages — when exactly one target and one unclaimed line are left over, they can only belong
to each other. This took meeting fan-out reliability from ~75% to 12/12. **Path A removes the
problem entirely**: one language per session, nothing to parse.

**4. Ending a translation turn is the hard part, and trailing silence is the only lever.** Path A
has no `.done` event and no way to ask for the turn to end. The model works off the *audio
timeline*, so it flushes its final segment only once it has heard silence past the end of the
utterance — waiting longer on our side does nothing at all. Measured on a 7.8 s clip: 2.5 s of
trailing silence completed the sentence 1 time in 3, 4 s completed it 3 times in 3, and an 8 s
idle window with a short tail was **still** truncated.

`_tail_seconds()` therefore scales the tail with the clip — `TAIL_RATIO` 0.5 of its length,
clamped to `TAIL_MIN_SECONDS` 1.5 s and `TAIL_MAX_SECONDS` 4.0 s — and `_translate_once()` ends
the turn when every stream that has started has reached 90 % of everything sent *and*
`TRANSLATE_IDLE` (1.0 s) has passed with no events. A clip with no speech in it produces no output
events at all, so that test never arms; `TRANSLATE_SILENT_IDLE` (3.5 s) is the backstop that stops
it hanging.

**Text and audio are independent streams with their own `elapsed_ms`, and the slowest one has to
decide.** Tracking a single position for both lets a finished transcript end the turn while the
audio is still in flight — which returns a perfectly good translation with nothing to play, and
logs nothing, because as far as the code is concerned the call succeeded. `_advance()` keeps
`text_ms` and `audio_ms` apart and the exit test takes the `min` of the streams that have
started. It costs nothing in the common case: audio leads text, so text is what the wait was
already gated on (measured median 5.1 s either way).

**5. A session whose target *is* the language being spoken returns the transcript and no
translation at all.** This is what makes bidirectional in-person mode work without ever guessing
which language was spoken: `_speech_by_translation()` runs **both** directions concurrently and
the winner is simply the one that produced text. It is a deterministic test, not a heuristic.

The same behaviour gives meeting mode a free transcribe-only path: with no targets,
`_texts_by_translation()` opens one session pointed at the speaker's own language and keeps just
the transcript.

**6. Fan out concurrently, one session per language.** `_translate_all()` gathers them. Four
targets measured at 3.8 s wall clock against 3.3 s for one, so a busy room costs little more than
a quiet one.

**7. Budget 2–4 seconds per call, either path.** That is why App Service runs threaded workers
(§9). Path A's floor is ~2 s and a typical utterance lands at 4–5 s.

Thread safety: `_chosen` is a single atomic global rebind, and `asyncio.run()` builds a fresh
loop per thread, so both are safe under gunicorn's `gthread` worker.

### `stream.py`

The simultaneous bridge behind `WS /gpt/stream`. It reuses `realtime.py` only for its
configuration (`endpoint()`, `api_key()`, `translate_deployment()`, `TRANSLATE_PATH`,
`translates()`); the WebSocket conversation is its own, because it never ends a turn.

| Name | Purpose |
|---|---|
| `bridge(ws)` | One browser session end to end |
| `register_stream(sock, path)` | Attach `bridge` to a flask-sock `Sock` at `path` |
| `_open_translation(code)` | One translation session, already told which language to speak |
| `_pump(azure, client, lang, report_input, stop)` | Forward one session's output to the browser |
| `_Client` | The browser socket, with every send serialised behind one lock |
| `_peak(pcm)` | Loudest sample in a PCM16 buffer — the silence test |

| Constant | Value | Why |
|---|---|---|
| `SILENCE_PEAK` | 200 | Of 32767, ≈ −44 dBFS. The model emits exact zeros between phrases and speech peaks in the thousands |
| `MAX_GAP_MS` | 400 | The longest pause worth reproducing; real gaps run to whole seconds and replaying them is dead air |
| `HELLO_TIMEOUT` | 10 s | Wait for the browser's opening handshake |
| `RECEIVE_TIMEOUT` | 1.0 s | The browser read wakes up this often so an upstream close is noticed |
| `MAX_FRAME_BYTES` | 2 s of PCM | The browser sends ~100 ms frames; anything this size is not ours |
| `MAX_SESSION_SECONDS` | 900 | The route is unauthenticated and an idle socket keeps paying for two model sessions |

#### Five findings this module depends on

**1. Fed a continuous stream, the model interprets rather than translates.** This was the whole
point and it had to be measured, because the batch path's pause looks like a model limitation.
Against a paced 25 s clip the first audio delta arrived at `elapsed_ms=200`, and the English
rendering of Vietnamese speech that began at t=0.5 s started at **t=3.5 s, while the speaker was
still talking**, and stayed about three seconds behind for the rest of the clip.

**2. Two sessions on the same audio route themselves — nearly always.** A session whose target is
the language being spoken emits the transcript and **no audio at all** (§6, finding 5). So the
bridge opens **one session per direction**, feeds both every frame, and the output tracks come back
complementary. Neither the server nor the browser ever has to detect which language was spoken, and
there is nothing to switch.

It is a behaviour of the model, not a guarantee, and it is **not absolute**: in **1 of 16 measured
runs** the target-`vi` session rendered the Vietnamese input back as Vietnamese as well as
translating the English, and the leak reached the **audio**, not just the transcript — that run
returned 15.2 s of audio against ~9.5 s for the clean ones. When it happens the listener briefly
hears their own words repeated over the translation. Nothing server-side can prevent it: the leak
is audio, it streams ahead of the transcript that would identify it, and the bridge has no language
identification of its own. Accepted as a rare artefact rather than designed around — see §11.

**3. Both sessions emit a continuous full-length track, and most of it is silence.** 58–70 % of
deltas measured as digital silence. Forwarding it verbatim costs ~100 KB/s to say nothing, and
would replay the dead air while the other person is talking. Silent deltas are dropped, their
duration accumulated, and a single `{"t":"gap","ms":n}` sent when speech resumes — clamped to
`MAX_GAP_MS`, and **never before a session's first word** (a leading gap is just the model warming
up). A session that never speaks therefore sends literally nothing, which is what makes finding 2
free.

**4. Audio is binary, events are JSON, and the ordering is the contract.** A `gap` marker must
land before the audio it precedes. WebSocket delivery is ordered and the browser handles both in
the same `onmessage`, so nothing else is needed — but a design that batched or re-ordered frames
would break the timing silently.

**5. `ws.receive(timeout=…)` returns `None` on timeout and *raises* on close.** That is what lets
the main loop notice a session that ended on the Azure side. With `timeout=None` it would block
forever and need a second thread just to close the socket.

Threading: the main thread reads the browser and is the **only** writer to both Azure sockets; one
pump thread per Azure socket reads it and writes the browser. Two pumps share the browser socket,
so `_Client` serialises every send behind a `threading.Lock`.

`register_stream` derives the Flask endpoint name from the path
(`path.strip("/").replace("/", "_")`). flask-sock names the route after the decorated function, so
without this every app registering a socket collides on the same endpoint and **Flask refuses to
start** — `AssertionError: View function mapping is overwriting an existing endpoint function`.

### `store.py` and `schema.py`

Covered in §5. Every public function calls `ensure_schema()` first. `add_utterance()` also
deletes that client's partial in the same transaction — a final supersedes the live phrase it
came from. `upsert_partial()` is delete-then-insert rather than a dialect-specific upsert.

---

## 7. Client modules

Twelve ES modules, loaded as `<script type="module">`. `BASE` is derived from
`import.meta.url` (`new URL("../../", import.meta.url).pathname` → `/translatordemo/`), so nothing
hardcodes the mount path. `wsUrl(path)` builds on it, swapping `http`→`ws` and `https`→`wss` so
the socket follows the page's scheme.

| Module | Owns |
|---|---|
| `translator.js` | Boot, config load with retry, tabs, session lifecycle, cookies |
| `ui.js` | **Every** DOM reference — engines never query the document |
| `shared.js` | `BASE`, `wsUrl`, cookies, `postJSON`/`getJSON`/`postAudio`, the single `AudioContext` |
| `speech.js` | SDK import, token refresh, `synthesize()`, the serialised playback queue |
| `capture.js` | Microphone → utterance segmentation with an adaptive threshold |
| `stream-capture.js` | Microphone → continuous PCM16 frames, no segmentation at all |
| `pcm-worklet.js` | Audio-thread work only: 2048-sample frames + RMS |
| `player.js` | `PcmPlayer` — schedules streaming PCM gap-free along an AudioContext cursor |
| `voice.js` | Autocorrelation pitch estimate → `{gender, pitchPct}` |
| `meeting.js` | Presence, polling, playback — **engine-agnostic** |
| `azure-engine.js` | `inPerson()` and `meeting()` for Azure Speech |
| `gpt-engine.js` | `simultaneous()`, `inPerson()` and `meeting()` for GPT realtime |

### The engine contract

Each engine exports `inPerson(context)` and `meeting(context)`, both async, both returning a
session handle:

```javascript
{ supportsMute: boolean,
  async setMuted(value) { ... },   // only when supportsMute
  async stop() { ... } }           // must be idempotent-safe and always tear down
```

`context` carries `{config, byCode, speech, clientId, myCode, myName, room, voice, sideA,
sideB, onNote, onStatus}`. That uniformity is what lets `translator.js` treat the four
combinations identically.

An engine **may** also export `simultaneous(context)`, with the same signature and the same
handle. Only `gpt-engine.js` does. `translator.js` routes face-to-face sessions through:

```javascript
async function startInPerson(engine, context) {
  if (state.config.simultaneous && engine.simultaneous) {
    try {
      return await engine.simultaneous(context);
    } catch (error) {
      if (error && MIC_REFUSALS.includes(error.name)) throw error;
      ui.note(/* "…falling back…" */);
    }
  }
  return engine.inPerson(context);
}
```

`MIC_REFUSALS` is `NotAllowedError`, `NotFoundError`, `NotReadableError`, `SecurityError`. A
refused or missing microphone will refuse the fallback too, and retrying only prompts the person
twice for the same thing — every *other* failure (no socket, a proxy that blocks the upgrade, the
model declining) falls through to the one-shot path.

### Capability gating

```javascript
function needsSpeech(engine, mode) {
  return !(engine === "gpt" && mode === "inperson");
}
```

GPT face-to-face is the one combination that needs no Azure Speech — the model both hears and
answers. Everything else needs a token, for recognition or for playback.

`unavailableReason()` turns the three flags into one specific sentence per combination, and
the Start/Join button is disabled while a reason exists. Face to face never touches the relay,
so a missing database rules out **meetings only**.

### Boot

`loadConfig()` retries three times, 1.5 s apart. It deliberately does **not** reuse
`getJSON()`, because that folds a failed request and a negative answer into the same `null` —
exactly the ambiguity this page must not have:

- **request failed** → "Can't reach the server" + a retry button (a restarting dev server)
- **`enabled` and `realtime` both false** → "Voice translation isn't configured"

Telling these apart matters. Saying "not configured" when the server is merely restarting
sends you off editing environment variables for no reason.

`restoreChoices()` restores from cookies (`tr_engine`, `tr_mode`, `tr_lang`, `tr_side_a`,
`tr_side_b`, `tr_name`, `tr_voice`, `tr_room`). **A `?room=` link beats the cookie and forces
meeting mode** — someone is waiting in that room; that is the whole point of the link.

### Audio capture (GPT path)

**Two captures, deliberately.** The live path streams; the one-shot path segments.

`stream-capture.js` is the simpler of the two: an AudioContext pinned to 24 kHz, the same
`pcm-worklet.js`, and **no endpointing whatsoever** — every frame goes up the socket as it is
produced and the model decides where the sentences are. `getUserMedia` is asked for
`echoCancellation`, `noiseSuppression` and `autoGainControl`, because the translation now plays
out of the same speakers the microphone is listening to. It exposes `setPaused()` and `stop()`.
`downsample()` covers the case where the browser ignores the 24 kHz hint.

`capture.js` cuts the stream at natural pauses with an **adaptive** threshold:

```javascript
noise = noise === null ? rms : Math.min(rms, noise * 1.02 + 0.0005);
const startAt = Math.max(FLOOR_START, noise * START_OVER_NOISE);   // 0.02, 4×
const stopAt  = Math.max(FLOOR_STOP,  noise * STOP_OVER_NOISE);    // 0.012, 2.5×
```

It falls to a quiet room quickly and rises to a noisy one slowly, so a passing truck doesn't
permanently deafen the detector. A fixed threshold either clips quiet speakers in a silent
room or triggers constantly in a noisy one, and neither is recoverable from the UI.

| Constant | Value | Why |
|---|---|---|
| `PREROLL_FRAMES` | 6 (~250 ms) | Kept before onset so the first syllable is never clipped |
| `HANG_MS` | 700 | Silence that ends an utterance |
| `MIN_SEGMENT_MS` | 400 | Below this it's a cough |
| `MAX_SEGMENT_MS` | 15000 | Force a cut so a monologue still gets translated |

The worklet graph terminates in a **muted gain node** connected to the destination: a worklet
only runs while connected to the destination, but routing the microphone to the speakers would
howl.

Two failure modes are handled explicitly:

- `startCapture()` unwinds the stream *and* the AudioContext if anything after `getUserMedia`
  throws (loading the worklet is a network fetch). Without it the microphone stays open with
  no handle to close it, the tab keeps its recording light on, and each retry strands another
  context until the browser refuses to make more. `startStreamCapture()` does the same.
- Playback pauses capture on both engines' **batch** paths, or the translated reply is captured as
  a new utterance and the room talks to itself. **The live path cannot do this** — pausing the
  microphone while the interpreter speaks would deafen it for most of the conversation, which is
  the one thing simultaneous interpretation must not do. It relies on the browser's echo
  cancellation instead, and the page recommends headphones.

### Playback

Two players, matching the two capture paths.

`player.js` (`PcmPlayer`) is the live one. The model sends its voice as a run of small PCM16
chunks; playing each with a fresh `start()` at "now" would leave audible seams, so every chunk is
scheduled back-to-back along a cursor on the AudioContext clock. `enqueue(int16)` appends,
`gap(ms)` advances the cursor without any bytes (that is where the server's suppressed silence
goes), and `flush()` stops everything. The first chunk gets 50 ms of lead time to absorb network
jitter; `gap()` is ignored while nothing is queued, since the cursor is already behind the clock
and a pause there would only add latency to the next word. `onSpeakingChange` drives the status
line.

One `AudioContext`, created inside the click that starts a session — mobile browsers only
allow audio that starts in a user gesture, so `unlockAudio()` **must** run synchronously in
the handler.

`speech.js` serialises synthesis behind a single `playing` flag: two translations talking over
each other is worse than one arriving late. A failed synthesis refreshes the token and retries
**once** (an expired token is the usual cause). Plain text is used when `pitchPct` is 0,
sidestepping XML escaping entirely; SSML only when pitch is actually being applied.

### Live captions (simultaneous path)

`simultaneous()` keeps one growing row per stream — keyed `"heard"` for the microphone and
`"said:<lang>"` per translation — appending each delta and re-rendering. A row is committed to the
transcript once it has been quiet for `CAPTION_IDLE_MS` (1600 ms); that is the only sentence
boundary available, since the model sends no end-of-turn marker. `stop()` commits whatever is
still open.

`openStream()` attaches every handler **before** the socket opens and resolves only on
`{"t":"ready"}` — the socket opening proves nothing, because the server still has to reach the
model, and a refusal has to arrive in time for the caller to fall back.
`OPEN_TIMEOUT_MS` is 8000 ms: long enough for a slow upgrade through a proxy, short enough that
the fallback still feels like part of pressing the button.

### Voice matching

`voice.js` samples ~2 s on a throwaway stream, estimates F0 by autocorrelation over 70–350 Hz,
takes the median of voiced frames, and calls it male below 165 Hz. It returns
`{gender, pitchPct}` clamped to ±15, or `null` when inconclusive — it is a convenience, never
a gate.

**`state.voice` is mutated in place, never reassigned.** A running session captured that
object when it started, so replacing it would strand the session on the old value and make
both auto-detection and mid-session voice changes silently do nothing. `state.autoRun` is a
generation counter that cancels sampling already in flight.

### Meeting loop

| Timer | Interval |
|---|---|
| Utterance poll | 250 ms |
| Partial poll | every other tick (500 ms) — live text can lag |
| Presence heartbeat | 3 s |
| Partial send throttle | 300 ms |

On join, the cursor is **primed to the newest id** — otherwise a joiner gets the entire
backlog read aloud at once. Rows whose `clientId` is mine are skipped: I already rendered that
caption locally. `textForMe()` falls back to `sourceText` when a speaker shares my language,
since there is no translation entry for it.

---

## 8. Configuration

Every variable is read **server-side only**. Nothing here is ever sent to a browser.

| Variable | Needed for | Notes |
|---|---|---|
| `AZURE_SPEECH_KEY` | Azure Speech engine; GPT meeting playback | `SPEECH_KEY` also accepted |
| `AZURE_SPEECH_REGION` | same | `SPEECH_REGION` also accepted; currently `centralus` |
| `AZURE_OPENAI_ENDPOINT` | GPT engine | Host of the realtime resource |
| `AZURE_OPENAI_API_KEY` | GPT engine | The real key — server-side only, always |
| `AZURE_OPENAI_REALTIME_DEPLOYMENT` | GPT engine | Fallback deployment (`gpt-realtime-2.1`), conversational path |
| `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` | GPT engine | Preferred deployment (`gpt-realtime-translate`), translations path |
| `DATABASE_URL` | Meetings (both engines) | Or the Azure connection-string variants |

Locally these live in the **repo-root `.env`** (git-ignored, never inside `webapp/`). In
production they are App Service application settings.

Either deployment variable alone is enough to enable the GPT engine. With only the translate
deployment there is no fallback, so a failure surfaces as `502` instead of being retried; with
only the conversational deployment the app behaves exactly as it did before the translation model
existed. **Both are set in every environment** — they name deployments on the same Azure OpenAI
resource, so there is no second endpoint or key.

`AZURE_OPENAI_API_VERSION` is not read by `realtime.py` — the `/openai/v1/...` paths carry the
version. It remains in `.env` for other consumers.

### Degradation — each capability disables only itself

| Missing | Azure in person | Azure meeting | GPT in person | GPT meeting |
|---|:---:|:---:|:---:|:---:|
| nothing | ✅ | ✅ | ✅ live | ✅ |
| Speech | ❌ | ❌ | ✅ live | ❌ |
| Azure OpenAI | ✅ | ✅ | ❌ | ❌ |
| `gpt-realtime-translate` only | ✅ | ✅ | ⚠️ one shot | ✅ |
| database | ✅ | ❌ | ✅ live | ❌ |
| WebSockets blocked | ✅ | ✅ | ⚠️ one shot | ✅ |
| Speech + OpenAI | ❌ | ❌ | ❌ | ❌ (page shows the disabled state) |

"⚠️ one shot" is the pre-existing behaviour: it still translates, it just waits for you to stop
talking. Losing the live path never loses the feature, which is why `simultaneous` is a separate
flag and why the client falls back rather than reporting an error.

This is a house rule, not an accident: **a capability that is unavailable must disable only
itself**, report through the app's config endpoint as a flag, and let the page explain exactly
what is missing.

---

## 9. Deployment

The TranslatorDemo ships with the rest of `webapp/` — it is not a separate service. Push to `main`
triggers `.github/workflows/azure-webapps-python.yml`, which zips `webapp/` **from inside the
folder** and deploys to App Service **PhuPrototype**. Takes about 5–7 minutes.

Three settings the TranslatorDemo specifically depends on:

**`MAX_CONTENT_LENGTH = 32 MB`** in `webapp/app.py`. The PCM endpoints read the body into
memory and are unauthenticated, so the cap must be applied before Werkzeug allocates anything.
Comfortably above `MAX_AUDIO_BYTES` (30 s of 24 kHz PCM ≈ 1.4 MB) while still bounding what a
caller can make a worker allocate. **The number is not the TranslatorDemo's to choose** — it is
shared across the whole site, and the Book Reader's upload needs room for a real EPUB or PDF,
which is why it is 32 MB rather than the 4 MB this app alone would want. The 413 is returned as
**JSON**, because the only routes that can trigger it have callers that parse JSON.

**Threaded gunicorn workers**, set as the App Service startup command:

```
gunicorn --bind=0.0.0.0 --timeout 600 --workers 2 --threads 8 \
         --access-logfile '-' --error-logfile '-' app:app
```

The default is a **single sync worker**, which serialises every request. GPT endpoints block
for 2–4 s calling the model, so one translation would stall polling for everyone else in the
meeting. `--threads` switches gunicorn to the `gthread` worker class, giving 2 × 8 concurrent
requests. The workload is I/O-bound, so threads are the right lever. Reverting to no startup
command reintroduces the stall.

A live in-person session holds **one of those threads for its whole duration**, plus two Azure
sockets and two pump threads. 2 × 8 is comfortable for a prototype; a real deployment would want
more workers, or a worker class built for long-lived sockets.

**WebSockets enabled on the App Service.** Without it Azure's front end refuses the upgrade and
`/gpt/stream` never connects — the page would silently fall back to the one-shot path everywhere,
which looks exactly like the model being slow.

```powershell
az webapp config set --resource-group prototype --name PhuPrototype --web-sockets-enabled true
az webapp config show --resource-group prototype --name PhuPrototype --query webSockets
```

---

## 10. Rebuilding from scratch

In dependency order:

1. **`languages.py`** — the table. Everything downstream keys off it.
2. **`schema.py`** — three `translatordemo_`-prefixed tables on their own `MetaData`, created
   lazily and tolerant of a race.
3. **`store.py`** — cleaning helpers, TTL constants, prune-on-write, and `clean_room()`.
4. **`speech.py`** — key/region from the environment, `issueToken` exchange.
5. **`realtime.py`** — the translations WebSocket loop first, then the conversational fallback,
   the transcript grace read, and the defensive parser. Read §6 first; the seven findings are
   not optional.
6. **`stream.py`** — the live bridge. Depends only on `realtime.py`'s configuration helpers, so it
   can come later, but the app is not what it says on the tin without it.
7. **`api.py`** — the routes in §4, with `RELAY_ERRORS` including `RuntimeError`.
8. **`__init__.py`** — blueprint with `strict_slashes=False`, `api` imported last.
9. **Register** in `webapp/app.py`: the blueprint, and `register_stream(sock, "/translatordemo/gpt/stream")`
   against the shared `Sock(app)`. Add to `webapp/registry.py`, add `websockets` and `flask-sock`
   to `requirements.txt`, set `MAX_CONTENT_LENGTH`.
10. **Client**, bottom-up: `shared.js` → `ui.js` → `speech.js` → `pcm-worklet.js` →
    `capture.js` → `stream-capture.js` → `player.js` → `voice.js` → `meeting.js` → the two
    engines → `translator.js`.
11. **Template + CSS** — extend `base.html`, prefix every class `.tr-`.

### Verifying a rebuild

Test with **real audio over real HTTP**, not mocks — three of the worst bugs in this app were
invisible to unit tests and only appeared under repetition.

| Check | How |
|---|---|
| Routes | Dump `app.url_map`; expect the 13 HTTP rules in §4 plus the `/gpt/stream` websocket |
| Capability flags | `/speech/config` and `/gpt/config` with each credential blanked in turn |
| Round trip | Synthesize a sentence with Azure TTS → POST as PCM → assert `heard` matches |
| **Simultaneity** | Stream a mixed two-language clip up `/gpt/stream` **at 1× real speed** and assert the first audio arrives *before the clip finishes* |
| **Self-routing** | On the same run, assert each direction was translated and neither session echoed the language it was already speaking |
| **Silence suppression** | Assert the returned audio is shorter than the call and its RMS is speech, not silence; assert no `gap` exceeds `MAX_GAP_MS` |
| Fan-out | Three participants, three languages; assert a translation per language, none for the speaker |
| Lone speaker | One participant; must still store the utterance, not fail |
| Room folding | `Team 42`, `TEAM--42`, `team_42` all reach `team-42`; run the **real** client and server functions and cross-compare |
| Isolation | Two rooms; neither sees the other's rows |
| Degradation | Blank each credential; assert the matrix in §8 holds |
| **Reliability** | Run the fan-out **at least ten times**. A 25% failure rate looks like a pass if you run it once |

> Pace the clip. Dumping the whole thing up the socket at once measures nothing — the model would
> have received the entire utterance before it answered, which is the very thing being tested.

> A socket test's reader thread must **continue** on a receive timeout, not exit. Getting this
> wrong makes a perfectly working bridge look completely dead: the reader hangs up after the first
> quiet second and collects nothing, and every assertion fails at once.

> To simulate a missing credential, set it to `""` — do not delete it. `load_dotenv()` runs at
> import and does not override variables that already exist.

---

## 11. Known gaps

1. **The browser half has never been tested end to end.** AudioWorklet capture, tab switching,
   playback and a real two-device meeting all need real microphones; no headless browser was
   available. The server half is thoroughly verified; the client half is verified only by
   static contract checks.
2. **VAD thresholds are untuned** against real microphones — `FLOOR_START`, `FLOOR_STOP` and
   `HANG_MS` in `capture.js` are the knobs.
3. **No authentication.** Anyone with the URL can spend Speech and model quota. Room codes are
   guessable, so anyone who guesses one joins that meeting.
4. **`gpt-realtime-translate` can lose the tail of a long single-breath clip.** A deliberate
   7–8 s clip occasionally drops its last few words even at the maximum 4 s tail; utterances cut
   by the browser's VAD (1–5 s) were reliably complete. See finding 4 in §6 — trailing silence is
   the only lever and it is already at its ceiling.

   Two other failure modes were chased down and fixed rather than left here: a turn ending while
   the audio stream was still arriving (see the two-stream rule in §6), and a silent fall-through
   to the conversational model, which now logs a warning. Measured after both: 20/20 in-person
   calls complete with audio and in the right language, 40/40 isolated translations good.
5. **`/gpt/config` is unused by the page** (see §4).
6. **Partials are Azure-only.** The GPT path has no interim text, because segmentation happens
   before the model is called. GPT speakers show a pending caption instead.
7. **Echo has never been measured with a real room.** The live in-person path cannot pause the
   microphone while the interpreter speaks — that is the whole point — so it depends entirely on
   the browser's `echoCancellation`. If leakage is bad on a laptop's open speakers, the opposite
   session hears the translation and translates it back: a feedback loop. The page recommends
   headphones. This needs a real microphone in a real room to settle.
8. **`MAX_GAP_MS` (400 ms) has never been heard end to end.** It was chosen from the measured
   distribution of silent runs, not by listening.
9. **The live bridge holds a request thread for the whole session.** Fine at prototype scale
   (2 × 8), a scaling problem beyond it — see §9.
10. **The two live sessions are not guaranteed to stay complementary.** Measured at **1 leak in 16
    runs** (~6 %): a session rendered the language it was already speaking, in audio as well as
    text, so the speaker briefly hears their own words over the translation. There is no
    server-side fix — the audio streams ahead of the transcript that would identify it, and the
    bridge does no language identification. `test_stream.py` therefore treats a leak as a reported
    warning rather than a failure; a *persistent* leak across runs is a real regression. See §7,
    trade-off 2.

---

## Keeping this document honest

This file is the rebuild spec. It is only worth anything if it matches the code.

**Whenever the TranslatorDemo's behaviour changes**, update this file in the same change, then
mirror it:

```powershell
Copy-Item webapp\translatordemo\translatordemo.md Q:\g\documentation\translatordemo.md -Force
```

Both copies must stay identical. The `app-docs` skill automates this — it fires on any change
under `webapp/<app>/` and covers every app, not just this one.

What counts as a change worth documenting: a new or removed route, a changed parameter or
status code, a new table or column, a new environment variable, a changed capability flag or
degradation rule, a new tuning constant, or any newly discovered behaviour of an upstream
service. Cosmetic edits and refactors that leave the contract intact do not.

---

*Last verified against the deployed app on 2026-07-30: 26/26 production checks green, real
audio round-tripped through the live site.*
