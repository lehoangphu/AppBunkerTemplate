# Prank Sound

**A pocket soundboard for quick, harmless audio pranks.** The opening screen presents seven square
sound tiles, including realistic ambient cues. Pressing one immediately synthesizes and plays that
effect in the browser.

This document describes the app in enough detail to rebuild it from scratch.

- **Live:** <https://appbunker.org/prank_sound>
- **Owner:** `patrick.lebao@gmail.com`
- **Built:** 2026-08-31, from MasterBuilder task `56e32c33591348e4a7ca1db9580832c8`.

## 1. User experience

The root page opens directly on a two-column grid of square buttons:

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

The Breaking tile also flashes a radial crack and eight small shard shapes while its audio plays.
This is a decorative cue (`aria-hidden`) rather than a second control. It is contained inside the
tile, cannot intercept a press, and becomes a static short-lived crack for reduced-motion users.

The page follows the Clawpilot light/dark palette. Its first script reads the optional
`scoutTheme=light|dark` query parameter, otherwise follows the operating-system preference, and
sets `html[data-theme]` before the app stylesheet is loaded.

## 2. File map

```
webapp/prank_sound/
  __init__.py                              blueprint and page route
  prank_sound.md                           this rebuild specification
  templates/prank_sound/index.html         opening selection screen
  static/css/prank_sound.css               Clawpilot theme and responsive square grid
  static/js/prank_sound.js                 Web Audio synthesis and interaction
webapp/tools/check_prank_sound.py           route, registry, manifest, and synthesis check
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

There are no API routes, request bodies, query parameters, or database calls. The platform also
provides `GET /prank_sound/manifest.webmanifest`; it is derived from the registry and has scope
`/prank_sound/`.

## 4. Audio architecture

`prank_sound.js` lazily creates one `AudioContext` on the first press and reuses it. Every effect is
assembled locally from oscillators, gain envelopes, biquad filters, generated white-noise buffers,
stereo panners, and a dynamics compressor. There are no audio files, network requests, third-party
libraries, copyrighted recordings, or service credentials.

Breaking glass is deliberately staged rather than rendered as one noise burst:

1. a 100 ms band-passed impact and falling sine provide the weight of the object striking the pane;
2. an overlapping high-passed tear supplies the initial crack;
3. nine high-Q resonances use slightly randomized timing, pitch, decay, and stereo position so
   repeated presses do not sound like the same electronic chord;
4. seven short, progressively quieter high-frequency impacts model shards reaching the floor; and
5. a compressor catches the overlapping transients without flattening the other three effects.

`createStereoPanner` is optional in older browsers; the `stereo()` helper connects the same layers
in mono when it is absent, so realism degrades without losing playback.

The script keeps the nodes created for the current effect. Before another effect starts, it attempts
to stop and disconnect those nodes, clears the old release timer, and resets the old button state.
Sources also have scheduled stop times, so an abandoned page cannot leave a tone running.

## 5. Styling and responsive behavior

The app extends the shared bare `base.html`, so it works both directly and inside the launcher
iframe without adding its own masthead. App-specific classes use the `ps-` prefix. The grid remains
two columns on phones; each tile uses `aspect-ratio: 1` and shorter supporting text is hidden below
32 rem so the primary labels stay legible. Inputs are not used. Focus rings are explicit, tap
targets are large, and reduced-motion users receive neither the press transition nor flying-shard
animation.

The CSS defines the complete Clawpilot token set and uses only `var(--cp-*)` values for component
colors. The app theme/PWA color is `#b11f4b`.

## 6. Configuration, data, and degradation

- **Environment variables:** none.
- **Database tables:** none.
- **External services:** none.
- **Stored user data:** none.
- **Network dependency after load:** none.

If the browser has neither `AudioContext` nor `webkitAudioContext`, pressing a tile changes the live
status to `This browser cannot play generated sounds.` and does not fail the page. If the context is
suspended, each press asks it to resume before scheduling the sound.

## 7. Validation

From `webapp/`:

```powershell
python tools\check_prank_sound.py
node --check prank_sound\static\js\prank_sound.js
```

The Python check covers both slash forms, all seven buttons, launcher ownership, manifest identity and
icon paths, `/health`, all seven synthesis functions, and the glass effect's visual shards, stereo
placement, layered impacts, and dynamics control.

## 8. Known gaps

- Effects are intentionally synthetic and may sound slightly different across browser audio engines.
- There is no volume control, recording import, looping, or custom sound creation.
- The page does not attempt autoplay; every effect is deliberately initiated by a user press.
