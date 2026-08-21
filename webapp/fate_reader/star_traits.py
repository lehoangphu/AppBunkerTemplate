"""The canonical ngũ hành and cát/hung of every star the engine can place on a lá số.

Why this exists
===============

§0.3 draws the twelve palaces the way a Vietnamese reader expects: the stars of a cung sit in **two
columns**, the benefic ones on the left and the malefic ones on the right, and every star name is
**coloured by its ngũ hành**. Both of those are claims about the star, not layout — and before this
module there was nowhere in the app that made them.

The board previously coloured only the fourteen chính tinh, because
:data:`fate_reader.tuvi._STAR_ELEMENT` was the only element table in the deployment, and it split no
stars at all into good and bad. :mod:`fate_reader.llm` carries a short ``_MALEFIC_STARS`` tuple, but
it is a *prompt-weighting* device — eight names, chosen to rank what a model should mention first —
and reusing it as a display rule would have silently classed forty other stars as benefic by
omission.

**The values are fixed, agreed once, and stored — never derived at render time.** That is the rule
the owner asked for, and it is the right one: a good/bad split computed on the fly is a different
answer every time the code that computes it is touched, and nobody can point at what the app
believes. So the catalogue below is the agreed table, it is written into
``fate_reader_star_traits`` on first use, and the board reads that table.

The database is the store of record, the constant is the seed
=============================================================

:func:`lookup` returns the table the *database* holds. The constant is what seeds it, and what
answers when the database is unreachable — which is the same set of values, so a degraded render
shows the same colours and the same columns rather than an empty or invented split. What a reader
loses without a database is only the ability of an operator to correct one star by ``UPDATE``.

Re-seeding is keyed on :data:`CATALOG_VERSION`: bump it in the same edit as a change to the table
below and the next process to run will rewrite the rows. Leave it alone and an operator's manual
correction survives a deploy — which is the whole point of storing it.

Where the values come from
==========================

* **Chính tinh elements are read from the engine** (:data:`fate_reader.tuvi._STAR_ELEMENT`) rather
  than copied, so this module cannot disagree with the ngũ hành balance tally about the same star.
* **Every other element and every nature** is the classical Vietnamese table, calibrated against the
  conventional chart the owner supplied (tuvi.vn's own rendering) star by star, so a reader holding
  that chart beside this one sees the same colour on the same name.
* **A chính tinh is deliberately ``TRUNG_TINH``.** Whether Thất Sát is "bad" is a question the
  brightness code beside it already answers far better than a fixed label could, and the fourteen
  never sit in the two columns anyway — they have their own line at the top of the cell. Labelling
  them would be a claim the board then could not show.
* **The vòng Tràng Sinh is ``TRUNG_TINH`` and carries no element.** Its twelve entries are stages of
  a cycle, not stars: the board prints the one that applies in the foot strip (``ĐV.`` · stage ·
  ``LN.``), exactly as a paper chart does, and colouring a stage would assert something no school
  claims.
"""

from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

import db

from . import schema

#: The three natures. ``TRUNG_TINH`` is a real answer, not a missing one — a stage of the vòng Tràng
#: Sinh and a chính tinh are both genuinely neither, for different reasons.
CAT = "cát"
HUNG = "hung"
TRUNG_TINH = "trung tính"

#: Bump in the same edit as any change to :data:`CATALOG` below. The seeder rewrites every row when
#: the stored version differs, so a deploy publishes the new table; leaving it alone preserves an
#: operator's manual ``UPDATE``.
CATALOG_VERSION = 1

#: A lưu star reaches the board with the engine's ``L.`` prefix, and a tứ hóa reaches it as a
#: compound — ``Hóa Khoa (Tả Phụ)`` natally, ``L.Hóa Khoa (Văn Xương)`` for the viewing year. Both
#: are the *same* star as far as its element and nature go, so they are normalised onto the
#: catalogue key rather than duplicated into it.
_LUU_PREFIX = "L."
_HOA_COMPOUND = re.compile(r"^(Hóa (?:Lộc|Quyền|Khoa|Kỵ))\s*\(.+\)$")

