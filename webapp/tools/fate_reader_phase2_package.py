"""Phase 2 review package for Fate Reader — the ten artefacts §22 of the brief asks for.

Dev-only, like ``check_fate_reader.py``. It computes nothing of its own: every number comes from the
canonical fact layer, :mod:`fate_reader.palace_context` and the check suite, so the package cannot
say something the engine does not.

    cd webapp
    python tools\\fate_reader_phase2_package.py <output-dir> [--before <fingerprint.json>]

``--before`` is a semantic fingerprint taken **before** the Phase 2 change (the same script writes
one with ``--fingerprint``); the semantic diff is that file against the current engine. Without it
the diff records that no baseline was supplied rather than silently claiming there were no changes.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fate_reader import canon, claims, foundation, palace_context as pc  # noqa: E402
from fate_reader import relations, synthesis, tuvi  # noqa: E402

#: The same spread ``check_fate_reader.py`` uses, plus the profile the refactor was filed against.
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

FIXTURE = (6, 5, 1987, 10, "nữ", 2026)

#: Files Phase 2 touched, and why. Written by hand because "what did this phase change" is a claim
#: about intent, and a git diff cannot state intent.
FILES_CHANGED = [
    ("webapp/fate_reader/palace_context.py", "added",
     "The Phase 2 read model: PalaceRef, LayerScope, PalaceFacet, BorrowedStarFact, "
     "PalaceReadingContext, PalaceContextCompleteness, NatalPalaceContextSet, PalaceContextBuilder."),
    ("webapp/fate_reader/foundation.py", "extended",
     "STATUS_NOT_EVALUATED added to the Phase 1 facet vocabulary (additive); the Tràng Sinh start "
     "table is now the single canonical source that tuvi.py imports."),
    ("webapp/fate_reader/tuvi.py", "extended",
     "_TRANG_SINH_START now imports foundation.TRANG_SINH_START instead of restating it. Same five "
     "values, no behaviour change."),
    ("webapp/tools/check_fate_reader.py", "extended",
     "check_phase2_palace_context() and _phase2_problems(): sections B–O of the brief, the property "
     "tests and mutations M1–M10."),
    ("webapp/tools/fate_reader_phase2_package.py", "added",
     "This script — the review package generator."),
    ("webapp/fate_reader/fate_reader.md", "extended",
     "The rebuild spec now documents the Phase 2 read model."),
]

#: Out-of-scope observations. Recorded rather than fixed, per §21.
FINDINGS = [
    {
        "finding_id": "P2-F1",
        "description": (
            "Phase 1 foundation facts and Phase 2 palace contexts both sit outside the canonical "
            "report snapshot hash. Contexts reference snapshot_id but do not contribute to it, so "
            "two builds could in principle carry the same snapshot id with different contexts."
        ),
        "affected_module": "fate_reader/canon.py (report_snapshot), fate_reader/palace_context.py",
        "severity": "medium",
        "recommended_phase": "the phase that makes report composition authoritative",
        "blocking_phase2": False,
    },
    {
        "finding_id": "P2-F2",
        "description": (
            "cát tinh / sát tinh classification exists only in prose (llm.py prompts and "
            "fate_reader.md), not as a canonical classification a fact can cite. self_palace "
            "therefore partitions stars into chính tinh / phụ tinh only, which is what the fact "
            "layer actually knows. Formalising the benefic/malefic split needs a named rule and a "
            "source and was not done here."
        ),
        "affected_module": "fate_reader/canon.py, fate_reader/llm.py",
        "severity": "medium",
        "recommended_phase": "Phase 3A (Pattern Engine) or a dedicated star-classification phase",
        "blocking_phase2": False,
    },
    {
        "finding_id": "P2-F3",
        "description": (
            "star_placement_source (FR_AN_SAO_CLASSICAL_v1.0) and void_rule_source "
            "(FR_TUAN_TRIET_MODIFIER_v2.0) are still SOURCE_PENDING in the ruleset, so every palace "
            "context is honestly SOURCE_PENDING rather than COMPLETE_FOR_PHASE2. This is the same "
            "open item the release gate already reports as DRAFT_UNVERIFIED_SOURCE; nothing in "
            "Phase 2 can close it, because closing it means locking an edition."
        ),
        "affected_module": "fate_reader/synthesis.py (MODULES)",
        "severity": "low",
        "recommended_phase": "source verification, independent of the phase plan",
        "blocking_phase2": False,
    },
    {
        "finding_id": "P2-F4",
        "description": (
            "The đại vận board reuses the natal star placement (BOARD_BY_LAYER maps DECADE to the "
            "natal board) while the lưu niên has its own L. board. That is what this engine "
            "computes, but it means a DECADE-scoped flank facet would cite natal-board stars. "
            "Phase 2 builds natal contexts only; a phase that builds decade contexts must decide "
            "explicitly whether a natal pair may flank a decade palace."
        ),
        "affected_module": "fate_reader/palace_context.py (BOARD_BY_LAYER), fate_reader/tuvi.py",
        "severity": "medium",
        "recommended_phase": "Phase 5/6 (decade and annual contexts)",
        "blocking_phase2": False,
    },
]


def _hash(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _chart(case) -> dict:
    day, month, year, hour, gender, view = case
    return tuvi.build_chart(day, month, year, hour, gender, view).to_dict()


def _label(case) -> str:
    day, month, year, hour, gender, view = case
    return f"{day}/{month}/{year} {hour}h {gender} xem {view}"


def fingerprint() -> dict:
    """The semantic fingerprint of the engine — what a Phase must not move unless it says so."""
    out = {
        "rulesetId": synthesis.RULESET_ID,
        "rulesetVersion": synthesis.RULESET_VERSION,
        "relationRegistryVersion": relations.REGISTRY_VERSION,
        "relationRegistryHash": relations.registry_hash(),
        "cases": [],
    }
    for case in CASES:
        chart = _chart(case)
        snapshot = canon.report_snapshot(chart)
        facts = canon.canonical_facts(chart, None, all_periods=True)
        claim_set = claims.build(chart)
        out["cases"].append(
            {
                "case": _label(case),
                "chartHash": _hash(chart),
                "snapshotId": snapshot["snapshotId"],
                "inputHash": snapshot["inputHash"],
                "reportStatus": snapshot["reportStatus"]["status"],
                "factCounts": facts["counts"],
                "factIds": sorted(facts["index"]),
                "approvedClaimIds": sorted(claim_set.approved),
                "rejectedClaimIds": sorted(c.claim_id for c in claim_set.rejected),
            }
        )
    return out


def semantic_diff(before: dict | None) -> dict:
    """Before vs now, in the four buckets the brief asks for.

    Phase 2 is additive: the palace contexts are a **new** read model that no existing consumer
    reads, so the expected addition list names them and every other bucket must be empty.
    """
    expected = [
        "fate_reader.palace_context: PalaceReadingContext read model (12 natal contexts per chart)",
        "fate_reader.foundation: STATUS_NOT_EVALUATED added to the facet vocabulary",
        "fate_reader.tuvi: _TRANG_SINH_START now imported from fate_reader.foundation",
    ]
    now = fingerprint()
    if before is None:
        return {
            "expected_additions": expected,
            "unexpected_changes": ["no baseline fingerprint supplied — diff not computed"],
            "removed_existing_facts": [],
            "changed_existing_facts": [],
        }
    unexpected: list[str] = []
    removed: list[str] = []
    changed: list[str] = []
    before_by_case = {case["case"]: case for case in before.get("cases", [])}
    for case in now["cases"]:
        old = before_by_case.get(case["case"])
        if old is None:
            unexpected.append(f"{case['case']}: not present in the baseline")
            continue
        for key in ("chartHash", "snapshotId", "inputHash", "reportStatus", "factCounts"):
            if old.get(key) != case.get(key):
                changed.append(f"{case['case']}: {key} {old.get(key)!r} → {case.get(key)!r}")
        removed.extend(
            f"{case['case']}: fact {fact_id} disappeared"
            for fact_id in set(old.get("factIds") or ()) - set(case["factIds"])
        )
        unexpected.extend(
            f"{case['case']}: fact {fact_id} appeared in an existing family"
            for fact_id in set(case["factIds"]) - set(old.get("factIds") or ())
        )
        for key in ("approvedClaimIds", "rejectedClaimIds"):
            if set(old.get(key) or ()) != set(case.get(key) or ()):
                changed.append(f"{case['case']}: {key} changed")
    for key in ("rulesetId", "rulesetVersion", "relationRegistryVersion", "relationRegistryHash"):
        if before.get(key) != now.get(key):
            changed.append(f"registry: {key} {before.get(key)!r} → {now.get(key)!r}")
    return {
        "expected_additions": expected,
        "unexpected_changes": unexpected,
        "removed_existing_facts": removed,
        "changed_existing_facts": changed,
    }


def run_checks() -> dict:
    """Run the whole invariant suite and capture its verdict, rather than asserting it passed."""
    script = Path(__file__).resolve().parent / "check_fate_reader.py"
    result = subprocess.run(  # noqa: S603 — dev tool, fixed argv
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(script.parents[1]),
        check=False,
    )
    tail = [line for line in (result.stdout or "").splitlines() if line.strip()]
    return {
        "exitCode": result.returncode,
        "passed": result.returncode == 0,
        "summary": tail[-1] if tail else "",
        "stderrTail": (result.stderr or "").splitlines()[-5:],
    }


def mutation_results() -> dict:
    """Re-run the ten mutations here, so the package reports what it observed, not what it hoped.

    Each entry injects one break into a real context and records whether the Phase 2 verifier — the
    same one ``check_fate_reader.py`` uses — objected. A mutation that survives is a hole in the
    tests and is reported as ``survived``.
    """
    import copy
    import dataclasses

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_fate_reader as suite  # noqa: PLC0415

    chart = _chart(FIXTURE)
    builder = pc.PalaceContextBuilder(chart)
    scope = pc.natal_scope(chart)
    index = canon.canonical_facts(chart, None, all_periods=True)["index"]
    contexts = {c.palace_ref.branch_id: c
                for c in builder.natal_set().contexts_by_palace_id.values()}
    honest = contexts[0]
    vcd = next((c for c in contexts.values() if c.borrowed_star_facts), honest)
    annual = [f for f in builder.transformations if f.layer == synthesis.LAYER_ANNUAL]
    decade = [f for f in builder.transformations if f.layer == synthesis.LAYER_DECADE]
    luu_flanks = [f for f in builder.flanks if str(f.detail.get("kind")) == canon.KIND_LUU]

    results: list[dict] = []

    def record(mutation_id: str, description: str, context, mutated_index=None) -> None:
        problems = suite._phase2_problems(chart, context, builder, scope, mutated_index or index)  # noqa: SLF001
        results.append(
            {
                "mutation": mutation_id,
                "description": description,
                "killed": bool(problems),
                "killedBy": problems[:2],
            }
        )

    def record_raises(mutation_id: str, description: str, thunk, expected) -> None:
        try:
            thunk()
            killed, by = False, []
        except expected as exc:  # noqa: BLE001 — the expected refusal is the result
            killed, by = True, [f"{type(exc).__name__}: {exc}"]
        results.append(
            {"mutation": mutation_id, "description": description, "killed": killed, "killedBy": by}
        )

    m1_index = copy.deepcopy(index)
    m1_index[honest.resident_star_fact_ids[0]]["value"] = "TI"
    record("M1", "Tý and Tỵ swapped: a star fact filed at Tý whose branch code says Tỵ",
           honest, m1_index)
    record("M2", "wrong opposition palace (four away instead of six)",
           dataclasses.replace(honest, opposition=dataclasses.replace(
               honest.opposition, palace_refs=(builder.palace_ref(4, scope),))))
    record("M3", "wrong tam hợp palace",
           dataclasses.replace(honest, tam_hop=dataclasses.replace(
               honest.tam_hop,
               palace_refs=(builder.palace_ref(3, scope), builder.palace_ref(8, scope)))))
    record("M4", "cross-layer transformation leak: a lưu niên hóa in a natal context",
           dataclasses.replace(honest, transformations=dataclasses.replace(
               honest.transformations, status=pc.STATUS_PRESENT,
               fact_ids=(annual[0].fact_id,) if annual else ())))
    record("M4b", "cross-layer transformation leak: a đại vận hóa in a natal context",
           dataclasses.replace(honest, transformations=dataclasses.replace(
               honest.transformations, status=pc.STATUS_PRESENT,
               fact_ids=(decade[0].fact_id,) if decade else ())))
    if luu_flanks:
        record("M5", "cross-layer flank: a lưu niên pair flanking a natal cung",
               dataclasses.replace(honest, flank_patterns=dataclasses.replace(
                   honest.flank_patterns, status=pc.STATUS_PRESENT,
                   fact_ids=(luu_flanks[0].fact_id,))))
    record("M6", "a borrowed star promoted to a resident star",
           dataclasses.replace(vcd, resident_star_fact_ids=vcd.resident_star_fact_ids
                               + (vcd.borrowed_star_facts[0].star_fact_id,)))
    record_raises("M7", "a facet with no status, which would read as ABSENT",
                  lambda: pc.PalaceFacet(name="flank_patterns", status=None), pc.FacetStatusError)
    record("M8", "pattern_matches marked ABSENT without a Pattern Engine",
           dataclasses.replace(honest, pattern_matches=dataclasses.replace(
               honest.pattern_matches, status=pc.STATUS_ABSENT)))
    record("M8b", "patterns_checked = true without a Pattern Engine",
           dataclasses.replace(honest, completeness=dataclasses.replace(
               honest.completeness, patterns_checked=True)))
    doubled = dict(builder.natal_set().contexts_by_palace_id)
    doubled["THIEN_DI"] = doubled["MENH"]
    record_raises("M9", "two palaces sharing one cell",
                  lambda: pc.NatalPalaceContextSet(
                      snapshot_id=honest.snapshot_id, layer_signature=scope.signature,
                      contexts_by_palace_id=doubled), pc.PalaceContextError)
    record("M10", "source provenance dropped from a context",
           dataclasses.replace(honest, source_ids=()))
    record_raises("M10b", "a facet with no provenance",
                  lambda: pc.PalaceFacet(name="x", status=pc.STATUS_PRESENT, fact_ids=("a",),
                                         provenance=""), pc.FacetStatusError)

    return {
        "fixture": _label(FIXTURE),
        "total": len(results),
        "killed": sum(1 for item in results if item["killed"]),
        "survived": [item["mutation"] for item in results if not item["killed"]],
        "results": results,
    }


def context_coverage() -> dict:
    """Facet coverage for the fixture, plus a per-chart roll-up over the whole corpus."""
    fixture_set = pc.natal_palace_contexts(_chart(FIXTURE))
    out = pc.coverage(fixture_set)
    out["fixture"] = _label(FIXTURE)
    out["charts"] = []
    for case in CASES:
        chart = _chart(case)
        contexts = pc.natal_palace_contexts(chart)
        per_chart = pc.coverage(contexts)
        out["charts"].append(
            {
                "case": _label(case),
                "palace_count": per_chart["palace_count"],
                "missing_contexts": per_chart["missing_contexts"],
                "unexpected_unchecked_facets": per_chart["unexpected_unchecked_facets"],
                "completeness": sorted(
                    {c.completeness.status for c in contexts.contexts_by_palace_id.values()}
                ),
            }
        )
    return out


def snapshot_reference() -> dict:
    """What Phase 2 froze: the snapshot it references, and the registries it must not move."""
    chart = _chart(FIXTURE)
    snapshot = canon.report_snapshot(chart)
    return {
        "fixture": _label(FIXTURE),
        "snapshotId": snapshot["snapshotId"],
        "inputHash": snapshot["inputHash"],
        "snapshotVersion": snapshot["version"],
        "rulesetId": snapshot["rulesetId"],
        "rulesetVersion": snapshot["rulesetVersion"],
        "relationRegistryVersion": snapshot["relationRegistryVersion"],
        "relationRegistryHash": snapshot["relationRegistryHash"],
        "sourceRegistryHash": snapshot["sourceRegistryHash"],
        "reportStatus": snapshot["reportStatus"]["status"],
        "sourcePending": [item["id"] for item in snapshot["reportStatus"]["sourcePending"]],
        "factCounts": snapshot["factCounts"],
        "contextsFoldedIntoSnapshot": False,
        "migrationRequirement": pc.MIGRATION_REQUIREMENT,
        "phase1FoundationFoldedIntoSnapshot": False,
    }


SCHEMA_MD = """# Phase 2 — PalaceReadingContext schema

