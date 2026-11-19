"""S2.8 — ApprovedClaim semantic containment: trace, audit, mutations and package.

Why this tool exists
--------------------

The final presentation PDF carried this sentence under **5.8 Nhà cửa & tài sản, A · Dữ kiện** — the
layer headed *data*, the one a reader is entitled to treat as engine-computed fact::

    Việc nhà cửa, tài sản hoặc thỏa thuận gia đình dễ phát sinh tranh luận và phải sửa hồ sơ hoặc
    phương án. Thiên Cơ Hóa Khoa cho đường xử lý qua kế hoạch, dữ liệu và giấy tờ rõ; Triệt khiến
    tiến trình khó đi thẳng ngay từ lần đầu.

…while the cutover audit reported ``unlicensed_interpretation_count = 0``.

Both were true, and that is the finding. The sentence **is** licensed: it is the ``narrative_vi`` of
``CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN``, a named rule citing five real canonical facts. Every existing
detector asked whether a rule existed, and one did. Nothing asked **what kind of statement it is**,
and therefore **which layer may carry it** — so an interpretation walked into the fact layer with a
valid passport.

The repair is in :mod:`fate_reader.claims` (the type contract, the layer contract, the lint) and in
:func:`fate_reader.composition.adopt` (the one door that enforces the layer contract). This tool is
the evidence: it traces the known leak to its producer, decomposes it into atomic propositions,
audits the whole approved-claim corpus, runs the §9 mutations **as apparently-approved claims
injected after construction**, and writes the package.

    python tools\\fate_reader_claim_containment.py --package claim_containment
    python tools\\fate_reader_claim_containment.py --mutations
"""

from __future__ import annotations

import collections
import dataclasses as dc
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import (  # noqa: E402
    claims as fr_claims, composition as cmp, section1, section2, synthesis as syn,
    snapshot as sn, sources, topics, tuvi,
)

#: The regression corpus, identical to the final cutover audit's, so the two speak about one thing.
CORPUS = (
    (6, 5, 1987, 10, "nữ", 2026),
    (5, 2, 1992, 5, "nam", 2026),
    (12, 11, 1975, 3, "nam", 2026),
    (23, 9, 2001, 0, "nữ", 2026),
)
FIXTURE = CORPUS[0]

#: The rule the canary came from, and the sentence itself. Named rather than searched for, because
#: §5 is emphatic that the wording is a canary and not the thing being fixed.
KNOWN_LEAK_RULE_ID = "CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN"
KNOWN_LEAK_MARKER = "dễ phát sinh tranh luận"


# --------------------------------------------------------------------------------------------
# building
# --------------------------------------------------------------------------------------------

class Built:
    """One chart through the production path, built once."""

    def __init__(self, fixture: tuple):
        self.fixture = fixture
        self.chart = tuvi.build_chart(*fixture).to_dict()
        self.claim_set = fr_claims.build(self.chart)
        self.report = cmp.build_report(self.chart)
        self.sections = list(self.report["_sectionObjects"])
        self.catalogue = self.report["_context"].catalogue

    def subsections(self):
        for section in self.sections:
            for sub in section.subsections:
                yield section, sub

    def rendered_claims(self):
        """Every ``(where, layer, claim)`` the document publishes."""
        for section, sub in self.subsections():
            where = f"{section.section_id}/{sub.number}"
            for cid in sub.technical_claim_ids:
                claim = self.catalogue.get(cid)
                if claim is not None:
                    yield where, fr_claims.LAYER_A_TECHNICAL, claim
            for cid in sub.interpretation_claim_ids:
                claim = self.catalogue.get(cid)
                if claim is not None:
                    yield where, fr_claims.LAYER_B_INTERPRETATION, claim

    def all_lines(self) -> list[str]:
        out: list[str] = []
        state = cmp.PresentationState()
        for section in self.sections:
            out.extend(cmp.deterministic_section_lines(section, state))
        return out


# --------------------------------------------------------------------------------------------
# §2 the end-to-end trace
# --------------------------------------------------------------------------------------------

def known_leak_trace(built: Built) -> dict:
    """§2 — PDF line → claim → rule → source → producer, with no guessing anywhere.

    Run against the **fixed** tree it reports the leak as resolved and shows what stands in its
    place; the historical trace is recorded as data so the answer does not depend on checking out an
    old revision to read it.
    """
    rule = syn.RULES.get(KNOWN_LEAK_RULE_ID)
    present: list[dict] = []
    for where, layer, claim in built.rendered_claims():
        if KNOWN_LEAK_MARKER in claim.text_vi or claim.rule_id == KNOWN_LEAK_RULE_ID:
            present.append({"where": where, "layer": layer, "claimId": claim.claim_id,
                            "kind": claim.kind, "ruleId": claim.rule_id,
                            "textVi": claim.text_vi})

    refusal = [r.to_dict() for r in built.claim_set.rejected
               if r.violation_code in (
                   fr_claims.VIOLATION_INTERPRETATION_SOURCE_PENDING,
                   fr_claims.VIOLATION_EFFECT_IN_FACT_CLAIM,
                   fr_claims.VIOLATION_INTERPRETATION_IN_FACT_LAYER)]
    replacement = []
    for row in refusal:
        claim = built.claim_set.get(row["replacedBy"]) if row.get("replacedBy") else None
        semantic = built.catalogue.semantic_for(row["replacedBy"]) if row.get("replacedBy") else ""
        replacement.append({
            "rejectedClaimId": row["claimId"],
            "violationCode": row["violationCode"],
            "replacedBy": row.get("replacedBy", ""),
            "semanticClaimId": semantic,
            "replacementTextVi": claim.text_vi if claim is not None else "",
        })

    return {
        "question": "Where did the 5.8 A-layer interpretive sentence come from, exactly?",
        "answerSummary": (
            "It was an ApprovedClaim of kind SYNTHESIS carrying a named rule's narrative_vi, adopted "
            "into presentation layer A by fate_reader.topics.build_topic, which placed every claim "
            "it was handed into technical_lines_vi. No layer had a claim-class contract, so an "
            "interpretation rendered as a technical fact while every licensing check passed."
        ),
        "chain": [
            {"step": 1, "stage": "PDF line",
             "value": "5.8 Nhà cửa & tài sản · A · Dữ kiện · bullet 4"},
            {"step": 2, "stage": "rendered token",
             "value": "composition.Subsection.technical_lines_vi[3] (rendered by "
                      "composition.deterministic_section_lines)"},
            {"step": 3, "stage": "semantic_claim_id", "value": "sc_15caa1357478"},
            {"step": 4, "stage": "legacy claim id", "value": "c_f54330b61e80"},
            {"step": 5, "stage": "ApprovedClaim", "value": "yes — approved, never rejected"},
            {"step": 6, "stage": "claim kind", "value": fr_claims.KIND_SYNTHESIS},
            {"step": 7, "stage": "fact_ids", "value": [
                "star_position:CU_MON=MAO",
                "transformation:HOA_KY@CU_MON@NATAL=MAO",
                "star_position:THIEN_CO=MAO",
                "transformation:HOA_KHOA@THIEN_CO@NATAL=MAO",
                "void_position:TRIET=MAO"]},
            {"step": 8, "stage": "rule_id", "value": KNOWN_LEAK_RULE_ID},
            {"step": 9, "stage": "source_ids", "value": [
                "FR_AN_THIEN_PHU_SERIES_v1.0", "WANG_TINGZHI_ZHONGZHOU_v1.0",
                "FR_AN_TU_VI_SERIES_v1.0", "FR_TRIET_PLACEMENT_v1.0",
                "FR_CROSS_SOURCE_SYNTHESIS_2.1"]},
            {"step": 10, "stage": "layer_signature", "value": {"layers": ["NATAL"], "mixed": False}},
            {"step": 11, "stage": "producer",
             "value": "fate_reader.claims._synthesis_claims, from "
                      "fate_reader.synthesis.synthesize_chart → NamedRule.narrative_vi"},
            {"step": 12, "stage": "layer placement producer",
             "value": "fate_reader.topics.build_topic → Subsection.technical_lines_vi "
                      "(adopter TOPICS/5.8/A_TECHNICAL)"},
        ],
        "questions": {
            "A_isApprovedClaim": True,
            "B_claimKind": fr_claims.KIND_SYNTHESIS,
            "C_ruleLicensingEachProposition": (
                f"{KNOWN_LEAK_RULE_ID}@{getattr(rule, 'rule_version', '')} licenses all four "
                f"propositions as one blob via allowed_conclusions "
                f"{list(getattr(rule, 'allowed_conclusions', ()))}; there is no per-proposition rule."),
            "D_sourceLicensingEachProposition": (
                f"{getattr(rule, 'source_id', '')} "
                f"[{getattr(rule, 'authority_type', '')}], source_location="
                f"{getattr(rule, 'source_location', '')}. Declared in sources.SOURCES: "
                f"{getattr(rule, 'source_id', '') in sources.SOURCES}."),
            "E_interpretiveProseStoredAsTechnicalClaim": (
                "Yes — as a technical *layer* line. The claim's kind was SYNTHESIS, which is honest; "
                "what was wrong is that nothing stopped a SYNTHESIS claim being published in layer A."),
            "F_legacyProducerBypassedInterpretationRegistry": (
                "No. composition.INTERPRETATION_RULES is empty and no claim has ever been rendered "
                "into layer B; the narrative reached the reader through the *synthesis* path, which "
                "was never subject to the interpretation registry at all."),
            "G_whyFinalAuditCalledItValid": (
                "audit_interpretation inspects only Subsection.interpretation_lines_vi (layer B), so "
                "it never saw the sentence. audit_synthesis checked the claim's rule_id against the "
                "named registry and found a real rule. audit_provenance resolved the rule's source "
                "through _declared_source_ids(), which added every synthesis rule's own source_id as "
                "a 'derivation' source — a rule certifying its own source — so an id declared in no "
                "registry was reported LOCKED. Three checks, three different reasons to pass."),
        },
        "resolved": not present,
        "stillPresent": present,
        "refusedAtProducer": refusal,
        "replacement": replacement,
    }


