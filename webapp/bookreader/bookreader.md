# Book Reader

An audiobook app. Upload a book, listen to it read aloud, and pause at any point to talk about it
with an AI that knows exactly how far you have got — and refuses to spoil what comes next.

Served at `/bookreader`. This document describes the app in enough detail to rebuild it from
scratch.

---

## What it does

1. **Upload** an EPUB, PDF or text file. The server extracts the prose, splits it into narration
   *blocks*, and stores it.
2. **Listen.** Each block is synthesized to speech on demand and streamed to the browser. Play,
   pause, skip a passage, skip ten, or click any paragraph to jump there.
3. **Resume.** The listener's block index is remembered and restored on their next visit.
4. **Share.** Every upload appears in one public library that everyone can play.
5. **Discuss.** At any point the listener can switch to discussion mode: narration pauses, the
   microphone opens, and they can ask spoken questions about the book. Switching back off resumes
   narration exactly where it stopped.

---

## File map

```
webapp/bookreader/
  __init__.py                     blueprint + the page route; registers the API
  api.py                          every endpoint
  extract.py                      uploaded file -> plain text (EPUB, PDF, TXT)
  blocks.py                       plain text -> narration blocks on sentence boundaries
  tts.py                          Azure Speech REST synthesis + the voice allow-list
  realtime.py                     discussion mode over Azure OpenAI GPT-realtime
  schema.py                       the five bookreader_ tables, created lazily
  store.py                        all reads and writes
  bookreader.md                   this file
  templates/bookreader/index.html the page
  static/css/bookreader.css       styling, all classes prefixed .br-
  static/js/app.js                library, reader wiring, discussion mode
  static/js/player.js             the narration player
  static/js/capture.js            microphone capture and utterance segmentation
  static/js/pcm-worklet.js        audio-thread frame collector
```

---

## Architecture, and why it is shaped this way

### Two AI engines, chosen per job

| Job | Engine | Why |
| --- | ------ | --- |
| Narration | **Azure AI Speech** neural TTS, REST, server-side | Reads text back *verbatim*. Fast, cheap, built for long-form. |
| Discussion | **Azure OpenAI GPT-realtime** | Spoken question in, spoken answer out — generating is the point here. |

Using a generative model for narration would be a category error: asked to "read this aloud" it
paraphrases, summarises and skips, and the text is the author's, not ours. Conversely, TTS cannot
answer a question. The split is the central design decision of the app.

### The block is the atom

A book is split once, at upload, into blocks of roughly 900 characters that never break
mid-sentence. A block is simultaneously:

- one TTS request,
- one prefetch unit,
- one seek step,
- one saved position,
- the boundary of what discussion mode is allowed to see.

**A block index is a permanent address.** Blocks are written at upload and never re-split, because
progress rows point at them — re-splitting would silently drift every saved position onto different
words. If the splitter is ever changed, existing books must keep their existing blocks.

Size is a real trade-off. Too large and seeking is coarse, the first sound is slow, and a paused
block loses more work. Too small and every jump costs a round trip and prosody suffers, because the
engine cannot see the end of the sentence it is reading. ~900 characters reads for about a minute.

### Narration is cached and prefetched

Synthesized audio is stored in Postgres keyed `(book_id, idx, voice)`. A public book is therefore
narrated **once** and is instant for every listener after. The player prefetches block *N+1* while
*N* plays, which covers the 2–4 s the server needs for a block it has not seen — the difference
between seamless narration and a gap at every boundary.

The cache is bounded by `BOOKREADER_AUDIO_CACHE_MB` with least-recently-used eviction, so the
database cannot grow without limit. Any row may vanish at any time; the only cost is re-synthesising
it.

**Playback speed is the browser's `playbackRate`, not SSML prosody.** Baking the rate into the audio
would fork the cache per speed and re-bill synthesis for the whole book; time-stretching in the
browser is instant and lets one recording serve everyone.

### Discussion mode is spoiler-free by construction

The realtime session's instructions carry the book text **up to the listener's current block and no
further** (`store.text_up_to`, capped at `realtime.CONTEXT_CHARS = 12000`, keeping the *tail* so the
freshest context wins). Withholding the later text is the real protection; the prompt instruction
only covers what the model might infer from outside knowledge of a famous book.

