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

Verified: `961 -> 961` target seconds across a re-route.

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
  legalrally.md    this file (mirrored to Q:\g\documentation\legalrally.md)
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
   **both** address boxes. `POST /api/routes` makes **two** HERE calls concurrently — `routingMode=fast`
   with `alternatives=6`, and `routingMode=short` with `alternatives=0` — and a third with
   `avoid[features]=controlledAccessHighway` only when `route.needs_backroad_fallback()` says nothing
   on offer is meaningfully a backroad.

   **Why two calls and not one.** HERE will not hand back the shortest-distance route as one of the
   `fast` alternatives; the least-long of those is almost always the fastest route again by another
   name. `routingMode=short` is the only way to ask the question, and it is a whole separate request.
   The two are issued together on a `ThreadPoolExecutor`, so the plan still costs one round trip of
   wall clock (measured: 1.3 s for Space Needle → Redmond, against 1.2 s for the single call it
   replaced) at the price of **doubling the routing transactions per plan** — see
   [Known gaps](#14-known-gaps). The `short` call is an enhancement and fails like one: its error is
   logged and swallowed, and the `fast` routes are served anyway. A failure of the *primary* call is
   still reported.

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

   The trigger is *purely* `rally.motorway_share > BACKROAD_MAX_MOTORWAY_SHARE` (0.25), and
   deliberately says nothing about how many cards came back. An earlier version also required
   `len(cards) < 3`, on the reasoning that three distinct routes are already a full set — but that
   suppressed the fallback in exactly the case that needs it. Seattle → Redmond returned three
   genuinely distinct routes at 81%, 77% and 82% motorway, so the driver was offered "The Rally" on a
   road that is three-quarters freeway. It was also *intermittent*, because it depended on how many
   alternatives HERE happened to return that minute. With the guard gone the same trip yields a real
   0%-motorway Rally, costing about 8 minutes more — which is the trade the game is about.

   **The second call is an enhancement, so it fails like one.** It sits in its own `try`: if it
   errors, the failure is logged and the routes from the first call are served anyway. Sharing a
   `try` with the primary call meant an optional request could throw away a complete set of good
   routes and show the driver an error instead. A failure of the *primary* call is still reported.
3. **Classify** into three characters. Motorway share comes from
   `spans=functionalClass,streetAttributes,length`; junction count comes from the maneuver list.
   - **The Short Way** (`shortest`) — `min(length_m)`, tie-broken on duration. Fewest miles on the
     ground, not always the quickest.
   - **The Rally** (`rally`) — fewest **junctions per km**, chosen from within the backroad band.
   - **The Expressway** (`expressway`) — `max(motorway_share)`. Longest straights, fewest decisions.

   **Why these three, and why two of them are *asked for* rather than picked.** An earlier set
   offered "The Gridlock" — `min(duration)` — as the first card. It was the honest fastest route, but
   it made a poor game: it is the route the driver's normal navigation app would have given them, so
   the card said nothing, and against a target time derived from that same estimate it is the least
   interesting thing to attempt. Distance is a genuinely different question, and HERE only answers it
   if you ask (`routingMode=short`), which is why planning now costs two calls.

   **The Rally is where the real judgement is.** "Fewest junctions" alone picks a motorway every
   time — a freeway has almost no junctions per km, which is precisely what makes it dull. So the
   candidates are filtered to the backroad band first: everything within `RALLY_MOTORWAY_BAND` (0.05)
   of the least-motorway candidate is treated as *equally* a backroad, and the winner is the one with
   the fewest junctions per km, tie-broken on duration. Widening the band would start letting
   part-motorway routes win on junction count; narrowing it to zero would make it a pure
   `min(motorway_share)` pick again with the junction measure doing nothing.

   **Junctions are a proxy, and an honest one has to say what it misses.** HERE returns no
   intersection count and no traffic-signal data. `RouteOption.junctions` counts maneuvers whose
   `action` is not in `NON_JUNCTION_ACTIONS` (`depart`, `arrive`, `continue`) — so turn, keep, ramp,
   merge, exit, roundabout* and uTurn all count. **A junction you drive straight through is
   invisible to it**, which means a road with twenty signalled crossroads on the same street scores
   the same as an empty lane. It is a measure of *decisions*, which correlates with the feel of a
   rally route but is not the same thing.

   Two personas that resolve to the same geometry are shown **once**, with the other named in `also`
   ("this is both the shortest and the least motorway"), rather than padded out with a fake third
   card. `_same_route()` treats routes as identical when the encoded polyline matches, or when they
   are within `DISTINCT_METRES` (200 m) and 30 s of each other.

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
4. **Lock.** `POST /api/runs` snapshots the route and writes `target_seconds` once.
5. **Drive.** `watchPosition` at high accuracy; each fix repaints locally and is batched to
   `/api/runs/<id>/samples` every 10 fixes or 8 s. Maneuver cards advance by polyline offset and Web
   Speech speaks each once, early enough to act on. Screen Wake Lock holds the screen on and is
   re-acquired on `visibilitychange`.

   A second, **following** map sits under the maneuver card: the locked route as a line, a heading
   arrow for the driver, a pin on the next maneuver, and re-centring on every accepted fix. Dragging
   it releases follow mode and reveals a **Recenter** button; tapping that resumes following. It is
   north-up — raster tiles (`P2D`) were chosen over vector for phone reliability, and heading
   rotation is a vector-only feature.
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
  "signedIn": false,
  "authEnabled": true,
  "user": null,
  "attribution": "",         // "© HERE" when live; "" in demo mode, where no HERE data is shown
  "personas": [{"key": "shortest", "name": "The Short Way", "tagline": "…"}, …],
  "limits": {"toleranceMps": 4.0, "voidAfterSeconds": 45, "beatCapSeconds": 300.0}
}
```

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
`also[]`, `targetSeconds`, `typicalSeconds`, `freeflowSeconds`, `trafficDelaySeconds`, `distanceM`,
`motorwayShare`, `junctions`, `polyline`, `bounds`, `maneuvers[]`.

Serving this costs **two** HERE routing calls in the ordinary case (`fast` + `short`, issued
concurrently) and three when the backroad fallback fires.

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
 "deltaSeconds", "travelledM", "progress", "overLimitSeconds", "rerouteCount"}
```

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
| Void on sustained speeding | `OVER_LIMIT_VOID_SECONDS` = 45 | total seconds over the limit. A short overtake or one bad fix will not reach it |
| Void on the impossible | `IMPOSSIBLE_SPEED_MPS` = 55.0 (≈123 mph) | catches spoofed location and riding a train |
| Void on abandoning | `VOID_ABANDONED` | ending before the finish is not a time |
| Capped upside | `BEAT_CAP_SECONDS` = 300, `MAX_BEAT_BONUS` = 60 | past five minutes under target, finishing faster earns **nothing more**. There is never a reason to push |
| Consent gate | — | fixed full-viewport overlay on first use |
| Motion lock | `.is-moving` above 1.5 m/s | `setMoving()` greys out every text field **and sets `readOnly` on both address boxes, then blurs the focused one**. CSS alone is not a lock: `pointer-events: none` cannot stop a field that is already focused from taking keystrokes, and on a phone it leaves the keyboard up. This used to be free for the origin, which was permanently `readonly`; now that it is typeable the lock has to be real |
| Wake Lock | — | the screen stays on, so nobody pokes the phone to wake it |

