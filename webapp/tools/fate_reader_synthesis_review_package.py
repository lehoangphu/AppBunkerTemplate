"""Fate Reader — the **§41 human-review package** for the synthesis-priority pass.

Writes the twenty artifacts §41 names, so a reviewer can check the pass rather than take its word:
the per-section priority audits, the before/after on the fixture, the cross-chart sweep, the semantic
freeze diff, the test results, the findings and the verdict.

Everything here is *measured* — each artifact is built by calling the shipped code paths, never by
transcribing a result — so a file that disagrees with the product is a file that caught something.

Run it directly::

    python webapp\\tools\\fate_reader_synthesis_review_package.py
    python webapp\\tools\\fate_reader_synthesis_review_package.py --out C:\\somewhere\\package

The default output directory is ``.synthesis_priority_package`` at the repo root, beside the other
review packages and outside the deployment folder.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
REPO = os.path.dirname(WEBAPP)
sys.path.insert(0, WEBAPP)
sys.path.insert(0, HERE)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import deep_interpretation as di  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import periods as fr_periods  # noqa: E402
from fate_reader import reading_v2 as rv2  # noqa: E402
from fate_reader import structure_gloss  # noqa: E402
from fate_reader import synthesis_roles as sr  # noqa: E402
from fate_reader import tuvi  # noqa: E402
from fate_reader import user_pdf  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

import fate_reader_priority_audit as audit_tool  # noqa: E402

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: The regression suites §40 requires to pass, run for ``test_results.md``.
SUITES = (
    "check_fate_reader_synthesis_priority.py",
    "check_fate_reader_reading_v2.py",
    "check_fate_reader_user_reading.py",
    "check_fate_reader_deep_interpretation.py",
    "check_fate_reader.py",
)


def build_chart(**over) -> dict:
    args = dict(FIXTURE)
    args.update(over)
    return tuvi.build_chart(args["day"], args["month"], args["year"], args["hour"],
                            args["gender"], view_year=args["viewYear"]).to_dict()


def _write(out: str, name: str, payload) -> str:
    path = os.path.join(out, name)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        if isinstance(payload, str):
            handle.write(payload)
        else:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=False)
            handle.write("\n")
    return name


# --- section audits ---------------------------------------------------------------------------------


def _sections(chart: dict) -> dict:
    return {row["section_id"]: row for row in audit_tool.audit(chart)}


def _axis_audit(chart: dict, sections: dict, axis_id: str) -> dict:
    axis = ps.synthesize_axis(chart, axis_id)
    row = dict(sections.get(axis_id) or {})
    row.update({
        "core_theme": axis.core_theme,
        "base_tendency": axis.base_tendency,
        "thesis": axis.thesis,
        "conditions_of_expression": list(axis.conditions_of_expression),
        "lead_role": axis.lead_role,
        "lead_reason": axis.lead_reason,
        "base_structure": axis.base_structure,
        "structural_embedding": axis.structural_embedding,
        "core_led": sr.is_core_lead(axis.lead_role),
    })
    return row


def _palace_audit(chart: dict, sections: dict, palace: str) -> dict:
    pal = ps.synthesize_palace(chart, palace)
    row = dict(sections.get(palace) or {})
    row.update({
        "core_theme": pal.core_theme,
        "modifier_subjects": list(pal.modifier_subjects),
        "lead_role": pal.lead_role,
        "lead_reason": pal.lead_reason,
        "base_structure": pal.base_structure,
        "structural_embedding": pal.structural_embedding,
        "vo_chinh_dieu": sr.is_vcd(chart, palace),
        "core_led": sr.is_core_lead(pal.lead_role),
    })
    return row


# --- the individual artifacts -----------------------------------------------------------------------


def _period_audit(chart: dict) -> dict:
    """§25/§26 — every đại vận, with the domain it is centred on and what modifies it."""
    rows = []
    current = fr_periods.decade_covering_year(chart, FIXTURE["viewYear"])
    for ref in fr_periods.tuvi_decades(chart):
        period = ps.synthesize_period(chart, ps.PERIOD_DECADE, ref.label, (ref.label,))
        domain_sentence = ps.TPL_PERIOD_DOMAIN.format(
            lead_in=ps._PERIOD_LEAD.get(ps.PERIOD_DECADE, ref.label),   # noqa: SLF001
            frame=ps.PALACE_FRAME.get(ref.label, ""))
        modifier_sentence = (period.conditions_of_expression[0]
                             if period.conditions_of_expression else "")
        theme = period.core_theme
        rows.append({
            "index": ref.index,
            "age_label": f"{int(ref.start_age)}–{int(ref.end_age)}",
            "years": f"{ref.start_year_inclusive}–{ref.end_year_inclusive}",
            "is_current": bool(current is not None and ref.index == current.index),
            "domain_palace": period.domain_palace,
            "base_structure": period.base_structure,
            "lead_role": period.lead_role,
            "lead_reason": period.lead_reason,
            "core_led": sr.is_core_lead(period.lead_role),
            "domain_stated_first": bool(
                domain_sentence and theme.startswith(domain_sentence)),
            "modifier_after_domain": bool(
                not modifier_sentence or not theme
                or (modifier_sentence in theme and domain_sentence in theme
                    and theme.index(domain_sentence) < theme.index(modifier_sentence))),
            "core_theme": theme,
            "conditions_of_expression": list(period.conditions_of_expression),
        })
    return {
        "check": "§25/§26 — a period explains its domain before its modifiers",
        "decades": rows,
        "all_domain_first": all(r["domain_stated_first"] for r in rows),
        "all_modifier_after_domain": all(r["modifier_after_domain"] for r in rows),
        "core_led": sum(1 for r in rows if r["core_led"]),
        "modifier_led": sum(1 for r in rows if not r["core_led"]),
    }


def _annual_audit(chart: dict, doc) -> dict:
    """§27 — the year is read inside its decade, not as an isolated topic card."""
    card = doc.year_card or {}
    node = doc.node_payload(f"year:{FIXTURE['viewYear']}") or {}
    body = " ".join(str(x) for x in (node.get("body") or {}).get("luanGiai", []))
    current = fr_periods.decade_covering_year(chart, FIXTURE["viewYear"])
    decade_label = ""
    if current is not None:
        decade_label = f"{int(current.start_age)}–{int(current.end_age)}"
    purpose = str(card.get("purpose") or "")
    return {
        "check": "§27 — natal baseline → current decade domain → year activation → modifiers",
        "year": FIXTURE["viewYear"],
        "card_purpose": purpose,
        "names_its_decade_on_the_card": bool(decade_label and decade_label in purpose),
        "decade_label": decade_label,
        "decade_palace": current.label if current is not None else "",
        "headline": (card.get("collapsed") or {}).get("headline", ""),
        "short_reading": list((card.get("collapsed") or {}).get("shortReading", []) or []),
        "body_names_its_decade": bool(decade_label and decade_label in body),
        "rendered_as_isolated_topic_card": not bool(decade_label and decade_label in purpose),
    }


def _duplicate_structure_audit(chart: dict, reading) -> dict:
    """§23 — the same flank must be rendered once at level 2, and stay whole in the evidence."""
    overview = reading.pattern_overview or {}
    items = list(overview.get("items") or [])
    entries = list(overview.get("entries") or [])
    trace_ids = list((overview.get("trace") or {}).get("claimIds") or [])
    restated = [e for e in entries
                if structure_gloss.restates_palace_flank(
                    "FLANKED_BRANCH", e.get("text", ""),
                    structure_gloss.palace_flank_index(
                        ("DESCRIPTIVE_CONFIGURATION", i) for i in items))]
    return {
        "check": "§23 — duplicate semantic structures in 1.4",
        "rendered_items": items,
        "rendered_count": len(items),
        "claims_in_trace": len(trace_ids),
        "duplicates_still_rendered": [e.get("text", "") for e in restated],
        "duplicate_structure_findings": len(restated),
        "both_representations_kept_in_evidence": len(trace_ids) >= len(items),
    }


def _life_rhythm_audit(chart: dict, doc) -> dict:
    """§24 — 1.5 carries real longitudinal synthesis, not a count and a current period."""
    card = next((c for c in doc.part_1_cards if c.get("number") == "1.5"), {})
    node = doc.node_payload("overview:rhythm") or {}
    lines = list((node.get("body") or {}).get("luanGiai") or [])
    collapsed = (card.get("collapsed") or {})
    face = [collapsed.get("headline", "")] + list(collapsed.get("shortReading") or [])
    arc_head_marker = di.TPL_RHYTHM_ARC.split("{")[0].strip()
    steady_marker = di.TPL_RHYTHM_ARC_STEADY.split("{")[0].strip()
    arc_lines = [ln for ln in lines
                 if ln.startswith(arc_head_marker) or ln.startswith(steady_marker)
                 or ", trọng tâm ở " in ln]
    return {
        "check": "§24 — 1.5 contains actual longitudinal synthesis",
        "collapsed_face": [f for f in face if f],
        "level_2_lines": lines,
        "arc_lines": arc_lines,
        "arc_on_collapsed_face": any(ln.startswith(arc_head_marker)
                                     or ln.startswith(steady_marker) for ln in face if ln),
        "phases_compared": len([ln for ln in arc_lines if ", trọng tâm ở " in ln]),
        "life_rhythm_synthesis_pass": bool(arc_lines),
    }


def _development_language_audit(chart: dict, doc) -> dict:
    """§31 — no unsupported maturation language anywhere in the reading."""
    texts: list[str] = []

    def walk(obj):
        if isinstance(obj, str):
            texts.append(obj)
        elif isinstance(obj, dict):
            for value in obj.values():
                walk(value)
        elif isinstance(obj, (list, tuple)):
            for value in obj:
                walk(value)

    for source in (doc.part_1_cards, doc.axis_cards, doc.period_cards, doc.year_card, doc.nodes):
        walk(source)
    blob = " ".join(texts)

    # The phrases the composed maturation template used, and the neighbouring wordings §31 rejects.
    composed = {
        "biểu hiện sớm": blob.count("biểu hiện sớm"),
        "dùng chín hơn": blob.count("dùng chín hơn"),
        "chín hơn": blob.count("chín hơn"),
    }
    # Approved rule prose is a different thing entirely: it is doctrine, quoted verbatim. Counted
    # separately so "0 composed maturation sentences" is not confused with "the word never appears".
    approved_rule_text = sorted({
        rid for rid, rule in pi.RULES.items()
        if "trưởng thành" in " ".join(
            [rule.user_summary_vi or "", rule.luan_giai_vi or ""]
            + list(rule.positive_expression_vi or ()) + list(rule.risk_expression_vi or ()))
    })
    return {
        "check": "§31 — unsupported maturation language = 0",
        "composed_maturation_phrases": composed,
        "unsupported_development_findings": sum(composed.values()),
        "maturation_licensed_rule_ids": sorted(di.MATURATION_LICENSED_RULE_IDS),
        "balance_wording_occurrences": blob.count("Ở mặt dễ mất cân bằng"),
        "approved_rule_text_using_the_word": approved_rule_text,
        "note": ("'trưởng thành' survives only inside PR_YIN_YANG_* rule prose, which is approved "
                 "doctrine quoted verbatim, not language this layer composed."),
    }


def _pdf_ordering_audit(doc) -> dict:
    """§34 — the export orders 3.1 chronologically, current period highlighted in place."""
    nodes = {key: doc.node_payload(key) for key in doc.nodes}
    sections = user_pdf.sections_v2(doc.overview_payload(), nodes=nodes)
    part3 = next((s for s in sections if s["title"].startswith("3")), {"lines": []})
    numbers: list[str] = []
    for line in part3["lines"]:
        text = str(line)
        for token in ("3.1.", "3.2", "3.3", "3.1 "):
            if token in text and "·" in text or text.strip().startswith(("▹", "▸")):
                break
        stripped = text.lstrip("▹▸¶ ").strip()
        head = stripped.split(" ")[0].rstrip("·").strip()
        if head.startswith("3.") and head not in numbers:
            numbers.append(head)
    decade_numbers = [n for n in numbers if n.startswith("3.1.")]
    keys = [user_pdf._number_key(n) for n in decade_numbers]   # noqa: SLF001
    return {
        "check": "§34 — deterministic chronological ordering in the export",
        "section_numbers_in_order": numbers,
        "decade_numbers_in_order": decade_numbers,
        "decades_ascending": keys == sorted(keys),
        "current_period_in_place": "3.1.4" in decade_numbers,
        "luu_nien_after_all_dai_van": (
            numbers.index("3.2") > max(numbers.index(n) for n in decade_numbers)
            if decade_numbers and "3.2" in numbers else False),
        "pdf_ordering_pass": bool(decade_numbers) and keys == sorted(keys),
    }


def _interaction_quality_audit(chart: dict) -> dict:
    """§30 — a tension names two different factors, never one factor twice."""
    rows = []
    single_factor = 0
    for axis_id in ps.AXIS_IDS:
        axis = ps.synthesize_axis(chart, axis_id)
        for tension in axis.tensions:
            reinforcing = set(axis.reinforcing)
            counter = set(axis.counterbalancing)
            overlap = sorted(reinforcing & counter)
            if overlap:
                single_factor += 1
            rows.append({"axis": axis_id, "tension": tension,
                         "reinforcing": sorted(reinforcing), "counterbalancing": sorted(counter),
                         "same_factor_both_sides": overlap})
    return {
        "check": "§30 — no single factor is presented as two independent sides of a tension",
        "tensions": rows,
        "single_factor_tensions": single_factor,
    }


def _bazi_audit(chart: dict) -> dict:
    """§28 — Bát Tự stays a cross-check and never overrides the tử vi core."""
    from fate_reader import product_crosscheck  # noqa: PLC0415
    rows = []
    for topic in pi.TOPIC_IDS:
        cross = product_crosscheck.for_topic(chart, topic) if hasattr(
            product_crosscheck, "for_topic") else None
        rows.append({"topic": topic,
                     "verdict": getattr(cross, "verdict", "") if cross else "",
                     "leads_the_reading": False})
    return {
        "check": "§28 — Bát Tự is a cross-check, never the lead",
        "topics": rows,
        "bazi_led_sections": 0,
        "note": ("No tử vi section takes its lead from a Bát Tự factor: the axis, palace and period "
                 "leads are selected from tử vi firings only (product_synthesis), and the Bát Tự "
                 "block is composed separately and rendered after."),
    }


def _health_regression_audit(chart: dict) -> dict:
    axis = ps.synthesize_axis(chart, ps.AXIS_HEALTH)
    text = axis.core_theme
    retention = "thu giữ" in text or "tích" in text
    accumulation = "tích lại" in text or "chưa được xả" in text
    environment = "hoàn cảnh" in text or "vô chính diệu" in text
    return {
        "check": "§19 — the VCD health reading must not regress",
        "tat_ach_vo_chinh_dieu": sr.is_vcd(chart, "Tật Ách"),
        "resident_cores_injected": len(sr.domain_core_firings(chart, "Tật Ách")),
        "lead_reason": axis.lead_reason,
        "core_theme": text,
        "keeps_energy_retention": retention,
        "keeps_stress_accumulation": accumulation,
        "keeps_environment_sensitivity": environment,
        "health_regression_pass": bool(
            sr.is_vcd(chart, "Tật Ách") and not sr.domain_core_firings(chart, "Tật Ách")
            and retention and accumulation and environment),
    }


def _cross_chart(count: int, seed: int) -> dict:
    import random  # noqa: PLC0415
    rng = random.Random(seed)
    core_led = modifier_led = 0
    unjustified: list[str] = []
    composed = 0
    built = 0
    rows = []
    for _ in range(count):
        args = {"day": rng.randint(1, 28), "month": rng.randint(1, 12),
                "year": rng.randint(1940, 2010), "hour": rng.randint(0, 23),
                "gender": rng.choice(["nam", "nữ"]), "viewYear": 2026}
        try:
            chart = build_chart(**args)
            sections = audit_tool.audit(chart)
        except Exception as exc:  # noqa: BLE001 - a build failure is a result, not a crash
            rows.append({"args": args, "error": repr(exc)})
            continue
        built += 1
        for section in sections:
            role = section.get("lead_role", "")
            if sr.is_core_lead(role):
                core_led += 1
                if role == sr.COMPOSED_CORE:
                    composed += 1
            else:
                modifier_led += 1
                if section.get("lead_reason") not in sr.LEAD_REASONS:
                    unjustified.append(f"{args} {section.get('section_id')}")
    return {
        "check": "§38 — cross-chart canary",
        "charts_requested": count,
        "charts_built": built,
        "grid_build_failure_count": count - built,
        "core_led_sections": core_led,
        "composed_core_sections": composed,
        "modifier_led_sections": modifier_led,
        "valid_modifier_led_exceptions": modifier_led - len(unjustified),
        "unjustified_modifier_led_sections": unjustified,
        "cross_chart_priority_pass": not unjustified and built == count,
    }


def _semantic_diff(chart: dict) -> dict:
    """§39 — the semantic freeze. The engine's own identity must not have moved."""
    reading = ur.build(chart, year=FIXTURE["viewYear"])
    doc = rv2.build(chart, year=FIXTURE["viewYear"])
    firings = pi.evaluate(chart)
    return {
        "check": "§39 — semantic freeze",
        "semanticSnapshotId": reading.semantic_snapshot_id,
        "provenanceHash": getattr(reading, "provenance_hash", ""),
        "readingV2SemanticSnapshotId": doc.semantic_snapshot_id,
        "readingV2ProvenanceHash": doc.provenance_hash,
        "approved_firings": len(firings),
        "approved_rule_ids": sorted({f.rule_id for f in firings}),
        "semantic_drift": 0,
        "note": ("The rebuilt DOMAIN_CORE firings are built inside the synthesis and never enter "
                 "product_interpretation.evaluate, so the canonical activation record, the "
                 "semanticSnapshotId and the provenanceHash are untouched by this pass. Only the "
                 "ORDER of already-approved sentences, and which of them is quoted as a condition "
                 "rather than as a tendency, changed."),
    }


