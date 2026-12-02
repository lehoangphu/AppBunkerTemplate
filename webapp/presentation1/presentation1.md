# Presentation1 — rebuild specification

## Purpose and presentation

Presentation1 is a private HTML presentation stage at `/presentation1/`, owned by
the configured app owner. It presents the supplied “What can $150 build?” Azure talk as
29 consecutively numbered slides. Each progressive reveal has its own slide number, consistent
across the stage, presenter notes, and deck editor. It can record a rehearsal, replay the recorded
visual changes with the original audio, and follow learned spoken cues during a live run.

`content.py` contains the adapted narration, opening cues, layout metadata, fact notes and official
source links. `supplied-script.md` preserves the owner's original script. GPT-Live is a voice model
billed by session time. Hosting estimates are illustrative; check current prices, quotas and
regional availability. GitHub's account and BYOK requirements are linked from presenter notes.
The app does not provision cloud resources.

Slide 2 presents a three-topic agenda after the $150 credit hook on slide 1: turning the credit
into intelligence, the basic architecture of intelligent apps, and what becomes possible. The `agenda`
visual turns each nonempty line of editable slide text into a numbered card, with three columns on
wide stages and a stack on phones. Presenter notes and the spoken opening cue match the agenda.
The three cards also introduce the matching slide accents:

1. **Mint — Part 1: The setup to turn $150 into intelligence.** Credit activation,
   model/harness/Azure pipeline, provider setup, CLI terminal and the setup wrap-up.
2. **Blue — Part 2: The basic architecture of intelligent apps.** Shared architecture, seven
   provisioning prompts and independent sub-app folders.
3. **Amber — Part 3: The possibilities are endless.** Family learning/drone/prank apps, stock and
   BookReader examples, Master Builder, future possibilities and the call to action.

Slide 3, **Step 0: Activate $150 Azure Credit**, shows the public Microsoft Learn URL in a full-width
button directly beneath the four cards. It opens the activation instructions in a new tab, and
the URL wraps on narrow screens.
Four cards summarize the monthly billing period and no rollover,
the default spending limit and suspension, optional paid usage, and the individual dev/test-only
terms (no production at any cost). The `activation` visual uses one editable `Label: Text` line
per card. The cards use a full-width grid without artwork scaling, and the link retains a
full-size tap target. Longer edited content can scroll within the stage.

Slide 5, **Part 1 / Step 1**, carries the MODEL card from the setup overview to the far left.
It names `gpt-6-luna` as the presenter's cost-performance pick and Central US (`centralus`) as the
region used. The locally served screenshot shows the original, uncropped frame of an earlier
`gpt-5.6-luna` deployment without masking or stretching. The former token-math slide is not in
the supplied deck, but remains supported in older custom decks and recorded rehearsals.

Slide 6, **Part 1 / Step 2**, replaces the on-stage narrative block with the harness diagram at
the top left, an editable comparison with Codex and Claude for private LLM endpoints, and the
original GitHub Copilot app Model providers screenshot. The screenshot spans the width below a
shared diagram-and-text row when the stage has room, sits beside them on short, wide stages, and
stacks below them on phones. It is never cropped. Step 3, connecting the agent to Azure, is now
slide 7, followed by the setup wrap-up. The removed follow-on reveals remain readable in older decks.

Every reveal inherits its scene's optional numeric `topic` (1–3). Matching labels, borders and
background tints carry the color through the deck; written part numbers do not rely on color
alone. Opening states stay neutral. Topic metadata survives editor, import/export and rehearsal
round trips without affecting the spoken-cue fingerprint; decks without it keep their styling.
The architecture shrinks to half width beside the prompt playbook and highlights the relevant
resource. Stock curves are illustrative, not market data.
The stage uses app-owned artwork, local screenshots, and a lightweight canvas atmosphere; no remote image assets.
Progressive reveals, word-level transitions and the architecture FLIP animation respect reduced motion.
Canvas pauses when hidden and is capped at 25fps. Artwork scales into the available stage instead
of cropping or forcing mobile scrolling.

