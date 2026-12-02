"""Prove 0.3 is a real lá số: right cells, right labels, and nothing invented.

Run from ``webapp/``:  python tools\\check_fate_reader_board.py
Add a base URL to also drive the page:  ... check_fate_reader_board.py http://localhost:9002

The defect this exists for
==========================

0.3 was twelve boxes in a responsive list. Everything in it was true, and it was not a chart. A lá
số is read **spatially** — the cell opposite Mệnh is its xung chiếu, the two at 120° are its tam
hợp, the đại vận runs round the ring — so a list quietly removes every relationship a reader would
use to check the reading against their own chart. The owner sent a screenshot of the conventional
form and asked for that.

The risk in answering it is the opposite one: a layout module that starts *computing* astrology to
fill in the labels a paper chart carries. :mod:`fate_reader.board` computes none, and this check is
how that claim is kept honest — every assertion below compares the board against the chart the
engine published, never against a table this check carries.

What it asserts
===============

1. **The form.** Twelve cells, one per branch, each at the position the form fixes (Tỵ top-left,
   clockwise), the middle four given to the thiên bàn. The two geometries that make a board worth
   drawing are then checked directly: the cell opposite Mệnh is its xung chiếu, and the two cells at
   120° are its tam hợp — both read from the engine's own ``xungPalace``/``tamHopPalaces``.
2. **The labels are the engine's.** Every ``ĐV.`` matches ``daiVan[current].hanPalaces``; every
   đại vận age matches that palace's own ``daiHan.startAge``; the vòng Tràng Sinh entry is a star
   the engine actually put in that palace; brightness codes decode to the engine's own words.
3. **Nothing invented.** Every star name on the board is a star the engine put in that palace, and
   every element and cát/hung on it is the value :mod:`fate_reader.star_traits` stores — checked
   against that table star by star, so the board can neither guess a colour nor quietly disagree
   with the stored catalogue.
4. **The cung reads as two columns.** Cát (and neutral) on the left, hung on the right, with the lưu
   stars of the viewing year after the natal ones inside each column, and the vòng Tràng Sinh stage
   in the foot strip rather than duplicated into a column. Each of those is invisible when wrong —
   a malefic filed on the left inverts what a palace says and raises no error anywhere.
5. **It renders** — twelve cells on the page, both columns drawn, no cell overflowing its track, and
   no page errors.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")
os.environ.setdefault("FATE_READER_USER_READING_UI", "1")
os.environ.setdefault("FATE_READER_READING_STRUCTURE_V2", "1")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import app as webapp  # noqa: E402
from fate_reader import board, star_traits  # noqa: E402

BIRTH = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ",
         "lang": "vi", "viewYear": 2026}
BASE = sys.argv[1] if len(sys.argv) > 1 else ""


def main() -> int:
    client = webapp.app.test_client()

    cast = client.post("/fate_reader/api/chart", json=BIRTH)
    assert cast.status_code == 200, cast.get_data(as_text=True)[:400]
    chart = cast.get_json()["chart"]

    page = client.post("/fate_reader/api/user-reading/v2",
                       json={"chart": chart, "year": BIRTH["viewYear"]})
    assert page.status_code == 200, page.get_data(as_text=True)[:400]
    block = (page.get_json().get("khoi0") or {}).get("chart") or {}
    data = block.get("board")
    assert data, "0.3 shipped no board — the payload is still the old flat list"
    cells = {cell["branch"]: cell for cell in data["cells"]}
    print(f"board OK: {len(cells)} cells, title {block.get('title')!r}")

    # -- 1. The form ------------------------------------------------------------------------------
    assert set(cells) == set(board.BRANCH_CELL), (
        f"branches on the board differ from the form: {sorted(set(cells) ^ set(board.BRANCH_CELL))}")
    seats = {}
    for branch, cell in cells.items():
        seat = (cell["row"], cell["column"])
        assert seat == board.BRANCH_CELL[branch], f"{branch} sits at {seat}"
        assert seat not in seats, f"{branch} and {seats[seat]} share cell {seat}"
        assert not (2 <= seat[0] <= 3 and 2 <= seat[1] <= 3), (
            f"{branch} is inside the thiên bàn at {seat}")
        seats[seat] = branch
    print(f"form OK: 12 branches, one per cell, middle four free for the thiên bàn")

    engine = {p["branchName"]: p for p in chart["palaces"]}
    menh = next(b for b, cell in cells.items() if cell["isMenh"])
    menh_seat = board.BRANCH_CELL[menh]

    # The geometry the board exists for. Opposite = 180° on the ring; the mirror of a seat about the
    # board's centre is exactly that, which is why the cell positions can be checked at all.
    opposite = seats[(5 - menh_seat[0], 5 - menh_seat[1])]
    assert opposite == engine[menh]["xungBranchName"], (
        f"the cell opposite Mệnh is {opposite}, the engine says xung is "
        f"{engine[menh]['xungBranchName']}")
    tam_hop = {row["branchName"] for row in engine[menh]["tamHopPalaces"]}
    ring = [b for b, _ in sorted(board.BRANCH_CELL.items(),
                                 key=lambda kv: _ring_index(kv[0]))]
    here = ring.index(menh)
    drawn = {ring[(here + 4) % 12], ring[(here + 8) % 12]}
    assert drawn == tam_hop, f"the board's 120° cells are {drawn}, the engine's tam hợp is {tam_hop}"
    print(f"geometry OK: Mệnh at {menh}, xung {opposite}, tam hợp {sorted(tam_hop)}")

    # -- 2. The labels are the engine's -----------------------------------------------------------
    current = board._current_dai_van(chart)
    assert current, "the reference chart has no current đại vận to check ĐV. against"
    han = {row["branchName"]: row["hanPalace"] for row in current["hanPalaces"]}
    for branch, cell in cells.items():
        palace = engine[branch]
        assert cell["name"] == palace["name"], f"{branch}: {cell['name']} vs {palace['name']}"
        assert cell["ordinalLabel"] == f"Th.{board.PALACE_ORDINAL[palace['name']]}", cell
        assert cell["startAge"] == (palace.get("daiHan") or {}).get("startAge"), (
            f"{branch}: đại vận age {cell['startAge']} is not the palace's own")
        expected = f"ĐV.{board.PALACE_SHORT[han[branch]]}"
        assert cell["daiVanLabel"] == expected, (
            f"{branch}: board says {cell['daiVanLabel']}, the engine says {expected}")
        if cell["cycleLabel"]:
            names = {s["name"] for s in palace["stars"]}
            assert cell["cycleLabel"] in names, (
                f"{branch}: vòng Tràng Sinh {cell['cycleLabel']} is not in this palace")
            assert cell["cycleLabel"] in board.TRANG_SINH, cell["cycleLabel"]
    print(f"labels OK: 12 × (palace, Th.n, đại vận age, ĐV., vòng Tràng Sinh) all from the engine")

    # -- 3. Nothing invented ----------------------------------------------------------------------
    catalog = star_traits.lookup()
    print(f"catalogue: {len(catalog)} stars, from {star_traits.source()}")
    uncoloured: list[str] = []
    for branch, cell in cells.items():
        known = {s["name"] for s in engine[branch]["stars"]}
        for key in ("mainStars", "hoaStars", "supportStars", "cycleStars", "luuStars"):
            for star in cell[key]:
                assert star["name"] in known, f"{branch}: {star['name']} is not a star of this palace"
                # The board looks the pair up; it never works one out. Comparing against the stored
                # table is what keeps that true — a colour the catalogue does not hold would mean the
                # layout module had started making claims about stars again.
                element, nature = star_traits.traits_for(star["name"], catalog)
                assert star.get("element", "") == element, (
                    f"{star['name']}: board says element {star.get('element')!r}, "
                    f"the catalogue says {element!r}")
                assert star.get("nature") == nature, (
                    f"{star['name']}: board says nature {star.get('nature')!r}, "
                    f"the catalogue says {nature!r}")
                if not element and star["name"] not in board.TRANG_SINH:
                    uncoloured.append(f"{branch}/{star['name']}")
        for star in cell["mainStars"]:
            if star.get("brightCode"):
                assert board.BRIGHT_CODE[star["bright"]] == star["brightCode"], star
        for mark in cell["marks"]:
            assert mark in known, f"{branch}: mark {mark} is not on this palace"
    # A star with no element is a hole in the catalogue, and it shows on the page as one name in
    # body colour among a hundred coloured ones — which reads as a rendering bug, not a data gap.
    assert not uncoloured, f"stars with no ngũ hành in the catalogue: {uncoloured}"
    print(f"content OK: every star belongs to its palace, and its element and cát/hung are the "
          f"catalogue's")

    # -- 3b. The cung is two columns, in the order a chart sets them -------------------------------
    misfiled: list[str] = []
    out_of_order: list[str] = []
    duplicated: list[str] = []
    for branch, cell in cells.items():
        printed = {s["name"] for s in cell["goodStars"]} | {s["name"] for s in cell["badStars"]}
        by_kind = {s["name"] for key in ("hoaStars", "supportStars", "cycleStars", "luuStars")
                   for s in cell[key]}
        stages = {n for n in by_kind if n in board.TRANG_SINH}
        assert printed == by_kind - stages, (
            f"{branch}: the two columns hold {printed}, the cung holds {by_kind - stages}")
        duplicated += [f"{branch}/{n}" for n in printed & stages]
        for side, expected in (("goodStars", False), ("badStars", True)):
            names = []
            for star in cell[side]:
                is_hung = star["nature"] == star_traits.HUNG
                if is_hung is not expected:
                    misfiled.append(f"{branch}/{star['name']} ({star['nature']}) in {side}")
                names.append(star["name"])
            luu = [i for i, n in enumerate(names) if n.startswith("L.")]
            natal = [i for i, n in enumerate(names) if not n.startswith("L.")]
            if luu and natal and min(luu) < max(natal):
                out_of_order.append(f"{branch}.{side}: {names}")
    assert not misfiled, f"stars on the wrong side of the cung: {misfiled}"
    assert not out_of_order, f"lưu stars before natal ones: {out_of_order}"
    assert not duplicated, f"vòng Tràng Sinh stages printed in a column as well: {duplicated}"
    assert any(cell["goodStars"] for cell in cells.values()), "no cung has a left column"
    assert any(cell["badStars"] for cell in cells.values()), "no cung has a right column"
    assert all(cell["elementName"] in board.ELEMENTS for cell in cells.values()), (
        "a cung has no unsigned ngũ hành to colour its element label and its palace name by")
    menh_cell = next(c for c in cells.values() if c["isMenh"])
    print(f"columns OK: cát left / hung right, lưu last, Tràng Sinh only in the foot strip; "
          f"Mệnh is {menh_cell['element']} with "
          f"{len(menh_cell['goodStars'])} cát and {len(menh_cell['badStars'])} hung")

    rows = data["centre"]["rows"]
    assert rows and all(r["label"] and r["value"] for r in rows), rows
    labels = [r["label"] for r in rows]
    assert "Cục" in labels and "Bản mệnh" in labels, labels
    print(f"thiên bàn OK: {len(rows)} rows — {', '.join(labels)}")

    # -- 4. It renders ----------------------------------------------------------------------------
    if not BASE:
        print("\nPASS (payload only — pass a base URL to drive the page too)")
        return 0

    from playwright.sync_api import sync_playwright  # noqa: PLC0415 — dev-only dependency

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page_ = browser.new_page(viewport={"width": 390, "height": 844})
        errors: list[str] = []
        page_.on("pageerror", lambda exc: errors.append(str(exc)))
        page_.goto(f"{BASE}/fate_reader/", wait_until="domcontentloaded")
        page_.fill("#fru-day", "6")
        page_.fill("#fru-month", "5")
        page_.fill("#fru-year", "1987")
        page_.fill("#fru-hour", "10")
        page_.select_option("#fru-gender", "nữ")
        page_.click(".fru-submit")
        page_.wait_for_selector("#fru-reading:not([hidden])", timeout=180_000)
        page_.click(".frv2-chart-open")
        page_.wait_for_selector(".frv2-board", timeout=30_000)
        measured = page_.evaluate(
            """() => {
                const cells = [...document.querySelectorAll('.frv2-pal')];
                const wrap = document.querySelector('.frv2-board-wrap');
                const grid = document.querySelector('.frv2-board');
                return {
                  cells: cells.length,
                  overflowing: cells.filter(c => c.scrollWidth > c.clientWidth + 1).length,
                  ages: cells.filter(c => c.querySelector('.frv2-pal-age')).length,
                  scrolls: grid.scrollWidth > wrap.clientWidth + 1,
                  legend: !!document.querySelector('.frv2-board-legend'),
                  columns: document.querySelectorAll('.frv2-pal-cols').length,
                  good: document.querySelectorAll('.frv2-pal-col-good .frv2-star').length,
                  bad: document.querySelectorAll('.frv2-pal-col-bad .frv2-star').length,
                  // A star drawn in the body colour is one the catalogue has no element for; on a
                  // board where everything else is coloured that reads as a broken stylesheet.
                  uncoloured: [...document.querySelectorAll('.frv2-pal-cols .frv2-star')]
                    .filter(s => !/frv2-el-/.test(s.className)).length,
                  palaceElements: [...document.querySelectorAll('.frv2-pal-el')]
                    .filter(s => /frv2-el-/.test(s.className)).length,
                  palaceNames: [...document.querySelectorAll('.frv2-pal-name')]
                    .filter(s => /frv2-el-/.test(s.className)).length,
                  // The class alone proves nothing: `.frv2-pal-name` also sets a colour of its own,
                  // so the two rules have equal specificity and whichever the stylesheet happens to
                  // list last wins. Compare what the browser actually painted against the element
                  // label in the same cung — that is the claim, and it survives a reordering.
                  nameMatchesElement: [...document.querySelectorAll('.frv2-pal')].filter((c) => {
                    const n = c.querySelector('.frv2-pal-name');
                    const e = c.querySelector('.frv2-pal-el');
                    return n && e && getComputedStyle(n).color === getComputedStyle(e).color;
                  }).length,
                  nameColours: new Set([...document.querySelectorAll('.frv2-pal-name')]
                    .map(n => getComputedStyle(n).color)).size,
                };
            }"""
        )
        assert measured["cells"] == 12, measured
        assert measured["overflowing"] == 0, (
            f"{measured['overflowing']} cells overflow their track — a label is being clipped")
        assert measured["ages"] == 12, measured
        # On a 390px screen the board must scroll rather than reflow: the geometry is the content,
        # and pinch-zoom is off platform-wide, so a shrunk-to-fit board is unreadable.
        assert measured["scrolls"], "the board fits 390px, which means it reflowed rather than scrolled"
        assert measured["legend"], "the brightness/element legend is missing"
        assert measured["columns"] == 12, f"only {measured['columns']} cung drew two columns"
        assert measured["good"] and measured["bad"], f"a column came out empty: {measured}"
        assert measured["uncoloured"] == 0, (
            f"{measured['uncoloured']} star names have no ngũ hành class")
        assert measured["palaceElements"] == 12, (
            f"only {measured['palaceElements']} cung coloured their own ngũ hành")
        assert measured["palaceNames"] == 12, (
            f"only {measured['palaceNames']} palace names carry a ngũ hành class")
        assert measured["nameMatchesElement"] == 12, (
            f"only {measured['nameMatchesElement']} palace names are painted in their cung's "
            f"ngũ hành colour — the name is still being overridden by another rule")
        # Four of the five element colours are visibly different hues; a board whose names all came
        # out one colour would pass every class check above and still be the bug this asserts away.
        assert measured["nameColours"] >= 4, (
            f"the twelve palace names use only {measured['nameColours']} colour(s) — they are not "
            f"following the ring's ngũ hành")
        assert not errors, f"page errors: {errors}"
        print(f"render OK: {measured}")
        browser.close()

    print("\nPASS: 0.3 is a lá số, every label on it is the engine's, and every colour and column "
          "is the stored catalogue's")
    return 0


def _ring_index(branch: str) -> int:
    order = ("Tý", "Sửu", "Dần", "Mão", "Thìn", "Tỵ", "Ngọ", "Mùi", "Thân", "Dậu", "Tuất", "Hợi")
    return order.index(branch)


if __name__ == "__main__":
    raise SystemExit(main())
