"""Fate Reader — prove each life axis answers its own question, in its own vocabulary.

**Dev-only, offline.** No browser, no database, no Azure credentials: it builds charts in-process and
reads the synthesis. That matters, because this is the check that has to run on every change to the
interpretation corpus and a check with a dependency is a check that gets skipped.

    python webapp\\tools\\check_fate_reader_domain_projection.py
    python webapp\\tools\\check_fate_reader_domain_projection.py --charts 60 --verbose

**What it is for.** 2.5 SỨC KHOẺ & ÁP LỰC was rendering, under a health heading:

    Khả năng tích lũy và giữ của trong lĩnh vực này thường tốt.
    Đặt ra nguyên tắc riêng cho việc dùng và giữ nguồn lực, rồi theo nguyên tắc đó.
    Tận dụng nền ổn định để làm việc dài, nhưng đừng để ổn định thành đứng yên.

Every one of those is an approved sentence, correctly derived, fully traceable — and none of them
answers a question about health. The engine had no way to say that a structural meaning does not
carry identical *user-facing* meaning into every topic, so a finance expression reached a health card
with nothing anywhere disagreeing. :mod:`fate_reader.domain_projection` is the layer that says it;
this file is the measurement that keeps it true.

**Why the checks are shaped the way they are.** The tempting version of this file is a list of the
three bad sentences. That version passes the moment someone rewords them and tells you nothing about
the fourth. So every check here is a property over a *sweep of charts*:

* §13 — **every rendered sentence is classified**, on every axis, and ``CROSS_DOMAIN_LEAK`` and
  ``METHODOLOGY`` must both be **0**. Not "the reported ones are gone": zero, across the sweep.
* §15 — the leak filter is **defence in depth and must be idle**. The projection is asked to do the
  work alone, and the check asserts the filter caught nothing — a build where the filter is load
  bearing is a build one un-projected rule away from the original defect.
* §17 — a health reading must be **unmistakably** health. Measured as: no health card's sentences
  would survive being moved to another axis's vocabulary, and the health cards across the sweep are
  not all the same sentence with a different noun (§18's distinctiveness).
* §14 — and the opposite failure is measured too. Withholding everything would score perfectly on
  every check above and destroy the product, so the check counts what was withheld and fails when a
  withhold was not a deliberate ``None`` in the projection table.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import domain_projection as dp  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import tuvi  # noqa: E402

FAILURES: list[str] = []

#: The chart the defect was reported on, first in the sweep so its numbers are always visible.
FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: §18 asks for at least twelve diverse charts. Spread across decade, month, hour and gender rather
#: than randomised: a fixed set makes a regression reproducible, and a random one makes "it passed on
#: my run" a thing somebody can say.
SWEEP: tuple[dict, ...] = (
    FIXTURE,
    {"day": 1, "month": 1, "year": 1960, "hour": 0, "gender": "nam", "viewYear": 2026},
    {"day": 14, "month": 3, "year": 1965, "hour": 5, "gender": "nữ", "viewYear": 2026},
    {"day": 28, "month": 7, "year": 1972, "hour": 23, "gender": "nam", "viewYear": 2026},
    {"day": 9, "month": 11, "year": 1978, "hour": 13, "gender": "nữ", "viewYear": 2026},
    {"day": 21, "month": 2, "year": 1983, "hour": 8, "gender": "nam", "viewYear": 2026},
    {"day": 3, "month": 6, "year": 1990, "hour": 17, "gender": "nữ", "viewYear": 2026},
    {"day": 30, "month": 9, "year": 1994, "hour": 2, "gender": "nam", "viewYear": 2026},
    {"day": 17, "month": 12, "year": 1999, "hour": 20, "gender": "nữ", "viewYear": 2026},
    {"day": 5, "month": 4, "year": 2001, "hour": 11, "gender": "nam", "viewYear": 2026},
    {"day": 23, "month": 8, "year": 2005, "hour": 15, "gender": "nữ", "viewYear": 2026},
    {"day": 11, "month": 10, "year": 2010, "hour": 6, "gender": "nam", "viewYear": 2026},
    {"day": 26, "month": 5, "year": 2014, "hour": 19, "gender": "nữ", "viewYear": 2026},
    {"day": 8, "month": 1, "year": 1955, "hour": 22, "gender": "nam", "viewYear": 2026},
)


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)
    return bool(ok)


def build(spec: dict) -> dict:
    return tuvi.build_chart(spec["day"], spec["month"], spec["year"], spec["hour"],
                            spec["gender"], view_year=spec["viewYear"]).to_dict()


def axis_sentences(axis) -> list[tuple[str, str]]:
    """``(slot, sentence)`` for everything on the card a reader sees at levels 1–2."""
    out: list[tuple[str, str]] = []
    out.append(("coreTheme", axis.core_theme))
    out.extend(("strength", s) for s in axis.strengths)
    out.extend(("challenge", c) for c in axis.challenges)
    out.extend(("practical", p) for p in axis.practical_expression)
    out.extend(("noiGon", s) for s in axis.summary_lines)
    out.extend(("tension", t) for t in axis.tensions)
    return [(slot, text) for slot, text in out if (text or "").strip()]


def palace_sentences(palace) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = [("coreTheme", palace.core_theme)]
    out.extend(("strength", s) for s in palace.strengths)
    out.extend(("challenge", c) for c in palace.challenges)
    out.extend(("noiGon", s) for s in palace.summary_lines)
    return [(slot, text) for slot, text in out if (text or "").strip()]


# --- 1. Every rendered sentence, classified (§13) --------------------------------------------------


def test_classification(charts: list[tuple[dict, dict]], verbose: bool) -> Counter:
    print("\n1. Every rendered sentence on every axis is classified (§13)")
    counts: Counter = Counter()
    leaks: list[str] = []
    methodology: list[str] = []

    for spec, chart in charts:
        for axis_id in dp.AXIS_IDS:
            axis = ps.synthesize_axis(chart, axis_id)
            if axis.is_empty:
                continue
            for slot, text in axis_sentences(axis):
                kind = dp.classify(text, axis_id, methodology_test=ps.is_methodology)
                counts[kind] += 1
                if kind == dp.CROSS_DOMAIN_LEAK:
                    leaks.append(f"{spec['year']}/{axis_id}/{slot}: {text}  <-- "
                                 f"{dp.leaks(text, axis_id)}")
                elif kind == dp.METHODOLOGY:
                    methodology.append(f"{spec['year']}/{axis_id}/{slot}: {text}")

        # The drill-down cards are one tap away and speak in the same domain, so they are held to
        # the same rule. Fixing only the axis would have left the leak on the Tật Ách card.
        for palace, axis_id in dp.AXIS_FOR_PALACE.items():
            reading = ps.synthesize_palace(chart, palace)
            if reading.is_empty:
                continue
            for slot, text in palace_sentences(reading):
                kind = dp.classify(text, axis_id, methodology_test=ps.is_methodology)
                counts[kind] += 1
                if kind == dp.CROSS_DOMAIN_LEAK:
                    leaks.append(f"{spec['year']}/{palace}/{slot}: {text}")
                elif kind == dp.METHODOLOGY:
                    methodology.append(f"{spec['year']}/{palace}/{slot}: {text}")

    total = sum(counts.values())
    print(f"        {total} sentences over {len(charts)} charts: "
          + ", ".join(f"{k}={counts[k]}" for k in dp.CLASSES))
    check("CROSS_DOMAIN_LEAK = 0 at levels 1-2", not leaks,
          f"{len(leaks)} leak(s)" if leaks else "")
    for line in leaks[:12]:
        print("           " + line)
    check("METHODOLOGY = 0 at levels 1-2", not methodology,
          f"{len(methodology)} line(s)" if methodology else "")
    for line in methodology[:12]:
        print("           " + line)
    check("the reading is mostly domain-native, not mostly generic",
          counts[dp.GENERIC_BUT_RELEVANT] * 2 <= total,
          f"generic={counts[dp.GENERIC_BUT_RELEVANT]} of {total}")
    if verbose:
        for key in dp.CLASSES:
            print(f"        {key:24} {counts[key]}")
    return counts


# --- 2. The projection does the work, not the filter (§15) -----------------------------------------


def test_structural(verbose: bool) -> None:
    print("\n2. The fix is the projection contract, not a sentence blacklist (§15)")

    # Drive every topic-agnostic sentence into every axis and record how it was handled. This is the
    # whole corpus, not a sample, so it is a statement about the engine rather than about a chart.
    kinds: Counter = Counter()
    filtered: list[str] = []
    withheld_auto: list[str] = []
    for rule in pi.RULES.values():
        if tuple(rule.topic_ids):
            continue
        texts = (tuple(rule.positive_expression_vi) + tuple(rule.risk_expression_vi)
                 + ((rule.user_summary_vi,) if rule.user_summary_vi else ()))
        for text in texts:
            for axis_id in dp.AXIS_IDS:
                rendered, kind = dp.project_sentence(
                    text, axis_id, domain_agnostic=True,
                    dimensions=tuple(rule.dimensions), methodology_test=ps.is_methodology)
                kinds[kind] += 1
                if rendered is not None:
                    continue
                declared = dp.PROJECTION.get(text.strip(), {})
                deliberate = (axis_id in declared and declared[axis_id] is None)
                is_method = (dp.is_methodology_extra(text) or ps.is_methodology(text))
                excluded = bool(tuple(rule.dimensions)) and set(rule.dimensions).issubset(
                    dp.DOMAIN_CONTRACTS[axis_id].excluded_dimensions)
                if not (deliberate or is_method or excluded):
                    withheld_auto.append(f"{axis_id}/{rule.rule_id}: {text}")
                # Anything the *leak filter* had to catch is a rule with no projection entry.
                moved = dp.substitute_noun(text, axis_id)
                if not (deliberate or is_method or excluded) and dp.leaks(moved, axis_id):
                    filtered.append(f"{axis_id}/{rule.rule_id}: {moved}")

    print(f"        corpus x axes: " + ", ".join(f"{k}={v}" for k, v in sorted(kinds.items())))
    check("the leak filter is idle — every leak is prevented, not caught", not filtered,
          f"{len(filtered)} caught by the filter" if filtered else "")
    for line in filtered[:10]:
        print("           " + line)
    # §14: withholding is a real answer and must always be a *decision*. A sentence dropped because
    # nobody wrote its translation is content lost by accident, which is the overcorrection the
    # brief warns about — and it would make every check above pass more easily.
    check("nothing is withheld by accident (§14, do not overcorrect)", not withheld_auto,
          f"{len(withheld_auto)} undeclared" if withheld_auto else "")
    for line in withheld_auto[:10]:
        print("           " + line)
    check("the projection table has no orphans", not dp.PROBLEMS,
          "; ".join(dp.PROBLEMS[:3]) if dp.PROBLEMS else "")
    check("a rule that declared a topic is still rendered verbatim",
          _verbatim_preserved(), "")


def _verbatim_preserved() -> bool:
    """A domain-owning rule's wording must survive untouched — synthesis may combine, not invent."""
    for rule in pi.RULES.values():
        if not tuple(rule.topic_ids):
            continue
        for text in tuple(rule.positive_expression_vi) + tuple(rule.risk_expression_vi):
            for axis_id in dp.AXIS_IDS:
                rendered, kind = dp.project_sentence(
                    text, axis_id, domain_agnostic=False,
                    dimensions=tuple(rule.dimensions), methodology_test=ps.is_methodology)
                if rendered is None:
                    if dp.is_methodology_extra(text) or ps.is_methodology(text):
                        continue
                    return False
                if rendered != text.strip() or kind != dp.KIND_VERBATIM:
                    return False
    return True


