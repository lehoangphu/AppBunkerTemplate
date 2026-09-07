# LegalRally

Daily driving as a time-trial against a **static clock**. Pick a destination, choose one of three
route characters, and the traffic-aware ETA is locked in as a **Target Time that never moves again**.
Drive it with turn-by-turn voice guidance and a pace indicator that reads `-02:15` green when you are
ahead and `+01:30` red when you are behind.

The name is the constraint: **beating the clock must never mean breaking the law.** Anti-speeding is
a first-class mechanic that voids runs, not a disclaimer in the footer.

- URL: `/legalrally`
- Blueprint: `legalrally`
- Tables: `legalrally_profiles`, `legalrally_routes`, `legalrally_runs`, `legalrally_run_samples`,
  `legalrally_friends`, `legalrally_telemetry`
- Env vars: `HERE_API_KEY`, `HERE_MAPS_JS_KEY`, `HERE_REFERER`

---

## 1. The one rule everything bends around

> **Once you accept the challenge, it is a race against time.**

Stated plainly, because every design decision below follows from it:

- **The route is fixed at Start.** The chosen geometry, its spans and its `duration` are snapshotted
  into the run row. Nothing about the challenge is re-derived from HERE afterwards.
- **`target_seconds` is written once and is immutable.** Only `store.create_run()` writes it.
  `update_progress()`, `count_reroute()` and `finish_run()` deliberately omit the column — there is
  no code path that can move it. Not on traffic changing, not at a red light, not on a re-route.
- **The clock is wall clock.** `remaining = target_seconds − (now − started_at)`, counted by the
  server from the instant Start was pressed. There is no pause and no "new ETA".
- **Going off-course re-routes the *guidance* only.** `POST /api/runs/<id>/reroute` replaces
  `state["active"]` and increments `reroute_count`. `state["target"]` and `state["started"]` are
  physically absent from that block, with a comment in `api.py` saying so. Wandering off costs you
  exactly the time it costs you — which is the point. Re-routes carry no penalty and no reprieve.
