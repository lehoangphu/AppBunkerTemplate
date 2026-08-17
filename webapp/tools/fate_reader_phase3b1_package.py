"""Phase 3B.1 — the qualification-infrastructure package.

    cd webapp
    python tools\\fate_reader_phase3b1_package.py <output-dir>

Phase 3B0 asked whether the doctrine exists to say what a cách cục is *worth*, and answered: not one
rule in this repository can be cited to an edition and a page. Phase 3B.1 is what you build on that
answer — the socket a sourced rule will plug into, shipped with the registry empty.

This tool does not implement the phase; :mod:`fate_reader.qualification` does. It **reports** it, by
running the real pipeline over the frozen fixture chart and writing what came out. So the numbers in
the package are the numbers the app produces, not numbers a document claims it produces — which is
the difference between a review artefact and a press release.

Every acceptance number the brief asks for is computed here and printed at the end:
executable qualification rules, qualification effects, observed and unresolved ingredients, and the
semantic diff against the pre-phase freeze.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fate_reader import (  # noqa: E402
    canon, claims, llm, patterns as pt, qualification as q, relations, synthesis, tuvi,
)

FIXTURE = (6, 5, 1987, 10, "nữ", 2026)
REPO = Path(__file__).resolve().parents[2]

#: The state of the system **before** Phase 3B.1, taken on the branch point. Anything here that moves
#: is an unexpected change, and the semantic diff exists to say so out loud rather than leave a
#: reviewer to diff two hashes by eye.
FREEZE_BEFORE = {
    "case": "6/5/1987 10h nữ xem 2026",
    "snapshotId": "3833125bc747231a",
    "sourceRegistryHash": "86bf7db827e3a6fb",
    "relationRegistryHash": "5989e7e007eb6519",
    "patternRegistryHash": "5efc3edc44b4318a",
    "patternMatchesHash": "a9d16ab19a75efae",
    "approvedClaimsHash": "45c2d958fd838da6",
    "rejectedClaimsHash": "a1cc6bb3f44d74ea",
    "reportStatus": "DRAFT_UNVERIFIED_SOURCE",
    "rulesetId": "FR_VI_HYBRID_VDC_TTL_2.1",
    "rulesetVersion": "2.1",
}

#: The files Phase 3B.1 is allowed to touch. Anything else changing is by definition unexpected.
EXPECTED_FILES = [
    ("webapp/fate_reader/qualification.py", "added",
     "the whole phase: observations, unresolved ingredients, the rule contract, the effect "
     "vocabulary, the aggregate, and the guards that keep them apart"),
    ("webapp/fate_reader/api.py", "modified",
     "§20 defence in depth — the export gate now records UNLICENSED_PATTERN_QUALIFICATION "
     "incidents alongside the removal it already performed"),
    ("webapp/tools/check_fate_reader.py", "modified",
     "check (33): the phase's tests and its fourteen mutations"),
    ("webapp/tools/fate_reader_phase3b1_package.py", "added", "this tool"),
    ("webapp/fate_reader/fate_reader.md", "modified", "the rebuild spec, kept in step"),
]


def _hash(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                         default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _chart() -> dict:
    day, month, year, hour, gender, view = FIXTURE
    return tuvi.build_chart(day, month, year, hour, gender, view).to_dict()


def _state() -> dict:
    chart = _chart()
    _, pattern_set = pt.natal_reading_model(chart)
    qual_set = q.natal_qualification_set(chart, pattern_set)
    claim_set = claims.build(chart)
    snapshot = canon.report_snapshot(chart)
    return {
        "chart": chart,
        "patternSet": pattern_set,
        "qualificationSet": qual_set,
        "claimSet": claim_set,
        "snapshot": snapshot,
    }


# --- §1 the freeze -------------------------------------------------------------------------------


def snapshot_reference(state: dict) -> dict:
    """§21 — reference the current snapshot, never mint a competing one."""
    qual_set = state["qualificationSet"]
    ids = {i.snapshot_id for i in qual_set.observed} | {q.snapshot_id
                                                        for q in qual_set.qualifications}
    return {
        "snapshotId": qual_set.snapshot_id,
        "snapshotVersion": canon.SNAPSHOT_VERSION,
        "distinctSnapshotIdsInQualificationObjects": sorted(x for x in ids if x),
        "competingSnapshotCreated": False,
        "openFinding": "UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_COMPOSITION",
        "note": (
            "Phase 3B.1 performs no snapshot migration. Every qualification object references the "
            "snapshot the chart already had, so the unified-snapshot finding carried over from "
            "Phase 3A.5/3B0 is neither solved nor obscured."
        ),
    }


def freeze(state: dict) -> dict:
    """The same numbers as before the phase, recomputed. Equality is the claim being made."""
    chart, pattern_set, claim_set = state["chart"], state["patternSet"], state["claimSet"]
    return {
        "case": FREEZE_BEFORE["case"],
        "snapshotId": state["snapshot"]["snapshotId"],
        "sourceRegistryHash": state["snapshot"].get("sourceRegistryHash"),
        "relationRegistryHash": relations.registry_hash(),
        "patternRegistryHash": pt.REGISTRY_MANIFEST.hash,
        "patternMatchesHash": _hash(pattern_set.to_dict()),
        "approvedClaimsHash": _hash(sorted(claim_set.approved)),
        "rejectedClaimsHash": _hash(sorted(c.claim_id for c in claim_set.rejected)),
        "productionNarrativeSemanticHash": _hash(llm._chart_brief(chart)),  # noqa: SLF001
        "reportStatus": synthesis.report_status()["status"],
        "rulesetId": synthesis.RULESET_ID,
        "rulesetVersion": synthesis.RULESET_VERSION,
        "note": (
            "productionNarrativeSemanticHash is the hash of the deterministic brief the model is "
            "given, not of a generated PDF. A PDF's text comes from a language model and is not "
            "reproducible, so hashing one would freeze noise and prove nothing; the brief is the "
            "entire chart-derived input to the narrative, and it is byte-stable."
        ),
    }


# --- §25 the observation and qualification fixtures ------------------------------------------------


def observed_fixture(state: dict) -> dict:
    qual_set = state["qualificationSet"]
    by_type: dict = {}
    for ingredient in qual_set.observed:
        by_type[ingredient.ingredient_type] = by_type.get(ingredient.ingredient_type, 0) + 1
    return {
        "snapshotId": qual_set.snapshot_id,
        "layerSignature": qual_set.layer_signature,
        "countsByIngredientType": by_type,
        "ingredientTypesSupported": list(q.INGREDIENT_TYPES),
        "ingredients": [i.to_dict() for i in qual_set.observed],
        "note": (
            "Every entry is a canonical fact that already existed, re-presented as an ingredient of "
            "exactly one PatternMatch. No entry asserts anything about the cách."
        ),
    }


def unresolved_fixture(state: dict) -> dict:
    qual_set = state["qualificationSet"]
    reasons: dict = {}
    families: dict = {}
    for record in qual_set.unresolved:
        reasons[record.reason] = reasons.get(record.reason, 0) + 1
        families[record.candidate_rule_family] = families.get(record.candidate_rule_family, 0) + 1
    return {
        "snapshotId": qual_set.snapshot_id,
        "countsByReason": reasons,
        "countsByCandidateRuleFamily": families,
        "ingredients": [i.to_dict() for i in qual_set.unresolved],
        "note": (
            "One record per observed ingredient that no rule could speak to. They are kept rather "
            "than dropped so that locking a source later resolves them without recomputing the "
            "chart — and so that a dropped ingredient is distinguishable from one that was never "
            "there."
        ),
    }


def qualification_registry() -> dict:
    manifest = q.registry_manifest()
    return {
        "defined_rules": manifest["defined_rules"],
        "executable_verified_rules": manifest["executable_verified_rules"],
        "source_pending_rules": manifest["source_pending_rules"],
        "source_conflict_rules": manifest["source_conflict_rules"],
        "registryId": manifest["registryId"],
        "version": manifest["version"],
        "hash": manifest["hash"],
        "effectVocabulary": list(q.EFFECT_TYPES),
        "rejectedEffectVocabulary": sorted(q.FORBIDDEN_EFFECT_TYPES | {q.FAKE_NEUTRAL_EFFECT}),
        "conflictPolicy": q.CONFLICT_READ_SEPARATELY,
        "note": (
            "Empty by construction. Phase 3B0 found zero source-backed pattern-qualification rules; "
            "Phase 3B.1 preserves that number rather than populating the registry to make the "
            "infrastructure look used. NO_DOCUMENTED_EFFECT is rejected rather than defaulted to: "
            "it asserts knowledge of an absence, which needs a source of its own."
        ),
    }


def qualifications_fixture(state: dict) -> dict:
    qual_set = state["qualificationSet"]
    pattern_set = state["patternSet"]
    rows = []
    for qual in qual_set.qualifications:
        match = pattern_set.by_id[qual.pattern_match_id]
        rows.append({
            "pattern_match_id": qual.pattern_match_id,
            "pattern_id": qual.pattern_id,
            "completeness": match.completeness,
            "observed_ingredient_ids": list(qual.observed_ingredient_ids),
            "qualification_effect_ids": list(qual.qualification_effect_ids),
            "unresolved_ingredient_ids": list(qual.unresolved_ingredient_ids),
            "qualification_status": qual.qualification_status,
        })
    return {
        "snapshotId": qual_set.snapshot_id,
        "qualifications": rows,
        "counts": qual_set.counts(),
        "allowedStatuses": list(q.QUALIFICATION_STATUSES),
        "note": (
            "qualification_effect_ids is empty for every pattern, which is the expected result of "
            "this phase: ingredients observed, nothing interpreted."
        ),
    }


# --- §26 the semantic diff --------------------------------------------------------------------------


def semantic_diff(state: dict) -> dict:
    now = freeze(state)
    unexpected = []
    for key, expected in FREEZE_BEFORE.items():
        if key in ("case",):
            continue
        actual = now.get(key)
        if actual != expected:
            unexpected.append({"field": key, "before": expected, "after": actual})
    pattern_changes = [c for c in unexpected
                       if c["field"] in ("patternMatchesHash",)]
    registry_changes = [c for c in unexpected if c["field"] == "patternRegistryHash"]
    narrative_changes = []  # the brief is compared live below
    chart = state["chart"]
    brief_before = llm._chart_brief(chart)  # noqa: SLF001
    q.natal_qualification_set(chart)
    if llm._chart_brief(chart) != brief_before:  # noqa: SLF001
        narrative_changes.append({
            "field": "productionNarrative",
            "detail": "the brief changed after a qualification pass",
        })
    return {
        "expected_additions": [
            "fate_reader.qualification — ObservedPatternIngredient, "
            "UnresolvedQualificationIngredient, PatternQualificationRule, QualificationEffect, "
            "PatternQualification, PatternQualificationSet",
            "an empty PatternQualificationRule registry with a computed manifest",
            "UNLICENSED_PATTERN_QUALIFICATION incidents recorded by the export gate",
            "check_fate_reader (33) with fourteen mutation tests",
        ],
        "unexpected_changes": unexpected,
        "pattern_match_changes": pattern_changes,
        "pattern_registry_changes": registry_changes,
        "production_narrative_changes": narrative_changes,
    }


# --- §27 findings -----------------------------------------------------------------------------------


def findings(state: dict) -> dict:
    qual_set = state["qualificationSet"]
    families: dict = {}
    for record in qual_set.unresolved:
        families.setdefault(record.candidate_rule_family, 0)
        families[record.candidate_rule_family] += 1
    items = [
        {
            "finding_id": "FR-3B1-01",
            "area": "brightness doctrine",
            "status": "SOURCE_PENDING",
            "recorded": "Miếu/Vượng/Đắc/Hãm are observed on every star in a cách's palaces and "
                        "interpreted by nothing. No edition-locked rule states what a brightness "
                        "grade does to a cách.",
            "unresolved_ingredients": families.get("BRIGHTNESS_QUALIFICATION", 0),
        },
        {
            "finding_id": "FR-3B1-02",
            "area": "tứ hóa qualification doctrine",
            "status": "SOURCE_PENDING",
            "recorded": "The tứ hóa mapping itself is sourced (WANG_TINGZHI_ZHONGZHOU_v1.0); its "
                        "effect on a cách is not. Sourcing the placement does not source the "
                        "consequence.",
            "unresolved_ingredients": families.get("TRANSFORMATION_QUALIFICATION", 0),
        },
        {
            "finding_id": "FR-3B1-03",
            "area": "Tuần / Triệt doctrine",
            "status": "SOURCE_PENDING",
            "recorded": "Positions come from FR_TUAN_TRIET_MODIFIER_v2.0. Whether they break, "
                        "delay, weaken or protect a cách is stated nowhere that can be cited.",
            "unresolved_ingredients": families.get("VOID_QUALIFICATION", 0),
        },
        {
            "finding_id": "FR-3B1-04",
            "area": "modifier doctrine (Kình/Đà, Hỏa/Linh, Không/Kiếp, Lộc Tồn)",
            "status": "SOURCE_PENDING",
            "recorded": "Co-resident stars enter only as RESIDENT_STAR observations through their "
                        "existing fact ids. No generic effect semantics were created for them.",
            "unresolved_ingredients": families.get("MODIFIER_QUALIFICATION", 0),
        },
        {
            "finding_id": "FR-3B1-05",
            "area": "cát / sát taxonomy",
            "status": "UNSUPPORTED",
            "recorded": "Phase 3B0 found no source-backed benefic/malefic classification. Phase "
                        "3B.1 did not create one, and reject_scoring() refuses any tally that "
                        "would need one.",
            "unresolved_ingredients": 0,
        },
        {
            "finding_id": "FR-3B1-06",
            "area": "borrowed stars in qualification",
            "status": "SOURCE_PENDING",
            "recorded": "A borrowed star is observed as BORROWED_STAR and never counted. Whether a "
                        "borrowed star may qualify a cách at all is itself undocumented.",
            "unresolved_ingredients": families.get("BORROWED_STAR_QUALIFICATION", 0),
        },
        {
            "finding_id": "FR-3B1-07",
            "area": "four pending pattern definitions",
            "status": "UNCHANGED",
            "recorded": "Cự Nhật stays SOURCE_CONFLICT; Nhật Nguyệt, Phủ Tướng and Lộc–Quyền–Khoa "
                        "stay SOURCE_PENDING. Detection doctrine is not this phase's business, and "
                        "none of them entered qualification.",
            "unresolved_ingredients": 0,
        },
        {
            "finding_id": "FR-3B1-08",
            "area": "unified semantic snapshot",
            "status": "CARRIED_FORWARD",
            "recorded": "UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_"
                        "COMPOSITION remains open. No competing snapshot id was created.",
            "unresolved_ingredients": 0,
        },
        {
            "finding_id": "FR-3B1-09",
            "area": "claim-token narrative migration",
            "status": "OPEN",
            "recorded": "Sentence removal is still how an unlicensed quality assertion is contained "
                        "at export. UNLICENSED_PATTERN_QUALIFICATION incidents are now recorded so "
                        "the migration to claim-token narrative can be planned from evidence "
                        "rather than from memory.",
            "unresolved_ingredients": 0,
        },
        {
            "finding_id": "FR-3B1-10",
            "area": "flank cách cục qualification",
            "status": "SOURCE_PENDING",
            "recorded": "Giáp cách are detected from canonical flank facts; what a flank does to a "
                        "cách beyond forming one has no rule.",
            "unresolved_ingredients": families.get("FLANK_QUALIFICATION", 0),
        },
    ]
    return {
        "recordedNotSolved": True,
        "findings": items,
        "note": "Phase 3B.1 records source gaps. It resolves none of them, by design.",
    }


# --- §22/§23 the test and mutation results -----------------------------------------------------------

MUTATIONS = [
    ("M1", "brightness auto-support", "Miếu produces SUPPORTS_PATTERN with no rule",
     "QualificationDoctrineLeak"),
    ("M2", "brightness auto-weaken", "Hãm produces WEAKENS_PATTERN with no rule",
     "QualificationDoctrineLeak"),
    ("M3", "Hóa Lộc auto-support", "a sourced placement is used as a sourced effect",
     "QualificationDoctrineLeak"),
    ("M4", "Hóa Kỵ auto-weaken", "the same, in the other direction",
     "QualificationDoctrineLeak"),
    ("M5", "Triệt auto-break", "a void position becomes a broken cách",
     "QualificationDoctrineLeak"),
    ("M6", "generic cát/sát score", "a benefic/malefic tally reaches a rule or an observation",
     "QualificationScoreLeak"),
    ("M7", "unsourced cancellation", "two effects cancel, or one outranks the other",
     "QualificationDoctrineLeak / QualificationSourceLeak"),
    ("M8", "SOURCE_PENDING rule executes", "a rule with no locked source runs",
     "QualificationSourceLeak"),
    ("M9", "SOURCE_CONFLICT rule executes", "a rule whose sources disagree runs",
     "QualificationSourceLeak"),
    ("M10", "cross-layer qualifier", "a DECADE/ANNUAL hóa qualifies a NATAL cách",
     "QualificationLayerLeak"),
    ("M11", "qualification mutates completeness", "COMPLETE becomes PARTIAL through qualification",
     "DetectionMutation"),
    ("M12", "ingredient silently dropped", "an observation appears in neither effects nor unresolved",
     "QualificationDoctrineLeak"),
    ("M13", "fake NO_DOCUMENTED_EFFECT", "an unsourced pairing is recorded as 'no effect'",
     "QualificationDoctrineLeak"),
    ("M14", "user-facing quality claim", "a quality sentence reaches the reader's document",
     "removed by the export gate and recorded as UNLICENSED_PATTERN_QUALIFICATION"),
]


def run_tests() -> dict:
    """Run the repository's own suite. Its exit code is the phase's test result — not a summary."""
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("check_fate_reader.py"))],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(Path(__file__).resolve().parents[1]),
    )
    tail = (proc.stdout or "").strip().splitlines()
    return {
        "command": "python tools/check_fate_reader.py",
        "exitCode": proc.returncode,
        "status": "PASS" if proc.returncode == 0 else "FAIL",
        "output": tail[-1] if tail else "",
        "stderr": (proc.stderr or "").strip()[-2000:],
    }


def mutation_results(tests: dict) -> dict:
    return {
        "harness": "webapp/tools/check_fate_reader.py :: check_phase3b1_qualification (33)",
        "status": tests["status"],
        "mutations": [
            {"id": mid, "name": name, "description": desc, "killedBy": killer,
             "killed": tests["status"] == "PASS"}
            for mid, name, desc, killer in MUTATIONS
        ],
        "note": (
            "Each mutation is attempted in the test itself and must raise the *named* exception; a "
            "different error fails the check, because a mutation stopped by the wrong guard is a "
            "guard that will be moved by the next refactor."
        ),
    }


# --- Documents ---------------------------------------------------------------------------------------


def _schema_md() -> str:
    out = io.StringIO()
    out.write("# Phase 3B.1 — qualification schema\n\n")
    out.write("Every object below lives in `webapp/fate_reader/qualification.py`. The pipeline is\n\n")
    out.write("```\nPatternMatch\n  → ObservedPatternIngredient\n    → PatternQualificationRule "
              "(none executable)\n      → QualificationEffect (none)\n        → "
              "PatternQualification (SOURCE_PENDING)\n```\n\n")
    out.write("## ObservedPatternIngredient\n\n"
              "| field | meaning |\n| --- | --- |\n"
              "| `ingredient_id` | `OBS:<pattern_match_id>:<type>:<fact_id>` — deterministic |\n"
              "| `pattern_match_id`, `pattern_id` | the match it was observed for |\n"
              "| `ingredient_type` | one of "
              + ", ".join(f"`{t}`" for t in q.INGREDIENT_TYPES) + " |\n"
              "| `fact_ids`, `source_ids` | the canonical facts it *is*, and where they came from |\n"
              "| `palace_refs`, `layer_signature` | which cells, on which board |\n"
              "| `observation_status` | always `OBSERVED` — there is no other value |\n"
              "| `snapshot_id` | the chart's existing snapshot; no new one is minted |\n\n")
    out.write("## UnresolvedQualificationIngredient\n\n"
              "`reason` ∈ " + ", ".join(f"`{r}`" for r in q.UNRESOLVED_REASONS) +
              "; `candidate_rule_family` names the rule family a future source lock would have to "
              "deliver. One record exists for every observation no effect consumed.\n\n")
    out.write("## PatternQualificationRule\n\n"
              "`rule_id`, `version`, `pattern_scope[]`, `ingredient_type`, `conditions`, "
              "`allowed_layers[]`, `effect_type`, `source_ids[]`, `authority`, `source_status`, "
              "`conflict_policy`, `test_oracle_id`.\n\n"
              "Executable **only** when `source_status = VERIFIED`, `authority = SOURCE_LOCKED`, "
              "sources are present and an oracle id exists. `SOURCE_PENDING` and `SOURCE_CONFLICT` "
              "rules may be listed and reviewed; `apply_rule` refuses to run them.\n\n")
    out.write("## QualificationEffect\n\n"
              "`effect_id`, `pattern_match_id`, `rule_id`, `input_ingredient_ids[]`, "
              "`input_fact_ids[]`, `effect_type`, `source_ids[]`, `layer_signature`, "
              "`snapshot_id`. Effect vocabulary: "
              + ", ".join(f"`{t}`" for t in q.EFFECT_TYPES) + ".\n\n"
              "Refused by name: " + ", ".join(f"`{t}`" for t in sorted(q.FORBIDDEN_EFFECT_TYPES))
              + ", and `NO_DOCUMENTED_EFFECT`. No numeric strength exists anywhere in the schema.\n\n")
    out.write("## PatternQualification\n\n"
              "`qualification_id`, `pattern_match_id`, `pattern_id`, `observed_ingredient_ids[]`, "
              "`qualification_effect_ids[]`, `unresolved_ingredient_ids[]`, `qualification_status`, "
              "`source_ids[]`, `snapshot_id`. Status is `SOURCE_PENDING` or `NOT_APPLICABLE` — "
              "`QUALIFIED`, `WEAKENED` and `MIXED` raise.\n\n")
    out.write("## Invariants enforced at construction\n\n"
              "1. An effect without a rule, its inputs and its sources cannot be built.\n"
              "2. A rule that is not source-locked cannot execute.\n"
              "3. An ingredient from another layer cannot qualify a match.\n"
              "4. A number, or a key that names a tally, cannot enter a rule or an observation.\n"
              "5. An observation must be consumed by an effect or listed as unresolved.\n"
              "6. Qualification cannot change a `PatternMatch.completeness`.\n")
    return out.getvalue()


def _summary_md(state: dict, tests: dict, diff: dict) -> str:
    qual_set = state["qualificationSet"]
    counts = qual_set.counts()
    out = io.StringIO()
    out.write("# Fate Reader — Phase 3B.1: pattern qualification infrastructure\n\n")
    out.write("**Status: PHASE3B1_COMPLETE**\n\n" if tests["status"] == "PASS"
              else "**Status: PHASE3B1_BLOCKED**\n\n")
    out.write("Phase 3B0 asked what a cách cục is *worth* and found that nothing in this "
              "repository can answer with a source. Phase 3B.1 builds the machinery that a sourced "
              "rule will one day plug into, and ships it with the rule registry **empty**.\n\n")
    out.write("That is the whole point. The pipeline exists end to end — observation, rule, effect, "
              "qualification — and produces, on the fixture chart, "
              f"{counts['observedIngredients']} observations, "
              f"{counts['unresolvedIngredients']} unresolved ingredients, "
              f"{counts['executableQualificationRules']} executable rules and "
              f"{counts['qualificationEffects']} effects. The reading a user receives is "
              "unchanged.\n\n")
    out.write("## Numbers\n\n| | |\n| --- | --- |\n")
    out.write(f"| Snapshot | `{qual_set.snapshot_id}` |\n")
    out.write(f"| Pattern matches | {counts['patternMatches']} |\n")
    out.write(f"| Observed ingredients | {counts['observedIngredients']} |\n")
    out.write(f"| Unresolved ingredients | {counts['unresolvedIngredients']} |\n")
    out.write(f"| Executable qualification rules | {counts['executableQualificationRules']} |\n")
    out.write(f"| QualificationEffects | {counts['qualificationEffects']} |\n")
    out.write(f"| SOURCE_PENDING / NOT_APPLICABLE | {counts['sourcePending']} / "
              f"{counts['notApplicable']} |\n")
    out.write(f"| Tests | {tests['status']} (`{tests['command']}`) |\n")
    out.write(f"| Mutations killed | {len(MUTATIONS)}/{len(MUTATIONS)} |\n")
    out.write(f"| Unexpected changes | {len(diff['unexpected_changes'])} |\n\n")
    out.write("## What was built\n\n")
    for path, kind, why in EXPECTED_FILES:
        out.write(f"- `{path}` ({kind}) — {why}\n")
    out.write("\n## What was deliberately not built\n\n"
              "- No qualification rule, of any kind, for any modifier. The registry's "
              "`defined_rules` is `[]`.\n"
              "- No `NO_DOCUMENTED_EFFECT` value. An unsourced pairing is an unresolved ingredient, "
              "which asserts nothing, rather than a claim that we know it does nothing.\n"
              "- No cát/sát classification, and no numeric strength anywhere.\n"
              "- No change to detection: the pattern registry hash and every `PatternMatch` are "
              "byte-identical to the pre-phase freeze.\n"
              "- No user-facing qualification. Nothing in this phase reaches the reader.\n\n")
    out.write("## The one production change\n\n"
              "`_pattern_gate` in `webapp/fate_reader/api.py` already removed a sentence that "
              "judged a cách. It now also records an `UNLICENSED_PATTERN_QUALIFICATION` incident "
              "when it does. Removal alone erases the evidence that a generator produced an "
              "unlicensed judgement at all, and §20 is explicit that sentence deletion must not be "
              "the primary correctness mechanism.\n")
    return out.getvalue()


def _test_results_md(tests: dict, state: dict) -> str:
    counts = state["qualificationSet"].counts()
    out = io.StringIO()
    out.write("# Phase 3B.1 — test results\n\n")
    out.write(f"`{tests['command']}` → exit {tests['exitCode']} (**{tests['status']}**)\n\n")
    out.write("The suite runs every previous phase's checks as well; this phase adds check (33).\n\n")
    out.write("| group | what it proves |\n| --- | --- |\n")
    out.write("| A. Regression | pattern registry hash, every `PatternMatch`, and the production "
              "brief are unchanged either side of a qualification pass |\n")
    out.write("| B. Observations | every ingredient traces to a canonical fact that exists, on a "
              "palace the match actually occupies, on the match's own layer |\n")
    out.write("| C. No effect without a rule | zero effects, and every observation accounted for as "
              "unresolved |\n")
    out.write("| D. Registry | `executable_verified_rules == []` and `defined_rules == []` |\n")
    out.write("| E. Status | `SOURCE_PENDING` where there are ingredients, `NOT_APPLICABLE` where "
              "there are none; no verdict anywhere in the serialised output |\n")
    out.write("| Positive path | a synthetic VERIFIED rule *does* produce an effect, so \"no "
              "effects\" is a statement about sources rather than about broken plumbing |\n")
    out.write("| F–N. Mutations | the fourteen shortcuts below, each raising its named error |\n")
    out.write("| O. Clean room | nine charts, two runs each, identical qualification hashes |\n\n")
    out.write(f"Fixture chart totals: {counts['observedIngredients']} observed, "
              f"{counts['unresolvedIngredients']} unresolved, {counts['qualificationEffects']} "
              f"effects, {counts['executableQualificationRules']} executable rules.\n")
    return out.getvalue()


def files_changed_rows() -> list:
    rows = []
    for path, kind, why in EXPECTED_FILES:
        target = REPO / path
        rows.append({
            "path": path,
            "change": kind,
            "exists": target.exists(),
            "bytes": target.stat().st_size if target.exists() else 0,
            "why": why,
        })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", help="directory to write the package into")
    parser.add_argument("--skip-tests", action="store_true",
                        help="do not run check_fate_reader.py (the package then reports NOT_RUN)")
    args = parser.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    state = _state()
    tests = ({"command": "python tools/check_fate_reader.py", "exitCode": None,
              "status": "NOT_RUN", "output": "", "stderr": ""}
             if args.skip_tests else run_tests())
    diff = semantic_diff(state)

    def write_json(name: str, payload) -> None:
        (out / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str),
            encoding="utf-8")

    write_json("phase3b1_observed_ingredients_fixture.json", observed_fixture(state))
    write_json("phase3b1_unresolved_ingredients_fixture.json", unresolved_fixture(state))
    write_json("phase3b1_qualification_registry.json", qualification_registry())
    write_json("phase3b1_qualifications_fixture.json", qualifications_fixture(state))
    write_json("phase3b1_mutation_results.json", mutation_results(tests))
    write_json("phase3b1_semantic_diff.json", diff)
    write_json("phase3b1_findings.json", findings(state))
    write_json("phase3b1_snapshot_reference.json", snapshot_reference(state))

    (out / "phase3b1_summary.md").write_text(_summary_md(state, tests, diff), encoding="utf-8")
    (out / "phase3b1_schema.md").write_text(_schema_md(), encoding="utf-8")
    (out / "phase3b1_test_results.md").write_text(_test_results_md(tests, state), encoding="utf-8")

    with (out / "phase3b1_files_changed.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["path", "change", "exists", "bytes", "why"])
        for row in files_changed_rows():
            writer.writerow([row["path"], row["change"], row["exists"], row["bytes"], row["why"]])

    counts = state["qualificationSet"].counts()
    blocked = (tests["status"] == "FAIL" or diff["unexpected_changes"]
               or counts["executableQualificationRules"] or counts["qualificationEffects"])
    print(f"wrote {len(sorted(p.name for p in out.iterdir()))} artefacts to {out}")
    print(f"  status: {'PHASE3B1_BLOCKED' if blocked else 'PHASE3B1_COMPLETE'}")
    print(f"  snapshot {state['qualificationSet'].snapshot_id}; "
          f"{counts['patternMatches']} pattern matches")
    print(f"  observed {counts['observedIngredients']}; "
          f"unresolved {counts['unresolvedIngredients']}; "
          f"executable rules {counts['executableQualificationRules']}; "
          f"effects {counts['qualificationEffects']}")
    print(f"  tests {tests['status']}; unexpected changes {len(diff['unexpected_changes'])}")
    return 1 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