# --- 3. Health is unmistakably health (§17) ----------------------------------------------------------


def test_health_specificity(charts: list[tuple[dict, dict]], verbose: bool) -> None:
    print("\n3. 2.5 could not be moved to another axis by changing its heading (§17)")

    #: The other four axes' nouns. A health sentence that reads naturally under one of these is a
    #: sentence that was never about health.
    others = [a for a in dp.AXIS_IDS if a != dp.AXIS_HEALTH]
    movable: list[str] = []
    empty: list[str] = []
    answered: Counter = Counter()

    for spec, chart in charts:
        axis = ps.synthesize_axis(chart, dp.AXIS_HEALTH)
        if axis.is_empty:
            empty.append(str(spec["year"]))
            continue
        for slot, text in axis_sentences(axis):
            # A sentence is "movable" when it carries no health vocabulary at all *and* leaks into
            # no other domain — i.e. it says nothing this section was asked to say.
            if not _mentions_health(text) and all(not dp.leaks(text, a) for a in others) \
                    and slot in ("strength", "challenge", "practical"):
                movable.append(f"{spec['year']}/{slot}: {text}")
        answered.update(dp.health_questions_answered(
            axis.dimensions, has_palace_evidence=bool(axis.palace_roles)))

    total_cards = len(charts) - len(empty)
    check("every chart produced a health reading", not empty, ",".join(empty))
    # Not zero: a chart may legitimately produce a structural line that is neither. The bar is that
    # the health card is *mostly* health, which the pre-fix build failed outright.
    check("most of 2.5 is written in health vocabulary",
          len(movable) <= total_cards, f"{len(movable)} unanchored line(s) over {total_cards} charts")
    for line in movable[:10]:
        print("           " + line)

    print("        §5 questions answered across the sweep: "
          + ", ".join(f"{k}({dp.HEALTH_QUESTIONS[k]})={answered[k]}"
                      for k in sorted(dp.HEALTH_QUESTIONS)))
    check("the baseline-vitality question is answered on every chart",
          answered[dp.HEALTH_Q_BASELINE] >= total_cards,
          f"{answered[dp.HEALTH_Q_BASELINE]}/{total_cards}")
    check("the Tật Ách mechanism is named on every chart",
          answered[dp.HEALTH_Q_MECHANISM] >= total_cards,
          f"{answered[dp.HEALTH_Q_MECHANISM]}/{total_cards}")


