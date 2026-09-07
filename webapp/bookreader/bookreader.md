# Book Reader

An audiobook app. Upload a book, listen to it read aloud, and pause at any point to talk about it
with an AI that knows exactly how far you have got — and refuses to spoil what comes next.

Served at `/bookreader`. This document describes the app in enough detail to rebuild it from
scratch.

---

## What it does

1. **Upload** an EPUB, PDF, Word (`.doc` / `.docx`) or text file. The server extracts the prose,
   reads the book's own chapter structure, splits each chapter into narration *blocks*, and stores it.
2. **Listen.** Each block is synthesized to speech on demand and streamed to the browser. Play,
   pause, skip thirty passages, jump a whole chapter, or click any paragraph to jump there. The
   **sentence being read** is highlighted as the voice moves through the passage.
3. **Navigate.** A **Contents** panel lists the book's chapters and jumps to any of them, with a
   filter once there are enough to be worth searching. A book with no chapters of its own gets a
   generated **Outline** instead, and is told so. Nothing in the reader ever scrolls the page for
   you.
4. **Resume.** The listener's block index is remembered and restored on their next visit.
5. **Share, deliberately.** A book belongs to whoever uploaded it and starts **private** — only they
   can see it, read it, hear it or discuss it. One click publishes it, and one click takes it back.
   The library therefore has two shelves: **Your books**, and the **public books** other people have
   chosen to share. Every card and open-book title also has a **Share** action: it opens a centered,
   blurred popup with a QR code and copyable canonical link.
6. **Discuss with AI.** At any point the listener can switch to discussion mode: narration pauses, the
   microphone opens and stays open, and they hold a **full-duplex spoken conversation** about the
   book — the reply is spoken back as it is generated, and talking over it cuts it off. Switching
   back off resumes narration exactly where it stopped. Opening the panel scrolls it into view with the
   **Resume listening** action visible.
7. **Read it, not just hear it.** A **Reader mode** button opens the book full screen, paginated like
   an ebook: swipe or tap the edges of the screen to turn pages, adjust the text size, and press ✕ to
   leave. It shares the narrator's position **to the sentence**, so it opens on the sentence being
   read, turning pages moves the narration, and narration turns the page — including partway through
   a passage that spans two of them.
8. **In English or Vietnamese.** A book is narrated in **its own** language — detected from its text,
   with native voices — and the interface itself switches between English and Vietnamese from an
   `EN|VI` control in the top-right corner. A first visit starts in Vietnamese; an explicit saved
   choice remains authoritative.

---

## File map

```
webapp/bookreader/
  __init__.py                     blueprint + the page route; registers the API
  api.py                          every HTTP endpoint
  access.py                       who is asking, and whether ownership means anything here
  extract.py                      uploaded file -> plain text + chapter sections
                                  (EPUB, PDF, DOCX, DOC, TXT)
  blocks.py                       text -> narration blocks on sentence boundaries, per chapter;
                                  also recovers a contents list from already-split text
  language.py                     what language a book is in, from its own text — no dependencies
  share.py                        canonical deep links + server-rendered SVG QR codes
  tts.py                          Azure Speech REST synthesis + the voice list, per language
  realtime.py                     one-shot discussion over Azure OpenAI GPT-realtime (fallback)
  stream.py                       the full-duplex WebSocket bridge (the path in use)
  schema.py                       the six bookreader_ tables, created lazily, plus the migration
  store.py                        all reads and writes; where visibility is enforced
  bookreader.md                   this file
  templates/bookreader/index.html the page
  static/css/bookreader.css       styling, all classes prefixed .br-
  static/js/app.js                library, reader wiring, contents, discussion mode
  static/js/i18n.js               the English and Vietnamese interface dictionaries
  static/js/reader-mode.js        the full-screen paginated reader
  static/js/sentences.js          splitting a passage into sentences, and estimating which one
                                  the voice is on
  static/js/player.js             the narration player
  static/js/stream-capture.js     continuous microphone capture -> raw PCM frames
  static/js/pcm-player.js         gapless playback of streamed PCM, with instant flush
  static/js/pcm-worklet.js        audio-thread frame collector
```

`webapp/app.py` registers the socket: `register_bookreader_stream(sock, "/bookreader/stream")`.
Sign-in comes from the shared `webapp/auth.py` (Google OAuth), not from anything in this folder.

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

### The chapter is the map

A book is more than a run of blocks: it has a shape, and an audiobook is unusable without it. At
upload, `extract()` returns `sections` — `[{"title", "text"}]` — read from the book's own structure,
and `blocks.split_sections()` splits **each section independently**, so no block ever straddles a
chapter boundary. That is what makes "jump to chapter 4" land on the first word of chapter 4 rather
than in the middle of chapter 3's last sentence, and it is why chapters are decided before blocks
rather than mapped onto them afterwards.

A chapter is therefore stored as nothing more than a **title and the block index it starts at**. It
addresses the same permanent block index everything else does, so a contents entry, a saved position
and a spoiler boundary are all the same kind of thing.

**A book with no chapters still gets a map.** When the file carries no structure — most plain text,
a PDF with no bookmarks — `blocks.outline()` generates `OUTLINE_SECTIONS = 10` evenly spaced marks
labelled with the opening words of the block they land on, and the row is flagged `generated`. The
page then calls the panel **Outline** rather than **Contents** and says where the labels came from,
because presenting invented marks as the author's chapters would be a lie. Books under
`MIN_BLOCKS_FOR_OUTLINE = 20` blocks get nothing — one sitting does not need an outline.

**A lone untitled section collapses to no chapters at all**, in both `extract()` and
`split_sections()`. One unnamed run of text is a book, not a table of contents; without this rule
every plain file would show a one-entry contents panel saying nothing.

### Recovering the contents of a book uploaded before chapters existed

Books stored before chapter support shipped have blocks but **no chapter rows**, and the original
file is not kept — only the split text. Their contents button would be hidden forever. So when
`GET /books/<id>` finds no chapters, `store.backfill_chapters()` runs `blocks.recover_chapters()`
over the stored text once, writes what it finds, and every later request reads the table.

The recovery problem is that a heading survives *inside* the prose. Splitting flattened
`3\nRed Coast I\n` into `"…the ice was black. 3 Red Coast I Ye Wenjie heard…"`, so a chapter opening
is indistinguishable from an endnote marker **when you look at one candidate at a time**.

**What separates them is the sequence, not the token.** Chapter numbers climb once, monotonically,
through the whole book; endnote markers restart and interleave. `recover_chapters()` therefore
collects every `<number> <Title-ish>` candidate and keeps the **longest run in which both the block
index and the chapter number strictly ascend**, with number steps no larger than
`RECOVER_MAX_STEP = 6`. On the reference book the chapter run is 35 long and the endnote run only 7,
so it wins outright. Fewer than `RECOVER_MIN_CHAPTERS = 4` marks means the pattern was noise and
nothing is stored.

| Constant | Value | Why |
| -------- | ----- | --- |
| `RECOVER_MAX_NUMBER` | `199` | Above this a "number" is a year or a quantity, not a chapter. |
| `RECOVER_MAX_STEP` | `6` | Real books skip the odd number; a jump of 40 means two unrelated sequences got spliced. |
| `RECOVER_MIN_CHAPTERS` | `4` | Three ascending numbers happen by chance. |
| `RECOVER_TITLE_WORDS` | `8` | A cap on how far a title may run before the prose is assumed to have started. |
| `RECOVER_MAX_CANDIDATES` | `50 000` | Past this the text is not a book with chapters; give up rather than allocate. |

**The run must be found in linear time, and the obvious implementation is not.** Comparing every
candidate pair is O(n²) in the *candidate* count, which is a property of the stored text rather than
anything this code controls: layout-heavy PDF prose keeps its newlines, and every numbered line then
looks like a heading. A 24 000-candidate book took **23 s** that way — inside a single web request,
with the whole scan repeating on the next open if a worker timeout killed it.

The fix is to notice that a valid predecessor can only carry one of `RECOVER_MAX_STEP` chapter
numbers. `recover_chapters()` therefore keeps `best_by_number`, the best chain ending at each chapter
number, and merges each block's candidates into it **only at block boundaries** — which is exactly
what enforces "the predecessor is in a strictly earlier block". Six lookups per candidate instead of
n: the same 24 000 candidates take **0.13 s**, with byte-identical output. `RECOVER_MAX_CANDIDATES`
then bounds the memory the candidate list itself can take; hitting it returns `[]` and the book falls
back to a generated outline.

**The heading boundary must accept an ALL-CAPS predecessor.** `_RECOVER_HEADING` matches a number at
the start of a block, after sentence punctuation, **or** after `(?<=[A-Z]{2})\s`. Without that last
alternative chapter 1 is missed on any book with a part title, because it reads
`"…Copyright PART I SILENT SPRING 1 The Madness Years…"`.

**Titles over-read, and that is accepted.** Nothing marks where the heading ends and the chapter's
first sentence begins. `_recovered_title()` keeps words while they still look like a title and stops
at the first ordinary lower-case word, at digits (`"China, 1967"`), or at `:`/`;`/`—`; it then pops a
trailing sentence-starter (`the`, `a`, `it`, `he`, `she`, `this`, …). The results read
`"The Madness Years China"` and `"Red Coast I Ye Wenjie"` — one word long, and entirely recognisable,
which is the job. A test fixture whose real title *ends* in a trailer word will lose it; that is the
rule working, not a bug.

**`_drop_crammed()` removes back matter.** Endnote markers bunched in the last few blocks climb just
like chapter numbers. Any mark closer to its predecessor than `median_gap // 5` blocks is dropped,
which kills them while keeping a legitimate `Translator's Note` 38 blocks after the previous chapter.
**Deduplicating titles would be wrong** — the reference book really does have five distinct chapters
all called "Three Body".

**`RECOVER_MIN_CHAPTERS` is applied again after pruning.** Pruning can take a run below the floor,
and a three-entry "Contents" written with `generated = False` would suppress the honest ten-mark
outline *permanently*, because backfill only runs while a book has no chapters at all.

Recovered chapters are stored with **`generated = False`**: they are the book's own chapters, not
invented marks, so the panel says "Contents" and carries no disclaimer. There is deliberately no
third "recovered" value, because `metadata.create_all(checkfirst=True)` cannot add a column to a
table that already exists in production — it would need a migration to buy a distinction nobody sees.

Two workers can race on the same first request, so the insert is
`on_conflict_do_nothing(index_elements=["book_id", "idx"])` followed by a re-read through
`list_chapters()`. A scan is linear in the number of blocks — 0.05 s for the 982-block reference
book, 0.23 s for a synthetic 4000-block one — and runs once per book ever.

### The block is narrated, the sentence is followed

A block is the unit of *synthesis*; the **sentence** is the unit of *position*. Highlighting the
whole paragraph being read is right for 41% of the audio — a long passage lights up, sits there for
half a minute, and tells you nothing about where in it the voice is. Reader mode had the same fault
one level up: a paragraph spanning two pages left the page on the one it started on, because the
position it followed could not name anywhere inside a passage.

`static/js/sentences.js` is the whole model, and it is deliberately tiny:

| Export | What it answers |
| ------ | --------------- |
| `split(text)` | `{start, end}` character spans, in order, never overlapping, always at least one |
| `measure(text)` | `{spans, starts}` — `starts[i]` is the fraction of the passage's characters before sentence `i` |
| `sentenceAt(measured, fraction)` | which sentence the voice is on, `0..n-1` |
| `startOf(measured, i)` | the fraction to seek to, to start at sentence `i` |
| `fill(node, text)` | render the passage as one `<span class="br-s" data-s="i">` per sentence |
| `mark(node, i)` | put `is-current` on exactly that span and no other |

The spans are trimmed of the whitespace *between* sentences, and `fill` puts that whitespace back as
bare text nodes — which is what lets a highlight be a background on a span rather than a
reconstruction of the paragraph.

**The position is estimated, not measured, because Azure gives us nothing better.** `tts.py` uses
the Speech **REST** endpoint, which returns audio and nothing else — no word boundaries. Measured
against the Speech SDK's real `WordBoundary` events over eight passages and 500 samples each:

| Model | Fraction of the audio the highlight is right for | Worst passage |
| ----- | ----- | ----- |
| the whole paragraph (what this replaced) | 0.41 | 0.054 |
| **plain character proportion (what ships)** | **0.920** | 0.820 |
| + a 5-character pause at each sentence break, 2 at each comma | 0.918 | 0.818 |
| + 0.2 s of trailing silence | 0.916 | 0.834 |

So the model that ships is **`characters before this sentence ÷ characters in the passage`**, with
no tuning constants at all. Every weighted variant is inside the noise of n=8, and sweeping the
pause weight upwards hurts monotonically — a constant nobody can defend is a constant that drifts.

Exact timings were considered and rejected: Azure fast transcription is not offered in `centralus`
(confirmed, 400), and the Speech SDK would mean a binary dependency on a Python 3.14 App Service, a
schema change to carry the boundaries, an API change to serve them, and re-synthesising every cached
block. The two renderings are not even reproducible — SDK and REST differed by up to 1.08 s on a 30 s
block (~3%) — so the timings would have to come from the *same* render that is served.

**Splitting, and why it is not `blocks.py`'s splitter.** The server splits blocks after any `.`
before whitespace, which is harmless when the result is a 900-character block boundary and very
visible when it is a highlight: it turns "My dear Mr. Bennet" into two sentences and one Austen
paragraph into ten instead of six. So `sentences.js` has its own, stricter rule. A sentence ends at
`[.!?…]+`, plus any closing quotes or brackets, followed by whitespace — **unless** the `.` follows a
known abbreviation (`Mr`, `Dr`, `etc`, the months and weekdays, and the Vietnamese
`tp, gs, pgs, ts, ths, bs, ks, kts, cn, nxb`, case-insensitively), or follows a single capital letter
(an initial, so `J. R. R. Tolkien` is one sentence), or the next character is lowercase. That last
rule is the safety net: it catches every abbreviation the list has never heard of.

