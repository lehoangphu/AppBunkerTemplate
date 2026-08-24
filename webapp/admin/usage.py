"""Usage aggregation for the admin console.

Reads the platform's usage tables and answers the console's two questions: *how much is each app
used*, and *what happens inside one app*. It only ever reads — nothing here writes, so a bug in the
console cannot corrupt the signals it reports on.

Two facts shape the queries:

* **Opens have no user dimension.** ``home_app_opens`` records ``(slug, opened_at)`` and nothing
  else, so "unique users" is unavailable for the historical data and is reported as ``None`` rather
  than ``0`` — see :class:`AppUsage`. Reporting zero would read as "nobody used it", which is a
  different and false claim.
* **A slug can outlive its app.** Retiring an app removes it from ``registry.SUB_APPS`` but leaves
  its history, so the overview surfaces those rows flagged ``retired`` instead of dropping them.
  Silently omitting them would make historical totals stop adding up.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

import catalog
import db
import scenarios
import telemetry
from catalog import apps as apps_table
from catalog import opens as opens_table

from . import catalogue

USAGE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

# The console's period filter. Each is a rolling window ending now, not a calendar bucket: "week"
# means the last seven days, so the number does not lurch every Monday.
PERIODS: dict[str, timedelta | None] = {
    "day": timedelta(days=1),
    "week": timedelta(days=7),
    "month": timedelta(days=30),
    "all": None,
}
DEFAULT_PERIOD = "week"


def normalise_period(value: str | None) -> str:
    """The requested period, or the default. Never raises — an unknown value is not worth a 400."""
    period = (value or "").strip().lower()
    return period if period in PERIODS else DEFAULT_PERIOD


def _now() -> datetime:
    return datetime.now(timezone.utc)


def window(period: str, now: datetime | None = None) -> tuple[datetime | None, datetime | None]:
    """``(since, previous_since)`` for a period. ``(None, None)`` for "all".

    ``previous_since`` bounds the immediately preceding window of the same length, which is what
    makes the trend column a like-for-like comparison rather than a comparison against all history.
    """
    delta = PERIODS.get(period)
    if delta is None:
        return None, None
    now = now or _now()
    return now - delta, now - (delta * 2)


@dataclass(frozen=True)
class AppUsage:
    """One row of the overview table."""

    slug: str
    name: str
    url: str
    description: str = ""
    tag: str = ""
    opens: int = 0
    previous_opens: int = 0
    total_opens: int = 0
    events: int = 0
    users: int | None = None
    first_seen_at: datetime | None = None
    last_open_at: datetime | None = None
    retired: bool = False
    event_names: list[str] = field(default_factory=list)

    @property
    def instrumented(self) -> bool:
        """Whether anything watches this app's scenarios.

        The single signal both telemetry columns must use. They previously each decided for
        themselves and disagreed in the same row — Users printed ``0`` while Events printed an em
        dash — because a Jinja ``{% if row.events %}`` treats a real, measured zero as absent. One
        property, one answer.
        """
        return self.users is not None

    @property
    def trend(self) -> float | None:
        """Change against the previous window, as a fraction. ``None`` when there is no baseline.

        A previous window of zero has no meaningful percentage — an app going 0 -> 5 is not
        "+500%", it is *new* — so the console shows those as "new" rather than inventing a number.
        """
        if self.previous_opens <= 0:
            return None
        return (self.opens - self.previous_opens) / self.previous_opens

    def as_dict(self) -> dict:
        return {
            "slug": self.slug,
            "name": self.name,
            "url": self.url,
            "description": self.description,
            "tag": self.tag,
            "opens": self.opens,
            "previousOpens": self.previous_opens,
            "totalOpens": self.total_opens,
            "events": self.events,
            "users": self.users,
            "trend": self.trend,
            "firstSeenAt": self.first_seen_at.isoformat() if self.first_seen_at else None,
            "lastOpenAt": self.last_open_at.isoformat() if self.last_open_at else None,
            "retired": self.retired,
            "instrumented": self.instrumented,
            "eventNames": self.event_names,
        }


def _counts(conn, since: datetime | None) -> dict[str, int]:
    """Opens per slug within a window (or all time when ``since`` is None)."""
    statement = select(opens_table.c.slug, func.count()).group_by(opens_table.c.slug)
    if since is not None:
        statement = statement.where(opens_table.c.opened_at >= since)
    return {slug: total for slug, total in conn.execute(statement)}


def _between(conn, since: datetime, until: datetime) -> dict[str, int]:
    """Opens per slug inside an explicit window — used for the previous period."""
    statement = (
        select(opens_table.c.slug, func.count())
        .where(opens_table.c.opened_at >= since, opens_table.c.opened_at < until)
        .group_by(opens_table.c.slug)
    )
    return {slug: total for slug, total in conn.execute(statement)}


def overview(sub_apps, period: str = DEFAULT_PERIOD, now: datetime | None = None) -> list[AppUsage]:
    """Per-app usage for the console's main table, busiest first.

    Includes every registered app (so a brand-new app appears with zeroes rather than vanishing)
    **and** any slug that still has history but is no longer registered, flagged ``retired``.

    Returns ``[]`` only when the database is unreachable; the caller reports that as a degraded
    state rather than as "no usage", because the two look identical in a table and mean opposite
    things.
    """
    period = normalise_period(period)
    now = now or _now()
    since, previous_since = window(period, now)

    try:
        catalog.ensure_schema()
        with db.get_engine().connect() as conn:
            current = _counts(conn, since)
            total = _counts(conn, None)
            previous = (
                _between(conn, previous_since, since)
                if since is not None and previous_since is not None
                else {}
            )
            last_open = {
                slug: seen
                for slug, seen in conn.execute(
                    select(opens_table.c.slug, func.max(opens_table.c.opened_at)).group_by(
                        opens_table.c.slug
                    )
                )
            }
            catalog_rows = {
                row.slug: row
                for row in conn.execute(
                    select(
                        apps_table.c.slug,
                        apps_table.c.name,
                        apps_table.c.description,
                        apps_table.c.url,
                        apps_table.c.tag,
                        apps_table.c.first_seen_at,
                    )
                ).all()
            }
    except USAGE_ERRORS:
        return []

    live = {catalog.slug_for(item.url): item for item in sub_apps}

    # Telemetry is read separately and merged in, so a telemetry outage costs the Events and Users
    # columns and nothing else — the opens table still renders.
    #
    # "Instrumented" means *declared in scenarios.py*, not "has rows". Keying it off rows was wrong
    # in a way that inverts the whole point: an app we are watching that simply has not been used
    # yet would render an em dash and read as "we do not know", when in fact we know precisely — we
    # are watching, and nothing happened. That is a 0. The em dash is reserved for an app nothing
    # instruments, where we genuinely cannot say.
    events_by_app = telemetry.totals_by_app(since)
    instrumented = set(scenarios.declared_routes())

    def telemetry_for(slug: str) -> tuple[int, int | None]:
        if slug not in instrumented:
            return 0, None  # nothing watches this app: the console renders an em dash
        found = events_by_app.get(slug, {"events": 0, "users": 0})
        return found["events"], found["users"]

    rows: list[AppUsage] = []

    for slug, item in live.items():
        stored = catalog_rows.get(slug)
        event_count, user_count = telemetry_for(slug)
        rows.append(
            AppUsage(
                slug=slug,
                name=item.name,
                url=item.url,
                description=item.description,
                tag=item.tag,
                opens=current.get(slug, 0),
                previous_opens=previous.get(slug, 0),
                total_opens=total.get(slug, 0),
                events=event_count,
                users=user_count,
                first_seen_at=stored.first_seen_at if stored else None,
                last_open_at=last_open.get(slug),
                retired=False,
                event_names=catalogue.declared_events(slug),
            )
        )

    # Slugs with history that are no longer registered. Their name comes from the catalog row, which
    # is the last thing the registry said about them before they were retired.
    for slug in sorted(set(total) - set(live)):
        stored = catalog_rows.get(slug)
        event_count, user_count = telemetry_for(slug)
        rows.append(
            AppUsage(
                slug=slug,
                name=stored.name if stored else slug,
                url=stored.url if stored else f"/{slug}",
                description=stored.description if stored else "",
                tag="Retired",
                opens=current.get(slug, 0),
                previous_opens=previous.get(slug, 0),
                total_opens=total.get(slug, 0),
                events=event_count,
                users=user_count,
                first_seen_at=stored.first_seen_at if stored else None,
                last_open_at=last_open.get(slug),
                retired=True,
            )
        )

    rows.sort(key=lambda row: (row.opens, row.total_opens), reverse=True)
    return rows


def totals(rows: list[AppUsage]) -> dict:
    """Headline numbers for the console's summary strip."""
    return {
        "apps": sum(1 for row in rows if not row.retired),
        "retired": sum(1 for row in rows if row.retired),
        "opens": sum(row.opens for row in rows),
        "previousOpens": sum(row.previous_opens for row in rows),
        "totalOpens": sum(row.total_opens for row in rows),
        "events": sum(row.events for row in rows),
    }


