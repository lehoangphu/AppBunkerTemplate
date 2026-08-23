"""Part 3 human content acceptance — what a reader gets for đại vận and lưu niên, with the numbers.

Part 2 has :mod:`fate_reader_part2_acceptance`, which prints palaces by *case* and lets a human
decide whether the prose is worth reading. Part 3 needs the same thing and one more, because its
failure modes are not visible in any single period — they are relations:

* a period reading that is the **natal reading of the palaces it activates** with its subject
  swapped, so eight decades restate one chart under eight headings;
* a 3.0 that is a **list of independent periods** rather than a trajectory;
* a current đại vận that is not read any deeper than the seven nobody is in;
* a lưu niên composed exactly like a đại vận, so the two say the same thing at two scales — at one
  point the year's ``chiều sâu`` came back **word for word identical** to the decade's, on every
  chart, because both intersect the same natal tensions.

So this prints the section verbatim *and* measures the four, over a chart set. The measurements are
assertions: run with ``--strict`` and a regression fails the process rather than being noticed by
whoever happens to read the output.

    python webapp\\tools\\fate_reader_part3_acceptance.py [--strict] [--charts N] [--print]
"""

from __future__ import annotations

import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import reading_v2 as r2  # noqa: E402
from fate_reader import tuvi  # noqa: E402

#: Spread across six decades, both genders and every hour band, so a period is not always the same
#: structure wearing a different age range. The first is the review fixture every other Fate Reader
#: package is written about, kept first so its numbers are comparable with theirs.
CHARTS: tuple[tuple, ...] = (
    (6, 5, 1987, 10, "nữ"), (1, 1, 1970, 0, "nam"), (29, 2, 1980, 23, "nữ"),
    (15, 8, 1995, 6, "nam"), (30, 12, 2001, 18, "nữ"), (7, 7, 1977, 12, "nam"),
    (21, 3, 1966, 3, "nữ"), (5, 6, 1958, 15, "nữ"), (18, 9, 1992, 9, "nam"),
    (11, 11, 2010, 21, "nam"), (2, 8, 1990, 10, "nam"), (25, 12, 1994, 22, "nữ"),
)
YEAR = 2026


def _lines(node: dict, *keys: str) -> list[str]:
    body = node.get("body") or {}
    out: list[str] = []
    for key in keys:
        out.extend(str(x).strip() for x in (body.get(key) or ()) if str(x).strip())
    return out


def measure(spec: tuple) -> dict:
    chart = tuvi.build_chart(*spec).to_dict()
    v2 = r2.build(chart, year=YEAR)
    periods = [n for n in v2.nodes.values() if n.get("kind") == r2.NODE_PERIOD]
    current = next((n for n in periods if n.get("isCurrent")), None)
    others = [n for n in periods if not n.get("isCurrent")]
    year = next((n for n in v2.nodes.values() if n.get("kind") == r2.NODE_YEAR), None) or {}

    def depth(node: dict) -> int:
        return (len(_lines(node, "luanGiai", "chieuSau"))
                + len(node.get("projection") or ())
                + len(node.get("transition") or ()))

    # The relation that matters most: does *every* period say what it does to the natal chart, and
    # does the year say where it sits inside its decade. A period with no such line is a period that
    # can only restate the chart.
    return {
        "spec": spec,
        "periods": len(periods),
        "trajectory": len((v2.timeline or {}).get("trajectory") or ()),
        "moves": sum(1 for e in (v2.timeline or {}).get("entries") or () if e.get("move")),
        "with_projection": sum(1 for n in periods if n.get("projection")),
        "current_depth": depth(current) if current else 0,
        "other_depth_max": max((depth(n) for n in others), default=0),
        "current_compares": len(current.get("transition") or ()) if current else 0,
        "year_layer": len(year.get("yearLayer") or ()),
        # The regression this section was filed about: the year's deep block being the decade's.
        "year_deep_is_decade_deep": bool(
            current and year
            and _lines(year, "chieuSau")
            and _lines(year, "chieuSau") == _lines(current, "chieuSau")),
        "duplicate_period_lines": sum(
            n for n in Counter(
                line for node in periods for line in _lines(node, "luanGiai")).values() if n > 1),
    }