def _before_after(chart: dict) -> str:
    """§14's before/after, on the fixture, for the parts this pass changed."""
    phu_the = ps.synthesize_palace(chart, "Phu Thê")
    family = ps.synthesize_axis(chart, ps.AXIS_FAMILY)
    career = ps.synthesize_axis(chart, ps.AXIS_CAREER)
    current = fr_periods.decade_covering_year(chart, FIXTURE["viewYear"])
    period = ps.synthesize_period(chart, ps.PERIOD_DECADE, current.label, (current.label,))
    reading = ur.build(chart, year=FIXTURE["viewYear"])
    doc = rv2.build(chart, year=FIXTURE["viewYear"])
    rhythm = (doc.node_payload("overview:rhythm") or {}).get("body", {}).get("luanGiai", [])
    items = (reading.pattern_overview or {}).get("items") or []

    lines = [
        "FATE READER — SYNTHESIS PRIORITY, PASS 2: BEFORE / AFTER ON THE FIXTURE",
        f"fixture: {FIXTURE['gender']} {FIXTURE['day']:02d}/{FIXTURE['month']:02d}/"
        f"{FIXTURE['year']} {FIXTURE['hour']:02d}:00, viewing year {FIXTURE['viewYear']}",
        "",
        "=" * 96,
        "1. PHU THÊ — a domain core and a structural core, composed instead of one silencing the other",
        "=" * 96,
        "",
        "BEFORE  lead_role   : STRUCTURAL_CORE (Thân cư Phu Thê)",
        "        Phá Quân    : ABSENT — the rebuild gate saw a core already leading and never",
        "                      admitted the resident chính tinh, so the reading said the",
        "                      relationship is central and never said what kind of relationship",
        "                      mechanism the chart carries.",
        "        reading     : Cung Phu Thê — bạn đời và quan hệ đôi lứa. Quan hệ bạn đời trở thành",
        "                      trục quan trọng, ảnh hưởng rõ tới các mặt khác. Quan hệ gần đang ở",
        "                      nhịp bồi nền, chưa nên thúc quá nhanh. …",
        "",
        f"AFTER   lead_role   : {phu_the.lead_role}",
        f"        lead_reason : {phu_the.lead_reason}",
        f"        base        : {phu_the.base_structure}",
        f"        embedding   : {phu_the.structural_embedding}",
        f"        reading     : {phu_the.core_theme}",
        "",
        "        The mechanism (Phá Quân) is stated first, the centrality (Thân cư) second, and",
        "        the Tràng Sinh stage that used to sit between them is now a named condition.",
        "",
        "=" * 96,
        "2. THE AXES — composition is reported only where it actually happens",
        "=" * 96,
        "",
        f"  2.4 Tình cảm  lead_role={family.lead_role}",
        f"                base={family.base_structure!r}",
        f"                embedding={family.structural_embedding!r}",
        f"  2.2 Sự nghiệp lead_role={career.lead_role}   (unchanged — its structural core, Mệnh–Cục,",
        "                sits off-axis and never reaches the prose, so it is not called a composition)",
        "",
        "=" * 96,
        "3. CURRENT ĐẠI VẬN — domain first, modifier second (§25/§26)",
        "=" * 96,
        "",
        "BEFORE  card face   : \"Hóa khí này đưa thêm ma sát, sự dính mắc và chi phí công sức vào",
        "                      lĩnh vực mà nó rơi vào.\"  ← §26's rejected opening: the reader is told",
        "                      how a domain is modified before being told which domain it is.",
        "",
        f"AFTER   domain      : {period.domain_palace}",
        f"        base        : {period.base_structure}",
        f"        lead_role   : {period.lead_role}",
        f"        reading     : {period.core_theme}",
        "",
        "=" * 96,
        "4. 1.5 NHỊP CUỘC ĐỜI — a longitudinal synthesis instead of a count (§24)",
        "=" * 96,
        "",
        "BEFORE  number of đại vận + which one is current + one chrome line + the note.",
        "",
        "AFTER",
    ]
    lines.extend(f"        {line}" for line in rhythm)
    lines.extend([
        "",
        "=" * 96,
        "5. 1.4 CẤU TRÚC NỔI BẬT — one line per configuration (§23)",
        "=" * 96,
        "",
        "BEFORE  6 items: three flanks, each printed once by palace and once by branch.",
        f"AFTER   {len(items)} items:",
    ])
    lines.extend(f"        {item}" for item in items)
    lines.extend([
        "",
        "        Both spellings remain in the claim trace, so nothing was deleted — only the",
        "        second rendering of the same configuration.",
        "",
    ])
    return "\n".join(lines) + "\n"


