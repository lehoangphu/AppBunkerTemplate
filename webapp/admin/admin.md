# Admin console — rebuild specification

> The AppBunker admin console: who is a platform admin, and how much every app is used.
> This file is the source of truth and is mirrored to `%OneDrive%\Phu\g\copilot\docs\admin.md`.
> Keep both identical when behaviour changes.

## What it does

`/admin` shows one table of **usage per app** — opens in the selected period, the trend against the
previous period of the same length, all-time opens and when each app was last used — filterable by
day, week, month or all time, rankable by any column, with a per-app detail overlay carrying a
day-by-day chart. It also lists who holds the platform admin role.

It is for one person. It is not an app on the launcher, and that is load-bearing (see
[Why it is not a registry app](#why-it-is-not-a-registry-app)).

## File map

```
webapp/admins.py                       # the platform admin role: home_admins, is_admin(), the
                                       #   is_platform_admin template flag
webapp/telemetry.py                    # home_events + the non-blocking background writer
webapp/scenarios.py                    # which routes are which scenarios (the whole instrumentation)
webapp/admin/
  __init__.py                          # blueprint at /admin, the admin_only gate, all four routes
  usage.py                             # read-only aggregation over home_app_opens / home_events
  catalogue.py                         # per-app event labels and units
  templates/admin/index.html           # server-rendered console (extends base.html)
  static/css/admin.css                 # .ad- prefixed, built entirely on the shared tokens
  static/js/admin.js                   # client-side ranking + the detail overlay
  admin.md                             # this file
webapp/tools/check_admin.py            # verification: the refusals, the button, the outage fallback
webapp/tools/check_telemetry.py        # verification: the route map, the catalogue, the writer
```

Touched elsewhere: `webapp/app.py` (imports `admins` and `scenarios`, calls both `init_app`s,
registers the blueprint), `webapp/templates/index.html` (the masthead button),
`webapp/static/css/style.css` (`.masthead-admin`), `.env.example` (`APPBUNKER_ADMIN_EMAILS`).

## The role

### Three admin notions exist, and they stay separate

| Scope | Stored in | Who | Grants |
| ----- | --------- | --- | ------ |
| **Platform** | `home_admins` | `owner@example.com` | The console: everyone's usage |
| MasterBuilder | `masterbuilder_users.role`, `ADMIN_EMAILS` | `owner@example.com` | File work for any app; no demo limit |
| Anle | `ANLE_ADMIN_EMAIL` | `owner@example.com` | Edit that one site's wall |

The same address appearing in more than one is **intentional, not drift**. Merging them would mean
granting someone the right to edit an app's content also handed them every other app's usage data.
Each app that wants admins keeps its own list.

### `home_admins`

| Column | Type | Notes |
| ------ | ---- | ----- |
| `email` | `String(320)` PK | Stored already normalised (trimmed, lowercased), so the key *is* the comparison key and one person cannot be added twice under different capitalisation |
| `added_at` | `DateTime(tz)` | |
| `added_by` | `String(320)` | Audit trail for an otherwise invisible privilege. Blank for the seeded admin, whom nobody granted |

Created lazily and race-tolerantly, exactly like `catalog.py` — the app must still start and serve
when the database is unreachable.

### Seeding and configuration

`APPBUNKER_ADMIN_EMAILS` supplies the comma-separated bootstrap list. Fresh deployments have no built-in admin account.
`_seed()` runs on every schema init, not only at creation, so an address added to the environment is
persisted into the table on the next start.

**Removing an address from the environment does not delete its row.** Revoking is an explicit act
(`remove_admin`), and quietly dropping an admin because a setting changed shape would be a nasty way
to lose access. For the same reason a *seeded* address cannot be removed: `_seed` would re-insert it
and the environment fallback would honour it anyway, so "removing" it would appear to work and then
silently undo itself.

### Two deliberate degradations

- **A database outage falls back to the seed list rather than denying everyone.** Denying looks like
  the safe default and is the wrong one here: it locks the admin out of the console at exactly the
  moment something is broken and they need to look at it. The fallback set is the built-in address
  plus the environment — both server-side, neither reachable by a caller — so the failure mode costs
  nothing an attacker can use.
- **`is_admin()` answers outside a request context instead of raising.** `auth.current_user()` reads
  the Flask session, which raises `RuntimeError` when there is no request. That is the ordinary state
  for a background thread or a script, and it plainly means "nobody is signed in". Left to propagate
  it would surface as a 500 from somewhere unrelated.

### Caching

`admin_emails()` caches for `_CACHE_TTL_SECONDS` (60). The `is_platform_admin` context processor
runs on **every rendered page across the whole site**, so the answer must not be a database round
trip. An anonymous request short-circuits before the cache is even consulted, which is the common
case for site traffic.

## Telemetry — what people do inside each app

`home_app_opens` answers *how often was this opened*. `home_events` answers *which features get
used*: one row per completed scenario.

| Column | Notes |
| ------ | ----- |
| `slug` | The app, matching `home_apps` so the three tables join without a mapping |
| `event` | `lower_snake_case` scenario name, stable; the label lives in `catalogue.py` |
| `user_key` | A salted one-way hash, or NULL. **Never an address** |
| `value` | The one number worth ranking by. Today always a duration in **ms** |
| `meta` | Small JSON of *shape* dimensions. Never content, never PII |
| `created_at` | |

Indexed on `(slug, created_at)` and `(slug, event)` — the console's two access patterns.

### Instrumentation is declared, not scattered

`webapp/scenarios.py` maps `(method, rule) -> (slug, event, value_kind)` and an `after_request` hook
records the match. **No app imports telemetry**, which is the same arrangement `_track_app_open`
already uses for opens, and it earns its keep three ways: an app's behaviour cannot change because
of instrumentation, the whole of it is readable in one file (forty scattered `record()` calls are
not auditable, and the gaps in them are invisible), and adding an app is adding rows rather than
patching that app.

Only a **2xx** is recorded. A 4xx is the user being refused and a 5xx is the app failing; counting
either as usage would overstate exactly the features that are broken.

### What is deliberately not instrumented

LegalRally's GPS sample batches, the translators' partial phrases, and MasterBuilder's agent
heartbeats and `/wait`. They fire continuously and would swamp the table without saying anything —
**a drive is one `run_started` and one `run_finished`, not four hundred sample rows.**
`check_telemetry.py` asserts each of those routes stays out, because "let's track everything" is a
tempting and wrong instinct to act on later.

### Three rules in the writer

1. **It never blocks a request.** One gunicorn worker, 32 threads, every app, and a remote database:
   a synchronous insert per event would put database latency on every user action, and a slow
   database would become a site-wide stall. `record()` appends to a bounded queue and a background
   thread writes in batches. Measured at ~0 ms for 50 events.
2. **A full queue drops.** The queue is a buffer for a slow database, not a durable store; an
   unbounded one is a memory leak with extra steps. Telemetry losing rows is a nuisance, telemetry
   degrading the product is a bug, and this takes the nuisance. Failures are **not retried**, for
   the same reason: a retry queue grows during an outage and eventually pushes the failure back onto
   the request path.
3. **It never raises.** Same error tuple as the rest of the platform, swallowed at the boundary. An
   app must not be able to 500 because of instrumentation.

`telemetry.stats()` exposes accepted/dropped/written/failed, because a pipeline that is quietly
dropping looks exactly like an app nobody uses — and the console would otherwise report the silence
as fact.

### Identity is one-way

`user_key` is `sha256(salt | subject)[:32]`, salted from `FLASK_SECRET_KEY` (or `TELEMETRY_SALT`).
The salt is what makes it anonymisation rather than decoration: **an unsalted hash of an email is an
email in a costume**, reversible with a dictionary of likely addresses. Apps without sign-in can
pass their own anonymous id as `subject` and still get unique-user counts.

### The catalogue, and the drift it prevents

`admin/catalogue.py` holds `{slug: {event: (label, unit)}}`. An uncatalogued event **still renders**,
with its name prettified — a missing label must never hide a real signal.

The unit has to match what is actually recorded, and this is not hypothetical: the first draft
labelled `book_uploaded` "blocks" and `route_offered` "routes" while both record **milliseconds**,
which would have put a confidently wrong word next to every number. `check_telemetry.py` now
compares the catalogue against `scenarios.SCENARIOS` and fails on any mismatch, in both directions —
including a catalogued event nothing can emit, which the console would otherwise show as a scenario
nobody ever used.

### A declared scenario that never fires is shown, not hidden

The detail panel lists watched-but-silent scenarios dimmed beneath the active ones. **A feature
nobody has used is a finding**, and omitting the row hides it.

## HTTP contract

Every route is gated by `admin_only`, which returns **`403`** for a non-admin — the *same* 403
whether they are signed out or signed in as somebody else, so probing the URL confirms nothing.

| Route | Success | Notes |
| ----- | ------- | ----- |
| `GET /admin` (`/admin/`) | `200` HTML | Server-rendered; `?period=` selects the window |
| `GET /admin/api/overview?period=` | `200 {period, periods, apps[], totals, degraded}` | |
| `GET /admin/api/apps/<slug>?period=` | `200 {app, period, series[], events[], eventSeries[], declared[]}` | `404 not_found` for an unknown slug |
| `GET /admin/api/admins` | `200 {admins[]}` | |

An unknown `period` is **not** a `400`: it falls back to the default. A typo in a query string is
not worth an error page for a single-user console.

### The `AppUsage` row

`slug, name, url, description, tag, opens, previousOpens, totalOpens, events, users, trend,
firstSeenAt, lastOpenAt, retired, eventNames`.

`trend` is `(opens - previousOpens) / previousOpens`, or **`None` when `previousOpens` is 0**. An
app going 0 → 5 is not "+500%", it is *new*, and the console says so rather than inventing a number.

## Periods

`day`/`week`/`month` are **rolling windows ending now** (1, 7, 30 days), not calendar buckets, so
the number does not lurch every Monday. `all` has no window. The trend compares against the
immediately preceding window of the same length, which is what makes it like-for-like rather than a
comparison against all history.

## What the numbers mean, and what they do not

- **Opens** come from `home_app_opens`, written by `app.py::_track_app_open` on any `200` HTML `GET`
  of an app's root path. That counts a direct load *and* the launcher framing the app, because the
  iframe loads `/<app>` too.
- **`home_app_opens` has no user dimension**, so unique users is unavailable for all historical data
  and is reported as `None`.
- **An em dash is not a zero, and a zero is not an em dash.** Both the table and the JSON
  distinguish *we do not know* from *we know it was zero*, and the boundary is **`scenarios.py`, not
  the data**. An app that is declared there and simply has not been used shows **`0`** — we are
  watching, and nothing happened. Only an app nothing instruments (today: the retired `translator`)
  shows an em dash. Keying this off "has rows" instead was the first implementation and it inverted
  the point: every quiet-but-watched app claimed we had no idea, when we had a precise one.
- **A retired app keeps its history.** Removing an app from `SUB_APPS` leaves its rows, so the
  overview surfaces those slugs flagged `retired` (today: `translator`) instead of dropping them —
  otherwise historical totals stop adding up. Their name comes from the catalog row, the last thing
  the registry said before retirement.
- **An empty table has two very different causes.** No usage, or the database is unreachable.
  `overview()` returns `[]` only for the latter, and the page renders an explicit warning rather
  than a table of zeroes.

## Why it is not a registry app

`/admin` is deliberately **not** in `registry.SUB_APPS`. Registering it would:

1. put an admin-only page in the launcher directory for every visitor;
2. give it a PWA manifest and an icon nobody wants;
3. frame it in the launcher iframe; and
4. — the one that actually corrupts something — add it to `_APP_PATHS`, so `_track_app_open` would
   count console visits as app opens and **the console would pollute the very numbers it reports**.

`check_admin.py` asserts all of that, because it is the kind of thing a later "let's make it
consistent" change would undo without noticing.

## Front end

- **Progressive enhancement**, the same discipline as the launcher. The table is server-rendered and
  already sorted; the period filter is real links, so every view is a bookmarkable URL and the
  console is fully usable with JavaScript off — you re-load to change period instead of sorting in
  place.
- **Ranking**: click a column header. Text ascends first, numbers descend first (biggest first is
  what you want from a usage table). **Missing values sort last in both directions** — an app with
  no telemetry has an *absent* number, not a low one, so floating it to the top of an ascending sort
  would read as "least used", a claim the data does not make.
- **Detail overlay**: click or press Enter on a row. Facts, a CSS bar chart of daily opens, then the
  app's scenarios. A fetch failure says so; a silent empty panel is indistinguishable from an app
  with no usage.
- **The chart has a visible floor** (`max(2, …)`) so a quiet-but-nonzero day is not drawn as
  nothing, and `series()` fills empty days — a chart drawn only from days that have rows silently
  closes up the quiet ones and makes usage look steadier than it was.
- **Every colour is a shared token**, so dark mode works with no extra rules. Verified in both
  schemes.
- **`td.ad-app` is not a flex container.** A flex `<td>` is removed from the table layout algorithm
  and the row's bottom border then spans only its content — visibly stopping and restarting down the
  column. This was a real bug, caught by screenshot; the check script now measures that every app
  cell is a `table-cell` of equal width.
- The detail overlay is `inset: 0`, so it owes the safe-area insets itself (AGENTS.md): without
  `--safe-top` its close button sits under the Dynamic Island.

## Degradation matrix

| Missing | Result |
| ------- | ------ |
| Database unreachable | `is_admin()` falls back to the seed list, so the admin still gets in. The console renders with an explicit "usage unavailable" warning and no table. `/` and `/health` unaffected. |
| Google sign-in unconfigured | Nobody can be identified, so nobody is an admin, the button never renders, and `/admin` is `403` for everyone. Every app still loads. |
| `home_admins` table missing | Created on first use; if creation fails, the seed fallback applies. |
| Not signed in | `403`, identical to a signed-in non-admin. |

## Verification

```powershell
cd webapp
python tools\check_admin.py       # the role, the gate, the button, the periods
python tools\check_telemetry.py   # the route map, the catalogue, the writer
```

`check_admin.py` — 25 assertions: the role (capitalisation, empty input, no-request-context and the
outage fallback), the gate (anonymous / non-admin / admin across all four routes, and 404 vs 500 for
an unknown slug), the button (present for an admin, absent for a non-admin and for anonymous),
period arithmetic, trend arithmetic including the no-baseline case, and that the console is not a
registry app, not in `_APP_PATHS`, and has no manifest.

`check_telemetry.py` — 25 assertions: every declared route exists (**and a control proving that
check can fail**, since a check that always passes proves nothing), no unit disagrees with what is
recorded, no catalogued event is impossible to emit, an uncatalogued event still gets a label,
identity is stable/distinct/salted/one-way, meta rejects nested objects and truncates long strings,
a database failure is swallowed and counted, recording does not block, a full queue drops rather
than blocking, no per-tick route is instrumented, and the hook records a 2xx but not a 4xx.

Neither tool writes to the database. `check_telemetry.py` drains its queue instead of flushing —
an earlier version left 51 synthetic rows in `home_events`, which is a check tool manufacturing the
very usage it exists to verify.

## Known gaps

- **Values are always a duration.** Richer per-scenario numbers (a book's block count, a chain's
  timer count) need an explicit `telemetry.record` call inside the app; the declarative hook can
  only see the request. Nothing prevents that — the map is the floor, not the ceiling.
- **`home_app_opens` still has no user dimension**, so the Users column reflects events only. An
  app that is instrumented shows real unique users; an app that is not shows an em dash, and opens
  are never attributed.
- **No UI for granting or revoking.** `add_admin()` / `remove_admin()` exist and are tested through
  the module, but the console only lists admins — a second admin is added today with
  `APPBUNKER_ADMIN_EMAILS`.
- **Retention is unbounded.** `telemetry.purge(days)` exists but is never called automatically:
  retention is a decision, not a default, and quietly deleting the only record of how a feature was
  used would be a bad one to make on someone's behalf.
- **WebSocket sessions are uninstrumented.** The translators' rooms and BookReader's discussion
  stream are long-lived connections, not requests, so the `after_request` hook cannot see them.
- **The day chart is opens only.** `eventSeries` is returned but not yet drawn.