Four details are load-bearing and each was a bug first:

* `WORD_BEFORE` **must include `'` and `’`**, or `DON'T.` reduces to the token `T`, looks like an
  initial, and never splits.
* The initial test reads `isUpper` on the **original-case** token, and excludes digits with
  `toUpperCase() === token && toLowerCase() !== token` — without it `page 4.` never splits either.
* `abbreviated()` looks back only 24 characters, so the regex cannot walk the whole passage on every
  candidate stop.
* A passage with no terminator at all is one sentence, never zero. `sentenceAt` likewise answers `0`
  for a block it has no measurement of — a position the reader is entitled to hold while the text
  window catches up, and throwing there would take the page down.

**Measuring is cached per passage.** `app.js` keeps `state.marks` (a `Map` keyed by block index) for
as long as the book is open, because a block is re-rendered on every language switch and every text
step, and re-splitting on each would be work with no new answer. `openBook()` clears it — measured
against the previous book's paragraph, a position asks for a sentence that does not exist.

**Sentences are wrapped once, at render time, and never re-wrapped.** The spans carry no
metric-changing style, so the passage typesets identically to bare text and moving the highlight is a
pure class toggle. In reader mode that is the difference between a highlight and a re-pagination:
anything that reflows the flow changes what is on the page you are reading.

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

### A book is narrated in its own language

`language.py` decides what language a book is in from its own text, and the answer picks the voice.
Before this, `tts.VOICES` was an English-only list and `clean_voice()` silently rewrote anything
outside it to the English default — so a Vietnamese book was read by an English voice, which is what
"the playback was bad" meant.

**The `xml:lang` attribute was not the problem.** The obvious hypothesis — that `build_ssml` stamps
`en-US` onto Vietnamese text — was tested and disproved: Azure's *multilingual* English voices detect
the language from the text and ignore the locale hint. Measured on the same Vietnamese passages,
`en-US-AndrewMultilingualNeural` scored 94% recognised with the locale set to `en-US` and 95% with it
set to `vi-VN`. The lever was the **voice**, not the markup.

Measured properly, by synthesising each block and feeding the audio back through Azure speech-to-text
(a round trip is an objective score where listening is not), on the user's own book
*Con Đường Hạnh Phúc*:

| Voice | Recognised | Seconds per syllable | Kind |
| ----- | ---------- | -------------------- | ---- |
| `en-US-BrianMultilingualNeural` | 94.3% | 0.276 | multilingual |
| `vi-VN-NamMinhNeural` | 93.9% | 0.266 | native |
| `vi-VN-HoaiMyNeural` | 93.5% | 0.267 | native |
| `en-US-EmmaMultilingualNeural` | 93.0% | 0.268 | multilingual |
| `en-US-AvaMultilingualNeural` | 92.1% | 0.267 | multilingual |
| `en-US-AndrewMultilingualNeural` | 90.8% | 0.300 | multilingual |
| `en-AU-NatashaNeural` | **11.2%** | 0.356 | **English-only** |
| `en-GB-RyanNeural` | **8.3%** | 0.337 | **English-only** |
| `en-GB-SoniaNeural` | **5.2%** | 0.307 | **English-only** |

**That is a cliff, not a gradient**, and it is the single most important fact about voice selection.
It splits Azure's English voices into two kinds that behave nothing alike:

- The four `*MultilingualNeural` voices detect the language from the text and read Vietnamese within
  noise of a native voice.
- The plain regional voices — Ryan, Sonia, Natasha — are excellent English narrators and produce
  **unusable noise** on anything else. There is no middle ground between 90.8% and 11.2%.

So `tts.VOICES` carries an explicit **`multilingual`** flag per entry, `True` only for the four
`*MultilingualNeural` voices, and `voices_for()` gates the fallback tier on that flag rather than on
`lang == "en"`. **A prose comment asserting the same thing was already there and was wrong** — it
claimed every English entry was multilingual, three of the seven were not, and a comment cannot fail
a test. The flag makes the claim machine-checkable.

The reverse is far more dramatic: a native `vi-VN` voice reading **English** scores **19%**, which is
gibberish. That asymmetry is the whole design:

- `tts.voices_for(lang)` returns the book's own language **first**, then the **multilingual** English
  voices as a second tier. Those genuinely can read anything, so they stay on as a fallback for a
  book whose language was not detected or is not one we have a native voice for.
- For an English book — and for an **unlabelled** one, which is treated as English — it returns all
  seven English voices, monolingual ones included. Narrowing that would take four voices away from
  the existing library for no benefit.
- It never offers a Vietnamese voice for an English book. That would be offering a broken choice.
- `tts.locale_of(voice)` derives the SSML locale from the voice id (`vi-VN-HoaiMyNeural` → `vi-VN`)
  rather than defaulting to `en-US`. Telling a native voice it is speaking a language it is not is
  contradicting it about the one thing it does.

The invariant, stated once: **a voice offered for a book is either that book's own language or
multilingual.** Everything above follows from it.

**Detection is `language.py`, and it has no dependencies.** Script first (kana before Han, so
Japanese is not read as Chinese; Hangul, Cyrillic, Arabic, Devanagari, Thai, Greek), then a
Vietnamese-exclusive diacritic signature, then a bare-syllable list for Vietnamese written without
tone marks, then stopword tables. It returns `""` when unsure, and **`""` is a supported answer** — a
wrong label is worse than none, because it picks a voice.

Two traps found by testing it, both of which had to be designed around:

- **The Vietnamese diacritic set must exclude `à á è é ì í ò ó ù ú ã õ`.** Those are ordinary Spanish
  and Portuguese; including them made Spanish text detect as Vietnamese. Only the horn (`ơ ư`), hook
  above, dot below, breve-a and circumflex *with a tone*, `ỳ ỹ` and `đ` are exclusive.
- **Text is NFC-normalised first.** Decomposed Vietnamese contains none of those composed characters,
  so an NFD file would detect as nothing at all.

Only `en` and `vi` are detected — `language.SUPPORTED`. A French or Japanese book stays unlabelled and
narrates with the multilingual voices, which is exactly the fallback tier above.

**Where the language is decided:**

| When | What happens |
| ---- | ------------ |
| Upload | `language.detect()` over a sample of the extracted text; stored on the book |
| First open of a book uploaded before this existed | `store.backfill_language()` reads the first `language.BACKFILL_BLOCKS` (60) blocks and labels it |
| Every narration request | `api._voice_for(book, requested)` |

Existing books are labelled lazily on open rather than by a bulk migration: the work is one small
read, it happens exactly for the books someone actually reads, and there is no migration to fail
half-way.

`_voice_for` checks the request against `voices_for(book language)` — **not** against the global voice
list. Checking only that a voice exists is a different question, and every Vietnamese voice exists: a
voice remembered from the previous book, a stale dropdown or a hand-written URL would otherwise have
an English book read aloud in Vietnamese, the 19% case. Anything the book does not offer falls back to
the **book's** default, not the app-wide English one.

**Why native voices lead when a multilingual voice scored marginally higher.** Brian's 94.3% beats
NamMinh's 93.9% and HoaiMy's 93.5%, but those three are inside the noise of a three-passage sample
and the ordering is a deliberate choice, not an oversight. A speech-to-text round trip is tolerant of
a foreign accent in a way a human listener is not: it scores whether the words are recoverable, not
whether an hour of it is pleasant. A native voice carries correct tone and prosody, which is most of
what Vietnamese *is*. The multilingual voices remain one click away for anyone who prefers them.

