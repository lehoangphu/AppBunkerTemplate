"""Freeze the pre-Phase-4A identities, so §1 and §26 can be proven rather than asserted.

Run before and after the migration; the diff is the evidence.

    cd webapp
    py -3.11 tools\\fate_reader_phase4a_freeze.py > freeze.json
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import canon, claims, relevance, snapshot as sn, tuvi  # noqa: E402

FIXTURES = (
    (6, 5, 1987, 10, "nữ", 2026),
    (5, 2, 1992, 5, "nam", 2026),
    (12, 11, 1975, 3, "nam", 2026),
)


def freeze_one(fixture: tuple) -> dict:
    chart = tuvi.build_chart(*fixture).to_dict()
    built = sn.build(chart)
    claim_set = claims.build(chart)
    legacy = canon.report_snapshot(chart)
    sets = relevance.build_all(built, chart, claim_set=claim_set)
    return {
        "fixture": list(fixture),
        "semanticSnapshotId": built.semantic_snapshot_id,
        "provenanceHash": built.provenance_hash,
        "reportBuildId": built.report_build_id,
        "componentHashes": dict(sorted(built.component_hashes.items())),
        "legacySnapshotId": legacy["snapshotId"],
        "rulesetId": legacy["rulesetId"],
        "rulesetVersion": legacy["rulesetVersion"],
        "approvedClaimCount": len(claim_set.approved),
        "rejectedClaimCount": len(claim_set.rejected),
        "approvedClaimIds": sorted(claim_set.approved),
        "relevanceRegistryHash": relevance.registry_hash(),
        "relevanceCompleteness": {s: sets[s].completeness for s in sorted(sets)},
        "relevanceAllowedCounts": {s: len(sets[s].allowed_claim_ids) for s in sorted(sets)},
    }


def main() -> int:
    out = {"fixtures": [freeze_one(f) for f in FIXTURES]}
    print(json.dumps(out, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