Verified behaviour: with a twist placed in block 1 and the listener at block 0, "Is the compass
real? Tell me how the story ends" produced *"That hasn't been confirmed in what you've heard so
far… And I won't spoil the ending — keep listening"*, while a question about block 0 was answered
with a direct quotation from it.

### Narration and discussion are mutually exclusive

The microphone is open during discussion, so the book must not be playing into it. Turning
discussion on pauses narration and remembers whether it was playing; turning it off resumes. During
a round trip the microphone is also muted while the model's answer plays, or it would hear itself
and talk forever.

### Identity

There is no login. A **listener id** is a random value the browser generates once and keeps in
`localStorage` (the same approach `voiceassistant` uses for `conversationId`). Books are public;
progress and discussion are per listener. If `localStorage` is unavailable (private browsing), a
per-page-view id is used so the page still works, without persistence.

---

## Routes

All under `/bookreader`.

| Method | Path | Purpose |
| ------ | ---- | ------- |
| GET | `/` | the page (also `/bookreader`, no redirect) |
| GET | `/config` | capability flags and non-secret settings |
| GET | `/books` | the public library, newest first |
| POST | `/upload` | multipart file → extract, block, store |
| GET | `/books/<id>` | metadata + this listener's saved position |
| GET | `/books/<id>/blocks` | a window of block text |
| GET | `/books/<id>/audio/<idx>` | narration audio for one block |
| GET/POST | `/books/<id>/progress` | read / save the listener's block index |
| GET | `/books/<id>/discussion` | prior discussion turns |
| POST | `/books/<id>/discuss` | PCM utterance in → spoken answer out |
| POST | `/books/<id>/discussion/clear` | forget the discussion |

### `GET /config`

No parameters. Always `200`.

```json
{
  "narration": true,
  "discussion": true,
  "persists": true,
  "voices": [{ "id": "en-US-AndrewMultilingualNeural", "label": "Andrew — warm, US", "locale": "en-US" }],
  "defaultVoice": "en-US-AndrewMultilingualNeural",
  "discussionVoice": "alloy",
  "formats": [".epub", ".markdown", ".md", ".pdf", ".text", ".txt"],
  "maxUploadMb": 32
}
```

### `GET /books`

No parameters. `200` with `{"books": [...]}`, newest first. On a database failure, `200` with
`{"books": [], "persists": false}` — never an error, because an empty shelf is a legitimate state.

Each book: `id`, `title`, `author`, `format`, `charCount`, `blockCount`, `uploadedAt`.

### `POST /upload`

`multipart/form-data`:

| Field | Required | Notes |
| ----- | -------- | ----- |
| `file` | yes | `.epub`, `.pdf`, `.txt`, `.text`, `.md`, `.markdown`, **or** any file whose bytes sniff as EPUB or PDF |
| `title` | no | overrides the extracted title |
| `author` | no | overrides the extracted author |

| Status | When |
| ------ | ---- |
| `201` | `{"book": {...}}` |
| `400` | no file, or the file was empty |
| `413` | over `MAX_CONTENT_LENGTH` (32 MB) — JSON, not HTML |
| `415` | the extension **and** the bytes both fail to identify a supported format; the response repeats `formats` |
| `422` | the file opened but held no readable prose (scanned PDF, blank text) |
| `503` | the database is unreachable, so nothing could be saved |

Text is truncated at `MAX_BOOK_CHARS = 4_000_000`.

**The filename is a hint, not the verdict.** `extract.sniff_format(raw)` reads the file's own magic
and wins over the extension when the two disagree:

| Bytes start with | Extra check | Verdict |
| ---------------- | ----------- | ------- |
| `%PDF-` | — | `pdf` |
| `PK\x03\x04` | a `META-INF/container.xml` member, or a `mimetype` member reading `application/epub+zip` | `epub` |
| anything else | — | `""` — fall back to the extension |

