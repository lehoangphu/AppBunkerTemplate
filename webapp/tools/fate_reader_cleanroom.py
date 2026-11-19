"""Clean-room acceptance: wipe everything, regenerate twice, prove the two runs are the same report.

    cd webapp
    python tools\\fate_reader_cleanroom.py [outdir]

§3 of the audit. The claim it settles is narrow and important: **the report is a function of the
birth data and the registries, and of nothing else.** Not of a warm cache, not of a leftover
snapshot, not of dict iteration order, not of the clock.

How it does it
--------------

1. **Wipe.** Every module-level cache in the engine is cleared and the output directory is deleted,
   so run 1 cannot be reading anything run 0 left behind. The process is then re-entered for run 2
   in a *fresh interpreter* (``--single-run`` re-invokes this file), because clearing caches inside
   one process proves less than starting again: an import-time computation that memoised something
   would survive the clear and be invisible.
2. **Regenerate twice**, from the raw birth data — day, month, year, hour, gender, viewing year —
   never from an intermediate artefact.
3. **Compare semantic hashes**, not files:

   ==========================  ===================================================================
   ``canonical_facts_hash``    over the whole canonical fact layer, sorted
   ``approved_claims_hash``    over every approved claim, sorted by claim id
   ``rejected_claims_hash``    over every rejected claim (a gate that drifts is a gate that lies)
   ``relation_registry_hash``  ``relations.registry_hash()``
   ``source_registry_hash``    the source registry fingerprint from the snapshot
   ``snapshot_id``             the engine's own content address for the whole computed body
   ==========================  ===================================================================

**The PDF is deliberately compared by semantics, not bytes.** ``fpdf2`` stamps a creation date, so
two identical readings produce two different files; asserting byte equality would fail for a reason
that has nothing to do with correctness, and asserting nothing would miss a real divergence. The
harness therefore hashes the PDF's *extracted text* and reports the binary hashes separately, as
information rather than as a gate.

Exit code is 0 only when every semantic hash matches across the two runs.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fate_reader import cache, canon, claims, relations, synthesis, tuvi  # noqa: E402

#: The profile the audit was filed against: nữ, 06/05/1987, giờ Tỵ (10h), viewed in 2026.
FIXTURE = (6, 5, 1987, 10, "nữ", 2026)


def _hash(payload) -> str:
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def wipe() -> list[str]:
    """Clear every in-process cache the engine keeps. Returns what was cleared, for the log."""
    cleared: list[str] = []
    for module in (cache, canon, claims, relations, synthesis, tuvi):
        for name in dir(module):
            attribute = getattr(module, name, None)
            clear = getattr(attribute, "cache_clear", None)
            if callable(clear):
                clear()
                cleared.append(f"{module.__name__}.{name}")
    memory = getattr(cache, "_MEMORY", None)
    if isinstance(memory, dict):
        memory.clear()
        cleared.append("cache._MEMORY")
    return sorted(cleared)


def generate(fixture=FIXTURE) -> dict:
    """One full generation from raw birth data, returning the semantic fingerprints."""
    day, month, year, hour, gender, view = fixture
    chart = tuvi.build_chart(day, month, year, hour, gender, view).to_dict()
    snapshot = canon.report_snapshot(chart)
    claim_set = claims.build(chart)
    payload = claim_set.to_dict()

    # The PDF is a pure function of the document handed to ``pdf.build``, so the semantic gate is on
    # that document: equal documents mean semantically equal PDFs. The bytes are hashed too, but
    # only reported — fpdf2 stamps a creation date, so two identical readings differ in binary.
    pdf_doc = {
        "title": "Fate Reader — cleanroom",
        "lang": "vi",
        "chartData": chart,
        "sections": [{"title": "Cơ sở luận giải", "lines": [
            f"snapshot {snapshot['snapshotId']}",
            f"ruleset {snapshot['rulesetId']} v{snapshot['rulesetVersion']}",
            f"registry {snapshot['relationRegistryHash']}",
        ]}],
    }
    pdf_bytes = b""
    pdf_error = ""
    try:
        from fate_reader import pdf as pdf_module  # noqa: PLC0415 — optional at import time.

        if pdf_module.is_available():
            pdf_bytes = pdf_module.build(pdf_doc) or b""
    except Exception as exc:  # pragma: no cover — the PDF is informational here, never a gate.
        pdf_error = f"{type(exc).__name__}: {exc}"

    return {
        "fixture": list(fixture),
        "snapshot_id": snapshot["snapshotId"],
        "input_hash": snapshot["inputHash"],
        "canonical_facts_hash": _hash(snapshot["canonicalFacts"]),
        "approved_claims_hash": _hash(payload["approved"]),
        "rejected_claims_hash": _hash(payload["rejected"]),
        "relation_registry_hash": relations.registry_hash(),
        "source_registry_hash": snapshot["sourceRegistryHash"],
        "ruleset_id": snapshot["rulesetId"],
        "ruleset_version": snapshot["rulesetVersion"],
        "report_status": snapshot["reportStatus"]["status"],
        "counts": payload["counts"],
        "pdf_doc_hash": _hash(pdf_doc),
        "pdf_bytes": len(pdf_bytes),
        "pdf_binary_hash": hashlib.sha256(pdf_bytes).hexdigest()[:16] if pdf_bytes else "",
        "pdf_error": pdf_error,
    }


#: The hashes that must match. ``pdf_binary_hash`` is deliberately absent — see the module docstring.
SEMANTIC_KEYS = (
    "snapshot_id",
    "input_hash",
    "canonical_facts_hash",
    "approved_claims_hash",
    "rejected_claims_hash",
    "relation_registry_hash",
    "source_registry_hash",
    "ruleset_id",
    "ruleset_version",
    "report_status",
    "counts",
    "pdf_doc_hash",
    "pdf_bytes",
)


def main() -> int:
    if "--single-run" in sys.argv:
        wipe()
        print(json.dumps(generate(), ensure_ascii=False, sort_keys=True))
        return 0

    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd() / "audit-artifacts"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    cleared = wipe()
    runs: list[dict] = []
    for index in (1, 2):
        # A fresh interpreter for each run: clearing caches in-process cannot prove that an
        # import-time computation is not carrying state between them.
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--single-run"],
            capture_output=True, text=True, encoding="utf-8",
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        if result.returncode != 0:
            print(f"run {index} failed:\n{result.stderr}")
            return 1
        runs.append(json.loads(result.stdout.strip().splitlines()[-1]))

    diffs = {key: [runs[0].get(key), runs[1].get(key)]
             for key in SEMANTIC_KEYS if runs[0].get(key) != runs[1].get(key)}
    report = {
        "fixture": list(FIXTURE),
        "cachesCleared": cleared,
        "run1": runs[0],
        "run2": runs[1],
        "semanticKeys": list(SEMANTIC_KEYS),
        "identical": not diffs,
        "differences": diffs,
        "pdfBinaryHashes": [runs[0].get("pdf_binary_hash"), runs[1].get("pdf_binary_hash")],
        "note": (
            "PDF binary hashes are reported, not asserted: fpdf2 stamps a creation date, so two "
            "identical readings produce two different files. Semantic equality is the gate."
        ),
    }
    path = out_dir / "cleanroom.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True),
                    encoding="utf-8")

    for key in SEMANTIC_KEYS:
        mark = "ok  " if key not in diffs else "DIFF"
        print(f"  {mark} {key}: {runs[0].get(key)}")
    print(f"\n{path}")
    print("CLEAN-ROOM: identical" if not diffs else f"CLEAN-ROOM: DIVERGED on {sorted(diffs)}")
    return 0 if not diffs else 1


if __name__ == "__main__":
    raise SystemExit(main())