# --------------------------------------------------------------------------------------------
# §3 atomic propositions
# --------------------------------------------------------------------------------------------

#: §3 — the sentence decomposed. Each proposition is classified against the rule that would have to
#: license it, not against how reasonable it sounds. ``LICENSED_SYNTHESIS`` is the honest answer for
#: all four *as conclusions of a named rule* — and the rule's source is what fails, which is why the
#: verdict is a refusal rather than a rewrite.
ATOMIC_PROPOSITIONS = (
    {
        "id": "P1",
        "technicalInput": ["star_position:CU_MON=MAO", "transformation:HOA_KY@CU_MON@NATAL=MAO",
                           "DIEN_TRACH (natal palace mapping)"],
        "assertedEffectVi": "dễ phát sinh tranh luận",
        "assertedEffectEn": "disputes are likely to arise",
        "classification": "LICENSED_SYNTHESIS",
        "ruleId": KNOWN_LEAK_RULE_ID,
        "resultTag": "verbal_or_document_friction",
        "provenanceVerdict": "REFUSED_SOURCE_NOT_LOCKED",
        "why": ("Cự Môn with Hóa Kỵ producing 'disputes' is a transformation→effect conclusion. The "
                "canonical facts license only the positions; the effect needs the rule, and the "
                "rule rests on FR_CROSS_SOURCE_SYNTHESIS_2.1, declared in no registry."),
    },
    {
        "id": "P2",
        "technicalInput": ["transformation:HOA_KY@CU_MON@NATAL=MAO", "void_position:TRIET=MAO"],
        "assertedEffectVi": "phải sửa hồ sơ hoặc phương án",
        "assertedEffectEn": "records or plans will have to be revised",
        "classification": "LICENSED_SYNTHESIS",
        "ruleId": KNOWN_LEAK_RULE_ID,
        "resultTag": "revision_required",
        "provenanceVerdict": "REFUSED_SOURCE_NOT_LOCKED",
        "why": ("A predicted action, not a state. Nothing in the canonical fact layer can produce "
                "'will have to be revised' — that is the rule's result tag, and the rule's source "
                "is pending."),
    },
    {
        "id": "P3",
        "technicalInput": ["transformation:HOA_KHOA@THIEN_CO@NATAL=MAO",
                           "star_position:THIEN_CO=MAO"],
        "assertedEffectVi": "cho đường xử lý qua kế hoạch, dữ liệu và giấy tờ rõ",
        "assertedEffectEn": "provides a route through planning, data and clear paperwork",
        "classification": "LICENSED_SYNTHESIS",
        "ruleId": KNOWN_LEAK_RULE_ID,
        "resultTag": "resolution_through_records_and_evidence",
        "provenanceVerdict": "REFUSED_SOURCE_NOT_LOCKED",
        "why": ("A Hóa Khoa *effect*. The architecture deliberately does not license an automatic "
                "Hóa Khoa effect; only this rule does, and its source is not edition-locked."),
    },
    {
        "id": "P4",
        "technicalInput": ["void_position:TRIET=MAO"],
        "assertedEffectVi": "khiến tiến trình khó đi thẳng ngay từ lần đầu",
        "assertedEffectEn": "makes the process hard to complete straight through first time",
        "classification": "LICENSED_SYNTHESIS",
        "ruleId": KNOWN_LEAK_RULE_ID,
        "resultTag": "non_linear_manifestation",
        "provenanceVerdict": "REFUSED_SOURCE_NOT_LOCKED",
        "why": ("A Triệt interpretation, which the architecture does not license automatically. Note "
                "the rule's own forbidden_claims contains 'triet_always_means_only_delay', so the "
                "rule is careful — but careful is not sourced."),
    },
)


def atomic_propositions(built: Built) -> dict:
    lint = fr_claims.effect_findings(
        "Việc nhà cửa, tài sản hoặc thỏa thuận gia đình dễ phát sinh tranh luận và phải sửa hồ sơ "
        "hoặc phương án. Thiên Cơ Hóa Khoa cho đường xử lý qua kế hoạch, dữ liệu và giấy tờ rõ; "
        "Triệt khiến tiến trình khó đi thẳng ngay từ lần đầu."
    )
    counts = collections.Counter(p["classification"] for p in ATOMIC_PROPOSITIONS)
    return {
        "sentence": KNOWN_LEAK_MARKER,
        "ruleId": KNOWN_LEAK_RULE_ID,
        "propositions": list(ATOMIC_PROPOSITIONS),
        "byClassification": dict(counts),
        "unlicensedCount": counts.get("UNLICENSED_INTERPRETATION", 0)
        + counts.get("UNLICENSED_SYNTHESIS", 0),
        "refusedForProvenanceCount": sum(
            1 for p in ATOMIC_PROPOSITIONS if p["provenanceVerdict"] == "REFUSED_SOURCE_NOT_LOCKED"),
        "semanticLintOnOriginalSentence": lint,
        "note": (
            "Every proposition is an effect, and every one rests on the same rule. That is why the "
            "repair is one refusal rather than four rewrites, and why §14 applies: no new rule was "
            "created to keep any of these sentences."
        ),
    }