- **Only the pace number adapts, and only as "will I make it".**
  `delta = eta_remaining − time_remaining`, where `time_remaining` is the static countdown and
  `eta_remaining` is what the *current* geometry says the rest of the drive takes from here (free,
  from the locked route's own cumulative span durations — no API call). Negative ⇒ ahead ⇒ green.
- **Finishing is arriving.** `actual_seconds = finished_at − started_at`;
  `delta_seconds = actual_seconds − target_seconds`.

**The locked time is not the router's time — it is the router's time plus 10%.**
`scoring.target_for(duration)` applies `TARGET_BUFFER = 0.10` and is **the only** place the buffer is
applied, called from exactly two sites: `route.as_json()` (what the card offers) and `api.py`'s run
creation (what the clock locks). Applying it in one and not the other would show `9:43` on the card
and lock `10:41`, which reads as a bug and destroys the app's one promise. The router's own figure
survives on the option as `routedSeconds`, so the pace engine — which totals the *routed* span
durations — has something honest to compare against; comparing its profile to the *target* would
double-count the buffer. The slack exists so the clock is beatable at the limit, which is the whole
point of the name.

Verified: `961 -> 961` target seconds across a re-route, and every offered option satisfying
`target == round(routed * 1.1)` end to end from the card to the locked run.

---

## 2. File map

```
webapp/legalrally/
  __init__.py      blueprint; /legalrally, /manifest.webmanifest, /sw.js, /tiles/<z/x/y/f>
  api.py           every JSON endpoint, the offer cache and the run cache
  here.py          server-side HERE client — routing, search (autosuggest/geocode), revgeocode
  polyline.py      HERE flexible-polyline decode + encode, no dependency
  pace.py          haversine, RouteGeometry, map-matching, the pace delta
  route.py         HERE response -> RouteOption; persona classification
  scoring.py       points, the beat-cap, void rules
  schema.py        the six tables, lazy ensure_schema()
  store.py         every database read and write, including telemetry + diagnose()
  voice.py         Azure AI Speech neural TTS for turn-by-turn, cached in-process
  demo.py          synthesised HERE-shaped routes so the loop runs with no key
  templates/legalrally/
    index.html     four screens: consent, plan, drive, result; two suggestion lists, one nav map
    manifest.json  rendered as /legalrally/manifest.webmanifest
    sw.js          rendered as /legalrally/sw.js
  static/
    css/legalrally.css   mobile-first, every class prefixed lr-
    js/legalrally.js     the entire client — game, guidance, telemetry
    js/lrmap.js          window.LRMap: the per-card route maps and the following nav map
    icons/icon.svg
  legalrally.md    this file (mirrored to %OneDrive%\Phu\g\copilot\docs\legalrally.md)
```

`lrmap.js` is a **strictly optional layer**. `legalrally.js` calls it only through
`window.LRMap && LRMap.available()`, so deleting the file, or losing `HERE_MAPS_JS_KEY`, or having
`js.api.here.com` blocked, leaves a fully working game with no map. Nothing in the game loop reads
map state.

Platform touch-points, all three required:

| File | Change |
| ---- | ------ |
| `webapp/app.py` | `from legalrally import bp as legalrally_bp` + `app.register_blueprint(legalrally_bp)` |
| `webapp/registry.py` | the `LegalRally` `SubApp` |
| `webapp/templates/index.html` | `allow="geolocation; screen-wake-lock; microphone; autoplay"` on `#app-iframe` — without it geolocation is denied inside the launcher frame and the app cannot start |

**The shared colophon was removed from the platform in the same change as the drive-screen fill.**
`base.html` no longer renders the "Flask x · Python y · Azure App Service" footer, `app.py` no
longer registers the `inject_runtime` context processor that fed it, and `launcher.js`,
`static/css/style.css` and `meetingapp.css` lost their references to `.colophon`. That was asked for
site-wide, but it matters here specifically: on a phone the drive screen has no vertical budget to
spend on a build-version strap, and one fewer element below the fold is one fewer thing that can
break the fill chain. `check_footer.py` re-measures every app afterwards, because the risk was never
a 500 — it was some app leaning on `.colophon`'s `margin-top: 4rem` for its bottom spacing.

---

## 3. Why HERE, not Google

Researched against primary sources before a line was written. This is a licensing decision, not a
preference, so it is recorded here rather than left to be re-litigated.

- **Google is ruled out for navigation.** Maps Platform ToS **§3.2.3(d)** ("No Re-Creating Google
  Products or Features") forbids apps "substantially similar to… another Google product", citing
  real-time navigation as the example, and there is **no web Navigation SDK** — the Navigation SDK is
  Android/iOS only.
- **HERE expressly permits it.** HERE Platform Terms (September 2023) **§6.3(a)** bans integrating
  into vehicle systems *but carves out exactly this case*: "a mobile device that is connected to a
  vehicle for the purpose of projecting on the vehicle's windshield or display screen… **is not an
  integration**". §6.3(b) (autonomous/ADAS) does not apply — a human drives.
- **Mixing providers is a trap.** Google requires Directions results be shown on a Google map; HERE
  has its own content rules. One provider end-to-end removes the problem.
- **HERE has the two things the game needs**: traffic-aware ETAs, and `spans=maxSpeed` — per-segment
  **legal speed limits**, which is what makes the anti-speeding rule enforceable rather than
  decorative. GraphHopper was rejected because traffic is a paid tier and free is 500 req/day.
- HERE **Base Plan** is free on signup and does not exclude consumer navigation (the exclusions are
  fleet/asset management, UBI telematics and fleet optimisation). The monthly quota is not published
  — read it from the dashboard.
- **Attribution is mandatory** (§13.1): `here.ATTRIBUTION` is `© HERE` and the page shows it
  wherever routing data appears.

### Verified HERE parameters — do not re-derive

Checked against the live OpenAPI spec `https://router.hereapi.com/v8/openapi` (v8.160.0), and
asserted by `check_lr_here.py`. Several plausible guesses are **wrong**:

| Fact | Detail |
| ---- | ------ |
| Endpoint | `GET https://router.hereapi.com/v8/routes`, auth via **`apiKey=` query param** |
| Traffic | **On by default. There is no `departureTime=now`** — *omitting* `departureTime` is how you ask for now. `departureTime=any` would disable time-dependent traffic |
| `alternatives` | integer, **max 6**, default 0 |
| `routingMode` | `fast` (default here) or `short`. **`short` is the only way to get a shortest-*distance* route** — the least-long of the `fast` alternatives is usually just the fastest route again. It is a separate request; the two cannot be combined. `short` still carries live traffic in its `duration` |
| `return` | `polyline,actions,instructions,turnByTurnActions,summary,typicalDuration` — `instructions` requires `actions`; `turnByTurnActions` requires `polyline` |
| `spans` | `maxSpeed,functionalClass,streetAttributes,length,duration` — **`maxSpeed`, not `speedLimit`** (deprecated). **Units are m/s.** Any `spans` requires `return=polyline` |
| Highway avoidance | `avoid[features]=controlledAccessHighway` — **there is no `motorway` value** |
| Durations | seconds: `duration` (live traffic → the Target Time), `typicalDuration` (historical), `baseDuration` (freeflow). Traffic delay = `duration − baseDuration` |
| Geometry | HERE **flexible polyline**, not Google's encoding — hence `polyline.py` |
| Search (with a focus point) | `https://autosuggest.search.hereapi.com/v1/autosuggest` — **requires `at`, `in=bbox` or `in=circle`; `in=countryCode:…` alone and a bare `?q=` are both `400`** |
| Search (no focus point) | `https://geocode.search.hereapi.com/v1/geocode` — answers bare, worldwide, same item shape |
| Reverse geocode | `https://revgeocode.search.hereapi.com/v1/revgeocode` |
| Maps JS | version **3.2** (not 3.1) |

### Two keys, and only one of them reaches the browser

| Key | Used by | Restriction | Sent to browser |
| --- | ------- | ----------- | --------------- |
| `HERE_API_KEY` | routing, autosuggest, revgeocode — **server-side only**, proxied through Flask | none needed | **No** |
| `HERE_MAPS_JS_KEY` | map tiles via Maps API for JavaScript 3.2 | HERE console "trusted domains": `appbunker.org`, `www.appbunker.org`, `localhost` | Yes, unavoidably |

Map tiles are fetched by the browser and cannot be proxied cheaply, so the repo's "never send a
service key to the browser" rule is honoured by *splitting the key*: the routing key never leaves the
process, and the one that does is domain-restricted and can only fetch tiles.

### A restricted key needs a `Referer`, and a server-side call has none

Both keys in use today are restricted in the HERE console to `appbunker.org` and
`www.appbunker.org`. That interacts badly with server-side calling, and the failure is
well-disguised:

- HERE rejects a request carrying **no** `Referer` with `401 "The request is not from an authorized
  source"`. That is indistinguishable from a bad key if you only read the status.
- `requests` sends no `Referer`. So a correct key, correct parameters and correct endpoint still 401
  — **in production as well as locally**, because the App Service's outbound call has no referrer
  either.

`here.py` sends `Referer: HERE_REFERER` (default `https://appbunker.org/`) on every call, and maps
401/403 to an error that names the allowlist. Measured: identical requests differing only in that
header returned `401` and `200`.

Two consequences worth stating plainly:

- **The check is on the header, not the source IP.** Local development therefore works against the
  production allowlist with no `localhost` entry — verified from this machine.
- **Which also means the restriction is worth very little on the routing key.** Anyone holding that
  key can set the header. Its real protection is that it never leaves the server. The restriction
  earns its keep on `HERE_MAPS_JS_KEY`, which is public by nature. **Removing it from the routing key
  is safe and would remove the need for `HERE_REFERER` entirely**; the variable is kept because it
  costs nothing and an unrestricted key ignores the header.

### The tile key needs a `Referer` too — and that decides where tiles are fetched from

The same allowlist governs map tiles, but the requester is the *browser*, so the constraint lands
somewhere else entirely. Measured against the live service with the real `HERE_MAPS_JS_KEY`:

| Headers sent on a tile request | Result |
| ------------------------------ | ------ |
| `Referer: https://appbunker.org/` | **200** |
| `Referer: http://localhost:9003/` | 401 |
| *nothing at all* | **401** |
| `Origin: https://appbunker.org` alone, no `Referer` | 401 |
| `Origin` + allowlisted `Referer` | 200 |

**`Referer` is the only header consulted, `Origin` is ignored, and its absence is rejected.** Two
things follow, and the first is a trap that was actually fallen into and reverted:

1. **Never set `Referrer-Policy: no-referrer` on this page.** It reads like a privacy improvement
   and it would silently break the map *in production*, where the browser's own referrer is
   precisely what makes tiles work.
2. In development the browser's referrer is `http://localhost:<port>/`, which is not on the
   allowlist, so tiles 401 and the map is a grey void — leaving the entire map feature unverifiable
   anywhere but production.

Hence `_tile_base()` in `__init__.py`, and the narrow `/legalrally/tiles/<z/x/y/format>` route:

- `_tile_base()` compares `request.host` with `urlparse(here.referer()).netloc`, tolerating a
  `www.` on either side. **Match ⇒ it returns `""`, the browser talks to HERE directly, and there is
  no proxy in the path at all.** Production pays nothing.
- No match (i.e. development) ⇒ it returns `/legalrally/tiles/`, and `lrmap.js` builds a custom
  `H.map.provider.ImageTileProvider` pointing there instead of using `H.service.Platform`'s default
  raster layers.
- The condition is the *real* one — "will HERE accept a referrer from this host" — not a dev/prod
  flag, so it explains itself and switches automatically with no configuration.

The proxy is kept deliberately small, because a proxy in front of a tile service is a liability if
it is any wider than it has to be. It **404s when `_tile_base()` says it isn't needed**, so
production has no working tile proxy at all; it validates the path against `^\d+/\d+/\d+/[a-z0-9]+$`
so it cannot be aimed at anything else on HERE's host; it rebuilds the query string from scratch
rather than forwarding it; and it sets `Cache-Control: no-store` and keeps nothing, so HERE's terms
about retaining map content are not engaged. The reason production must not use it is capacity: a
following map pulls hundreds of tiles a minute and this App Service is **one gunicorn worker shared
by every app in the repo**.

One knock-on: `H.ui.UI.createDefault()` cannot be used with a custom tile provider, because it
derives its copyright line from layer metadata the custom provider has none of. Attribution is
mandatory (§13.1), so `© HERE` is rendered as an explicit `.lr-credit` element on **both** paths
rather than being left to the UI helper on one of them.

---

## 4. Architecture, and why it is shaped this way

### The server owns the game

The browser computes pace locally on every GPS fix so the driver gets an instant answer, but it is
never the authority. The server:

- takes `target_seconds` **from its own offer**, never from the request body — a client cannot invent
  a target;
- owns the clock (`_elapsed()` is `time.monotonic()` since Start, and every `samples` reply
  re-anchors the browser's clock to it);
- decides whether a run is void.

`time.monotonic()` rather than wall time, so an NTP step or a DST change cannot alter a run in
progress.

### Two in-process caches

| Cache | TTL | Cap | Holds |
| ----- | --- | --- | ----- |
| `_offers` | `OFFER_TTL_SECONDS` = 30 min | `MAX_OFFERS` = 400 | the planned `RouteOption` + origin/destination + `demo` flag |
| `_runs` | `RUN_TTL_SECONDS` = 6 h | `MAX_RUNS` = 200 | live run state: geometry, along-distance, speeding accumulator, clock |

`_prune()` drops expired entries and then the oldest until the cap is met, so neither can grow
without limit. Both are guarded by one `threading.Lock`.

**Consequence: runs are process-local, exactly like the Translator's meeting rooms.** The App Service
runs `--workers 1` on one instance (see AGENTS.md), so this is safe today. A second worker would put
`POST /api/runs` and `POST /api/runs/<id>/samples` in different processes and every drive would 410.
The decoded geometry is far too heavy to round-trip per fix, which is why it is not simply re-read
from the database.

### Why the geometry is kept, not the raw HERE reply

`pace.RouteGeometry` holds `points`, `cum_distance`, `cum_time` and per-segment `limits`. That is
everything the drive loop needs: `locate()` map-matches a fix, `eta_remaining()` answers "how much
longer does the plan say", and `limit_at()` answers "what is legal here" — all without another API
call. It is the reason a re-route is the *only* thing that ever costs a second HERE transaction after
Start.

`locate()` searches a `SEARCH_WINDOW` of 80 vertices forward from a hint, and pays for one full scan
only when the local match is poor (a jump, or a fix from a tunnel exit). `_search()` returns
`float("inf")` when its window held no segment at all, which forces that full scan — returning `0.0`
there was a real bug: it claimed a perfect match at the start of the route.

Progress is monotonic: `state["along_m"] = max(state["along_m"], along)`. A noisy fix can never drag
progress backwards and hand back time already spent.

---

## 5. The game loop

1. **Consent.** A fixed full-viewport overlay on first use; `POST /api/consent` sets a session flag
   and, when signed in, stamps `profiles.consent_at`. It is `position: fixed; inset: 0` deliberately
   — as a plain in-flow section the plan screen sat right below it and could simply be scrolled to.
2. **Plan.** `navigator.geolocation` fills the origin (provider-neutral), and `/api/suggest` backs
   **both** address boxes. `POST /api/routes` makes **three** HERE calls concurrently —
   `routingMode=fast` with `alternatives=6`, `routingMode=short` with `alternatives=3`, and
   `avoid[features]=controlledAccessHighway` with `alternatives=3`.

   **Why three calls and not one.** The screen exists to choose between three characters of drive,
   and no single HERE request returns three. `fast` with the maximum alternatives is the everyday
   set. HERE will not hand back the shortest-*distance* route as one of those alternatives — the
   least-long of them is almost always the fastest route again by another name — so `routingMode=short`
   is the only way to ask that question, and it is a whole separate request. Nor will it volunteer a
   backroad when a freeway is quicker, so avoiding highways is the only way to be sure The Rally has
   something to be.

   **All three ask for alternatives, because alternatives cost no extra request** — they arrive
   inside the same response. `routingMode=short` originally asked for exactly one route, which
   saved nothing and starved the picker of the candidates it needs to cast three different personas
   on a short town drive.

   **The backroad call used to be conditional, and making it unconditional is what made the screen
   work.** It fired only when nothing already on offer was meaningfully a backroad, which meant it
   was a *fourth* step taken after the first two returned — a whole extra round trip on a driver
   standing in a car park, measured at 2.8 s against 1.3 s. It also fired on every trip that was
   actually measured, so the condition was buying latency and nothing else. Three concurrent calls
   cost one round trip of wall clock: **0.6 s** for Space Needle → UW, against 1.3 s for the two-call
   version it replaced. The price is a flat **three routing transactions per plan** — see
   [Known gaps](#14-known-gaps).

   **Two of the three are enhancements, so they fail like enhancements.** `short` and the backroad
   call each sit in their own `try`: an error is logged and swallowed, and the `fast` routes are
   served anyway. Sharing a `try` with the primary call meant an optional request could throw away a
   complete set of good routes and show the driver an error instead. A failure of the *primary* call
   is still reported.

   **The origin is typed as well as located.** It was `readonly` at first, on the reasoning that the
   phone already knows where it is. When geolocation fails — permission denied, a desktop with no
   GPS, a bad fix indoors — that box showed "Could not find you" and the app was over: there was no
   way to name a starting point, so no route could ever be planned. It now behaves exactly like the
   destination, with its own suggestion list, and three ways in:

   - **Pick from the list**, as with the destination.
   - **Type and press Find.** `resolve()` takes the first search hit and writes its title back into
     the box. Refusing to plan until something is picked would be an error message telling somebody
     to do what they just did.
   - **Type coordinates.** `"47.6205, -122.3493"` (optionally with an N/S/E/W suffix, range-checked
     to ±90/±180) is used directly, no lookup. This is not a power-user flourish: a successful fix
     writes exactly that string into the box, so anyone who edits it is typing coordinates whether
     they meant to or not.

   **Picking a destination plans the drive — there is no second tap.** `wireSearch()` takes an
   `afterPick` callback and the **destination** box is the only caller that passes one; it runs
   `findRoutes()` on the next tick. Picking an *origin* deliberately does not, because naming where
   you are is not a statement that the plan is complete. The pick handler calls `input.blur()` before
   `afterPick`, or a phone keyboard sits on top of the route cards it just produced. `findRoutes()`
   is the old Find-button body, extracted verbatim and early-returning when `#lr-find` is disabled,
   so the button still works and a click on a disabled button is a harmless no-op.

   **The last destination is remembered.** `rememberDestination()` writes `localStorage["lr-dest-last"]`
   on a successful plan and a boot IIFE restores it into the box — **without searching**, so the app
   opens on a plan screen that is ready rather than one that has already fired a request the driver
   did not ask for. Both helpers are wrapped in `try/catch`: Safari private mode throws on
   `localStorage`, and a storage quirk must not be able to stop the app loading.
3. **Classify** into three characters. Motorway share comes from
   `spans=functionalClass,streetAttributes,length`; junction count comes from the maneuver list.
   - **The Short Way** (`shortest`) — `min(length_m)`, tie-broken on duration. Fewest miles on the
     ground, not always the quickest.
   - **The Rally** (`rally`) — fewest **junctions per km**, chosen from within the backroad band.
   - **The Expressway** (`expressway`) — `max(motorway_share)`, tie-broken on duration. Longest
     straights, fewest decisions.

   **Personas claim distinct routes in turn — they do not each pick their favourite.** The first
   version ran the three selectors independently over one list. On a short town drive the same road
   is the shortest, the fastest *and* the least-motorway, so all three resolved to it, `_same_route()`
   merged them, and a screen whose entire purpose is choosing between three offered **one card**.
   `classify()` now dedupes the pool with `distinct()` and lets each persona claim from what is
   left, in `_CLAIM_ORDER`:

   | Order | Persona | Why here |
   | ----- | ------- | -------- |
   | 1 | `shortest` | An objective fact. Any other card claiming the shortest route would make The Short Way a lie |
   | 2 | `expressway` | The fussiest — it wants one specific kind of road, and there may be only one |
   | 3 | `rally` | Its measure, fewest junctions per km, finds something worth driving in almost any leftover |

   **The order flips when there is no motorway left to claim**, to `_TOWN_CLAIM_ORDER`
   (`shortest → rally → expressway`). `_claim_order()` chooses it when the *most*-motorway candidate
   is still under `BACKROAD_MAX_MOTORWAY_SHARE` — that is, when there is no expressway to be had at
   all. The reason is that The Expressway is only the fussy persona while motorway exists: its key
   is `max(motorway_share, -duration)`, so on an all-zero pool the first term is constant, it
   degenerates to "the quickest", and a persona with no preference left was outbidding one with a
   real one. It took the single genuinely quiet backroad and handed The Rally the busiest road on
   the screen — under a card that promises the fewest junctions per mile, and paying the game's top
   **1.25× multiplier** for it. Measured on a real pool of A (4000 m, 600 s, 3.00 j/km),
   B (4400 m, 560 s, **1.36**), C (4300 m, 620 s, 3.26): the fixed order cast The Rally onto C.

   **The question is asked again at every turn, against the routes still unclaimed — never once
   against the whole pool.** `classify()` keeps a `pending` list and calls `_next_claimant()` each
   time round, so the order is a consequence of the current state rather than a decision taken up
   front. Deciding it once looks equivalent and is not: it reads the pool *before* The Short Way has
   taken anything, so a trip whose only motorway is on the shortest route — a freeway that is both
   the direct way and the fast way, an ordinary suburban shape — looked like a motorway trip and
   kept The Expressway claiming second, by which point there was no motorway left for it to want. It
   went back to stealing the quiet backroad on a duration tie-break and inverted The Rally on
   **2.4%** of such pools. The same A/B/C pool with the motorway moved onto A reproduces it exactly.

   The threshold is `BACKROAD_MAX_MOTORWAY_SHARE` rather than exactly zero because a trace of ramp
   does not make a trip a motorway trip.

   This is deliberately **not** display order (`PERSONAS = shortest, rally, expressway`). Greedy
   claiming is not provably optimal in general, but it was checked: hand-computing all 3! assignments
   on a real Space Needle → UW pool, the best total-rank assignment *tied* with greedy, and the
   tie-break favouring "the shortest card gets the genuinely shortest route" picks the greedy answer.
   The thin **pool** was the problem, not the algorithm — which is why the fix was another HERE call,
   not a smarter matcher.

   Identity is compared with `any(o is taken for …)`, never `o not in claimed`: `RouteOption` is a
   `@dataclass`, so `==` would walk the geometry and maneuver objects.

   **Why these three, and why two of them are *asked for* rather than picked.** An earlier set
   offered "The Gridlock" — `min(duration)` — as the first card. It was the honest fastest route, but
   it made a poor game: it is the route the driver's normal navigation app would have given them, so
   the card said nothing, and against a target time derived from that same estimate it is the least
   interesting thing to attempt. Distance and backroads are genuinely different questions, and HERE
   only answers them if you ask.

   **The Rally is where the real judgement is.** "Fewest junctions" alone picks a motorway every
   time — a freeway has almost no junctions per km, which is precisely what makes it dull. So the
   candidates are filtered to the backroads first — anything at or below `BACKROAD_MAX_MOTORWAY_SHARE`
   (0.25) — and the winner is chosen by `_rally_key()`: least motorway to the nearest
   `RALLY_MOTORWAY_STEP` (0.05), then fewest junctions per km, then duration. Where nothing on offer
   is a backroad there is still a card to fill, so the whole list is used and `is_thin` condition 2
   reports the screen.

   **Both halves of that key are load-bearing, and the motorway one must come first.** Filtering to
   the band and then ranking it on junctions alone reintroduces the very failure the filter exists
   to prevent, one level down: motorway share and junction density are inversely correlated, so
   inside a flat `<= 0.25` band the junction sort systematically selects the band's *most*
   motorway-ish member. It put The Rally on a 24%-motorway road beside an Expressway showing 0%,
   under copy promising "as much motorway as this trip allows", with a `% motorway` chip on both
   cards spelling out the contradiction. Measured across 20,000 pools, ranking on junctions alone
   doubled The Rally's mean motorway share (0.030 → 0.060), tripled its 90th percentile
   (0.083 → 0.202), and made The Rally the more motorway-ish of the two cards on **13.9%** of
   screens against 2.5% — by up to the full 25 points, because nothing capped the drift. `is_thin`
   could not see it: condition 2 passed (0.24 ≤ 0.25) and condition 3 compared junctions, which the
   drifted Rally wins by construction.

   The **bucket**, rather than the raw share, is what stops the first term swamping the second: a
   route that touches a slip road for thirty metres less than the next is not a difference anybody
   can feel, and it must not outrank a road that genuinely flows better. One step is coarse enough
   that only a *material* difference wins, and the chip rounds to whole percent, so a difference
   this comparison ignores is one the screen cannot show either. An earlier version got the same
   effect from a band that ran from the least-motorway *candidate*, which worked but made
   membership depend on the set; bucketing is that idea expressed as a property of the route alone,
   which is what lets the picker and the judge share it.

   **The Rally can never show more motorway than The Expressway, and that is structural rather than
   lucky.** Both claim orders start with The Short Way, so the second claimant decides it. In town
   order (`_claim_order` saw nothing above 0.25 among what is left, so the band *is* everything left)
   The Rally claims second and takes the minimum bucket over a set that still contains The
   Expressway's eventual pick. In motorway order The Expressway claims second on
   `max(motorway_share)`, so its share dominates every route left at The Rally's turn — and because
   `_motorway_bucket()` is monotonic, that holds **whichever branch `_pick_rally` then takes**. The
   empty-band fallback is therefore the safe case, not the risky one: the whole list it ranks is a
   subset of what The Expressway already dominated. Measured over 30,000 pools with shares pinned
   either side of the bucket boundaries, 3,449 of the 17,122 full houses took the fallback and none
   violated it. (`int(x / 0.05)` puts 0.15 in bucket 2 rather than 3, since `0.15 / 0.05` is
   `2.9999999999999996`; it moves one edge by ~1e-16 and disturbs no ordering.)

   **That threshold is absolute, and it must be**, because `_backroad_band()` is called by two
   different things over two different sets: `_pick_rally` passes the routes still unclaimed, and
   `is_thin` passes the three finished cards. Anything computed *from* the argument makes the picker
   and the judge mean different things. An earlier version banded within 0.05 of the least-motorway
   member, so a 0%-motorway candidate that never became a card floored the picker's band low enough
   to exclude a 0.086 route — which The Expressway then took — and the judge, floored at 0.048
   because that candidate was not on screen, flagged the pick the picker had deliberately made.
   Measured across 20,000 pools: **535** disagreements with a relative floor, **680** with an
   absolute ceiling over a relative floor, **601** with an absolute threshold that fell back to the
   whole list when empty, and **0** once membership became a property of the route alone.

   **Junctions are a proxy, and an honest one has to say what it misses.** HERE returns no
   intersection count and no traffic-signal data. `RouteOption.junctions` counts maneuvers whose
   `action` is not in `NON_JUNCTION_ACTIONS` (`depart`, `arrive`, `continue`) — so turn, keep, ramp,
   merge, exit, roundabout* and uTurn all count. **A junction you drive straight through is
   invisible to it**, which means a road with twenty signalled crossroads on the same street scores
   the same as an empty lane. It is a measure of *decisions*, which correlates with the feel of a
   rally route but is not the same thing.

   When there genuinely are fewer distinct routes than personas — a one-street village, a bridge
   with no second crossing — a card speaks for the personas nobody else could cast, naming them in
   `also` ("this is both the shortest and the least motorway") rather than padding the screen with a
   fake third card. `_same_route()` treats routes as identical when the encoded polyline matches, or
   when they are within `DISTINCT_METRES` (200 m) and 30 s of each other. The browser renders that as
   `Also X and Y` — **not** `Also the X and the Y`, because the display names already begin with
   "The" and the joiner was producing "Also the The Rally and the The Expressway".

   `route.is_thin(cards)` then judges the finished screen and the caller logs a warning if it is
   bad — see [Tuning constants](#11-tuning-constants) for its three conditions. It is not a trigger
   for another call: by then every question HERE can be asked has been asked.

   `PERSONA_COPY` still carries a `gridlock` entry even though nothing can be classified as one any
   more, so a run driven before the change still renders the name it was driven under. `PERSONAS` is
   the list of personas that can be *offered*, and `/config` is built from that — a retired persona
   must never be advertised as something you can drive today.

   **Every card carries its own map.** The first version drew all three routes on one shared map
   above the cards, reasoning that the thing being compared is *how differently these routes go*,
   which is clearest when they overlap. In use that was worse: the map is far from the card you are
   reading by the time you have scrolled to it, and a route you cannot see next to its own ETA is
   not really being offered to you. So each card now owns a `.lr-map-card` built by `LRMap.card()`,
   showing that route alone with A/B pins, auto-fitted.

   Two things about them are load-bearing:

   - **They are deliberately not interactive** — `interactive: false` skips `H.mapevents.Behavior`
     and the UI controls entirely, and the CSS sets `touch-action: pan-y`. A map with a drag
     behaviour inside a vertically scrolling list *swallows the scroll gesture*, so a thumb landing
     on a map traps the page. Either half alone is not enough.
   - **`LRMap.card()` must be called after the card is in the document**, and it fits twice
     (immediately, then again after 60 ms). A HERE map that measures a zero-height container renders
     nothing at all until told to look again.

   **The fit is one call, and it has to be.** `fit()` calls `setLookAtData({ bounds })` and nothing
   else. That looks like it is missing its padding step, and the missing step is the bug:

   ```js
   map.getViewModel().setLookAtData({ bounds: box });
   map.setZoom(map.getZoom() - 0.4);   // WRONG — throws the fit away
   ```

   `setLookAtData` does not take effect synchronously. The bounds are turned into a centre and a
   zoom on a later frame, so `getZoom()` reads the value from *before* the fit and writing it back
   discards the fit entirely. The map keeps whatever zoom it started at and only the centre moves.
   Padding therefore goes **into the bounds** — `padded()` widens the box by `FIT_PAD` (0.12) of its
   own extent on each side, floored at `FIT_MIN_SPAN_DEG` so a dead-straight route with a zero-height
   box does not fit at absurd zoom, and left alone entirely if it crosses the antimeridian.

   This shipped broken and was invisible for two releases, for a reason worth keeping:

   - **The failure looked like success.** The middle of a route stays in frame even when the fit has
     failed completely, so a pixel check counting "is this route's colour on this card" passed. Only
     the ends hung off the edge. Measured on a 508×158 card in Dallas: zoom stayed at the initial 12,
     less 0.4 for each of the two fit passes, giving 11.2 — a number with no relationship to the
     route at all. After the fix the same card fits at 10.01, and the 230px-wide cards beside it at
     8.87, which is what a per-card fit is supposed to look like.
   - **The test fixture was the code's fallback value.** `makeMap()` centred on Seattle when given
     nothing, and every browser suite geolocated to Seattle. A total fit failure therefore still
     produced a Seattle map with a Seattle route roughly in view. Reproducing it took nothing more
     than planning a drive in Dallas. `addCard()` now passes the route's own start as the initial
     centre, so a fit that cannot be applied degrades to "the top of this drive" rather than to an
     unrelated city — and `check_lr_map.py` permanently plans one drive from Dallas.
   - **The right assertion is the pins, not the pixels.** HERE does not put a `DomMarker` in the DOM
     when it falls outside the viewport, so "both the A and B pins are present on every card" is a
     direct statement that the *whole* route is framed. That is the check that fails when the fit
     does; counting coloured pixels is not.

   `LRMap.clearCards()` runs before `innerHTML = ""` on every re-search, or each one leaks an
   `H.Map` and its tile requests. Selecting a card is now pure highlighting — it changes no map and,
   deliberately, does not scroll the page.

   Each card carries `data-persona`, `data-distance` and `data-junctions` alongside `data-index`.
   Nothing in the app reads them; they exist so that "is the right route on the right card" and "is
   the short way actually the shortest" can be asked of data rather than of a display heading or a
   localised "12.4 mi" — see
   [Proving a route is drawn takes pixels](#proving-a-route-is-drawn-takes-pixels-not-the-dom).
4. **Lock.** `POST /api/runs` snapshots the route and writes `target_seconds` once — the card's
   `targetSeconds`, buffer already applied.
5. **Drive.** `watchPosition` at high accuracy; each fix repaints locally and is batched to
   `/api/runs/<id>/samples` every 10 fixes or 8 s. Maneuver cards advance by polyline offset and Web
   Speech speaks each once, early enough to act on. Screen Wake Lock holds the screen on and is
   re-acquired on `visibilitychange`.

   A second, **following** map sits under the maneuver card: the locked route as a line, a heading
   arrow for the driver, a pin on the next maneuver, and re-centring on every accepted fix. Dragging
   it releases follow mode and reveals a **Recenter** button; tapping that resumes following. It is
   north-up — raster tiles (`P2D`) were chosen over vector for phone reliability, and heading
   rotation is a vector-only feature.

   **The drive screen fills the phone and does not scroll.** A driver glancing down must not have to
   find the clock. `.lr[data-screen="drive"]` locks `html`/`body` and runs a flex chain to the map:

   ```
   html, body (overflow hidden)
     └ .shell           100dvh, trimmed padding, overflow hidden
        └ .lr           flex: 1; min-height: 0
           └ .lr-drive  flex: 1; min-height: 0; overflow-y: auto (backstop)
              └ .lr-navmap  flex: 1; min-height: 6rem
   ```

   Three things about it are load-bearing. **`min-height: 0` on every link** — without it a flex item
   refuses to shrink below its content and the chain silently reverts to a scrolling document.
   **`dvh`, not `vh`** — iOS Safari's `vh` includes the collapsing URL bar, so `100vh` is taller than
   the screen and the bottom button hides under the chrome. And **all of it is scoped to
   `[data-screen="drive"]`**, so the plan and result screens still scroll as ordinary documents;
   `#lr`'s `data-screen` is unset until `show()` runs, so nothing is locked on first paint.

   **`© HERE` stays.** HERE Platform Terms §13.1 makes attribution mandatory wherever routing data is
   shown, so `.lr-foot` is **compacted** on the drive screen, never hidden. It is the last element on
   the page, which is why "the screen is full" has to be measured from *its* bottom edge and not the
   map's. `.auth-fixed` is hidden here instead — it sat on top of the clock.

   **The shell's padding shorthand replaces the shared one outright, so it has to restate the
   safe-area insets:** `padding: calc(0.5rem + var(--safe-top)) 0.75rem calc(0.5rem + var(--safe-bottom))`.
   The platform viewport sets `viewport-fit=cover` (see AGENTS.md), which draws the page under the
   Dynamic Island — and `#lr-back`, the driver's way out, is the very top element on this screen. At a
   bare `0.5rem` it was behind the camera on every iPhone since the X. The extra height comes out of
   the map rather than the bottom of the page, because the `min-height: 0` chain above absorbs it;
   `check_safearea.py` asserts both — that the button clears the island **and** that the screen still
   does not scroll and `© HERE` is still visible.

   **Two ways out, at opposite ends of the screen.** `#lr-back` (top, beside the destination name)
   abandons the run and returns to the plan screen with the destination still in the box. `#lr-restart`
   (bottom, with the actions) is **Reset timer**, for a driver who armed the run and then waited at a
   gate. It does **not** move the clock — `target_seconds` and `started_at` are immutable, and that
   invariant is the entire game. It abandons the run and mints a **brand new one on the same offer**,
   so the target is identical and the countdown starts again. Offers live `OFFER_TTL_SECONDS`
   (30 min), which covers a realistic wait; past that the 409 surfaces in `#lr-drive-note` and the
   driver lands back on the plan screen.

   > **Every async callback must capture the run it belongs to.** `abandonQuietly()` sets `run = null`
   > while sample POSTs are still in flight, so `flush()` opens with `var mine = run` and drops the
   > reply if `mine !== run || mine.finished`. Without it, a reply landing after Reset timer
   > re-anchors the **new** run's clock to the **old** run's elapsed seconds — silently stealing
   > minutes from a driver who pressed the button meant to give them back. Same defect class as the
   > reroute guards in this section.

   **`begin()` is the one callback that cannot use `var mine = run`, and it needed a guard most.**   Every other async path *reads* `run`; `begin()` *creates* it, so at the moment its POST goes out
   there is nothing to capture. Reset timer calls `abandonQuietly()` — which nulls `run` — and then
   `begin()`, and for the whole `POST /api/runs` round trip (0.5–2 s on mobile, since the server does
   `ensure_profile` + `upsert_route` + `create_run`) the drive screen is up with `run === null`. Every
   guard in the file reads that as *nothing is running*, and two of them are wrong about it: **← Plan**
   took its `!run` branch and left, and then the reply called `show("drive")` and hauled the driver
   back into a brand-new, server-side-live, **scored** run they had walked away from, re-applying the
   scroll lock; **End run** took its `!run` early return and silently did nothing.

   The fix is a module-scope generation counter, `beginGeneration`, precisely because there is no run
   object to compare against yet. `begin()` opens with `var mine = ++beginGeneration`, and
   `abandonQuietly()`, `backToPlan()` and `finish()` each bump it **before** their own early-return
   guards — so any of them invalidates a reply that is still in flight. A bailing `begin()` also has
   to **finish the orphan run server-side** (`POST /runs/<id>/finish {abandoned:true}`), since
   `abandonQuietly()` ran before the run existed and had nothing to close; without that the row sits
   `active` forever. Alongside it, `setDriveExits(busy)` disables `#lr-restart`, `#lr-back` and
   `#lr-stop` together for the duration. **Both halves are kept deliberately**: the disabling stops the
   UI offering a control that cannot mean what it says, and the counter covers the race that remains
   for every other way out of the screen.

   > **The closing sample batch must be accepted before the run is closed.** `POST /finish` **pops**
   > the run from `_runs`, so a `POST /samples` that lands after it gets a **410** and the batch is
   > discarded — the breadcrumbs for the final seconds of the drive, which is the whole reason
   > `legalrally_run_samples` exists. `finish()` chained the two from the start; `abandonQuietly()`,
   > added with Reset timer, fired them in parallel. On a 2 ms loopback the samples POST won every
   > time and 35 local checks passed; against `appbunker.org` it lost about half the time, and the
   > only symptom was a console `410 (GONE)` — no error, no missing screen, just silently thinner
   > telemetry on every abandoned run. Both exits now go through `drainSamples(mine)`, which also
   > waits on `run.inflight`, closing the other half of the same window: a `flush()` already in the
   > air when the driver walks out. `flush()` publishes the **raw** POST promise as `inflight`, not
   > the one carrying its own `.then` — that handler calls `finish()` on arrival, so publishing the
   > handled promise would make a run that arrives wait for itself forever.
6. **Off course.** Three consecutive fixes beyond `OFF_ROUTE_METRES` (60 m) trigger one re-route. The
   banner and the voice line both say the clock keeps running, because the honest thing to do is tell
   the driver rather than let them assume a reprieve.
7. **Finish.** Within `ARRIVAL_METRES` (70 m) of the end, or manually. `POST /api/runs/<id>/finish`
   pops the run, scores it, writes it and returns the leaderboard.

### The maneuver card was showing the wrong turn

Reported as "the turn-by-turn info seems wrong in real life tracking", and it was — a genuine
off-by-one, reproduced in a Node harness and fixed.

The old code advanced an index `run.maneuver` when the driver came within 15 m of the *next*
maneuver, and then displayed `list[run.maneuver + 1]`. So the instruction for the junction you were
entering was replaced **14 m short of it** by one for a turn hundreds of metres further on:

```
alongM 484  ->  "Turn right onto Main St      in 16 m"
alongM 486  ->  "Turn left onto Oak Ave       in 714 m"   <- the right turn is still ahead
```

At 50 km/h that is the last second before the junction, which is exactly the second the card matters.

The fix tracks `run.upcoming` — the maneuver **not yet performed** — and advances only once the
driver is genuinely *past* the junction, at `alongM >= at + MANEUVER_PASSED_M` (12 m). The countdown
now runs `16 m → 14 m → 1 m → 0 m` through the turn and only then moves on.

**Why no test caught it, and why the telemetry below exists.** A simulated drive follows the
polyline regardless of what the card says, so every existing check passed while the bug was live. It
was only ever observable to somebody driving a real car. The check that catches it now is a
regression test in `check_maneuver.js` running old and new logic side by side, plus the
`maneuverRegressions` counter in the telemetry diagnosis.

A second bug was found *inside the fix* by that same harness: `cumDistance[list[0].offset]` is `0`
for the depart instruction, and `0 || Infinity` is `Infinity`, which pinned the card to "depart"
forever. Hence the explicit `maneuverAt()` helper with an `undefined` check rather than a `||`
fallback. The **old** code had the same latent flaw (`cumDistance[target.offset] || run.totalM`).

### Not every GPS fix deserves to be believed

A phone indoors, in a tunnel, under a bridge or between tall buildings emits fixes that are
confidently wrong. Feeding one to the matcher moves the driver onto the wrong road, and the visible
symptom is the maneuver card jumping — the same complaint the off-by-one caused, from a completely
different cause. So `onFix()` now gates:

| Rule | Constant | Behaviour |
| ---- | -------- | --------- |
| accuracy worse than 50 m | `MAX_MATCH_ACCURACY_M` | not used for matching, logged `reason:"accuracy"` |
| …but only after 15 s | `ACCURACY_GRACE_MS` | the first fixes after a cold start are always coarse; refusing them all would mean the drive never begins |
| implied speed over 60 m/s | `MAX_JUMP_MPS` | a teleport, logged `reason:"jump"` |

A rejected fix still updates the map and is still sent to the server for speed accounting; it just
does not move the driver's position along the route. Every fix is recorded in telemetry with its
`accepted` flag and `reason`, which is what makes a bad drive explicable afterwards.

**The jump cap must be measured in the drive's own time frame.** Written naively it compared metres
against *wall-clock* seconds, and a simulated drive covers `factor`× the ground per real second — so
17 of 62 fixes on a perfectly clean test drive were thrown out as teleports, and the client quietly
half-blinded itself. The cap is therefore `MAX_JUMP_MPS * run.factor`, which is unchanged for a real
drive (`factor` is 1). It is worth recording how this was found: it was not visible in any assertion
or console message, only in the telemetry summary reading `fixes=62 accepted=45` on a run that
passed all 32 of its checks. The instrument built for the reported bug immediately found a
different, self-inflicted one — which is the argument for having built it.

### A reroute that could only ever happen once

Reported as three separate faults: "it does not update the map line upon reroute", "the
turn-by-turn is also not updated on the reroute", and "the voice of turn-by-turn is not working
after the route is started for a while". The first two were **one defect, one character wide**:

```js
if (run.offRouteStreak === 3) requestReroute(lat, lng);   // WRONG
```

Strict equality makes the trigger a one-shot. The success path resets `offRouteStreak` to `0`, so
in the happy case the streak climbs 1, 2, 3 again and the next reroute fires. But the old `.catch`
reset **nothing**, so after a single failed request — a dropped connection, a HERE 5xx, a `404 Could
not find a way back` — the streak went 4, 5, 6… and *could never equal 3 again*. Guidance was dead
for the rest of the drive, silently, with the map line and the turn card frozen on whatever they
showed at the moment the driver left the route.

**Measured in a real browser** (`check_reroute_ui.py`: live HERE keys, a real non-simulated run,
geolocation driven off route, one reroute forced to 502):

| | Before | After |
| --- | ---: | ---: |
| Reroute attempts after the first one failed (29 further off-route fixes) | **0** | 3 |
| Times the map line was redrawn | **0** | 3 |
| Turn card | **frozen** | updates |
| Reroute requests while parked off route | 9 in 45 s | 4 in 52 s |

The **control matters as much as the reproduction**. Running the same drive with no forced failure
passed everything — the map redrew nine times and the card changed — which proves the *apply* path
(`buildRoute` → `LRMap.setRoute` → `startNav`, which does `group.removeAll()` and rebuilds both
polylines) and the server endpoint were already correct. Without that control the obvious move is
to go hunting in `lrmap.js`, and there is nothing there to find.

That control also produced the second half of the fix. Nine HERE requests in forty-five seconds is
what the *correct* trigger does for a car that has simply pulled over: fire every third fix,
forever. So the two concerns are now separated —

- **`onFix` decides that we are lost.** `>=`, not `===`, so it can never be latched off.
- **`requestReroute` decides when we may ask.** `run.lastRerouteAt` + `run.rerouteWait`, floor
  `REROUTE_MIN_MS`, doubling on each failure to `REROUTE_MAX_MS`, back to the floor on success.

A transient blip therefore costs one interval, a sustained outage settles into a slow retry instead
of a flood, and neither can end guidance. The `.catch` no longer tells the driver to give up
("Head for the destination") because that is no longer true — it says it is trying again.

**"Recalculating" is announced once per off-route episode, not once per attempt.** `run.announcedOff`
is set when a request is issued and cleared in the on-route branch of `onFix`. Retrying made this
necessary: without it, a lost driver would be talked over every six seconds. The banner still
updates every time, and the new route's first instruction is spoken as soon as it is applied
(`run.spoken = -1` plus `alongM = 0` means `paintManeuver` speaks it on the very next tick).

**A reply outlives the run that asked for it, so every callback checks whose reply it is.** This was
found in review, and the fix above is what made it matter: the old one-shot trigger put at most one
reroute in the air per drive, while a repeating trigger puts many. `finish()` sets `run.finished`
and calls `LRMap.destroy()`, but leaves `run` **non-null** across two further POSTs — `run = null`
happens only in `showResult`. A reroute resolving inside that window used to run the whole success
body against a dead run: banking distance onto it, and calling `LRMap.setRoute`, which *rebuilds and
un-hides the map that was just destroyed* and registers a `resize` listener nothing will ever
remove. Worse, if the driver had already started again, `run` was the **new** run, and the stale
reply overwrote a live drive's route, turn card and progress bar.

So `requestReroute` captures `var mine = run` before the POST, and every callback opens with
`if (mine !== run || mine.finished) return;`. The final `.then` clears `mine.rerouting`, never
`run.rerouting`, or a fresh run would inherit a flag it never set. `speak()` does the same with its
own `owner`, so audio that lands late cannot talk over the results screen or the next drive's first
instruction.

Proving it needed the window **held open**, which is the whole lesson of `check_reroute_late.py`:
releasing the reroute 1.5 s after ending the run measures nothing, because `showResult` has already
nulled `run` and the *old* code passes too. The test holds the finish POST, so the run sits
finished-but-not-cleared, and only then releases the reroute. With the guard: **0 redraws**. With
the old `!run` guard patched back into the served bundle: **1 redraw of a destroyed map**.

### The voice, and why it is not the browser's

`speak()` was a bare `window.speechSynthesis` call, and it failed in the two ways that only matter
in a car.

**It stops.** Mobile engines suspend synthesis when the tab is backgrounded, when the screen locks,
or simply after a long idle stretch — and they do it *without throwing*. Nothing errors; the driver
just stops being told things, with no way to tell a dead voice from a straight road. That is the
reported "not working after the route is started for a while".

**It sounds bad.** The stock voice is whatever the phone shipped with, which on a lot of devices is
still the old formant synthesiser — the one thing you cannot understand over road noise.

Both are fixed by not synthesising in the browser at all. `voice.py` calls Azure AI Speech's REST
endpoint (`https://{region}.tts.speech.microsoft.com/cognitiveservices/v1`) with SSML and
`X-Microsoft-OutputFormat: audio-24khz-48kbitrate-mono-mp3`, and `GET /api/say` hands the MP3 to the
client. The client decodes it to an `AudioBuffer` and plays it through an `AudioContext`. Ordinary
audio playback is not suspended the way synthesis is, and every driver hears the same neural voice.

**Only a refused voice is retried.** `_synthesise` raises the same `VoiceError` for "unknown voice"
and for "timed out", so retrying the fallback on *any* failure — which is what the first cut did —
gives an uncached request a worst case of `2 × TIMEOUT_SECONDS` **holding a gunicorn worker**, and
those 32 threads serve every app in the process, not just this one. It also sends an already
struggling Speech region a second request per call. `VoiceError` therefore carries the HTTP
`status`, and the retry is gated on `RETRY_STATUS` (400, what Speech answers to an unknown voice, and
answers at once). A bad key (401/403), throttling (429), a 5xx and a dead network (`status is None`)
all propagate on the first attempt. Measured with a 0.4 s stub synthesis: **0.80 s before, 0.40 s
after**, and `check_voice_retry.py` carries the old code as a negative control so the assertion is
known to be able to fail.

The things that make it work rather than merely exist:

- **The context is unlocked on the Start button's own click handler**, synchronously, with a
  one-sample silent buffer. iOS hands back a permanently suspended context otherwise, and the
  failure is silent. By the time guidance has anything to say, audio has been unlocked for minutes.
- **`audioCtx.resume()` runs before every play and on `visibilitychange`**, because the OS can still
  suspend the context when the phone locks. This is the same class of bug as the one being fixed, so
  it is guarded in both places rather than one.
- **Nothing queues.** The newest instruction is the only one worth hearing, so `play()` stops
  whatever is running. Guidance that arrives behind stale guidance is worse than none.
- **Instructions are prefetched** — the first three at Start and after every reroute
  (`primeVoice`), then the next one each time the card advances. The whole list is known the moment
  a route is chosen, so a driver should never wait on a round trip at a junction.
- **Both caches key on the text**, because guidance repeats relentlessly within one drive and
  across every drive anyone takes. Measured: cold synthesis 0.86 s, warm 0.024 s — **36× faster**,
  which is the difference between "in 200 feet, turn left" and hearing it after the turn.
- **`speechSynthesis` is retained as the fallback**, reached whenever Speech is unconfigured or any
  step fails. Worse is much better than silent.

`decodeAudioData` is called in its **callback** form, not the promise form, because Safari still
only implements that one.

`/legalrally/config` gains a `voice` flag. With `AZURE_SPEECH_KEY` unset, `/api/say` is a clean 503,
the client never calls it, and the browser voice speaks exactly as it did before — the capability
disables only itself.

Verified end to end in a real browser: **11 `/api/say` requests and 0 fallback utterances** on one
drive, which is the assertion that matters. A fallback count of zero can only happen if fetching,
decoding *and* playback all succeeded — stubbing `speechSynthesis.speak` and counting it is a far
stronger check than asserting the request was made.

---

## 6. Routes

All paths below are relative to `/legalrally`. Everything except the three page routes returns JSON.

### Pages and PWA

| Route | Method | Returns |
| ----- | ------ | ------- |
| `/` (and `/legalrally/`) | GET | 200 HTML. `strict_slashes=False`, so both spellings serve directly with no redirect |
| `/manifest.webmanifest` | GET | 200 `application/manifest+json` |
| `/sw.js` | GET | 200 `text/javascript`, with `Service-Worker-Allowed: /legalrally/` and `Cache-Control: no-cache` |
| `/tiles/<z>/<x>/<y>/<format>` | GET | 200 `image/png` in development. **404 in production**, where `_tile_base()` says the browser can reach HERE directly. 400 if the path isn't `z/x/y/format`, 503 with no map key, 502 if HERE is unreachable, and HERE's own status otherwise. `Cache-Control: no-store` — see §3 |

**The service worker is served by the blueprint, not from `static/`, on purpose.** A worker's default
scope is the directory it is served from, so `/legalrally/static/sw.js` would only ever control
`/legalrally/static/`. The header is belt and braces; `no-cache` stops a stale worker outliving a
deploy.

### `GET /config`

Capability flags. Always 200 — this is how the page learns what works.

```json
{
  "enabled": false,          // HERE_API_KEY is set (live routing)
  "maps": false,             // HERE_MAPS_JS_KEY is set
  "mapsApiKey": "",          // the domain-restricted tile key, or ""
  "relay": true,             // a database connection string is configured
  "voice": true,             // AZURE_SPEECH_KEY + REGION are set, so /api/say can synthesise
  "signedIn": false,
  "authEnabled": true,
  "user": null,
  "attribution": "",         // "© HERE" when live; "" in demo mode, where no HERE data is shown
  "personas": [{"key": "shortest", "name": "The Short Way", "tagline": "…"}, …],
  "limits": {"toleranceMps": 4.0, "warnAfterSeconds": 45, "voidAfterSeconds": 0,
             "beatCapSeconds": 300.0, "targetBuffer": 0.1}
}
```

`voidAfterSeconds: 0` is deliberate and is the machine-readable statement that **speeding no longer
voids**. It is not a leftover: a client that still reads it gets a falsy value rather than a missing
key, and the field documents the change to anyone diffing two deployments.

### `POST /api/consent`

Body ignored. → `200 {"ok": true}`. Sets `session["legalrally_consent"]`, and `profiles.consent_at`
when signed in. A database failure is swallowed: consent is recorded in the session either way.

### `GET /api/suggest?q=&lat=&lng=`

| Case | Response |
| ---- | -------- |
| `len(q) < 2` | `200 {"items": [], "live": <enabled>}` |
| no `HERE_API_KEY` | `200 {"items": [], "live": false}` |
| ok | `200 {"items": [{title, label, lat, lng}], "live": true}` |
| HERE error | `{"items": [], "live": true, "error": "…"}` with **the HERE status** — 429 rate-limited, 503 unconfigured, else 502 (a referrer-allowlist 401/403 arrives here as 502 with a message naming the allowlist) |

`lat`/`lng` bias results to where the driver is, and are **optional** — the origin box is typeable
precisely so a driver geolocation could not place can still plan a drive, and such a driver has no
bias point by definition.

That optionality is not free, because **HERE's autosuggest requires a spatial focus and `400`s
without one**. Measured against the live service: `at`, `in=bbox` and `in=circle` are accepted,
while `in=countryCode:USA,CAN,…` on its own and a bare `?q=` are both `400`. An earlier version of
`here.py` fell back to that `countryCode` scope and had therefore never worked — the fault was
invisible only because until now every search had somewhere to search from.

So `here.search()` dispatches: **autosuggest when there is a focus point, the geocoder when there is
not.** `https://geocode.search.hereapi.com/v1/geocode` answers a bare `?q=` worldwide, resolves
place names, partial names and full street addresses, and returns the same
`title`/`address.label`/`position` shape, so the endpoint's response is identical either way.

### `POST /api/routes`

```json
{"origin": {"lat": 47.6, "lng": -122.3, "label": "…"},
 "destination": {"lat": 47.65, "lng": -122.2, "label": "…"}}
```

| Status | When |
| ------ | ---- |
| 200 | `{"options": [...], "live": bool, "attribution": "…", "destination": {...}}` |
| 400 | no origin (`"Where are you starting from?"`), or no destination **while live** (`"Where are you going?"`) |
| 404 | no drivable route between the two points |
| 429 / 502 / 503 | passed straight through from `HereError.status` |

Each option: `offerId`, `demo`, `persona` (`shortest` | `rally` | `expressway`), `name`, `tagline`,
`also[]`, `targetSeconds`, `routedSeconds`, `typicalSeconds`, `freeflowSeconds`,
`trafficDelaySeconds`, `distanceM`, `motorwayShare`, `junctions`, `polyline`, `bounds`,
`maneuvers[]`.

`targetSeconds` is `scoring.target_for(duration)` — the router's figure **plus the 10% buffer** — and
is exactly what `POST /api/runs` will lock. `routedSeconds` is the unbuffered `round(duration)`,
kept so the pace engine and the tests can tell the two apart.

Serving this costs **three** HERE routing calls, always, issued concurrently: `fast`
(`alternatives=6`), `short` (`alternatives=3`) and `avoid[features]=controlledAccessHighway`
(`alternatives=3`). Three personas need three genuinely different roads and no single request
returns them; alternatives ride back in the same response, so they add no further transactions.
Wall clock is one round trip — 0.6 s measured.

With no key, a missing destination is **invented** ~8.4 km away rather than rejected, so the whole
game is playable on a fresh clone with no account anywhere.

### `POST /api/runs` — accept the challenge

```json
{"offerId": "…", "simulated": false, "speedFactor": 1}
```

| Status | When |
| ------ | ---- |
| 200 | `{runId, targetSeconds, distanceM, persona, simulated, speedFactor, demo, recorded, destination, route}` |
| 409 | the offer expired or is unknown → `"That route offer has expired. Plan again for a fresh ETA."` |
| 409 `{"demoOnly": true}` | **a demo route with `simulated` false** (see below) |

`speedFactor` is clamped to 1–60 and is **forced to 1 unless `simulated`** — a real drive cannot buy
a faster clock. `recorded: false` means the database was unavailable and the drive is not being
persisted; it still runs.

> **Why the 409 `demoOnly` exists.** A demo route's geometry is *synthesised*: it does not follow real
> roads. Offering "Start" on it would have the app speak "turn left onto Cobbler Street" to someone at
> a wheel, for a street that does not exist. That is the one failure this app must not have, so the
> refusal lives on the **server** — the client also withholds the button, but that is cosmetic. A demo
> route may only ever be **test driven**.

### `POST /api/runs/<run_id>/samples`

```json
{"samples": [{"t": 12.0, "lat": 47.6, "lng": -122.3, "speed": 13.4}]}
```

At most 120 fixes per call; malformed entries are skipped rather than failing the batch. Returns the
run snapshot plus `offRoute`, `limitMps` and `arrived`. **410** when the run is unknown or has already
finished. A run already `void` short-circuits and returns the snapshot unchanged.

Snapshot shape (also returned by `reroute`):

```json
{"runId", "status", "voidReason", "elapsedSeconds", "remainingSeconds", "etaRemainingSeconds",
 "deltaSeconds", "travelledM", "progress", "overLimitSeconds", "rerouteCount", "speedWarning"}
```

`speedWarning` is true once `over_limit_seconds` reaches `OVER_LIMIT_WARN_SECONDS`. It is advisory:
the run keeps its `active` status and still finishes and ranks. See §8.

Only every 4th fix is persisted to `legalrally_run_samples` (`stored[::4]`), and `store.add_samples()`
caps a run at `MAX_SAMPLES_PER_RUN` = 600 rows. Enough to check a suspicious time; not enough to be a
movement diary.

A gap between fixes is clamped to `MAX_SAMPLE_GAP_SECONDS` (30 s) before it is added to the
over-limit accumulator, so a phone that slept for ten minutes cannot bank ten minutes of "speeding".

### `POST /api/runs/<run_id>/reroute`

```json
{"position": {"lat": 47.61, "lng": -122.31}}
```

200 → the snapshot plus `route` (with `profile`) and `targetSeconds` (unchanged, returned so the
client can assert it). **400** without a position, **404** if no way back, **410** if the run is gone,
429/502/503 from HERE.

Demo runs re-route against `demo.leg()`, so a test drive can be taken off-course too.

**The endpoint was never the problem; the trigger was.** See §5, *A reroute that could only ever
happen once*. Measured 15/15 against live HERE: a reroute returns a genuinely different polyline,
its own maneuver list, its own profile, increments `rerouteCount`, and leaves `targetSeconds`
byte-identical.

### `GET /api/say?text=…`

200 → `audio/mpeg`, one spoken driving instruction, `Cache-Control: private, max-age=604800`.

`private`, not `public`, and the distinction is load-bearing: the audio depends on
`LEGALRALLY_VOICE`, which is **not** in the URL, so a shared cache keyed on the URL alone would go
on serving the old voice for a week after an operator changed it. The driver's own browser is the
cache that matters — that is where the instant replay comes from — and it still gets the full week.
**400** on empty text or over `voice.MAX_CHARS`, **503** with no `AZURE_SPEECH_KEY`, **502** if
Speech is unreachable or refuses.

A **GET**, uniquely in this app, because the text *is* the identity of the audio: the same
instruction always synthesises to the same bytes, so it is safe for the browser, any proxy and our
own in-process cache to keep. That is what makes a junction instant rather than a network round
trip. `sw.js` deliberately does not cache `/legalrally/api/`, so the service worker never serves
stale audio; the HTTP cache above is what does the work.

The subscription key never leaves the server. Unlike the Translator — where the *browser* talks to
Speech and therefore needs a minted token — here the browser only ever talks to us and receives
MP3 bytes, so there is nothing to mint and nothing to leak.

### `POST /api/runs/<run_id>/telemetry`

Diagnostic events from the drive.

```json
{"events": [{"t": 12400, "kind": "fix", "lat": 47.6, "lng": -122.3, "accuracy": 8.0,
             "heading": 91.0, "speed": 13.4, "matchOffset": 6.2, "along": 812.0,
             "accepted": true, "maneuverIndex": 3, "maneuverText": "Turn right…",
             "detail": {"anything": "json"}}]}
```

→ **200 always**: `{"stored": n, "recorded": true}`, or `{"stored": 0, "recorded": false}` when the
database is down, and `{"stored": 0}` for an empty or malformed body. **It has no failure mode a
caller can see**, deliberately: telemetry exists to explain a bad drive, and a driver losing
guidance because the telemetry table was unreachable would be the exact opposite of the point.

At most `MAX_TELEMETRY_BATCH` (500) events per call; the client batches on a timer, so this only
bites a client that has gone wrong. `store.add_telemetry()` caps a run at `MAX_TELEMETRY_PER_RUN`
(4000) rows and **silently drops unknown `kind` values**, so a stale or buggy client cannot fill the
table with typos. Valid kinds are `env`, `fix`, `maneuver`, `spoke`, `offroute`, `reroute`, `void`,
`arrive`, `wake`, `visibility`, `note`.

### `GET /api/runs/<run_id>/telemetry[?summary=1]`

→ `{"runId", "summary", "events"}`, or just `{"runId", "summary"}` with `summary=1`. **503** when the
database is down. `summary` comes from `store.diagnose()`:

```json
{"events": 214, "durationMs": 186400, "fixes": 62, "fixesAccepted": 62, "fixesRejected": 0,
 "rejectionReasons": {}, "accuracyM": {"min", "median", "p95", "max"}, "matchOffsetM": {…},
 "fixGapMs": {…}, "maneuverChanges": 10, "maneuverRegressions": 0, "offRoute": 0,
 "reroutes": 0, "backgrounded": 0,
 "concerns": ["Nothing anomalous. Positioning, timing and instruction order all look healthy."]}
```

`concerns` is the reason the endpoint exists. Reading a few thousand rows by eye is not debugging,
so `_concerns()` reduces them to a short worst-first list in plain English, and every entry is
something that has actually made guidance feel wrong:

| Concern | Triggered at |
| ------- | ------------ |
| the instruction went backwards | any `maneuverRegressions` — a road never does this, so it is a bug or a bad match |
| most fixes too poor to use | rejected > 30 % of fixes |
| GPS too coarse to tell one road from the next | median accuracy > 25 m |
| fixes too slow to warn of a turn | median gap > 4 s |
| matches landing far off the line | p95 match offset > 30 m |
| *(none of the above)* | "Nothing anomalous…" |

### `POST /api/runs/<run_id>/finish`

`{"abandoned": true}` marks a run void with `abandoned`. 200 → `{runId, status, voidReason,
targetSeconds, actualSeconds, deltaSeconds, points, streak, demo, rerouteCount, overLimitSeconds,
maxSpeedMps, distanceM, verdict, signature, leaderboard}`. **410** if the run is unknown — note the
run is `pop`ped, so finishing twice gives 410 the second time.

`points` is forced to **0** for any demo or simulated run.

### `GET /api/leaderboard?signature=&scope=global|friends`

200 always. `{"rows": [...], "scope": "…"}`, plus `"unavailable": true` when the database is down.
An empty `signature` returns no rows rather than every run ever.

### `GET /api/me`

Signed out → `{"signedIn": false, "authEnabled": bool}`. Signed in → `handle`, `name`, `avatar`,
`stats`, `history`, `friends`; or `"unavailable": true` when the database is down.

### `POST /api/friends` / `DELETE /api/friends/<handle>`

`{"handle": "…"}`. **401** signed out, **400** no handle or following yourself, **404** unknown
handle, **503** database down. Success returns the refreshed `friends` list.

---

## 7. Database

Six tables, all prefixed `legalrally_`, defined in `schema.py` on a `MetaData` owned by this app.
`ensure_schema()` creates them **lazily on first use** and caches the result under a lock, tolerating
a concurrent creator (`create_all(checkfirst=True)`, and on `SQLAlchemyError` it re-inspects and only
re-raises if the tables genuinely are not there). The app therefore starts and serves pages with the
database down.

### `legalrally_profiles`

`user_sub` PK (Google `sub` from the platform sign-in), `handle` unique, `display_name`, `avatar_url`,
`units`, `consent_at`, `created_at`. Anonymous drivers never get a row — they drive, they just do not
score. The handle is derived from the name or email, lowercased and stripped to `[a-z0-9]{,20}`, with
a numeric suffix on collision.

### `legalrally_routes`

`id` PK, `signature` (indexed), `owner_sub`, `name`, `origin_label/lat/lng`, `dest_label/lat/lng`,
`created_at`.

`signature` = first 40 hex of `sha1("%.3f,%.3f>%.3f,%.3f" % (o_lat, o_lng, d_lat, d_lng))`. Rounding
to 3 dp is ~111 m, so two people setting off from the same car park share a leaderboard and the next
suburb over does not. **Named routes share one board without anybody having to name anything.**

### `legalrally_runs`

`id` PK (uuid), `signature` (idx), `route_id`, `user_sub` (idx), `persona`, **`target_seconds`**,
`actual_seconds`, `delta_seconds`, `distance_m`, `travelled_m`, `status`, `void_reason`, `points`,
`avg_speed_mps`, `max_speed_mps`, `over_limit_seconds`, `reroute_count`, `demo`, **`polyline`**,
**`spans_json`**, `started_at`, `finished_at`. Composite index
`ix_legalrally_runs_board (signature, status, actual_seconds)` serves the leaderboard query.

**`target_seconds`, `polyline` and `spans_json` are written once, by `create_run()`, and no update
path touches them.** That snapshot is what makes the challenge fixed; `reroute_count` is a stat with
no effect on the clock. `status` is `running` | `finished` | `void`.

### `legalrally_run_samples`

`id` PK, `run_id` (idx), `t_offset_s`, `lat`, `lng`, `speed_mps`, `limit_mps`. Coarse breadcrumbs,
kept only so a suspicious time can be checked, capped at 600 rows per run.

### `legalrally_telemetry`

`id` PK, `run_id` + `t_offset_ms` (indexed together), `user_sub`, `kind`, `lat`, `lng`,
`accuracy_m`, `heading_deg`, `speed_mps`, `match_offset_m`, `along_m`, `accepted`, `reason`,
`maneuver_index`, `maneuver_text`, `detail` (JSON), `created_at`.

Diagnostic only — nothing in the game reads it. It exists because the turn-by-turn bug in §5 was
invisible to every test and every simulated drive, and only ever observable to somebody in a real
car. Capped at `MAX_TELEMETRY_PER_RUN` (4000) rows per run.

`t_offset_ms` is milliseconds since the run started, **not** a wall-clock timestamp, so a trace can
be read as a timeline without joining anything, and the `(run_id, t_offset_ms)` index makes
"everything that happened on this drive, in order" a single ordered scan.

`lat`/`lng` are the same class of data already stored in `legalrally_run_samples`, at higher
resolution. Retention is bounded per run but there is no age-based prune yet — see §14.

### `legalrally_friends`

(`follower_sub`, `followee_sub`) PK, `created_at`.

### Leaderboards are queries, not tables

Best legal time per driver on one commute:

```sql
select user_sub, min(actual_seconds), count(*), max(points)
  from legalrally_runs
 where signature = :sig and status = 'finished'
   and actual_seconds is not null and demo is false
 group by user_sub order by min(actual_seconds) asc
```

`scope=friends` intersects with `legalrally_friends` plus the viewer. Stats like "Most Backroad
Rallies Won" derive from `runs.persona` — no extra state to keep in sync.

**Every leaderboard, stat and streak excludes `demo` runs.** This is load-bearing, not tidiness: a
simulated run scores zero, so counting one towards a streak would let somebody keep a streak alive
without leaving the sofa. `streak_for()`, `stats()` and `_board_query()` all filter
`demo.is_(False)`.

---

## 8. Safety — the load-bearing part

Beating a traffic-aware ETA is meant to be won by **route choice and departure timing**, never speed.
Enforced in code, not stated in copy:

| Mechanism | Constant | Effect |
| --------- | -------- | ------ |
| Over-limit detection | `SPEED_TOLERANCE_MPS` = 4.0 m/s (≈9 mph) | a fix counts as speeding only when meaningfully above the `maxSpeed` span for where it was taken; a limit of 0 (unknown) never counts |
| **Warn** on sustained speeding | `OVER_LIMIT_WARN_SECONDS` = 45 | total seconds over the limit. Raises `speedWarning` on the snapshot. A short overtake or one bad fix will not reach it. **The run is not voided** |
| Slack in the clock | `TARGET_BUFFER` = 0.10 | every locked time is 10% over the router's, so the target is reachable at the limit. This is what makes warning-not-voiding safe |
| Void on the impossible | `IMPOSSIBLE_SPEED_MPS` = 55.0 (≈123 mph) | catches spoofed location and riding a train |
| Void on abandoning | `VOID_ABANDONED` | ending before the finish is not a time |
| Capped upside | `BEAT_CAP_SECONDS` = 300, `MAX_BEAT_BONUS` = 60 | past five minutes under target, finishing faster earns **nothing more**. There is never a reason to push |
| Consent gate | — | fixed full-viewport overlay on first use |
| Motion lock | `.is-moving` above 1.5 m/s | `setMoving()` greys out every text field **and sets `readOnly` on both address boxes, then blurs the focused one**. CSS alone is not a lock: `pointer-events: none` cannot stop a field that is already focused from taking keystrokes, and on a phone it leaves the keyboard up. This used to be free for the origin, which was permanently `readonly`; now that it is typeable the lock has to be real |
| Wake Lock | — | the screen stays on, so nobody pokes the phone to wake it |

### Speeding warns; it does not void

This reversed an original decision, on the owner's call, and the reasoning is worth keeping because
the old rule is still readable in the code.

`void_reason()` now returns **only** `VOID_IMPOSSIBLE`. Everything about detection is unchanged —
`over_limit_s` is still accumulated per fix against the real `maxSpeed` span, still persisted to
`legalrally_runs.over_limit_seconds`, still returned on every snapshot and still shown in the result.
What changed is the consequence: at `OVER_LIMIT_WARN_SECONDS` the server raises `speedWarning` and
the drive screen says which limit is being exceeded and for how long. The run stays `active`,
finishes normally, scores normally and **reaches the leaderboard**.

Two things make that defensible rather than a climbdown:

- **The 10% buffer arrived in the same change.** Voiding was the mechanism that stopped a driver
  being *forced* to speed to make an honest target. Slack in the clock removes the pressure at
  source, which is a better answer than punishing the symptom.
- **A void is a false accusation as often as a true one.** The signal is consumer GPS against
  HERE's `maxSpeed` spans; both are wrong sometimes, and a wrongly voided run is unappealable and
  looks like the app is broken. A warning that is occasionally wrong is a warning; a void that is
  occasionally wrong is a bug.

`VOID_OVER_LIMIT = "over_limit"` **stays as a constant even though nothing sets it.** Runs voided
under the old rule are still in PostgreSQL; deleting the constant would render their verdict blank.
`voidText()` labels them "(under the old rules)" so a historical row explains itself. Do not remove
it as dead code — it is dead *write* path, live *read* path.

**Void, don't flag** still holds for the two rules that survive: a void run scores zero and never
reaches a leaderboard.

#### `#lr-warn` is one banner and several claimants, so it has a precedence

The speeding warning is **latched** — `run.speedWarned` is set once by the server and never clears
for the life of the run — while `paint()` runs at 4 Hz. A latched message written unconditionally
every 250 ms is not a message, it is a takeover: the new speeding branch overwrote the reroute
banners within a single paint tick, and those banners are the **only on-screen sign that guidance has
been lost**, since the spoken "Off route. Recalculating." fires once per episode via
`run.announcedOff`. Measured in the negative control, the banner is eaten so fast that a 400 ms poll
never observes it at all — which is exactly what a driver glancing down would experience.

So `warn(text, isVoid, level)` carries a priority — `WARN_SPEED = 1`, `WARN_ROUTE = 2`,
`WARN_VOID = 3`, tracked in `warnLevel` — and refuses anything below the message already showing.
`clearWarn()` resets the level and hides the banner, and is what `begin()` and the reroute success
path call instead of setting `hidden = true` behind the scheme's back. One non-obvious consequence:
`onFix`'s back-on-route branch must call `clearWarn()` when `warnLevel === WARN_ROUTE`, because a
**failed** reroute leaves a `WARN_ROUTE` banner that nothing lower may now replace, so without it
that banner would outlive its own episode. The void banner was never at risk — `run.status ===
"running"` gates both speeding branches — so the bug was confined to the reroute messages, which are
the ones that matter while moving.

Scoring: `FINISH_POINTS` 100, plus up to `MAX_BEAT_BONUS` 60 scaled linearly to the cap, minus
`LATE_PENALTY_PER_MINUTE` 4/min capped at `MAX_LATE_PENALTY` 60, times
`PERSONA_MULTIPLIER {rally: 1.25, expressway: 1.05, shortest: 1.0, gridlock: 1.0}`, plus
`STREAK_POINTS` 5 per consecutive finish capped at `MAX_STREAK_POINTS` 50. Never below zero.
`gridlock` is retired and unreachable from `classify()`, but stays in the table so a run driven
before the personas changed still scores the way it did on the day.

The persona multiplier and the streak are the upside, and **both are things you can earn at zero
mph** — that is the whole design: the points are in the choosing and the showing up.

---

## 9. Demo mode

`demo.py` synthesises HERE-shaped responses so the entire loop — plan, classify, drive, re-route,
score — runs with no API key at all, on a fresh clone.

Three profiles, each a `time_factor` multiple of a nominal straight-line time
(`NOMINAL_SECONDS_PER_METRE` = 1/11 m/s) so duration is **independent of the random bends**:

| Profile | `time_factor` | `motorway_fraction` | `wiggle` | Character |
| ------- | ------------- | ------------------- | -------- | --------- |
| shortest | 1.00 | 0.12 | 200 m | straightest, so shortest |
| expressway | 1.07 | 0.62 | 2300 m | most motorway |
| rally | 1.26 | 0.00 | 1100 m | no motorway, slowest |

The profile keys are persona names, but they are only *generators* — the synthesised responses go
through the same `route.classify()` as a live reply, so the demo exercises the real picker rather
than asserting its own labels. `wiggle` is what makes the shortest profile actually come out
shortest.

Motorway spans get a run through the middle sized by `motorway_fraction`, with duration distributed by
length weighted `1/MOTORWAY_SPEED_RATIO` (1.7) on those spans and then normalised to the target.

> Deriving duration from the *realized* geometry length was the original design and it was wrong: the
> Rally's extra bends made it come out faster than the fast profile, both personas resolved to the
> same route, and the demo showed **two** cards instead of three.

**A live HERE outage returns 502/429 — it does not fall back to demo.** Falling back would fabricate
roads for someone at a wheel. Demo is used only when *no key at all* is configured, and even then only
for test drives (see the 409 `demoOnly` above).

---

## 10. Degradation matrix

A missing capability disables only itself. `RELAY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)`
— `RuntimeError` because `db.get_engine()` raises it when no connection string is configured, and a
narrow `except` would turn a missing database into a 500 HTML page.

| Missing | Effect |
| ------- | ------ |
| `HERE_API_KEY` | `/config` → `enabled:false`; the page says routing is unconfigured; the **demo route is still fully playable**, but only as a test drive (`409 demoOnly` on a real one) |
| `HERE_MAPS_JS_KEY` | no map on either screen (`LRMap.available()` is false and every call site is guarded); the maneuver card and pace indicator — the actual game — are unaffected |
| `js.api.here.com` unreachable, or `lrmap.js` deleted | identical to the above: `window.LRMap` is simply absent |
| Tile key present but the host is not on HERE's allowlist | in development tiles are proxied through `/legalrally/tiles/` and work; on an unrecognised *production* host they would 401 and the map would be a grey frame — see §3 |
| Wrong/unset `HERE_REFERER` **with a referrer-restricted key** | every HERE call 502s with a message naming the allowlist; the app does **not** fall back to demo (see §9) |
| Database | no leaderboards, history, saved routes or streaks; the drive still runs (`recorded:false`) and the page still loads |
| Not signed in | drive freely; no leaderboard posting, no friends, no stats |
| Geolocation denied | **not a dead end** — type or paste an origin, or type coordinates, exactly as for the destination; search falls back to the geocoder since there is no point to bias towards. The drive screen still explains why it cannot start |
| No Wake Lock API | a hint to set auto-lock to Never |
| `AZURE_SPEECH_KEY` / `AZURE_SPEECH_REGION` | `/config` → `voice:false`; `/api/say` is a clean **503**; the client never calls it and speaks with the browser's own `speechSynthesis`, exactly as it did before neural voice existed |
| Speech reachable but refusing (bad key, quota, unknown voice) | `/api/say` 502; the client falls back per-instruction to `speechSynthesis`, so guidance degrades in quality without ever going silent |
| No `AudioContext` (or it will not unlock) | same fallback — `speak()` routes to `speechSynthesis` whenever `audioCtx` is null |
| No Web Speech API | guidance is silent; the maneuver card carries it |
| Service worker unsupported | no offline shell; everything else is unchanged |

---

## 11. Tuning constants

| Constant | Where | Value | Why |
| -------- | ----- | ----- | --- |
| `TARGET_BUFFER` | `scoring.py` | 0.10 | how much slack the locked clock carries over the router's own figure. Applied by `target_for()`, which is the **only** place it is applied — see §1. Chosen as the smallest margin that reliably absorbs a couple of extra red lights without making the target trivial |
| `OVER_LIMIT_WARN_SECONDS` | `scoring.py` | 45 | cumulative seconds over the limit before the drive screen warns. Advisory only — see §8 |
| `OFF_ROUTE_METRES` | `pace.py` | 60.0 | beyond this a fix is off the line; three in a row triggers a re-route |
| `SEARCH_WINDOW` | `pace.py` | 80 | vertices scanned forward from the hint before paying for a full scan |
| `ARRIVAL_METRES` | `api.py` | 70.0 | close enough to the end to count as arrived |
| `MAX_SAMPLE_GAP_SECONDS` | `api.py` | 30.0 | caps what one inter-fix gap can add to the speeding accumulator |
| `OFFER_TTL_SECONDS` / `MAX_OFFERS` | `api.py` | 1800 / 400 | an ETA older than half an hour is not a fair target. It is also the budget for **Reset timer** (§5): a driver who waited longer than this gets a 409 and is put back on the plan screen |
| `RUN_TTL_SECONDS` / `MAX_RUNS` | `api.py` | 21600 / 200 | a commute is not six hours |
| `DISTINCT_METRES` | `route.py` | 200.0 | below this (and 30 s) two routes are the same route |
| `BACKROAD_MAX_MOTORWAY_SHARE` | `route.py` | 0.25 | the single definition of "backroad", deliberately used in all three places that need one so they cannot drift apart: `_backroad_band()` picks The Rally from below it, `is_thin` flags a Rally above it, and `_claim_order()` reads a pool with nothing above it as having no expressway to offer |
| `JUNCTION_TIE_PER_KM` | `route.py` | 0.05 | how much busier than the quietest card The Rally may be before the screen counts as thin. Zero would fire on floating-point noise between two effectively identical roads |
| `RALLY_MOTORWAY_STEP` | `route.py` | 0.05 | the resolution at which The Rally compares motorway share. Below one step, two routes are equally "off the motorway" and junction density decides; a step or more apart, the road with less motorway wins even though it stops more often. It is what stops the junction sort walking The Rally to the top of the backroad band. Absolute, like `BACKROAD_MAX_MOTORWAY_SHARE`, so a route's rank stays a property of the route. **The step is exactly the bound on how far The Rally's motorway share may exceed The Expressway's** — a route more than one bucket above The Rally's would have lost to it — so choosing 0.05 is choosing "the `% motorway` chips may be inverted by at most 5 points". Swept over 20,000 pools each, the measured max gap equals the step at 0.01, 0.025, 0.05, 0.10 and 0.25, and the junction cost paid for it moves smoothly (mean +0.25 j/km at 0.01 against +0.03 at 0.25). Nothing snaps at 0.05, so the constant is not load-bearing; 0.25 degenerates to the pre-fix junctions-only picker |
| `NON_JUNCTION_ACTIONS` | `route.py` | `depart`, `arrive`, `continue` | every other maneuver action counts as a junction. A crossroads driven straight through produces no maneuver, so it is not counted — the measure is *decisions*, not intersections |
| `MOTORWAY_FUNCTIONAL_CLASS` | `route.py` | 1 | HERE's motorway grade; the street attribute is more precise but is not always populated, so either counts |
| `TIMEOUT_SECONDS` | `here.py` | 12.0 | live routing blocks a gunicorn thread, so it must fail fast |
| `MAX_ALTERNATIVES` | `here.py` | 6 | HERE's own cap; asking for the maximum is what lets one call cover The Rally and The Expressway |
| `SHORT_ALTERNATIVES` / `BACKROAD_ALTERNATIVES` | `api.py` | 3 / 3 | alternatives arrive in the same response and cost no extra request, so asking the `short` call for exactly one route saved nothing and starved the picker |
| `FIT_PAD` / `FIT_MIN_SPAN_DEG` | `lrmap.js` | 0.12 / 0.002 | slack around a fitted route, folded into the bounding box because the zoom cannot be read back and adjusted afterwards. The floor stops a dead-straight route's zero-height box fitting at absurd zoom |
| `MAX_SAMPLES_PER_RUN` | `store.py` | 600 | enough to verify a time, not enough to be a movement diary |
| `MAX_TELEMETRY_PER_RUN` | `store.py` | 4000 | a device stuck in a loop cannot grow the table without bound |
| `MAX_TELEMETRY_BATCH` | `api.py` | 500 | one POST's worth; only bites a client that has gone wrong |
| `MAX_TELEMETRY_QUEUE` | `legalrally.js` | 400 | the client's own buffer; beyond it events are dropped rather than allowed to grow the page's memory on a long drive |
| `MANEUVER_PASSED_M` | `legalrally.js` | 12 | how far *past* a junction the driver must be before the card moves on. Too small and GPS noise re-triggers the same turn; too large and the next instruction arrives late |
| `MAX_MATCH_ACCURACY_M` | `legalrally.js` | 50 | beyond this a fix cannot distinguish one road from the one beside it, so it is not used for matching |
| `ACCURACY_GRACE_MS` | `legalrally.js` | 15000 | the first fixes after a cold start are always coarse; without a grace period a drive could never begin |
| `MAX_JUMP_MPS` | `legalrally.js` | 60 | above this the fix teleported. **Scaled by `run.factor`**, because a simulated drive legitimately covers more ground per real second |
| `OFF_ROUTE_M` / `ARRIVAL_M` | `legalrally.js` | 60 / 70 | mirror the server so the client can react without waiting for a round trip |
| `OFF_ROUTE_FIXES` | `legalrally.js` | 3 | consecutive off-route fixes before we believe the driver has actually left the route rather than the GPS having wandered. Tested with **`>=`**, never `===` — strict equality latched the trigger off permanently after one failed reroute (see §5) |
| `REROUTE_MIN_MS` / `REROUTE_MAX_MS` | `legalrally.js` | 6000 / 60000 | the floor and ceiling on how often HERE may be asked for a new way. The wait doubles on failure and returns to the floor on success, so a blip costs one interval and an outage settles into a slow retry. Measured need: the correct trigger alone fired **9 times in 45 s** for a car parked off route |
| `VOICE_CACHE_MAX` | `legalrally.js` | 40 | decoded `AudioBuffer`s held in the browser. Decoded audio is far larger than the MP3 it came from, so a long drive needs a working set, not the whole journey |
| `MAX_CHARS` | `voice.py` | 300 | a driving instruction is a sentence. Also the abuse bound on an endpoint anyone can reach |
| `CACHE_MAX_ENTRIES` | `voice.py` | 400 | synthesised clips held in-process. Guidance repeats relentlessly, so the hit rate is high: measured **0.86 s cold against 0.024 s warm** |
| `RATE` | `voice.py` | `+8%` | slightly brisk. Guidance that arrives late is worse than guidance that arrives fast |
| `DEFAULT_VOICE` / `FALLBACK_VOICE` | `voice.py` | `en-US-AvaMultilingualNeural` / `en-US-JennyNeural` | multilingual so a street name in another language is not mangled. If the configured voice is refused, the fallback is tried **once** — a retired voice name must never be the reason a driver hears nothing |
| `RETRY_STATUS` | `voice.py` | 400 | **the only status worth a second attempt.** Speech answers 400 to an unknown voice name, and answers it immediately, so the retry costs milliseconds. Retrying anything else doubles `TIMEOUT_SECONDS` for nothing — see §5 |

The four client constants above the last row are **reasoned, not empirically tuned**. The telemetry
is the instrument for tuning them: `accuracyM`, `fixGapMs`, `matchOffsetM` and `rejectionReasons`
across a few real drives are exactly the distributions needed to set them properly.

### `route.is_thin()` — what makes a screen bad

Three independent conditions, an **or** and never an and. It runs *after* the cards are built and
after every question HERE can be asked has been asked, so it triggers nothing — the caller logs a
warning and the driver still gets the best screen available. All three must stay:

| # | Condition | The failure it catches |
| - | --------- | ---------------------- |
| 1 | `len(cards) < len(PERSONAS)` | every persona claimed the same road because that is all HERE returned. A four-mile town trip was offered **one card** on a screen whose whole purpose is choosing between three |
| 2 | `rally.motorway_share > BACKROAD_MAX_MOTORWAY_SHARE` | "The Rally" cast on a road that is three-quarters freeway. Seattle → Redmond really returned 81/77/82% motorway |
| 3 | `_rally_key(best in _backroad_band(cards)) < _rally_key(rally)` | a Rally beaten on its own promise by a card beside it that is **also a backroad** — measured at 2.34/km against The Short Way's 1.34/km on a real half-mile hop |

Condition 2 is about the *character* of the route and deliberately says nothing about how many cards
came back. An earlier version made it an `and` with "fewer than three cards", which suppressed it in
exactly the case that needs it most, and made it *intermittent* on top — whether it fired depended on
how many alternatives HERE happened to return that minute.

**Condition 3 compares The Rally only against cards that are themselves backroads, and that
qualifier is load-bearing.** Judging a backroad against a freeway on junctions per kilometre is the
same category error `_backroad_band()` exists to prevent: a motorway has almost no junctions per
kilometre, which is exactly what makes it dull. Measured over six live trips before the filter, two
of every three warnings were a genuine 0%-motorway Rally flagged purely because a 94%-motorway
Expressway beside it scored 0.14/km against its 0.25/km. A warning that is a third noise is a
warning nobody reads, so the false alarms would have cost the real ones too.

**The picker and the judge must agree on who The Rally's peers are *and* on how to rank them, so
both call `_backroad_band()` and both rank with `_rally_key()`.** Sharing the membership test alone
is not enough: while the picker ranked the band on motorway-then-junctions and the judge compared
junctions only, the judge flagged every deliberate trade the picker made — **2,783 false alarms per
20,000 pools**, against 790 real misses. Judging on junctions where the picker ranks on
motorway-then-junctions is the same category error as judging a backroad against a freeway, one
level down. A warning that cries wolf on correct screens is how the real ones stop being read, so
this would have cost more than it caught.

And sharing the function is not enough either — the definition has to be set-independent.
`_pick_rally` is handed the routes still unclaimed and `is_thin` the three finished cards, so any
threshold derived from the argument gives the two different answers over their two different sets.
Three versions were measured over 20,000 random pools before one held: a floor at the least-motorway
member disagreed **535** times, an absolute ceiling above that floor **680**, an absolute threshold
falling back to the whole list when empty **601**, and a plain `motorway_share <= 0.25` **zero**.
Reaching condition 3 means condition 2 did not fire, so The Rally is a backroad and is therefore
always inside the set it is judged against — which is what lets the `min()` drop its `default=`.
Because the two now share a ranking as well, condition 3 can only fire when a persona claiming
*earlier* took the road that would have made the better Rally, which is exactly the screen worth
reporting: anything still unclaimed at The Rally's turn already lost to it under this comparison.
That narrows it further than it first appears — the earlier claimant can only ever be **The Short
Way**. In town order The Expressway claims *after* The Rally, from a subset The Rally has already
minimised over `_rally_key()`; in motorway order its pick is above the 0.25 ceiling and so is not in
`_backroad_band(cards)` at all. Measured over 30,000 pools, condition 3 fired 3,138 times and was
attributable to The Short Way **3,138 times out of 3,138**. It is silent about The Expressway
because the picker is correct rather than because it is blind: reverting the picker to junctions
alone makes it fire on The Expressway 2,142 times, and restoring the decide-once claim order 672.
Any future change to how The Rally is chosen has to move both helpers together, and has to keep
membership and rank properties of the route rather than of the list it arrives in.

Sharing one ranking does create the blind spot it looks like it should — two routes straddling a
bucket boundary by a hair, where the picker prefers the lower bucket and the judge agrees it was
right. It is real and negligible: of 19,355 full houses with a backroad Rally, 777 (4.0%) put The
Rally more than 1 junction/km above a peer that `is_thin` stayed quiet about, but only **2 (0.01%)**
involved a motorway difference small enough that both `% motorway` chips round to the same whole
number. The other 775 are trades the driver can read straight off the two chips. The rate stays
below 0.04% at every step from 0.01 to 0.25, so it is not a reason to retune.

**It still fires on a trip where The Short Way is genuinely the quietest road, and that is correct.**
On a half-mile hop there may be only three roads, and the shortest of them is also the one with the
fewest junctions. No assignment makes both cards true — checked by hand over all 3! assignments —
because The Short Way's claim is an objective fact and The Rally can only have that road by making
its neighbour a lie. The screen really is not three honest choices, and saying so is the whole job of
this predicate. It is not a defect to chase with more candidates.

**A thin screen still pays `PERSONA_MULTIPLIER`, deliberately.** The obvious follow-up is to withhold
The Rally's 1.25× when `is_thin` fires. It was considered and rejected, but only once the inversions
were gone — and the order matters. Measured over 20,000 pools, the flagged screens broke down as
**71%** "The Short Way is genuinely the quietest backroad", **11%** "The Expressway is holding a
quieter backroad", and **18%** other. That 11% was the reviewer's real objection: there The Rally was
not the harder road, it was simply the worse one, and the multiplier was unearned. All three faults
above take that class to zero. What is left is a driver who took a genuinely longer, slower road on
the screen they were shown, which is exactly what the multiplier is for; withholding it would punish
them for a shortage of roads they had no part in. **The failure worth preventing was the inverted
Rally, and it is prevented at the source — in `_claim_order()`, `_backroad_band()` and
`_rally_key()` — rather than patched at the scoreboard.** Re-open this only if that 11% comes back.

The 71% is also why "a rising rate of this log line" is a weaker signal than it looks: most of it is
a structural constant that no claim order can fix, because The Short Way's claim is objective and
must go first. It is the *change* in rate that means something, not the level.

The warning exists because this class of failure is silent by construction: a bad screen still
renders, still returns 200, and still lets you drive. Both faults above shipped and survived
releases. A rising rate of that log line is the only signal that the pool needs another lever.

---

## 12. PWA

- `manifest.webmanifest` with `scope` and `start_url` both `/legalrally/`, `display: standalone`,
  maskable icon.
- The service worker caches the **app shell only** — HTML, the two stylesheets, the script, the icon.
  `/legalrally/api/*` and `/legalrally/config` are explicitly never cached: a routing response carries
  a live traffic estimate, and a cached one would be a lie about the very number the game is built on.
  Cross-origin and non-GET requests are left alone entirely.
- iOS needs `apple-mobile-web-app-capable` and `apple-touch-icon`; both are in `index.html`.
- **Install prompts only appear top-level**, so inside the launcher iframe the drive screen nudges the
  driver to the **Full view** button (`#app-open`) in the masthead.

---

## 13. Environment variables

| Variable | Required | Purpose |
| -------- | -------- | ------- |
| `HERE_API_KEY` | for live routing | routing, autosuggest, revgeocode. **Server-side only** |
| `HERE_MAPS_JS_KEY` | for map tiles | Maps API for JS 3.2. Reaches the browser; restrict to trusted domains |
| `HERE_REFERER` | no | the origin the server declares to HERE. Unset ⇒ `https://appbunker.org/`. Only matters when the routing key is referrer-restricted — see §3 |
| `AZURE_SPEECH_KEY` | for neural voice | Azure AI Speech. **Server-side only** — the browser receives MP3, never a key and never a token. Already set on the App Service for the Translator, so LegalRally inherits it |
| `AZURE_SPEECH_REGION` | for neural voice | `centralus`. Both halves are required; either one missing ⇒ `voice:false` |
| `LEGALRALLY_VOICE` | no | the neural voice name. Unset ⇒ `en-US-AvaMultilingualNeural`. Exists so a region that retires a voice cannot take guidance down with it |

All of these are listed in `.env.example`. Set them in the repo-root `.env`, the machine's golden
env file (`%OneDrive%\Phu\g\copilot\.env` — see AGENTS.md, "The golden env file"), **and** on
the App Service, or the app will work locally and be demo-only in production:

```powershell
az webapp config appsettings set --resource-group PhuWebApp --name AppBunker2 `
  --subscription 'MSFT Employee 150 with limit' `
  --settings HERE_API_KEY=<...> HERE_MAPS_JS_KEY=<...> HERE_REFERER=https://appbunker.org/
```

Sign-in reuses the platform's Google OAuth (`webapp/auth.py`) — LegalRally adds no auth of its own.
The database reuses `DATABASE_URL` — no new connection string.

---

## 14. Known gaps

- **`signature_for` rounds to 3 dp (~111 m).** Two drivers straddling a rounding boundary on the same
  commute get separate leaderboards. A grid-snap with neighbour matching, or clustering by proximity,
  would fix it; the flat hash was chosen because it needs no extra state and no migration.
- **Runs are process-local**, so the App Service must stay on one worker and one instance. Moving run
  state to Redis (or reconstituting geometry from `polyline` + `spans_json` per request) is the way
  out.
- **The nav map is north-up.** Raster tiles (`P2D`) were chosen over vector for reliability on
  phones, and heading rotation is a vector-only feature. The driver's arrow rotates instead.
- **The first search of a session has nothing to bias it, so it searches the world.** With no fix
  and neither box filled, `/api/suggest` falls through to the geocoder with a bare `?q=`. Exact
  input is fine — "Space Needle", "10 Downing Street, London", a full street address all resolve
  correctly — but a generic name is not: typing "Redmond Town Center" as the very first thing
  matched a *city centre in Fujairah, UAE*. Once either box holds a place the other is biased by it,
  so this only bites the first field a driver touches when geolocation has failed. Biasing by
  browser locale or timezone would narrow it; nothing does today.
- **Map tiles cost HERE transactions.** A following map pulls tiles continuously, so a map-heavy
  drive consumes far more of the Base Plan's (undocumented) monthly quota than routing does — and
  the route cards now build **one map per card** rather than one shared preview, so planning costs
  roughly three times the tiles it used to.
- **Planning costs three routing transactions, not one.** Three personas need three genuinely
  different roads, and neither `routingMode=short` nor `avoid[features]=controlledAccessHighway` can
  be folded into the `fast` call, so every plan makes all three. The wall clock is unaffected (they
  run concurrently, 0.6 s measured) but the quota is not — this is a **50% increase** over the
  two-call version, taken deliberately because a screen offering one card is not the product. The
  extra alternatives are free; only the extra *call* is billed. If the Base Plan turns out to be
  tight, the honest lever is to drop a whole persona rather than to fake it from the `fast`
  alternatives, which is the thing that made "The Gridlock" a poor card in the first place.
- **A failed plan still spends all three transactions.** `pool.shutdown(wait=False)` returns the
  `fast` error to the driver without joining the `short` and backroad workers, but it does not
  *cancel* them: they are already running, so their requests go out and their replies are discarded.
  That is the trade — the driver never waits for calls the error made pointless, and HERE is billed
  for them anyway. It also means **two** stray calls outlive the response, which is a real hazard for
  any test that asserts an exact call count; `check_lr_here.py` has a `note_abandoned`/
  `await_abandoned` pair for exactly this, and spent a debugging session earning it. It waits for
  *both* siblings — an earlier version waited only for `short`, which was correct when `short` was
  the only abandoned worker and became a race the moment the backroad call went unconditional.
- **The Rally's "fewest junctions" is a proxy for decisions, not a count of intersections.** HERE
  returns no intersection or traffic-signal data, so `RouteOption.junctions` counts maneuvers, and a
  crossroads you drive straight through produces no maneuver. A twenty-signal high street therefore
  scores as well as an empty lane. Getting this right needs a road-network data source we do not
  have; the band-then-junctions pick in `_pick_rally` is the best available approximation.
- **`routingMode=short` is unmeasured outside the cities it was tried in.** Shortest-distance
  routing can favour oddly small roads, and nothing checks that The Short Way is *pleasant* — only
  that it is short. Verified sane in Seattle, Dallas, London and Sydney; that is the whole sample.
- **The two tile paths need two different suites, and always will.** `check_lr_map.py` can only ever
  exercise the *proxy*, because `_tile_base()` picks the proxy precisely when the host is one HERE
  will not accept — which localhost is. `verify_prod_maps.py` and `verify_prod_render2.py` are the
  only things that exercise the direct path. Run them after a deploy; nothing local can stand in.
- **Telemetry is written but nothing reads it automatically.** `GET …/telemetry?summary=1` has to be
  asked for by run id; there is no dashboard, no alerting, and no aggregation across runs. That is
  deliberate for a first cut — the question was "why did this drive feel wrong", which is per-run —
  but "are turns generally late on Android" needs a query nobody has written.
- **Nothing prunes `legalrally_telemetry` on an age window.** The per-run cap of 4000 rows bounds a
  single drive, not the table.
- **Live HERE is exercised and working.** Verified end to end: traffic-aware ETAs (a 2.2 km Seattle
  trip came back 594 s against a 428 s freeflow — a real +166 s of traffic), real turn-by-turn text,
  real per-segment limits (11.11 m/s = 25 mph on city streets), persona classification on real
  geometry, and a real non-simulated run recorded to the database. Both keys are referrer-restricted,
  which is why `HERE_REFERER` exists — see §3.
- **Voice is synthesised on demand, so it needs the network at exactly the wrong moment.** Guidance
  is Azure AI Speech neural TTS fetched from `GET …/api/say` (§6), prefetched one instruction ahead
  and cached in memory and in the browser's HTTP cache — but a *first* hearing of a phrase in a dead
  spot falls back to the browser's `speechSynthesis`, which sounds markedly worse, and if that is
  missing too the turn passes in silence. Nothing pre-warms the whole route's phrases into the
  service worker at Start, which is the obvious fix and is not done. Cost is per synthesis on a cold
  cache; there is no budget cap beyond `MAX_CHARS` and the cache.
- **Nothing prunes `legalrally_run_samples` on a retention window yet.** The per-run cap of 600 bounds
  it, but there is no background job removing old breadcrumbs.
- **No unit conversion setting is exposed.** `profiles.units` exists and defaults to `metric`; the UI
  always renders metric.
- **A driver who never signs in is invisible.** Their runs are stored with `user_sub` null and cannot
  appear on any board — deliberate, but there is no "claim my anonymous runs" path.

---

## 15. Verification

Nine suites, in the session artifacts folder, **461 checks** total (100 + 36 + 65 + 34 + 68 + 47 + 34
+ 62 + 15), plus **79 production checks** in three more that only mean anything against the deployed
site. Nine further suites want a live HERE or Speech key, or a lot of seconds, so they are run on
demand rather than every time: `check_three_options.py` (**50**, six real trips, and it takes a base
URL so it runs against production too), `check_rally_drift.py` (**9**, the A/B behind §5),
`check_drift_controls.py` (**11**, the negative controls below), `check_reroute.py` (**15**, the
reroute endpoint end to end), `check_reroute_ui.py` (**10**, the reroute and voice reproduction
in a real browser), `check_reroute_late.py` (**7**, the run-lifecycle guard),
`check_voice_retry.py` (**22**, the retry gating), `check_six.py` (**35**, the six-change request
below), `check_footer.py` (**35**, the platform-wide colophon removal) and `check_review2.py`
(**24**, the two review findings on that change, each with a negative control) and
`check_drain.py` (**9**, the closing-batch ordering, with a control and a deadlock guard).
`check_voice.py` (**17**) covers `/api/say`. `check_safearea.py` (**44**) covers the Dynamic Island
insets across every app. Re-run them after any change. Everything above, run
together, is **749**.

**Tally the passes and compare the total to the number above, every time.** A suite that never ran
prints nothing and a harness that counts nothing reports no failures, so a broken *runner* is
indistinguishable from a clean run unless the count is checked. This has happened twice, both times
in the shell rather than the tests: once from `"$dir\$n.py"` parsing as a property access on `$n`
(write `${n}`), and once from a loop using `$f` for the fail count while `$dir` was called `$F` —
PowerShell variable names are case-insensitive, so the first iteration overwrote the folder path
with `0` and every later suite silently reported `pass=0 fail=0`. Two other things the runner has to
get right: the suites are split across two virtualenvs (`webapp\.venv` has Flask but not Playwright,
`%TEMP%\ptenv` the reverse — `check_lr_telemetry.py` imports `app`, so it needs the *app* venv), and
they use two markers, `[PASS]` and `[ok]`, so counting only one undercounts by more than half.

The venv split bit again while verifying the review fixes: `check_rally_drift.py` and
`check_drift_controls.py` were run in the Playwright venv, where they import nothing they need, and
both reported `pass=0 fail=0` — a line that scans as success in a table of passes. **Zero is not a
pass.** The runner now prints the last few lines of any suite that scored nothing.

| Suite | Covers | Needs a key? |
| ----- | ------ | ------------ |
| `check_legalrally.py` | polyline round-trip against HERE's reference vector, persona classification (**that The Short Way really is the shortest, that The Rally has the fewest junctions per km, and that three distinct routes cast three distinct personas rather than collapsing onto one card**), all three `is_thin` conditions — including that a freeway with almost no junctions per km must not make a genuine backroad Rally look thin, and that a Rally *more motorway-ish than the card beside it* is thin however few junctions it has — **the claim order, on both pools where it went wrong: no motorway anywhere, and motorway present but only on the route The Short Way takes**, **that an uncast candidate cannot move the band The Rally is judged against**, **that The Rally never lands on the more motorway-ish road when a quieter-feeling one is free**, and **a 20,000-pool fuzz over twelve invariants `classify()` must hold on any input at all** — distinct personas, distinct routes, the right count, display order, no card both shown and borrowed, every persona accounted for, nothing raised, no *avoidable* inversion on any pool, picker and judge agreeing on the band, The Rally never in a higher motorway bucket than The Expressway, no meaningfully-beaten Rally left unreported, and no correct screen falsely flagged — scoring and void rules, the full API loop end to end, and that the target survives a re-route | no — it blanks `HERE_API_KEY` before importing `app`, so it always tests the demo path even on a machine that has live keys |
| `check_lr_db.py` | every table against live PostgreSQL — profiles, routes, runs, samples, friends, leaderboards, streaks, stats — including that a demo run cannot extend a streak | no |
| `check_lr_here.py` | every live HERE request parameter, with `requests.get` stubbed: no `departureTime`, `maxSpeed` not `speedLimit`, `controlledAccessHighway` not `motorway`, `alternatives` ≤ 6, `apiKey` as a query param, the `Referer` header, the 401→502 message, **that a plan always asks all three questions — `fast`, `short` and backroad — and that every one of them asks for alternatives, because alternatives cost no extra request**, **that a failed `fast` call answers the driver without waiting for its siblings** (asserted against a deliberately slow stub, so the `with ThreadPoolExecutor(...)` form cannot come back), that a failed *backroad* call still serves routes while a failed *primary* call does not, that search is biased when there is a point and **falls through to the geocoder when there is not**, and the 409 `demoOnly` refusal | no |
| `check_lr_live.py` | the real HERE service: that the keys work, that the `Referer` is what makes them work, real traffic-aware targets, a real backroad Rally, real `maxSpeed` limits, a real recorded run, real biased search, and **real unfocused search** — a place name and a plain street address with no `lat`/`lng` at all, the path that was silently 400ing | **yes** — skips cleanly with none set |
| `check_lr_browser2.py` | a real headless Chromium driving the whole game: consent overlay actually gates, autosuggest and destination picking, three route cards **named and ordered the way the picker promises, read from `data-distance`/`data-junctions` rather than from localised display text**, that **each card is a different persona** and that no tagline stutters its article (`Also the The Rally`), a full simulated drive, the pace indicator flipping colour, the result screen, launcher framing, the **motion lock genuinely making both address boxes `readOnly`**, and zero console errors | no — but it adapts, exercising real autosuggest and a live drive when a key is present |
| `check_maneuver.js` (Node) | the maneuver card, old logic and new side by side over a synthetic route: that the **old** logic swaps the instruction 14 m before the junction, that the new one counts down through it, that `cumDistance == 0` on the depart instruction does not pin the card, and that it never overruns arrival | no |
| `check_lr_telemetry.py` | the telemetry table, store and API against live PostgreSQL: every event kind, unknown kinds dropped, the per-run cap, batch truncation, the ordered read-back, and **every fault class `_concerns()` can report** — each one provoked with a synthetic trace and asserted, plus a clean trace diagnosed as clean | no |
| `check_lr_map.py` | a real headless Chromium with the real `HERE_MAPS_JS_KEY`: that Maps JS loads, tiles return 200 (through the dev proxy), **every route card paints its own map** with real height and `© HERE`, **each card's own route is really drawn on it, proved in pixels**, **each card frames its route end to end, proved by both pins being in the DOM**, card maps let a vertical scroll through them, selecting a card does not scroll the page, the nav map follows, dragging releases follow, Recenter resumes it, the instruction advances and **never goes backwards**, telemetry reaches the database, fewer than 5 % of fixes are rejected on a clean drive, and the run is diagnosed as clean. It then plans a second drive **from Dallas**, deliberately nowhere near any constant in the code — see below | **yes** — needs `HERE_MAPS_JS_KEY` |
| `check_lr_origin.py` | the typeable origin, mostly with geolocation **denied** — that the dead-end placeholder is gone and the note says what to do, then four ways to start: pick from the list, type and press Find without picking, type coordinates, and override a perfectly good fix. Then the traps the search layer can fall into: tabbing into a suggestion list must not close it under the focus that just arrived, Enter must choose, pressing Find inside the debounce window must cancel the pending search, and re-searching must rebuild the same maps rather than stranding them | **yes** — needs `HERE_API_KEY` |
| `check_reroute.py` | `POST /runs/<id>/reroute` end to end against live HERE: that it answers with a *different* polyline, its own maneuver list and its own profile, that `rerouteCount` increments, that a **second** reroute from a different point also succeeds and differs again, and — the one that matters most — that `targetSeconds` does not move | **yes** — needs `HERE_API_KEY` |
| `check_reroute_ui.py` | the reported drive-screen faults, in a real browser on a real non-simulated run with geolocation driven off route. Forces one reroute to 502, then asserts a **later one still fires** — the exact regression, which before the fix left 29 further off-route fixes producing nothing at all. Then that the map line is redrawn (`LRMap.setRoute` is wrapped and counted), that the turn card changes, that reroutes are rate-limited rather than fired every third fix, and that guidance is spoken by `/api/say` with **zero** `speechSynthesis` fallbacks. Takes `control` as a second argument to run the same drive with no forced failure, which is what proved the apply path was never at fault | **yes** — HERE and Speech |
| `check_voice.py` | `/api/say`: real MP3 bytes with a valid frame header, `audio/mpeg`, a cacheable response, that a cache hit skips the synthesis (**measured against the round-trip floor**, not a fixed ratio — see below), that different text synthesises separately, clean 400s on empty and over-long input, that SSML-hostile punctuation (`Rue de l'Église & 5th <Ave>`) is escaped rather than fatal, and — in a subprocess with the key stripped — that the module reports itself disabled and refuses cleanly instead of crashing | **yes** — falls back to testing only the 503 path with none set |
| `check_reroute_late.py` | that a reroute resolving **after** its run has finished cannot redraw a destroyed map or bank distance onto a dead run. Holds the finish POST so the run sits finished-but-not-cleared — the only window in which the bug exists — then releases the reroute inside it. Carries a negative control that patches the old `!run` guard back into the served bundle and asserts it **does** redraw, so the test is known to be able to fail | **yes** — HERE |
| `check_voice_retry.py` | that only a refused *voice* is retried. A timeout tries one voice and costs one interval; a 400 retries the fallback and returns audio; 401, 429 and 503 each try once and propagate; a refused fallback cannot loop; and `_synthesise` surfaces the HTTP status that decides all of it. The negative control restores the ungated retry and measures it taking **two** intervals (0.80 s against 0.40 s) | no — `_synthesise` is stubbed |
| `check_six.py` | the six-part change in a 390×844 phone viewport: no colophon on four apps; **picking a destination plans the drive with no further tap** (asserted as *exactly one* `/api/routes` call, so an auto-find that also leaves the button armed would fail); the 10% buffer proved **from the real planning response body** via `page.route` + `route.fetch`, not from a stub, and proved to be *slack* rather than a relabelled estimate by comparing `targetSeconds` to `routedSeconds`; the drive screen not scrolling the document and its **last** element being on screen; the Plan and Reset-timer buttons; Reset timer abandoning the old run and locking a new one **with the same target but a restarted countdown**; the scroll lock being released on the way out; the destination surviving a return *and a reload* while triggering no search; and a forced 45 m/s drive raising a **warning** that leaves the run active | **yes** — HERE |
| `check_footer.py` | the colophon removal across **every** app on the launcher, not just LegalRally: each serves 200, carries no `.colophon`, logs no console error, loads every asset, and still leaves room under its last element. The last one is the real assertion — the failure mode was never a 500, it was an app that leaned on `.colophon`'s `margin-top: 4rem` for its bottom spacing and now ends flush against the viewport | no |
| `check_review2.py` | the two bugs review found in the six-change work, each with a negative control that patches the fix back out of the served bundle and asserts the bug **does** happen. **A:** holds Reset timer's `POST /runs` open, walks out via ← Plan inside the window, and asserts the driver stays on the plan screen, the exits were disabled while it was in flight, and the orphaned run was finished server-side; the control asserts the unguarded reply *does* drag them back into the drive screen. **B:** forces sustained speeding until the warning latches, then drives off route, and asserts the route banner replaces it and survives every paint cycle; the control asserts an unprioritised `warn()` eats it — and that it is eaten so completely the banner is **never observable at all**, which is the finding, not a flaw in the test. Both halves assert the scenario really occurred (the round trip was held, the reroute really was attempted), so neither can pass vacuously | **yes** — HERE |
| `check_drain.py` | that the closing sample batch reaches the server **before** the run is closed. Holds every `POST /samples` open for 2.5 s so the race is decided by ordering rather than by latency — the same latency that hid the bug on 127.0.0.1 and exposed it on appbunker.org — then presses Reset timer and asserts the finish started only after the batch came back `200`. The control patches the fire-and-forget form back in and asserts the finish overtakes it and the batch comes back **410**, so the failure is pinned to the ordering and not merely to a status code. A third part drives a simulated route to arrival, guarding the deadlock the fix could have introduced: `finish()` is called from *inside* a sample reply, so it must not wait on a promise that has not settled | **yes** — HERE |

`check_lr_live.py` is the only one that spends HERE routing transactions, and the only one that can
catch a key being revoked, re-restricted in the console, or out of quota — none of which involve a
code change, so nothing else would notice until a driver did. Run it after any credential change.

`check_lr_map.py` is the only one that renders a map locally, and it is worth keeping honest about
what it does **not** cover: it always exercises the tile *proxy*, because localhost is not on HERE's
allowlist and `_tile_base()` therefore always chooses the proxy locally. The production path needs
its own two suites, run against the deployed site:

| Production suite | Checks | Covers |
| ---------------- | -----: | ------ |
| `verify_prod_maps.py` | 32 | the thing that cannot be tested locally at all — that `data-tile-base` is **empty** on `appbunker.org`, that a tile 200s straight from HERE with the browser's own referrer, and that the dev proxy **404s** there. Plus no forced `Referrer-Policy`, telemetry round-tripping through the production database, unknown kinds dropped, and a deliberately-backwards trace being reported as a regression in plain English |
| `verify_prod_render2.py` | 39 | a real headless Chromium against production: every card map painting with **zero** tiles through the proxy, `© HERE` on each, **each route drawn on its own card, proved in pixels**, the geocoder answering with no bias point, the driver marker, follow/drag/Recenter, the maneuver card advancing over real HERE geometry, and a live drive's telemetry diagnosed clean |
| `shot_prod_three.py` | 8 | the whole complaint, end to end and as a person sees it: plan the reported trip on production and assert **three** cards with three different names, no doubled article, nobody borrowing a name, The Expressway holding the most motorway, The Rally no more motorway-ish than it, a canvas per card and six A/B pins. Writes a screenshot of `#lr-options`, which is the only artefact that shows all three route lines drawn at once |

Between them they are the only evidence the production tile path works, since `_tile_base()` selects
it precisely when the host is one HERE accepts — which a development machine never is. Run them
after every deploy that touches the map.

### A guard that has never failed has not been tested

Three separate defects in the picker got through a green fuzz, and each time the reason was the
same: the invariant was written in the shape of the fix rather than the shape of the promise.

- `rally_inverted` was first scoped to pools with no motorway anywhere — *exactly* the set the claim
  order fix handled — so it could not fail, and missed that a trip whose only motorway sits on the
  shortest route still inverted 2.4% of the time.
- It was then stated on junctions per kilometre, which was the objective the picker used *before*
  `_rally_key()`. Against the current picker that counts 193 deliberate trades per 20,000 as
  violations; against the previous one it could not see the motorway drift at all.

So every guard here is paired with a **negative control** that reverts its own fix and re-runs the
whole fuzz, asserting the guard fails and that a fault on one side of the picker/judge boundary does
not land on the other side's guard. `check_drift_controls.py` runs three:

| control | mutation | fails | leaves at zero |
| --- | --- | ---: | --- |
| A | `_pick_rally` ranks the band on junctions alone | `rally_drift` 679/20,000 | every judge-side guard |
| B | `is_thin` condition 3 judges on junctions alone | `overreported` 2,783/20,000 | every picker-side guard |
| C | the claim order is decided once, against the whole pool | `rally_inverted` 51/20,000 | `rally_drift`, and both judge-side guards |

`check_rally_drift.py` is the A/B behind the numbers in §5.

Control C is there because of control A. Under A the two picker-side guards fire on *identical*
pools, which looks exactly like one of them being redundant — and "they state one defect from two
directions, the driver's (*the `% motorway` chip contradicts the copy*) and the assignment's
(*another card would have made a better Rally*)" is an explanation, not evidence. Coincidence under
a single control is that control having one failure mode. **A second mutation is what settles it:**
restoring the round-2 defect is completely invisible to `rally_drift` and is caught only by
`rally_inverted`, so merging the two would lose a real class of fault. Prefer the separating
experiment to the plausible story.

**Write the invariant from the promise, run the control, and only then believe it.**

### A cache test measures the network unless you make it measure the cache

`check_voice.py` asserted `warm < cold / 2`. On localhost that is 0.86 s against 0.024 s and passes
enormously. Against production the same working cache measured **0.70 s cold, 0.38 s warm** and
*failed* — because a warm hit there is almost entirely round trip, so the ratio was measuring the
distance to Azure, not whether synthesis was skipped.

Fixing the threshold would have been the wrong move. The test now times a trivially cheap request
(`/legalrally/config`) on the same connection to get the **network floor**, and asserts the cache hit
saves most of `cold - floor` — the part that actually was synthesis. Production: 0.89 s cold,
0.235 s floor, so 0.65 s of synthesis, of which a hit saves **0.62 s**. Localhost: 1.00 s of
synthesis, 1.00 s saved. One assertion, honest in both places.

Then the corrected test passed for the wrong reason, which is the more dangerous half of this
story. The server cache is process-wide and outlives a test run, so the fixed phrase
"Turn left onto Main Street." was **already cached** from an earlier run: the "cold" request came
back in 0.22 s against a 0.222 s floor — *negative* synthesis time — and both cache assertions
passed with nothing whatsoever to prove. The give-away was in the detail string, not the verdict.

Two rules came out of it, and they generalise past this suite:

- **Make the cold input unique per run** (`uuid4` in the phrase). It costs one real synthesis per
  run, which is precisely the thing being measured.
- **Assert the precondition too.** `the cold request really did synthesise` (`cold - floor > 0.1 s`)
  fails loudly instead of letting the two checks that depend on it pass vacuously. A test whose
  setup silently no-ops is worse than no test, because it reports green.

### `time.sleep()` does not pump Playwright's sync dispatcher

Worth its own note because it fails as a *false pass*. `check_reroute_late.py` holds a route open
by stashing it in a handler and never answering, then waits for the handler to fire:

```python
while held.route is None and time.time() < deadline:
    time.sleep(0.2)          # WRONG — the handler can never run
```

In the sync API, route handlers are dispatched on the calling thread while it is inside a Playwright
call. A bare `time.sleep()` is not one, so the loop spins for its full deadline, the handler runs
later during the next `evaluate`, and the test concludes the request "was never made". The symptom
is a *diagnostic* check failing while the checks that depend on it pass, which reads like a broken
assertion rather than a broken wait. Use `page.wait_for_timeout(ms)`, which pumps.

### The control is what tells you which half is broken

Three faults were reported together — the map line not updating on reroute, the turn card not
updating, and the voice dying — and the tempting reading is three bugs in three places. The
reproduction is only half of the evidence needed to reject that.

`check_reroute_ui.py` therefore runs the *same drive* two ways. With a reroute forced to 502:
**0 further reroutes, 0 map redraws, a frozen card.** With nothing forced: **9 map redraws and a
card that changes.** The second run is what proves the entire apply path — `buildRoute`,
`LRMap.setRoute`, `startNav`'s `group.removeAll()` and rebuild, and the server endpoint — was
already correct, and that two of the three reports were one defect in the *trigger*, one character
wide. Without it the obvious next move is to go reading `lrmap.js` for a redraw bug that does not
exist.

The control paid for itself a second time. It measured **9 HERE requests in 45 seconds** for a car
merely parked off route — a real defect that the *fixed* trigger would have introduced, invisible
in the failing run because the failing run never got that far. Hence `REROUTE_MIN_MS` and the
backoff. **Run the control even when the reproduction already told you what you wanted to hear.**

One more thing that run got right: it asserts guidance was spoken by counting `/api/say` requests
**and** stubbing `speechSynthesis.speak` to prove the count of fallbacks is zero. Asserting only
that the request was made would pass even if decoding or playback threw, which is precisely the
"works but is silent" failure being fixed.

### Proving a route is drawn takes pixels, not the DOM

Worth stating plainly, because the obvious check is wrong and wrong *silently* — it returns zero on
a page that is working perfectly, which reads as a broken feature and sends you looking in the wrong
place. `lrmap.js` pins `H.Map.EngineType.P2D`, and P2D paints map objects into a `<canvas>`:

- **There is no route in the DOM.** `card.querySelector('svg polyline')` finds nothing. The only
  `<svg>` inside a card map is HERE's own logo — two `<path>`s filled `#0f1621` and `#fff`.
- **The canvas cannot be read either.** `getContext('2d')` on HERE's canvas returns `null`, so
  `getImageData` throws a `TypeError` before cross-origin tainting is even a question.
- **Screenshot the card instead.** Playwright's element screenshot is engine-agnostic, immune to
  tainting, and measures what a person actually sees. `lr_paint.py` holds the helper.
- **Counting colours proves two things at once.** Each persona is stroked in its own colour
  (`shortest #e0a800`, `rally #2ea043`, `expressway #4c8dff`), so the count says both that the line
  was drawn *and* that the card drew **its own** route rather than sharing one map. Measured on
  production: the Short Way card held 858 amber pixels against 27 of anything else, the Rally card
  322 green against 50.
- **Test the ratio, not a bare threshold.** Every card carries a few dozen pixels of the
  destination marker's blue, so "any expressway-coloured pixel means the expressway route is here"
  is false. `lr_paint.py` requires the card's own colour to be at least 120 pixels and at least 3×
  anything else.
- This is why each card carries `data-persona`: the check has to know which colour to expect, and
  parsing the display heading would pin the test to copy rather than to data.
- **Pixels cannot tell you the fit is right, though** — the middle of a route stays in frame even
  when the fit has failed entirely. For that, count the pins. See the next section.

### Never let a test fixture be the code's fallback value

The card-map fit shipped broken and stayed broken through two releases with a suite of 394 checks
passing over it. The bug is described in [§5](#5-the-game-loop); the *reason nothing caught it* is
worth its own heading, because it is a mistake that can be repeated in any app in this repo.

`makeMap()` centred on `47.62, -122.35` — Seattle — when it was given no centre. Every browser suite
set `geolocation` to `47.6205, -122.3493` — Seattle. So when the fit failed completely and the map
stayed on its fallback, the map still showed the right city with the route roughly in frame. Every
assertion passed, and each one passed *for the wrong reason*. Reproducing the fault took no
cleverness at all once the coincidence was noticed: plan a drive in Dallas and the route is nowhere
to be seen.

Three habits come out of it, in order of usefulness:

1. **Pick fixtures that share nothing with the code's constants.** `check_lr_map.py` now plans a
   second drive from Dallas to Fort Worth for exactly this reason, and it is the check that would
   fail first if the fit regressed.
2. **Make the fallback itself informative.** `addCard()` passes the route's own start as the initial
   centre, so a failed fit now degrades to "the top of this drive" — visibly wrong in a useful
   direction, rather than plausibly right.
3. **Assert the property, not a symptom of it.** "Some of this route's colour is on this card" is a
   symptom. "Both endpoint pins are in the DOM" is the property — HERE culls a `DomMarker` that
   falls outside the viewport, so it is a direct statement that the whole route is framed.

### A test that swaps a global stub must account for work the code deliberately abandoned

`plan()` answers a failed `fast` call without joining its `short` and backroad siblings, which is the
correct behaviour and is [asserted](#15-verification). The consequence is that the abandoned workers
are still running when the response is written, and they call `requests.get` some time later — by
which point a suite that stubs that global has moved on and installed the *next* stub. The stray
calls land in the next test's log.

It cost a real debugging session, because the symptom is a call count that is too high by one with
nothing in the code under test to explain it, and it moves depending on thread scheduling. The fix
is not to weaken the assertion to `>= 3`: an exact count is the only thing that catches a duplicated
request, which is precisely the fault this app is prone to now that a plan makes three calls. Instead
every stub that can serve a failing plan calls `note_abandoned(params)`, and the test that provoked
the failure calls `await_abandoned()` before the next stub goes in — which doubles as an assertion
that the abandoned calls really were made, and therefore really were billed.

**It has to wait for every abandoned worker, not just one.** The first version tracked only the
`short` call with a single `Event`, which was complete when `short` was the only sibling — and became
a silent race the moment the backroad call stopped being conditional. It now waits on a `Condition`
until every label in `_ABANDONED` has reported. The general lesson is that this primitive's
membership is *derived from how many calls the code makes concurrently*, so adding a concurrent call
means revisiting it.

The general form: **if production code intentionally outlives its response, a test harness built on
a mutable global has to wait for it.** Reaching for a sleep here would have been a flake generator;
the worker signals its own arrival instead, so there is no timing constant to tune.

### Proving a number in the UI means reading the bytes the driver was actually served

The 10% buffer's first assertion read `targetSeconds` back out of the rendered card and multiplied.
That is circular: the card is rendered by the same code being tested, so it would pass just as
happily if the server had applied no buffer and the client had invented one — which is exactly the
bug that matters, because a client-side buffer would show `10:41` on the card and lock `9:43`.

The fix is `page.route(...)` with `route.fetch()` + `route.fulfill(response=response)`: it reads the
**real** `/api/routes` body on its way to the browser and lets it through untouched. Two details
make it the right tool rather than a clever one. Fetching the same URL a second time from page
context would be a *different* traffic snapshot minutes later, so it could prove nothing about what
this driver was shown. And fulfilling with the response object — rather than re-serialising the
JSON — means the assertion cannot accidentally become the thing under test.

The assertion that came out of it is `targetSeconds == round(routedSeconds * 1.1)` on **every**
option, plus `targetSeconds > routedSeconds`, which is what makes it a statement about slack rather
than about arithmetic. `routedSeconds` exists on the option JSON for this reason as much as for the
pace engine's.

### A stale expectation is a fixed test, not a fixed product — but check which one you have

Changing "speeding voids the run" to "speeding warns" broke one assertion in `check_lr_browser2.py`:
`"voids the run" in consent_text`. The tempting move is to delete it. The right move is to look at
the copy first — if the consent gate had quietly lost its safety rule altogether, that same
assertion would fail in exactly the same way, and deleting it would ship a game about speed with no
warning on the door.

It had not; the copy leads with "Speeding is warned, not punished." So the assertion was replaced
with three that state the *new* contract: the gate leads with the speeding rule, it no longer
contains the word "void" anywhere, and it names the 10% slack. That last pair is the useful part —
one asserts the old rule is gone, the other that the thing which replaced it is present. A single
rewritten assertion would have proved neither.

### A negative control that fails may mean the bug is worse than you modelled it

Both of `check_review2.py`'s controls failed the first time they ran, and neither failure was a bug
in the product code.

The first was the harness. Part B needs the server to raise `speedWarning`, and the server only sees
speed on sample POSTs — but `flush()` early-returns when nothing is pending, and a Playwright driver
parked on one coordinate produces almost nothing to send. It looked like the warning never latched;
in fact it was never asked for. **Any test that needs a server reply has to nudge the geolocation
every poll.**

The second was the assertion. The control asserted "the banner did appear, and *then* was eaten",
and the second half passed while the first failed. The banner is overwritten inside a single 250 ms
paint tick, so a 400 ms poll cannot observe it arriving at all — the correct control assertion is
that it was **never observable**, which is a stronger statement of the defect than the one that was
written. The reflex on a failing control is to assume the fix is wrong. Read what actually happened
first: a control can fail because the scenario it describes is milder than reality.

The other rule this suite is built on: **a negative control must also prove the scenario occurred.**
Part A asserts the round trip really was held open before asserting what happened inside it, and
Part B asserts the drive really did go off route and ask for a new route. Without those, a control
that silently never reached the situation would report a clean pass and prove nothing.

### A Playwright locator is a question, not an answer — and a changed product can re-ask it

Adding auto-find broke `check_lr_browser2.py` one release after it was written, and the failure
looked like a product bug: `the target matches what the card promised — 1:09:52 vs 1:09:53`. One
second apart, on the number the whole game is built on.

It was neither the product nor the buffer. The suite picks a destination and *then* taps **Find
routes**, which was necessary before picking planned anything and is now a request for a **second**
plan. `findRoutes()` correctly refuses a concurrent call, so whether the second plan happens at all
depends on whether the first had finished — the intermittency. When it does happen, its re-render
replaces the cards, and `cards.nth(i)` is a **live locator**: it re-resolves against the DOM every
time it is called, so `rally_index` came from one set of cards and `rally.locator(".lr-option-eta")`
answered from the next. Measured directly, the extra tap moved The Rally from `1:12:10` to `1:13:38`.

Two fixes, both worth keeping:

- The suite now **waits for the auto-find instead of racing it** in the live path, and asserts that
  as the contract. Only the demo path — which never picks a suggestion — still taps Find.
- The assertion **captures the card's promise before tapping it**. Re-reading a locator after the
  drive screen is up asks what the DOM says *now*, not what the driver was shown when they
  committed. Capturing first is what makes it a statement about the lock.

The general rule: **when a change makes an interaction implicit, every test that used to do it
explicitly is now doing it twice.** And the way to tell a real 1-second disagreement from a phantom
one is to take the browser out entirely — a direct `POST /api/routes` followed by `POST /api/runs`
on each offer showed card and lock identical on all three, because both call `scoring.target_for()`
on the *same* cached `RouteOption`. They cannot disagree; only two different plans can.

### A loopback round trip is not a network, and it hides ordering bugs completely

`abandonQuietly()` shipped firing `POST /samples` and `POST /finish` in parallel. It passed 35 local
checks, twice, and every one of the 695 in the sweep. Against `appbunker.org` it produced a console
`410 (GONE)` on roughly half of all Reset-timer presses.

The mechanism is ordinary and the lesson is not: on `127.0.0.1` a round trip is about 2 ms and the
two POSTs are issued microseconds apart, so the samples call effectively always lands first. Across
the public internet each leg is 100–400 ms and the ordering is a coin toss. Nothing about the code
is timing-dependent in a way that reads as risky — it is just two calls with no `.then` between
them.

Three things worth carrying:

- **The symptom was almost invisible, which is why it survived a review that found two other bugs in
  the same file.** No error surfaced to the driver, no screen was missing, nothing looked wrong. The
  only consequence was that every abandoned run silently lost its final GPS batch — the very
  breadcrumbs `legalrally_run_samples` exists to keep. A console line was the entire signal, which
  is the case for keeping `no console errors` as a real assertion rather than a formality.
- **A suite that only ever runs against a loopback address cannot see this class of bug.** Running
  `check_six.py` against production — it takes a base URL for exactly this reason — is what found
  it. Do that before believing a change is done.
- **The fix is to make the ordering explicit rather than to make the race less likely.**
  `drainSamples()` returns a promise and both exits chain the finish behind it, so the sequence is
  stated in the code instead of being an accident of latency. `check_drain.py` then makes the race
  deterministic by *holding* `/samples` open for 2.5 s, so it is decided by ordering and not by
  luck — a test that reproduces a race only sometimes is not a test.

The one trap in the fix: `flush()` publishes the **raw** POST promise as `run.inflight`, not the one
carrying its own `.then`. That handler calls `finish()` when the server reports arrival, so
publishing the handled promise would leave `finish()` waiting on a promise whose resolution is
waiting on `finish()`. Part 3 of the suite drives to arrival for precisely that reason.

Verified where it matters: against `appbunker.org`, `check_six.py` went from **34/35** (the `410`) to
**35/35**, and `check_drain.py` passes **9/9** — with its negative control still reproducing the
`410` on the same production server. Fix on → `200`, fix patched out → `410`, same host, same
latency, is the strongest form this proof takes.

### Two constants in the suites were really measurements of a quiet loopback

Running the suites against production a second time failed two checks that had nothing to do with
the change under test. Both were numbers written while pointed at `127.0.0.1`, and both were worth
fixing properly rather than nudging upward until green.

- **`check_drain.py` waited a fixed 90 s for a test drive to arrive.** A test drive replays at 20×,
  so the window has to cover `target ÷ 20` — and the target is a *live traffic-aware* ETA, a
  different number every time it is asked for. Production offered a 2135 s route needing 107 s of
  wall clock. A probe separated the two candidate explanations rather than guessing between them:
  the countdown kept ticking the whole way and arrival came at 100 s with no `410`, so it was the
  window and not the deadlock the fix could have introduced. The suite now reads the ETA off the
  card and sizes its own window from it.
- **`check_three_options.py` asserted every plan finished in under 2 s.** Measuring first showed
  the budget was never really about our code: Seattle trips take 0.4–1.1 s on loopback and
  0.7–1.6 s in production, but Dallas → Plano takes **1.5–1.85 s on loopback** and 1.8–2.3 s
  remotely. The slow trip is slow at HERE, so the check passed locally by 0.15 s and was one bad
  minute from failing anywhere. It is now two assertions, because one number cannot do both jobs:
  the **median** carries the regression signal (an accidental extra HERE round trip costs ~0.5 s on
  *every* trip, so it moves the median immediately) and the **worst case** gets a budget sized from
  the measurement, with the network leg added back for a remote base.

The general point: **a latency budget written against loopback is a measurement of your own machine,
not a contract.** When one fails, measure the distribution before changing the number — otherwise
you cannot tell a real slowdown from a constant that was always wrong, and the number you pick to
make it green protects nothing.

### `viewport-fit=cover` is a promise the CSS has to keep

The platform viewport has always carried `viewport-fit=cover`, and AGENTS.md described it as
"lets standalone apps use `env(safe-area-inset-*)`". No app ever did. What the flag actually does
is stop iOS letterboxing the page and start drawing it at the **physical** top of the display, so
every top-anchored surface moved *up*, underneath the Dynamic Island. The sign-in pill sat at
`top: 0.7rem` — y=11 to 42 on an iPhone 15 Pro, inside the island's own 11–48 band, so it was not
merely clipped, it was entirely behind the camera. So were `#lr-back` (the driver's way out of a
live run), the consent gate, the MeetingApp header and the reader's close button.

Two things make this class of bug worth a note of its own.

- **Nothing we can run could see it.** Chromium reports `env(safe-area-inset-*)` as `0` because
  there is no device to ask, so the whole safe-area system is a no-op in every headless check, on
  every CI runner, and in every desktop browser window. `check_lr_browser2.py` had been measuring
  this exact pill for weeks and was right every time. The bug existed only on hardware nobody was
  testing on, which is precisely the hardware the app is for.
- **The fix is testable only if it is indirected.** Writing `calc(0.7rem + env(safe-area-inset-top))`
  at each site is correct and permanently unverifiable. Defining `--safe-top` once on `:root` and
  writing `calc(0.7rem + var(--safe-top))` is the same CSS on a phone, but a test can override the
  token and assert each surface moved by exactly that many pixels. That turned an untestable style
  change into 44 measured checks, including a control that reproduces the original collision and a
  CSSOM lint that fails if a future `position: fixed` rule sets its own `top` without the token.

The generalisation: **when a platform flag changes the coordinate system, every existing offset
becomes wrong at once — and if the flag's effect is invisible to your test tools, the size of the
blast radius is not discoverable by running them.** Find the surfaces by asking what escapes the
shared container, not by looking for what broke.


---

## Speech runs on a pool (primary + backup)

Spoken turn-by-turn guidance (`GET /legalrally/api/say`) is served by **`voice.py` (server-side synthesis, MP3 to the browser)**, which holds no key of its own: it is a thin wrapper over the
platform pool in **`webapp/speech_pool.py`**. That pool holds two interchangeable Azure AI Speech
resources and moves between them by itself.

| Role | Resource | Region | Subscription |
| ---- | -------- | ------ | ------------ |
| primary | `PhuAzureSpeech` (`AI-Hub`) | `centralus` | MSFT Employee 150 with limit |
| backup | `SpeechCentralUS` (`AI_150NoLimit`) | `centralus` | 150 credit with pay, no limit |

**This is a repair, not a precaution.** The primary's subscription is disabled, so its `issueToken`
answers **401** — measured, not assumed. Before the pool existed this app read `AZURE_SPEECH_KEY`
directly and had therefore lost its spoken guidance, in production, with nothing anywhere reporting it. Six apps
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

`/legalrally/config` → `voiceResources` publishes one row per resource: `name`, `role`, `region`, `healthy`, `cooldownSeconds`,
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