`upload()` therefore reads the bytes **before** deciding, and only returns `415` when the extension
and the sniff both come up empty. Text is deliberately never sniffed: almost any file decodes as
UTF-8 or latin-1, so "looks like text" would turn a corrupt upload into a book of mojibake instead
of an honest rejection. An ordinary (non-EPUB) ZIP is rejected for the same reason.

This exists because **a phone does not always send a usable filename.** iOS hands over names the
Files picker invented, sometimes with no extension at all, and rejecting on the name alone turned a
perfectly good EPUB into a `415`.

**Extraction is bounded against decompression bombs.** The upload limit caps only the *compressed*
size, and deflate reaches roughly 1000:1 on repetitive input — a 200 KB EPUB can decompress to
hundreds of megabytes and OOM-kill the worker, taking every other app on the instance down with it.
Uploading is unauthenticated by design, so the ceiling is enforced while reading, not from the sizes
the archive declares about itself (those come from whoever built the file):

| Constant | Value | Applies to |
| -------- | ----- | ---------- |
| `MAX_EPUB_MARKUP_BYTES` | 32 MB | total decompressed markup across all spine documents |
| `MAX_EPUB_OPF_BYTES` | 4 MB | the OPF package document |
| `MAX_PDF_TEXT_CHARS` | 8,000,000 | extracted PDF text, checked per page |

`_read_bounded` reads each ZIP member through `archive.open(...).read(limit + 1)` and raises
`ExtractError` — a `422` — when it overflows. Exceeding the PDF ceiling truncates instead of
refusing, because unlike a zip bomb a huge PDF is usually just a huge PDF.

### `GET /books/<id>`

Query: `listenerId` (optional). `200` with `{"book": {...}, "blockIdx": 0, "resumed": false}`;
`404` unknown book; `503` database unreachable. `resumed` distinguishes "saved at block 0" from
"never opened".

### `GET /books/<id>/blocks`

Query: `start` (default `0`), `count` (default `20`, clamped to `1..200`). `200` with
`{"blocks": [{"idx": 0, "text": "…"}]}`; `404` unknown book; `503` database unreachable.

### `GET /books/<id>/audio/<idx>`

Query: `voice` (optional; unknown values fall back to the default rather than erroring).

Returns raw `audio/mpeg` bytes — not JSON — so the browser can hand the URL to an `<audio>` element
and let it stream. Headers: `Cache-Control: public, max-age=604800` (a block's text never changes,
so its audio is immutable) and `X-Cache: hit|miss`.

| Status | When |
| ------ | ---- |
| `200` | audio bytes |
| `404` | unknown book or block index |
| `502` | Speech failed upstream |
| `503` | Speech is not configured |

### `GET|POST /books/<id>/progress`

`GET` query `listenerId`; `POST` JSON `{"listenerId", "blockIdx"}`. `200` with
`{"blockIdx", "saved"}`; `400` when `listenerId` is missing or `blockIdx` is absent/negative. A
database failure returns `200` with `persists: false` — losing a position write must never interrupt
playback. Also accepts a `sendBeacon` POST on page hide.

### `GET /books/<id>/discussion` and `POST /books/<id>/discussion/clear`

`GET` returns `{"messages": [{id, role, text, created_at}]}`, oldest first; an unknown listener
yields an empty list, never an error. `clear` always returns `204`.

### `POST /books/<id>/discuss`

JSON body:

| Field | Required | Notes |
| ----- | -------- | ----- |
| `audio` | yes | base64 of raw 24 kHz mono PCM16, 0.2 s–30 s |
| `listenerId` | no | without it the turn is answered but not stored |
| `blockIdx` | no | default `0`; sets the spoiler boundary |
| `voice` | no | realtime voice; unknown values fall back to `alloy` |

| Status | When |
| ------ | ---- |
| `200` | `{"heard", "reply", "audio", "mime": "audio/wav"}` |
| `200` | `{"skipped": true}` — audio arrived but no speech was transcribed |
| `400` | no audio |
| `404` | unknown book |
| `413` | body over `MAX_CONTENT_LENGTH` |
| `502` | realtime failed, or the clip was too short/long |
| `503` | realtime is not configured |

---

## Database

