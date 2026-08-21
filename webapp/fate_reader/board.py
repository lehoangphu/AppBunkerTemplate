"""0.3 — the twelve palaces as a **lá số**, in the layout every Vietnamese reader already knows.

Why this module exists
======================

0.3 used to be a responsive list of twelve boxes: palace name, can-chi, a few star names. Everything
in it was true and none of it looked like a chart. The owner sent a screenshot of a conventional lá
số and asked for "chuẩn như style hình đính kèm" — the standard presentation — and the point is not
decoration. A lá số is read *spatially*: Mệnh's opposite cell is its xung chiếu, the two cells at
120° are its tam hợp, and the đại vận runs around the ring. A list destroys every one of those
relationships, so a reader who knows the form cannot check a single thing the reading says.

So the board is composed here, once, on the server, and the browser only draws it.

Everything in this module is arithmetic over facts the engine already published
=================================================================================

That constraint is the whole design. **No astrology is computed here** — this module positions and
labels what :mod:`fate_reader.tuvi` produced:

* the grid position of a branch is fixed by the form itself (Tỵ top-left, running clockwise);
* the element of a branch is a classical constant, not a derivation;
* ``ĐV.*`` comes straight out of ``chart["daiVan"][current]["hanPalaces"]``, which the engine
  computes — it is read, never re-derived;
* ``LN.*`` is the same rotation applied to ``chart["luuNien"]["menhBranch"]``, and the rotation
  itself is **read off the natal chart** rather than written down as a table, so this module cannot
  disagree with the engine about what order the palaces run in;
* brightness, star kind and tứ hóa are the engine's own fields, abbreviated for the cell header;
* a star's ngũ hành and whether it is cát or hung — which decide its colour and which of the cell's
  two columns it stands in — are read from :mod:`fate_reader.star_traits`, the fixed table stored in
  ``fate_reader_star_traits``. They are values this module *looks up*, never ones it works out.

A missing piece degrades to an absent label, never to a guess: a chart with no current đại vận
simply has no ``ĐV.`` line, exactly as a paper chart drawn before that decade would.
"""

from __future__ import annotations

#: Where each branch sits on the board. The form is fixed: Tỵ top-left, then clockwise round the
#: ring, with the middle four cells given over to the thiên bàn. Rows and columns are 1-based so
#: they can go straight into ``grid-row`` / ``grid-column``.
BRANCH_CELL: dict[str, tuple[int, int]] = {
    "Tỵ": (1, 1), "Ngọ": (1, 2), "Mùi": (1, 3), "Thân": (1, 4),
    "Thìn": (2, 1), "Dậu": (2, 4),
    "Mão": (3, 1), "Tuất": (3, 4),
    "Dần": (4, 1), "Sửu": (4, 2), "Tý": (4, 3), "Hợi": (4, 4),
}

#: The ngũ hành and polarity of each địa chi — a classical constant of the form, printed on every
#: paper chart under the can-chi. Written as it is spoken: ``+Thủy``, ``-Thổ``.
BRANCH_ELEMENT: dict[str, str] = {
    "Tý": "+Thủy", "Sửu": "-Thổ", "Dần": "+Mộc", "Mão": "-Mộc",
    "Thìn": "+Thổ", "Tỵ": "-Hỏa", "Ngọ": "+Hỏa", "Mùi": "-Thổ",
    "Thân": "+Kim", "Dậu": "-Kim", "Tuất": "+Thổ", "Hợi": "-Thủy",
}

#: ``Th.1`` … ``Th.12`` — which of the twelve a palace is. Its own ordinal, not its position.
PALACE_ORDINAL: dict[str, int] = {
    "Mệnh": 1, "Phụ Mẫu": 2, "Phúc Đức": 3, "Điền Trạch": 4, "Quan Lộc": 5, "Nô Bộc": 6,
    "Thiên Di": 7, "Tật Ách": 8, "Tài Bạch": 9, "Tử Tức": 10, "Phu Thê": 11, "Huynh Đệ": 12,
}