#: The vòng Tràng Sinh. Named here as well as in :mod:`fate_reader.board` because the two use it for
#: different things — the board picks the cell's stage for the foot strip, this module gives all
#: twelve their nature — and importing one from the other would tie a data table to a layout module.
TRANG_SINH: tuple[str, ...] = (
    "Trường Sinh", "Mộc Dục", "Quan Đới", "Lâm Quan", "Đế Vượng", "Suy",
    "Bệnh", "Tử", "Mộ", "Tuyệt", "Thai", "Dưỡng",
)

#: ``name -> (element, nature)``. Element ``""`` means "this deployment publishes none", which is
#: true only of the vòng Tràng Sinh and of Tuần/Triệt (drawn as bars, never as stars).
#:
#: The chính tinh appear here with an empty element on purpose: :func:`_catalog` fills them from the
#: engine, so the fourteen have exactly one source and this table cannot drift from it.
CATALOG: dict[str, tuple[str, str]] = {
    # --- Chính tinh — element supplied by the engine, nature deliberately neutral (see module doc).
    "Tử Vi": ("", TRUNG_TINH),
    "Thiên Cơ": ("", TRUNG_TINH),
    "Thái Dương": ("", TRUNG_TINH),
    "Vũ Khúc": ("", TRUNG_TINH),
    "Thiên Đồng": ("", TRUNG_TINH),
    "Liêm Trinh": ("", TRUNG_TINH),
    "Thiên Phủ": ("", TRUNG_TINH),
    "Thái Âm": ("", TRUNG_TINH),
    "Tham Lang": ("", TRUNG_TINH),
    "Cự Môn": ("", TRUNG_TINH),
    "Thiên Tướng": ("", TRUNG_TINH),
    "Thiên Lương": ("", TRUNG_TINH),
    "Thất Sát": ("", TRUNG_TINH),
    "Phá Quân": ("", TRUNG_TINH),

    # --- Lục cát tinh and the headline helpers.
    "Tả Phụ": ("Thổ", CAT),
    "Hữu Bật": ("Thủy", CAT),
    "Văn Xương": ("Kim", CAT),
    "Văn Khúc": ("Thủy", CAT),
    "Thiên Khôi": ("Hỏa", CAT),
    "Thiên Việt": ("Hỏa", CAT),
    "Lộc Tồn": ("Thổ", CAT),
    "Thiên Mã": ("Hỏa", CAT),

    # --- Lục sát tinh.
    "Kình Dương": ("Kim", HUNG),
    "Đà La": ("Kim", HUNG),
    "Hỏa Tinh": ("Hỏa", HUNG),
    "Linh Tinh": ("Hỏa", HUNG),
    "Địa Không": ("Hỏa", HUNG),
    "Địa Kiếp": ("Hỏa", HUNG),

    # --- Tứ hóa. Kỵ is the one that sits on the malefic side, which is the whole reason the four are
    #     split rather than grouped: a cung holding Lộc and a cung holding Kỵ must not read alike.
    "Hóa Lộc": ("Mộc", CAT),
    "Hóa Quyền": ("Mộc", CAT),
    "Hóa Khoa": ("Thủy", CAT),
    "Hóa Kỵ": ("Thủy", HUNG),

    # --- Phụ tinh.
    "Đào Hoa": ("Mộc", CAT),
    "Hồng Loan": ("Thủy", CAT),
    "Thiên Hỷ": ("Thủy", CAT),
    "Thiên Khốc": ("Thủy", HUNG),
    "Thiên Hư": ("Thủy", HUNG),
    "Thiên Không": ("Hỏa", HUNG),
    "Cô Thần": ("Thổ", HUNG),
    "Quả Tú": ("Thổ", HUNG),
    "Long Trì": ("Thủy", CAT),
    "Phượng Các": ("Thổ", CAT),
    "Hoa Cái": ("Kim", CAT),
    "Kiếp Sát": ("Hỏa", HUNG),
    "Phá Toái": ("Hỏa", HUNG),
    "Thiên Đức": ("Thổ", CAT),
    "Nguyệt Đức": ("Thủy", CAT),
    "Thiên Tài": ("Thổ", CAT),
    "Thiên Thọ": ("Thổ", CAT),
    "Thiên Hình": ("Hỏa", HUNG),
    "Thiên Diêu": ("Thủy", HUNG),
    "Thiên Y": ("Thủy", CAT),
    "Thiên Giải": ("Mộc", CAT),
    "Địa Giải": ("Thổ", CAT),
    "Giải Thần": ("Mộc", CAT),
    "Tam Thai": ("Thủy", CAT),
    "Bát Tọa": ("Mộc", CAT),
    "Ân Quang": ("Mộc", CAT),
    "Thiên Quý": ("Thổ", CAT),
    "Thiên Quan": ("Hỏa", CAT),
    "Thiên Phúc": ("Thổ", CAT),
    "Thiên Trù": ("Thổ", CAT),
    "Lưu Hà": ("Thủy", HUNG),
    "Thai Phụ": ("Kim", CAT),
    "Phong Cáo": ("Thổ", CAT),
    "Đẩu Quân": ("Hỏa", HUNG),
    "Thiên La": ("Kim", HUNG),
    "Địa Võng": ("Kim", HUNG),
    "Thiên Thương": ("Thổ", HUNG),
    "Thiên Sứ": ("Thủy", HUNG),
    "Quốc Ấn": ("Thổ", CAT),
    "Đường Phù": ("Mộc", CAT),

    # --- Vòng Thái Tuế.
    "Thái Tuế": ("Hỏa", HUNG),
    "Thiếu Dương": ("Hỏa", CAT),
    "Tang Môn": ("Mộc", HUNG),
    "Thiếu Âm": ("Thủy", CAT),
    "Quan Phù": ("Hỏa", HUNG),
    "Tử Phù": ("Kim", HUNG),
    "Tuế Phá": ("Hỏa", HUNG),
    "Long Đức": ("Mộc", CAT),
    "Bạch Hổ": ("Kim", HUNG),
    # The engine suffixes this one so it can never be read as the Phúc Đức *palace*.
    "Phúc Đức (TT)": ("Thổ", CAT),
    "Điếu Khách": ("Hỏa", HUNG),
    "Trực Phù": ("Kim", HUNG),

    # --- Vòng Bác Sĩ.
    "Bác Sĩ": ("Thủy", CAT),
    "Lực Sĩ": ("Thủy", CAT),
    "Thanh Long": ("Thủy", CAT),
    "Tiểu Hao": ("Hỏa", HUNG),
    "Tướng Quân": ("Mộc", CAT),
    "Tấu Thư": ("Kim", CAT),
    "Phi Liêm": ("Hỏa", HUNG),
    "Hỷ Thần": ("Hỏa", CAT),
    "Bệnh Phù": ("Thổ", HUNG),
    "Đại Hao": ("Hỏa", HUNG),
    "Phục Binh": ("Hỏa", HUNG),
    "Quan Phủ": ("Hỏa", HUNG),

    # --- The two voids. Drawn as bars rather than stars, so they never reach a column; carried here
    #     so a reader of this table is not left to guess what the app thinks of them.
    "Tuần": ("", HUNG),
    "Triệt": ("", HUNG),

    # --- Vòng Tràng Sinh — stages, printed in the foot strip. No element, no nature (see module doc).
    **{name: ("", TRUNG_TINH) for name in TRANG_SINH},
}


