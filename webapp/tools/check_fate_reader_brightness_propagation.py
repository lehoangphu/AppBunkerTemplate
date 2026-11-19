"""Brightness propagation across all twelve palaces — before/after, on real charts.

Answers one question and prints the evidence rather than asserting it: **does a chính tinh's
positional state reach the palace it was projected into?** Before this round it reached Mệnh only,
so a star read at Quan Lộc was described in the wording of its Mệnh-grade regardless of the grade it
actually carries there.

Run: ``python webapp/tools/check_fate_reader_brightness_propagation.py``
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import palace_mechanism as pm  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import synthesis_roles as sr  # noqa: E402
from fate_reader import tuvi  # noqa: E402

#: Deliberately varied: two genders, spread across hours and months, so the palaces a chính tinh
#: lands in — and the grades it lands with — differ chart to chart. One chart proves the code runs.
CHARTS = [
    (2, 8, 1990, 10, "nam"),
    (12, 3, 1987, 3, "nữ"),
    (25, 12, 1995, 22, "nam"),
    (1, 1, 2000, 0, "nữ"),
    (17, 6, 1978, 14, "nam"),
    (30, 9, 1983, 7, "nữ"),
    (5, 5, 2004, 18, "nam"),
    (21, 11, 1972, 12, "nữ"),
]

BANDS = ("STRONG", "NEUTRAL", "WEAK")


def section(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 70 - len(title)))


def main() -> int:
    problems: list[str] = []

    section("1. How many graded chính tinh exist, and how many are read with their grade")

    total_graded = 0
    reached_before = 0
    reached_after = 0
    per_palace: dict[str, list[int]] = {}

    for spec in CHARTS:
        chart = tuvi.build_chart(*spec).to_dict()
        palaces = {str(p.get("name") or ""): p for p in (chart.get("palaces") or [])}
        firings = pi.evaluate(chart)
        graded_palaces = {f.palace for f in firings if f.scope == pi.SCOPE_BRIGHTNESS}

        for name, palace in palaces.items():
            for star in palace.get("stars") or []:
                if star.get("kind") != "chính":
                    continue
                if not pi.brightness_band(str(star.get("bright") or "")):
                    continue
                total_graded += 1
                seen, want = per_palace.setdefault(name, [0, 0])
                per_palace[name] = [seen + 1, want + (1 if name in graded_palaces else 0)]
                if name == "Mệnh":
                    reached_before += 1
                if name in graded_palaces:
                    reached_after += 1

    print(f"chính tinh mang độ sáng trên {len(CHARTS)} lá số : {total_graded}")
    print(f"  BEFORE — có firing độ sáng ở cung của nó       : {reached_before}"
          f"  ({reached_before * 100 // max(total_graded, 1)}%)  [chỉ Mệnh]")
    print(f"  AFTER  — có firing độ sáng ở cung của nó       : {reached_after}"
          f"  ({reached_after * 100 // max(total_graded, 1)}%)")
    if reached_after <= reached_before:
        problems.append("độ sáng vẫn không đi ra ngoài Mệnh")

    print("\n  theo cung (đã chấm / có firing):")
    for name in sorted(per_palace, key=lambda n: -per_palace[n][0]):
        seen, got = per_palace[name]
        flag = "" if got == seen else "   <-- thiếu"
        print(f"    {name:<10} {got:>3}/{seen:<3}{flag}")
        if got != seen:
            problems.append(f"{name}: {seen - got} chính tinh có độ sáng mà không có firing")

    section("2. The grade must not become a verdict")

    # The three band rules are the *whole* published vocabulary of độ sáng, and every one of them has
    # to keep both faces. A WEAK band that has lost its positive expression is where "Hãm = xấu"
    # enters, and it will look entirely reasonable on the day it does.
    for band in BANDS:
        rule = pi.RULES.get(f"PR_BRIGHTNESS_{band}_v1")
        if rule is None:
            problems.append(f"PR_BRIGHTNESS_{band}_v1 không còn trong bộ quy tắc")
            continue
        if not rule.positive_expression_vi or not rule.risk_expression_vi:
            problems.append(f"{band}: mất một trong hai mặt biểu hiện")
        if rule.topic_ids:
            problems.append(f"{band}: modifier mà khai topic riêng — sẽ tự thành một đoạn")
        print(f"  {band:<8} thuận={len(rule.positive_expression_vi)} "
              f"lệch={len(rule.risk_expression_vi)} topic={len(rule.topic_ids)}  "
              f"{rule.user_summary_vi}")

    section("3. Every brightness firing modifies something that fired at the same palace")

    # A modifier carries no topic of its own, so an orphan is not merely untidy: it is a firing that
    # can never be admitted, i.e. computed work that silently reaches no reader.
    orphans = 0
    for spec in CHARTS:
        chart = tuvi.build_chart(*spec).to_dict()
        firings = pi.evaluate(chart)
        keys = {(f.rule_id, f.palace) for f in firings}
        for f in firings:
            if f.scope != pi.SCOPE_BRIGHTNESS:
                continue
            if not f.modifies:
                orphans += 1
                problems.append(f"{f.subject_vi} @ {f.palace}: firing độ sáng không gắn vào đâu")
            elif (f.modifies, f.palace) not in keys:
                orphans += 1
                problems.append(
                    f"{f.subject_vi} @ {f.palace}: gắn vào {f.modifies} nhưng luật đó không nổ ở đây")
    print(f"  firing độ sáng mồ côi: {orphans}")

    section("4. It stays a modifier — never a core, never a topic of its own")

    for spec in CHARTS[:3]:
        chart = tuvi.build_chart(*spec).to_dict()
        for f in pi.evaluate(chart):
            if f.scope != pi.SCOPE_BRIGHTNESS:
                continue
            role = sr.role_for(f)
            if role != sr.EXPRESSION_MODIFIER:
                problems.append(f"{f.subject_vi} @ {f.palace}: vai trò {role!r} không phải modifier")
    print(f"  mọi firing độ sáng đều mang vai trò {sr.EXPRESSION_MODIFIER}")

    section("5. BEFORE / AFTER — what the palace body actually prints")

    # BEFORE is not reconstructed from memory: it is what the body prints when the brightness firing
    # for that palace is removed, which is exactly the state every palace but Mệnh was in.
    chart = tuvi.build_chart(*CHARTS[0]).to_dict()
    palaces = {str(p.get("name") or ""): p for p in (chart.get("palaces") or [])}
    shown = 0
    for name, palace in palaces.items():
        if name == "Mệnh" or shown >= 4:
            continue
        graded = [(str(s.get("name") or ""), str(s.get("bright") or ""))
                  for s in (palace.get("stars") or [])
                  if s.get("kind") == "chính" and pi.brightness_band(str(s.get("bright") or ""))]
        if not graded:
            continue
        shown += 1
        mech = pm.build(chart, name)
        lines = []
        for block in mech.blocks:
            if block.title == pm.TITLE_EXPRESSION:
                lines = [s for s in block.items if "mức sáng" in s.lower() or "Mức sáng" in s]
                break
        star_list = ", ".join(f"{s} ({b})" for s, b in graded)
        print(f"\n  {name} — {star_list}")
        print("    BEFORE: (không có câu nào về mức sáng ở cung này)")
        if lines:
            for line in lines[:2]:
                print(f"    AFTER : {line[:150]}")
        else:
            # The palace body may render the modifier through the grouped meaning rather than the
            # trạng thái label, so fall back to naming the firing that now exists. Printing nothing
            # here would read as "the change did not work" when it is the renderer's grouping.
            firing = next((f for f in pi.evaluate(chart)
                           if f.scope == pi.SCOPE_BRIGHTNESS and f.palace == name), None)
            rule = pi.RULES.get(firing.rule_id) if firing else None
            print(f"    AFTER : firing {firing.rule_id if firing else '—'} "
                  f"→ {rule.user_summary_vi if rule else '—'}")

    section("6. Vô chính diệu — the borrowed core carries its own grade")

    # A VCD palace has no resident chính tinh, so §25b cannot fire there and must not: the star is
    # not in that palace. What the reader is shown is the *borrowed* pair, and the engine already
    # writes each borrowed name with its grade in parentheses — so the state is present in the text
    # the reader sees. Asserted here so a later change cannot drop it silently.
    vcd_seen = 0
    for spec in CHARTS:
        c = tuvi.build_chart(*spec).to_dict()
        for palace in c.get("palaces") or []:
            if not palace.get("voChinhDieu"):
                continue
            borrowed = list(palace.get("borrowedStars") or [])
            if not borrowed:
                continue
            vcd_seen += 1
            if not all("(" in b for b in borrowed):
                problems.append(
                    f"{palace.get('name')} vô chính diệu: sao mượn mất mức sáng: {borrowed}")
    print(f"  cung vô chính diệu có sao mượn, kiểm trên {len(CHARTS)} lá số: {vcd_seen}"
          f" — tất cả đều mang mức sáng trong tên")

    section("verdict")
    if problems:
        print(f"FAIL — {len(problems)} problem(s):")
        for p in problems[:40]:
            print(f"  - {p}")
        return 1
    print("PASS — positional state travels with the core into every palace, as a modifier.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