#: The short form a chart prints in the ``ĐV.``/``LN.`` strip. One word, so the strip fits the cell.
PALACE_SHORT: dict[str, str] = {
    "Mệnh": "MỆNH", "Phụ Mẫu": "PHỤ", "Phúc Đức": "PHÚC", "Điền Trạch": "ĐIỀN",
    "Quan Lộc": "QUAN", "Nô Bộc": "NÔ", "Thiên Di": "DI", "Tật Ách": "TẬT",
    "Tài Bạch": "TÀI", "Tử Tức": "TỬ", "Phu Thê": "PHỐI", "Huynh Đệ": "HUYNH",
}

#: The vòng Tràng Sinh, which the strip prints between ``ĐV.`` and ``LN.``. The engine files these
#: under ``kind: "vòng"`` together with the vòng Thái Tuế and vòng Bác Sĩ, so they are picked out by
#: name — the three cycles are different lists, and printing the wrong one is invisible to a check
#: that only counts stars.
TRANG_SINH: tuple[str, ...] = (
    "Trường Sinh", "Mộc Dục", "Quan Đới", "Lâm Quan", "Đế Vượng", "Suy",
    "Bệnh", "Tử", "Mộ", "Tuyệt", "Thai", "Dưỡng",
)

#: Brightness, as the single letter a chart prints beside a chính tinh.
BRIGHT_CODE: dict[str, str] = {
    "Miếu": "M", "Vượng": "V", "Đắc": "Đ", "Bình hòa": "B", "Bình Hòa": "B", "Hãm": "H",
}

#: The legend under the board — printed because the codes above are unreadable without it.
BRIGHT_LEGEND: tuple[tuple[str, str], ...] = (
    ("M", "Miếu"), ("V", "Vượng"), ("Đ", "Đắc"), ("B", "Bình hòa"), ("H", "Hãm"),
)

#: Which element colours a star name, and which side of the cell it sits on.
#: :mod:`fate_reader.star_traits` owns both, as a fixed table stored in the database — see that
#: module for why neither is derived here. This module only reads it and places what it says.
ELEMENTS: tuple[str, ...] = ("Kim", "Mộc", "Thủy", "Hỏa", "Thổ")

#: The order stars run in **down each column**: the same weighting the reading itself uses
#: (:func:`fate_reader.llm._tiered_stars`) — tứ hóa, then phụ tinh, then the vòng — with the lưu
#: (annual) stars last, so a cung reads natal-first and the year's overlay is visibly an overlay.
COLUMN_ORDER: tuple[str, ...] = ("hoa", "support", "cycle", "luu")

BOARD_TITLE = "Lá số Tử Vi"


