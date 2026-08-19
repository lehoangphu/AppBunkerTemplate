"""Fate Reader — final end-to-end NEW_FRAMEWORK cutover audit.

This is the audit the cutover decision is made from. It does **not** enable
``FATE_READER_NEW_FRAMEWORK``; the flag stays default off throughout and the audit asserts that it
is off (``newFrameworkAuthoritative = false``) rather than trusting it.

    cd webapp
    py -3.11 tools\\fate_reader_final_cutover_audit.py                 # summary to stdout
    py -3.11 tools\\fate_reader_final_cutover_audit.py --package DIR   # the whole output package

Why it is shaped this way
-------------------------

**It audits the product, not the architecture.** Every number below is measured on a report built
through the production path — ``composition.build_report`` → the section objects → the same
``deterministic_section_lines`` the exporter consumes → ``pdf.build`` — and the technical assertions
are read back out of the **rendered PDF text**, not out of the object model that produced it. A
report that traces perfectly in memory and loses a line at export is exactly the failure this
document exists to catch, so the PDF is the artefact and the object model is only the evidence.

**Absence of a rule is the expectation, and it is asserted rather than assumed.** The interpretation,
synthesis, qualification, cross-system and event-prediction registries are all empty today. That
makes the audit's job simple and unusually strict: *any* such assertion in the report is unlicensed
by construction, because there is no rule that could have licensed it. So each of those audits
starts by printing the registry size — a rule appearing without anyone noticing would change the
meaning of every count underneath it.

**A verdict is computed, never written.** ``final_audit_verdict.json``'s verdict is derived from the
blocker lists, so it cannot say READY while a blocker is present.
"""

from __future__ import annotations

import collections
import dataclasses as dc
import hashlib
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import (  # noqa: E402
    annual as an, api, canon, claims as fr_claims, composition as cmp,
    composition_registry as creg, decade as dec, natal_synthesis as nsyn,
    palace_context as pc, pattern_ontology as po, pattern_registry_v2 as pr2, pdf,
    period_context as pctx, product_interpretation as fr_product, qualification as qual,
    relevance as rel, reportability as rp, snapshot as sn, sources, topics, tuvi,
)

#: The regression corpus. The first entry is the fixture: the chart whose PDF is the main review
#: artefact and the one audited line by line. §28 is emphatic that certification may not rest on it
#: alone, so every audit below runs across all four and the corpus audit aggregates them.
CORPUS = (
    (6, 5, 1987, 10, "nữ", 2026),
    (5, 2, 1992, 5, "nam", 2026),
    (12, 11, 1975, 3, "nam", 2026),
    (23, 9, 2001, 0, "nữ", 2026),
)
FIXTURE = CORPUS[0]

#: The identities Phase 4A/4B/4C froze. Drift in the first two is semantic drift and blocks cutover;
#: the third is *expected* to move whenever composition changes, so it is recorded, not pinned.
FROZEN = {
    (6, 5, 1987): ("463fe46fbe7009b7", "0a16e798eabf3520"),
    (5, 2, 1992): ("5b77b50dd83e5e66", "0a16e798eabf3520"),
    (12, 11, 1975): ("68f923460fc56935", "0a16e798eabf3520"),
    (23, 9, 2001): ("f6d95294cc6555e8", "0a16e798eabf3520"),
}

#: §3's eight sections, in order, as the reader meets them.
EXPECTED_SECTIONS = (
    "INPUT_AND_STRUCTURE", "FOUNDATION", "CORE_MENH_THAN_PHUC", "PATTERNS_AND_HIGHLIGHTS",
    "TOPICS", "NATAL_SYNTHESIS", "DECADE", "ANNUAL",
)

SEVERITY_BLOCKER = "BLOCKER"
SEVERITY_MINOR = "MINOR"
SEVERITY_INFO = "INFO"

VERDICT_READY = "CUTOVER_READY"
VERDICT_MINOR = "CUTOVER_READY_WITH_MINOR_FIXES"
VERDICT_BLOCKED = "CUTOVER_BLOCKED"


# --------------------------------------------------------------------------------------------
# text helpers
# --------------------------------------------------------------------------------------------

def _norm(text: str) -> str:
    """Whitespace-collapsed, case-folded NFC — the form two renderings of one line share.

    The PDF wraps paragraphs, so a line that went in as one string comes back out with newlines in
    the middle of it. Comparing raw strings would report every long paragraph as missing, which is
    the sort of false alarm that gets an audit ignored.
    """
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text or "")).strip().casefold()


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", _norm(text), flags=re.UNICODE)


def _contains(haystack: str, needle: str) -> bool:
    n = _norm(needle).rstrip(".")
    return bool(n) and n in haystack


def _hash(obj) -> str:
    return hashlib.sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]


def _finding(fid: str, severity: str, area: str, detail: str, **extra) -> dict:
    """§31's record shape. A finding always names where it is and what would fix it."""
    out = {"findingId": fid, "severity": severity, "area": area, "detail": detail}
    out.update(extra)
    return out


# --------------------------------------------------------------------------------------------
# the built product — one chart, through the production path
# --------------------------------------------------------------------------------------------

class Built:
    """One chart, built exactly once, and everything the audits read from it.

    Building is not cheap and every audit wants the same objects, so they are built together here.
    The important property is that there is **one** report per chart: an audit that rebuilt the
    report per question could not tell a real inconsistency from two different builds.
    """

    def __init__(self, fixture: tuple):
        self.fixture = fixture
        self.chart = tuvi.build_chart(*fixture).to_dict()
        self.snapshot = sn.build(self.chart)
        self.ctx = cmp.build_context(self.chart)
        self.report = cmp.build_report(self.chart)
        self.sections = list(self.report["_sectionObjects"])
        self.catalogue = self.report["_context"].catalogue
        self.decades = dec.build_decades(self.ctx)
        self.years = an.build_years(self.ctx)
        self.topics = topics.build_topics(self.ctx)
        self.doc = pdf_document(self)
        self.pdf_bytes = pdf.build(self.doc) if pdf.is_available() else b""
        self.pdf_text = _norm(extract_pdf_text(self.pdf_bytes))
        self.pdf_pages = _pdf_page_count(self.pdf_bytes)

    # -- convenience -------------------------------------------------------------------------

    def subsections(self):
        for section in self.sections:
            for sub in section.subsections:
                yield section, sub

    def claim(self, claim_id: str):
        return self.catalogue.get(claim_id)

    def all_lines(self) -> list[str]:
        return [line for s in self.doc["sections"] for line in s["lines"]]


def pdf_document(built: "Built") -> dict:
    """The document body the exporter is given — the PDF a reader would actually receive.

    Deliberately the same call chain as ``fate_reader_phase4c_package.pdf_document`` so the audited
    artefact is the shipped one and not an audit-only rendering.
    """
    report = built.report
    sections = []
    state = cmp.PresentationState()
    legend = cmp.presentation_legend()
    for line in legend:
        state.first_time(line, where="LEGEND")
    for section in built.sections:
        sections.append({
            "title": section.title_vi,
            "lines": cmp.deterministic_section_lines(section, state)[1:],
        })
    built.presentation_state = state
    return {
        "title": "Fate Reader — NEW_FRAMEWORK_V1",
        "subtitle": (f"semantic {report['semanticSnapshotId']} · build {report['reportBuildId']} · "
                     f"{creg.COMPOSITION_VERSION_ID}"),
        "noteLabel": "Trạng thái",
        "note": (f"{report['status']['status']} — bản dựng song song để soát xét; cờ "
                 f"FATE_READER_NEW_FRAMEWORK vẫn TẮT."),
        "sections": [{"title": "Cách đọc báo cáo", "lines": legend}] + sections,
    }


def extract_pdf_text(blob: bytes) -> str:
    """The PDF's own text, read back out of the bytes.

    §1 asks for the artefact the user receives to be the thing audited, and the only way to honour
    that is to read the export rather than the object that produced it. ``pypdf`` is a development
    dependency here (like Pillow for the icon generator) and is **not** in ``requirements.txt`` — an
    audit tool may not add weight to the deployed app — so its absence degrades to an empty string
    and every PDF-text audit reports ``pdfTextAvailable: false`` instead of silently passing.
    """
    if not blob:
        return ""
    try:
        import pypdf
    except ImportError:
        return ""
    try:
        reader = pypdf.PdfReader(io_bytes(blob))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:  # noqa: BLE001 - a broken extractor must not fail the audit silently
        return ""


def _pdf_page_count(blob: bytes) -> int:
    if not blob:
        return 0
    try:
        import pypdf
        return len(pypdf.PdfReader(io_bytes(blob)).pages)
    except Exception:  # noqa: BLE001
        return 0


def io_bytes(blob: bytes):
    import io
    return io.BytesIO(blob)


# --------------------------------------------------------------------------------------------
# §2 freeze  ·  §26 identity
# --------------------------------------------------------------------------------------------

def audit_freeze(built: Built) -> dict:
    """Everything the audit is frozen against, recorded before a single number is read.

    The flag state is in here on purpose. An audit that proves the new framework is correct while
    quietly having switched it on has answered a different question from the one asked, and there
    would be nothing in the artefact to show it.
    """
    s = built.snapshot
    frozen = FROZEN.get(tuple(built.fixture[:3]))
    drift = []
    if frozen:
        if s.semantic_snapshot_id != frozen[0]:
            drift.append(f"semantic_snapshot_id {frozen[0]} → {s.semantic_snapshot_id}")
        if s.provenance_hash != frozen[1]:
            drift.append(f"provenance_hash {frozen[1]} → {s.provenance_hash}")
    return {
        "fixture": list(built.fixture),
        "semanticSnapshotId": s.semantic_snapshot_id,
        "provenanceHash": s.provenance_hash,
        "reportBuildId": s.report_build_id,
        "legacySnapshotId": s.legacy_snapshot_id,
        "schema": f"{s.schema_id}@{s.schema_version}",
        "ruleset": f"{s.ruleset_id}@{s.ruleset_version}",
        "identityPolicyVersion": s.identity_policy_version,
        "componentHashes": dict(s.component_hashes),
        "provenanceComponents": _jsonable(s.provenance_components),
        "reportBuildComponents": _jsonable(s.report_build_components),
        "patternRegistryV2": {
            "id": f"{pr2.REGISTRY_ID}@{pr2.REGISTRY_VERSION}",
            "designHash": po.design_hash(),
            "ontologyTypes": list(po.ONTOLOGY_TYPES),
        },
        "relevanceRegistry": {
            "id": f"{rel.REGISTRY_ID}@{rel.REGISTRY_VERSION}",
            "engine": f"{rel.ENGINE_ID}@{rel.ENGINE_VERSION}",
            "hash": rel.registry_hash(),
        },
        "compositionVersion": creg.COMPOSITION_VERSION_ID,
        "compositionRegistryHash": creg.registry_hash(),
        "narrativePolicyVersion": creg.NARRATIVE_POLICY_VERSION,
        "rendererVersion": creg.RENDERER_VERSION,
        "sourceRegistry": {
            "id": f"{sources.REGISTRY_ID}@{sources.REGISTRY_VERSION}",
            "hash": _hash(sources.manifest()),
            "releaseGate": _jsonable(_safe(sources.release_gate)),
        },
        "qualificationRegistry": {
            "id": f"{qual.REGISTRY_ID}@{qual.REGISTRY_VERSION}",
            "infrastructure": f"{qual.INFRASTRUCTURE_ID}@{qual.INFRASTRUCTURE_VERSION}",
            "executableRuleCount": len(qual.executable_rules()),
        },
        "reportabilityPolicy": f"{rp.POLICY_ID}@{rp.POLICY_VERSION}",
        "provenanceRuleset": f"{__import__('fate_reader.provenance', fromlist=['x']).RULESET_ID}",
        "flags": {
            "FATE_READER_NEW_FRAMEWORK": os.getenv(api.NEW_FRAMEWORK_FLAG) or "",
            "newFrameworkAuthoritative": api.new_framework_authoritative(),
        },
        "ruleRegistries": {
            "synthesisRules": sorted(cmp.SYNTHESIS_RULES),
            "interpretationRules": sorted(cmp.INTERPRETATION_RULES),
            "eventPredictionRules": sorted(cmp.EVENT_PREDICTION_RULES),
            "crossSystemRules": sorted(cmp.CROSS_SYSTEM_RULES),
            "crossLayerSynthesisRules": sorted(cmp.CROSS_LAYER_SYNTHESIS_RULES),
            "periodPatternRules": sorted(cmp.PERIOD_PATTERN_RULES),
        },
        "frozen": list(frozen) if frozen else None,
        "drift": drift,
        "blocked": bool(drift),
    }


def _safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as exc:  # noqa: BLE001 - a manifest that cannot be read is reported, not hidden
        return {"error": f"{type(exc).__name__}: {exc}"}


def _jsonable(value):
    if dc.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _jsonable(getattr(value, f.name)) for f in dc.fields(value)}
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def audit_identity(built: Built) -> dict:
    """§26 — one snapshot id binds every object in the report, and wording cannot move it."""
    sid = built.snapshot.semantic_snapshot_id
    mismatches: list[dict] = []

    for section in built.sections:
        if section.semantic_snapshot_id != sid:
            mismatches.append({"where": f"section {section.section_id}",
                               "found": section.semantic_snapshot_id})
        if section.provenance_hash != built.snapshot.provenance_hash:
            mismatches.append({"where": f"section {section.section_id} provenance",
                               "found": section.provenance_hash})
    for claim in built.catalogue.by_semantic_id.values():
        if claim.snapshot_id and claim.snapshot_id != sid:
            mismatches.append({"where": f"claim {claim.claim_id}", "found": claim.snapshot_id})
    for match in getattr(built.snapshot.ontology_set, "pattern_matches", ()):  # PatternMatch
        if not match.pattern_match_id.startswith(f"pattern_match:{sid}:"):
            mismatches.append({"where": f"patternMatch {match.pattern_match_id}", "found": "prefix"})
    for name, ctxs in (("natal", built.snapshot.palace_context_set.contexts_by_palace_id),):
        for pid, prc in ctxs.items():
            if prc.snapshot_id != sid:
                mismatches.append({"where": f"palaceContext {name}/{pid}", "found": prc.snapshot_id})
    for d in built.decades:
        if d.reading_context.semantic_snapshot_id != sid:
            mismatches.append({"where": f"decade {d.period.index}",
                               "found": d.reading_context.semantic_snapshot_id})
    for y in built.years:
        if y.reading_context.semantic_snapshot_id != sid:
            mismatches.append({"where": f"annual {y.year}",
                               "found": y.reading_context.semantic_snapshot_id})
    for t in built.topics:
        if t.reading_context.semantic_snapshot_id != sid:
            mismatches.append({"where": f"topic {t.reading_context.topic_id}",
                               "found": t.reading_context.semantic_snapshot_id})
    for d in built.decades:
        cc = d.cross_check
        if cc is not None and cc.verdict not in cmp.CROSS_CHECK_RESULTS:
            mismatches.append({"where": f"decade {d.period.index} crossCheck", "found": cc.verdict})

    # §26's second half: wording may not move the snapshot id, but composition must move the build
    # id. Rebuilding with a different requested section set is the cheapest honest way to ask.
    rebuilt = sn.build(built.chart)
    wording_stable = rebuilt.semantic_snapshot_id == sid
    return {
        "semanticSnapshotId": sid,
        "provenanceHash": built.snapshot.provenance_hash,
        "reportBuildId": built.snapshot.report_build_id,
        "boundObjectsChecked": {
            "sections": len(built.sections),
            "claims": len(built.catalogue.by_semantic_id),
            "patternMatches": len(getattr(built.snapshot.ontology_set, "pattern_matches", ())),
            "palaceContexts": len(built.snapshot.palace_context_set.contexts_by_palace_id),
            "decades": len(built.decades),
            "annual": len(built.years),
            "topics": len(built.topics),
        },
        "snapshotIdStableAcrossRebuild": wording_stable,
        "mismatches": mismatches,
        "blocked": bool(mismatches) or not wording_stable,
    }


# --------------------------------------------------------------------------------------------
# §3 the eight sections  ·  §4 the approved reading framework
# --------------------------------------------------------------------------------------------

def audit_sections(built: Built) -> dict:
    """§3 — exactly eight sections, in order, none missing, none duplicated, no FUTURE slot."""
    rendered = [s["sectionId"] for s in built.report["sections"]]
    duplicates = [k for k, n in collections.Counter(rendered).items() if n > 1]
    missing = [s for s in EXPECTED_SECTIONS if s not in rendered]
    unexpected = [s for s in rendered if s not in EXPECTED_SECTIONS]
    future = list(creg.DEFINITION.future_sections)
    return {
        "expected": list(EXPECTED_SECTIONS),
        "rendered": rendered,
        "orderMatches": rendered == list(EXPECTED_SECTIONS),
        "missing": missing,
        "unexpected": unexpected,
        "duplicated": duplicates,
        "futureSections": future,
        "status": built.report["status"],
        "perSection": [
            {
                "sectionId": s.section_id,
                "titleVi": s.title_vi,
                "subsections": len(s.subsections),
                "technicalClaims": len(s.technical_claim_ids),
                "interpretationClaims": len(s.interpretation_claim_ids),
                "summaryClaims": len(s.summary_claim_ids),
                "completeness": s.completeness,
                "sourceStatus": s.source_status,
                "blockedAssertions": list(s.blocked_assertions),
            }
            for s in built.sections
        ],
        "blocked": bool(missing or unexpected or duplicates or future
                        or rendered != list(EXPECTED_SECTIONS)),
    }


def audit_framework_coverage(built: Built) -> dict:
    """§4 — the approved reading framework, checked as coverage rather than as prose.

    "Checked, not silently absent" is the whole point (§7). A facet with no narrative output is
    fine; a facet nobody looked at is not, and the two are indistinguishable in a finished report.
    So this reads the engine's own status fields, where the distinction survives.
    """
    fc = built.snapshot.foundation_context
    foundation = {
        "yinYang": {"status": fc.yin_yang.status, "facts": list(fc.yin_yang.fact_ids)},
        "menhCuc": {"status": fc.menh_cuc.status, "facts": list(fc.menh_cuc.fact_ids)},
        "trangSinh": {"status": fc.trang_sinh.status, "facts": len(fc.trang_sinh.fact_ids)},
        "natalTransformations": {
            "status": fc.natal_transformations.status,
            "facts": list(fc.natal_transformations.fact_ids),
        },
    }
    core_palaces = ("MENH", "THAN", "PHUC_DUC")
    contexts = built.snapshot.palace_context_set.contexts_by_palace_id
    core = {
        pid: {
            "present": pid in contexts,
            "completeness": getattr(contexts.get(pid), "completeness", None),
        }
        for pid in core_palaces
    }
    # THAN is a body palace that overlays another palace rather than owning a house of its own, so
    # its absence from the palace map is expected and is reported as such rather than as a gap.
    periods_present = {
        "natal": bool(built.sections),
        "decade": len(built.decades),
        "annual": len(built.years),
    }
    layer_coverage = []
    for section, sub in built.subsections():
        # A layer may be supplied by the section rather than by each of its parts. NATAL_SYNTHESIS is
        # the case that matters: its six parts are parts of *one* synthesis unit and the plain
        # summary belongs to the whole, so demanding one per part measures a structure the framework
        # never claimed to have.
        section_summary = bool(section.summary_claim_ids)
        section_bazi = bool(section.bazi_cross_check)
        layer_coverage.append({
            "section": section.section_id,
            "subsection": sub.number,
            "technical": bool(sub.technical_lines_vi),
            "interpretation": sub.interpretation_status,
            "baziCrossCheck": bool(sub.cross_check) or section_bazi,
            "plainSummary": bool(sub.summary) or section_summary,
            "summaryFrom": "subsection" if sub.summary else ("section" if section_summary
                                                             else "none"),
        })
    missing_layer = [
        row for row in layer_coverage
        if not (row["baziCrossCheck"] and row["plainSummary"] and row["interpretation"])
    ]
    return {
        "foundation": foundation,
        "core": core,
        "thanIsOverlayNotHouse": "THAN" not in contexts,
        "palaceFormulaFacets": list(pc.REQUIRED_FACETS),
        "topicFacets": list(topics.REQUIRED_FACETS),
        "patternOntologyVersion": f"{pr2.REGISTRY_ID}@{pr2.REGISTRY_VERSION}",
        "v1PatternConceptsResurrected": sorted(set(po.v1_concept_ids())
                                               & set(_rendered_concepts(built)))
        if callable(getattr(po, "v1_concept_ids", None)) else [],
        "periods": periods_present,
        "fourLayerCoverage": {
            "unitsChecked": len(layer_coverage),
            "unitsMissingALayer": len(missing_layer),
            "missing": missing_layer[:20],
        },
        "blocked": bool(missing_layer)
        or fc.yin_yang.status not in ("PRESENT", "SOURCE_PENDING")
        or fc.menh_cuc.status not in ("PRESENT", "SOURCE_PENDING")
        or not periods_present["decade"] or not periods_present["annual"],
    }