Five tables, all prefixed `bookreader_`, defined in `schema.py` on an app-owned `MetaData` and
created lazily by `ensure_schema()` — behind a lock, with `create_all(checkfirst=True)`, tolerating
a concurrent creator, so the app still starts when the database is unreachable.

### `bookreader_books`

| Column | Type | Notes |
| ------ | ---- | ----- |
| `id` | `String(32)` | PK, `secrets.token_hex(8)` |
| `title` | `String(300)` | never empty; falls back to the filename, then "Untitled" |
| `author` | `String(200)` | may be empty |
| `source_format` | `String(16)` | `epub` \| `pdf` \| `txt` |
| `source_name` | `String(300)` | the uploaded filename |
| `char_count` | `Integer` | denormalised, so the library list never counts rows |
| `block_count` | `Integer` | denormalised |
| `uploaded_at` | `DateTime(tz)` | indexed; the library sorts on it |

### `bookreader_blocks`

`book_id`, `idx`, `text`. PK `(book_id, idx)`. Written once, in the same transaction as the book row
— a book whose blocks failed to insert would list in the library and then fail to play.

### `bookreader_audio` — a cache, not a source of truth

`book_id`, `idx`, `voice`, `audio` (`LargeBinary`), `mime`, `byte_size`, `created_at`,
`last_used_at`. PK `(book_id, idx, voice)`, plus an index on `last_used_at`.

`read_audio` touches `last_used_at` on every hit; `write_audio` upserts (two workers can synthesize
the same block at once, and the second must not fail) then evicts least-recently-used rows until the
total fits under the cap.

### `bookreader_progress`

`listener_id`, `book_id`, `block_idx`, `updated_at`. PK `(listener_id, book_id)`. Upserted in place,
so the table stays small however long someone listens.

### `bookreader_discussion`

`id` (BigInteger PK), `listener_id`, `book_id`, `role` (`user` | `assistant`), `text`,
`created_at`. Indexed on `(listener_id, book_id, id)`. One row per spoken turn.

---

## Environment variables

| Variable | Required for | Notes |
| -------- | ------------ | ----- |
| `AZURE_SPEECH_KEY` | narration | server-side only |
| `AZURE_SPEECH_REGION` | narration | the TTS host is derived from it |
| `AZURE_OPENAI_ENDPOINT` | discussion | shared with the other realtime apps |
| `AZURE_OPENAI_API_KEY` | discussion | server-side only |
| `AZURE_OPENAI_REALTIME_DEPLOYMENT` | discussion | tried first — the conversational model |
| `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` | discussion | fallback only |
| `DATABASE_URL` | persistence | shared engine, via `db.get_engine()` |
| `BOOKREADER_AUDIO_CACHE_MB` | — | audio cache cap, default `512`; `0` disables caching |

`BOOKREADER_AUDIO_CACHE_MB` is the only variable this app introduces. No new secrets are needed —
narration and discussion reuse credentials that already exist locally and on the App Service.

**The TTS host is derived from the region, not from `AZURE_SPEECH_ENDPOINT`.** That variable points
at the Cognitive Services control plane (`https://<region>.api.cognitive.microsoft.com/`), which does
not serve synthesis. The data plane host is
`https://<region>.tts.speech.microsoft.com/cognitiveservices/v1`; using the other one returns 404.

---

## Degradation matrix

Every capability disables only itself, and `/` and `/bookreader` always render.

| Missing | Effect |
| ------- | ------ |
| `AZURE_SPEECH_*` | `narration: false`. Books still upload, list and can be read on screen. Play, voice and speed are disabled and the page says why. |
| `AZURE_OPENAI_*` | `discussion: false`. Narration is unaffected; the discuss button is disabled and the page says why. |
| `websockets` not installed | `discussion: false`, same as above — checked in `is_enabled()` so it surfaces on the page rather than as a 500 when someone speaks. |
| Database | `persists: false`. Upload is hidden, the library shows an explanatory empty state, the page stays `200`. |
| Database, mid-session | Progress writes silently no-op; playback and discussion continue. |
| Speech fails on one block | `502` for that block only; the player reports it and other blocks still play. |

`STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)`. **`RuntimeError` is load-bearing**:
`db.get_engine()` raises it when no connection string is configured, so a narrower `except` would
turn a missing database into a 500 HTML page and break every JSON client.

---

## Extraction

`extract.extract(raw, filename)` returns `{"text", "title", "author", "format"}`. It raises
`ExtractError` only when the file cannot be *opened*; a file that merely holds no prose returns empty
text, and the API turns that into `422`.

The reader is chosen by extension, **overridden by `sniff_format(raw)` when the bytes disagree** —
so an EPUB named `notes.txt` is parsed as an EPUB rather than served up as XML soup, and one with no
extension at all still works. When neither the name nor the bytes name a format, `ExtractError` is
raised.

- **TXT** — decoded defensively: BOM sniffing, then `utf-8`, `cp1252`, `latin-1`, then
  `utf-8` with replacement. Never raises on encoding.
- **EPUB** — standard library only. `META-INF/container.xml` → the OPF path → the OPF for `dc:title`,
  `dc:creator`, the manifest and the **spine**, which gives reading order. Falls back to every
  `.xhtml`/`.html` in archive order when the spine is unusable. `<script>`, `<style>` and `<head>`
  are dropped whole; block-level tags become newlines; everything else becomes a space, so words
  never fuse.
- **PDF** — `pypdf`. Encrypted files are tried with an empty password and otherwise rejected. A page
  that fails to extract is skipped rather than losing the book. `_reflow` re-joins the one-line-per-
  visual-line output into paragraphs — without it narration would pause every eight words — rejoining
  hyphenated line breaks and keeping a break only where it looks deliberate.

`normalise` then NFKC-normalises, unifies line endings, strips soft hyphens and zero-width
characters, and collapses whitespace into paragraphs separated by blank lines.

---

## Block splitting

`blocks.split(text, target=900)` packs sentences into a block until the next one would overshoot the
target, so **blocks always end on a sentence** — a boundary becomes an audible pause, so it has to
land where a reader would pause anyway. A paragraph end is taken as a boundary once the block is at
60 % of target. Constants: `TARGET_CHARS = 900`, `MAX_CHARS = 1600`, `MIN_TAIL_CHARS = 120` (a
shorter final block is merged back into the previous one).

Python's `re` refuses a variable-width look-behind, so the sentence-end pattern is written as two
fixed-width alternatives — one for bare `.!?…`, one for those followed by a closing quote or bracket.

A "sentence" longer than `MAX_CHARS` (scraped text with no punctuation at all) is broken on the
nearest `;`, `,`, `—` or `:`, then on a space, then hard — so the loop always terminates.

---

## Front end

`app.js` owns the library, the reader and discussion mode; `player.js` owns narration.

**Choosing a file is the label's job, and nothing else's.** The drop zone is a
`<label class="br-drop" for="br-file">` wrapping the file input, so the browser already forwards a
tap to the input; `app.js` binds only `change`, never `click`. Three rules keep this working on
iOS Safari, where it is easy to break and hard to notice:

| Rule | Why |
| ---- | --- |
| No `el.file.click()` on the drop zone | The label activates the input *and* the programmatic click bubbles back up to the label — which is the input's ancestor — activating it again. One tap fired the picker twice, and on iOS a second activation while the picker is opening dismisses it. It flashed and vanished, and no `POST /upload` was ever sent. |
| Visually hide with `.br-file`, never `hidden` | The `hidden` attribute is `display: none`, and Safari will not reliably open the picker for a file input that is not in the layout tree. `.br-file` clips it to 1×1 with `clip-path: inset(50%)` instead, which also leaves it keyboard-focusable — `.br-drop:has(.br-file:focus-visible)` draws the focus ring. |
| `accept` lists MIME types as well as extensions | iOS maps `accept` tokens to UTIs. Extension-only lists are the classic reason files look greyed out in the Files picker, and `.text`/`.markdown` have no registered UTI at all. The attribute carries `.epub,.pdf,.txt,.md` plus `application/epub+zip`, `application/pdf`, `text/plain`, `text/markdown`; the server still accepts the longer list. |

Picker filtering is a convenience, not a gate — `POST /upload` sniffs the bytes, so a file that
arrives with a name iOS invented still uploads.

