"""Who is an **AppBunker platform admin** — the one role that spans every app.

A platform admin can see the admin console at ``/admin``: usage across every app, and each app's
own scenario telemetry. That is a *platform* power, and it is deliberately **not** the same thing as
being an admin of an individual app:

======================  ==============================  ==========================================
Scope                   Lives in                        Means
======================  ==============================  ==========================================
**Platform (here)**     ``home_admins``                 Sees the console: everyone's usage.
MasterBuilder           ``masterbuilder_users.role``    May file work for any app; no demo limit.
Anle                    ``ANLE_ADMIN_EMAIL``            May edit that one site's wall.
======================  ==============================  ==========================================

The same address appearing in more than one of those is intentional, not drift. Folding them into
one list would mean granting somebody the ability to edit an app's content also handed them
everybody else's usage data, which is a different decision that deserves to be made separately.

Storage is a table rather than a constant so the set can grow without a deploy, seeded from
:data:`SEED_ADMINS` (plus ``APPBUNKER_ADMIN_EMAILS``) the first time it is read. Everything degrades
the way the rest of the platform does — see :func:`is_admin` for the one case where "degrade" does
*not* mean "deny".
"""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    MetaData,
    String,
    Table,
    inspect,
    insert,
    select,
)
from sqlalchemy.exc import SQLAlchemyError

import auth
import db

TABLE_PREFIX = "home_"

# db.get_engine() raises RuntimeError when nothing is configured; connectivity failures surface as
# SQLAlchemyError/OSError. All three mean "the admin directory is simply unavailable right now".
ADMIN_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

# The first admin of AppBunker. Seeded into the table on first read, so a fresh database comes up
# with a way in rather than locking everybody out of the console.
SEED_ADMINS = ("lehoangphu@gmail.com",)

# Comma-separated extra addresses, for adding an admin without a deploy (an App Service setting) and
# for bootstrapping a deployment whose database has not been reachable yet.
ENV_VAR = "APPBUNKER_ADMIN_EMAILS"

# The set changes about never, and the context processor below runs on every rendered page, so the
# answer is cached in-process. Short enough that granting access is effectively immediate, long
# enough that a page render is not a database round trip.
_CACHE_TTL_SECONDS = 60

metadata = MetaData()

admins = Table(
    f"{TABLE_PREFIX}admins",
    metadata,
    # Stored already normalised (trimmed, lowercased) so the primary key *is* the comparison key and
    # the same person cannot be added twice under different capitalisation.
    Column("email", String(320), primary_key=True),
    Column("added_at", DateTime(timezone=True), nullable=False),
    # Who granted it — an audit trail for a privilege that is otherwise invisible once given. Blank
    # for the seeded first admin, which nobody granted.
    Column("added_by", String(320), nullable=False, default=""),
)

_schema_lock = threading.Lock()
_schema_ready = False

_cache_lock = threading.Lock()
_cached: frozenset[str] | None = None
_cached_at = 0.0


def normalize_email(value) -> str:
    """Fold an address to the comparison form: trimmed, lowercased, bounded."""
    if not isinstance(value, str):
        return ""
    return value.strip().lower()[:320]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def env_admins() -> frozenset[str]:
    """Addresses named by the environment, normalised. Empty when the variable is unset."""
    raw = os.environ.get(ENV_VAR, "")
    return frozenset(filter(None, (normalize_email(part) for part in raw.split(","))))


def seed_admins() -> frozenset[str]:
    """The set that exists without any database: the built-in first admin plus the environment.

    This is both what a fresh database is seeded *with* and what :func:`is_admin` falls back *to*,
    which is why it is a function rather than a constant — the environment can change at runtime.
    """
    return frozenset(normalize_email(email) for email in SEED_ADMINS) | env_admins()


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def ensure_schema() -> None:
    """Create the table on first use and seed the first admin.

    Lazy, so the app still starts and serves when the database is unreachable, and tolerant of a
    concurrent creator: several threads can race here on the first request.
    """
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
        _seed(engine)
        _schema_ready = True


def _seed(engine) -> None:
    """Insert any seed address that is not present yet.

    Runs on every schema init, not only at creation, so adding an address to
    ``APPBUNKER_ADMIN_EMAILS`` persists it into the table on the next start rather than living only
    in the environment. Removing one from the environment does *not* delete the row: revoking is an
    explicit act, and quietly dropping an admin because a setting changed shape would be a nasty way
    to lose access.
    """
    wanted = seed_admins()
    if not wanted:
        return
    with engine.begin() as conn:
        present = {row.email for row in conn.execute(select(admins.c.email))}
        now = _now()
        for email in sorted(wanted - present):
            conn.execute(insert(admins).values(email=email, added_at=now, added_by=""))