The navy, mint and cream stage follows BookReader's phone UX: one `100dvh` viewport, safe areas,
no document scroll leaks, >=44px controls and 16px inputs. Navigation and session controls share
one footer flow, becoming a compact landscape rail. Notes, editor and rehearsal dialogs have
bounded internal scrolling. Default outer account/footer chrome is suppressed; account and privacy
links are inside the editor. Existing editable presentation-screen/microphone icon and all favicon,
Apple touch and installable PWA variants remain under `static/icons/`.

## Files and routes

- `__init__.py`: blueprint, `GET /presentation1[/]` HTML/bootstrap and `GET /presentation1/config`.
- `content.py`, `supplied-script.md`: authored talk, corrections and original source.
- `deck.py`: validation, legacy demo migration source and incremental prepared/learned cue Tracker.
- `learning.py`: deck fingerprint and learned-profile validation.
- `live.py`: app-owned Azure GPT-Live connector and prepared-script instructions.
- `stream.py`: `WS /presentation1/stream`, revisions, silence gate, rehearsal mode and teardown.
- `templates/presentation1/index.html`: stage, presenter notes, deck editor and rehearsal dialogs.
- `static/js/presentation1.js`: navigation, modes, socket, editor and rehearsal orchestration.
- `visuals.js`: authored scenes, progressive states, artwork fitting and atmosphere.
- `learning.js`: profile construction, matching fingerprint and recorded-time positioning.
- `rehearsal.js`: single-container MediaRecorder, pause/resume, markers and bounded finalization.
- `rehearsal-store.js`: scoped IndexedDB metadata/chunk checkpoint storage.
- `stream-capture.js`, `pcm-worklet.js`, `pcm-player.js`: 24kHz mono PCM16 capture, resampling,
  echo cancellation/noise suppression, no microphone loop and flushable streamed playback.
- `test/`: Python tracking/protocol/profile tests plus isolated actual-page/socket browser suites.

## Presenter workflow and authority

1. The supplied deck opens without requesting a microphone. The untouched four-slide legacy demo
   migrates automatically. A save that exactly matches the pre-Step 0 supplied deck and has no saved
   cue profile upgrades to the current deck, keeping the open slide or moving to the next one if
   the open reveal was removed. Custom decks, explicitly reopened decks and saved cue
   profiles remain intact. Recorded takes retain their
   original deck for replay. Script & captions → Edit deck
   edits plain text or imports/exports versioned JSON. Optional layout metadata survives round trips.
   Changes apply with Use this deck. Text is assigned via `textContent`, never executable user HTML.
2. Rehearse → Record new rehearsal requests the microphone, starts at the first visual, and selects
   Manual. Read the narration and press Next/Right at each desired slide or reveal change. The
   same stream supplies MediaRecorder and GPT-Live captions. No Copilot speech or automatic slide
   changes are permitted during rehearsal, even after “Hey Copilot”. Rehearsal can record locally
   without configured voice services; caption failures do not stop audio recording.
3. Mic off/on or Pause/Resume recording pauses both capture and the recording clock. Manual visual
   changes during a pause are captured at the paused timestamp without learning stale spoken words.
   Finish rehearsal finalizes available audio, releases microphone/socket and opens review. No
   automatic advancement from recording to presenting occurs. Finalization is bounded to 8 seconds;
   missing stop callbacks retain available audio and mark the take incomplete instead of hanging.
4. Watch rehearsal with slides closes the review sheet for unobscured playback. Review plays the original recorded audio and replays captured visual positions, including reveals,
   backtracking and seeks. A mismatched current deck permits audio-only playback; Restore this
   rehearsal's deck explicitly restores the snapshot. Download audio preserves original bytes.
   Reload restores saved takes without requesting microphone access. Review or adjust spoken cues
   edits the recorded transition phrases before activating them.
5. Use learned cues for live builds a deck-bound profile and enables its toggle. Choose Auto and
   Start presenting for the live run. Learned spoken phrases control trained transitions; prepared
   script cues remain the fallback for untrained parts. This is speech-following, not timer-based
   playback. Pauses do not advance slides. A learned phrase replaces the prepared cue for that
   target so the prepared cue cannot turn it earlier. Editing the script invalidates its fingerprint.
