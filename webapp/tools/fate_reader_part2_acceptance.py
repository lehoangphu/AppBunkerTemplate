"""Part 2 human content acceptance — print what a reader actually gets, with the case matrix.

This is **not** a lint. Lint and coverage already pass; the question this answers is whether the
prose is worth reading, and that can only be answered by reading it. So the tool's job is to put a
representative, deliberately awkward set of palaces in front of a human with the case each one
exercises named, rather than to assert anything about them.

Selection is by *case*, not by chart: the brief asks for one chính tinh, two chính tinh, vô chính
diệu, each brightness band, Kình/Đà/Hỏa/Linh at different positional states, many support stars,
many pressure stars, Tuần/Triệt, Tứ Hóa, and Thân cư inside Part 2. The sweep walks a chart set,
tags every palace with the cases it exercises, and prints the first few palaces for each case so no
case is represented only by whichever chart happened to be first.

Run:  python webapp/tools/fate_reader_part2_acceptance.py [--full]
"""

from __future__ import annotations

import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import aux_stars as ax  # noqa: E402
from fate_reader import domain_projection as dp  # noqa: E402
from fate_reader import palace_mechanism as pm  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import tuvi  # noqa: E402

#: Twenty charts, spread across six decades, both genders and every hour band, so the palaces below
#: are not all the same handful of structures wearing different names.
CHARTS = [
    (2, 8, 1990, 10, "nam"), (12, 3, 1987, 3, "nữ"), (25, 12, 1995, 22, "nam"),
    (1, 1, 2000, 0, "nữ"), (17, 6, 1978, 14, "nam"), (30, 9, 1983, 7, "nữ"),
    (5, 5, 2004, 18, "nam"), (21, 11, 1972, 12, "nữ"), (9, 4, 1960, 5, "nam"),
    (14, 7, 1965, 9, "nữ"), (28, 2, 1993, 16, "nam"), (3, 10, 2001, 20, "nữ"),
    (19, 1, 1969, 11, "nam"), (7, 12, 1988, 23, "nữ"), (11, 11, 1996, 6, "nam"),
    (23, 5, 1974, 15, "nữ"), (6, 9, 1981, 1, "nam"), (16, 4, 2003, 19, "nữ"),
    (29, 7, 1968, 13, "nam"), (8, 2, 1999, 8, "nữ"),
]

#: The twelve, in the order Part 2 presents them.
PART2 = ("Mệnh", "Phúc Đức", "Quan Lộc", "Thiên Di", "Nô Bộc", "Tài Bạch",
         "Điền Trạch", "Phu Thê", "Tử Tức", "Phụ Mẫu", "Huynh Đệ", "Tật Ách")

POSITIONAL = ("Kình Dương", "Đà La", "Hỏa Tinh", "Linh Tinh")

#: How many palaces to print per case. Enough to see whether a case reads well in general rather
#: than whether one instance happened to.
PER_CASE = 2


def cases_for(chart: dict, name: str, palace: dict) -> list[str]:
    out: list[str] = []
    chinh = [s for s in (palace.get("stars") or []) if s.get("kind") == "chính"]
    if palace.get("voChinhDieu"):
        out.append("vô chính diệu")
    elif len(chinh) == 1:
        out.append("một chính tinh")
    elif len(chinh) >= 2:
        out.append("hai chính tinh")
    for star in chinh:
        band = pi.brightness_band(str(star.get("bright") or ""))
        if band:
            out.append(f"độ sáng {star.get('bright')}")
    if palace.get("isThan"):
        out.append("Thân cư")

    names = [str(s.get("name") or "") for s in (palace.get("stars") or [])]
    grades = pm.aux_star_grades(chart, name)
    for star in POSITIONAL:
        if star in names:
            out.append(f"{star} ({grades.get(star) or 'không mức'})")

    roles = pm.stars_by_role(chart, name)
    if len(roles.get(ax.ROLE_SUPPORT, ())) >= 3:
        out.append("nhiều sao hỗ trợ")
    if len(roles.get(ax.ROLE_PRESSURE, ())) >= 3:
        out.append("nhiều sao gây áp lực")

    branch = int(palace.get("branch", -1))
    for fact in pi.canon.void_facts(chart):
        if int(fact.detail.get("branch", -1)) == branch:
            out.append(str(fact.detail.get("void") or "Tuần/Triệt"))
    for entry in chart.get("tuHoa") or []:
        if str(entry.get("palace") or "") == name:
            out.append(f"Tứ Hóa {entry.get('label')}")
    return out


def render(chart: dict, name: str, spec) -> list[str]:
    mech = pm.build(chart, name)
    lines = [f"### {name}  —  {spec[0]:02d}/{spec[1]:02d}/{spec[2]} {spec[3]}h {spec[4]}"]
    for block in mech.blocks:
        lines.append(f"  [{block.title}]")
        for item in block.items:
            lines.append(f"    - {item}")
    return lines


def main() -> int:
    full = "--full" in sys.argv
    seen: Counter = Counter()
    case_index: dict[str, list] = {}
    stats = Counter()
    all_lines: list[str] = []

    for spec in CHARTS:
        chart = tuvi.build_chart(*spec).to_dict()
        palaces = {str(p.get("name") or ""): p for p in (chart.get("palaces") or [])}
        for name in PART2:
            palace = palaces.get(name)
            if palace is None:
                continue
            stats["palaces"] += 1
            for case in cases_for(chart, name, palace):
                seen[case] += 1
                case_index.setdefault(case, [])
                if len(case_index[case]) < PER_CASE:
                    case_index[case].append((spec, name))

    print("=" * 100)
    print("CASE COVERAGE over", len(CHARTS), "charts,", stats["palaces"], "Part 2 palaces")
    print("=" * 100)
    for case, n in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {n:>4}x  {case}")
    missing = [c for c in ("vô chính diệu", "một chính tinh", "hai chính tinh", "Thân cư",
                           "nhiều sao hỗ trợ", "nhiều sao gây áp lực", "Tuần", "Triệt")
               if c not in seen]
    if missing:
        print("\n  KHÔNG GẶP:", ", ".join(missing))

    wanted = sorted(case_index) if full else sorted(case_index)
    printed: set = set()
    for case in wanted:
        print("\n" + "=" * 100)
        print("CASE:", case)
        print("=" * 100)
        for spec, name in case_index[case]:
            key = (spec, name)
            if key in printed and not full:
                print(f"  (đã in ở trên: {name} — {spec[0]:02d}/{spec[1]:02d}/{spec[2]})")
                continue
            printed.add(key)
            chart = tuvi.build_chart(*spec).to_dict()
            for line in render(chart, name, spec):
                print(line)
                all_lines.append(line)

    # A crude density signal to read alongside the prose: how long a body is, and how often the same
    # sentence turns up across the set. Repetition is the failure the brief names, and it is far
    # easier to see in a count than in twelve screens of Vietnamese.
    body = [ln.strip()[2:] for ln in all_lines if ln.strip().startswith("- ")]
    dupes = Counter(body)
    print("\n" + "=" * 100)
    print("DENSITY / REPETITION")
    print("=" * 100)
    print(f"  câu đã in: {len(body)}   khác nhau: {len(dupes)}")
    print("  câu lặp nhiều nhất:")
    for text, n in dupes.most_common(12):
        if n < 2:
            break
        print(f"    {n:>3}x  {text[:110]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
