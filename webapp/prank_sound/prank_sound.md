# Prank Sound

**A pocket soundboard for quick, harmless audio pranks.** Guests can play seven synthesized effects.
Signing in with the platform's existing Google account unlocks a private, persisted soundboard:
rename or remove any tile (including a default), add a microphone recording or freely licensed
Wikimedia Commons sound, and replace a tile's audio without changing its identity.

This document describes the app in enough detail to rebuild it from scratch.

- **Live:** <https://appbunker.org/prank_sound>
- **Owner:** `patrick.lebao@gmail.com`
- **Built:** 2026-08-31, from MasterBuilder task `56e32c33591348e4a7ca1db9580832c8`.

## 1. User experience

The root page opens directly on a two-column grid of square buttons. Guests start with 1 working
sample sound (Fart). Additional synthesized effects and custom sounds can be added.

| Button | Synthesized effect |
| --- | --- |
| Fart | A low sawtooth rumble with a fast wobble, falling pitch, and closing low-pass filter |
| Breaking | A frame impact, pane tear, nine randomized stereo resonances, and seven fading floor impacts |
| Air horn | Layered sawtooth and square tones with a short attack and decay |
| Footsteps | Four alternating low filtered impacts with stereo movement and falling sine tones |
| Keys | Six high-frequency clinks spread across the stereo field |
| Phone buzz | Three short low sine pulses like a phone vibrating on a table |
| Chair scrape | A filtered scrape, secondary friction layer, and descending low resonance |

Each press stops any effect still playing, starts the selected effect, marks that button as active,
and announces the sound through an ARIA live region. Playback starts from the press itself, which is
the user gesture browsers require before creating or resuming a Web Audio context. The buttons are
native `<button>` elements, so keyboard activation and focus behavior work without custom event
handling.

**Hold down and drag to rearrange:** Users can hold down on any tile for 250ms and drag it to
rearrange the board order. A subtle lift elevation and haptic pulse indicate the card is held. As the
card is dragged over other tiles, the grid rearranges live. Releasing commits the new order and persists
it immediately (via `PUT /api/sounds/reorder` when signed in, or `localStorage` when in guest mode).
A click suppressor prevents accidental sound triggering upon drag release. For accessibility, focused
tiles can also be reordered using `Alt + Arrow` keys with live polite announcements to screen readers.

### Private lists and editing

The shared Google sign-in is the only login; the app creates no separate credentials or accounts.
On the first successful list use for each Google `sub`, the server initializes the user with just 1
working sample sound (`fart`). Users can then add more sounds from Wikimedia Commons or by recording.
Removing all sounds leaves a genuinely empty board on subsequent loads and other devices.

**Add sound** opens an editor with a name and two audio sources. **Edit sounds** reveals an
**Edit / replace audio** control for every tile. Saving only a new name keeps its audio; choosing a
new source replaces the audio under the same tile ID. Delete removes the selected tile permanently.
New sounds append in creation order, and tiles can be rearranged at any time by holding and dragging.

- **Internet sounds:** describe a sound, preview Commons results, choose one, and save. Each result
  and saved Commons tile displays the work title/source link, artist/required credit, and license
  link. Attribution is independent of the user's editable tile label. Opening an existing tile's
  editor automatically searches its name so replacing its audio is a quick selection, not a fresh search.
- **Record:** request microphone access, record up to 30 seconds, stop/preview, then save. The browser
  caps recorded bytes at 5 MiB; the server independently enforces that byte cap. Leaving the editor
  stops microphone tracks and releases preview object URLs. Recording is unavailable when the
  browser lacks MediaRecorder/getUserMedia or permission is denied; internet sounds still work.
  A completed recording draft survives browsing the internet tab; returning to the recording tab
  selects that draft again. Closing the editor discards unsaved drafts. Hiding the page cancels an
  in-progress recording, and late microphone-permission responses have their tracks stopped.
- The list holds at most **40** sounds, including defaults. At capacity, remove a tile to add another;
  replacing or renaming an existing tile still works.
- One audio source plays at a time. **Stop audio**, switching sounds, and closing the editor stop
  previews/playback. Generated effects remain local Web Audio; recordings/Commons use audio URLs.

## 2. File map

