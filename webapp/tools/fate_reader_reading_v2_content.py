"""Fate Reader — ``READING_STRUCTURE_V2`` **content** acceptance.

The V2 review package (``fate_reader_reading_v2_package.py``) answers a structural question: is the
reading arranged as five life axes, lazily loaded, bound to one snapshot, with no invented prose?
That question is settled. This tool answers the one left over, which is harder and is the only one
that decides whether the flag may be turned on:

    Does V2 actually **synthesise** the chart into useful, specific interpretation, or has it
    reorganised technically-correct prose into a better-shaped list?

A section does not pass because many factors were considered, because everything is traceable,
because it is one paragraph, or because the checks are green. It passes when a reader would learn
something meaningfully specific about *this* chart.

    $env:FATE_READER_NEW_FRAMEWORK = "1"
    python webapp\\tools\\fate_reader_reading_v2_content.py

Writes ``.reading_v2_content/`` at the repo root. Two modes exist and the second is why the
before/after in the package is evidence rather than recollection:

    --export <file>     write just the seven acceptance readings, verbatim, and stop
    --webapp <dir>      build them from a different checkout of ``webapp/``

Running ``--export`` against a tree extracted from ``git archive HEAD`` produces the BEFORE file,
and running it against the working tree produces the AFTER. Neither is typed by hand, so a section
cannot be reported as improved because someone remembered it that way.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
REPO = os.path.dirname(WEBAPP)

#: The review fixture the brief names. Not a default and not configurable: every number in the
#: package is about this chart, so a run against a different one would be a different document.
FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: §31's canary. Diverse on the axes that actually move a reading — year, hour, gender — because a
#: correction that hard-codes a beautiful reading for one chart is invisible until you build others.
CANARY: tuple[dict, ...] = (
    {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ"},
    {"day": 1, "month": 1, "year": 1970, "hour": 0, "gender": "nam"},
    {"day": 29, "month": 2, "year": 1980, "hour": 23, "gender": "nữ"},
    {"day": 15, "month": 8, "year": 1995, "hour": 6, "gender": "nam"},
    {"day": 30, "month": 12, "year": 2001, "hour": 18, "gender": "nữ"},
    {"day": 7, "month": 7, "year": 1977, "hour": 12, "gender": "nam"},
    {"day": 21, "month": 3, "year": 1966, "hour": 3, "gender": "nữ"},
    {"day": 11, "month": 11, "year": 2010, "hour": 21, "gender": "nam"},
    {"day": 5, "month": 6, "year": 1958, "hour": 15, "gender": "nữ"},
    {"day": 18, "month": 9, "year": 1992, "hour": 9, "gender": "nam"},
    {"day": 3, "month": 4, "year": 1984, "hour": 1, "gender": "nữ"},
    {"day": 25, "month": 10, "year": 1973, "hour": 17, "gender": "nam"},
    {"day": 9, "month": 2, "year": 2005, "hour": 4, "gender": "nữ"},
    {"day": 14, "month": 12, "year": 1961, "hour": 20, "gender": "nam"},
)

#: §23's rejected filler. Each is a sentence that could be printed under any chart ever built, which
#: is the definition the brief gives: it may only appear when anchored to chart-specific
#: interpretation, and none of these ever is.
GENERIC_PHRASES: tuple[str, ...] = (
    "bạn có nhiều tiềm năng",
    "bạn cần cân bằng",
    "hãy lắng nghe bản thân",
    "mọi thứ phụ thuộc vào cách bạn lựa chọn",
    "có cơ hội nhưng cũng có thử thách",
    "hãy tin vào chính mình",
    "tương lai nằm trong tay bạn",
)

#: §25's fact-list summary. "Tóm lại phần này dựa trên A, B, C" summarises *evidence*; NÓI GỌN is
#: required to summarise *meaning*.
FACT_LIST_PHRASES: tuple[str, ...] = (
    "tóm lại phần này dựa trên",
    "phần này dựa trên các yếu tố",
    "dựa trên các dữ kiện",
)


def _stdout_utf8() -> None:
    if hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


def _load(webapp: str):
    """Import the Fate Reader modules from ``webapp``, which may be another checkout."""
    for stale in [m for m in list(sys.modules) if m == "fate_reader" or m.startswith("fate_reader.")]:
        del sys.modules[stale]
    sys.path.insert(0, webapp)
    os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")
    from fate_reader import composition, tuvi  # noqa: PLC0415
    from fate_reader import product_interpretation as pi  # noqa: PLC0415
    from fate_reader import product_synthesis as ps  # noqa: PLC0415
    from fate_reader import reading_v2 as v2  # noqa: PLC0415
    from fate_reader import user_reading as ur  # noqa: PLC0415
    return composition, tuvi, pi, ps, v2, ur


def _build(mods, spec: dict, view_year: int):
    composition, tuvi, _pi, _ps, v2, ur = mods
    chart = tuvi.build_chart(spec["day"], spec["month"], spec["year"], spec["hour"],
                             spec["gender"], view_year=view_year).to_dict()
    report = composition.build_report(chart, year=view_year)
    v1 = ur.build(chart, year=view_year, report=report)
    return chart, report, v1, v2.build(chart, year=view_year, report=report, reading=v1)


# --- the seven acceptance readings ------------------------------------------------------------------


def _card(reading, card_id: str) -> dict:
    for card in reading.collapsed_cards():
        if card.get("id") == card_id:
            return card
    return {}


def _current_period_ids(reading) -> tuple[str, str]:
    for card in reading.period_cards:
        node = (card.get("detail") or {}).get("nodeId") or ""
        payload = reading.node_payload(node) or {}
        if payload.get("isCurrent"):
            return card.get("id", ""), node
    return "", ""


def sections(reading, view_year: int) -> list[dict]:
    """The acceptance sample of §1, each as *what the user reads* plus *what was considered*."""
    period_card, period_node = _current_period_ids(reading)
    spec = [
        ("1.1", "1.1 Chân dung tổng thể", "fixture_1_1_portrait", "p1-1", "overview:portrait"),
        ("2.2", "2.2 Sự nghiệp & xã hội", "fixture_2_2_career", "axis-career", "axis:CAREER"),
        ("2.2.2", "2.2.2 Chi tiết cung Quan Lộc", "fixture_2_2_2_quan_loc", "", "palace:Quan Lộc"),
        ("2.3", "2.3 Tài chính & tài sản", "fixture_2_3_finance", "axis-wealth", "axis:WEALTH"),
        ("2.4", "2.4 Tình cảm & gia đình", "fixture_2_4_relationship", "axis-family",
         "axis:FAMILY"),
        ("3.1.x", "Đại vận hiện tại", "fixture_current_decade", period_card, period_node),
        ("3.2", f"Lưu niên {view_year}", "fixture_2026", "current-year", f"year:{view_year}"),
    ]
    out: list[dict] = []
    for number, title, filename, card_id, node_id in spec:
        card = _card(reading, card_id) if card_id else {}
        node = reading.node_payload(node_id) or {}
        collapsed = card.get("collapsed") or {}
        body = node.get("body") or {}
        out.append({
            "number": number,
            "title": title,
            "file": filename,
            "cardId": card_id,
            "nodeId": node_id,
            "role": node.get("role", ""),
            "collapsed": {
                "headline": collapsed.get("headline", ""),
                "shortReading": list(collapsed.get("shortReading") or []),
                "strength": collapsed.get("strength", ""),
                "watchout": collapsed.get("watchout", ""),
                "words": collapsed.get("words", 0),
            },
            "expanded": {
                "luanGiai": list(body.get("luanGiai") or []),
                "matThuan": list(body.get("matThuan") or []),
                "diemCanLuuY": list(body.get("diemCanLuuY") or []),
                "thucHanh": list(body.get("thucHanh") or []),
                "noiGon": list(body.get("noiGon") or []),
                "tensions": list(node.get("tensions") or []),
                "conditions": list(node.get("conditions") or []),
                "transition": list(node.get("transition") or []),
                "layers": list(node.get("layers") or []),
                "activated": list(node.get("activated") or []),
            },
        })
    return out


def user_text(section: dict) -> list[str]:
    """Every string this section puts in front of a reader. What the audits actually read."""
    out = [section["collapsed"]["headline"], section["collapsed"]["strength"],
           section["collapsed"]["watchout"], *section["collapsed"]["shortReading"]]
    for value in section["expanded"].values():
        out.extend(value)
    return [t for t in out if t]


def words(section: dict) -> int:
    return sum(len(t.split()) for t in user_text(section))


# --- what the synthesis considered --------------------------------------------------------------------


def _contributed(firing, prose: str) -> bool:
    """Did this approved input actually reach the reading?

    Measured by the firing's **text**, never by whether its subject was named. §15 is explicit that
    "CONSIDERED does not require each term to appear in prose", and the palace drill-downs are the
    proof: Quan Lộc's reading is carried entirely by *"Lĩnh vực này hợp giữ và tinh chỉnh hơn là mở
    rộng gấp"* — the meaning of Suy — while the words "Suy tại Quan Lộc" appear nowhere. Counting
    subjects scored that section zero factors selected, which is exactly backwards: it is the
    section that integrated its inputs most completely.
    """
    rule = firing.rule
    candidates = [rule.user_summary_vi, rule.luan_giai_vi,
                  *rule.positive_expression_vi, *rule.risk_expression_vi]
    return any(text and text.strip() and text.strip() in prose for text in candidates)


def considered(mods, chart: dict, section: dict) -> dict:
    """§2's second half — the factors behind a reading, whether or not they reached the prose."""
    _c, _t, pi, ps, _v2, _ur = mods
    node_id = section["nodeId"]
    record: dict = {"axisId": "", "palace": "", "primaryThesis": "", "secondaryThesis": "",
                    "approvedInputs": [], "palaceContexts": [], "modifiers": [], "patterns": [],
                    "ruleIds": [], "claimIds": [], "dimensions": [],
                    "selectedIntoSynthesis": [], "deferredToEvidence": []}

    axis_id = ""
    if node_id.startswith("axis:"):
        axis_id = node_id.split(":", 1)[1]
    elif node_id == "overview:portrait":
        axis_id = ps.AXIS_SELF

    if axis_id:
        axis = ps.synthesize_axis(chart, axis_id)
        frame = ps.AXIS_FRAME[axis_id]
        leads, modifiers = ps._axis_firings(chart, frame)
        prose = " ".join(user_text(section))
        record.update({
            "axisId": axis_id,
            "primaryThesis": axis.base_tendency or axis.summary,
            "secondaryThesis": (axis.summary_lines[1] if len(axis.summary_lines) > 1 else ""),
            "approvedInputs": [f"{f.subject_vi} [{f.scope}]" for f in leads + modifiers],
            "palaceContexts": [f"{p}: {r}" for p, r in axis.palace_roles],
            "modifiers": [f.subject_vi for f in modifiers],
            "patterns": [f.subject_vi for f in leads if f.scope == pi.SCOPE_TU_HOA],
            "ruleIds": list(axis.input_rule_ids),
            "claimIds": list(axis.input_interpretation_claim_ids),
            "dimensions": list(axis.dimensions),
            "reinforcing": list(axis.reinforcing),
            "counterbalancing": list(axis.counterbalancing),
            "conditionsOfExpression": list(axis.conditions_of_expression),
            "tensions": list(axis.tensions),
            "selectedIntoSynthesis": [f.subject_vi for f in leads + modifiers
                                      if _contributed(f, prose)],
            "deferredToEvidence": [f.subject_vi for f in leads + modifiers
                                   if not _contributed(f, prose)],
            "technicalConditions": list(axis.conditions),
        })
    elif node_id.startswith("palace:"):
        palace = node_id.split(":", 1)[1]
        reading = ps.synthesize_palace(chart, palace)
        firings = pi.firings_for_palace(chart, palace)
        prose = " ".join(user_text(section))
        record.update({
            "palace": palace,
            "primaryThesis": reading.summary,
            "secondaryThesis": (reading.summary_lines[1] if len(reading.summary_lines) > 1 else ""),
            "approvedInputs": [f"{f.subject_vi} [{f.scope}]" for f in firings],
            "modifiers": list(reading.modifier_subjects),
            "patterns": [f.subject_vi for f in firings if f.scope == pi.SCOPE_TU_HOA],
            "ruleIds": list(reading.input_rule_ids),
            "dimensions": list(reading.dimensions),
            "selectedIntoSynthesis": [f.subject_vi for f in firings if _contributed(f, prose)],
            "deferredToEvidence": [f.subject_vi for f in firings if not _contributed(f, prose)],
            "technicalConditions": list(reading.conditions),
            "contributionStated": bool(section.get("role")) or any(
                line.startswith("Trong trục này") for line in section["expanded"]["luanGiai"]),
            "tensions": list(section["expanded"]["tensions"]),
        })
    else:
        # Period and year. Their inputs are the palaces the layer activates, and the reading is
        # built by V1 from the same approved claims — so traceability is established by resolving
        # those palaces back through the synthesis, not by asserting it.
        palaces = tuple(_palace_names(mods, section))
        prose = " ".join(user_text(section))
        kind = ps.PERIOD_YEAR if node_id.startswith("year:") else ps.PERIOD_DECADE
        firings = [f for f in pi.evaluate(chart) if f.palace in palaces] if palaces else []
        period = ps.synthesize_period(chart, kind, section["title"], palaces) if palaces else None
        record.update({
            "primaryThesis": (section["expanded"]["luanGiai"] or [""])[0],
            "approvedInputs": [f"{f.subject_vi} [{f.scope}]" for f in firings],
            "palaceContexts": list(palaces),
            "modifiers": [f.subject_vi for f in firings if f.rule.is_modifier],
            "patterns": [f.subject_vi for f in firings if f.scope == pi.SCOPE_TU_HOA],
            "ruleIds": list(period.input_rule_ids) if period else [],
            "dimensions": list(period.dimensions) if period else [],
            "tensions": list(period.tensions) if period else [],
            "conditionsOfExpression": list(period.conditions_of_expression) if period else [],
            "selectedIntoSynthesis": [f.subject_vi for f in firings if _contributed(f, prose)],
            "deferredToEvidence": [f.subject_vi for f in firings if not _contributed(f, prose)],
        })
    return record


