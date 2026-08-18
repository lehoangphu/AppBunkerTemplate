"""Route authority wiring — the evidence package.

The cutover was blocked because ``FATE_READER_NEW_FRAMEWORK`` was **descriptive, not authoritative**:
it reached one production caller (``/fate_reader/config``) and the served reading was byte-identical
with the flag on and off. This tool proves the wiring that fixed that, and it proves it the only way
worth anything — by *serving requests through the real Flask app* with the flag off and then on, and
comparing what came back.

Nothing here changes astrology semantics, and §13 is checked rather than asserted: the flag must move
the pipeline and must **not** move ``semantic_snapshot_id`` or ``provenance_hash``.

Run from ``webapp``::

    python tools\\fate_reader_route_authority.py [--outdir <dir>]
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as flask_app  # noqa: E402
from fate_reader import (  # noqa: E402
    api, authority, cache, composition, composition_registry as cr, snapshot as sn, tuvi,
)

BASE = "/fate_reader"
FLAG = authority.NEW_FRAMEWORK_FLAG

#: The seven smoke charts of §14. A–D are the audited regression corpus (the same four every earlier
#: phase certified against, in the same order), so a routing change is measured on the charts whose
#: identities are already frozen. E–G add the cases §14 names that the corpus does not cover.
SMOKE = (
    ("A", "main fixture", (6, 5, 1987, 10, "nữ"), 2026),
    ("B", "previous missingRequirements case", (5, 2, 1992, 5, "nam"), 2026),
    ("C", "VCD candidate", (12, 11, 1975, 3, "nam"), 2026),
    ("D", "Tý/Tỵ regression", (23, 9, 2001, 0, "nữ"), 2026),
    ("E", "opposite sex / other year", (6, 5, 1987, 10, "nam"), 2031),
    ("F", "Tuần/Triệt candidate", (18, 7, 1968, 14, "nữ"), 2026),
    ("G", "source-pending configuration", (2, 1, 1955, 21, "nam"), 2026),
)

#: The one document envelope every export test posts. The section rows are deliberately shaped like
#: the browser's own assembly and carry a sentinel title: under ``NEW`` they must be **gone** from the
#: served document, because a pipeline the client can influence is not a pipeline the server owns.
SENTINEL = "ZZ-CLIENT-ASSEMBLED-SENTINEL"

#: Everything in a rendered PDF that is a clock reading rather than content. fpdf2 stamps
#: ``/CreationDate`` (and, with an id, ``/ModDate`` and ``/ID``) at render time, so two renders of the
#: *same* document in two different seconds differ in bytes. Comparing raw bytes across a test that
#: necessarily renders twice therefore fails for a reason that has nothing to do with the pipeline —
#: which is exactly the kind of false negative that gets a real equivalence check deleted. Render is
#: otherwise byte-deterministic (verified: two builds inside one second are identical), so removing
#: the timestamps leaves a fingerprint over 100% of the content.
_PDF_CLOCK = re.compile(rb"/(?:CreationDate|ModDate)\s*\([^)]*\)|/ID\s*\[[^\]]*\]")


def _pdf_fingerprint(blob: bytes) -> str:
    return hashlib.sha256(_PDF_CLOCK.sub(b"", blob)).hexdigest()


def _digest(value) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]


def _set_flag(on: bool) -> None:
    if on:
        os.environ[FLAG] = "1"
    else:
        os.environ.pop(FLAG, None)


def _client():
    return flask_app.app.test_client()


def _chart(fixture: tuple, view_year: int) -> dict:
    day, month, year, hour, gender = fixture
    built = tuvi.build_chart(day, month, year, hour, gender, view_year=view_year).to_dict()
    from fate_reader import canon

    try:
        built["provenance"] = canon.provenance(built)
    except Exception:  # noqa: BLE001 — a provenance stamp must never cost the fixture
        pass
    return built


def _pdf_body(chart: dict) -> dict:
    return {
        "title": "Fate Reader",
        "subtitle": "route authority",
        "lang": "vi",
        "chartData": chart,
        "sections": [
            {"title": SENTINEL, "lines": ["Dòng do trình duyệt lắp ráp.", "Dòng thứ hai."]},
            {"title": "Luận giải theo khía cạnh", "lines": ["Tóm tắt cũ."]},
        ],
    }


# --------------------------------------------------------------------------------------------
# 1. Freeze
# --------------------------------------------------------------------------------------------

def freeze() -> dict:
    """§1 — the current NEW framework identity, before anything is routed anywhere.

    Built directly from :func:`composition.build_report`, i.e. the frozen build the audit certified,
    so §8 can compare the *served* NEW output against it rather than against itself.
    """
    rows = {}
    for code, label, fixture, view_year in SMOKE:
        chart = _chart(fixture, view_year)
        report = composition.build_report(chart)
        rows[code] = {
            "label": label,
            "fixture": list(fixture),
            "viewYear": view_year,
            "semanticSnapshotId": report["semanticSnapshotId"],
            "provenanceHash": report["provenanceHash"],
            "reportBuildId": report["reportBuildId"],
            "sectionIds": [s["sectionId"] for s in report["sections"]],
            "sectionCount": len(report["sections"]),
            "topicIds": _topic_ids(report),
            "technicalAssertionsHash": _technical_hash(report),
            "renderedLinesHash": _digest(composition.render_lines(report)),
        }
    return {
        "capturedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "flagState": os.getenv(FLAG) or "",
        "compositionVersion": cr.COMPOSITION_VERSION_ID,
        "compositionRegistryHash": cr.registry_hash(),
        "rendererVersion": cr.RENDERER_VERSION,
        "narrativePolicyVersion": cr.NARRATIVE_POLICY_VERSION,
        "presentationPolicyVersion": cr.PRESENTATION_POLICY_VERSION_ID,
        "frameworks": list(cr.FRAMEWORKS),
        "charts": rows,
    }


def _topic_ids(report: dict) -> list:
    for section in report["sections"]:
        if section["sectionId"] == cr.SECTION_TOPICS:
            return [sub.get("subsectionId") or sub.get("topicId") or sub.get("id")
                    for sub in section.get("subsections") or []]
    return []


def _technical_hash(report: dict) -> str:
    """Every technical claim id the report admitted, per section — §8's 'technical assertion set'."""
    return _digest({s["sectionId"]: sorted(s.get("technicalClaimIds") or [])
                    for s in report["sections"]})