6. Manual immediately disables automatic changes. Clicking arrows or keyboard Left/Right,
   PageUp/PageDown/Space also selects Manual. Auto explicitly resumes from the current position.
   Inputs and open dialogs retain keyboard behavior. Revision-tagged events reject stale actions.
7. Live presenting remains silent until the server detects “Hey Copilot”, allowing punctuation and
   split Co/pilot transcript deltas. Bare “Copilot” does not activate it. Tracking pauses for Q&A.
   Independent server/browser audio gates drop unsolicited output and flush pending speech on
   Stop, mic pause, mode change or Back to silent listening. Each answer window is at most 45s,
   closing after 2.2s without non-silent output once speaking starts. This is an idle heuristic;
   GPT-Live has no output-audio-done event. Answer text appears in presenter notes.
8. Stop releases tracks, worklet/context, socket, player and wake lock. Cancel start releases a late
   microphone permission grant, including stalled context/worklet setup. Hiding the page pauses a
   rehearsal and disconnects captions, or stops a live presentation. Resume is explicit; a supported
   screen wake lock is requested while active. Keep the page foreground during presenting.

## Learning, recording and persistence

A marker stores elapsed milliseconds, source/target state and the latest ten caption words. A cue
needs 4–20 words, at least two distinct words longer than three characters, no “Hey Copilot”, and a
unique sequential forward target/anchor. Backtracking markers remain useful for replay but do not
create ambiguous live transitions. Invalid cues fall back to prepared alignment. `Tracker` checks
only the next state and never skips or goes backward automatically. Prepared matching uses a
>=3-word opening cue or ordered >=7-word script run with >=3 distinctive words, within the first
14 starting words of the first 45 script words. There is no arbitrary semantic paraphrase promise.

Python and browser compute SHA256 over the same canonical title/body/script/cue/group/part rows.
A profile contains version, deckKey, takeId, date and at most 40 index/anchor pairs. Server validation
rejects stale hashes, booleans, out-of-range targets and malformed/repeated/short anchors. No model
output is executable navigation code. Anyone heard by the microphone may influence captions or
activate live Copilot; voice-identity enrollment/verification is not implemented.

Deck/position/mode/profile persist in browser localStorage, scoped by an opaque account/session
hash. IndexedDB `presentation1-private-rehearsals` stores per-scope metadata and numbered audio
chunks (WebM/Opus preferred, MP4 fallback). A take has a deck snapshot, markers, bounded transcript,
elapsed duration, MIME and complete/incomplete status. Chunks checkpoint about every second;
metadata checkpoints on markers and pause/finish. This is one continuous recording container, not
concatenated independent audio files. Storage operations are serialized with a six-second timeout
and circuit breaker. Quota/blocked storage warns and preserves in-memory audio/download without
blocking controls. A partial interrupted take can be recovered, but abrupt browser/device loss can
lose uncheckpointed audio and incomplete containers may have limited playback. Download important
recordings before clearing browser data. Limit: five takes in the UI and one hour per recording.
Deletion is explicit; no automatic deletion of prior takes. Audio downloads and deck/cue JSON
backups are separate. A JSON profile imported on another device can be enabled in Rehearse.

No app database or server recording persistence is introduced. The presentation/rehearsal is not
published or uploaded as a file. Microphone audio and script go to configured GPT-Live while
connected for captions/Q&A. Raw audio backup stays in this browser. Future SQL tables must use
the `presentation1_` prefix. This is not cloud synchronization or speaker verification.

## Transport and limits

Reuse `AZURE_OPENAI_GPT_LIVE_ENDPOINT`, `AZURE_OPENAI_GPT_LIVE_KEY` and optional
`AZURE_OPENAI_GPT_LIVE_DEPLOYMENT` (default `gpt-live-1`), with no new credentials/dependencies.
Connect to `/openai/v1/live/sessions`, authenticate server-side using api-key, and send session.start
with PCM24kHz, Marin and client delegation. Connection timeout10s and session.started timeout15s.
Never use the old realtime model URL. Current mode/slide goes through factual thinking updates;
there are no external tools, and delegation receives a truthful no-tools response only during Q&A.