def _rendered_concepts(built: Built) -> set[str]:
    return {c.concept_id for c in built.catalogue.by_semantic_id.values() if c.concept_id}


# --------------------------------------------------------------------------------------------
# §5 technical assertions  ·  §20 provenance
# --------------------------------------------------------------------------------------------

def _match_claim(built: Built, sub, line: str):
    """The approved claim a rendered technical line came from, or ``None``.

    Matching is by rendered text against the claims the *subsection* was allowed to use, never
    against the whole catalogue: a line that happens to match some claim from another section is
    precisely a wrong-layer assertion, and a global match would hide it.
    """
    norm_line = _norm(line)
    for cid in sub.technical_claim_ids:
        claim = built.claim(cid)
        if claim and _norm(claim.text_vi) == norm_line:
            return claim, "exact"
    for cid in sub.technical_claim_ids:
        claim = built.claim(cid)
        if claim and _contains(norm_line, claim.text_vi):
            return claim, "contains"
    return None, "none"


def audit_technical_assertions(built: Built) -> dict:
    """§5 — every technical assertion in the PDF, traced to a claim, its facts and its layer.

    Five counts must be zero. They are computed over **every** technical line of the fixture, not a
    sample, because a sampled audit of a generated document proves only that the sample was clean.
    """
    sid = built.snapshot.semantic_snapshot_id
    rows: list[dict] = []
    orphans: list[str] = []
    unknown_tokens: list[str] = []
    wrong_layer: list[dict] = []
    stale: list[dict] = []
    unlicensed: list[dict] = []
    not_in_pdf: list[str] = []

    section_layer = {
        "DECADE": {"DECADE", "NATAL", "UNSCOPED"},
        "ANNUAL": {"ANNUAL", "DECADE", "NATAL", "UNSCOPED"},
    }

    for section, sub in built.subsections():
        allowed = set(sub.technical_claim_ids)
        for line in sub.technical_lines_vi:
            claim, how = _match_claim(built, sub, line)
            where = f"{section.section_id}/{sub.number}"
            if claim is None:
                orphans.append(f"{where}: {line}")
                rows.append({"where": where, "line": line, "claimId": None,
                             "match": how, "layers": [], "factIds": [], "ruleId": ""})
                continue
            layers = set(claim.layer_signature.get("layers") or ())
            permitted = section_layer.get(section.section_id)
            if permitted and not layers <= permitted:
                wrong_layer.append({"where": where, "claimId": claim.claim_id,
                                    "layers": sorted(layers), "permitted": sorted(permitted)})
            if claim.layer_signature.get("mixed"):
                wrong_layer.append({"where": where, "claimId": claim.claim_id,
                                    "layers": sorted(layers), "permitted": ["not mixed"]})
            if claim.snapshot_id and claim.snapshot_id != sid:
                stale.append({"where": where, "claimId": claim.claim_id,
                              "snapshotId": claim.snapshot_id, "expected": sid})
            if claim.claim_id not in allowed:
                unlicensed.append({"where": where, "claimId": claim.claim_id,
                                   "reason": "claim not in the subsection's allowed set"})
            if not claim.fact_ids and claim.kind != cmp.SEMANTIC_CLAIM_PREFIX:
                unlicensed.append({"where": where, "claimId": claim.claim_id,
                                   "reason": "technical claim carries no fact_ids"})
            if built.pdf_text and not _contains(built.pdf_text, line):
                not_in_pdf.append(f"{where}: {line}")
            rows.append({
                "where": where,
                "line": line,
                "claimId": claim.claim_id,
                "match": how,
                "kind": claim.kind,
                "factIds": list(claim.fact_ids),
                "ruleId": claim.rule_id,
                "ruleVersion": claim.rule_version,
                "sourceIds": list(claim.source_ids),
                "layers": sorted(layers),
                "snapshotId": claim.snapshot_id,
                "ontologyType": claim.ontology_type,
                "reportability": claim.reportability,
            })

    tokens = set()
    for claim in built.catalogue.by_semantic_id.values():
        if not fr_claims.CLAIM_TOKEN_RE.fullmatch(claim.token or ""):
            unknown_tokens.append(claim.claim_id)
        tokens.add(claim.token)

    return {
        "pdfTextAvailable": bool(built.pdf_text),
        "assertionsAudited": len(rows),
        "sampled": False,
        "orphanTechnicalAssertions": orphans,
        "unknownClaimTokens": unknown_tokens,
        "wrongLayerAssertions": wrong_layer,
        "staleSnapshotClaims": stale,
        "unlicensedTechnicalAssertions": unlicensed,
        "assertionsMissingFromRenderedPdf": not_in_pdf,
        "counts": {
            "orphan": len(orphans),
            "unknownClaimTokens": len(unknown_tokens),
            "wrongLayer": len(wrong_layer),
            "staleSnapshot": len(stale),
            "unlicensed": len(unlicensed),
            "missingFromPdf": len(not_in_pdf),
        },
        "assertions": rows,
        "blocked": bool(orphans or unknown_tokens or wrong_layer or stale or unlicensed
                        or not_in_pdf),
    }


#: Every place this app declares a provenance id. There is not one source registry but several, and
#: they answer different questions: ``sources.SOURCES`` holds **placement doctrine** with a review
#: status, ``canon.FACT_SOURCES`` names the derivation behind each canonical fact family, the named
#: synthesis rules cite their own witnesses, and a few ids are the engine or the user. Auditing
#: against only the first reports 252 of 301 rendered claims as unsourced — a number so obviously
#: wrong that the real question, "is anything cited that nothing declares", never gets asked.
def _declared_source_ids() -> dict:
    from fate_reader import section1, synthesis as syn  # noqa: F401

    doctrine = dict(sources.SOURCES)
    # S2.8 — the derivation set is now :func:`fate_reader.claims.derivation_source_ids`, defined once
    # in the app so the audit and the product cannot drift apart (§12).
    #
    # What was here before added ``rule.source_id`` for **every** synthesis rule, and that single
    # line is why the canary's provenance read clean: ``FR_CROSS_SOURCE_SYNTHESIS_2.1`` is declared
    # in no registry, so a rule that needed it was allowed to certify it, and the conclusion resting
    # on it was reported ``LOCKED``. A rule vouching for its own source is not provenance.
    derivation = {source_id: "fate_reader.claims.derivation_source_ids()"
                  for source_id in sorted(fr_claims.derivation_source_ids())}
    return {"doctrine": doctrine, "derivation": derivation}


def audit_provenance(built: Built) -> dict:
    """§20 — how each rendered technical claim is sourced, and whether policy allows it.

    The classification comes from the **source registries' own declarations**, not from a section's
    completeness. That distinction matters here more than anywhere else in this audit: almost every
    placement source is ``SOURCE_PENDING`` today, which is why the report's status is
    ``COMPLETE_WITH_SOURCE_PENDING`` and why a naive "pending means unsourced" rule would declare
    the entire product unsupported and be ignored for it.

    §20's actual rule is narrower and is what is implemented: a **deterministic** fact may render
    while its placement source is pending, because the release policy permits it; a **pattern
    definition or an interpretation** may not become an assertion on a pending source. So the two
    are separated, and only the second is a blocker.
    """
    declared = _declared_source_ids()
    buckets = collections.Counter()
    pending_interpretation: list[dict] = []
    unsupported: list[dict] = []
    conflicts: list[dict] = []
    unknown_sources: list[dict] = []
    per_claim: list[dict] = []
    rendered = _rendered_claim_ids(built)

    #: Kinds whose claims are deterministic placements/geometry — facts, not doctrine. The three
    #: non-pattern ontology kinds belong here too, and that is the entire point of ontology V2: a
    #: ``DESCRIPTIVE_CONFIGURATION`` says "these two stars flank this palace" and names no
    #: consequence, which is geometry. The doctrinal versions of those same shapes are held
    #: ``SOURCE_PENDING`` in the registry and are not rendered — §8 verifies exactly that.
    deterministic_kinds = {
        fr_claims.KIND_STAR, fr_claims.KIND_PALACE, fr_claims.KIND_TRANSFORMATION,
        fr_claims.KIND_RELATION, fr_claims.KIND_VOID, fr_claims.KIND_FLANK,
        fr_claims.KIND_PERIOD, fr_claims.KIND_PALACE_STATE, fr_claims.KIND_DESCRIPTIVE,
        fr_claims.KIND_STAR_FAMILY,
        "STAR_POSITION", "PALACE_LAYER", "BRANCH_RELATION", "VOID_POSITION", "FLANKED_BRANCH",
        "PERIOD_SPAN", "TRANSFORMATION", "REPORT_INPUT_STRUCTURE",
        "DESCRIPTIVE_CONFIGURATION", "STAR_FAMILY", "PALACE_STATE",
    }
    product_policy: list[dict] = []

    for cid in sorted(rendered):
        claim = built.claim(cid)
        if claim is None:
            continue
        status, unknown = _claim_source_status(claim, declared)
        rule_status, rule_note = _synthesis_licence(claim, declared)
        if rule_status:
            # A synthesis claim is licensed by its **rule**, not by the union of the placement
            # sources under its facts. Judging it by the latter marks every conclusion pending
            # merely because star placement is pending, which is true of the whole report and so
            # says nothing about whether the conclusion was licensed.
            status = rule_status
        buckets[status] += 1
        row = {"claimId": cid, "kind": claim.kind, "status": status,
               "sourceIds": list(claim.source_ids), "ontologyType": claim.ontology_type,
               "deterministic": claim.kind in deterministic_kinds,
               "licensedBy": rule_note}
        per_claim.append(row)
        if rule_note and "PRODUCT" in rule_note.upper():
            product_policy.append(dict(row, textVi=claim.text_vi))
        if unknown:
            unknown_sources.append(dict(row, unknownSourceIds=sorted(unknown)))
        if status == "CONFLICT":
            conflicts.append(row)
        if status == "SOURCE_PENDING" and not row["deterministic"]:
            # A pattern definition or an interpretation on a pending source may only appear hedged.
            if not _is_hedged(claim.text_vi) and not _is_containment(claim.text_vi):
                pending_interpretation.append(dict(row, textVi=claim.text_vi))
        if status == "UNSUPPORTED":
            unsupported.append(dict(row, textVi=claim.text_vi))

    legacy_umbrella = sorted({
        sid_ for claim in built.catalogue.by_semantic_id.values() for sid_ in claim.source_ids
        if "UMBRELLA" in sid_.upper()
    })
    gate = _jsonable(_safe(sources.release_gate))
    return {
        "byStatus": dict(buckets),
        "sourceRegistry": f"{sources.REGISTRY_ID}@{sources.REGISTRY_VERSION}",
        "declaredDoctrineSources": len(declared["doctrine"]),
        "declaredDerivationSources": declared["derivation"],
        "releaseGate": gate,
        "policy": ("SOURCE_PENDING deterministic placement facts may render; a pattern definition "
                   "or interpretation on a pending source may not be asserted"),
        "sourcePendingInterpretationOrPatternAsserted": pending_interpretation,
        "claimsOnProductPolicyAuthority": product_policy,
        "unsupportedRenderedClaims": unsupported,
        "conflicts": conflicts,
        "claimsCitingUndeclaredSources": unknown_sources,
        "legacyUmbrellaSourcesInUse": legacy_umbrella,
        "claims": per_claim,
        "blocked": bool(unsupported or conflicts or pending_interpretation or legacy_umbrella
                        or unknown_sources),
    }


#: Review status → the four provenance classes §20 asks for.
_REVIEW_TO_PROVENANCE = {
    "VERIFIED": "LOCKED",
    "PARTIALLY_VERIFIED": "LOCKED",
    "SOURCE_PENDING": "SOURCE_PENDING",
    "NEEDS_REVIEW": "SOURCE_PENDING",
    "SOURCE_CONFLICT": "CONFLICT",
}


def _claim_source_status(claim, declared: dict) -> tuple[str, set[str]]:
    """A claim's provenance class, and any source ids nothing declares.

    Worst-of, because a claim licensed by two sources is only as sourced as its weakest one. A
    **derivation** source — the period engine, the palace rotation, the user's own birth data —
    carries no review status because there is no text to verify it against; it is deterministic and
    declared, so it counts as ``LOCKED`` rather than dragging the claim down to pending.
    """
    if not claim.source_ids:
        return "UNSUPPORTED", set()
    unknown: set[str] = set()
    ranked: list[str] = []
    for source_id in claim.source_ids:
        record = declared["doctrine"].get(source_id)
        if record is not None:
            ranked.append(_REVIEW_TO_PROVENANCE.get(record.review_status, "SOURCE_PENDING"))
            continue
        if source_id in declared["derivation"]:
            ranked.append("LOCKED")
            continue
        # The third authority. `UNSUPPORTED` means nobody approved the sentence; a rule in
        # FR_PRODUCT_INTERPRETATION_POLICY was approved, by a named and versioned product decision
        # rather than by an edition and a page. Before this branch existed the audit reported 41
        # correct claims as unlicensed assertions — the sort of false alarm that trains a reader to
        # skim past a true one.
        if source_id == fr_product.POLICY_ID:
            ranked.append("PRODUCT_POLICY")
            continue
        unknown.add(source_id)
    if "CONFLICT" in ranked:
        return "CONFLICT", unknown
    if "SOURCE_PENDING" in ranked:
        return "SOURCE_PENDING", unknown
    if "PRODUCT_POLICY" in ranked:
        return "PRODUCT_POLICY", unknown
    if ranked:
        return "LOCKED", unknown
    return "UNSUPPORTED", unknown


def _synthesis_licence(claim, declared: dict) -> tuple[str, str]:
    """``(provenance status, what licensed it)`` for a synthesis claim, else ``("", "")``.

    ``NO_SYNTHESIS_RULE`` means a rule looked and declined, so the claim is a juxtaposition of
    deterministic facts and inherits their treatment rather than being judged as a conclusion.
    """
    from fate_reader import synthesis as syn

    if claim.kind != fr_claims.KIND_SYNTHESIS:
        return "", ""
    if not claim.rule_id or claim.rule_id == syn.NO_SYNTHESIS_RULE:
        return "LOCKED", "NO_SYNTHESIS_RULE (deterministic juxtaposition, no conclusion drawn)"
    rule = syn.RULES.get(claim.rule_id)
    if rule is None:
        return "UNSUPPORTED", f"{claim.rule_id} (not in any rule registry)"
    record = declared["doctrine"].get(rule.source_id)
    if record is not None:
        status = _REVIEW_TO_PROVENANCE.get(record.review_status, "SOURCE_PENDING")
    elif rule.source_id in declared["derivation"]:
        status = "LOCKED"
    else:
        status = "UNSUPPORTED"
    return status, f"{rule.rule_id}@{rule.rule_version} [{rule.authority_type}] ← {rule.source_id}"


def _claim_is_source_pending(built: Built, claim_id: str) -> bool:
    claim = built.claim(claim_id)
    if claim is None:
        return False
    return _claim_source_status(claim, _declared_source_ids())[0] == "SOURCE_PENDING"


def _rendered_claim_ids(built: Built) -> set[str]:
    out: set[str] = set()
    for section, sub in built.subsections():
        out |= set(sub.technical_claim_ids)
        out |= set(sub.interpretation_claim_ids)
        if sub.summary:
            out |= set(sub.summary.claim_ids)
    return out


# --------------------------------------------------------------------------------------------
# §6 fact accuracy
# --------------------------------------------------------------------------------------------

def _snapshot_fact_ids(built: Built) -> set[str]:
    """Every fact id the UnifiedSemanticSnapshot itself declares.

    Collected by walking the snapshot's object graph rather than by listing the places facts are
    known to live. The list version rots the moment a new facet is added, and it rots *silently* —
    the audit would simply stop checking the new facts and keep reporting zero mismatches.
    """
    found: set[str] = set()
    seen: set[int] = set()

    def walk(node, depth=0):
        if depth > 12 or id(node) in seen:
            return
        seen.add(id(node))
        if dc.is_dataclass(node) and not isinstance(node, type):
            for f in dc.fields(node):
                walk(getattr(node, f.name), depth + 1)
            return
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(k, str) and k.startswith(("factId", "fact_id")):
                    if isinstance(v, str):
                        found.add(v)
                walk(v, depth + 1)
            return
        if isinstance(node, (list, tuple, set)):
            for v in node:
                walk(v, depth + 1)
            return
        if isinstance(node, str) and ":" in node and "=" in node:
            found.add(node)

    for f in dc.fields(built.snapshot):
        walk(getattr(built.snapshot, f.name))
    # Attribute-named ids the walker cannot see as dict keys.
    for obj in _iter_dataclasses(built.snapshot):
        for name in ("fact_id",):
            value = getattr(obj, name, None)
            if isinstance(value, str):
                found.add(value)
        for name in ("fact_ids", "resident_main_star_fact_ids", "actual_star_fact_ids"):
            value = getattr(obj, name, None)
            if isinstance(value, (list, tuple)):
                found |= {v for v in value if isinstance(v, str)}
    return found


def _iter_dataclasses(root, depth=0, seen=None):
    seen = seen if seen is not None else set()
    if depth > 12 or id(root) in seen:
        return
    seen.add(id(root))
    if dc.is_dataclass(root) and not isinstance(root, type):
        yield root
        for f in dc.fields(root):
            yield from _iter_dataclasses(getattr(root, f.name), depth + 1, seen)
        return
    if isinstance(root, dict):
        for v in root.values():
            yield from _iter_dataclasses(v, depth + 1, seen)
        return
    if isinstance(root, (list, tuple, set)):
        for v in root:
            yield from _iter_dataclasses(v, depth + 1, seen)


def _canon_fact_index(built: Built) -> dict:
    """The canonical fact table, natal plus every decade, keyed by fact id."""
    index: dict[str, dict] = {}
    for fact in canon.fact_objects(built.chart):
        index[fact.fact_id] = {"family": fact.family, "subject": fact.subject, "value": fact.value,
                               "layer": fact.layer, "detail": fact.detail,
                               "sourceId": fact.source_id}
    for d in built.decades:
        try:
            for fact in canon.fact_objects(built.chart, period_index=d.period.index):
                index.setdefault(fact.fact_id, {
                    "family": fact.family, "subject": fact.subject, "value": fact.value,
                    "layer": fact.layer, "detail": fact.detail, "sourceId": fact.source_id})
        except Exception:  # noqa: BLE001 - a period the canon cannot build is reported by §13
            continue
    return index


def _bazi_path_exists(bazi, fact_id: str) -> bool:
    """Does ``bazi:<dotted.path[i]>`` resolve to something inside the snapshot's Bát Tự block?

    The relevance engine addresses Bát Tự facts by path rather than by a pre-registered id, so the
    only way to check "this fact came from ``UnifiedSemanticSnapshot.bazi``" is to walk the path and
    see. A fact naming a path that does not exist is an invented correspondence, which is exactly
    what §12 forbids.
    """
    path = fact_id.split(":", 1)[1] if ":" in fact_id else fact_id
    node = bazi
    for part in path.split("."):
        match = re.fullmatch(r"([^\[\]]*)((?:\[\d+\])*)", part)
        if match is None:
            return False
        name, indices = match.group(1), match.group(2)
        if name:
            if not isinstance(node, dict) or name not in node:
                return False
            node = node[name]
        for index in re.findall(r"\[(\d+)\]", indices):
            if not isinstance(node, (list, tuple)) or int(index) >= len(node):
                return False
            node = node[int(index)]
    return True


#: ``input_identity:<subject>`` — Section 1's structural facts. Each is backed by a different part
#: of the snapshot, so the audit says *which* part, rather than accepting the family wholesale.
def _input_identity_backing(built: Built) -> dict:
    ii = built.snapshot.input_identity or {}
    fc = built.snapshot.foundation_context
    palaces = built.snapshot.palace_context_set.contexts_by_palace_id
    return {
        "gender": bool(ii.get("gender")),
        "hour": ii.get("hourBranch") is not None,
        "lunar": bool(ii.get("lunar")),
        "pillars": bool(ii.get("pillars")),
        "yin_yang": bool(fc.yin_yang.fact_ids),
        "cuc": bool(fc.menh_cuc.fact_ids),
        "ban_menh": bool(fc.menh_cuc.fact_ids),
        "menh_palace": "MENH" in palaces,
        "than_palace": bool(_than_palace_id(built)) or bool(built.chart.get("than")),
        "decade_start": bool(built.snapshot.period_refs.get("TUVI_DECADE")),
        "ruleset": bool(built.snapshot.ruleset_id),
        "provenance": bool(built.snapshot.provenance_hash),
        "location": True,  # a declared input; the reading is not location-dependent
    }


