# Memorial

**A place to remember someone.** A family creates a page for a person who has died, fills it with
their photographs and their story, and shares the link. A visitor arriving at that link sees the
photographs playing as a slideshow with the sound running alongside them, reads the story, and
leaves a few words or lights a candle.

This document describes how the app works in enough detail to **rebuild it from scratch**.

- **Live:** <https://appbunker.org/memorial>
- **Owner:** `lehoangphu@gmail.com`
- **Built:** 2026-08-23, from MasterBuilder task `71270d21e09f47fab35cddbb90140ed1`.

---

## 1. What it does

| Who | Can |
| --- | --- |
| Anyone, signed in or not | Browse the directory, open any memorial, watch the slideshow with sound, read the story, **share it**, leave a tribute |
| A signed-in Google account | Create a memorial |
| **The account that created a memorial** | Edit its details, add and caption photographs and audio, set the slideshow order, generate narration, moderate tributes, delete the whole page |
| The author of a tribute | Withdraw their own tribute |

The permission model is one sentence: **a memorial is editable by the Google account that created
it, and by nobody else.** That is enforced server-side on every mutating route. The front end hides
controls a visitor cannot use, but hiding is presentation — the 403 is the rule.

---

## 2. File map

```
webapp/memorial/
  __init__.py                     the blueprint and the two page routes
  api.py                          every HTTP route, and the degradation rules
  access.py                       who may edit — the whole permission model, in one place
  store.py                        data access; plain dicts in and out, no SQLAlchemy in the routes
  schema.py                       the three memorial_* tables, created lazily
  narration.py                    Azure Speech: turning a written story into a spoken one
  share.py                        the absolute link to a memorial, and that link as a QR code
  memorial.md                     this file
  templates/memorial/index.html   one document that renders the directory and a memorial
  static/css/memorial.css         every rule prefixed .mm-
  static/js/memorial.js           the slideshow, the creator's tools, sharing and the tribute form
webapp/tools/
  check_memorial.py               server-side: routes, permissions, ranges, narration, teardown
  check_memorial_slideshow.py     browser: the slideshow really plays, and autoplay is never lost
  check_memorial_share.py         the QR decodes back to the link beside it, and the overlay works
webapp/static/icons/memorial/     generated PWA icons (MR on #8b6fae)
```

Wired into the platform in three places, and nothing else:

- `webapp/app.py` — `from memorial import bp as memorial_bp` and `app.register_blueprint(...)`.
- `webapp/registry.py` — one `SubApp`, which is what puts it on the home launcher.
- `webapp/pwa.py` — `INITIALS["memorial"] = "MR"`, which is what its generated icon says.

No new dependency, and **no new environment variable** — it uses the platform's existing database,
the shared Speech pool, and the `qrcode` encoder that was already in `requirements.txt`.

---

## 3. Architecture, and why it is shaped this way

### 3.1 One document, two page routes

```
GET /memorial            -> the directory
GET /memorial/m/<id>     -> one memorial
```

Both render `templates/memorial/index.html`. The id is handed to the front end in a data attribute
(`data-memorial-id`) and the script decides which screen to show.

**Why a real URL and not a fragment.** A memorial exists to be *shared* — the link goes in a message
to the rest of the family. A `#hash` never reaches the server, so it cannot be a `<link>` preview, it
cannot be logged, and it breaks the moment anything strips fragments. `/memorial/m/<id>` is an
ordinary path that any of those handle.

The directory's cards are real `<a href="/memorial/m/…">` anchors, so with JavaScript off the app
degrades to a working list of working pages.

### 3.2 The launcher frames it, and that is load-bearing for sound

The home launcher opens each app in an iframe. `#app-iframe` already carries
`allow="geolocation; screen-wake-lock; microphone; autoplay; web-share"` — **`autoplay` in that list
is what lets the slideshow's sound start at all inside the frame.** Permissions Policy defaults to
`self` for the top document only, so without it a framed memorial would be silently denied. Nothing
was added to that list for this app; it inherits it.

### 3.3 Bytes live in the database