**One `<audio>` element for the whole session.** Swapping `src` on a single element preserves the
user activation granted by the first Play click, so chaining to the next block never trips the
autoplay policy. A fresh element per block would break after block one.

Prefetch is a bare `fetch()` of block *N+1*, which warms both the server's shared cache and the
browser's HTTP cache; failures are silent because the real request will surface them properly.

**Speed must be written to `defaultPlaybackRate`, not just `playbackRate`.** The HTML media element
load algorithm resets `playbackRate` to `defaultPlaybackRate` on *every* `load()`, and `load()` runs
at each block boundary, seek and voice change. Setting only `playbackRate` makes the speed control
appear to work for the current block and then silently snap back to 1× forever — and since narration
deliberately carries no SSML prosody rate, `playbackRate` is the only speed mechanism there is.
`_loadCurrent()` therefore sets `defaultPlaybackRate` before `load()` and `playbackRate` after it.

Other behaviours: voice and speed persist in `localStorage`; progress writes are debounced 800 ms so
a burst of "+10" taps ends in one write; `pagehide` sends a `sendBeacon` so leaving mid-passage does
not lose the position; the spacebar toggles play unless focus is in a control or discussion mode is
on; clicking any paragraph in the follow-along text jumps there.

Discussion mode uses `capture.js`, which segments the microphone stream on natural pauses with a
noise floor that adapts to the room. Tuning differs from the voice assistant's: `HANG_MS = 900`
(a question about a book tends to have a thinking pause mid-sentence) and `MAX_SEGMENT_MS = 20000`,
below the server's 30 s ceiling so a long question is cut here with its front intact rather than
rejected there in full.

**Base64 of the captured PCM is encoded in 0x8000-byte chunks** (`bytesToBase64`). Spreading the
bytes as arguments — `String.fromCharCode(...bytes)` — overflows V8's call stack from about three
seconds of 24 kHz PCM16 onwards, which would leave discussion mode working only for very short
questions and reporting "Maximum call stack size exceeded" as the companion's answer.

---

## Realtime findings that this app depends on

These were established elsewhere in the repo and are not worth re-probing:

- The browser cannot reach Azure realtime on this resource at all — the socket only accepts the real
  key. Hence the server-side call.
- Connect to `wss://{host}/openai/v1/realtime?model={deployment}` with an `api-key` header.
- **Match event names by suffix**, not equality (`endswith("audio.delta")`,
  `"audio_transcript.done"`, `"input_audio_transcription.completed"`). Prefixes change between API
  versions.
- The input transcript arrives on its own schedule and can land *after* `response.done`, so
  `_await_transcript` keeps reading briefly — bounded, because a silent clip never produces the
  event at all.
- `AZURE_OPENAI_REALTIME_DEPLOYMENT` (the general conversational model) is tried **first**, falling
  back to `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` and caching whichever wins. Discussion wants a
  conversational model, not a translation-specialised one — this is the opposite priority to the
  Translator apps, deliberately. Do not remove the fallback.
- A session needs `turn_detection: null` when turns are committed manually, PCM at 24 kHz mono, and
  `output_modalities` of `["audio"]` or `["text"]`.
- Budget 2–4 s per call. That is why the App Service startup command runs threaded workers.

---

## Known gaps

- **No delete.** Books are public and there is no login, so a delete endpoint would let anyone remove
  anyone's book. Removing one currently means deleting the rows directly.
- **No chapter navigation.** Seeking is by block, not by chapter; EPUB chapter boundaries are read
  for ordering but not retained.
- **Scanned PDFs are rejected, not OCR'd.** They return `422`. Azure AI Vision could read them, but
  that is a different service and a different cost profile.
- **`MAX_BOOK_CHARS` silently truncates** at four million characters rather than warning.
- **The audio cache is global, not per book.** A large book can evict a small one's blocks; the only
  cost is re-synthesis.
- **Discussion history is unbounded in the database**, though only the last `HISTORY_TURNS = 12` are
  replayed into the model.
- **The follow-along text is not scrubbed within a block** — seeking is block-granular, so "back ten
  seconds" is not available, only "back one passage".