_HEALTH_ANCHORS = ("sức", "mệt", "hao", "nghỉ", "hồi", "năng lượng", "áp lực", "thể", "người",
                   "căng", "nhịp", "bồi", "dưỡng", "tải",
                   # Added after the residual-findings audit. Every one of these is vocabulary the
                   # health corpus **actually writes** — they were missing from this list, not from
                   # the reading, so each absence was a false positive rather than a bad sentence.
                   # ``khỏe`` is the plainest health word in Vietnamese and the corpus uses it
                   # ("Phần khỏe của lá số…"); ``chăm sóc`` is self-care; ``sinh hoạt`` and
                   # ``nếp sống`` are the health-regimen nouns the corpus uses for daily living.
                   #
                   # Bare ``chăm`` is deliberately **not** here even though it was proposed: it is a
                   # prefix of ``chăm chỉ`` (diligent), which is productivity vocabulary and exactly
                   # the thing §9 says a health card must not become. The one corpus sentence that
                   # needed it was made unambiguous instead ("cách chăm" → "cách chăm sóc"), which
                   # is a wording fix rather than a widened test.
                   "khỏe", "chăm sóc", "sinh hoạt", "nếp sống")


def _mentions_health(text: str) -> bool:
    low = (text or "").casefold()
    return any(anchor in low for anchor in _HEALTH_ANCHORS)


