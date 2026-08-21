"""Section 1.4 — is it a synthesis, and is every word of it earned?

Dev-only, offline (no server, no model). Prints 1.4 exactly as a reader meets it, for several
charts, and asserts the shape the brief asks for:

    Kết luận lớn  →  Luận giải sâu  →  Mâu thuẫn / động lực chính
                  →  Các cấu trúc đáng chú ý khác  →  Cơ sở kiến trúc

The point it guards has moved once already, and the history is the reason the assertions are shaped
the way they are.

**First complaint — order.** 1.4's order came from ``composition.CompositionContext.claims_for``,
which sorts by ``(kind, text_vi, claim_id)``, i.e. alphabetically by the internal ontology enum name.
``DESCRIPTIVE_CONFIGURATION`` therefore led *every chart ever produced* and the whole-chart chính
tinh architecture appeared on none of them. That was fixed by putting :mod:`architecture` in front.

**Second complaint — it was still a catalogue.** Leading with the architecture made 1.4 open with
seven true sentences about which stars sit where, and a reader still could not say what the chart was
*shaped like*. So 1.4 now opens with :mod:`architecture_synthesis` and the placement lines are its
evidence.

The assertion that matters most is neither of those. It is the doctrine one: a ``STAR_FAMILY`` name
licenses nothing, and "Tử Phủ Vũ Tướng = quản trị" is exactly the conclusion this section must never
reach. That cannot be checked by reading the prose, so it is checked at the source — every theme 1.4
names must be a dimension **two distinct approved rules declared on that group's palaces**, which is
a property no family name can satisfy on its own.

Run::

    C:\\Python\\Python311\\python.exe webapp\\tools\\check_fate_reader_14_architecture.py
"""

from __future__ import annotations

import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from fate_reader import architecture, composition, tuvi  # noqa: E402
from fate_reader import architecture_synthesis as asyn  # noqa: E402
from fate_reader import canon  # noqa: E402
from fate_reader import deep_interpretation as di  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import reading_v2 as v2  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

#: Several charts, deliberately varied, so nothing here can be true only of the canary: the first is
#: the chart the live reading uses, then a Mệnh held by each of the other two systems, a vô chính
#: diệu opposition, and charts whose Thân sits on each side of the frame.
CHARTS: tuple[tuple[int, int, int, int, str], ...] = (
    (6, 5, 1987, 10, "nữ"),
    (14, 2, 1990, 3, "nam"),
    (29, 11, 1975, 23, "nữ"),
    (1, 1, 2000, 0, "nam"),
    (18, 8, 1966, 14, "nữ"),
    (7, 7, 1993, 18, "nam"),
    (3, 3, 1980, 6, "nam"),
    (22, 9, 1995, 12, "nữ"),
)

VIEW_YEAR = 2026

MODIFIER_KINDS = ("FLANKED_BRANCH", "VOID_POSITION")

VERDICT_WORDS = ("tốt", "xấu", "may mắn", "hung", "cát", "đẹp", "kém")


def _tier_of(kind: str) -> int:
    return ur._STRUCTURE_TIER.get(kind, (ur.TIER_MODIFIER, 9))[0]