def _invalidate() -> None:
    global _cached, _cached_at
    with _cache_lock:
        _cached = None
        _cached_at = 0.0


def admin_emails(*, refresh: bool = False) -> frozenset[str]:
    """Every platform admin address, cached for :data:`_CACHE_TTL_SECONDS`.

    Falls back to :func:`seed_admins` when the database cannot be read — see :func:`is_admin`.
    """
    global _cached, _cached_at

    now = time.monotonic()
    if not refresh:
        with _cache_lock:
            if _cached is not None and (now - _cached_at) < _CACHE_TTL_SECONDS:
                return _cached

    try:
        ensure_schema()
        with db.get_engine().connect() as conn:
            found = frozenset(row.email for row in conn.execute(select(admins.c.email)))
        # The environment is always honoured on top of the table, so a deployment can be recovered
        # by setting APPBUNKER_ADMIN_EMAILS even if the row is somehow missing.
        result = found | env_admins()
    except ADMIN_ERRORS:
        return seed_admins()

    with _cache_lock:
        _cached = result
        _cached_at = now
    return result


def _signed_in_email() -> str:
    """The signed-in address, or ``""``.

    Tolerates being called outside a request: ``auth.current_user()`` reads the Flask session, which
    raises ``RuntimeError`` when there is no request context. That is the ordinary state for a
    background thread or a script, and "there is no request" plainly means "nobody is signed in" —
    so it must answer, not explode. Left to propagate it would be a crash in whatever called it,
    reported as a 500 from an unrelated place.
    """
    try:
        user = auth.current_user() or {}
    except RuntimeError:
        return ""
    return normalize_email(user.get("email", ""))


def is_admin(email: str | None = None) -> bool:
    """True when ``email`` (default: the signed-in user) is an AppBunker platform admin.

    Two properties are deliberate:

    * **Nobody is an admin when nobody is signed in.** The address is read from the session, never
      from the request body, so it cannot be spoofed — and an anonymous request returns ``False``
      without touching the database at all, which is the common case for site traffic.
    * **A database outage falls back to the seed list rather than denying everyone.** Denying looks
      like the safe default and is the wrong one here: it would lock the admin out of the console at
      exactly the moment something is broken and they need to look at it. The fallback set is the
      built-in first admin plus the environment — both server-side, neither reachable by a caller —
      so the failure mode costs nothing an attacker can use.
    """
    address = _signed_in_email() if email is None else normalize_email(email)
    if not address:
        return False
    return address in admin_emails()


def add_admin(email: str, added_by: str = "") -> bool:
    """Grant the platform admin role. Returns False when the address was already an admin."""
    address = normalize_email(email)
    if not address:
        raise ValueError("An email address is required.")
    ensure_schema()
    with db.get_engine().begin() as conn:
        existing = conn.execute(select(admins.c.email).where(admins.c.email == address)).first()
        if existing:
            return False
        conn.execute(
            insert(admins).values(
                email=address, added_at=_now(), added_by=normalize_email(added_by)
            )
        )
    _invalidate()
    return True


def remove_admin(email: str) -> bool:
    """Revoke the platform admin role. Returns False when the address was not an admin.

    A seeded address cannot be removed: it is re-inserted by :func:`_seed` on the next start and is
    honoured by the environment fallback regardless, so "removing" it would appear to work and then
    silently undo itself.
    """
    address = normalize_email(email)
    if address in seed_admins():
        raise PermissionError("The seeded first admin cannot be removed.")
    ensure_schema()
    with db.get_engine().begin() as conn:
        result = conn.execute(admins.delete().where(admins.c.email == address))
    _invalidate()
    return bool(result.rowcount)


def list_admins() -> list[dict]:
    """Every admin, oldest grant first, for the console. Empty when the directory is unavailable."""
    try:
        ensure_schema()
        with db.get_engine().connect() as conn:
            rows = conn.execute(
                select(admins.c.email, admins.c.added_at, admins.c.added_by).order_by(
                    admins.c.added_at.asc(), admins.c.email.asc()
                )
            ).all()
    except ADMIN_ERRORS:
        return [
            {"email": email, "addedAt": None, "addedBy": "", "seeded": True}
            for email in sorted(seed_admins())
        ]
    seeded = seed_admins()
    return [
        {
            "email": row.email,
            "addedAt": row.added_at.isoformat() if row.added_at else None,
            "addedBy": row.added_by or "",
            "seeded": row.email in seeded,
        }
        for row in rows
    ]


def init_app(app) -> None:
    """Expose ``is_platform_admin`` to every template.

    The home launcher uses it to decide whether to render the Admin button. It is only ever a
    *display* decision — the console's own routes check :func:`is_admin` server-side, because a
    button that is merely absent is not an access control.
    """

    @app.context_processor
    def _inject_admin():
        return {"is_platform_admin": is_admin()}
