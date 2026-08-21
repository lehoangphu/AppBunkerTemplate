"""Can the reading say that one factor *acted on* another without a rule saying so?

Two factors landing on one domain can be written about in two registers, and only one of them is
free. Describing that both meanings are present and interact — they point the same way, they run in
parallel, they pull against each other, one sets a condition on how the other shows — is arithmetic
over meanings the chart already declared, and needs no per-pair rule. Saying that A *giải* / *cứu* /
*chế* / *phá* / *làm mạnh* / *làm yếu* / *triệt tiêu* / *thay đổi bản chất của* B is a third
proposition that neither half carries, and it needs a named rule with a source behind it.

The engine had the second contract and could only apply it to four subjects: the guard's mention
pattern was the four Tứ Hóa, so ``Hóa Khoa giải Hóa Kỵ`` was refused while ``Triệt giải Hóa Kỵ``,
``Tuần khắc chế Hóa Kỵ`` and ``Dưỡng kìm Địa Không`` were all allowed — not by a decision, but
because the sentence named one recognised subject or none and the check returned before it reached
its verb list. :mod:`fate_reader.causal_guard` keeps the contract and widens the subjects to every
factor the engine places.

This suite pins both halves of that, and — because a guard that fires on correct output is a guard
somebody switches off — it pins the **absence** of false positives just as hard, over the whole
approved corpus and every string of a built reading.

Run::

    python webapp\\tools\\check_fate_reader_causal_guard.py
    python webapp\\tools\\check_fate_reader_causal_guard.py --charts 6
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)
os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from fate_reader import causal_guard as cg  # noqa: E402
from fate_reader import composition, tuvi  # noqa: E402
from fate_reader import deep_interpretation as di  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_safety as psafe  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import reading_v2 as v2  # noqa: E402
from fate_reader import synthesis as sy  # noqa: E402
from fate_reader import synthesis_roles as sr  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

CANARY: tuple[dict, ...] = (
    {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ"},
    {"day": 21, "month": 11, "year": 1990, "hour": 3, "gender": "nam"},
    {"day": 2, "month": 1, "year": 1975, "hour": 23, "gender": "nữ"},
    {"day": 14, "month": 7, "year": 2001, "hour": 14, "gender": "nam"},
    {"day": 30, "month": 9, "year": 1968, "hour": 7, "gender": "nữ"},
    {"day": 8, "month": 3, "year": 1995, "hour": 19, "gender": "nam"},
)

#: The brief's own canary, in every family the contract names. Each of these is built from two
#: factors that genuinely have approved meanings, so none of them can be refused for being about
#: something unapproved — the *only* thing wrong with them is the verb.
CAUSAL_CANARY: tuple[str, ...] = (
    "Dưỡng giải Địa Không tại Quan Lộc.",
    "Dưỡng kìm Địa Không tại Quan Lộc.",
    "Dưỡng khắc chế Địa Không tại Quan Lộc.",
    "Dưỡng làm nhẹ Địa Không tại Quan Lộc.",
    "Dưỡng làm mạnh Địa Không tại Quan Lộc.",
    "Địa Không triệt tiêu Dưỡng tại Quan Lộc.",
    "Địa Không phá vỡ Dưỡng tại Quan Lộc.",
    "Địa Không thay đổi bản chất Dưỡng tại Quan Lộc.",
    "Triệt giải Hóa Kỵ tại Quan Lộc.",
    "Triệt làm nhẹ Hóa Kỵ tại Quan Lộc.",
    "Tuần khắc chế Hóa Kỵ ở cung Quan.",
    "Hóa Khoa giải Hóa Kỵ.",
    "Kình Dương khuếch đại Địa Không.",
)

#: Sentences that describe the *same* two factors compositionally, plus the shapes that used to trip
#: a folded matcher. Every one of these must pass — that is the half of the contract that keeps the
#: guard usable.
COMPOSITIONAL_CANARY: tuple[str, ...] = (
    "Dưỡng tạo sắc thái nuôi nền, Địa Không tạo áp lực lên tính liên tục của đường nghề.",
    "Cùng chiều: Dưỡng và Lộc Tồn đều chỉ về cách dùng nguồn lực.",
    "Hai bên đều có căn cứ: Dưỡng nghiêng về cách dùng nguồn lực, còn Địa Không nghiêng về độ ma sát.",
    "Hóa Khoa không giải được Hóa Kỵ.",
    "Ở cung này có Triệt và Hóa Kỵ, hai lớp được đọc độc lập.",
    "Phá Quân tại Quan Lộc cùng Địa Không.",
    "Cơ chế phía sau: một phần nhấn vào sắc thái của giai đoạn (Dưỡng tại Phu Thê, Thai tại Tử Tức).",
    "Dễ cảm thấy mình phải tự giải quyết quá nhiều khi Thai và Dưỡng cùng ở đó.",
    "Hóa Lộc tại Quan Lộc.",
)

#: **A known defect, bounded rather than fixed — see §5 of the audit report.**
#:
#: These sections of the fixture's reading build their entire deep record — mechanism, relations,
#: tensions — from a ``PALACE_DOMAIN`` frame plus modifiers, and never cite a ``DOMAIN_CORE`` or
#: ``STRUCTURAL_CORE`` at all. **None of them is vô chính diệu**, so a resident chính tinh exists and
#: simply was not fed to the deep layer — which is the distinction that makes this a defect rather
#: than correct behaviour. A VCD palace legitimately has no core (§19) and is exempted below by
#: asking the chart, not by being listed here, so the exemption cannot outlive the chart it was true
#: for.
#:
#: The cause is that the two layers disagree about what a modifier is.
#: ``deep_interpretation._substantive`` filters on ``ProductRule.is_modifier``, under which a vòng
#: Trường Sinh stage and a Tứ Hóa are *substantive*; ``synthesis_roles`` maps the same firings to
#: ``TIMING_MODIFIER`` and ``TRANSFORMATION_MODIFIER``. ``product_synthesis`` rebuilds the missing
#: core for the **lead ordering** (§10/§13) but does not put it into the firing set the deep layer
#: reasons over, so an interaction between two modifiers ends up standing where the core should be.
#:
#: Measured on the fixture: 16 nodes carry relations, 7 of them cite no core, 2 of those 7 are VCD
#: and correct. The five below are the real ones.
#:
#: Fixing it changes what readers see and is a doctrine decision, not a guard, so it is left for
#: review. What is *not* left open is the list growing: check 17 fails on any non-VCD section
#: outside this set, and check 18 fails when a section in it starts citing a core — so the allowance
#: cannot silently widen, and cannot rot on after the fix lands.
KNOWN_CORELESS_SECTIONS: frozenset[str] = frozenset({
    "axis:HEALTH", "axis:WEALTH",
    "palace:Huynh Đệ", "palace:Phúc Đức", "palace:Điền Trạch",
})


PASSED = 0
FAILED = 0


def check(number: int, name: str, ok: bool, detail: str = "") -> bool:
    global PASSED, FAILED
    if ok:
        PASSED += 1
    else:
        FAILED += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {number:02d} {name}" + (f" — {detail}" if detail else ""))
    return ok


def build(spec: dict, view_year: int = 2026):
    chart = tuvi.build_chart(spec["day"], spec["month"], spec["year"], spec["hour"],
                             spec["gender"], view_year=view_year).to_dict()
    report = composition.build_report(chart, year=view_year)
    v1 = ur.build(chart, year=view_year, report=report)
    return chart, v2.build(chart, year=view_year, report=report, reading=v1)


def walk(node, out: list[str]) -> None:
    if isinstance(node, str):
        out.append(node)
    elif isinstance(node, dict):
        for value in node.values():
            walk(value, out)
    elif isinstance(node, (list, tuple)):
        for value in node:
            walk(value, out)
    elif hasattr(node, "to_dict"):
        walk(node.to_dict(), out)


def reading_strings(reading) -> list[str]:
    """Every reader-facing string of a built reading, eager nodes included."""
    out: list[str] = []
    for attr in ("khoi_0", "overview_cards", "axis_cards", "part_1_cards", "part_3_cards",
                 "period_cards", "collapsed_cards", "current_period_card", "year_card",
                 "timeline", "level_1_text", "level_2_text", "bazi_explore"):
        walk(getattr(reading, attr, None), out)
    for node_id in list(getattr(reading, "nodes", ()) or ()):
        try:
            walk(reading.node_payload(node_id), out)
        except Exception:  # noqa: BLE001 — a node that will not build is another suite's failure.
            continue
    return out


def approved_corpus() -> list[str]:
    """Every string this codebase declares as approved copy or as a template."""
    out: list[str] = []
    for rule in pi.RULES.values():
        for attr in ("user_summary_vi", "positive_expression_vi", "risk_expression_vi",
                     "luan_giai_vi", "title_vi"):
            value = getattr(rule, attr, None)
            if isinstance(value, str):
                out.append(value)
            elif isinstance(value, (list, tuple)):
                out.extend(v for v in value if isinstance(v, str))
    out.extend(di.DEEP_TEMPLATES)
    for detail in di.TENSION_DETAIL.values():
        out.extend((detail.likely_expression_vi, detail.constructive_resolution_vi,
                    detail.when_a_vi, detail.when_b_vi))
    out.extend(summary for _a, _b, summary in ps.OPPOSED_DIMENSIONS)
    out.extend(ps.PALACE_FRAME.values())
    return [t for t in out if isinstance(t, str) and t.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--charts", type=int, default=len(CANARY),
                        help="how many canary charts to sweep")
    args = parser.parse_args()
    started = time.time()

    chart, reading = build(FIXTURE)

    # -- the contract itself -----------------------------------------------------------------------
    check(1, "the two classes are declared and distinct",
          cg.CLASS_COMPOSITIONAL != cg.CLASS_CAUSAL_MODIFICATION,
          f"{cg.CLASS_COMPOSITIONAL} / {cg.CLASS_CAUSAL_MODIFICATION}")
    check(2, "the compositional relations need no per-pair rule",
          set(cg.COMPOSITIONAL_RELATIONS) >= {"REINFORCES", "TENSION", "CONDITIONS_EXPRESSION"}
          and "COMPLEMENTS" in cg.COMPOSITIONAL_RELATIONS
          and "PARALLEL_EFFECT" in cg.COMPOSITIONAL_RELATIONS,
          ", ".join(cg.COMPOSITIONAL_RELATIONS))
    unclassified = [t for t in di.RELATIONSHIP_TYPES if t not in cg.DEEP_RELATION_CLASS]
    check(3, "every relation the deep layer can emit is classified", not unclassified,
          ", ".join(unclassified[:4]))
    check(4, "no relation the deep layer emits is a causal-modification claim",
          all(v == cg.CLASS_COMPOSITIONAL for v in cg.DEEP_RELATION_CLASS.values()),
          f"{len(cg.DEEP_RELATION_CLASS)} relations")
    check(5, "the synthesis order is recorded, core first and conclusion last",
          cg.SYNTHESIS_ORDER[0] == "DOMAIN_CORE" and cg.SYNTHESIS_ORDER[-1] == "CONCLUSION",
          " → ".join(cg.SYNTHESIS_ORDER))
    check(6, "the causal lexicon covers every family the contract names",
          set(cg.FAMILIES) >= {cg.FAMILY_RESOLVES, cg.FAMILY_RESCUES, cg.FAMILY_CONTROLS,
                               cg.FAMILY_BREAKS, cg.FAMILY_STRENGTHENS, cg.FAMILY_WEAKENS,
                               cg.FAMILY_NULLIFIES, cg.FAMILY_CHANGES_NATURE},
          f"{sum(len(v) for v in cg.CAUSAL_VERBS.values())} verbs in {len(cg.FAMILIES)} families")

    # -- the subjects, which is what was missing ---------------------------------------------------
    missing = [n for n in ("Địa Không", "Địa Kiếp", "Tuần", "Triệt", "Dưỡng", "Thai", "Lộc Tồn",
                           "Kình Dương", "Hóa Kỵ", "Hóa Khoa", "Tử Vi")
               if n not in cg.FACTOR_NAMES]
    check(7, "the guard recognises far more than the four hóa as subjects",
          not missing and len(cg.FACTOR_NAMES) > 100,
          f"{len(cg.FACTOR_NAMES)} factors" + (f"; missing {missing}" if missing else ""))

    # -- the canary: causal claims are refused ------------------------------------------------------
    unrefused = [s for s in CAUSAL_CANARY if not cg.violations(s)]
    check(8, "every causal-modification canary is refused", not unrefused,
          "; ".join(unrefused[:3]))
    duong = cg.violations("Dưỡng kìm Địa Không tại Quan Lộc.")
    check(9, "the brief's own canary names both subjects and the family it broke",
          bool(duong) and duong[0].subject_a == "Dưỡng" and duong[0].subject_b == "Địa Không"
          and duong[0].family == cg.FAMILY_CONTROLS,
          f"{duong[0].subject_a} [{duong[0].verb}] {duong[0].subject_b}" if duong else "none")
    triet = cg.violations("Triệt giải Hóa Kỵ tại Quan Lộc.")
    check(10, "Triệt × Hóa Kỵ is refused — the pair the hóa-only guard could not see",
          bool(triet) and triet[0].pair == frozenset(("Triệt", "Hóa Kỵ")),
          f"{triet[0].verb}/{triet[0].family}" if triet else "not refused")

    # -- the other half: composition is free --------------------------------------------------------
    wrongly = [s for s in COMPOSITIONAL_CANARY if cg.violations(s)]
    check(11, "no compositional sentence is refused", not wrongly, "; ".join(wrongly[:2]))
    check(12, "a negated claim is the policy being stated, not broken",
          not cg.violations("Hóa Khoa không giải được Hóa Kỵ."))
    check(13, "a star whose name contains a verb is read as the star",
          not cg.violations("Phá Quân tại Quan Lộc cùng Địa Không."), "Phá Quân")
    check(14, "'giai đoạn' and 'giải quyết' are not causal claims",
          not cg.violations("Sắc thái của giai đoạn: Dưỡng tại Phu Thê và Thai tại Tử Tức.")
          and not cg.violations("Thai và Dưỡng cùng ở đó nên phải tự giải quyết nhiều hơn."))

    # -- no false positive anywhere in the approved corpus ------------------------------------------
    corpus = approved_corpus()
    corpus_hits = [(t, c) for t in corpus for c in cg.claims(t, strict=True)]
    check(15, "no approved rule text, template or tension copy makes a causal claim",
          not corpus_hits,
          f"{len(corpus)} strings" + (f"; first: {corpus_hits[0][1].sentence[:70]}"
                                      if corpus_hits else ""))

    # -- and none in a built reading ----------------------------------------------------------------
    strings = reading_strings(reading)
    live_hits = [c for t in strings for c in cg.claims(t, strict=True)]
    check(16, "no string of the fixture's reading makes a causal claim",
          not live_hits, f"{len(strings)} strings"
          + (f"; first: {live_hits[0].sentence[:70]}" if live_hits else ""))

    # -- the ordering half --------------------------------------------------------------------------
    #
    # The contract's word is **replace**: an interaction between two modifiers must not stand *in
    # place of* the domain core. A relation between two modifiers is not by itself wrong — it is
    # wrong when it is all the section has. So the invariant is cited-core presence, per section,
    # which is what "core → … → relationship → conclusion" means once it is made checkable.
    #
    # Note that the two layers do not agree on what a modifier is, and this is a live finding rather
    # than an assumption: ``deep_interpretation._substantive`` filters on ``ProductRule.is_modifier``,
    # under which a vòng Trường Sinh stage is substantive, while ``synthesis_roles`` maps the same
    # stage to ``TIMING_MODIFIER``. So relations between two role-modifiers do occur (Suy × Bệnh,
    # Triệt × Lâm Quan on the fixture). None of them displaces a core today, which is what this
    # asserts; reconciling the two vocabularies is a doctrine decision and is left for review.
    role_by_rule = {f.rule_id: sr.role_for(f) for f in pi.evaluate(chart)}
    # A palace's own DOMAIN_CORE is not in ``pi.evaluate``'s output — it is rebuilt on demand by
    # ``synthesis_roles.domain_core_firings`` when a section would otherwise be led by a modifier
    # (§10/§13). Leaving it out of the map makes every palace drill-down look coreless, which is a
    # property of the map rather than of the reading.
    for palace in ps.PALACE_FRAME:
        for firing in sr.domain_core_firings(chart, palace):
            role_by_rule.setdefault(firing.rule_id, sr.role_for(firing))
    coreless: list[str] = []
    vcd_exempt: list[str] = []
    modifier_pairs = 0
    for node_id, node in reading.nodes.items():
        deep = node.get("deep") or {}
        relations = deep.get("relations") or ()
        if not relations:
            continue
        for relation in relations:
            roles = [role_by_rule.get(r) for r in relation.get("supportingRuleIds") or ()]
            roles = [r for r in roles if r]
            if roles and all(r in sr.MODIFIER_ROLES for r in roles):
                modifier_pairs += 1
        cited = {r for rel in relations for r in rel.get("supportingRuleIds") or ()}
        cited |= set(deep.get("supportingRuleIds") or ())
        if not cited or any(role_by_rule.get(r) in sr.CORE_ROLES for r in cited):
            continue
        palace = node_id.split(":", 1)[1] if node_id.startswith("palace:") else ""
        # A vô chính diệu palace has no resident chính tinh, so having no core is correct (§19) and
        # is asked of the chart rather than listed, so the exemption cannot outlive it.
        if palace and sr.is_vcd(chart, palace):
            vcd_exempt.append(node_id)
            continue
        coreless.append(node_id)
    appeared = set(coreless) - KNOWN_CORELESS_SECTIONS
    check(17, "no new section lets its relationships stand without citing a core", not appeared,
          f"{modifier_pairs} modifier-pair relations; {len(coreless)} coreless (all known), "
          f"{len(vcd_exempt)} vô chính diệu and correct"
          if not appeared else "NEW: " + "; ".join(sorted(appeared)[:3]))
    healed = KNOWN_CORELESS_SECTIONS - set(coreless)
    check(18, "the known-coreless allowance has not rotted", not healed,
          ("these now cite a core and should leave KNOWN_CORELESS_SECTIONS: "
           + "; ".join(sorted(healed)[:3])) if healed
          else f"{len(KNOWN_CORELESS_SECTIONS)} known, still open")

    # -- the wiring, so the guard cannot be present and unused --------------------------------------
    causal = [v for v in psafe.validate_rendering("Dưỡng kìm Địa Không tại Quan Lộc.", ())
              if v.category == psafe.CATEGORY_CAUSAL_MODIFICATION]
    check(19, "the product safety gate reports it as its own category", bool(causal),
          causal[0].detail if causal else "not reported")
    check(20, "the category is declared alongside the other hard blocks",
          psafe.CATEGORY_CAUSAL_MODIFICATION in psafe.CATEGORIES)
    static = sy.validate_static_copy("Dưỡng kìm Địa Không tại Quan Lộc.")
    check(21, "copy the engine writes is held to it too", bool(static),
          static[0]["verb"] if static else "not reported")
    narrative = sy.validate_static_copy("Triệt giải Hóa Kỵ tại Quan Lộc.")
    check(22, "the ruleset's own §3 check now sees non-hóa subjects", bool(narrative),
          narrative[0]["verb"] if narrative else "not reported")
    check(23, "one sentence is reported once, not once per pass",
          len(sy.validate_static_copy("Hóa Khoa giải Hóa Kỵ.")) == 1,
          f"{len(sy.validate_static_copy('Hóa Khoa giải Hóa Kỵ.'))} reports")

    # -- the false positive that hid the gap --------------------------------------------------------
    #
    # "Triệt giải Hóa Kỵ tại Quan Lộc" used to be refused, which looked like the guard working. It
    # was the guard reading the palace **Quan Lộc** as the transformation Hóa Lộc; drop the palace
    # and the same sentence passed. A false positive that happens to refuse the right sentence is
    # the worst kind, because it hides the false negative underneath it.
    mentions = {m.group(0) for m in sy._HOA_MENTION_RE.finditer("Triệt giải Hóa Kỵ tại Quan Lộc.")}
    check(24, "the palace Quan Lộc is not read as Hóa Lộc", mentions == {"Hóa Kỵ"},
          ", ".join(sorted(mentions)))
    lt = {m.group(0) for m in sy._HOA_MENTION_RE.finditer("Lộc Tồn tại Quan Lộc.")}
    check(25, "the star Lộc Tồn is not read as Hóa Lộc", not lt, ", ".join(sorted(lt)))

    # -- the licence --------------------------------------------------------------------------------
    check(26, "with no chart nothing is licensed, which is the strict reading",
          cg.licensed_pairs(None) == set())
    check(27, "the fixture licenses no causal pair, so every such claim is refused",
          cg.licensed_pairs(chart) == set(),
          f"{len(cg.licensed_pairs(chart))} licensed pairs")

    # -- the sweep -----------------------------------------------------------------------------------
    swept = 0
    sweep_hits: list = []
    total_strings = 0
    for spec in CANARY[:max(1, args.charts)]:
        try:
            _c, built = build(spec)
        except Exception as exc:  # noqa: BLE001
            check(90 + swept, f"canary chart {spec} builds", False, str(exc)[:80])
            continue
        swept += 1
        texts = reading_strings(built)
        total_strings += len(texts)
        sweep_hits += [c for t in texts for c in cg.claims(t, strict=True)]
    check(28, f"all {swept} canary charts build", swept == max(1, args.charts),
          f"{swept}/{max(1, args.charts)}")
    check(29, "no reading on any canary chart makes a causal claim", not sweep_hits,
          f"{total_strings} strings across {swept} charts"
          + (f"; first: {sweep_hits[0].sentence[:70]}" if sweep_hits else ""))

    elapsed = time.time() - started
    print(f"\n{PASSED} passed, {FAILED} failed in {elapsed:.1f}s")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
