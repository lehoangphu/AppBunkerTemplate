# VoiceAssistant

**Talk to a hands-free voice assistant. It listens, answers out loud, and remembers.**

Source in `webapp/voiceassistant/` · served at `/voiceassistant`

This document describes how the app works today, in enough detail to rebuild it from scratch. It is
the specification, not a tour — where a number or a name is load-bearing, it says so.

> **Keep this file current.** Any change to how this app behaves must be reflected here and mirrored
> to `Q:\g\documentation\voiceassistant.md`.

---

## 1. What it does

A single person holds a spoken conversation with an assistant. The browser listens hands-free, cuts
the microphone into whole utterances at natural pauses, and posts each one to the server. The server
runs the **Azure OpenAI GPT realtime** model and returns the assistant's reply as text *and* spoken
audio, which the browser shows and plays back. The conversation is **persisted**, so reloading the
page restores the transcript and the assistant still remembers what was said.

It is a **basic chat today**, but it is built to grow: the assistant is meant to gain *actions*
(tool / function calling) later. The realtime layer leaves an explicit seam for that — see
[§9 Known gaps and the actions seam](#9-known-gaps-and-the-actions-seam).

The page renders **standalone** — it extends the bare `base.html`, so opening `/voiceassistant`
directly shows only this app. The home launcher (`/`) embeds the same URL in an iframe and counts
each load in the `home_app_opens` table; both are external to the app and require nothing from it.

Why the model call happens **server-side**: Azure only accepts the real subscription key on its
realtime WebSocket, and that key must never reach a browser. So the browser sends audio and the
server holds the key. This is the same constraint the Translator apps live under.

---

## 2. Where everything lives

```
webapp/voiceassistant/
  __init__.py                    blueprint + the page route; imports api last
  api.py                         every JSON endpoint
  realtime.py                    Azure OpenAI realtime client (server-side) + the actions seam
  store.py                       conversation reads/writes, input cleaning
  schema.py                      the one table, created lazily
  voiceassistant.md              this document
  templates/voiceassistant/
    index.html                   the whole page; extends the bare base.html (renders standalone)
  static/css/
    voiceassistant.css           all styling, every class prefixed .va-
  static/js/
    app.js                       entry point: boot, capture loop, transcript, playback
    shared.js                    BASE, the conversation cookie, fetch wrappers, the one AudioContext
    capture.js                   microphone → utterance segmentation (copied from the Translator)
    pcm-worklet.js               AudioWorklet: frames + loudness, nothing else (copied)
```

Nothing else in the repo is VoiceAssistant-specific except two lines in `webapp/app.py`
(`from voiceassistant import bp …` and `app.register_blueprint(voiceassistant_bp)`), one entry in
`webapp/registry.py`, and `websockets==17.0` in `webapp/requirements.txt` (already present for the
Translator apps).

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

---

## 3. Architecture and data flow

One utterance is one full round-trip. There is no persistent socket between browser and server; the
server opens a fresh realtime WebSocket to Azure per utterance and replays the conversation so far
into it, so the assistant has memory without the server holding any live connection.

```mermaid
sequenceDiagram
    participant Mic as Browser (capture.js)
    participant App as app.js
    participant API as /voiceassistant/reply
    participant Store as store.py (Postgres)
    participant RT as realtime.py
    participant Azure as Azure OpenAI realtime

    Mic->>App: onSegment(PCM16 @24k)
    App->>API: POST {audio(base64), conversationId}
    API->>Store: list_messages(conversationId)  (recent turns)
    API->>RT: converse(pcm, history, voice)
    RT->>Azure: session.update + seed history + audio + response.create
    Azure-->>RT: transcript (whisper) + reply text + reply audio (PCM)
    RT-->>API: {heard, reply, audio(WAV)}
    API->>Store: add_message(user, heard); add_message(assistant, reply)
    API-->>App: {heard, reply, audio(base64), mime}
    App->>App: show bubbles, pause mic, play audio, resume mic
```

Key shape decisions:

- **Server owns memory.** The browser sends only its `conversationId`; the server loads that
  conversation's turns from the database and seeds them. The browser never has to be trusted for
  history, and two tabs on the same conversation stay consistent.
- **Barge-in guard.** The reply is spoken aloud, so `app.js` pauses the microphone for the whole
  playback. Without this the assistant hears its own voice and answers itself.
- **One turn at a time.** Utterances are serialised through a promise chain and a `busy` flag;
  while a reply is being fetched or played, new segments are dropped rather than queued, so the
  assistant never falls behind the speaker.
- **Audio travels as base64 JSON**, not a raw body. Utterances are short, and bundling the audio
  with the `conversationId` in one JSON body keeps the contract simple. (The Translator posts raw
  PCM because it fans out to many languages; this app has no such need.)

---

## 4. HTTP API

All routes are under the blueprint prefix `/voiceassistant`. Bodies and responses are JSON unless
noted.

| Method | Path | Purpose |
|---|---|---|
| GET | `/voiceassistant/` | The page. Serves at both `/voiceassistant` and `/voiceassistant/`. |
| GET | `/voiceassistant/config` | Non-secret bootstrap. |
| GET | `/voiceassistant/history` | Restore a conversation's transcript. |
| POST | `/voiceassistant/reply` | One utterance in, the spoken reply out. |
| POST | `/voiceassistant/clear` | Forget a conversation. |

### GET `/config`

Returns `{enabled, persists, defaultVoice}`.

- `enabled` — `realtime.is_enabled()`: true only when the endpoint, key and at least one deployment
  are all set. When false the client hides the whole mic panel and shows an explanatory empty state.
- `persists` — `db.is_configured()`: whether history will survive reloads. When false the client
  hides the "New chat" button (there is nothing stored to clear).
- `defaultVoice` — the model voice used (`"alloy"`).

### GET `/history?conversationId=<id>`

Returns `{messages: [{id, role, text, created_at}, …]}`, oldest first. Unknown or empty
`conversationId` returns `{messages: []}`. If the database is unreachable it returns
`{messages: [], persists: false}` rather than an error — there is simply nothing to restore.

### POST `/reply`

Body: `{audio: <base64 PCM16 mono @24kHz>, conversationId: <string>, voice?: <string>}`.

Success `200` returns:

```json
{
  "heard":  "what the user said (whisper transcript)",
  "reply":  "the assistant's reply text",
  "audio":  "<base64 WAV of the spoken reply>",
  "mime":   "audio/wav",
  "userMessage":  {"id":…, "role":"user", "text":…, "created_at":…} | null,
  "replyMessage": {"id":…, "role":"assistant", "text":…, "created_at":…} | null
}
```

Special cases:

| Condition | Status | Body |
|---|---|---|
| Realtime not configured | `503` | `{error}` |
| No/empty/undecodable audio | `400` | `{error:"No audio was received."}` |
| Clip < 200 ms (`MIN_AUDIO_BYTES`) | `502` | `{error:"That clip was too short to hear."}` |
| Clip > 30 s (`MAX_AUDIO_BYTES`) | `502` | `{error:"That clip was too long — keep it under 30 seconds."}` |
| Body > 4 MB (`MAX_CONTENT_LENGTH`) | `413` | `{error:"That clip was too large to send."}` |
| Realtime call failed | `502` | `{error}` |
| Nothing recognisable in the clip | `200` | `{skipped:true}` |

`userMessage` / `replyMessage` are `null` when there was no `conversationId` or the database was
unreachable — the reply is still returned and played, just not stored. `replyMessage` is also `null`
when the model returned audio but no reply text.

### POST `/clear`

Body: `{conversationId}`. Deletes that conversation's rows and returns `204`. Best-effort: a database
failure is swallowed and still returns `204`.

---

## 5. Database

One table, on a `MetaData` owned by this app, created lazily on first use (`schema.ensure_schema()`)
so the app still starts and serves its page when the database is unreachable. Creation tolerates a
concurrent creator: workers may race on the first request, and "already exists" is treated as
success.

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
*read* time: `store.list_messages` returns at most `HISTORY_LIMIT` = 200 recent rows, and the
realtime layer seeds at most `HISTORY_TURNS` = 20 of those into the model.

---

## 6. Server modules

### `realtime.py` — the Azure OpenAI realtime client

Public surface: `is_enabled()`, `clean_voice(value)`, `converse(pcm, *, history, voice)`, the
`RealtimeError` exception, and the constants below.

`converse` opens a WebSocket to `wss://<host>/openai/v1/realtime?model=<deployment>`, authenticating
with the `api-key` header. It:

1. sends `session.update` with the assistant session (audio in and out, `turn_detection: None`,
   whisper transcription of the input);
2. replays up to `HISTORY_TURNS` prior turns as `conversation.item.create` messages — user turns
   carry `input_text`, assistant turns carry `output_text`;
3. appends the utterance in `SEND_CHUNK`-byte base64 frames, `commit`s, and asks for the reply with
   `response.create`;
4. reads events until `response.done`, collecting the whisper transcript, the reply text, and the
   reply audio (PCM deltas);
5. wraps the audio in a WAV header and returns `{heard, reply, audio, deployment}`.

| Constant | Value | Why |
|---|---|---|
| `SAMPLE_RATE` | 24000 | The rate the realtime model expects; the browser resamples to it. |
| `MIN_AUDIO_BYTES` | 9600 (200 ms) | Below this there is no speech. |
| `MAX_AUDIO_BYTES` | 1 440 000 (30 s) | Bounds cost per utterance. |
| `CONNECT_TIMEOUT` | 15 s | Opening the socket. |
| `RESPONSE_TIMEOUT` | 60 s | The whole reply. |
| `TRANSCRIPT_GRACE` | 5 s | Whisper's transcript can arrive just after `response.done`; wait briefly for it. |
| `SEND_CHUNK` | 32000 | Base64 frame size for the upload. |
| `HISTORY_TURNS` | 20 | How many prior turns are replayed into the session. |
| `DEFAULT_VOICE` | `"alloy"` | Output voice; `clean_voice` rejects anything not in `_VOICES`. |

**Deployment fallback.** `_DEPLOYMENT_VARS` is tried in order —
`AZURE_OPENAI_REALTIME_DEPLOYMENT` first (the conversational model), then
`AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` as a narrow fallback. The one that answers is cached in
module-level `_chosen` and tried first next time, so a failed attempt is not repaid on every call.

### `store.py` — conversation persistence

`add_message(*, conversation_id, role, text)` → the stored row; raises `ValueError` on a missing id,
unknown role, or empty text. `list_messages(*, conversation_id, limit=200)` → rows oldest-first
(it selects the newest `limit` by `id desc`, then reverses). `clear(*, conversation_id)` deletes the
conversation. Input is cleaned here (`clean_conversation_id`, `clean_text`) so nothing downstream has
to trust the caller.

### `api.py` — the routes

Wraps every store call in `STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)` so a missing or
unreachable database degrades to a memoryless, unpersisted chat instead of a 500. `db.get_engine()`
raises `RuntimeError` when no connection string is set — an ordinary state, caught the same way.

---

## 7. Client modules

### `app.js` — entry point

Boots from `/config`. If disabled, shows the empty state and stops. Otherwise, on **Start**, it
unlocks the shared `AudioContext` (mobile browsers require audio to begin inside a user gesture) and
starts `capture.js`. Each emitted segment is base64-encoded and posted to `/reply`; the transcript
gains a pending "You" bubble that resolves to the transcript, an assistant bubble is added, and the
reply audio plays while the mic is paused. On load it fetches `/history` and renders it. **New chat**
clears the conversation and rotates the `va_conversation` cookie.

### `shared.js`

`BASE`, the `va_conversation` cookie helpers (`conversationId`, `newConversation`), `getJSON` /
`postJSON`, the single `AudioContext` (`unlockAudio`, `playArrayBuffer`), and base64 <-> bytes
(`base64ToBytes`, `bytesToBase64`). `bytesToBase64` chunks the buffer at 0x8000 bytes to avoid a
call-stack overflow on large clips.

### `capture.js` + `pcm-worklet.js`

Copied verbatim from the Translator. The worklet emits 2048-sample frames with an RMS level; the
capture layer adapts a noise floor and cuts a segment after `HANG_MS` = 700 ms of quiet, emitting one
24 kHz mono PCM16 `ArrayBuffer` per utterance. `setPaused(true)` is what the barge-in guard uses.

---

## 8. Configuration and degradation

Reads only the shared Azure OpenAI realtime variables — the **same resource** as the Translator's
GPT engine. No Azure Speech is used; the model speaks directly.

| Variable | Required for | Notes |
|---|---|---|
| `AZURE_OPENAI_ENDPOINT` | the assistant | Host of the realtime socket. |
| `AZURE_OPENAI_API_KEY` | the assistant | Server-side only; never sent to the browser. |
| `AZURE_OPENAI_REALTIME_DEPLOYMENT` | the assistant | Primary (conversational) deployment. |
| `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` | fallback only | Tried if the primary is absent/fails. |
| `DATABASE_URL` (or the Azure connection string) | persistence | Without it the chat still works, just without memory. |

`AZURE_OPENAI_API_VERSION` is **not** read — the `/openai/v1/realtime` path is version-pinned by the
resource, matching how the Translator's `realtime.py` connects.

| Missing dependency | What still works | What breaks |
|---|---|---|
| Realtime endpoint/key/deployment | The page loads and shows the empty state. | The mic panel is hidden; no chat. |
| Database | The full spoken chat, per utterance. | Memory and reload-restore; each turn is standalone and nothing is stored. |
| Microphone permission | The page and controls. | Capture; the status line shows "Microphone blocked". |

The site as a whole never breaks: losing either dependency disables only this app's affected part.

---

## 9. Known gaps and the actions seam

- **No tools yet.** The assistant only talks. The seam for giving it actions is deliberate and
  small: add a `tools` array to the session in `realtime._session`, and handle the
  `response.function_call_arguments.done` events inside the `realtime._run` event loop (dispatch the
  call, send a `function_call_output` conversation item, then a second `response.create`). The
  surrounding flow — capture, history seeding, persistence, playback — does not move.
- **Whisper hallucinates on silence.** A silent or near-silent clip that clears `MIN_AUDIO_BYTES`
  is sometimes transcribed as a stray word (e.g. "you"). Such a turn is stored and answered. If this
  becomes annoying, gate on a minimum transcript length or an energy threshold before calling the
  model. Not currently done.
- **History is unbounded on disk.** Only reads are capped (200 rows returned, 20 seeded). A very
  long-lived conversation keeps every row until `/clear`. No pruning job exists.
- **`conversationId` is trust-on-assertion.** It namespaces conversations but is not authentication;
  anyone who knows an id can read or clear it. Fine for a prototype, not for private data.
- **Not load-tested.** `converse` runs `asyncio.run` per request on a sync worker; concurrency is
  bounded by the worker count, and each request holds a worker for the full round-trip (up to
  `RESPONSE_TIMEOUT`).

---

## 10. Rebuild order

1. **Blueprint + page** (`__init__.py`, `templates/voiceassistant/index.html`, `static/css`). Register
   it in `app.py` and add the `registry.py` entry. Verify `/voiceassistant` → 200 and the home page
   lists it.
2. **Schema + store** (`schema.py`, `store.py`). Verify `voiceassistant_messages` is created on first
   use and a manual `add_message` / `list_messages` / `clear` round-trips; `/health/db` still 200.
3. **Realtime client** (`realtime.py`). Verify `is_enabled()` is true with credentials set.
4. **API** (`api.py`). Verify `/config` → `{enabled:true, persists:true}`, `/reply` returns the
   graceful `400` / `502` for empty and too-short audio, and a real clip returns `200` with `audio`.
5. **Client** (`shared.js`, `capture.js`, `pcm-worklet.js`, `app.js`). Verify a live spoken turn in
   the browser: bubbles appear, the reply plays, the mic pauses during playback, and reloading
   restores the transcript.

---

## Keeping this document honest

Mirror every change to `Q:\g\documentation\voiceassistant.md` and keep the two byte-identical:

```powershell
Copy-Item webapp\voiceassistant\voiceassistant.md Q:\g\documentation\voiceassistant.md -Force
(Get-FileHash webapp\voiceassistant\voiceassistant.md).Hash -eq `
  (Get-FileHash Q:\g\documentation\voiceassistant.md).Hash
```