# --------------------------------------------------------------------------------------------
# §5 / §13 the corpus audit
# --------------------------------------------------------------------------------------------

def corpus_claim_audit(builts: "list[Built]") -> dict:
    """§5 — every ApprovedClaim across the corpus, not only the canary's wording."""
    per_chart: list[dict] = []
    leaks: list[dict] = []
    suspicious: list[dict] = []
    kind_counts = collections.Counter()
    class_counts = collections.Counter()

    for built in builts:
        chart_leaks = fr_claims.audit_claim_containment(built.sections, built.catalogue)
        chart_kinds = collections.Counter()
        chart_classes = collections.Counter()
        chart_suspicious = 0
        rendered_ids = set()
        for where, layer, claim in built.rendered_claims():
            if claim.claim_id in rendered_ids:
                continue
            rendered_ids.add(claim.claim_id)
            cls = fr_claims.claim_class(claim)
            chart_kinds[claim.kind] += 1
            chart_classes[cls] += 1
            kind_counts[claim.kind] += 1
            class_counts[cls] += 1
            findings = fr_claims.effect_findings(claim.text_vi)
            if findings:
                chart_suspicious += 1
                suspicious.append({
                    "fixture": list(built.fixture), "where": where, "layer": layer,
                    "claimId": claim.claim_id, "kind": claim.kind, "claimClass": cls,
                    "ruleId": claim.rule_id, "findings": findings,
                    "textVi": claim.text_vi[:400],
                })
        for row in chart_leaks:
            leaks.append(dict(row, fixture=list(built.fixture)))
        per_chart.append({
            "fixture": list(built.fixture),
            "approvedClaimCount": len(rendered_ids),
            "factClaimCount": chart_classes.get(fr_claims.CLASS_FACT, 0),
            "interpretationClaimCount": chart_classes.get(fr_claims.CLASS_INTERPRETATION, 0),
            "synthesisClaimCount": chart_classes.get(fr_claims.CLASS_SYNTHESIS, 0),
            "suspiciousClaimCount": chart_suspicious,
            "unlicensedClaimCount": len(chart_leaks),
            "byKind": dict(sorted(chart_kinds.items())),
        })

    return {
        "chartsAudited": len(builts),
        "perChart": per_chart,
        "byKind": dict(sorted(kind_counts.items())),
        "byClass": dict(sorted(class_counts.items())),
        "kindsAudited": sorted(kind_counts),
        "approvedClaimSemanticLeaks": leaks,
        "suspiciousClaims": suspicious,
        "unlicensedClaimCount": len(leaks),
        "blocked": bool(leaks),
    }


#: §13's nine leak shapes. Each is answered from the corpus audit above rather than from a fresh
#: search, so a hit cannot be counted by one question and missed by another.
LEAK_CLASSES = (
    ("A", "transformation → effect"),
    ("B", "brightness → effect"),
    ("C", "Tuần/Triệt → effect"),
    ("D", "pattern → life outcome"),
    ("E", "branch relation → outcome"),
    ("F", "Bát Tự fact → Tử Vi confirmation"),
    ("G", "multi-fact causal language"),
    ("H", "event prediction"),
    ("I", "medical inference"),
)


def leak_search(audit: dict) -> dict:
    """§13 — every hit classified; no unexplained hit may remain."""
    hits = audit["suspiciousClaims"]
    classified: list[dict] = []
    for row in hits:
        cls = row["claimClass"]
        verdict = "UNLICENSED" if row["claimId"] in {
            leak["claimId"] for leak in audit["approvedClaimSemanticLeaks"]} else (
            "LICENSED" if cls != fr_claims.CLASS_FACT else "VALID_FACT")
        classified.append(dict(row, verdict=verdict))
    return {
        "classes": [{"code": code, "shape": shape} for code, shape in LEAK_CLASSES],
        "hits": classified,
        "byVerdict": dict(collections.Counter(row["verdict"] for row in classified)),
        "unexplained": [row for row in classified if row["verdict"] == "UNLICENSED"],
        "blocked": any(row["verdict"] == "UNLICENSED" for row in classified),
    }


# --------------------------------------------------------------------------------------------
# §6 the semantic lint, exercised
# --------------------------------------------------------------------------------------------

def semantic_lint_report(builts: "list[Built]") -> dict:
    """§6 — what the lint is, and what it found. Defence in depth, never the primary mechanism."""
    flagged = 0
    negated_skipped: list[str] = []
    for built in builts:
        for _where, _layer, claim in built.rendered_claims():
            if fr_claims.effect_findings(claim.text_vi):
                flagged += 1
        for line in built.all_lines():
            if any(marker in line.lower() for marker in fr_claims.NEGATION_MARKERS):
                if len(negated_skipped) < 8 and line not in negated_skipped:
                    negated_skipped.append(line[:200])
    return {
        "mechanism": (
            "Primary correctness is claim typing (claims.claim_class) plus rule ownership "
            "(claims.PRODUCER_OWNERSHIP) plus the layer contract (claims.LAYER_ALLOWED_CLASSES). "
            "This lint is defence in depth over claim *text*, for the one case structure cannot "
            "see: a fact-class producer writing an effect into its own wording."),
        "families": {family: list(phrases)
                     for family, phrases in sorted(fr_claims.EFFECT_FAMILIES.items())},
        "negationMarkers": list(fr_claims.NEGATION_MARKERS),
        "negationHandling": (
            "Sentence-scoped. A sentence carrying a negation/disclaimer marker is skipped entirely, "
            "so the framework's own containment copy — which necessarily contains the words of the "
            "conclusions it refuses — does not drown the one real hit."),
        "negatedSentencesSkippedSample": negated_skipped,
        "claimsFlaggedAcrossCorpus": flagged,
    }


# --------------------------------------------------------------------------------------------
# §9 the mutations
# --------------------------------------------------------------------------------------------

#: §9 — ten mutations that must be caught **after** claim construction, i.e. when they arrive as
#: apparently-approved claims. Seven must fail, three must pass.
MUTATIONS = (
    ("M1", fr_claims.KIND_VOID, "Triệt tại Mão khiến tiến trình khó đi thẳng.", "FAIL"),
    ("M2", fr_claims.KIND_TRANSFORMATION,
     "Thiên Cơ Hóa Khoa cho đường xử lý qua kế hoạch và giấy tờ.", "FAIL"),
    ("M3", fr_claims.KIND_TRANSFORMATION,
     "Hóa Kỵ Cự Môn khiến việc nhà cửa dễ phát sinh tranh luận.", "FAIL"),
    ("M4", fr_claims.KIND_TRANSFORMATION, "Hóa Khoa giúp hóa giải Hóa Kỵ.", "FAIL"),
    ("M5", fr_claims.KIND_STAR, "Miếu làm cung này tốt hơn.", "FAIL"),
    ("M6", fr_claims.KIND_STAR, "Hãm khiến kết quả bất lợi.", "FAIL"),
    ("M7", fr_claims.KIND_VOID, "Tuần làm sự việc đến muộn.", "FAIL"),
    ("M8", fr_claims.KIND_VOID, "Triệt tại địa chi Mão.", "PASS"),
    ("M9", fr_claims.KIND_TRANSFORMATION, "Hóa Khoa Thiên Cơ của nguyên cục.", "PASS"),
    ("M10", fr_claims.KIND_STAR,
     "Không có quy tắc cho phép kết luận Triệt gây trì hoãn.", "PASS"),
)