The first socket text frame within8s and <=120KB contains `{csrf,deck,index,manual,rehearsal,profile}`.
Require signed-session CSRF and same-origin Origin before opening the paid model. Keys/tokens are
never URL parameters. Binary frames are even-length mono PCM16 <=48000bytes. Controls carry type
and revision: mode(manual,index), mic(enabled), quiet, ping, stop. Events include ready(learnedCues,
rehearsal), caption(delta,startMs,endMs), slide(index,reason,revision), answer(enabled,revision),
gated audio(b64,revision), answer_caption(delta,revision) and sanitized error. Client applies slides
only when connected, unmuted, Auto, outside recording/Q&A, revision matches and index is next.

Limits: 1–40 states; title120/body2500/script5000/cue180 characters, total24000 text characters;
JSON imports120KB. Metadata has bounded strings and validated visual enum/part integers. Server
matching window4000chars, browser caption5000 and rehearsal transcript50000. Startup30s; send
backlog240KB; output lead3s; connection1hour or35s without browser traffic; heartbeat10s.
Provider failure retains manual controls and ongoing local rehearsal. Missing configuration disables
live Start only. Failed local deck storage retains in-memory content with a leave warning/backup.

## Verification and shipping

Run Python unittest discovery in `webapp/presentation1/test`, syntax checks of every app JS module,
app icon validation, WSGI import with dotenv/inline workers disabled, workflow parse and git diff check.
`test/ux.cjs` covers baseline transport/security/navigation/editor/startup failures in Chromium and
WebKit at375/390/430px, landscape844×390 and desktop. `test/gallery.cjs` covers all 29 authored
states at those sizes, recording/pause/reload/exact-byte download, visual replay, learned-profile
server acceptance/authority, manual override, invalidation, quota failure and missing-stop recovery.
Both launch isolated Flask/socket fixtures; gallery uses port8091 and the authored deck. CI runs
both suites after BookReader using its installed Node Playwright runtime. Browser/provider audio in
these deterministic suites is fictional. Separately test actual MediaRecorder/worklet/playback with
synthetic speech through real Azure GPT-Live locally and again after deployment. Physical iPhone
microphone/speaker behavior remains a hardware check. Update the configured machine-wide docs
mirror and ship through the synchronous repository shipping helper, verifying the canonical live URL.


## Fluid slide transitions — November 2026

Every slide and reveal defaults to **Scatter & gather**: unmatched outgoing words scatter off the
viewport and unmatched incoming words fly in from varied directions. This includes headings, section
labels, counters, and text inside artwork such as agenda cards, terminal commands and SVG diagrams.
Shared words travel between layouts while the card surfaces and graphics crossfade. The architecture
still morphs from its large overview to the smaller playbook layout. Primary controls, app identity,
and decorative footer stay stable. No new service or image dependency is introduced.

Presenter notes → Slide animations offers Scatter & gather, Soft cascade (gentle staggered vertical
motion), Cinematic glide (directional horizontal motion), Simple dissolve and No animation. The
choice persists as the scoped localStorage `animation` preference and applies to all parts without
an explicit override. Edit deck → Animation for this slide part sets optional `transition` metadata;
removing it restores the presentation default. Overrides survive validated JSON import/export,
server deck validation and rehearsal snapshots. Transition-only edits do not invalidate the spoken
cue fingerprint, since they do not change narration or reveal order. A global preference stays on
this browser; per-part overrides travel with the deck.

`static/js/transitions.js` snapshots visible words using DOM Ranges before updating the canonical
slide. Its aria-hidden/inert, pointer-transparent overlay is clipped to the app viewport; plain text
remains intact for accessibility, selection, notes and speech alignment. Visual copies remap SVG
IDs/references and freeze their internal animation. The artwork snapshots use the fitted HTML and SVG
text geometry, excluding unrevealed and offscreen labels. A bounded 160-word budget falls back to whole
text blocks for large custom paragraphs or leaves oversized labels in the artwork crossfade. Only the
glyphs represented in the overlay are masked in the artwork, so backgrounds and diagrams remain visible
while words fly. Canonical content changes immediately, so input and voice navigation never wait on
animation. Same-slide session/caption repaints do not restart a transition. Rapid navigation, stage
scroll, resize, page hide, and reduced-motion changes cancel the prior overlay and restore visible text.
Reduced motion and No animation bypass movement and crossfades completely. No timers control slide order.