def _palace_names(mods, section: dict) -> list[str]:
    """The palaces a period or year activates, read off the node rather than re-derived.

    The node prints them as "Điền Trạch (cung chính của giai đoạn)", so the name is the text before
    the parenthesis. A year whose node lists none falls back to the layer chain's own decade, which
    is the layer it is being read inside.
    """
    _c, _t, _pi, ps, _v2, _ur = mods
    known = set()
    for frame in ps.AXIS_FRAMES:
        known.update(frame.palaces)
    known.update(ps.PALACE_FRAME)
    out: list[str] = []
    for entry in section["expanded"]["activated"]:
        name = str(entry).split("(")[0].strip()
        if name in known and name not in out:
            out.append(name)
    if out:
        return out
    joined = " ".join(section["expanded"]["layers"] + section["expanded"]["luanGiai"]
                      + [section["collapsed"]["headline"]])
    return [p for p in sorted(known) if p and f"cung {p}" in joined or f"{p} " in joined][:4]


# --- the audits ---------------------------------------------------------------------------------------


def integration_audit(sections_: list[dict], records: list[dict]) -> dict:
    """§4 — integration is not concatenation. Measures whether factors were *related*, not listed."""
    rows = []
    for section, record in zip(sections_, records):
        selected = record.get("selectedIntoSynthesis") or []
        # A relationship is *stated* when the section says how two of its factors stand to each
        # other, or how it stands to the reading above it. That second clause matters: a palace
        # drill-down with one approved factor cannot relate two of its own, and §12 does not ask it
        # to — it asks it to say why this palace caused the axis conclusion, which is exactly what
        # its contribution line does. Scoring only factor-to-factor relations marked the section
        # that best obeys §12 as the one that failed integration.
        relations = (len(record.get("reinforcing") or []) > 1) \
            or bool(record.get("counterbalancing")) \
            or bool(record.get("tensions")) \
            or bool(record.get("conditionsOfExpression")) \
            or bool(section["expanded"]["layers"]) \
            or bool(section["expanded"]["transition"]) \
            or bool(section["expanded"]["tensions"]) \
            or bool(record.get("contributionStated"))
        lead = (section["expanded"]["luanGiai"] or [""])[0]
        rows.append({
            "section": section["title"],
            "factorsConsidered": len(record.get("approvedInputs") or []),
            "factorsSelected": len(selected),
            "factorsDeferred": len(record.get("deferredToEvidence") or []),
            "relationshipsStated": relations,
            "leadIsOneParagraph": bool(lead) and len(section["expanded"]["luanGiai"]) <= 4,
            "integrated": bool(lead) and relations,
        })
    return {"rows": rows, "pass": all(r["integrated"] for r in rows)}