**Void, don't flag.** A void run scores zero and never reaches a leaderboard.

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
| No Web Speech API | guidance is silent; the maneuver card carries it |
| Service worker unsupported | no offline shell; everything else is unchanged |

---

## 11. Tuning constants

| Constant | Where | Value | Why |
| -------- | ----- | ----- | --- |
| `OFF_ROUTE_METRES` | `pace.py` | 60.0 | beyond this a fix is off the line; three in a row triggers a re-route |
| `SEARCH_WINDOW` | `pace.py` | 80 | vertices scanned forward from the hint before paying for a full scan |
| `ARRIVAL_METRES` | `api.py` | 70.0 | close enough to the end to count as arrived |
| `MAX_SAMPLE_GAP_SECONDS` | `api.py` | 30.0 | caps what one inter-fix gap can add to the speeding accumulator |
| `OFFER_TTL_SECONDS` / `MAX_OFFERS` | `api.py` | 1800 / 400 | an ETA older than half an hour is not a fair target |
| `RUN_TTL_SECONDS` / `MAX_RUNS` | `api.py` | 21600 / 200 | a commute is not six hours |
| `DISTINCT_METRES` | `route.py` | 200.0 | below this (and 30 s) two routes are the same route |
| `BACKROAD_MAX_MOTORWAY_SHARE` | `route.py` | 0.25 | above this a route is not a backroad, so The Rally must be re-requested with highways avoided rather than selected from what came back |
| `RALLY_MOTORWAY_BAND` | `route.py` | 0.05 | how far above the least-motorway candidate still counts as *equally* a backroad. The Rally is picked on junctions per km from inside this band; without the band a motorway would win outright, since a freeway has almost no junctions per km |
| `NON_JUNCTION_ACTIONS` | `route.py` | `depart`, `arrive`, `continue` | every other maneuver action counts as a junction. A crossroads driven straight through produces no maneuver, so it is not counted — the measure is *decisions*, not intersections |
| `MOTORWAY_FUNCTIONAL_CLASS` | `route.py` | 1 | HERE's motorway grade; the street attribute is more precise but is not always populated, so either counts |
| `TIMEOUT_SECONDS` | `here.py` | 12.0 | live routing blocks a gunicorn thread, so it must fail fast |
| `MAX_ALTERNATIVES` | `here.py` | 6 | HERE's own cap; asking for the maximum is what lets one call cover The Rally and The Expressway |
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