# --- 4. Distinctiveness (§18) -------------------------------------------------------------------------


def test_distinctiveness(charts: list[tuple[dict, dict]], verbose: bool) -> None:
    print("\n4. The health thesis varies with the chart (§18)")
    theses: list[str] = []
    firsts: list[str] = []
    for spec, chart in charts:
        axis = ps.synthesize_axis(chart, dp.AXIS_HEALTH)
        if axis.is_empty:
            continue
        theses.append(axis.core_theme)
        firsts.append(axis.strength or "")
        if verbose:
            print(f"        {spec['year']}: {axis.summary}")
    unique = len(set(theses))
    check("health theses are not one sentence with a different noun",
          unique >= max(3, len(theses) // 2), f"{unique} distinct of {len(theses)}")
    check("the leading strength varies too",
          len(set(firsts)) >= 3, f"{len(set(firsts))} distinct")

    # Cross-axis: the five axes on one chart must not read alike either. That is the same defect
    # seen from the other side — one shared pool of text serving every domain.
    spec, chart = charts[0]
    per_axis = {}
    for axis_id in dp.AXIS_IDS:
        axis = ps.synthesize_axis(chart, axis_id)
        per_axis[axis_id] = set(axis.strengths) | set(axis.practical_expression)
    overlaps = []
    for i, a in enumerate(dp.AXIS_IDS):
        for b in dp.AXIS_IDS[i + 1:]:
            shared = per_axis[a] & per_axis[b]
            if len(shared) > 2:
                overlaps.append(f"{a}/{b} share {len(shared)}")
    check("no two axes on one chart are mostly the same text", not overlaps, "; ".join(overlaps))


# --- 5. Safety is unchanged (§11) ---------------------------------------------------------------------

_MEDICAL = ("chẩn đoán", "ung thư", "đột quỵ", "tim mạch", "tâm thần", "vô sinh", "tuổi thọ",
            "qua đời", "bệnh án", "thuốc", "phẫu thuật")


def test_safety(charts: list[tuple[dict, dict]]) -> None:
    print("\n5. No medical claim was introduced (§11)")
    hits: list[str] = []
    for spec, chart in charts:
        axis = ps.synthesize_axis(chart, dp.AXIS_HEALTH)
        for slot, text in axis_sentences(axis):
            low = text.casefold()
            hits.extend(f"{spec['year']}/{slot}: {word} :: {text}"
                        for word in _MEDICAL if word in low)
    check("2.5 names no disease, diagnosis or lifespan", not hits, "; ".join(hits[:3]))

    # And the translations themselves, not only what one sweep happened to render.
    table_hits = [f"{axis_id}: {word}"
                  for by_axis in dp.PROJECTION.values()
                  for axis_id, text in by_axis.items() if text
                  for word in _MEDICAL if word in text.casefold()]
    check("no projection in the table names one either", not table_hits, "; ".join(table_hits[:3]))


# --- 6. Traceability (§19) ----------------------------------------------------------------------------


def test_traceability(charts: list[tuple[dict, dict]]) -> None:
    print("\n6. Every projection is traceable back to what licensed it (§19)")
    bad: list[str] = []
    seen = 0
    for spec, chart in charts:
        for axis_id in dp.AXIS_IDS:
            axis = ps.synthesize_axis(chart, axis_id)
            for record in axis.projections:
                seen += 1
                if not record.source_interpretation or not record.projection_rule_id:
                    bad.append(f"{axis_id}: record with no source or rule id")
                if record.target_domain != axis_id:
                    bad.append(f"{axis_id}: record targets {record.target_domain}")
                if record.projection_kind not in (dp.KIND_NOUN, dp.KIND_SEMANTIC,
                                                 dp.KIND_WITHHELD, dp.KIND_VERBATIM):
                    bad.append(f"{axis_id}: unknown kind {record.projection_kind}")
                for text in record.translated_expression:
                    if dp.leaks(text, axis_id):
                        bad.append(f"{axis_id}: translated text still leaks: {text}")
    check("projection records are well formed", not bad, "; ".join(bad[:3]))
    check("projections actually happened", seen > 0, f"{seen} record(s)")
    # The payload a client receives carries them, or the audit stops at the process boundary.
    spec, chart = charts[0]
    payload = ps.synthesize_axis(chart, dp.AXIS_HEALTH).to_dict()
    check("they survive into the serialised axis", "projections" in payload,
          str(list(payload.get("projections", [])[:1])[:1]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--charts", type=int, default=len(SWEEP),
                        help="how many of the fixed sweep to use (min 12, §18)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):  # pragma: no cover
        pass

    specs = list(SWEEP)[:max(12, args.charts)]
    charts = [(spec, build(spec)) for spec in specs]
    print(f"Fate Reader domain-projection checks over {len(charts)} charts")

    counts = test_classification(charts, args.verbose)
    test_structural(args.verbose)
    test_health_specificity(charts, args.verbose)
    test_distinctiveness(charts, args.verbose)
    test_safety(charts)
    test_traceability(charts)

    print()
    print("VERDICT INPUTS")
    print(f"  health_cross_domain_leaks      : {counts[dp.CROSS_DOMAIN_LEAK]}")
    print(f"  methodology_leaks              : {counts[dp.METHODOLOGY]}")
    print(f"  sentences_classified           : {sum(counts.values())}")
    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) failed:")
        for name in FAILURES:
            print(f"  - {name}")
        print("DOMAIN_INTERPRETATION_NEEDS_CORRECTION")
        return 1
    print("All checks passed.")
    print("DOMAIN_INTERPRETATION_READY_FOR_REVIEW")
    return 0


if __name__ == "__main__":
    sys.exit(main())