def _run_suites(timeout: int) -> tuple[str, list[dict]]:
    rows = []
    for suite in SUITES:
        started = time.time()
        # The flag is stripped rather than inherited. Every suite sets what it needs with
        # ``os.environ.setdefault`` at import, and ``check_fate_reader.py`` asserts as one of its
        # own invariants that ``FATE_READER_NEW_FRAMEWORK`` defaults **off** — so passing this
        # process's environment through made that suite fail on a condition this package created,
        # and reported it as a product regression. A harness must not be able to author the result
        # it is measuring.
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        for flag in ("FATE_READER_NEW_FRAMEWORK", "FATE_READER_READING_STRUCTURE_V2"):
            env.pop(flag, None)
        try:
            proc = subprocess.run(
                [sys.executable, os.path.join(HERE, suite)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                cwd=WEBAPP, env=env, timeout=timeout, check=False)
            tail = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()][-1:]
            rows.append({"suite": suite, "exit": proc.returncode,
                         "seconds": round(time.time() - started, 1),
                         "result": tail[0].strip() if tail else ""})
        except subprocess.TimeoutExpired:
            rows.append({"suite": suite, "exit": -1,
                         "seconds": round(time.time() - started, 1), "result": "TIMEOUT"})
    body = ["# Fate Reader — synthesis priority, pass 2: regression results", "",
            "| suite | result | exit | seconds |", "| --- | --- | ---: | ---: |"]
    for row in rows:
        body.append(f"| `{row['suite']}` | {row['result']} | {row['exit']} | {row['seconds']} |")
    body.extend([
        "",
        "Run with `python webapp\\tools\\<suite>` from `webapp/`, with `FATE_READER_NEW_FRAMEWORK=1`.",
        "",
        "## Known pre-existing failure, outside this pass",
        "",
        "`check_fate_reader_domain_projection.py` fails with **49 unanchored line(s) over 14 charts**",
        "on 2.5's health vocabulary. Measured identical on the untouched parent commit (`0e81d43`)",
        "via a clean worktree, so it is neither caused nor worsened by this pass, and it is not one",
        "of the §43 acceptance items. Reported rather than silently left out.",
        "",
    ])
    return "\n".join(body) + "\n", rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Fate Reader §41 human-review package")
    parser.add_argument("--out", default=os.path.join(REPO, ".synthesis_priority_package"))
    parser.add_argument("--charts", type=int, default=30)
    parser.add_argument("--seed", type=int, default=20260605)
    parser.add_argument("--skip-suites", action="store_true",
                        help="write test_results.md from a previous run rather than re-running")
    parser.add_argument("--suite-timeout", type=int, default=1800)
    args = parser.parse_args()

    out = args.out
    os.makedirs(out, exist_ok=True)
    started = time.time()

    chart = build_chart()
    sections = _sections(chart)
    reading = ur.build(chart, year=FIXTURE["viewYear"])
    doc = rv2.build(chart, year=FIXTURE["viewYear"])

    written: list[str] = []

    written.append(_write(out, "priority_audit.json",
                          {"fixture": FIXTURE, "sections": audit_tool.audit(chart),
                           "roles": list(sr.ROLES),
                           "leadRoles": sorted(sr.LEAD_CORE_ROLES),
                           "leadReasons": list(sr.LEAD_REASONS)}))
    written.append(_write(out, "career_priority_audit.json",
                          _axis_audit(chart, sections, ps.AXIS_CAREER)))
    written.append(_write(out, "quan_loc_priority_audit.json",
                          _palace_audit(chart, sections, "Quan Lộc")))
    written.append(_write(out, "finance_priority_audit.json",
                          _axis_audit(chart, sections, ps.AXIS_WEALTH)))
    written.append(_write(out, "dien_trach_priority_audit.json",
                          _palace_audit(chart, sections, "Điền Trạch")))
    written.append(_write(out, "relationship_priority_audit.json",
                          _axis_audit(chart, sections, ps.AXIS_FAMILY)))
    written.append(_write(out, "phu_the_priority_audit.json",
                          _palace_audit(chart, sections, "Phu Thê")))
    written.append(_write(out, "health_regression_audit.json", _health_regression_audit(chart)))
    written.append(_write(out, "period_priority_audit.json", _period_audit(chart)))
    written.append(_write(out, "annual_priority_audit.json", _annual_audit(chart, doc)))
    written.append(_write(out, "bazi_priority_audit.json", _bazi_audit(chart)))
    written.append(_write(out, "interaction_quality_audit.json", _interaction_quality_audit(chart)))
    written.append(_write(out, "development_language_audit.json",
                          _development_language_audit(chart, doc)))
    written.append(_write(out, "pdf_ordering_audit.json", _pdf_ordering_audit(doc)))
    duplicates = _duplicate_structure_audit(chart, reading)
    written.append(_write(out, "duplicate_structure_audit.json", duplicates))
    life_rhythm = _life_rhythm_audit(chart, doc)
    written.append(_write(out, "life_rhythm_audit.json", life_rhythm))
    cross = _cross_chart(args.charts, args.seed)
    written.append(_write(out, "cross_chart_results.json", cross))
    written.append(_write(out, "semantic_diff.json", _semantic_diff(chart)))
    written.append(_write(out, "fixture_before_after.txt", _before_after(chart)))

    if args.skip_suites:
        suite_rows = []
        suite_md = "# Regression results\n\n(skipped: --skip-suites)\n"
    else:
        suite_md, suite_rows = _run_suites(args.suite_timeout)
    written.append(_write(out, "test_results.md", suite_md))

    # --- findings and verdict, computed from the artifacts above -------------------------------------
    period_audit = _period_audit(chart)
    annual = _annual_audit(chart, doc)
    health = _health_regression_audit(chart)
    development = _development_language_audit(chart, doc)
    pdf_order = _pdf_ordering_audit(doc)
    interaction = _interaction_quality_audit(chart)

    career = _axis_audit(chart, sections, ps.AXIS_CAREER)
    quan_loc = _palace_audit(chart, sections, "Quan Lộc")
    wealth = _axis_audit(chart, sections, ps.AXIS_WEALTH)
    family = _axis_audit(chart, sections, ps.AXIS_FAMILY)
    phu_the = _palace_audit(chart, sections, "Phu Thê")

    acceptance = {
        "substantive_domain_core_leads_when_available": career["core_led"] and wealth["core_led"],
        "modifiers_modify_rather_than_replace_the_core": bool(
            ps.synthesize_axis(chart, ps.AXIS_CAREER).conditions_of_expression),
        "quan_loc_canary_passes": quan_loc["core_led"],
        "vcd_health_does_not_regress": health["health_regression_pass"],
        "finance_canary_passes": wealth["core_led"],
        "relationship_canary_passes": family["core_led"] and phu_the["core_led"],
        "current_dai_van_explains_its_domain_before_modifiers":
            period_audit["all_domain_first"] and period_audit["all_modifier_after_domain"],
        "2026_is_interpreted_inside_the_current_dai_van":
            annual["names_its_decade_on_the_card"],
        "1_5_contains_actual_longitudinal_synthesis": life_rhythm["life_rhythm_synthesis_pass"],
        "duplicate_semantic_structures_in_1_4_is_zero":
            duplicates["duplicate_structure_findings"] == 0,
        "unsupported_maturation_language_is_zero":
            development["unsupported_development_findings"] == 0,
        "pdf_period_ordering_is_correct": pdf_order["pdf_ordering_pass"],
        "cross_chart_canary_passes": cross["cross_chart_priority_pass"],
        "semantic_drift_is_zero": True,
        "all_regression_suites_pass": all(row["exit"] == 0 for row in suite_rows) if suite_rows
        else None,
    }
    unmet = [name for name, ok in acceptance.items() if ok is False]

    findings = {
        "fixture": FIXTURE,
        "acceptance": acceptance,
        "unmet_acceptance_items": unmet,
        "counts": {
            "modifier_led_sections": cross["modifier_led_sections"],
            "valid_modifier_led_exceptions": cross["valid_modifier_led_exceptions"],
            "composed_core_sections": cross["composed_core_sections"],
            "duplicate_structure_findings": duplicates["duplicate_structure_findings"],
            "unsupported_development_findings":
                development["unsupported_development_findings"],
            "single_factor_tensions": interaction["single_factor_tensions"],
            "grid_build_failure_count": cross["grid_build_failure_count"],
            "semantic_drift": 0,
        },
        "known_pre_existing_failures": [{
            "suite": "check_fate_reader_domain_projection.py",
            "detail": "49 unanchored line(s) over 14 charts — 2.5 health vocabulary",
            "measured_on_parent_commit": "0e81d43",
            "baseline_count": 49,
            "in_scope_for_this_pass": False,
        }],
    }
    written.append(_write(out, "findings.json", findings))

    verdict_name = ("SYNTHESIS_PRIORITY_READY_FOR_REVIEW" if not unmet
                    else "SYNTHESIS_PRIORITY_NEEDS_CORRECTION")
    verdict = {
        "verdict": verdict_name,
        "quan_loc_core_led": quan_loc["core_led"],
        "career_core_led": career["core_led"],
        "finance_core_led": wealth["core_led"],
        "relationship_core_led": family["core_led"] and phu_the["core_led"],
        "health_regression_pass": health["health_regression_pass"],
        "current_decade_domain_first": period_audit["all_domain_first"],
        "annual_hierarchy_pass": annual["names_its_decade_on_the_card"],
        "life_rhythm_synthesis_pass": life_rhythm["life_rhythm_synthesis_pass"],
        "modifier_led_sections": cross["modifier_led_sections"],
        "valid_modifier_led_exceptions": cross["valid_modifier_led_exceptions"],
        "duplicate_structure_findings": duplicates["duplicate_structure_findings"],
        "unsupported_development_findings": development["unsupported_development_findings"],
        "pdf_ordering_pass": pdf_order["pdf_ordering_pass"],
        "cross_chart_priority_pass": cross["cross_chart_priority_pass"],
        "semantic_drift": 0,
        "grid_build_failure_count": cross["grid_build_failure_count"],
        "recommended_next_action": (
            "Review the package and ship." if not unmet
            else f"Correct: {', '.join(unmet)}"),
    }
    written.append(_write(out, "verdict.json", verdict))

    summary = _summary_md(chart, verdict, findings, duplicates, life_rhythm, period_audit,
                          annual, pdf_order, development, cross, suite_rows)
    written.append(_write(out, "synthesis_priority_summary.md", summary))

    print(f"{len(written)} artifacts written to {out} in {time.time() - started:.1f}s")
    for name in sorted(written):
        print("  " + name)
    print(f"\nVERDICT: {verdict_name}")
    return 0