The four client constants above the last row are **reasoned, not empirically tuned**. The telemetry
is the instrument for tuning them: `accuracyM`, `fixGapMs`, `matchOffsetM` and `rejectionReasons`
across a few real drives are exactly the distributions needed to set them properly.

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

All three are listed in `.env.example`. Set them in the repo-root `.env`, `Q:\g\.env`, **and** on the
App Service, or the app will work locally and be demo-only in production:

```powershell
az webapp config appsettings set --resource-group prototype --name PhuPrototype `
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
- **Planning costs two routing transactions, not one.** `routingMode=short` cannot be folded into
  the `fast` call, so every plan makes both — and three when the backroad fallback fires. The wall
  clock is unaffected (they run concurrently) but the quota is not. If the Base Plan turns out to be
  tight, the honest lever is to drop The Short Way rather than to fake it from the `fast`
  alternatives, which is the thing that made "The Gridlock" a poor card in the first place.
- **A failed plan still spends both transactions.** `pool.shutdown(wait=False)` returns the `fast`
  error to the driver without joining the `short` worker, but it does not *cancel* it: the worker is
  already running, so its request goes out and its reply is discarded. That is the trade — the
  driver never waits for a call the error made pointless, and HERE is billed for it anyway. It also
  means the stray call outlives the response, which is a real hazard for any test that asserts an
  exact call count; `check_lr_here.py` has a `note_short`/`await_abandoned_short` pair for exactly
  this, and spent a debugging session earning it.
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
- **Voice depends on the browser's speech synthesis.** Quality and the presence of an English voice
  vary; there is no fallback to a synthesised audio file.
- **Nothing prunes `legalrally_run_samples` on a retention window yet.** The per-run cap of 600 bounds
  it, but there is no background job removing old breadcrumbs.
- **No unit conversion setting is exposed.** `profiles.units` exists and defaults to `metric`; the UI
  always renders metric.
- **A driver who never signs in is invisible.** Their runs are stored with `user_sub` null and cannot
  appear on any board — deliberate, but there is no "claim my anonymous runs" path.

---

## 15. Verification

Nine suites, in the session artifacts folder, **410 checks** total (55 + 34 + 66 + 34 + 68 + 47 + 34
+ 57 + 15), plus **71 production checks** in two more that only mean anything against the deployed
site. Re-run them after any change.

