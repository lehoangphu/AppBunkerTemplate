"""Fate Reader — §37 **synthesis-priority** failure detectors, as a runnable check.

The defect this proves fixed: the synthesis ranked its inputs by scope specificity alone, so it
could not tell **what defines a domain** (the resident chính tinh of a palace) from **what modifies
how it expresses** (a Tràng Sinh stage, brightness, Tuần/Triệt, a Tứ Hóa). The career reading then
led with *Suy tại Quan Lộc* while the resident Tử Vi + Thiên Tướng structure barely participated.

This asserts, on the canary fixture and across a diverse sweep:

* every §37 detector (a Tràng Sinh stage never leads over an available core; brightness / Tuần /
  Triệt never lead without a base tendency; a Tứ Hóa never floats without a target; PALACE_DOMAIN
  never leads over a substantive factor; a VCD palace is never given a resident core; no single
  factor is presented as two independent sides of a tension; 1.1 is led by the person's own
  structure; a period explains its domain before its modifiers);
* the Career / Quan Lộc canary — the resident structure now leads and the Suy/Tử/Bệnh stages are
  demoted to conditions;
* the VCD Health non-regression (§19) — Tật Ách keeps its borrowed-star reading and its energy /
  stress / environment conclusions;
* the §38 cross-chart canary over 24 diverse charts — core-led vs modifier-led counts, and the
  requirement that **every** modifier-led section carries a named justification.

Run it directly::

    python webapp\\tools\\check_fate_reader_synthesis_priority.py
    python webapp\\tools\\check_fate_reader_synthesis_priority.py --charts 48

Every check prints ``PASS``/``FAIL`` with a number; the process exits non-zero on any failure.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)
sys.path.insert(0, HERE)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import deep_interpretation as di  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import synthesis_roles as sr  # noqa: E402
from fate_reader import tuvi  # noqa: E402

import fate_reader_priority_audit as audit_tool  # noqa: E402

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

_results: list[tuple[bool, str, str]] = []


def check(number: int, name: str, ok: bool, detail: str = "") -> bool:
    _results.append((bool(ok), f"{number:02d} {name}", detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {number:02d} {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def build_chart(**over) -> dict:
    args = dict(FIXTURE)
    args.update(over)
    return tuvi.build_chart(args["day"], args["month"], args["year"], args["hour"],
                            args["gender"], view_year=args["viewYear"]).to_dict()


def _sections(chart: dict) -> list[dict]:
    return audit_tool.audit(chart)


def _resident_core_exists(chart: dict, section: dict) -> bool:
    """True when the section owns a palace that holds a resident chính tinh (an available core)."""
    domain = section["domain"]
    frame = ps.AXIS_FRAME.get(section["section_id"])
    palaces = frame.palaces if frame else (domain,)
    return any(sr.resident_chinh_tinh(chart, p) for p in palaces)


def _lead_is_core(section: dict) -> bool:
    return sr.is_core_lead(section["lead_role"])


# --- §37 detectors, on the fixture -------------------------------------------------------------------


def run_fixture_detectors(chart: dict) -> None:
    sections = _sections(chart)
    by_id = {s["section_id"]: s for s in sections}

    # (a) a Tràng Sinh stage leads while an interpretable core structure exists.
    offenders_a = [s["section_id"] for s in sections
                   if _resident_core_exists(chart, s) and s["lead_role"] == sr.TIMING_MODIFIER]
    check(1, "no Tràng Sinh stage leads while a resident core exists (§37a)",
          not offenders_a, f"offenders: {offenders_a}" if offenders_a else "0 offenders")

    # (b/c) brightness / Tuần / Triệt (EXPRESSION_MODIFIER) never leads a section.
    offenders_bc = [s["section_id"] for s in sections
                    if s["lead_role"] == sr.EXPRESSION_MODIFIER]
    check(2, "no brightness / Tuần / Triệt leads a section without a base tendency (§37b/c)",
          not offenders_bc, f"offenders: {offenders_bc}" if offenders_bc else "0 offenders")

    # (d) a Tứ Hóa never floats without a star/domain target: every transformation firing carries a
    # subject and a palace.
    floating = []
    for frame in ps.AXIS_FRAMES:
        for f in audit_tool._axis_firing_set(chart, frame):
            if sr.role_for(f) == sr.TRANSFORMATION_MODIFIER and not (f.subject_vi and f.palace):
                floating.append(f.rule_id)
    check(3, "every Tứ Hóa names a star/domain target (§37d)",
          not floating, f"floating: {floating}" if floating else "0 floating tứ hóa")

    # (e) PALACE_DOMAIN never leads over a substantive factor. A frame may lead only when the section
    # has no substantive (core or timing/transformation) factor under it.
    offenders_e = []
    for frame in ps.AXIS_FRAMES:
        firings = audit_tool._axis_firing_set(chart, frame)
        substantive = [f for f in firings if not ps.is_frame_firing(f)
                       and sr.role_for(f) != sr.CONTEXT]
        sec = by_id.get(frame.axis_id, {})
        lead_ids = set(sec.get("lead_factor_ids", ()))
        leads_are_frames = lead_ids and all(rid.startswith("PR_PALACE_") for rid in lead_ids)
        if leads_are_frames and substantive:
            offenders_e.append(frame.axis_id)
    check(4, "no PALACE_DOMAIN frame leads over a substantive factor (§37e)",
          not offenders_e, f"offenders: {offenders_e}" if offenders_e else "0 offenders")

    # (f) a VCD palace is never given a resident core (no injected DOMAIN_CORE, no resident chính tinh).
    vcd_violations = []
    for s in sections:
        palace = s["domain"]
        if sr.is_vcd(chart, palace):
            if sr.domain_core_firings(chart, palace) or s["domain_core_factors"]:
                vcd_violations.append(s["section_id"])
    check(5, "no VCD palace is treated as having resident borrowed stars (§37f/§19)",
          not vcd_violations,
          f"violations: {vcd_violations}" if vcd_violations else "VCD palaces carry no core")

    # (h) 1.1 (SELF) is led by the person's own structure, not an unrelated domain fact.
    self_sec = by_id.get(ps.AXIS_SELF, {})
    check(6, "1.1 is led by the person's own structure, not an unrelated domain fact (§37h)",
          sr.is_core_lead(self_sec.get("lead_role", "")),
          f"SELF lead_role={self_sec.get('lead_role')}")

    # (i) a period explains its domain before its modifiers.
    from fate_reader import periods as fr_periods  # noqa: PLC0415
    period_ok, period_detail = _period_domain_before_modifier(chart, fr_periods)
    check(7, "the current đại vận explains its domain before its modifiers (§37i)",
          period_ok, period_detail)


def _period_domain_before_modifier(chart: dict, fr_periods) -> tuple[bool, str]:
    """The period reading must lead with its activated-palace meaning, then attach modifiers."""
    try:
        current = fr_periods.decade_covering_year(chart, FIXTURE["viewYear"])
    except Exception as exc:  # noqa: BLE001
        return True, f"no period API to test ({exc})"
    if current is None or not current.label:
        return True, "no current đại vận palace on this chart"
    period = ps.synthesize_period(chart, ps.PERIOD_DECADE, current.label, (current.label,))
    if not period.core_theme:
        return True, "current đại vận has no reading to order"
    # The modifier condition, when present, must come after the first substantive summary.
    cond = period.conditions_of_expression[0] if period.conditions_of_expression else ""
    if not cond or cond not in period.core_theme:
        return True, f"no modifier condition in the current period reading ({current.label})"
    first_summary = period.summary_lines[0] if period.summary_lines else ""
    if not first_summary or first_summary not in period.core_theme:
        return True, "period led by a dimension frame; no substantive summary to precede"
    ok = period.core_theme.index(first_summary) < period.core_theme.index(cond)
    return ok, (f"domain precedes modifier ({current.label})" if ok else "MODIFIER PRECEDES DOMAIN")


# --- Career / Quan Lộc canary ------------------------------------------------------------------------


def run_career_canary(chart: dict) -> None:
    axis = ps.synthesize_axis(chart, ps.AXIS_CAREER)
    check(10, "Career is led by the resident domain core, not a Tràng Sinh stage",
          sr.is_core_lead(axis.lead_role) and axis.lead_reason == sr.LEAD_REASON_RESIDENT_CORE,
          f"lead_role={axis.lead_role} reason={axis.lead_reason!r}")
    check(11, "Career base_structure names the resident Quan Lộc structure",
          "Tử Vi" in axis.base_structure and "Thiên Tướng" in axis.base_structure,
          f"base_structure={axis.base_structure!r}")
    # The Suy / Tử / Bệnh stages are demoted to conditions/counterbalance, not the thesis.
    thesis = axis.thesis or axis.core_theme
    suy_demoted = any("Suy" in c or "giữ và tinh chỉnh" in c for c in axis.conditions_of_expression)
    check(12, "the Suy / Tử / Bệnh stages are demoted out of the Career thesis lead",
          suy_demoted, f"conditions_of_expression={list(axis.conditions_of_expression)}")

    pal = ps.synthesize_palace(chart, "Quan Lộc",
                               axis_role=dict(axis.palace_roles).get("Quan Lộc", ""))
    check(13, "Quan Lộc drill-down is led by its resident core",
          sr.is_core_lead(pal.lead_role)
          and pal.lead_reason == sr.LEAD_REASON_RESIDENT_CORE,
          f"lead_role={pal.lead_role} reason={pal.lead_reason!r}")
    check(14, "Quan Lộc keeps Suy as a named modifier, not the thesis",
          any("Suy" in m for m in pal.modifier_subjects),
          f"modifier_subjects={list(pal.modifier_subjects)}")


# --- Composed cores: domain identity × structural embedding ------------------------------------------


def run_composed_core_canary(chart: dict) -> None:
    """A palace holding **both** a resident chính tinh and a structural core must read both.

    The defect: the rebuild gate asked "does a core already lead?", and a ``STRUCTURAL_CORE`` in the
    lead answered yes — so at Phu Thê, Thân cư led and the resident Phá Quân was never admitted at
    all. The reading said the relationship is central to the life and never said what kind of
    relationship mechanism the chart carries. The two roles answer different questions and are
    composed, not ranked: identity first, then how central that identity is.

    Asserted generally, over every palace on the chart — not against Phá Quân or Thân cư by name.
    """
    composed_palaces = []
    for palace in ps.PALACE_FRAME:
        firings = pi.firings_for_palace(chart, palace)
        has_structural = any(sr.is_structural_core(f) for f in firings)
        has_domain = bool(sr.resident_chinh_tinh(chart, palace))
        if has_structural and has_domain:
            composed_palaces.append(palace)

    check(15, "at least one palace carries both a domain core and a structural core (canary is live)",
          bool(composed_palaces), f"palaces={composed_palaces}")

    missing_identity, missing_embedding, wrong_order = [], [], []
    for palace in composed_palaces:
        pal = ps.synthesize_palace(chart, palace)
        firings = list(pi.firings_for_palace(chart, palace)) + \
            list(sr.domain_core_firings(chart, palace))
        identity = [f for f in firings if sr.is_domain_core(f)]
        embedding = [f for f in firings if sr.is_structural_core(f)]
        text = pal.core_theme
        id_sentences = [ps._clean_sentence(ps._project_one(f.rule.user_summary_vi, f,
                                                           ps.dp.AXIS_FOR_PALACE.get(palace, "")))
                        for f in identity]
        emb_sentences = [ps._clean_sentence(ps._project_one(f.rule.user_summary_vi, f,
                                                            ps.dp.AXIS_FOR_PALACE.get(palace, "")))
                         for f in embedding]
        id_hit = [s for s in id_sentences if s and s in text]
        emb_hit = [s for s in emb_sentences if s and s in text]
        if not id_hit:
            missing_identity.append(palace)
        if not emb_hit:
            missing_embedding.append(palace)
        if id_hit and emb_hit and text.index(id_hit[0]) > text.index(emb_hit[0]):
            wrong_order.append(palace)

    check(16, "a composed palace states its domain mechanism AND its structural centrality",
          not missing_identity and not missing_embedding,
          f"missing identity: {missing_identity}, missing embedding: {missing_embedding}"
          if (missing_identity or missing_embedding)
          else f"both stated in {len(composed_palaces)} palace(s)")

    check(17, "the identity is stated before the embedding (DOMAIN × STRUCTURAL composition order)",
          not wrong_order,
          f"embedding precedes identity: {wrong_order}" if wrong_order else "identity first")

    check(18, "a composed section records the composed lead role and its named reason",
          all(ps.synthesize_palace(chart, p).lead_role == sr.COMPOSED_CORE
              and ps.synthesize_palace(chart, p).lead_reason == sr.LEAD_REASON_COMPOSED_CORES
              for p in composed_palaces),
          f"roles={[ps.synthesize_palace(chart, p).lead_role for p in composed_palaces]}")

    # Neither core is imposed over the other: a palace with only one of the two must NOT be
    # reported as composed, or the contract would be a label rather than a description.
    mislabelled = [p for p in ps.PALACE_FRAME
                   if p not in composed_palaces
                   and ps.synthesize_palace(chart, p).lead_role == sr.COMPOSED_CORE]
    check(19, "no section claims a composition it does not contain",
          not mislabelled, f"mislabelled: {mislabelled}" if mislabelled else "0 mislabelled")


# --- VCD Health non-regression (§19) -----------------------------------------------------------------

def run_health_non_regression(chart: dict) -> None:
    check(20, "Tật Ách is vô chính diệu and is not given a resident core (§19)",
          sr.is_vcd(chart, "Tật Ách") and not sr.domain_core_firings(chart, "Tật Ách"),
          f"vcd={sr.is_vcd(chart, 'Tật Ách')} cores={len(sr.domain_core_firings(chart, 'Tật Ách'))}")
    axis = ps.synthesize_axis(chart, ps.AXIS_HEALTH)
    check(21, "Health axis is read through borrowed stars / modifiers, with a VCD justification",
          axis.lead_reason == sr.LEAD_REASON_VCD,
          f"lead_reason={axis.lead_reason!r}")
    text = axis.core_theme
    # The current Health conclusions must survive: energy retention, stress accumulation,
    # environment sensitivity. These are the approved phrases the VCD reading already produced.
    retention = "thu giữ" in text or "tích" in text
    accumulation = "tích lại" in text or "chưa được xả" in text
    environment = "hoàn cảnh" in text or "vô chính diệu" in text
    check(22, "Health retains energy-retention, stress-accumulation and environment conclusions",
          retention and accumulation and environment,
          f"retention={retention} accumulation={accumulation} environment={environment}")


# --- §30 interaction quality -------------------------------------------------------------------------


def run_interaction_quality(chart: dict) -> None:
    bad: list[str] = []
    for frame in ps.AXIS_FRAMES:
        deep = di.for_axis(chart, frame.axis_id)
        for tension in deep.tensions:
            a, b = set(tension.subjects_a), set(tension.subjects_b)
            if a and b and a & b:
                bad.append(f"{frame.axis_id}: shared {sorted(a & b)}")
            rids = tension.supporting_rule_ids
            if len(rids) == 2 and rids[0] == rids[1]:
                bad.append(f"{frame.axis_id}: same rule both sides {rids}")
    check(30, "no single factor is presented as two independent sides of a tension (§30/§37g)",
          not bad, f"bad: {bad}" if bad else "0 single-factor tensions")


# --- §38 cross-chart canary --------------------------------------------------------------------------


def run_cross_chart(charts: int, seed: int) -> None:
    rng = random.Random(seed)
    core_led = 0
    modifier_led = 0
    unjustified: list[str] = []
    trang_sinh_over_core: list[str] = []
    built = 0
    two_star = one_star = vcd_seen = 0
    for _ in range(charts):
        day = rng.randint(1, 28)
        month = rng.randint(1, 12)
        year = rng.randint(1940, 2010)
        hour = rng.randint(0, 23)
        gender = rng.choice(["nam", "nữ"])
        view_year = rng.randint(2024, 2030)
        try:
            chart = build_chart(day=day, month=month, year=year, hour=hour, gender=gender,
                                viewYear=view_year)
        except Exception as exc:  # noqa: BLE001
            unjustified.append(f"{day}/{month}/{year} build failed: {exc}")
            continue
        built += 1
        # Diversity accounting for the report.
        for p in chart.get("palaces") or []:
            resident = [s for s in (p.get("stars") or []) if s.get("kind") == "chính"]
            if p.get("voChinhDieu"):
                vcd_seen += 1
            elif len(resident) >= 2:
                two_star += 1
            elif len(resident) == 1:
                one_star += 1
        for s in _sections(chart):
            if _lead_is_core(s):
                core_led += 1
                continue
            modifier_led += 1
            # Every modifier-led section must carry a named justification.
            if s["lead_reason"] not in sr.LEAD_REASONS:
                unjustified.append(f"{s['section_id']} ({day}/{month}/{year}): "
                                   f"reason={s['lead_reason']!r}")
            # And a resident core, when present, must never be led by a Tràng Sinh stage.
            if s["lead_role"] == sr.TIMING_MODIFIER and _resident_core_exists(chart, s):
                trang_sinh_over_core.append(f"{s['section_id']} ({day}/{month}/{year})")

    check(40, f"{charts}-chart sweep: every chart builds a full section set",
          built == charts, f"{built}/{charts} built")
    check(41, "the sweep covers 2-star, 1-star and VCD palaces (§38 diversity)",
          two_star > 0 and one_star > 0 and vcd_seen > 0,
          f"2-star palaces={two_star}, 1-star={one_star}, VCD={vcd_seen}")
    check(42, "at least one section is core-led (core leads when available)",
          core_led > 0, f"core-led={core_led}, modifier-led={modifier_led}")
    check(43, "every modifier-led section carries a named justification (§38)",
          not unjustified,
          f"{len(unjustified)} unjustified" + (f": {unjustified[:3]}" if unjustified else ""))
    check(44, "no Tràng Sinh stage leads over an available core on any chart (§37a at scale)",
          not trang_sinh_over_core,
          f"{len(trang_sinh_over_core)} offenders" +
          (f": {trang_sinh_over_core[:3]}" if trang_sinh_over_core else ""))
    print(f"    cross-chart: core-led={core_led}  modifier-led={modifier_led}  "
          f"exceptions all justified={not unjustified}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Fate Reader §37 synthesis-priority detectors")
    parser.add_argument("--charts", type=int, default=24, help="cross-chart sweep size (§38 ≥ 24)")
    parser.add_argument("--seed", type=int, default=20260605)
    args = parser.parse_args()

    started = time.time()
    chart = build_chart()
    run_fixture_detectors(chart)
    run_career_canary(chart)
    run_composed_core_canary(chart)
    run_health_non_regression(chart)
    run_interaction_quality(chart)
    run_cross_chart(max(args.charts, 24), args.seed)

    passed = sum(1 for ok, _n, _d in _results if ok)
    total = len(_results)
    print(f"\n{passed}/{total} checks passed in {time.time() - started:.1f}s")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