def _text(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def _star_traits() -> dict[str, tuple[str, str]]:
    """The stored star catalogue: ``canonical name -> (ngũ hành, cát/hung)``.

    Read once per board rather than once per star, and never computed here — the values are the
    agreed table :mod:`fate_reader.star_traits` keeps in ``fate_reader_star_traits``.
    """
    try:
        from . import star_traits  # noqa: PLC0415 — import cost only when a board is built
    except Exception:  # noqa: BLE001 — a board without colours still reads; a 500 does not
        return {}
    try:
        return star_traits.lookup()
    except Exception:  # noqa: BLE001 — the module degrades internally; this is the last net
        return {}


def _palace_ring(chart: dict) -> list[str]:
    """The twelve palace names in branch order, **read off this chart**.

    Used to rotate the ring onto the lưu niên Mệnh. Taking it from the chart rather than from a
    constant is what stops this module from ever disagreeing with the engine about the order the
    palaces run in — the one fact the ``LN.`` strip depends on and cannot check for itself.
    """
    by_branch: dict[int, str] = {}
    for palace in chart.get("palaces") or ():
        if isinstance(palace, dict) and isinstance(palace.get("branch"), int):
            by_branch[palace["branch"]] = _text(palace.get("name"))
    if len(by_branch) != 12:
        return []
    menh = next((b for b, name in by_branch.items() if name == "Mệnh"), None)
    if menh is None:
        return []
    return [by_branch[(menh + step) % 12] for step in range(12)]


def _current_dai_van(chart: dict) -> dict | None:
    """The đại vận the viewing year falls in, or ``None`` before the first one starts."""
    age = ((chart.get("viewYear") or {}).get("age")) if isinstance(chart.get("viewYear"), dict) \
        else None
    if not isinstance(age, int):
        return None
    for entry in chart.get("daiVan") or ():
        if not isinstance(entry, dict):
            continue
        start, end = entry.get("startAge"), entry.get("endAge")
        if isinstance(start, int) and isinstance(end, int) and start <= age <= end:
            return entry
    return None


def _dai_van_palaces(chart: dict) -> dict[str, str]:
    """``branchName -> đại vận palace`` for the current decade. The engine's own mapping."""
    entry = _current_dai_van(chart)
    out: dict[str, str] = {}
    for row in (entry or {}).get("hanPalaces") or ():
        if isinstance(row, dict) and _text(row.get("branchName")):
            out[_text(row["branchName"])] = _text(row.get("hanPalace"))
    return out


def _luu_nien_palaces(chart: dict) -> dict[str, str]:
    """``branchName -> lưu niên palace``, by rotating this chart's own ring onto the year's Mệnh."""
    luu_nien = chart.get("luuNien")
    if not isinstance(luu_nien, dict):
        return {}
    menh = luu_nien.get("menhBranch")
    ring = _palace_ring(chart)
    if not isinstance(menh, int) or not ring:
        return {}
    branch_names: dict[int, str] = {}
    for palace in chart.get("palaces") or ():
        if isinstance(palace, dict) and isinstance(palace.get("branch"), int):
            branch_names[palace["branch"]] = _text(palace.get("branchName"))
    out: dict[str, str] = {}
    for branch, name in branch_names.items():
        if name:
            out[name] = ring[(branch - menh) % 12]
    return out


def _stars(palace: dict, traits: dict[str, tuple[str, str]]) -> dict[str, list[dict]]:
    """The cell's stars, split the way a chart prints them and tagged for colour and side."""
    from . import star_traits  # noqa: PLC0415 — same lazy-import reason as _star_traits

    groups: dict[str, list[dict]] = {"main": [], "hoa": [], "support": [], "cycle": [], "luu": []}
    bucket = {"chính": "main", "hóa": "hoa", "phụ": "support", "vòng": "cycle", "lưu": "luu"}
    for star in palace.get("stars") or ():
        if not isinstance(star, dict):
            continue
        name = _text(star.get("name"))
        if not name:
            continue
        key = bucket.get(_text(star.get("kind")))
        if key is None:
            continue
        element, nature = star_traits.traits_for(name, traits)
        entry = {"name": name, "element": element, "nature": nature}
        bright = _text(star.get("bright"))
        if bright:
            entry["bright"] = bright
            entry["brightCode"] = BRIGHT_CODE.get(bright, "")
        groups[key].append(entry)
    return groups


def _columns(groups: dict[str, list[dict]]) -> tuple[list[dict], list[dict]]:
    """The cell's two columns: benefic stars left, malefic right — as a paper chart sets them.

    Three decisions are worth stating, because each is visible and none is arbitrary.

    * **Neutral goes left.** A star nobody calls malefic is not evidence of trouble, and a third
      column would not fit a cell. Left is therefore "cát và trung tính", which is what the
      conventional chart this was drawn from does.
    * **The chính tinh are not here.** They have their own line at the top of the cell, in caps with
      their brightness, exactly as on paper — so they are never split by a label that would tell a
      reader less than the brightness already does.
    * **The vòng Tràng Sinh is not here either.** Its stage for this cell is printed in the foot
      strip between ``ĐV.`` and ``LN.``, where a paper chart puts it. Listing it in a column as well
      printed the same fact twice and pushed the real stars down.
    """
    from . import star_traits  # noqa: PLC0415 — same lazy-import reason as _star_traits

    good: list[dict] = []
    bad: list[dict] = []
    for key in COLUMN_ORDER:
        for star in groups.get(key) or ():
            if key == "cycle" and star["name"] in TRANG_SINH:
                continue
            (bad if star.get("nature") == star_traits.HUNG else good).append(star)
    return good, bad


def _marks(palace: dict) -> list[str]:
    """Triệt and Tuần — drawn as the black bars they are on paper, not as ordinary stars."""
    out = []
    for star in palace.get("stars") or ():
        if isinstance(star, dict) and _text(star.get("kind")) in ("triệt", "tuần"):
            name = _text(star.get("name"))
            if name and name not in out:
                out.append(name)
    return out


def _cycle_star(groups: dict[str, list[dict]]) -> str:
    """The vòng Tràng Sinh entry for the strip. Empty when this cell has none."""
    for star in groups.get("cycle") or ():
        if star["name"] in TRANG_SINH:
            return star["name"]
    return ""


def _cell(palace: dict, chart: dict, traits: dict[str, tuple[str, str]],
          dai_van: dict[str, str], luu_nien: dict[str, str], than_branch) -> dict:
    branch = _text(palace.get("branchName"))
    name = _text(palace.get("name"))
    row, column = BRANCH_CELL.get(branch, (0, 0))
    groups = _stars(palace, traits)
    good, bad = _columns(groups)
    element = BRANCH_ELEMENT.get(branch, "")
    dai_han = palace.get("daiHan") if isinstance(palace.get("daiHan"), dict) else {}
    return {
        "branch": branch,
        "name": name,
        # The Thân palace is named on the board the way a chart names it — beside the palace, in
        # angle brackets — because Thân is a second reading position, not a thirteenth palace.
        "nameLabel": f"{name}<THÂN>" if branch and branch == than_branch else name,
        "can": _text(palace.get("can")),
        "canChi": " ".join(p for p in (_text(palace.get("can")), branch) if p),
        "element": element,
        # The same ngũ hành without its polarity sign, so the cell's element label **and its palace
        # name** can be coloured by it exactly as a star name is. The signed form stays because that
        # is what is printed.
        "elementName": element.lstrip("+-"),
        "ordinal": PALACE_ORDINAL.get(name, 0),
        "ordinalLabel": f"Th.{PALACE_ORDINAL[name]}" if name in PALACE_ORDINAL else "",
        "startAge": dai_han.get("startAge"),
        "row": row,
        "column": column,
        "isMenh": name == "Mệnh",
        "isThan": bool(branch) and branch == than_branch,
        "voChinhDieu": bool(palace.get("voChinhDieu")),
        "borrowedFrom": _text(palace.get("borrowedFrom")),
        "marks": _marks(palace),
        "mainStars": groups["main"],
        # The two printed columns. `goodStars`/`badStars` are what the board draws; the four
        # by-kind lists below stay because they are the same stars grouped by a different question
        # ("which kind is this?") and other readers of the payload ask it.
        "goodStars": good,
        "badStars": bad,
        "hoaStars": groups["hoa"],
        "supportStars": groups["support"],
        "cycleStars": groups["cycle"],
        "luuStars": groups["luu"],
        # The strip along the foot: which palace this cell is in the current đại vận, where it sits
        # on the vòng Tràng Sinh, and which palace it is in the viewing year.
        "daiVanLabel": (f"ĐV.{PALACE_SHORT.get(dai_van[branch], dai_van[branch])}"
                        if dai_van.get(branch) else ""),
        "cycleLabel": _cycle_star(groups),
        "luuNienLabel": (f"LN.{PALACE_SHORT.get(luu_nien[branch], luu_nien[branch])}"
                         if luu_nien.get(branch) else ""),
    }


def _centre(chart: dict, reading) -> dict:
    """The thiên bàn — the birth panel the four middle cells are given over to.

    Every row is a fact the engine already publishes, in the order a paper chart prints them. Rows
    whose value is missing are dropped rather than printed empty, so a chart cast without an hour
    does not show a blank Giờ line pretending to be one.
    """
    lunar = chart.get("lunar") if isinstance(chart.get("lunar"), dict) else {}
    view = chart.get("viewYear") if isinstance(chart.get("viewYear"), dict) else {}
    ban_menh = chart.get("banMenh") if isinstance(chart.get("banMenh"), dict) else {}
    pillars = {}
    for pillar in chart.get("pillars") or ():
        if isinstance(pillar, dict) and _text(pillar.get("label")):
            pillars[_text(pillar["label"])] = _text(pillar.get("name"))

    solar_month = lunar.get("month")
    solar_day = lunar.get("day")
    identity = getattr(reading, "identity", None) or {}
    gender = _text(identity.get("genderLabel"))

    rows = [
        ("Năm", " ".join(p for p in (str(lunar.get("year") or ""),
                                     _text(lunar.get("yearName"))) if p)),
        ("Tháng", " ".join(p for p in (str(solar_month or ""),
                                       _text(pillars.get("Tháng"))) if p)),
        ("Ngày", " ".join(p for p in (str(solar_day or ""),
                                      _text(pillars.get("Ngày"))) if p)),
        ("Giờ", " ".join(p for p in (_text(chart.get("hourName")),
                                     _text(pillars.get("Giờ"))) if p)),
        ("Năm xem", " ".join(p for p in (
            f"{_text(view.get('yearName'))} ({view.get('year')})" if view.get("year") else "",
            f"{view.get('age')} tuổi" if view.get("age") is not None else "") if p)),
        ("Âm dương", gender),
        ("Bản mệnh", " — ".join(p for p in (_text(ban_menh.get("name")),
                                            _text(ban_menh.get("element"))) if p)),
        ("Cục", _text(chart.get("cucName"))),
        ("Cân lượng", _text((chart.get("canLuong") or {}).get("text")
                            if isinstance(chart.get("canLuong"), dict) else "")),
        ("Chủ mệnh", _text(chart.get("menhChu"))),
        ("Chủ thân", _text(chart.get("thanChu"))),
        ("Lai nhân cung", _text(chart.get("laiNhanCung"))),
    ]
    return {
        "title": BOARD_TITLE,
        "rows": [{"label": label, "value": value} for label, value in rows if _text(value)],
    }


def build(chart: dict, reading=None) -> dict:
    """The whole board: twelve placed cells, the thiên bàn, and the legend that decodes them."""
    chart = chart or {}
    traits = _star_traits()
    dai_van = _dai_van_palaces(chart)
    luu_nien = _luu_nien_palaces(chart)
    than = chart.get("than") if isinstance(chart.get("than"), dict) else {}
    than_branch = _text(than.get("branchName"))

    cells = []
    for palace in chart.get("palaces") or ():
        if not isinstance(palace, dict):
            continue
        cell = _cell(palace, chart, traits, dai_van, luu_nien, than_branch)
        if cell["row"]:
            cells.append(cell)
    cells.sort(key=lambda c: (c["row"], c["column"]))

    return {
        "cells": cells,
        "centre": _centre(chart, reading),
        "legend": {
            "brightness": [{"code": code, "label": label} for code, label in BRIGHT_LEGEND],
            "elements": list(ELEMENTS),
            # Said once, under the board, because both rules the cell obeys are invisible to a
            # reader who has not been told them — and a reader who works one out wrongly will
            # mis-read every cung on the page.
            "note": ("Trong mỗi cung: sao tốt (cát) xếp cột trái, sao xấu (hung) xếp cột phải; "
                     "sao lưu của năm xem đứng sau các sao gốc. Tên cung và tên sao đều tô theo "
                     "ngũ hành — tên cung theo ngũ hành của địa chi cung đó, tên sao theo ngũ hành "
                     "của sao. Tính chất tốt/xấu và ngũ hành lấy từ bảng sao cố định của hệ thống, "
                     "không suy ra lại mỗi lần hiển thị."),
            "columns": [
                {"side": "good", "label": "Cát tinh — cột trái"},
                {"side": "bad", "label": "Hung tinh — cột phải"},
            ],
        },
    }