```
webapp/prank_sound/
  __init__.py                              blueprint, standalone page, private response headers
  api.py                                  authenticated CRUD, CSRF, uploads, recording delivery
  schema.py                               lazy SQLAlchemy tables and race-tolerant creation
  store.py                                owner-scoped transactions, defaults, capacity limits
  commons.py                              bounded Commons search, metadata/license validation
  prank_sound.md                           this rebuild specification
  templates/prank_sound/index.html         opening selection screen
  static/css/prank_sound.css               Clawpilot theme and responsive square grid
  static/js/prank_sound.js                 Web Audio synthesis and interaction
  static/js/soundboard.js                  private-list loading, editing, recording, Commons search
webapp/tools/check_prank_sound.py           route, registry, manifest, and synthesis check
webapp/tools/check_prank_sound_api.py       isolated SQLite/mocked-Commons API regression tests
webapp/tools/check_prank_sound_ui.py        browser soundboard/editor regression checks
webapp/static/icons/prank_sound/            generated PS PWA icons
```

Platform wiring:

- `webapp/app.py` imports and registers `prank_sound.bp`.
- `webapp/registry.py` adds the launcher entry, owner, PWA short name, and theme color.
- `webapp/pwa.py` maps `prank_sound` to the `PS` icon initials.

## 3. Route contract

| Method | Route | Response |
| --- | --- | --- |
| `GET` | `/prank_sound` | `200 text/html`, the standalone sound selection screen |
| `GET` | `/prank_sound/` | `200 text/html`, the same screen; no redirect |
| `GET` | `/prank_sound/config` | Always `200` JSON with capability flags and limits |
| `GET` | `/prank_sound/api/sounds` | `200 {"sounds": [...]}`; initializes defaults once |
| `POST` | `/prank_sound/api/sounds` | `201 {"sound": {...}}`; adds one sound |
| `PATCH` | `/prank_sound/api/sounds/<id>` | `200 {"sound": {...}}`; renames and/or replaces audio |
| `DELETE` | `/prank_sound/api/sounds/<id>` | `200 {"ok": true}`; deletes permanently |
| `PUT` | `/prank_sound/api/sounds/reorder` | `200 {"ok": true, "sounds": [...]}`; reorders sound positions |
| `GET` | `/prank_sound/api/sounds/<id>/audio` | Owner-only recording bytes, `200` or ranged `206`; conditional `304` |
| `GET` | `/prank_sound/api/search?q=...` | `200 {"results": [...]}`, up to 12 vetted Commons results |

The platform also provides `GET /prank_sound/manifest.webmanifest`, derived from the registry, scope
`/prank_sound/`. All app page/config/API/media responses use `Cache-Control: private, no-store`,
`Vary: Cookie`, and `X-Content-Type-Options: nosniff`. Shared service-worker navigation caching does
not store pages; private API and recording routes are never opted into boot-asset caching.

### Configuration and authorization

`/config` returns `authEnabled`, `authenticated`, `storageEnabled`, `searchEnabled: true`,
`maxSounds: 40`, `maxRecordingBytes: 5242880`, and `maxRecordingSeconds: 30`. Signed-in responses
add `csrfToken`; signed-out responses omit it. Only a signed-in caller triggers a database probe
(lazy table creation and `SELECT 1`); a failed probe reports `storageEnabled: false`, never a 500.
Search is independently configured without credentials, not a promise that Wikimedia is reachable.

Every `/api/...` route requires a platform `auth.current_user()` with a Google `sub`. Email, display
name, requested IDs, or client-supplied owners never identify whose rows to access. Anonymous requests
return `401`. Every POST/PATCH/DELETE additionally requires the session-issued token in
`X-CSRF-Token`; missing, incorrect, or another account's token returns `403`. A token is bound to its
Google `sub` and regenerated when that account changes. Fetch `/config` again after changing accounts.
An inaccessible sound returns the same `404` as an absent one, including for private audio.

### Bodies and response objects

POST/PATCH accept either:

1. `application/json` with `{"name":"Door","kind":"commons","commonsTitle":"File:Door.ogg"}`.
   The server fetches the canonical Commons metadata again at save time. Client-supplied URLs,
   attribution, owner, IDs, and unknown fields are rejected. POST requires a name and source.
2. `multipart/form-data` containing `name`, `kind=recording`, and one file field `audio`.
   Filenames are ignored; advertised MIME and byte signatures must agree.

PATCH additionally accepts `{"name":"New label"}` alone. For source replacement, PATCH may omit
`name` to preserve it. An empty PATCH is invalid. Names are trimmed, 1–80 characters, with control
characters rejected. Only recording/Commons sources can be created through the API; built-in
sources are initialized by the server, not a caller-supplied synth expression.

Each `sound` has exactly:

```json
{
  "id": "stable-id",
  "name": "Door",
  "kind": "commons",
  "builtin": null,
  "audioUrl": "https://upload.wikimedia.org/wikipedia/commons/...",
  "attribution": {
    "title": "Original work title",
    "artist": "Plain-text creator and required credits",
    "license": "CC BY-SA 4.0",
    "licenseUrl": "https://creativecommons.org/licenses/by-sa/4.0/",
    "sourceUrl": "https://commons.wikimedia.org/wiki/File:Door.ogg"
  }
}
```

Built-ins have `kind: "builtin"`, a `builtin` synth identifier, and null `audioUrl`/`attribution`.
Recordings have `kind: "recording"`, null `builtin`/`attribution`, and a relative owner-gated
`audioUrl` (`/prank_sound/api/sounds/<id>/audio`). Commons have null `builtin` and an external URL.
New IDs are UUID hex strings; replacements preserve IDs, so even `fart` may become a recording.
List responses never load or contain recording bytes.

Search takes a trimmed `q` of 2–120 characters, rejects controls, and reduces input to search words
before adding the server's `filetype:audio` restriction. Each result contains `commonsTitle`, `name`
(suggested name, at most 80 characters), `audioUrl`, and the same attribution object.

### Errors and upload contract

Application errors are JSON `{"error":"human-readable explanation"}`:

| Status | Meaning |
| --- | --- |
| `400` | Invalid body/name/query/source/format, no verified free audio for a supplied File title, or the 40-tile limit |
| `401` | Not signed in |
| `403` | Missing/invalid CSRF token |
| `404` | Sound absent/not owned, or audio requested for a non-recording |
| `413` | Recording exceeds 5 MiB, multipart/request/form-part limits exceeded |
| `429` | Local Commons budget exhausted, all four upstream slots busy, or Commons throttling; `Retry-After: 60` |
| `502` | Commons timeout/network/status/malformed/oversized response |
| `503` | Private database unavailable/unconfigured |

`/config` is exempt from database error statuses and always returns its flags with `200`.
Invalid HTTP byte ranges on recording delivery retain Werkzeug's standard `416` response.

Supported upload MIME/signatures: WebM (`audio/webm`, EBML/WebM); Ogg (`audio/ogg` or
`application/ogg`, OggS + Opus/Vorbis); MP4/M4A (`audio/mp4` or `audio/x-m4a`, known `ftyp` brands);
MP3 (`audio/mpeg` or `audio/mp3`, ID3/MPEG header); WAV (`audio/wav`, `audio/x-wav`,
`audio/vnd.wave`, `audio/wave`, RIFF/WAVE/fmt/data). MIME codec parameters are accepted.
Unsupported/generic octet-stream MIME or mismatching bytes return `400`, regardless of filename.
The whole mutation body is bounded to 5 MiB + 64 KiB multipart overhead, at most 8 form parts,
with a 128 KiB parser/form memory bound. Each file is read at most 5 MiB + one byte.

This is signature validation, not a codec transcoder or antivirus. The backend does not decode
duration: 30 seconds is the recorder UI limit; 5 MiB is the authoritative server storage cap.
Recording delivery uses `send_file(BytesIO(...))`, conditional/range support, and a SHA-256 ETag;
authorization is checked before reading bytes or processing conditional headers.

## 4. Audio architecture

`prank_sound.js` lazily creates one `AudioContext` on the first press and reuses it. Every effect is
assembled locally from oscillators, gain envelopes, biquad filters, generated white-noise buffers,
stereo panners, and a dynamics compressor. Built-in synthesis needs no prerecorded assets, network
requests, third-party libraries, or service credentials. Custom audio takes the separate path below.

Breaking glass is deliberately staged rather than rendered as one noise burst:

1. a 100 ms band-passed impact and falling sine provide the weight of the object striking the pane;
2. an overlapping high-passed tear supplies the initial crack;
3. nine high-Q resonances use slightly randomized timing, pitch, decay, and stereo position so
   repeated presses do not sound like the same electronic chord;
4. seven short, progressively quieter high-frequency impacts model shards reaching the floor; and
5. a compressor catches the overlapping transients without flattening the other effects.

`createStereoPanner` is optional in older browsers; the `stereo()` helper connects the same layers
in mono when it is absent, so realism degrades without losing playback.

The script keeps the nodes created for the current effect. Before another effect starts, it attempts
to stop and disconnect those nodes, clears the old release timer, and resets the old button state.
Sources also have scheduled stop times, so an abandoned page cannot leave a tone running.

