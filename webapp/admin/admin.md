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
webapp/admin/
  __init__.py                          # blueprint at /admin, the admin_only gate, all four routes
  usage.py                             # read-only aggregation over home_app_opens / home_apps
  templates/admin/index.html           # server-rendered console (extends base.html)
  static/css/admin.css                 # .ad- prefixed, built entirely on the shared tokens
  static/js/admin.js                   # client-side ranking + the detail overlay
  admin.md                             # this file
webapp/tools/check_admin.py            # verification: the refusals, the button, the outage fallback
```

Touched elsewhere: `webapp/app.py` (imports `admins`, calls `admins.init_app`, registers the
blueprint), `webapp/templates/index.html` (the masthead button), `webapp/static/css/style.css`
(`.masthead-admin`), `.env.example` (`APPBUNKER_ADMIN_EMAILS`).

## The role

### Three admin notions exist, and they stay separate

| Scope | Stored in | Who | Grants |
| ----- | --------- | --- | ------ |
| **Platform** | `home_admins` | `lehoangphu@gmail.com` | The console: everyone's usage |
| MasterBuilder | `masterbuilder_users.role`, `ADMIN_EMAILS` | `lehoangphu@gmail.com` | File work for any app; no demo limit |
| Anle | `ANLE_ADMIN_EMAIL` | `lequocan2001@gmail.com` | Edit that one site's wall |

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

`SEED_ADMINS = ("lehoangphu@gmail.com",)` plus `APPBUNKER_ADMIN_EMAILS` (comma-separated).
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

## HTTP contract

Every route is gated by `admin_only`, which returns **`403`** for a non-admin — the *same* 403
whether they are signed out or signed in as somebody else, so probing the URL confirms nothing.

| Route | Success | Notes |
| ----- | ------- | ----- |
| `GET /admin` (`/admin/`) | `200` HTML | Server-rendered; `?period=` selects the window |
| `GET /admin/api/overview?period=` | `200 {period, periods, apps[], totals, degraded}` | |
| `GET /admin/api/apps/<slug>?period=` | `200 {app, period, series[], events[]}` | `404 not_found` for an unknown slug |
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
- **An em dash is not a zero.** Both the table and the JSON distinguish "not instrumented" (`None`)
  from "measured zero". Collapsing them would quietly turn *we do not know* into *nobody used it*,
  which is the one thing a usage console must never blur.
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
python tools\check_admin.py
```

25 assertions: the role (including capitalisation, empty input, no-request-context and the outage
fallback), the gate (anonymous / non-admin / admin across all four routes, and 404 vs 500 for an
unknown slug), the button (present for an admin, absent for a non-admin and for anonymous), period
arithmetic, trend arithmetic including the no-baseline case, and that the console is not a registry
app, not in `_APP_PATHS`, and has no manifest.

## Known gaps

- **Events and unique users are always `—` today.** Per-app scenario telemetry is phase 2; the JSON
  shape (`events: []`) is already fixed so the page renders an honest empty state rather than being
  rewritten when the events land.
- **No UI for granting or revoking.** `add_admin()` / `remove_admin()` exist and are tested through
  the module, but the console only lists admins — a second admin is added today with
  `APPBUNKER_ADMIN_EMAILS`.
- **Retention is unbounded.** At ~250 opens/day this is fine for a long time; events will be
  higher-frequency, so a retention or rollup policy is a likely follow-up.
- **`series()` is opens only.** Once events exist it should show them on the same axis.