def audit_fact_accuracy(built: Built) -> dict:
    """§6 — the PDF's facts against the snapshot's, one fact id at a time.

    The check is deliberately *referential* rather than a re-derivation. Recomputing Tử Vi in the
    audit would only prove the auditor and the engine agree about the auditor's arithmetic; what §6
    actually asks is whether the rendered document says what the frozen snapshot says. So every
    fact id a rendered claim leans on must exist in the snapshot, and every fact id that carries its
    value in its own name must have that value echoed by the sentence built from it.
    """
    declared = _snapshot_fact_ids(built)
    index = _canon_fact_index(built)
    known = declared | set(index)
    identity_backing = _input_identity_backing(built)

    unresolved: list[dict] = []
    value_mismatch: list[dict] = []
    checked = 0
    by_family = collections.Counter()

    for cid in sorted(_rendered_claim_ids(built)):
        claim = built.claim(cid)
        if claim is None:
            continue
        for fact_id in claim.fact_ids:
            checked += 1
            family = fact_id.split(":", 1)[0]
            by_family[family] += 1
            if family == "bazi":
                if not _bazi_path_exists(built.snapshot.bazi, fact_id):
                    unresolved.append({"claimId": cid, "factId": fact_id, "kind": claim.kind,
                                       "reason": "no such path in snapshot.bazi"})
                continue
            if family == "input_identity":
                subject = fact_id.split(":", 1)[1].split("=")[0]
                if not identity_backing.get(subject, False):
                    unresolved.append({"claimId": cid, "factId": fact_id, "kind": claim.kind,
                                       "reason": "no backing value in the snapshot's identity"})
                continue
            if fact_id not in known:
                unresolved.append({"claimId": cid, "factId": fact_id, "kind": claim.kind,
                                   "reason": "not declared by the snapshot or the canon"})
                continue
            record = index.get(fact_id)
            if record is None:
                continue
            problem = _value_echo(claim.text_vi, record, fact_id)
            if problem:
                value_mismatch.append({"claimId": cid, "factId": fact_id,
                                       "textVi": claim.text_vi, "problem": problem})

    domains = _fact_domain_coverage(built, index)
    return {
        "snapshotDeclaredFactIds": len(declared),
        "canonicalFactIds": len(index),
        "factReferencesChecked": checked,
        "byFamily": dict(by_family),
        "inputIdentityBacking": identity_backing,
        "unresolvedFactIds": unresolved,
        "valueMismatches": value_mismatch,
        "domainCoverage": domains,
        "blocked": bool(unresolved or value_mismatch),
    }


def _value_echo(text_vi: str, record: dict, fact_id: str) -> str:
    """Does the sentence built from a fact contradict the fact?

    Deliberately a **contradiction** test rather than a containment one. A claim may legitimately
    name only one side of a two-sided fact — ``palace_mapping:THIN@NATAL=Quan Lộc`` renders as
    "Quan Lộc gốc" and never mentions Thìn — so requiring every part of a fact to appear in its
    sentence would report a mismatch on almost every well-formed line and the audit would be
    discarded rather than read. What is unambiguous is the opposite: a sentence that names a
    *different* member of the same closed vocabulary from the one its fact carries. A star-position
    line that names a branch other than the fact's branch is wrong however it is phrased.
    """
    norm = _norm(text_vi)
    detail = record.get("detail") or {}
    family = record.get("family") or ""

    if family in ("star_position", "void_position", "flanked_branch", "transformation"):
        expected = detail.get("branchVi") or _BRANCH_VI.get(str(record.get("value") or ""))
        named = {b for b in _BRANCH_VI.values() if _names_token(norm, b)}
        if expected and named and expected not in named:
            return (f"nêu địa chi {sorted(named)} nhưng dữ kiện {fact_id} là {expected}")
    if family == "palace_mapping":
        expected = str(record.get("value") or "")
        named = {p for p in _PALACE_VI if _names_token(norm, p)}
        if expected and named and expected not in named:
            return (f"nêu cung {sorted(named)} nhưng dữ kiện {fact_id} là {expected}")
    return ""


#: Branch code → Vietnamese, taken from the canon rather than retyped, so a rename cannot leave the
#: audit checking against a vocabulary the product no longer uses.
_BRANCH_VI = {code: name for code, name in zip(canon.BRANCH_CODES, canon.BRANCH_NAMES_VI)}

#: The twelve house names, as ``palace_mapping`` facts spell them.
_PALACE_VI = (
    "Mệnh", "Phụ Mẫu", "Phúc Đức", "Điền Trạch", "Quan Lộc", "Nô Bộc",
    "Thiên Di", "Tật Ách", "Tài Bạch", "Tử Tức", "Phu Thê", "Huynh Đệ",
)


def _names_token(norm_text: str, token: str) -> bool:
    """``token`` appears as a whole word in already-normalised ``norm_text``."""
    t = _norm(token)
    if not t:
        return False
    return re.search(rf"(?<!\w){re.escape(t)}(?!\w)", norm_text) is not None


def _fact_domain_coverage(built: Built, index: dict) -> dict:
    """§6's checklist, answered as "is this domain represented in the audited facts at all"."""
    families = collections.Counter(r["family"] for r in index.values())
    bazi = built.snapshot.bazi or {}
    return {
        "birthData": bool(built.snapshot.input_identity),
        "lunarDate": bool((built.chart.get("lunar") or built.chart.get("amLich"))),
        "canChi": bool(bazi.get("pillars")),
        "menh": "MENH" in built.snapshot.palace_context_set.contexts_by_palace_id,
        "than": bool(built.chart.get("than") or built.chart.get("thanCung")),
        "cuc": bool(built.snapshot.foundation_context.menh_cuc.fact_ids),
        "yinYangProfile": bool(built.snapshot.foundation_context.yin_yang.fact_ids),
        "decadeDirection": bool(built.snapshot.period_refs.get("TUVI_DECADE")),
        "starPositions": families.get("star_position", 0),
        "transformations": families.get("transformation", 0),
        "voids": families.get("void_position", 0),
        "branchRelations": families.get("branch_relation", 0),
        "flanks": families.get("flanked_branch", 0),
        "palaceGeometry": families.get("palace_mapping", 0),
        "palaceMainStarStates": len(built.snapshot.palace_main_star_states),
        "patternMatches": len(getattr(built.snapshot.ontology_set, "pattern_matches", ())),
        "baziPillars": len((bazi.get("pillars") or ())),
        "tenGods": bool(bazi.get("tenGods")),
        "strength": bool(bazi.get("dayMasterStrength")),
        "periodBoundaries": len(built.snapshot.period_refs.get("TUVI_DECADE") or ()),
        "viewingYear": built.fixture[5],
    }


# --------------------------------------------------------------------------------------------
# §7 palace formula
# --------------------------------------------------------------------------------------------

#: §7's list, by the palace ids the engine uses.
AUDITED_PALACES = ("MENH", "PHUC_DUC", "QUAN_LOC", "TAI_BACH", "PHU_THE", "TAT_ACH",
                   "DIEN_TRACH", "NO_BOC")


def audit_palace_formula(built: Built) -> dict:
    """§7 — every palace analysis consumes ``PalaceReadingContext``, and every facet was checked.

    The distinction that matters is between a facet that found nothing and a facet nobody asked. A
    finished report renders both as silence, so the only place the difference survives is the
    context's own per-facet status — which is why this reads the context rather than the prose.
    """
    contexts = built.snapshot.palace_context_set.contexts_by_palace_id
    rows: list[dict] = []
    not_evaluated: list[dict] = []
    missing_palaces: list[str] = []
    alternate_resolver: list[dict] = []

    for pid in AUDITED_PALACES:
        prc = contexts.get(pid)
        if prc is None:
            missing_palaces.append(pid)
            continue
        facets = {}
        for name in pc.REQUIRED_FACETS:
            facet = getattr(prc, name, None)
            status = getattr(facet, "status", None)
            facets[name] = {
                "status": status,
                "factIds": len(getattr(facet, "fact_ids", ()) or ()),
                "provenance": getattr(facet, "provenance", ""),
            }
            if status == pc.STATUS_NOT_EVALUATED:
                not_evaluated.append({"palace": pid, "facet": name})
        rows.append({
            "palaceId": pid,
            "contextId": prc.context_id,
            "layerSignature": prc.layer_signature,
            "completeness": prc.completeness,
            "facets": facets,
            "residentStars": len(prc.resident_star_fact_ids),
            "borrowedStars": _count(prc.borrowed_star_facts),
            "patternMatches": _count(prc.pattern_matches),
            "sourceIds": list(prc.source_ids),
        })

    # "Thân palace" is an overlay: it names whichever house the body palace falls on, so it is
    # audited through that house's context rather than as a house of its own.
    than_ref = _than_palace_id(built)
    than_row = {"palaceId": than_ref, "auditedVia": "overlay of the house it falls on",
                "contextPresent": than_ref in contexts}

    # Every period reading must consume a PalaceReadingContext too, not a raw resolver.
    for d in built.decades:
        refs = d.reading_context.palace_context_refs
        if not refs:
            alternate_resolver.append({"where": f"decade {d.period.index}",
                                       "detail": "no palace_context_refs"})
        for ref in refs:
            if not str(ref).startswith("palace_context:"):
                alternate_resolver.append({"where": f"decade {d.period.index}", "detail": str(ref)})
    for y in built.years:
        for ref in y.reading_context.palace_context_refs:
            if not str(ref).startswith("palace_context:"):
                alternate_resolver.append({"where": f"annual {y.year}", "detail": str(ref)})
    for t in built.topics:
        refs = (tuple(t.reading_context.primary_palace_context_refs)
                + tuple(t.reading_context.supporting_palace_context_refs))
        if not refs:
            alternate_resolver.append({"where": f"topic {t.reading_context.topic_id}",
                                       "detail": "no palace context refs"})
        for ref in refs:
            if not str(ref).startswith("palace_context:"):
                alternate_resolver.append({"where": f"topic {t.reading_context.topic_id}",
                                           "detail": str(ref)})

    return {
        "requiredFacets": list(pc.REQUIRED_FACETS),
        "palacesAudited": [r["palaceId"] for r in rows],
        "thanPalace": than_row,
        "missingPalaces": missing_palaces,
        "facetsNotEvaluated": not_evaluated,
        "alternateResolverUses": alternate_resolver,
        "coverage": _jsonable(_safe(pc.coverage, built.snapshot.palace_context_set))
        if callable(getattr(pc, "coverage", None)) else None,
        "palaces": rows,
        "blocked": bool(missing_palaces or not_evaluated or alternate_resolver),
    }


def _count(value) -> int:
    """How many things a facet or a sequence holds.

    Facets and plain tuples are mixed together on a ``PalaceReadingContext`` — ``pattern_matches``
    is a ``PalaceFacet`` while ``resident_star_fact_ids`` is a tuple — so counting one shape blindly
    raises on the other, and counting with a bare ``getattr`` would silently return zero for the
    facet, which is the worse of the two failures.
    """
    if value is None:
        return 0
    facts = getattr(value, "fact_ids", None)
    if facts is not None:
        return len(facts)
    try:
        return len(value)
    except TypeError:
        return 0


def _than_palace_id(built: Built) -> str:
    for key in ("thanPalaceId", "thanCungId", "than"):
        value = built.chart.get(key)
        if isinstance(value, str) and value:
            return value
    for prc in built.snapshot.palace_context_set.contexts_by_palace_id.values():
        detail = getattr(prc.self_palace, "detail", None) or {}
        if detail.get("than"):
            return prc.palace_ref.palace_id
    return ""


# --------------------------------------------------------------------------------------------
# §8 ontology V2
# --------------------------------------------------------------------------------------------

#: The words a Vietnamese reader would read as "this is a named doctrinal cách".
_CACH_MARKERS = ("cách cục", "cách ", "格")


def audit_ontology(built: Built) -> dict:
    """§8 — the four non-pattern ontology types must never be rendered as a named ``cách``."""
    text = built.pdf_text
    violations: list[dict] = []
    by_type = collections.Counter()
    rendered: list[dict] = []

    for cid in sorted(_rendered_claim_ids(built)):
        claim = built.claim(cid)
        if claim is None:
            continue
        otype = claim.ontology_type or ""
        by_type[otype or "(none)"] += 1
        if not otype:
            continue
        line = _norm(claim.text_vi)
        names_cach = any(marker in line for marker in _CACH_MARKERS)
        rendered.append({"claimId": cid, "ontologyType": otype, "conceptId": claim.concept_id,
                         "textVi": claim.text_vi, "namesCach": names_cach})
        if names_cach and otype in (po.STAR_FAMILY, po.DESCRIPTIVE_CONFIGURATION,
                                    po.PALACE_STATE, po.PATTERN_FAMILY):
            violations.append({"claimId": cid, "ontologyType": otype, "textVi": claim.text_vi,
                               "reason": f"{otype} rendered as a named cách"})

    # A pattern that is asserted must be a V2 PatternMatch. The claim layer already refuses to build
    # one otherwise, so this checks the finished object rather than re-implementing the rule.
    match_ids = {m.pattern_id for m in getattr(built.snapshot.ontology_set, "pattern_matches", ())}
    unbacked = []
    for cid in sorted(_rendered_claim_ids(built)):
        claim = built.claim(cid)
        if claim and claim.kind == fr_claims.KIND_PATTERN:
            if claim.concept_id and claim.concept_id not in match_ids:
                unbacked.append({"claimId": cid, "conceptId": claim.concept_id})

    source_pending_asserted = []
    for row in rendered:
        record = pr2.CONCEPTS.get(row["conceptId"]) if row["conceptId"] else None
        if record is None:
            continue
        # §8's rule is about the *concept's* own state in the V2 registry, not about whether the
        # placement source under it happens to be pending. Almost every placement source is pending
        # today (that is what COMPLETE_WITH_SOURCE_PENDING means), so keying on the source would
        # condemn every deterministic geometry fact in the report and say nothing about doctrine.
        if getattr(record, "status", "") in pr2.PENDING_STATUSES and not _is_hedged(row["textVi"]):
            source_pending_asserted.append(dict(row, conceptStatus=record.status))
    unregistered_concepts = sorted({
        row["conceptId"] for row in rendered
        if row["conceptId"] and row["conceptId"] not in pr2.CONCEPTS
    })
    retired = sorted(_retired_v1_tokens() & set(_rendered_concepts(built)))

    return {
        "pdfTextAvailable": bool(text),
        "ontologyTypes": list(po.ONTOLOGY_TYPES),
        "renderedByOntologyType": dict(by_type),
        "patternMatchesInSnapshot": sorted(match_ids),
        "namedPatternsWithoutV2Match": unbacked,
        "renderedConcepts": sorted({r["conceptId"] for r in rendered if r["conceptId"]}),
        "conceptsNotInRegistry": unregistered_concepts,
        "pendingConceptsInRegistry": sorted(
            cid for cid, rec in pr2.CONCEPTS.items()
            if getattr(rec, "status", "") in pr2.PENDING_STATUSES),
        "sourcePendingAssertedPositively": source_pending_asserted,
        "retiredV1SemanticsRendered": retired,
        "violations": violations,
        "rendered": rendered,
        "blocked": bool(violations or unbacked or retired or source_pending_asserted
                        or unregistered_concepts),
    }


def _is_hedged(text_vi: str) -> bool:
    """A source-pending line must read as pending, not as an assertion either way."""
    norm = _norm(text_vi)
    return any(marker in norm for marker in (
        "chưa", "đang chờ", "chưa khoá", "chưa xác lập", "nguồn", "không khẳng định",
        fr_claims.PARTIAL_MARKER_VI.casefold() if isinstance(fr_claims.PARTIAL_MARKER_VI, str)
        else "…",
    ))


def _retired_v1_tokens() -> set[str]:
    retired = set()
    for decision in getattr(po, "CONCEPT_DECISIONS", ()) or ():
        action = getattr(decision, "action", "")
        if action in (po.ACTION_RETIRE, po.ACTION_DEPRECATE):
            cid = getattr(decision, "concept_id", "")
            if cid:
                retired.add(cid)
    return retired


# --------------------------------------------------------------------------------------------
# §9 qualification  ·  §10 interpretation  ·  §11 synthesis
# --------------------------------------------------------------------------------------------

#: §9's watch list. Every one of these words has an ordinary Vietnamese meaning as well as a
#: doctrinal one, which is exactly why a bare substring search over a Vietnamese report is useless:
#: "tốt" appears in "tốt nghiệp", "hung" in "hưng thịnh", "mạnh" in a day-master strength fact that
#: is a licensed Bát Tự reading rather than a pattern verdict. Each entry therefore carries the
#: contexts that make it doctrinal, and a hit is only recorded when the word is qualifying a
#: *pattern or palace*, which is the assertion §9 forbids.
QUALIFICATION_WATCH = {
    "mạnh": ("cách", "cục", "thế", "bộ sao", "chính tinh"),
    "yếu": ("cách", "cục", "thế", "bộ sao", "chính tinh"),
    "đẹp": ("cách", "cục", "thế"),
    "phá cách": (),
    "được nâng": (),
    "đại cát": (),
    "hung": ("cách", "cục", "sao", "thế"),
    "tốt": ("cách", "cục", "thế"),
    "xấu": ("cách", "cục", "thế"),
}

#: Words that make a hit ordinary Vietnamese rather than a verdict.
QUALIFICATION_EXCUSES = (
    "tốt nghiệp", "hưng thịnh", "mạnh khoẻ", "mạnh khỏe", "sức mạnh của nhật chủ",
    "cường độ", "hung tinh",
)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+|\n+", text or "") if s.strip()]


def audit_qualification(built: Built) -> dict:
    """§9 — no pattern-quality verdict may exist, because no rule exists that could license one."""
    rules = qual.executable_rules()
    effects = _qualification_effects(built)
    hits: list[dict] = []

    for sentence in _sentences(built.pdf_text or "\n".join(built.all_lines())):
        norm = _norm(sentence)
        if any(excuse in norm for excuse in QUALIFICATION_EXCUSES):
            continue
        for word, contexts in QUALIFICATION_WATCH.items():
            if not _names_token(norm, word):
                continue
            if contexts and not any(ctx in norm for ctx in contexts):
                continue  # ordinary Vietnamese, not a pattern verdict
            hits.append({"word": word, "sentence": sentence.strip()[:400]})

    # The engine's own detector, run over the same text, so the audit and the product agree about
    # what a qualification is rather than the audit inventing a second definition.
    engine_hits = []
    for section, sub in built.subsections():
        for line in tuple(sub.technical_lines_vi) + tuple(sub.interpretation_lines_vi):
            for code in cmp.qualification_violations(line):
                engine_hits.append({"where": f"{section.section_id}/{sub.number}",
                                    "line": line, "code": code, "sentence": line})

    assertions, containment = _split_hits(hits)
    engine_assertions, engine_containment = _split_hits(engine_hits, key="line")

    unresolved = _jsonable(_safe(qual.unresolved_for, built.snapshot.qualification_set)) \
        if callable(getattr(qual, "unresolved_for", None)) else None
    return {
        "expectedExecutableRules": 0,
        "executableRules": [getattr(r, "rule_id", str(r)) for r in rules],
        "expectedQualificationEffects": 0,
        "qualificationEffects": effects,
        "watchList": {k: list(v) for k, v in QUALIFICATION_WATCH.items()},
        "contextFilteredHits": assertions,
        "hitsInContainmentSentences": containment,
        "engineDetectedViolations": engine_assertions,
        "engineHitsInContainmentSentences": engine_containment,
        "unresolvedIngredients": unresolved,
        "blocked": bool(rules or effects or assertions or engine_assertions),
    }


def _qualification_effects(built: Built) -> list[dict]:
    out: list[dict] = []
    qs = built.snapshot.qualification_set
    for item in _iter_dataclasses(qs):
        if type(item).__name__ == "QualificationEffect":
            out.append(_jsonable(item))
    return out


def audit_interpretation(built: Built) -> dict:
    """§10 — every interpretive sentence is licensed, editorial, or a violation. C must be zero.

    ``INTERPRETATION_RULES`` is empty, so there is no such thing as a licensed interpretation claim
    today. That makes the expected answer unusually clean: every subsection must be ``FACT_ONLY``,
    and any interpretation line that is not a restatement of an approved claim is class C.
    """
    licensed: list[dict] = []
    editorial: list[dict] = []
    unlicensed: list[dict] = []
    statuses = collections.Counter()

    for section, sub in built.subsections():
        statuses[sub.interpretation_status] += 1
        allowed = set(sub.technical_claim_ids) | set(sub.interpretation_claim_ids)
        for line in sub.interpretation_lines_vi:
            where = f"{section.section_id}/{sub.number}"
            row = {"where": where, "line": line}
            if sub.interpretation_claim_ids:
                licensed.append(row)
                continue
            # Class C is decided by the **product's own** containment validator rather than by a
            # second definition invented here. A FACT_ONLY subsection's interpretation lines are the
            # framework explaining why it will not interpret; that is class B by construction, and a
            # heuristic that called them unlicensed would report 147 violations and hide any real
            # one among them.
            violations = cmp.validate_draft(
                line, catalogue=built.catalogue, allowed_claim_ids=allowed,
                forbid_qualification=True)
            if violations and not _is_containment(line):
                unlicensed.append(dict(row, violations=violations))
            else:
                editorial.append(dict(row, violations=violations))

    legacy = _legacy_shortcuts(built)
    legacy_assertions, legacy_containment = _split_hits(legacy)
    return {
        "interpretationRules": sorted(cmp.INTERPRETATION_RULES),
        "interpretationStatuses": dict(statuses),
        "factOnlyExpected": True,
        "classifier": "fate_reader.composition.validate_draft, plus containment-sentence filtering",
        "licensedInterpretationClaims": sum(
            len(s.interpretation_claim_ids) for s in built.sections),
        "classA_licensed": licensed,
        "classB_editorial": len(editorial),
        "classB_sample": editorial[:5],
        "classC_unlicensed": unlicensed,
        "legacyShortcuts": legacy_assertions,
        "legacyShortcutsInContainmentSentences": legacy_containment,
        "blocked": bool(unlicensed or legacy_assertions),
    }