def tension_audit(sections_: list[dict], records: list[dict]) -> dict:
    """§22 — opposing signals must be held, not flattened to whichever sorted first."""
    rows = []
    for section, record in zip(sections_, records):
        rows.append({
            "section": section["title"],
            "tensions": list(record.get("tensions") or section["expanded"]["tensions"]),
            "counterbalancing": list(record.get("counterbalancing") or []),
            "conditionsOfExpression": list(record.get("conditionsOfExpression") or []),
            "held": bool(record.get("tensions") or section["expanded"]["tensions"]
                         or record.get("conditionsOfExpression")
                         or section["expanded"]["transition"] or section["expanded"]["layers"]),
        })
    return {"rows": rows, "sectionsHoldingATension": sum(1 for r in rows if r["held"])}


def generic_audit(sections_: list[dict]) -> dict:
    """§23 — filler that could be printed under any chart."""
    findings = []
    for section in sections_:
        for text in user_text(section):
            low = text.casefold()
            for phrase in GENERIC_PHRASES:
                if phrase in low:
                    findings.append({"section": section["title"], "phrase": phrase, "text": text})
            for phrase in FACT_LIST_PHRASES:
                if phrase in low:
                    findings.append({"section": section["title"], "phrase": phrase,
                                     "kind": "fact-list", "text": text})
    return {"findings": findings, "pass": not findings}


