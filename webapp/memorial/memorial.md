# Memorial

**A place to remember someone.** A family creates a page for a person who has died, fills it with
their photographs and their story, and shares the link. A visitor arriving at that link sees the
photographs playing as a slideshow while **a voice reads out who this is and their story**, reads it
themselves, and leaves a few words or lights a candle.

This document describes how the app works in enough detail to **rebuild it from scratch**.

- **Live:** <https://appbunker.org/memorial>
- **Owner:** `lehoangphu@gmail.com`
- **Built:** 2026-08-23, from MasterBuilder task `71270d21e09f47fab35cddbb90140ed1`.
- **The reading was made automatic** on 2026-08-23, from MasterBuilder task
  `dbb51bb954c84fdba3a279ffb9bdfc13` — "when the slide show starts, use a natural voice to read out
  the info about the person and their story".

---

## 1. What it does

| Who | Can |
| --- | --- |
| Anyone, signed in or not | Browse the directory, open any memorial, **hear it read aloud**, watch the slideshow, read the story, **share it**, leave a tribute |
| A signed-in Google account | Create a memorial |
| **The account that created a memorial** | Edit its details, add and caption photographs and audio, set the slideshow order, choose the reading voice, moderate tributes, delete the whole page |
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
  narration.py                    Azure Speech: turning a written memorial into a spoken one
  share.py                        the absolute link to a memorial, and that link as a QR code
  memorial.md                     this file
  templates/memorial/index.html   one document that renders the directory and a memorial
  static/css/memorial.css         every rule prefixed .mm-
  static/js/memorial.js           the slideshow, the reading, the creator's tools, sharing, tributes
webapp/tools/
  check_memorial.py               server-side: routes, permissions, ranges, the reading, teardown
  check_memorial_slideshow.py     browser: the slideshow plays, the reading starts it, autoplay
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

> **Trap for anyone re-testing this.** It used to be tested by launching a second Chromium with
> `--autoplay-policy=user-gesture-required`, having first removed Playwright's own
> `no-user-gesture-required` default with `ignore_default_args` — *adding* the strict flag changes
> nothing on its own. **That stopped working, and it stopped working silently.** As of Chromium 151
> neither the bundled headless shell nor the new headless mode refuses `play()` under either flag
> (probed directly: both answer `played`), so the browser simply played the audio, the page never
> needed its overlay, and the check reported a bug in an app that was behaving perfectly.
> `check_memorial_slideshow.py` now stages the refusal in the page itself (`BLOCK_AUTOPLAY`):
> `HTMLMediaElement.prototype.play` rejects with a real `NotAllowedError` until a genuine
> `pointerdown` has been seen. That is the whole of the contract the page must honour, and it cannot
> be invalidated by a browser flag changing meaning again.

### 4.2 The audio playlist

The reading comes **first**, then anything the family uploaded. `tracks()` in `memorial.js` sorts it
there rather than trusting row order, because a reading is *appended* like any other track and is
therefore last in the database — and a memorial that opens with the family's chosen music and never
says whose memorial it is has the feature backwards.

`audio.loop` is always `false`; sequencing is done on the `ended` event, in `nextTrackIndex`:

- the reading ends -> the family's own tracks follow it, if there are any;
- the family's tracks wrap among **themselves** for as long as the photographs run;
- **the reading is never returned to.** A eulogy has an end and should be allowed to reach it, and
  starting it again over a visitor who is still looking at the photographs is the one thing looping
  would guarantee. A memorial whose only track is the reading therefore falls silent at the end,
  deliberately.

The `<audio>` element carries no `loop` attribute for the same reason — a looping element never
fires `ended`, so the whole sequence above would simply never run.

### 4.3 Other player behaviour

- `slideSeconds` (3–30, default 7) is the creator's choice, stored per memorial.
- Controls: previous / play-pause / next / mute, plus dots, plus `←`/`→`/space, ignored while a text
  field has focus.
- The control bar is revealed on hover, focus-within, or a first touch (`data-touched`), since a
  touch device has no hover and would otherwise never see it.
- The show **stops with the tab** (`visibilitychange`). A slideshow that kept advancing in a
  background tab would return to a photograph nobody chose.