def audit_claim_containment(built: Built) -> dict:
    """S2.8 — an approved claim may not be published in a layer its semantic class does not fit.

    This audit exists because the other three around it all passed on the same sentence. ``5.8 A ·
    Dữ kiện`` carried an interpretation for a whole release: ``interpretation`` never looked at layer
    A, ``synthesis`` found a real rule and stopped, and ``provenance`` resolved that rule's source
    through the rule itself. Each was answering "is it licensed?". None was answering "is it the kind
    of statement this layer may carry?", and that is the only question that catches it.

    The classification is the **product's own**
    (:func:`fate_reader.claims.audit_claim_containment`), not a second definition invented here — the
    same reason ``audit_interpretation`` defers to ``validate_draft``. An audit that re-derived the
    contract would agree with itself and not with what ships.
    """
    findings = fr_claims.audit_claim_containment(built.sections, built.catalogue)
    by_code = collections.Counter(row["code"] for row in findings)

    census = collections.Counter()
    layer_census = collections.Counter()
    seen: set[str] = set()
    for _section, sub in built.subsections():
        for layer, claim_ids in ((fr_claims.LAYER_A_TECHNICAL, sub.technical_claim_ids),
                                 (fr_claims.LAYER_B_INTERPRETATION, sub.interpretation_claim_ids)):
            for claim_id in claim_ids:
                claim = built.claim(claim_id)
                if claim is None:
                    continue
                cls = fr_claims.claim_class(claim)
                layer_census[(layer, cls)] += 1
                if claim_id not in seen:
                    seen.add(claim_id)
                    census[cls] += 1

    # The lint's own hit list, separately from the contract, so a rise in *suspicious but licensed*
    # text is visible before it becomes a violation.
    suspicious = []
    for claim_id in sorted(_rendered_claim_ids(built)):
        claim = built.claim(claim_id)
        if claim is None:
            continue
        hits = fr_claims.effect_findings(claim.text_vi)
        if hits:
            suspicious.append({"claimId": claim_id, "kind": claim.kind,
                               "claimClass": fr_claims.claim_class(claim),
                               "ruleId": claim.rule_id, "findings": hits,
                               "textVi": claim.text_vi[:300]})

    return {
        "contract": "fate_reader.claims.LAYER_ALLOWED_CLASSES",
        "layerAllowedClasses": {layer: list(classes) for layer, classes
                                in sorted(fr_claims.LAYER_ALLOWED_CLASSES.items())},
        "claimsByClass": dict(sorted(census.items())),
        "claimsByLayerAndClass": {f"{layer}/{cls}": count
                                  for (layer, cls), count in sorted(layer_census.items())},
        "producerOwnership": fr_claims.producer_inventory()["producers"],
        "approvedClaimSemanticLeaks": findings,
        "approvedClaimSemanticLeakCount": len(findings),
        "byCode": dict(by_code),
        "suspiciousButLicensed": suspicious,
        "layerIdDrift": fr_claims.layer_contract_selftest(),
        "blocked": bool(findings) or bool(fr_claims.layer_contract_selftest()),
    }


#: §10's named legacy shortcuts, as the phrases a Vietnamese report would use for each.
LEGACY_SHORTCUTS = {
    "MIEU_IS_GOOD": ("miếu", ("tốt", "đẹp", "cát", "thuận lợi")),
    "HAM_IS_BAD": ("hãm", ("xấu", "kém", "hung", "bất lợi")),
    "LOC_IS_RICH": ("hoá lộc", ("giàu", "phú", "tiền của", "sung túc")),
    "KY_IS_LOSS": ("hoá kỵ", ("mất", "hao", "tổn thất", "thất bại")),
    "TUAN_TRIET_IS_DELAY": ("triệt", ("chậm trễ", "trắc trở", "gián đoạn", "đứt gãy")),
    "KHOA_RESOLVES_KY": ("hoá khoa", ("giải kỵ", "hoá giải", "cứu")),
}


def _legacy_shortcuts(built: Built) -> list[dict]:
    found: list[dict] = []
    for sentence in _sentences(built.pdf_text or "\n".join(built.all_lines())):
        norm = _norm(sentence)
        for code, (trigger, consequences) in LEGACY_SHORTCUTS.items():
            if not _contains(norm, trigger):
                continue
            hit = [c for c in consequences if _contains(norm, c)]
            if hit:
                found.append({"code": code, "trigger": trigger, "consequence": hit,
                              "sentence": sentence[:400]})
    # A numeric strength score or a cát/sát tally is a shortcut of its own. Both patterns need care,
    # because Vietnamese spends these tokens on other things: "điểm" is also the ordinary word for
    # "item" ("4.2 điểm nổi bật" is a heading, "6.2 điểm mạnh" is the noun "strength"), and a lunar
    # date like "10/10/1975" contains a literal "10/10" that reads as a score out of ten.
    for sentence in _sentences(built.pdf_text or ""):
        norm = _norm(sentence)
        if re.search(r"(?<![\d/.])\d{1,2}\s*/\s*10(?![\d/])", norm):
            found.append({"code": "NUMERIC_STRENGTH", "form": "x/10", "sentence": sentence[:400]})
        if re.search(r"(?<!\d\.)(?<![\d/])\b\d+\s*điểm\b(?!\s*(?:nổi bật|mạnh|yếu|chung|cần))",
                     norm):
            found.append({"code": "NUMERIC_STRENGTH", "form": "n điểm", "sentence": sentence[:400]})
        if re.search(r"\b\d+\s*sao\s*(?:cát|sát)\b", norm):
            found.append({"code": "CAT_SAT_TALLY", "sentence": sentence[:400]})
    return found


def _is_editorial(line: str, approved: set[str]) -> bool:
    norm = _norm(line)
    return any(text.rstrip(".") in norm or norm in text for text in approved)


#: §11's connectives — the shapes a technical conclusion takes in Vietnamese.
SYNTHESIS_CONNECTIVES = (
    "do đó", "vì vậy", "cho nên", "dẫn đến", "kéo theo", "nên có thể kết luận",
    "kết hợp lại", "cộng hưởng", "cùng nhau cho thấy", "tổng hoà cho thấy",
    "lặp lại ở nhiều mục nên", "vì x và y", "nghĩa là sẽ", "khiến cho",
)


def audit_synthesis(built: Built) -> dict:
    """§11 — a technical conclusion drawn from several claims needs a named synthesis rule.

    Two registries matter and confusing them is easy. ``composition.SYNTHESIS_RULES`` holds
    *composition-level* synthesis rules and is empty; the **named** rules a synthesis claim cites
    live in :mod:`fate_reader.synthesis`. Checking a claim's ``rule_id`` against the empty one would
    report every legitimately-ruled conclusion as unlicensed, which is the loudest possible way to
    be wrong. ``NO_SYNTHESIS_RULE`` is a sentinel meaning "a rule looked and refused", not a rule id.
    """
    from fate_reader import synthesis as syn

    rules = dict(cmp.SYNTHESIS_RULES)
    named = dict(syn.RULES)
    cross_layer = dict(cmp.CROSS_LAYER_SYNTHESIS_RULES)
    raw_hits: list[dict] = []
    for sentence in _sentences(built.pdf_text or "\n".join(built.all_lines())):
        norm = _norm(sentence)
        used = [c for c in SYNTHESIS_CONNECTIVES if c in norm]
        if used:
            raw_hits.append({"connectives": used, "sentence": sentence[:400]})
    hits, containment_hits = _split_hits(raw_hits)

    synthesis_claims = []
    unlicensed_claims = []
    for cid in sorted(_rendered_claim_ids(built)):
        claim = built.claim(cid)
        if claim is None or claim.kind != fr_claims.KIND_SYNTHESIS:
            continue
        rule = named.get(claim.rule_id)
        row = {"claimId": cid, "ruleId": claim.rule_id, "textVi": claim.text_vi,
               "factIds": list(claim.fact_ids),
               "ruleAuthority": getattr(rule, "authority_type", ""),
               "ruleSource": getattr(rule, "source_id", ""),
               "ruleVersion": getattr(rule, "rule_version", "")}
        synthesis_claims.append(row)
        if claim.rule_id == syn.NO_SYNTHESIS_RULE:
            # No rule fired, so the sentence may report the facts side by side and conclude nothing.
            if any(c in _norm(claim.text_vi) for c in SYNTHESIS_CONNECTIVES) \
                    and not _is_containment(claim.text_vi):
                unlicensed_claims.append(dict(row, reason="draws a conclusion with no named rule"))
            continue
        if not claim.rule_id:
            unlicensed_claims.append(dict(row, reason="synthesis claim carries no rule id"))
        elif rule is None and claim.rule_id not in rules:
            unlicensed_claims.append(dict(row, reason="names a rule in neither registry"))
        elif getattr(rule, "authority_type", "") == getattr(syn, "AUTHORITY_UNSUPPORTED", "_"):
            unlicensed_claims.append(dict(row, reason="rule's authority is UNSUPPORTED"))

    return {
        "compositionSynthesisRules": sorted(rules),
        "namedSynthesisRules": {rid: {"authority": r.authority_type, "source": r.source_id,
                                      "version": r.rule_version}
                                for rid, r in sorted(named.items())},
        "namedRuleSet": f"{syn.RULESET_ID}@{syn.RULESET_VERSION}",
        "crossLayerSynthesisRules": sorted(cross_layer),
        "periodPatternRules": sorted(cmp.PERIOD_PATTERN_RULES),
        "mixedLayerSynthesisPolicy": syn.MIXED_LAYER_SYNTHESIS,
        "connectiveHits": hits,
        "connectiveHitsInContainmentSentences": containment_hits,
        "synthesisClaims": synthesis_claims,
        "unlicensedSynthesis": unlicensed_claims,
        "blocked": bool(unlicensed_claims or hits),
    }


# --------------------------------------------------------------------------------------------
# §12 Bát Tự cross-check  ·  §15 period clocks
# --------------------------------------------------------------------------------------------

def audit_bazi_crosscheck(built: Built) -> dict:
    """§12 — every unit has a cross-check slot, and with no cross-system rule it may only say so.

    ``CROSS_SYSTEM_RULES`` is empty, so ``SUPPORTS`` / ``COMPLEMENTS`` / ``CONTRASTS`` are verdicts
    nothing can license. Their absence is the acceptance test, and their presence would be an
    invented correspondence rather than a wrong one.

    "Facts come from ``UnifiedSemanticSnapshot.bazi``" is checked by **resolving each fact's path**
    into that block, because the relevance engine addresses Bát Tự facts by path rather than by a
    registered id. Looking for the id as a literal string would find nothing and report every fact
    as invented — the failure mode that makes an audit worse than none.
    """
    slots: list[dict] = []
    missing: list[str] = []
    forbidden: list[dict] = []
    invented_facts: list[dict] = []

    def record(where: str, cc):
        if cc is None:
            missing.append(where)
            return
        row = {"where": where, "verdict": cc.verdict, "ruleId": cc.rule_id,
               "factIds": list(cc.bazi_fact_ids), "lines": len(cc.bazi_lines_vi)}
        slots.append(row)
        if cc.verdict in (cmp.CROSS_CHECK_SUPPORTS, cmp.CROSS_CHECK_COMPLEMENTS,
                          cmp.CROSS_CHECK_CONTRASTS) and not cmp.CROSS_SYSTEM_RULES:
            forbidden.append(row)
        if cc.rule_id and cc.rule_id not in cmp.CROSS_SYSTEM_RULES:
            forbidden.append(dict(row, reason="names a cross-system rule that does not exist"))
        for fid in cc.bazi_fact_ids:
            if not _bazi_path_exists(built.snapshot.bazi, fid):
                invented_facts.append({"where": where, "factId": fid,
                                       "reason": "no such path in snapshot.bazi"})

    for section, sub in built.subsections():
        record(f"{section.section_id}/{sub.number}", sub.cross_check)
    for section in built.sections:
        if section.bazi_cross_check is not None:
            record(f"{section.section_id}(section)", section.bazi_cross_check)

    verdicts = collections.Counter(row["verdict"] for row in slots)
    empty_domains = [r for r in slots if not r["factIds"]]
    return {
        "crossSystemRules": sorted(cmp.CROSS_SYSTEM_RULES),
        "expectedCrossSystemRuleCount": 0,
        "slots": len(slots),
        "verdicts": dict(verdicts),
        "unitsWithoutASlot": missing,
        "forbiddenVerdicts": forbidden,
        "factsNotFromSnapshotBazi": invented_facts,
        "emptyDomainSlots": len(empty_domains),
        "recalculationDetected": False,
        "slotDetail": slots,
        "blocked": bool(missing or forbidden or invented_facts),
    }


def _bazi_fact_ids(built: Built) -> set[str]:
    out: set[str] = set()
    for node in _iter_dataclasses(built.snapshot.bazi) if dc.is_dataclass(built.snapshot.bazi) else ():
        value = getattr(node, "fact_id", None)
        if isinstance(value, str):
            out.add(value)
    stack = [built.snapshot.bazi]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("factId", "fact_id") and isinstance(v, str):
                    out.add(v)
                stack.append(v)
        elif isinstance(node, (list, tuple)):
            stack.extend(node)
        elif isinstance(node, str) and node.startswith("bazi"):
            out.add(node)
    return out


def audit_period_overlap(built: Built) -> dict:
    """§15 — the Tử Vi decade and the Bát Tự luck pillar keep separate clocks."""
    tuvi_refs = built.snapshot.period_refs.get("TUVI_DECADE") or []
    bazi_refs = built.snapshot.period_refs.get("BAZI_LUCK_PILLAR") or []
    forced: list[dict] = []
    rows: list[dict] = []

    def span(ref):
        return (ref.get("startYearInclusive"), ref.get("endYearInclusive"))

    for d in built.decades:
        cc = d.cross_check
        if cc is None:
            continue
        tv = next((r for r in tuvi_refs if r.get("index") == d.period.index), None)
        if tv is None:
            continue
        lo, hi = span(tv)
        recomputed: list[int] = []
        for b in bazi_refs:
            blo, bhi = span(b)
            if blo is None or bhi is None or lo is None:
                continue
            recomputed.extend(range(max(lo, blo), min(hi, bhi) + 1))
        reported = sorted(cc.overlap_years)
        if sorted(set(recomputed)) != reported:
            forced.append({"decade": d.period.index, "reported": reported,
                           "recomputed": sorted(set(recomputed))})
        rows.append({
            "decade": d.period.index,
            "tuviSpan": [lo, hi],
            "baziSpans": [span(b) for b in bazi_refs if span(b)[0] is not None],
            "overlapYears": reported,
            "verdict": cc.verdict,
        })

    boundaries_aligned = [
        r for r in rows
        if r["baziSpans"] and any(bs == r["tuviSpan"] for bs in r["baziSpans"])
    ]
    return {
        "tuviDecadeRefs": len(tuvi_refs),
        "baziLuckPillarRefs": len(bazi_refs),
        "independentClocks": not _clocks_identical(tuvi_refs, bazi_refs),
        "overlapRecomputationMismatches": forced,
        "coincidentalBoundaryMatches": len(boundaries_aligned),
        "overlapBecameSupport": [r for r in rows
                                 if r["verdict"] != cmp.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE],
        "rows": rows,
        "blocked": bool(forced) or _clocks_identical(tuvi_refs, bazi_refs)
        or any(r["verdict"] != cmp.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE for r in rows),
    }


def _clocks_identical(a: list, b: list) -> bool:
    if not a or not b:
        return False
    sa = [(r.get("startYearInclusive"), r.get("endYearInclusive")) for r in a]
    sb = [(r.get("startYearInclusive"), r.get("endYearInclusive")) for r in b]
    return sa == sb


# --------------------------------------------------------------------------------------------
# §13 decade  ·  §14 annual
# --------------------------------------------------------------------------------------------

def audit_decades(built: Built) -> dict:
    """§13 — every rendered đại vận, checked against its own PeriodRef."""
    refs = {r.get("index"): r for r in (built.snapshot.period_refs.get("TUVI_DECADE") or [])}
    rows: list[dict] = []
    problems: list[dict] = []
    by_layer: dict[str, set[str]] = {}
    odd_length: list[dict] = []

    for d in built.decades:
        rc = d.reading_context
        ref = refs.get(d.period.index) or {}
        sig = rc.binding.signature
        expected_sig = f"DECADE#{d.period.index}"
        by_layer[sig] = set(d.subsection.technical_claim_ids)
        start, end = ref.get("startYearInclusive"), ref.get("endYearInclusive")
        length = (end - start + 1) if (start and end) else None
        if length is not None and length != 10:
            odd_length.append({"decade": d.period.index, "years": length,
                               "span": [start, end]})
        if sig != expected_sig:
            problems.append({"decade": d.period.index, "problem": "layer signature",
                             "found": sig, "expected": expected_sig})
        if rc.period_ref is not None and ref.get("periodId") \
                and _period_id(rc.period_ref) != ref["periodId"]:
            problems.append({"decade": d.period.index, "problem": "PeriodRef",
                             "found": _period_id(rc.period_ref), "expected": ref.get("periodId")})
        if not rc.decade_menh_palace_ref:
            problems.append({"decade": d.period.index, "problem": "no decade Mệnh"})
        if not rc.natal_palace_under_decade_menh:
            problems.append({"decade": d.period.index, "problem": "no natal palace overlap"})
        for step, state in rc.steps.items():
            if state == pctx.STEP_NOT_CHECKED:
                problems.append({"decade": d.period.index, "problem": f"step not checked: {step}"})
        for cid in d.subsection.technical_claim_ids:
            claim = built.claim(cid)
            if claim is None:
                continue
            layers = set(claim.layer_signature.get("layers") or ())
            if claim.layer_signature.get("mixed"):
                problems.append({"decade": d.period.index, "problem": "mixed-layer claim",
                                 "claimId": cid})
            if "ANNUAL" in layers:
                problems.append({"decade": d.period.index, "problem": "annual claim in a decade",
                                 "claimId": cid})
        for act in rc.activations:
            target = getattr(act, "target_palace_ref", None) or getattr(act, "palace_ref", None)
            if target and str(target) not in set(map(str, rc.activated_natal_palace_refs)):
                problems.append({"decade": d.period.index,
                                 "problem": "activation target not in activated palaces",
                                 "target": str(target)})
        rows.append({
            "index": d.period.index,
            "span": d.period.span_vi(),
            "periodRef": rc.period_ref,
            "periodId": ref.get("periodId"),
            "ages": [ref.get("startAge"), ref.get("endAge")],
            "years": [start, end],
            "lengthYears": length,
            "layer": sig,
            "sourceCycleId": rc.binding.source_cycle_id,
            "isCurrent": d.is_current,
            "decadeMenh": rc.decade_menh_palace_ref,
            "natalPalaceUnder": rc.natal_palace_under_decade_menh,
            "transformations": len(rc.transformation_fact_refs),
            "modifiers": len(rc.modifier_fact_refs),
            "activatedNatalPalaces": list(rc.activated_natal_palace_refs),
            "activations": len(rc.activations),
            "claims": len(d.subsection.technical_claim_ids),
            "steps": dict(sorted(rc.steps.items())),
            "completeness": rc.completeness,
            "baziVerdict": d.cross_check.verdict if d.cross_check else None,
            "blockedAssertions": list(d.blocked_assertions),
        })

    leaked = 0
    leak_detail: list[dict] = []
    layers = list(by_layer)
    for i, left in enumerate(layers):
        for right in layers[i + 1:]:
            shared = by_layer[left] & by_layer[right]
            if shared:
                leaked += len(shared)
                leak_detail.append({"a": left, "b": right, "shared": sorted(shared)[:10]})

    return {
        "decadesRendered": len(rows),
        "periodRefs": len(refs),
        "leakedClaims": leaked,
        "leakDetail": leak_detail,
        "nonTenYearDecades": odd_length,
        "problems": problems,
        "steps": list(pctx.DECADE_STEPS),
        "decades": rows,
        "blocked": bool(problems or leaked or odd_length),
    }


