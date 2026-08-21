"""The tables behind Fate Reader's saved charts and its star catalogue.

Fate Reader is otherwise stateless — the chart is pure maths the client holds — but signed-in users
can *save* a cast chart to their account, and that needs a home. Every table an app creates is
prefixed with the app name so apps can share one database without their data mixing, hence
``fate_reader_charts``: one row per saved chart, owned by the Google ``sub`` of the user who saved it.

The whole payload (the birth metadata and the computed chart) is stored as a single JSON text column
so it behaves identically on any backend and is returned to the client verbatim to re-render.

``fate_reader_star_traits`` is the second table, and it holds something different in kind: not a
user's data but the app's own settled answer to "what is this star's ngũ hành, and is it a good star
or a bad one?". §0.3 splits each cung into a benefic and a malefic column and colours every name, so
those answers decide what a reader sees — and an answer recomputed on every render is an answer
nobody can point at. :mod:`fate_reader.star_traits` owns the values and seeds this table from them.
"""

from __future__ import annotations

import threading

from sqlalchemy import (
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    inspect,
    text,
)
from sqlalchemy.exc import SQLAlchemyError

import db

TABLE_PREFIX = "fate_reader_"

metadata = MetaData()

charts = Table(
    f"{TABLE_PREFIX}charts",
    metadata,
    # Opaque short id (uuid4 hex). The client addresses a saved chart by this.
    Column("id", String(64), primary_key=True),
    # The Google `sub` of the owner. Indexed so a user's list is cheap, and every read/delete is
    # scoped by it so one user can never see or touch another's charts.
    Column("user_sub", String(255), nullable=False, index=True),
    # The user-given name for this saved chart (may be entered by voice).
    Column("name", String(200), nullable=False, default=""),
    # A human display name for the owner (their Google account name), stored so a *comparison*
    # against another account's chart can show whose chart it is without exposing the Google `sub`.
    # Nullable + defaulted so older rows (saved before this column existed) migrate cleanly.
    Column("owner_name", String(200), nullable=True, default=""),
    # The saved chart: JSON `{birth, chart}`, serialised to text so it is backend-neutral and the
    # client can re-render it exactly as first cast.
    Column("data", Text, nullable=False, default="{}"),
    # The reader's viewing progress for this chart: JSON recording which interpretation sections
    # they have opened (the six-aspect summaries, each expanded aspect detail, the đại vận overview
    # and each expanded đại vận period). Language-independent — it stores *which* sections were
    # viewed, not their text — so re-opening restores the same reading in whatever language the UI
    # is now in. Nullable + defaulted so rows saved before this column existed migrate cleanly.
    Column("progress", Text, nullable=True, default="{}"),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

#: The agreed ngũ hành and cát/hung of every star §0.3 can print. One row per star, keyed by the
#: engine's own name for it — the ``L.`` prefix of a lưu star and the ``(Tả Phụ)`` of a tứ hóa are
#: normalised away before the lookup, so a star appears here exactly once however it reaches a cung.
#:
#: ``catalog_version`` is what makes a deploy able to publish a corrected table without also
#: destroying an operator's manual ``UPDATE``: the seeder rewrites the rows only when the version it
#: carries differs from the one stored here.
star_traits = Table(
    f"{TABLE_PREFIX}star_traits",
    metadata,
    Column("name", String(64), primary_key=True),
    # "Kim" | "Mộc" | "Thủy" | "Hỏa" | "Thổ", or "" where this deployment publishes none — which is
    # true of the vòng Tràng Sinh stages and of Tuần/Triệt.
    Column("element", String(16), nullable=False, default=""),
    # "cát" | "hung" | "trung tính". Neutral is a real answer, not a missing one.
    Column("nature", String(16), nullable=False, default="trung tính"),
    Column("catalog_version", Integer, nullable=False, default=0),
    Column("updated_at", DateTime(timezone=True), nullable=True),
)

_lock = threading.Lock()
_ready = False


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def ensure_schema() -> None:
    """Create the table on first use.

    Deliberately lazy so the app still starts and serves pages when the database is unreachable, and
    tolerant of a concurrent creator: several workers can race here on the first request, so an
    "already exists" error is treated as success.
    """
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
        _migrate(engine)
        _ready = True


def _migrate(engine) -> None:
    """Add columns introduced after the table first shipped.

    ``create_all`` only creates missing *tables*, never new columns on an existing one, so a table
    saved before ``owner_name`` / ``progress`` existed needs an explicit ``ALTER``. Kept idempotent
    and tolerant of a concurrent migrator (``ADD COLUMN IF NOT EXISTS``), and of a backend that
    lacks the column already for another reason — a failure here must not stop the app from serving.
    """
    table = charts.name
    try:
        columns = {col["name"] for col in inspect(engine).get_columns(table)}
    except SQLAlchemyError:
        return
    additions = []
    if "owner_name" not in columns:
        additions.append("ADD COLUMN IF NOT EXISTS owner_name VARCHAR(200)")
    if "progress" not in columns:
        additions.append("ADD COLUMN IF NOT EXISTS progress TEXT")
    for clause in additions:
        try:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} {clause}"))
        except SQLAlchemyError:
            # Best effort: the features that read these columns tolerate a missing/NULL value.
            pass