Photographs and audio are stored as `LargeBinary` in `memorial_media`, not on disk. App Service's
filesystem does not survive a redeploy, and a memorial that loses its photographs on the next deploy
is worse than one that never had them. They are served back one at a time from
`/memorial/api/media/<id>/raw`; **no list response ever carries a byte of media**, or a page with
thirty photographs would be a thirty-photograph JSON document.

### 3.4 Range requests are not optional

`/api/media/<id>/raw` implements `Range`/`206`/`416`. The slideshow's audio is a media element the
browser expects to seek, and Safari in particular will refuse to play a long track served without
range support — with nothing on the page explaining why. The implementation follows Anle's.

---

## 4. The slideshow, and the one hard problem in this app

The photographs are stacked absolutely on top of one another and cross-faded by toggling
`data-active`, with a very slow scale drift. **A sliding strip was rejected**: a memorial's
photographs are wildly different shapes — a phone snap beside a scanned square print — and a strip
makes that ragged where a fade does not.

Two CSS facts are load-bearing and were both found by the browser check, not by reading:

- **`.mm-slides` and `.mm-slide` are `pointer-events: none`.** An `opacity: 0` element still swallows
  clicks, so the stack of hidden photographs sat over the control bar and ate every press on it. The
  controls looked present and did nothing, with no error anywhere.
- **The caption and the dots live *outside* `.mm-stage`.** Inside it they are overlaid by the slide
  stack and clipped by its `overflow: hidden`, which is the same failure one level down.

### 4.1 Autoplay: the failure that is invisible by design

`audio.play()` returns a promise that **rejects** when the browser wants a user gesture first. It
does not throw synchronously, it does not log, and it does not surface anywhere on the page. Ignore
that rejection and the memorial opens mute, permanently, and the visitor never learns there was a
recording at all. This is the single most important behaviour in the app, because the task's whole
request — *"automatically play the audio alongside the pictures"* — is exactly the thing browsers
are entitled to refuse.

So the page does three things in order:

1. **Start the photographs unconditionally.** They need no permission. A blocked audio track must
   never cost the visitor the slideshow too.
2. **Attempt the sound**, and catch the rejection.
3. **Only if refused**, reveal the full-stage `Play with sound` overlay. One tap is the gesture, and
   the overlay gets out of the way.

Where autoplay *is* permitted — an installed PWA, or a tab the visitor has already interacted with —
the overlay never appears at all. `check_memorial_slideshow.py` drives both cases in two Chromium
instances and asserts each behaves differently.

> **Trap for anyone re-testing this.** Playwright launches Chromium with
> `--autoplay-policy=no-user-gesture-required` among its **own default arguments**, so *adding* the
> strict flag changes nothing and the blocked-autoplay test passes for the wrong reason. It has to be
> removed with `ignore_default_args=[...]`, not argued with.

### 4.2 The audio playlist

`audio.loop` is always `false`; sequencing is done on the `ended` event:

- several tracks -> advance to the next, wrapping, so the sound lasts as long as the photographs;
- exactly one track and it is **generated narration** -> stop. A reading has an end and should be
  allowed to reach it; looping a eulogy is not a feature.

### 4.3 Other player behaviour

- `slideSeconds` (3–30, default 7) is the creator's choice, stored per memorial.
- Controls: previous / play-pause / next / mute, plus dots, plus `←`/`→`/space, ignored while a text
  field has focus.
- The control bar is revealed on hover, focus-within, or a first touch (`data-touched`), since a
  touch device has no hover and would otherwise never see it.
- The show **stops with the tab** (`visibilitychange`). A slideshow that kept advancing in a
  background tab would return to a photograph nobody chose.
- `prefers-reduced-motion` drops the drift and shortens the fade.

---

## 5. Narration — the reason the sound is usually there at all

The task asks that audio play with the photographs. A family that has a recording of the person, or
a piece of music, uploads it. **Most families have neither**, and a slideshow with no sound is the
feature missing. So the creator can press **Read the story aloud** and the written story becomes a
spoken one, stored as an ordinary audio track that the player cannot tell from an uploaded file.

`narration.py`:

- goes through **`webapp/speech_pool.py`**, never `AZURE_SPEECH_KEY` directly, so a story the primary
  Speech resource cannot serve is read by the backup instead of failing. `/config` reports
  `narrationResources` with per-resource health, because a silent fallback is how a dead primary goes
  unnoticed;