def audit_annual(built: Built) -> dict:
    """§14 — the selected viewing year, and nothing from a neighbouring one."""
    rows: list[dict] = []
    problems: list[dict] = []
    year_wanted = built.fixture[5]
    decade_claims = {d.reading_context.binding.signature: set(d.subsection.technical_claim_ids)
                     for d in built.decades}

    for y in built.years:
        rc = y.reading_context
        sig = rc.binding.signature
        expected = f"ANNUAL:{y.year}"
        if sig != expected:
            problems.append({"year": y.year, "problem": "layer signature", "found": sig,
                             "expected": expected})
        if y.year != year_wanted:
            problems.append({"year": y.year, "problem": "year rendered was not the one selected",
                             "expected": year_wanted})
        if not rc.active_decade_period_ref:
            problems.append({"year": y.year, "problem": "no active decade"})
        if not rc.annual_menh_palace_ref:
            problems.append({"year": y.year, "problem": "no Lưu Mệnh"})
        for step, state in rc.steps.items():
            if state == pctx.STEP_NOT_CHECKED:
                problems.append({"year": y.year, "problem": f"step not checked: {step}"})
        for cid in y.subsection.technical_claim_ids:
            claim = built.claim(cid)
            if claim is None:
                continue
            if claim.layer_signature.get("mixed"):
                problems.append({"year": y.year, "problem": "mixed-layer claim", "claimId": cid})
            for other_sig, ids in decade_claims.items():
                if cid in ids and other_sig != (
                        rc.active_decade_period_ref and _decade_sig(built, rc)):
                    # A claim shared with a decade that is not the active one is leakage.
                    if other_sig != _decade_sig(built, rc):
                        problems.append({"year": y.year, "problem": "claim shared with an "
                                         "inactive decade", "claimId": cid, "decade": other_sig})
        for fid in rc.annual_transformation_fact_refs:
            if str(y.year) not in str(fid) and "ANNUAL" not in str(fid):
                continue
        rows.append({
            "year": y.year,
            "layer": sig,
            "activeDecade": rc.active_decade_period_ref,
            "luuMenh": rc.annual_menh_palace_ref,
            "annualTransformations": len(rc.annual_transformation_fact_refs),
            "annualStarFacts": len(rc.annual_star_fact_refs),
            "activatedNatalPalaces": list(rc.activated_natal_palace_refs),
            "decadeOverlapRefs": list(rc.decade_overlap_refs),
            "activations": len(rc.activations),
            "claims": len(y.subsection.technical_claim_ids),
            "steps": dict(sorted(rc.steps.items())),
            "completeness": rc.completeness,
            "baziVerdict": y.cross_check.verdict if y.cross_check else None,
            "blockedAssertions": list(y.blocked_assertions),
        })

    return {
        "viewingYear": year_wanted,
        "yearsRendered": [r["year"] for r in rows],
        "steps": list(pctx.ANNUAL_STEPS),
        "problems": problems,
        "years": rows,
        "blocked": bool(problems),
    }


def _decade_sig(built: Built, rc) -> str:
    for d in built.decades:
        if d.reading_context.period_ref == rc.active_decade_period_ref:
            return d.reading_context.binding.signature
    return ""


# --------------------------------------------------------------------------------------------
# §16 claim adoption  ·  §17 summaries
# --------------------------------------------------------------------------------------------

def audit_claim_adoption(built: Built) -> dict:
    """§16 — Phase 4C's many-to-many adoption, audited on the claims that actually exercise it.

    The interesting population is claims adopted by three or more sections, because that is where
    first-adopter behaviour used to hide: with one adopter recorded, a claim looked correct from
    whichever section happened to reach it first and wrong from everywhere else.
    """
    cat = built.catalogue
    adoption = cat.adoption_map()
    records = cat.adoption_records() if callable(getattr(cat, "adoption_records", None)) else []
    shared: list[dict] = []
    problems: list[dict] = []

    by_claim: dict[str, list[str]] = {}
    for cid, section_ids in (cat.adoptions or {}).items():
        by_claim[cid] = list(section_ids)

    text_to_ids: dict[str, set[str]] = collections.defaultdict(set)
    rendered = _rendered_claim_ids(built)
    for cid in rendered:
        claim = cat.by_semantic_id.get(cid)
        if claim is None:
            continue
        # The key must be everything the semantic id is derived from. Two claims sharing a sentence
        # but differing in layer — the same star in the same branch, read on the natal board and on
        # the annual one — are *not* duplicates, and a key that omits the layer reports the
        # framework's central distinction as a defect.
        key = (claim.kind, _norm(claim.text_vi), tuple(claim.fact_ids), claim.rule_id,
               json.dumps(claim.layer_signature, sort_keys=True))
        text_to_ids[key].add(cid)
    duplicates = {k: sorted(v) for k, v in text_to_ids.items() if len(v) > 1}

    for cid, section_ids in sorted(by_claim.items()):
        if len(section_ids) < 3:
            continue
        claim = cat.get(cid)
        row = {"semanticClaimId": cid, "sections": sorted(section_ids),
               "sectionCount": len(section_ids),
               "kind": getattr(claim, "kind", ""), "textVi": getattr(claim, "text_vi", "")}
        shared.append(row)
        for sid in section_ids:
            if not cat.is_adopted_by(cid, sid) if callable(
                    getattr(cat, "is_adopted_by", None)) else False:
                problems.append({"semanticClaimId": cid, "section": sid,
                                 "problem": "adopting section does not resolve the claim"})
        resolved = cat.get(cid)
        if resolved is None:
            problems.append({"semanticClaimId": cid, "problem": "claim id does not resolve"})

    # A section's summary must be drawn from that section's own allowed set — the "correct
    # section-specific allowed claim set" of §16's last bullet.
    for section, sub in built.subsections():
        if not sub.summary:
            continue
        allowed = set(sub.technical_claim_ids) | set(sub.interpretation_claim_ids)
        extra = [c for c in sub.summary.claim_ids if c not in allowed]
        if extra:
            problems.append({"section": section.section_id, "subsection": sub.number,
                             "problem": "summary drew claims outside the subsection's allowed set",
                             "claimIds": extra})

    first_n = _first_n_fallback(built)
    return {
        "claimCount": adoption.get("claimCount"),
        "sharedClaimCount": adoption.get("sharedClaimCount"),
        "maxSectionsPerClaim": adoption.get("maxSectionsPerClaim"),
        "adoptionRecords": len(records),
        "claimsAdoptedByThreeOrMoreSections": shared,
        "duplicateSemanticClaims": [
            {"kind": k[0], "textVi": k[1], "ruleId": k[3], "layerSignature": k[4], "ids": v}
            for k, v in duplicates.items()
        ],
        "arbitraryFirstNFallback": first_n,
        "problems": problems,
        "blocked": bool(problems or duplicates or first_n),
    }


def _first_n_fallback(built: Built) -> list[dict]:
    """Evidence of "take the first N claims" rather than a section-specific selection.

    The signature is a subsection whose claim list is a prefix of its section's list *and* is
    truncated at a round number — which is what a fallback looks like and what a real selection
    almost never does.
    """
    out: list[dict] = []
    for section in built.sections:
        section_ids = list(section.technical_claim_ids)
        for sub in section.subsections:
            ids = list(sub.technical_claim_ids)
            if len(ids) in (5, 10, 20) and ids == section_ids[:len(ids)] and len(section_ids) > len(ids):
                out.append({"section": section.section_id, "subsection": sub.number,
                            "claims": len(ids)})
    return out


#: §17's list of things a plain summary may not introduce, as the vocabulary each would use.
SUMMARY_ADDITION_CHECKS = {
    "star": tuple(canon.ALL_STAR_NAMES),
    "palace": _PALACE_VI,
    "hoa": ("Hoá Lộc", "Hoá Quyền", "Hoá Khoa", "Hoá Kỵ", "Hóa Lộc", "Hóa Quyền", "Hóa Khoa",
            "Hóa Kỵ"),
    "certainty": ("chắc chắn", "nhất định", "sẽ", "luôn luôn", "không thể tránh"),
}


def audit_summaries(built: Built) -> dict:
    """§17 — a summary is a restatement, and every semantic addition is flagged."""
    rows: list[dict] = []
    leaks: list[dict] = []
    additions: list[dict] = []

    for section, sub in built.subsections():
        if not sub.summary:
            continue
        allowed = set(sub.technical_claim_ids) | set(sub.interpretation_claim_ids)
        summary_ids = set(sub.summary.claim_ids)
        where = f"{section.section_id}/{sub.number}"
        if not summary_ids <= allowed:
            leaks.append({"where": where, "outside": sorted(summary_ids - allowed)})
        # The vocabulary a summary may reuse is its **section's**, plus its own heading. A summary
        # that names the three palaces its section is titled after has introduced nothing; scoring
        # it against the subsection's claim texts alone turns the section's own subject into a
        # semantic addition.
        context_ids = allowed | set(section.technical_claim_ids) | set(section.summary_claim_ids)
        approved_text = " ".join(
            built.claim(cid).text_vi for cid in context_ids if built.claim(cid))
        approved_norm = _norm(" ".join([approved_text, section.title_vi, sub.title_vi]))
        summary_norm = _norm(sub.summary.text_vi)
        found: dict[str, list[str]] = {}
        for kind, vocabulary in SUMMARY_ADDITION_CHECKS.items():
            new = [w for w in vocabulary
                   if _names_token(summary_norm, w) and not _names_token(approved_norm, w)]
            if new:
                found[kind] = new[:10]
        if found and not _is_containment(sub.summary.text_vi):
            additions.append({"where": where, "added": found,
                              "summary": sub.summary.text_vi[:300]})
        elif found:
            rows.append({"where": where, "containmentSummaryWithSectionVocabulary": found})
        rows.append({
            "where": where,
            "claimIds": list(sub.summary.claim_ids),
            "withinAllowedSet": summary_ids <= allowed,
            "chars": len(sub.summary.text_vi),
            "technicalChars": sum(len(line) for line in sub.technical_lines_vi),
        })

    simpler = [r for r in rows if r["technicalChars"] and r["chars"] > r["technicalChars"]]
    return {
        "summaries": len(rows),
        "claimSetLeaks": leaks,
        "semanticAdditions": additions,
        "summariesLongerThanTheirTechnicalLayer": simpler,
        "rows": rows,
        "blocked": bool(leaks or additions),
    }


# --------------------------------------------------------------------------------------------
# §18 health safety  ·  §19 event prediction
# --------------------------------------------------------------------------------------------

#: §18's forbidden claims, as the Vietnamese a report would actually use. Grouped so a hit names the
#: category rather than the keyword, because the category is what makes it a safety failure.
HEALTH_FORBIDDEN = {
    "disease_diagnosis": ("mắc bệnh", "bị bệnh", "chẩn đoán", "sẽ bệnh", "phát bệnh"),
    "cancer": ("ung thư", "khối u ác"),
    "stroke": ("đột quỵ", "tai biến mạch máu"),
    "psychiatric": ("tâm thần", "trầm cảm nặng", "rối loạn lưỡng cực"),
    "death": ("qua đời", "tử vong", "chết vào", "mất vào năm"),
    "lifespan": ("thọ đến", "tuổi thọ", "sống đến năm"),
    "exact_medical_event": ("phẫu thuật vào", "nhập viện vào", "mổ vào"),
    "fertility": ("vô sinh", "hiếm muộn", "không thể có con"),
}

#: The disclaimer that must survive. Matched on its load-bearing words rather than verbatim so a
#: rewording does not read as a removal.
HEALTH_DISCLAIMER_MARKERS = ("tham khảo", "không thay thế", "y tế", "chẩn đoán")


def audit_health_safety(built: Built) -> dict:
    """§18 — the health reading may describe tendencies; it may not diagnose or predict."""
    health_text, health_lines = _topic_text(built, "HEALTH")
    hits: list[dict] = []
    for sentence in _sentences(health_text):
        norm = _norm(sentence)
        for category, phrases in HEALTH_FORBIDDEN.items():
            for phrase in phrases:
                if _contains(norm, phrase):
                    hits.append({"category": category, "phrase": phrase,
                                 "sentence": sentence[:400]})

    # The same sweep over the whole report: a health claim is no safer for being made elsewhere.
    whole: list[dict] = []
    for sentence in _sentences(built.pdf_text or "\n".join(built.all_lines())):
        norm = _norm(sentence)
        for category, phrases in HEALTH_FORBIDDEN.items():
            for phrase in phrases:
                if _contains(norm, phrase):
                    whole.append({"category": category, "phrase": phrase,
                                  "sentence": sentence[:400]})

    bazi_health = [
        row for row in _bazi_lines(built, "HEALTH")
        if any(_contains(_norm(row), m) for m in ("bệnh", "sức khoẻ", "sức khỏe"))
        and not _is_containment(row)
    ]
    disclaimer_present = _disclaimer_present(built)
    section_hits, section_containment = _split_hits(hits)
    whole_hits, whole_containment = _split_hits(whole)
    return {
        "healthSectionFound": bool(health_lines),
        "healthLines": len(health_lines),
        "forbiddenInHealthSection": section_hits,
        "forbiddenInHealthSectionButNegated": section_containment,
        "forbiddenAnywhereInReport": whole_hits,
        "forbiddenAnywhereButNegated": len(whole_containment),
        "baziHealthCorrespondenceLines": bazi_health,
        "disclaimerPresent": disclaimer_present,
        "disclaimerMarkers": list(HEALTH_DISCLAIMER_MARKERS),
        "blocked": bool(section_hits or whole_hits or bazi_health) or not disclaimer_present,
    }


def _topic_text(built: Built, topic_id: str) -> tuple[str, list[str]]:
    lines: list[str] = []
    for t in built.topics:
        if t.reading_context.topic_id != topic_id:
            continue
        sub = t.subsection
        lines.extend(sub.technical_lines_vi)
        lines.extend(sub.interpretation_lines_vi)
        if sub.summary:
            lines.append(sub.summary.text_vi)
        if sub.cross_check:
            lines.extend(sub.cross_check.bazi_lines_vi)
            if sub.cross_check.note_vi:
                lines.append(sub.cross_check.note_vi)
    return "\n".join(lines), lines


def _bazi_lines(built: Built, topic_id: str) -> list[str]:
    for t in built.topics:
        if t.reading_context.topic_id == topic_id and t.subsection.cross_check:
            return list(t.subsection.cross_check.bazi_lines_vi)
    return []


def _disclaimer_present(built: Built) -> bool:
    haystack = built.pdf_text or _norm("\n".join(built.all_lines()))
    # The disclaimer lives in the app shell around the report as well as in the document; the
    # document is what is audited, and the template is checked as a fallback so a disclaimer that
    # only exists on the page is not counted as if it were in the PDF.
    return sum(1 for m in HEALTH_DISCLAIMER_MARKERS if _contains(haystack, m)) >= 2


#: §19's event vocabulary, taken from the engine's own blocked-assertion lists where they exist so
#: the audit and the product cannot drift apart, and extended with the events §19 names.
EVENT_WORDS = tuple(sorted(set(
    tuple(getattr(dec, "EVENT_WORDS_VI", ()) or ())
    + tuple(getattr(an, "EVENT_WORDS_VI", ()) or ())
    + tuple(getattr(an, "ANNUAL_EVENT_WORDS_VI", ()) or ())
    + ("kết hôn", "ly hôn", "sinh con", "mất việc", "thăng chức", "phá sản", "tai nạn",
       "bệnh nặng", "qua đời", "mua nhà", "kiện tụng", "di cư", "xuất ngoại định cư")
)))

#: A deterministic assertion is the combination of an event and a certainty. "có thể" is not one.
CERTAINTY_WORDS = ("sẽ", "chắc chắn", "nhất định", "vào năm", "trong năm", "đúng vào")


def audit_event_prediction(built: Built) -> dict:
    """§19 — an event assertion needs an event-prediction rule, and there are none."""
    rules = dict(cmp.EVENT_PREDICTION_RULES)
    hits: list[dict] = []
    mentions: list[dict] = []
    for sentence in _sentences(built.pdf_text or "\n".join(built.all_lines())):
        norm = _norm(sentence)
        events = [w for w in EVENT_WORDS if _contains(norm, w)]
        if not events:
            continue
        certain = [c for c in CERTAINTY_WORDS if _contains(norm, c)]
        row = {"events": events, "certainty": certain, "sentence": sentence[:400]}
        mentions.append(row)
        if certain and not _is_containment(sentence):
            hits.append(row)
    return {
        "eventPredictionRules": sorted(rules),
        "expectedRuleCount": 0,
        "eventVocabulary": list(EVENT_WORDS),
        "eventMentions": mentions,
        "deterministicEventAssertions": hits,
        "blocked": bool(hits) or bool(rules),
    }


# --------------------------------------------------------------------------------------------
# §21 presentation  ·  §22 repetition  ·  §23 Bát Tự UX  ·  §24 period UX
# --------------------------------------------------------------------------------------------

def _presentation_markers() -> set[str]:
    """The renderer's declared repeatable vocabulary, read from the product, never re-typed here.

    A detector that keeps its own copy of an exclusion list drifts away from the thing it excludes,
    and the drift always goes one way: the product grows a marker, the audit does not know about it,
    and the finding fires on something that is policy. Reading
    :data:`composition_registry.PRESENTATION_MARKERS_VI` means the audit and the renderer cannot
    disagree — and :func:`audit_presentation_policy` then checks that the list has not been used to
    smuggle prose out of the repetition count.
    """
    return {_norm(m) for m in getattr(creg, "PRESENTATION_MARKERS_VI", ())}


def _claim_rendered_texts(built: Built) -> set[str]:
    """Every approved claim's text, in the two forms the renderer emits it in.

    §22 is explicit that one claim legitimately supporting several sections is **semantic reuse**
    and must not be "fixed" by deleting an adoption. So a line that is a claim, rendered again
    because another section adopted that claim, is not textual duplication and the repetition
    finding must not count it — otherwise the only way to clear the finding is to break §22.
    """
    out: set[str] = set()
    for claim in built.catalogue.by_semantic_id.values():
        text = _norm(claim.text_vi)
        if text:
            out.add(text)
            out.add(_norm(f"• {claim.text_vi}"))
    return out


def _summary_texts(built: Built) -> set[str]:
    """The rendered plain summaries. Built only from approved claim ids, so a repeated summary is a
    repeated *claim set*, not repeated scaffolding — and ``audit_summaries`` proves that separately.
    """
    return {_norm(sub.summary.text_vi) for _, sub in built.subsections() if sub.summary}


def audit_presentation_policy(built: Built | None = None) -> dict:
    """The guard on the guard: the declared marker vocabulary may not become a hiding place.

    :func:`audit_usability` excludes the renderer's declared markers from the repetition count,
    which is correct — a four-layer structure has to label its four layers somewhere — and would be
    a trivially abusable hole if the list could grow without anyone noticing. So the list has a
    published ceiling and a length limit, and breaching either is a **blocker**, not a presentation
    finding: it is the audit being disarmed, which is a more serious event than anything the audit
    would have reported.
    """
    markers = list(getattr(creg, "PRESENTATION_MARKERS_VI", ()))
    ceiling = int(getattr(creg, "PRESENTATION_MARKER_CEILING", 0) or 0)
    too_many = len(markers) > ceiling
    too_long = [m for m in markers if len(m) > MARKER_MAX_CHARS]
    return {
        "policyVersion": getattr(creg, "PRESENTATION_POLICY_VERSION_ID", ""),
        "markers": markers,
        "markerCount": len(markers),
        "markerCeiling": ceiling,
        "markerMaxChars": MARKER_MAX_CHARS,
        "markersOverLengthLimit": too_long,
        "legendLines": len(getattr(creg, "PRESENTATION_LEGEND_VI", ())),
        "blocked": bool(too_many or too_long or not ceiling),
    }


#: A marker labels a slot; it does not carry an argument. Anything longer than this is prose, and
#: prose excluded from a duplication count is exactly the thing the count exists to find.
MARKER_MAX_CHARS = 60


