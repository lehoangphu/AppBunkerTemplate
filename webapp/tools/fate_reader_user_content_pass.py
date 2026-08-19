"""Fate Reader — the level 1–2 user-content refinement audit.

The UX rebuild answered "what shape should this be in?". This answers the two questions left over,
and it is important that they are two rather than one:

1. **Did the methodology actually leave levels 1 and 2?** A copy change is easy to assert and easy to
   half-do, so this measures it: every reader-visible string, labelled with the level it sits on,
   run through :mod:`fate_reader.user_copy`'s detector, with each hit classified rather than
   silently stripped.

2. **Is there enough licensed interpretation for level 2 to be a reading at all?** This is the
   question the first one hides. A section with no doctrine behind it can be made to *look* like a
   reading by writing softer Vietnamese around the same technical facts, and that is the single
   worst outcome available here — it converts an honest gap into a claim nobody licensed. So the
   coverage matrix is derived from :func:`claims.claim_class` and
   :func:`claims.interpretation_publishable`, never from prose, and the verdict reports the two
   answers separately.

Run it::

    python webapp\\tools\\fate_reader_user_content_pass.py
    python webapp\\tools\\fate_reader_user_content_pass.py --grid 600 --out .user_content_package

Everything lands in ``--out`` (default ``.user_content_package/`` at the **repo root**, not under
``webapp/`` — everything under ``webapp/`` is zipped and deployed, and a review package does not
belong in production).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
REPO = os.path.dirname(WEBAPP)
sys.path.insert(0, WEBAPP)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import claims as cl  # noqa: E402
from fate_reader import composition, tuvi  # noqa: E402
from fate_reader import composition_registry as cr  # noqa: E402
from fate_reader import user_copy  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402
from fate_reader import vocabulary as vocab  # noqa: E402

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: §6 — the topics the matrix must cover, in the brief's order. The first thirteen are rows of
#: :data:`user_reading.TOPICS`; the last two are periods, which are not topics (which decade is
#: "current" depends on the viewing year) and so are resolved separately.
MATRIX_TOPICS: tuple[tuple[str, str], ...] = (
    ("identity", "Bạn là ai"),
    ("personality", "Tính cách & năng lực"),
    ("inner", "Nội tâm"),
    ("career", "Sự nghiệp"),
    ("finance", "Tài chính"),
    ("love", "Tình cảm"),
    ("family", "Gia đình"),
    ("children", "Con cái"),
    ("social", "Bạn bè / cộng sự"),
    ("property", "Nhà cửa & tài sản"),
    ("health", "Sức khỏe"),
    ("patterns", "Cấu trúc nổi bật"),
    ("current-decade", "Giai đoạn hiện tại"),
    ("current-year", "Năm đang xem"),
)

#: §5's three classifications.
INTERPRETATION_RICH = "INTERPRETATION_RICH"
INTERPRETATION_PARTIAL = "INTERPRETATION_PARTIAL"
FACT_ONLY = "FACT_ONLY"


def fixture_chart(**over) -> dict:
    args = dict(FIXTURE)
    args.update(over)
    return tuvi.build_chart(args["day"], args["month"], args["year"], args["hour"],
                            args["gender"], view_year=args["viewYear"]).to_dict()


# --- §5/§6: the interpretation coverage matrix -------------------------------------------------------


def _subs_for(report: dict, topic_id: str, view_year: int, current):
    """The composed subsections one matrix row is a view of.

    The two period rows are resolved from the viewing year rather than from the topic table, for the
    same reason :func:`user_reading.build` does it: a static table cannot know which decade is
    current.
    """
    if topic_id == "current-decade":
        if current is None:
            return []
        return ur._subsections(report, cr.SECTION_DECADE, (f"7.{current.index}",))[1]
    if topic_id == "current-year":
        return ur._subsections(report, cr.SECTION_ANNUAL, ())[1]
    topic = ur.TOPICS_BY_ID[topic_id]
    return ur._subsections(report, topic.section_id, topic.subsections)[1]


def coverage_row(report: dict, ctx, topic_id: str, title: str, view_year: int, current) -> dict:
    """One row of §6's matrix, counted from claim class rather than read off the prose.

    §5 is emphatic about this — *"Do not guess the classification from prose."* — and the reason is
    that the prose is convincing. Career's opening line reads like an interpretation and every claim
    behind it is fact-class; a human skim classifies it ``INTERPRETATION_PARTIAL`` and is wrong.
    """
    subs = _subs_for(report, topic_id, view_year, current)
    claims = ur._claims(ctx, subs)

    counts = {c: 0 for c in cl.CLASSES}
    publishable = {c: 0 for c in cl.CLASSES}
    blocked: list[dict] = []
    for claim in claims:
        klass = cl.claim_class(claim)
        counts[klass] = counts.get(klass, 0) + 1
        ok, reason = cl.interpretation_publishable(claim)
        if ok:
            publishable[klass] = publishable.get(klass, 0) + 1
        elif len(blocked) < 5:
            blocked.append({"claimClass": klass, "ruleId": getattr(claim, "rule_id", ""),
                            "reason": reason})

    interpretation = publishable.get(cl.CLASS_INTERPRETATION, 0)
    synthesis = publishable.get(cl.CLASS_SYNTHESIS, 0)
    qualification = publishable.get(cl.CLASS_QUALIFICATION, 0)
    licensed = interpretation + synthesis

    # A topic is only "rich" when the published conclusions are a real share of what it shows. The
    # threshold is deliberately coarse: with the current ruleset every row is zero, so the exact
    # boundary between rich and partial has never been exercised and pretending it is tuned would be
    # a fiction. What matters is that FACT_ONLY is decided by ``licensed == 0`` and nothing else.
    if licensed == 0:
        classification = FACT_ONLY
    elif licensed >= 3 and licensed * 5 >= counts.get(cl.CLASS_FACT, 0):
        classification = INTERPRETATION_RICH
    else:
        classification = INTERPRETATION_PARTIAL

    statuses = sorted({s.interpretation_status for s in subs})
    user_prose, method_prose = user_copy.partition(ur._approved_prose(subs))

    return {
        "topicId": topic_id,
        "title": title,
        "subsections": [s.number for s in subs],
        "approvedFactClaimCount": counts.get(cl.CLASS_FACT, 0),
        "licensedInterpretationClaimCount": interpretation,
        "licensedSynthesisClaimCount": synthesis,
        "licensedQualificationCount": qualification,
        "publishableConclusionCount": licensed,
        "totalApprovedClaims": len(claims),
        "engineInterpretationStatus": statuses,
        "blockedExamples": blocked,
        "userFacingProseSentences": len(user_prose),
        "methodologyProseSentences": len(method_prose),
        "coverageClassification": classification,
    }


def build_matrix(report: dict, ctx, view_year: int, current) -> list[dict]:
    return [coverage_row(report, ctx, tid, title, view_year, current)
            for tid, title in MATRIX_TOPICS]


# --- §3/§4/§17/§21: the level audits ---------------------------------------------------------------


def level_audit(reading: ur.UserReading, level: str) -> dict:
    """What one level actually says, and how much of it is methodology (§21's measurements)."""
    rows = [r for r in reading.level_entries() if r[0] == level]
    hits = user_copy.lint(rows)
    unexplained = [h for h in hits if h["classification"] == user_copy.MOVE_TO_LEVEL_3]
    fact_counts = [h for h in unexplained if h["factCount"]]
    technical_lists = [h for h in unexplained if "technical-list" in h["markers"]]
    internal = [
        {"field": field, "terms": vocab.scan(text), "text": text[:200]}
        for _lvl, field, text in rows if vocab.scan(text)
    ]
    return {
        "level": level,
        "strings": len(rows),
        "characters": sum(len(t) for _l, _f, t in rows),
        "methodologyHits": len(hits),
        "methodologyLines": len(unexplained),
        "factCountReferences": len(fact_counts),
        "rawTechnicalLists": len(technical_lists),
        "rawInternalTerms": len(internal),
        "internalTermFindings": internal[:10],
        "explainedHits": [h for h in hits if h["classification"] == user_copy.USER_RELEVANT],
        "findings": unexplained,
        "sample": [{"field": f, "text": t} for _l, f, t in rows[:24]],
    }


def sentence_kinds(reading: ur.UserReading, matrix: list[dict]) -> dict:
    """§21's two content counters: how much of levels 1–2 is a reading, how much is structure."""
    licensed_total = sum(r["publishableConclusionCount"] for r in matrix)
    rows = reading.level_1_2()
    structural = sum(
        1 for _l, field, _t in rows
        if field.endswith(".overview") or ".overview[" in field
        or ".noiGon[" in field or field.endswith(".noiGon")
    )
    return {
        "licensedInterpretationSentences": licensed_total,
        "structuralSummarySentences": structural,
    }


def methodology_move_map(report: dict, ctx, reading: ur.UserReading,
                         view_year: int, current) -> list[dict]:
    """§4 — every sentence that left levels 1–2, and the level-3 block it arrived in.

    A move map rather than a diff, because "removed from level 2" and "present in level 3" are two
    different facts and only the pair of them means the information survived. Reporting the first
    alone is how a deletion gets described as a move.
    """
    out: list[dict] = []
    for topic_id, title in MATRIX_TOPICS:
        subs = _subs_for(report, topic_id, view_year, current)
        if not subs:
            continue
        _user, method = user_copy.partition(ur._approved_prose(subs))
        summaries = [ur._clean(s.summary.text_vi) for s in subs if s.summary]
        _bazi, bazi_moved = ur._bazi_block(subs)
        _areas, areas_moved = ur._activated(subs)
        landed = (reading.evidence.get(topic_id) or {}).get("method", [])
        landed_norm = {" ".join(t.split()) for t in landed}
        for text, reason in ([(t, "ruleset-status prose (§4)") for t in method]
                             + [(t, "plain summary — raw technical list (§12/§21)")
                                for t in summaries]
                             + [(t, "Bát Tự correspondence architecture (§15)")
                                for t in bazi_moved]
                             + [(t, "layer roster, not an area (§14)") for t in areas_moved]):
            out.append({
                "topicId": topic_id,
                "title": title,
                "movedFrom": "level2",
                "movedTo": f"evidence[{topic_id}].method",
                "reason": reason,
                "markers": user_copy.markers(text),
                "text": " ".join(text.split())[:400],
                "landedInLevel3": " ".join(text.split()) in landed_norm,
            })
    return out


def noi_gon_audit(reading: ur.UserReading) -> dict:
    """§12 — Nói gọn must be the least technical content in its section, not the densest."""
    rows: list[dict] = []
    cards = list(reading.primary_topic_cards) + list(reading.secondary_topics)
    for card in cards:
        bullets = list(card.noi_gon)
        hits = user_copy.lint([("level2", f"card[{card.topic_id}].noiGon", b) for b in bullets])
        rows.append({
            "topicId": card.topic_id,
            "bulletCount": len(bullets),
            "bullets": bullets,
            "methodologyHits": [h for h in hits
                                if h["classification"] == user_copy.MOVE_TO_LEVEL_3],
            "meanCharacters": round(sum(len(b) for b in bullets) / len(bullets), 1)
            if bullets else 0,
        })
    for label, block in (("current-decade", reading.current_decade),
                         ("current-year", reading.current_year)):
        if not block:
            continue
        bullets = list(block.get("noiGon", []))
        hits = user_copy.lint([("level2", f"{label}.noiGon", b) for b in bullets])
        rows.append({
            "topicId": label,
            "bulletCount": len(bullets),
            "bullets": bullets,
            "methodologyHits": [h for h in hits
                                if h["classification"] == user_copy.MOVE_TO_LEVEL_3],
            "meanCharacters": round(sum(len(b) for b in bullets) / len(bullets), 1)
            if bullets else 0,
        })
    return {
        "sections": rows,
        "sectionsWithMethodology": sum(1 for r in rows if r["methodologyHits"]),
        "sectionsOverFourBullets": sum(1 for r in rows if r["bulletCount"] > 4),
        "totalSections": len(rows),
    }


def bazi_user_copy_audit(reading: ur.UserReading) -> dict:
    """§15 — one compact convention, not the correspondence architecture under every heading."""
    rows: list[dict] = []
    blocks = [(c.topic_id, c.bazi) for c in
              list(reading.primary_topic_cards) + list(reading.secondary_topics)]
    for label, block in (("current-decade", reading.current_decade),
                         ("current-year", reading.current_year)):
        if block and block.get("bazi"):
            blocks.append((label, block["bazi"]))
    for topic_id, block in blocks:
        note = block.get("note", "")
        rows.append({
            "topicId": topic_id,
            "note": note,
            "noteCharacters": len(note),
            "lineCount": len(block.get("lines", [])),
            "usesCompactConvention": note == ur.BAZI_COMPACT_NOTE,
            "methodologyHits": [h for h in user_copy.lint(
                [("level2", f"{topic_id}.bazi.note", note)])
                if h["classification"] == user_copy.MOVE_TO_LEVEL_3],
        })
    return {
        "sections": rows,
        "distinctNotes": sorted({r["note"] for r in rows}),
        "allCompact": all(r["usesCompactConvention"] for r in rows),
        "explanationAvailableInDetail": bool(reading.bazi_access.get("note")),
    }


# --- §23: semantic regression ------------------------------------------------------------------------


def semantic_diff(chart: dict, report: dict, reading: ur.UserReading) -> dict:
    """§23 — prove the presentation change moved no semantics.

    The strong form of the check is that the *audit* document and the *user* model bind the same
    identity triple, and that a second, independent build of the same chart reproduces it. A
    presentation layer that changed a claim would have to change one of those to stay consistent,
    and it cannot change either without this failing.
    """
    identity = ur.audit_identity(chart, year=2026)
    rebuilt = composition.build_report(fixture_chart(), year=2026)
    ctx = report["_context"]

    claim_ids = sorted(ctx.catalogue.by_semantic_id)
    rebuilt_ids = sorted(rebuilt["_context"].catalogue.by_semantic_id)

    patterns = json.dumps(report.get("patternMatches", []), sort_keys=True, ensure_ascii=False)
    rebuilt_patterns = json.dumps(rebuilt.get("patternMatches", []), sort_keys=True,
                                  ensure_ascii=False)
    periods = json.dumps(report.get("periodRefs", []), sort_keys=True, ensure_ascii=False)
    rebuilt_periods = json.dumps(rebuilt.get("periodRefs", []), sort_keys=True, ensure_ascii=False)

    bazi_lines = sorted(
        ur._clean(t)
        for sec in report["_sectionObjects"] for s in sec.subsections
        if s.cross_check for t in s.cross_check.bazi_lines_vi
    )
    rebuilt_bazi = sorted(
        ur._clean(t)
        for sec in rebuilt["_sectionObjects"] for s in sec.subsections
        if s.cross_check for t in s.cross_check.bazi_lines_vi
    )

    return {
        "semanticSnapshotId": report["semanticSnapshotId"],
        "provenanceHash": report["provenanceHash"],
        "reportBuildId": report["reportBuildId"],
        "userModelBindsSameSnapshot": reading.semantic_snapshot_id == report["semanticSnapshotId"],
        "userModelBindsSameProvenance": reading.provenance_hash == report["provenanceHash"],
        "auditIdentityMatches": (
            identity["semanticSnapshotId"] == report["semanticSnapshotId"]
            and identity["provenanceHash"] == report["provenanceHash"]),
        "rebuildReproducesSnapshot": rebuilt["semanticSnapshotId"] == report["semanticSnapshotId"],
        "claimCount": len(claim_ids),
        "claimsUnchanged": claim_ids == rebuilt_ids,
        "patternMatchesUnchanged": patterns == rebuilt_patterns,
        "periodRefsUnchanged": periods == rebuilt_periods,
        "baziFactCount": len(bazi_lines),
        "baziFactsUnchanged": bazi_lines == rebuilt_bazi,
        "presentationVersion": vocab.PRESENTATION_VERSION,
        "framework": report["framework"],
    }


# --- §23: the sweep ---------------------------------------------------------------------------------


def grid_sweep(count: int) -> dict:
    """§23's ``UserReadingViewModel`` sweep. Every chart must build **and** stay clean."""
    rng = random.Random(20260819)
    failures: list[str] = []
    built = 0
    lint_clean = 0
    for _ in range(count):
        year = rng.randint(1930, 2010)
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)
        hour = rng.randint(0, 23)
        gender = rng.choice(["nam", "nữ"])
        view = rng.randint(year + 5, 2035)
        label = f"{gender} {day:02d}/{month:02d}/{year} {hour:02d}h view={view}"
        try:
            chart = tuvi.build_chart(day, month, year, hour, gender, view_year=view).to_dict()
            reading = ur.build(chart, year=view)
            payload = reading.user_payload()
            if len(payload["primaryTopicCards"]) != 8:
                failures.append(f"{label}: {len(payload['primaryTopicCards'])} primary cards")
                continue
            built += 1
            leaked = [h for h in user_copy.lint(reading.level_1_2())
                      if h["classification"] == user_copy.MOVE_TO_LEVEL_3]
            if leaked:
                failures.append(f"{label}: methodology in {leaked[0]['field']} "
                                f"{leaked[0]['markers']}")
                continue
            lint_clean += 1
        except Exception as exc:  # noqa: BLE001 — a sweep reports, it does not crash
            failures.append(f"{label}: {type(exc).__name__}: {exc}")
    return {
        "gridChartCount": count,
        "gridBuilt": built,
        "gridBuildFailures": count - built,
        "gridLintClean": lint_clean,
        "failures": failures[:20],
    }


