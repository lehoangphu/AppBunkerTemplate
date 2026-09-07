# VoiceAssistant

**Talk to a hands-free voice assistant, full-duplex. It listens while it speaks, lets you cut in, and
remembers.**

Source in `webapp/voiceassistant/` · served at `/voiceassistant`

This document describes how the app works today, in enough detail to rebuild it from scratch. It is
the specification, not a tour — where a number or a name is load-bearing, it says so.

> **Keep this file current.** Any change to how this app behaves must be reflected here and mirrored
> to `%OneDrive%\Phu\g\copilot\docs\voiceassistant.md`.

---

## 1. What it does

A single person holds a spoken, **full-duplex** conversation with an assistant. The browser opens one
**WebSocket** to the server and streams the microphone up it continuously; the assistant's voice
streams back down and plays gap-free. Because audio flows both ways at once, the user can **interrupt
(barge-in)**: the instant they start talking, the assistant stops. Turn-taking is decided by the
model's own **server-side voice-activity detection (VAD)**, not by the client. The conversation is
**persisted**, so reloading restores the transcript and the assistant still remembers what was said.

It is a **basic chat today**, but it is built to grow: the assistant is meant to gain *actions* (tool
/ function calling) later. The realtime layer leaves an explicit seam for that — see
[§9 Known gaps and the actions seam](#9-known-gaps-and-the-actions-seam).

The page renders **standalone** — it extends the bare `base.html`, so opening `/voiceassistant`
directly shows only this app. The home launcher (`/`) embeds the same URL in an iframe and counts each
load in the `home_app_opens` table; both are external to the app and require nothing from it.

**Why a server proxy, and why a WebSocket.** Azure's realtime service only accepts the real
subscription key, sent as a request header a browser cannot set. This resource is **not** in a region
that mints browser-usable ephemeral WebRTC credentials (WebRTC is offered only in `eastus2` /
`swedencentral`, and this resource's ephemeral tokens are rejected there), so the browser cannot talk
to Azure directly at all. Instead the browser holds a WebSocket to **us**, and we hold the keyed
WebSocket to Azure and pump audio and events between the two. The key never leaves the server.

---

## 2. Where everything lives

```
webapp/voiceassistant/
  __init__.py                    blueprint + the page route; imports api last
  api.py                         the JSON bootstrap/history endpoints (+ retained one-shot /reply)
  stream.py                      the full-duplex WebSocket bridge (browser ↔ Azure) — the heart
  realtime.py                    Azure realtime helpers + the one-shot converse() + the actions seam
  store.py                       conversation reads/writes, input cleaning
  schema.py                      the one table, created lazily
  voiceassistant.md              this document
  templates/voiceassistant/
    index.html                   the whole page; extends the bare base.html (renders standalone)
  static/css/
    voiceassistant.css           all styling, every class prefixed .va-
  static/js/
    app.js                       entry point: opens the socket, streams the mic, renders, plays
    stream-capture.js            continuous mic → PCM16 @24k frames (no client segmentation)
    player.js                    gap-free scheduled playback of streamed reply audio + barge-in flush
    shared.js                    BASE, wsUrl(), the conversation cookie, fetch wrappers, AudioContext
    pcm-worklet.js               AudioWorklet: frames + loudness, nothing else
```

VoiceAssistant-specific wiring elsewhere in the repo:

- `webapp/app.py` — `from voiceassistant import bp …` and `app.register_blueprint(voiceassistant_bp)`,
  **plus** the WebSocket wiring: `sock = Sock(app)` and
  `register_voiceassistant_stream(sock, "/voiceassistant/stream")`. `app.run(...)` passes
  `threaded=True` so the local dev server can serve the socket.
- `webapp/registry.py` — one `SubApp` entry.
- `webapp/requirements.txt` — `flask-sock==0.7.0` (brings `simple-websocket`, `wsproto`, `h11`) and
  `websockets==17.0` (the **sync** client used to reach Azure; already present for the Translator).

### Blueprint wiring

```python
# webapp/voiceassistant/__init__.py
bp = Blueprint("voiceassistant", __name__, url_prefix="/voiceassistant",
               template_folder="templates", static_folder="static")

@bp.route("/", strict_slashes=False)          # both /voiceassistant and /voiceassistant/ serve it
def index():
    return render_template("voiceassistant/index.html")

from .api import register_api                  # deferred: the blueprint must exist first
register_api(bp)
```

The WebSocket route is **not** a blueprint route — flask-sock is attached at the app level with the
full path:

```python
# webapp/app.py
from flask_sock import Sock
from voiceassistant.stream import register_stream as register_voiceassistant_stream
sock = Sock(app)
register_voiceassistant_stream(sock, "/voiceassistant/stream")
```

---

## 3. Architecture and data flow

One conversation is **one persistent WebSocket** on each side. The browser streams the microphone as
raw PCM frames; the server relays them into an Azure realtime session running server VAD, and relays
the model's events back. The model decides when a turn starts and ends and when to interrupt itself.

```mermaid
sequenceDiagram
    participant Cap as stream-capture.js
    participant App as app.js
    participant Play as player.js
    participant WS as /voiceassistant/stream (stream.py)
    participant Store as store.py (Postgres)
    participant Azure as Azure OpenAI realtime

    App->>WS: WS open + {type:"start", conversationId}
    WS->>Store: list_messages(conversationId)  (recent turns)
    WS->>Azure: session.update (server_vad) + seed history
    WS-->>App: {t:"ready"}
    loop while talking
        Cap->>App: PCM16 frame @24k
        App->>WS: binary frame
        WS->>Azure: input_audio_buffer.append
    end
    Azure-->>WS: speech_started / speech_stopped
    WS-->>App: {t:"speech_started"} → Play.flush() (barge-in)
    Azure-->>WS: input_audio_transcription.completed
    WS-->>App: {t:"user", text}
    WS->>Store: add_message(user, text)
    Azure-->>WS: output_audio.delta + output_audio_transcript.delta/.done
    WS-->>App: {t:"audio"} / {t:"assistant_delta"} / {t:"assistant_done"}
    App->>Play: enqueue(PCM) — scheduled gap-free
    WS->>Store: add_message(assistant, text)
    Azure-->>WS: response.done (status completed|cancelled)
    WS-->>App: {t:"response_done", status}
```

Key shape decisions:

- **The model owns turn-taking and barge-in, not the client.** The session runs `server_vad` with
  `interrupt_response: true`, so Azure detects when the user starts/stops speaking, **cancels its own
  in-flight reply** the instant the user cuts in (`response.done` arrives with
  `status: "cancelled"`, `status_details.reason: "turn_detected"`), and auto-creates the next reply
  (`create_response: true`). The client never sends `response.create` or `commit`.
- **Two threads, one per direction.** `stream.py` runs the browser→Azure pump on the request thread
  and the Azure→browser pump on a second thread. Each socket has exactly one reader and one writer, so
  no locking is needed. The browser socket is only ever written by the Azure-pump thread; the Azure
  socket is only ever read by it.
- **Barge-in is two-sided.** The model stops generating, *and* the browser flushes any reply audio it
  had already buffered (`player.flush()`) the moment it receives `{t:"speech_started"}` — otherwise
  the last second of the assistant would keep playing after it "stopped".
- **Server owns memory.** The browser sends only its `conversationId` on open; the server seeds recent
  turns into the session and persists each finished transcript. The browser is never trusted for
  history.
- **The mic never pauses.** Full duplex means the microphone streams even while the assistant speaks;
  the browser relies on `getUserMedia` echo cancellation so the assistant's own voice, played through
  the speakers, is not fed back as user speech. (See the echo caveat in §9.)

---

## 4. Interfaces

### 4a. The WebSocket — `/voiceassistant/stream`

The live conversation. One socket per conversation.

**Browser → server**

| Frame | Meaning |
|---|---|
| text `{"type":"start","conversationId":<id>,"voice"?:<name>}` | **First** message. Binds the conversation, seeds history, opens the Azure session. |
| binary | One chunk of raw **PCM16 mono @ 24 kHz** microphone audio. Streamed continuously. |
| text `{"type":"stop"}` | End the session (closing the socket does the same). |

A malformed or missing opening `start` closes the socket with no session. If realtime is unconfigured,
the server sends `{t:"error"}` and closes.

**Server → browser** (all JSON, discriminated by `t`)

| Event | Payload | Client does |
|---|---|---|
| `ready` | — | session is live; show "Listening…". |
| `speech_started` | — | user is talking: **flush playback** (barge-in), open a pending "You" bubble. |
| `speech_stopped` | — | show "Thinking…". |
| `user` | `text` | fill the pending "You" bubble (remove it if `text` is empty). |
| `assistant_delta` | `text` | append to the current assistant bubble. |
| `assistant_done` | `text` | finalize the assistant bubble. |
| `audio` | `b64` | base64 **PCM16 @ 24 kHz**; decode and `player.enqueue`. |
| `response_done` | `status` | `"completed"` or `"cancelled"`; return to "Listening…" if idle. |
| `error` | `error` | show the message in the status line. |

### 4b. HTTP routes

All under `/voiceassistant`. JSON unless noted.

| Method | Path | Purpose |
|---|---|---|
| GET | `/voiceassistant/` | The page (serves at both `/voiceassistant` and `/voiceassistant/`). |
| GET | `/voiceassistant/config` | Non-secret bootstrap: `{enabled, persists, defaultVoice}`. |
| GET | `/voiceassistant/history?conversationId=<id>` | Restore a transcript: `{messages:[…]}`, oldest first. |
| POST | `/voiceassistant/clear` | Forget a conversation (`{conversationId}` → `204`; best-effort). |
| POST | `/voiceassistant/reply` | **Retained** one-shot utterance→reply endpoint. Not used by the current UI. |

- `config.enabled` = `realtime.is_enabled()` (endpoint + key + at least one deployment all set); false
  hides the whole panel. `config.persists` = `db.is_configured()`; false hides "New chat".
- `/reply` is the original half-duplex path (see [§6 `realtime.converse`](#realtimepy--azure-helpers--the-one-shot-path)).
  It still works and shares the same model resource, but the streaming socket replaced it in the UI. It
  is kept as a documented fallback and because `realtime.converse` is exercised by it.

---

## 5. Database

One table, on a `MetaData` owned by this app, created lazily on first use (`schema.ensure_schema()`)
so the app still starts and serves its page when the database is unreachable. Creation tolerates a
concurrent creator: workers may race on the first request, and "already exists" is treated as success.

### `voiceassistant_messages`

| Column | Type | Notes |
|---|---|---|
| `id` | BigInteger PK, autoincrement | Turn order is `id` order. |
| `conversation_id` | String(64), not null | Namespaces one browser's chat; **not** a credential. |
| `role` | String(16), not null | `"user"` or `"assistant"`. |
| `text` | Text, not null | Cleaned + capped at `MAX_TEXT` = 4000 chars. |
| `created_at` | DateTime(tz), not null, indexed | UTC. |

Plus a composite index `ix_voiceassistant_messages_conversation` on `(conversation_id, id)` — every
read filters by `conversation_id` and orders by `id`.

There is **no TTL**. A conversation persists until `/clear` deletes it. Growth is bounded only at
*read* time: `store.list_messages` returns at most `HISTORY_LIMIT` = 200 recent rows, and the bridge
seeds at most `HISTORY_TURNS` = 20 of those into the model.

During a live session the bridge writes each finished transcript as it arrives: the user turn on
`conversation.item.input_audio_transcription.completed`, the assistant turn on
`response.output_audio_transcript.done`. Both are best-effort — a database failure is swallowed and the
conversation continues without memory.

---

## 6. Server modules

### `stream.py` — the full-duplex bridge

Public surface: `register_stream(sock, path)` and `bridge(ws)`.

`register_stream` passes flask-sock an explicit `endpoint=` derived from the path
(`path.strip("/").replace("/", "_")`). flask-sock names the route after the decorated function, so
once a **second** app registers a socket the same way — the translators both do — Flask refuses to
start with `AssertionError: View function mapping is overwriting an existing endpoint function`.

`bridge(ws)` handles one browser session:

1. Reads the opening `start` (JSON) with an `HELLO_TIMEOUT` = 10 s deadline; extracts `conversationId`
   and `voice`. Refuses if realtime is unconfigured.
2. Loads recent turns from the database (best-effort).
3. Opens the Azure socket via `_open_azure()` — a **synchronous** `websockets.sync.client.connect` to
   `wss://<host>/openai/v1/realtime?model=<deployment>` with the `api-key` header, preferring the
   deployment cached in `realtime._chosen` and updating it on success.
4. Sends `session.update` with `_session(voice)` (below), seeds up to `HISTORY_TURNS` prior turns as
   `conversation.item.create` items, and sends `{t:"ready"}`.
5. Starts `_pump_from_azure` on a daemon thread (Azure→browser: forwards events, persists transcripts),
   while the main thread loops on `ws.receive()` (browser→Azure): binary frames become
   `input_audio_buffer.append`, a `{"type":"stop"}` or a closed socket ends the session. Either side
   closing tears both down via a shared `threading.Event`.

`_session(voice)` is the persistent session config. It differs from the one-shot session
(`realtime._session`) in one place: `turn_detection` is the server-VAD block, not `None`.

| `TURN_DETECTION` key | Value | Why |
|---|---|---|
| `type` | `server_vad` | Azure detects speech start/stop from the streamed audio. |
| `threshold` | 0.5 | How loud (relative to noise) counts as speech; higher = less trigger-happy. |
| `prefix_padding_ms` | 300 | Audio kept before the detected start so the first syllable is not clipped. |
| `silence_duration_ms` | 600 | Pause that ends the user's turn. |
| `create_response` | true | Auto-answer when the turn ends (no manual `response.create`). |
| `interrupt_response` | true | **Barge-in:** cancel the assistant's in-flight reply the instant the user speaks. |

**Azure event names this bridge depends on** (v1 realtime, this deployment) —
`input_audio_buffer.speech_started` / `.speech_stopped`,
`conversation.item.input_audio_transcription.completed` (user text),
`response.output_audio.delta` (reply PCM, base64 in `delta`),
`response.output_audio_transcript.delta` / `.done` (reply text), and `response.done` (carrying
`response.status`). These were confirmed against the live service; if the API version changes, re-check
them before assuming they still hold.

### `realtime.py` — Azure helpers + the one-shot path

Public surface: `is_enabled()`, `clean_voice(value)`, `converse(pcm, *, history, voice)`, the
`RealtimeError` exception, plus helpers reused by `stream.py`: `endpoint()`, `api_key()`,
`deployments()`, `_chosen`, `_history_item(role, text)`, `INSTRUCTIONS`, `SAMPLE_RATE`,
`TRANSCRIBE_MODEL`, `CONNECT_TIMEOUT`.

`converse` is the **half-duplex** path behind `/reply`: it opens a fresh socket, seeds history, appends
one whole utterance, `commit`s, asks for a reply with `response.create` (no server VAD), and returns
`{heard, reply, audio(WAV), deployment}`. `stream.py` reuses its connection helpers and history seeding
but drives the socket itself.

| Constant | Value | Why |
|---|---|---|
| `SAMPLE_RATE` | 24000 | The rate the model expects, both in and out. |
| `HISTORY_TURNS` | 20 | Prior turns seeded into a session (defined in both modules). |
| `DEFAULT_VOICE` | `"alloy"` | Output voice; `clean_voice` rejects anything not in `_VOICES`. |
| `MIN_AUDIO_BYTES` / `MAX_AUDIO_BYTES` | 9600 / 1 440 000 | Bounds for the one-shot `/reply` only. |

**Resource and deployment fallback.** `realtime.pool()` is a `realtime_pool.Pool` over a **primary
and a backup Azure OpenAI resource**, and each resource contributes its own deployments in order —
`AZURE_OPENAI_REALTIME_DEPLOYMENT` first (conversational), then
`AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT`. Both paths (`/reply` and the stream) walk
`pool().attempts()` and report the outcome, so a resource that fails is skipped for 60 s and the one
that answers is preferred next time. The reply carries `resource` alongside `deployment`, and
`/config` exposes `realtimeResources`, so a failover is visible rather than silent.

### `store.py` — conversation persistence

`add_message(*, conversation_id, role, text)` → the stored row (raises `ValueError` on a missing id,
unknown role, or empty text). `list_messages(*, conversation_id, limit=200)` → rows oldest-first.
`clear(*, conversation_id)` deletes the conversation. Input is cleaned here so nothing downstream must
trust the caller.

### `api.py` — the HTTP routes

Wraps every store call in `STORE_ERRORS` so a missing/unreachable database degrades to a memoryless,
unpersisted chat instead of a 500. Owns `/config`, `/history`, `/clear` and the retained `/reply`.
`stream.py` uses its own broad `STORE_ERRORS` guard for the same reason.

---

## 7. Client modules

### `app.js` — entry point

Boots from `/config`. If disabled, shows the empty state and stops. On **Start**: unlocks the shared
`AudioContext` (mobile browsers require audio to begin inside a user gesture), opens the WebSocket, and
sends `start`; then begins `stream-capture.js`, forwarding every PCM frame down the socket. Incoming
events drive the transcript and a `PcmPlayer`:

- `speech_started` → `player.flush()` (barge-in) + a pending "You" bubble.
- `user` → resolve that bubble. `assistant_delta` → grow the assistant bubble. `audio` → enqueue.

**Stop** closes the socket and capture and flushes playback. **New chat** stops the session, clears the
conversation, and rotates the `va_conversation` cookie. On load it fetches `/history` and renders it.

### `player.js` — `PcmPlayer`

Schedules each PCM16 chunk back-to-back on a moving cursor along the `AudioContext` clock, so a stream
of small chunks plays seamlessly. `enqueue(int16)` appends; `flush()` stops every scheduled source at
once and resets the cursor — the browser half of barge-in. `onSpeakingChange(bool)` drives the
"Speaking…/Listening…" status. A ~50 ms lead on the first chunk absorbs network jitter without a gap.

### `stream-capture.js`

Opens the mic with `echoCancellation`, `noiseSuppression`, `autoGainControl` all on, in an
`AudioContext` pinned to **24 kHz** (so the worklet's frames are already at the model's rate). Each
2048-sample frame is converted to PCM16 and handed to `onFrame`. If a browser refuses the 24 kHz
context it falls back to a linear-interpolation downsample. There is **no client-side VAD or
segmentation** — the mic streams continuously and the model decides turns.

### `shared.js` + `pcm-worklet.js`

`shared.js` adds `wsUrl(path)` (ws/wss + host + BASE) and `audioContext()` (the shared context, for
the player) to the existing cookie/fetch/base64 helpers. The worklet is unchanged: 2048-sample frames
with an RMS level, nothing else.

---

## 8. Configuration and degradation

Reads only the shared Azure OpenAI realtime variables — the **same resource** as the Translator's GPT
engine. No Azure Speech is used at runtime; the model speaks directly.

| Variable | Required for | Notes |
|---|---|---|
| `AZURE_OPENAI_ENDPOINT` | the assistant | Host of the realtime socket. |
| `AZURE_OPENAI_API_KEY` | the assistant | Server-side only; never sent to the browser. |
| `AZURE_OPENAI_REALTIME_DEPLOYMENT` | the assistant | Primary (conversational) deployment. |
| `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` | fallback only | Tried if the primary is absent/fails. |
| `AZURE_OPENAI_BACKUP_ENDPOINT` / `AZURE_OPENAI_BACKUP_KEY` | failover | A **different** Azure OpenAI resource, in a different subscription. Unset → no failover. |
| `AZURE_OPENAI_BACKUP_REALTIME_DEPLOYMENT` | failover | Conversational deployment on that backup resource. |
| `DATABASE_URL` (or the Azure connection string) | persistence | Without it the chat still works, just without memory. |

`AZURE_OPENAI_API_VERSION` is **not** read — the `/openai/v1/realtime` path is version-pinned by the
resource.

**Platform requirements (not env vars):**

- **WebSockets must be enabled on the App Service.** `az webapp config set --web-sockets-enabled true`
  (resource group `PhuWebApp`, app `AppBunker2`). Without it the platform strips the upgrade and the
  socket never connects — the page loads but Start fails with "Could not connect".
- **The gunicorn worker must have threads.** flask-sock rides gunicorn's `gthread` worker; the App
  Service startup command already runs `gunicorn … --workers 1 --threads 32 … app:app`. A plain sync worker cannot
  serve the socket. Locally, `app.run(threaded=True)` covers the Werkzeug dev server.
- **`httpsOnly`** means the browser uses `wss://`; `wsUrl()` picks the scheme from the page protocol.

| Missing dependency | What still works | What breaks |
|---|---|---|
| Realtime endpoint/key/deployment | The page loads and shows the empty state. | The panel is hidden; no chat. |
| Database | The full live chat. | Memory and reload-restore; nothing is stored. |
| Microphone permission | The page and controls; the socket opens. | Capture; status shows "Microphone blocked". |
| WebSockets disabled on App Service | The page, `/config`, `/history`. | The live chat: Start shows "Could not connect". |

The site as a whole never breaks: losing any one dependency disables only this app's affected part.

---

## 9. Known gaps and the actions seam

- **No tools yet.** The assistant only talks. The seam is deliberate and small: add a `tools` array to
  `stream._session` (and/or `realtime._session`), and handle the model's `function_call` events in
  `_pump_from_azure` — dispatch the call, send a `function_call_output` conversation item back to
  Azure, and let `create_response` continue. The surrounding pump, history seeding, persistence and
  playback do not move.
- **Echo cancellation is the browser's.** With the mic open during playback, the assistant's own voice
  can leak back in. It is suppressed by `getUserMedia`'s `echoCancellation`, but that varies by
  device/browser; on weak AEC the model may hear itself and false-trigger a barge-in, or transcribe its
  own words. There is no server-side echo cancellation. If it becomes a problem, options are ducking
  the mic during playback (a small hit to interruption latency) or a stricter VAD `threshold`.
- **Whisper hallucinates on silence.** A near-silent moment can transcribe as a stray word. Such a turn
  is stored and answered. Not currently gated.
- **History is unbounded on disk.** Only reads are capped (200 rows returned, 20 seeded). No pruning
  job exists; a conversation persists until `/clear`.
- **`conversationId` is trust-on-assertion.** It namespaces conversations but is not authentication —
  anyone who knows an id can read or clear it. Fine for a prototype, not for private data.
- **Concurrency is bounded by threads.** Each live session holds one gunicorn thread for its whole
  duration plus one bridge thread; concurrent conversations are capped by `--threads`. Fine for a
  prototype, not a crowd.
- **Untested in a real browser at ship time.** The bridge, VAD turn-taking, barge-in, transcript relay
  and persistence were validated end-to-end with a scripted client feeding synthesized speech through
  the server. A real microphone conversation — and real-device echo behaviour — is the one path only a
  human session can confirm.

---

## 10. Rebuild order

1. **Blueprint + page** (`__init__.py`, `templates/voiceassistant/index.html`, `static/css`). Register
   it in `app.py` and add the `registry.py` entry. Verify `/voiceassistant` → 200 and the home page
   lists it.
2. **Schema + store** (`schema.py`, `store.py`). Verify `voiceassistant_messages` is created on first
   use and `add_message` / `list_messages` / `clear` round-trip; `/health/db` still 200.
3. **Realtime helpers** (`realtime.py`). Verify `is_enabled()` is true with credentials set and, if you
   keep `/reply`, that a one-shot clip returns audio.
4. **The bridge** (`stream.py`) + wiring (`flask-sock` in requirements, `Sock(app)` and
   `register_stream` in `app.py`, `app.run(threaded=True)`). Verify with a scripted WebSocket client
   that streams a synthesized utterance to `/voiceassistant/stream`: expect `ready`, `user`,
   `assistant_delta`/`assistant_done`, `audio`, and a `response_done`; and confirm the two transcripts
   land in the database. A second utterance overlapping the first should produce a `cancelled`
   `response_done` (barge-in).
5. **Client** (`shared.js`, `pcm-worklet.js`, `stream-capture.js`, `player.js`, `app.js`). Verify a
   live spoken turn in the browser: bubbles appear, the reply plays gap-free, talking over the
   assistant cuts it off, and reloading restores the transcript.
6. **Platform**: enable WebSockets on the App Service and confirm the startup command has `--threads`.

---

## Keeping this document honest

Mirror every change to `%OneDrive%\Phu\g\copilot\docs\voiceassistant.md` and keep the two
byte-identical:

```powershell
$docs = Join-Path $env:OneDrive 'Phu\g\copilot\docs'
Copy-Item -LiteralPath webapp\voiceassistant\voiceassistant.md -Destination "$docs\voiceassistant.md" -Force
(Get-FileHash -LiteralPath webapp\voiceassistant\voiceassistant.md).Hash -eq `
  (Get-FileHash -LiteralPath "$docs\voiceassistant.md").Hash
```
