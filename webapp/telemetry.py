"""Platform telemetry: what people actually *do* inside each app.

``home_app_opens`` already answers "how often was this app opened". This answers the next question —
which features get used — with one row per completed scenario, written by the apps and read by the
admin console.

It sits in the platform-owned ``home_`` namespace beside ``home_apps`` and ``home_app_opens``,
because it is the same kind of signal: cross-app usage data, written by every app and owned by none
of them.

Three rules shape everything here, and each is a failure mode rather than a preference.

**1. It must never block a request.**
The App Service runs *one gunicorn worker with 32 threads serving every app* (see AGENTS.md), and
the database is remote. A synchronous insert per event would put database latency on every user
action, and a slow database would become a site-wide stall — the same shape as the DeepSeek and ACS
hangs the platform already had to engineer around. So :func:`record` appends to a bounded queue and
a single background thread does the writing. **A full queue drops events**: telemetry losing rows is
a nuisance, telemetry degrading the product is a bug, and given the choice this takes the nuisance.

**2. It must never raise.**
Same ``(SQLAlchemyError, OSError, RuntimeError)`` tuple the rest of the platform uses, swallowed at
the boundary. An app must not be able to 500 because of instrumentation, and a missing database is
an ordinary state, not an error.

**3. It records shape, never content.**
An app's own data — birth dates, addresses, transcripts, names — stays in that app's own tables
under that app's own consent story. This table is long-lived and read by admins, so what lands here
is ``{"has_birth_time": true}``, never the birth time. Identity is a one-way ``user_key``, which
gives unique-user counts without copying an address onto thousands of rows.

Usage from an app::

    import telemetry
    telemetry.record("bookreader", "book_uploaded", value=block_count, meta={"format": "epub"})
"""

from __future__ import annotations

import atexit
import hashlib
import json
import logging
import os
import queue
import threading
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    func,
    inspect,
    insert,
    select,
)
from sqlalchemy.exc import SQLAlchemyError

import db

_log = logging.getLogger(__name__)

TABLE_PREFIX = "home_"

TELEMETRY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

# How many events may wait to be written. Deliberately small: this is a buffer for a slow database,
# not a durable store, and an unbounded queue is just a memory leak with extra steps. At the
# platform's real volume (a few hundred opens a day) this is never approached; under a burst it
# bounds the damage to dropped rows.
MAX_QUEUED = 2000

# The writer wakes at least this often even with nothing pending, so a lone event on a quiet site is
# not stuck behind the next one.
FLUSH_INTERVAL_SECONDS = 2.0

# Rows per INSERT. One statement for a burst instead of one per row, without building a statement so
# large it blocks the writer for long.
BATCH_SIZE = 100

# Bounds on what an app may send, applied before anything is queued so a bug in one app cannot fill
# the buffer with garbage or write an unbounded blob.
MAX_EVENT_LENGTH = 64
MAX_META_BYTES = 2000

metadata = MetaData()