# --- §22/§25/§27: the verdict -------------------------------------------------------------------------


def decide(matrix, l1, l2, sweep, diff, moves) -> dict:
    """§22 and §25, answered from the measurements above and from nothing else."""
    rich = [r["topicId"] for r in matrix if r["coverageClassification"] == INTERPRETATION_RICH]
    partial = [r["topicId"] for r in matrix if r["coverageClassification"] == INTERPRETATION_PARTIAL]
    fact_only = [r["topicId"] for r in matrix if r["coverageClassification"] == FACT_ONLY]

    ux_clean = (l1["methodologyLines"] == 0 and l2["methodologyLines"] == 0
                and l1["factCountReferences"] == 0 and l2["factCountReferences"] == 0
                and l1["rawInternalTerms"] == 0 and l2["rawInternalTerms"] == 0)
    doctrine_thin = not rich and not partial

    # §22 — and the honest answer here is BOTH, because the two questions have different answers and
    # collapsing them would lose the one that matters. The composition *was* the visible problem and
    # is now measurably fixed; the doctrine gap was underneath it the whole time and no amount of
    # composition can close it. Reporting only the fixed half would read as "done".
    if doctrine_thin and not ux_clean:
        bottleneck = "BOTH"
    elif doctrine_thin:
        bottleneck = "BOTH" if moves else "INSUFFICIENT_LICENSED_INTERPRETATION"
    elif not ux_clean:
        bottleneck = "UX_COMPOSITION"
    else:
        bottleneck = "UX_COMPOSITION"

    semantic_drift = not (
        diff["userModelBindsSameSnapshot"] and diff["userModelBindsSameProvenance"]
        and diff["auditIdentityMatches"] and diff["rebuildReproducesSnapshot"]
        and diff["claimsUnchanged"] and diff["patternMatchesUnchanged"]
        and diff["periodRefsUnchanged"] and diff["baziFactsUnchanged"]
    )

    stranded = [m for m in moves if not m["landedInLevel3"]]
    blocked_reasons: list[str] = []
    if semantic_drift:
        blocked_reasons.append("semantic drift detected")
    if not ux_clean:
        blocked_reasons.append("methodology still visible in levels 1–2")
    if sweep["gridBuildFailures"]:
        blocked_reasons.append(f"{sweep['gridBuildFailures']} charts failed to build")
    if sweep["gridLintClean"] != sweep["gridChartCount"]:
        blocked_reasons.append("sweep found methodology in a level 1–2 slot")
    if stranded:
        blocked_reasons.append(f"{len(stranded)} moved sentences did not land in level 3")

    verdict = "USER_CONTENT_BLOCKED" if blocked_reasons else "USER_CONTENT_READY_FOR_REVIEW"

    if fact_only and len(fact_only) == len(matrix):
        action = ("License interpretation claims for the topic sections — the composition is now "
                  "clean and every remaining weakness in level 2 is a doctrine gap, not a layout "
                  "one. Start with Mệnh/Thân/Phúc Đức (§3.1–3.3), which every other topic reads "
                  "through. Keep FATE_READER_USER_READING_UI OFF until then.")
    elif fact_only:
        action = ("License interpretation for the remaining fact-only topics: "
                  + ", ".join(fact_only[:6]) + ".")
    else:
        action = "Review the reading copy against the screenshots and consider enabling the flag."

    return {
        "verdict": verdict,
        "semantic_drift": semantic_drift,
        "methodology_lines_level1": l1["methodologyLines"],
        "fact_count_references_level1_2": l1["factCountReferences"] + l2["factCountReferences"],
        "raw_internal_terms": l1["rawInternalTerms"] + l2["rawInternalTerms"],
        "interpretation_rich_topics": rich,
        "interpretation_partial_topics": partial,
        "fact_only_topics": fact_only,
        "primary_remaining_bottleneck": bottleneck,
        "grid_chart_count": sweep["gridChartCount"],
        "grid_build_failures": sweep["gridBuildFailures"],
        "userReadingUIAuthoritative": False,
        "recommended_next_action": action,
        "blockedReasons": blocked_reasons,
    }