**The remembered voice is keyed per language**, `bookreader-voice:<lang>` in `localStorage` — see
[the voice dropdown](#the-voice-dropdown-remembers-per-language).

The sample skips the first `language.SAMPLE_SKIP` (1000) characters, because a Vietnamese book
routinely opens with an English title page and copyright notice.

### The interface is English or Vietnamese

`static/js/i18n.js` holds two dictionaries and the whole page renders from them. It is the same shape
as the Translator for Vietnamese app's, deliberately.

- **Static text** carries `data-i18n`, `data-i18n-ph`, `data-i18n-title` or `data-i18n-aria` in the
  template; `applyStatic()` walks them and is idempotent.
- **Generated text** — card meta, status lines, the position line, error messages, every discussion
  string — goes through `t(key)` or `tf(key, values)`.
- `t()` falls back to the **English table** before it falls back to **then the key**, so a string
  missing only from the Vietnamese dictionary shows English rather than `shelf.count`. That makes an
  untranslated string invisible, which is why the test suite compares the English and Vietnamese
  answers for all ~51 keys and requires them to differ.
- `LANGS` is `["en", "vi"]`; anything else from a cookie is ignored.
- `countLabel()` exists because English pluralises and Vietnamese does not: `1 book` / `2 books`
  against `1 cuốn sách` / `2 cuốn sách`.

The choice lives in the `br_uilang` cookie for a year. With no valid cookie the first visit is
Vietnamese, independent of browser locale. A valid saved English or Vietnamese choice is preserved.

**Switching redraws, it does not reload.** A reload would throw away the open book, the scroll
position and the player state in order to change some labels. `switchUiLang()` re-runs `applyStatic`,
`renderNotes`, `loadLibrary` and, if a book is open, the contents button, `renderChapters`,
`renderText`, `renderPosition`, `renderReaderVisibility`, the status label and the play button.

A status **message** the player was handed — a server error, say — is deliberately *not* re-translated,
because it was never a key. Only a bare status kind is.

The `EN|VI` control is rendered inside the shared `.auth-fixed` cluster via an `{% block auth_chrome %}`
override, so it sits in the same flex row as the sign-in pill. Two independently positioned fixed
elements in one corner is how they end up on top of each other at some width nobody tested.

### Reader mode

The text pane on the book page is deliberately short — `max-height: 13rem` with a fade — because it is
a *reminder* of where the narration is, not the reading surface. "Reader mode" is the reading surface:
a full-screen overlay, `static/js/reader-mode.js`.

**`.br-rm` is `inset: 0`, so it escapes `.shell` and its safe-area padding.** The platform viewport
sets `viewport-fit=cover` (see AGENTS.md), which draws the page under the Dynamic Island, so
`.br-rm-top` — the bar carrying the Close button — takes the inset itself:
`padding: calc(0.6rem + var(--safe-top)) 0.9rem 0.6rem`. Without it the only way out of the overlay
is behind the camera on every iPhone since the X. Use the `--safe-top` token rather than a bare
`env()`: Chromium reports the `env()` as `0`, so an inline one is invisible to every check we can
run, while a test can override the token and measure the shift (`check_safearea.py`).

**The browser does the typesetting.** `.br-rm-flow` is a CSS multi-column box whose column width is one
page, so a "page" *is* a column and turning one is a `translateX`. Nothing measures a line or counts a
word, and changing the text size re-paginates for free.

**`column-width` only accepts a length.** Written as `100%` the declaration is invalid, CSS discards it
silently, and the book lays out as one endless column reading "Page 1 of 1" — no error anywhere. So
`paginate()` measures and sets it in pixels.

#### A page turn strides by the clip width, not by the page

`geometry()` returns **two** numbers and they are deliberately different:

| | What it is | Measured from |
| --- | --- | --- |
| `width` | one page of text, and the column width | `rmFlow.clientWidth` |
| `stride` | how far apart two pages are | `rmStage.clientWidth` |

`overflow: hidden` clips at the **padding box**, so the stage's horizontal padding is a *window*, not a
wall. Turning by exactly one column — which is what `translateX(-n × 100%)` does — lays the columns edge
to edge and puts the neighbouring column inside that window: a strip of the previous page's last letters
down the left margin and the next page's first letters down the right, each sliced mid-glyph and running
straight into the line being read. At a 16 px margin it ate roughly three characters at each end of
**every line on every page**, rendering as `theriver, and the people of the village had beenur`.

Striding by the clip width instead, with `column-gap` set to `stride - width`, puts every neighbour
exactly one clip-width away, so nothing but the current page can be inside the stage. The proof is two
lines of algebra and it holds for *any* padding, including none: with side padding `p`, content width
`c` and a flow of width `w ≤ c` centred in it, the next column's left edge sits `p + (c - w)/2 ≥ 0`
beyond the clip's right edge and the previous column's right edge `p + (c - w)/2 ≥ 0` before its left.
Both numbers are measured rather than assumed, which is what keeps it true when the flow is capped and
centred on a wide screen.

- Page count is `round((scrollWidth + gap) / stride)`. Adding one gutter back and rounding is correct
  whether or not the browser counts a trailing gutter after the last column, because a gutter is far
  less than half a page either way.
- `pageOf(idx, sentence)` divides `node.offsetLeft + gap / 2` by the stride, where `node` is the
  sentence's own span when it has one and the block otherwise. Text only ever lands *inside* a
  column, never in the gutter, so half a gutter of tolerance absorbs sub-pixel rounding with no
  chance of naming the next page.
- `firstVisible()` tests against `[page × stride, page × stride + width]` — the stride finds the
  page, the width is how much of it holds text.

#### A page is a sentence, not a paragraph

Everything above finds a *node*'s page. Which node it asks about is what decides whether a passage
spanning two pages turns with the narration, and the answer is the **sentence** — see
[The block is narrated, the sentence is followed](#the-block-is-narrated-the-sentence-is-followed).
Asking about the block instead pins the page to wherever the paragraph *starts*, so a paragraph
covering pages 4 and 5 keeps you on page 4 for the whole of it and then jumps two.

- `paginate(idx, sentence)` re-measures and lands on `pageOf(idx, sentence)`.
- `highlight(idx, sentence)` puts `is-current` on the block *and* `sentences.mark()` on the span
  inside it. Both cues stay: the paragraph says which passage the narrator is in, the sentence says
  where. Only the sentence gets a background wash; the block's accent bar was removed, because a bar
  down a paragraph and a wash inside it are two answers to the same question. `.br-s.is-current`
  carries `box-decoration-break: clone`, so a sentence that wraps across lines — or across the break
  between two columns — is washed on every line rather than getting one box stretched around the lot.
- `firstVisible()` returns `{ idx, sentence }` — the first sentence that *starts* on the page, or
  `carried` when nothing starts on it at all. A page in the middle of one very long sentence has no
  start on it; returning nothing there would make a page turn seek to the top of the book.
- `follow(idx, sentence)` re-paginates only when the pair changes, because the player ticks several
  times a second and re-pagination measures layout.
- `turn()` moves the narrator to the **first sentence on the page it lands on**, and sets `followed`
  to that pair *before* seeking, so the narrator's answering callback does not re-paginate the page
  just turned to.

`followed` is a **cache of what the page is showing**, not an authority. It is only ever correct
because the position it compares against does not lie — see
[Assigning `currentTime` only starts a seek](#assigning-currenttime-only-starts-a-seek), which is
exactly the bug that made every page turn undo itself.

#### Margins, and a measure that is a character count

`.br-rm-stage` is padded `1.5rem 1.75rem`, tightening to `1.15rem 1.25rem` below 34 rem. That padding is
now purely for looks — the stride above is what keeps the neighbouring page out, so the margin can be
any size, including zero, without text bleeding.

`.br-rm-flow` is capped at **`max-width: 34em`** and centred with `margin-inline: auto`. The unit is
load-bearing: `em` is the flow's own scaled text, so the cap holds the measure near 80 characters at
every one of the seven text steps, where `rem` would hold a fixed pixel width and let the measure
collapse to a handful of words at the largest size. Uncapped, a laptop gets a 1235 px line — about 190
characters, roughly three times what a reader can track back to the start of.

**It shares the narrator's position rather than keeping its own.** `currentIdx`, `currentSentence`
and `seek` are the narrator's, so opening lands on the sentence being read, turning pages moves the
narrator, and narration turns the page. Without that, turning ten pages and pressing play would
restart the book ten pages back. The sentence half of that is
[A page is a sentence, not a paragraph](#a-page-is-a-sentence-not-a-paragraph) above.

**A tap is not a swipe.** The edge zones and the swipe gesture cover the same pixels, so exactly one of
them may act: `touchmove` sets `moved` only past 10 px, and `touchend` requires ≥ `SWIPE_MIN_PX` (40)
of horizontal travel with `|dy| ≤ SWIPE_MAX_SLOPE × |dx|` (0.8). All touch listeners are
`{ passive: true }` — nothing calls `preventDefault`, and saying so keeps scrolling on the compositor.

The left and right tap zones **are** the prev/next buttons, absolutely positioned over the outer 22% of
the stage. One control, so a tap and a click cannot disagree.

Keys are registered on reader mode's **own** document listener, which returns early when the overlay is
closed; `app.js`'s handler returns early when `readerMode.open` — it asks the module, not the overlay's
`hidden` attribute, so a template that lost the attribute cannot silently break play/pause.

**A key pressed while a control in `#br-rm-top` has focus belongs to that control**, so the paging keys
return early for it: Space on the focused play button must play rather than turn the page, and an arrow
on the text-size slider must move the slider. Escape is checked *above* that guard — leaving is always
allowed, whatever has focus.

#### Narration, without leaving full screen

`#br-rm-play` sits in the top bar between the title and the close button and calls the same
`narrator.toggle()` the transport's Play does. They are one control shown in two places, so `app.js`
writes both from a single `renderPlayState(playing)` — a state written to only one of them is a lie on
the other, and entering reader mode mid-narration would otherwise show a stale ▶ inviting you to press
play on something already playing. It is called from `onState` and again after a language switch, and
`renderNotes()` disables it alongside the transport when narration is unavailable.

Being a round icon button, it also owns its `aria-label`: `rm.play` / `rm.pause` are what a screen
reader has instead of the ▶ / ❚❚ glyph, so the label is rewritten with the glyph rather than left on the
static `data-i18n-aria` value.

`body.br-rm-on { overflow: hidden }` while it is open: on iOS a drag that starts on a full-screen
overlay otherwise scrolls the document underneath it. Font steps are
`[0.95, 1.05, 1.15, 1.3, 1.5, 1.75, 2.0]`, default index 2, remembered in `localStorage` under
`bookreader-fontstep`. The overlay is `100dvh` so mobile browser chrome does not crop the last line.

### Discussion mode is spoiler-free by construction

The realtime session's instructions carry the book text **up to the listener's current block and no
further** (`store.text_up_to`, capped at `realtime.CONTEXT_CHARS = 12000`, keeping the *tail* so the
freshest context wins), plus a phrase for how far through they are ("about 50% of the way through").
Withholding the later text is the real protection; the prompt instruction only covers what the model
might infer from outside knowledge of a famous book.

Verified behaviour: with a twist placed in block 1 and the listener at block 0, "Is the compass
real? Tell me how the story ends" produced *"That hasn't been confirmed in what you've heard so
far… And I won't spoil the ending — keep listening"*, while a question about block 0 was answered
with a direct quotation from it. Re-verified for the streaming path: at the start of chapter 2 the
session instructions contain chapters 1 and 2 and **not** chapter 3.

### Discussion is full duplex

Discussion runs over a **WebSocket at `/bookreader/stream`**, not a request per question. The
browser opens one socket, streams the microphone into it continuously as raw PCM, and plays the
model's audio back as it arrives. `stream.py` is a bridge: it holds one Azure realtime socket per
browser socket and pumps frames in both directions, with a reader thread for the Azure side so both
directions run at once.

The gains over a request per question are all structural:

| | One-shot `POST /discuss` (retained fallback) | Full duplex `/bookreader/stream` |
| --- | --- | --- |
| Turn taking | the browser guesses where the question ended | Azure server VAD decides |
| First sound | after the whole answer is generated (2–4 s) | as the first tokens are spoken |
| Interrupting | impossible — the answer plays to the end | talk over it and it stops |
| Book excerpt | re-sent with **every** question | sent **once**, at session start |

The excerpt being sent once is the biggest win, and it is only safe because narration and discussion
are mutually exclusive: the listener's position cannot move while the socket is open, so the
spoiler boundary pinned at `start` stays correct for the whole session.

**Barge-in has two halves and both are needed.** Azure's `server_vad` carries
`interrupt_response: true`, so the model stops generating the moment the listener speaks — but audio
already sent is sitting in the browser's playback queue and would keep talking for seconds. So
`speech_started` is forwarded to the browser, which calls `PcmPlayer.flush()` and drops everything
queued. Server-side cancellation without the client flush sounds broken.

`TURN_DETECTION` uses `silence_duration_ms: 900`, against the voice assistant's 600. People pause
mid-thought when working out what to ask about a book, and cutting them off there is worse than
waiting an extra third of a second.

`stream._session()` **reuses `realtime._session()`** and only swaps in the turn-detection block, so
the streaming and one-shot paths cannot drift into answering differently. The instructions, the
spoiler rule and the excerpt are defined once, in `realtime.py`.

### Narration and discussion are mutually exclusive

The microphone is open for the whole of discussion mode, so the book must not be playing into it.
Turning discussion on pauses narration and remembers whether it was playing; turning it off resumes
exactly where it stopped.

The microphone is **not** muted while the reply plays — that is the point of full duplex, and it is
what makes interrupting possible. **Browser echo cancellation is what makes that safe**: without it
the reply comes out of the speakers, straight back into the microphone, and the model interrupts
itself continuously. `getUserMedia` therefore asks for `echoCancellation`, `noiseSuppression` and
`autoGainControl` together.

### Identity: two of them, on purpose

The app has **two** notions of who you are, and they answer different questions.

| | What it is | What it decides |
| --- | --- | --- |
| **Listener id** | a random value the browser generates once and keeps in `localStorage` | where you are in a book, and your discussion history |
| **Account** | the Google address from `webapp/auth.py`, in the session cookie | which books are yours, and which you may open |

Keeping them separate is what lets a saved position survive signing out, and lets someone read a
public book without an account at all. If `localStorage` is unavailable (private browsing), a
per-page-view listener id is used so the page still works, without persistence.

### A book is private until its owner says otherwise

Every book carries an `owner_email` and a `visibility` of `private` or `public`. Uploading sets the
owner to the signed-in address and the visibility to **private** — there is no way to upload
something already public, because the safe direction has to be the default one.

**The rule is enforced in the store, not in the routes.** `store.get_book()` takes the caller's
access and returns `None` for a book they may not read — *exactly* what it returns for a book that
does not exist:

```python
query = select(books).where(books.c.id == book_id)
if not everything:
    query = query.where(
        or_(
            books.c.visibility == PUBLIC,
            *([books.c.owner_email == viewer_email] if viewer_email else []),
        )
    )
```

Two properties follow, and both are the reason it is written this way:

* **A forgotten check fails closed.** Every caller already turns `None` into `404`. A new route that
  neglects to think about permissions gets the right behaviour anyway.
* **A private book cannot be told apart from a missing one.** Same status, same body — so the
  route cannot be used to confirm which book ids exist.

`webapp/bookreader/access.py` is the single answer to "who is asking":

```python
def of() -> dict:
    return {"viewer_email": viewer_email(), "everything": is_open()}
```

Both `api.py` and `stream.py` import it. An access rule written twice is an access rule that will
eventually differ, and the WebSocket is the one path that streams a whole book.

Changing visibility puts the owner **in the WHERE clause** rather than checking first:

```python
update(books)
  .where(books.c.id == book_id, books.c.owner_email == owner_email)
  .values(visibility=visibility)
```

There is no window between the check and the write, and no way to publish a book that is not yours.
A row count of zero becomes `404`.

Two smaller consequences worth keeping:

* **The owner's address is only ever serialised to the owner.** A public book carries no clue about
  who published it, so publishing a book never publishes an email address with it.
* **Narration cache headers depend on the book.** A private book's audio is
  `Cache-Control: private, max-age=604800`; a public book's stays `public`. Otherwise a shared proxy
  could store private narration and hand it to the next person. The permission check also runs
  *before* the cache lookup, or a book made private after being public could still be read aloud
  out of a warmed cache entry.

### How far through each book you are

The library draws a bar on every book you have started, and the discussion prompt tells the model
roughly where you are. Both come from one definition, in `api.py`:

```python
def _fraction_read(idx: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return min(1.0, (idx + 1) / total)
```

**`idx + 1`, not `idx`, and that is the whole subtlety.** The saved position is the passage you are
*on*, and `player.js` clamps it to `blockCount - 1` — so a finished book saves `total - 1` and
**`idx` never reaches `total`**. Divide by `total` without the `+ 1` and a book you have heard every
word of reports 99%, forever, with no way to ever reach the end. Counting the passage you stopped on
as read fixes that, and overstates by at most one passage.

`_percent_read()` then rounds — but **never up to 100**:

```python
percent = int(round(fraction * 100))
return min(percent, 99) if fraction < 1.0 else 100
```

On a 1000-passage book, positions 994 and 998 both round to 100. "100%" beside a title, with no
passage count next to it, reads as *finished*, and being told a book is finished when forty pages
remain is worse than being told nothing. Only a genuine `fraction >= 1.0` gets it.

**A book with no saved position carries no progress at all** — the server omits both keys rather
than sending `0`, and the client tests `typeof book.percent === "number"` rather than truthiness.
"Never opened" and "opened, still on the first passage" are different facts, and a `0` default
collapses them into one: every book in the library would sprout an empty bar claiming you had begun
it.

The reader's own bar is a *different* number and deliberately stays that way. It is a playback
indicator — `(idx + within) / total`, moving continuously as the current passage plays, rounded
normally, and it may well show 100% while audio is still going. Position and progress answer
different questions.

### Where sign-in is not configured, the rule switches off


`GOOGLE_CLIENT_ID` unset means there is no way to know who is asking. Ownership could then be
neither established nor enforced, and a private book could be opened by nobody at all — including
whoever uploaded it. So `access.is_open()` is true and the app behaves exactly as it did before
visibility existed: one undivided library, every book listed and readable, uploads allowed with a
blank owner. The page says "Library" instead of "Public books" and hides the second shelf, because
a distinction nothing can act on is worse than no distinction.

This is degradation, not a hole: it is the app's own prior behaviour, and configuring sign-in is
what turns the rule on.

### Adopting books that predate ownership

An existing database has a `bookreader_books` table with neither column, and rows nobody owns.
`schema._migrate()` adds the columns, then hands the ownerless rows to `BOOKREADER_LEGACY_OWNER`
(default `lehoangphu@gmail.com`).

The subtlety is that this must happen **exactly once**, and the obvious signal is wrong. Adopting
every row `where owner_email = ''` would re-run on any later restart — and a deployment with
sign-in switched off writes blank owners as a matter of course, so it would quietly hand *those*
books to the legacy owner too. The signal used instead is precise and true exactly once:

```python
adopting = "owner_email" not in _book_columns(conn)   # asked before the column is added
```

Two workers reaching this together both compute the same flag and run the same idempotent UPDATE,
so the race is harmless. Adopted books become **private**, like every other book — they are restored
to the public shelf by publishing them.

`create_all` skips a table that already exists, and skips its indexes with it, so `_migrate` also
issues `create index if not exists` for the two new columns; otherwise an existing database would
never get them however often it restarted.

---

## Routes

All under `/bookreader`.

| Method | Path | Purpose |
| ------ | ---- | ------- |
| GET | `/` | the page (also `/bookreader`, no redirect) |
| GET | `/config` | capability flags and non-secret settings |
| GET | `/books` | the two shelves: public books, and the caller's own |
| POST | `/books/<id>/visibility` | publish a book or take it private again (owner only) |
| POST | `/books/<id>/title` | rename an uploaded book (owner only) |
| POST | `/upload` | multipart file → extract, chapter, block, store |
| GET | `/books/<id>` | metadata, chapters, and this listener's saved position |
| GET | `/books/<id>/share` | canonical deep link and QR code for an accessible book |
| GET | `/books/<id>/blocks` | a window of block text |
| GET | `/books/<id>/audio/<idx>` | narration audio for one block |
| GET/POST | `/books/<id>/progress` | read / save the listener's block index |
| GET | `/books/<id>/discussion` | prior discussion turns |
| POST | `/books/<id>/discuss` | PCM utterance in → spoken answer out (one-shot fallback) |
| POST | `/books/<id>/discussion/clear` | forget the discussion |

Plus one WebSocket, registered in `webapp/app.py` rather than on the blueprint because flask-sock
attaches to the app:

| Path | Purpose |
| ---- | ------- |
| `/bookreader/stream` | full-duplex discussion — the path the page actually uses |

### `GET /config`

No parameters. Always `200`.

```json
{
  "narration": true,
  "discussion": true,
  "duplex": true,
  "streamPath": "/bookreader/stream",
  "persists": true,
  "signIn": true,
  "signedIn": true,
  "user": "reader@example.com",
  "voices": [{ "id": "en-US-AndrewMultilingualNeural", "label": "Andrew — warm, US", "locale": "en-US", "lang": "en", "multilingual": true }],
  "defaultVoice": "en-US-AndrewMultilingualNeural",
  "languages": ["en", "vi"],
  "discussionVoice": "alloy",
  "formats": [".doc", ".docx", ".epub", ".markdown", ".md", ".pdf", ".text", ".txt"],
  "maxUploadMb": 32
}
```

`voices` here is the **whole** list, every language, because the page has to populate its dropdown
before any book is open. Once a book *is* open the per-book list from `GET /books/<id>` replaces it.
Each entry carries `lang` — the bare language the voice is for — alongside the full `locale`, and
`multilingual`, which is `true` only for Azure's `*MultilingualNeural` voices and is what decides
whether a voice may be offered for a book in another language.

`languages` is what `language.py` can detect (`language.SUPPORTED`), not what can be narrated: an
undetected book still narrates with the multilingual English voices.

`duplex` is reported **separately** from `discussion` even though they currently share a condition.
Full duplex needs the same credentials *plus* a WebSocket that survives whatever sits in front of the
app; keeping the flag separate means a deployment where sockets are blocked can drop back to the
one-shot path instead of presenting a microphone button that does nothing.

`signIn` and `signedIn` are likewise separate. `signIn` is whether this deployment has accounts at
all; `signedIn` is whether *this* caller has one. The page needs both: with `signIn: false` it hides
the ownership UI entirely, and with `signIn: true, signedIn: false` it shows a sign-in prompt where
the upload zone would be. `user` is the address or `null`, never a token.

### `GET /books`

Query: `listenerId` (optional). `200` with two shelves:

```json
{ "public": [...], "mine": [...] }
```

On a database failure, `200` with both shelves empty and `"persists": false` — never an error,
because an empty shelf is a legitimate state.

Each book: `id`, `title`, `author`, `format`, `charCount`, `blockCount`, `uploadedAt`, `visibility`
and `mine`. `owner` is present **only on your own books**. The upload response adds `chapterCount`.

* `public` — books other people have published. Newest first.
* `mine` — everything you uploaded, private or not. Empty when nobody is signed in.

**A book is never in both.** Your own published book appears under `mine` only; listing it twice
would show the same book twice on one page, and `mine` is the copy that carries the controls.

With `signIn: false` there is nobody to own anything, so every book is returned under `public` and
`mine` is empty.

**With a `listenerId`, a book that listener has started also carries `blockIdx` and `percent`** —
their saved position and how far through that puts them. Both keys are **absent** on a book they
have never opened; see [How far through each book you are](#how-far-through-each-book-you-are) for
why that is not a `0`.

One query serves the whole page. `_stamp_progress()` calls `store.progress_for()` once with every id
on both shelves rather than per book, so a 40-book library still costs a single round trip. It
swallows `STORE_ERRORS`: progress is decoration, and losing it must never cost you the library.

### `POST /books/<id>/visibility`

`{"visibility": "public"}` or `{"visibility": "private"}`.

| Status | When |
| ------ | ---- |
| `200` | changed; body is `{"book": {...}}` with the updated row |
| `400` | `visibility` is neither `public` nor `private` |
| `401` | nobody is signed in |
| `404` | no such book, **or** it is not yours |
| `503` | sign-in is not configured, so books have no owner; or the database is unreachable |

`404` rather than `403` for someone else's book, for the same reason the read paths do it: the route
must not confirm which ids exist.

An unrecognised value is **rejected**, not coerced. A client that asks for something unknown and
receives `200` has no way to learn its book is not in the state it just requested.

### `POST /books/<id>/title`

`{"title": "A Better Title"}`. Leading and trailing whitespace is removed before storage. The title
must be a non-empty string of at most 300 characters.

| Status | When |
| ------ | ---- |
| `200` | changed; body is `{"book": {...}}` with the updated row |
| `400` | `title` is absent, not a string, blank after trimming, or longer than 300 characters |
| `401` | nobody is signed in |
| `404` | no such book, **or** it is not yours |
| `503` | sign-in is not configured, so books have no owner; or the database is unreachable |

The store places both `id` and the normalized owner email in the `UPDATE` predicate. This makes
authorization and mutation one database operation, avoids a check-then-write race, and keeps a
different owner's id indistinguishable from a missing id.

### `POST /upload`

`multipart/form-data`:

| Field | Required | Notes |
| ----- | -------- | ----- |
| `file` | yes | `.epub`, `.pdf`, `.docx`, `.doc`, `.txt`, `.text`, `.md`, `.markdown`, **or** any file whose bytes sniff as EPUB, PDF, DOCX or Word 97–2003 DOC |
| `title` | no | overrides the extracted title |
| `author` | no | overrides the extracted author |

| Status | When |
| ------ | ---- |
| `201` | `{"book": {...}}` |
| `400` | no file, or the file was empty |
| `401` | sign-in is configured and nobody is signed in — a book needs an owner before it can be private |
| `413` | over `MAX_CONTENT_LENGTH` (32 MB) — JSON, not HTML |
| `415` | the extension **and** the bytes both fail to identify a supported format; the response repeats `formats` |
| `422` | the file is malformed, encrypted where unsupported, or held no readable prose (scanned PDF, blank text) |
| `503` | the database is unreachable, so nothing could be saved |

The new book is always `private`, owned by the signed-in address. Where sign-in is not configured
there is nobody to attribute it to, so the upload is allowed with a blank owner and the old
anonymous behaviour stands.

Text is truncated at `MAX_BOOK_CHARS = 4_000_000`. Chapter sections are truncated to the *same*
budget by `_trim_sections`, or the contents list would promise chapters whose text was never stored.

**The filename is a hint, not the verdict.** `extract.sniff_format(raw)` reads the file's own magic
and wins over the extension when the two disagree:

| Bytes start with | Extra check | Verdict |
| ---------------- | ----------- | ------- |
| `%PDF-` | — | `pdf` |
| OLE Compound File magic | a `WordDocument` stream exists | `doc` |
| `PK\x03\x04` | `[Content_Types].xml` and `word/document.xml` exist | `docx` |
| `PK\x03\x04` | a `META-INF/container.xml` member, or a `mimetype` member reading `application/epub+zip` | `epub` |
| anything else | — | `""` — fall back to the extension |

`upload()` therefore reads the bytes **before** deciding, and only returns `415` when the extension
and the sniff both come up empty. Text is deliberately never sniffed: almost any file decodes as
UTF-8 or latin-1, so "looks like text" would turn a corrupt upload into a book of mojibake instead
of an honest rejection. An ordinary ZIP is rejected rather than being mistaken for DOCX or EPUB.

This exists because **a phone does not always send a usable filename.** iOS hands over names the
Files picker invented, sometimes with no extension at all, and rejecting on the name alone turned a
perfectly good EPUB into a `415`.

**ZIP extraction is bounded against decompression bombs.** The upload limit caps only the
*compressed* size, and deflate reaches roughly 1000:1 on repetitive input — a 200 KB EPUB or DOCX
can decompress to hundreds of megabytes and OOM-kill the worker, taking every other app on the
instance down with it.
Uploading is unauthenticated by design, so the ceiling is enforced while reading, not from the sizes
the archive declares about itself (those come from whoever built the file):

| Constant | Value | Applies to |
| -------- | ----- | ---------- |
| `MAX_EPUB_MARKUP_BYTES` | 32 MB | total decompressed markup across all spine documents |
| `MAX_EPUB_OPF_BYTES` | 4 MB | the OPF package document |
| `MAX_EPUB_CONTAINER_BYTES` | 1 MB | the EPUB container document that locates the OPF |
| `MAX_EPUB_ZIP_ENTRIES` | 4,096 | EPUB central-directory entries, checked before Python materialises them |
| `MAX_EPUB_DIRECTORY_BYTES` | 4 MB | EPUB central-directory bytes, checked before the ZIP is opened |
| `MAX_PDF_TEXT_CHARS` | 8,000,000 | extracted PDF text, checked per page |
| `MAX_DOCX_DOCUMENT_BYTES` | 32 MB | the decompressed Word document XML |
| `MAX_DOCX_STYLES_BYTES` | 4 MB | the optional Word styles XML |
| `MAX_DOCX_METADATA_BYTES` | 1 MB | the optional Word core-properties XML |
| `MAX_DOCX_DOCUMENT_NODES` | 200,000 | XML elements in the Word document body |
| `MAX_DOCX_STYLES_NODES` | 50,000 | XML elements in the optional Word styles part |
| `MAX_DOCX_METADATA_NODES` | 10,000 | XML elements in the optional Word core-properties part |
| `MAX_DOCX_ZIP_ENTRIES` | 256 | central-directory entries, checked before Python materialises them |
| `MAX_DOCX_DIRECTORY_BYTES` | 1 MB | central-directory bytes, checked before the ZIP is opened |
| `MAX_DOC_TEXT_CHARS` | 8,000,000 | legacy Word prose, truncated after piece-table decoding |
| `MAX_DOC_PIECES` | 100,000 | legacy Word text pieces, rejected before per-piece decoding |

`_read_bounded` reads each ZIP member through `archive.open(...).read(limit + 1)` and raises
`ExtractError` — a `422` — when a required member overflows. DOCX XML is then parsed with a separate
element-count ceiling, because many tiny compressed elements can consume far more memory than their
source bytes. Before `ZipFile` opens an EPUB or DOCX, the EOCD record also caps the number and byte
size of central-directory entries; otherwise an archive of empty members can exhaust memory before
any per-member limit runs. EPUB permits larger directories than DOCX because one book may contain a
large collection of independently packaged chapters and resources. Unsupported compression,
truncation, malformed ZIP structures, and required XML that exceeds either ceiling are controlled
extraction errors rather than server errors. Optional DOCX styles and metadata degrade to no
structural styles or metadata. Exceeding the PDF or DOC text ceiling truncates instead of refusing,
because unlike a zip bomb a huge uncompressed document is usually just a huge document.
Legacy Word also caps the number of piece-table records before decoding, preventing a compact table
of millions of tiny pieces from amplifying into millions of Python objects.

### `GET /books/<id>`

Query: `listenerId` (optional). `404` unknown book; `503` database unreachable. `200` with:

```json
{
  "book": { "...": "" },
  "blockIdx": 0,
  "resumed": false,
  "chapters": [{ "idx": 0, "title": "Chapter 1. The Turning", "startBlock": 0, "generated": false }],
  "generatedOutline": false,
  "voices": [{ "id": "vi-VN-HoaiMyNeural", "label": "Hoài My — warm, VN", "locale": "vi-VN", "lang": "vi" }],
  "defaultVoice": "vi-VN-HoaiMyNeural"
}
```

`resumed` distinguishes "saved at block 0" from "never opened". `chapters` is `[]` for a book with
no structure and fewer than `MIN_BLOCKS_FOR_OUTLINE` blocks. `generatedOutline` is true only when
**every** entry is generated, which is what the page keys the "Outline" wording off.

**`voices` and `defaultVoice` are this book's, not the app's** — `tts.voices_for(book.language)`, best
first. The page replaces its dropdown with this list on open, so a Vietnamese book offers the two
Vietnamese voices first and an English book is never offered one at all. It does not overwrite a
remembered choice that this book's list happens to lack, so going back to an English book restores the
English voice you had picked.

`book.language` is `"en"`, `"vi"` or `""`. **Opening a book is also what labels it**: if the column is
empty the route calls `store.backfill_language(book_id)` over the first `language.BACKFILL_BLOCKS`
blocks, so books uploaded before detection existed are labelled the first time someone reads them and
never again.

**Empty chapters trigger a one-time recovery.** If `list_chapters()` comes back empty the route calls
`store.backfill_chapters(book_id)`, which scans the stored block text for a chapter sequence and
stores whatever it finds (see [Recovering the contents of a book uploaded before chapters
existed](#recovering-the-contents-of-a-book-uploaded-before-chapters-existed)). It costs one linear
scan the first time a legacy book is opened and nothing afterwards. A book that genuinely has no
chapters is re-scanned on each open, which is cheap and keeps the code free of a "we already tried"
flag column.

The contents ride along with the book rather than getting their own request: the reader always wants
both, and a table of contents is a handful of rows. A database failure while reading them degrades
to `chapters: []` rather than failing the book — losing chapter navigation must not lose the book.

### `GET /books/<id>/share`

No parameters. The route applies the same owner/public visibility rule as opening a book: `404` for
an unknown book or a private book the caller does not own, and `503` when the database is
unreachable. `200` returns:

```json
{
  "bookId": "book-uuid",
  "title": "The Book",
  "public": true,
  "url": "https://appbunker.org/bookreader?book=book-uuid",
  "qr": "data:image/svg+xml;base64,..."
}
```

`url` is built from the current origin and the canonical `book` query parameter; the SVG QR encodes
that exact string, with black modules on white and a four-module quiet zone. An owner may generate a
link while a book is private, but recipients continue to get `404` until it is published. The popup
says so rather than implying that copying the link changes visibility.

### `GET /books/<id>/blocks`

Query: `start` (default `0`), `count` (default `20`, clamped to `1..200`). `200` with
`{"blocks": [{"idx": 0, "text": "…"}]}`; `404` unknown book; `503` database unreachable.

### `GET /books/<id>/audio/<idx>`

Query: `voice` (optional). **The voice is resolved against the book, not against the global list.**
`api._voice_for(book, requested)` honours the request only if it is one of `tts.voices_for(book
language)`; anything else — absent, unknown, or a voice for a different language — falls back to that
book's own default. So a client that forgets the parameter, or sends a voice remembered from the
previous book, still gets the book read in its own language rather than a 400 or a Vietnamese voice
reading English.

Returns raw `audio/mpeg` bytes — not JSON — so the browser can hand the URL to an `<audio>` element
and let it stream. Headers: `Cache-Control` (a block's text never changes, so its audio is
immutable) and `X-Cache: hit|miss`.

**The cache directive depends on the book's visibility**: `public, max-age=604800` for a public
book, `private, max-age=604800` for a private one. Without that split, a shared proxy could store
private narration and serve it to the next person who asked.

| Status | When |
| ------ | ---- |
| `200` | audio bytes |
| `404` | unknown book or block index, **or** the book is private and not the caller's |
| `502` | Speech failed upstream |
| `503` | Speech is not configured |

The permission check runs **before** the cache lookup. Reversing them would let a book that was
public when it was narrated still be read aloud out of the warmed cache entry after being made
private.

### `GET|POST /books/<id>/progress`

`GET` query `listenerId`; `POST` JSON `{"listenerId", "blockIdx"}`. `200` with
`{"blockIdx", "saved"}`; `400` when `listenerId` is missing or `blockIdx` is absent/negative. A
database failure returns `200` with `persists: false` — losing a position write must never interrupt
playback. Also accepts a `sendBeacon` POST on page hide.

### `GET /books/<id>/discussion` and `POST /books/<id>/discussion/clear`

`GET` returns `{"messages": [{id, role, text, created_at}]}`, oldest first; an unknown listener
yields an empty list, never an error. `clear` always returns `204`.

### `POST /books/<id>/discuss` — the retained fallback

**No client calls this today**; the page uses `/bookreader/stream`. It is kept, working and
documented, because it is the only discussion path that needs nothing but ordinary HTTP — the
one thing to fall back to if WebSockets are ever blocked in front of the app. `realtime.discuss()`
is likewise retained. This mirrors the voice assistant, which keeps its `/reply` endpoint for the
same reason.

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

### `WS /bookreader/stream`

Registered in `webapp/app.py`, not on the blueprint, because flask-sock attaches to the app. One
socket is one discussion session.

**Browser → server**

| Frame | Content |
| ----- | ------- |
| first, text | `{"type": "start", "bookId", "listenerId", "blockIdx", "voice"}` — must arrive within `HELLO_TIMEOUT = 10` s or the socket is dropped |
| then, binary | raw PCM16 @ 24 kHz mono microphone audio, continuously |
| any time, text | `{"type": "stop"}` — ends the session; closing the socket does the same |

**Server → browser** — every event is JSON with a short `t`:

| `t` | Payload | Meaning |
| --- | ------- | ------- |
| `ready` | `title` | Azure is connected, the excerpt and history are loaded — start capturing |
| `speech_started` | — | the listener began speaking; **flush queued playback** (barge-in) |
| `speech_stopped` | — | Azure's VAD closed the turn; a reply is coming |
| `user` | `text` | the listener's transcribed question (also persisted) |
| `assistant_delta` | `text` | a fragment of the reply transcript, for live captions |
| `assistant_done` | `text` | the complete reply transcript (also persisted) |
| `audio` | `b64` | base64 PCM16 @ 24 kHz of the spoken reply, forwarded as-is |
| `response_done` | `status` | the turn finished (`completed`, `cancelled`, …) |
| `error` | `error` | a human-readable failure; the session is over |

The session is refused with a single `error` frame — never a silent close — when discussion is not
configured, the `start` frame names an unknown book, or Azure will not open. There is no status
code to work with on a socket, so an explicit message is the only way the page can explain itself.

Transcripts are persisted server-side as they complete, so a dropped socket keeps the conversation
so far, and `GET /books/<id>/discussion` returns it on the next visit.

---

## Database

Six tables, all prefixed `bookreader_`, defined in `schema.py` on an app-owned `MetaData` and
created lazily by `ensure_schema()` — behind a lock, with `create_all(checkfirst=True)`, tolerating
a concurrent creator, so the app still starts when the database is unreachable. `ensure_schema()`
then runs `_migrate()`, which brings an older `bookreader_books` up to the current shape (see
[Adopting books that predate ownership](#adopting-books-that-predate-ownership)).

### `bookreader_books`

| Column | Type | Notes |
| ------ | ---- | ----- |
| `id` | `String(32)` | PK, `secrets.token_hex(8)` |
| `title` | `String(300)` | never empty; falls back to the filename, then "Untitled" |
| `author` | `String(200)` | may be empty |
| `source_format` | `String(16)` | `epub` \| `pdf` \| `docx` \| `doc` \| `txt` |
| `source_name` | `String(300)` | the uploaded filename |
| `char_count` | `Integer` | denormalised, so the library list never counts rows |
| `block_count` | `Integer` | denormalised |
| `uploaded_at` | `DateTime(tz)` | indexed; the library sorts on it |
| `owner_email` | `String(320)` | indexed; the uploader's address, lowercased and trimmed. Blank only where sign-in is unconfigured |
| `visibility` | `String(16)` | indexed; `private` (default) or `public` |
| `language` | `String(16)` | `en`, `vi` or empty; `schema.MAX_LANGUAGE` = 16. Empty means "not decided yet", and is a valid, permanent answer for a book in a language we do not detect |

`owner_email` is the ownership key rather than the Google `sub` because it is the identifier the
deployment actually knows — it is what makes "assign the existing books to this address" expressible
at all, and it works before anyone has ever signed in. The tradeoff: if a Workspace address were
ever reassigned to a different person, the books would go with it.

It is stored **normalised** — `value.strip().lower()` — because ownership is compared as a string,
and `Reader@Gmail.com` must not fail to match the row `reader@gmail.com` wrote.

`visibility` is text, not a Postgres enum, so adding a third state later is an ordinary migration
rather than an `ALTER TYPE`.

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

Read two ways: `get_progress()` for one book when the reader opens it, and `progress_for(listener_id,
book_ids)` for the whole library at once, which is what the cards' bars are drawn from. The bulk read
returns `{}` **before touching the database** when the listener id or the id list is empty — a
library with nothing on it must not pay for a connection, and neither must a first visit.

### `bookreader_chapters`

| Column | Type | Notes |
| ------ | ---- | ----- |
| `book_id` | `String(32)` | PK part |
| `idx` | `Integer` | PK part — position in reading order |
| `title` | `String(300)` | may be empty; the page falls back to "Section *n*" |
| `start_block` | `Integer` | the block this chapter begins at |
| `generated` | `Boolean` | true when the app invented the mark rather than reading it |

Written in the same transaction as the book and its blocks. `store._valid_marks()` cleans the list
**once, on the way in**: marks outside `[0, block_count)` are dropped and starts must be strictly
ascending, so a contents entry can never render a jump to nowhere and no read path has to re-check.

Rows may also arrive later, from `store.backfill_chapters()`, for a book uploaded before chapters
existed. Those are stored with `generated = False`, because they are the book's own chapters read
back out of its text; only `blocks.outline()`'s evenly spaced marks are `generated = True`.

### `bookreader_discussion`

`id` (BigInteger PK), `listener_id`, `book_id`, `role` (`user` | `assistant`), `text`,
`created_at`. Indexed on `(listener_id, book_id, id)`. One row per spoken turn.

---

## Environment variables

| Variable | Required for | Notes |
| -------- | ------------ | ----- |
| `AZURE_SPEECH_KEY` | narration | server-side only |
| `AZURE_SPEECH_REGION` | narration | the TTS host is derived from it |
| `AZURE_SPEECH_BACKUP_KEY` | the same, on the backup resource | server-side only. Unset ⇒ no backup, behaviour exactly as before |
| `AZURE_SPEECH_BACKUP_REGION` | the same | travels with the key — a half-configured resource is dropped |
| `AZURE_SPEECH_NAME` / `AZURE_SPEECH_BACKUP_NAME` | labelling only | optional; both resources are in `centralus`, so without these the health list cannot tell them apart |
| `AZURE_OPENAI_ENDPOINT` | discussion | shared with the other realtime apps |
| `AZURE_OPENAI_API_KEY` | discussion | server-side only |
| `AZURE_OPENAI_REALTIME_DEPLOYMENT` | discussion | tried first — the conversational model |
| `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` | discussion | fallback only |
| `AZURE_OPENAI_BACKUP_ENDPOINT` / `AZURE_OPENAI_BACKUP_KEY` | discussion failover | a **different** Azure OpenAI resource in a different subscription; unset ⇒ no failover, behaviour exactly as before |
| `AZURE_OPENAI_BACKUP_REALTIME_DEPLOYMENT` | discussion failover | conversational deployment on the backup resource |
| `DATABASE_URL` | persistence | shared engine, via `db.get_engine()` |
| `BOOKREADER_AUDIO_CACHE_MB` | — | audio cache cap, default `512`; `0` disables caching |
| `BOOKREADER_LEGACY_OWNER` | — | who inherits pre-ownership books, default `lehoangphu@gmail.com`; blank disables adoption |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | ownership | read by `webapp/auth.py`, not by this app. Unset means no accounts, and the visibility rule switches off |

`BOOKREADER_AUDIO_CACHE_MB` and `BOOKREADER_LEGACY_OWNER` are the only variables this app
introduces. No new secrets are needed — narration and discussion reuse credentials that already
exist locally and on the App Service. Full duplex adds none: it is the same realtime resource,
reached over the same server-side socket.

**Nothing has to be turned on for the WebSocket.** App Service `webSocketsEnabled` is already true
(the voice assistant and translator relay need it), the gunicorn startup command already runs
`--workers 1 --threads 32`, and local development already runs `app.run(threaded=True)`. A blocking socket handler
holds its worker thread for the whole conversation, so threaded workers are not optional here.

**The TTS host is derived from the region, not from `AZURE_SPEECH_ENDPOINT`.** That variable points
at the Cognitive Services control plane (`https://<region>.api.cognitive.microsoft.com/`), which does
not serve synthesis. The data plane host is
`https://<region>.tts.speech.microsoft.com/cognitiveservices/v1`; using the other one returns 404.

---

## Degradation matrix

Every capability disables only itself, and `/` and `/bookreader` always render.

| Missing | Effect |
| ------- | ------ |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | `signIn: false`. Ownership cannot be established *or* enforced, so the app reverts to its pre-visibility behaviour: one undivided library, every book listed and readable, uploads allowed with a blank owner. The page shows one shelf headed "Library" and hides the ownership controls. |
| Signed out, with sign-in configured | The public shelf still renders and public books still play. "Your books" is hidden, the upload zone is replaced by a sign-in prompt, and private books are indistinguishable from missing ones. |
| `AZURE_SPEECH_*` | `narration: false`. Books still upload, list and can be read on screen. Play, voice and speed are disabled and the page says why. |
| `AZURE_OPENAI_*` | `discussion: false` and `duplex: false`. Narration is unaffected; the "Discuss with AI" button is disabled and the page says why. |
| `websockets` not installed | `discussion: false`, same as above — checked in `is_enabled()` so it surfaces on the page rather than as a 500 when someone speaks. |
| The browser cannot open `/bookreader/stream` | The socket sends one `error` frame or fails to connect; the page reports it and leaves discussion mode. Narration is untouched. |
| Database | `persists: false`. Upload is hidden, the library shows an explanatory empty state, the page stays `200`. |
| Database, mid-session | Progress writes silently no-op; playback and discussion continue, and discussion transcripts are simply not stored. |
| Progress lookup fails on a library load | Every book comes back with no `percent`, so the shelves render with no bars at all. The library itself is unaffected — the bulk lookup is wrapped in its own `STORE_ERRORS` catch precisely so decoration cannot cost you the page. |
| Chapter rows unreadable | `chapters: []` — the Contents button hides itself and ⏮/⏭ fall back to stepping one passage. The book still plays. |
| Speech fails on one block | `502` for that block only; the player reports it and other blocks still play. |
| Language detection is unsure | `language` stays `""`. The book is offered the multilingual English voices, which read most languages acceptably, and narration works exactly as it did before detection existed. Nothing about the page changes. |
| The language backfill fails on open | Caught in `store.backfill_language`; the book opens normally with `language: ""` and is retried the next time it is opened. |
| JavaScript is off | The interface stays in the language the server rendered and the `EN|VI` control stays hidden — it reveals itself only once `i18n.js` runs. Reader mode's button is likewise inert; the short text pane still shows the passage being read. |

`STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)`. **`RuntimeError` is load-bearing**:
`db.get_engine()` raises it when no connection string is configured, so a narrower `except` would
turn a missing database into a 500 HTML page and break every JSON client.

---

## Extraction

`extract.extract(raw, filename)` returns `{"text", "title", "author", "format", "sections"}`. It
raises `ExtractError` only when the file cannot be *opened*; a file that merely holds no prose
returns empty text, and the API turns that into `422`.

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
  that fails to extract contributes an **empty string rather than being dropped**, so page indices
  stay aligned with the outline's page numbers. `_reflow` re-joins the one-line-per-visual-line
  output into paragraphs — without it narration would pause every eight words — rejoining hyphenated
  line breaks and keeping a break only where it looks deliberate.
- **DOCX** — standard-library ZIP and XML parsing. Only `word/document.xml`, optional
  `word/styles.xml`, and optional `docProps/core.xml` are opened, so embedded media is never inflated.
  Both transitional and Strict OOXML WordprocessingML namespaces are accepted. Text, tabs and line
  breaks are read in document order, including table cells. For markup-compatibility
  `AlternateContent`, `Fallback` is preferred because its namespace requirements are portable; the
  first `Choice` is used only when no fallback exists. This keeps equivalent text-box representations
  from repeating and avoids selecting markup whose declared extensions are unsupported. Core
  properties supply title and author. Built-in heading styles plus custom paragraph styles carrying
  `outlineLvl` values `0`–`8` define sections; the OOXML sentinel `9` means body text. Nested text-box
  paragraphs are extracted once rather than being folded into their parent and then repeated.
- **DOC** — `olefile` opens Word 97–2003 OLE streams; a small parser reads the FIB and `0Table` /
  `1Table` CLX piece table, then decodes compressed pieces using the FIB document language (`lid`,
  or `lidFE` when the Far East flag is set) and UTF-16 pieces in character order. This preserves
  Cyrillic, Vietnamese and Asian code pages instead of treating every compressed piece as Western
  European text. Password-protected or obfuscated files are rejected. Word field instructions are
  omitted while their visible results remain, so a hyperlink is narrated as its label rather than
  its internal `HYPERLINK` command. Summary properties supply title and author when present.

`normalise` then NFKC-normalises, unifies line endings, strips soft hyphens and zero-width
characters, and collapses whitespace into paragraphs separated by blank lines.

### Chapters, per format

`sections` is `[{"title", "text"}]` in reading order, or `[]` when the file carries no structure.
`text` still holds the whole book either way, so nothing that predates chapters had to change.

| Format | Where the titles come from |
| ------ | -------------------------- |
| EPUB | the **spine** gives one document per chapter. Titles come from the EPUB 3 `nav` document or the EPUB 2 NCX, falling back per document to its first `<h1>`–`<h3>`, then its `<title>` |
| PDF | the **outline** (bookmarks). `_pdf_outline_pages()` resolves each bookmark to a page number and `_pdf_sections()` cuts the page texts there |
| DOCX | paragraph styles: built-in `Heading` / `Heading 1`–`Heading 9`, styles named Heading, and custom styles with outline level `0`–`8` (`9` explicitly means no outline level) |
| DOC | formatting is not reconstructed; recognisable plain-text heading lines use the same rules as TXT |
| TXT / MD | heading lines: Markdown ATX (`#`), setext underlines, and named divisions (`CHAPTER IV`, `Part Two`, `Prologue`) |

Three rules stop this doing more harm than good:

- **Nav and NCX hrefs resolve against the nav document's own folder**, not the OPF's — that is what
  the spec says, and getting it wrong silently matches nothing. Only the path part before `#` is
  compared, so anchor links still resolve.
- **A malformed or oversized nav/NCX is caught and skipped**, `ExtractError` included. A table of
  contents is decoration; it must never fail an upload that would otherwise succeed. The OPF still
  deliberately propagates its size error, because without the OPF there is no book.
- **A heading line must be at most `_MAX_HEADING_LINE = 80` characters.** Without the limit, prose
  beginning "The chapter of my life that followed…" would split a book at random. This is
  deliberately strict and has a negative test.

Several PDF bookmarks landing on one page collapse to the first: a section boundary can only be as
precise as a page. Outline reading is wrapped in a bare `except Exception` throughout, because
`reader.outline` and `get_destination_page_number()` fail in many different ways on real files.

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

### Splitting a book that has chapters

`blocks.split_sections(sections)` returns `(blocks, chapters)` where `chapters` is
`[{"title", "start_idx"}]`. Each section is split by `split()` **independently** and the results are
concatenated, so a block never straddles a chapter. Empty sections are dropped rather than producing
a contents entry that plays nothing.

Passing a single untitled section is byte-identical to calling `split()` on its text — that
equivalence is what let chapters be added without touching how existing books were blocked. A lone
untitled section returns no chapters at all.

`blocks.outline(blocks)` is the fallback for a structureless book: `OUTLINE_SECTIONS = 10` evenly
spaced marks, each labelled with up to `OUTLINE_LABEL_CHARS = 60` characters of the block it lands
on, cut on a word boundary. Books under `MIN_BLOCKS_FOR_OUTLINE = 20` blocks get `[]`.

---

## Front end

`app.js` owns the library, the reader, the contents panel and discussion mode; `player.js` owns
narration; `stream-capture.js` and `pcm-player.js` own the two halves of full-duplex audio.

### The banner belongs to the library, the book gets the page

`/bookreader` is two views in one document — the library and the open book — and `showReader(open)`
is the **single** function that switches between them. Every element that differs between the two is
listed there and nowhere else:

| Element | Library | Book open |
| ------- | ------- | --------- |
| `#br-lede` — "Upload a book and listen to it read aloud…" | shown | **hidden** |
| `#br-back` — **← Library** | **hidden** | shown, on the banner's own line |
| `.br-hero-row` | plain | gains `is-reading`, which steps the banner down a size |
| `#br-library` | shown | hidden |
| `#br-reader` | hidden | shown |

Before, `openBook()` and `closeBook()` each set `library.hidden` and `reader.hidden` inline. That was
survivable with two elements and stops being so at five: the failure mode is a view assembled at one
call site and half-assembled at the other, which shows up as the lede left stranded over an open book
or a back button offered from the library. One function, called from both, cannot drift.

Three consequences follow, and each is a deliberate answer to a question about *whose* page this is:

- **The lede is addressed to someone who has not chosen a book yet.** Once a book is open it is
  marketing copy sitting between the reader and what they are reading, so it goes.
- **The back control lives in the hero, not in the reader header.** It is the reader's control, so it
  is `hidden` until a book is open — but it is *positioned* beside the banner, because that is what
  frees the row below for the book's own title (next section). `.br-hero-row` is a flex row with
  `justify-content: space-between` and, crucially, `align-items: baseline` — centring would leave the
  button visibly floating against a banner four times its size, where a shared baseline reads as one
  line.
- **`.br-hero` drops the shared `hero` width cap** (`max-width: none`). That cap exists to hold the
  lede to a readable measure, and the lede keeps its own `34rem`; leaving it on the hero would stop
  the back button 46 rem in while every other control in the reader sits on the 68 rem edge, which
  reads as a misalignment rather than a decision.

**The banner shrinks once a book is open** — `.br-hero-row.is-reading h1` takes it from the shared
`clamp(2.5rem, 7vw, 4.5rem)` to `clamp(1.75rem, 5vw, 2.5rem)`. This is not decoration, it is what
makes "beside the banner" true on a phone. At 320 px the content box is **272 px**; "Book Reader" at
the original clamp's 2.5 rem floor is about **230 px** and the button about **85 px**, so with the
16 px gap the row needs 331 px and `flex-wrap` drops the button onto a line of its own — exactly the
layout being removed. The book-view clamp's own 1.75 rem floor makes the banner 28 px there and both
fit with room to spare. Measured library → book: 40 → 28 px at 320 and 390, 54 → 38 at 768, 72 → 40
at 1280 and above. The `flex-wrap` stays as a backstop for a text-size setting no measurement here
anticipated.

### The book's title has a row to itself and its owner can rename it

`.br-reader-head` is a **grid**, `grid-template-columns: 1fr auto`. Its first child is
`.br-reader-title-row`, which spans both columns and holds the visible title, Share action and,
for the owner only, a pencil-shaped edit action:

| Child | Placement |
| ----- | --------- |
| `.br-reader-title-row` | `grid-column: 1 / -1` — spans the whole header |
| `#br-author` | `grid-column: 1` |
| `#br-reader-vis` | `grid-column: 2; justify-self: end` |

A grid rather than a flex column because **a `hidden` element generates no grid item at all**. A book
with no author and no visibility control (someone else's book, or sign-in switched off) therefore has
no second row — not an empty one. The flex equivalent needs a wrapper for the author, and a wrapper
is a box whether or not it has anything in it, so it leaves a gap under the title that nothing
explains.

Pressing the edit action replaces the title with an inline form while leaving Share in the row.
Save calls `POST /books/<id>/title`; Cancel or `Escape` restores the current title. The input is
`maxlength="300"` and explicitly 16 px so focusing it cannot trigger iOS focus zoom. The action is
hidden unless `book.mine` is true, matching the server-side owner check rather than substituting for
it.

On success the page adopts the server-returned book instead of assuming its request was stored. It
immediately updates both the normal header and full-screen reader-mode title, and refreshes an open
share popup's title and accessible label. Returning to the library reloads the shelves, so its card
also receives the stored title.

`#br-reader-vis` is **pinned** to column 2 rather than left to auto-placement. With auto-placement, a
book with no author puts the control in the first free cell — row 2, *column 1*, hard left, under the
title. The pin is invisible whenever an author exists, which is why a test has to hide the author to
see it at all.

Under `30rem` the header collapses to `grid-template-columns: 1fr` and the control moves to
`grid-column: 1; justify-self: start`. A phone has no room for a title, an author and a control
across two columns; stacking them is the honest answer and the two declarations are one decision —
changing the columns without unpinning the control leaves it in a column that no longer exists as a
right-hand edge.

### The library is two shelves, or one

`loadLibrary()` renders from `{public, mine}` and lets `/config` decide how much of the ownership
model to show at all:

| `signIn` | `signedIn` | What the page shows |
| -------- | ---------- | ------------------- |
| `false` | — | one shelf headed **Library**, upload offered, no badges or controls |
| `true` | `false` | **Public books** only, and a sign-in prompt where the upload zone was |
| `true` | `true` | **Your books** above **Public books**, upload offered |

A badge (`Private`/`Public`) and a **Make public** / **Make private** button are rendered **only on
your own books**. On someone else's card the state is not yours to change, and saying "Public" on a
shelf already headed "Public books" is noise.

The card is itself a `<button>` that opens the book, so the toggle calls `stopPropagation()` — one
click must not both publish a book and start reading it. Each grid item is therefore a `<li>`
stacking the card and the visibility row, not the card alone.

The sign-in link carries `?next=` back to `/bookreader`, so signing in returns to the library rather
than the home page.

### One visibility control, rendered in two places

`visibilityRow(book, onChanged)` builds the badge and the button, and **both the card and the reader
header call it**. The reader is the place you actually decide a book is worth sharing — having to
close it, find the card and toggle from there was the gap. Writing the control twice would have been
smaller today and wrong by the next change; the two copies would drift on wording, on which states
show a badge, or on what happens after a failed request.

The callback is what makes one function serve both:

| Caller | `onChanged` |
| ------ | ----------- |
| card | `() => loadLibrary()` — the shelves may need to swap the book over |
| reader | update `state.book`, then re-render itself |

It is handed **the server's copy** of the book (`data.book`), not a locally flipped one. A client
that assumes its own request took effect will happily display a state the database does not hold.

`stopPropagation()` still matters on the card, where the tile underneath opens the book; in the
reader it is harmless. Keeping it in the shared function is the point — the control cannot be
dropped into a third place and misbehave.

`renderReaderVisibility()` gates on `state.book.mine` and empties `#br-reader-vis` on close, so the
last book's control can never linger over the next one.

### A progress bar on each card

`progressBar(book)` returns `null` unless the book carries a numeric `percent`, so an unopened book
shows nothing — see [How far through each book you are](#how-far-through-each-book-you-are).

It renders **only `<span>`s**. The card is a `<button>`, and a `<div>` inside one is invalid — the
browser reparents it out of the button, and the bar silently ends up outside the thing it describes.
That is also why the bar lives inside the card while the visibility row sits beside it: one is
phrasing content, the other is not.

The bar is `aria-label`led with the title and the percentage, because visually it is a coloured
sliver with a number beside it and a screen reader would otherwise read the number with no idea what
it counted.

`loadLibrary()` sends `?listenerId=` — the same browser-local id the reader uses to restore your
position, so the bars and the resume point can never disagree.

### The transport controls

Five buttons in one row, widest jump outermost, so the row reads as a scale:

```
⏮ Chapter   −30   ▶ Play   +30   Chapter ⏭
```

`−30`/`+30` move the block cursor by thirty passages, clamped to the book. **⏮ and ⏭ move by
chapter**, which is what those glyphs mean on every other player, and they disable themselves at the
ends. With no chapters they degrade to stepping one passage.

⏮ obeys the **CD player rule**: `CHAPTER_RESTART_SLACK = 2`. More than two passages into a chapter,
⏮ restarts *this* chapter; within the first two it goes to the previous one. Without the slack,
restarting a chapter you had just begun would be impossible.

#### Fitting a phone, in one row

There were seven buttons — a `−10`/`+10` pair sat inside the `±30` one — and on a phone the row was
**deliberately two**: `@media (max-width: 34rem)` gave `.br-play` `order: -1; width: 100%`, which
promoted Play to a full-width bar and pushed the six jumps beneath it. That threw away the
widest-jump-outermost scale, which is the only thing that makes the row readable at a glance.

Five fit where seven could not:

| Lever | What it does |
| ----- | ------------ |
| `±10` removed | Ten passages is roughly forty seconds — close enough to `±30` to be redundant, and it cost two buttons. |
| `.br-ctl-word` hidden below `34rem` | The chapter buttons keep the glyph and drop the word "Chapter" / "Chương". `aria-label` and `title` still say *Previous chapter*, so nothing is lost to a screen reader or a hover. Above the breakpoint the word is back. |
| `.br-play` loses `order`/`width` | Play returns to the middle of the scale where it belongs. |
| `align-items: stretch` | The glyph buttons run a larger font than `±30`; centred, they sat 3 px proud and left `±30` **36 px** tall, under the 40 px a fingertip needs. Stretching levels all five to 41 px. |

**The word is separated by a margin, not a space.** `⏮<span class="br-ctl-word">Chapter</span>` with
`margin-left` — a text space would survive `display: none` as a stray gap, and putting the glyph in
the button's own text node keeps it clear of `applyStatic`, which overwrites `textContent` on
anything carrying `data-i18n`.

**Below the breakpoint the horizontal padding and the gap are in `px`, not `rem`, and that is the
difference between a row that survives large text and one that does not.** A phone is a fixed number
of pixels wide, so `rem` chrome grows into exactly the space bigger text needs. Measured, with `rem`
throughout, the row wrapped at **106 %** text on a 320 px screen — barely past default. Pixel chrome
spends the whole budget on words instead:

| Viewport | Wraps at | Spare at default text |
| -------- | -------- | --------------------- |
| 320 px (iPhone SE 1) | 112 % | 12 px |
| 360 px (common Android) | 138 % | 52 px |
| 375 px / 390 px | 150 % | 67 px / 82 px |
| 414 px | 175 % | 106 px |
| 430 px (Pro Max) | — | 122 px |

Vertical padding stays in `rem`, so the buttons still grow *taller* with the text.

**Wrapping is left switched on.** `flex-wrap: nowrap` would guarantee one row by letting the buttons
shrink until their labels were clipped, and a clipped control is no more visible as a fault than a
wrapped one — while being much worse to use. Past the percentages above the row becomes two usable
rows instead.

Speed lives on its **own full-width row**, not squeezed among the option controls. The old slider was
112 × 16 px, which is a hard target to hit and a harder one to drag; it is now full-width and 28 px
tall with a 22 px thumb (`.br-speed-row input[type="range"]`, styled for both `-webkit-` and `-moz-`
tracks and thumbs — a range input has no cross-browser styling without doing both).

### The contents panel

The **Contents** button toggles `#br-toc`, an in-page panel rather than a modal — it sits directly
under the controls, so glancing at where you are and jumping does not take over the screen. Each
entry shows its number, its title and how far through the book it starts; the current chapter is
highlighted with an accent bar and a tinted row, scrolled into view **within the list** when the
panel opens, and re-highlighted on every block change. Choosing one seeks and closes the panel.

**Long contents get a filter.** From `TOC_FILTER_FROM = 12` chapters the `#br-toc-filter` search box
appears above the list; it substring-matches a precomputed `data-search` (number + title, lower-cased)
and toggles `hidden` on each `<li>`, showing `#br-toc-empty` when nothing matches. Below that many
chapters a filter is just another thing to look at. The list itself is capped at `22rem` with
`overflow-y: auto` and `overscroll-behavior: contain`, so a 35-chapter book cannot push the player
off screen and scrolling to the end of the list does not start scrolling the page behind it.

Because the rows hide rather than unmount, the separator rule is
`li:not([hidden]) + li:not([hidden])` — plain `li + li` leaves a stray border above the first visible
row after filtering.

For a generated outline (`generatedOutline: true`) the heading changes to **Outline**, the button
reads "☰ Outline", and a note explains that the marks are evenly spaced and labelled with the words
they start on. **Presenting invented marks as the publisher's contents would be a lie**, and the
distinction is the whole reason `generated` is stored per row. The button hides itself when a book
has no chapters at all.

The current chapter's title is also appended to the position line, so it is visible without opening
anything.

### The page never scrolls itself

Jumping to a chapter, following the narration, opening the contents — none of them may move the
window. The listener puts the page where they want it and it stays there.

**`scrollIntoView()` is the reason this was broken**, and `{block: "nearest"}` does not fix it: the
method walks *every* scrollable ancestor up to the document, so scrolling a paragraph into view
inside `.br-text` also scrolls the document to bring `.br-text` into view. It is replaced by
`scrollWithin(box, node)`, which measures
`node.getBoundingClientRect().top - box.getBoundingClientRect().top` and assigns nothing but
`box.scrollTop`. Both `.br-text` and `.br-toc-list` are already their own scroll containers, so the
container is always the right place to scroll.

Two smaller sources of the same bug:

- **Focusing an off-screen element scrolls to it.** `openContents()` focuses the filter with
  `{ preventScroll: true }` — and **only when `(pointer: fine)` matches**. `preventScroll` suppresses
  the scroll `focus()` itself causes, but nothing stops a phone browser scrolling the document to
  keep the field clear of the software keyboard it just raised. The contents panel is exactly where
  that keyboard lands, so touch devices get no auto-focus at all.
- **iOS Safari zooms — and therefore scrolls — when a control under 16px takes focus.** A
  `@media (pointer: coarse)` rule raises `.br-toc-filter` and the voice `<select>` to `1rem`.

`openBook()` keeps a window reset, because library → reader is a change of view rather than a move
within one, but it is instant and conditional on `window.scrollY > 0`.

**Testing this needs care.** Playwright scrolls an element into view before clicking it, which
silently defeats any assertion about `window.scrollY`; the browser checks click through
`page.evaluate(el => el.click())` instead.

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

Other behaviours: speed persists in `localStorage`; progress writes are debounced 800 ms so
a burst of "+10" taps ends in one write; `pagehide` sends a `sendBeacon` so leaving mid-passage does
not lose the position; the spacebar toggles play unless focus is in a control or discussion mode is
on; clicking any sentence in the follow-along text jumps to that sentence.

### Assigning `currentTime` only starts a seek

`player.js` publishes the narration position as `fraction` — how far through the current block the
voice is — and everything that follows the narration is derived from it: the highlighted sentence,
and in reader mode the page. That makes it the one number in the app that must never be wrong, and
the media element will happily make it wrong:

**Assigning `audio.currentTime` does not move the clock, it *requests* that the clock move.** Until
the element has the bytes for the new offset, the getter keeps reporting where it was. Measured here:
a whole `timeupdate` later, `currentTime` was still `0` of a 42.4 s block, and while paused it never
arrived at all. Naively, `seekFraction()` cleared its pending value the moment it made the
assignment, so for that window `fraction` answered with the *old* position — and reader mode, which
believes it, re-derived the page from it and undid the page turn that caused the seek. Every turn
snapped straight back to the page it came from.

So the pending fraction is a **promise, not a hint**:

| | |
| --- | --- |
| `seekFraction(at)` | records `pendingFraction = at` and calls `_applyPending()` |
| `_applyPending()` | assigns `currentTime` when the duration is known — and **does not** clear the pending value |
| `_confirmPending()` | clears it, but only once `currentTime / duration >= pendingFraction` |
| `fraction` | returns the pending value while there is one, the element's clock otherwise |

`_confirmPending()` is wired to **both `seeked` and `timeupdate`**, because either can be the event
that carries the clock past the target and neither is guaranteed to fire. It deliberately tests *the
clock reaching the position*, not the seek merely having ended: a stale `seeked` left over from the
previous block, or a seek the browser clamped, would otherwise clear a promise that was never kept.
The failure mode of testing it this way is benign — a position that never arrives simply leaves the
reader on the sentence they asked for, and narration catching up clears it in passing.

Two smaller rules hold the same contract up:

- **`SEEK_NUDGE_SECONDS = 0.05`.** `currentTime` is quantised by the media engine, so a seek to
  exactly a sentence's start can read back a hair *before* it — which names the previous sentence,
  and in reader mode turns the page straight back where it came from. `_applyPending()` therefore
  lands 50 ms past the boundary, clamped to the block's end. Inaudible, and unambiguously inside.
- **`seekFraction()` must not reload `src`.** Turning a page inside a long passage goes through it,
  and going through `seek()` instead would reset `src` — dropping the buffered audio and restarting
  the download for a move of a few seconds.

### The voice dropdown remembers per language

`voiceKeyFor(lang)` returns `bookreader-voice:<lang>`, falling back to a bare `bookreader-voice` only
before a book is open. `fillVoices(voices, defaultVoice, lang)` reads that key and prefers the
remembered voice **only if the list actually contains it**; otherwise it takes the list's own
default. `applyBookVoices` passes `data.book.language`, and the dropdown's `change` handler writes
back under the same per-language key.

**One global key was a real defect, reported twice by the user as "the audio still cannot read the
Vietnamese book".** Forensics on the production audio cache — keyed `(book_id, idx, voice)`, so it is
a log of every voice ever used on every book — showed *Con Đường Hạnh Phúc* narrated by
`en-AU-NatashaNeural`, chosen earlier on an English book and carried across by the single key. Two
independent things had to be true for that to happen, and both are now closed:

1. `voices_for("vi")` offered monolingual English voices at all, so nothing rejected Natasha. Fixed
   by the `multilingual` flag above.
2. The remembered English choice was consulted for a Vietnamese book, and the multilingual voices
   *are* in a Vietnamese book's list — so even after fix 1 a remembered Andrew would still have
   beaten the book's own default.

Both stale-browser-state paths self-heal with no migration: a saved Ryan/Sonia/Natasha is no longer
in the list so it falls through to the book's default, and a saved multilingual voice sits under the
old global key, which is never read once a book is open.

Keying by language is also simply the better behaviour: "the voice I like for English" and "the voice
I like for Vietnamese" are different opinions, and one key made them fight.

### Reader mode on the client

`static/js/reader-mode.js` is a self-contained module (`readerMode`) that owns the full-screen
overlay and nothing else. `app.js` calls `readerMode.bind(el, hooks)` once and then only
`readerMode.show(...)`, `readerMode.render(...)` and `readerMode.hide()`; the module never touches
the library, the player or the network.

**Pagination is CSS multi-column, driven by two measured numbers.** `.br-rm-flow` gets a
`column-width` **and** a `column-gap` set from JavaScript in pixels — `column-width` only accepts a
length, so the obvious `column-width: 100%` in the stylesheet is invalid, is dropped silently, and
lays the whole book out as one endless column reporting "Page 1 of 1". Nothing errors.

`geometry()` returns `width` (`rmFlow.clientWidth`, one page of text and the column width) and
`stride` (`rmStage.clientWidth`, how far apart two pages are). They are **not** the same number:
`overflow: hidden` clips at the padding box, so the stage's side padding is a window onto whatever is
beside the page. Turning by one column laid them edge to edge and showed a strip of the neighbouring
column through it — sliced glyphs down both margins, running into the text being read. `column-gap` is
therefore `stride - width`, which puts every neighbour exactly one clip-width away.

Turning a page is `transform: translateX(-page × stride)` **in pixels**, not `-page × 100%`: a
percentage translate moves by the *page*, which is a gutter short of where the next column starts. The
page count is `Math.round((scrollWidth + gap) / stride)`.

**Every position in this module is a `(idx, sentence)` pair.** `render()` lays out one
`<p class="br-rm-block" data-idx>` per passage and fills it with `sentences.fill()`, so each sentence
is its own `<span class="br-s" data-s>` and the browser reports where it landed. `nodeAt(idx,
sentence)` resolves a pair to the span, falling back to the block when the passage has not been split
— which is what makes `pageOf`, `paginate`, `highlight` and `follow` sentence-accurate without any of
them knowing how a sentence is found. `firstVisible()` goes the other way, reading the pair back off
the page, and returns the sentence already in progress when a single sentence covers the whole page
on its own.

`turn()` is the one that reads oddly and must not be changed: turning a page **moves the narrator**
to the first sentence now visible. Reading is what decides where narration continues from, so without
it, turning ten pages and pressing play would restart the book ten pages back — and inside a passage
taller than a page, turning would move the eye and leave the voice behind. It sets `followed` before
seeking, so the narrator's answering callback does not re-derive the page just turned to.

`.br-rm-flow` is also capped at `max-width: 34em` and centred, so a wide screen gets an ~80-character
measure rather than a 1235 px line. The cap is in `em` of the flow's own scaled text, so it holds that
measure at every text step.

| Gesture | Implementation |
| ------- | -------------- |
| Tap right / left | `#br-rm-next` / `#br-rm-prev` — invisible `<button>`s absolutely positioned over the outer 22% of the stage. They **are** the prev/next buttons, so keyboard and pointer share one code path, and the middle 56% is inert. |
| Swipe | `pointerdown`/`pointerup` on the stage: a horizontal move of at least `SWIPE_MIN_PX` (40) whose vertical component is under `SWIPE_MAX_SLOPE` × \|dx\| (0.8), so a scroll gesture is never read as a page turn. |
| Font size | The `…` panel at top-left steps through `FONT_STEPS` `[0.95, 1.05, 1.15, 1.3, 1.5, 1.75, 2.0]`, written to `--br-rm-scale` and persisted in `localStorage` under `bookreader-fontstep`. Each step re-paginates from the **sentence** being narrated, because a change of size makes the page index meaningless while the sentence still means something. |
| Play / pause | `#br-rm-play` in the top bar, calling the same `narrator.toggle()` as the transport's Play. Both buttons are written by one `renderPlayState(playing)`, and its `aria-label` (`rm.play` / `rm.pause`) is rewritten with its ▶ / ❚❚ glyph. |
| Exit | The ✕ at top-right, `Escape`, or `hide()`. |

**Arrow keys belong to whichever view is open.** The document-level keydown handler in `app.js`
tests `readerMode.open` — the module's own flag, **not the overlay's** `hidden` attribute — because
the attribute is a rendering detail the module is free to change and a handler that reads it is
coupled to markup it does not own. Within reader mode, the paging keys return early whenever
`#br-rm-top` contains the focus, so Space on the play button plays and an arrow on the size slider
resizes; `Escape` is tested before that guard and always leaves.

`document.body.classList.toggle("br-rm-lock")` sets `overflow: hidden` while the overlay is up, and
is removed on every exit path.

### The interface language control

The `EN | VI` toggle is rendered in the page's `{% block auth_chrome %}` override, so it sits in the
same fixed top-right cluster as the sign-in pill rather than in a second floating box that would
overlap it. Both live in one flex row.

`switchUiLang(lang)` is a **redraw, not a reload**: it re-runs `applyStatic()` over the template's
`data-i18n*` attributes and then re-renders everything that was generated in the old language — the
library, the notes, and, if a book is open, the contents, the text, the position line, the
visibility control, the status label and both play buttons. A reload would have been three lines
shorter and would have thrown away the open book, the scroll position and the player state.

### Sharing popup and deep links

Each library card positions a Share button in its title area without nesting buttons; the reader
header carries the same action beside the open title. It fetches `GET /books/<id>/share` only when
opened. The fixed overlay centers the popup, dims and blurs everything behind it, accounts for safe
areas, locks body scrolling, and closes on its close button, backdrop click, or `Escape`. Focus moves
into the popup, `Tab`/`Shift+Tab` remain inside it, and close restores the triggering control.

Copy prefers `navigator.clipboard.writeText`; an off-screen textarea plus `execCommand("copy")`
supports older/insecure contexts. If both fail, the visible 16px URL input is focused and selected so
manual copying remains possible.

Opening a book writes `?book=<id>` with `history.replaceState`; returning to the library removes it.
Startup reads that parameter after configuration and the library are ready, then opens the same book.
This keeps the QR/link destination canonical without forcing a page reload or leaving stale history
entries.

### The text pane is short by design

`.br-text` is capped at `max-height: 13rem` with a fade at the bottom and a **Reader mode** button
beneath it. Before reader mode existed the pane was the only way to read, so it was long; now it is
a preview of where the narration is, and the long-form reading happens full screen.

It keeps **both** cues and they answer different questions. `.br-block.is-current` stays on the
passage, because the passage is what a click jumps to and what the position readout counts;
`.br-s.is-current` lights the sentence inside it, because that is what is being said right now. The
**sentence** is what `scrollWithin` targets — a passage taller than the pane scrolls once when it
starts and then sits still while the voice reads off the bottom of it, which is the same fault reader
mode had with pages.

`renderText()` fills each paragraph with `sentences.fill()`, so a click anywhere in it seeks to the
start of the passage while the tick loop moves the wash sentence by sentence. Repainting is gated on
`state.painted` (`"idx.sentence"`) rather than on the sentence alone: the player ticks several times a
second, and comparing only the sentence number would miss a jump to the same sentence index of a
different passage.

### Discussion mode on the client

`startStreamCapture()` opens the microphone with `echoCancellation`, `noiseSuppression` and
`autoGainControl` on — the reply is coming out of the same device's speakers, and without echo
cancellation the model hears itself and answers its own questions. It resamples to 24 kHz mono PCM16
in an `AudioWorklet` and hands over `FRAME = 2048`-sample frames — about 85 ms each — which go
straight down the socket as binary. There is no client-side segmentation at all: Azure's VAD decides
where a turn ends, so the browser no longer has to guess. (`capture.js`, which did that guessing,
was deleted.)

`PcmPlayer` schedules incoming PCM into a shared `AudioContext`, keeping a running "next start time"
so consecutive chunks butt up against each other with no gap and no drift. `flush()` stops every
scheduled source and resets that clock — that is barge-in, and it must be immediate.

Two orderings are load-bearing and easy to break:

| Order | Why |
| ----- | --- |
| **Capture starts before the socket** | Its `AudioContext` is created inside the click handler, so it inherits the user gesture. Create it later and playback is blocked by the autoplay policy — the conversation looks connected and is silent. |
| **`capture.stop()` runs last in teardown** | It closes the `AudioContext` the `PcmPlayer` schedules into. Stopping it first makes teardown throw and leaves the socket open. |

`decodePcm` drops a stray odd byte rather than letting `new Int16Array` throw, because one malformed
frame must not kill the reply. A live meter reflects microphone level so it is obvious the session is
hearing something, and the state line tracks listening / thinking / speaking.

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
  back to `AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT` and preferring whichever wins. Discussion wants
  a conversational model, not a translation-specialised one — this is the opposite priority to the
  Translator apps, deliberately. Do not remove the fallback.
- **Both paths run on `realtime_pool`**, so that ordering is walked across a *primary and a backup
  resource* rather than one endpoint: `realtime.pool().attempts()` yields (resource, deployment)
  pairs, a failure is skipped for 60 s, and the cooldown expiring is the fail-back. `discuss()`
  returns the answering `resource` and `/config` reports `discussionResources`, because a silent
  fallback is how a dead primary goes unnoticed. This matters here and now: the primary resource's
  subscription is disabled, so discussion is served entirely by the backup.
- A session needs `turn_detection: null` when turns are committed manually, PCM at 24 kHz mono, and
  `output_modalities` of `["audio"]` or `["text"]`.
- For streaming, `turn_detection` is `server_vad` with `interrupt_response: true` and
  `create_response: true` instead. Confirmed event names, matched here by equality because they were
  verified against this API version: `input_audio_buffer.speech_started` / `.speech_stopped`,
  `conversation.item.input_audio_transcription.completed`, `response.output_audio.delta`,
  `response.output_audio_transcript.delta` / `.done`, `response.done`.
- **`register_stream()` must pass an explicit `endpoint`.** flask-sock names the route after the
  decorated function, so a second app registering a socket the same way collides and Flask refuses to
  start. The path is used as the endpoint name: `path.strip("/").replace("/", "_")`.
- Budget 2–4 s per one-shot call. That is why the App Service startup command runs threaded workers —
  and a streaming session holds its thread for as long as the conversation lasts.

---

## Known gaps

- **Only English and Vietnamese are detected.** `language.SUPPORTED` is `("en", "vi")`. A French,
  Spanish or Japanese book stays unlabelled and narrates with the multilingual English voices — which
  works, but is not a native voice. Adding a language is a stopword table plus a voice entry; the
  detector is already script-aware.
- **There is no manual language override for a book.** Detection over book-length text measured
  reliable, and the voice picker still offers everything sensible for the book, so a wrong answer is
  correctable one voice at a time rather than once and for all. A `language` field on the visibility
  control would fix it properly.
- **A bilingual book gets one label.** The whole book is narrated in whichever language dominates the
  sample; there is no per-block detection, so a Vietnamese book quoting a page of English has that page
  read by a Vietnamese voice.
- **The interface is bilingual; the *books* are not translated.** `EN|VI` changes the chrome only.
- **The two dictionaries in `i18n.js` have to be kept in step by hand.** `t()` falls back to English,
  so a key added to only one table degrades silently. The test suite compares all keys across both
  languages for exactly this reason — but it lives in the session's files, not in CI.
- **The sentence highlight is an estimate, not a measurement.** It is right for **92%** of the audio
  (worst passage 82%), against 41% for lighting the whole paragraph — but a sentence whose words are
  slow, or one that follows a long pause, drifts. Fixing it properly means real word boundaries, which
  means the Speech **SDK** rather than the REST endpoint: a binary dependency on a Python 3.14 App
  Service, a column to carry the boundaries, an API change to serve them, and re-synthesising every
  cached block. The two renderings are not even reproducible (SDK vs REST differed by 1.08 s on 30 s),
  so the timings would have to come from the same render that is served.
- **Sentence splitting is rules and an abbreviation list, not a parser.** `ABBREVIATIONS` covers the
  common English titles and the Vietnamese `tp/gs/pgs/ts/…`; anything else ending in `.` before a
  capital splits early. The damage is bounded — a highlight one clause short — and the alternative is
  a sentence tokeniser in the browser.
- **Reader mode has no bookmark of its own.** It shares the narrator's block index, which is the
  correct default, but page-level position within a long block is lost on close.
- **Reader mode paginates the loaded window, not the book.** Paging past the end of the window steps
  the narrator, which refetches and re-paginates; the page number therefore restarts within the new
  window rather than counting through the whole book. "Page 3 of 11" means "of the passages currently
  loaded".
- **Progress bars are keyed on the browser, not the account.** `listenerId` lives in
  `localStorage`, so signing in on a second device shows an empty-looking library until you read
  there — even though it is the same account. This matches what the reader already does (it restores
  your position per listener, not per person) and keeping them consistent was the point; fixing it
  properly means keying `bookreader_progress` on the email as well, and deciding what happens when
  the same person is at two different points in one book.
- **No delete.** Removing a book still means deleting rows directly — from six tables,
  `bookreader_chapters` included. Now that books have owners, an owner-scoped delete endpoint is
  finally expressible; it just has not been written.
- **Ownership is keyed on an email address.** If a Workspace address were reassigned to a different
  person, that person would inherit the books. Storing the Google `sub` alongside it would fix that,
  at the cost of a column nothing reads today.
- **Nothing transfers ownership.** A book uploaded to the wrong account, or one adopted by
  `BOOKREADER_LEGACY_OWNER` that should have gone elsewhere, can only be moved with a direct
  `UPDATE`.
- **Books uploaded while sign-in was unconfigured are ownerless and therefore private forever.**
  With sign-in later switched on, nobody can open or publish them — `set_visibility` requires an
  owner. They are only reachable by a direct `UPDATE`, and the one-time adoption deliberately will
  not sweep them up (that is exactly the case it is designed *not* to re-run against).
- **A published book stays readable by anyone holding its id for as long as it is public.** Making
  it private again closes that off immediately, including for warmed narration cache entries, but
  there is no share-link revocation beyond visibility itself.
- **Chapter marks are only as precise as the source.** EPUB is exact (one spine document per
  chapter); DOCX depends on paragraph heading styles; PDF resolves to a *page*, so a chapter starting
  mid-page begins slightly early; DOC and plain text depend on recognisable heading text.
- **Legacy `.doc` means Word 97–2003 with a CLX piece table.** Word 6/95 binaries and third-party OLE
  documents that merely use the extension are rejected with `422`; converting them to DOCX is the
  supported path.
- **PDF outline extraction has not been exercised against a real bookmarked PDF**, only against
  reasoned unit cases. The failure mode is benign — the bare `except` yields no chapters and the book
  falls back to a generated outline — but it is untested ground.
- **Chapters are fixed at upload.** Re-uploading is the only way to pick up better extraction, and it
  creates a second book rather than updating the first. The one exception is recovery: a book with
  *no* chapters is re-scanned on every open until it has some.
- **Recovered titles over-read.** With no marker between a flattened heading and the first sentence,
  `_recovered_title()` guesses where to stop and usually keeps a word too many —
  `"The Madness Years China"`. Recognisable, not exact.
- **Recovery only understands numbered chapters.** A book whose chapters are named but unnumbered, or
  numbered in words ("Chapter Twelve"), yields nothing and keeps the generated outline.
- **A discussion session pins the excerpt at `start`.** That is only correct because narration is
  paused throughout; if narration and discussion were ever allowed to run together, the spoiler
  boundary would go stale.
- **Scanned PDFs are rejected, not OCR'd.** They return `422`. Azure AI Vision could read them, but
  that is a different service and a different cost profile.
- **`MAX_BOOK_CHARS` silently truncates** at four million characters rather than warning.
- **The audio cache is global, not per book.** A large book can evict a small one's blocks; the only
  cost is re-synthesis.
- **Discussion history is unbounded in the database**, though only the last `HISTORY_TURNS = 12` are
  replayed into the model.
- **The follow-along text is not scrubbed within a block** — seeking is block-granular, so "back ten
  seconds" is not available, only "back one passage".


---

## Speech runs on a pool (primary + backup)

Narration (`POST …/narrate`) is served by **`tts.py` (server-side synthesis, cached in Postgres)**, which holds no key of its own: it is a thin wrapper over the
platform pool in **`webapp/speech_pool.py`**. That pool holds two interchangeable Azure AI Speech
resources and moves between them by itself.

| Role | Resource | Region | Subscription |
| ---- | -------- | ------ | ------------ |
| primary | `PhuAzureSpeech` (`AI-Hub`) | `centralus` | MSFT Employee 150 with limit |
| backup | `SpeechCentralUS` (`AI_150NoLimit`) | `centralus` | 150 credit with pay, no limit |

**This is a repair, not a precaution.** The primary's subscription is disabled, so its `issueToken`
answers **401** — measured, not assumed. Before the pool existed this app read `AZURE_SPEECH_KEY`
directly and had therefore lost narration, in production, with nothing anywhere reporting it. Six apps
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

`/bookreader/config` → `narrationResources` publishes one row per resource: `name`, `role`, `region`, `healthy`, `cooldownSeconds`,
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