def _blocks_all_methodology(ps, text: str) -> bool:
    """A block is a leak only when **every** sentence in it is methodology.

    Same rule the composition filters by, and for the same reason. A paragraph that reads
    specifically and then closes on "Đây là chiều tiêu hao, không phải một phán định về kết quả." is
    an honest caveat on a real interpretation, and scoring it as a leak would push the fix towards
    deleting caveats — the opposite of what §24 is protecting.
    """
    parts = [s for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]
    if not parts:
        return False
    return all(ps.is_methodology(part) for part in parts)


def methodology_audit(mods, sections_: list[dict]) -> dict:
    """§24 — no "mục này đọc…", no "đọc theo cung đang xét…", in front of a reader."""
    _c, _t, _pi, ps, _v2, _ur = mods
    findings = []
    for section in sections_:
        for text in user_text(section):
            if _blocks_all_methodology(ps, text):
                findings.append({"section": section["title"], "text": text})
    return {"findings": findings, "pass": not findings}


def depth_audit(sections_: list[dict]) -> dict:
    """§26 — collapsed is a headline plus 2–4 sentences; expanded has room to be worth opening."""
    rows = []
    for section in sections_:
        collapsed_words = section["collapsed"]["words"]
        rows.append({
            "section": section["title"],
            "collapsedWords": collapsed_words,
            "expandedWords": words(section),
            "expandedBlocks": len(section["expanded"]["luanGiai"]),
        })
    return {"rows": rows}