### Wikimedia Commons integration

`commons.py` calls only `https://commons.wikimedia.org/w/api.php` via existing `requests`: JSON
formatversion 2, `generator=search`, namespace 6, at most 12 files, `filetype:audio`, and
`imageinfo` properties `url|mime|mediatype|extmetadata`. Saving uses `titles=File:...` with redirect
resolution instead of search, then repeats validation; it never trusts a client preview result.
Titles must start with `File:`, contain 6–240 characters, and contain no controls.

A candidate must be `mediatype=AUDIO`, have a supported audio MIME, and use an HTTPS URL on
exactly `upload.wikimedia.org` beneath `/wikipedia/commons/`, with no fragment. Commons imageinfo's
known `utm_source`, `utm_campaign`, and `utm_content` tracking parameters are stripped; any other
query parameter is refused. Returned/saved media URLs therefore have no query.
The app links the original supported audio file; it does not transcode, fetch arbitrary media URLs,
proxy Commons audio, or upload third-party audio into the private database.

Only these licenses pass the intentionally conservative allowlist:

- CC BY / CC BY-SA versions 1.0, 2.0, 2.5, 3.0, 4.0, with a matching HTTPS
  `creativecommons.org/licenses/{by|by-sa}/{version}/` URL.
- CC0 / CC0 1.0 with the HTTPS Creative Commons Zero 1.0 URL.
- Explicit Public domain with Commons license code `pd`, `Copyrighted=false`, and no license URL
  or the recognized Creative Commons public-domain mark URL.

Noncommercial, no-derivatives, ambiguous, unrecognized, missing-license, and non-audio files are
excluded. HTML `Artist`, `Attribution`, and `Credit` metadata becomes plain text (script/style
content omitted), deduplicated and combined; at least one credit is required. Overlong credits
(4,000 characters) or work titles (1,000) are rejected rather than truncating license obligations.
`sourceUrl` is constructed from the server-returned canonical File title on
`https://commons.wikimedia.org/wiki/`; a supplied description URL is never trusted. Frontend code
renders credit text with `textContent`, and source/license links remain visible after saving.

No API key or extra package is needed. Requests identify
`AppBunker-PrankSound/1.0 (https://appbunker.org/prank_sound)`, have connect/read timeouts
3.05/8 seconds, reject redirects, and make no automatic retry. Response bodies are streamed with
a 1 MiB ceiling and a 15-second elapsed check between chunks (a blocked read can add its bounded
read timeout). Four nonblocking upstream slots cap concurrent work.

Per-process budgets allow 30 searches/canonical saves per Google `sub` per 60 seconds, and 120
overall per 60 seconds, including cache hits. Rate state is bounded to 2,048 owners; search results
use a 128-query LRU cache with a 120-second TTL. Saves always re-fetch, even after a cached search.
These are bounded abuse controls for the platform's one-worker deployment, not a distributed quota.

## 5. Styling and responsive behavior

The app extends the shared bare `base.html`, so it works both directly and inside the launcher
iframe without adding its own masthead. App-specific classes use the `ps-` prefix. The grid remains
two columns on phones; each tile uses `aspect-ratio: 1` and shorter supporting text is hidden below
32 rem so the primary labels stay legible. Editor text inputs are at least 16 px. Focus rings are explicit, tap
targets are large, and reduced-motion users receive neither the press transition nor flying-shard
animation.

The CSS defines the complete Clawpilot token set and uses only `var(--cp-*)` values for component
colors. The app theme/PWA color is `#b11f4b`.

## 6. Configuration, data, and degradation

