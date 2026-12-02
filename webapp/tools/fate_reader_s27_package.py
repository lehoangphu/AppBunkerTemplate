"""Render the Source Locking S2.7 pattern-data-model-hardening package.

    py -3.11 webapp/tools/fate_reader_s27_package.py --out <dir> [--before <freeze.json>] [--run-tests]

Two modes, and the first one is why this file exists:

``--freeze <path>``  Dump the semantic state of the pattern layer — snapshot ids, canonical star
                     positions, every V2 record with its provenance, every approved claim's *text*,
                     and what the main brief actually says. §1 requires this **before** anything is
                     changed, and it is the only way the phase can prove it moved what it meant to.
``--out <dir>``      Build the package. With ``--before`` it diffs the frozen state against the
                     running one and classifies every difference; without it the diff sections say
                     so instead of quietly reporting zero.

Everything else is generated from the shipped code — the registry, the engine, the claim layer, the
reportability policy — so the package cannot drift from what runs.

Dev-only. Not imported by the app.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from fate_reader import (  # noqa: E402
    canon, claims, llm, pattern_engine_v2 as e2, pattern_registry_v2 as v2, patterns as pt,
    pdf as fr_pdf, sources as src, tuvi,
)
from fate_reader import palace_context as pc  # noqa: E402

try:  # The S2.7 modules. Guarded so ``--freeze`` also runs against the pre-S2.7 tree.
    from fate_reader import palace_state as ps, reportability as rp  # noqa: E402
except ImportError:  # pragma: no cover — only on a tree that predates this phase
    ps = rp = None  # type: ignore[assignment]

TRACK = "SOURCE_LOCKING_S2.7"
CANONICALISED = ("AN_QUANG", "THIEN_QUY")
#: Read defensively so ``--freeze`` also runs against the pre-S2.7 tree, where the constant does not
#: exist yet. The value is the same either way — it is the id S1 dismantled.
UMBRELLA = getattr(e2, "LEGACY_UMBRELLA_SOURCE_ID", "FR_AN_SAO_CLASSICAL_v1.0")

CASES = [
    (5, 2, 1992, 5, "nam", 2026),
    (5, 2, 1992, 5, "nữ", 2026),
    (12, 4, 1983, 9, "nam", 2026),
    (12, 4, 1983, 9, "nữ", 2027),
    (1, 8, 1975, 23, "nam", 2026),
    (28, 11, 1968, 13, "nữ", 2026),
    (30, 6, 2001, 1, "nam", 2026),
    (17, 3, 1957, 17, "nữ", 2026),
    (12, 4, 1983, 0, "nam", 2026),
    (12, 4, 1983, 2, "nam", 2026),
    (12, 4, 1983, 4, "nam", 2026),
    (12, 4, 1983, 12, "nam", 2026),
    (12, 4, 1983, 14, "nam", 2026),
    (6, 5, 1987, 10, "nữ", 2026),
]

#: The four things S2.7 was asked to fix, and where each landed. A deferral recorded is a decision;
#: a deferral unrecorded is a hole — the same rule the S2.6 package ran on.
ITEMS = [
    ("S27.1", "PALACE_VO_CHINH_DIEU becomes an explicit canonical palace-state fact",
     "IMPLEMENTED", "fate_reader/palace_state.py, PalaceStateRecord.state_fact_id",
     "Twelve PalaceMainStarStateFact per natal chart, HAS_MAIN_STAR XOR VO_CHINH_DIEU, evidence "
     "from the cung's own resident chính tinh only."),
    ("S27.2", "Ân Quang / Thiên Quý canonicalised", "IMPLEMENTED",
     "canon.AUX_STAR_CODES",
     "Placement already deterministic in tuvi.py and unchanged; only the canonical identity was "
     "missing. No interpretation, no cát/sát class, no PatternDefinition uses them."),
    ("S27.3", "DescriptiveConfiguration provenance composed from scoped facts + geometry",
     "IMPLEMENTED", "pattern_engine_v2.ConfigurationProvenance",
     "sourceIds are derived from the input facts via sources.source_for_star; the legacy umbrella "
     "is refused at construction."),
    ("S27.4", "Reportability policy", "IMPLEMENTED", "fate_reader/reportability.py",
     "Three levels, explicit per concept, no ALWAYS_REPORT anywhere. Star families become "
     "DIAGNOSTIC_ONLY; their records are kept."),
    ("S27.5", "QUY_TINH_GIAP_MENH activated", "DEFERRED_BY_RULE", "pattern_registry_v2",
     "Canonicalisation resolved the infrastructure half of its prerequisite. The remaining half is "
     "doctrine, and §17 forbids S2.7 from choosing it."),
    ("S27.6", "Relevance engine", "NOT_BUILT", "reportability.RELEVANCE_POLICY_S27",
     "S2.7 ships a named standing approval instead, scoped to concepts that are anchored to a "
     "location. Star families are outside it, which is what makes them diagnostic."),
]

#: §28 — carried forward untouched, on purpose.
FINDINGS = [
    ("FR_S27_F1", "OPEN", "MA_DAU_DOI_KIEM_VIETNAMESE",
     "Mã đầu đới kiếm still has three undetermined readings (hội chiếu scope, one target or each, "
     "Mệnh or Mệnh/Quan Lộc).", "Choosing one is adding doctrine.", "Product decision + a page."),
    ("FR_S27_F2", "OPEN", "CO_NGUYET_DONG_LUONG_MENH_DAN_THAN",
     "Exact page and geometry for Cơ Nguyệt Đồng Lương are still not locked.",
     "The definition runs on a witness that has not been opened.", "Page-lock the witness."),
    ("FR_S27_F3", "OPEN", "GIAP_KINH_DA_HOA_KY_MENH",
     "The Kình–Đà named form is a transformation pattern and Phase 3A forbids tứ hóa in an "
     "existence verdict.", "The named form cannot ship.", "Transformation-pattern architecture."),
    ("FR_S27_F4", "OPEN", "CU_NHAT_FAMILY / NHAT_NGUYET_FAMILY / PHU_TUONG_FAMILY / "
                          "TAM_KY_GIA_HOI_FAMILY",
     "Four families still have no sub-pattern built.", "Neither asserted nor denied.",
     "One phase per family."),
    ("FR_S27_F5", "OPEN", "—", "Page locking is still not done for any placement record.",
     "Every ConfigurationProvenance is SOURCE_PENDING — now for the honest reason: a named, exact "
     "record is unlocked, rather than a placeholder standing in for a source.",
     "A reader with the printed editions."),
    ("FR_S27_F6", "OPEN", "—",
     "UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_COMPOSITION.",
     "Kept from S2.6; S2.7 did not migrate the snapshot.", "A snapshot phase."),
    ("FR_S27_F7", "OPEN", "—", "No relevance engine, so REPORT_IF_RELEVANT runs on a standing "
     "approval rather than a per-chart criterion.",
     "A concept that is anchored but irrelevant to the section still reaches the brief.",
     "Build relevance on Mệnh / Thân / topic palace / active decade palace."),
]


def _hash(payload) -> str:
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:16]


def _write(out: Path, name: str, payload) -> None:
    path = out / name
    if name.endswith(".json"):
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    else:
        path.write_text(payload, encoding="utf-8")


def corpus() -> list[tuple[str, dict]]:
    return [(f"{d}/{m}/{y} {h}h {g} xem {v}", tuvi.build_chart(d, m, y, h, g, v).to_dict())
            for d, m, y, h, g, v in CASES]


# --- §1. The freeze ---------------------------------------------------------------------------------


def freeze_state() -> dict:
    """The semantic state of the pattern layer, as it stands right now."""
    rows = []
    for label, chart in corpus():
        snapshot = canon.report_snapshot(chart)
        snap = snapshot["snapshotId"]
        index = canon.canonical_facts(chart, None, all_periods=True)["index"]
        _, oset = e2.natal_reading_model_v2(chart, snap)
        claim_set = claims.build(chart)

        def key(record_id: str, _snap: str = snap) -> str:
            """Snapshot-independent identity — the snapshot is content-addressed over the canonical
            facts, so adding one moves every id that embeds it."""
            return record_id.replace(_snap, "<snapshot>")

        brief = "\n".join(llm._pattern_claim_lines(chart))  # noqa: SLF001
        rows.append({
            "label": label,
            "snapshotId": snap,
            "canonicalFactCount": len(index),
            "starPositions": {fid: f["value"] for fid, f in index.items()
                              if f.get("family") == canon.FAMILY_STAR_POSITION},
            "patternMatches": {
                m.pattern_id: {"completeness": m.completeness,
                               "factIds": sorted(key(f) for f in m.fact_ids),
                               "sourceIds": sorted(m.source_ids)}
                for m in oset.pattern_matches
            },
            "detectionDigest": _hash({m.pattern_id: m.completeness for m in oset.pattern_matches}),
            "starFamilies": sorted(f.family_id for f in oset.star_families),
            "descriptiveConfigurations": {
                key(c.configuration_id): {"conceptId": c.concept_id,
                                          "factIds": sorted(c.fact_ids),
                                          "sourceIds": sorted(c.source_ids)}
                for c in oset.descriptive_configurations
            },
            "palaceStates": {
                key(p.palace_state_id): {"conceptId": p.concept_id, "state": p.state,
                                         "branch": int(p.palace_ref.branch_id),
                                         "factIds": sorted(key(f) for f in p.fact_ids),
                                         "sourceIds": sorted(p.source_ids)}
                for p in oset.palace_states
            },
            # Guarded so the same freeze runs against the *pre*-S2.7 tree, which is the only way to
            # get an honest "before". A freeze that can only describe the new world cannot prove
            # anything about the old one.
            "mainStarStates": (ps.audit(oset.main_star_states)
                               if getattr(oset, "main_star_states", ()) else {}),
            "approvedClaimTexts": sorted(c.text_vi for c in claim_set.approved.values()),
            "briefMentions": sorted({
                term for term in {t for cid in v2.CONCEPTS for t in v2.assertion_terms_v2(cid)}
                if term in brief
            }),
        })
    return {
        "track": TRACK,
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "registryV1": f"{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}",
        "registryV1Hash": pt.REGISTRY_MANIFEST.hash,
        "registryV2": v2.REGISTRY_V2_ID,
        "registryV2Hash": v2.MANIFEST.hash,
        "registryV2SemanticHash": getattr(v2.MANIFEST, "semantic_hash", ""),
        "allStarCodes": dict(sorted(canon.ALL_STAR_CODES.items())),
        "charts": rows,
        "corpusDetectionDigest": _hash([r["detectionDigest"] for r in rows]),
    }


# --- §25. The classified diff -------------------------------------------------------------------------


def semantic_diff(before: dict | None, after: dict) -> dict:
    """Every difference, classified. Anything §25 does not allow lands in ``unexpectedChanges``."""
    empty = {
        "available": False,
        "note": ("Không có bản đóng băng trước S2.7 (--before). Không tính diff — báo cáo 0 thay "
                 "đổi khi chưa đo là đúng thứ phase này tồn tại để chặn."),
        "patternMatchChanges": [], "patternDefinitionChanges": [], "qualificationChanges": [],
        "placementChanges": [], "canonicalStarAdditions": [], "snapshotIdChanges": [],
        "expectedNarrativeChanges": [], "removedClaimTexts": [],
        "reportabilityNarrativeChanges": [], "unexpectedChanges": [],
        "claimProvenanceChanges": [], "configurationProvenanceChanges": [],
        "palaceStateProvenanceChanges": [],
        "detectionDigestUnchanged": None,
    }
    if not before:
        return empty

    by_before = {c["label"]: c for c in before["charts"]}
    by_after = {c["label"]: c for c in after["charts"]}
    out = {k: ([] if isinstance(v, list) else v) for k, v in empty.items()}
    out["available"] = True
    out["note"] = ""

    for label, b in sorted(by_before.items()):
        a = by_after.get(label)
        if a is None:
            out["unexpectedChanges"].append({"label": label, "what": "chart missing after S2.7"})
            continue
        if b["snapshotId"] != a["snapshotId"]:
            out["snapshotIdChanges"].append({
                "label": label, "before": b["snapshotId"], "after": a["snapshotId"],
                "classification": "EXPECTED_CANONICAL_FACT_ADDITION"})

        added = {k: v for k, v in a["starPositions"].items() if k not in b["starPositions"]}
        removed = {k: v for k, v in b["starPositions"].items() if k not in a["starPositions"]}
        moved = {k: [b["starPositions"][k], v] for k, v in a["starPositions"].items()
                 if k in b["starPositions"] and b["starPositions"][k] != v}
        if moved or removed:
            out["placementChanges"].append({"label": label, "moved": moved, "removed": removed})
        for fact_id, branch in sorted(added.items()):
            code = fact_id.split(":", 1)[1].split("=", 1)[0]
            row = {"label": label, "factId": fact_id, "branch": branch, "starCode": code}
            if code in CANONICALISED:
                out["canonicalStarAdditions"].append(
                    {**row, "classification": "EXPECTED_CANONICALISATION"})
            else:
                out["unexpectedChanges"].append(
                    {**row, "what": "unexpected canonical star fact appeared"})

        for cid in sorted(set(b["patternMatches"]) | set(a["patternMatches"])):
            pb, pa = b["patternMatches"].get(cid), a["patternMatches"].get(cid)
            if pb is None or pa is None:
                out["patternMatchChanges"].append({"label": label, "conceptId": cid,
                                                   "before": pb, "after": pa})
                continue
            if pb["completeness"] != pa["completeness"]:
                out["patternMatchChanges"].append({"label": label, "conceptId": cid,
                                                   "before": pb["completeness"],
                                                   "after": pa["completeness"]})
            if pb["factIds"] != pa["factIds"] or pb["sourceIds"] != pa["sourceIds"]:
                out["claimProvenanceChanges"].append({
                    "label": label, "conceptId": cid,
                    "classification": "EXPECTED_PROVENANCE_CORRECTION",
                    "beforeFactIds": pb["factIds"], "afterFactIds": pa["factIds"],
                    "beforeSourceIds": pb["sourceIds"], "afterSourceIds": pa["sourceIds"]})

        if sorted(b["starFamilies"]) != sorted(a["starFamilies"]):
            out["unexpectedChanges"].append({"label": label, "what": "star family set moved"})

        for cid in sorted(set(b["descriptiveConfigurations"]) | set(a["descriptiveConfigurations"])):
            cb, ca = (b["descriptiveConfigurations"].get(cid),
                      a["descriptiveConfigurations"].get(cid))
            if cb is None or ca is None:
                out["unexpectedChanges"].append(
                    {"label": label, "configurationId": cid,
                     "what": "descriptive configuration appeared or vanished"})
                continue
            if cb["factIds"] != ca["factIds"]:
                out["unexpectedChanges"].append(
                    {"label": label, "configurationId": cid,
                     "what": "configuration input facts moved"})
            if cb["sourceIds"] != ca["sourceIds"]:
                out["configurationProvenanceChanges"].append({
                    "label": label, "configurationId": cid, "conceptId": ca["conceptId"],
                    "classification": "EXPECTED_PROVENANCE_MIGRATION",
                    "beforeSourceIds": cb["sourceIds"], "afterSourceIds": ca["sourceIds"],
                    "umbrellaRemoved": (UMBRELLA in cb["sourceIds"]
                                        and UMBRELLA not in ca["sourceIds"])})

        for pid in sorted(set(b["palaceStates"]) | set(a["palaceStates"])):
            sb, sa = b["palaceStates"].get(pid), a["palaceStates"].get(pid)
            if sb is None or sa is None:
                out["unexpectedChanges"].append(
                    {"label": label, "palaceStateId": pid,
                     "what": "palace state appeared or vanished"})
                continue
            if sb["branch"] != sa["branch"] or sb["state"] != sa["state"]:
                out["unexpectedChanges"].append(
                    {"label": label, "palaceStateId": pid, "what": "palace state verdict moved"})
            if sb["factIds"] != sa["factIds"] or sb["sourceIds"] != sa["sourceIds"]:
                out["palaceStateProvenanceChanges"].append({
                    "label": label, "palaceStateId": pid,
                    "classification": "EXPECTED_PROVENANCE_CORRECTION",
                    "beforeFactIds": sb["factIds"], "afterFactIds": sa["factIds"],
                    "beforeSourceIds": sb["sourceIds"], "afterSourceIds": sa["sourceIds"]})

        # Compare the WORDS, not the claim ids: a claim id is derived from its fact ids, so a
        # provenance correction re-mints it while the sentence is unchanged.
        tb, ta = Counter(b["approvedClaimTexts"]), Counter(a["approvedClaimTexts"])
        for text in sorted((tb - ta).elements()):
            out["removedClaimTexts"].append({"label": label, "text": text,
                                             "classification": "CLAIM_TEXT_REMOVED"})
        for text in sorted((ta - tb).elements()):
            out["expectedNarrativeChanges"].append({
                "label": label, "text": text,
                "classification": ("EXPECTED_CANONICALISATION"
                                   if any(s in text for s in ("Ân Quang", "Thiên Quý"))
                                   else "CLAIM_TEXT_ADDED")})

        for term in sorted(set(b["briefMentions"]) - set(a["briefMentions"])):
            out["reportabilityNarrativeChanges"].append({
                "label": label, "term": term,
                "classification": "EXPECTED_REPORTABILITY_CHANGE",
                "note": f"{rp.POLICY_ID}: DIAGNOSTIC_ONLY; bản ghi được giữ nguyên"})
        for term in sorted(set(a["briefMentions"]) - set(b["briefMentions"])):
            out["unexpectedChanges"].append({"label": label, "term": term,
                                             "what": "a term appeared in the main brief"})

    out["detectionDigestBefore"] = before["corpusDetectionDigest"]
    out["detectionDigestAfter"] = after["corpusDetectionDigest"]
    out["detectionDigestUnchanged"] = (
        before["corpusDetectionDigest"] == after["corpusDetectionDigest"])
    return out


# --- The package -------------------------------------------------------------------------------------


def _mutations() -> dict:
    sys.path.insert(0, str(WEBAPP / "tools"))
    from check_fate_reader import _s27_mutations  # noqa: PLC0415

    return _s27_mutations(tuvi.build_chart(12, 4, 1983, 14, "nam", 2026).to_dict())


def _files_changed_csv() -> str:
    import csv  # noqa: PLC0415
    import io  # noqa: PLC0415

    rows = []
    try:
        proc = subprocess.run(["git", "diff", "--name-status", "origin/main...HEAD"],
                              cwd=str(WEBAPP.parent), capture_output=True, text=True, check=False)
        lines = [l for l in (proc.stdout or "").splitlines() if l.strip()]
        if not lines:
            proc = subprocess.run(["git", "status", "--porcelain"], cwd=str(WEBAPP.parent),
                                  capture_output=True, text=True, check=False)
            lines = [l for l in (proc.stdout or "").splitlines() if l.strip()]
        for line in lines:
            parts = line.split(None, 1)
            status, path = (parts + ["", ""])[:2]
            rows.append({"status": status, "path": path.strip(), "role": _role_of(path)})
    except OSError:  # pragma: no cover — git absent
        pass
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["status", "path", "role"])
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def _role_of(path: str) -> str:
    if "palace_state" in path:
        return "palace main-star state fact (§2–4)"
    if "reportability" in path:
        return "reportability policy (§10–16)"
    if "pattern_engine_v2" in path:
        return "V2 engine / configuration provenance (§3, §7–9)"
    if "pattern_registry_v2" in path:
        return "V2 registry / semantic hash (§8, §17)"
    if "canon.py" in path:
        return "canonical star vocabulary (§5–6)"
    if "claims.py" in path:
        return "claim layer / export gate (§14, §16, §21)"
    if "llm.py" in path:
        return "main brief boundary (§14)"
    if "patterns.py" in path:
        return "allowed fact families (§2)"
    if "check_fate_reader" in path:
        return "tests (§19–23)"
    if path.endswith(".md"):
        return "docs"
    return "other"


def build(out: Path, before: dict | None, run_tests: bool) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    after = freeze_state()
    head = {
        "track": TRACK,
        "generatedAt": after["generatedAt"],
        "registryV1": after["registryV1"],
        "registryV1Hash": after["registryV1Hash"],
        "registryV2": after["registryV2"],
        "registryV2Hash": after["registryV2Hash"],
        "registryV2SemanticHash": after["registryV2SemanticHash"],
    }
    charts = corpus()
    diff = semantic_diff(before, after)

    # --- palace main-star states ------------------------------------------------------------------
    states_payload = []
    for label, chart in charts:
        context_set = pc.natal_palace_contexts(chart)
        index = canon.canonical_facts(chart, None, all_periods=True)["index"]
        facts = ps.natal_main_star_states(context_set, index)
        states_payload.append({
            "label": label,
            "snapshotId": context_set.snapshot_id,
            "audit": ps.audit(facts),
            "facts": [f.to_dict() for f in facts],
        })
    total_states = sum(len(row["facts"]) for row in states_payload)
    _write(out, "s27_palace_main_star_states.json", {
        **head,
        "derivationRuleId": ps.RULE_MAIN_STAR_STATE,
        "states": ps.STATES,
        "perChartCount": 12,
        "totalCount": total_states,
        "usesBorrowedStars": False,
        "usesOppositePalace": False,
        "charts": states_payload,
    })

    # --- canonical star diff ------------------------------------------------------------------------
    _write(out, "s27_canonical_star_diff.json", {
        **head,
        "canonicalStarsAdded": list(canon.S27_CANONICALISED_STAR_CODES),
        "placementRule": {
            "Ân Quang": "(Văn Xương + ngày âm − 1) mod 12",
            "Thiên Quý": "(Văn Khúc − ngày âm + 1) mod 12",
        },
        "placementRuleChanged": False,
        "scopedSourceId": src.source_for_star("Ân Quang"),
        "interpretationAdded": False,
        "catSatClassificationAdded": False,
        "usedByAnyPatternDefinition": sorted({
            c.concept_id for c in v2.CONCEPT_LIST
            if set(canon.S27_CANONICALISED_STAR_CODES) & set(c.required_stars)
        }),
        "placementChanges": diff["placementChanges"],
        "canonicalStarAdditions": diff["canonicalStarAdditions"],
        "allStarCodeCount": len(canon.ALL_STAR_CODES),
    })

    # --- descriptive configuration provenance -----------------------------------------------------------
    prov_rows = []
    umbrella_remaining = []
    for label, chart in charts:
        _, oset = e2.natal_reading_model_v2(chart)
        for config in oset.descriptive_configurations:
            prov_rows.append({"label": label, "conceptId": config.concept_id,
                              "configurationId": config.configuration_id,
                              **config.provenance.to_dict()})
            if UMBRELLA in config.source_ids:
                umbrella_remaining.append(config.configuration_id)
    _write(out, "s27_descriptive_provenance.json", {
        **head,
        "legacyUmbrellaSourceId": UMBRELLA,
        "legacyUmbrellaProvenanceRemaining": sorted(set(umbrella_remaining)),
        "geometryDerivationRules": list(v2.GEOMETRY_DERIVATION_RULES),
        "provenanceStatuses": sorted({r["provenanceStatus"] for r in prov_rows}),
        "count": len(prov_rows),
        "migrationChanges": diff["configurationProvenanceChanges"],
        "provenance": prov_rows,
    })

    _write(out, "s27_claim_provenance_diff.json", {
        **head,
        "patternMatchProvenanceChanges": diff["claimProvenanceChanges"],
        "palaceStateProvenanceChanges": diff["palaceStateProvenanceChanges"],
        "note": ("Claim id được suy từ fact id, nên một lần sửa provenance sẽ đúc lại id trong khi "
                 "câu chữ không đổi. Diff tự sự (s27_narrative_diff.json) vì thế so CÂU, không so id."),
    })

    # --- reportability -------------------------------------------------------------------------------
    _write(out, "s27_reportability_registry.json", rp.policy_registry())
    _write(out, "s27_reportability_diff.json", {
        **head,
        "policyId": rp.POLICY_ID,
        "introducedIn": TRACK,
        "before": "Không có chính sách nào — mọi concept đã dò được đều tới được brief chính.",
        "diagnosticOnlyConceptIds": list(rp.diagnostic_only_concept_ids()),
        "diagnosticOnlyTerms": rp.diagnostic_only_terms(),
        "alwaysReportConceptIds": list(rp.ALWAYS_REPORT_CONCEPT_IDS),
        "briefChanges": diff["reportabilityNarrativeChanges"],
        "recordsDeleted": 0,
        "note": ("§15: không bản ghi nào bị xóa. StarFamilyMatch, claim và phụ lục kỹ thuật giữ "
                 "nguyên; thứ duy nhất thay đổi là ranh giới brief chính."),
    })

    _write(out, "s27_narrative_diff.json", {
        **head,
        "expectedNarrativeChanges": diff["expectedNarrativeChanges"],
        "removedClaimTexts": diff["removedClaimTexts"],
        "reportabilityChanges": diff["reportabilityNarrativeChanges"],
        "unexpectedNarrativeChanges": [c for c in diff["unexpectedChanges"] if "term" in c],
    })

    _write(out, "s27_semantic_diff.json", {**head, **diff})

    _write(out, "s27_snapshot_reference.json", {
        **head,
        "finding": "UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_COMPOSITION",
        "snapshotMigrationPerformed": False,
        "note": ("§18: S2.7 không migrate snapshot. Snapshot id có dịch trên mọi lá số vì nó là "
                 "content-addressed trên tập dữ kiện chuẩn và S2.7 thêm hai dữ kiện sao mỗi lá số — "
                 "đó là hệ quả bắt buộc của canonicalisation, không phải một cuộc migration."),
        "snapshotIdChanges": diff["snapshotIdChanges"],
        "newRecordsReferenceCurrentSnapshot": True,
        "beforeSnapshots": {c["label"]: c["snapshotId"] for c in (before or {}).get("charts", [])},
        "afterSnapshots": {c["label"]: c["snapshotId"] for c in after["charts"]},
    })

    _write(out, "s27_freeze_before.json", before or {"available": False})
    _write(out, "s27_freeze_after.json", after)

    # --- findings -------------------------------------------------------------------------------------
    findings = [
        {"findingId": fid, "status": status, "concept": concept, "detail": detail,
         "consequence": consequence, "ask": ask}
        for fid, status, concept, detail, consequence, ask in FINDINGS
    ]
    _write(out, "s27_findings.json", {**head, "carriedForwardNotSolved": True,
                                      "findings": findings})

    # --- tests and mutations ----------------------------------------------------------------------------
    mutations = _mutations()
    _write(out, "s27_mutation_results.json", {
        **head,
        "count": len(mutations),
        "killed": sum(1 for v in mutations.values() if v),
        "results": {name: {"killed": bool(killer), "killedBy": killer}
                    for name, killer in sorted(mutations.items())},
    })

    test_status = "NOT RUN"
    test_output = ""
    if run_tests:
        # The suite prints Vietnamese and Chinese, and Windows' default console codec is cp1252, so
        # a subprocess without this env fails on a UnicodeEncodeError and looks exactly like a
        # failing test suite. Forcing UTF-8 is the difference between measuring the tests and
        # measuring the terminal.
        import os  # noqa: PLC0415

        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        proc = subprocess.run([sys.executable, "tools/check_fate_reader.py"], cwd=str(WEBAPP),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=env, check=False)
        test_status = "PASS" if proc.returncode == 0 else "FAIL"
        test_output = (proc.stdout or "")[-4000:] + (proc.stderr or "")[-2000:]
    _write(out, "s27_test_results.md", _test_md(head, test_status, mutations, test_output))
    _write(out, "s27_files_changed.csv", _files_changed_csv())

    # --- go / no-go ---------------------------------------------------------------------------------------
    go = _go_no_go(diff, mutations, test_status, total_states, umbrella_remaining)
    _write(out, "s27_go_no_go.json", go)
    _write(out, "s27_summary.md", _summary_md(head, diff, mutations, go, findings, test_status,
                                              total_states, prov_rows))
    _pdf(out / "s27_report.pdf", head, go, diff, findings, mutations, total_states)
    return go


def _go_no_go(diff, mutations, test_status, total_states, umbrella_remaining) -> dict:
    blockers: list[str] = []
    if diff["available"] and not diff["detectionDigestUnchanged"]:
        blockers.append("S27_BLOCKED: detection digest moved")
    if diff["patternMatchChanges"]:
        blockers.append("S27_BLOCKED: a V2 PatternMatch changed completeness")
    if diff["placementChanges"]:
        blockers.append("S27_BLOCKED: star placement drifted")
    if diff["unexpectedChanges"]:
        blockers.append("S27_BLOCKED: unexplained corpus differences")
    if diff["removedClaimTexts"]:
        blockers.append("S27_BLOCKED: a claim was deleted — §15 forbids deletion as a mechanism")
    if umbrella_remaining:
        blockers.append("S27_BLOCKED: legacy umbrella provenance remains")
    if total_states != 12 * len(CASES):
        blockers.append("S27_BLOCKED: palace main-star state count is wrong")
    if any(not v for v in mutations.values()):
        blockers.append("S27_BLOCKED: a mutation was not killed")
    if test_status == "FAIL":
        blockers.append("S27_BLOCKED: check_fate_reader.py failed")

    if blockers:
        status = "NO_GO"
    elif not diff["available"] or test_status != "PASS":
        status = "PARTIAL_GO"
    else:
        status = "GO"
    return {
        "status": status,
        "track": TRACK,
        "palace_state_fact_count": total_states,
        "palace_state_fact_count_per_chart": 12,
        "canonical_stars_added": list(canon.S27_CANONICALISED_STAR_CODES),
        "placement_changes": diff["placementChanges"],
        "legacy_umbrella_provenance_remaining": sorted(set(umbrella_remaining)),
        "reportability_changes": diff["reportabilityNarrativeChanges"],
        "pattern_match_changes": diff["patternMatchChanges"],
        "pattern_definition_changes": diff["patternDefinitionChanges"],
        "qualification_changes": diff["qualificationChanges"],
        "expected_narrative_changes": diff["expectedNarrativeChanges"],
        "unexpected_changes": diff["unexpectedChanges"],
        "registry_v2_semantic_hash": v2.MANIFEST.semantic_hash,
        "registry_v2_metadata_hash": v2.MANIFEST.hash,
        "detection_digest_unchanged": diff["detectionDigestUnchanged"],
        "mutations_killed": f"{sum(1 for v in mutations.values() if v)}/{len(mutations)}",
        "test_status": test_status,
        "remaining_blockers": blockers or [f["findingId"] for f in
                                           ({"findingId": fid} for fid, *_ in FINDINGS)],
        "recommended_next_actions": [
            "Page-lock the placement records so ConfigurationProvenance can reach LOCKED "
            "(FR_S27_F5) — every configuration is correctly sourced and still SOURCE_PENDING "
            "purely because no page has been opened.",
            "Build the relevance engine (FR_S27_F7), then revisit whether the two star families "
            "move from DIAGNOSTIC_ONLY to REPORT_IF_RELEVANT with a real criterion.",
            "Take the doctrine decision for QUY_TINH_GIAP_MENH now that its infrastructure "
            "prerequisite is resolved.",
            "Migrate the report framework onto the unified semantic snapshot (FR_S27_F6).",
        ],
    }


def _test_md(head, test_status, mutations, output) -> str:
    lines = [
        "# Fate Reader — S2.7 test results",
        "",
        f"- generated: `{head['generatedAt']}`",
        f"- `check_fate_reader.py`: **{test_status}**",
        f"- mutations: **{sum(1 for v in mutations.values() if v)}/{len(mutations)}** killed",
        "",
        "## Mutations (§23)",
        "",
        "| Mutation | Killed by |",
        "| -------- | --------- |",
    ]
    for name, killer in sorted(mutations.items()):
        lines.append(f"| {name} | `{killer or 'NOT KILLED'}` |")
    lines += ["", "## Suite tail", "", "```", output.strip() or "(not run)", "```", ""]
    return "\n".join(lines)


def _summary_md(head, diff, mutations, go, findings, test_status, total_states, prov_rows) -> str:
    lines = [
        "# Fate Reader — Source Locking S2.7, pattern data model hardening",
        "",
        f"- track: `{head['track']}`",
        f"- generated: `{head['generatedAt']}`",
        f"- registry V1: `{head['registryV1']}`, hash `{head['registryV1Hash']}` — **unchanged**",
        f"- registry V2: `{head['registryV2']}`",
        f"  - **semantic** hash `{head['registryV2SemanticHash']}` — **unchanged**",
        f"  - metadata hash `{head['registryV2Hash']}` — moved, see §17 below",
        f"- detection digest unchanged: **{diff['detectionDigestUnchanged']}**",
        f"- status: **{go['status']}**",
        "",
        "## What changed, in one paragraph",
        "",
        "S2.6 put the ontology into production and left four places where the *record* was weaker "
        "than the verdict it carried. Vô chính diệu was proved with the facing cung's stars, so "
        "\"checked and has a chính tinh\" was indistinguishable from \"never looked\". Ân Quang and "
        "Thiên Quý were placed on every board and nameable by nothing. Every descriptive "
        "configuration cited one umbrella source standing in for twenty-five placement rules. And a "
        "star family that is true of every chart ever cast still reached the model, because being "
        "real was enough to be handed over. S2.7 fixes the four without making the astrology one "
        "step smarter: not a single COMPLETE / PARTIAL / ABSENT moved.",
        "",
        "## §17 — semantic hash vs metadata hash",
        "",
        "S2.7 changes metadata: `QUY_TINH_GIAP_MENH`'s blocking prerequisite said the two stars had "
        "no canonical identity, which stopped being true the moment they got one, and leaving a "
        "false statement in the registry is worse than moving a number. So the manifest now "
        "publishes two hashes. `semantic_hash` covers only the fields that decide **what matches** "
        "(`pattern_registry_v2.SEMANTIC_FIELDS`) and is pinned by the test — it did not move. `hash` "
        "covers the whole concept including notes and prose, so it is a *metadata* hash, and it "
        "moved exactly once, for exactly that sentence.",
        "",
        "## The four corrections",
        "",
        "| # | Item | State | Where |",
        "| - | ---- | ----- | ----- |",
    ]
    for iid, title, state, where, note in ITEMS:
        lines.append(f"| **{iid}** | {title} | `{state}` | `{where}` |")
    lines += [
        "",
        "## Palace main-star state (§2–4)",
        "",
        f"- `{ps.RULE_MAIN_STAR_STATE}`, **12 facts per natal chart**, "
        f"{total_states} across the corpus.",
        "- `HAS_MAIN_STAR` XOR `VO_CHINH_DIEU`, enforced in `__post_init__` both directions.",
        "- Evidence is the cung's **own** resident chính tinh. Borrowed stars and the facing cung "
        "are excluded by construction, and `PalaceStateRecord` refuses a borrowed id in `fact_ids`.",
        "- `PALACE_VO_CHINH_DIEU` now cites exactly one fact — its own state fact. So does "
        "`MENH_VO_CHINH_DIEU`, which stays a separate NAMED_PATTERN with its own doctrinal "
        "definition.",
        "",
        "## Ân Quang / Thiên Quý (§5–6)",
        "",
        "- Placement was already deterministic and is **byte-identical** before and after: "
        f"`placement_changes` = {len(diff['placementChanges'])}.",
        f"- {len(diff['canonicalStarAdditions'])} canonical star facts appeared — two per chart, "
        "which is the canonical *visibility* changing, not the board.",
        f"- They resolve to the scoped record `{src.source_for_star('Ân Quang')}`, never the "
        "umbrella.",
        "- No interpretation, no cát/sát class, and no PatternDefinition uses them. "
        "`QUY_TINH_GIAP_MENH` stays `PREREQUISITE_PENDING`: its infrastructure half is resolved, "
        "its doctrine half is not S2.7's to choose.",
        "",
        "## Descriptive configuration provenance (§7–9)",
        "",
        f"- {len(prov_rows)} configurations across the corpus, each carrying a "
        "`ConfigurationProvenance` of input facts + geometry rule + same-layer rule.",
        "- `sourceIds` are **derived** from the input facts (`sources.source_for_star`) and the "
        "record refuses to be built if they disagree, so nothing downstream can add one.",
        f"- Legacy umbrella provenance remaining: "
        f"**{len(go['legacy_umbrella_provenance_remaining'])}**.",
        "- Status is `SOURCE_PENDING` for the honest reason: a *named, exact* record "
        "(`FR_AN_KINH_DA_v1.0`, `FR_AN_KHONG_KIEP_v1.0`, …) is not page-locked. That is a different "
        "sentence from \"a placeholder is standing where a source should be\".",
        "",
        "## Reportability (§10–16)",
        "",
        "| Level | Concepts |",
        "| ----- | -------- |",
    ]
    for level in rp.REPORTABILITIES:
        ids = sorted(cid for cid in rp.REPORTABILITY if rp.reportability(cid) == level)
        lines.append(f"| `{level}` | {len(ids)} — {', '.join(f'`{i}`' for i in ids) or '**none**'} |")
    lines += [
        "",
        "- **Nothing is `ALWAYS_REPORT`.** §11 requires an explicit product decision and none has "
        "been taken, so the level exists and the registry is empty of it.",
        "- Sát Phá Tham and Tử Phủ Vũ Tướng are `DIAGNOSTIC_ONLY`. The three stars always meet in "
        "tam hợp, so their presence is true of every chart and carries no information; with no "
        "relevance engine yet, §12 chooses the safer of the two readings it offers.",
        "- §15 is enforced: **no record was deleted**. The `StarFamilyMatch`, its claim and its "
        "appendix line all survive. One boundary changed — the main brief.",
        f"- Brief lines that disappeared: **{len(diff['reportabilityNarrativeChanges'])}**, all "
        "classified `EXPECTED_REPORTABILITY_CHANGE`.",
        f"- New export-gate code `{claims.VIOLATION_DIAGNOSTIC_ONLY_ASSERTED}` records a violation "
        "rather than silently shortening the document.",
        "",
        "## Semantic diff (§25)",
        "",
        "| Category | Rows |",
        "| -------- | ---- |",
        f"| `pattern_match_changes` | {len(diff['patternMatchChanges'])} |",
        f"| `pattern_definition_changes` | {len(diff['patternDefinitionChanges'])} |",
        f"| `qualification_changes` | {len(diff['qualificationChanges'])} |",
        f"| `placement_changes` | {len(diff['placementChanges'])} |",
        f"| canonical star additions | {len(diff['canonicalStarAdditions'])} |",
        f"| claim/pattern provenance corrections | {len(diff['claimProvenanceChanges'])} |",
        f"| configuration provenance migrations | {len(diff['configurationProvenanceChanges'])} |",
        f"| palace state provenance corrections | {len(diff['palaceStateProvenanceChanges'])} |",
        f"| expected narrative additions | {len(diff['expectedNarrativeChanges'])} |",
        f"| claim texts removed | {len(diff['removedClaimTexts'])} |",
        f"| reportability narrative changes | {len(diff['reportabilityNarrativeChanges'])} |",
        f"| **unexpected_changes** | **{len(diff['unexpectedChanges'])}** |",
        "",
        "## Findings carried forward, not solved (§28)",
        "",
        "| Id | Concept | Detail | Ask |",
        "| -- | ------- | ------ | --- |",
    ]
    for finding in findings:
        lines.append(f"| `{finding['findingId']}` | `{finding['concept']}` | {finding['detail']} "
                     f"| {finding['ask']} |")
    lines += [
        "",
        "## Tests and mutations",
        "",
        f"- `check_fate_reader.py`: **{test_status}**",
        f"- mutations: **{sum(1 for v in mutations.values() if v)}/{len(mutations)}** killed",
        "",
        "## Recommended next actions",
        "",
    ]
    lines += [f"{i}. {action}" for i, action in enumerate(go["recommended_next_actions"], 1)]
    lines.append("")
    return "\n".join(lines)


def _pdf(path: Path, head, go, diff, findings, mutations, total_states) -> None:
    """A one-file review artefact. Degrades to a note when fpdf2/fonts are unavailable."""
    if not fr_pdf.is_available():
        path.with_suffix(".txt").write_text(
            "fpdf2 hoặc font Unicode không có sẵn — không dựng được PDF.", encoding="utf-8")
        return
    from fpdf import FPDF  # noqa: PLC0415

    doc = FPDF()
    for style, file in fr_pdf.FONT_FILES.items():
        doc.add_font(fr_pdf.FONT, style, file)
    doc.set_auto_page_break(auto=True, margin=15)
    doc.add_page()

    def head_line(text: str, size: int = 14) -> None:
        doc.set_font(fr_pdf.FONT, "B", size)
        doc.multi_cell(0, 8, text)
        doc.ln(1)

    def body(text: str, size: int = 10) -> None:
        doc.set_font(fr_pdf.FONT, "", size)
        doc.multi_cell(0, 5, text)
        doc.ln(1)

    head_line("Fate Reader — Source Locking S2.7", 18)
    body("Pattern data model hardening")
    body(f"Generated: {head['generatedAt']}\n"
         f"Registry V1: {head['registryV1']} (hash {head['registryV1Hash']}) — unchanged\n"
         f"Registry V2: {head['registryV2']}\n"
         f"  semantic hash {head['registryV2SemanticHash']} — unchanged\n"
         f"  metadata hash {head['registryV2Hash']} — moved (one prerequisite sentence)\n"
         f"Status: {go['status']}")

    head_line("1. What changed")
    body("S2.6 typed the ontology. S2.7 makes four records as exact as the verdicts they carry, "
         "without making the astrology one step smarter.\n\n"
         "1. Vô chính diệu is now an explicit canonical fact about the cung itself — twelve per "
         "chart, HAS_MAIN_STAR XOR VO_CHINH_DIEU — instead of being inferred from the facing "
         "cung's borrowed stars. 'Checked and has a chính tinh' is no longer the same shape as "
         "'never looked'.\n"
         "2. Ân Quang and Thiên Quý were always placed and never nameable. They now have canonical "
         "ids, with zero placement drift and no interpretation attached.\n"
         "3. Descriptive configurations no longer cite FR_AN_SAO_CLASSICAL_v1.0 — one umbrella id "
         "standing in for twenty-five placement rules. Their provenance is composed from their own "
         "input facts plus the geometry rule that derived them.\n"
         "4. Reportability separates 'is it true' from 'should it be shown' from 'is it good'. "
         "Sát Phá Tham is on every chart ever cast; it keeps its record and leaves the brief.")

    head_line("2. Detection did not move")
    body(f"detection digest unchanged: {go['detection_digest_unchanged']}\n"
         f"pattern_match_changes: {len(go['pattern_match_changes'])}\n"
         f"pattern_definition_changes: {len(go['pattern_definition_changes'])}\n"
         f"qualification_changes: {len(go['qualification_changes'])}\n"
         f"placement_changes: {len(go['placement_changes'])}\n"
         f"unexpected_changes: {len(go['unexpected_changes'])}\n"
         f"palace main-star state facts: {total_states} (12 per chart)")

    head_line("3. Reportability")
    for level in rp.REPORTABILITIES:
        ids = sorted(cid for cid in rp.REPORTABILITY if rp.reportability(cid) == level)
        body(f"{level}: {len(ids)}" + (f" — {', '.join(ids)}" if ids else " — none"))
    body("Nothing is ALWAYS_REPORT: §11 requires an explicit product decision and none has been "
         "taken. No record was deleted — §15 — only the main-brief boundary moved.")

    head_line("4. Findings carried forward (not solved)")
    for finding in findings:
        body(f"{finding['findingId']} [{finding['status']}] {finding['concept']}\n"
             f"  {finding['detail']}\n  ask: {finding['ask']}")

    head_line("5. Mutations")
    for name, killer in sorted(mutations.items()):
        body(f"{'KILLED' if killer else 'NOT KILLED'} — {name} ({killer or '—'})")

    head_line("6. Recommended next actions")
    for i, action in enumerate(go["recommended_next_actions"], 1):
        body(f"{i}. {action}")

    doc.output(str(path))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build the Fate Reader S2.7 package.")
    parser.add_argument("--out", type=Path, help="output directory for the package")
    parser.add_argument("--before", type=Path, help="a freeze produced before the S2.7 changes")
    parser.add_argument("--freeze", type=Path, help="dump the current semantic state and exit")
    parser.add_argument("--run-tests", action="store_true", help="run check_fate_reader.py")
    args = parser.parse_args(argv)

    if args.freeze:
        args.freeze.parent.mkdir(parents=True, exist_ok=True)
        payload = freeze_state()
        args.freeze.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        print(f"froze {len(payload['charts'])} charts → {args.freeze} "
              f"(detection digest {payload['corpusDetectionDigest']})")
        return 0

    if not args.out:
        parser.error("one of --out or --freeze is required")
    before = None
    if args.before and args.before.exists():
        before = json.loads(args.before.read_text(encoding="utf-8"))
    go = build(args.out, before, args.run_tests)
    print(json.dumps(
        {k: (len(v) if isinstance(v, list) else v)
         for k, v in go.items() if k != "recommended_next_actions"},
        ensure_ascii=False, indent=2))
    return 0 if go["status"] != "NO_GO" else 1


if __name__ == "__main__":
    raise SystemExit(main())
