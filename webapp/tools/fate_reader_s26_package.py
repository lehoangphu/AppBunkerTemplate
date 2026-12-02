"""Render the Source Locking S2.6 pattern-semantic-correction package.

    py -3.11 webapp/tools/fate_reader_s26_package.py --out <dir> [--run-tests]

Everything is generated from the shipped code — ``pattern_registry_v2``, the V2 engine, the claim
layer and the V1 registry it replaced — so the package cannot drift from what actually runs. Unlike
the S2.5 generator, this one **expects** the corpus to move: S2.6 is a correction phase, so a
PatternMatch that changed is the deliverable rather than a reason to stop. What it refuses is a
change with no approved decision behind it, and ``s26_go_no_go.json`` says ``NO_GO`` if it finds one.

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

from fate_reader import (  # noqa: E402
    claims, pattern_engine_v2 as e2, pattern_registry_v2 as v2, patterns as pt, pdf as fr_pdf,
    qualification as qual, tuvi,
)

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

#: Every decision D1–D9 the brief declared approved, and where it landed. "Implemented" here means
#: *the registry and the engine do it*, not "we agree with it" — D4 and D6 are deliberately deferred
#: and say so, because a deferral recorded is a decision and a deferral unrecorded is a hole.
DECISIONS = [
    ("D1", "Tử Phủ Vũ Tướng → STAR_FAMILY", "IMPLEMENTED", ["TU_PHU_VU_TUONG_FAMILY"], ""),
    ("D2", "Sát Phá Tham → STAR_FAMILY", "IMPLEMENTED",
     ["SAT_PHA_THAM_FAMILY", "SAT_PHA_THAM_HOI_MENH"],
     "Bản neo Mệnh được khai, giữ SOURCE_PENDING vì chỉ có nguồn hạng ba."),
    ("D3", "Không Kiếp / Hỏa Linh đồng cung → DESCRIPTIVE_CONFIGURATION", "IMPLEMENTED",
     ["KHONG_KIEP_DONG_CUNG_CONFIG", "HOA_LINH_DONG_CUNG_CONFIG"], ""),
    ("D4", "Mã đầu đới kiếm → VIETNAMESE_VARIANT", "DEFERRED_WITH_BLOCKER",
     ["MA_DAU_DOI_KIEM_VIETNAMESE"],
     "Biến thể đã chọn; định nghĩa còn ba chỗ chưa tất định nên không productionize (§9)."),
    ("D5", "Sáu giáp cách → named giáp Mệnh + descriptive any-palace", "IMPLEMENTED",
     [f"{p}_MENH" for p in ("GIAP_KHONG_KIEP", "GIAP_HOA_LINH", "GIAP_TA_HUU",
                            "GIAP_XUONG_KHUC", "GIAP_KHOI_VIET")]
     + [f"{p}_CONFIG" for p in ("GIAP_KINH_DA", "GIAP_KHONG_KIEP", "GIAP_HOA_LINH",
                                "GIAP_TA_HUU", "GIAP_XUONG_KHUC", "GIAP_KHOI_VIET")], ""),
    ("D6", "Kình–Đà named form waits for transformation architecture", "DEFERRED_BY_DECISION",
     ["GIAP_KINH_DA_HOA_KY_MENH", "GIAP_KINH_DA_CONFIG"],
     "Hình học bất kỳ cung vẫn mô tả được; bản có tên ARCHITECTURE_PENDING."),
    ("D7", "Vô chính diệu → PALACE_STATE + MENH_VO_CHINH_DIEU", "IMPLEMENTED",
     ["PALACE_VO_CHINH_DIEU", "MENH_VO_CHINH_DIEU"], ""),
    ("D8", "Nhật Nguyệt → PATTERN_FAMILY only", "IMPLEMENTED", ["NHAT_NGUYET_FAMILY"], ""),
    ("D9", "TRANSFORMATION_PATTERN_MUST_USE_ACTIVE_TU_HOA_SCHOOL", "IMPLEMENTED", [],
     "Chính sách được cưỡng chế lúc dựng concept; không transformation pattern nào được kích hoạt."),
]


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


def semantic_diff(charts) -> dict:
    """V1 and V2 side by side, per chart per concept, categorised — §18.

    Imported from the test module rather than reimplemented: a package that computes the diff its
    own way is a package that can pass while the tests fail.
    """
    sys.path.insert(0, str(WEBAPP / "tools"))
    from check_fate_reader import _s26_corpus_diff  # noqa: PLC0415

    return _s26_corpus_diff(charts)


def _rows_to_csv(rows: list[dict], columns: list[str]) -> str:
    import csv  # noqa: PLC0415
    import io  # noqa: PLC0415

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: (", ".join(row[c]) if isinstance(row.get(c), list) else row.get(c, ""))
                         for c in columns})
    return buffer.getvalue()


def build(out: Path, run_tests: bool) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    head = {
        "track": v2.TRACK,
        "generatedAt": generated,
        "registryV1": f"{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}",
        "registryV1Hash": pt.REGISTRY_MANIFEST.hash,
        "registryV2": v2.REGISTRY_V2_ID,
        "registryV2Hash": v2.MANIFEST.hash,
        "detectionVersionV2": v2.DETECTION_VERSION_V2,
    }
    charts = corpus()

    # --- registry -------------------------------------------------------------------------------
    _write(out, "s26_registry_v2.json", {
        **head,
        "manifest": v2.MANIFEST.to_dict(),
        "summary": v2.summary(),
        "tuHoaSchoolPolicy": v2.TU_HOA_SCHOOL_POLICY,
        "primaryClassicalPatternWitness": v2.PRIMARY_CLASSICAL_PATTERN_WITNESS,
        "concepts": [c.to_dict() for c in v2.CONCEPT_LIST],
    })

    _write(out, "s26_v1_v2_migration.json", {
        **head,
        "legacyIdProductionReachability": {
            old: v2.legacy_id_production_reachability(old) for old in sorted(v2.LEGACY_MIGRATION)
        },
        "migrations": [v2.LEGACY_MIGRATION[o].to_dict() for o in sorted(v2.LEGACY_MIGRATION)],
        "deprecationMetadata": [v2.deprecation_metadata(o) for o in sorted(v2.LEGACY_MIGRATION)],
    })

    # --- fixtures --------------------------------------------------------------------------------
    families, configs, matches, states, claim_rows = [], [], [], [], []
    for label, chart in charts:
        ontology_set = e2.natal_ontology_set(chart)
        for record in ontology_set.star_families:
            families.append({"case": label, **record.to_dict()})
        for record in ontology_set.descriptive_configurations:
            configs.append({"case": label, **record.to_dict()})
        for record in ontology_set.pattern_matches:
            matches.append({"case": label, **record.to_dict()})
        for record in ontology_set.palace_states:
            states.append({"case": label, **record.to_dict()})
        claim_set = claims.build(chart)
        for kind in (claims.KIND_PATTERN, claims.KIND_STAR_FAMILY, claims.KIND_DESCRIPTIVE,
                     claims.KIND_PALACE_STATE):
            for claim in sorted(claim_set.by_kind(kind), key=lambda c: c.claim_id):
                claim_rows.append({"case": label, **claim.to_dict()})

    _write(out, "s26_star_families_fixture.json", {**head, "records": families})
    _write(out, "s26_descriptive_configurations_fixture.json", {**head, "records": configs})
    _write(out, "s26_pattern_matches_fixture.json", {**head, "records": matches})
    _write(out, "s26_palace_states_fixture.json", {**head, "records": states})
    _write(out, "s26_claims_fixture.json", {**head, "claims": claim_rows})

    # --- corpus diff and narrative diff -----------------------------------------------------------
    diff = semantic_diff(charts)
    _write(out, "s26_corpus_semantic_diff.json", {
        **head,
        "categories": sorted(diff["counts"]),
        "counts": diff["counts"],
        "unexpectedChanges": diff["unexpectedChanges"],
        "rows": diff["rows"],
    })

    narrative = []
    for old_id in sorted(v2.LEGACY_MIGRATION):
        migration = v2.LEGACY_MIGRATION[old_id]
        if not migration.expected_narrative_impact:
            continue
        narrative.append({
            "conceptV1": old_id,
            "oldWording": (f"cách {pt.DEFINITIONS[old_id].name_vi}"
                           if pt.assertion_terms(old_id) else pt.DEFINITIONS[old_id].name_vi),
            "newWording": ", ".join(
                v2.CONCEPTS[i].display_name_vi for i in migration.new_concept_ids
                if i in v2.CONCEPTS
            ),
            "change": migration.expected_narrative_impact,
            "decisionId": migration.decision_id,
        })
    _write(out, "s26_narrative_diff.json", {**head, "changes": narrative})

    _write(out, "s26_snapshot_reference.json", {
        **head,
        "note": ("S2.6 KHÔNG di trú snapshot ngữ nghĩa hợp nhất (§17). Điều bắt buộc là provenance "
                 "của cách cục phải mang version/hash của registry V2, và mọi match V2 phải trỏ về "
                 "snapshot_id hiện hành — cả hai được kiểm ở đây."),
        "unifiedSnapshotMigration": "OPEN — finding vẫn để mở",
        "snapshots": [
            {
                "case": label,
                "snapshotId": e2.natal_ontology_set(chart).snapshot_id,
                "registryV2Hash": e2.natal_ontology_set(chart).manifest.hash,
                "allMatchesShareSnapshot": len({
                    m.pattern_match_id.split(":")[1]
                    for m in e2.natal_ontology_set(chart).pattern_matches
                }) <= 1,
            }
            for label, chart in charts[:4]
        ],
    })

    # --- findings ---------------------------------------------------------------------------------
    findings = [
        {
            "findingId": "S26_F1_MA_DAU_DOI_KIEM_AMBIGUOUS",
            "severity": "BLOCKER_FOR_CONCEPT",
            "concept": "MA_DAU_DOI_KIEM_VIETNAMESE",
            "detail": v2.CONCEPTS["MA_DAU_DOI_KIEM_VIETNAMESE"].blocking_prerequisite,
            "consequence": ("V1 dò bản rộng nhất và bản đó dừng chạy, nên tên cách này biến mất "
                            "khỏi bản luận cho tới khi ba câu hỏi được trả lời."),
            "askOfOwner": ("Chốt: (1) 'hội chiếu' = tam hợp 3 cung hay tam phương tứ chính 4 cung; "
                           "(2) Hình và Mã có phải cùng hội về một cung đích không; (3) cung đích là "
                           "Mệnh, hay Mệnh hoặc Quan Lộc."),
        },
        {
            "findingId": "S26_F2_QUY_TINH_GIAP_MENH_PREREQUISITE",
            "severity": "PREREQUISITE",
            "concept": "QUY_TINH_GIAP_MENH",
            "detail": v2.CONCEPTS["QUY_TINH_GIAP_MENH"].blocking_prerequisite,
            "consequence": ("Bản chính văn 魁鉞夾命 vẫn chạy (§6 lựa chọn B), nên không có sao nào bị "
                            "âm thầm bỏ khỏi định nghĩa."),
            "askOfOwner": "Duyệt việc thêm Ân Quang / Thiên Quý vào canon.ALL_STAR_CODES.",
        },
        {
            "findingId": "S26_F3_KINH_DA_ARCHITECTURE",
            "severity": "ARCHITECTURE",
            "concept": "GIAP_KINH_DA_HOA_KY_MENH",
            "detail": v2.CONCEPTS["GIAP_KINH_DA_HOA_KY_MENH"].blocking_prerequisite,
            "consequence": "Kình–Đà giáp vẫn được mô tả ở mọi cung, chỉ không mang tên cách.",
            "askOfOwner": "Duyệt một lớp được phép thấy tứ hóa cho transformation pattern (S2.7+).",
        },
        {
            "findingId": "S26_F4_CNDL_GEOMETRY_READING",
            "severity": "INTERPRETATION_RECORDED",
            "concept": "CO_NGUYET_DONG_LUONG_MENH_DAN_THAN",
            "detail": ("Bản ghi S2.5 nói 'bốn sao phân bố trên tam hợp của Mệnh'. S2.6 dựng nó là "
                       "TAM PHƯƠNG TỨ CHÍNH của Mệnh (4 cung: Mệnh + 2 cung tam hợp + cung xung "
                       "chiếu). Lý do: V1 quét đúng hình dạng ấy (tam hợp + xung chiếu) nhưng trên "
                       "MỌI trục và không neo cung nào; thay đổi được duyệt là THÊM cái neo, nên "
                       "giữ nguyên hình dạng khung và neo nó vào Mệnh là thay đổi truy được về "
                       "quyết định. Bản 4 cung hẹp hơn bản 6 cung của V1, nên nó chỉ bớt match."),
            "consequence": "Ghi lại để nếu doctrine muốn tam hợp 3 cung thì đó là một sửa đổi có chủ đích.",
            "askOfOwner": "Xác nhận cách đọc 4 cung, hoặc yêu cầu 3 cung.",
        },
        {
            "findingId": "S26_F5_UNIFIED_SNAPSHOT_STILL_OPEN",
            "severity": "OPEN_FINDING",
            "concept": "",
            "detail": "§17 — chưa di trú snapshot ngữ nghĩa hợp nhất; finding của phase trước vẫn mở.",
            "consequence": "Không ảnh hưởng S2.6; provenance của registry V2 đã có mặt đầy đủ.",
            "askOfOwner": "Không cần hành động trong S2.6.",
        },
    ]
    _write(out, "s26_findings.json", {**head, "findings": findings})

    # --- tests --------------------------------------------------------------------------------------
    test_lines = [
        "# S2.6 — test results",
        "",
        f"- generated: `{generated}`",
        f"- registry V1: `{head['registryV1']}` hash `{head['registryV1Hash']}` (unchanged)",
        f"- registry V2: `{head['registryV2']}` hash `{head['registryV2Hash']}`",
        "",
    ]
    test_status = "NOT_RUN"
    if run_tests:
        proc = subprocess.run(  # noqa: S603
            [sys.executable, str(WEBAPP / "tools" / "check_fate_reader.py")],
            capture_output=True, text=True, encoding="utf-8", cwd=str(WEBAPP),
        )
        test_status = "PASS" if proc.returncode == 0 else "FAIL"
        tail = (proc.stdout or "").strip().splitlines()[-1:] or [""]
        test_lines += [
            f"## `check_fate_reader.py` — **{test_status}** (exit {proc.returncode})",
            "",
            "```",
            *[line[:2000] for line in tail],
            "```",
            "",
        ]
        if proc.returncode != 0:
            test_lines += ["```", (proc.stdout or "")[-4000:], "```", ""]
    test_lines += [
        "## What check (36) asserts",
        "",
        "| Group | Assertion |",
        "| ----- | --------- |",
        "| B | Registry V2 exists, is not a draft, and V1's hash is unchanged |",
        "| C | Star families produce no `PatternMatch` and no claim containing the word *cách* |",
        "| D | Descriptive configurations are reportable and refused when labelled a cách |",
        "| E | Named giáp forms match only when cung **Mệnh** is the flanked palace |",
        "| F | Kình–Đà named form stays pending; no transformation pattern is active |",
        "| G | Vô chính diệu split is real, one resolver, old id not reusable |",
        "| H | Cơ Nguyệt Đồng Lương requires Mệnh at Dần/Thân, proven both ways on the corpus |",
        "| I | Mã đầu đới kiếm: variant chosen, definition not productionized, blocker stated |",
        "| J | Pending families never detectable and their children never built |",
        "| K | Tứ hóa school policy refused a cross-school definition at construction |",
        "| L | 17/17 legacy ids unreachable; retired names refused by the gate |",
        "| M | Each claim kind carries its ontology type and its own wording |",
        "| N | No cross-layer completion, no qualification anywhere in the ontology set |",
        "| — | Phase 3B.1 still observes exactly the V2 named matches |",
        "| — | Corpus diff: `unexpected_changes == []` |",
        "| — | Clean room: two fresh runs identical |",
        "| — | Mutations M1–M12 all killed |",
        "",
    ]
    _write(out, "s26_test_results.md", "\n".join(test_lines))

    # --- mutations -------------------------------------------------------------------------------------
    sys.path.insert(0, str(WEBAPP / "tools"))
    from check_fate_reader import _s26_mutations  # noqa: PLC0415

    exemplar = tuvi.build_chart(12, 4, 1983, 14, "nam", 2026).to_dict()
    mutation_results = _s26_mutations(exemplar, claims.build(exemplar))
    _write(out, "s26_mutation_results.json", {
        **head,
        "allKilled": all(mutation_results.values()),
        "results": [{"mutation": name, "killedBy": killer or "NOT_KILLED",
                     "killed": bool(killer)}
                    for name, killer in sorted(mutation_results.items())],
    })

    # --- files changed ------------------------------------------------------------------------------
    changed = subprocess.run(  # noqa: S603
        ["git", "diff", "--stat", "origin/main...HEAD"],
        capture_output=True, text=True, encoding="utf-8", cwd=str(WEBAPP.parent),
    ).stdout or ""
    file_rows = []
    for line in changed.splitlines():
        if "|" not in line:
            continue
        path, _, rest = line.partition("|")
        file_rows.append({"path": path.strip(), "change": rest.strip(),
                          "role": _role_of(path.strip())})
    _write(out, "s26_files_changed.csv", _rows_to_csv(file_rows, ["path", "change", "role"]))

    # --- go / no-go ---------------------------------------------------------------------------------
    reclassified = [o for o, m in v2.LEGACY_MIGRATION.items() if m.action == v2.ACTION_RECLASSIFY]
    split = [o for o, m in v2.LEGACY_MIGRATION.items() if m.action == v2.ACTION_SPLIT]
    retired = [o for o, m in v2.LEGACY_MIGRATION.items()
               if m.action in (v2.ACTION_DEPRECATE, v2.ACTION_RETIRE)]
    new_named = [c.concept_id for c in v2.ACTIVE_CONCEPTS
                 if c.ontology_type in (v2.NAMED_PATTERN, v2.FLANK_PATTERN)]
    status = "GO"
    if diff["unexpectedChanges"] or not all(mutation_results.values()):
        status = "NO_GO"
    elif any(d[2].startswith("DEFERRED") for d in DECISIONS):
        status = "PARTIAL_GO"
    go_no_go = {
        "status": status,
        "implemented_decisions": [d[0] for d in DECISIONS if d[2] == "IMPLEMENTED"],
        "deferred_decisions": [
            {"id": d[0], "title": d[1], "state": d[2], "note": d[4]}
            for d in DECISIONS if d[2] != "IMPLEMENTED"
        ],
        "v1_registry_hash": pt.REGISTRY_MANIFEST.hash,
        "v2_registry_hash": v2.MANIFEST.hash,
        "reclassified_concepts": sorted(reclassified),
        "split_concepts": sorted(split),
        "retired_concepts": sorted(retired),
        "new_named_patterns": sorted(new_named),
        "expected_semantic_changes": [
            {"category": k, "count": n} for k, n in sorted(diff["counts"].items())
        ],
        "unexpected_changes": diff["unexpectedChanges"],
        "pending_pattern_families": sorted(v2.MANIFEST.family_concept_ids),
        "pending_concepts": sorted(v2.MANIFEST.pending_concept_ids),
        "test_status": test_status,
        "mutation_status": "ALL_KILLED" if all(mutation_results.values()) else "SOME_SURVIVED",
        "recommended_next_actions": [
            "Trả lời ba câu hỏi của Mã đầu đới kiếm (S26_F1) để productionize bản Việt Nam.",
            "Duyệt thêm Ân Quang / Thiên Quý vào bảng sao chuẩn để dựng 貴星夾命 (S26_F2).",
            "Duyệt kiến trúc transformation-pattern để dựng 羊陀夾忌 (S26_F3).",
            "Xác nhận cách đọc hình học 4 cung của Cơ Nguyệt Đồng Lương (S26_F4).",
            "Page-lock ấn bản 心一堂 2017 để nâng source_status khỏi SOURCE_PENDING.",
        ],
    }
    _write(out, "s26_go_no_go.json", {**head, **go_no_go})

    # --- summary -----------------------------------------------------------------------------------
    summary_md = _summary_md(head, diff, mutation_results, go_no_go, findings, test_status)
    _write(out, "s26_summary.md", summary_md)
    _pdf(out / "s26_report.pdf", head, go_no_go, diff, findings, mutation_results)
    return go_no_go


def _role_of(path: str) -> str:
    if "pattern_registry_v2" in path:
        return "V2 registry"
    if "pattern_engine_v2" in path:
        return "V2 engine"
    if "claims.py" in path:
        return "claim layer / export gate"
    if "check_fate_reader" in path:
        return "tests"
    if path.endswith(".md"):
        return "docs"
    return "consumer"


def _summary_md(head, diff, mutations, go_no_go, findings, test_status) -> str:
    lines = [
        "# Fate Reader — Source Locking S2.6, pattern semantic correction",
        "",
        f"- track: `{head['track']}`",
        f"- generated: `{head['generatedAt']}`",
        f"- registry V1: `{head['registryV1']}`, hash `{head['registryV1Hash']}` — **unchanged**",
        f"- registry V2: `{head['registryV2']}`, hash `{head['registryV2Hash']}`",
        f"- status: **{go_no_go['status']}**",
        "",
        "## What changed, in one paragraph",
        "",
        "S2.5 found that one category, `PatternDefinition`, was doing the work of seven, and that "
        "the engine was therefore asserting *cách cục* for things no source calls one. S2.6 makes "
        "that finding into code. `FR_PATTERN_REGISTRY@2.0` types every concept, and the claim layer "
        "publishes each type under its own kind with its own wording, so a star family can be "
        "described and can no longer be named a cách. V1 is preserved byte-for-byte for comparison "
        "and none of its seventeen ids can reach the narrative any more.",
        "",
        "## The ontology, as shipped",
        "",
        "| Type | Concepts | Detectable | What a reading may say |",
        "| ---- | -------- | ---------- | ---------------------- |",
    ]
    wording = {
        v2.NAMED_PATTERN: "`cấu trúc X có đủ …` — a cách",
        v2.FLANK_PATTERN: "`cấu trúc X có đủ …` — a cách, only when Mệnh is flanked",
        v2.TRANSFORMATION_PATTERN: "nothing yet — declared, never evaluated",
        v2.STAR_FAMILY: "`Bộ sao X hiện diện …` — never the word *cách*",
        v2.DESCRIPTIVE_CONFIGURATION: "`A và B đồng cung tại …` / `… tạo thế giáp tại cung …`",
        v2.PALACE_STATE: "`Cung X vô chính diệu.`",
        v2.PATTERN_FAMILY: "nothing — a label, never a detector",
    }
    for kind, ids in v2.by_ontology().items():
        active = [i for i in ids if v2.CONCEPTS[i].detectable]
        lines.append(f"| `{kind}` | {len(ids)} | {len(active)} | {wording[kind]} |")
    lines += [
        "",
        "## Decisions",
        "",
        "| Decision | State | Concepts |",
        "| -------- | ----- | -------- |",
    ]
    for did, title, state, ids, note in DECISIONS:
        lines.append(f"| **{did}** {title} | `{state}` | {', '.join(f'`{i}`' for i in ids) or '—'} |"
                     + (f" {note}" if note else ""))
    lines += [
        "",
        "## Corpus semantic diff",
        "",
        f"14 charts × 17 V1 concepts. `unexpected_changes` = **{len(diff['unexpectedChanges'])}**.",
        "",
        "| Category | Rows |",
        "| -------- | ---- |",
    ]
    for category, count in sorted(diff["counts"].items()):
        lines.append(f"| `{category}` | {count} |")
    lines += [
        "",
        "## Narrative corrections a reader will see",
        "",
        "| Before | After |",
        "| ------ | ----- |",
        "| Lá số có **cách** Sát Phá Tham. | Bộ sao Sát Phá Tham hiện diện trên bàn nguyên cục tại … |",
        "| Lá số có **cách** Tử Phủ Vũ Tướng. | Bộ sao Tử Phủ Vũ Tướng hiện diện … |",
        "| Cung X có **cách** Vô Chính Diệu. | Cung X vô chính diệu. |",
        "| Kình–Đà giáp cung Y là một **cách**. | Kình Dương – Đà La tạo thế giáp tại cung Y. |",
        "| Có **cách** Không Kiếp đồng cung. | Địa Không và Địa Kiếp đồng cung tại … |",
        "| Cơ Nguyệt Đồng Lương (bất kỳ trục nào). | Chỉ khi Mệnh tại Dần/Thân, trên tam phương tứ chính của Mệnh. |",
        "",
        "## Findings",
        "",
    ]
    for finding in findings:
        lines += [
            f"### `{finding['findingId']}` — {finding['severity']}",
            "",
            f"- concept: `{finding['concept'] or '—'}`",
            f"- {finding['detail']}",
            f"- consequence: {finding['consequence']}",
            f"- ask: {finding['askOfOwner']}",
            "",
        ]
    lines += [
        "## Tests and mutations",
        "",
        f"- `check_fate_reader.py`: **{test_status}**",
        f"- mutations: {sum(1 for v in mutations.values() if v)}/{len(mutations)} killed",
        "",
        "| Mutation | Killed by |",
        "| -------- | --------- |",
    ]
    for name, killer in sorted(mutations.items()):
        lines.append(f"| {name} | `{killer or 'NOT KILLED'}` |")
    lines += [
        "",
        "## Recommended next actions",
        "",
    ]
    lines += [f"1. {action}" for action in go_no_go["recommended_next_actions"]]
    lines.append("")
    return "\n".join(lines)


def _pdf(path: Path, head, go_no_go, diff, findings, mutations) -> None:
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

    head_line("Fate Reader — Source Locking S2.6", 18)
    body("Pattern semantic correction — V1 ontology → V2 ontology")
    body(f"Generated: {head['generatedAt']}\n"
         f"Registry V1: {head['registryV1']} (hash {head['registryV1Hash']}) — unchanged\n"
         f"Registry V2: {head['registryV2']} (hash {head['registryV2Hash']})\n"
         f"Status: {go_no_go['status']}")
    head_line("1. What changed")
    body("S2.5 established that a single PatternDefinition category was doing the work of seven, so "
         "the engine asserted 'cách cục' for star families, palace states and pieces of geometry "
         "that no source names. S2.6 implements the approved corrections: every concept is typed, "
         "each type has its own claim kind and its own wording, named flank patterns are anchored to "
         "cung Mệnh, and Cơ Nguyệt Đồng Lương requires Mệnh at Dần or Thân. V1 is preserved and none "
         "of its 17 ids can reach the narrative.")
    head_line("2. Ontology")
    for kind, ids in v2.by_ontology().items():
        active = [i for i in ids if v2.CONCEPTS[i].detectable]
        body(f"{kind}: {len(ids)} concept(s), {len(active)} detectable\n  "
             + ", ".join(ids))
    head_line("3. Decisions")
    for did, title, state, ids, note in DECISIONS:
        body(f"{did} — {title}\n  state: {state}" + (f"\n  {note}" if note else ""))
    head_line("4. Corpus semantic diff")
    body(f"unexpected_changes: {len(diff['unexpectedChanges'])}")
    for category, count in sorted(diff["counts"].items()):
        body(f"  {category}: {count}")
    head_line("5. Narrative corrections")
    for before, after in (
        ("Lá số có cách Sát Phá Tham.", "Bộ sao Sát Phá Tham hiện diện trên bàn nguyên cục tại …"),
        ("Cung X có cách Vô Chính Diệu.", "Cung X vô chính diệu."),
        ("Kình–Đà giáp cung Y là một cách.", "Kình Dương – Đà La tạo thế giáp tại cung Y."),
    ):
        body(f"TRƯỚC: {before}\nSAU:   {after}")
    head_line("6. Findings")
    for finding in findings:
        body(f"{finding['findingId']} [{finding['severity']}] {finding['concept']}\n"
             f"{finding['detail']}\nAsk: {finding['askOfOwner']}")
    head_line("7. Tests and mutations")
    body(f"check_fate_reader.py: {go_no_go['test_status']}\n"
         f"mutations: {sum(1 for v in mutations.values() if v)}/{len(mutations)} killed")
    head_line("8. Recommended next actions")
    for action in go_no_go["recommended_next_actions"]:
        body(f"• {action}")
    doc.output(str(path))


def main() -> int:
    parser = argparse.ArgumentParser(description="Render the S2.6 package")
    parser.add_argument("--out", required=True)
    parser.add_argument("--run-tests", action="store_true")
    args = parser.parse_args()
    out = Path(args.out).resolve()
    go_no_go = build(out, args.run_tests)
    print(f"S2.6 package → {out}  status={go_no_go['status']} "
          f"unexpected={len(go_no_go['unexpected_changes'])}")
    return 0 if go_no_go["status"] != "NO_GO" else 1


if __name__ == "__main__":
    raise SystemExit(main())