No new environment variables or dependencies are introduced. Existing platform Google configuration
(`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `FLASK_SECRET_KEY`) supplies identity and the signed
session. Existing `db.get_engine()` configuration (`DATABASE_URL`, or the platform's Azure
connection-string alternatives) supplies persistence. There is **no Azure Blob dependency**.

Both tables belong to this app's SQLAlchemy `MetaData`, with lazy creation and a process lock;
concurrent table creation is accepted only after inspecting that both tables actually exist.

| Table | Columns and meaning |
| --- | --- |
| `prank_sound_users` | `owner_sub` VARCHAR(255) primary key; `initialized` Boolean, the persistent defaults-once marker |
| `prank_sound_sounds` | composite primary key (`owner_sub` VARCHAR(255), `id` VARCHAR(64)); `name` VARCHAR(80); `kind` VARCHAR(16); nullable `builtin` VARCHAR(16), `audio_url` VARCHAR(2048), `attribution` JSON, `audio` LargeBinary (PostgreSQL BYTEA), `mime` VARCHAR(32); `position` Integer |

Initializing and every mutation share one transaction: INSERT the owner marker ON CONFLICT DO
NOTHING, lock that owner row with `SELECT ... FOR UPDATE`, initialize defaults if needed, then
apply the operation. New sound count is checked while holding the same row lock; simultaneous adds
cannot exceed 40. Process-local striped locks (64) support SQLite tests and bound lock bookkeeping;
PostgreSQL's row lock is the cross-connection authority. Name-only changes preserve all source data;
source replacements clear the previous bytes/URL/credits atomically.

The maximum recording payload retained per account is 200 MiB (40 × 5 MiB). Listing selects metadata
only; media reads load only the owner's requested recording. Deleting a recording removes its live
row/bytes; database backups may retain earlier data under platform backup retention. The owner state
row remains even after all sounds are removed, deliberately preventing default resurrection.

| Unavailable capability | Behavior |
| --- | --- |
| Google unconfigured or signed out | Page and default synth sounds work; private APIs `401`; sign-in status explained |
| Database missing/down | Page/config remain `200`; signed-in config says storage disabled; private CRUD/media `503`; default synth sounds and authenticated Commons search remain independent |
| Wikimedia down/throttled | Search/new Commons saves `502`/`429`; stored recordings, built-ins, renames/deletes remain available |
| Commons file removed/replaced or URL unavailable | Its playback can fail; user can replace/delete it; no invented proxy fallback |
| Microphone denied/unsupported | Recording alone is unavailable; search/other playback/editing still work |
| Browser cannot decode a supported audio container | Playback/preview explains failure; select another file or recording |

Database `SQLAlchemyError`, `RuntimeError` (including absent connection string), and `OSError`
become logged JSON `503`s without exposing SQL/credentials; config catches the same failures and
returns flags. Upstream failures are logged without including private recording data.

If the browser has neither `AudioContext` nor `webkitAudioContext`, pressing a tile changes the live
status to `This browser cannot play generated sounds.` and does not fail the page. If the context is
suspended, each press asks it to resume before scheduling the sound.

## 7. Validation

From `webapp/`:

```powershell
python tools\check_prank_sound.py
python tools\check_prank_sound_api.py
python tools\check_prank_sound_ui.py
node --check prank_sound\static\js\prank_sound.js
node --check prank_sound\static\js\soundboard.js
```

The Python check covers both slash forms, all seven buttons, launcher ownership, manifest identity and
icon paths, `/health`, all seven synthesis functions, and the glass effect's visual shards, stereo
placement, layered impacts, and dynamics control.

The API check uses an isolated Flask blueprint, in-memory SQLite, and mocked `requests`; it never
calls production or creates synthetic usage. It covers config/page privacy, Google-sub ownership,
account-bound CSRF, default initialization including permanently empty lists, CRUD and replacement,
cross-account private audio, ranges/ETags, supported MIME signatures, exact/over-limit recordings,
concurrent capacity enforcement, sanitized Commons credits, free/non-free licenses, canonical save
revalidation, request timeouts/response bounds, caching/rate limiting, and database outages.

The UI check uses Playwright/Chromium with a fake microphone and a local Flask server. Mocked API
scenarios cover private editing, automatic search, preview exclusivity, search/save recovery,
draft preservation, permission cancellation, empty lists, and phone/safe-area layout. A final
integration scenario saves real MediaRecorder bytes through the actual API into a disposable SQLite
database, reloads the board, plays/range-reads the recording, checks anonymous refusal, and deletes it.
It never writes to the production database or searches Wikimedia.

## 8. Known gaps

- Effects are intentionally synthetic and may sound slightly different across browser audio engines.
- There is no shared/public board, audio trimming, transcoding, looping, or bulk import.
- Commons audio remains publicly hosted: the saved **list** is private, not the upstream audio.
  Playback contacts Wikimedia directly, subject to its availability/privacy terms. The app snapshots
  attribution and verifies at save time, not on every playback; files/metadata can change later.
- Free licensing does not waive personality/privacy/trademark rights. Users should respect context
  and only record audio they have permission to use.
- Some Commons audio/codecs and otherwise free licenses are deliberately excluded by the conservative
  validator; the app does not promise an exhaustive Commons catalogue.
- The server validates file signatures/bytes, not duration or codec decodability; recordings can
  still fail to play on a different browser.
- The page does not attempt autoplay; every effect is deliberately initiated by a user press.
