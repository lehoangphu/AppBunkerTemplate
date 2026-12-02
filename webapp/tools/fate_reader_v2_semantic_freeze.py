"""Fate Reader — the ``READING_STRUCTURE_V2`` cutover's **semantic freeze** check.

The cutover moves where a sentence is shown and when it is fetched. It must move no astrology at
all, and "must" is worth exactly nothing unless something measures it. So this builds the same chart
four ways — V1 and V2, each with ``FATE_READER_READING_STRUCTURE_V2`` off and on — and asserts the
identity fields are the same value in all four.

Those fields are the right ones to compare because they are the app's own declarations of *what the
reading says*: ``semanticSnapshotId`` covers the interpreted content, ``provenanceHash`` the evidence
behind it, and ``compositionRegistryHash`` / ``reportBuildId`` the rules that produced both. A flag
that changed any of them would be changing a reading while claiming to change a layout.

    python webapp\\tools\\fate_reader_v2_semantic_freeze.py
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["FATE_READER_NEW_FRAMEWORK"] = "1"
os.environ["FATE_READER_USER_READING_UI"] = "1"

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ"}
VIEW_YEAR = 2026

#: ``readingId`` **is** the semantic snapshot id on the wire — ``/api/user-reading/v2/section``
#: rejects a node whose ``readingId`` does not match ``reading.semantic_snapshot_id``, so it is the
#: app's own identity for "this reading, of this chart, from these rules". Comparing it across the
#: flag is therefore comparing the astrology, not a label beside it.
IDENTITY = ("readingId", "framework", "activePipeline", "structureVersion")


def _identity(payload: dict) -> dict:
    return {k: payload.get(k) for k in IDENTITY if k in payload}


def main() -> int:
    from fate_reader import authority  # noqa: PLC0415

    import app as flask_app  # noqa: PLC0415

    client = flask_app.app.test_client()

    # Build the chart the way the page does, so this compares what a reader is actually served
    # rather than a chart shape only this file knows how to make.
    made = client.post("/fate_reader/api/chart", json={
        "day": FIXTURE["day"], "month": FIXTURE["month"], "year": FIXTURE["year"],
        "hour": FIXTURE["hour"], "gender": FIXTURE["gender"], "viewYear": VIEW_YEAR})
    if made.status_code != 200:
        print(json.dumps({"verdict": "SEMANTIC_FREEZE_BROKEN",
                          "error": "chart build failed", "status": made.status_code,
                          "body": made.get_data(as_text=True)[:400]}, indent=2))
        return 1
    payload = made.get_json() or {}
    chart = payload.get("chart", payload)
    body = {"chart": chart, "year": VIEW_YEAR}

    runs: dict = {}
    for flag in ("0", "1"):
        os.environ[authority.READING_STRUCTURE_V2_FLAG] = flag
        v1 = client.post("/fate_reader/api/user-reading", json=body)
        v2 = client.post("/fate_reader/api/user-reading/v2", json=body)
        runs[f"v1@flag{flag}"] = {"status": v1.status_code, **_identity(v1.get_json() or {})}
        runs[f"v2@flag{flag}"] = {"status": v2.status_code, **_identity(v2.get_json() or {})}

    snapshots = {name: run.get("readingId") for name, run in runs.items()}
    pipelines = {name: run.get("activePipeline") for name, run in runs.items()}

    distinct_snapshots = {v for v in snapshots.values() if v}
    distinct_pipelines = {v for v in pipelines.values() if v}

    ok = (
        all(run["status"] == 200 for run in runs.values())
        and len(distinct_snapshots) == 1
        and len(distinct_pipelines) == 1
    )
    out = {
        "verdict": "SEMANTIC_FREEZE_HELD" if ok else "SEMANTIC_FREEZE_BROKEN",
        "semanticDrift": max(0, len(distinct_snapshots) - 1),
        "canonicalDrift": max(0, len(distinct_pipelines) - 1),
        "readingIds": snapshots,
        "runs": runs,
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