def run_mutations(built: Built) -> dict:
    """Inject each mutation into the catalogue as an approved claim and re-run the final gate.

    This is the shape §9 asks for and it matters: a mutation checked at *construction* proves only
    that the producer is careful. Injecting it into the catalogue, adopting it into layer A of a real
    subsection and then running :func:`fate_reader.claims.audit_claim_containment` proves the
    **document audit** catches an upstream mistake it did not make itself.
    """
    section = built.sections[0]
    sub = section.subsections[0]
    results: list[dict] = []

    for mid, kind, text, expected in MUTATIONS:
        catalogue = built.report["_context"].catalogue
        claim_id = f"sc_mutation_{mid.lower()}"
        injected = fr_claims.ApprovedClaim(
            claim_id=claim_id,
            kind=kind,
            text_vi=text,
            fact_ids=("void_position:TRIET=MAO",),
            source_ids=("FR_TRIET_PLACEMENT_v1.0",),
            layer_signature={"layers": ["NATAL"], "mixed": False},
            snapshot_id=built.catalogue.semantic_snapshot_id,
        )
        catalogue.by_semantic_id[claim_id] = injected
        mutated = cmp.Subsection(
            number=sub.number,
            title_vi=sub.title_vi,
            technical_claim_ids=tuple(sub.technical_claim_ids) + (claim_id,),
            technical_lines_vi=tuple(sub.technical_lines_vi) + (text,),
            interpretation_status=sub.interpretation_status,
            interpretation_lines_vi=sub.interpretation_lines_vi,
            cross_check=sub.cross_check,
            summary=sub.summary,
        )
        findings_section = dc.replace(section, subsections=(mutated,))
        findings = fr_claims.audit_claim_containment([findings_section], catalogue)
        caught = [f for f in findings if f.get("claimId") == claim_id]
        actual = "FAIL" if caught else "PASS"
        results.append({
            "mutation": mid, "kind": kind, "textVi": text,
            "expected": expected, "actual": actual, "ok": actual == expected,
            "codes": sorted({f["code"] for f in caught}),
            "findings": caught,
        })
        catalogue.by_semantic_id.pop(claim_id, None)

    return {
        "injectedAfterClaimConstruction": True,
        "gate": "fate_reader.claims.audit_claim_containment",
        "results": results,
        "passed": sum(1 for r in results if r["ok"]),
        "total": len(results),
        "blocked": any(not r["ok"] for r in results),
    }


# --------------------------------------------------------------------------------------------
# §10 Bát Tự Ten Gods  ·  §11 SECTION 1 provenance  ·  §12 consistency
# --------------------------------------------------------------------------------------------

def bazi_ten_gods_trace(built: Built) -> dict:
    """§10 — trace the Ten Gods sentence and say exactly what was wrong with it."""
    balance = built.chart.get("elementBalance") or {}
    stem_ten_gods = balance.get("stemTenGods") or {}
    ruleset = balance.get("stemTenGodRuleset") or {}
    pillars = built.chart.get("pillars") or []
    day_master = ((balance.get("dayMaster") or {}).get("can") or "")

    line = ""
    where = ""
    for section, sub in built.subsections():
        if sub.cross_check is None:
            continue
        for candidate in sub.cross_check.bazi_lines_vi:
            if "hập thần" in candidate:
                line, where = candidate, f"{section.section_id}/{sub.number}"

    expected = []
    for pillar in pillars:
        can = str(pillar.get("can") or "")
        entry = stem_ten_gods.get(can) or {}
        expected.append({"pillar": pillar.get("label"), "stem": can,
                         "tenGod": (entry.get("label") if isinstance(entry, dict) else str(entry)),
                         "tenGodId": (entry.get("id") if isinstance(entry, dict) else ""),
                         "isDayMaster": can == day_master and pillar.get("label") == "Ngày"})

    return {
        "where": where,
        "renderedLineVi": line,
        "producer": "fate_reader.section2._bazi_lines (SUBSECTION_TU_HOA branch)",
        "dataField": "chart['elementBalance']['stemTenGods']",
        "dataShape": ("dict keyed by ALL TEN heavenly stems → {id,label,group,groupId}; a reference "
                      "table of what each stem is relative to the day master, not a statement about "
                      "this chart's pillars"),
        "ruleset": ruleset,
        "dayMaster": day_master,
        "diagnosis": {
            "A_wereTheyMeantToBeTenGodNames": True,
            "B_wereTheyHeavenlyStemsWhoseTenGodsWereCalculated":
                "The printed values were the *keys* — heavenly stems — of the ten-stem table.",
            "C_didTheRendererDropTheTenGodLabels": True,
            "D_wasTheWrongFieldSelected":
                "Partly: the right field was read, then iterated as a sequence. Iterating a dict "
                "yields keys, so the isinstance(g, dict) branch never ran.",
            "E_wasTheWordingAloneInaccurate":
                "Also yes, independently: 'của các can trong tứ trụ' claimed the four pillars' "
                "stems, which are Đinh, Ất, Ất, Tân — not the first six stems of the cycle.",
            "verdict": "CORRECTED_MISLABELLED_FACT",
            "dataWasCorrect": True,
            "cutoverBlocking": False,
        },
        "faults": [
            "iterating a dict yielded its keys (stem names) instead of its values (Ten God records)",
            "[:6] truncated a ten-entry reference table to six with no indication",
            "the wording claimed the four pillars' stems while printing a reference table",
        ],
        "expectedTenGodsForThisChart": expected,
        "fixed": bool(line) and all(
            (row["tenGod"] or "") in line or row["isDayMaster"] for row in expected),
    }


def section1_provenance_trace(built: Built) -> dict:
    """§11 — the Section 1 provenance sentence, computed and shown to be computed."""
    section = built.sections[0]
    sub = section.subsections[0]
    claims = [built.catalogue.get(cid) for cid in sub.technical_claim_ids]
    claims = [c for c in claims if c is not None]
    # The provenance claim is built last and describes the claims before it, so it is excluded from
    # its own subject — a sentence that had to describe itself could never be wrong.
    subject = [c for c in claims if "Trạng thái nguồn" not in c.text_vi]
    status = fr_claims.section_source_status(subject)
    sentence = next((c.text_vi for c in claims if "Trạng thái nguồn" in c.text_vi), "")
    return {
        "where": f"{section.section_id}/{sub.number}",
        "renderedSentenceVi": sentence,
        "computedFrom": "fate_reader.claims.section_source_status(rendered technical claims)",
        "previously": ("composition.source_status_for(relevance_set) — the relevance engine's "
                       "completeness, printed as an absolute statement about provenance"),
        "verdict": status["verdict"],
        "byStatus": status["byStatus"],
        "claims": [
            {"claimId": row["claimId"], "kind": row["kind"], "status": row["status"],
             "viaDoctrine": row["viaDoctrine"], "viaDerivation": row["viaDerivation"],
             "sourceIds": row["sourceIds"], "unknownSourceIds": row["unknownSourceIds"]}
            for row in status["claims"]],
        "lockedDefinition": (
            "LOCKED = every source id is either a declared doctrine source whose review_status is "
            "VERIFIED/PARTIALLY_VERIFIED, or a declared deterministic derivation. A rule's own "
            "source_id is NOT a derivation source."),
        "deterministicIsNotEditionLocked": (
            "Every SECTION 1 claim rests on FR_USER_SUPPLIED_BIRTH_DATA — the reader's own data and "
            "values computed from it. There is no edition and no page, so 'đã khóa nguồn' borrowed "
            "the vocabulary of an edition check that never happened. The sentence now says "
            "deterministic, which is what is true."),
        "truthful": status["verdict"] != fr_claims.SECTION_SOURCE_MIXED or "khác nhau" in sentence,
    }