# --------------------------------------------------------------------------------------------
# 2/3. Route inventory and router design
# --------------------------------------------------------------------------------------------

def route_inventory() -> dict:
    """§3 — every production path that can expose a reading, and what decides its pipeline.

    Static, over the real source: a hand-written inventory is exactly the artefact that was true when
    it was written and wrong by the time it mattered.
    """
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fate_reader")
    flag_readers: list[dict] = []
    for name in sorted(os.listdir(root)):
        if not name.endswith(".py"):
            continue
        path = os.path.join(root, name)
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        if FLAG not in source:
            continue
        for lineno, line in enumerate(source.splitlines(), 1):
            if FLAG in line and not line.lstrip().startswith("#"):
                flag_readers.append({"file": f"fate_reader/{name}", "line": lineno,
                                     "text": line.strip()})
    routes = []
    for rule in flask_app.app.url_map.iter_rules():
        if not rule.rule.startswith(BASE):
            continue
        view = flask_app.app.view_functions[rule.endpoint]
        source_file = getattr(view, "__code__", None)
        routes.append({
            "rule": rule.rule,
            "methods": sorted(m for m in rule.methods if m in ("GET", "POST", "PUT", "DELETE",
                                                               "PATCH")),
            "endpoint": rule.endpoint,
            "usesAuthorityRouter": _calls_authority(view),
            "file": os.path.basename(source_file.co_filename) if source_file else "",
        })
    report_routes = [r for r in routes
                     if r["rule"] in (f"{BASE}/api/report", f"{BASE}/api/export-pdf")]
    return {
        "routes": sorted(routes, key=lambda r: r["rule"]),
        "reportRoutes": report_routes,
        "reportRoutesUsingRouter": [r["rule"] for r in report_routes if r["usesAuthorityRouter"]],
        "reportRoutesNotUsingRouter": [r["rule"] for r in report_routes
                                       if not r["usesAuthorityRouter"]],
        # The flag may be *named* anywhere; what matters is that only authority.py reads it to make a
        # routing decision. api.py aliases the two names for compatibility and does not re-derive it.
        "flagReferences": flag_readers,
        "flagReadingModules": sorted({row["file"] for row in flag_readers}),
        "routingDecisionOwner": "fate_reader/authority.py:active_pipeline",
    }


def _calls_authority(view) -> bool:
    """Whether a view's own bytecode reaches :mod:`fate_reader.authority`."""
    names = set(getattr(view, "__code__", None).co_names) if getattr(view, "__code__", None) else set()
    return "authority" in names or "build_authoritative_report" in names