- offers four **multilingual** voices (`en-US-AvaMultilingualNeural` by default). Multilingual on
  purpose: a memorial carries names and places from other languages, and a monolingual voice mangles
  exactly the words that matter most;
- reads at `rate="-8%"` — this is a eulogy, not an announcement;
- **chunks the story at sentence boundaries** (`CHUNK_CHARS = 1800`) and concatenates the resulting
  MP3s. MP3 is a stream of self-contained frames, so joining the bytes yields one playable file with
  no re-encoding. **This is why the output format is MP3 and not WAV**, where the same trick would
  leave a RIFF header in the middle of the audio;
- escapes the text into SSML. A single `&` in a typed story would otherwise make the document invalid
  and Azure would answer 400 for that chunk — a silent gap in the middle of a reading;
- caps the story at `MAX_STORY_CHARS = 24000`, past which "generate narration" stops being a click;
- **replaces** rather than appends: re-reading an edited story deletes the previous generated track
  (`narration = true`), or a memorial ends up with a stack of stale readings all trying to play.

Measured: a two-paragraph story returned ~61 KB of real MP3 (`ff f3 …` frame header) end to end
through the pool.

---

## 6. Sharing — a QR code and a link, from one string

A memorial exists to be passed around, and it is passed around in two situations that need
different things: a phone held out to somebody standing next to you, and a link sent to somebody who
is not. **Share this memorial** opens one overlay that carries both.

### 6.1 It belongs to every visitor, not to the creator

The button sits under the name, in `.mm-page-actions`, and is visible to **anyone**. It is
deliberately *not* in `#mm-owner-tools`, which is hidden for every visitor who is not the creator —
the family is rarely the person holding the phone at a funeral, and a share control only the owner
can see is a share control almost nobody uses. `check_memorial_share.py` asserts it has not drifted
back in there, because the regression is invisible to anyone testing while signed in as the owner.

The earlier owner-only **Copy link** button is gone; this replaces it. Two share affordances on one
page is worse than one.

### 6.2 The link is built by the server, and this is the load-bearing part

`GET /api/memorials/<id>/share` returns `{url, qr, name}` and the page never assembles a link
itself. Two reasons, and both are silent failures:

- **The home launcher frames every app in an iframe** (§3.2). Inside it, `location.href` is the
  *launcher's* URL, not this memorial's — a link built in the browser would hand people the app
  directory. The old owner-only button used `location.origin + memorial.url`, which happened to
  work only because it never read the path.
- **The picture and the text must be the same string.** They are generated from one variable in one
  request. Generated separately, a QR code that points somewhere the text beside it does not is
  indistinguishable from a correct one — nobody can read a QR code by looking at it.

`share.share_url()` uses `url_for(..., _external=True)`, which is `https://appbunker.org/...` in
production **only because `auth.py` installs `ProxyFix`**. Without it, App Service's TLS-terminating
proxy would make every shared link say `http://`.

### 6.3 The QR code

`share.py` uses `qrcode` (already a dependency — Timer shares chains the same way), encoder only,
never its image backends: their SVG factories size the picture in millimetres, which is meaningless
for something scaled by CSS. Three details are load-bearing, and each is a way a code fails while
looking perfectly fine:

| Detail | Why |
| ------ | --- |
| Drawn **dark-on-white explicitly** (`#000000` on a `#ffffff` `<rect>`), and placed on a white plate in the overlay | Memorial follows the platform's dark scheme and paints each page in the family's accent. A code that inherited either renders light-on-dark at night, which scanners are entitled to reject and most phones do. It is served as an image, so no stylesheet could correct it |
| The **four-module quiet zone is inside the `viewBox`** | It is required by the specification, not decoration. A code cropped to its own modules often will not acquire at all, and the failure reads as "my phone is bad at QR codes" |
| **SVG sized in modules**, `shape-rendering="crispEdges"` | The overlay scales it to whatever the screen gives. Anti-aliased module edges blur the finder patterns a camera locks onto |

Error correction is level **M** (~15%): a memorial URL is short, so M costs a version or two of size
and buys tolerance of a screen photographed at an angle or half-shadowed by a finger — which is
exactly how this code gets scanned.