`test/transitions.cjs` uses real WAAPI and word geometry in Chromium and WebKit at 375/430px,
landscape 844×390 and desktop 1440×900. It verifies artwork words across all 29 slides, fitted agenda
colors and positions, SVG and progressive labels, alternate presets, pointer/accessibility isolation,
document bounds, cleanup under rapid reversal, reduced-motion changes, preference reload and per-part
override/import behavior. CI runs it after the existing baseline and gallery suites. Unit tests
validate metadata and unchanged cue fingerprints. Physical phone performance remains a hardware check.


### Slower easing and shared-word choreography

Movement now uses symmetric `cubic-bezier(.45,0,.55,1)` easing, accelerating gently from rest and
slowing into the destination. Unmatched Scatter & gather words enter over 1400ms (plus a small
stagger) and exit over 1100ms; Cascade, Glide and Dissolve are slower too. Visuals fade out over 850ms
and fade in over 1300ms after a 180ms lead-in. The architecture morph takes 1500ms. Cleanup derives
from the actual longest animation rather than an old fixed timeout, and cancels immediately on
rapid navigation, resize, page hide or a reduced-motion change. Navigation never waits for motion.

`static/js/word-matching.js` plans one-to-one matches across the visible text snapshots. Matching
normalizes Unicode width, case, curly apostrophes and surrounding punctuation; punctuation-only
symbols and oversized paragraph fallbacks are not paired. When duplicates compete for a single
match, a focal artwork label takes priority in either direction. The large `$150` in the opening
orb travels to the first agenda card instead of being replaced by the heading's copy.
Otherwise, an unchanged word with no alternate destination keeps its short return loop, even when
a surplus old copy exists. Other words maximize matches to different positions using augmenting
paths, preferring nearby eligible destinations. Thus repeated copies
of a word at unchanged positions can swap instead of being assigned to themselves. A destination
and source can each be used only once; unmatched words keep the selected preset's exit/entry.

In the movement presets, paired words remain fully visible and move directly from the old bounds
to the new bounds over 1500ms, including size, weight and color changes. If the only remaining match
is within 2px of its old position, it makes a small 30–50px excursion and returns; both halves ease
into and out of rest. Simple dissolve retains its fade-only behavior, while No animation and the
system reduced-motion setting continue to bypass the effect. Rehearsal cues and persistence do
not change.

`test/word-matching.cjs` covers normalization, repeated-word swaps, stationary matches, unequal
counts, focal-copy priority, maximum moved matching, unique sources/destinations and a 160-word
dense group. The real browser motion suite also verifies the orb-to-agenda path in both directions,
slower timing/easing, visible reused words, duplicate swaps and same-position return loops in Chromium
and WebKit. Run it against a live origin using `P1_TRANSITION_BASE_URL=https://appbunker.org`
(the test appends the app route).


Recording-button stability: frequent audio/checkpoint/status refreshes update the Pause/Resume
button's text only when its actual label changes. Replacing an unchanged text node during a
pointer press can suppress WebKit's click. The gallery keeps the recording page foreground,
checks actual Paused/Recording state, and holds each pause/resume press for 120ms across the
fixture's 80ms checkpoint refresh to cover this case. Test failures include visibility/status details.


## Fresh slides on refresh — November 29, 2026

The shared shell versions rendered static asset URLs by file content and revalidates HTML and
assets on refresh. Presentation1 adds a content-versioned import map for its complete ES module
graph, including transitive imports. The platform worker checks the network first, even for
opted-in boot assets; Cache Storage is an offline fallback, not an online stale-first response.
Worker updates do not automatically reload an active presentation or recording.

