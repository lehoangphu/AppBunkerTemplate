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
  `legalrally_friends`
- Env vars: `HERE_API_KEY`, `HERE_MAPS_JS_KEY`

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
  __init__.py      blueprint; /legalrally, /manifest.webmanifest, /sw.js; calls register_api(bp)
  api.py           every JSON endpoint, the offer cache and the run cache      (567 lines)
  here.py          server-side HERE client — routing, autosuggest, revgeocode  (123)
  polyline.py      HERE flexible-polyline decode + encode, no dependency       (117)
  pace.py          haversine, RouteGeometry, map-matching, the pace delta      (161)
  route.py         HERE response -> RouteOption; persona classification        (306)
  scoring.py       points, the beat-cap, void rules                            (81)
  schema.py        the five tables, lazy ensure_schema()                       (126)
  store.py         every database read and write                              (471)
  demo.py          synthesised HERE-shaped routes so the loop runs with no key (223)
  templates/legalrally/
    index.html     four screens: consent, plan, drive, result                  (126)
    manifest.json  rendered as /legalrally/manifest.webmanifest
    sw.js          rendered as /legalrally/sw.js
  static/
    css/legalrally.css   mobile-first, every class prefixed lr-                (513)
    js/legalrally.js     the entire client                                     (877)
    icons/icon.svg
  legalrally.md    this file (mirrored to Q:\g\documentation\legalrally.md)
```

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
| `return` | `polyline,actions,instructions,turnByTurnActions,summary,typicalDuration` — `instructions` requires `actions`; `turnByTurnActions` requires `polyline` |
| `spans` | `maxSpeed,functionalClass,streetAttributes,length,duration` — **`maxSpeed`, not `speedLimit`** (deprecated). **Units are m/s.** Any `spans` requires `return=polyline` |
| Highway avoidance | `avoid[features]=controlledAccessHighway` — **there is no `motorway` value** |
| Durations | seconds: `duration` (live traffic → the Target Time), `typicalDuration` (historical), `baseDuration` (freeflow). Traffic delay = `duration − baseDuration` |
| Geometry | HERE **flexible polyline**, not Google's encoding — hence `polyline.py` |
| Search | `https://autosuggest.search.hereapi.com/v1/autosuggest` |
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
2. **Plan.** `navigator.geolocation` for the origin (provider-neutral), `/api/suggest` for the
   destination. `POST /api/routes` makes **one** HERE call with `alternatives=6`, and a second one
   with `avoid[features]=controlledAccessHighway` only when `route.needs_backroad_fallback()` says
   nothing on offer is meaningfully a backroad — Rally is the one persona that cannot be selected out
   of a motorway-biased set.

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
3. **Classify** into three characters, by motorway share computed from
   `spans=functionalClass,streetAttributes,length`:
   - **The Gridlock** — `min(duration)`, the honest fastest-through-traffic route.
   - **The Rally** — `min(motorway_share)`. Backroads, most character.
   - **The Expressway** — `max(motorway_share)`. Fewest junctions.

   Two personas that resolve to the same geometry are shown **once**, with the other named in `also`
   ("this is both the fastest and the least motorway"), rather than padded out with a fake third
   card. `_same_route()` treats routes as identical when the encoded polyline matches, or when they
   are within `DISTINCT_METRES` (200 m) and 30 s of each other.
4. **Lock.** `POST /api/runs` snapshots the route and writes `target_seconds` once.
5. **Drive.** `watchPosition` at high accuracy; each fix repaints locally and is batched to
   `/api/runs/<id>/samples` every 10 fixes or 8 s. Maneuver cards advance by polyline offset and Web
   Speech speaks each once, early enough to act on. Screen Wake Lock holds the screen on and is
   re-acquired on `visibilitychange`.
6. **Off course.** Three consecutive fixes beyond `OFF_ROUTE_METRES` (60 m) trigger one re-route. The
   banner and the voice line both say the clock keeps running, because the honest thing to do is tell
   the driver rather than let them assume a reprieve.
7. **Finish.** Within `ARRIVAL_METRES` (70 m) of the end, or manually. `POST /api/runs/<id>/finish`
   pops the run, scores it, writes it and returns the leaderboard.

---

## 6. Routes

All paths below are relative to `/legalrally`. Everything except the three page routes returns JSON.

### Pages and PWA

| Route | Method | Returns |
| ----- | ------ | ------- |
| `/` (and `/legalrally/`) | GET | 200 HTML. `strict_slashes=False`, so both spellings serve directly with no redirect |
| `/manifest.webmanifest` | GET | 200 `application/manifest+json` |
| `/sw.js` | GET | 200 `text/javascript`, with `Service-Worker-Allowed: /legalrally/` and `Cache-Control: no-cache` |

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
  "personas": [{"key": "gridlock", "name": "The Gridlock", "tagline": "…"}, …],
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

`lat`/`lng` bias results to where the driver is. Without them the search is scoped to
`countryCode:USA,CAN,GBR,AUS,DEU,FRA,VNM`, because HERE requires a focus of some kind.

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

Each option: `offerId`, `demo`, `persona`, `name`, `tagline`, `also[]`, `targetSeconds`,
`typicalSeconds`, `freeflowSeconds`, `trafficDelaySeconds`, `distanceM`, `motorwayShare`, `polyline`,
`bounds`, `maneuvers[]`.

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