def router_design() -> dict:
    """§2 — the one router, described from the code rather than from intent."""
    source_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "fate_reader", "authority.py")
    with open(source_path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    functions = [node.name for node in tree.body if isinstance(node, ast.FunctionDef)]
    return {
        "module": "fate_reader/authority.py",
        "entryPoint": "build_authoritative_report",
        "decisionFunction": "active_pipeline",
        "publicFunctions": functions,
        "pipelines": list(authority.PIPELINES),
        "failClosed": "AuthorityError" in [n.name for n in tree.body
                                           if isinstance(n, ast.ClassDef)],
        "oldPipelineIsPassedIn": True,
        "cacheToken": {"OLD_REPORT": "", "NEW_FRAMEWORK_V1": authority.PIPELINE_NEW},
    }


# --------------------------------------------------------------------------------------------
# 4-9. Serving the same request under both flag states
# --------------------------------------------------------------------------------------------

def serve(code: str, label: str, fixture: tuple, view_year: int, on: bool) -> dict:
    """One chart, one flag state, through the real app."""
    _set_flag(on)
    chart = _chart(fixture, view_year)
    client = _client()

    cfg = client.get(f"{BASE}/config").get_json()["reportComposition"]
    report = client.post(f"{BASE}/api/report", json={"chart": chart, "lang": "vi"})
    body = report.get_json() or {}

    pdf_body = _pdf_body(chart)
    pdf_res = client.post(f"{BASE}/api/export-pdf", json=pdf_body)

    served = {
        "code": code,
        "label": label,
        "fixture": list(fixture),
        "viewYear": view_year,
        "flagOn": on,
        "config": {
            "newFrameworkAuthoritative": cfg["newFrameworkAuthoritative"],
            "activePipeline": cfg["activePipeline"],
            "version": cfg["version"],
        },
        "report": {
            "status": report.status_code,
            "framework": body.get("framework"),
            "sectionCount": len(body.get("sections") or []),
            "sectionIds": [s.get("id") for s in body.get("sections") or []],
            "semanticSnapshotId": body.get("semanticSnapshotId"),
            "provenanceHash": body.get("provenanceHash"),
            "reportBuildId": body.get("reportBuildId"),
            "compositionVersion": body.get("compositionVersion"),
            "linesHash": _digest([s.get("lines") for s in body.get("sections") or []]),
        },
        "pdf": {
            "status": pdf_res.status_code,
            "framework": pdf_res.headers.get("X-Fate-Reader-Framework"),
            "bytes": len(pdf_res.data),
            "sha256": hashlib.sha256(pdf_res.data).hexdigest(),
            "fingerprint": _pdf_fingerprint(pdf_res.data),
        },
        "cacheKey": cache._key("aspects", "vi", "", chart),  # noqa: SLF001 — the identity under test
    }
    served["pdf"]["carriesClientSentinel"] = _pdf_carries_sentinel(pdf_body, on)
    return served


def _pdf_carries_sentinel(pdf_body: dict, on: bool) -> bool:
    """Whether the rows the client posted survived into the document the renderer was given.

    Asked of the router rather than of the PDF bytes: fpdf2 subsets the font and compresses the page
    stream, so the rendered glyph run is not the source string and grepping the file proves nothing.
    """
    _set_flag(on)
    document = authority.build_authoritative_report(
        pdf_body.get("chartData"),
        old_document=lambda: pdf_body,
    )
    if document.get("framework") == authority.PIPELINE_NEW:
        titles = [s.get("title") for s in document.get("sections") or []]
    else:
        titles = [s.get("title") for s in document.get("sections") or []]
    return SENTINEL in titles


def smoke_matrix() -> dict:
    """§14 — seven charts, both flag states, both served paths."""
    rows = []
    for code, label, fixture, view_year in SMOKE:
        off = serve(code, label, fixture, view_year, on=False)
        on = serve(code, label, fixture, view_year, on=True)
        rows.append({
            "code": code, "label": label, "fixture": list(fixture), "viewYear": view_year,
            "off": off, "on": on,
            "switched": (off["report"]["framework"] == authority.PIPELINE_OLD
                         and on["report"]["framework"] == authority.PIPELINE_NEW),
            "pdfSwitched": (off["pdf"]["framework"] == authority.PIPELINE_OLD
                            and on["pdf"]["framework"] == authority.PIPELINE_NEW),
            "buildErrors": [r["report"]["status"] for r in (off, on) if r["report"]["status"] != 200],
            "pdfErrors": [r["pdf"]["status"] for r in (off, on) if r["pdf"]["status"] != 200],
        })
    _set_flag(False)
    return {
        "charts": len(rows),
        "rows": rows,
        "allSwitched": all(r["switched"] for r in rows),
        "allPdfSwitched": all(r["pdfSwitched"] for r in rows),
        "buildErrors": sum(len(r["buildErrors"]) for r in rows),
        "pdfErrors": sum(len(r["pdfErrors"]) for r in rows),
    }


def flag_off_equivalence(matrix: dict) -> dict:
    """§5 — with the flag off, the served document is the old code path, unchanged.

    Proven by building the old document with the *same* helpers the route used before this wiring
    existed and rendering it, then comparing the PDF byte-for-byte with what the route served.
    """
    rows = []
    for row in matrix["rows"]:
        _set_flag(False)
        chart = _chart(tuple(row["fixture"]), row["viewYear"])
        body = _pdf_body(chart)
        with flask_app.app.test_request_context():
            legacy = api._with_basis(api._document_gate(dict(body)), "vi")  # noqa: SLF001
        from fate_reader import pdf as pdf_mod

        legacy_bytes = pdf_mod.build(legacy)
        served = row["off"]["pdf"]
        rows.append({
            "code": row["code"],
            "legacyFingerprint": _pdf_fingerprint(legacy_bytes),
            "servedFingerprint": served["fingerprint"],
            "legacyBytes": len(legacy_bytes),
            "servedBytes": served["bytes"],
            "identical": _pdf_fingerprint(legacy_bytes) == served["fingerprint"],
            "servedFramework": served["framework"],
            "clientRowsPreserved": row["off"]["pdf"]["carriesClientSentinel"],
        })
    return {
        "method": ("old document built with the pre-wiring helpers, rendered, and compared over "
                   "every byte except the render timestamp — see _PDF_CLOCK"),
        "rows": rows,
        "allIdentical": all(r["identical"] for r in rows),
        "allOld": all(r["servedFramework"] == authority.PIPELINE_OLD for r in rows),
        "clientRowsPreservedEverywhere": all(r["clientRowsPreserved"] for r in rows),
    }


def flag_on_equivalence(matrix: dict, frozen: dict) -> dict:
    """§8 — the served NEW output is the audited frozen NEW build, not a different report."""
    rows = []
    for row in matrix["rows"]:
        served = row["on"]["report"]
        pinned = frozen["charts"][row["code"]]
        rows.append({
            "code": row["code"],
            "semanticSnapshotIdIdentical": served["semanticSnapshotId"] == pinned["semanticSnapshotId"],
            "provenanceHashIdentical": served["provenanceHash"] == pinned["provenanceHash"],
            "reportBuildIdIdentical": served["reportBuildId"] == pinned["reportBuildId"],
            "sectionSetIdentical": served["sectionIds"] == pinned["sectionIds"],
            "sectionCount": served["sectionCount"],
            "topicCount": len(pinned["topicIds"]),
            "hasDecade": cr.SECTION_DECADE in (served["sectionIds"] or []),
            "hasAnnual": cr.SECTION_ANNUAL in (served["sectionIds"] or []),
        })
    return {
        "rows": rows,
        "allIdentical": all(r["semanticSnapshotIdIdentical"] and r["provenanceHashIdentical"]
                            and r["reportBuildIdIdentical"] and r["sectionSetIdentical"]
                            for r in rows),
        "allEightSections": all(r["sectionCount"] == 8 for r in rows),
        "allTenTopics": all(r["topicCount"] == 10 for r in rows),
        "allHaveDecadeAndAnnual": all(r["hasDecade"] and r["hasAnnual"] for r in rows),
    }


def html_pdf_consistency(matrix: dict) -> dict:
    """§3/§6 — the page's report payload and the PDF never disagree about the pipeline."""
    rows = []
    for row in matrix["rows"]:
        for state in ("off", "on"):
            served = row[state]
            rows.append({
                "code": row["code"], "flagOn": state == "on",
                "configPipeline": served["config"]["activePipeline"],
                "reportFramework": served["report"]["framework"],
                "pdfFramework": served["pdf"]["framework"],
                "agree": (served["config"]["activePipeline"] == served["report"]["framework"]
                          == served["pdf"]["framework"]),
            })
    return {"rows": rows, "allAgree": all(r["agree"] for r in rows)}


def cache_audit(matrix: dict) -> dict:
    """§12 — a report cached under one pipeline is unreachable under the other."""
    rows = []
    for row in matrix["rows"]:
        off_key, on_key = row["off"]["cacheKey"], row["on"]["cacheKey"]
        rows.append({"code": row["code"], "offKey": off_key, "onKey": on_key,
                     "distinct": off_key != on_key})
    # And the old key must be exactly what it was before the wiring, so shipping this does not flush
    # every reading already cached in production.
    _set_flag(False)
    chart = _chart(SMOKE[0][2], SMOKE[0][3])
    legacy = _legacy_cache_key("aspects", "vi", "", chart)
    return {
        "rows": rows,
        "allDistinct": all(r["distinct"] for r in rows),
        "oldKeyUnchanged": legacy == rows[0]["offKey"],
        "legacyKey": legacy,
        "note": ("OLD carries the empty pipeline token on purpose: both directions are separated "
                 "because NEW writes under a key OLD cannot form, and no cached reading is orphaned "
                 "merely by shipping the wiring."),
    }


def _legacy_cache_key(kind: str, lang: str, index, chart: dict) -> str:
    """The pre-wiring key formula, reproduced here so 'unchanged' is measured, not asserted."""
    from fate_reader import llm

    brief = llm._chart_brief(chart)  # noqa: SLF001
    version = cache._KIND_VERSION.get(kind, 1)  # noqa: SLF001
    try:
        build = sn.report_build_id(chart)
    except Exception:  # noqa: BLE001
        build = ""
    raw = f"{kind}.v{version}\x1f{llm._norm_lang(lang)}\x1f{index}\x1f{build}\x1f{brief}"  # noqa: SLF001
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def rollback_test() -> dict:
    """§11 — 0 → 1 → 0, in one process, with no code change in between."""
    code, label, fixture, view_year = SMOKE[0]
    steps = []
    for on in (False, True, False):
        served = serve(code, label, fixture, view_year, on=on)
        steps.append({
            "flag": "1" if on else "unset",
            "configPipeline": served["config"]["activePipeline"],
            "reportFramework": served["report"]["framework"],
            "pdfFramework": served["pdf"]["framework"],
        })
    _set_flag(False)
    expected = [authority.PIPELINE_OLD, authority.PIPELINE_NEW, authority.PIPELINE_OLD]
    return {
        "steps": steps,
        "sequence": [s["reportFramework"] for s in steps],
        "expected": expected,
        "rollbackWorks": [s["reportFramework"] for s in steps] == expected
                         and [s["pdfFramework"] for s in steps] == expected,
        "codeRevertRequired": False,
    }


def semantic_diff(matrix: dict, frozen: dict) -> dict:
    """§13 — routing state is not astrology. The flag must not move the semantic identity."""
    rows = []
    for row in matrix["rows"]:
        pinned = frozen["charts"][row["code"]]
        on = row["on"]["report"]
        rows.append({
            "code": row["code"],
            "frozenSemanticSnapshotId": pinned["semanticSnapshotId"],
            "servedSemanticSnapshotId": on["semanticSnapshotId"],
            "frozenProvenanceHash": pinned["provenanceHash"],
            "servedProvenanceHash": on["provenanceHash"],
            "drift": not (on["semanticSnapshotId"] == pinned["semanticSnapshotId"]
                          and on["provenanceHash"] == pinned["provenanceHash"]),
        })
    return {"rows": rows, "semanticDrift": any(r["drift"] for r in rows),
            "flagInsideSemanticSnapshotId": False}


# --------------------------------------------------------------------------------------------
# 15. Mutations
# --------------------------------------------------------------------------------------------

def mutations(matrix: dict, off_eq: dict, consistency: dict, cache_state: dict) -> dict:
    """§15 — each mutation is a way the wiring could be fake. Killed means the evidence refutes it."""
    row = matrix["rows"][0]
    results = [
        {
            "id": "M1",
            "claim": "the flag changes /config but not the report route",
            "killed": (row["off"]["report"]["framework"] != row["on"]["report"]["framework"]
                       and row["off"]["report"]["linesHash"] != row["on"]["report"]["linesHash"]),
            "evidence": {"off": row["off"]["report"]["framework"],
                         "on": row["on"]["report"]["framework"],
                         "offLines": row["off"]["report"]["linesHash"],
                         "onLines": row["on"]["report"]["linesHash"]},
        },
        {
            "id": "M2",
            "claim": "the page switches but the PDF stays OLD",
            "killed": all(r["agree"] for r in consistency["rows"]) and matrix["allPdfSwitched"],
            "evidence": {"pdfFrameworks": [(r["code"], r["off"]["pdf"]["framework"],
                                            r["on"]["pdf"]["framework"]) for r in matrix["rows"]]},
        },
        {
            "id": "M3",
            "claim": "the PDF switches but the served report stays OLD",
            "killed": matrix["allSwitched"] and matrix["allPdfSwitched"],
            "evidence": {"reportFrameworks": [(r["code"], r["off"]["report"]["framework"],
                                               r["on"]["report"]["framework"])
                                              for r in matrix["rows"]]},
        },
        {
            "id": "M4",
            "claim": "the client chooses the pipeline",
            # Under NEW the sentinel rows the client posted are gone from the served document; under
            # OLD they are preserved, which is what makes flag-off byte equality possible.
            "killed": (not row["on"]["pdf"]["carriesClientSentinel"]
                       and row["off"]["pdf"]["carriesClientSentinel"]),
            "evidence": {"sentinel": SENTINEL,
                         "survivesUnderOld": row["off"]["pdf"]["carriesClientSentinel"],
                         "survivesUnderNew": row["on"]["pdf"]["carriesClientSentinel"]},
        },
        {
            "id": "M5",
            "claim": "a NEW build failure silently falls back to OLD",
            "killed": _mutation_fail_closed(),
            "evidence": _mutation_fail_closed(detail=True),
        },
        {
            "id": "M6",
            "claim": "an OLD cache entry is served after switching ON",
            "killed": cache_state["allDistinct"],
            "evidence": {"keys": [(r["code"], r["offKey"][:12], r["onKey"][:12])
                                  for r in cache_state["rows"]]},
        },
        {
            "id": "M7",
            "claim": "a NEW cache entry is served after rolling back OFF",
            "killed": cache_state["allDistinct"] and cache_state["oldKeyUnchanged"],
            "evidence": {"oldKeyUnchanged": cache_state["oldKeyUnchanged"]},
        },
        {
            "id": "M8",
            "claim": "semantic_snapshot_id changes merely because the flag changed",
            "killed": not _snapshot_moves_with_flag(),
            "evidence": _snapshot_ids_both_ways(),
        },
    ]
    return {"mutations": results,
            "killed": sum(1 for m in results if m["killed"]),
            "total": len(results),
            "allKilled": all(m["killed"] for m in results),
            "flagOffEquivalenceHolds": off_eq["allIdentical"]}


def _mutation_fail_closed(detail: bool = False):
    """With the flag ON and a chart the composer cannot build, the router must raise, not fall back."""
    _set_flag(True)
    broken = {"palaces": "not a chart"}
    raised = False
    served_old = False
    try:
        authority.build_authoritative_report(broken, old_document=lambda: {"sections": ["OLD"]})
    except authority.AuthorityError:
        raised = True
    else:
        served_old = True
    client = _client()
    res = client.post(f"{BASE}/api/report", json={"chart": broken, "lang": "vi"})
    _set_flag(False)
    if detail:
        return {"raisedAuthorityError": raised, "returnedOldDocument": served_old,
                "routeStatus": res.status_code,
                "routeFramework": (res.get_json() or {}).get("framework")}
    return raised and not served_old and res.status_code in (400, 502)


def _snapshot_ids_both_ways() -> dict:
    code, label, fixture, view_year = SMOKE[0]
    _set_flag(False)
    chart = _chart(fixture, view_year)
    off_id = sn.build(chart).semantic_snapshot_id
    _set_flag(True)
    on_id = sn.build(chart).semantic_snapshot_id
    _set_flag(False)
    return {"flagOff": off_id, "flagOn": on_id, "identical": off_id == on_id}


def _snapshot_moves_with_flag() -> bool:
    ids = _snapshot_ids_both_ways()
    return not ids["identical"]


# --------------------------------------------------------------------------------------------
# Verdict and package
# --------------------------------------------------------------------------------------------

def verdict(matrix, off_eq, on_eq, consistency, cache_state, rollback, sem, mut,
            inventory) -> dict:
    complete = all((
        len(inventory["reportRoutesNotUsingRouter"]) == 0,
        matrix["allSwitched"], matrix["allPdfSwitched"],
        matrix["buildErrors"] == 0, matrix["pdfErrors"] == 0,
        off_eq["allIdentical"], off_eq["allOld"],
        on_eq["allIdentical"], on_eq["allEightSections"], on_eq["allTenTopics"],
        on_eq["allHaveDecadeAndAnnual"],
        consistency["allAgree"],
        cache_state["allDistinct"],
        rollback["rollbackWorks"],
        not sem["semanticDrift"],
        mut["allKilled"],
    ))
    return {
        "verdict": "ROUTE_AUTHORITY_WIRING_COMPLETE" if complete
                   else "ROUTE_AUTHORITY_WIRING_BLOCKED",
        "productionFlagState": "OFF (unset)",
        "flagOffPipeline": authority.PIPELINE_OLD,
        "flagOnPipeline": authority.PIPELINE_NEW,
        "servedRouteUsesFlag": matrix["allSwitched"],
        "pdfRouteUsesFlag": matrix["allPdfSwitched"],
        "cacheSafe": cache_state["allDistinct"],
        "semanticDrift": sem["semanticDrift"],
        "smokeFailures": matrix["buildErrors"] + matrix["pdfErrors"],
        "testStatus": "PASS" if complete else "FAIL",
        "mutationsKilled": f"{mut['killed']}/{mut['total']}",
        "recommendedNextAction": (
            "Rerun the existing CONTROLLED NEW FRAMEWORK CUTOVER prompt unchanged."
            if complete else "Fix the failing checks above before any cutover."
        ),
    }


def _write(outdir: str, name: str, payload) -> str:
    path = os.path.join(outdir, name)
    if name.endswith(".json"):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
    else:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(payload)
    return path


def _test_results_md(matrix, off_eq, on_eq, consistency, cache_state, rollback, sem, mut) -> str:
    lines = ["# Fate Reader — route authority wiring: test results", ""]
    lines += [f"- charts: **{matrix['charts']}**, both flag states each",
              f"- report build errors: **{matrix['buildErrors']}**",
              f"- PDF errors: **{matrix['pdfErrors']}**",
              f"- flag-off PDF byte-identical to the pre-wiring path: "
              f"**{off_eq['allIdentical']}**",
              f"- flag-on output equals the frozen NEW build: **{on_eq['allIdentical']}**",
              f"- config / report / PDF agree on the pipeline: **{consistency['allAgree']}**",
              f"- cache keys distinct across pipelines: **{cache_state['allDistinct']}**",
              f"- old cache key unchanged by the wiring: **{cache_state['oldKeyUnchanged']}**",
              f"- rollback 0 → 1 → 0: **{rollback['rollbackWorks']}** "
              f"({' → '.join(rollback['sequence'])})",
              f"- semantic drift: **{sem['semanticDrift']}**",
              f"- mutations killed: **{mut['killed']}/{mut['total']}**", ""]
    lines += ["## Smoke matrix", "",
              "| chart | case | flag OFF report | flag ON report | flag OFF PDF | flag ON PDF |",
              "| --- | --- | --- | --- | --- | --- |"]
    for row in matrix["rows"]:
        lines.append(f"| {row['code']} | {row['label']} | {row['off']['report']['framework']} | "
                     f"{row['on']['report']['framework']} | {row['off']['pdf']['framework']} | "
                     f"{row['on']['pdf']['framework']} |")
    lines += ["", "## Mutations", "", "| id | claim | killed |", "| --- | --- | --- |"]
    for m in mut["mutations"]:
        lines.append(f"| {m['id']} | {m['claim']} | {'yes' if m['killed'] else '**NO**'} |")
    return "\n".join(lines) + "\n"


def _summary_md(v, inventory, matrix, off_eq, on_eq) -> str:
    return "\n".join([
        "# Fate Reader — NEW framework route authority wiring", "",
        f"**Verdict: {v['verdict']}** · production flag **{v['productionFlagState']}**", "",
        "## What changed", "",
        "`FATE_READER_NEW_FRAMEWORK` used to change one thing: the `newFrameworkAuthoritative`",
        "field of `/fate_reader/config`. `composition.build_report` had no production caller, so the",
        "served reading was identical with the flag on and off — the flag described an intention",
        "rather than selecting a pipeline, and a cutover taken on it could not have been verified.",
        "",
        "- **`webapp/fate_reader/authority.py`** is new and owns the single routing decision",
        "  (`active_pipeline`) and the single entry point (`build_authoritative_report`).",
        "- **`POST /fate_reader/api/report`** is new: the server-owned answer to *which report is",
        "  authoritative*, carrying the composed Sections 1–8 under `NEW_FRAMEWORK_V1`.",
        "- **`POST /fate_reader/api/export-pdf`** now routes through the same router and, under NEW,",
        "  recomposes the document from the chart instead of rendering the rows the browser posted.",
        "  It answers with an `X-Fate-Reader-Framework` header so the pipeline of a served file is",
        "  observable without opening it.",
        "- **The cache** folds the active pipeline into its key, so no report can cross the boundary.",
        "- **The page** reads `reportComposition.activePipeline` and renders what it is told; it does",
        "  not compute the routing decision.",
        "",
        "## Evidence", "",
        f"- report routes using the router: {', '.join(inventory['reportRoutesUsingRouter'])}",
        f"- report routes not using it: {inventory['reportRoutesNotUsingRouter'] or 'none'}",
        f"- smoke matrix: {matrix['charts']} charts × 2 flag states, "
        f"{matrix['buildErrors']} build errors, {matrix['pdfErrors']} PDF errors",
        f"- flag OFF is byte-identical to the pre-wiring path: {off_eq['allIdentical']}",
        f"- flag ON equals the frozen NEW build: {on_eq['allIdentical']}",
        "",
        "## Final state", "",
        "The switch is wired and **off**. Production behaviour is unchanged: `FATE_READER_NEW_FRAMEWORK`",
        "is unset on the App Service, so every reader is served `OLD_REPORT`. No cutover was performed",
        "in this task.", "",
        f"**Recommended next action:** {v['recommendedNextAction']}", "",
    ]) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outdir", default=os.path.join("tools", "out", "route_authority"))
    args = parser.parse_args()
    outdir = os.path.abspath(args.outdir)
    os.makedirs(outdir, exist_ok=True)

    _set_flag(False)
    print("freezing the current NEW framework build…")
    frozen = freeze()
    print("auditing routes…")
    inventory = route_inventory()
    design = router_design()
    print("serving the smoke matrix under both flag states…")
    matrix = smoke_matrix()
    print("checking flag-off equivalence…")
    off_eq = flag_off_equivalence(matrix)
    on_eq = flag_on_equivalence(matrix, frozen)
    consistency = html_pdf_consistency(matrix)
    cache_state = cache_audit(matrix)
    rollback = rollback_test()
    sem = semantic_diff(matrix, frozen)
    mut = mutations(matrix, off_eq, consistency, cache_state)
    v = verdict(matrix, off_eq, on_eq, consistency, cache_state, rollback, sem, mut, inventory)

    _write(outdir, "route_inventory.json", inventory)
    _write(outdir, "authority_router_design.json", design)
    _write(outdir, "flag_off_equivalence.json", off_eq)
    _write(outdir, "flag_on_new_framework_equivalence.json", on_eq)
    _write(outdir, "html_pdf_authority_consistency.json", consistency)
    _write(outdir, "cache_authority_audit.json", cache_state)
    _write(outdir, "rollback_test.json", rollback)
    _write(outdir, "smoke_matrix_off_on.json", matrix)
    _write(outdir, "routing_mutation_results.json", mut)
    _write(outdir, "semantic_diff.json", sem)
    _write(outdir, "frozen_new_framework.json", frozen)
    _write(outdir, "test_results.md",
           _test_results_md(matrix, off_eq, on_eq, consistency, cache_state, rollback, sem, mut))
    _write(outdir, "route_wiring_verdict.json", v)
    _write(outdir, "route_wiring_summary.md", _summary_md(v, inventory, matrix, off_eq, on_eq))

    _set_flag(False)
    print()
    print(f"  verdict            : {v['verdict']}")
    print(f"  served route uses  : {v['servedRouteUsesFlag']}")
    print(f"  pdf route uses     : {v['pdfRouteUsesFlag']}")
    print(f"  cache safe         : {v['cacheSafe']}")
    print(f"  semantic drift     : {v['semanticDrift']}")
    print(f"  smoke failures     : {v['smokeFailures']}")
    print(f"  mutations killed   : {v['mutationsKilled']}")
    print(f"  production flag    : {v['productionFlagState']}")
    print(f"  package            : {outdir}")
    return 0 if v["verdict"] == "ROUTE_AUTHORITY_WIRING_COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