Everything below is defined in `webapp/fate_reader/palace_context.py`. It is a **read model**: it
holds fact ids and geometry, never a copy of a canonical value.

## LayerScope

| Field | Meaning |
| ----- | ------- |
| `layer_type` | `NATAL` \\| `DECADE` \\| `ANNUAL` |
| `layer_instance_id` | the engine's own cycle id — `NATAL:Đinh Mão`, `DECADE:…#4`, `ANNUAL:2026` |
| `signature` | `NATAL` / `DECADE#4` / `ANNUAL:2026` — the scope canonical palace-mapping facts use |
| `period_index`, `year` | present for the layer that has one |

Built by `natal_scope(chart)`, `decade_scope(chart, index)`, `annual_scope(chart)`.

## PalaceRef

`(layer_type, layer_instance_id, palace_id, branch_id, palace_name)`. A palace name alone is not a
reference: one cell wears a different role on every board. `ref_id` is
`LAYER|instance|PALACE_ID@BRANCH_CODE`.

## PalaceFacet — extends Phase 1's `ContextFacet`

| Field | Meaning |
| ----- | ------- |
| `name` | one of the nine facet names |
| `status` | `PRESENT` \\| `ABSENT` \\| `NOT_APPLICABLE` \\| `NOT_EVALUATED` \\| `SOURCE_PENDING` |
| `fact_ids` | canonical fact ids this facet rests on — **references, never values** |
| `provenance` | `LOCKED` \\| `SOURCE_PENDING` — whether the doctrine behind those facts is edition-locked |
| `palace_refs` | the cells the facet is about |
| `detail` | structural metadata only: branch ids, rule ids, id partitions |
| `note` | why, when the answer is negative |

