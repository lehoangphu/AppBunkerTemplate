"""Section 1.4 before/after — does the reading now open with the chart's architecture?

Dev-only, offline (no server, no model). Prints 1.4 exactly as a reader meets it, for several
charts, and asserts the hierarchy the brief asked for:

    1. the chart's major architecture
    2. the local structures the product is allowed to recognise
    3. the modifiers that change how they show up

The point it is really guarding is narrower than "the order changed". Before this work, 1.4's order
came from ``composition.CompositionContext.claims_for``, which sorts by ``(kind, text_vi, claim_id)``
— alphabetically by the internal ontology enum name. ``DESCRIPTIVE_CONFIGURATION`` therefore led
*every chart ever produced*, and the whole-chart chính tinh architecture appeared on none of them.
An ordering that is an accident of ASCII will drift back the moment a new ontology type is added
with a name that happens to sort early, and nothing would notice. So this asserts the tiering
directly.

Run::

    C:\\Python\\Python311\\python.exe webapp\\tools\\check_fate_reader_14_architecture.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from fate_reader import architecture, composition, tuvi  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

#: Several charts, deliberately varied, so nothing here can be true only of the canary: the first is
#: the chart the live reading uses, then a Mệnh held by each of the other two systems, a vô chính
#: diệu opposition, and a chart whose Thân sits on Mệnh.
CHARTS: tuple[tuple[int, int, int, int, str], ...] = (
    (6, 5, 1987, 10, "nữ"),
    (14, 2, 1990, 3, "nam"),
    (29, 11, 1975, 23, "nữ"),
    (1, 1, 2000, 0, "nam"),
    (18, 8, 1966, 14, "nữ"),
    (7, 7, 1993, 18, "nam"),
)

VIEW_YEAR = 2026

MODIFIER_KINDS = ("FLANKED_BRANCH", "VOID_POSITION")


def _tier_of(kind: str) -> int:
    return ur._STRUCTURE_TIER.get(kind, (ur.TIER_MODIFIER, 9))[0]


def main() -> int:
    failures: list[str] = []

    for spec in CHARTS:
        day, month, year, hour, gender = spec
        chart = tuvi.build_chart(day, month, year, hour, gender, view_year=VIEW_YEAR).to_dict()
        report = composition.build_report(chart, year=VIEW_YEAR)
        reading = ur.build(chart, year=VIEW_YEAR, report=report)

        overview = reading.pattern_overview
        arch_lines = list(overview.get("architecture") or [])
        items = list(overview.get("items") or [])

        print("=" * 100)
        print(f"CHART {spec}")
        print("-" * 100)
        print("LEDE:", overview.get("lede", ""))
        print()
        print("  [1] KIẾN TRÚC LỚN")
        for line in arch_lines:
            print("      -", line)
        rest = items[len(arch_lines):]
        print("  [2/3] CẤU TRÚC & MODIFIER (theo thứ tự hiện tại)")
        for line in rest:
            print("      -", line)
        print()

        # -- the assertions ------------------------------------------------------------------------
        if not arch_lines:
            failures.append(f"{spec}: 1.4 has no architecture tier at all")
            continue

        # 1. Architecture leads. This is the reported complaint, stated as a test.
        if items[:len(arch_lines)] != arch_lines:
            failures.append(f"{spec}: the architecture tier does not lead 1.4")

        # 2. It says where, not merely what. A line that names a system without naming a seat is the
        #    non-detector the SAT_PHA_THAM registry note warns about — Sát Phá Tham is in tam hợp on
        #    every chart, so presence alone is information-free.
        if not any(("Mệnh" in line) for line in arch_lines):
            failures.append(f"{spec}: the architecture tier never names the Mệnh seat")

        # 3. It never calls a bộ sao a cách. The ontology distinction has to survive into the
        #    Vietnamese, or the reading quietly reclassifies what the registry deliberately did not.
        for line in arch_lines:
            if "cách" in line.lower():
                failures.append(f"{spec}: architecture line says 'cách': {line!r}")

        # 4. It states no verdict. Same limit structure_gloss already works under.
        for line in arch_lines:
            for word in ("tốt", "xấu", "may mắn", "hung", "cát", "đẹp", "kém"):
                if word in line.lower():
                    failures.append(f"{spec}: architecture line carries a verdict word "
                                    f"({word!r}): {line!r}")

        # 5. Modifiers come last among the claim-backed structures.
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

        # 6. The read model is honest about what it is.
        arch = architecture.build(chart)
        if arch.completeness != "FACT_ONLY":
            failures.append(f"{spec}: architecture completeness is {arch.completeness!r}, "
                            "but no placement carries a sourced meaning on this ruleset")

    print("=" * 100)
    if failures:
        for line in failures:
            print("FAIL:", line)
        return 1
    print(f"ALL 1.4 ARCHITECTURE CHECKS PASSED across {len(CHARTS)} charts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