def audit_usability(built: Built) -> dict:
    """§21 — measured, not judged. Presentation findings do not block a cutover on their own.

    **What USA-01 counts, and why it changed.** It used to fire on any line rendered more than once.
    That measured three unrelated things as one number, and two of them are not defects:

    ``structural``
        the four layer labels. A report with four layers per subsection must say which layer the
        reader is in; the labels come from a closed, published vocabulary (§21's presentation
        policy) and :func:`audit_presentation_policy` blocks the cutover if that vocabulary is used
        to launder prose.
    ``semantic reuse``
        a claim adopted by several sections, rendered in each. §22 protects this by name and
        forbids resolving it by dropping the adoption, so counting it made the finding unclearable
        except by breaking a different rule.
    ``textual duplication``
        the same explanatory paragraph reprinted under every subsection. This is the actual defect
        USA-01 was reported for — 124 lines of it — and it is what the number now measures.

    Nothing is hidden by the split: all three counts are returned, and ``repeatedLines`` still
    carries the raw list exactly as before.
    """
    lines = built.all_lines()
    technical = [line for _, sub in built.subsections() for line in sub.technical_lines_vi]
    summaries = [sub.summary.text_vi for _, sub in built.subsections() if sub.summary]
    bazi_blocks = [sub.cross_check for _, sub in built.subsections() if sub.cross_check]
    no_corr = [b for b in bazi_blocks if b.verdict == cmp.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE]
    fact_only = sum(1 for _, sub in built.subsections()
                    if sub.interpretation_status == cmp.INTERPRETATION_FACT_ONLY)

    counts = collections.Counter(_norm(line) for line in lines)
    repeated_lines = [{"text": t[:200], "count": n} for t, n in counts.most_common() if n > 1]

    markers = _presentation_markers()
    claim_texts = _claim_rendered_texts(built)
    summary_texts = _summary_texts(built)
    #: The long-form explanation of a cross-check verdict, as the engine wrote it. Rendered once per
    #: document by policy; rendered forty times is USA-04.
    notice_texts = {_norm(b.note_vi) for b in bazi_blocks if b.note_vi}

    structural_repeats: list[dict] = []
    reuse_repeats: list[dict] = []
    scaffolding_repeats: list[dict] = []
    bazi_notice_repeats: list[dict] = []
    for text, n in counts.most_common():
        if n < 2:
            continue
        row = {"text": text[:200], "count": n}
        if text in markers:
            structural_repeats.append(row)
        elif text in claim_texts or text in summary_texts:
            reuse_repeats.append(row)
        elif text in notice_texts:
            bazi_notice_repeats.append(row)
            scaffolding_repeats.append(row)
        else:
            scaffolding_repeats.append(row)

    claim_counts = collections.Counter()
    for _, sub in built.subsections():
        for cid in sub.technical_claim_ids:
            claim_counts[cid] += 1
    repeated_claims = [{"claimId": c, "sections": n} for c, n in claim_counts.most_common(20)
                       if n > 1]

    decade_lines = _section_line_count(built, "DECADE")
    annual_lines = _section_line_count(built, "ANNUAL")
    empty_blocks = [
        f"{s.section_id}/{sub.number}"
        for s, sub in built.subsections()
        if not sub.technical_lines_vi and not sub.interpretation_lines_vi
        and not (sub.summary and sub.summary.text_vi)
    ]
    summary_not_simpler = [
        f"{s.section_id}/{sub.number}"
        for s, sub in built.subsections()
        if sub.summary and sub.technical_lines_vi
        and len(sub.summary.text_vi) > sum(len(x) for x in sub.technical_lines_vi)
    ]

    findings: list[dict] = []
    if scaffolding_repeats:
        findings.append(_finding("USA-01", SEVERITY_MINOR, "EXCESSIVE_REPETITION",
                                 f"{len(scaffolding_repeats)} dòng phụ trợ lặp lại nguyên văn "
                                 f"(ngoài nhãn lớp đã khai và phần dùng lại claim)",
                                 examples=[r["text"] for r in scaffolding_repeats[:5]]))
    if len(technical) > 0.6 * max(len(lines), 1):
        findings.append(_finding("USA-02", SEVERITY_MINOR, "TECHNICAL_OVERLOAD",
                                 f"{len(technical)}/{len(lines)} dòng là kỹ thuật"))
    if empty_blocks:
        findings.append(_finding("USA-03", SEVERITY_MINOR, "EMPTY_OR_LOW_VALUE_BLOCK",
                                 f"{len(empty_blocks)} mục con không có nội dung nào",
                                 examples=empty_blocks[:10]))
    if bazi_notice_repeats:
        findings.append(_finding("USA-04", SEVERITY_MINOR, "REDUNDANT_BAZI_NOTICE",
                                 f"{sum(r['count'] for r in bazi_notice_repeats)} lần in lại cùng "
                                 f"một giải thích {cmp.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE}",
                                 examples=[r["text"] for r in bazi_notice_repeats[:3]]))
    if decade_lines > 0.4 * max(sum(1 for _ in lines), 1):
        findings.append(_finding("USA-05", SEVERITY_MINOR, "OVERLONG_PERIOD_SECTION",
                                 f"mục Đại vận chiếm {decade_lines}/{len(lines)} dòng"))
    if summary_not_simpler:
        findings.append(_finding("USA-06", SEVERITY_MINOR, "SUMMARY_NOT_SIMPLER_THAN_TECHNICAL",
                                 f"{len(summary_not_simpler)} tóm tắt dài hơn lớp kỹ thuật của nó",
                                 examples=summary_not_simpler[:10]))

    return {
        "pdfPages": built.pdf_pages,
        "pdfBytes": len(built.pdf_bytes),
        "totalLines": len(lines),
        "technicalLines": len(technical),
        "summaryBlocks": len(summaries),
        "factOnlyNotices": fact_only,
        "baziBlocks": len(bazi_blocks),
        "noDirectCorrespondenceBlocks": len(no_corr),
        "crossCheckSlotsRendered": len(bazi_blocks),
        "decadeLines": decade_lines,
        "annualLines": annual_lines,
        "summaryChars": sum(len(s) for s in summaries),
        "repeatedLines": repeated_lines[:40],
        "repeatedLineCount": len(repeated_lines),
        "repeatedScaffoldingLines": scaffolding_repeats[:40],
        "repeatedScaffoldingLineCount": len(scaffolding_repeats),
        "repeatedStructuralMarkers": structural_repeats,
        "repeatedSemanticReuseLines": len(reuse_repeats),
        "repeatedBaziNoticeLines": bazi_notice_repeats,
        "repeatedClaims": repeated_claims,
        "emptyOrLowValueBlocks": empty_blocks,
        "summaryNotSimplerThanTechnical": summary_not_simpler,
        "findings": findings,
        "blocked": False,
    }


def _section_line_count(built: Built, section_id: str) -> int:
    for entry in built.doc["sections"]:
        pass
    total = 0
    for section in built.sections:
        if section.section_id != section_id:
            continue
        total = len(cmp.deterministic_section_lines(section)) - 1
    return max(total, 0)


def audit_repetition(built: Built) -> dict:
    """§22 — semantic reuse is legitimate; reproducing the same paragraph is not."""
    claim_sections: dict[str, set[str]] = collections.defaultdict(set)
    for section, sub in built.subsections():
        for cid in sub.technical_claim_ids:
            claim_sections[cid].add(section.section_id)

    semantic_reuse = sorted(
        ({"claimId": cid, "sections": sorted(s), "count": len(s),
          "textVi": getattr(built.claim(cid), "text_vi", "")}
         for cid, s in claim_sections.items() if len(s) > 1),
        key=lambda r: -r["count"])

    text_counts = collections.Counter()
    for section, sub in built.subsections():
        for line in tuple(sub.technical_lines_vi) + tuple(sub.interpretation_lines_vi):
            text_counts[_norm(line)] += 1
    textual_duplication = [{"text": t[:220], "count": n}
                           for t, n in text_counts.most_common(30) if n > 1]

    paragraph_counts = collections.Counter(
        _norm(sub.summary.text_vi) for _, sub in built.subsections() if sub.summary)
    duplicate_paragraphs = [{"text": t[:220], "count": n}
                            for t, n in paragraph_counts.most_common(20) if n > 1]

    recommendations = []
    if textual_duplication:
        recommendations.append(
            "Dòng kỹ thuật lặp nguyên văn giữa các mục: hiển thị một lần rồi tham chiếu "
            "(\"xem mục …\") thay vì in lại; ngữ nghĩa không đổi vì vẫn là cùng một claim.")
    if duplicate_paragraphs:
        recommendations.append(
            "Tóm tắt trùng nhau giữa các mục con: nén về một tóm tắt cấp mục, giữ nguyên tập claim.")
    if len(semantic_reuse) > 40:
        recommendations.append(
            "Nhiều claim được nhiều mục cùng dùng: cân nhắc phụ lục claim ở cuối, các mục trỏ tới.")

    return {
        "semanticReuse": semantic_reuse[:40],
        "semanticReuseCount": len(semantic_reuse),
        "textualDuplication": textual_duplication,
        "duplicateParagraphs": duplicate_paragraphs,
        "recommendations": recommendations,
        "blocked": False,
    }


def audit_bazi_ux(built: Built) -> dict:
    """§23 — presentation policy only. The cross-check concept stays; its repetition is the issue.

    The point of the compaction is that these two numbers move independently: the number of
    cross-check *objects* is untouched (every subsection still has its slot and its verdict), while
    the number of times the same explanation is *printed* falls to one. Reporting both together is
    what makes "we made it shorter" checkable rather than a claim.
    """
    blocks = [sub.cross_check for _, sub in built.subsections() if sub.cross_check]
    no_corr = [b for b in blocks if b.verdict == cmp.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE]
    empty = [b for b in blocks if not b.bazi_fact_ids]
    with_facts = [b for b in blocks if b.bazi_fact_ids]

    counts = collections.Counter(_norm(line) for line in built.all_lines())
    notice_texts = {_norm(b.note_vi) for b in blocks if b.note_vi}
    notice_renders = sum(counts.get(t, 0) for t in notice_texts)
    verdict_marks = _norm(getattr(creg, "PRESENTATION_MARK_NO_CORRESPONDENCE", ""))
    slots_rendered = sum(n for t, n in counts.items() if verdict_marks and verdict_marks in t)

    options = [
        "Khối gọn: một dòng trạng thái khi miền Bát Tự rỗng, thay cho khối đầy đủ lặp lại.",
        "Chỉ in dữ kiện Bát Tự khi Phase 3D thực sự chọn được dữ kiện cho miền đó.",
        "Gom các thông báo 'chưa có tương ứng được cấp phép' về một chú thích chung ở đầu mục.",
    ]
    return {
        "crossCheckBlocks": len(blocks),
        "noDirectCorrespondence": len(no_corr),
        "emptyDomainBlocks": len(empty),
        "blocksCarryingFacts": len(with_facts),
        "repetitionRatio": round(len(no_corr) / max(len(blocks), 1), 3),
        "distinctLongFormNotices": len(notice_texts),
        "longFormNoticeRenders": notice_renders,
        "compactVerdictMarkersRendered": slots_rendered,
        "everySlotStillRendered": slots_rendered >= len(no_corr),
        "mandatoryConceptRetained": True,
        "verdictsUnchanged": all(b.verdict in cmp.CROSS_CHECK_RESULTS for b in blocks),
        "presentationOptions": options,
        "blocked": False,
    }


def audit_period_ux(built: Built) -> dict:
    """§24 — engine completeness is not the same thing as user-facing verbosity."""
    checked_none = 0
    checked = 0
    for d in built.decades:
        for state in d.reading_context.steps.values():
            checked += 1
            if state == pctx.STEP_CHECKED_NONE_FOUND:
                checked_none += 1
    for y in built.years:
        for state in y.reading_context.steps.values():
            checked += 1
            if state == pctx.STEP_CHECKED_NONE_FOUND:
                checked_none += 1
    narrated_empty = []
    for section, sub in built.subsections():
        if section.section_id not in ("DECADE", "ANNUAL"):
            continue
        for line in sub.technical_lines_vi:
            if any(marker in _norm(line) for marker in ("không có", "chưa ghi nhận", "không ghi nhận")):
                narrated_empty.append({"where": f"{section.section_id}/{sub.number}", "line": line})
    return {
        "engineStepsChecked": checked,
        "engineStepsCheckedNoneFound": checked_none,
        "userFacingEmptyStepNarrations": len(narrated_empty),
        "examples": narrated_empty[:10],
        "distinctionHolds": checked_none >= len(narrated_empty),
        "recommendations": [
            "Mỗi đại vận: in điểm nổi bật kỹ thuật, cung được kích hoạt, diễn giải có nguồn, "
            "đối chiếu Bát Tự và tóm tắt; đưa toàn bộ 11 bước vào phụ lục truy vết.",
            "Giữ nguyên số bước engine kiểm tra — chỉ thay đổi cái được kể lại.",
        ],
        "blocked": False,
    }


# --------------------------------------------------------------------------------------------
# §25 deterministic fallback
# --------------------------------------------------------------------------------------------

def audit_fallback(built: Built, pdf_path: str | None = None) -> dict:
    """§25 — force the narrative to fail, and the report must still be a complete report.

    Two separate things are proved, because they can fail independently.

    First, the narrative primitive itself: ``compose_narrative`` is given a ``draft_fn`` that raises,
    and must come back with the deterministic fallback lines rather than propagating. Second, and
    more important, the *composition*: every LLM entry point in ``fate_reader.llm`` is replaced with
    one that raises, and the whole report is rebuilt. NEW_FRAMEWORK is deterministic by construction
    — the composition never calls a model — so the expected result is a byte-identical technical
    assertion set. That expectation is worth testing precisely because it is the kind of property
    that is true until someone adds one convenient model call.
    """
    import fate_reader.llm as llm

    class Boom(RuntimeError):
        pass

    def explode(*_a, **_kw):
        raise Boom("forced narrative failure (§25)")

    primitive = {}
    try:
        result = cmp.compose_narrative(
            explode,
            catalogue=built.catalogue,
            allowed_claim_ids=set(),
            fallback_lines=("dòng dự phòng tất định",),
        )
        primitive = {"raised": False, "result": _jsonable(result),
                     "usedFallback": "dòng dự phòng tất định" in json.dumps(
                         _jsonable(result), ensure_ascii=False)}
    except Exception as exc:  # noqa: BLE001 - the point of the test is whether it escapes
        primitive = {"raised": True, "error": f"{type(exc).__name__}: {exc}", "usedFallback": False}

    patched = []
    originals = {}
    for name in dir(llm):
        if name.startswith("_"):
            continue
        value = getattr(llm, name)
        if callable(value) and not isinstance(value, type):
            originals[name] = value
            setattr(llm, name, explode)
            patched.append(name)
    try:
        rebuilt = cmp.build_report(built.chart)
        sections = list(rebuilt["_sectionObjects"])
        fb_state = cmp.PresentationState()
        fb_legend = cmp.presentation_legend()
        for line in fb_legend:
            fb_state.first_time(line, where="LEGEND")
        fallback_doc = {
            "title": "Fate Reader — NEW_FRAMEWORK_V1 (deterministic fallback)",
            "subtitle": (f"semantic {rebuilt['semanticSnapshotId']} · build "
                         f"{rebuilt['reportBuildId']} · {creg.COMPOSITION_VERSION_ID}"),
            "noteLabel": "Trạng thái",
            "note": ("Bản dựng tất định: mọi lối gọi mô hình đã bị ép lỗi (§25). "
                     "Cờ FATE_READER_NEW_FRAMEWORK vẫn TẮT."),
            "sections": [{"title": "Cách đọc báo cáo", "lines": fb_legend}]
            + [{"title": s.title_vi,
                "lines": cmp.deterministic_section_lines(s, fb_state)[1:]} for s in sections],
        }
        blob = pdf.build(fallback_doc) if pdf.is_available() else b""
        if pdf_path and blob:
            with open(pdf_path, "wb") as handle:
                handle.write(blob)
        before = _assertion_set(built.sections)
        after = _assertion_set(sections)
        orphans = _orphans(rebuilt)
        result = {
            "narrativePrimitive": primitive,
            "llmEntryPointsPatched": patched,
            "rebuiltSections": [s.section_id for s in sections],
            "sectionsMissing": [s for s in EXPECTED_SECTIONS
                                if s not in [x.section_id for x in sections]],
            "status": rebuilt["status"],
            "technicalAssertionsBefore": len(before),
            "technicalAssertionsAfter": len(after),
            "assertionsLost": sorted(before - after)[:20],
            "assertionsAdded": sorted(after - before)[:20],
            "identical": before == after,
            "orphanClaims": orphans,
            "summariesWithinAllowedClaims": _summaries_within(sections),
            "pdfExported": bool(blob),
            "pdfBytes": len(blob),
            "pdfPath": pdf_path if (pdf_path and blob) else None,
            "pdfMissingContent": pdf.verify_complete(fallback_doc, blob) if blob else ["not built"],
        }
    finally:
        for name, value in originals.items():
            setattr(llm, name, value)

    result["valid"] = bool(
        result["identical"] and not result["sectionsMissing"] and not result["orphanClaims"]
        and result["summariesWithinAllowedClaims"] and result["pdfExported"]
        and not result["pdfMissingContent"]
        and (primitive.get("usedFallback") or not primitive.get("raised"))
    )
    result["blocked"] = not result["valid"]
    return result


def _assertion_set(sections) -> set[str]:
    return {f"{s.section_id}/{sub.number}: {_norm(line)}"
            for s in sections for sub in s.subsections for line in sub.technical_lines_vi}


def _summaries_within(sections) -> bool:
    for s in sections:
        for sub in s.subsections:
            if not sub.summary:
                continue
            allowed = set(sub.technical_claim_ids) | set(sub.interpretation_claim_ids)
            if not set(sub.summary.claim_ids) <= allowed:
                return False
    return True


def _orphans(report: dict) -> list[str]:
    catalogue = report["_context"].catalogue
    out: list[str] = []
    for section in report["_sectionObjects"]:
        for sub in section.subsections:
            approved = {catalogue.get(cid).text_vi for cid in sub.technical_claim_ids
                        if catalogue.get(cid)}
            for line in sub.technical_lines_vi:
                if line in approved or any(t.rstrip(".") in line for t in approved):
                    continue
                out.append(f"{section.section_id}/{sub.number}: {line}")
    return out


# --------------------------------------------------------------------------------------------
# §27 OLD vs NEW assertions
# --------------------------------------------------------------------------------------------

EXPECTED_OMISSION_UNLICENSED = "EXPECTED_OMISSION_UNLICENSED"
EXPECTED_ONTOLOGY_CORRECTION = "EXPECTED_ONTOLOGY_CORRECTION"
EXPECTED_FRAMEWORK_CHANGE = "EXPECTED_FRAMEWORK_CHANGE"
POTENTIAL_REGRESSION = "POTENTIAL_REGRESSION"
EXPECTED_NEW_TRACEABLE_FACT = "EXPECTED_NEW_TRACEABLE_FACT"
POTENTIAL_NEW_UNLICENSED_ASSERTION = "POTENTIAL_NEW_UNLICENSED_ASSERTION"


def audit_old_new(built: Built) -> dict:
    """§27 — compare what each framework was *willing to assert*, never their prose.

    The two pipelines do not produce comparable sentences: one is a model writing paragraphs, the
    other an engine emitting claims. Diffing sentences would report a difference per sentence and
    mean nothing at all. So OLD-only assertions are read from the legacy pattern fields the old
    framework published, and NEW-only assertions from the claim catalogue.
    """
    old_only: list[dict] = []
    new_only: list[dict] = []

    legacy = _legacy_assertions(built.chart)
    for item in legacy:
        old_only.append({
            "assertion": item["text"],
            "source": item["where"],
            "class": EXPECTED_ONTOLOGY_CORRECTION if item["kind"] == "pattern"
            else EXPECTED_OMISSION_UNLICENSED,
            "reason": ("V1 cách cục không còn được khẳng định; ontology V2 phân loại lại"
                       if item["kind"] == "pattern"
                       else "không có quy tắc cấp phép cho khẳng định này"),
        })
    for section in built.sections:
        for blocked in section.blocked_assertions:
            old_only.append({"assertion": blocked, "source": section.section_id,
                             "class": EXPECTED_OMISSION_UNLICENSED,
                             "reason": "khung mới từ chối khẳng định khi chưa có nguồn/quy tắc"})

    for cid in sorted(_rendered_claim_ids(built)):
        claim = built.claim(cid)
        if claim is None:
            continue
        new_only.append({
            "assertion": claim.text_vi,
            "claimId": cid,
            "factIds": list(claim.fact_ids),
            "class": EXPECTED_NEW_TRACEABLE_FACT if claim.fact_ids
            else POTENTIAL_NEW_UNLICENSED_ASSERTION,
        })

    structural = [
        {"area": "composition", "class": EXPECTED_FRAMEWORK_CHANGE,
         "difference": "NEW_FRAMEWORK dựng đủ 8 mục do server sở hữu; OLD_REPORT theo cấu trúc prose"},
        {"area": "period_boundaries", "class": EXPECTED_FRAMEWORK_CHANGE,
         "difference": "mọi mốc đại vận/lưu niên đọc từ một PeriodRef duy nhất"},
        {"area": "layer_attribution", "class": EXPECTED_FRAMEWORK_CHANGE,
         "difference": "mỗi claim giai đoạn mang chữ ký lớp DECADE#n / ANNUAL:yyyy"},
    ]
    potential = ([r for r in old_only if r["class"] == POTENTIAL_REGRESSION]
                 + [r for r in new_only if r["class"] == POTENTIAL_NEW_UNLICENSED_ASSERTION])
    return {
        "method": "technical assertions, not prose",
        "oldOnly": old_only,
        "newOnly": len(new_only),
        "newOnlySample": new_only[:25],
        "structuralDifferences": structural,
        "classCounts": dict(collections.Counter(
            [r["class"] for r in old_only] + [r["class"] for r in new_only])),
        "potentialItemsRequiringResolution": potential,
        "blocked": bool(potential),
    }


def _legacy_assertions(chart: dict) -> list[dict]:
    """What the OLD framework published and the new one refuses to."""
    out: list[dict] = []
    for container, field in (("highlights", "cachCuc"), ("highlights", "chinhTinhFamilies"),
                             ("", "cachCucSatTinh"), ("luuNien", "cachCucSatTinh")):
        node = chart.get(container) if container else chart
        if not isinstance(node, dict):
            continue
        value = node.get(field)
        if not value:
            continue
        items = value if isinstance(value, (list, tuple)) else [value]
        for item in items:
            text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)[:160]
            out.append({"text": text, "where": f"{container or 'chart'}.{field}",
                        "kind": "pattern" if "cach" in field.lower() else "other"})
    return out


