"""Which rule produced each unanchored health line, and whether it may be projected.

Diagnostic, not a check. Mirrors ``check_fate_reader_domain_projection`` §3 exactly — same axis,
same slots, same movability test — then attributes each surviving sentence to the rule whose
approved expression produced it. The decision *project / withhold / knowledge gap* is then made on
evidence rather than on a sentence reading oddly.
"""

from __future__ import annotations

import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import domain_projection as dp  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import tuvi  # noqa: E402

CHARTS = [
    (2, 8, 1990, 10, "nam"), (12, 3, 1987, 3, "nữ"), (25, 12, 1995, 22, "nam"),
    (1, 1, 2000, 0, "nữ"), (17, 6, 1978, 14, "nam"), (30, 9, 1983, 7, "nữ"),
    (5, 5, 2004, 18, "nam"), (21, 11, 1972, 12, "nữ"), (9, 4, 1960, 5, "nam"),
    (14, 7, 1965, 9, "nữ"), (28, 2, 1993, 16, "nam"), (3, 10, 2001, 20, "nữ"),
    (19, 1, 1969, 11, "nam"), (7, 12, 1988, 23, "nữ"),
]

ANCHORS = ("sức", "mệt", "hao", "nghỉ", "hồi", "năng lượng", "áp lực", "thể", "người",
           "căng", "nhịp", "bồi", "dưỡng", "tải")

SLOTS = ("strength", "challenge", "practical")


def anchored(text: str) -> bool:
    low = (text or "").casefold()
    return any(a in low for a in ANCHORS)


def axis_sentences(axis):
    out = [("coreTheme", axis.core_theme)]
    out.extend(("strength", s) for s in axis.strengths)
    out.extend(("challenge", c) for c in axis.challenges)
    out.extend(("practical", p) for p in axis.practical_expression)
    out.extend(("noiGon", s) for s in axis.summary_lines)
    out.extend(("tension", t) for t in axis.tensions)
    return [(slot, t) for slot, t in out if (t or "").strip()]


def main() -> int:
    others = [a for a in dp.AXIS_IDS if a != dp.AXIS_HEALTH]
    by_rule: Counter = Counter()
    by_sentence: Counter = Counter()
    origin: dict[str, set] = {}
    unattributed: Counter = Counter()

    for spec in CHARTS:
        chart = tuvi.build_chart(*spec).to_dict()
        axis = ps.synthesize_axis(chart, dp.AXIS_HEALTH)
        if axis.is_empty:
            continue

        # Rebuild the projection for every firing this axis could have used, so a sentence is traced
        # to the rule that produced it rather than guessed at from its wording.
        produced: dict[str, set] = {}
        for f in pi.evaluate(chart):
            for texts in (f.rule.positive_expression_vi, f.rule.risk_expression_vi):
                for text in ps._project(texts, f, dp.AXIS_HEALTH):  # noqa: SLF001
                    produced.setdefault(text, set()).add(f.rule_id)
        for d in ps.DIMENSION_PRACTICE:
            line = dp.practice_for(d, dp.AXIS_HEALTH, ps.DIMENSION_PRACTICE)
            if line:
                produced.setdefault(line, set()).add(f"DIMENSION_PRACTICE/{d}")

        for slot, text in axis_sentences(axis):
            if slot not in SLOTS:
                continue
            if anchored(text) or any(dp.leaks(text, a) for a in others):
                continue
            by_sentence[text] += 1
            rules = produced.get(text) or set()
            if rules:
                for rid in sorted(rules):
                    by_rule[rid] += 1
                    origin.setdefault(rid, set()).add(text)
            else:
                unattributed[text] += 1

    print(f"UNANCHORED HEALTH SENTENCES — {sum(by_sentence.values())} occurrence(s), "
          f"{len(by_sentence)} distinct, over {len(CHARTS)} charts\n")

    print("--- by rule ---")
    for rid, n in by_rule.most_common():
        print(f"{n:>4}x  {rid}")
        for text in sorted(origin[rid])[:4]:
            print(f"        {text}")
    if unattributed:
        print("\n--- not attributable to a rule expression ---")
        for text, n in unattributed.most_common():
            print(f"{n:>4}x  {text}")

    print("\n--- distinct sentences, most frequent first ---")
    for text, n in by_sentence.most_common():
        print(f"{n:>4}x  {text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
