"""Fate Reader — §36 **priority audit**.

For every reviewed section (each of the five life axes and every palace drill-down beneath them),
write the record §36 asks for so a human reviewer can inspect *why the thesis exists*:

    section_id, domain, base_structure, domain_core_factors[], structural_core_factors[],
    lead_factor_ids[], reinforcer_ids[], counterbalance_ids[], transformation_modifiers[],
    expression_modifiers[], timing_modifiers[], context_factors[], deferred_to_level3[], lead_reason.

The buckets are computed from :mod:`fate_reader.synthesis_roles` — the same role model the synthesis
uses — over the exact firing set each section reads (the engine's own firings, plus the resident
``DOMAIN_CORE`` firings the synthesis rebuilds for non-Mệnh palaces). The relational roles
(reinforcer / counterbalance) and the named ``lead_reason`` come straight off the synthesized
interpretation, because those are decided during composition, not derivable from a scope.

Run it directly::

    python webapp\\tools\\fate_reader_priority_audit.py
    python webapp\\tools\\fate_reader_priority_audit.py --out webapp\\tools\\_out\\priority_audit.json
    python webapp\\tools\\fate_reader_priority_audit.py --day 6 --month 5 --year 1987 --hour 10 \\
        --gender nữ --view-year 2026
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import synthesis_roles as sr  # noqa: E402
from fate_reader import tuvi  # noqa: E402

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}


def _ids(firings) -> list[str]:
    return list(dict.fromkeys(f.rule_id for f in firings))


def _subjects(firings) -> list[str]:
    return list(dict.fromkeys(f.subject_vi for f in firings))


def _section_from_firings(section_id: str, domain: str, chart: dict, palaces: tuple[str, ...],
                          firings, interp) -> dict:
    """Bucket ``firings`` by role and merge in the relational roles the synthesis assigned."""
    buckets = sr.categorize(firings)
    lead_ids: list[str]
    if sr.is_core_lead(getattr(interp, "lead_role", "")):
        lead_ids = _ids(buckets[sr.DOMAIN_CORE]) or _ids(buckets[sr.STRUCTURAL_CORE])
    else:
        # Whatever actually led the prose: the first non-frame factor by the §10 order, and only the
        # domain frame when there is nothing substantive under it (a bare VCD palace).
        ranked = sorted(firings, key=lambda f: (sr.lead_rank(f), f.rule_id))
        non_frame = [f for f in ranked if not ps.is_frame_firing(f)]
        lead_ids = _ids((non_frame or ranked)[:1])
    base = ""
    for palace in palaces:
        base = sr.base_structure(chart, palace)
        if base:
            break
    return {
        "section_id": section_id,
        "domain": domain,
        "base_structure": base or getattr(interp, "base_structure", ""),
        "structural_embedding": getattr(interp, "structural_embedding", ""),
        "domain_core_factors": _ids(buckets[sr.DOMAIN_CORE]),
        "structural_core_factors": _ids(buckets[sr.STRUCTURAL_CORE]),
        "lead_factor_ids": lead_ids,
        "reinforcer_ids": list(getattr(interp, "reinforcing", ()) or ()),
        "counterbalance_ids": list(getattr(interp, "counterbalancing", ()) or ()),
        "transformation_modifiers": _subjects(buckets[sr.TRANSFORMATION_MODIFIER]),
        "expression_modifiers": _subjects(buckets[sr.EXPRESSION_MODIFIER]),
        "timing_modifiers": _subjects(buckets[sr.TIMING_MODIFIER]),
        "context_factors": _subjects(buckets[sr.CONTEXT]),
        "deferred_to_level3": list(getattr(interp, "deferred_subjects", ())
                                   or getattr(interp, "modifier_subjects", ()) or ()),
        "lead_reason": getattr(interp, "lead_reason", ""),
        "lead_role": getattr(interp, "lead_role", ""),
    }


def _axis_firing_set(chart: dict, frame) -> list[pi.Firing]:
    """The complete factor set an axis reads: the engine's firings plus the rebuilt resident cores."""
    leads, modifiers = ps.axis_firings(chart, frame)
    firings = list(leads) + list(modifiers)
    seen = {(f.rule_id, f.palace) for f in firings}
    for palace in frame.palaces:
        for core in sr.domain_core_firings(chart, palace):
            if (core.rule_id, core.palace) not in seen:
                firings.append(core)
                seen.add((core.rule_id, core.palace))
    return firings


def _palace_firing_set(chart: dict, palace: str) -> list[pi.Firing]:
    firings = list(pi.firings_for_palace(chart, palace))
    seen = {(f.rule_id, f.palace) for f in firings}
    for core in sr.domain_core_firings(chart, palace):
        if (core.rule_id, core.palace) not in seen:
            firings.append(core)
    return firings


def audit(chart: dict) -> list[dict]:
    sections: list[dict] = []
    for frame in ps.AXIS_FRAMES:
        axis = ps.synthesize_axis(chart, frame.axis_id)
        firings = _axis_firing_set(chart, frame)
        sections.append(_section_from_firings(
            frame.axis_id, frame.title_vi, chart, frame.palaces, firings, axis))
        roles = dict(axis.palace_roles)
        for palace in frame.detail_palaces or frame.palaces:
            pal = ps.synthesize_palace(chart, palace, axis_role=roles.get(palace, ""))
            if pal.is_empty and not sr.domain_core_firings(chart, palace):
                continue
            sections.append(_section_from_firings(
                f"{frame.axis_id}:{palace}", palace, chart, (palace,),
                _palace_firing_set(chart, palace), pal))
    return sections


def build_chart(args) -> dict:
    return tuvi.build_chart(args.day, args.month, args.year, args.hour, args.gender,
                            view_year=args.view_year).to_dict()


def main() -> int:
    parser = argparse.ArgumentParser(description="Fate Reader §36 priority audit")
    parser.add_argument("--day", type=int, default=FIXTURE["day"])
    parser.add_argument("--month", type=int, default=FIXTURE["month"])
    parser.add_argument("--year", type=int, default=FIXTURE["year"])
    parser.add_argument("--hour", type=int, default=FIXTURE["hour"])
    parser.add_argument("--gender", default=FIXTURE["gender"])
    parser.add_argument("--view-year", type=int, default=FIXTURE["viewYear"])
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    chart = build_chart(args)
    sections = audit(chart)
    document = {
        "fixture": {"day": args.day, "month": args.month, "year": args.year, "hour": args.hour,
                    "gender": args.gender, "viewYear": args.view_year},
        "roles": list(sr.ROLES),
        "leadReasons": list(sr.LEAD_REASONS),
        "sectionCount": len(sections),
        "sections": sections,
    }
    text = json.dumps(document, ensure_ascii=False, indent=2)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
        print(f"wrote {args.out} — {len(sections)} sections")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