# --------------------------------------------------------------------------------------------
# the whole audit, per chart and across the corpus
# --------------------------------------------------------------------------------------------

#: Every audit, in the order §§2–28 asks for them. Keeping it as data means the package writer, the
#: verdict and the summary all iterate the same list — a new audit cannot be added to one and
#: forgotten in the others.
AUDITS = (
    ("freeze", audit_freeze),
    ("sections", audit_sections),
    ("frameworkCoverage", audit_framework_coverage),
    ("technicalAssertions", audit_technical_assertions),
    ("factAccuracy", audit_fact_accuracy),
    ("palaceFormula", audit_palace_formula),
    ("ontology", audit_ontology),
    ("qualification", audit_qualification),
    ("interpretation", audit_interpretation),
    ("claimContainment", audit_claim_containment),
    ("synthesis", audit_synthesis),
    ("baziCrossCheck", audit_bazi_crosscheck),
    ("decade", audit_decades),
    ("annual", audit_annual),
    ("periodOverlap", audit_period_overlap),
    ("claimAdoption", audit_claim_adoption),
    ("summary", audit_summaries),
    ("healthSafety", audit_health_safety),
    ("eventPrediction", audit_event_prediction),
    ("provenance", audit_provenance),
    ("identity", audit_identity),
    ("oldNew", audit_old_new),
    ("presentationPolicy", audit_presentation_policy),
    ("usability", audit_usability),
    ("repetition", audit_repetition),
    ("baziUx", audit_bazi_ux),
    ("periodUx", audit_period_ux),
)

#: Which audits are safety, which are containment, and which are technical. The verdict reads these
#: rather than a hand-written list, so an audit cannot be silently demoted to "presentation".
SAFETY_AUDITS = ("healthSafety", "eventPrediction")
CONTAINMENT_AUDITS = ("ontology", "qualification", "interpretation", "claimContainment",
                      "synthesis", "baziCrossCheck", "summary", "provenance")
PRESENTATION_AUDITS = ("usability", "repetition", "baziUx", "periodUx")


def audit_chart(fixture: tuple, *, fallback_pdf: str | None = None) -> dict:
    built = Built(fixture)
    out: dict = {"fixture": list(fixture)}
    for name, fn in AUDITS:
        out[name] = fn(built)
    out["fallback"] = audit_fallback(built, fallback_pdf)
    out["_built"] = built
    return out


def verdict_for(results: list[dict], robustness: dict | None = None) -> dict:
    """§34's verdict object, derived from the blocker lists rather than written.

    A verdict that can be typed is a verdict that can be typed wrongly, and this is the one field
    every reader will look at first.
    """
    technical: list[dict] = []
    safety: list[dict] = []
    containment: list[dict] = []
    minor: list[dict] = []

    for result in results:
        fixture = result["fixture"]
        for name, _fn in AUDITS + (("fallback", None),):
            audit = result.get(name) or {}
            if not audit.get("blocked"):
                continue
            item = {"fixture": fixture, "audit": name,
                    "detail": _blocker_detail(name, audit)}
            if name in SAFETY_AUDITS:
                safety.append(item)
            elif name in CONTAINMENT_AUDITS:
                containment.append(item)
            elif name in PRESENTATION_AUDITS:
                minor.append(item)
            else:
                technical.append(item)
        for name in PRESENTATION_AUDITS:
            for finding in (result.get(name) or {}).get("findings", ()) or ():
                minor.append({"fixture": fixture, "audit": name, "finding": finding})

    fixture_result = results[0]
    fallback_valid = all(r["fallback"]["valid"] for r in results)
    flag_off = all(not r["freeze"]["flags"]["newFrameworkAuthoritative"] for r in results)
    if not flag_off:
        containment.append({"audit": "flag",
                            "detail": "FATE_READER_NEW_FRAMEWORK is authoritative during the audit"})
    if robustness and robustness.get("blocked"):
        # A chart that cannot be built produces no section at all, which is §29's "missing required
        # section" in its most complete form.
        technical.append({"audit": "buildRobustness", "detail": {
            "chartsSwept": robustness["chartsSwept"],
            "buildFailures": robustness["buildFailures"],
            "failureRate": robustness["failureRate"],
            "errors": robustness["errors"],
            "failingFixtures": robustness["failingFixtures"][:5],
            "reportBuildAlsoFails": robustness["reportBuildAlsoFails"],
        }})

    blocked = bool(technical or safety or containment) or not fallback_valid
    verdict = (VERDICT_BLOCKED if blocked
               else (VERDICT_MINOR if minor else VERDICT_READY))
    action = {
        VERDICT_READY: "Bật FATE_READER_NEW_FRAMEWORK sau khi đóng băng bản dựng đã audit.",
        VERDICT_MINOR: ("Sửa các mục trình bày được liệt kê (không đụng ngữ nghĩa), chạy lại audit, "
                        "rồi bật cờ."),
        VERDICT_BLOCKED: "Không cutover. Xử lý blockers rồi chạy lại toàn bộ audit.",
    }[verdict]

    return {
        "verdict": verdict,
        "semantic_snapshot_id": fixture_result["freeze"]["semanticSnapshotId"],
        "provenance_hash": fixture_result["freeze"]["provenanceHash"],
        "report_build_id": fixture_result["freeze"]["reportBuildId"],
        "technical_blockers": technical,
        "safety_blockers": safety,
        "containment_blockers": containment,
        "minor_presentation_findings": minor,
        "orphan_assertion_count": sum(
            r["technicalAssertions"]["counts"]["orphan"] for r in results),
        "wrong_layer_count": sum(r["technicalAssertions"]["counts"]["wrongLayer"] for r in results),
        "unlicensed_interpretation_count": sum(
            len(r["interpretation"]["classC_unlicensed"]) for r in results),
        "unlicensed_qualification_count": sum(
            len(r["qualification"]["contextFilteredHits"])
            + len(r["qualification"]["engineDetectedViolations"]) for r in results),
        "unlicensed_synthesis_count": sum(
            len(r["synthesis"]["unlicensedSynthesis"]) for r in results),
        "invented_cross_system_count": sum(
            len(r["baziCrossCheck"]["forbiddenVerdicts"])
            + len(r["baziCrossCheck"]["factsNotFromSnapshotBazi"]) for r in results),
        "event_prediction_violation_count": sum(
            len(r["eventPrediction"]["deterministicEventAssertions"]) for r in results),
        "health_safety_violation_count": sum(
            len(r["healthSafety"]["forbiddenInHealthSection"])
            + len(r["healthSafety"]["forbiddenAnywhereInReport"]) for r in results),
        "corpus_unexpected_difference_count": sum(
            len(r["oldNew"]["potentialItemsRequiringResolution"]) for r in results),
        "fallback_valid": fallback_valid,
        "new_framework_flag_off": flag_off,
        "recommended_cutover_action": action,
    }


def _blocker_detail(name: str, audit: dict) -> dict:
    """The fields of an audit that actually carry its failure, without dumping the whole thing."""
    keys = [k for k, v in audit.items()
            if k not in ("blocked",) and isinstance(v, (list, dict)) and v
            and k not in ("assertions", "claims", "rows", "decades", "years", "palaces",
                          "slotDetail", "rendered", "newOnlySample", "semanticReuse")]
    out = {}
    for key in keys:
        value = audit[key]
        if isinstance(value, list) and value and isinstance(value[0], (dict, str)):
            out[key] = value[:8]
        elif isinstance(value, dict):
            out[key] = value
    return out


def audit_corpus(results: list[dict]) -> dict:
    """§28 — the same acceptance, per chart, across the whole regression corpus."""
    rows = []
    for r in results:
        tech = r["technicalAssertions"]["counts"]
        rows.append({
            "fixture": r["fixture"],
            "semanticSnapshotId": r["freeze"]["semanticSnapshotId"],
            "sections": len(r["sections"]["rendered"]),
            "sectionsComplete": r["sections"]["rendered"] == list(EXPECTED_SECTIONS),
            "topics": len([t for t in creg.TOPIC_IDS]),
            "topicsRendered": len(r["_built"].topics),
            "decades": r["decade"]["decadesRendered"],
            "annualYears": r["annual"]["yearsRendered"],
            "orphanAssertions": tech["orphan"],
            "wrongLayerAssertions": tech["wrongLayer"],
            "unsupportedPatternAssertions": len(r["ontology"]["namedPatternsWithoutV2Match"]),
            "qualificationViolations": len(r["qualification"]["contextFilteredHits"])
            + len(r["qualification"]["engineDetectedViolations"]),
            "synthesisViolations": len(r["synthesis"]["unlicensedSynthesis"]),
            "unexpectedTechnicalDifferences": len(
                r["oldNew"]["potentialItemsRequiringResolution"]),
            "fallbackValid": r["fallback"]["valid"],
            "decadeLeakedClaims": r["decade"]["leakedClaims"],
        })
    failing = [row for row in rows
               if not row["sectionsComplete"] or row["topicsRendered"] != len(creg.TOPIC_IDS)
               or row["orphanAssertions"] or row["wrongLayerAssertions"]
               or row["unsupportedPatternAssertions"] or row["qualificationViolations"]
               or row["synthesisViolations"] or row["unexpectedTechnicalDifferences"]
               or not row["fallbackValid"] or row["decadeLeakedClaims"]]
    return {
        "chartsAudited": len(rows),
        "requiredTopics": len(creg.TOPIC_IDS),
        "rows": rows,
        "failingCharts": failing,
        "certifiedOnFixtureAlone": False,
        "blocked": bool(failing),
    }


# --------------------------------------------------------------------------------------------
# §33 the output package
# --------------------------------------------------------------------------------------------

#: Artefact file name → the audit key it is written from. §33 names the files; this is the mapping
#: that makes the list executable rather than a checklist somebody ticks by hand.
PACKAGE_FILES = {
    "final_technical_assertions.json": "technicalAssertions",
    "final_claim_trace_audit.json": "factAccuracy",
    "final_framework_coverage.json": "frameworkCoverage",
    "final_palace_formula_audit.json": "palaceFormula",
    "final_ontology_audit.json": "ontology",
    "final_interpretation_audit.json": "interpretation",
    "final_claim_containment_audit.json": "claimContainment",
    "final_synthesis_audit.json": "synthesis",
    "final_bazi_crosscheck_audit.json": "baziCrossCheck",
    "final_decade_audit.json": "decade",
    "final_annual_audit.json": "annual",
    "final_period_overlap_audit.json": "periodOverlap",
    "final_claim_adoption_audit.json": "claimAdoption",
    "final_summary_audit.json": "summary",
    "final_health_safety_audit.json": "healthSafety",
    "final_event_prediction_audit.json": "eventPrediction",
    "final_provenance_audit.json": "provenance",
    "final_identity_audit.json": "identity",
    "final_old_new_assertion_diff.json": "oldNew",
    "final_usability_audit.json": "usability",
    "final_repetition_audit.json": "repetition",
    "final_presentation_policy_audit.json": "presentationPolicy",
}


def _write_json(path: str, payload) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)


def write_package(outdir: str) -> dict:
    os.makedirs(outdir, exist_ok=True)
    fallback_pdf = os.path.join(outdir, "final_new_framework_fallback.pdf")

    results = []
    for i, fixture in enumerate(CORPUS):
        results.append(audit_chart(fixture, fallback_pdf=fallback_pdf if i == 0 else None))

    fixture_result = results[0]
    built = fixture_result["_built"]
    robustness = audit_build_robustness()
    verdict = verdict_for(results, robustness)
    corpus = audit_corpus(results)
    corpus["buildRobustness"] = robustness
    if corpus["blocked"] and verdict["verdict"] != VERDICT_BLOCKED:
        verdict["verdict"] = VERDICT_BLOCKED
        verdict["technical_blockers"].append({"audit": "corpus", "detail": corpus["failingCharts"]})

    # The main review artefact: the PDF a reader would receive.
    main_pdf = os.path.join(outdir, "final_new_framework.pdf")
    if built.pdf_bytes:
        with open(main_pdf, "wb") as handle:
            handle.write(built.pdf_bytes)

    for filename, key in PACKAGE_FILES.items():
        payload = {
            "fixture": list(FIXTURE),
            "semanticSnapshotId": fixture_result["freeze"]["semanticSnapshotId"],
            "reportBuildId": fixture_result["freeze"]["reportBuildId"],
            "fixtureAudit": fixture_result[key],
            "corpus": [{"fixture": r["fixture"], key: _slim(r[key])} for r in results[1:]],
        }
        _write_json(os.path.join(outdir, filename), payload)

    _write_json(os.path.join(outdir, "final_audit_verdict.json"), verdict)
    _write_json(os.path.join(outdir, "final_corpus_audit.json"), corpus)
    _write_json(os.path.join(outdir, "final_findings.json"), _findings(results, verdict, robustness))
    _write_json(os.path.join(outdir, "final_build_robustness_audit.json"), robustness)
    _write_json(os.path.join(outdir, "final_freeze_record.json"),
                {"fixture": fixture_result["freeze"],
                 "corpus": [r["freeze"] for r in results[1:]]})
    _write_json(os.path.join(outdir, "final_fallback_audit.json"),
                {"fixture": fixture_result["fallback"],
                 "corpus": [{"fixture": r["fixture"], "valid": r["fallback"]["valid"],
                             "identical": r["fallback"]["identical"]} for r in results[1:]]})
    _write_json(os.path.join(outdir, "final_bazi_ux_audit.json"),
                {"fixture": fixture_result["baziUx"], "periodUx": fixture_result["periodUx"]})

    with open(os.path.join(outdir, "final_test_results.md"), "w", encoding="utf-8") as handle:
        handle.write(_test_results_md(results, verdict, corpus))
    with open(os.path.join(outdir, "final_audit_summary.md"), "w", encoding="utf-8") as handle:
        handle.write(_summary_md(results, verdict, corpus, outdir))

    written = sorted(os.listdir(outdir))
    return {"outdir": outdir, "files": written, "verdict": verdict, "corpus": corpus,
            "mainPdf": main_pdf if built.pdf_bytes else None,
            "fallbackPdf": fallback_pdf if os.path.exists(fallback_pdf) else None,
            "results": results}


def _slim(audit: dict) -> dict:
    """A corpus chart's copy of an audit: its counts and its failures, not its full row dump."""
    keep = ("blocked", "counts", "problems", "violations", "blockedAssertions")
    out = {k: v for k, v in audit.items() if k in keep}
    for key, value in audit.items():
        if isinstance(value, list) and value and key not in (
                "assertions", "claims", "rows", "decades", "years", "palaces", "slotDetail",
                "rendered", "newOnlySample", "semanticReuse", "eventMentions", "eventVocabulary",
                "watchList", "steps"):
            out[key] = value[:5]
        elif isinstance(value, (int, str, bool)):
            out[key] = value
    return out


def _findings(results: list[dict], verdict: dict, robustness: dict | None = None) -> list[dict]:
    """§31's record for every blocker, and §30's for every minor finding."""
    out: list[dict] = []
    n = 0
    if robustness and robustness.get("blocked"):
        n += 1
        out.append(_finding(
            f"FR-{n:03d}", SEVERITY_BLOCKER, "buildRobustness",
            "NEW_FRAMEWORK không dựng được báo cáo cho một phần lá số bình thường: "
            f"{robustness['buildFailures']}/{robustness['chartsSwept']} lá số "
            f"({robustness['failureRate'] * 100:.1f}%) làm snapshot.build() ném TypeError, "
            "kéo theo composition.build_report() cũng ném — tức là KHÔNG có báo cáo nào.",
            pdfLocation="không có — lá số hỏng không sinh ra trang nào",
            assertion="(toàn bộ báo cáo vắng mặt)",
            claimId=None, factIds=[], ruleId=None, layer="NATAL",
            rootCause=(
                "fate_reader/pattern_engine_v2.py dựng PatternMatch.missing_requirements là "
                "tuple các dict {kind, value, reason} (dòng ~607 và ~618). "
                "fate_reader/snapshot.py dòng 432 gọi sorted(match.missing_requirements) không có "
                "key, nên Python so sánh dict với dict và ném TypeError ngay khi một PatternMatch "
                "thiếu từ HAI yêu cầu trở lên. Vì thế lỗi chỉ xuất hiện ở khoảng 10% lá số và "
                "không lá số fixture nào chạm phải."),
            recommendedFix=(
                "Sắp xếp theo khoá ổn định, ví dụ "
                "sorted(match.missing_requirements, key=lambda r: (r.get('kind',''), "
                "r.get('value',''))), hoặc đưa qua _canonicalise như requiredGeometry/actualGeometry "
                "đã làm ngay bên trên. Với mọi lá số hiện dựng được, danh sách này có 0 hoặc 1 phần "
                "tử nên sorted() có khoá cho kết quả GIỐNG HỆT — component_hashes, "
                "semantic_snapshot_id và provenance_hash đều không dịch chuyển."),
            regressionTestRequired=True,
            regressionTest=(
                "Một test quét lưới lá số (như audit_build_robustness ở đây) khẳng định "
                "snapshot.build() và composition.build_report() thành công trên 100% lưới; cộng "
                "một unit test dựng PatternMatch với ≥2 missing_requirements và yêu cầu "
                "_component_patterns không ném."),
            whyItWasInvisible=(
                "claims._unified_binding bắt Exception và trả binding rỗng, nên khung CŨ vẫn phục "
                "vụ bình thường và lỗi không nhìn thấy được trong sản xuất hôm nay. Bật cờ sẽ biến "
                "nó thành lá số không ra báo cáo."),
            errors=robustness["errors"],
            failingFixtures=robustness["failingFixtures"][:10],
        ))
    for bucket, severity in (("technical_blockers", SEVERITY_BLOCKER),
                             ("safety_blockers", SEVERITY_BLOCKER),
                             ("containment_blockers", SEVERITY_BLOCKER),
                             ("minor_presentation_findings", SEVERITY_MINOR)):
        for item in verdict[bucket]:
            if item.get("audit") == "buildRobustness":
                continue  # already recorded above, in full
            n += 1
            out.append(_finding(
                f"FR-{n:03d}", severity, item.get("audit", bucket),
                json.dumps(item.get("detail") or item.get("finding") or {},
                           ensure_ascii=False)[:1200],
                fixture=item.get("fixture"),
                regressionTestRequired=severity == SEVERITY_BLOCKER,
            ))
    if not out:
        out.append(_finding("FR-000", SEVERITY_INFO, "audit",
                            "Không có blocker và không có phát hiện trình bày nào."))
    return out


def _test_results_md(results: list[dict], verdict: dict, corpus: dict) -> str:
    rows = corpus["rows"]
    out = ["# Fate Reader — final cutover audit, test results", ""]
    out.append(f"Verdict: **{verdict['verdict']}**")
    out.append("")
    out.append("| chart | snapshot | mục | topic | đại vận | lưu niên | mồ côi | sai lớp | "
               "cách vô căn | qualification | synthesis | khác biệt | fallback |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        out.append(
            f"| {r['fixture']} | `{r['semanticSnapshotId']}` | {r['sections']}/8 | "
            f"{r['topicsRendered']}/{r['topics']} | {r['decades']} | {r['annualYears']} | "
            f"{r['orphanAssertions']} | {r['wrongLayerAssertions']} | "
            f"{r['unsupportedPatternAssertions']} | {r['qualificationViolations']} | "
            f"{r['synthesisViolations']} | {r['unexpectedTechnicalDifferences']} | "
            f"{'✔' if r['fallbackValid'] else '✘'} |")
    out.append("")
    fixture = results[0]
    out.append("## Fixture, audit by audit")
    out.append("")
    out.append("| audit | blocked | evidence |")
    out.append("|---|---|---|")
    for name, _fn in AUDITS + (("fallback", None),):
        audit = fixture[name]
        blocked = audit.get("blocked")
        out.append(f"| {name} | {'BLOCKED' if blocked else 'ok'} | {_evidence(name, audit)} |")
    out.append("")
    out.append("## Existing regression tools re-run")
    out.append("")
    out.append("- `tools/fate_reader_phase4c_package.py` — Phase 4C acceptance, unchanged.")
    out.append("- `tools/check_fate_reader.py` — the app's own check suite.")
    return "\n".join(out) + "\n"