def main() -> int:
    failures: list[str] = []
    structural = v2.structural_patterns()
    star_names = tuple(canon.ALL_STAR_CODES)

    for spec in CHARTS:
        day, month, year, hour, gender = spec
        chart = tuvi.build_chart(day, month, year, hour, gender, view_year=VIEW_YEAR).to_dict()
        report = composition.build_report(chart, year=VIEW_YEAR)
        reading = ur.build(chart, year=VIEW_YEAR, report=report)

        overview = reading.pattern_overview
        syn = asyn.build(chart)
        arch = architecture.build(chart)
        reading_lines = list(overview.get("reading") or [])
        others = list(overview.get("others") or [])
        evidence = list(overview.get("architecture") or [])
        items = list(overview.get("items") or [])

        print("=" * 100)
        print(f"CHART {spec}")
        print("-" * 100)
        print("LEDE:", overview.get("lede", ""))
        print()
        print("  [1] KẾT LUẬN LỚN")
        for line in syn.conclusion:
            print("      -", line)
        print("  [2] LUẬN GIẢI SÂU")
        for line in syn.analysis:
            print("      -", line)
        print("  [3] MÂU THUẪN / ĐỘNG LỰC CHÍNH")
        for line in syn.tension:
            print("      -", line)
        print("  [4] CÁC CẤU TRÚC ĐÁNG CHÚ Ý KHÁC")
        for line in others:
            print("      -", line)
        print(f"  [5] {overview.get('architectureTitle', '')} (evidence)")
        for line in evidence:
            print("      -", line)
        if syn.withheld:
            print("  [-] CỐ Ý KHÔNG LUẬN")
            for line in syn.withheld:
                print("      -", line)
        print()

        # -- 1. the section is a reading, and the reading leads --------------------------------------
        if not reading_lines:
            failures.append(f"{spec}: 1.4 has no synthesis at all")
            continue
        if items[:len(reading_lines)] != reading_lines:
            failures.append(f"{spec}: the synthesis does not lead 1.4")
        if items[len(reading_lines):] != others:
            failures.append(f"{spec}: the local structures do not follow the synthesis")

        # -- 2. it answers the three questions the brief asks ----------------------------------------
        if not syn.conclusion:
            failures.append(f"{spec}: no Kết luận lớn")
        elif not (syn.near.label in syn.conclusion[0] and syn.far.label in syn.conclusion[0]):
            failures.append(f"{spec}: the conclusion does not name both groups: "
                            f"{syn.conclusion[0]!r}")
        if not syn.analysis:
            failures.append(f"{spec}: no Luận giải sâu")
        if not syn.tension:
            failures.append(f"{spec}: the pull section is absent — it must state a pull or state "
                            f"that there is none")

        # -- 3. doctrine: every theme is earned by two rules, not by a set's name ---------------------
        #
        # This is the assertion the whole file is for. A ``STAR_FAMILY`` name is not evidence, so a
        # theme is only allowed to exist where two *distinct* approved rules firing on that group's
        # own palaces declared its dimension. Checked against a freshly recomputed set of firings
        # rather than against the synthesis's own bookkeeping, so the module cannot vouch for itself.
        firings = list(pi.evaluate(chart))
        for side, palaces in ((syn.near, asyn.NEAR_PALACES), (syn.far, asyn.FAR_PALACES)):
            for dim in side.themes:
                rules = {f.rule_id for f in di._substantive(
                    [f for f in firings if f.palace in palaces])
                    if dim in tuple(f.rule.dimensions)}
                if len(rules) < asyn.CONVERGENCE_MIN_RULES:
                    failures.append(
                        f"{spec}: theme {ps.DIMENSION_THEME.get(dim, dim)!r} on {side.label} is "
                        f"carried by {len(rules)} rule(s), below the convergence floor")

        # A pull may only be reported when the chart declared **both** halves, and where it is said
        # to sit must match where its palaces actually are.
        if syn.pull is not None:
            declared = {d for f in di._substantive(
                [f for f in firings if f.palace in asyn.NEAR_PALACES + asyn.FAR_PALACES])
                for d in tuple(f.rule.dimensions)}
            if not (syn.pull.dim_a in declared and syn.pull.dim_b in declared):
                failures.append(f"{spec}: a pull was reported for a pair the chart did not declare "
                                f"both halves of")
            near_a = any(p in asyn.NEAR_PALACES for p in syn.pull.palaces_a)
            far_a = any(p in asyn.FAR_PALACES for p in syn.pull.palaces_a)
            near_b = any(p in asyn.NEAR_PALACES for p in syn.pull.palaces_b)
            far_b = any(p in asyn.FAR_PALACES for p in syn.pull.palaces_b)
            if syn.pull.split and not ((near_a and far_b and not far_a and not near_b)
                                       or (far_a and near_b and not near_a and not far_b)):
                failures.append(f"{spec}: the pull is called split but its palaces are not")
            if syn.pull.inside == asyn.SIDE_NEAR and (far_a or far_b):
                failures.append(f"{spec}: the pull is called near-only but reaches the far group")
            if syn.pull.inside == asyn.SIDE_FAR and (near_a or near_b):
                failures.append(f"{spec}: the pull is called far-only but reaches the near group")

        # -- 4. every composed sentence is a declared template ---------------------------------------
        for line in list(syn.conclusion) + list(syn.analysis) + list(syn.tension):
            if not any(pattern.match(line.strip()) for pattern in structural):
                failures.append(f"{spec}: 1.4 sentence is not a declared template: {line[:70]!r}")

        # -- 5. the limits the section has always worked under ---------------------------------------
        #
        # Both lints are word-boundary matches, and the first is scoped to lines that actually name a
        # declared chính tinh set. The naive substring form they started as reported every chart:
        # "khung" contains "hung", "cách dùng nguồn lực" is an ordinary Vietnamese noun, and "bộ
        # khung" is the brief's own word for the frame rather than a bộ sao. The property actually
        # meant is narrower — **a line that names a bộ sao must not also call it a cách**.
        set_names = tuple(architecture._system_names().values())
        for line in reading_lines + evidence:
            if any(name and name in line for name in set_names) and re.search(
                    r"\bcách\b", line, re.IGNORECASE):
                failures.append(f"{spec}: 1.4 line calls a bộ sao a cách: {line!r}")
            for word in VERDICT_WORDS:
                if re.search(rf"\b{re.escape(word)}\b", line, re.IGNORECASE):
                    failures.append(f"{spec}: 1.4 line carries a verdict word ({word!r}): {line!r}")
        for name in ("STAR_FAMILY", "PALACE_STATE", "DESCRIPTIVE_CONFIGURATION"):
            if any(name in line for line in reading_lines):
                failures.append(f"{spec}: ontology type name {name!r} reached the reader")

        # -- 6. nothing was deleted: the placement facts are still there, in full ---------------------
        if list(arch.lines()) != evidence:
            failures.append(f"{spec}: the architecture evidence is not the full placement read "
                            f"model")
        if not any("Mệnh" in line for line in evidence):
            failures.append(f"{spec}: the evidence never names the Mệnh seat")
        if evidence and items[:1] == evidence[:1]:
            failures.append(f"{spec}: a placement fact is still opening the section")

        # -- 7. modifiers still come last among the claim-backed structures --------------------------
        claims = ur._structure_claims(
            ur._claims(composition.build_context(chart, year=VIEW_YEAR),
                       ur._subsections(report, ur.cr.SECTION_PATTERNS_AND_HIGHLIGHTS, ())[1]))
        tiers = [_tier_of(c.kind) for c in claims]
        if tiers != sorted(tiers):
            failures.append(f"{spec}: claim tiers are out of order: "
                            f"{[(c.kind, _tier_of(c.kind)) for c in claims]}")
        kinds = [c.kind for c in claims]
        first_modifier = next((i for i, k in enumerate(kinds) if k in MODIFIER_KINDS), None)
        if first_modifier is not None:
            after = [k for k in kinds[first_modifier:] if k not in MODIFIER_KINDS]
            if after:
                failures.append(f"{spec}: non-modifier {after} rendered after a modifier")

        # -- 8. §2.x gets position, not a second inventory -------------------------------------------
        for axis_id in ps.AXIS_IDS:
            frame = ps.AXIS_FRAME[axis_id]
            line = asyn.context_line(arch, frame.detail_palaces or frame.palaces)
            if not line:
                continue
            if not any(pattern.match(line.strip()) for pattern in structural):
                failures.append(f"{spec}/{axis_id}: architecture context is not a declared "
                                f"template: {line!r}")
            leaked = [name for name in star_names if name in line]
            if leaked:
                failures.append(f"{spec}/{axis_id}: architecture context restates the star "
                                f"inventory ({leaked}): {line!r}")
            themes = [t for t in ps.DIMENSION_THEME.values() if t and t in line]
            if themes:
                failures.append(f"{spec}/{axis_id}: architecture context restates 1.4's themes "
                                f"({themes}): {line!r}")

        # -- 9. the read model is honest about what it is --------------------------------------------
        if arch.completeness != "FACT_ONLY":
            failures.append(f"{spec}: architecture completeness is {arch.completeness!r}, "
                            "but no placement carries a sourced meaning on this ruleset")
        # A side with no converged theme must say so *and* record why, not go quiet.
        for side in (syn.near, syn.far):
            if not side.themes and not any(side.label in note for note in syn.withheld):
                failures.append(f"{spec}: {side.label} has no theme and no recorded reason")

    print("=" * 100)
    if failures:
        for line in failures:
            print("FAIL:", line)
        return 1
    print(f"ALL 1.4 SYNTHESIS CHECKS PASSED across {len(CHARTS)} charts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
