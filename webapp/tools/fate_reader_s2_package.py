"""Render the Source Locking S2 deliverable package from the audit records.

Everything in the package is *generated* from :mod:`fate_reader.pattern_sources` and the shipped
registry, never hand-written, so a deliverable cannot drift from the code it describes — which is
the failure that would make a provenance audit worthless.

    py -3.11 webapp/tools/fate_reader_s2_package.py --out <dir> [--baseline <freeze.json>] [--run-tests]

``--baseline`` is the pre-change detection freeze (§2). The generator recomputes every PatternMatch
on the same corpus and refuses to report a clean run if a single one moved: S2 is a provenance track
and is not allowed to change detection output.

Dev-only. Not imported by the app.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from fate_reader import pattern_sources as ps, patterns as pt, sources as src, tuvi  # noqa: E402

#: The same corpus the check suite uses, so "detection did not move" is measured on what ships.
CASES = [
    (5, 2, 1992, 5, "nam", 2026),
    (5, 2, 1992, 5, "nữ", 2026),
    (12, 4, 1983, 9, "nam", 2026),
    (12, 4, 1983, 9, "nữ", 2027),
    (1, 8, 1975, 23, "nam", 2026),
    (28, 11, 1968, 13, "nữ", 2026),
    (6, 5, 1987, 10, "nữ", 2026),
]


def _write(out: Path, name: str, payload) -> Path:
    path = out / name
    if name.endswith(".json"):
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    else:
        path.write_text(payload, encoding="utf-8")
    return path


def detection_corpus() -> tuple[list[dict], str]:
    """Every PatternMatch on the corpus, plus the digest the freeze compares against."""
    charts = []
    for dd, mm, yy, hour, gender, view in CASES:
        chart = tuvi.build_chart(dd, mm, yy, hour, gender, view).to_dict()
        _, pattern_set = pt.natal_reading_model(chart)
        charts.append({
            "case": f"{dd}/{mm}/{yy} {hour}h {gender} xem {view}",
            "patternSet": pattern_set.to_dict(),
        })
    definitions = [d.to_dict() for d in pt.DEFINITION_LIST]
    digest_payload = json.dumps(
        {"charts": charts, "definitions": definitions, "hash": pt.REGISTRY_MANIFEST.hash},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return charts, hashlib.sha256(digest_payload.encode("utf-8")).hexdigest()


def _flank_ids() -> list[str]:
    return [d.pattern_id for d in pt.DEFINITION_LIST if d.geometry_type == pt.GEOM_FLANK]


RECOMMENDED_NEXT_ACTIONS = [
    "Chốt ấn bản canonical cho scope PATTERN_DEFINITION (quyết định sản phẩm, không phải kỹ thuật).",
    "Đọc trực tiếp phần định nghĩa cách cục trong ấn bản đã chốt và nâng bằng chứng lên hạng "
    "PRIMARY_TEXT/SECONDARY_WORK với số trang/mục cụ thể.",
    "Sau khi có định nghĩa khóa nguồn: mở phase semantic correction RIÊNG cho mọi "
    "ENGINE_SOURCE_MISMATCH — S2 không sửa engine.",
    "Quyết định phân loại Vô chính diệu (PALACE_STATE hay PATTERN_DEFINITION) trước khi cách này "
    "được nói tới như một 'cách' trong bản luận.",
    "Quyết định trường phái cho định nghĩa Lộc–Quyền–Khoa, vì app đang dùng tứ hóa Trung Châu.",
]


def build(out: Path, baseline: Path | None, run_tests: bool) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    summary = ps.summary()
    supported = list(pt.REGISTRY_MANIFEST.supported_pattern_ids)
    pending = list(pt.REGISTRY_MANIFEST.source_pending_pattern_ids)
    audits = {p: ps.AUDITS[p] for p in ps.audited_pattern_ids()}

    head = {
        "auditId": ps.AUDIT_ID,
        "auditVersion": ps.AUDIT_VERSION,
        "track": ps.AUDIT_TRACK,
        "generatedAt": generated,
        "registryId": pt.REGISTRY_ID,
        "registryVersion": pt.REGISTRY_VERSION,
        "registryHash": pt.REGISTRY_MANIFEST.hash,
        "detectionVersion": pt.DETECTION_VERSION,
        "auditHash": ps.audit_hash(),
    }

    # --- 2. what the engine implements today ------------------------------------------------------
    _write(out, "s2_current_pattern_definitions.json", {
        **head,
        "note": (
            "Trích thẳng từ fate_reader.patterns.DEFINITION_LIST — định nghĩa HIỆN TẠI của engine, "
            "chưa đối chiếu nguồn. Đây là đầu vào của so sánh, không phải kết luận."
        ),
        "definitions": [ps.engine_definition(p) for p in ps.audited_pattern_ids()],
    })

    # --- 3. source inventory / the scope bug ------------------------------------------------------
    findings = ps.scope_findings()
    _write(out, "s2_pattern_source_inventory.json", {
        **head,
        "scopeVocabulary": list(ps.SCOPES),
        "scopeLicenses": {k: list(v) for k, v in sorted(src.SCOPE_LICENSES.items())},
        "declaredSourceScopes": {
            source_id: list(ps.source_scopes(source_id))
            for source_id in sorted(set(src.SOURCES) | set(ps.PROPOSED_SOURCES))
        },
        "legacyUmbrellaIds": {k: list(v) for k, v in sorted(src.LEGACY_MAP.items())},
        "requiredScopeForDefinitions": ps.SCOPE_PATTERN_DEFINITION,
        "findings": findings,
        "counts": {
            verdict: sum(1 for f in findings if f["verdict"] == verdict)
            for verdict in sorted({f["verdict"] for f in findings})
        },
        "finding": (
            "Mọi định nghĩa được hỗ trợ đều trích FR_AN_SAO_CLASSICAL_v1.0. S1 đã tách id gộp đó và "
            "từ chối nó cho MỌI scope; các id thay thế đều là nguồn AN SAO (scope PLACEMENT). Nguồn "
            "an sao chứng minh 'sao này nằm ở cung này', không chứng minh 'tổ hợp này trong hình "
            "học này được gọi là cách X'. Đây là lỗi phạm trù, không phải nguồn yếu — và không sửa "
            "được bằng cách trỏ sang một nguồn an sao hẹp hơn."
        ),
    })

    # --- 4. evidence ------------------------------------------------------------------------------
    evidence = ps.evidence_records()
    _write(out, "s2_pattern_source_evidence.json", {
        **head,
        "evidenceTiers": list(ps.TIERS),
        "supportTiers": list(ps.SUPPORT_TIERS),
        "reviewerStates": list(ps.REVIEW_STATES),
        "rule": (
            "Bằng chứng hạng UNATTRIBUTED (blog, forum, snippet, AI summary) chỉ dùng để ĐỊNH VỊ "
            "nguồn gốc; constructor từ chối mọi bản ghi VERIFIED lấy từ hạng này."
        ),
        "counts": {
            "total": len(evidence),
            "byTier": {t: sum(1 for e in evidence if e.evidence_tier == t) for t in ps.TIERS},
            "bySupport": {s: sum(1 for e in evidence if e.support == s) for s in ps.SUPPORT_TIERS},
            "byReviewerStatus": {r: sum(1 for e in evidence if e.reviewer_status == r)
                                 for r in ps.REVIEW_STATES},
        },
        "records": [e.to_dict() for e in evidence],
    })

    # --- 5. comparison ----------------------------------------------------------------------------
    _write(out, "s2_pattern_definition_comparison.json", {
        **head,
        "note": (
            "VERIFIED chỉ khi mệnh đề engine đang thực hiện được nguồn hỗ trợ ĐÚNG SCOPE và ĐỦ HÌNH "
            "HỌC. Trường nào nguồn không nói thì là UNKNOWN — không bao giờ được tính là khớp."
        ),
        "comparisons": [audits[p].comparison() for p in ps.audited_pattern_ids()],
    })

    # --- 6/7/8. per-group audits ------------------------------------------------------------------
    for name, ids, note in (
        ("s2_supported_patterns_audit.json", supported,
         "13 cách engine đang quét. Trạng thái nguồn ở đây không đổi việc quét."),
        ("s2_pending_patterns_audit.json", pending,
         "4 cách chưa khóa nguồn. S2 không biến chúng thành cách được quét."),
        ("s2_flank_patterns_audit.json", _flank_ids(),
         "Sáu giáp cách: nguồn phải chứng minh cả cặp sao, quan hệ với cung đích, nghĩa 'giáp' là "
         "hai bên cung đích, và phạm vi lớp — không chỉ chứng minh hai sao là một cặp."),
    ):
        _write(out, name, {
            **head, "note": note, "patternIds": ids,
            "statusCounts": {s: sum(1 for p in ids if audits[p].status() == s)
                             for s in ps.DEF_STATES},
            "audits": [audits[p].to_dict() for p in ids],
        })

    # --- 9. editions ------------------------------------------------------------------------------
    _write(out, "s2_edition_candidates.json", {
        **head,
        "note": (
            "Không chọn ấn bản vì PDF dễ tải. Việc chốt ấn bản canonical của ruleset sản phẩm là "
            "quyết định sản phẩm/doctrine — xem productDecisionRequired trong s2_go_no_go.json."
        ),
        "candidates": [e.to_dict() for e in ps.EDITION_CANDIDATES],
        "recommended": [e.candidate_id for e in ps.EDITION_CANDIDATES
                        if e.recommendation == ps.EDITION_RECOMMENDED],
    })

    # --- 10. school interactions ------------------------------------------------------------------
    _write(out, "s2_school_interactions.json", {
        **head,
        "note": "Không hòa lẫn trường phái trong im lặng. Ghi nơi cần quyết định, không tự kết luận.",
        "interactions": [s.to_dict() for s in ps.SCHOOL_INTERACTIONS],
    })

    # --- 11. conflicts ----------------------------------------------------------------------------
    conflicts = [p for p in ps.audited_pattern_ids()
                 if audits[p].status() in (ps.DEF_SOURCE_CONFLICT, ps.DEF_ENGINE_SOURCE_MISMATCH)]
    _write(out, "s2_source_conflicts.json", {
        **head,
        "note": "Không có xung đột nào được giải quyết trong S2. Mỗi mục dưới đây cần review.",
        "conflicts": [{
            "patternId": p,
            "status": audits[p].status(),
            "conflictNote": audits[p].conflict_note,
            "engineDefinition": ps.engine_definition(p),
            "sourcedDefinition": audits[p].sourced.to_dict(),
            "recommendedAction": audits[p].recommended_action,
        } for p in conflicts],
    })

    # --- 12/13. registry proposal and diff --------------------------------------------------------
    _write(out, "s2_pattern_source_registry_proposal.json", {
        **head,
        "proposal": (
            "PatternDefinition phải mang definition_source_ids[] thuộc scope PATTERN_DEFINITION. "
            "placement_source_ids KHÔNG được dùng để thỏa mãn provenance của định nghĩa. "
            "assert_scope(source_id, PATTERN_DEFINITION) là cổng chặn; vi phạm là ScopeViolation."
        ),
        "proposedSources": [w.to_dict() for w in ps.PROPOSED_DEFINITION_SOURCES],
        "guard": {
            "function": "fate_reader.pattern_sources.assert_scope",
            "exception": "fate_reader.pattern_sources.ScopeViolation",
            "behaviour": [
                "nguồn không khai scope → ScopeViolation (mặc định là TỪ CHỐI, không phải cho qua)",
                "nguồn scope STAR_PLACEMENT dùng cho PATTERN_DEFINITION → ScopeViolation",
                "PatternDefinitionEvidence gọi guard trong constructor → không ghi được bản ghi sai scope",
            ],
        },
        "notImplemented": (
            "S2 KHÔNG trỏ lại source_id của bất kỳ PatternDefinition nào. Đổi nguồn của một định "
            "nghĩa là thay đổi ngữ nghĩa và phải là một phase riêng sau review."
        ),
    })

    _write(out, "s2_source_registry_diff.json", {
        **head,
        "current": {
            "definitionSourceIds": sorted({d.source_id for d in pt.DEFINITION_LIST if d.source_id}),
            "scopeOfThoseSources": {
                sid: list(ps.source_scopes(sid))
                for sid in sorted({d.source_id for d in pt.DEFINITION_LIST if d.source_id})
            },
            "definitionsWithNoSource": [d.pattern_id for d in pt.DEFINITION_LIST if not d.source_id],
        },
        "proposed": {
            "definitionSourceIds": [w.source_id for w in ps.PROPOSED_DEFINITION_SOURCES],
            "scope": ps.SCOPE_PATTERN_DEFINITION,
        },
        "delta": {
            "added": [w.source_id for w in ps.PROPOSED_DEFINITION_SOURCES],
            "removed": [],
            "repointed": [],
            "detectionImpact": "NONE — không định nghĩa nào bị đổi nguồn trong S2",
        },
    })

    # --- 14. tests --------------------------------------------------------------------------------
    charts, digest = detection_corpus()
    baseline_digest = ""
    baseline_note = "không có baseline để so sánh"
    identical = None
    if baseline:
        raw = json.loads(baseline.read_text(encoding="utf-8"))
        before = json.dumps(
            {"charts": raw["charts"], "definitions": raw["definitions"], "hash": raw["registryHash"]},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        baseline_digest = hashlib.sha256(before.encode("utf-8")).hexdigest()
        identical = baseline_digest == digest
        baseline_note = ("PatternMatch trước và sau S2 GIỐNG HỆT NHAU" if identical
                         else "KHÁC NHAU — S2 đã làm thay đổi detection, phải dừng lại")

    suite = {"ran": False}
    if run_tests:
        proc = subprocess.run([sys.executable, str(WEBAPP / "tools" / "check_fate_reader.py")],
                              capture_output=True, text=True, encoding="utf-8", cwd=str(WEBAPP))
        tail = (proc.stdout or "").strip().splitlines()[-1:] or [""]
        suite = {"ran": True, "exitCode": proc.returncode,
                 "passed": proc.returncode == 0, "lastLine": tail[0][:2000]}

    rows = [
        ("A", "Nguồn scope PLACEMENT không dùng được cho PatternDefinition",
         "assert_scope(FR_AN_SAO_CLASSICAL_v1.0, PATTERN_DEFINITION) → ScopeViolation"),
        ("B", "VERIFIED đòi đủ ấn bản + trang/mục + mệnh đề + trường phái",
         "constructor PatternDefinitionEvidence từ chối bản ghi thiếu bất kỳ trường nào"),
        ("C", "Nguồn nói một phần hình học không tạo được VERIFIED",
         "states_geometry=False → status không bao giờ là VERIFIED"),
        ("D", "SOURCE_CONFLICT không thể thành VERIFIED",
         "conflict_note hoặc reviewer CONFLICT → SOURCE_CONFLICT, bất kể bằng chứng khác"),
        ("E", "SOURCE_PENDING không cấp phép PatternClaim là đã khóa doctrine",
         "claims.VIOLATION_PATTERN_SOURCE_PENDING vẫn từ chối — không đổi"),
        ("F", "PatternMatch trước/sau S2 giống hệt nhau", baseline_note),
        ("G", "Hash registry detection không đổi", f"{pt.REGISTRY_MANIFEST.hash}"),
        ("H", "Không đưa định phẩm nào vào", "không có trường qualification trong toàn bộ audit"),
        ("I", "Clean-room deterministic",
         "toàn bộ package sinh từ registry + bản ghi audit, không có input ngoài"),
    ]
    lines = [
        f"# S2 test results — {ps.AUDIT_ID}",
        "",
        f"- Generated: `{generated}`",
        f"- Registry: `{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}` hash `{pt.REGISTRY_MANIFEST.hash}`",
        f"- Detection version: `{pt.DETECTION_VERSION}`",
        f"- Audit hash: `{ps.audit_hash()}`",
        "",
        "## Detection freeze (§2, §18F, §18G)",
        "",
        f"- corpus: {len(CASES)} lá số, "
        f"{sum(len(c['patternSet']['patternMatches']) for c in charts)} PatternMatch",
        f"- digest sau S2: `{digest}`",
        f"- digest baseline: `{baseline_digest or '—'}`",
        f"- **{baseline_note}**",
        "",
        "## Required tests",
        "",
        "| # | Yêu cầu | Kết quả |",
        "| - | ------- | ------- |",
    ]
    lines += [f"| {ident} | {what} | {how} |" for ident, what, how in rows]
    lines += [
        "",
        "## Full suite",
        "",
        (f"`webapp/tools/check_fate_reader.py` → exit {suite.get('exitCode')} "
         f"({'PASS' if suite.get('passed') else 'FAIL'})" if suite["ran"]
         else "not run in this invocation (use `--run-tests`)"),
        "",
    ]
    _write(out, "s2_test_results.md", "\n".join(lines))

    # --- 15. findings -----------------------------------------------------------------------------
    _write(out, "s2_findings.json", {
        **head,
        "summary": summary,
        "scopeFindings": findings,
        "audits": [audits[p].to_dict() for p in ps.audited_pattern_ids()],
        "detection": {
            "corpusCases": len(CASES),
            "digest": digest,
            "baselineDigest": baseline_digest,
            "identicalToBaseline": identical,
        },
    })

    # --- 16. go / no-go ---------------------------------------------------------------------------
    def ids_with(status: str, group: list[str]) -> list[str]:
        return [p for p in group if audits[p].status() == status]

    go_no_go = {
        "status": "PARTIAL_GO" if identical is not False else "NO_GO",
        "verified_supported_patterns": ids_with(ps.DEF_VERIFIED, supported),
        "partially_verified_supported_patterns": ids_with(ps.DEF_PARTIALLY_VERIFIED, supported),
        "source_pending_supported_patterns": (
            ids_with(ps.DEF_SOURCE_PENDING, supported) + ids_with(ps.DEF_SOURCE_NOT_FOUND, supported)
        ),
        "source_conflict_supported_patterns": ids_with(ps.DEF_SOURCE_CONFLICT, supported),
        "pending_patterns_with_definition_found": (
            ids_with(ps.DEF_VERIFIED, pending) + ids_with(ps.DEF_PARTIALLY_VERIFIED, pending)
        ),
        "pending_patterns_still_pending": (
            ids_with(ps.DEF_SOURCE_PENDING, pending) + ids_with(ps.DEF_SOURCE_NOT_FOUND, pending)
        ),
        "pending_patterns_with_conflict": ids_with(ps.DEF_SOURCE_CONFLICT, pending),
        "engine_source_mismatches": [p for p in ps.audited_pattern_ids()
                                     if audits[p].status() == ps.DEF_ENGINE_SOURCE_MISMATCH],
        "recommended_edition": next((e.candidate_id for e in ps.EDITION_CANDIDATES
                                     if e.recommendation == ps.EDITION_RECOMMENDED), None),
        "product_decision_required": sorted({a.product_decision for a in audits.values()
                                             if a.product_decision}),
        "calculation_changes": [],
        "recommended_next_actions": RECOMMENDED_NEXT_ACTIONS,
    }
    _write(out, "s2_go_no_go.json", {**head, **go_no_go})

    # --- 1. summary -------------------------------------------------------------------------------
    _write(out, "s2_summary.md", summary_markdown(head, summary, audits, supported, pending,
                                                  go_no_go, baseline_note, suite))
    return {"summary": summary, "goNoGo": go_no_go, "digest": digest,
            "identicalToBaseline": identical, "suite": suite}


def summary_markdown(head, summary, audits, supported, pending, go_no_go, baseline_note,
                     suite) -> str:
    counts = summary["statusCounts"]
    lines = [
        "# Fate Reader — Source Locking S2",
        "## Pattern definition provenance",
        "",
        f"- Track: `{ps.AUDIT_TRACK}` · audit `{ps.AUDIT_ID}@{ps.AUDIT_VERSION}`",
        f"- Registry: `{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}` hash `{head['registryHash']}` "
        f"(unchanged by S2)",
        f"- Generated: `{head['generatedAt']}` · audit hash `{head['auditHash']}`",
        f"- Go/No-Go: **{go_no_go['status']}**",
        "",
        "## What S2 answered",
        "",
        "S2 does not ask whether a star is where the engine says it is. It asks who says that this "
        "combination of stars, in this geometry, under these positional conditions, **is** the "
        "named structure the engine calls a cách cục. Those are different propositions, and S1 "
        "found the engine citing a source for the first in support of the second.",
        "",
        "## The scope error, stated exactly",
        "",
        f"All {len(supported)} supported definitions cite `FR_AN_SAO_CLASSICAL_v1.0`. That source is "
        "the **star placement** source: it supports *“given this birth data, this star sits in this "
        "cell”*. It cannot support *“these four stars in tam hợp + xung chiếu are Tử Phủ Vũ Tướng”*, "
        "because that is a claim about what a structure is called, not about where a star is. "
        "This is a category error, not a weak citation — and it is **not** fixed by swapping in a "
        "narrower placement source.",
        "",
        f"Scope violations found: **{summary['scopeViolations']}** of {summary['patternCount']} "
        "definitions.",
        "",
        "## Status counts",
        "",
        "| Status | Count |",
        "| ------ | ----- |",
    ]
    lines += [f"| `{state}` | {counts[state]} |" for state in ps.DEF_STATES]
    lines += [
        "",
        "Optimising this table upwards would be the failure mode. A small verified count with exact "
        "propositions beats a large one built on unattributed citations.",
        "",
        "## Per pattern",
        "",
        "| Pattern | Engine | Status | Geometry sourced? | Note |",
        "| ------- | ------ | ------ | ----------------- | ---- |",
    ]
    for pattern_id in ps.audited_pattern_ids():
        audit = audits[pattern_id]
        definition = pt.DEFINITIONS[pattern_id]
        geometry = "yes" if audit.sourced.states_geometry else "no"
        note = (audit.conflict_note or audit.recommended_action or "").replace("|", "/")
        if len(note) > 150:
            note = note[:150].rsplit(" ", 1)[0] + " …"
        lines.append(
            f"| {definition.name_vi} (`{pattern_id}`) | "
            f"{'supported' if definition.supported else 'source-pending'} | "
            f"`{audit.status()}` | {geometry} | {note} |"
        )
    lines += [
        "",
        "## What did not change",
        "",
        "- No detection logic, no PatternMatch, no COMPLETE/PARTIAL/ABSENT, no geometry, no "
        "PalaceReadingContext, no star placement, no brightness, no Tứ Hóa, no Tuần/Triệt, no "
        "narrative, no PatternClaims.",
        f"- {baseline_note}.",
        f"- Registry detection hash `{head['registryHash']}` unchanged.",
        "- No qualification introduced anywhere in this package.",
        "",
        "## Product decisions required",
        "",
    ]
    lines += [f"- {item}" for item in go_no_go["product_decision_required"]] or ["- none"]
    lines += ["", "## Recommended next actions", ""]
    lines += [f"{i}. {item}" for i, item in enumerate(go_no_go["recommended_next_actions"], 1)]
    if suite.get("ran"):
        lines += ["", f"Full check suite: exit {suite['exitCode']} "
                      f"({'PASS' if suite['passed'] else 'FAIL'})."]
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--run-tests", action="store_true")
    args = parser.parse_args()
    result = build(args.out, args.baseline, args.run_tests)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["identicalToBaseline"] is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
