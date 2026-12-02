"""Generate the zyzy fixture's audit artefacts — Part E, items 8 and 9.

    cd webapp
    python tools\\fate_reader_audit_artifacts.py [outdir]

Writes ``canonical_facts.json``, ``approved_claims.json``, ``execution_trace.json`` and
``snapshot.json`` for the 6/5/1987 nữ giờ Tỵ chart, viewed in 2026. Dev-only, like
``check_fate_reader.py`` — nothing at runtime imports it. It exists so an auditor can diff two
builds' canonical facts rather than diff two PDFs, which was the only thing available when the
A1–A10 defects were filed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fate_reader import canon, claims, periods, relations, synthesis, tuvi  # noqa: E402

#: The profile the audit was filed against: nữ, 06/05/1987, giờ Tỵ (10h), viewed in 2026.
FIXTURE = (6, 5, 1987, 10, "nữ", 2026)


def build(fixture=FIXTURE) -> dict:
    day, month, year, hour, gender, view = fixture
    chart = tuvi.build_chart(day, month, year, hour, gender, view).to_dict()
    snapshot = canon.report_snapshot(chart)
    layer = synthesis.synthesize_chart(chart)
    basis = synthesis.reading_basis(chart)
    claim_set = claims.build(chart)
    claim_payload = claim_set.to_dict()

    # The approved list is the claim layer's, not a re-derivation of it: a second shape for the same
    # thing is a second thing to keep in step, and the artefact an auditor diffs must be the artefact
    # the renderer actually uses.
    approved = claim_payload["approved"]
    rejected = claim_payload["rejected"]

    # Synthetic cases live in their own artefact, deliberately. Mixing a mutation-test fixture into
    # ``rejected_claims.json`` made an auditor read a refusal about facts this chart does not hold as
    # a refusal about this chart — the two files answer different questions and must not be one file.
    negative_cases = {
        "schema": "fate_reader.negative_test_cases.v1",
        "note": (
            "Synthetic mutation cases used to prove the gates bite. These are NOT claims about the "
            "fixture chart and must never appear in rejected_claims.json; every factId below is "
            "hypothetical by construction."
        ),
        "snapshotId": snapshot["snapshotId"],
        "cases": [
            {
                "caseId": "NEG_CROSS_LAYER_PHANTOM",
                "kind": "SYNTHETIC",
                "hypothetical": True,
                "mutation": "cite a transformation fact id that no snapshot contains",
                "expectedViolation": claims.VIOLATION_CROSS_LAYER,
                "expectedOutcome": "the refusal is dropped, not published",
            },
            {
                "caseId": "NEG_CLAIM_ID_COLLISION",
                "kind": "SYNTHETIC",
                "hypothetical": True,
                "mutation": "two claims with different payloads minted under one claim id",
                "expectedViolation": "CLAIM_ID_COLLISION",
                "expectedOutcome": "claims.ClaimIdCollision is raised — HARD FAIL",
            },
            {
                "caseId": "NEG_UNCLAIMED_TECHNICAL_FACT",
                "kind": "SYNTHETIC",
                "hypothetical": True,
                "mutation": "a document asserts a (hóa, star) pair with no approved claim",
                "expectedViolation": claims.VIOLATION_UNCLAIMED_FACT,
                "expectedOutcome": "audit_document reports it — BUILD FAIL",
            },
            {
                "caseId": "NEG_PDF_TRUNCATION",
                "kind": "SYNTHETIC",
                "hypothetical": True,
                "mutation": "a paragraph longer than MAX_LINE_CHARS",
                "expectedViolation": "CONTENT_LOST",
                "expectedOutcome": "split at a sentence boundary; pdf.verify_complete stays empty",
            },
            {
                "caseId": "NEG_SOURCELESS_CLAIM",
                "kind": "SYNTHETIC",
                "hypothetical": True,
                "mutation": "a technical claim whose fact has a registry source but sourceIds is []",
                "expectedViolation": "SOURCE_NOT_PROPAGATED",
                "expectedOutcome": "the release gate fails the build",
            },
        ],
    }

    trace = {
        "snapshotId": snapshot["snapshotId"],
        "provenance": canon.provenance(chart),
        "inputHash": snapshot["inputHash"],
        "rulesetId": snapshot["rulesetId"],
        "rulesetVersion": snapshot["rulesetVersion"],
        "relationRegistryVersion": snapshot["relationRegistryVersion"],
        "relationRegistryHash": snapshot["relationRegistryHash"],
        "sourceRegistryHash": snapshot["sourceRegistryHash"],
        "reportStatus": snapshot["reportStatus"],
        "claimCounts": claim_payload["counts"],
        "periods": [period.to_dict() for period in periods.tuvi_decades(chart)],
        "pillarBranches": canon.pillar_branches(chart),
        "pillarRelations": {
            relations.branch_vi(branch): canon.pillar_relations(chart, branch)
            for branch in range(12)
        },
        "relationRegistry": relations.registry_fingerprint(),
        "ruleDefinitions": basis["ruleDefinitions"],
        "relationMatches": basis["relationMatches"],
        "counts": layer["counts"],
    }
    return {
        "canonical_facts": snapshot["canonicalFacts"],
        "approved_claims": approved,
        "rejected_claims": rejected,
        "negative_test_cases": negative_cases,
        "execution_trace": trace,
        "snapshot": {key: value for key, value in snapshot.items() if key != "canonicalFacts"},
    }


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd() / "audit-artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in build().items():
        path = out_dir / f"{name}.json"
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
        )
        print(f"{path}  ({path.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
