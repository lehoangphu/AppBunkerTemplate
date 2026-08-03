"""LegalRally's tables, created lazily on first use.

Every table is prefixed ``legalrally_`` so ownership is obvious from the name alone — the whole site
shares one database. Creation is deferred to the first write rather than done at import time, so the
app still starts and the game is still playable when the database is unreachable; only leaderboards
and history are lost.

The shape encodes the central rule. ``legalrally_runs`` stores ``target_seconds`` *and* the route
snapshot (``polyline``, ``spans_json``) that produced it. Those three columns are written once when
the run is created and no code path updates them: the challenge is fixed at the start line, and a
re-route later changes guidance only.
"""

from __future__ import annotations

import threading

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    inspect,
)
from sqlalchemy.exc import SQLAlchemyError

import db

TABLE_PREFIX = "legalrally_"

metadata = MetaData()

# A driver, keyed by the Google `sub` from the platform sign-in. Anonymous drivers never get a row.
profiles = Table(
    f"{TABLE_PREFIX}profiles",
    metadata,
    Column("user_sub", String(64), primary_key=True),
    Column("handle", String(32), nullable=False, unique=True),
    Column("display_name", String(120), nullable=False, default=""),
    Column("avatar_url", Text, nullable=False, default=""),
    Column("units", String(8), nullable=False, default="metric"),
    Column("consent_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# A commute. `signature` is a hash of the rounded origin and destination, so everybody's runs of the
# same journey share one leaderboard without anyone having to name a route.
routes = Table(
    f"{TABLE_PREFIX}routes",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("signature", String(40), nullable=False, index=True),
    Column("owner_sub", String(64), nullable=True),
    Column("name", String(160), nullable=False, default=""),
    Column("origin_label", Text, nullable=False, default=""),
    Column("origin_lat", Float, nullable=False),
    Column("origin_lng", Float, nullable=False),
    Column("dest_label", Text, nullable=False, default=""),
    Column("dest_lat", Float, nullable=False),
    Column("dest_lng", Float, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# One attempt. target_seconds / polyline / spans_json are the immutable snapshot taken at Start.
runs = Table(
    f"{TABLE_PREFIX}runs",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("signature", String(40), nullable=False, index=True),
    Column("route_id", BigInteger, nullable=True),
    Column("user_sub", String(64), nullable=True, index=True),
    Column("persona", String(16), nullable=False, default="gridlock"),
    Column("target_seconds", Integer, nullable=False),
    Column("actual_seconds", Integer, nullable=True),
    Column("delta_seconds", Integer, nullable=True),
    Column("distance_m", Integer, nullable=False, default=0),
    Column("travelled_m", Integer, nullable=False, default=0),
    Column("status", String(16), nullable=False, default="running"),
    Column("void_reason", String(32), nullable=False, default=""),
    Column("points", Integer, nullable=False, default=0),
    Column("avg_speed_mps", Float, nullable=False, default=0.0),
    Column("max_speed_mps", Float, nullable=False, default=0.0),
    Column("over_limit_seconds", Integer, nullable=False, default=0),
    Column("reroute_count", Integer, nullable=False, default=0),
    Column("demo", Boolean, nullable=False, default=False),
    Column("polyline", Text, nullable=False, default=""),
    Column("spans_json", Text, nullable=False, default=""),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    Index(f"ix_{TABLE_PREFIX}runs_board", "signature", "status", "actual_seconds"),
)

# Coarse breadcrumbs, kept only so a suspicious time can be checked. Pruned on a retention window.
run_samples = Table(
    f"{TABLE_PREFIX}run_samples",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("run_id", String(36), nullable=False, index=True),
    Column("t_offset_s", Integer, nullable=False),
    Column("lat", Float, nullable=False),
    Column("lng", Float, nullable=False),
    Column("speed_mps", Float, nullable=False, default=0.0),
    Column("limit_mps", Float, nullable=False, default=0.0),
)

friends = Table(
    f"{TABLE_PREFIX}friends",
    metadata,
    Column("follower_sub", String(64), primary_key=True),
    Column("followee_sub", String(64), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# Why a drive felt wrong. `run_samples` above is evidence for scoring — coarse, one row every few
# seconds, and deliberately says nothing about *quality*. This table is the opposite: it is a
# diagnostic trace of what the guidance actually did, so a driver reporting "it told me to turn
# too late" can be answered from data instead of guesswork.
#
# Every row is one event on the run's own timeline. The columns are the ones that decide whether
# turn-by-turn is right — where the fix was, **how good it was** (`accuracy_m`, the field whose
# absence caused the original bug), how far off the route it landed (`match_offset_m`), how far
# along it matched, whether it was used at all (`accepted`), and which instruction was on screen at
# that moment. `detail` carries anything shape-specific as JSON so new event kinds never need a
# migration.
telemetry = Table(
    f"{TABLE_PREFIX}telemetry",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("run_id", String(36), nullable=False),
    Column("user_sub", String(64), nullable=True),
    Column("t_offset_ms", BigInteger, nullable=False, default=0),
    Column("kind", String(24), nullable=False),
    Column("lat", Float, nullable=True),
    Column("lng", Float, nullable=True),
    Column("accuracy_m", Float, nullable=True),
    Column("heading_deg", Float, nullable=True),
    Column("speed_mps", Float, nullable=True),
    Column("match_offset_m", Float, nullable=True),
    Column("along_m", Float, nullable=True),
    Column("accepted", Boolean, nullable=True),
    Column("reason", String(32), nullable=False, default=""),
    Column("maneuver_index", Integer, nullable=True),
    Column("maneuver_text", Text, nullable=False, default=""),
    Column("detail", Text, nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index(f"ix_{TABLE_PREFIX}telemetry_run", "run_id", "t_offset_ms"),
)

_lock = threading.Lock()
_ready = False


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def ensure_schema() -> None:
    """Create the tables on first use, tolerating a concurrent creator."""
    global _ready
    if _ready:
        return

    with _lock:
        if _ready:
            return
        engine = db.get_engine()
        try:
            metadata.create_all(engine, checkfirst=True)
        except SQLAlchemyError:
            if not _tables_exist(engine):
                raise
        _ready = True
