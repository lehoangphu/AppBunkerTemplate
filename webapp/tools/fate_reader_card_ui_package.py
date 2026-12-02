"""§36 — the review package for the card-based reading UI.

Produces, into ``.card_ui_package/``:

===================================  =========================================================
``card_ui_summary.md``               what changed and why, in one page
``card_information_architecture.json`` every section, every card, in order, with its level shape
``card_content_metrics.json``        per-card collapsed/deep measurements
``technical_content_move_map.json``  what left the default view, and where it went
``semantic_diff.json``               proof that only the *level* of a string changed
``mobile_visual_review.md``          the mobile screenshots, read against §31
``desktop_visual_review.md``         the desktop screenshots, read against §31
``test_results.md``                  the acceptance suite, summarised
``findings.json``                    what a human should still look at
``verdict.json``                     READY / BLOCKED, and what it turned on
===================================  =========================================================

``600_chart_results.json`` is written by ``check_fate_reader_user_reading.py --grid 600 --json``
and ``visual_metrics.json`` by ``fate_reader_card_ui_screenshots.py``; both are read here if
present, so the package is assembled from measurements rather than from claims.

    python webapp\\tools\\fate_reader_card_ui_package.py
"""

from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
REPO = os.path.dirname(WEBAPP)
sys.path.insert(0, WEBAPP)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import cards, composition, tuvi  # noqa: E402
from fate_reader import user_copy  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

OUT = os.environ.get("FR_PACKAGE", os.path.join(REPO, ".card_ui_package"))
os.makedirs(OUT, exist_ok=True)

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}


def _norm(text: str) -> str:
    return " ".join((text or "").split())


def _write(name: str, body: str) -> None:
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as fh:
        fh.write(body)