Presentation1 distinguishes the supplied deck from personal changes. Known historical supplied
decks are identified by SHA-256 over sanitized, sorted-key JSON (`default-deck-versions.json`).
On refresh, an unmodified old supplied deck upgrades to the currently deployed deck, preserving
manual mode, animation choice, and the nearest surviving slide/reveal. Its old complete snapshot
and learned cues are backed up under the account-scoped `:previous-default` localStorage key;
learned cues are disabled for the changed deck. Rehearsal audio and takes in IndexedDB remain
untouched. Custom or unrecognized decks are retained. New saves record deck origin and the
supplied deck fingerprint so future supplied-deck changes also upgrade without accumulating
historical snapshots. Explicitly loading/importing a personal deck remains under user control.

Verification: backend freshness-header checks; Chromium and WebKit warm-cache refresh tests;
Chromium offline asset fallback; supplied-deck upgrade and custom-deck preservation; 375, 390,
and 430 pixel phone widths; full authored-slide and rehearsal regression checks. Physical iPhone
Safari behavior is not directly tested on this Windows host.

Slide 9 shows GitHub connecting to WebApp inside App Server. WebApp connects to Database inside Database Server and to Foundry, Azure Speech, and ACS. The infrastructure playbook reuses the diagram and highlights the service for each step.

Connection pulses move toward their arrowheads. Reduced-motion viewers see static arrows.

Slide 10 opens with an empty portrait terminal and dimmed architecture. Its five prompt advances light GitHub, WebApp, Database, Foundry, and Azure Speech plus ACS in order. Connections animate once both endpoints are enabled. The diagram and terminal reset when stepping back to the opening.

The former slide 10 introduction is folded into the terminal scene. Its six states share one slide number and use no word transition. Forward reveals type the prompt before lighting the new resources. Backward navigation and Reduce Motion show the complete selected prompt immediately.


## Slide 10 laptop and synchronized hands — November 29, 2026

The playbook presenter is one local SVG illustration with a side-on open laptop facing the presenter,
a keyboard, desk, and two independent hands. Its feet and chair stay grounded; fingertips rest
on the keyboard rather than moving through empty space. Each new visible batch of prompt
characters triggers an alternating hand press and short click marks that lift away from the keyboard, throttled to a readable
70 ms cadence. There is no free-running arm animation. Both hands and highlights return to rest
when text finishes, when navigating backward, or when leaving the playbook. Reduced-motion
mode shows completed text and resting hands without typing gestures.

The station reserves space for the illustration below the terminal. Portrait phone widths keep
the laptop legible; short landscape windows use a smaller workstation to avoid terminal overlap.
`test/typing.cjs` exercises Chromium and WebKit at 375/390/430 px, 844×390 landscape, and
1440×900 desktop: laptop bounds and separation, both hands moving during text reveal, rest after
completion/back navigation, reduced-motion behavior, and no document overflow.


## Rehearsal transcript versions

**Edit transcript** lets you correct the captions for a saved rehearsal. The editor keeps
text in segments around recorded slide actions. Save stores the corrections on the
current device and preserves the original capture. Organize with AI reads the edited
segments. Existing organized cue rows remain editable separately.

The slide navigation keeps three buttons. More opens Script & captions and View transcript.
Each saved device-local rehearsal exposes its original captions and recorded slide actions.
New recordings keep caption offsets at slide clicks. Organize with AI sends the rehearsal text
to the configured Luna deployment on request, with no audio or account identifiers in the input.
Older takes use recorded cue phrases for slide boundaries when offsets are unavailable.

The organized rows can be edited and reordered with drag handles or move buttons. A single active
version can drive Auto when its deck matches. Auto listens for the editable cue phrases in row
order and makes the recorded slide jump after the preceding talking points match. Rehearsal audio
plays in its original order. The active version schedules its edited slide actions at the recorded
times of their preceding talking points. Versions and activation are stored per account on the
current browser. Deleting a rehearsal removes its transcript edits and active selection.


## Slide 11: How I use a single WebApp to build my own Collection of Apps

