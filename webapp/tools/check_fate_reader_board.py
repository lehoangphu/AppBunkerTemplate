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
   only chính tinh carry an element — an auxiliary star with a colour would be this module making a
   claim about it.
4. **It renders** — twelve cells on the page, no cell overflowing its track, and no page errors.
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
from fate_reader import board  # noqa: E402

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
    coloured = set()
    for branch, cell in cells.items():
        known = {s["name"] for s in engine[branch]["stars"]}
        for key in ("mainStars", "hoaStars", "supportStars", "cycleStars", "luuStars"):
            for star in cell[key]:
                assert star["name"] in known, f"{branch}: {star['name']} is not a star of this palace"
                if star.get("element"):
                    coloured.add(star["name"])
                    assert key == "mainStars", (
                        f"{star['name']} is a {key} star and was given element "
                        f"{star['element']} — a colour here is a claim about the star")
        for star in cell["mainStars"]:
            if star.get("brightCode"):
                assert board.BRIGHT_CODE[star["bright"]] == star["brightCode"], star
        for mark in cell["marks"]:
            assert mark in known, f"{branch}: mark {mark} is not on this palace"
    assert coloured, "no star carried an element — the ngũ hành colouring is not reaching the board"
    print(f"content OK: every star belongs to its palace; {len(coloured)} chính tinh carry an element")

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
        assert not errors, f"page errors: {errors}"
        print(f"render OK: {measured}")
        browser.close()

    print("\nPASS: 0.3 is a lá số, and every label on it is the engine's")
    return 0


def _ring_index(branch: str) -> int:
    order = ("Tý", "Sửu", "Dần", "Mão", "Thìn", "Tỵ", "Ngọ", "Mùi", "Thân", "Dậu", "Tuất", "Hợi")
    return order.index(branch)


if __name__ == "__main__":
    raise SystemExit(main())