def canonical_name(name: str) -> str:
    """The catalogue key for a star as the engine names it on a palace.

    ``L.Kình Dương`` → ``Kình Dương``; ``L.Hóa Khoa (Văn Xương)`` → ``Hóa Khoa``. Anything else is
    returned unchanged, so ``Phúc Đức (TT)`` — which really is the key — survives.
    """
    text = " ".join(str(name or "").split())
    if text.startswith(_LUU_PREFIX):
        text = text[len(_LUU_PREFIX):].strip()
    match = _HOA_COMPOUND.match(text)
    return match.group(1) if match else text


def _engine_elements() -> dict[str, str]:
    """The chính tinh element table, read from the engine rather than copied."""
    try:
        from .tuvi import _STAR_ELEMENT  # noqa: PLC0415 — import cost only when the catalogue builds
    except Exception:  # noqa: BLE001 — a catalogue without chính tinh colours still reads
        return {}
    return dict(_STAR_ELEMENT)


def _catalog() -> dict[str, tuple[str, str]]:
    """:data:`CATALOG` with the chính tinh elements filled in from the engine."""
    engine_elements = _engine_elements()
    return {
        name: (element or engine_elements.get(name, ""), nature)
        for name, (element, nature) in CATALOG.items()
    }


#: How long a successfully read table is trusted before it is read again. Not a correctness device —
#: the rows are constants — but it is what lets an operator's ``UPDATE`` reach readers without a
#: restart, which is most of the reason for storing the table at all.
CACHE_SECONDS = 600