It arrives as a `data:` URI in the same answer and is rendered in an `<img>`, never inlined: an
image element renders SVG sandboxed, with no script and no external loads.

### 6.4 The overlay

A native `<dialog>` opened with `showModal()`, like the app's other two, so the backdrop, the focus
trap and Esc come from the platform. Clicking the backdrop closes it; the click is guarded on
`event.target === dialog`, which is what distinguishes the backdrop from the card.

- **Copy link** uses `navigator.clipboard.writeText`, falling back to an off-screen `<textarea>` and
  `document.execCommand("copy")`. The fallback is not decoration — the Clipboard API is unavailable
  on insecure origins and refused in some embedded browsers, and it *rejects* rather than throwing,
  so without it the button silently does nothing.
- **Share…** appears only when `navigator.share` exists, so it is never a button that fails on the
  tap. It works inside the launcher because `#app-iframe` carries `allow="… web-share"`.
- The URL is printed under the code with `user-select: all` and `overflow-wrap: anywhere`, so it can
  be grabbed by hand when both of the above fail, and does not overflow the card.
- The answer is cached per memorial id, so reopening the overlay is instant.
- **If the request fails the overlay still hands over a link** — the origin plus the known path,
  with the error said plainly. An overlay that opens with nothing in it is worse than no button.

### 6.5 The accent had to move to `:root`, and why

`--mm-accent` used to be declared on `.mm`. **A modal `<dialog>` is a sibling of the page, not a
descendant of it**, so inside one the variable resolved to nothing — and `background: var(--mm-accent)`
with no value is *transparent*, not an error. Every `.mm-btn-primary` in every dialog was therefore
white text on nothing: the new **Copy link** button, and also the **Save** button on "Create a
memorial" and **Read it** on the narration dialog, which had shipped invisible.

The variable is now declared on `:root` and set by the script on `document.documentElement`, so the
dialogs inherit it. `check_memorial_share.py` measures the computed `background-color` of the
primary button in **all three** dialogs, because nothing about this failure appears in the DOM.

---

## 7. Routes

Base: `/memorial`. Everything except the two page routes returns JSON.

### Pages

| Method | Path | Returns |
| ------ | ---- | ------- |
| `GET` | `/memorial` | 200 HTML — the directory |
| `GET` | `/memorial/m/<memorial_id>` | 200 HTML — always 200; a missing memorial is resolved client-side into the "not found" screen |

Both use `strict_slashes=False`, so `/memorial` and `/memorial/` both serve the page with no redirect.

### `GET /memorial/config`

Non-secret bootstrap. Always 200.

```jsonc
{
  "persists": true,           // the database is reachable
  "signIn": true,             // Google sign-in is configured
  "signedIn": false,          // …and this caller is signed in
  "viewerEmail": "", "viewerName": "",
  "narration": true,          // a Speech resource is configured
  "voices": [{"id": "en-US-AvaMultilingualNeural", "label": "Ava — warm, female"}, …],
  "defaultVoice": "en-US-AvaMultilingualNeural",
  "narrationResources": [{"name": "PhuAzureSpeech", "role": "primary", "healthy": true, …}],
  "tokens": ["candle", "flower", "heart", "dove", "star"],
  "maxUploadBytes": 33554432,
  "maxCommentChars": 2000,
  "slideSeconds": {"default": 7, "min": 3, "max": 30}
}
```

### Memorials

| Method | Path | Auth | Codes |
| ------ | ---- | ---- | ----- |
| `GET` | `/api/memorials` | none | `200 {memorials: [...]}`; `{memorials: [], persists: false}` with no database |
| `POST` | `/api/memorials` | signed in | `201 {memorial}` · `400` blank name · `401` not signed in · `503` no storage |
| `GET` | `/api/memorials/<id>` | none | `200 {memorial}` · `404` · `503` |
| `PATCH` | `/api/memorials/<id>` | creator | `200 {memorial}` · `400` blank name · `403` · `404` · `503` |
| `DELETE` | `/api/memorials/<id>` | creator | `200 {ok: true}` · `403` · `404` · `503` |
| `GET` | `/api/memorials/<id>/share` | none | `200 {url, qr, name}` · `404` · `503` |