events = Table(
    f"{TABLE_PREFIX}events",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    # The app that emitted it, matching the slug used by home_apps and home_app_opens so the console
    # can join the three without a mapping table.
    Column("slug", String(64), nullable=False),
    # lower_snake_case scenario name, e.g. "book_uploaded". The app's own catalogue (see
    # ``catalogue()``) gives it a human label; the stored name stays stable.
    Column("event", String(MAX_EVENT_LENGTH), nullable=False),
    # A one-way key for the person, or NULL when anonymous. Never an address — see _user_key.
    Column("user_key", String(32), nullable=True),
    # The one number worth ranking this scenario by (a duration, a count, a size). Nullable because
    # plenty of scenarios are just "it happened".
    Column("value", Integer, nullable=True),
    # Small JSON of *shape* dimensions. Never content, never PII.
    Column("meta", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    # The console's two access patterns: "this app over this period" and "this app's scenarios".
    Index(f"ix_{TABLE_PREFIX}events_slug_created", "slug", "created_at"),
    Index(f"ix_{TABLE_PREFIX}events_slug_event", "slug", "event"),
)

_schema_lock = threading.Lock()
_schema_ready = False

_queue: queue.Queue = queue.Queue(maxsize=MAX_QUEUED)
_writer: threading.Thread | None = None
_writer_lock = threading.Lock()
_stopping = threading.Event()

# Counters, exposed through :func:`stats` so the console can show that telemetry itself is healthy.
# A silently dropping queue would otherwise look exactly like an app nobody uses.
_accepted = 0
_dropped = 0
_written = 0
_failed = 0
_counter_lock = threading.Lock()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def ensure_schema() -> None:
    """Create the table on first use. Lazy and race-tolerant, like every other schema here."""
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        engine = db.get_engine()
        try:
            metadata.create_all(engine, checkfirst=True)
        except SQLAlchemyError:
            if not _tables_exist(engine):
                raise
        _schema_ready = True


# --- Identity -------------------------------------------------------------------------------------

def _salt() -> str:
    """The per-deployment salt for :func:`_user_key`.

    Reuses ``FLASK_SECRET_KEY`` rather than adding a variable nobody would remember to set: it is
    already required in production, already secret, and already stable across restarts. A blank salt
    is allowed (local dev) — it only weakens a defence that matters against someone who has the
    database, and refusing to record anything would be worse.
    """
    return os.environ.get("TELEMETRY_SALT") or os.environ.get("FLASK_SECRET_KEY") or ""


def user_key(subject: str | None) -> str | None:
    """A stable, one-way key for a person, or ``None`` when anonymous.

    Salted, so the table cannot be reversed with a dictionary of likely addresses — an unsalted hash
    of an email is not anonymisation, it is an email in a costume. Truncated to 32 hex characters,
    which is far more than enough to keep a few thousand people distinct.

    Pass the Google ``sub`` where possible: it is already an opaque per-account id, so the address
    itself never enters this module.
    """
    if not subject:
        return None
    digest = hashlib.sha256(f"{_salt()}|{subject}".encode("utf-8")).hexdigest()
    return digest[:32]


def _current_user_key() -> str | None:
    """The signed-in person's key, or ``None``.

    Tolerates being called outside a request context — the same trap ``admins.is_admin`` hit: the
    Flask session raises there, and "no request" simply means "nobody signed in".
    """
    try:
        import auth

        user = auth.current_user() or {}
    except (RuntimeError, ImportError):
        return None
    return user_key(user.get("sub") or user.get("email"))


# --- Recording ------------------------------------------------------------------------------------

def _clean_meta(meta: dict | None) -> str | None:
    """Serialise ``meta``, dropping anything that is not a small scalar.

    Values are restricted to str/int/float/bool so a caller cannot accidentally nest a whole object
    (a chart, a transcript, a user record) into the telemetry table. Over the byte cap the meta is
    dropped rather than truncated — half a JSON document is not JSON, and a row with a broken meta
    is worse than a row with none.
    """
    if not meta:
        return None
    safe = {}
    for key, value in meta.items():
        if not isinstance(key, str) or len(key) > 40:
            continue
        if isinstance(value, bool) or isinstance(value, (int, float)):
            safe[key] = value
        elif isinstance(value, str):
            safe[key] = value[:120]
    if not safe:
        return None
    body = json.dumps(safe, ensure_ascii=False, separators=(",", ":"))
    return body if len(body) <= MAX_META_BYTES else None


def record(
    slug: str,
    event: str,
    *,
    value: int | float | None = None,
    meta: dict | None = None,
    subject: str | None = None,
    anonymous: bool = False,
) -> None:
    """Record one scenario. Returns immediately; never raises; may drop under pressure.

    ``subject`` overrides the signed-in identity — pass an app's own anonymous id (a ``listenerId``,
    say) to count unique users for an app that does not require sign-in. It is hashed exactly like
    a Google ``sub``, so nothing identifying is stored either way. ``anonymous`` deliberately
    suppresses both sources for operational events that must not be linkable to a person.
    """
    global _accepted, _dropped
    try:
        slug = (slug or "").strip()[:64]
        event = (event or "").strip()[:MAX_EVENT_LENGTH]
        if not slug or not event:
            return
        row = {
            "slug": slug,
            "event": event,
            "user_key": None if anonymous else (user_key(subject) if subject else _current_user_key()),
            "value": int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None,
            "meta": _clean_meta(meta),
            "created_at": _now(),
        }
        _ensure_writer()
        try:
            _queue.put_nowait(row)
        except queue.Full:
            with _counter_lock:
                _dropped += 1
            return
        with _counter_lock:
            _accepted += 1
    except Exception:  # noqa: BLE001 — instrumentation must never be able to break its caller.
        return


def _ensure_writer() -> None:
    """Start the background writer on first use.

    Started lazily rather than at import so a process that never records anything (a script, a
    check tool) does not carry a thread it will not use. ``daemon=True`` plus the atexit flush below
    means a shutdown does not hang on it but still gets a chance to drain.
    """
    global _writer
    if _writer is not None and _writer.is_alive():
        return
    with _writer_lock:
        if _writer is not None and _writer.is_alive():
            return
        _stopping.clear()
        _writer = threading.Thread(target=_run, name="telemetry-writer", daemon=True)
        _writer.start()


def _drain(limit: int) -> list[dict]:
    """Take up to ``limit`` queued rows without blocking."""
    rows = []
    while len(rows) < limit:
        try:
            rows.append(_queue.get_nowait())
        except queue.Empty:
            break
    return rows


def _write(rows: list[dict]) -> None:
    global _written, _failed
    if not rows:
        return
    try:
        ensure_schema()
        with db.get_engine().begin() as conn:
            conn.execute(insert(events), rows)
        with _counter_lock:
            _written += len(rows)
    except TELEMETRY_ERRORS as exc:
        # Dropped, not retried. A retry queue would grow without bound during an outage and would
        # eventually push the failure back onto the request path, which is the one thing this module
        # exists to prevent. Logged once per batch so an outage is visible rather than silent.
        with _counter_lock:
            _failed += len(rows)
        _log.warning("telemetry: dropped %d event(s): %s", len(rows), exc)
    except Exception as exc:  # noqa: BLE001 — the writer thread must not die.
        with _counter_lock:
            _failed += len(rows)
        _log.warning("telemetry: writer error, dropped %d event(s): %s", len(rows), exc)


def _run() -> None:
    while not _stopping.is_set():
        rows = _drain(BATCH_SIZE)
        if rows:
            _write(rows)
            continue
        # Nothing pending: sleep on the queue itself so a new event wakes the writer immediately
        # rather than waiting out the interval.
        try:
            first = _queue.get(timeout=FLUSH_INTERVAL_SECONDS)
        except queue.Empty:
            continue
        _write([first] + _drain(BATCH_SIZE - 1))


def flush(timeout: float = 5.0) -> int:
    """Write everything queued now. Returns how many rows were taken. For tests and shutdown.

    ``_write`` already swallows its own failures; this is belt and braces, because ``flush`` is also
    an ``atexit`` path and a shutdown that raises out of an exit handler is an ugly way to end.
    """
    deadline = time.monotonic() + timeout
    taken = 0
    while time.monotonic() < deadline:
        rows = _drain(BATCH_SIZE)
        if not rows:
            break
        try:
            _write(rows)
        except Exception as exc:  # noqa: BLE001 — flushing must never raise into its caller.
            _log.warning("telemetry: flush failed for %d event(s): %s", len(rows), exc)
        taken += len(rows)
    return taken


@atexit.register
def _shutdown() -> None:
    _stopping.set()
    try:
        flush(timeout=2.0)
    except Exception:  # noqa: BLE001 — never let shutdown raise.
        pass


def stats() -> dict:
    """Health of the pipeline itself, for the console.

    Worth surfacing: a queue that is quietly dropping looks exactly like an app nobody uses, and the
    console would otherwise report the silence as fact.
    """
    with _counter_lock:
        return {
            "accepted": _accepted,
            "dropped": _dropped,
            "written": _written,
            "failed": _failed,
            "queued": _queue.qsize(),
            "capacity": MAX_QUEUED,
        }


# --- Reading --------------------------------------------------------------------------------------

def summary(slug: str, since: datetime | None = None) -> list[dict]:
    """Per-event counts, unique users and value stats for one app, busiest first."""
    try:
        ensure_schema()
        statement = (
            select(
                events.c.event,
                func.count().label("count"),
                func.count(func.distinct(events.c.user_key)).label("users"),
                func.avg(events.c.value).label("avg_value"),
                func.max(events.c.created_at).label("last_at"),
            )
            .where(events.c.slug == slug)
            .group_by(events.c.event)
            .order_by(func.count().desc())
        )
        if since is not None:
            statement = statement.where(events.c.created_at >= since)
        with db.get_engine().connect() as conn:
            rows = conn.execute(statement).all()
    except TELEMETRY_ERRORS:
        return []
    return [
        {
            "event": row.event,
            "count": int(row.count),
            "users": int(row.users) if row.users is not None else 0,
            "avgValue": round(float(row.avg_value), 1) if row.avg_value is not None else None,
            "lastAt": row.last_at.isoformat() if row.last_at else None,
        }
        for row in rows
    ]


def totals_by_app(since: datetime | None = None) -> dict[str, dict]:
    """``{slug: {"events": n, "users": n}}`` — the overview table's two telemetry columns.

    An app with no rows is **absent** from the result rather than present with zeroes, so the caller
    can tell "not instrumented" from "instrumented and unused". Those are different claims and the
    console renders them differently.
    """
    try:
        ensure_schema()
        statement = select(
            events.c.slug,
            func.count().label("events"),
            func.count(func.distinct(events.c.user_key)).label("users"),
        ).group_by(events.c.slug)
        if since is not None:
            statement = statement.where(events.c.created_at >= since)
        with db.get_engine().connect() as conn:
            rows = conn.execute(statement).all()
    except TELEMETRY_ERRORS:
        return {}
    return {
        row.slug: {"events": int(row.events), "users": int(row.users) if row.users is not None else 0}
        for row in rows
    }


def instrumented_apps() -> set[str]:
    """Slugs that have ever recorded an event — i.e. which apps are instrumented at all.

    Deliberately unbounded by period: an app instrumented last month but unused this week is
    *instrumented and idle*, and the console must not relabel it "not instrumented" just because the
    current window is empty.
    """
    try:
        ensure_schema()
        with db.get_engine().connect() as conn:
            return {row.slug for row in conn.execute(select(events.c.slug).distinct())}
    except TELEMETRY_ERRORS:
        return set()


def series(slug: str, since: datetime | None, event: str | None = None) -> list[dict]:
    """Day-by-day event counts for one app, oldest first."""
    try:
        ensure_schema()
        statement = select(
            func.date_trunc("day", events.c.created_at).label("day"), func.count()
        ).where(events.c.slug == slug)
        if event:
            statement = statement.where(events.c.event == event)
        if since is not None:
            statement = statement.where(events.c.created_at >= since)
        with db.get_engine().connect() as conn:
            rows = conn.execute(statement.group_by("day").order_by("day")).all()
    except TELEMETRY_ERRORS:
        return []
    return [{"date": row[0].date().isoformat(), "events": int(row[1])} for row in rows]


def recent_events(
    slug: str,
    event: str,
    since: datetime | None = None,
    *,
    limit: int = 500,
) -> list[dict]:
    """Recent raw rows for operational diagnosis, newest first.

    This is intentionally not used by the usage UI, which reports aggregates. It gives diagnostic
    tools access to the already-sanitised scalar ``meta`` without duplicating table knowledge.
    """
    try:
        ensure_schema()
        safe_limit = max(1, min(int(limit), 2000))
        statement = (
            select(events.c.value, events.c.meta, events.c.created_at)
            .where(events.c.slug == slug, events.c.event == event)
            .order_by(events.c.created_at.desc(), events.c.id.desc())
            .limit(safe_limit)
        )
        if since is not None:
            statement = statement.where(events.c.created_at >= since)
        with db.get_engine().connect() as conn:
            rows = conn.execute(statement).all()
    except TELEMETRY_ERRORS + (TypeError, ValueError):
        return []

    out = []
    for row in rows:
        try:
            meta = json.loads(row.meta) if row.meta else {}
        except (TypeError, ValueError, json.JSONDecodeError):
            meta = {}
        out.append(
            {
                "value": int(row.value) if row.value is not None else None,
                "meta": meta if isinstance(meta, dict) else {},
                "createdAt": row.created_at.isoformat() if row.created_at else None,
            }
        )
    return out


def purge(older_than_days: int) -> int:
    """Delete events older than ``older_than_days``. Returns the number removed.

    Not called automatically. Retention is a decision, not a default, and quietly deleting the only
    record of how a feature was used would be a bad one to make on someone's behalf.
    """
    if older_than_days <= 0:
        raise ValueError("older_than_days must be positive.")
    cutoff = _now() - timedelta(days=older_than_days)
    ensure_schema()
    with db.get_engine().begin() as conn:
        result = conn.execute(events.delete().where(events.c.created_at < cutoff))
    return int(result.rowcount or 0)