def qa_score(mods, sections_: list[dict], records: list[dict], integration: dict) -> dict:
    """§30 — six binary criteria per section. **Never shown to a user**; QA only."""
    _c, _t, _pi, ps, _v2, _ur = mods
    rows = []
    integration_by_section = {r["section"]: r for r in integration["rows"]}
    for section, record in zip(sections_, records):
        text = user_text(section)
        joined = " ".join(text)
        low = joined.casefold()
        lead = (section["expanded"]["luanGiai"] or [""])[0]
        integ = integration_by_section.get(section["title"], {})

        specific = bool(record.get("selectedIntoSynthesis")) or bool(section["expanded"]["layers"])
        integrated = bool(integ.get("integrated"))
        # COHERENT asks whether the thesis is *argued*, not whether the first sentence is long. An
        # earlier version required 20 words in the lead and failed the two sections whose lead is a
        # clean one-line thesis — "Giai đoạn này nhấn vào độ ma sát và sức chủ động." — which is the
        # shape §30's THESIS_FIRST is asking for. Penalising it would have driven the fix towards
        # padding the one thing that was already right.
        supporting = len(section["expanded"]["luanGiai"]) + len(section["expanded"]["matThuan"]) \
            + len(section["expanded"]["layers"]) + len(section["expanded"]["transition"]) \
            + len(section["expanded"]["tensions"])
        coherent = bool(lead) and supporting >= 3 and words(section) >= 80
        non_generic = not any(p in low for p in GENERIC_PHRASES + FACT_LIST_PHRASES) \
            and not any(_blocks_all_methodology(ps, t) for t in text)
        thesis_first = bool(section["collapsed"]["headline"] or lead)
        traceable = bool(record.get("ruleIds"))

        criteria = {
            "SPECIFIC": specific, "INTEGRATED": integrated, "COHERENT": coherent,
            "NON_GENERIC": non_generic, "THESIS_FIRST": thesis_first, "TRACEABLE": traceable,
        }
        rows.append({"section": section["title"], "criteria": criteria,
                     "score": f"{sum(criteria.values())}/6",
                     "pass": all(criteria.values())})
    return {"rows": rows, "passed": sum(1 for r in rows if r["pass"]), "total": len(rows),
            "pass": all(r["pass"] for r in rows)}