The share answer, in full — the link and the picture of it, generated from one string (§6.2):

```jsonc
{
  "url": "https://appbunker.org/memorial/m/2f1c…",
  "qr":  "data:image/svg+xml;base64,PHN2ZyB4bWxucz0…",
  "name": "Nguyen Thi Lan"      // only so the <img alt> can name who the code leads to
}
```

`POST`/`PATCH` body: `name` (required, ≤200), `headline` (≤200), `born`/`died` (≤60), `story`,
`accent` (≤16), `slideSeconds` (clamped to 3–30). Unknown keys are ignored, not rejected.

A memorial object:

```jsonc
{
  "id": "…", "name": "…", "headline": "…", "born": "1932", "died": "2026",
  "story": "…", "accent": "#8b6fae", "slideSeconds": 7,
  "createdAt": "…", "updatedAt": "…",
  "photoCount": 3, "hasAudio": true, "tributeCount": 2,
  "coverUrl": "/memorial/api/media/<first photo>/raw",
  "url": "/memorial/m/<id>",
  "canEdit": false,
  // only on GET /api/memorials/<id>:
  "photos": [ …media… ], "audio": [ …media… ], "comments": [ …tributes… ]
}
```

**`createdBy` is never in a response.** It is the permission key, and a memorial is a public page —
publishing the family's address on it is how it collects spam. `canEdit` answers the only question
the client actually has.

### Photographs and audio

| Method | Path | Auth | Codes |
| ------ | ---- | ---- | ----- |
| `POST` | `/api/memorials/<id>/media` | creator | `201 {item}` · `400` no file / empty / not image or audio · `403` · `413` over 32 MB · `503` |
| `POST` | `/api/memorials/<id>/media/reorder` | creator | `200 {media: [...]}` · `400` · `403` · `503` |
| `GET` | `/api/media/<itemId>/raw` | none | `200` · `206` with `Range` · `416` · `404` · `503` |
| `PATCH` | `/api/media/<itemId>` | creator | `200 {item}` · `400` nothing to update · `403` · `404` · `503` |
| `DELETE` | `/api/media/<itemId>` | creator | `200 {ok: true}` · `403` · `404` · `503` |

`POST …/media` is `multipart/form-data`: `file`, optional `kind` (`image`/`audio`, otherwise inferred
from the MIME type), optional `caption`.

`reorder` takes `{order: [id, …]}` and is **scoped to the memorial in the path** — without that
guard a creator could renumber items on someone else's memorial by naming their ids.

A media object:

```jsonc
{ "id": "…", "memorialId": "…", "kind": "image", "caption": "On the porch",
  "mime": "image/png", "sourceName": "gran.png", "byteSize": 91234,
  "position": 0, "narration": false, "createdAt": "…",
  "url": "/memorial/api/media/…/raw" }
```

### Narration

| Method | Path | Auth | Codes |
| ------ | ---- | ---- | ----- |
| `POST` | `/api/memorials/<id>/narrate` | creator | `201 {item, voice}` · `400` empty or oversized story · `403` · `404` · `502` Speech failed on every resource · `503` narration not configured / no storage |

Body: optional `voice` (anything not offered falls back to the default — never trust a voice name
from the client).

### Tributes

| Method | Path | Auth | Codes |
| ------ | ---- | ---- | ----- |
| `GET` | `/api/memorials/<id>/comments` | none | `200 {comments: [...]}`; `{comments: [], persists: false}` with no database |
| `POST` | `/api/memorials/<id>/comments` | none | `201 {comment}` · `400` empty, or anonymous with no name, · `404` no such memorial · `503` |
| `DELETE` | `/api/comments/<commentId>` | creator **or** author | `200 {ok: true}` · `403` · `404` · `503` |

Body: `body` (≤2000), `token` (one of the five, anything else is stored blank), `author` (≤120).

**A signed-in visitor's name comes from their account and `author` is ignored**, so a tribute cannot
be posted under someone else's name. Only an anonymous visitor supplies one, and then it is required.
A tribute must carry words *or* a gesture; an empty one is refused.

A tribute object never carries the author's email:

```jsonc
{ "id": "…", "memorialId": "…", "author": "A neighbour", "token": "candle",
  "body": "She always waved.", "createdAt": "…" }
```

---

## 8. Database

Three tables, all prefixed `memorial_`, on a `MetaData` owned by this app, created **lazily on first
use** and tolerant of a concurrent creator (`schema.ensure_schema`).

### `memorial_pages`

| Column | Type | Notes |
| ------ | ---- | ----- |
| `id` | `String(32)` PK | `secrets.token_hex(16)` |
| `name` | `String(200)` | |
| `headline` | `String(200)` | "Beloved mother and gardener" |
| `born`, `died` | `String(60)` | **Text, not `Date`** |
| `story` | `Text` | blank lines separate paragraphs |
| `accent` | `String(16)` | the page's colour, default `#8b6fae` |
| `slide_seconds` | `Integer` | 3–30, default 7 |
| `created_by` | `String(320)` | the permission key |
| `created_at`, `updated_at` | `DateTime(tz)` | index on `created_at` (the directory is newest-first) |

> **The dates are text on purpose.** The dates families have are ragged — `1932`, `March 1932`,
> `12 March 1932, Hue`. A `Date` column would make the app reject the only answer someone has.

### `memorial_media`

`id` PK · `memorial_id` · `kind` (`image`/`audio`) · `caption` · `mime` · `source_name` ·
`byte_size` · `data` `LargeBinary` · `position` · `narration` `Boolean` · `created_at`.
Index on `(memorial_id, kind, position)`.

### `memorial_comments`

`id` PK · `memorial_id` · `author_name` · `author_email` · `token` · `body` · `created_at`.
Index on `(memorial_id, created_at)`.

`token` is short text rather than an enum type, so adding a gesture later is an insert and not an
`ALTER TYPE`.

**Deleting a memorial deletes its media and its tributes in the same transaction.** There is no
database-level cascade; `store.delete_page` does all three.

---

## 9. Degradation matrix

Every capability disables only itself. The page always renders and `/memorial` is always 200.

| Missing | Flag | What still works | What does not |
| ------- | ---- | ---------------- | ------------- |
| Database | `persists: false` | The page loads and says storage is unavailable | Everything stored: the directory is empty, no memorial can be read or written. Reads answer `{... , persists: false}`; writes answer `503`. **Sharing still hands over a link** — `…/share` answers `503` and the overlay falls back to the origin plus the known path, saying the code could not be made |
| Google sign-in (`GOOGLE_CLIENT_ID` unset) | `signIn: false` | Viewing every memorial; leaving tributes anonymously | Creating and editing — nobody can be identified, so ownership is unknowable |
| Azure Speech | `narration: false` | The slideshow, uploaded audio, everything else | The "Read the story aloud" button is hidden; `POST …/narrate` answers `503` |
| Both Speech resources unhealthy | `narrationResources[].healthy` | As above | `POST …/narrate` answers `502` and says so |

`STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)` in `api.py`. **`RuntimeError` matters**:
`db.get_engine()` raises it when no connection string is configured, so catching only
`SQLAlchemyError` would turn "no database" into a 500 HTML page and break every JSON caller.

A memorial whose `created_by` is blank — a row from a deployment where sign-in was off — is owned by
**nobody**, not by everybody. Treating "unknown" as "yours" is how an unauthenticated import becomes
an open edit form.

---

## 10. Tuning constants

| Constant | Where | Value | Why |
| -------- | ----- | ----- | --- |
| `MAX_UPLOAD_BYTES` | `api.py` | 32 MB | Mirrors `app.config["MAX_CONTENT_LENGTH"]` so an oversized file gets a clean JSON 413 |
| `MAX_COMMENT_CHARS` | `api.py` | 2000 | |
| `MAX_CAPTION_CHARS` | `api.py` | 500 | |
| `DEFAULT/MIN/MAX_SLIDE_SECONDS` | `store.py` | 7 / 3 / 30 | |
| `DEFAULT_ACCENT` | `store.py` | `#8b6fae` | Matches the `SubApp` theme colour and the generated icon |
| `TOKENS` | `store.py` | candle, flower, heart, dove, star | Validated server-side too, so a hand-made request cannot store a gesture the page cannot render |
| `CHUNK_CHARS` | `narration.py` | 1800 | Well under Azure's ceiling, so one slow chunk cannot push the whole narration past the request timeout |
| `MAX_STORY_CHARS` | `narration.py` | 24000 | ~40 minutes of speech |
| `PROSODY_RATE` | `narration.py` | `-8%` | |
| `OUTPUT_FORMAT` | `narration.py` | `audio-24khz-96kbitrate-mono-mp3` | Frame-wise concatenable — see §5 |
| `QUIET` | `share.py` | 4 modules | The specification's minimum quiet zone, baked into the `viewBox` so no layout can trim it — see §6.3 |
| `ERROR_CORRECTION` | `share.py` | `ERROR_CORRECT_M` (~15%) | A memorial URL is short, so M costs a version or two of size and buys tolerance of a screen photographed at an angle |