- `prefers-reduced-motion` drops the drift and shortens the fade.

### 4.4 Edge-to-edge responsive stage

The slideshow stage is viewport-width rather than constrained by the app's reading measure. It uses a
height of `min(68vh, 66.6667vw)`, which keeps a useful landscape height while preserving a 3:2
maximum in portrait. Each photograph remains `object-fit: contain`, so portrait, square and
landscape originals are all shown without cropping as the viewport changes orientation.

---

## 5. The reading — what the slideshow starts with

**When the slideshow starts, a neural voice reads out who this is and their story.** Nobody has to
press anything: the reading is requested by the page on every visit, made once, and stored as an
ordinary audio track the player cannot tell from an uploaded file.

That "nobody has to press anything" is the point of the whole section. The first version of this app
had a **Read the story aloud** button, which was the right feature behind the wrong trigger: the
families who most need a reading — the ones with photographs and a story and no recording of the
person — are exactly the ones who never discover a button in the creator's toolbar, and their
visitors got a silent slideshow with nothing to say a reading was ever possible.

### 5.1 What gets read

`narration.reading_text(page)` composes the reading, in the order the page shows it:

```
<name>.

<headline>.

Born <born>. Died <died>.

<story>
```

- **The details are read, not only the story.** A visitor arriving at a shared link is being told
  *who this is* before they are told about them.
- **The dates are read as sentences**, not as the `1932 — 2026` the page prints. An em dash is not
  something a voice can say: depending on the engine it is skipped, running the two years together
  into one number, or read aloud as a word.
- Each part is its own paragraph, and `_SENTENCE_SPLIT` treats a blank line as a boundary, so a
  synthesis chunk can never be cut in the middle of the person's name.
- A memorial always has a name, so there is **always** something to read. A family who has not
  written a story yet still gets their person's name and dates spoken.

### 5.2 Made once, not on every visit

`reading_key(text)` is a SHA-256 of exactly those words, stored on the track in
`memorial_media.narration_key`. Every visit calls `POST /api/memorials/<id>/narration`, which

1. composes the text and hashes it;
2. if the stored reading's key matches, **returns it — one database query, nothing sent to Azure**;
3. otherwise synthesizes one, stores it with the new key, and returns it.

The key deliberately hashes **the text only, never the voice**. Editing a comma regenerates the
reading; merely re-opening the page never does; and a creator who chose Andrew keeps Andrew when the
story is edited, because the new reading is made in `narration_voice` from the row it replaces.

Without a key, "is this reading still current?" could only be answered by synthesizing a new one and
comparing — doing the expensive thing in order to find out whether the expensive thing was needed.

### 5.3 Why a visitor may trigger it, and what stops that being expensive

`POST …/narration` takes **no authentication**. It has to: the request is that a visitor who opens a
shared link hears the memorial, and a reading that only exists once the family remembers to press a
button is the feature not working for most of them.

What keeps that from being an open invitation to spend money is that it is a *cache*, plus three
guards:

| Guard | Where | Why |
| ----- | ----- | --- |
| One reading per wording | `narration_key` | Only the one account allowed to edit the memorial can change the wording, so the number of syntheses is bounded by edits, not by visits |
| One synthesis at a time, per memorial | `_narration_locks`, taken **without blocking** | Two visitors arriving together produce one reading. The loser is answered `202 {status: "generating"}` and comes back, rather than parking a second request thread for the length of a synthesis |
| A failure is remembered for 60 s | `NARRATION_FAILURE_COOLDOWN_SECONDS` | Otherwise every arrival *and every refresh* spends up to `SYNTHESIS_TIMEOUT_SECONDS` per chunk rediscovering the same failure |

The last two matter more than they look. The App Service runs **one worker with 32 threads for the
whole site**, so an unbounded narration route is not a slow page — it is other apps going down.

### 5.4 The synthesis itself

`narration.py`:

- goes through **`webapp/speech_pool.py`**, never `AZURE_SPEECH_KEY` directly, so a memorial the
  primary Speech resource cannot serve is read by the backup instead of failing. `/config` reports
  `narrationResources` with per-resource health, because a silent fallback is how a dead primary goes
  unnoticed. (Measured: the primary `PhuAzureSpeech` currently answers **401** — its subscription is
  disabled — and every reading is served by `SpeechCentralUS`.)
