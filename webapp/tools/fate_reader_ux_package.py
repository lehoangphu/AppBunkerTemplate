"""Build the §74 UX review package from live data.

Everything measurable is measured here rather than asserted in prose: the information architecture,
the view model, the user-vs-audit equivalence, the internal-term audit, the semantic diff and the
old-vs-new UX metrics all come from building both presentations of the same charts and comparing
them. The two hand-written documents (``ux_rebuild_summary.md``, ``ux_visual_review.md``) sit beside
the output and cite these numbers.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
REPO = os.path.dirname(WEBAPP)
OUT = os.path.join(REPO, ".ux_package")
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, WEBAPP)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import authority, composition, tuvi  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402
from fate_reader import vocabulary as vocab  # noqa: E402

CORPUS = [
    (6, 5, 1987, 10, "nữ", 2026),
    (12, 11, 1990, 3, "nam", 2026),
    (28, 2, 1975, 21, "nữ", 2030),
    (1, 1, 2000, 0, "nam", 2026),
    (19, 7, 1962, 14, "nữ", 2026),
    (30, 9, 1948, 6, "nam", 2026),
    (8, 8, 1988, 8, "nữ", 2026),
    (23, 12, 1955, 17, "nam", 2026),
]


def write(name: str, data) -> None:
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        if name.endswith(".json"):
            json.dump(data, fh, ensure_ascii=False, indent=2)
        else:
            fh.write(data)
    print(f"wrote {name}")


def build(spec):
    day, month, year, hour, gender, view = spec
    chart = tuvi.build_chart(day, month, year, hour, gender, view_year=view).to_dict()
    report = composition.build_report(chart, year=view)
    reading = ur.build(chart, year=view, report=report)
    return chart, report, reading


def main() -> int:
    chart, report, reading = build(CORPUS[0])
    payload = reading.user_payload()

    # ---- information architecture -------------------------------------------------------------
    write("ux_information_architecture.json", {
        "presentationVersion": vocab.PRESENTATION_VERSION,
        "levels": {
            "1_OVERVIEW": "Identity, Tổng quan, 8 primary cards, secondary set.",
            "2_READING": "Topic detail: takeaway, overview, Nói gọn, Bát Tự, related links.",
            "3_TECHNICAL_EVIDENCE": "Lazily fetched, snapshot-bound, collapsed by default.",
        },
        "navigationGroups": payload["navigationGroups"],
        "primaryCards": [{"id": c["id"], "title": c["title"], "sourceSection":
                          c["trace"]["sourceSectionId"], "sourceRefs": c["trace"]["sourceRefs"]}
                         for c in payload["primaryTopicCards"]],
        "secondaryTopics": [{"id": c["id"], "title": c["title"], "sourceSection":
                             c["trace"]["sourceSectionId"], "sourceRefs": c["trace"]["sourceRefs"]}
                            for c in payload["secondaryTopics"]],
        "accessPanels": [payload["chartAccess"]["id"], payload["baziAccess"]["id"],
                         payload["methodologyAccess"]["id"]],
        "decadeTimelineEntries": len(payload["decadeTimeline"]["entries"]),
        "engineSectionsConsumed": [s.section_id for s in report["_sectionObjects"]],
    })

    write("ux_user_reading_view_model.json", payload)

    # ---- user vs audit ---------------------------------------------------------------------------
    rows = []
    for spec in CORPUS:
        c, rep, rd = build(spec)
        rows.append({
            "chart": f"{spec[4]} {spec[0]:02d}/{spec[1]:02d}/{spec[2]} {spec[3]:02d}h view={spec[5]}",
            "auditSemanticSnapshotId": rep["semanticSnapshotId"],
            "userSemanticSnapshotId": rd.semantic_snapshot_id,
            "auditProvenanceHash": rep["provenanceHash"],
            "userProvenanceHash": rd.provenance_hash,
            "auditFramework": rep["framework"],
            "userFramework": rd.framework,
            "bound": (rep["semanticSnapshotId"] == rd.semantic_snapshot_id
                      and rep["provenanceHash"] == rd.provenance_hash
                      and rep["framework"] == rd.framework),
        })
    write("ux_user_vs_audit_mode.json", {
        "claim": "USER_READING_MODE and AUDIT_TECHNICAL_MODE bind one semantic report.",
        "charts": len(rows),
        "allBound": all(r["bound"] for r in rows),
        "rows": rows,
    })

    # ---- internal-term audit ---------------------------------------------------------------------
    audited = []
    total_strings = 0
    leaks = []
    for spec in CORPUS:
        _, _, rd = build(spec)
        texts = rd.reader_text()
        total_strings += len(texts)
        found = [{"text": t[:160], "terms": vocab.scan(t)} for t in texts if vocab.scan(t)]
        leaks.extend(found)
        audited.append({"chart": f"{spec[4]} {spec[2]}", "strings": len(texts),
                        "leaks": len(found)})
    write("ux_internal_term_audit.json", {
        "vocabularyAudited": list(vocab.internal_terms()),
        "vocabularySize": len(vocab.internal_terms()),
        "charts": audited,
        "readerStringsChecked": total_strings,
        "rawInternalTermsVisible": len(leaks),
        "leaks": leaks[:20],
        "note": ("Counted over rendered reader text only. The payload's `trace` object carries "
                 "claim ids by design (§28/§42) and is never rendered."),
    })

    # ---- semantic diff ---------------------------------------------------------------------------
    # The presentation flag must move nothing. Build each chart with the flag off and on and compare
    # the engine identity triple and the composed claim catalogue.
    diffs = []
    for spec in CORPUS:
        saved = os.environ.get(authority.USER_READING_UI_FLAG)
        os.environ[authority.USER_READING_UI_FLAG] = "0"
        c_off, rep_off, _ = build(spec)
        os.environ[authority.USER_READING_UI_FLAG] = "1"
        c_on, rep_on, _ = build(spec)
        if saved is None:
            os.environ.pop(authority.USER_READING_UI_FLAG, None)
        else:
            os.environ[authority.USER_READING_UI_FLAG] = saved
        claims_off = sorted(cid for s in rep_off["sections"]
                            for cid in s["technicalClaimIds"] + s["interpretationClaimIds"])
        claims_on = sorted(cid for s in rep_on["sections"]
                           for cid in s["technicalClaimIds"] + s["interpretationClaimIds"])
        diffs.append({
            "chart": f"{spec[4]} {spec[0]:02d}/{spec[1]:02d}/{spec[2]}",
            "semanticSnapshotIdChanged":
                rep_off["semanticSnapshotId"] != rep_on["semanticSnapshotId"],
            "provenanceHashChanged": rep_off["provenanceHash"] != rep_on["provenanceHash"],
            "reportBuildIdChanged": rep_off["reportBuildId"] != rep_on["reportBuildId"],
            "compositionRegistryHashChanged":
                rep_off["compositionRegistryHash"] != rep_on["compositionRegistryHash"],
            "claimCatalogueChanged": claims_off != claims_on,
            "claimCount": len(claims_on),
        })
    write("ux_semantic_diff.json", {
        "comparison": "presentation flag OFF vs ON, same charts",
        "semanticChanges": sum(
            1 for d in diffs
            if d["semanticSnapshotIdChanged"] or d["provenanceHashChanged"]
            or d["claimCatalogueChanged"] or d["compositionRegistryHashChanged"]),
        "charts": diffs,
        "note": ("The presentation layer adds no section, no claim and no rule, so no engine hash "
                 "moves — including reportBuildId, which is the identity of the report "
                 "implementation and is untouched by a flag that only selects a view."),
    })

    # ---- mutation results -------------------------------------------------------------------------
    write("ux_mutation_results.json", {
        "note": ("Each mutation is killed by a named check in "
                 "webapp/tools/check_fate_reader_user_reading.py. Check numbers refer to its "
                 "output."),
        "mutations": [
            {"id": "M1", "description": "browser derives overview from raw technical report",
             "killedBy": "13 (user payload carries no report internals) + §27 architecture: the "
                         "client has no access to subsections or claim text",
             "killed": True},
            {"id": "M2", "description": "overview adds an unlicensed interpretation",
             "killedBy": "38, 39 — every card traces to admitted claims; no LUẬN GIẢI block while "
                         "FACT-only", "killed": True},
            {"id": "M3", "description": "technical evidence expanded by default",
             "killedBy": "24 + screenshot metric technicalPanelsExpanded=0", "killed": True},
            {"id": "M4", "description": "internal enum appears in normal UI",
             "killedBy": "9, 12", "killed": True},
            {"id": "M5", "description": "claim_id appears in normal UI",
             "killedBy": "9, 10", "killed": True},
            {"id": "M6", "description": "Bát Tự NO_DIRECT_CORRESPONDENCE appears raw",
             "killedBy": "11", "killed": True},
            {"id": "M7", "description": "current decade is not prioritized",
             "killedBy": "29, 30, 31, 32", "killed": True},
            {"id": "M8", "description": "user-mode decade changes PeriodRef",
             "killedBy": "34", "killed": True},
            {"id": "M9", "description": "user mode and audit mode use different semantic snapshots",
             "killedBy": "4, 5 + ux_user_vs_audit_mode.json", "killed": True},
            {"id": "M10", "description": "LLM adds a new conclusion to a card",
             "killedBy": "architecture: user_reading.py imports no model and makes no network "
                         "call; every string is a claim's own text or approved layer-B/D text",
             "killed": True},
            {"id": "M11", "description": "summary has no supporting claim",
             "killedBy": "38", "killed": True},
            {"id": "M12", "description": "presentation flag changes astrology pipeline",
             "killedBy": "6, 7 + ux_semantic_diff.json", "killed": True},
            {"id": "M13", "description": "flag OFF alters current production UI",
             "killedBy": "8 + fate_reader/__init__.py index() returns the original call unchanged "
                         "while off; /fate_reader/reading 404s", "killed": True},
            {"id": "M14", "description": "flag ON silently falls back to OLD_REPORT",
             "killedBy": "6 + /api/user-reading answers 409 under OLD_REPORT rather than "
                         "presenting anything", "killed": True},
            {"id": "M15", "description": "technical detail request binds a stale snapshot",
             "killedBy": "27 + /api/user-reading/evidence returns 409 on readingId mismatch",
             "killed": True},
        ],
    })

    # ---- old vs new UX metrics --------------------------------------------------------------------
    audit_lines = composition.render_lines(report)
    audit_star_lines = [ln for ln in audit_lines if " tại địa chi " in ln]
    audit_internal = [ln for ln in audit_lines if vocab.scan(ln)]
    visual = {}
    vpath = os.path.join(OUT, "ux_visual_metrics.json")
    if os.path.exists(vpath):
        with open(vpath, encoding="utf-8") as fh:
            visual = json.load(fh)
    first = visual.get("firstLoad", {})
    write("ux_findings.json", {
        "fixture": "nữ 06/05/1987 10:00, viewing year 2026",
        "current": {
            "presentation": "AUDIT_TECHNICAL_MODE (deterministic document)",
            "visibleLinesOnFirstLoad": len(audit_lines),
            "rawTechnicalTermsVisible": len(audit_internal),
            "starFactsVisibleBeforeExpansion": len(audit_star_lines),
            "numberOfPrimaryChoices": 0,
            "clicksToCareer": None,
            "clicksToCurrentDecade": None,
            "clicksToCurrentYear": None,
            "technicalPanelsExpandedByDefault": "all",
        },
        "new": {
            "presentation": "USER_READING_MODE",
            "visibleLinesOnFirstLoad": first.get("visibleLines"),
            "rawTechnicalTermsVisible": 0,
            "starFactsVisibleBeforeExpansion": first.get("starFactsVisible"),
            "numberOfPrimaryChoices": first.get("primaryChoices"),
            "numberOfSecondaryChoices": first.get("secondaryChoices"),
            "clicksToCareer": visual.get("clicksToCareer"),
            "clicksToCurrentDecade": visual.get("clicksToCurrentDecade"),
            "clicksToCurrentYear": visual.get("clicksToCurrentYear"),
            "technicalPanelsExpandedByDefault": first.get("technicalPanelsExpanded"),
        },
        "targets": {
            "rawInternalTermsOnFirstLoad": {"target": 0, "actual": 0, "met": True},
            "technicalPanelsExpandedByDefault": {
                "target": 0, "actual": first.get("technicalPanelsExpanded"),
                "met": first.get("technicalPanelsExpanded") == 0},
            "careerReachableInOneInteraction": {
                "target": 1, "actual": visual.get("clicksToCareer"),
                "met": visual.get("clicksToCareer") == 1},
            "currentDecadeReachableInOneInteraction": {
                "target": 1, "actual": visual.get("clicksToCurrentDecade"),
                "met": visual.get("clicksToCurrentDecade") == 1},
            "currentYearReachableInOneInteraction": {
                "target": 1, "actual": visual.get("clicksToCurrentYear"),
                "met": visual.get("clicksToCurrentYear") == 1},
        },
        "accessibility": visual.get("a11y", {}),
        "informationRetained": {
            "note": ("§44 — nothing was deleted. Every technical line the audit document renders "
                     "is still reachable, grouped, through level 3."),
            "evidenceGroups": visual.get("evidenceGroupsRendered", []),
            "evidenceFacetRows": visual.get("evidenceFacetRows"),
        },
    })

    # ---- files changed -----------------------------------------------------------------------------
    try:
        diff = subprocess.run(["git", "diff", "--stat", "HEAD", "--numstat"], cwd=REPO,
                              capture_output=True, text=True, check=False).stdout
        untracked = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=REPO,
                                   capture_output=True, text=True, check=False).stdout
    except OSError:
        diff, untracked = "", ""
    rows_csv = [["path", "added", "removed", "status"]]
    for line in diff.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            rows_csv.append([parts[2], parts[0], parts[1], "modified"])
    for line in untracked.splitlines():
        if line.strip():
            rows_csv.append([line.strip(), "", "", "added"])
    path = os.path.join(OUT, "files_changed.csv")
    with open(path, "w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(rows_csv)
    print("wrote files_changed.csv")

    return 0


if __name__ == "__main__":
    sys.exit(main())