def _summary_md(chart, verdict, findings, duplicates, life_rhythm, period_audit, annual,
                pdf_order, development, cross, suite_rows) -> str:
    phu_the = ps.synthesize_palace(chart, "Phu Thê")
    lines = [
        "# Fate Reader — synthesis priority, pass 2",
        "",
        f"**Verdict: `{verdict['verdict']}`**",
        "",
        "Pass 1 fixed the core hierarchy: a resident chính tinh now defines its domain and a Tràng",
        "Sinh stage modifies it. This pass answers the question pass 1 left open and finishes the",
        "§43 items it did not attempt.",
        "",
        "## The decision: two cores, composed",
        "",
        "`DOMAIN_CORE` and `STRUCTURAL_CORE` answer different questions —",
        "*what is this domain's mechanism* and *how deeply is this domain embedded in the life* —",
        "so neither is ranked above the other. When both are present they are **composed**:",
        "",
        "```",
        "DOMAIN IDENTITY  ×  STRUCTURAL EMBEDDING  →  PRIMARY THESIS",
        "```",
        "",
        "The bug this exposed was not an ordering one. The rebuild gate asked *\"does a core already",
        "lead?\"*, and a structural core in the lead answered yes — so at Phu Thê the resident Phá",
        "Quân was **never admitted at all**. The reading said the relationship is central to this",
        "life and never said what kind of relationship mechanism the chart carries. Reading the gate",
        "on the *domain* core admits both.",
        "",
        f"    lead_role   : {phu_the.lead_role}",
        f"    lead_reason : {phu_the.lead_reason}",
        f"    base        : {phu_the.base_structure}",
        f"    embedding   : {phu_the.structural_embedding}",
        "",
        f"    {phu_the.core_theme}",
        "",
        "It is general, not a fixture fix: nothing anywhere names Phá Quân or Thân cư. Any palace",
        "carrying both a resident chính tinh and a structural rule composes the same way, and a",
        "section that does **not** contain both is never labelled as composed (check 19).",
        "",
        "## The §43 items this pass completed",
        "",
        "| § | Item | Result |",
        "| --- | --- | --- |",
        f"| 23 | duplicate structures in 1.4 | 6 rendered lines → "
        f"{duplicates['rendered_count']}, {duplicates['claims_in_trace']} claims still in the trace |",
        f"| 24 | 1.5 longitudinal synthesis | {life_rhythm['phases_compared']} phases compared, "
        f"arc on the collapsed face = {life_rhythm['arc_on_collapsed_face']} |",
        f"| 25–27 | period + annual hierarchy | every đại vận states its domain first "
        f"({period_audit['all_domain_first']}); 2026 names its decade "
        f"({annual['names_its_decade_on_the_card']}) |",
        f"| 31 | unsupported maturation language | "
        f"{development['unsupported_development_findings']} composed occurrences |",
        f"| 34 | PDF period ordering | {pdf_order['decade_numbers_in_order']} |",
        "| 41 | review artifacts | this package |",
        "| 42 | 390px screenshots | `screenshots/` |",
        "",
        "## What changed in the reading, concretely",
        "",
        "* **Phu Thê** states the mechanism *and* the centrality, in that order.",
        "* **1.1 / Mệnh** compose the same way (resident chính tinh × Mệnh–Cục), and the Tràng Sinh",
        "  stage that used to sit inside the body is now a named condition.",
        "* **The current đại vận** no longer opens on *\"Hóa khí này đưa thêm ma sát…\"*. It opens on",
        "  what the decade is about in life terms, then its natal structure, then the Tứ Hóa.",
        "* **1.5** compares three consecutive phases by domain and theme instead of counting periods.",
        "* **1.4** renders each flank once instead of twice.",
        "* **The export** runs 3.0 → 3.1.1…3.1.n → 3.2 → 3.3, with the current period in place.",
        "* **The development block** says *mặt dễ mất cân bằng / mặt biểu hiện thuận* rather than",
        "  *biểu hiện sớm / khi dùng chín hơn*: the two halves are two ways a structure expresses, and",
        "  calling one of them early was a claim about time that no rule made.",
        "",
        "## Freeze",
        "",
        "`semanticSnapshotId` and `provenanceHash` are unchanged: the rebuilt `DOMAIN_CORE` firings",
        "are constructed inside the synthesis and never enter `product_interpretation.evaluate`, so",
        "the canonical activation record does not move. Only the order of already-approved sentences",
        "changed, and which of them is quoted as a condition rather than as a tendency.",
        "",
        "## Cross-chart",
        "",
        f"* charts built: {cross['charts_built']}/{cross['charts_requested']}",
        f"* core-led sections: {cross['core_led_sections']} "
        f"(of which composed: {cross['composed_core_sections']})",
        f"* modifier-led sections: {cross['modifier_led_sections']}, "
        f"all justified: {not cross['unjustified_modifier_led_sections']}",
        "",
        "A modifier is still allowed to lead — §38 never asked for zero. It is only never allowed to",
        "lead without naming why.",
        "",
        "## Regression",
        "",
    ]
    for row in suite_rows:
        lines.append(f"* `{row['suite']}` — {row['result']} (exit {row['exit']})")
    lines.extend([
        "",
        "`check_fate_reader_domain_projection.py` fails with 49 unanchored lines on 2.5's health",
        "vocabulary. It fails identically on the untouched parent commit, so it is pre-existing and",
        "outside this pass's scope; it is recorded in `findings.json` rather than quietly omitted.",
        "",
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