def show(spec: tuple) -> None:
    chart = tuvi.build_chart(*spec).to_dict()
    v2 = r2.build(chart, year=YEAR)
    timeline = v2.timeline or {}
    print("=" * 100)
    print(f"CHART {spec}  ·  năm xem {YEAR}")
    print("=" * 100)
    print(f"\n[{timeline.get('number')} {timeline.get('title')}]")
    for line in timeline.get("trajectory") or ():
        print(f"    {line}")
    for entry in timeline.get("entries") or ():
        mark = "  ← hiện tại" if entry.get("isCurrent") else ""
        print(f"  {entry['number']}  {entry['ageLabel']} tuổi · {entry['yearLabel']}{mark}")
        print(f"        {entry.get('move', '')}")
    for node in v2.nodes.values():
        if node.get("kind") not in (r2.NODE_PERIOD, r2.NODE_YEAR):
            continue
        print(f"\n  [{node.get('title')}]"
              + ("  (hiện tại)" if node.get("isCurrent") else ""))
        for key in ("projection", "yearLayer"):
            for line in node.get(key) or ():
                print(f"    * {line}")
        for line in _lines(node, "luanGiai", "chieuSau"):
            print(f"    - {line}")
        for line in node.get("transition") or ():
            print(f"    > {line}")


def main() -> int:
    strict = "--strict" in sys.argv
    limit = len(CHARTS)
    if "--charts" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--charts") + 1])
    charts = CHARTS[:limit]
    if "--print" in sys.argv:
        show(charts[0])

    rows = [measure(spec) for spec in charts]
    print("\n" + "=" * 100)
    print(f"PART 3 CONTENT MEASUREMENTS over {len(rows)} charts")
    print("=" * 100)
    header = ("chart", "kỳ", "3.0", "move", "proj", "sâu(now)", "sâu(khác)", "so sánh",
              "lớp năm", "năm≡vận", "trùng")
    print("  {:<26}{:>4}{:>5}{:>6}{:>6}{:>10}{:>11}{:>9}{:>9}{:>9}{:>7}".format(*header))
    for row in rows:
        print("  {:<26}{:>4}{:>5}{:>6}{:>6}{:>10}{:>11}{:>9}{:>9}{:>9}{:>7}".format(
            "{:02d}/{:02d}/{} {}h {}".format(*row["spec"]),
            row["periods"], row["trajectory"], row["moves"], row["with_projection"],
            row["current_depth"], row["other_depth_max"], row["current_compares"],
            row["year_layer"], "YES" if row["year_deep_is_decade_deep"] else "-",
            row["duplicate_period_lines"]))

    faults: list[str] = []
    for row in rows:
        name = "{:02d}/{:02d}/{}".format(*row["spec"][:3])
        if row["trajectory"] < 1:
            faults.append(f"{name}: 3.0 has no trajectory — it is a list of periods again")
        if row["moves"] < row["periods"]:
            faults.append(f"{name}: {row['periods'] - row['moves']} tick(s) carry no step line")
        if row["with_projection"] < row["periods"]:
            faults.append(f"{name}: {row['periods'] - row['with_projection']} period(s) never say "
                          "what they do to the natal chart")
        if row["current_depth"] <= row["other_depth_max"]:
            faults.append(f"{name}: the current đại vận is not read deeper than the others "
                          f"({row['current_depth']} vs {row['other_depth_max']})")
        if row["current_compares"] < 2:
            faults.append(f"{name}: the current đại vận does not compare itself with its neighbours")
        if row["year_layer"] < 1:
            faults.append(f"{name}: lưu niên does not say where it sits inside its đại vận")
        if row["year_deep_is_decade_deep"]:
            faults.append(f"{name}: lưu niên's chiều sâu is the đại vận's, word for word")
        if row["duplicate_period_lines"]:
            faults.append(f"{name}: {row['duplicate_period_lines']} luận giải line(s) repeated "
                          "across periods")

    print()
    if faults:
        for fault in faults:
            print("  FAULT:", fault)
        print(f"\n{len(faults)} fault(s)")
        return 1 if strict else 0
    print("  PART_3_PERIOD_READING_CONTENT_ACCEPTED — every đại vận states what it does to the "
          "natal chart, 3.0 is a trajectory, the current period is the deepest, and lưu niên is a "
          "layer on its đại vận rather than a second horoscope.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