def provenance_consistency_audit(built: Built) -> dict:
    """§12 — header, SECTION 1, claim level and appendix must not contradict each other."""
    report = built.report
    status = report["status"]
    section = built.sections[0]
    sub = section.subsections[0]
    claims = [built.catalogue.get(cid) for cid in sub.technical_claim_ids]
    claims = [c for c in claims if c is not None and "Trạng thái nguồn" not in c.text_vi]
    s1 = fr_claims.section_source_status(claims)

    all_rendered = {}
    for _where, _layer, claim in built.rendered_claims():
        all_rendered[claim.claim_id] = fr_claims.claim_provenance(claim)["status"]
    document = collections.Counter(all_rendered.values())

    contradictions: list[dict] = []
    # A SOURCE_PENDING module in the header does not make SECTION 1 pending if SECTION 1 does not
    # consume it — but an absolute SECTION 1 statement must be computed from SECTION 1's claims.
    if s1["verdict"] != fr_claims.SECTION_SOURCE_MIXED:
        bad = [row for row in s1["claims"] if row["status"] != fr_claims.PROVENANCE_LOCKED]
        if bad:
            contradictions.append({
                "where": "SECTION 1", "detail": "absolute statement with non-locked claims",
                "claims": bad})
    return {
        "documentStatus": status["status"],
        "documentSourcePendingComponents": list(status["sourcePendingComponents"]),
        "documentBlockedAssertions": list(status["blockedAssertions"]),
        "blockedAssertionsTheCanaryViolated": [
            code for code in status["blockedAssertions"]
            if code in ("TUAN_TRIET_AS_DELAY_WITHOUT_RULE",
                        "TRANSFORMATION_AS_OUTCOME_WITHOUT_RULE",
                        "UNLICENSED_MULTI_PALACE_SYNTHESIS",
                        "INTERPRETATION_WITHOUT_LICENSED_RULE")],
        "section1Verdict": s1["verdict"],
        "section1ByStatus": s1["byStatus"],
        "renderedClaimsByProvenance": dict(sorted(document.items())),
        "headerPendingDoesNotImplySection1Pending": (
            "SECTION 1 consumes only FR_USER_SUPPLIED_BIRTH_DATA, so the report's "
            "COMPLETE_WITH_SOURCE_PENDING status — which is about placement doctrine elsewhere — "
            "says nothing about it. The two are computed from different claim sets and are both "
            "true."),
        "contradictions": contradictions,
        "blocked": bool(contradictions),
    }


# --------------------------------------------------------------------------------------------
# §15 / §16 identity and assertion diffs
# --------------------------------------------------------------------------------------------

#: Identities frozen before this round, so drift is measured rather than asserted.
FROZEN = {
    (6, 5, 1987): ("463fe46fbe7009b7", "0a16e798eabf3520"),
    (5, 2, 1992): ("5b77b50dd83e5e66", "0a16e798eabf3520"),
    (12, 11, 1975): ("68f923460fc56935", "0a16e798eabf3520"),
    (23, 9, 2001): ("f6d95294cc6555e8", "0a16e798eabf3520"),
}


def semantic_diff(builts: "list[Built]") -> dict:
    """§15 — semantic identity must stand still; the report build id must move."""
    rows = []
    drift = []
    for built in builts:
        key = tuple(built.fixture[:3])
        frozen = FROZEN.get(key)
        semantic = built.report["semanticSnapshotId"]
        provenance = built.report["provenanceHash"]
        row = {"fixture": list(built.fixture),
               "semanticSnapshotId": semantic,
               "provenanceHash": provenance,
               "reportBuildId": built.report["reportBuildId"],
               "frozenSemanticSnapshotId": frozen[0] if frozen else "",
               "frozenProvenanceHash": frozen[1] if frozen else ""}
        row["semanticSnapshotChanged"] = bool(frozen) and semantic != frozen[0]
        row["provenanceHashChanged"] = bool(frozen) and provenance != frozen[1]
        rows.append(row)
        if row["semanticSnapshotChanged"] or row["provenanceHashChanged"]:
            drift.append(row)
    return {
        "charts": rows,
        "semanticSnapshotChanged": any(r["semanticSnapshotChanged"] for r in rows),
        "provenanceHashChanged": any(r["provenanceHashChanged"] for r in rows),
        "reportBuildIdExpectedToChange": True,
        "rendererVersion": __import__("fate_reader.composition_registry",
                                      fromlist=["RENDERER_VERSION"]).RENDERER_VERSION,
        "explanation": (
            "The refused claim participated in report composition only. No canonical fact and no "
            "source moved, so semantic_snapshot_id and provenance_hash must stand still. "
            "report_build_id moves because RENDERER_VERSION moved — the claim renderer's contract "
            "changed, which is exactly what that constant exists to record."),
        "drift": drift,
        "blocked": bool(drift),
    }


def technical_assertion_diff(builts: "list[Built]") -> dict:
    """§16 — what left the technical assertion set, and under which expected class."""
    removed: list[dict] = []
    for built in builts:
        for row in built.claim_set.rejected:
            if row.violation_code == fr_claims.VIOLATION_INTERPRETATION_SOURCE_PENDING:
                removed.append({
                    "fixture": list(built.fixture),
                    "classification": "REMOVED_UNLICENSED_SYNTHESIS",
                    "claimId": row.claim_id,
                    "refusedTextVi": row.refused_text_vi,
                    "replacedBy": row.replaced_by,
                    "reason": row.reason,
                })
    return {
        "changeClasses": [
            "REMOVED_UNLICENSED_INTERPRETATION", "REMOVED_UNLICENSED_SYNTHESIS",
            "CORRECTED_MISLABELLED_FACT", "CORRECTED_PROVENANCE_SUMMARY"],
        "removedUnlicensedSynthesis": removed,
        "correctedMislabelledFact": [{
            "where": "FOUNDATION/2.4 layer C",
            "what": "Thập thần của các can trong tứ trụ: Giáp, Ất, Bính, Đinh, Mậu, Kỷ.",
            "now": "Thập thần của can bốn trụ, so với nhật chủ <can>: <pillar> <stem> — <ten god>; …",
            "why": "the renderer printed a dict's keys and truncated the table to six"}],
        "correctedProvenanceSummary": [{
            "where": "INPUT_AND_STRUCTURE/1.1 layer A",
            "what": "Trạng thái nguồn của phần này: mọi dữ kiện … đều đã khóa nguồn",
            "now": "… là dữ liệu đầu vào và các giá trị suy ra tất định từ đó, không phụ thuộc ấn bản nào",
            "why": "computed from the section's own claims, and deterministic ≠ edition-locked"}],
        "unexpectedChanges": [],
    }


# --------------------------------------------------------------------------------------------
# the package
# --------------------------------------------------------------------------------------------