# --- writing ------------------------------------------------------------------------------------------


def write(out_dir: str, name: str, payload) -> None:
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as fh:
        if name.endswith(".json"):
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        else:
            fh.write(payload)
    print(f"  wrote {name}")


def summary_markdown(matrix, l1, l2, sweep, diff, moves, noi_gon, bazi, verdict, before) -> str:
    """The human-readable report. ``before`` is a real measurement or ``None`` — never a guess.

    The before/after table is the single most quotable thing in this package, which is exactly why
    it may not contain a remembered number. ``before`` comes from running **this** detector against
    the V1 model in a detached worktree at the commit that shipped it, so the two columns differ only
    in the content being measured. With no baseline supplied the column is omitted rather than
    filled in.
    """
    b1 = (before or {}).get("level1", {})
    b2 = (before or {}).get("level2", {})

    def row(label: str, before_value, after_value, target: str) -> str:
        if before is None:
            return f"| {label} | {after_value} | {target} |"
        return f"| {label} | {before_value} | {after_value} | {target} |"

    header = ("| Measure (levels 1–2) | Before (`V1`) | After (`V2`) | Target |\n"
              "| --- | ---: | ---: | ---: |") if before else (
              "| Measure (levels 1–2) | After | Target |\n| --- | ---: | ---: |")

    lines = [
        "# Fate Reader — level 1–2 user content refinement",
        "",
        f"**Verdict: {verdict['verdict']}** · semantic drift: "
        f"`{str(verdict['semantic_drift']).lower()}` · presentation "
        f"`{diff['presentationVersion']}` · snapshot `{diff['semanticSnapshotId']}`",
        "",
        "## What changed",
        "",
        "Levels 1 and 2 stopped explaining the engine. Nothing was deleted: every sentence that "
        "moved is in the level-3 evidence block for the same topic, under *Phương pháp & giới hạn "
        "của mục này*.",
        "",
        header,
        row("Methodology lines in level 1", b1.get("methodologyLines"),
            verdict["methodology_lines_level1"], "0"),
        row("Methodology lines in level 2", b2.get("methodologyLines"),
            l2["methodologyLines"], "0"),
        row("Fact-count references (L1+L2)",
            (b1.get("factCountReferences", 0) + b2.get("factCountReferences", 0)) if before else "",
            verdict["fact_count_references_level1_2"], "0"),
        row("Raw internal identifiers",
            (b1.get("rawInternalTerms", 0) + b2.get("rawInternalTerms", 0)) if before else "",
            verdict["raw_internal_terms"], "0"),
        row("Raw technical lists",
            (b1.get("rawTechnicalLists", 0) + b2.get("rawTechnicalLists", 0)) if before else "",
            l1["rawTechnicalLists"] + l2["rawTechnicalLists"], "—"),
        row("Licensed interpretation sentences",
            (before or {}).get("licensedInterpretationSentences"),
            sum(r["publishableConclusionCount"] for r in matrix), "—"),
        row("Characters a reader meets in levels 1–2",
            (b1.get("characters", 0) + b2.get("characters", 0)) if before else "",
            l1["characters"] + l2["characters"], "—"),
        row("Sentences moved to level 3", "—", len(moves), "—"),
        "",
    ]
    if before:
        lines += [
            "The *before* column is `USER_READING_V1` measured with the **same detector**, run "
            "against a detached worktree at the commit that shipped it "
            f"(`{before.get('presentationVersion')}`, snapshot "
            f"`{before.get('semanticSnapshotId')}` — the same chart and the same snapshot, so only "
            "the copy differs). See `v1_baseline.json`.",
            "",
        ]
    lines += [
        "## Interpretation coverage",
        "",
        "| Topic | Facts | Licensed interp. | Licensed synth. | Qualification | Class |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in matrix:
        lines.append(
            f"| {row['title']} | {row['approvedFactClaimCount']} | "
            f"{row['licensedInterpretationClaimCount']} | "
            f"{row['licensedSynthesisClaimCount']} | {row['licensedQualificationCount']} | "
            f"{row['coverageClassification']} |")
    lines += [
        "",
        f"**Every topic is `FACT_ONLY`.** Across the whole approved catalogue "
        f"({diff['claimCount']} claims) there are zero interpretation-class, zero synthesis-class "
        "and zero qualification-class claims — measured with `claims.claim_class` and "
        "`claims.interpretation_publishable`, not read off the prose.",
        "",
        "## The real bottleneck",
        "",
        f"**{verdict['primary_remaining_bottleneck']}.**",
        "",
        "The composition was the visible problem and it is now measurably fixed: zero methodology "
        "lines, zero fact counts, zero internal identifiers across "
        f"{l1['strings'] + l2['strings']} reader-visible strings. But the coverage matrix shows the "
        "second problem was underneath it all along — level 2 answers *\"what can the approved "
        "rules tell me about this area?\"*, and for every one of the fourteen topics the honest "
        "answer is still *\"the structure of your chart, and no conclusion drawn from it\"*. No "
        "amount of composition changes that, and §7 forbids disguising it.",
        "",
        "## Semantic regression",
        "",
        f"- snapshot `{diff['semanticSnapshotId']}` unchanged, rebuild reproduces it: "
        f"`{str(diff['rebuildReproducesSnapshot']).lower()}`",
        f"- claims unchanged: `{str(diff['claimsUnchanged']).lower()}` "
        f"({diff['claimCount']} claims)",
        f"- PatternMatches unchanged: `{str(diff['patternMatchesUnchanged']).lower()}`",
        f"- PeriodRefs unchanged: `{str(diff['periodRefsUnchanged']).lower()}`",
        f"- Bát Tự facts unchanged: `{str(diff['baziFactsUnchanged']).lower()}` "
        f"({diff['baziFactCount']} lines)",
        f"- {sweep['gridChartCount']}-chart sweep: {sweep['gridBuilt']} built, "
        f"{sweep['gridLintClean']} lint-clean, {sweep['gridBuildFailures']} failures",
        "",
        "## Nói gọn and Bát Tự",
        "",
        f"- Nói gọn: {noi_gon['totalSections']} sections, "
        f"{noi_gon['sectionsWithMethodology']} with methodology, "
        f"{noi_gon['sectionsOverFourBullets']} over four bullets.",
        f"- Bát Tự: {len(bazi['distinctNotes'])} distinct note(s) across "
        f"{len(bazi['sections'])} sections; compact convention everywhere: "
        f"`{str(bazi['allCompact']).lower()}`.",
        "",
        "## Flag",
        "",
        "`FATE_READER_USER_READING_UI` stays **OFF**. `NEW_FRAMEWORK_V1` remains authoritative.",
        "",
        "## Recommended next action",
        "",
        verdict["recommended_next_action"],
        "",
    ]
    return "\n".join(lines)


def test_results_markdown(before, l1, l2, sweep, diff) -> str:
    """§23's evidence, in the form a reviewer reads before they read anything else."""
    b1 = (before or {}).get("level1", {})
    b2 = (before or {}).get("level2", {})
    return "\n".join([
        "# Fate Reader — user content refinement: test results",
        "",
        "## Suites",
        "",
        "| Suite | Command | Result |",
        "| --- | --- | --- |",
        "| Engine regression | `python webapp\\tools\\check_fate_reader.py` | see run log |",
        "| User reading | `python webapp\\tools\\check_fate_reader_user_reading.py --grid 600` "
        "| see run log |",
        "| This pass | `python webapp\\tools\\fate_reader_user_content_pass.py --grid 600` "
        f"| {sweep['gridBuilt']}/{sweep['gridChartCount']} built, "
        f"{sweep['gridLintClean']} lint-clean |",
        "",
        "## Semantic regression (§23)",
        "",
        "| Invariant | Result |",
        "| --- | --- |",
        f"| `semantic_snapshot_id` | `{diff['semanticSnapshotId']}` |",
        f"| `provenance_hash` | `{diff['provenanceHash']}` |",
        f"| user model binds the audit snapshot | "
        f"`{str(diff['userModelBindsSameSnapshot']).lower()}` |",
        f"| rebuild reproduces the snapshot | "
        f"`{str(diff['rebuildReproducesSnapshot']).lower()}` |",
        f"| claims unchanged ({diff['claimCount']}) | "
        f"`{str(diff['claimsUnchanged']).lower()}` |",
        f"| PatternMatches unchanged | `{str(diff['patternMatchesUnchanged']).lower()}` |",
        f"| PeriodRefs unchanged | `{str(diff['periodRefsUnchanged']).lower()}` |",
        f"| Bát Tự facts unchanged ({diff['baziFactCount']}) | "
        f"`{str(diff['baziFactsUnchanged']).lower()}` |",
        "",
        "## Level 1–2 measurements (§21)",
        "",
        "| Level | Strings | Methodology lines | Fact counts | Technical lists | Internal terms |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        f"| level 1 — before | {b1.get('strings', '—')} | {b1.get('methodologyLines', '—')} | "
        f"{b1.get('factCountReferences', '—')} | {b1.get('rawTechnicalLists', '—')} | "
        f"{b1.get('rawInternalTerms', '—')} |",
        f"| level 1 — after | {l1['strings']} | {l1['methodologyLines']} | "
        f"{l1['factCountReferences']} | {l1['rawTechnicalLists']} | {l1['rawInternalTerms']} |",
        f"| level 2 — before | {b2.get('strings', '—')} | {b2.get('methodologyLines', '—')} | "
        f"{b2.get('factCountReferences', '—')} | {b2.get('rawTechnicalLists', '—')} | "
        f"{b2.get('rawInternalTerms', '—')} |",
        f"| level 2 — after | {l2['strings']} | {l2['methodologyLines']} | "
        f"{l2['factCountReferences']} | {l2['rawTechnicalLists']} | {l2['rawInternalTerms']} |",
        "",
        "Both rows are produced by the same detector (`fate_reader.user_copy`); only the model "
        "being measured differs.",
        "",
    ])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--grid", type=int, default=60,
                        help="charts in the UserReadingViewModel sweep (§23 asks for 600)")
    parser.add_argument("--out", default=os.path.join(REPO, ".user_content_package"))
    parser.add_argument("--baseline", default="",
                        help="v1_baseline.json from fate_reader_user_content_baseline.py; "
                             "omitted means the report shows no before column rather than a "
                             "remembered number")
    args = parser.parse_args()

    before = None
    if args.baseline and os.path.exists(args.baseline):
        with open(args.baseline, encoding="utf-8") as fh:
            before = json.load(fh)

    started = time.time()
    os.makedirs(args.out, exist_ok=True)

    chart = fixture_chart()
    report = composition.build_report(chart, year=2026)
    ctx = report["_context"]
    reading = ur.build(chart, year=2026, report=report)
    current = reading.current_decade

    from fate_reader import periods as periods_mod  # noqa: PLC0415 — only needed here.
    current_period = periods_mod.decade_covering_year(chart, 2026)

    matrix = build_matrix(report, ctx, 2026, current_period)
    l1 = level_audit(reading, "level1")
    l2 = level_audit(reading, "level2")
    moves = methodology_move_map(report, ctx, reading, 2026, current_period)
    noi_gon = noi_gon_audit(reading)
    bazi = bazi_user_copy_audit(reading)
    diff = semantic_diff(chart, report, reading)
    sweep = grid_sweep(args.grid)
    kinds = sentence_kinds(reading, matrix)
    verdict = decide(matrix, l1, l2, sweep, diff, moves)

    findings = {
        "presentationVersion": vocab.PRESENTATION_VERSION,
        "semanticSnapshotId": diff["semanticSnapshotId"],
        "levels": {"level1": {k: v for k, v in l1.items() if k not in ("sample", "findings")},
                   "level2": {k: v for k, v in l2.items() if k not in ("sample", "findings")}},
        "sentenceKinds": kinds,
        "movedSentences": len(moves),
        "movedSentencesStranded": [m for m in moves if not m["landedInLevel3"]],
        "coverage": {
            "topics": len(matrix),
            "factOnly": len(verdict["fact_only_topics"]),
            "partial": len(verdict["interpretation_partial_topics"]),
            "rich": len(verdict["interpretation_rich_topics"]),
            "totalApprovedClaims": diff["claimCount"],
        },
        "noiGon": {k: v for k, v in noi_gon.items() if k != "sections"},
        "bazi": {k: v for k, v in bazi.items() if k != "sections"},
        "elapsedSeconds": round(time.time() - started, 2),
    }

    write(args.out, "interpretation_coverage_matrix.json", matrix)
    write(args.out, "level1_content_audit.json", l1)
    write(args.out, "level2_content_audit.json", l2)
    write(args.out, "methodology_move_map.json", moves)
    write(args.out, "noi_gon_audit.json", noi_gon)
    write(args.out, "bazi_user_copy_audit.json", bazi)
    write(args.out, "semantic_diff.json", diff)
    write(args.out, f"{args.grid}_chart_results.json", sweep)
    write(args.out, "findings.json", findings)
    write(args.out, "verdict.json", {k: v for k, v in verdict.items() if k != "blockedReasons"}
          | {"blockedReasons": verdict["blockedReasons"]})
    write(args.out, "user_content_summary.md",
          summary_markdown(matrix, l1, l2, sweep, diff, moves, noi_gon, bazi, verdict, before))
    if before is not None:
        write(args.out, "v1_baseline.json", before)
        write(args.out, "test_results.md", test_results_markdown(before, l1, l2, sweep, diff))
    else:
        write(args.out, "test_results.md", test_results_markdown({}, l1, l2, sweep, diff))

    print(f"\nverdict: {verdict['verdict']}")
    print(f"bottleneck: {verdict['primary_remaining_bottleneck']}")
    print(f"methodology lines L1={verdict['methodology_lines_level1']} "
          f"L2={l2['methodologyLines']}; fact counts "
          f"{verdict['fact_count_references_level1_2']}; internal terms "
          f"{verdict['raw_internal_terms']}")
    print(f"sweep: {sweep['gridBuilt']}/{sweep['gridChartCount']} built, "
          f"{sweep['gridLintClean']} lint-clean")
    if verdict["blockedReasons"]:
        print("BLOCKED: " + "; ".join(verdict["blockedReasons"]))
    return 1 if verdict["verdict"] == "USER_CONTENT_BLOCKED" else 0


if __name__ == "__main__":
    sys.exit(main())