| Suite | Covers | Needs a key? |
| ----- | ------ | ------------ |
| `check_legalrally.py` | polyline round-trip against HERE's reference vector, persona classification (**that The Short Way really is the shortest and The Rally has the fewest junctions per km**), the backroad-fallback trigger, scoring and void rules, the full API loop end to end, and that the target survives a re-route | no — it blanks `HERE_API_KEY` before importing `app`, so it always tests the demo path even on a machine that has live keys |
| `check_lr_db.py` | every table against live PostgreSQL — profiles, routes, runs, samples, friends, leaderboards, streaks, stats — including that a demo run cannot extend a streak | no |
| `check_lr_here.py` | every live HERE request parameter, with `requests.get` stubbed: no `departureTime`, `maxSpeed` not `speedLimit`, `controlledAccessHighway` not `motorway`, `alternatives` ≤ 6, `apiKey` as a query param, the `Referer` header, the 401→502 message, **that a plan asks for both a `fast` and a `short` route and only the fast one pays for alternatives**, **that a failed `fast` call answers the driver without waiting for its `short` sibling** (asserted against a deliberately slow stub, so the `with ThreadPoolExecutor(...)` form cannot come back), that a failed *fallback* still serves routes while a failed *primary* call does not, that search is biased when there is a point and **falls through to the geocoder when there is not**, and the 409 `demoOnly` refusal | no |
| `check_lr_live.py` | the real HERE service: that the keys work, that the `Referer` is what makes them work, real traffic-aware targets, a real backroad Rally, real `maxSpeed` limits, a real recorded run, real biased search, and **real unfocused search** — a place name and a plain street address with no `lat`/`lng` at all, the path that was silently 400ing | **yes** — skips cleanly with none set |
| `check_lr_browser2.py` | a real headless Chromium driving the whole game: consent overlay actually gates, autosuggest and destination picking, three route cards **named and ordered the way the picker promises, read from `data-distance`/`data-junctions` rather than from localised display text**, a full simulated drive, the pace indicator flipping colour, the result screen, launcher framing, the **motion lock genuinely making both address boxes `readOnly`**, and zero console errors | no — but it adapts, exercising real autosuggest and a live drive when a key is present |
| `check_maneuver.js` (Node) | the maneuver card, old logic and new side by side over a synthetic route: that the **old** logic swaps the instruction 14 m before the junction, that the new one counts down through it, that `cumDistance == 0` on the depart instruction does not pin the card, and that it never overruns arrival | no |
| `check_lr_telemetry.py` | the telemetry table, store and API against live PostgreSQL: every event kind, unknown kinds dropped, the per-run cap, batch truncation, the ordered read-back, and **every fault class `_concerns()` can report** — each one provoked with a synthetic trace and asserted, plus a clean trace diagnosed as clean | no |
| `check_lr_map.py` | a real headless Chromium with the real `HERE_MAPS_JS_KEY`: that Maps JS loads, tiles return 200 (through the dev proxy), **every route card paints its own map** with real height and `© HERE`, **each card's own route is really drawn on it, proved in pixels**, **each card frames its route end to end, proved by both pins being in the DOM**, card maps let a vertical scroll through them, selecting a card does not scroll the page, the nav map follows, dragging releases follow, Recenter resumes it, the instruction advances and **never goes backwards**, telemetry reaches the database, fewer than 5 % of fixes are rejected on a clean drive, and the run is diagnosed as clean. It then plans a second drive **from Dallas**, deliberately nowhere near any constant in the code — see below | **yes** — needs `HERE_MAPS_JS_KEY` |
| `check_lr_origin.py` | the typeable origin, mostly with geolocation **denied** — that the dead-end placeholder is gone and the note says what to do, then four ways to start: pick from the list, type and press Find without picking, type coordinates, and override a perfectly good fix. Then the traps the search layer can fall into: tabbing into a suggestion list must not close it under the focus that just arrived, Enter must choose, pressing Find inside the debounce window must cancel the pending search, and re-searching must rebuild the same maps rather than stranding them | **yes** — needs `HERE_API_KEY` |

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

Between them they are the only evidence the production tile path works, since `_tile_base()` selects
it precisely when the host is one HERE accepts — which a development machine never is. Run them
after every deploy that touches the map.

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

`plan()` answers a failed `fast` call without joining its `short` sibling, which is the correct
behaviour and is [asserted](#15-verification). The consequence is that the abandoned worker is still
running when the response is written, and it calls `requests.get` some time later — by which point a
suite that stubs that global has moved on and installed the *next* stub. The stray call lands in the
next test's log.

It cost a real debugging session, because the symptom is a call count that is too high by one with
nothing in the code under test to explain it, and it moves depending on thread scheduling. The fix
is not to weaken the assertion to `>= 3`: an exact count is the only thing that catches a duplicated
request, which is precisely the fault this app is prone to now that a plan makes two calls. Instead
every stub that can serve a failing plan calls `note_short(params)`, and the test that provoked the
failure calls `await_abandoned_short()` before the next stub goes in — which doubles as an assertion
that the abandoned call really was made, and therefore really was billed.

The general form: **if production code intentionally outlives its response, a test harness built on
a mutable global has to wait for it.** Reaching for a sleep here would have been a flake generator;
the worker signals its own arrival instead, so there is no timing constant to tune.