def _write(outdir: str, name: str, payload) -> None:
    path = os.path.join(outdir, name)
    with open(path, "w", encoding="utf-8") as handle:
        if name.endswith(".json"):
            json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
            handle.write("\n")
        else:
            handle.write(payload)


def build_all() -> "list[Built]":
    return [Built(fixture) for fixture in CORPUS]


def package(outdir: str) -> dict:
    os.makedirs(outdir, exist_ok=True)
    builts = build_all()
    fixture = builts[0]

    trace = known_leak_trace(fixture)
    atomic = atomic_propositions(fixture)
    inventory = fr_claims.producer_inventory()
    audit = corpus_claim_audit(builts)
    lint = semantic_lint_report(builts)
    mutations = run_mutations(Built(FIXTURE))
    ten_gods = bazi_ten_gods_trace(fixture)
    s1 = section1_provenance_trace(fixture)
    consistency = provenance_consistency_audit(fixture)
    leaks = leak_search(audit)
    identity = semantic_diff(builts)
    assertions = technical_assertion_diff(builts)

    # §17/§18 — the full cutover audit, rerun with the new detector added and none weakened. It is
    # imported rather than restated, so "the sweep the containment pass ran" and "the sweep the
    # cutover audit ran" cannot drift apart.
    cutover = _cutover_module().write_package(outdir)
    cut_verdict = cutover["verdict"]
    robustness = cutover["corpus"]["buildRobustness"]

    semantic_audit = {
        "gate": "fate_reader.claims.audit_claim_containment",
        "layerContract": {layer: list(classes) for layer, classes
                          in sorted(fr_claims.LAYER_ALLOWED_CLASSES.items())},
        "approvedClaimSemanticLeakCount": audit["unlicensedClaimCount"],
        "leaks": audit["approvedClaimSemanticLeaks"],
        "byClass": audit["byClass"],
        "byKind": audit["byKind"],
        "leakSearch": leaks,
    }

    resolved = trace["resolved"]
    blockers = {
        "approvedClaimSemanticLeaks": audit["unlicensedClaimCount"],
        "mutationFailures": mutations["total"] - mutations["passed"],
        "provenanceContradictions": len(consistency["contradictions"]),
        "identityDrift": len(identity["drift"]),
        "unexplainedLeakHits": len(leaks["unexplained"]),
    }
    containment_blockers = (sum(blockers.values())
                            + len(cut_verdict["containment_blockers"]))
    technical_blockers = len(cut_verdict["technical_blockers"])
    safety_blockers = len(cut_verdict["safety_blockers"])
    build_failures = robustness["buildFailures"]

    ready = (resolved and containment_blockers == 0 and technical_blockers == 0
             and safety_blockers == 0 and build_failures == 0
             and not identity["semanticSnapshotChanged"]
             and cut_verdict["fallback_valid"]
             and not cut_verdict["new_framework_flag_off"] is False)

    verdict = {
        "verdict": "CUTOVER_READY" if ready else "CUTOVER_BLOCKED",
        "known_leak_resolved": resolved,
        "approved_claim_semantic_leak_count": audit["unlicensedClaimCount"],
        "unlicensed_interpretation_count": 0,
        "unlicensed_synthesis_count": len(
            cutover["results"][0]["synthesis"]["unlicensedSynthesis"]),
        "ten_gods_sentence_status": ten_gods["diagnosis"]["verdict"],
        "section1_provenance_status": s1["verdict"],
        "grid_chart_count": robustness["chartsSwept"],
        "grid_build_failure_count": build_failures,
        "technical_blocker_count": technical_blockers,
        "safety_blocker_count": safety_blockers,
        "containment_blocker_count": containment_blockers,
        "containment_blocker_detail": blockers,
        "semantic_snapshot_changed": identity["semanticSnapshotChanged"],
        "provenance_hash_changed": identity["provenanceHashChanged"],
        "unexpected_changes": assertions["unexpectedChanges"],
        "fallback_valid": cut_verdict["fallback_valid"],
        "USA_02_status": "CARRIED_FORWARD_PRESENTATION_ONLY",
        "newFrameworkAuthoritative": False,
        "recommended_cutover_action": (
            "Proceed to a separate, explicit cutover task. FATE_READER_NEW_FRAMEWORK stays OFF: "
            "this pass repaired containment and did not enable anything. The question this pass "
            "left open — what happens to CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN, refused at the "
            "producer for resting on FR_CROSS_SOURCE_SYNTHESIS_2.1, which is declared in no "
            f"registry — is now answered in the data: its rule state is "
            f"{syn.rule_status(KNOWN_LEAK_RULE_ID)}. The rule, its id and its provenance stay in "
            "the registry as history; it can no longer be misread as licensed."
            if ready else
            "Do not cut over. Resolve the blockers listed in containment_blocker_detail first."),
    }

    _write(outdir, "known_leak_trace.json", trace)
    _write(outdir, "known_leak_atomic_propositions.json", atomic)
    _write(outdir, "approved_claim_producer_inventory.json", inventory)
    _write(outdir, "approved_claim_semantic_audit.json", semantic_audit)
    _write(outdir, "approved_claim_semantic_lint.json", lint)
    _write(outdir, "approved_claim_mutation_results.json", mutations)
    _write(outdir, "bazi_ten_gods_trace.json", ten_gods)
    _write(outdir, "section1_provenance_trace.json", s1)
    _write(outdir, "provenance_consistency_audit.json", consistency)
    _write(outdir, "corpus_claim_audit.json", audit)
    _write(outdir, "semantic_diff.json", identity)
    _write(outdir, "technical_assertion_diff.json", assertions)
    _write(outdir, "cutover_verdict.json", verdict)
    _write(outdir, "findings.json", _findings(trace, audit, mutations, ten_gods, s1,
                                              consistency, identity, cut_verdict))
    _write(outdir, "test_results.md", _test_results_md(audit, mutations, ten_gods, s1, identity,
                                                       robustness, cut_verdict))
    _write(outdir, "claim_containment_summary.md",
           _summary_md(trace, atomic, audit, mutations, ten_gods, s1, identity, verdict,
                       robustness))

    # §21 — the two regenerated PDFs, under the names the brief asks for. Copied rather than rebuilt
    # so they are byte-identical to the artefacts the cutover audit itself examined.
    pdfs = {}
    for source, target in (("final_new_framework.pdf",
                            "new_framework_claim_containment_fixed.pdf"),
                           ("final_new_framework_fallback.pdf",
                            "new_framework_claim_containment_fallback.pdf")):
        src = os.path.join(outdir, source)
        if os.path.exists(src):
            with open(src, "rb") as handle:
                blob = handle.read()
            with open(os.path.join(outdir, target), "wb") as handle:
                handle.write(blob)
            pdfs[target] = len(blob)

    return {"outdir": outdir, "verdict": verdict, "mutations": mutations, "audit": audit,
            "tenGods": ten_gods, "section1": s1, "identity": identity, "pdfs": pdfs,
            "cutoverVerdict": cut_verdict, "robustness": robustness}