A facet cannot be constructed without a valid status, and a facet that says `ABSENT`,
`NOT_APPLICABLE` or `NOT_EVALUATED` cannot carry fact ids. `checked` is `status != NOT_EVALUATED`.

## PalaceReadingContext

| Field | Meaning |
| ----- | ------- |
| `context_id` | `palace_context:<snapshot>:<layer signature>:<palace>@<branch>` |
| `snapshot_id` | the **current** report snapshot; contexts are not folded into its hash |
| `palace_ref`, `layer_signature` | which cung, on which board |
| `self_palace` | palace mapping + resident stars + this scope's tứ hóa + Tuần/Triệt on the cell |
| `tam_hop` | the two cells four either side — palace geometry, `geometryType = PALACE_TAM_HOP_GEOMETRY` |
| `opposition` | the one cell six away |
| `adjacency` | the two neighbouring cells — **not** a thế giáp |
| `flank_patterns` | named flanking pairs on this board, or `ABSENT` when checked and not found |
| `transformations` | tứ hóa whose own layer **and** cycle match the scope |
| `void_modifiers` | Tuần / Triệt position only, `interpretation` always `null` |
| `borrowed_stars` | the vô chính diệu loan, or `NOT_APPLICABLE` |
| `pattern_matches` | always `NOT_EVALUATED` in Phase 2 |
| `resident_star_fact_ids` | stars standing on the cell |
| `borrowed_star_facts` | `BorrowedStarFact` records — disjoint from the above, by invariant |
| `source_ids`, `completeness` | the ruleset modules behind it, and which facets were evaluated |