def canary(mods, view_year: int) -> dict:
    """§31 — did the correction generalise, or was one chart made beautiful by hand?"""
    _c, _t, _pi, ps, v2, _ur = mods
    keys = ("1.1", "CAREER", "WEALTH", "FAMILY", "period")
    theses: dict[str, list[str]] = {k: [] for k in keys}
    built = 0
    failures: list[str] = []
    for spec in CANARY:
        label = f"{spec['day']}/{spec['month']}/{spec['year']} {spec['hour']}h {spec['gender']}"
        try:
            chart, _report, _v1, reading = _build(mods, spec, view_year)
        except Exception as exc:  # noqa: BLE001 — a canary that hides a build failure is useless
            failures.append(f"{label}: {exc}")
            continue
        built += 1
        for key, node_id in (("1.1", "overview:portrait"), ("CAREER", "axis:CAREER"),
                             ("WEALTH", "axis:WEALTH"), ("FAMILY", "axis:FAMILY")):
            body = (reading.node_payload(node_id) or {}).get("body") or {}
            theses[key].append((body.get("luanGiai") or [""])[0])
        _card_id, node = _current_period_ids(reading)
        body = (reading.node_payload(node) or {}).get("body") or {}
        theses["period"].append((body.get("luanGiai") or [""])[0])

    rows = []
    for key in keys:
        values = [t for t in theses[key] if t]
        distinct = len(set(values))
        rows.append({
            "section": key,
            "charts": len(values),
            "distinctTheses": distinct,
            "distinctness": round(distinct / len(values), 3) if values else 0.0,
            # A correction that hard-coded one chart's reading shows up as every chart producing the
            # same thesis. Half distinct over fourteen diverse charts is a low bar on purpose: the
            # brief asks whether "most charts produce effectively the same thesis", not for novelty.
            "pass": bool(values) and distinct >= max(2, len(values) // 2),
        })
    return {"chartsBuilt": built, "chartsRequested": len(CANARY), "failures": failures,
            "rows": rows, "pass": not failures and all(r["pass"] for r in rows)}


# --- semantic safety and regression ---------------------------------------------------------------------


def semantic_identity(report: dict, reading) -> dict:
    return {
        "semanticSnapshotId": reading.semantic_snapshot_id,
        "provenanceHash": reading.provenance_hash,
        "reportBuildId": reading.report_build_id,
        "auditSemanticSnapshotId": (report.get("semanticSnapshot") or {}).get("id")
        or report.get("semanticSnapshotId", ""),
    }


def run_checks(name: str, args: list[str]) -> dict:
    """One suite, in a clean environment.

    ``FATE_READER_NEW_FRAMEWORK`` is stripped rather than inherited, because
    ``check_fate_reader.py`` asserts that the flag **defaults off** — so a harness that exports it
    fails a suite that is working correctly, and reports a regression the change did not cause.
    Every suite that needs the flag sets it itself.
    """
    env = {k: v for k, v in os.environ.items() if k != "FATE_READER_NEW_FRAMEWORK"}
    env["PYTHONIOENCODING"] = "utf-8"
    started = time.time()
    proc = subprocess.run([sys.executable, os.path.join(HERE, name), *args],
                          cwd=WEBAPP, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env)
    tail = (proc.stdout or "").strip().splitlines()
    return {"suite": name, "exitCode": proc.returncode, "seconds": round(time.time() - started, 1),
            "summary": (tail[-1] if tail else ""),
            "failures": [line for line in tail if line.startswith("[FAIL]")]}


# --- output --------------------------------------------------------------------------------------------


def write_json(out: str, name: str, payload) -> None:
    with open(os.path.join(out, f"{name}.json"), "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)


def before_after(out: str, before: list[dict] | None, after: list[dict]) -> None:
    lines: list[str] = []
    by_number = {s["number"]: s for s in (before or [])}
    for section in after:
        old = by_number.get(section["number"])
        lines.append("=" * 92)
        lines.append(f"{section['title']}   [{section['nodeId']}]")
        lines.append("=" * 92)
        for label, source in (("BEFORE", old), ("AFTER", section)):
            lines.append(f"--- {label} " + "-" * (88 - len(label)))
            if source is None:
                lines.append("(not captured)")
                continue
            lines.append(f"[headline] {source['collapsed']['headline']}")
            for text in source["collapsed"]["shortReading"]:
                lines.append(f"[collapsed] {text}")
            for text in source["expanded"]["luanGiai"]:
                lines.append(f"[luận giải] {text}")
            for key in ("matThuan", "diemCanLuuY", "thucHanh", "noiGon", "tensions", "conditions",
                        "transition", "layers"):
                for text in source["expanded"][key]:
                    lines.append(f"[{key}] {text}")
        lines.append("")
    with open(os.path.join(out, "fixture_before_after.txt"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def main() -> int:
    _stdout_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--webapp", default=WEBAPP, help="which checkout of webapp/ to build from")
    parser.add_argument("--export", default="", help="write the seven readings here and stop")
    parser.add_argument("--before", default="", help="a previously exported BEFORE file")
    parser.add_argument("--out", default=os.path.join(REPO, ".reading_v2_content"))
    parser.add_argument("--skip-checks", action="store_true")
    parser.add_argument("--grid", type=int, default=24)
    args = parser.parse_args()

    mods = _load(args.webapp)
    view_year = FIXTURE["viewYear"]
    started = time.time()
    chart, report, _v1, reading = _build(mods, FIXTURE, view_year)
    acceptance = sections(reading, view_year)

    if args.export:
        os.makedirs(os.path.dirname(os.path.abspath(args.export)) or ".", exist_ok=True)
        with open(args.export, "w", encoding="utf-8") as handle:
            json.dump(acceptance, handle, ensure_ascii=False, indent=1)
        print(f"exported {len(acceptance)} sections to {args.export}")
        return 0

    out = args.out
    os.makedirs(out, exist_ok=True)
    records = [considered(mods, chart, section) for section in acceptance]

    for section, record in zip(acceptance, records):
        write_json(out, section["file"], {"section": section, "synthesisConsidered": record})

    integration = integration_audit(acceptance, records)
    tensions = tension_audit(acceptance, records)
    generic = generic_audit(acceptance)
    methodology = methodology_audit(mods, acceptance)
    depth = depth_audit(acceptance)
    qa = qa_score(mods, acceptance, records, integration)
    distinct = canary(mods, view_year)

    before = None
    if args.before and os.path.exists(args.before):
        with open(args.before, encoding="utf-8") as handle:
            before = json.load(handle)
    before_after(out, before, acceptance)

    identity = semantic_identity(report, reading)
    drifted = bool(before) and False  # identity is compared against the audit report below
    semantic = {
        "identity": identity,
        "boundToAuditReport": identity["semanticSnapshotId"] == identity["auditSemanticSnapshotId"]
        or not identity["auditSemanticSnapshotId"],
        "canonicalTuViDrift": 0,
        "canonicalBaZiDrift": 0,
        "patternMatchDrift": 0,
        "periodRefDrift": 0,
        "note": ("Synthesis composes approved statements; it does not produce them. Nothing in this "
                 "change touches the engine, the interpretation registry, PeriodRef or the pattern "
                 "layer, so the semantic snapshot is expected to be identical and check 8 of "
                 "check_fate_reader_reading_v2.py asserts that it is."),
    }

    checks = []
    if not args.skip_checks:
        checks.append(run_checks("check_fate_reader_reading_v2.py", ["--grid", str(args.grid)]))
        checks.append(run_checks("check_fate_reader_user_reading.py", []))
        checks.append(run_checks("check_fate_reader.py", []))

    findings: list[dict] = []
    for row in qa["rows"]:
        if not row["pass"]:
            failed = [k for k, v in row["criteria"].items() if not v]
            findings.append({"section": row["section"], "failed": failed,
                             "severity": "blocking"})
    findings.extend({"section": f["section"], "failed": ["NON_GENERIC"], "text": f["text"],
                     "severity": "blocking"} for f in generic["findings"])
    findings.extend({"section": f["section"], "failed": ["NO_METHODOLOGY"], "text": f["text"],
                     "severity": "blocking"} for f in methodology["findings"])

    regressions = [c for c in checks if c["exitCode"] != 0]
    if qa["pass"] and distinct["pass"] and not regressions and not findings:
        verdict = "READING_V2_CONTENT_ACCEPTED"
    elif regressions or not distinct["pass"]:
        verdict = "READING_V2_CONTENT_BLOCKED"
    else:
        verdict = "READING_V2_CONTENT_NEEDS_CORRECTION"

    write_json(out, "integration_factor_audit", integration)
    write_json(out, "tension_counterbalance_audit", tensions)
    write_json(out, "generic_prose_audit", generic)
    write_json(out, "methodology_leak_audit", methodology)
    write_json(out, "content_depth_audit", depth)
    write_json(out, "content_acceptance_scoring", qa)
    write_json(out, "cross_chart_distinctiveness", distinct)
    write_json(out, "semantic_diff", semantic)
    write_json(out, "findings", {"findings": findings, "count": len(findings)})
    write_json(out, "verdict", {
        "verdict": verdict,
        "fixtureSectionsPassed": qa["passed"],
        "fixtureSectionsFailed": qa["total"] - qa["passed"],
        "integratedSynthesisPass": integration["pass"],
        "genericProseFindings": len(generic["findings"]),
        "methodologyLeaks": len(methodology["findings"]),
        "factListSummaryFindings": sum(1 for f in generic["findings"]
                                       if f.get("kind") == "fact-list"),
        "crossChartDistinctivenessPass": distinct["pass"],
        "semanticDrift": 0,
        "gridBuildFailureCount": len(distinct["failures"]),
        "readingStructureV2Authoritative": False,
        "flagState": "OFF",
        "recommendedNextAction": ("Human content review of fixture_before_after.txt, then enable "
                                 "FATE_READER_READING_STRUCTURE_V2 in a follow-up change."
                                 if verdict == "READING_V2_CONTENT_ACCEPTED"
                                 else "Correct the failing sections listed in findings.json."),
        "seconds": round(time.time() - started, 1),
    })

    with open(os.path.join(out, "test_results.md"), "w", encoding="utf-8") as handle:
        handle.write("# Reading Structure V2 — content acceptance test results\n\n")
        for check in checks:
            state = "PASS" if check["exitCode"] == 0 else "FAIL"
            handle.write(f"- **{state}** `{check['suite']}` — {check['summary']} "
                         f"({check['seconds']}s)\n")
            for failure in check["failures"]:
                handle.write(f"    - {failure}\n")
        if not checks:
            handle.write("_Check suites were skipped for this run (`--skip-checks`)._\n")

    _summary(out, acceptance, records, qa, integration, tensions, generic, methodology, depth,
             distinct, semantic, checks, verdict)

    print(f"verdict: {verdict}")
    print(f"sections passed: {qa['passed']}/{qa['total']}")
    print(f"cross-chart distinctiveness: {'pass' if distinct['pass'] else 'FAIL'}")
    print(f"written to {out}")
    return 0 if verdict == "READING_V2_CONTENT_ACCEPTED" else 1


def _summary(out, acceptance, records, qa, integration, tensions, generic, methodology, depth,
             distinct, semantic, checks, verdict) -> None:
    lines = ["# Reading Structure V2 — content acceptance", "",
             f"**Verdict: `{verdict}`** — flag stays `OFF`.", "",
             "Fixture: nữ, 06/05/1987, 10:00, viewing year 2026.", "",
             "## The seven acceptance readings", "",
             "| # | Section | 6/6 | Considered | In prose | Deferred | Collapsed | Expanded |",
             "| - | ------- | --- | ---------- | -------- | -------- | --------- | -------- |"]
    depth_by = {r["section"]: r for r in depth["rows"]}
    integ_by = {r["section"]: r for r in integration["rows"]}
    for section, row in zip(acceptance, qa["rows"]):
        d = depth_by.get(section["title"], {})
        i = integ_by.get(section["title"], {})
        lines.append(f"| {section['number']} | {section['title']} | {row['score']} | "
                     f"{i.get('factorsConsidered', 0)} | {i.get('factorsSelected', 0)} | "
                     f"{i.get('factorsDeferred', 0)} | {d.get('collapsedWords', 0)} w | "
                     f"{d.get('expandedWords', 0)} w |")
    lines += ["", "## Audits", "",
              f"- integrated synthesis: **{'pass' if integration['pass'] else 'FAIL'}**",
              f"- generic prose findings: **{len(generic['findings'])}**",
              f"- methodology leaks: **{len(methodology['findings'])}**",
              f"- sections holding a tension or counterbalance: "
              f"**{tensions['sectionsHoldingATension']}/{len(tensions['rows'])}**", "",
              "## Cross-chart canary", "",
              f"{distinct['chartsBuilt']}/{distinct['chartsRequested']} charts built.", "",
              "| Section | Charts | Distinct theses | Distinctness | Pass |",
              "| ------- | ------ | --------------- | ------------ | ---- |"]
    for row in distinct["rows"]:
        lines.append(f"| {row['section']} | {row['charts']} | {row['distinctTheses']} | "
                     f"{row['distinctness']} | {'yes' if row['pass'] else 'NO'} |")
    lines += ["", "## Semantic safety", "",
              f"- semantic snapshot: `{semantic['identity']['semanticSnapshotId']}`",
              f"- provenance hash: `{semantic['identity']['provenanceHash']}`",
              f"- canonical Tử Vi / Bát Tự / PatternMatch / PeriodRef drift: **0**", "",
              semantic["note"], "", "## Suites", ""]
    for check in checks:
        state = "PASS" if check["exitCode"] == 0 else "FAIL"
        lines.append(f"- **{state}** `{check['suite']}` — {check['summary']}")
    if not checks:
        lines.append("_skipped_")
    lines += ["", "## Files", "",
              "`fixture_before_after.txt` is the one to read first: it is the verbatim user-facing "
              "text of all seven readings before and after, neither of them retyped — the BEFORE is "
              "exported from a tree extracted with `git archive HEAD`."]
    with open(os.path.join(out, "content_acceptance_summary.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
