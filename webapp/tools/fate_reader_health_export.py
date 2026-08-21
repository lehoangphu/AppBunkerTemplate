"""Fate Reader — export what 2.5 SỨC KHOẺ & ÁP LỰC actually says, for human review.

**Dev-only, offline.** §16 of the domain-interpretation brief asks for a BEFORE/AFTER export of the
health card, its expanded body, the Tật Ách drill-down and the Bát Tự health section, so a human
reviewer can answer one question without reading any technical evidence:

    "What does this chart actually say about how I handle health, energy and pressure?"

    python webapp\\tools\\fate_reader_health_export.py
    python webapp\\tools\\fate_reader_health_export.py --chart 1990-06-03-17-nam > after.txt

Text rather than screenshots, deliberately. The reading UI is behind ``READING_STRUCTURE_V2`` and
needs a signed-in profile with a saved chart, so a screenshot of it is neither reproducible in CI nor
diffable — and what a reviewer of *this* change needs to compare is the sentences, which a diff shows
exactly and a picture does not. Run it on either side of a change and diff the output.

It prints the payload the page renders, not a re-derivation of it: the axis card comes from
:func:`fate_reader.product_synthesis.synthesize_axis` and the drill-down from
:func:`~fate_reader.product_synthesis.synthesize_palace`, which are the same calls
:mod:`fate_reader.reading_v2` makes.
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import domain_projection as dp  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import tuvi  # noqa: E402

DEFAULT = "1987-05-06-10-nu"


def parse_chart(spec: str) -> dict:
    year, month, day, hour, gender = spec.split("-")
    return {"day": int(day), "month": int(month), "year": int(year), "hour": int(hour),
            "gender": "nữ" if gender.lower().startswith("n") and gender.lower() != "nam" else "nam"}


def rule(title: str) -> None:
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


def bullets(label: str, items) -> None:
    if not items:
        return
    print(f"\n{label}")
    for item in items:
        print(f"  • {item}")


def classified(label: str, items, axis_id: str) -> None:
    """Every line with §13's classification beside it, which is the point of the export."""
    if not items:
        return
    print(f"\n{label}")
    for item in items:
        kind = dp.classify(item, axis_id, methodology_test=ps.is_methodology)
        flag = "!!" if kind in (dp.CROSS_DOMAIN_LEAK, dp.METHODOLOGY) else "  "
        print(f"  {flag} [{kind:22}] {item}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chart", default=DEFAULT,
                        help="YYYY-MM-DD-HH-nu|nam (default: the chart the defect was reported on)")
    args = parser.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):  # pragma: no cover
        pass

    spec = parse_chart(args.chart)
    chart = tuvi.build_chart(spec["day"], spec["month"], spec["year"], spec["hour"],
                             spec["gender"]).to_dict()
    axis = ps.synthesize_axis(chart, dp.AXIS_HEALTH)
    contract = dp.DOMAIN_CONTRACTS[dp.AXIS_HEALTH]

    print(f"Fate Reader — 2.5 SỨC KHOẺ & ÁP LỰC for {args.chart}")
    print(f"Domain question: {contract.question}")

    rule("2.5 COLLAPSED — what the card shows before it is opened")
    print(f"\nHEADLINE\n  {axis.summary or '(trống)'}")
    print(f"\nMẶT THUẬN\n  {axis.strength or '(trống)'}")
    print(f"\nCẦN LƯU Ý\n  {axis.watch_out or '(trống)'}")

    rule("2.5 EXPANDED — LUẬN GIẢI SÂU")
    print(f"\n{axis.core_theme}")
    classified("MẶT BIỂU HIỆN THUẬN", axis.strengths, dp.AXIS_HEALTH)
    classified("ĐIỂM DỄ MẤT CÂN BẰNG", axis.challenges, dp.AXIS_HEALTH)
    classified("THỰC HÀNH (thứ yếu, tối thiểu — §9)", axis.practical_expression, dp.AXIS_HEALTH)
    bullets("MÂU THUẪN", axis.tensions)
    bullets("NÓI GỌN", axis.summary_lines)
    bullets("CÁC CUNG LIÊN QUAN", [f"{p} — {r}" for p, r in axis.palace_roles])

    rule("§5 — which of the five health questions this chart can answer")
    answered = dp.health_questions_answered(axis.dimensions,
                                            has_palace_evidence=bool(axis.palace_roles))
    for key, label in sorted(dp.HEALTH_QUESTIONS.items()):
        print(f"  [{'x' if key in answered else ' '}] {key}. {label}")
    print("\n  (§5's last line: not forced. A question with no supporting dimension is left unanswered")
    print("   rather than answered generically.)")

    rule("TẬT ÁCH — the drill-down")
    palace = ps.synthesize_palace(chart, "Tật Ách")
    print(f"\n{palace.core_theme}")
    classified("MẶT THUẬN", palace.strengths, dp.AXIS_HEALTH)
    classified("CẦN LƯU Ý", palace.challenges, dp.AXIS_HEALTH)
    bullets("ĐÃ TÍNH CẢ", palace.modifier_subjects)

    rule("XEM CƠ SỞ LUẬN GIẢI — the projections that licensed the wording above")
    if not axis.projections:
        print("\n  (none — every input on this axis wrote its own domain)")
    for record in axis.projections:
        print(f"\n  {record.projection_rule_id}  ({record.projection_kind})")
        print(f"    nguồn        : {record.source_interpretation}")
        print(f"    chiều liên quan: {', '.join(record.relevant_dimensions) or '—'}")
        if record.excluded_dimensions:
            print(f"    chiều bị loại : {', '.join(record.excluded_dimensions)}")
        for text in record.translated_expression:
            print(f"    → {text}")

    rule("SUMMARY")
    lines = [t for _slot, t in
             [("coreTheme", axis.core_theme)]
             + [("s", s) for s in axis.strengths]
             + [("c", c) for c in axis.challenges]
             + [("p", p) for p in axis.practical_expression]]
    counts = {}
    for text in lines:
        kind = dp.classify(text, dp.AXIS_HEALTH, methodology_test=ps.is_methodology)
        counts[kind] = counts.get(kind, 0) + 1
    for key in dp.CLASSES:
        print(f"  {key:24} {counts.get(key, 0)}")
    bad = counts.get(dp.CROSS_DOMAIN_LEAK, 0) + counts.get(dp.METHODOLOGY, 0)
    print(f"\n  cross-domain + methodology on this card: {bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