- offers four **multilingual** voices (`en-US-AvaMultilingualNeural` by default). Multilingual on
  purpose: a memorial carries names and places from other languages, and a monolingual voice mangles
  exactly the words that matter most;
- reads at `rate="-8%"` — this is a eulogy, not an announcement;
- **chunks at sentence boundaries** (`CHUNK_CHARS = 1800`) and concatenates the resulting MP3s. MP3
  is a stream of self-contained frames, so joining the bytes yields one playable file with no
  re-encoding. **This is why the output format is MP3 and not WAV**, where the same trick would leave
  a RIFF header in the middle of the audio;
- escapes the text into SSML. A single `&` in a typed story would otherwise make the document invalid
  and Azure would answer 400 for that chunk — a silent gap in the middle of a reading;
- caps the whole reading at `MAX_READING_CHARS = 24000`;
- **replaces** rather than appends: `store.replace_narration` deletes any previous generated track,
  or a memorial ends up with a stack of stale readings all trying to play.

Measured end to end through the pool over HTTP: a name, a headline, two dates and a one-sentence
story returned **107 KB of real MP3 in 3.3 s**; a two-paragraph story, ~170 KB.

### 5.5 The creator still chooses the voice

**Choose the reading voice** (`POST …/narrate`, creator only) re-reads the memorial in a named voice
and replaces the stored track. It is the same code path with two differences: it takes the voice from
the request, and it **waits** for the per-memorial lock instead of declining, because there is one
creator, they are watching, and "somebody else is reading it" answers a question they did not ask.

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
| `POST` | `/api/memorials/<id>/narration` | **none** | `200 {narration, voice, generated: false}` served from store · `201 {narration, voice, generated: true}` just made · `202 {status: "generating", narration: null}` another request is making it · `400` nothing to read · `404` · `502` Speech failed on every resource, or failed within the last 60 s · `503` narration not configured / no storage |
| `POST` | `/api/memorials/<id>/narrate` | creator | `201 {item, voice}` · `400` nothing to read or too much of it · `403` · `404` · `502` · `503` |

`…/narration` is what the page calls on **every** visit; `…/narrate` is the creator choosing a voice.
Both return a media object — under `narration` and `item` respectively, which is the name each one's
callers already used. `…/narration` takes no body; `…/narrate` takes optional `voice` (anything not
offered falls back to the default — never trust a voice name from the client).

**It is a `POST` and not a `GET`** because the first call for a new wording creates something. A
client receiving `202` should retry after a few seconds; `memorial.js` retries every 3 s, 20 times,
then gives up silently — a reading that could not be made is a quieter page, not a broken one.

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
`byte_size` · `data` `LargeBinary` · `position` · `narration` `Boolean` · `narration_key`
`String(64)` · `narration_voice` `String(80)` · `created_at`.
Index on `(memorial_id, kind, position)`.

`narration_key` and `narration_voice` are set only on a generated reading, and are **never in a
response** — they are answered *about* by `POST …/narration`, and neither is anything a visitor has a
use for. See §5.2 for what they are.