def series(slug: str, period: str = DEFAULT_PERIOD, now: datetime | None = None) -> list[dict]:
    """A day-by-day open count for one app, oldest first, with empty days filled in.

    The gaps matter: a chart drawn only from days that have rows silently closes up the quiet ones
    and makes usage look steadier than it was.
    """
    period = normalise_period(period)
    now = now or _now()
    since, _ = window(period, now)

    try:
        catalog.ensure_schema()
        statement = select(
            func.date_trunc("day", opens_table.c.opened_at).label("day"), func.count()
        ).where(opens_table.c.slug == slug)
        if since is not None:
            statement = statement.where(opens_table.c.opened_at >= since)
        with db.get_engine().connect() as conn:
            rows = conn.execute(statement.group_by("day").order_by("day")).all()
    except USAGE_ERRORS:
        return []

    if not rows:
        return []

    counts = {row[0].date(): int(row[1]) for row in rows}
    start = since.date() if since is not None else min(counts)
    end = now.date()
    out = []
    day = start
    while day <= end:
        out.append({"date": day.isoformat(), "opens": counts.get(day, 0)})
        day += timedelta(days=1)
    return out


def app_detail(
    sub_apps, slug: str, period: str = DEFAULT_PERIOD, now: datetime | None = None
) -> dict | None:
    """Everything the console shows for one app, or ``None`` when the slug is unknown."""
    period = normalise_period(period)
    now = now or _now()
    rows = overview(sub_apps, period, now)
    match = next((row for row in rows if row.slug == slug), None)
    if match is None:
        return None
    since, _ = window(period, now)
    scenarios = catalogue.describe(slug, telemetry.summary(slug, since))
    return {
        "app": match.as_dict(),
        "period": period,
        "series": series(slug, period, now),
        "events": scenarios,
        "eventSeries": telemetry.series(slug, since),
        # What the app *says* it emits, so the console can show a scenario that is declared but has
        # never fired — which is a finding, not an absence. A feature nobody has used yet is exactly
        # the thing a usage console should be able to tell you.
        "declared": catalogue.declared_events(slug),
    }