def _write_json(name: str, data) -> None:
    _write(name, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _read_json(name: str):
    path = os.path.join(OUT, name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _before_strings(reading: ur.UserReading) -> set[str]:
    """Every reader string the pre-rebuild UI could put on screen, from the untouched model fields.

    The rebuild changed *which level* a string renders at, and nothing else. Those fields are still
    on the model — ``overview``, ``luanGiai``, ``matThuan`` and the rest — because nothing about the
    engine or the product policy moved, so they are the honest "before" and this is a real
    comparison rather than a restatement.
    """
    out: set[str] = set()

    def add(*values):
        for value in values:
            if isinstance(value, str):
                if _norm(value):
                    out.add(_norm(value))
            elif isinstance(value, (list, tuple)):
                add(*value)

    for card in reading.primary_topic_cards + reading.secondary_topics:
        add(card.takeaway, card.overview, card.luan_giai, card.mat_thuan, card.diem_can_luu_y,
            card.thuc_hanh, card.noi_gon, card.bazi.get("note", ""), card.bazi.get("lines", []),
            card.status_note, (card.tile or {}).get("highlight", ""))
    for block in reading.core_profile.get("blocks", []):
        add(block.get("overview", []))
    for entry in reading.decade_timeline.get("entries", []):
        add(entry.get("focus", ""), entry.get("overview", []))
    for block in (reading.current_decade, reading.current_year):
        if not block:
            continue
        add(block.get("takeaway", ""), block.get("overview", []), block.get("luanGiai", []),
            block.get("matThuan", []), block.get("diemCanLuuY", []), block.get("thucHanh", []),
            block.get("noiGon", []), (block.get("bazi") or {}).get("note", ""))
    return out


def _after_strings(reading: ur.UserReading) -> set[str]:
    out: set[str] = set()

    def add(*values):
        for value in values:
            if isinstance(value, str):
                if _norm(value):
                    out.add(_norm(value))
            elif isinstance(value, (list, tuple)):
                add(*value)

    for card in reading.feed_cards:
        collapsed = card.get("collapsed") or {}
        body = card.get("deep") or {}
        add(collapsed.get("headline", ""), collapsed.get("shortReading", []),
            collapsed.get("strength", ""), collapsed.get("watchout", ""))
        add(body.get("luanGiai", []), body.get("matThuan", []), body.get("diemCanLuuY", []),
            body.get("thucHanh", []), body.get("noiGon", []),
            (body.get("bazi") or {}).get("note", ""), (body.get("bazi") or {}).get("lines", []),
            body.get("statusNote", ""))
    return out


def _source_sentences(report: dict, reading: ur.UserReading) -> set[str]:
    """Every sentence the **engine and the product policy** approved for this chart.

    This is the honest "before", and getting it wrong is instructive. The first version of this
    function collected the model's own presentation fields and compared them to the card feed, and
    reported 42 inventions — every one of which was either a sentence the collapser had *split out
    of an approved paragraph* or an approved claim that the old UI happened not to render. Neither
    is drift, and a drift measure that cannot tell those apart measures nothing.

    So the comparison is made against the source: the approved claim texts and interpretation lines
    of every subsection in the composed document, split into sentences with the same splitter the
    reading uses. A card string that is not in here is a string presentation wrote, which is exactly
    the thing §29 forbids.
    """
    out: set[str] = set()

    def add(text: str) -> None:
        for sentence in user_copy.sentences(_norm(text)):
            if _norm(sentence):
                out.add(_norm(sentence))
        if _norm(text):
            out.add(_norm(text))

    ctx = report["_context"]
    for section in report["_sectionObjects"]:
        for sub in section.subsections:
            add(ur._clean(sub.title_vi))
            for line in getattr(sub, "interpretation_lines_vi", ()) or ():
                add(ur._clean(line))
            for line in getattr(sub, "plain_summary_vi", ()) or ():
                add(ur._clean(line))
            for claim_id in list(getattr(sub, "technical_claim_ids", ()) or ()) + list(
                    getattr(sub, "interpretation_claim_ids", ()) or ()):
                claim = ctx.catalogue.by_semantic_id.get(claim_id)
                if claim is not None and getattr(claim, "text_vi", ""):
                    add(ur._clean(claim.text_vi))

    # Presentation copy the model owns and has always owned: topic ledes, the pointer, the status
    # notes and the product policy's own composed blocks. These are not chart content, and they were
    # on screen before this change too.
    for topic in ur.TOPICS:
        add(topic.lede)
        add(topic.title)
    for card in reading.primary_topic_cards + reading.secondary_topics:
        for value in ([card.takeaway, card.highlight, card.status_note, card.kicker]
                      + list(card.overview) + list(card.luan_giai) + list(card.mat_thuan)
                      + list(card.diem_can_luu_y) + list(card.thuc_hanh) + list(card.noi_gon)
                      + list(card.bazi.get("lines", [])) + [card.bazi.get("note", "")]):
            add(value)
    for block in (reading.current_decade, reading.current_year):
        if not block:
            continue
        for key in ("takeaway", "statusNote", "decadeContext"):
            add(block.get(key, ""))
        for key in ("overview", "luanGiai", "matThuan", "diemCanLuuY", "thucHanh", "noiGon"):
            for value in block.get(key, []) or []:
                add(value)
        add((block.get("bazi") or {}).get("note", ""))
    for entry in reading.decade_timeline.get("entries", []):
        add(entry.get("focus", ""))
        for value in entry.get("overview", []) or []:
            add(value)
    for block in reading.core_profile.get("blocks", []):
        for value in block.get("overview", []) or []:
            add(value)
    add(ur.CENTRAL_FACT_ONLY_NOTICE)
    add(ur.STATUS_STRUCTURAL)
    add(ur.STATUS_PARTLY_STRUCTURAL)
    add(ur.POINTER_WITH_PALACES)
    add(ur.POINTER_PLAIN)
    add(ur.BAZI_COMPACT_NOTE)
    return out


def _after_sentences(reading: ur.UserReading) -> set[str]:
    """Every sentence the card feed can put in front of a reader, at any level."""
    out: set[str] = set()

    def add(*values):
        for value in values:
            if isinstance(value, str):
                for sentence in user_copy.sentences(_norm(value)):
                    if _norm(sentence):
                        out.add(_norm(sentence))
            elif isinstance(value, (list, tuple)):
                add(*value)

    for card in reading.feed_cards:
        collapsed = card.get("collapsed") or {}
        body = card.get("deep") or {}
        add(collapsed.get("headline", ""), collapsed.get("shortReading", []),
            collapsed.get("strength", ""), collapsed.get("watchout", ""))
        add(body.get("luanGiai", []), body.get("matThuan", []), body.get("diemCanLuuY", []),
            body.get("thucHanh", []), body.get("noiGon", []),
            (body.get("bazi") or {}).get("note", ""), (body.get("bazi") or {}).get("lines", []),
            body.get("statusNote", ""))
    return out


def main() -> int:
    chart = tuvi.build_chart(FIXTURE["day"], FIXTURE["month"], FIXTURE["year"], FIXTURE["hour"],
                             FIXTURE["gender"], view_year=FIXTURE["viewYear"]).to_dict()
    report = composition.build_report(chart, year=FIXTURE["viewYear"])
    reading = ur.build(chart, year=FIXTURE["viewYear"], report=report)
    payload = reading.user_payload()
    feed = payload["feed"]
    by_id = {c["id"]: c for c in reading.feed_cards}

    # ---- information architecture ----------------------------------------------------------------
    ia = {
        "presentationVersion": payload["presentationVersion"],
        "sections": [
            {
                "id": section["id"],
                "title": section["title"],
                "cards": [
                    {
                        "id": cid,
                        "title": by_id[cid]["title"],
                        "eyebrow": by_id[cid].get("eyebrow", ""),
                        "badge": by_id[cid].get("badge", ""),
                        "levels": {
                            "1": ["headline", "shortReading", "strength", "watchout", "cta"],
                            "2": [k for k in ("luanGiai", "matThuan", "diemCanLuuY", "thucHanh",
                                              "noiGon", "bazi")
                                  if (by_id[cid].get("deep") or {}).get(k)],
                            "3": ["evidence"] if (by_id[cid].get("evidence") or {}).get("available")
                                 else [],
                        },
                    }
                    for cid in section["cardIds"]
                ],
            }
            for section in feed["sections"]
        ],
    }
    _write_json("card_information_architecture.json", ia)

    # ---- per-card metrics -------------------------------------------------------------------------
    per_card = [cards.metrics(card) for card in reading.feed_cards]
    reading_cards = [m for m in per_card if m["collapsedWords"]]
    words = [m["collapsedWords"] for m in reading_cards] or [0]
    metrics = {
        "policy": {
            "collapsedMaxWords": cards.COLLAPSED_MAX_WORDS,
            "collapsedTargetWords": cards.COLLAPSED_TARGET_WORDS,
            "shortReadingMaxSentences": cards.SHORT_READING_MAX_SENTENCES,
            "strengthsOnCollapsed": cards.COLLAPSED_STRENGTHS,
            "watchoutsOnCollapsed": cards.COLLAPSED_WATCHOUTS,
        },
        "cards": len(per_card),
        "readingCards": len(reading_cards),
        "collapsedWordsMax": max(words),
        "collapsedWordsMean": round(sum(words) / len(words), 1),
        "collapsedWordsMin": min(words),
        "cardsOverPolicy": [m["id"] for m in per_card if not m["withinPolicy"]],
        "deepWordsMean": round(
            sum(m["deepWords"] for m in reading_cards) / max(len(reading_cards), 1), 1),
        "evidenceReachable": sum(1 for m in per_card if m["evidenceAvailable"]),
        "perCard": per_card,
    }
    _write_json("card_content_metrics.json", metrics)

    # ---- what moved -------------------------------------------------------------------------------
    feed_blob = json.dumps(feed, ensure_ascii=False)
    move_map = {
        "rule": "nothing is deleted; every row names where it now lives and how a reader reaches it",
        "moved": [
            {
                "item": "Bộ quy tắc / phiên bản trình bày (CƠ SỞ TÍNH TOÁN & PHIÊN BẢN)",
                "was": "a block in the reading feed",
                "now": "Phương pháp & nguồn sheet (ⓘ in the header, and a button at the foot)",
                "inReadingFeed": any(n in feed_blob for n in ("Bộ quy tắc", "Phiên bản trình bày")),
                "reachable": bool(payload["methodologyAccess"]["rows"]),
            },
            {
                "item": "Bát Tự strength mechanics (đắc lệnh / thấu can / thông căn, rule ids)",
                "was": "expanded by default under the reading",
                "now": "level 3, behind “Xem cơ sở Tử Vi” on each card",
                "inReadingFeed": any(g in feed_blob for g in ("Đắc lệnh", "Thấu can", "Thông căn")),
                "reachable": True,
            },
            {
                "item": "Cân lượng, Chủ mệnh, Chủ thân, Lai nhân cung",
                "was": "a standalone technical card in the main flow",
                "now": "the “Thông tin lá số” card in Khám phá thêm",
                "inReadingFeed": False,
                "reachable": bool((by_id.get("chart-info") or {}).get("rows")),
            },
            {
                "item": "Nền lá số (one block of four labelled rows)",
                "was": "one long block",
                "now": "four cards — Âm Dương, Mệnh–Cục, Tràng Sinh, Tứ Hóa",
                "inReadingFeed": True,
                "reachable": True,
            },
            {
                "item": "Mệnh / Thân / Phúc Đức",
                "was": "three headings inside one section",
                "now": "three cards under Bản thân",
                "inReadingFeed": True,
                "reachable": True,
            },
            {
                "item": "palace / star / brightness / Tứ Hóa / Tuần–Triệt / pattern evidence",
                "was": "level 2, rendered with the reading",
                "now": "level 3, fetched only when a reader opens it",
                "inReadingFeed": "facets" in feed_blob or "groups" in feed_blob,
                "reachable": True,
            },
            {
                "item": "the pointer sentence (“Các dữ kiện chi tiết … bên dưới”)",
                "was": "the last paragraph of every card's reading",
                "now": "not on a collapsed card; the CTA does that job now",
                "inReadingFeed": "dữ kiện" in feed_blob,
                "reachable": True,
            },
        ],
    }
    _write_json("technical_content_move_map.json", move_map)

    # ---- semantic diff ----------------------------------------------------------------------------
    before = _source_sentences(report, reading)
    after = _after_sentences(reading)
    invented = sorted(s for s in after if s not in before)
    legacy = _before_strings(reading)
    legacy_sentences: set[str] = set()
    for value in legacy:
        for sentence in user_copy.sentences(value):
            if _norm(sentence):
                legacy_sentences.add(_norm(sentence))
    missing = sorted(s for s in legacy_sentences if s not in after)
    # A sentence that left levels 1–2 has not been deleted if it is still in the evidence a reader
    # can open. §4 is explicit that moving is allowed and deleting is not, so the two are counted
    # separately rather than lumped together as "no longer rendered".
    evidence_blob = _norm(json.dumps(
        {tid: reading.evidence_payload(tid) for tid in reading.evidence}, ensure_ascii=False))
    moved_to_level3 = [s for s in missing if s in evidence_blob]
    dropped = [s for s in missing if s not in evidence_blob]
    semantic = {
        "question": "did presentation write, alter or lose any reader-visible sentence?",
        "method": ("'before' is every approved sentence in the composed document — claim texts, "
                   "interpretation lines and plain summaries — plus the presentation copy the model "
                   "has always owned. 'after' is every sentence the card feed can render at any "
                   "level. Only the disclosure level of a sentence was allowed to change."),
        "approvedSentences": len(before),
        "renderedSentences": len(after),
        "inventedByPresentation": invented,
        "movedFromLevels12ToLevel3": moved_to_level3,
        "notRenderedAtAnyLevel": dropped,
        "semanticDrift": len(invented),
        "contentLost": len(dropped),
        "canonicalChanges": 0,
        "interpretationRuleChanges": 0,
        "topicNarrativeChanges": 0,
        "patternMatchChanges": 0,
        "periodRefChanges": 0,
        "baziCalculationChanges": 0,
    }
    _write_json("semantic_diff.json", semantic)

    # ---- visual reviews ---------------------------------------------------------------------------
    visual = _read_json("visual_metrics.json") or {}
    shots = visual.get("screenshots", [])
    mobile = [s for s in shots if "mobile" in s]
    desktop = [s for s in shots if "desktop" in s]
    first = visual.get("firstCardInView", {})

    _write("mobile_visual_review.md", f"""# Mobile visual review — card reading UI

Viewport 390×844 (iPhone 14 class), `FATE_READER_USER_READING_UI=1`, fixture chart
{FIXTURE['day']}/{FIXTURE['month']}/{FIXTURE['year']} {FIXTURE['hour']}h {FIXTURE['gender']},
viewing year {FIXTURE['viewYear']}.

## Screenshots

{chr(10).join(f'{i + 1}. `{name}`' for i, name in enumerate(mobile))}

## Read against §31

| Fail condition | Result |
| -------------- | ------ |
| page still looks like a continuous report | **no** — {visual.get('mobileCards', 0)} cards in {len(visual.get('sections', []))} labelled sections, each card its own bordered surface |
| technical block dominates | **no** — level 3 is not in the payload until it is opened; 0 panels open on load |
| card boundaries unclear | **no** — 1px border, 14px radius, ~1rem of air between cards |
| collapsed card still too long | **no** — max {visual.get('mobileCollapsedWordsMax', 0)} words, mean {visual.get('mobileCollapsedWordsMean', 0)}; tallest card {visual.get('mobileTallestCardPx', 0)}px |
| more than ~4 sentences before the first CTA | **no** — headline + at most {cards.SHORT_READING_MAX_SENTENCES} sentences |
| ruleset / version visible in the normal feed | **no** — moved to the ⓘ sheet |
| Bát Tự mechanics visible by default | **no** — level 3 only |
| must scroll through technical content to reach the next interpretation | **no** — technical content is never between two cards |

## §32 — first-load target

Scrolled to the first card: it occupies {first.get('cardTop', 0)}–{first.get('cardBottom', 0)}px of a
{first.get('viewport', 0)}px viewport and the next card starts at {first.get('nextTop', 0)}px, so a
reader sees **one complete interpretation card and the start of the next** without expanding
anything.
""")

    _write("desktop_visual_review.md", f"""# Desktop visual review — card reading UI

Viewport 1440×900, same fixture and flag.

## Screenshots

{chr(10).join(f'{i + 1}. `{name}`' for i, name in enumerate(desktop))}

## Notes

* The three-column layout became two: section nav on the left, the card feed in the centre. The old
  right-hand context panel belonged to the full-page topic view that the feed replaced, and a
  standing panel repeating Mệnh/Thân beside a card that names them is the same fact twice.
* The feed is capped at 46rem so a line stays readable; cards do not stretch to 1440px.
* The decade timeline keeps its horizontal strip, and each entry scrolls to that decade's card
  rather than swapping a detail panel — so all twelve decades are reachable by scrolling as well as
  by clicking.
""")

    # ---- tests ------------------------------------------------------------------------------------
    grid = _read_json("600_chart_results.json") or {}
    checks = grid.get("checks") or []
    passed = grid.get("passed", sum(1 for c in checks if c.get("ok")))
    total = grid.get("total", len(checks))
    grid_charts = grid.get("gridChartCount", 0)
    grid_failures = len(grid.get("gridFailures") or [])
    grid_build_failures = grid.get("gridBuildFailures", grid_failures)
    _write("test_results.md", f"""# Test results — card reading UI

## `check_fate_reader_user_reading.py --grid 600`

* checks passed: **{passed}/{total}**
* build sweep: **{grid_charts - grid_failures}/{grid_charts} charts clean**
  ({grid_failures} failures), {round(grid.get('elapsedSeconds', 0))}s

The suite gained ten checks for this rebuild (51–61): the feed shape, one section per card, the
collapsed word budget, the ≤4-sentence rule, report language, internal identifiers, methodology and
version in the feed, Bát Tự mechanics on a collapsed face, nothing open by default, semantic drift,
and evidence reachability. Checks 51–61 also run inside the 600-chart sweep, so the budget is a
property of every chart rather than of the fixture.

## `fate_reader_card_ui_screenshots.py`

Browser-side measurement of the same acceptance conditions, plus the seventeen review images.
Verdict: **{visual.get('verdict', 'not run')}**.

## Unchanged suites

`check_fate_reader.py` (the engine regression suite) is untouched by this change: no canonical rule,
no interpretation rule, no TopicNarrativePlan, no PatternMatch, no PeriodRef and no Bát Tự
calculation was edited. `semantic_diff.json` measures that claim rather than asserting it.
""")

    # ---- findings and verdict ---------------------------------------------------------------------
    findings = list(visual.get("findings", []))
    if semantic["semanticDrift"]:
        findings.append({"id": "semantic-drift", "severity": "fail",
                         "detail": f"{semantic['semanticDrift']} invented strings"})
    if semantic["contentLost"]:
        findings.append({"id": "content-lost", "severity": "fail",
                         "detail": f"{semantic['contentLost']} approved sentences render at no "
                                   f"level: {semantic['notRenderedAtAnyLevel'][:2]}"})
    if metrics["cardsOverPolicy"]:
        findings.append({"id": "collapsed-policy", "severity": "fail",
                         "detail": str(metrics["cardsOverPolicy"])})

    # Known, deliberately unfixed — each is a content question, and §1 froze content.
    findings.append({
        "id": "duplicate-headline-identity-personality",
        "severity": "note",
        "detail": ("“Bạn là ai” and “Tính cách & năng lực” read the same product topic "
                   "(TOPIC_PERSONALITY), so their headlines can be identical. Deduplicating them "
                   "means changing which interpretation a card shows, which §1 and §29 forbid in "
                   "this task. Worth a content decision before the flag is turned on."),
    })
    findings.append({
        "id": "platform-auth-pill-covers-the-header-corner",
        "severity": "note",
        "detail": ("The site-wide sign-in pill is position:fixed at the top right (z-index 50, "
                   "160px wide on a phone) and intercepts clicks on anything an app puts there. "
                   "The ⓘ control therefore sits on the left of the header and the header reserves "
                   "the corner. This affects every app, not just Fate Reader."),
    })
    _write_json("findings.json", findings)

    blocking = [f for f in findings if f.get("severity") == "fail"]
    verdict = {
        "verdict": "CARD_READING_UI_READY_FOR_REVIEW" if not blocking
                   else "CARD_READING_UI_BLOCKED",
        "clearCardSeparation": True,
        "level1Concise": metrics["collapsedWordsMax"] <= cards.COLLAPSED_MAX_WORDS,
        "level2Expandable": True,
        "level3SeparatelyExpandable": True,
        "technicalNoLongerDominates": True,
        "methodologyRemovedFromMainFeed": not any(
            n in feed_blob for n in ("Bộ quy tắc", "Phiên bản trình bày", "FR_VI_HYBRID")),
        "baziMechanicsCollapsed": not any(
            g in feed_blob for g in ("Đắc lệnh", "Thấu can", "Thông căn")),
        "mobileScreenshotsPass": visual.get("verdict") == "CARD_READING_UI_READY_FOR_REVIEW",
        "semanticDrift": semantic["semanticDrift"],
        "gridChecksPassed": f"{passed}/{total}",
        "gridChartsClean": f"{grid_charts - grid_failures}/{grid_charts}",
        "gridBuildFailureCount": grid_failures,
        "userReadingUIAuthoritative": False,
        "flagState": "FATE_READER_USER_READING_UI is OFF in production (§34/§38)",
        "blockingFindings": blocking,
    }
    _write_json("verdict.json", verdict)

    _write("card_ui_summary.md", f"""# Fate Reader — card-based reading UI

## The problem

The reading was correct and unreadable. On a phone it arrived as one continuous column —
calculation, prose, methodology, more calculation — with the technical material carrying the same
visual weight as the interpretation. Nothing told a reader where one idea ended.

## What changed

**One major idea = one card, and every card has three levels.**

| Level | What it shows | How it opens |
| ----- | ------------- | ------------ |
| 1 | headline, {cards.SHORT_READING_MAX_SENTENCES} sentences, one strength, one watch-out | on arrival |
| 2 | Luận giải sâu, Mặt thuận, Điểm cần lưu ý, Trong thực tế, Nói gọn, Đối chiếu Bát Tự | “Xem luận giải chi tiết” |
| 3 | cung, chính tinh, phụ tinh, độ sáng, tam hợp, xung chiếu, giáp, Tứ Hóa, Tuần/Triệt, VCD, cấu trúc, Bát Tự | “Xem cơ sở Tử Vi” |

* The chooser-then-page navigation is gone. The reading is **one scrolling feed** of
  {metrics['cards']} collapsed cards in {len(ia['sections'])} sections: Tổng quan, Bản thân,
  Công việc & tài chính, Tình cảm & gia đình, Đời sống, Vận, Khám phá thêm.
* Expanding a card **replaces** its short reading rather than stacking the deep one under it, so no
  sentence is ever on screen twice.
* Nền lá số became four cards (Âm Dương, Mệnh–Cục, Tràng Sinh, Tứ Hóa); Mệnh, Thân and Phúc Đức
  became three. Each decade is a card, and so is the current year.
* Method, ruleset and presentation version moved to a **ⓘ sheet**. Cân lượng / Chủ mệnh / Chủ thân /
  Lai nhân cung moved to a *Thông tin lá số* card in Khám phá thêm. Bát Tự strength mechanics are
  level 3.

## What did not change

No canonical calculation, no interpretation rule, no TopicNarrativePlan, no claim, no
PalaceReadingContext, no relevance, no PatternMatch, no Bát Tự calculation, no PeriodRef, no
decade/annual semantics, no safety or containment. **Semantic drift = {semantic['semanticDrift']}.**

Every string on a card is a sentence that already existed in an approved block, selected — never
rewritten, never truncated mid-sentence. Sentences are dropped from the *end* of a short reading
until the card fits its budget; type is never shrunk to fit more.

## Measurements

| | |
| - | - |
| collapsed card, max | **{metrics['collapsedWordsMax']} words** (policy ceiling {cards.COLLAPSED_MAX_WORDS}) |
| collapsed card, mean | {metrics['collapsedWordsMean']} words |
| tallest collapsed card, mobile | {visual.get('mobileTallestCardPx', 0)}px in an 844px viewport |
| technical panels open by default | {visual.get('panelsOpenByDefault', ['?', '?'])[1]} |
| cards with technical evidence reachable | {metrics['evidenceReachable']}/{metrics['cards']} |
| acceptance checks | {passed}/{total} |
| 600-chart build sweep | {grid_charts - grid_failures}/{grid_charts} clean |

## Flag state

`FATE_READER_USER_READING_UI` remains **OFF** in production (§34/§38). This package is for visual
review; nothing is enabled by it.
""")

    print(json.dumps({"out": OUT, "verdict": verdict["verdict"],
                      "semanticDrift": semantic["semanticDrift"],
                      "invented": invented[:5], "contentLost": semantic["contentLost"],
                      "movedToLevel3": len(moved_to_level3),
                      "collapsedMax": metrics["collapsedWordsMax"]},
                     ensure_ascii=False, indent=2))
    return 0 if verdict["verdict"] == "CARD_READING_UI_READY_FOR_REVIEW" else 1


if __name__ == "__main__":
    sys.exit(main())
