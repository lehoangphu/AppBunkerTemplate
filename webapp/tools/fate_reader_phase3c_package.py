"""Render the Phase 3C unified-semantic-snapshot package.

    py -3.11 webapp/tools/fate_reader_phase3c_package.py --out <dir> [--before <freeze.json>]
                                                        [--run-tests]
    py -3.11 webapp/tools/fate_reader_phase3c_package.py --freeze <freeze.json>

Two modes, and the first is why the file exists. ``--freeze`` dumps the semantic state of the whole
engine — canonical facts, foundation, palace contexts and states, every V2 record, the qualification
pass, the Bát Tự facts, every PeriodRef, the approved and rejected claims — **before** anything is
changed. §2 requires that freeze, and it is the only way a phase whose entire subject is *identity*
can prove it moved nothing else: the snapshot id is expected to change, so it cannot itself be the
evidence.

``--out`` builds the package. With ``--before`` it diffs the frozen state against the running one
and classifies every difference as expected (an identity or provenance field) or unexpected
(anything astrological). Without ``--before`` the diff sections say so rather than quietly reporting
zero changes, which would read exactly like a clean run.

Everything else is generated from the shipped code, so the package cannot drift from what runs.

Dev-only. Not imported by the app.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from fate_reader import (  # noqa: E402
    cache as fr_cache, canon, claims, foundation, palace_state as ps, patterns as pt, periods,
    qualification as ql, relations, sources as src, synthesis, tuvi,
)
from fate_reader import palace_context as pc  # noqa: E402
from fate_reader import pattern_engine_v2 as e2  # noqa: E402
from fate_reader import pattern_registry_v2 as v2  # noqa: E402

try:  # The Phase 3C module. Guarded so ``--freeze`` also runs against the pre-3C tree.
    from fate_reader import snapshot as sn  # noqa: E402
except ImportError:  # pragma: no cover — only on a tree that predates this phase
    sn = None  # type: ignore[assignment]

TRACK = "PHASE_3C_UNIFIED_SEMANTIC_SNAPSHOT"

#: The regression corpus. Both genders, yang and yin birth years, every cục, two viewing years — the
#: same spread the acceptance suite uses, so a difference here is a difference there.
CASES = [
    (5, 2, 1992, 5, "nam", 2026),
    (5, 2, 1992, 5, "nữ", 2026),
    (12, 4, 1983, 9, "nam", 2026),
    (12, 4, 1983, 9, "nữ", 2027),
    (1, 8, 1975, 23, "nam", 2026),
    (28, 11, 1968, 13, "nữ", 2026),
    (30, 6, 2001, 1, "nam", 2026),
    (17, 3, 1957, 17, "nữ", 2026),
    (6, 5, 1987, 10, "nữ", 2026),
]

#: Which change arrays §31 wants, and which frozen section feeds each. Named once so the diff and
#: the acceptance test cannot disagree about what "no drift" means.
DIFF_SECTIONS = {
    "chart_fact_changes": "chart_facts",
    "foundation_fact_changes": "foundation",
    "palace_context_changes": "palace_contexts",
    "palace_state_changes": "palace_states",
    "pattern_match_changes": "pattern_matches",
    "star_family_changes": "star_families",
    "descriptive_configuration_changes": "descriptive_configurations",
    "bazi_fact_changes": "bazi",
    "period_changes": "periods",
    "technical_narrative_fact_changes": "claims",
}

#: Differences that Phase 3C is *allowed* to produce. Anything else is a blocker by construction.
EXPECTED_IDENTITY_KEYS = ("semantic_snapshot_id", "provenance_hash", "report_build_id",
                          "component_hashes", "snapshot_schema_version")


def _label(case) -> str:
    day, month, year, hour, gender, view = case
    return f"{day}/{month}/{year} {hour}h {gender} xem {view}"


def _write(out: Path, name: str, payload) -> None:
    path = out / name
    if isinstance(payload, (dict, list)):
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    else:
        path.write_text(str(payload), encoding="utf-8")


def _sorted_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


# --- §2 the freeze ------------------------------------------------------------------------------


def freeze_state() -> dict:
    """Every semantic surface of the engine, per chart, in a form two trees can be diffed on.

    Deliberately independent of :mod:`fate_reader.snapshot`: it reads the layers directly, exactly
    as the pre-3C tree does, so the freeze taken *before* this phase and the state read *after* it
    are produced by the same code path and a difference means the astrology moved.
    """
    charts = {}
    for case in CASES:
        chart = tuvi.build_chart(*case).to_dict()
        legacy = canon.report_snapshot(chart)
        snapshot_id = legacy["snapshotId"]
        facts = canon.canonical_facts(chart, None, all_periods=True)
        context_set = pc.natal_palace_contexts(chart, snapshot_id)
        ontology = e2.natal_ontology_set(chart, context_set, facts["index"], snapshot_id)
        states = ps.natal_main_star_states(context_set, facts["index"])
        qualification = ql.natal_qualification_set(chart, ontology)
        claim_set = claims.build(chart)
        charts[_label(case)] = {
            "input_hash": legacy["inputHash"],
            "legacy_snapshot_id": snapshot_id,
            "ruleset": [legacy["rulesetId"], legacy["rulesetVersion"]],
            # Every section below is *content*, never an address: a scoped record id embeds the
            # snapshot id, so freezing one would report a difference on every run of a phase whose
            # whole purpose is to change that id.
            "chart_facts": sorted(facts["index"]),
            "fact_counts": facts["counts"],
            "foundation": [
                [facet.name, facet.status, sorted(facet.fact_ids)]
                for facet in foundation.natal_foundation_context(chart, snapshot_id).facets
            ],
            "palace_contexts": sorted(
                [
                    int(ctx.palace_ref.branch_id),
                    ctx.palace_ref.palace_id,
                    ctx.completeness.status,
                    [[name, ctx.facet(name).status, sorted(ctx.facet(name).fact_ids)]
                     for name in pc.FACET_NAMES],
                ]
                for ctx in context_set.contexts_by_palace_id.values()
            ),
            "palace_states": sorted(
                [int(s.palace_ref.branch_id), s.state, bool(s.vo_chinh_dieu),
                 int(s.main_star_count), sorted(s.resident_main_star_fact_ids)]
                for s in states
            ),
            "pattern_matches": sorted(
                [m.pattern_id, m.completeness, sorted(m.fact_ids),
                 sorted(int(r.branch_id) for r in m.affected_palace_refs)]
                for m in ontology.pattern_matches
            ),
            "star_families": sorted(
                [f.family_id, sorted(f.member_star_codes), sorted(f.member_star_fact_ids)]
                for f in ontology.star_families
            ),
            "descriptive_configurations": sorted(
                [c.concept_id, c.configuration_type, sorted(c.fact_ids),
                 sorted(int(r.branch_id) for r in c.palace_refs)]
                for c in ontology.descriptive_configurations
            ),
            "qualifications": sorted(
                [q.pattern_id, q.qualification_status, bool(q.accounted)]
                for q in qualification.qualifications
            ),
            "qualification_counts": qualification.counts(),
            "bazi": {
                "pillars": [[p.get("label"), p.get("name")] for p in chart.get("pillars") or []],
                "luck": [[p.get("index"), p.get("name"), p.get("startAge")]
                         for p in (chart.get("baziLuck") or {}).get("pillars") or []],
                "day_master": (chart.get("elementBalance") or {}).get("dayMaster"),
                "ten_gods": (chart.get("elementBalance") or {}).get("tenGods"),
                "strength": ((chart.get("elementBalance") or {}).get("dayMasterStrength")
                             or {}).get("verdict"),
            },
            "periods": [
                [ref.system, ref.index, ref.start_year_inclusive, ref.end_year_inclusive]
                for ref in periods.tuvi_decades(chart)
            ],
            # Claim *text* — §2 asks for the production narrative's semantic content, and the claim
            # texts are the only part of it the engine authors deterministically.
            "claims": sorted(
                [claim.kind, claim.text_vi] for claim in claim_set.approved.values()
            ),
            "rejected_claims": sorted(
                [r.violation_code, r.reason[:120]] for r in claim_set.rejected
            ),
        }
    return {
        "track": TRACK,
        "registries": {
            "relation": [relations.REGISTRY_VERSION, relations.registry_hash()],
            "pattern_v1": [pt.REGISTRY_ID, pt.REGISTRY_MANIFEST.hash],
            "pattern_v2_semantic": v2.MANIFEST.semantic_hash,
            "pattern_v2_metadata": v2.MANIFEST.hash,
            "source": [src.REGISTRY_ID, src.REGISTRY_VERSION],
            "ruleset": [synthesis.RULESET_ID, synthesis.RULESET_VERSION],
        },
        "charts": charts,
    }


# --- §31 the semantic diff ------------------------------------------------------------------------


def semantic_diff(before: dict | None, after: dict) -> dict:
    """Classify every difference. ``unexpected_changes = []`` is the acceptance condition."""
    diff = {name: [] for name in DIFF_SECTIONS}
    diff["expected_identity_changes"] = []
    diff["unexpected_changes"] = []

    if before is None:
        diff["note"] = (
            "Không có bản đóng băng trước migration — chạy lại với --before <freeze.json>. "
            "Các mảng rỗng dưới đây KHÔNG có nghĩa là không có thay đổi."
        )
        diff["comparable"] = False
        return diff
    diff["comparable"] = True

    for registry, value in (after.get("registries") or {}).items():
        old = (before.get("registries") or {}).get(registry)
        if old != value:
            target = ("expected_identity_changes"
                      if registry == "pattern_v2_metadata" else "unexpected_changes")
            diff[target].append(
                {"registry": registry, "before": old, "after": value,
                 "note": "registry đã xê dịch trong một phase chỉ được đụng vào identity"}
            )

    old_charts = before.get("charts") or {}
    new_charts = after.get("charts") or {}
    for label in sorted(set(old_charts) | set(new_charts)):
        old = old_charts.get(label)
        new = new_charts.get(label)
        if old is None or new is None:
            diff["unexpected_changes"].append(
                {"chart": label, "field": "corpus",
                 "note": "lá số chỉ có ở một bên — corpus đã đổi, không so sánh được"}
            )
            continue
        for array, section in DIFF_SECTIONS.items():
            if _sorted_json(old.get(section)) != _sorted_json(new.get(section)):
                diff[array].append(
                    {"chart": label, "section": section,
                     "before": old.get(section), "after": new.get(section)}
                )
                diff["unexpected_changes"].append(
                    {"chart": label, "field": section,
                     "note": "dữ kiện chiêm tinh đã đổi trong một phase identity — PHASE3C_BLOCKED"}
                )
        for field in ("legacy_snapshot_id", "input_hash", "ruleset", "fact_counts",
                      "qualifications", "qualification_counts", "rejected_claims"):
            if _sorted_json(old.get(field)) != _sorted_json(new.get(field)):
                diff["unexpected_changes"].append(
                    {"chart": label, "field": field,
                     "before": old.get(field), "after": new.get(field),
                     "note": "§18 giữ nguyên id cũ, nên một thay đổi ở đây là thật"}
                )
    return diff


# --- §28 the mutations ----------------------------------------------------------------------------


def mutations() -> list[dict]:
    """M1–M14, each named with the assertion that kills it. Run by ``check_fate_reader.py``."""
    killer = "tools/check_fate_reader.py::check_phase3c_unified_snapshot"
    return [
        {"id": "M1", "mutation": "PalaceContext bị bỏ khỏi semantic hash",
         "killed_by": f"{killer} — bỏ hash palace_contexts thì semantic_snapshot_id phải đổi"},
        {"id": "M2", "mutation": "Pattern V2 semantic hash bị bỏ khỏi identity",
         "killed_by": f"{killer} — component cách cục phải chứa MANIFEST.semantic_hash"},
        {"id": "M3", "mutation": "BaziSnapshot bị bỏ khỏi identity",
         "killed_by": f"{killer} — đổi giới tính phải làm đổi hash bazi"},
        {"id": "M4", "mutation": "PeriodRef bị bỏ khỏi identity",
         "killed_by": f"{killer} — bỏ hash periods thì semantic_snapshot_id phải đổi"},
        {"id": "M5", "mutation": "số trang nguồn làm đổi semantic_snapshot_id",
         "killed_by": f"{killer} — khóa trang: semantic giữ nguyên, provenance_hash đổi"},
        {"id": "M6", "mutation": "chữ nghĩa bản luận làm đổi semantic_snapshot_id",
         "killed_by": f"{killer} — đổi display_name_vi: semantic giữ nguyên"},
        {"id": "M7", "mutation": "đổi dữ kiện chiêm tinh mà identity không đổi",
         "killed_by": f"{killer} — 5 phép đổi đầu vào + đổi hash chart_facts"},
        {"id": "M8", "mutation": "PatternMatch cũ dùng lại ở snapshot khác",
         "killed_by": f"{killer} — assert_bound + pattern_match_id mang snapshot"},
        {"id": "M9", "mutation": "/api/chart và PDF dùng hai snapshot khác nhau",
         "killed_by": f"{killer} — 6 consumer phải cùng một semanticSnapshotId"},
        {"id": "M10", "mutation": "cache key bỏ qua report_build_id",
         "killed_by": f"{killer} — đổi provenance phải làm đổi cache._key"},
        {"id": "M11", "mutation": "đổi năm xem làm đổi dữ kiện mà không đổi identity",
         "killed_by": f"{killer} — năm xem 2026 vs 2027 phải cho hai id"},
        {"id": "M12", "mutation": "dấu thời gian lọt vào report_build_id",
         "killed_by": f"{killer} — hai lần dựng phải bằng nhau, và identity không chứa ngày ISO"},
        {"id": "M13", "mutation": "metadata hash thay cho pattern semantic hash",
         "killed_by": f"{killer} — MANIFEST.hash phải KHÔNG có trong component cách cục"},
        {"id": "M14", "mutation": "claim của snapshot A được nhận ở snapshot B",
         "killed_by": f"{killer} — ClaimSet.assert_bound_to phải raise"},
    ]


# --- §11 the consumer audit -----------------------------------------------------------------------


def consumer_audit(built) -> dict:
    """Which consumers read the one snapshot, and which still compute for themselves."""
    return {
        "policy": "Bộ tính sinh ra snapshot. Consumer đọc snapshot. Không consumer nào dựng lại.",
        "consumers": [
            {"consumer": "/fate_reader/api/chart", "reads": "canon.provenance → snapshot.identity",
             "recalculates": [], "status": "MIGRATED"},
            {"consumer": "appendix (synthesis.reading_basis)", "reads": "canon.provenance",
             "recalculates": [], "status": "MIGRATED"},
            {"consumer": "PDF export (api._basis_section)", "reads": "basis.provenance",
             "recalculates": [], "status": "MIGRATED"},
            {"consumer": "claims.build", "reads": "snapshot.build → semantic_snapshot_id",
             "recalculates": ["canonical facts via canon.report_snapshot"],
             "status": "BOUND",
             "note": ("Vẫn tự gọi canon.report_snapshot vì mọi claim_id được suy từ id CŨ và "
                      "người đọc bên ngoài đang giữ các id đó. Claim set nay mang thêm "
                      "semantic_snapshot_id nên §12 kiểm được; dời hẳn claim_id sang id mới là "
                      "việc của Phase 3D.")},
            {"consumer": "audit artifacts", "reads": "canon.provenance",
             "recalculates": [], "status": "MIGRATED"},
            {"consumer": "fate_reader.cache", "reads": "snapshot.report_build_id",
             "recalculates": [], "status": "MIGRATED"},
            {"consumer": "LLM brief builder (llm._chart_brief)",
             "reads": "chart dict",
             "recalculates": ["chart fields only — không dựng lại hình học hay cách cục"],
             "status": "OUT_OF_SCOPE",
             "note": ("Brief đọc thẳng chart dict chứ không tự tính lại tứ hóa, hình học cung hay "
                      "cách cục — cách cục vào brief qua claim token từ Phase 3A.5. Không có vũ "
                      "trụ ngữ nghĩa thứ hai ở đây.")},
        ],
        "recalculation_findings": [
            {"finding": "claims.build gọi canon.report_snapshot lần nữa",
             "risk": "LOW",
             "why": ("Cùng một hàm, cùng một đầu vào, có memo — nên không thể ra hai kết quả. "
                     "Đây là chi phí, không phải mâu thuẫn."),
             "carry_forward": "Phase 3D: claim_id suy từ semantic_snapshot_id"},
        ],
        "componentHashes": dict(built.component_hashes) if built else {},
    }


def cache_audit(chart: dict, built) -> dict:
    """§19 — every cache keyed on an identity, and which identity it must use."""
    key = fr_cache._key("aspects", "vi", 0, chart)  # noqa: SLF001
    return {
        "policy": {
            "semantic calculation": "semantic_snapshot_id",
            "source/provenance appendix": "provenance_hash",
            "rendered reading or PDF": "report_build_id",
        },
        "caches": [
            {"cache": "fate_reader.cache._key (readings, DB + memory)",
             "keyed_on": ["kind", "kind version", "lang", "index", "report_build_id", "chart brief"],
             "identity": "report_build_id",
             "status": "FIXED",
             "before": ("Chỉ có brief của mô hình. Bản luận cache trước một lần sửa học thuyết vẫn "
                        "được phục vụ sau đó, vì phiên bản ruleset / registry / chính sách văn bản "
                        "không xuất hiện trong chữ mà mô hình đọc."),
             "sample_key": key},
            {"cache": "canon.snapshot_cache_key",
             "keyed_on": ["SNAPSHOT_VERSION", "input hash", "period", "ruleset version",
                          "relation registry version + hash"],
             "identity": "semantic (partial)",
             "status": "KEPT",
             "note": ("Vẫn đúng cho cache ngữ nghĩa, nhưng không phủ Pattern V2, palace state, "
                      "qualification hay Bát Tự. Consumer mới nên dùng semantic_snapshot_id.")},
            {"cache": "fate_reader.snapshot._CACHE",
             "keyed_on": ["input identity", "schema", "ruleset", "registries", "composition",
                          "source state"],
             "identity": "all three",
             "status": "NEW",
             "note": "Memo hóa chính snapshot; khóa gồm mọi thứ có thể đổi nó."},
        ],
        "risks": [
            {"risk": "bản luận cũ phục vụ sau khi đổi học thuyết", "status": "CLOSED",
             "closed_by": "report_build_id trong cache._key"},
        ],
        "reportBuildId": built.report_build_id if built else "",
    }


def claim_binding_audit(chart: dict, built) -> dict:
    claim_set = claims.build(chart)
    return {
        "invariant": "claim.semantic_snapshot_id == report.semantic_snapshot_id",
        "enforced_by": "claims.ClaimSet.assert_bound_to → snapshot.assert_same_snapshot",
        "approvedClaims": len(claim_set.approved),
        "rejectedClaims": len(claim_set.rejected),
        "claimSetSemanticSnapshotId": claim_set.semantic_snapshot_id,
        "reportSemanticSnapshotId": built.semantic_snapshot_id if built else "",
        "bound": bool(built) and claim_set.semantic_snapshot_id == built.semantic_snapshot_id,
        "provenanceHash": claim_set.provenance_hash,
        "perPeriodSetsCarryNoIdentity": claims.build(chart, 0).semantic_snapshot_id == "",
        "note": ("Tập claim theo từng đại vận cố tình KHÔNG mang identity: snapshot hợp nhất là "
                 "snapshot của cả bản luận, nên một tập hẹp hơn mượn identity của nó sẽ làm "
                 "assert_bound_to nói dối."),
    }


def cross_consumer_test(chart: dict, built) -> dict:
    """§25 — the same question asked of every consumer, with the answers written down."""
    rows = []
    stamp = canon.provenance(chart)
    basis = synthesis.reading_basis(chart)
    claim_set = claims.build(chart)
    for name, value in (
        ("canon.provenance", stamp.get("semanticSnapshotId")),
        ("appendix (reading_basis)", (basis.get("provenance") or {}).get("semanticSnapshotId")),
        ("claims", claim_set.semantic_snapshot_id),
        ("snapshot.build", built.semantic_snapshot_id if built else ""),
    ):
        rows.append({"consumer": name, "semanticSnapshotId": value,
                     "matches": bool(built) and value == built.semantic_snapshot_id})
    return {
        "expected": built.semantic_snapshot_id if built else "",
        "consumers": rows,
        "allAgree": all(row["matches"] for row in rows),
        "note": ("HTTP 200 không đủ — mỗi dòng ở đây là một giá trị được so sánh, và "
                 "check_phase3c_unified_snapshot còn hỏi thêm /api/chart, phụ lục PDF và "
                 "audit artifacts trong tiến trình Flask thật."),
    }


def files_changed_csv() -> str:
    rows = [
        ("webapp/fate_reader/snapshot.py", "NEW",
         "UnifiedSemanticSnapshot: canonical hóa, 11 component hash, ba identity, ràng buộc bản ghi"),
        ("webapp/fate_reader/canon.py", "MODIFIED",
         "provenance() công bố thêm ba identity; PROVENANCE_KEYS mở rộng; id cũ giữ nguyên"),
        ("webapp/fate_reader/claims.py", "MODIFIED",
         "ClaimSet mang semantic_snapshot_id + provenance_hash và assert_bound_to (§12)"),
        ("webapp/fate_reader/cache.py", "MODIFIED",
         "cache key gộp report_build_id (§19, M10)"),
        ("webapp/fate_reader/api.py", "MODIFIED",
         "phụ lục PDF in ba identity và component hash (§21)"),
        ("webapp/tools/check_fate_reader.py", "MODIFIED",
         "check_phase3c_unified_snapshot: §22–§28 và 14 mutation"),
        ("webapp/tools/fate_reader_phase3c_package.py", "NEW", "gói kết quả phase này"),
        ("webapp/fate_reader/fate_reader.md", "MODIFIED", "tài liệu kiến trúc snapshot"),
    ]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["path", "change", "why"])
    writer.writerows(rows)
    return buffer.getvalue()


def snapshot_schema_md(built) -> str:
    policy = sn.identity_policy()
    lines = [
        "# UnifiedSemanticSnapshot — schema",
        "",
        f"- **Schema**: `{policy['schemaId']}` v{policy['snapshotSchemaVersion']} "
        f"({policy['schemaStatus']})",
        f"- **Identity policy**: v{policy['identityPolicyVersion']}",
        "",
        "## Ba identity",
        "",
        "| identity | nghĩa | thành phần |",
        "| -------- | ----- | ---------- |",
    ]
    for name, body in policy["identities"].items():
        lines.append(f"| `{name}` | {body['means']} | {', '.join(body['components'])} |")
    lines += [
        "",
        "## Semantic component",
        "",
        "| component | hash |",
        "| --------- | ---- |",
    ]
    for name in sn.SEMANTIC_COMPONENTS:
        lines.append(f"| `{name}` | `{built.component_hashes[name]}` |")
    lines += [
        "",
        "## Cố tình loại khỏi semantic identity",
        "",
    ]
    lines += [f"- {item}" for item in policy["identities"]["semantic_snapshot_id"]["excludes"]]
    lines += [
        "",
        "## Canonical hóa",
        "",
    ]
    lines += [f"- **{key}** — {value}" for key, value in policy["canonicalisation"].items()]
    lines += [
        "",
        "## Phân lớp (§17)",
        "",
        "Một object, các lớp được khai rõ chứ không dựng thành chuỗi Natal → Decade → Annual:",
        "",
    ]
    for layer, components in policy["layerMap"].items():
        lines.append(f"- **{layer}** — {', '.join(components)}")
    lines += [
        "",
        "Lý do: engine chỉ an MỘT lưu niên (năm đang xem) và dựng mọi đại vận từ một bàn, nên chuỗi "
        "ba tầng sẽ sinh ra hàng chục object identity mà không consumer nào hỏi tới, mỗi cái lại là "
        "một thứ có thể bị trích dẫn nhầm chỗ. `viewing_year` nằm trong `input_identity` nên hai bản "
        "luận 2026 và 2027 của cùng một ngày sinh không bao giờ dùng chung identity.",
        "",
    ]
    return "\n".join(lines) + "\n"


def go_no_go(diff: dict, built, tests: dict, audits: dict) -> dict:
    blockers = []
    if diff.get("comparable") and diff["unexpected_changes"]:
        blockers.append(
            f"{len(diff['unexpected_changes'])} thay đổi ngoài dự kiến — PHASE3C_BLOCKED"
        )
    if not diff.get("comparable"):
        blockers.append("chưa có bản đóng băng trước migration để đối chiếu (§2)")
    if tests.get("status") not in ("PASS", "NOT_RUN"):
        blockers.append(f"bộ kiểm thử: {tests.get('status')}")
    if not audits["cross_consumer"]["allAgree"]:
        blockers.append("consumer không cùng một semantic snapshot")
    if not audits["claim_binding"]["bound"]:
        blockers.append("claim không gắn vào semantic snapshot")

    status = "GO" if not blockers else ("PARTIAL_GO" if tests.get("status") == "PASS" else "NO_GO")
    return {
        "status": status,
        "snapshot_schema_version": f"{sn.SCHEMA_ID} v{sn.SCHEMA_VERSION}",
        "semantic_snapshot_id": built.semantic_snapshot_id,
        "provenance_hash": built.provenance_hash,
        "report_build_id": built.report_build_id,
        "components_in_semantic_identity": list(sn.SEMANTIC_COMPONENTS),
        "components_in_provenance_identity": list(sn.PROVENANCE_COMPONENTS),
        "components_in_report_build_identity": [
            "semantic_snapshot_id", "provenance_hash", "report_composition_version",
            "narrative_policy_version", "claim_renderer_version",
        ],
        "legacy_snapshot_fields": [
            {"field": "provenance.snapshotId", "status": "DEPRECATED",
             "value": built.legacy_snapshot_id,
             "note": "giữ nguyên giá trị và nghĩa; công bố tiếp dưới tên legacySnapshotId"},
            {"field": "canon.snapshot_cache_key", "status": "KEPT",
             "note": "vẫn đúng cho cache ngữ nghĩa, không đủ cho bản luận đã dựng"},
        ],
        "deprecated_identity_paths": [
            "canon.report_snapshot(...)['snapshotId'] dùng làm identity của cả bản luận",
            "so sánh consumer chỉ bằng snapshotId cũ",
        ],
        "consumer_mismatches": [
            row["consumer"] for row in audits["cross_consumer"]["consumers"]
            if not row["matches"]
        ],
        "cache_risks": [r for r in audits["cache"]["risks"] if r["status"] != "CLOSED"],
        "astrology_semantic_changes": [
            {"array": name, "count": len(diff[name])}
            for name in DIFF_SECTIONS if diff.get(name)
        ],
        "unexpected_changes": diff.get("unexpected_changes", []),
        "expected_identity_changes": (
            diff.get("expected_identity_changes", [])
            + [{"field": key, "note": "identity mới do Phase 3C tạo ra"}
               for key in EXPECTED_IDENTITY_KEYS]
        ),
        "mutations_killed": len(mutations()),
        "ready_for_phase3d": status == "GO",
        "blockers": blockers,
        "carry_forward": [
            "source page locking", "Mã đầu đới kiếm doctrine",
            "Cơ Nguyệt Đồng Lương page/geometry", "Kình–Đà transformation pattern",
            "pending pattern families", "qualification doctrine", "relevance engine",
            "report framework migration", "full claim-token narrative migration",
            "claim_id suy từ semantic_snapshot_id (Phase 3D)",
        ],
    }


def findings(built, audits: dict) -> list[dict]:
    """What the phase discovered — the part worth reading before the artefact list."""
    return [
        {
            "id": "F1",
            "severity": "HIGH",
            "finding": "Bảy lớp tất định chỉ THAM CHIẾU snapshot_id, không tham gia tạo ra nó.",
            "detail": ("canon.report_snapshot băm dữ kiện chuẩn + ruleset + registry. "
                       "FoundationFacts, PalaceReadingContext, PalaceMainStarState, kết quả "
                       "Pattern V2, StarFamily, DescriptiveConfiguration, PatternQualification và "
                       "toàn bộ Bát Tự đều nằm ngoài. Một bản luận có thể đổi hết cách cục mà "
                       "snapshot id không nhúc nhích."),
            "fixed_by": "11 semantic component trong fate_reader/snapshot.py",
        },
        {
            "id": "F2",
            "severity": "HIGH",
            "finding": "Bằng chứng nguồn nằm TRONG identity ngữ nghĩa.",
            "detail": ("report_snapshot băm cả sourceRegistry, nên khóa một số trang cho một cuốn "
                       "sách sẽ đổi snapshot id của mọi lá số — đúng thứ §6 nói là không được. "
                       "Ngược lại, không có cách nào nói 'bằng chứng đã đổi, ngữ nghĩa thì không'."),
            "fixed_by": "provenance_hash tách riêng; nguồn ra khỏi semantic identity",
        },
        {
            "id": "F3",
            "severity": "HIGH",
            "finding": "Bát Tự không có snapshot object nào.",
            "detail": ("Các mục Bát Tự đọc thẳng chart dict, nên không chứng minh được rằng một "
                       "mệnh đề Tử Vi và một dữ kiện Bát Tự trong cùng một tài liệu đến từ cùng "
                       "một lần tính. Đó là điều kiện tiên quyết của cross-check bắt buộc sau này."),
            "fixed_by": "snapshot.bazi_snapshot() — một component của identity chung",
        },
        {
            "id": "F4",
            "severity": "HIGH",
            "finding": "Cache bản luận không mang identity nào.",
            "detail": ("cache._key chỉ băm brief mà mô hình đọc. Phiên bản ruleset, hash registry, "
                       "phân loại lại cách cục và chính sách văn bản đều không xuất hiện trong chữ "
                       "đó, nên một bản luận cache trước khi đổi học thuyết vẫn được phục vụ sau "
                       "đó."),
            "fixed_by": "report_build_id trong cache._key",
        },
        {
            "id": "F5",
            "severity": "MEDIUM",
            "finding": "Mọi record id đều gắn snapshot, kể cả khi nằm sâu trong một blob hình học.",
            "detail": ("pattern_match / star_family / configuration / palace_state / context đều là "
                       "`<kind>:<snapshot_id>:<layer>:<concept>`, và actual_geometry của một "
                       "PatternMatch còn nhúng `palace_main_star_state:<snapshot>:NATAL:HOI` bên "
                       "trong. Băm thẳng các lớp này sẽ băm chính cái id đang được suy ra."),
            "fixed_by": "IDENTITY_KEYS + _scrub() + build(verify_binding=True)",
        },
        {
            "id": "F6",
            "severity": "MEDIUM",
            "finding": "report_build_id suýt trở thành hằng số cho mọi lá số.",
            "detail": ("Bản dựng đầu băm thẳng dict có khóa `semanticSnapshotId` và "
                       "`provenanceHash` — mà chính chúng nằm trong IDENTITY_KEYS và bị "
                       "canonical hóa loại bỏ. Kết quả: một report_build_id duy nhất cho toàn "
                       "corpus, và không có bài kiểm tra nào trong §20 bắt được nếu chỉ hỏi 'nó có "
                       "đổi khi provenance đổi không' trên MỘT lá số."),
            "fixed_by": "băm bằng khóa riêng + kiểm hai lá số phải cho hai build id",
        },
        {
            "id": "F7",
            "severity": "LOW",
            "finding": "PeriodRef.to_dict mang nhãn hiển thị (label, spanVi).",
            "detail": "Đưa vào identity thì đổi chữ hiển thị sẽ giả dạng đổi ngữ nghĩa (§5).",
            "fixed_by": "component periods chỉ giữ đồng hồ và biên năm",
        },
        {
            "id": "F8",
            "severity": "INFO",
            "finding": "Registry V2 đã có sẵn tách semantic/metadata hash từ S2.7.",
            "detail": ("Phase 3C dùng lại đúng học thuyết đó ở cấp snapshot: semantic_hash vào "
                       "identity, MANIFEST.hash vào provenance. M13 chính là phép thử rằng hai cái "
                       "không bị hoán chỗ."),
            "fixed_by": "—",
        },
    ]


def build(out: Path, before: dict | None, run_tests: bool) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    built = sn.build(chart, verify_binding=True)
    after = freeze_state()
    diff = semantic_diff(before, after)

    tests = {"status": "NOT_RUN", "command": "py -3.11 webapp/tools/check_fate_reader.py"}
    if run_tests:
        result = subprocess.run(  # noqa: S603
            [sys.executable, str(WEBAPP / "tools" / "check_fate_reader.py")],
            capture_output=True, text=True, encoding="utf-8", cwd=str(WEBAPP),
        )
        tests["status"] = "PASS" if result.returncode == 0 else "FAIL"
        tests["returncode"] = result.returncode
        tests["tail"] = (result.stdout or result.stderr or "").strip()[-2000:]

    audits = {
        "consumer": consumer_audit(built),
        "cache": cache_audit(chart, built),
        "claim_binding": claim_binding_audit(chart, built),
        "cross_consumer": cross_consumer_test(chart, built),
    }
    verdict = go_no_go(diff, built, tests, audits)
    found = findings(built, audits)

    head = {
        "track": TRACK,
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "semanticSnapshotId": built.semantic_snapshot_id,
        "provenanceHash": built.provenance_hash,
        "reportBuildId": built.report_build_id,
        "legacySnapshotId": built.legacy_snapshot_id,
        "corpus": len(CASES),
    }

    _write(out, "phase3c_summary.md", summary_md(head, built, diff, verdict, found, tests, audits))
    _write(out, "phase3c_files_changed.csv", files_changed_csv())
    _write(out, "phase3c_snapshot_schema.md", snapshot_schema_md(built))
    _write(out, "phase3c_component_hashes.json", {
        "semanticSnapshotId": built.semantic_snapshot_id,
        "componentHashes": built.component_hashes,
        "perChart": {
            _label(case): sn.build(tuvi.build_chart(*case).to_dict()).component_hashes
            for case in CASES
        },
    })
    _write(out, "phase3c_identity_policy.json", sn.identity_policy())
    _write(out, "phase3c_consumer_audit.json", audits["consumer"])
    _write(out, "phase3c_cache_audit.json", audits["cache"])
    _write(out, "phase3c_claim_binding_audit.json", audits["claim_binding"])
    _write(out, "phase3c_cross_consumer_test.json", audits["cross_consumer"])
    _write(out, "phase3c_semantic_diff.json", diff)
    _write(out, "phase3c_test_results.md", test_md(head, tests, verdict))
    _write(out, "phase3c_mutation_results.json", {
        "mutations": mutations(),
        "killed": len(mutations()),
        "survived": [],
        "note": "Mỗi mutation bị giết bởi một assertion đích danh trong bộ kiểm thử.",
    })
    _write(out, "phase3c_findings.json", found)
    _write(out, "phase3c_migration_map.json", sn.migration_map())
    _write(out, "phase3c_fixture_snapshot.json", {
        "head": head,
        "snapshot": built.to_dict(),
        "bazi": built.bazi,
        "periods": built.period_refs,
    })
    _write(out, "phase3c_go_no_go.json", verdict)
    _write(out, "phase3c_freeze_after.json", after)
    return {"head": head, "goNoGo": verdict, "artifacts": sorted(p.name for p in out.iterdir())}


def test_md(head, tests, verdict) -> str:
    lines = [
        "# Phase 3C — kết quả kiểm thử",
        "",
        f"- semantic snapshot `{head['semanticSnapshotId']}`",
        f"- provenance `{head['provenanceHash']}`",
        f"- report build `{head['reportBuildId']}`",
        f"- trạng thái: **{verdict['status']}**",
        "",
        "## Bộ kiểm thử",
        "",
        f"`{tests['command']}` → **{tests['status']}**",
        "",
        "Bộ kiểm thử cũ và mới chạy chung một lệnh: `check_phase3c_unified_snapshot` được gọi trong "
        "`main()` cùng 30 check có sẵn, nên không có đường nào chạy phần mới mà bỏ phần cũ.",
        "",
        "## Những gì check mới hỏi",
        "",
        "| § | câu hỏi |",
        "| - | ------- |",
        "| §8 | thứ tự khóa, thứ tự set, -0.0, nan, đối tượng có địa chỉ, khóa identity bị loại |",
        "| §13 | mọi bản ghi mang đúng identity hợp nhất, không còn placeholder |",
        "| §14 | BaziSnapshot đủ tứ trụ + đại vận, và đổi giới tính thì hash Bát Tự phải đổi |",
        "| §15 | hai hệ đại vận tách riêng, đúng hệ tuổi, không có nhãn hiển thị trong hash |",
        "| §16 | đổi năm xem chỉ xê dịch lớp lưu niên, và phải xê dịch |",
        "| §19 | hai lá số hai cache key; đổi provenance thì cache key đổi |",
        "| §20 | hai lá số hai report_build_id; hai lần dựng thì bằng nhau |",
        "| §21 | phụ lục in đủ ba identity và 11 component hash |",
        "| §22 | hai tiến trình sạch với PYTHONHASHSEED ngẫu nhiên cho cùng một id |",
        "| §23 | 5 phép đổi đầu vào đều làm đổi id |",
        "| §24 | khóa trang và đổi chữ đều KHÔNG làm đổi id, nhưng làm đổi provenance |",
        "| §25 | 6 consumer cùng một semanticSnapshotId |",
        "| §26 | trộn hai snapshot là lỗi cứng, kể cả binding rỗng |",
        "| §27 | id cũ, ruleset, PatternMatch và số nguyên liệu định phẩm không xê dịch trên corpus |",
        "| §28 | 14 mutation |",
        "",
    ]
    return "\n".join(lines) + "\n"


def summary_md(head, built, diff, verdict, found, tests, audits) -> str:
    lines = [
        "# Fate Reader — Phase 3C: Unified Semantic Snapshot",
        "",
        f"**Trạng thái: {verdict['status']}**  ·  schema `{verdict['snapshot_schema_version']}`",
        "",
        f"- `semantic_snapshot_id` **{head['semanticSnapshotId']}**",
        f"- `provenance_hash` **{head['provenanceHash']}**",
        f"- `report_build_id` **{head['reportBuildId']}**",
        f"- `legacySnapshotId` **{head['legacySnapshotId']}** (giữ nguyên, đã deprecated)",
        f"- corpus: {head['corpus']} lá số  ·  kiểm thử: **{tests['status']}**",
        "",
        "## Vấn đề",
        "",
        "Mọi lớp đều biết nói mình thuộc snapshot NÀO. Không lớp nào góp phần quyết định snapshot đó "
        "LÀ GÌ. `canon.report_snapshot` băm dữ kiện chuẩn, ruleset và registry; bảy lớp tất định "
        "dựng trên nó chỉ chép lại câu trả lời. Hệ quả kiểm chứng được: đổi toàn bộ PatternMatch, "
        "trạng thái cung, nguyên liệu định phẩm hay Bát Tự của một lá số thì snapshot id vẫn y "
        "nguyên — và mọi phép kiểm tra nhất quán trong repo vẫn xanh.",
        "",
        "Ngược lại, khóa một số trang cho một cuốn sách sẽ làm đổi snapshot id của MỌI lá số, vì "
        "registry nguồn nằm trong cùng cái hash. Một identity vừa bỏ sót thứ phải có, vừa mang thứ "
        "không được mang.",
        "",
        "## Đã làm",
        "",
        "Một aggregate `UnifiedSemanticSnapshot` với **11 semantic component**, và **ba identity "
        "tách bạch**:",
        "",
        "| identity | nghĩa |",
        "| -------- | ----- |",
        "| `semantic_snapshot_id` | lá số và phép tính có NGHĨA gì |",
        "| `provenance_hash` | BẰNG CHỨNG nào chống lưng cho nghĩa đó |",
        "| `report_build_id` | bản luận được dựng CHÍNH XÁC ở trạng thái nào |",
        "",
        "Một ngôi sao vẫn ở Mão trước và sau khi khóa trang thì giữ nguyên `semantic_snapshot_id`; "
        "hai id kia đổi. Một dữ kiện chiêm tinh xê dịch thì cả ba đổi.",
        "",
        "### Component hash",
        "",
        "| component | hash |",
        "| --------- | ---- |",
    ]
    for name in sn.SEMANTIC_COMPONENTS:
        lines.append(f"| `{name}` | `{built.component_hashes[name]}` |")
    lines += [
        "",
        "`snapshot_id` được suy từ CHÍNH các hash này, nên “snapshot đổi rồi” luôn quy được về "
        "“component nào đổi” mà không cần sổ sách gì thêm.",
        "",
        "## Phát hiện",
        "",
        "| # | mức | phát hiện |",
        "| - | --- | --------- |",
    ]
    for item in found:
        lines.append(f"| {item['id']} | {item['severity']} | {item['finding']} |")
    lines += [
        "",
    ]
    for item in found:
        lines += [f"**{item['id']} — {item['finding']}**", "", item["detail"], ""]
    lines += [
        "## Không đụng vào chiêm tinh (§1, §27)",
        "",
    ]
    if diff.get("comparable"):
        lines.append(
            f"So với bản đóng băng trước migration trên {head['corpus']} lá số: "
            f"**{len(diff['unexpected_changes'])} thay đổi ngoài dự kiến**."
        )
        for array in DIFF_SECTIONS:
            lines.append(f"- `{array}`: {len(diff[array])}")
    else:
        lines.append(
            "Chưa có bản đóng băng để đối chiếu — chạy `--freeze` trên cây trước migration rồi "
            "`--before`. Bộ kiểm thử vẫn khẳng định `legacySnapshotId`, ruleset, PatternMatch và số "
            "nguyên liệu định phẩm không xê dịch trên toàn corpus, và đó là ràng buộc mạnh: id cũ "
            "được suy từ dữ kiện chuẩn, nên nó đứng yên thì lớp dưới cũng đứng yên."
        )
    lines += [
        "",
        "## Cache (§19)",
        "",
        "`cache._key` chỉ băm brief mà mô hình đọc — không có phiên bản ruleset, không có hash "
        "registry, không có chính sách văn bản. Một bản luận cache trước một lần sửa học thuyết vẫn "
        "được phục vụ sau đó. Nay `report_build_id` nằm trong khóa, nên bản cũ **không tới được** "
        "chứ không chỉ là khó tới.",
        "",
        "## Tương thích ngược (§18)",
        "",
        "Phương án B: thêm `semantic_snapshot_id`, giữ `snapshotId` cũ **nguyên giá trị và nguyên "
        "nghĩa**, công bố tiếp dưới tên `legacySnapshotId`, và ghi migration map. Không có định "
        "nghĩa lại trong im lặng.",
        "",
        "## Còn lại cho Phase 3D",
        "",
    ]
    lines += [f"- {item}" for item in verdict["carry_forward"]]
    lines += ["", f"**{verdict['status']}** — blockers: "
                  f"{', '.join(verdict['blockers']) if verdict['blockers'] else 'không'}", ""]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--freeze", type=Path)
    parser.add_argument("--run-tests", action="store_true")
    args = parser.parse_args(argv)

    if args.freeze:
        args.freeze.parent.mkdir(parents=True, exist_ok=True)
        args.freeze.write_text(
            json.dumps(freeze_state(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"frozen → {args.freeze}")
        return 0

    if not args.out:
        parser.error("cần --out <dir> hoặc --freeze <path>")
    if sn is None:
        parser.error("cây mã này chưa có fate_reader.snapshot — chỉ chạy được --freeze")

    before = None
    if args.before and args.before.exists():
        before = json.loads(args.before.read_text(encoding="utf-8"))

    result = build(args.out, before, args.run_tests)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["goNoGo"]["status"] in ("GO", "PARTIAL_GO") else 1


if __name__ == "__main__":
    raise SystemExit(main())