Uploads from the creator's browser are sent **sequentially**, not in parallel. The App Service runs
one worker, and a family selecting thirty photographs at once would otherwise open thirty concurrent
multi-megabyte requests against it.

---

## 11. PWA

Inherited with no extra wiring: `registry.SubApp` sets `short_name="Memorial"` and
`theme_color="#8b6fae"`, and `pwa.INITIALS["memorial"] = "MR"`. Icons were generated with
`python tools\generate_pwa_icons.py` and committed to `webapp/static/icons/memorial/`.

The app adds **no `position: fixed` top-anchored surface**, so it needs no `--safe-top` handling of
its own — `.shell` already applies it. Every text input is 16 px, so the iOS focus-zoom stays
suppressed under the platform's locked viewport.

---

## 12. Verifying it

```powershell
# server side: routes, permissions, ranges, live narration, teardown. Needs a database.
python webapp\tools\check_memorial.py

# browser: the slideshow really plays, and autoplay is never lost silently.
# Needs a running server and: pip install playwright && playwright install chromium
python webapp\tools\check_memorial_slideshow.py --base-url http://127.0.0.1:8000

# sharing: the QR really decodes back to the link printed beside it, and the overlay works.
# Needs a database; the browser half needs a running server on http://127.0.0.1:8000.
# Optional decoder: pip install zxing-cpp pillow
python webapp\tools\check_memorial_share.py
```

`check_memorial.py` drives the app in-process with `app.test_client()` and forges the session
identity the way `auth.py` sets it, which is what lets it test ownership without Google. It deletes
its memorial in a `finally`, so it never leaves rows behind on a shared database.

`check_memorial_share.py` exists because **a share feature fails in ways a screenshot cannot show**.
A picture of a wrong link looks exactly like a picture of a right one, so it parses the SVG the
server really returns, rasterises it, reads it back with an independent decoder (`zxing-cpp`) and
insists the result is character-for-character the `url` in the same answer. It then drives the real
overlay in Chromium: that it is modal with a backdrop, that the QR renders at a size a camera can
read on a white plate, that the clipboard receives exactly the link on screen, that Esc closes it,
and that **every primary button in every dialog is actually painted** — the failure in §6.5 that
leaves no trace in the DOM. The decoder and Playwright are both optional and skip loudly.

---

## 13. Known gaps

- **No cascade in the database.** `store.delete_page` deletes media and tributes itself. A row
  removed by hand in `psql` would orphan its children.
- **No pagination.** The directory returns every memorial and a memorial returns every tribute. Fine
  at this scale; a page with thousands of tributes would need cursors.
- **No transcoding.** An uploaded audio file is served back as it arrived, so a format the visitor's
  browser cannot decode simply does not play. The `<audio>` element reports nothing useful about
  that, so the page cannot currently explain it either.
- **No image resizing.** A 12 MP phone photograph is stored and served at full size. It is within
  the 32 MB cap but it is not a small page.
- **Reordering is HTML5 drag-and-drop only**, so it is a desktop gesture. On a phone the order is
  upload order.
- **Narration is English-voiced.** The voices are multilingual and handle names and phrases from
  other languages, but there is no per-memorial language choice.
- **Tributes are unmoderated before publication.** Anyone can post anonymously; the creator removes
  what they do not want. There is no rate limit, which is a deliberate scale-appropriate choice and
  the first thing to revisit if it is ever abused.