## PalaceContextCompleteness

Nine booleans plus `status` ∈ `COMPLETE_FOR_PHASE2` \\| `SOURCE_PENDING` \\| `INCOMPLETE` \\| `ERROR`.
Phase 2 expects the eight required flags `true` and `patterns_checked` `false`.
`COMPLETE_FOR_PHASE2` additionally requires every facet's provenance to be `LOCKED`; while
`star_placement_source` and `void_rule_source` are `SOURCE_PENDING` in the ruleset, contexts are
honestly `SOURCE_PENDING`.

## NatalPalaceContextSet

`snapshot_id`, `layer_signature`, `contexts_by_palace_id` — exactly twelve, on twelve distinct
cells, refused at construction otherwise.

## The two tam hợp

`PalaceTamHopGeometry` (Tử Vi palace trine — always exists, no completion state) and
`BaziBranchTamHop` (the branch relation with `MEMBERSHIP` / `PARTIAL` / `COMPLETE`) are separate
types. `reject_bazi_tam_hop()` raises `TypeError` if one is used where the other belongs.
"""


def summary_md(checks: dict, mutations: dict, coverage: dict, diff: dict, snapshot: dict) -> str:
    fixture_contexts = pc.natal_palace_contexts(_chart(FIXTURE))
    statuses = sorted({c.completeness.status
                       for c in fixture_contexts.contexts_by_palace_id.values()})
    lines = [
        "# Fate Reader — Phase 2: PalaceReadingContext",
        "",
        f"**Status:** {'PHASE2_COMPLETE' if checks['passed'] and not mutations['survived'] else 'PHASE2_BLOCKED'}",
        "",
        "## What Phase 2 built",
        "",
        "A single deterministic read model for reading one cung — `PalaceReadingContext` — so every",
        "later phase reads a palace from the same ingredients in the same order: bản cung → tam hợp",
        "→ xung chiếu → giáp cung → tứ hóa → Tuần/Triệt → vô chính diệu/mượn sao → cách cục.",
        "",
        "It is a data/context layer only. No narrative was written, no LLM was called, no topic",
        "section was migrated, no Pattern Engine was implemented, and no canonical table was changed.",
        "",
        "## Numbers",
        "",
        f"- Palace contexts per chart: **{coverage['palace_count']}** (twelve, on twelve distinct cells)",
        f"- Charts covered by the regression corpus: **{len(coverage['charts'])}**",
        f"- Missing contexts: **{coverage['missing_contexts'] or 'none'}**",
        f"- Facets never evaluated that should have been: **{coverage['unexpected_unchecked_facets'] or 'none'}**",
        f"- Context completeness on the fixture: **{', '.join(statuses)}**",
        f"- Snapshot referenced: **{snapshot['snapshotId']}** (unchanged; contexts are not folded in)",
        f"- Release status: **{snapshot['reportStatus']}** — source pending: {', '.join(snapshot['sourcePending'])}",
        "",
        "## Tests",
        "",
        f"- Invariant suite (`check_fate_reader.py`): **{'PASS' if checks['passed'] else 'FAIL'}** "
        f"(exit {checks['exitCode']})",
        f"- Mutations: **{mutations['killed']}/{mutations['total']} killed**"
        + (f" — survived: {mutations['survived']}" if mutations["survived"] else ""),
        "",
        "## Semantic diff",
        "",
        f"- Unexpected changes: **{len(diff['unexpected_changes'])}**",
        f"- Removed existing facts: **{len(diff['removed_existing_facts'])}**",
        f"- Changed existing facts: **{len(diff['changed_existing_facts'])}**",
        "",
        "Expected additions:",
        "",
    ]
    lines.extend(f"- {item}" for item in diff["expected_additions"])
    lines.extend(
        [
            "",
            "## Files",
            "",
            "| File | Change | Why |",
            "| ---- | ------ | --- |",
        ]
    )
    lines.extend(f"| `{path}` | {kind} | {why} |" for path, kind, why in FILES_CHANGED)
    lines.extend(
        [
            "",
            "## Open findings (out of Phase 2 scope, recorded not fixed)",
            "",
        ]
    )
    lines.extend(
        f"- **{item['finding_id']}** ({item['severity']}, → {item['recommended_phase']}): "
        f"{item['description']}"
        for item in FINDINGS
    )
    lines.extend(
        [
            "",
            "## Readiness for Phase 3A",
            "",
            "`pattern_matches` is `NOT_EVALUATED` on every context and `patterns_checked` is `false`,",
            "which is the state Phase 3A inherits. Every ingredient a pattern scan needs is already",
            "cited by a context: resident stars, borrowed stars, the ids carrying brightness, the",
            "trine/opposition/adjacency geometry, this layer's transformations, voids and flanking",
            "facts. Phase 3A adds the scan and may then — and only then — write `ABSENT`.",
            "",
            f"Blockers: {'none' if not FINDINGS[0]['blocking_phase2'] else 'see findings'}. "
            "P2-F1 (snapshot migration) should be closed before any report composition treats these",
            "contexts as authoritative.",
        ]
    )
    return "\n".join(lines) + "\n"


def test_results_md(checks: dict, mutations: dict, coverage: dict) -> str:
    lines = [
        "# Phase 2 — test results",
        "",
        f"`python tools/check_fate_reader.py` → exit **{checks['exitCode']}** "
        f"({'PASS' if checks['passed'] else 'FAIL'})",
        "",
        "```",
        (checks["summary"][:1500] + ("…" if len(checks["summary"]) > 1500 else "")),
        "```",
        "",
        "## Phase 2 sections",
        "",
        "| Section | What it asserts |",
        "| ------- | --------------- |",
        "| A regression | The whole pre-existing suite still passes, unchanged |",
        "| B 12 palaces | Exactly twelve contexts per chart, unique palace ids, twelve distinct cells |",
        "| C self palace | Resident stars equal the canonical placement; no invented star; borrowed excluded |",
        "| D tam hợp | Exactly two partners, four either side, palace geometry — no Bát Tự completion logic |",
        "| E opposition | `opposition(opposition(P)) == P` for all twelve |",
        "| F adjacency | Exactly two neighbours, wrap-around correct |",
        "| G flank | A real flank, a checked absence, and the same-board invariant |",
        "| H transformations | Exact fact ids, correct layer, annual→natal and decade→natal leaks refused |",
        "| I void | Exact Tuần/Triệt facts, provenance preserved, zero interpretation |",
        "| J VCD/borrowed | Detection, source/target cells, borrowed ≠ resident, no double count |",
        "| K facet status | All five statuses; a missing status cannot pass as ABSENT |",
        "| L pattern status | `NOT_EVALUATED` and `patterns_checked == false` on every context |",
        "| M corpus | All twelve Mệnh positions, VCD and non-VCD, Tuần and Triệt, flank and no-flank, multi-hóa, Tý and Tỵ in one chart |",
        "| N property | Opposition involution, adjacency, trine symmetry, no self-opposition, no self-adjacency |",
        "| O mutation | M1–M10 below |",
        "",
        "## Mutations",
        "",
        "| Mutation | Description | Killed |",
        "| -------- | ----------- | ------ |",
    ]
    lines.extend(
        f"| {item['mutation']} | {item['description']} | {'yes' if item['killed'] else '**NO**'} |"
        for item in mutations["results"]
    )
    lines.extend(
        [
            "",
            f"**{mutations['killed']}/{mutations['total']} mutations killed.**",
            "",
            "## Coverage",
            "",
            "| Facet | Status distribution on the fixture |",
            "| ----- | ---------------------------------- |",
        ]
    )
    lines.extend(
        f"| `{name}` | {', '.join(f'{k}={v}' for k, v in sorted(counts.items()))} |"
        for name, counts in coverage["facets"].items()
    )
    return "\n".join(lines) + "\n"


def context_debug_md() -> str:
    chart = _chart(FIXTURE)
    contexts = pc.natal_palace_contexts(chart)
    lines = [f"# Phase 2 — context debug for {_label(FIXTURE)}", "",
             "Audit view only. Not productionised, not a reading.", ""]
    for palace_id, context in sorted(contexts.contexts_by_palace_id.items()):
        ref = context.palace_ref
        lines.append(f"## {ref.palace_name} ({palace_id}) — chi {ref.branch_vi}")
        lines.append("")
        for facet in context.facets:
            lines.append(
                f"- `{facet.name}`: **{facet.status}** ({facet.provenance}), "
                f"{len(facet.fact_ids)} fact"
            )
        lines.append(f"- completeness: **{context.completeness.status}**")
        lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", help="directory to write the package into")
    parser.add_argument("--before", help="baseline fingerprint JSON taken before the change")
    parser.add_argument("--fingerprint", help="write only a semantic fingerprint to this path")
    args = parser.parse_args()

    if args.fingerprint:
        Path(args.fingerprint).write_text(
            json.dumps(fingerprint(), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
        )
        print(f"wrote {args.fingerprint}")
        return 0

    if not args.output:
        parser.error("an output directory is required unless --fingerprint is used")

    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    before = None
    if args.before and Path(args.before).exists():
        before = json.loads(Path(args.before).read_text(encoding="utf-8"))

    checks = run_checks()
    mutations = mutation_results()
    coverage = context_coverage()
    diff = semantic_diff(before)
    snapshot = snapshot_reference()
    fixture_contexts = pc.natal_palace_contexts(_chart(FIXTURE))

    def write_json(name: str, payload) -> None:
        (out / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
        )

    write_json("phase2_contexts_fixture.json", fixture_contexts.to_dict())
    write_json("phase2_context_coverage.json", coverage)
    write_json("phase2_mutation_results.json", mutations)
    write_json("phase2_semantic_diff.json", diff)
    write_json("phase2_findings.json", FINDINGS)
    write_json("phase2_snapshot_reference.json", snapshot)
    (out / "phase2_schema.md").write_text(SCHEMA_MD, encoding="utf-8")
    (out / "phase2_summary.md").write_text(
        summary_md(checks, mutations, coverage, diff, snapshot), encoding="utf-8"
    )
    (out / "phase2_test_results.md").write_text(
        test_results_md(checks, mutations, coverage), encoding="utf-8"
    )
    (out / "phase2_context_debug.md").write_text(context_debug_md(), encoding="utf-8")
    with (out / "phase2_files_changed.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["file", "change", "why"])
        writer.writerows(FILES_CHANGED)

    print(f"wrote 11 artefacts to {out}")
    print(f"  checks: {'PASS' if checks['passed'] else 'FAIL'}; "
          f"mutations killed {mutations['killed']}/{mutations['total']}; "
          f"unexpected semantic changes {len(diff['unexpected_changes'])}")
    return 0 if checks["passed"] and not mutations["survived"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