#: ``db.get_engine()`` raises ``RuntimeError`` when nothing is configured, so the narrow
#: ``SQLAlchemyError`` a reader reaches for would turn "no database" into a 500 on the reading page.
CATALOG_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

_lock = threading.Lock()
_cached: dict[str, tuple[str, str]] | None = None
_cached_at = 0.0
_cached_source = ""


def _seed(engine, rows: dict[str, tuple[str, str]]) -> None:
    """Write the catalogue when the stored version is not the current one.

    Deliberately all-or-nothing per version: a partial table would mean some stars split by the
    agreed rule and others by whatever was there before, which is exactly the inconsistency this
    module exists to remove.
    """
    table = schema.star_traits
    with engine.begin() as conn:
        stored = conn.execute(select(table.c.catalog_version).limit(1)).scalar()
        if stored == CATALOG_VERSION:
            return
        now = datetime.now(timezone.utc)
        conn.execute(table.delete())
        conn.execute(table.insert(), [
            {"name": name, "element": element, "nature": nature,
             "catalog_version": CATALOG_VERSION, "updated_at": now}
            for name, (element, nature) in rows.items()
        ])


def _read(engine) -> dict[str, tuple[str, str]]:
    table = schema.star_traits
    with engine.connect() as conn:
        rows = conn.execute(select(table.c.name, table.c.element, table.c.nature)).all()
    return {row.name: (row.element or "", row.nature or TRUNG_TINH) for row in rows}


def lookup(refresh: bool = False) -> dict[str, tuple[str, str]]:
    """``canonical name -> (element, nature)``, from the database, seeded on first use.

    Falls back to the in-code catalogue — the same values — when the database is unavailable, so a
    chart still shows the agreed colours and the agreed split rather than losing them. The board asks
    for this once per render and the answer is cached, so a reading is not a query per star.
    """
    global _cached, _cached_at, _cached_source

    now = time.monotonic()
    if not refresh and _cached is not None and (now - _cached_at) < CACHE_SECONDS:
        return _cached

    fallback = _catalog()
    with _lock:
        if not refresh and _cached is not None and (time.monotonic() - _cached_at) < CACHE_SECONDS:
            return _cached
        try:
            schema.ensure_schema()
            engine = db.get_engine()
            _seed(engine, fallback)
            stored = _read(engine)
            # An empty table is not an answer — it would blank every colour and put every star in
            # one column. Treat it as "the database has nothing to say" and use the seed.
            _cached = stored or fallback
            _cached_source = "database" if stored else "code"
        except CATALOG_ERRORS:
            _cached = fallback
            _cached_source = "code"
        _cached_at = time.monotonic()
        return _cached


def source() -> str:
    """``"database"`` or ``"code"`` — which copy answered the last :func:`lookup`."""
    return _cached_source


def traits_for(name: str, table: dict[str, tuple[str, str]] | None = None) -> tuple[str, str]:
    """``(element, nature)`` for a star as the engine names it. Unknown → ``("", TRUNG_TINH)``.

    An unknown star is neutral rather than benefic or malefic: it lands in the left column with the
    other neutrals, uncoloured, which reads as "nothing claimed" instead of as a claim.
    """
    rows = lookup() if table is None else table
    return rows.get(canonical_name(name), ("", TRUNG_TINH))