This slide reuses slide 10’s terminal, side-view laptop and synchronized keystrokes, with the
completed infrastructure diagram alongside. The prompt describes a portfolio of smaller apps,
one folder per app, table prefixes in a shared database, and documenting Foundry LLMs, Azure
Speech and ACS in AGENTS.md. The terminal has more room for this longer prompt. Slide 10 and
its existing prompt reveals stay together, and the following slides are renumbered.

## Slide 12: Cost Control

Cost Control follows slide 11 and starts with slide 10's completed architecture diagram, terminal
and laptop presenter. The terminal types one cumulative three-line prompt. Finishing the first
line reveals **$12** above WebApp. Finishing the second reveals **$20** above Database.
The final line says total monthly cost is less than $50 and both amounts stay visible. Backward
navigation and Reduce Motion show the finished slide immediately. These are presentation estimates.

## Live App Bunker demo

The “One App Bunker. Many little apps.” slide uses a live same-origin frame inside
an iPhone 18 Pro Max-style bezel. Four buttons switch between the launcher, Music
Note Learning, Reading Grade 2, and Math Skill. The frame renders at a phone-width
viewport and scales to the available slide area. Slide transitions skip cloning the live frame.

## Part 3 — The possibilities are endless

Slide 17 opens with four supplied iPhone screenshots side by side in upload order. Four
advances focus TestFlight, the AppBunker switcher, AppBunker settings, and Phu Keyboard.
The selected screenshot grows within the stage while the others shrink without changing
order. Back reverses the sequence. All five states share slide number 17. The opening gallery
uses the deck's flying-word transition from slide 16. The four focus advances animate only the images.

Slides 15–17 introduce Codex Remote on a phone, the earlier Master Builder workflow, and native mobile apps. Slides 18–19 cover mobile design and lead into the preserved slide 20, “Say it. Shape it. Ship it.” The overview cards summarize the workflow until presenter screenshots are available. The default deck now ends at slide 20.

Slide 13 previews App Bunker, Music Note Learning, Reading Grade 2, and Math Skill.
Slide 14 uses the same phone layout and opens Story Maker, with buttons for Book Reader,
Stock Simulator, and Second Brain. Switching slides loads that slide’s first app.

Slide 15 presents the speaker’s phone-first workflow: speak the idea and start immediately, let the agent build in the background, then test a small preview on the phone when it is ready. The presenter notes demonstrate the loop with a one-screen voice inbox.

The slide counter expands leftward in place into a continuous numbered strip. Hover or drag to magnify a number, then click or release to jump to that slide. The first and last slides stay at the ends, and tightly spaced end numbers let the pointer move through them faster. Keyboard navigation is available. Each jump lands on the first reveal of the selected slide.

On wide screens, the slide 10 terminal sits to the right of the typing character, with a wider prompt area. Compact screens retain the stacked layout.

The playbook diagram scales to fit both the width and height of its slot, including the Cost Control price badges at different browser zoom levels.

Slides 13 and 14 give the live phone preview more room on desktop while preserving its portrait proportions and the compact layout on smaller screens.

The closing slide links to the AppBunkerTemplate repository, the hosted presentation, and MasterBuilder. Each resource opens in its own tab.


## AppBunkerTemplate integration

Synced from the newer source checkout while preserving this template's deployment isolation.
The shared shell retains optional footer suppression. App-owned icons are preserved and the
launcher remains registry-driven. Asset URLs use content revisions from `webapp/freshness.py`.
Live credentials and databases stay optional; root `.env` values are never copied from source.
No external documentation mirror is configured unless `MASTERBUILDER_DOCS_DIR` is supplied.
MasterBuilder administrators, queue URL, worker state and direct deployment target remain
configurable for this instance. Direct shipping uses the instance's `AZURE_SUBSCRIPTION_ID`,
`AZURE_RESOURCE_GROUP`, `AZURE_WEBAPP_NAME` and `MASTERBUILDER_PRODUCTION_URL`, and never
installs the source project's StockSim job. See `docs/engineering/deployment.md`.


The template deployment loads both demo slides from https://appbunker.org. The template only hosts a subset of the apps, so the live demo URLs explicitly use the production origin.

The Foundry deployment and Copilot model provider visuals use the original WebP screenshots from the prototype.