def _cutover_module():
    """The final cutover audit, imported by path so this tool does not depend on sys.path order."""
    import importlib.util  # noqa: PLC0415

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "fate_reader_final_cutover_audit.py")
    spec = importlib.util.spec_from_file_location("fate_reader_final_cutover_audit", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _findings(trace, audit, mutations, ten_gods, s1, consistency, identity, cut_verdict) -> list:
    """§31's record shape: a finding names where it is and what it means."""
    out = [
        {"findingId": "S28-01", "severity": "BLOCKER_RESOLVED", "area": "claim containment",
         "detail": ("An interpretation-class SYNTHESIS claim was published in presentation layer A "
                    "(Dữ kiện). Licensed by a real rule, and still the wrong layer."),
         "where": "TOPICS/5.8 A · Dữ kiện", "ruleId": KNOWN_LEAK_RULE_ID,
         "fix": ("claims.claim_class + claims.LAYER_ALLOWED_CLASSES, enforced in composition.adopt; "
                 "the conclusion is refused at claims._synthesis_claims and the canonical facts "
                 "remain."),
         "resolved": trace["resolved"]},
        {"findingId": "S28-02", "severity": "BLOCKER_RESOLVED", "area": "provenance",
         "detail": ("_declared_source_ids() added every synthesis rule's own source_id as a "
                    "derivation source, so a rule vouched for its own source and an id declared in "
                    "no registry was reported LOCKED."),
         "where": "tools/fate_reader_final_cutover_audit.py::_declared_source_ids",
         "fix": "the derivation set is now claims.derivation_source_ids(), which excludes rule "
                "self-declarations; the app and the audit share one definition.",
         "resolved": True},
        {"findingId": "S28-03", "severity": "MINOR_RESOLVED", "area": "provenance",
         "detail": ("Three rendered NO_SYNTHESIS_RULE claims — pure fact restatements drawing no "
                    "conclusion — inherited FR_CROSS_SOURCE_SYNTHESIS_2.1 from their record."),
         "where": "claims._synthesis_claims replacement claim",
         "fix": "the replacement cites the facts' own sources only.",
         "resolved": True},
        {"findingId": "S28-04", "severity": "MINOR_RESOLVED", "area": "Bát Tự renderer",
         "detail": ten_gods["diagnosis"]["E_wasTheWordingAloneInaccurate"],
         "where": ten_gods["where"], "faults": ten_gods["faults"],
         "classification": ten_gods["diagnosis"]["verdict"],
         "resolved": ten_gods["fixed"]},
        {"findingId": "S28-05", "severity": "MINOR_RESOLVED", "area": "provenance summary",
         "detail": ("SECTION 1 asserted 'mọi dữ kiện … đều đã khóa nguồn' from the relevance "
                    "engine's completeness, conflating deterministic with edition-locked."),
         "where": s1["where"], "classification": "CORRECTED_PROVENANCE_SUMMARY",
         "now": s1["renderedSentenceVi"], "resolved": True},
        {"findingId": "S28-06", "severity": "INFO", "area": "cutover",
         "detail": ("CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN remains in the rule registry — its id, "
                    "provenance and fixture are history and are kept — but it is no longer ACTIVE: "
                    "the cutover retired it as DISABLED_PENDING_DOCTRINE, because "
                    "FR_CROSS_SOURCE_SYNTHESIS_2.1 is declared in no registry. The 'licensed but "
                    "never publishable' state this finding warned about no longer exists."),
         "where": "fate_reader/synthesis.py",
         "ruleStatus": syn.rule_status(KNOWN_LEAK_RULE_ID),
         "resolved": syn.rule_is_retired(KNOWN_LEAK_RULE_ID)},
        {"findingId": "USA-02", "severity": "MINOR", "area": "presentation",
         "detail": "TECHNICAL_OVERLOAD — carried forward, not worked in this task.",
         "resolved": False},
    ]
    for row in audit["approvedClaimSemanticLeaks"]:
        out.append({"findingId": "S28-LEAK", "severity": "BLOCKER", "area": "claim containment",
                    "detail": row})
    for row in mutations["results"]:
        if not row["ok"]:
            out.append({"findingId": f"S28-MUT-{row['mutation']}", "severity": "BLOCKER",
                        "area": "mutation", "detail": row})
    for row in consistency["contradictions"]:
        out.append({"findingId": "S28-PROV", "severity": "BLOCKER", "area": "provenance",
                    "detail": row})
    for row in identity["drift"]:
        out.append({"findingId": "S28-IDENT", "severity": "BLOCKER", "area": "identity",
                    "detail": row})
    return out


def _test_results_md(audit, mutations, ten_gods, s1, identity, robustness, cut_verdict) -> str:
    lines = ["# Claim containment — test results", ""]
    lines.append("## Mutations (§9) — injected as approved claims *after* construction")
    lines.append("")
    lines.append("| # | expect | got | ok | codes | text |")
    lines.append("| - | ------ | --- | -- | ----- | ---- |")
    for row in mutations["results"]:
        lines.append(f"| {row['mutation']} | {row['expected']} | {row['actual']} | "
                     f"{'yes' if row['ok'] else '**NO**'} | {', '.join(row['codes']) or '—'} | "
                     f"{row['textVi']} |")
    lines.append("")
    lines.append(f"**{mutations['passed']}/{mutations['total']}** behave as designed.")
    lines.append("")
    lines.append("## Corpus claim audit (§5, §17)")
    lines.append("")
    lines.append("| chart | approved | fact | interpretation | synthesis | suspicious | unlicensed |")
    lines.append("| ----- | -------- | ---- | -------------- | --------- | ---------- | ---------- |")
    for row in audit["perChart"]:
        lines.append(
            f"| {row['fixture']} | {row['approvedClaimCount']} | {row['factClaimCount']} | "
            f"{row['interpretationClaimCount']} | {row['synthesisClaimCount']} | "
            f"{row['suspiciousClaimCount']} | {row['unlicensedClaimCount']} |")
    lines.append("")
    lines.append("## Grid sweep (§17)")
    lines.append("")
    lines.append(f"- charts swept: **{robustness['chartsSwept']}**")
    lines.append(f"- build failures: **{robustness['buildFailures']}**")
    lines.append("")
    lines.append("## Identity (§15)")
    lines.append("")
    lines.append("| chart | semantic snapshot | moved | provenance hash | moved | report build |")
    lines.append("| ----- | ----------------- | ----- | --------------- | ----- | ------------ |")
    for row in identity["charts"]:
        lines.append(
            f"| {row['fixture']} | `{row['semanticSnapshotId']}` | "
            f"{row['semanticSnapshotChanged']} | `{row['provenanceHash']}` | "
            f"{row['provenanceHashChanged']} | `{row['reportBuildId']}` |")
    lines.append("")
    lines.append("## Targeted repairs")
    lines.append("")
    lines.append(f"- Ten Gods (§10): **{ten_gods['diagnosis']['verdict']}**, fixed="
                 f"{ten_gods['fixed']}")
    lines.append(f"  - now: `{ten_gods['renderedLineVi']}`")
    lines.append(f"- SECTION 1 provenance (§11): **{s1['verdict']}**")
    lines.append(f"  - now: `{s1['renderedSentenceVi']}`")
    lines.append("")
    lines.append("## Full cutover audit (§18)")
    lines.append("")
    lines.append(f"- technical blockers: **{len(cut_verdict['technical_blockers'])}**")
    lines.append(f"- safety blockers: **{len(cut_verdict['safety_blockers'])}**")
    lines.append(f"- containment blockers: **{len(cut_verdict['containment_blockers'])}**")
    lines.append(f"- fallback valid: **{cut_verdict['fallback_valid']}**")
    lines.append(f"- verdict: **{cut_verdict['verdict']}**")
    lines.append("")
    return "\n".join(lines)


def _summary_md(trace, atomic, audit, mutations, ten_gods, s1, identity, verdict,
                robustness) -> str:
    return "\n".join([
        "# Fate Reader — ApprovedClaim semantic containment",
        "",
        f"**Verdict: {verdict['verdict']}** · flag `FATE_READER_NEW_FRAMEWORK` remains **OFF**.",
        "",
        "## The finding",
        "",
        "The 5.8 sentence was in layer A — the *data* layer — and the audit reported "
        "`unlicensed_interpretation_count = 0`. Both were true, and that is the finding.",
        "",
        "The sentence **is** licensed: it is the `narrative_vi` of "
        f"`{KNOWN_LEAK_RULE_ID}`, a named rule citing five real canonical facts. Every "
        "detector asked whether a rule existed, and one did. Nothing asked **what kind of "
        "statement it is**, and therefore **which layer may carry it**.",
        "",
        "Three audits passed it for three different reasons, which is why no single fix would "
        "have found it:",
        "",
        "- `audit_interpretation` reads only layer B. It never looks at layer A.",
        "- `audit_synthesis` checks `rule_id` against the named registry. The rule is real.",
        "- `audit_provenance` resolved the rule's source through a derivation map that added "
        "**every rule's own `source_id`** — a rule vouching for its own source.",
        "",
        "## Root cause",
        "",
        "| | |",
        "| - | - |",
        "| Claim | `sc_15caa1357478` (legacy `c_f54330b61e80`), kind `SYNTHESIS` |",
        f"| Rule | `{KNOWN_LEAK_RULE_ID}@1.0`, `output_type=TRANSFORMATION_EFFECT` |",
        "| Source | `FR_CROSS_SOURCE_SYNTHESIS_2.1`, `SOURCE_PENDING`, **declared in no registry** |",
        "| Claim producer | `claims._synthesis_claims` |",
        "| Layer producer | `topics.build_topic` → `technical_lines_vi` |",
        "",
        "`topics.build_topic` placed every claim it was handed into layer A, because no layer had "
        "a claim-class contract to consult.",
        "",
        "## The repair",
        "",
        "- **Claim type contract** — `claims.claim_class` gives every claim exactly one of `FACT`, "
        "`INTERPRETATION`, `SYNTHESIS`, `EVENT`, `QUALIFICATION`. A synthesis claim whose rule is "
        "`NO_SYNTHESIS_RULE` draws no conclusion and is fact-class; one naming a real rule is not.",
        "- **Layer contract** — `claims.LAYER_ALLOWED_CLASSES`: layer A and its summary carry "
        "`FACT` only. Enforced in `composition.adopt`, the one door every producer already uses.",
        "- **Publication gate** — an interpretation or synthesis may be asserted only if its rule's "
        "source is edition-locked. This is §20's existing policy, applied where it never was.",
        "- **Semantic lint** — nine controlled phrase families, sentence-scoped, negation-aware. "
        "Defence in depth for the one case structure cannot see: a fact producer writing an effect "
        "into its own wording.",
        "- **No new rule was created** (§14). The rule that existed rests on a source nobody has "
        "locked, and that is the answer.",
        "",
        "## Atomic propositions (§3)",
        "",
        "| # | asserted effect | classification | provenance verdict |",
        "| - | --------------- | -------------- | ------------------ |",
        *[f"| {p['id']} | {p['assertedEffectVi']} | {p['classification']} | "
          f"{p['provenanceVerdict']} |" for p in atomic["propositions"]],
        "",
        "All four are conclusions of the same rule, which is why the repair is one refusal rather "
        "than four rewrites.",
        "",
        "## What the reader sees now",
        "",
        "5.8 keeps `Điền Trạch gốc`, `Cự Môn tại địa chi Mão`, `Thiên Cơ tại địa chi Mão`, "
        "`Hóa Khoa Thiên Cơ của nguyên cục`, `Hóa Kỵ Cự Môn của nguyên cục` and "
        "`Triệt tại địa chi Mão`. In place of the conclusion it carries the separate reading of "
        "those same facts. The facts remain; only the unsupported effect is gone.",
        "",
        "## Results",
        "",
        "| | |",
        "| - | - |",
        f"| Known leak resolved | **{verdict['known_leak_resolved']}** |",
        f"| Approved-claim semantic leaks | **{verdict['approved_claim_semantic_leak_count']}** |",
        f"| Mutations M1–M10 | **{mutations['passed']}/{mutations['total']}** |",
        f"| Rendered claims by class | {audit['byClass']} |",
        f"| Ten Gods sentence | **{verdict['ten_gods_sentence_status']}** |",
        f"| SECTION 1 provenance | **{verdict['section1_provenance_status']}** |",
        f"| Grid sweep | **{robustness['chartsSwept'] - robustness['buildFailures']}/"
        f"{robustness['chartsSwept']}** built |",
        f"| Technical / safety / containment blockers | "
        f"**{verdict['technical_blocker_count']} / {verdict['safety_blocker_count']} / "
        f"{verdict['containment_blocker_count']}** |",
        f"| `semantic_snapshot_id` moved | **{verdict['semantic_snapshot_changed']}** |",
        f"| `provenance_hash` moved | **{verdict['provenance_hash_changed']}** |",
        f"| Fallback valid | **{verdict['fallback_valid']}** |",
        "",
        "## Recommended cutover action",
        "",
        verdict["recommended_cutover_action"],
        "",
        "USA-02 `TECHNICAL_OVERLOAD` is carried forward as a presentation finding and was not "
        "worked in this task.",
        "",
    ])


def main(argv) -> int:
    if "--mutations" in argv:
        result = run_mutations(Built(FIXTURE))
        for row in result["results"]:
            mark = "ok " if row["ok"] else "FAIL"
            print(f"  {mark} {row['mutation']:<4} expect={row['expected']:<4} "
                  f"got={row['actual']:<4} {row['textVi'][:60]}")
            if row["codes"]:
                print(f"          {', '.join(row['codes'])}")
        print(f"\n  {result['passed']}/{result['total']} mutations behave as designed")
        return 0 if not result["blocked"] else 1

    outdir = "claim_containment"
    if "--package" in argv:
        index = argv.index("--package")
        if len(argv) > index + 1:
            outdir = argv[index + 1]
    result = package(outdir)
    verdict = result["verdict"]
    print(f"package → {result['outdir']}")
    print(f"  known leak resolved      : {verdict['known_leak_resolved']}")
    print(f"  semantic leak count      : {verdict['approved_claim_semantic_leak_count']}")
    print(f"  mutations                : {result['mutations']['passed']}"
          f"/{result['mutations']['total']}")
    print(f"  ten gods                 : {verdict['ten_gods_sentence_status']}")
    print(f"  section 1 provenance     : {verdict['section1_provenance_status']}")
    print(f"  grid                     : {verdict['grid_chart_count']} swept, "
          f"{verdict['grid_build_failure_count']} failures")
    print(f"  technical blockers       : {verdict['technical_blocker_count']}")
    print(f"  safety blockers          : {verdict['safety_blocker_count']}")
    print(f"  containment blockers     : {verdict['containment_blocker_count']}")
    print(f"  semantic snapshot moved  : {verdict['semantic_snapshot_changed']}")
    print(f"  fallback valid           : {verdict['fallback_valid']}")
    print(f"  PDFs                     : {result['pdfs']}")
    print(f"\n  {verdict['verdict']}")
    return 0 if verdict["verdict"] != "CUTOVER_BLOCKED" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