> **They arrived after the app shipped, so `create_all` cannot deliver them.** `create_all` only ever
> creates; a table that already exists in a deployed database never gains a column from the
> definition. `schema._migrate` is the only thing that does: it reads `information_schema` first and,
> only if something is missing, runs `ALTER TABLE memorial_media ADD COLUMN IF NOT EXISTS …`. The
> read-first order keeps the ordinary case to one catalogue query with no lock on a table the
> slideshow is reading, and `IF NOT EXISTS` lets several workers race on the first request after a
> deploy — exactly as `ensure_schema` already treats an existing table as success. Adding an entry to
> `_ADDED_MEDIA_COLUMNS` is the whole of a future migration.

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
| Azure Speech | `narration: false` | The slideshow, uploaded audio, everything else | Nothing is read aloud. The "Choose the reading voice" button is hidden, the page does not ask for a reading, and both narration routes answer `503` |
| Both Speech resources unhealthy | `narrationResources[].healthy` | As above | `POST …/narration` and `…/narrate` answer `502`, and the failure is remembered for 60 s so the next visitor is refused immediately rather than waiting for it again |
| A reading that cannot be made | — | The photographs, the story, uploaded audio, tributes | The page falls back to silence, or to the family's own audio. The failure is **never surfaced to a visitor**: a memorial is not broken because a voice could not be synthesized |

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
| `MAX_READING_CHARS` | `narration.py` | 24000 | ~40 minutes of speech. Measured against the **whole reading**, since that is what is synthesized |
| `PROSODY_RATE` | `narration.py` | `-8%` | |
| `OUTPUT_FORMAT` | `narration.py` | `audio-24khz-96kbitrate-mono-mp3` | Frame-wise concatenable — see §5 |
| `NARRATION_FAILURE_COOLDOWN_SECONDS` | `api.py` | 60 | A failing reading must not let every visitor and every refresh park one of the site's 32 shared threads rediscovering it |
| `READING_RETRY_MS` / `READING_TRIES` | `memorial.js` | 3000 / 20 | ~1 minute of coming back for a `202`, then it gives up rather than hammering |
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
# server side: routes, permissions, ranges, the reading (live), the cache, teardown. Needs a database.
python webapp\tools\check_memorial.py

# browser: the slideshow plays, the reading is what starts it, a memorial with no reading gets one,
# and autoplay is never lost silently.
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

`check_memorial_slideshow.py` seeds its reading **already current** — a real WAV with a matching
`narration_key` — so the playback checks never wait on Azure or spend money to find out whether the
player puts the reading first. Section 2c is the exception and is deliberately live: it opens a
memorial that has *no* reading and waits for one to arrive and start playing, which is the only check
that exercises the whole chain the task asked for.

`check_memorial_share.py` exists because **a share feature fails in ways a screenshot cannot show**.
A picture of a wrong link looks exactly like a picture of a right one, so it parses the SVG the
server really returns, rasterises it, reads it back with an independent decoder (`zxing-cpp`) and
insists the result is character-for-character the `url` in the same answer. It then drives the real
overlay in Chromium: that it is modal with a backdrop, that the QR renders at a size a camera can
read on a white plate, that the clipboard receives exactly the link on screen, that Esc closes it,
and that **every primary button in every dialog is actually painted** — the failure in §6.5 that
leaves no trace in the DOM. The decoder and Playwright are both optional and skip loudly.

> **Two Windows traps cost real time here and will again.** A second `app.py` on a port another
> worktree is already serving **binds successfully and silently receives nothing** — Werkzeug sets
> `SO_REUSEADDR`, so the first listener keeps the traffic and you spend the next twenty minutes
> debugging an app that is serving yesterday's JavaScript. Check with
> `Get-NetTCPConnection -LocalPort <port> -State Listen` and pick a free port; the OAuth redirect
> URIs are registered for 8000, 9002 and 9003, and anything else is fine for checks that do not sign
> in. The same applies to *stopping* a server: kill the shell and re-verify the port is free before
> starting the next one.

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
- **The reading cannot be turned off.** It is deliberate — the task is that a memorial speaks when it
  opens — but a family who uploaded the person's *own* recorded voice now hears the synthesized
  reading first and their recording second. Nothing is lost, and the ordering is defensible, but a
  per-memorial "read this aloud" switch is the obvious next request.
- **The first visitor to a new or edited memorial waits for the synthesis** (~3 s measured for a
  short memorial, longer for a full story) before there is any sound. The photographs start
  immediately, so it is a quiet opening rather than a blocked one, and every later visitor is served
  from store.
- **`_narration_locks` is never pruned.** One `threading.Lock` per memorial ever viewed by a process,
  a few dozen bytes each. Bounded in practice by the number of memorials, which signed-in people
  create one at a time.
- **The 202 path is only covered server-side.** The client's retry loop is exercised by reading the
  code, not by a check — forcing two simultaneous first-visits in a browser was not worth the
  machinery.
- **Tributes are unmoderated before publication.** Anyone can post anonymously; the creator removes
  what they do not want. There is no rate limit, which is a deliberate scale-appropriate choice and
  the first thing to revisit if it is ever abused.