Five tables, all prefixed `legalrally_`, defined in `schema.py` on a `MetaData` owned by this app.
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
| Motion lock | `.is-moving` above 1.5 m/s | the UI stops accepting text entry and exposes only large targets |
| Wake Lock | — | the screen stays on, so nobody pokes the phone to wake it |

**Void, don't flag.** A void run scores zero and never reaches a leaderboard.

Scoring: `FINISH_POINTS` 100, plus up to `MAX_BEAT_BONUS` 60 scaled linearly to the cap, minus
`LATE_PENALTY_PER_MINUTE` 4/min capped at `MAX_LATE_PENALTY` 60, times
`PERSONA_MULTIPLIER {rally: 1.25, expressway: 1.05, gridlock: 1.0}`, plus `STREAK_POINTS` 5 per
consecutive finish capped at `MAX_STREAK_POINTS` 50. Never below zero.

The persona multiplier and the streak are the upside, and **both are things you can earn at zero
mph** — that is the whole design: the points are in the choosing and the showing up.

---

## 9. Demo mode

`demo.py` synthesises HERE-shaped responses so the entire loop — plan, classify, drive, re-route,
score — runs with no API key at all, on a fresh clone.

Three profiles, each a `time_factor` multiple of a nominal straight-line time
(`NOMINAL_SECONDS_PER_METRE` = 1/11 m/s) so duration is **independent of the random bends**:

| Persona | `time_factor` | `motorway_fraction` | Character |
| ------- | ------------- | ------------------- | --------- |
| gridlock | 1.00 | 0.12 | the fastest |
| expressway | 1.07 | 0.62 | most motorway |
| rally | 1.26 | 0.00 | no motorway, slowest |

Motorway spans get a run through the middle sized by `motorway_fraction`, with duration distributed by
length weighted `1/MOTORWAY_SPEED_RATIO` (1.7) on those spans and then normalised to the target.

> Deriving duration from the *realized* geometry length was the original design and it was wrong: the
> Rally's extra bends made it come out faster than the Gridlock, both personas resolved to the same
> route, and the demo showed **two** cards instead of three.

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
| `HERE_MAPS_JS_KEY` | no map tiles; the maneuver card and pace indicator — the actual game — are unaffected |
| Wrong/unset `HERE_REFERER` **with a referrer-restricted key** | every HERE call 502s with a message naming the allowlist; the app does **not** fall back to demo (see §9) |
| Database | no leaderboards, history, saved routes or streaks; the drive still runs (`recorded:false`) and the page still loads |
| Not signed in | drive freely; no leaderboard posting, no friends, no stats |
| Geolocation denied | plan by typing both ends; the drive screen explains why it cannot start |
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
| `MOTORWAY_FUNCTIONAL_CLASS` | `route.py` | 1 | HERE's motorway grade; the street attribute is more precise but is not always populated, so either counts |
| `TIMEOUT_SECONDS` | `here.py` | 12.0 | live routing blocks a gunicorn thread, so it must fail fast |
| `MAX_ALTERNATIVES` | `here.py` | 6 | HERE's own cap; asking for the maximum is what lets one call cover three personas |
| `MAX_SAMPLES_PER_RUN` | `store.py` | 600 | enough to verify a time, not enough to be a movement diary |
| `OFF_ROUTE_M` / `ARRIVAL_M` | `legalrally.js` | 60 / 70 | mirror the server so the client can react without waiting for a round trip |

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
- **The map is unexercised.** The Maps JS 3.2 *rendering* path has not been run against the real
  service, though `HERE_MAPS_JS_KEY` is now set and its tile endpoint has been verified to return
  PNG data. Everything else degrades cleanly without it.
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

Five suites, in the session artifacts folder, **225 checks** total (54 + 34 + 56 + 28 + 53). Re-run
them after any change.

| Suite | Covers | Needs a key? |
| ----- | ------ | ------------ |
| `check_legalrally.py` | polyline round-trip against HERE's reference vector, persona classification, the backroad-fallback trigger, scoring and void rules, the full API loop end to end, and that the target survives a re-route | no — it blanks `HERE_API_KEY` before importing `app`, so it always tests the demo path even on a machine that has live keys |
| `check_lr_db.py` | every table against live PostgreSQL — profiles, routes, runs, samples, friends, leaderboards, streaks, stats — including that a demo run cannot extend a streak | no |
| `check_lr_here.py` | every live HERE request parameter, with `requests.get` stubbed: no `departureTime`, `maxSpeed` not `speedLimit`, `controlledAccessHighway` not `motorway`, `alternatives` ≤ 6, `apiKey` as a query param, the `Referer` header, the 401→502 message, that a failed *fallback* still serves routes while a failed *primary* call does not, and the 409 `demoOnly` refusal | no |
| `check_lr_live.py` | the real HERE service: that the keys work, that the `Referer` is what makes them work, real traffic-aware targets, a real backroad Rally, real `maxSpeed` limits, a real recorded run, and real search | **yes** — skips cleanly with none set |
| `check_lr_browser2.py` | a real headless Chromium driving the whole game: consent overlay actually gates, autosuggest and destination picking, three route cards, a full simulated drive, the pace indicator flipping colour, the result screen, launcher framing, and zero console errors | no — but it adapts, exercising real autosuggest and a live drive when a key is present |

`check_lr_live.py` is the only one that spends HERE transactions, and the only one that can catch a
key being revoked, re-restricted in the console, or out of quota — none of which involve a code
change, so nothing else would notice until a driver did. Run it after any credential change.