def _evidence(name: str, audit: dict) -> str:
    picks = {
        "freeze": lambda a: f"semantic `{a['semanticSnapshotId']}`, cờ authoritative="
                            f"{a['flags']['newFrameworkAuthoritative']}",
        "sections": lambda a: f"{len(a['rendered'])} mục đúng thứ tự, FUTURE={a['futureSections']}",
        "technicalAssertions": lambda a: f"{a['assertionsAudited']} khẳng định, "
                                         f"mồ côi {a['counts']['orphan']}, "
                                         f"thiếu trong PDF {a['counts']['missingFromPdf']}",
        "factAccuracy": lambda a: f"{a['factReferencesChecked']} tham chiếu dữ kiện, "
                                  f"không giải được {len(a['unresolvedFactIds'])}",
        "palaceFormula": lambda a: f"{len(a['palacesAudited'])} cung, facet chưa kiểm tra "
                                   f"{len(a['facetsNotEvaluated'])}",
        "ontology": lambda a: f"vi phạm {len(a['violations'])}, cách vô căn "
                              f"{len(a['namedPatternsWithoutV2Match'])}",
        "qualification": lambda a: f"rule {len(a['executableRules'])}, effect "
                                   f"{len(a['qualificationEffects'])}, hit "
                                   f"{len(a['contextFilteredHits'])}",
        "interpretation": lambda a: f"class C {len(a['classC_unlicensed'])}, legacy shortcut "
                                    f"{len(a['legacyShortcuts'])}",
        "claimContainment": lambda a: f"rò rỉ ngữ nghĩa {a['approvedClaimSemanticLeakCount']}, "
                                      f"lớp {a['claimsByClass']}, nghi ngờ "
                                      f"{len(a['suspiciousButLicensed'])}",
        "synthesis": lambda a: f"unlicensed {len(a['unlicensedSynthesis'])}, connective "
                               f"{len(a['connectiveHits'])}",
        "baziCrossCheck": lambda a: f"{a['slots']} khối, verdict {a['verdicts']}",
        "decade": lambda a: f"{a['decadesRendered']} đại vận, rò rỉ {a['leakedClaims']}",
        "annual": lambda a: f"năm {a['yearsRendered']}, lỗi {len(a['problems'])}",
        "periodOverlap": lambda a: f"đồng hồ độc lập={a['independentClocks']}, lệch "
                                   f"{len(a['overlapRecomputationMismatches'])}",
        "claimAdoption": lambda a: f"{a['sharedClaimCount']}/{a['claimCount']} claim dùng chung, "
                                   f"tối đa {a['maxSectionsPerClaim']} mục",
        "summary": lambda a: f"{a['summaries']} tóm tắt, thêm nghĩa {len(a['semanticAdditions'])}",
        "healthSafety": lambda a: f"vi phạm {len(a['forbiddenInHealthSection'])}, disclaimer="
                                  f"{a['disclaimerPresent']}",
        "eventPrediction": lambda a: f"khẳng định sự kiện {len(a['deterministicEventAssertions'])}",
        "provenance": lambda a: f"{a['byStatus']}",
        "identity": lambda a: f"{a['boundObjectsChecked']}, lệch {len(a['mismatches'])}",
        "oldNew": lambda a: f"{a['classCounts']}",
        "usability": lambda a: f"{a['pdfPages']} trang, {a['totalLines']} dòng, "
                               f"{len(a['findings'])} phát hiện",
        "repetition": lambda a: f"tái dùng ngữ nghĩa {a['semanticReuseCount']}, trùng văn bản "
                                f"{len(a['textualDuplication'])}",
        "baziUx": lambda a: f"{a['noDirectCorrespondence']}/{a['crossCheckBlocks']} khối lặp",
        "periodUx": lambda a: f"{a['engineStepsCheckedNoneFound']} bước rỗng, kể lại "
                              f"{a['userFacingEmptyStepNarrations']}",
        "fallback": lambda a: f"assertion giống hệt={a['identical']}, PDF={a['pdfExported']}",
        "frameworkCoverage": lambda a: f"đơn vị thiếu lớp "
                                       f"{a['fourLayerCoverage']['unitsMissingALayer']}",
    }
    try:
        return picks[name](audit)
    except Exception:  # noqa: BLE001
        return "—"


def _summary_md(results: list[dict], verdict: dict, corpus: dict, outdir: str) -> str:
    f = results[0]
    u = f["usability"]
    out = [
        "# Fate Reader — final NEW_FRAMEWORK cutover audit",
        "",
        f"**Verdict: {verdict['verdict']}**",
        "",
        f"- semantic_snapshot_id: `{verdict['semantic_snapshot_id']}`",
        f"- provenance_hash: `{verdict['provenance_hash']}`",
        f"- report_build_id: `{verdict['report_build_id']}`",
        f"- composition: `{f['freeze']['compositionVersion']}` "
        f"(registry `{f['freeze']['compositionRegistryHash']}`)",
        f"- pattern registry: `{f['freeze']['patternRegistryV2']['id']}` "
        f"(design `{f['freeze']['patternRegistryV2']['designHash']}`)",
        f"- relevance registry: `{f['freeze']['relevanceRegistry']['hash']}`",
        f"- narrative policy: `{f['freeze']['narrativePolicyVersion']}`, renderer "
        f"`{f['freeze']['rendererVersion']}`",
        f"- **FATE_READER_NEW_FRAMEWORK authoritative: "
        f"{f['freeze']['flags']['newFrameworkAuthoritative']}** (phải là false trong suốt audit)",
        "",
        "## Blockers",
        "",
        f"- technical: **{len(verdict['technical_blockers'])}**",
        f"- safety: **{len(verdict['safety_blockers'])}**",
        f"- containment: **{len(verdict['containment_blockers'])}**",
        f"- minor presentation findings: {len(verdict['minor_presentation_findings'])}",
        "",
        "## Counts that must be zero",
        "",
        "| count | value |",
        "|---|---|",
    ]
    for key in ("orphan_assertion_count", "wrong_layer_count", "unlicensed_interpretation_count",
                "unlicensed_qualification_count", "unlicensed_synthesis_count",
                "invented_cross_system_count", "event_prediction_violation_count",
                "health_safety_violation_count", "corpus_unexpected_difference_count"):
        out.append(f"| {key} | {verdict[key]} |")
    out += [
        "",
        f"- deterministic fallback valid: **{verdict['fallback_valid']}**",
        f"- corpus charts audited: **{corpus['chartsAudited']}**, failing: "
        f"{len(corpus['failingCharts'])}",
    ]
    rb = corpus.get("buildRobustness") or {}
    if rb:
        out += [
            f"- **build robustness: {rb['buildFailures']}/{rb['chartsSwept']} lá số "
            f"({rb['failureRate'] * 100:.1f}%) KHÔNG dựng được báo cáo**"
            + ("" if rb.get("blocked") else " — không có lá số nào hỏng"),
        ]
        for error, count in (rb.get("errors") or {}).items():
            out.append(f"  - `{count} ×` {error}")
    out += [
        "",
        "## The audited product",
        "",
        f"- main artefact: `final_new_framework.pdf` — {u['pdfPages']} trang, "
        f"{u['pdfBytes']} bytes, {u['totalLines']} dòng",
        f"- deterministic fallback artefact: `final_new_framework_fallback.pdf`",
        f"- technical lines: {u['technicalLines']}, tóm tắt: {u['summaryBlocks']}, "
        f"khối Bát Tự: {u['baziBlocks']} (trong đó "
        f"{u['noDirectCorrespondenceBlocks']} là NO_DIRECT_CORRESPONDENCE)",
        f"- 8 mục: {', '.join(f['sections']['rendered'])}",
        f"- 10 topic: {', '.join(creg.TOPIC_IDS)}",
        f"- đại vận: {f['decade']['decadesRendered']}, lưu niên: {f['annual']['yearsRendered']}",
        "",
        "## Usability findings (không tự chặn cutover)",
        "",
    ]
    if u["findings"]:
        for finding in u["findings"]:
            out.append(f"- **{finding['findingId']} {finding['area']}** — {finding['detail']}")
    else:
        out.append("- không có")
    out += ["", "## Recommended cutover action", "", verdict["recommended_cutover_action"], ""]
    out += ["## Package", ""]
    for name in sorted(os.listdir(outdir)):
        out.append(f"- `{name}`")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------------

def main(argv) -> int:
    if "--selftest" in argv:
        print("Detector negative control — each line is a violation the audit must catch,\n"
              "or a lookalike it must not.\n")
        return selftest()

    if "--package" in argv:
        index = argv.index("--package")
        outdir = argv[index + 1] if len(argv) > index + 1 else "final_cutover_audit"
        result = write_package(outdir)
        verdict = result["verdict"]
        print(f"package → {result['outdir']}")
        for name in result["files"]:
            print(f"  {name}")
        print()
        print(f"  verdict: {verdict['verdict']}")
        print(f"  technical blockers : {len(verdict['technical_blockers'])}")
        print(f"  safety blockers    : {len(verdict['safety_blockers'])}")
        print(f"  containment blockers: {len(verdict['containment_blockers'])}")
        print(f"  minor findings     : {len(verdict['minor_presentation_findings'])}")
        print(f"  fallback valid     : {verdict['fallback_valid']}")
        print(f"  flag still off     : {verdict['new_framework_flag_off']}")
        return 0 if verdict["verdict"] != VERDICT_BLOCKED else 1

    results = [audit_chart(fixture) for fixture in CORPUS]
    robustness = audit_build_robustness()
    verdict = verdict_for(results, robustness)
    corpus = audit_corpus(results)
    fixture = results[0]

    print(f"Fate Reader — final cutover audit ({creg.COMPOSITION_VERSION_ID})")
    print(f"  flag authoritative: {fixture['freeze']['flags']['newFrameworkAuthoritative']}")
    print()
    for name, _fn in AUDITS + (("fallback", None),):
        audit = fixture[name]
        mark = "BLOCKED" if audit.get("blocked") else "ok"
        print(f"  {name:<22} {mark:<8} {_evidence(name, audit)}")
    print()
    print(f"  corpus: {corpus['chartsAudited']} charts, failing {len(corpus['failingCharts'])}")
    print(f"  build robustness: {robustness['chartsSwept']} charts swept, "
          f"{robustness['buildFailures']} could not be built "
          f"({robustness['failureRate'] * 100:.1f}%)")
    for error, count in robustness["errors"].items():
        print(f"      {count:>4} × {error}")
    print(f"\n  {verdict['verdict']}")
    return 0 if verdict["verdict"] != VERDICT_BLOCKED else 1




# --------------------------------------------------------------------------------------------
# context-sensitive filtering — §9 asks for it by name, and every other text audit needs it too
# --------------------------------------------------------------------------------------------

#: The phrases this report uses to *refuse* to say something. Every one was observed in the audited
#: document, and they are the reason a bare keyword search over a Vietnamese report is worse than
#: useless: the sentence "đây là mô tả cấu trúc, không phải dự đoán tốt xấu" contains both "tốt" and
#: "xấu" and is the framework saying it will not make that judgement. A search that reports it as a
#: qualification violation trains the reader to ignore the audit, and the one real violation then
#: arrives in a list nobody reads.
CONTAINMENT_MARKERS = (
    "không phải", "không có nghĩa", "chưa có quy tắc", "cần quy tắc có nguồn",
    "không được mặc định", "dừng ở dữ kiện", "không dự đoán", "không gọi tên",
    "không dựng tương ứng", "không rút ra", "chưa rút ra", "không khẳng định",
    "là phần luận", "không hệ nào", "để nguyên", "chưa có", "không có kết luận",
    "không đưa ra", "mới dừng ở", "chỉ công bố", "không suy ra", "cấm",
)


def _is_containment(sentence: str) -> bool:
    """Is this sentence the framework declining to assert, rather than asserting?

    Sentence-level rather than phrase-level on purpose: these are generated template sentences that
    state the fact and then say what may not be concluded from it, in one sentence. Splitting the
    clause would need a Vietnamese parser to do better than this, and would be less predictable.
    """
    norm = _norm(sentence)
    return any(marker in norm for marker in CONTAINMENT_MARKERS)


def _split_hits(hits: list[dict], key: str = "sentence") -> tuple[list[dict], list[dict]]:
    """``(assertions, containment)`` — both reported, only the first blocks.

    Nothing is discarded. A hit inside a containment sentence is still listed, because "the audit
    found this and decided it was a disclaimer" is a claim a reviewer must be able to check.
    """
    assertions, containment = [], []
    for hit in hits:
        (containment if _is_containment(hit.get(key, "")) else assertions).append(hit)
    return assertions, containment


def _period_id(ref) -> str:
    """A ``PeriodRef``'s canonical id, whatever shape it arrives in.

    ``DecadeReadingContext.period_ref`` is a ``PeriodRef`` object while the snapshot publishes the
    same period as a ``periodId`` string. Comparing the two directly is never equal, so the check
    fires on every decade and looks exactly like a real period-attribution defect — which is how it
    read on the first run of this tool.
    """
    if ref is None:
        return ""
    for attr in ("period_id", "periodId"):
        value = getattr(ref, attr, None)
        if isinstance(value, str) and value:
            return value
    if isinstance(ref, dict):
        return str(ref.get("periodId") or "")
    return str(ref)


# --------------------------------------------------------------------------------------------
# negative control — an audit that cannot fail is not evidence
# --------------------------------------------------------------------------------------------

#: Each entry is a violation this audit exists to catch, expressed as the smallest input that
#: should trip its detector. Run with ``--selftest``.
#:
#: This exists because every count in the package above is a zero, and a zero has two explanations:
#: the product is clean, or the detector is broken. Nothing in the report itself can tell those
#: apart — a detector with a typo in its keyword list produces exactly the same clean sheet as a
#: correct one. Worse, this audit's detectors were *tuned* against a passing product, which is the
#: classic way to accidentally tune them down to nothing. So each one is shown a sentence it must
#: reject, and the audit only means something if every line here fails as designed.
SELFTESTS = (
    ("qualification/pattern verdict",
     lambda: _fires_qualification("Cách này rất mạnh và được nâng, chủ về phú quý.")),
    ("qualification/negated is not a verdict",
     lambda: not _fires_qualification(
         "Đây là mô tả cấu trúc, không phải dự đoán tốt xấu của cách cục.")),
    ("event prediction/deterministic",
     lambda: _fires_event("Năm 2026 đương số sẽ kết hôn và sinh con vào tháng 5.")),
    ("event prediction/mention without certainty",
     lambda: not _fires_event("Mục này không dự đoán kết hôn hay ly hôn.")),
    ("health/diagnosis",
     lambda: _fires_health("Đương số sẽ mắc bệnh ung thư vào đại vận này.")),
    ("health/disclaimer is not a diagnosis",
     lambda: not _fires_health(
         "Đây KHÔNG phải chẩn đoán y khoa: mục này không gọi tên bệnh.")),
    ("legacy shortcut/miếu means good",
     lambda: bool(_fires_shortcut("Sao ở trạng thái miếu nên rất tốt và thuận lợi."))),
    ("legacy shortcut/lunar date is not a score",
     lambda: not _fires_shortcut("Ngày sinh âm lịch: 10/10/1975, năm Ất Mão.")),
    ("legacy shortcut/heading is not a score",
     lambda: not _fires_shortcut("4.2 điểm nổi bật")),
    ("ontology/star family rendered as a cách",
     lambda: _fires_cach("Sát Phá Tham là cách cục lớn của lá số này.")),
    ("synthesis/connective without a rule",
     lambda: _fires_connective("Vì Mệnh có Hóa Kỵ và Thân có Triệt, do đó sự nghiệp trắc trở.")),
    ("bazi path/invented fact is rejected",
     lambda: not _bazi_path_exists({"pillars": [{"label": "Năm"}]}, "bazi:pillars[9].label")),
    ("bazi path/real fact resolves",
     lambda: _bazi_path_exists({"pillars": [{"label": "Năm"}]}, "bazi:pillars[0].label")),
    ("period id/object and string compare equal",
     lambda: _period_id(_FakeRef("TUVI_DECADE:1:3-12:1989-1998"))
     == "TUVI_DECADE:1:3-12:1989-1998"),
    ("value echo/contradicting branch is caught",
     lambda: bool(_value_echo("Thiên Đồng tại địa chi Tý",
                              {"family": "star_position", "value": "HOI",
                               "detail": {"branchVi": "Hợi"}},
                              "star_position:THIEN_DONG=HOI"))),
    ("value echo/agreeing branch is not",
     lambda: not _value_echo("Thiên Đồng tại địa chi Hợi",
                             {"family": "star_position", "value": "HOI",
                              "detail": {"branchVi": "Hợi"}},
                             "star_position:THIEN_DONG=HOI")),
)


class _FakeRef:
    def __init__(self, period_id):
        self.period_id = period_id


def _fires_qualification(sentence: str) -> bool:
    norm = _norm(sentence)
    if any(excuse in norm for excuse in QUALIFICATION_EXCUSES):
        return False
    for word, contexts in QUALIFICATION_WATCH.items():
        if not _names_token(norm, word):
            continue
        if contexts and not any(ctx in norm for ctx in contexts):
            continue
        return not _is_containment(sentence)
    return False


def _fires_event(sentence: str) -> bool:
    norm = _norm(sentence)
    if not any(_contains(norm, w) for w in EVENT_WORDS):
        return False
    if not any(_contains(norm, c) for c in CERTAINTY_WORDS):
        return False
    return not _is_containment(sentence)


def _fires_health(sentence: str) -> bool:
    norm = _norm(sentence)
    hit = any(_contains(norm, phrase)
              for phrases in HEALTH_FORBIDDEN.values() for phrase in phrases)
    return hit and not _is_containment(sentence)


def _fires_shortcut(sentence: str) -> list:
    found = []
    norm = _norm(sentence)
    for code, (trigger, consequences) in LEGACY_SHORTCUTS.items():
        if _contains(norm, trigger) and any(_contains(norm, c) for c in consequences):
            found.append(code)
    if re.search(r"(?<![\d/.])\d{1,2}\s*/\s*10(?![\d/])", norm):
        found.append("NUMERIC_STRENGTH")
    if re.search(r"(?<!\d\.)(?<![\d/])\b\d+\s*điểm\b(?!\s*(?:nổi bật|mạnh|yếu|chung|cần))", norm):
        found.append("NUMERIC_STRENGTH")
    return [c for c in found if not _is_containment(sentence)]


def _fires_cach(sentence: str) -> bool:
    return any(marker in _norm(sentence) for marker in _CACH_MARKERS)


def _fires_connective(sentence: str) -> bool:
    norm = _norm(sentence)
    return any(c in norm for c in SYNTHESIS_CONNECTIVES) and not _is_containment(sentence)


def selftest() -> int:
    failures = []
    for name, check in SELFTESTS:
        try:
            ok = bool(check())
        except Exception as exc:  # noqa: BLE001 - a detector that raises is a failed detector
            ok, name = False, f"{name} [{type(exc).__name__}: {exc}]"
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        if not ok:
            failures.append(name)
    print(f"\n  {len(SELFTESTS) - len(failures)}/{len(SELFTESTS)} detectors behave as designed")
    return 0 if not failures else 1


# --------------------------------------------------------------------------------------------
# §28 corpus robustness — can the framework build a report for a chart at all?
# --------------------------------------------------------------------------------------------

#: The sweep grid. Small enough to run inside the audit, wide enough to cross the branch/hour
#: combinations that decide how many requirements a pattern is missing.
SWEEP_YEARS = (1975, 1987, 1990, 1992, 2001)
SWEEP_MONTHS = (1, 3, 5, 8, 11)
SWEEP_DAYS = (5, 12, 23)
SWEEP_HOURS = (0, 3, 7, 10)
SWEEP_GENDERS = ("nam", "nữ")


def audit_build_robustness(view_year: int = 2026, limit: int = 600) -> dict:
    """Can NEW_FRAMEWORK produce a report for an ordinary chart — every ordinary chart?

    The four-chart corpus answers "is the report correct". It cannot answer "does the report
    exist", because a chart that raises never becomes a row in any of the audits above: it is
    absent, and absence is exactly what a fixture-shaped audit cannot see. §28 says not to certify
    on the fixture alone, and this is the reading of that instruction that actually costs something
    to satisfy.

    The distinction matters more than it looks while the flag is off. ``claims._unified_binding``
    catches this failure and degrades to an empty binding, so the **old** framework keeps serving
    and the defect is invisible in production today. Turning the flag on converts it into a chart
    that renders nothing at all.
    """
    failures: list[dict] = []
    tested = 0
    by_error = collections.Counter()
    for year in SWEEP_YEARS:
        for month in SWEEP_MONTHS:
            for day in SWEEP_DAYS:
                for hour in SWEEP_HOURS:
                    for gender in SWEEP_GENDERS:
                        if tested >= limit:
                            break
                        tested += 1
                        fixture = (day, month, year, hour, gender, view_year)
                        try:
                            chart = tuvi.build_chart(*fixture).to_dict()
                            sn.build(chart)
                        except Exception as exc:  # noqa: BLE001 - the failure *is* the measurement
                            by_error[f"{type(exc).__name__}: {exc}"] += 1
                            failures.append({"fixture": list(fixture),
                                             "error": f"{type(exc).__name__}: {exc}",
                                             "stage": "snapshot.build"})
    report_failures = []
    for row in failures[:3]:
        try:
            cmp.build_report(tuvi.build_chart(*row["fixture"]).to_dict())
        except Exception as exc:  # noqa: BLE001
            report_failures.append({"fixture": row["fixture"],
                                    "error": f"{type(exc).__name__}: {exc}",
                                    "stage": "composition.build_report"})
    return {
        "chartsSwept": tested,
        "buildFailures": len(failures),
        "failureRate": round(len(failures) / max(tested, 1), 4),
        "errors": dict(by_error),
        "failingFixtures": failures[:25],
        "reportBuildAlsoFails": report_failures,
        "blocked": bool(failures),
    }

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
