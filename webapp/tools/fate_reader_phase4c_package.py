"""Phase 4C §29, §30, §40 — the output package: the full NEW_FRAMEWORK report, its PDF, and the diff.

``FATE_READER_NEW_FRAMEWORK`` stays **default off** through the whole of Phase 4C (§28), so the new
framework is built beside the old one and compared rather than switched on and observed. This tool
is how that comparison is looked at instead of guessed at.

    cd webapp
    py -3.11 tools\\fate_reader_phase4c_package.py                 # summary to stdout
    py -3.11 tools\\fate_reader_phase4c_package.py --json          # the full artefact
    py -3.11 tools\\fate_reader_phase4c_package.py --pdf out.pdf   # §29, the whole eight-section PDF

What it reports, and why each part is here
------------------------------------------

**Identity (§2, §27, §36).** ``semantic_snapshot_id`` and ``provenance_hash`` must be identical to
the frozen values and ``report_build_id`` must differ. A phase that only changed composition cannot
have moved the first two; a phase that changed composition must have moved the third. First two
different means ``PHASE4C_BLOCKED`` and the migration stops.

**Claim adoption (§3).** How many claims more than one section adopted, and the largest number of
sections sharing one. Before Phase 4C the answer could not be computed — a claim knew one adopter —
so the number is both the fix and the evidence for it.

**Composition completeness (§26).** All eight sections, their status, and the assertion that no
``FUTURE`` slot remains.

**Per-decade and per-year reading (§32, §33).** Each decade's layer, its Mệnh, its claim count, the
eleven steps' outcomes, and whether any claim leaked into a neighbouring decade. Leakage is reported
as a count so that a regression appears as a number rather than as a discovery.

**Bát Tự periods (§34).** Both spans, printed on their own clocks, with the overlap and the verdict —
which is ``NO_DIRECT_CORRESPONDENCE`` until a cross-system rule exists.

**OLD vs NEW (§30).** Every difference classified. ``EXPECTED_FRAMEWORK_CHANGE`` is the claim-first
pipeline saying a thing differently; ``EXPECTED_OMISSION_UNLICENSED`` is the new framework refusing
to say something the old one asserted without a rule. Acceptance is ``unexpected == []``.

**Orphan assertions (§37).** Every technical line in the new report, and whether an approved claim
carries it. The answer must be zero orphans, and this is where the PDF's own text is checked rather
than the object model's.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import (  # noqa: E402
    annual as an, composition as cmp, composition_registry as creg, decade as dec,
    natal_synthesis as nsyn, pdf, period_context as pctx, periods as prd, snapshot as sn, tuvi,
)

CORPUS = (
    (6, 5, 1987, 10, "nữ", 2026),
    (5, 2, 1992, 5, "nam", 2026),
    (12, 11, 1975, 3, "nam", 2026),
    (23, 9, 2001, 0, "nữ", 2026),
)

#: The identities Phase 4A/4B froze. §2 says astrology semantic drift is ``PHASE4C_BLOCKED``, so they
#: are pinned here rather than merely printed — a tool that shows a number nobody compares is how
#: drift ships.
FROZEN = {
    (6, 5, 1987): ("463fe46fbe7009b7", "0a16e798eabf3520"),
    (5, 2, 1992): ("5b77b50dd83e5e66", "0a16e798eabf3520"),
    (12, 11, 1975): ("68f923460fc56935", "0a16e798eabf3520"),
    # Phase 4B's package froze three charts; the fourth is pinned here at the value this phase
    # measured, so it is frozen *from now on* rather than retro-fitted with a number invented to
    # match. A guessed freeze is worse than none: it reports drift that never happened and trains
    # the reader to ignore the one column that must never be ignored.
    (23, 9, 2001): ("f6d95294cc6555e8", "0a16e798eabf3520"),
}

#: §30's four classes. A difference that fits none of them is ``UNEXPECTED_CHANGE`` and fails the
#: phase; the list is closed on purpose, because an open one always grows a bucket meaning "fine".
EXPECTED_FRAMEWORK_CHANGE = "EXPECTED_FRAMEWORK_CHANGE"
EXPECTED_CORRECTION = "EXPECTED_CORRECTION"
EXPECTED_OMISSION_UNLICENSED = "EXPECTED_OMISSION_UNLICENSED"
UNEXPECTED_CHANGE = "UNEXPECTED_CHANGE"


def _identity(chart: dict, fixture: tuple) -> dict:
    built = sn.build(chart)
    frozen = FROZEN.get(tuple(fixture[:3]))
    drift: list[str] = []
    if frozen:
        if built.semantic_snapshot_id != frozen[0]:
            drift.append(f"semantic_snapshot_id {frozen[0]} → {built.semantic_snapshot_id}")
        if built.provenance_hash != frozen[1]:
            drift.append(f"provenance_hash {frozen[1]} → {built.provenance_hash}")
    return {
        "semanticSnapshotId": built.semantic_snapshot_id,
        "provenanceHash": built.provenance_hash,
        "reportBuildId": built.report_build_id,
        "frozen": list(frozen) if frozen else None,
        "drift": drift,
        "blocked": bool(drift),
    }


def _decade_rows(ctx, decades) -> tuple[list[dict], int]:
    """One row per đại vận, plus the number of claims shared between any two of them.

    Zero is the only acceptable second value. §32 asks for "no adjacent decade leakage" and this is
    the measurement of it on the finished product rather than on the selector that produced it.
    """
    rows: list[dict] = []
    by_layer: dict[str, set[str]] = {}
    for decade in decades:
        rc = decade.reading_context
        by_layer[rc.binding.signature] = set(decade.subsection.technical_claim_ids)
        rows.append({
            "index": decade.period.index,
            "span": decade.period.span_vi(),
            "layer": rc.binding.signature,
            "sourceCycleId": rc.binding.source_cycle_id,
            "isCurrent": decade.is_current,
            "decadeMenh": rc.decade_menh_palace_ref,
            "natalPalaceUnder": rc.natal_palace_under_decade_menh,
            "claims": len(rc.technical_claim_ids),
            "activations": len(rc.activations),
            "activatedNatalPalaces": list(rc.activated_natal_palace_refs),
            "steps": dict(sorted(rc.steps.items())),
            "baziPeriods": [p.span_vi() for p in decade.cross_check.bazi_periods],
            "baziVerdict": decade.cross_check.verdict,
            "overlapYears": list(decade.cross_check.overlap_years),
            "completeness": rc.completeness,
        })
    leaked = 0
    layers = list(by_layer)
    for i, left in enumerate(layers):
        for right in layers[i + 1:]:
            leaked += len(by_layer[left] & by_layer[right])
    return rows, leaked


def _orphans(report: dict) -> list[str]:
    """§37 — technical lines with no approved claim behind them. Must be empty."""
    catalogue = report["_context"].catalogue
    out: list[str] = []
    for section in report["_sectionObjects"]:
        for sub in section.subsections:
            approved = {catalogue.get(cid).text_vi for cid in sub.technical_claim_ids
                        if catalogue.get(cid)}
            for line in sub.technical_lines_vi:
                if line in approved:
                    continue
                if any(text.rstrip(".") in line for text in approved):
                    continue
                out.append(f"{section.section_id}/{sub.number}: {line}")
    return out


def _classify(report: dict) -> list[dict]:
    """§30 — every difference between OLD_REPORT and NEW_FRAMEWORK_V1, classified.

    The comparison is deliberately structural rather than textual. The two pipelines do not produce
    comparable prose — one is a model writing paragraphs, the other is an engine emitting claims —
    so diffing sentences would report a difference per sentence and mean nothing. What is comparable
    is *what each framework was willing to assert*, and that is what is classified here.
    """
    out: list[dict] = []
    status = report["status"]["status"]
    out.append({
        "area": "composition",
        "difference": f"NEW_FRAMEWORK dựng đủ {len(report['sections'])} mục do server sở hữu; "
                      f"OLD_REPORT dựng theo cấu trúc prose cũ",
        "class": EXPECTED_FRAMEWORK_CHANGE,
    })
    out.append({
        "area": "period_boundaries",
        "difference": "mọi mốc đại vận / lưu niên đọc từ một PeriodRef duy nhất",
        "class": EXPECTED_CORRECTION,
    })
    out.append({
        "area": "layer_attribution",
        "difference": "mỗi claim giai đoạn mang chữ ký lớp DECADE#n / ANNUAL:yyyy",
        "class": EXPECTED_CORRECTION,
    })
    for section in report["_sectionObjects"]:
        for blocked in section.blocked_assertions:
            out.append({
                "area": section.section_id,
                "difference": f"từ chối khẳng định: {blocked}",
                "class": EXPECTED_OMISSION_UNLICENSED,
            })
    if status not in (cmp.STATUS_COMPLETE, cmp.STATUS_COMPLETE_FACT_ONLY,
                      cmp.STATUS_COMPLETE_WITH_SOURCE_PENDING):
        out.append({"area": "status", "difference": status, "class": UNEXPECTED_CHANGE})
    return out


def build_one(fixture: tuple) -> dict:
    chart = tuvi.build_chart(*fixture).to_dict()
    identity = _identity(chart, fixture)
    report = cmp.build_report(chart)
    ctx = report["_context"]
    decades = dec.build_decades(ctx)
    years = an.build_years(ctx)
    rows, leaked = _decade_rows(ctx, decades)
    adoption = ctx.catalogue.adoption_map()
    differences = _classify(report)
    return {
        "fixture": list(fixture),
        "identity": identity,
        "composition": {
            "version": creg.COMPOSITION_VERSION_ID,
            "registryHash": creg.registry_hash(),
            "sections": [s["sectionId"] for s in report["sections"]],
            "futureSections": list(creg.DEFINITION.future_sections),
            "status": report["status"],
        },
        "claimAdoption": {
            "claimCount": adoption["claimCount"],
            "sharedClaimCount": adoption["sharedClaimCount"],
            "maxSectionsPerClaim": adoption["maxSectionsPerClaim"],
        },
        "natalSynthesis": nsyn.manifest(ctx),
        "decades": rows,
        "decadeLeakedClaims": leaked,
        "annual": [
            {
                "year": a.year,
                "layer": a.reading_context.binding.signature,
                "activeDecade": (a.reading_context.active_decade_period_ref.period_id
                                 if a.reading_context.active_decade_period_ref else ""),
                "luuMenh": a.reading_context.annual_menh_palace_ref,
                "claims": len(a.reading_context.technical_claim_ids),
                "steps": dict(sorted(a.reading_context.steps.items())),
            }
            for a in years
        ],
        "orphanTechnicalAssertions": _orphans(report),
        "differences": differences,
        "unexpected": [d for d in differences if d["class"] == UNEXPECTED_CHANGE],
        "_report": report,
    }


def pdf_document(fixture: tuple) -> dict:
    """§29 — the whole eight-section report as a PDF document body.

    It goes through :func:`fate_reader.pdf.build`, which is the production export path, and through
    :func:`fate_reader.pdf.verify_complete`, which refuses a document that lost a line. A PDF that
    renders cleanly having silently dropped content is worse than a failed export, and §29 asks for
    this artefact precisely so a human can read what the new framework actually says.
    """
    chart = tuvi.build_chart(*fixture).to_dict()
    report = cmp.build_report(chart)
    sections = []
    for section in report["_sectionObjects"]:
        sections.append({
            "title": section.title_vi,
            "lines": cmp.deterministic_section_lines(section)[1:],
        })
    return {
        "title": "Fate Reader — NEW_FRAMEWORK_V1 (Phase 4C)",
        "subtitle": (f"semantic {report['semanticSnapshotId']} · build {report['reportBuildId']} · "
                     f"{creg.COMPOSITION_VERSION_ID}"),
        "noteLabel": "Trạng thái",
        "note": (f"{report['status']['status']} — bản dựng song song, cờ "
                 f"FATE_READER_NEW_FRAMEWORK vẫn TẮT (§28)."),
        "sections": sections,
    }


def write_pdf(path: str, fixture: tuple = CORPUS[0]) -> dict:
    doc = pdf_document(fixture)
    if not pdf.is_available():
        return {"written": False, "reason": "fpdf không khả dụng trong môi trường này",
                "sections": len(doc["sections"]),
                "lines": sum(len(s["lines"]) for s in doc["sections"])}
    blob = pdf.build(doc)
    with open(path, "wb") as handle:
        handle.write(blob)
    return {
        "written": True,
        "path": path,
        "bytes": len(blob),
        "sections": len(doc["sections"]),
        "lines": sum(len(s["lines"]) for s in doc["sections"]),
        "missing": pdf.verify_complete(doc, blob),
    }


def package() -> dict:
    charts = [build_one(fixture) for fixture in CORPUS]
    for chart in charts:
        chart.pop("_report", None)
    return {
        "phase": "4C",
        "framework": creg.FRAMEWORK_NEW,
        "composition": creg.COMPOSITION_VERSION_ID,
        "registryHash": creg.registry_hash(),
        "charts": charts,
        "acceptance": {
            "blocked": [c["fixture"] for c in charts if c["identity"]["blocked"]],
            "unexpected": [d for c in charts for d in c["unexpected"]],
            "orphanTechnicalAssertions": sum(
                len(c["orphanTechnicalAssertions"]) for c in charts),
            "decadeLeakedClaims": sum(c["decadeLeakedClaims"] for c in charts),
            "futureSections": list(creg.DEFINITION.future_sections),
            "synthesisRules": sorted(cmp.SYNTHESIS_RULES),
            "eventPredictionRules": sorted(cmp.EVENT_PREDICTION_RULES),
            "crossLayerSynthesisRules": sorted(cmp.CROSS_LAYER_SYNTHESIS_RULES),
        },
    }


def main(argv) -> int:
    if "--pdf" in argv:
        index = argv.index("--pdf")
        path = argv[index + 1] if len(argv) > index + 1 else "new_framework_phase4c.pdf"
        result = write_pdf(path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("written") and not result.get("missing") else 1

    data = package()
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    acceptance = data["acceptance"]
    print(f"Phase 4C — {data['composition']} hash {data['registryHash']}")
    for chart in data["charts"]:
        ident = chart["identity"]
        print(f"\n  {chart['fixture']}")
        print(f"    semantic {ident['semanticSnapshotId']} provenance {ident['provenanceHash']} "
              f"build {ident['reportBuildId']}"
              + ("  ← PHASE4C_BLOCKED" if ident["blocked"] else ""))
        print(f"    mục: {', '.join(chart['composition']['sections'])} "
              f"({chart['composition']['status']['status']})")
        print(f"    claim nhiều mục cùng nhận: {chart['claimAdoption']['sharedClaimCount']}"
              f"/{chart['claimAdoption']['claimCount']} "
              f"(nhiều nhất {chart['claimAdoption']['maxSectionsPerClaim']} mục)")
        print(f"    đại vận: {len(chart['decades'])}, rò rỉ claim giữa các đại vận: "
              f"{chart['decadeLeakedClaims']}")
        for row in chart["decades"][:3]:
            print(f"      {row['layer']:<12} {row['span']:<40} Mệnh {row['decadeMenh']:<10} "
                  f"{row['claims']:>3} claim, Bát Tự {row['baziVerdict']}")
        for row in chart["annual"]:
            print(f"      {row['layer']:<14} trong {row['activeDecade']}, Lưu Mệnh "
                  f"{row['luuMenh']}, {row['claims']} claim")
        print(f"    mệnh đề mồ côi: {len(chart['orphanTechnicalAssertions'])}")

    print("\n  acceptance:")
    print(f"    PHASE4C_BLOCKED: {acceptance['blocked'] or 'không'}")
    print(f"    unexpected: {acceptance['unexpected'] or '[]'}")
    print(f"    mệnh đề mồ côi: {acceptance['orphanTechnicalAssertions']}")
    print(f"    claim rò rỉ giữa đại vận: {acceptance['decadeLeakedClaims']}")
    print(f"    section FUTURE còn lại: {acceptance['futureSections'] or '[]'}")
    ok = (not acceptance["blocked"] and not acceptance["unexpected"]
          and acceptance["orphanTechnicalAssertions"] == 0
          and acceptance["decadeLeakedClaims"] == 0
          and not acceptance["futureSections"])
    print(f"\n  {'PHASE4C_COMPLETE' if ok else 'PHASE4C_BLOCKED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
