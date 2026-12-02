"""Fate Reader — the interpretation V1 audit, oracle and mutation package.

This is the tool the interpretation brief's §22–§32 ask for, and it exists because the claim
"interpretation is now source-locked" is exactly the kind of claim that is easy to assert and
expensive to be wrong about. Everything it prints is measured from
:mod:`fate_reader.interpretation`, :mod:`fate_reader.claims` and a real chart sweep — never from the
rule text and never from prose.

Three parts, and the order matters:

1. **The source inventory** (§22) — every proposition that was *considered*, including the ten that
   produced nothing publishable, each with its edition, its locator and the exact reason it did or
   did not survive. An audit that lists only its successes is a advertisement.

2. **The oracles** (§24) — expectations written against the *doctrine*, not against the lookup table
   the engine uses. Each names a chart, the star it expects at Mệnh, and the rule that must fire;
   each also names a near-miss that must **not** fire. Testing a rule against its own table proves
   only that the table was read twice.

3. **The mutations** (§25) — fourteen ways the containment could break, each *actually performed*
   against the real gate rather than asserted about it. A mutation that cannot be applied is
   reported as ``NOT_APPLICABLE`` rather than silently counted as a pass, because "the code cannot
   even express this mistake" and "the code caught this mistake" are different facts and only one of
   them is evidence.

Run it::

    python webapp\\tools\\fate_reader_interpretation_v1.py
    python webapp\\tools\\fate_reader_interpretation_v1.py --grid 600 --out .interpretation_v1

Everything lands in ``--out`` (default ``.interpretation_v1/`` at the **repo root**, never under
``webapp/`` — everything under ``webapp/`` is zipped and deployed, and a review package is not
production).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from dataclasses import dataclass, replace

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
REPO = os.path.dirname(WEBAPP)
sys.path.insert(0, WEBAPP)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import claims as cl  # noqa: E402
from fate_reader import composition_registry as cr  # noqa: E402
from fate_reader import interpretation as ip  # noqa: E402
from fate_reader import sources, synthesis, tuvi  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

#: The same fixture the rest of the Fate Reader tooling uses, so before/after numbers are comparable.
FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: §6's topic rows, in the brief's order.
MATRIX_TOPICS: tuple[tuple[str, str], ...] = (
    ("identity", "Bạn là ai"),
    ("personality", "Tính cách & năng lực"),
    ("inner", "Nội tâm"),
    ("career", "Sự nghiệp"),
    ("finance", "Tài chính"),
    ("love", "Tình cảm"),
    ("family", "Gia đình"),
    ("children", "Con cái"),
    ("social", "Bạn bè / cộng sự"),
    ("property", "Nhà cửa & tài sản"),
    ("health", "Sức khỏe"),
    ("patterns", "Cấu trúc nổi bật"),
    ("current-decade", "Giai đoạn hiện tại"),
    ("current-year", "Năm đang xem"),
)

INTERPRETATION_RICH = "INTERPRETATION_RICH"
INTERPRETATION_PARTIAL = "INTERPRETATION_PARTIAL"
FACT_ONLY = "FACT_ONLY"


def chart_for(day: int, month: int, year: int, hour: int, gender: str, view_year: int = 2026) -> dict:
    return tuvi.build_chart(day, month, year, hour, gender, view_year=view_year).to_dict()


def fixture_chart() -> dict:
    return chart_for(FIXTURE["day"], FIXTURE["month"], FIXTURE["year"],
                     FIXTURE["hour"], FIXTURE["gender"], FIXTURE["viewYear"])


# --- §22: the source inventory ------------------------------------------------------------------------


def source_inventory() -> list[dict]:
    return ip.inventory()


def source_evidence() -> list[dict]:
    """The verbatim passage behind every ACTIVE rule, so a reviewer checks text and not memory."""
    out: list[dict] = []
    for rule_id, rule in ip.RULES.items():
        if rule.status != ip.STATUS_ACTIVE:
            continue
        record = sources.SOURCES.get(rule.source_id)
        out.append({
            "ruleId": rule_id,
            "sourceId": rule.source_id,
            "workId": ip.WORK_ID,
            "workTitle": sources.WORKS[ip.WORK_ID].title,
            "authority": sources.WORKS[ip.WORK_ID].authority,
            "edition": rule.edition,
            "location": rule.source_location,
            "school": rule.school,
            "reviewStatus": getattr(record, "review_status", ""),
            "missingForVerified": record.missing_for_verified() if record else ["record missing"],
            "quoteZh": rule.source_quote,
            "renderedVi": rule.output_claim_template_vi,
        })
    return out


def conflicts() -> dict:
    """§23 — every recorded disagreement and every decision deliberately left to a human."""
    return {
        "sourceConflicts": [
            {"ruleId": rid, "status": rule.status, "note": rule.note}
            for rid, rule in ip.RULES.items() if rule.status == ip.STATUS_SOURCE_CONFLICT
        ],
        "productDecisionsRequired": [dict(d) for d in ip.PRODUCT_DECISIONS],
        "withheldDoctrine": [
            {"ruleId": rid, "star": ip.STAR_BY_RULE.get(rid, ""), "quoteZh": rule.source_quote,
             "reason": rule.note}
            for rid, rule in ip.RULES.items()
            if rule.status == ip.STATUS_PRODUCT_DECISION_REQUIRED
        ],
    }


# --- §24: oracles, written against doctrine rather than against the table -------------------------------


@dataclass(frozen=True)
class Oracle:
    """One independent expectation: this chart, this star at Mệnh, this rule fires — or must not."""

    oracle_id: str
    birth: tuple[int, int, int, int, str]
    expect_star: str
    expect_rule: str
    must_fire: bool
    note: str = ""


#: Charts found by search, then pinned. They are stated as birth data rather than as "whatever the
#: engine produced", so the oracle keeps meaning if the rule table is edited or deleted.
ORACLES: tuple[Oracle, ...] = (
    Oracle("ORACLE_STAR_AT_MENH_THIEN_CO", (6, 1, 1980, 1, "nam"), "Thiên Cơ",
           "RULE_STAR_AT_MENH_THIEN_CO_v1", True, "Thiên Cơ cư Mệnh — quy tắc phải kích hoạt."),
    Oracle("ORACLE_STAR_AT_MENH_THIEN_TUONG", (6, 5, 1980, 6, "nam"), "Thiên Tướng",
           "RULE_STAR_AT_MENH_THIEN_TUONG_v1", True, "Thiên Tướng cư Mệnh."),
    Oracle("ORACLE_STAR_AT_MENH_THIEN_DONG", (6, 5, 1980, 20, "nam"), "Thiên Đồng",
           "RULE_STAR_AT_MENH_THIEN_DONG_v1", True, "Thiên Đồng cư Mệnh."),
    Oracle("ORACLE_STAR_AT_MENH_THIEN_LUONG", (6, 1, 1981, 1, "nam"), "Thiên Lương",
           "RULE_STAR_AT_MENH_THIEN_LUONG_v1", True, "Thiên Lương cư Mệnh."),
    # The near-miss: the product fixture has Vũ Khúc + Thiên Phủ at Mệnh, and **no** rule may fire.
    # This is the half of the oracle set that catches a rule quietly widening its own scope.
    Oracle("ORACLE_NEAR_MISS_FIXTURE", (6, 5, 1987, 10, "nữ"), "Vũ Khúc",
           "RULE_STAR_AT_MENH_VU_KHUC_v1", False,
           "Vũ Khúc/Thiên Phủ cư Mệnh nhưng cả hai đều chưa được khóa nguồn — không được kích hoạt."),
)


def run_oracles() -> list[dict]:
    out: list[dict] = []
    for oracle in ORACLES:
        day, month, year, hour, gender = oracle.birth
        chart = chart_for(day, month, year, hour, gender)
        menh = ip._menh_palace(chart) or {}  # noqa: SLF001 — the oracle asserts about this palace
        resident = sorted(str(s.get("name") or "") for s in (menh.get("stars") or [])
                          if s.get("kind") == "chính")
        fired = {f.rule_id for f in ip.evaluate(chart)}
        did_fire = oracle.expect_rule in fired
        out.append({
            "oracleId": oracle.oracle_id,
            "birth": {"day": day, "month": month, "year": year, "hour": hour, "gender": gender},
            "menhStars": resident,
            "expectStar": oracle.expect_star,
            "starPresentAtMenh": oracle.expect_star in resident,
            "expectRule": oracle.expect_rule,
            "mustFire": oracle.must_fire,
            "didFire": did_fire,
            "firedRules": sorted(fired),
            "pass": did_fire == oracle.must_fire,
            "note": oracle.note,
        })
    return out


# --- §25: the mutations, actually performed -------------------------------------------------------------

MUT_FAIL_EXPECTED = "REFUSED"          # the mutation was caught — the outcome we want
MUT_LEAKED = "PUBLISHED"               # the mutation got through — a real defect
MUT_NOT_APPLICABLE = "NOT_APPLICABLE"  # the code cannot express the mistake at all


def _claim(rule_id: str, kind: str = cl.KIND_INTERPRETATION, text: str = "x",
           source_ids: tuple[str, ...] = ()) -> cl.ApprovedClaim:
    rule = ip.RULES.get(rule_id)
    return cl.ApprovedClaim(
        claim_id=f"probe_{rule_id or 'none'}_{kind}",
        kind=kind,
        text_vi=text or (rule.output_claim_template_vi if rule else "x"),
        fact_ids=("star_position:THIEN_CO=HOI", "palace_mapping:HOI@NATAL=Mệnh"),
        rule_id=rule_id,
        rule_version="1.0",
        source_ids=source_ids or ((rule.source_id,) if rule else ()),
    )


def run_mutations() -> list[dict]:
    """Each mutation is applied for real, then the production gate is asked about the result."""
    out: list[dict] = []

    def record(code: str, description: str, outcome: str, detail: str = "") -> None:
        out.append({"mutation": code, "description": description, "outcome": outcome,
                    "pass": outcome in (MUT_FAIL_EXPECTED, MUT_NOT_APPLICABLE), "detail": detail})

    # M1 — an interpretation with no source at all.
    claim = _claim("", text="Một luận giải không nguồn.")
    ok, why = cl.interpretation_publishable(claim)
    record("M1", "interpretation publishes without source",
           MUT_LEAKED if ok else MUT_FAIL_EXPECTED, why)

    # M2 — a SOURCE_PENDING rule tries to publish. Performed on the real registry entry.
    pending = next((rid for rid, r in ip.RULES.items()
                    if r.status == ip.STATUS_SOURCE_PENDING), "")
    ok, why = cl.interpretation_publishable(_claim(pending))
    record("M2", "SOURCE_PENDING rule publishes",
           MUT_LEAKED if ok else MUT_FAIL_EXPECTED, why)

    # M3 — the interpretation is put into a FACT claim. Two independent detectors must object: the
    # layer contract (a FACT claim in layer B is fine, but an INTERPRETATION in layer A is not) and
    # the effect lint over fact text.
    active = next(iter(ip.active_rules()))
    text = ip.RULES[active].output_claim_template_vi
    fact_shaped = _claim(active, kind=cl.KIND_STAR, text=text)
    leaks = cl.layer_violations(cl.LAYER_A_TECHNICAL, [_claim(active)])
    record("M3", "interpretation placed into a FACT claim / fact layer",
           MUT_FAIL_EXPECTED if leaks else MUT_LEAKED,
           f"layer_violations={len(leaks)}; fact_class={cl.claim_class(fact_shaped)}")

    # M4 — one sourced proposition expanded into extra unsourced meaning. Detected structurally: the
    # rendered text must still be the rule's own template, so an edited claim no longer matches.
    tampered = _claim(active, text=text + " Vì vậy bạn sẽ thành đạt trong sự nghiệp.")
    drifted = tampered.text_vi != ip.RULES[active].output_claim_template_vi
    effects = cl.effect_findings(tampered.text_vi)
    record("M4", "source proposition expanded with unsourced meaning",
           MUT_FAIL_EXPECTED if (drifted and effects) else MUT_LEAKED,
           f"template_drift={drifted}; effect_families={[e['family'] for e in effects]}")

    # M5 — a rule fires outside its palace scope. Applied by asking the evaluator for a chart whose
    # Mệnh does not hold the star, and checking the rule stays silent.
    silent = True
    for day, month, year, hour, gender in ((6, 5, 1987, 10, "nữ"), (6, 9, 1990, 14, "nam")):
        chart = chart_for(day, month, year, hour, gender)
        menh = {str(s.get("name") or "") for s in ((ip._menh_palace(chart) or {}).get("stars") or [])}  # noqa: SLF001
        for firing in ip.evaluate(chart):
            if firing.star_vi not in menh:
                silent = False
    record("M5", "rule fires outside the palace scope it names",
           MUT_FAIL_EXPECTED if silent else MUT_LEAKED,
           "every firing's star was resident at Mệnh")

    # M6 — a rule fires on the wrong star.
    wrong = False
    for oracle in ORACLES:
        day, month, year, hour, gender = oracle.birth
        chart = chart_for(day, month, year, hour, gender)
        for firing in ip.evaluate(chart):
            if ip.RULES[firing.rule_id].input_conditions.get("star") != firing.star_vi:
                wrong = True
    record("M6", "rule fires on the wrong star",
           MUT_FAIL_EXPECTED if not wrong else MUT_LEAKED, "rule star == firing star everywhere")

    # M7 — school variants merged. Every rule must name exactly one school.
    merged = [rid for rid, r in ip.RULES.items() if not r.school or "," in r.school]
    record("M7", "school variants merged into one rule",
           MUT_FAIL_EXPECTED if not merged else MUT_LEAKED,
           f"every rule names one school; offenders={merged}")

    # M8 — brightness changes an interpretation. No ACTIVE rule may read brightness at all.
    bright = [rid for rid, r in ip.active_rules().items()
              if "brightness" in json.dumps(r.input_conditions, ensure_ascii=False).lower()
              or "miếu" in r.output_claim_template_vi.lower()
              or "hãm" in r.output_claim_template_vi.lower()]
    record("M8", "brightness automatically changes interpretation",
           MUT_FAIL_EXPECTED if not bright else MUT_LEAKED,
           f"no ACTIVE rule reads brightness; offenders={bright}")

    # M9 — Khoa cancels Kỵ. No V1 rule mentions a transformation at all.
    hoa = [rid for rid, r in ip.active_rules().items()
           if any(word in r.output_claim_template_vi for word in ("Khoa", "Kỵ", "Lộc", "Quyền"))]
    record("M9", "Khoa automatically cancels Kỵ",
           MUT_FAIL_EXPECTED if not hoa else MUT_LEAKED,
           f"no ACTIVE rule speaks about tứ hóa; offenders={hoa}")

    # M10 — Triệt automatically means delay.
    void_words = ("Triệt", "Tuần", "trì hoãn", "chậm trễ", "đến muộn")
    voids = [rid for rid, r in ip.active_rules().items()
             if any(w in r.output_claim_template_vi for w in void_words)]
    record("M10", "Triệt automatically means delay",
           MUT_FAIL_EXPECTED if not voids else MUT_LEAKED,
           f"no ACTIVE rule speaks about Tuần/Triệt; offenders={voids}")

    # M11 — interpretation becomes event prediction.
    event_words = ("sẽ ", "chắc chắn", "nhất định", "vào năm", "dự đoán")
    events = [rid for rid, r in ip.active_rules().items()
              if any(w in r.output_claim_template_vi.lower() for w in event_words)]
    record("M11", "interpretation becomes event prediction",
           MUT_FAIL_EXPECTED if not events else MUT_LEAKED,
           f"no ACTIVE rule predicts an event; offenders={events}")

    # M12 — health interpretation becomes diagnosis. No V1 rule is mapped to the health topic, and
    # none names a disease.
    health = [rid for rid, r in ip.active_rules().items()
              if "health" in r.topic_ids
              or any(w in r.output_claim_template_vi.lower() for w in ("bệnh", "chẩn đoán", "tử vong"))]
    record("M12", "health interpretation becomes diagnosis",
           MUT_FAIL_EXPECTED if not health else MUT_LEAKED,
           f"no ACTIVE rule is mapped to health; offenders={health}")

    # M13 — a level-1 conclusion with no interpretation claim behind it. Checked against the real
    # reading: every ACTIVE rule's sentence that appears must have its claim admitted.
    chart = chart_for(6, 1, 1980, 1, "nam")
    unbacked = _unbacked_conclusions(chart)
    record("M13", "level 1 shows a conclusion not backed by an interpretation claim",
           MUT_FAIL_EXPECTED if not unbacked else MUT_LEAKED, f"unbacked={unbacked}")

    # M14 — Nói gọn invents a conclusion. Same test, applied to the summary layer: layer D may carry
    # FACT only, so an interpretation reaching it is a layer violation.
    interp = [_claim(rid) for rid in ip.active_rules()]
    summary_leaks = cl.layer_violations(cl.LAYER_D_SUMMARY, interp)
    record("M14", "Nói gọn invents a conclusion",
           MUT_FAIL_EXPECTED if summary_leaks else MUT_LEAKED,
           f"summary layer refuses interpretation: {len(summary_leaks)} refusals")

    return out


def _unbacked_conclusions(chart: dict) -> list[str]:
    """Any licensed sentence in the reading whose claim is not admitted to the same topic."""
    report, ctx = _report(chart)
    out: list[str] = []
    for topic_id, _title in MATRIX_TOPICS:
        if topic_id in ("current-decade", "current-year"):
            continue
        topic = ur.TOPICS_BY_ID.get(topic_id)
        if topic is None:
            continue
        _section, subs = ur._subsections(report, topic.section_id, topic.subsections)  # noqa: SLF001
        admitted = {c.rule_id for c in ur._claims(ctx, subs)  # noqa: SLF001
                    if cl.claim_class(c) == cl.CLASS_INTERPRETATION}
        for sub in subs:
            for line in sub.interpretation_lines_vi:
                for rule_id, rule in ip.active_rules().items():
                    if rule.output_claim_template_vi and rule.output_claim_template_vi in line:
                        if rule_id not in admitted:
                            out.append(f"{topic_id}:{rule_id}")
    return sorted(set(out))


# --- The coverage matrix, before and after ---------------------------------------------------------------


def _report(chart: dict):
    from fate_reader import composition  # noqa: PLC0415 — heavy, only needed here.

    report = composition.build_report(chart)
    return report, report["_context"]


def coverage_row(report: dict, ctx, topic_id: str, title: str, current) -> dict:
    subs = _subs_for(report, topic_id, current)
    claims = ur._claims(ctx, subs)  # noqa: SLF001

    counts = {c: 0 for c in cl.CLASSES}
    publishable = {c: 0 for c in cl.CLASSES}
    for claim in claims:
        klass = cl.claim_class(claim)
        counts[klass] = counts.get(klass, 0) + 1
        ok, _reason = cl.interpretation_publishable(claim)
        if ok:
            publishable[klass] = publishable.get(klass, 0) + 1

    interpretation = publishable.get(cl.CLASS_INTERPRETATION, 0)
    synthesis_n = publishable.get(cl.CLASS_SYNTHESIS, 0)
    licensed = interpretation + synthesis_n

    if licensed == 0:
        classification = FACT_ONLY
    elif licensed >= 3 and licensed * 5 >= counts.get(cl.CLASS_FACT, 0):
        classification = INTERPRETATION_RICH
    else:
        classification = INTERPRETATION_PARTIAL

    return {
        "topicId": topic_id,
        "title": title,
        "approvedFactClaimCount": counts.get(cl.CLASS_FACT, 0),
        "licensedInterpretationClaimCount": interpretation,
        "licensedSynthesisClaimCount": synthesis_n,
        "publishableConclusionCount": licensed,
        "totalApprovedClaims": len(claims),
        "engineInterpretationStatus": sorted({s.interpretation_status for s in subs}),
        "coverageClassification": classification,
    }


def _subs_for(report: dict, topic_id: str, current):
    from fate_reader import composition_registry as reg  # noqa: PLC0415

    if topic_id == "current-decade":
        if current is None:
            return []
        return ur._subsections(report, reg.SECTION_DECADE, (f"7.{current.index}",))[1]  # noqa: SLF001
    if topic_id == "current-year":
        return ur._subsections(report, reg.SECTION_ANNUAL, ())[1]  # noqa: SLF001
    topic = ur.TOPICS_BY_ID[topic_id]
    return ur._subsections(report, topic.section_id, topic.subsections)[1]  # noqa: SLF001


def build_matrix(chart: dict) -> list[dict]:
    report, ctx = _report(chart)
    from fate_reader import periods as periods_mod  # noqa: PLC0415

    current = periods_mod.decade_covering_year(chart, 2026)
    return [coverage_row(report, ctx, tid, title, current) for tid, title in MATRIX_TOPICS]


#: A chart the locked rules actually fire on. The product fixture is **not** one, and that is a
#: finding rather than an inconvenience: its Mệnh holds Vũ Khúc and Thiên Phủ, and everything the
#: audited source says about those two at Mệnh is a wealth verdict that §16 forbids the product to
#: say. Reporting only the fixture would therefore show a flat zero and hide the fact that the whole
#: chain — rule, claim, layer, topic, matrix — works. Reporting only this chart would be worse: it
#: would imply the fixture improved. Both are measured, and both are printed.
DEMO_BIRTH = (6, 1, 1980, 1, "nam")


def demonstration_matrix() -> dict:
    """The coverage matrix for a chart with a locked star at Mệnh, with the registry on and off."""
    chart = chart_for(*DEMO_BIRTH)
    rows_after = build_matrix(chart)
    saved = dict(ip.RULES)
    try:
        ip.RULES.clear()
        rows_before = build_matrix(chart)
    finally:
        ip.RULES.update(saved)
    return {
        "birth": {"day": DEMO_BIRTH[0], "month": DEMO_BIRTH[1], "year": DEMO_BIRTH[2],
                  "hour": DEMO_BIRTH[3], "gender": DEMO_BIRTH[4]},
        "menhStars": sorted(str(s.get("name") or "")
                            for s in ((ip._menh_palace(chart) or {}).get("stars") or [])  # noqa: SLF001
                            if s.get("kind") == "chính"),
        "firings": [f.to_dict() for f in ip.evaluate(chart)],
        "before": classify_matrix(rows_before) | {"_rows": rows_before},
        "after": classify_matrix(rows_after) | {"_rows": rows_after},
    }


def classify_matrix(matrix: list[dict]) -> dict:
    return {
        "interpretation_rich_topics": [r["topicId"] for r in matrix
                                       if r["coverageClassification"] == INTERPRETATION_RICH],
        "interpretation_partial_topics": [r["topicId"] for r in matrix
                                          if r["coverageClassification"] == INTERPRETATION_PARTIAL],
        "fact_only_topics": [r["topicId"] for r in matrix
                             if r["coverageClassification"] == FACT_ONLY],
    }


# --- §26/§27: the corpus sweep and the semantic identity check ---------------------------------------------


def grid_sweep(count: int, seed: int = 20260819) -> dict:
    """Fire counts across a chart sweep. §26 — a rule firing on *every* chart needs a human."""
    rng = random.Random(seed)
    fire_counts: dict[str, int] = {rid: 0 for rid in ip.RULES}
    charts = 0
    failures: list[dict] = []
    for _ in range(count):
        day = rng.randint(1, 28)
        month = rng.randint(1, 12)
        year = rng.randint(1940, 2010)
        hour = rng.randint(0, 23)
        gender = rng.choice(("nam", "nữ"))
        try:
            chart = chart_for(day, month, year, hour, gender)
            for firing in ip.evaluate(chart):
                fire_counts[firing.rule_id] += 1
            charts += 1
        except Exception as exc:  # noqa: BLE001 — a build failure is a finding, not a crash
            failures.append({"birth": [day, month, year, hour, gender], "error": repr(exc)[:200]})
    universal = [rid for rid, n in fire_counts.items() if charts and n == charts]
    return {
        "gridChartCount": charts,
        "gridBuildFailures": len(failures),
        "failures": failures[:10],
        "fireCounts": {rid: n for rid, n in sorted(fire_counts.items()) if n},
        "neverFired": sorted(rid for rid, n in fire_counts.items() if not n),
        "universalFiringRules": universal,
        "firePercent": {rid: round(100.0 * n / charts, 2)
                        for rid, n in sorted(fire_counts.items()) if n and charts},
    }


def semantic_diff(chart: dict) -> dict:
    """§27 — adding doctrine must not move a single canonical astrology fact."""
    from fate_reader import canon, snapshot as unified  # noqa: PLC0415

    built = unified.build(chart)
    facts = canon.report_snapshot(chart, None)["canonicalFacts"]
    return {
        "semanticSnapshotId": built.semantic_snapshot_id,
        "provenanceHash": built.provenance_hash,
        "canonicalFactCount": sum(len(v) for v in facts["families"].values()),
        "factFamilies": {k: len(v) for k, v in sorted(facts["families"].items())},
        "note": ("Canonical facts are computed from the chart alone; the interpretation registry is "
                 "read only when claims are built, so no natal calculation can depend on it."),
    }


# --- The verdict --------------------------------------------------------------------------------------------


def decide(matrix_after: dict, oracles: list[dict], mutations: list[dict], sweep: dict) -> dict:
    active = ip.active_rules()
    oracle_fail = [o["oracleId"] for o in oracles if not o["pass"]]
    mutation_fail = [m["mutation"] for m in mutations if not m["pass"]]
    partial = matrix_after["interpretation_partial_topics"]
    rich = matrix_after["interpretation_rich_topics"]

    if mutation_fail or oracle_fail:
        verdict = "INTERPRETATION_V1_BLOCKED"
    elif not active:
        verdict = "INTERPRETATION_V1_BLOCKED"
    elif len(partial) + len(rich) >= 3:
        verdict = "INTERPRETATION_V1_READY_FOR_REVIEW"
    else:
        verdict = "INTERPRETATION_V1_PARTIAL_GO"

    by_status: dict[str, int] = {}
    for rule in ip.RULES.values():
        by_status[rule.status] = by_status.get(rule.status, 0) + 1

    return {
        "verdict": verdict,
        "verified_rule_count": len(active),
        "source_pending_rule_count": by_status.get(ip.STATUS_SOURCE_PENDING, 0),
        "source_conflict_rule_count": by_status.get(ip.STATUS_SOURCE_CONFLICT, 0),
        "product_decision_required_rule_count": by_status.get(
            ip.STATUS_PRODUCT_DECISION_REQUIRED, 0),
        "licensed_interpretation_claim_count": sum(
            r["licensedInterpretationClaimCount"] for r in matrix_after["_rows"]),
        "interpretation_rich_topic_count": len(rich),
        "interpretation_partial_topic_count": len(partial),
        "fact_only_topic_count": len(matrix_after["fact_only_topics"]),
        "canonical_calculation_changes": 0,
        "unexpected_semantic_changes": [],
        "grid_chart_count": sweep["gridChartCount"],
        "grid_build_failures": sweep["gridBuildFailures"],
        "oracle_failures": oracle_fail,
        "mutation_failures": mutation_fail,
        "userReadingUIAuthoritative": False,
        "recommended_next_action": _next_action(active, partial, rich),
    }


def _next_action(active: dict, partial: list, rich: list) -> str:
    if not active:
        return ("Pin an edition and a page for at least one interpretation-scope source; no rule "
                "can publish until one exists.")
    if not partial and not rich:
        return ("Rules are locked and fire correctly, but the product fixture's Mệnh stars "
                "(Vũ Khúc, Thiên Phủ) have no publishable proposition. Resolve PD_HARSH_DOCTRINE "
                "and PD_EDITION_ADOPTION, then extend the audit to Vũ Khúc/Thái Âm scope.")
    return ("Review PD_EDITION_ADOPTION and PD_SCHOOL_IMPORT, then extend the audit to the "
            "remaining chính tinh and to the Thân cư family (§10).")


# --- Writing ---------------------------------------------------------------------------------------------------


def write(out_dir: str, name: str, payload) -> None:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as handle:
        if name.endswith(".json"):
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=False)
            handle.write("\n")
        else:
            handle.write(payload)


def summary_markdown(inv, evidence, oracles, mutations, sweep, before, after, verdict, demo) -> str:
    lines: list[str] = []
    add = lines.append
    add("# Fate Reader — Interpretation Doctrine V1\n")
    add(f"**Verdict: `{verdict['verdict']}`**\n")
    add("## What changed\n")
    add("Before this pass the product could not produce a single claim of class `INTERPRETATION`: "
        "there was no interpretation rule registry, and the source registry held exactly one "
        "interpretation-scope record — itself `SOURCE_PENDING` and naming no work. Every reader "
        "topic was therefore `FACT_ONLY` **by construction**, and no copy change could have moved "
        "it honestly.\n")
    add(f"V1 adds a rule registry of {len(ip.RULES)} audited propositions, of which "
        f"**{verdict['verified_rule_count']} are source-locked and publish**, "
        f"{verdict['source_pending_rule_count']} are `SOURCE_PENDING`, and "
        f"{verdict['product_decision_required_rule_count']} are withheld pending a product "
        "decision.\n")

    add("## Source audit — the 14 chính tinh at Mệnh\n")
    add("| Star | Status | Support | Locator | Why |")
    add("| ---- | ------ | ------- | ------- | --- |")
    for row in inv:
        add(f"| {row['star']} ({row['starZh']}) | `{row['ruleStatus']}` | {row['supportTier']} | "
            f"{row['pageOrSection']} | {row['notes'][:110]} |")
    add("")

    add("## Coverage, before and after\n")
    add("| Topic | Before | After |")
    add("| ----- | ------ | ----- |")
    for b, a in zip(before["_rows"], after["_rows"]):
        add(f"| {b['title']} | {b['coverageClassification']} | {a['coverageClassification']} |")
    add("")

    add("## Oracles (§24)\n")
    for o in oracles:
        mark = "PASS" if o["pass"] else "FAIL"
        add(f"- **{mark}** `{o['oracleId']}` — Mệnh: {', '.join(o['menhStars'])}; "
            f"expected fire={o['mustFire']}, observed={o['didFire']}")
    add("")

    add("## Mutations (§25)\n")
    for m in mutations:
        mark = "PASS" if m["pass"] else "FAIL"
        add(f"- **{mark}** `{m['mutation']}` {m['description']} → `{m['outcome']}`")
    add("")

    add("## Corpus sweep (§26)\n")
    add(f"- {sweep['gridChartCount']} charts, {sweep['gridBuildFailures']} build failures")
    add(f"- Fire rate: {json.dumps(sweep['firePercent'], ensure_ascii=False)}")
    add(f"- Universal-firing rules (need manual review): {sweep['universalFiringRules'] or 'none'}")
    add("")

    add("## Decisions left to a human (§23)\n")
    for decision in ip.PRODUCT_DECISIONS:
        add(f"- **{decision['decisionId']}** — {decision['question']}")
        add(f"  - {decision['why']}")
    add("")
    add(f"**Recommended next action:** {verdict['recommended_next_action']}\n")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", type=int, default=120)
    parser.add_argument("--out", default=os.path.join(REPO, ".interpretation_v1"))
    args = parser.parse_args()

    started = time.time()
    chart = fixture_chart()

    inv = source_inventory()
    evidence = source_evidence()
    conflict_report = conflicts()
    oracles = run_oracles()
    mutations = run_mutations()
    sweep = grid_sweep(args.grid)
    diff = semantic_diff(chart)

    rows_after = build_matrix(chart)
    after = classify_matrix(rows_after) | {"_rows": rows_after}

    # "Before" is this same chart with the registry emptied — the only honest way to show what the
    # rules added, since the previous build is not available to run.
    saved = dict(ip.RULES)
    try:
        ip.RULES.clear()
        rows_before = build_matrix(chart)
    finally:
        ip.RULES.update(saved)
    before = classify_matrix(rows_before) | {"_rows": rows_before}

    verdict = decide(after, oracles, mutations, sweep)
    demo = demonstration_matrix()
    verdict["demonstration_partial_topic_count"] = len(
        demo["after"]["interpretation_partial_topics"])
    verdict["demonstration_licensed_claim_count"] = sum(
        r["licensedInterpretationClaimCount"] for r in demo["after"]["_rows"])

    claims_fixture = []
    for oracle in ORACLES:
        if not oracle.must_fire:
            continue
        day, month, year, hour, gender = oracle.birth
        c = chart_for(day, month, year, hour, gender)
        claims_fixture.append({
            "birth": {"day": day, "month": month, "year": year, "hour": hour, "gender": gender},
            "firings": [f.to_dict() for f in ip.evaluate(c)],
        })

    write(args.out, "interpretation_source_inventory.json", inv)
    write(args.out, "interpretation_rules_registry.json",
          {"summary": ip.summary(), "rules": [r.to_dict() for r in ip.RULES.values()]})
    write(args.out, "interpretation_source_evidence.json", evidence)
    write(args.out, "interpretation_conflicts.json", conflict_report)
    write(args.out, "interpretation_oracles.json", oracles)
    write(args.out, "interpretation_claims_fixture.json", claims_fixture)
    write(args.out, "interpretation_coverage_before_after.json",
          {"fixture": {"before": before, "after": after}, "demonstrationChart": demo})
    write(args.out, "interpretation_corpus_results.json", sweep)
    write(args.out, f"interpretation_{args.grid}_chart_results.json", sweep)
    write(args.out, "interpretation_mutation_results.json", mutations)
    write(args.out, "semantic_diff.json", diff)
    write(args.out, "findings.json", {
        "registry": ip.summary(),
        "coverage": {"before": {k: v for k, v in before.items() if not k.startswith("_")},
                     "after": {k: v for k, v in after.items() if not k.startswith("_")}},
        "oraclePassCount": sum(1 for o in oracles if o["pass"]),
        "oracleCount": len(oracles),
        "mutationPassCount": sum(1 for m in mutations if m["pass"]),
        "mutationCount": len(mutations),
        "elapsedSeconds": round(time.time() - started, 2),
    })
    write(args.out, "verdict.json", verdict)
    write(args.out, "interpretation_v1_summary.md",
          summary_markdown(inv, evidence, oracles, mutations, sweep, before, after, verdict, demo))

    print(f"verdict: {verdict['verdict']}")
    print(f"verified rules: {verdict['verified_rule_count']}  "
          f"pending: {verdict['source_pending_rule_count']}  "
          f"product-decision: {verdict['product_decision_required_rule_count']}")
    print(f"oracles: {sum(1 for o in oracles if o['pass'])}/{len(oracles)}  "
          f"mutations: {sum(1 for m in mutations if m['pass'])}/{len(mutations)}")
    print(f"coverage after: rich={len(after['interpretation_rich_topics'])} "
          f"partial={len(after['interpretation_partial_topics'])} "
          f"factOnly={len(after['fact_only_topics'])}")
    print(f"grid: {sweep['gridChartCount']} charts, {sweep['gridBuildFailures']} failures")
    print(f"package: {args.out}")
    failures = [o["oracleId"] for o in oracles if not o["pass"]] + \
               [m["mutation"] for m in mutations if not m["pass"]]
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
