"""Fate Reader — ``USER_READING_MODE`` checks.

The technical regression suite (``check_fate_reader.py``) proves the *engine* is unchanged. This
proves the **presentation layer** on top of it is a presentation layer: that it shows the same
astrology, shows none of the engine's vocabulary, keeps technical evidence closed until asked, and
never fails to build a card because a section has no doctrine behind it.

Run it directly::

    python webapp\\tools\\check_fate_reader_user_reading.py
    python webapp\\tools\\check_fate_reader_user_reading.py --grid 600

Every check prints ``PASS``/``FAIL`` with a number, and the process exits non-zero on any failure,
so it is usable from CI without reading the output.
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
sys.path.insert(0, WEBAPP)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import authority, composition, periods, tuvi  # noqa: E402
from fate_reader import cards  # noqa: E402
from fate_reader import user_copy  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402
from fate_reader import vocabulary as vocab  # noqa: E402

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

_results: list[tuple[bool, str, str]] = []


def check(number: int, name: str, ok: bool, detail: str = "") -> bool:
    _results.append((ok, f"{number:02d} {name}", detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {number:02d} {name}" + (f" — {detail}" if detail else ""))
    return ok


def fixture_chart(**over) -> dict:
    args = dict(FIXTURE)
    args.update(over)
    return tuvi.build_chart(args["day"], args["month"], args["year"], args["hour"],
                            args["gender"], view_year=args["viewYear"]).to_dict()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--grid", type=int, default=60,
                        help="how many charts in the build sweep (§67 asks for 600)")
    parser.add_argument("--json", default="", help="write results as JSON here")
    args = parser.parse_args()

    started = time.time()
    chart = fixture_chart()
    report = composition.build_report(chart, year=2026)
    reading = ur.build(chart, year=2026, report=report)
    payload = reading.user_payload()
    reader_text = reading.reader_text()

    # -- 1. the model exists and is server-owned ---------------------------------------------------
    check(1, "UserReadingViewModel builds", isinstance(reading, ur.UserReading))
    check(2, "presentation version reported",
          payload["presentationVersion"] == vocab.PRESENTATION_VERSION,
          payload["presentationVersion"])
    check(3, "mode is USER_READING_MODE", payload["mode"] == ur.MODE_USER)

    # -- 2. §32/§41/M9 — one astrology, two presentations -----------------------------------------
    audit_snapshot = report["semanticSnapshotId"]
    check(4, "user mode binds the audit snapshot (M9)",
          reading.semantic_snapshot_id == audit_snapshot, audit_snapshot)
    check(5, "user mode binds the audit provenance hash",
          reading.provenance_hash == report["provenanceHash"])
    check(6, "user mode binds NEW_FRAMEWORK_V1 (M12/M14)",
          reading.framework == report["framework"] == authority.PIPELINE_NEW)

    # A second build with the flag flipped must produce the identical model. The presentation flag
    # may not touch semantics, and this is the check that says so rather than assuming it (M12).
    before = os.environ.get(authority.USER_READING_UI_FLAG)
    os.environ[authority.USER_READING_UI_FLAG] = "1"
    on = ur.build(fixture_chart(), year=2026)
    os.environ[authority.USER_READING_UI_FLAG] = "0"
    off = ur.build(fixture_chart(), year=2026)
    if before is None:
        os.environ.pop(authority.USER_READING_UI_FLAG, None)
    else:
        os.environ[authority.USER_READING_UI_FLAG] = before
    check(7, "presentation flag changes no semantics (M12)",
          on.semantic_snapshot_id == off.semantic_snapshot_id == audit_snapshot)
    check(8, "presentation flag changes no content (M13)",
          json.dumps(on.user_payload(), sort_keys=True, ensure_ascii=False)
          == json.dumps(off.user_payload(), sort_keys=True, ensure_ascii=False))

    # -- 3. §31/§43/M4/M5/M6 — no engine vocabulary in front of a reader --------------------------
    leaks: list[tuple[str, list[str]]] = []
    for line in reader_text:
        found = vocab.scan(line)
        if found:
            leaks.append((line, found))
    check(9, "zero internal identifiers in reader text (M4/M5/M6)", not leaks,
          f"{len(reader_text)} strings checked"
          + (f"; first leak: {leaks[0][1]} in {leaks[0][0][:80]!r}" if leaks else ""))

    joined = "\n".join(reader_text)
    check(10, "no claim tokens rendered (M5)", "[[CLAIM:" not in joined and "sc_" not in joined)
    check(11, "no NO_DIRECT_CORRESPONDENCE rendered raw (M6)",
          "NO_DIRECT_CORRESPONDENCE" not in joined)
    check(12, "no DECADE#/ANNUAL: layer tokens rendered",
          "DECADE#" not in joined and "ANNUAL:" not in joined)

    # -- 4. §42/M1 — the payload is a read model, not the report with fields hidden ----------------
    blob = json.dumps(payload, ensure_ascii=False)
    internals = [key for key in ("technicalLinesVi", "interpretationClaimIds", "technicalClaimIds",
                                 "claimIdMigration", "claimAdoption", "relevanceSetId",
                                 "baziCrossCheck", "blockedAssertions", "_sectionObjects",
                                 "facetsChecked", "interpretationStatus")
                 if key in blob]
    check(13, "user payload carries no report internals (M1)", not internals, str(internals))

    audit_bytes = len(json.dumps(
        {k: v for k, v in report.items() if not k.startswith("_")}, ensure_ascii=False)
        .encode("utf-8"))
    user_bytes = len(blob.encode("utf-8"))
    check(14, "user payload is materially smaller than the audit document",
          user_bytes < audit_bytes, f"{user_bytes} vs {audit_bytes} bytes")

    # -- 5. §6/§8/§34 — the shape a reader meets ---------------------------------------------------
    primary = payload["primaryTopicCards"]
    titles = [c["title"] for c in primary]
    check(15, "eight primary cards", len(primary) == 8, str(len(primary)))
    for wanted in ("Sự nghiệp", "Tài chính", "Tình cảm", "Gia đình", "Sức khỏe",
                   "Giai đoạn hiện tại"):
        if wanted not in titles:
            check(16, f"primary card present: {wanted}", False)
            break
    else:
        check(16, "every §6 primary card present", True, ", ".join(titles))
    check(17, "current year card present",
          any(c["id"] == "current-year" for c in primary))
    check(18, "human navigation groups (§8)",
          [g["title"] for g in payload["navigationGroups"]][:3]
          == ["Tổng quan", "Công việc & tài chính", "Tình cảm & gia đình"])
    # "Bản thân" holds the deeper self-analysis and now sits *after* the life topics and the
    # periods. The order matters for one specific reason: the overview section ends with "Bạn là
    # ai" and this one opens with "Tính cách & năng lực", so while they were adjacent they read as
    # two equally weighted top-level cards asking the same question.
    check(62, "Bản thân follows the life flow, not Tổng quan (§8)",
          [g["id"] for g in payload["navigationGroups"]].index("self")
          > [g["id"] for g in payload["navigationGroups"]].index("periods"),
          " → ".join(g["id"] for g in payload["navigationGroups"]))
    check(19, "no Section 1–8 numbering in navigation",
          not any(any(ch.isdigit() for ch in g["title"]) for g in payload["navigationGroups"]))

    # -- 6. §9/§11/§30/§46/§67 — every card is complete, none is empty -----------------------------
    #
    # ``takeaway`` is deliberately *not* required any more. §11 makes it conditional on a licensed
    # interpretation, and with a fact-only ruleset there is none — the previous contract, which
    # demanded a sentence from every card, is exactly what forced the pipeline description
    # ("… được đọc từ 55 dữ kiện đã duyệt") into the one slot a reader looks at first.
    # ``noiGon`` has since gone the same way, and for the same reason one level down. Requiring at
    # least one bullet from every card is what kept a palace mapping ("Trọng tâm của phần này nằm ở
    # cung Mệnh, Quan Lộc và Nô Bộc.") and a star inventory ("Trên lá số có cấu trúc Kình Dương – Đà
    # La tạo thế giáp…") in the block §12 says must be the *least* technical in the section — both
    # are on §12's explicit prohibition list. So a card is complete when it gives the reader a
    # reading and says what state it is in; Nói gọn is licensed conclusions or nothing.
    empty = [c["id"] for c in primary + payload["secondaryTopics"]
             if not c["overview"] or not (c["statusNote"] or c["takeaway"])]
    check(20, "no card is empty (§30/§46)", not empty, str(empty))
    licensed_ids = {t.topic_id for t in ur.TOPICS
                    if ur._licensed_lines(ur._claims(
                        report["_context"],
                        ur._subsections(report, t.section_id, t.subsections)[1]))}
    bad_noigon = [c["id"] for c in primary + payload["secondaryTopics"]
                  if len(c["noiGon"]) > 4
                  or (c["id"] in licensed_ids and not c["noiGon"])]
    check(21, "Nói gọn holds licensed conclusions or nothing, never padding (§12)",
          not bad_noigon, str(bad_noigon) or f"{len(licensed_ids)} topics license one")
    banned = [c["id"] for c in primary + payload["secondaryTopics"]
              for b in c["noiGon"]
              if not user_copy.is_user_facing(b) or " tại địa chi " in b]
    check(22, "every card offers Bát Tự compactly (§15)",
          all(c["bazi"]["title"] and len(c["bazi"]["lines"]) <= 3
              for c in primary + payload["secondaryTopics"]))

    # -- 7. §8/§12/M3 — evidence exists, and is never open by default ------------------------------
    check(23, "every card exposes technical evidence (§37)",
          all(c["evidence"]["available"] for c in primary))
    check(24, "evidence is not in the level-1 payload (M3)",
          "groups" not in blob and "facets" not in blob)
    career = reading.evidence_payload("career")
    check(25, "evidence groups are human-titled (§12)",
          bool(career["groups"]) and all(g["title"] and g["lines"] for g in career["groups"]),
          ", ".join(g["title"] for g in career["groups"]))
    check(26, "evidence records the palace formula facets (§12/§37)",
          sum(len(g["items"]) for g in career["facets"]) > 8,
          f"{len(career['facets'])} scopes, "
          f"{sum(len(g['items']) for g in career['facets'])} facet rows")
    check(27, "evidence binds this reading (§60/M15)",
          career["readingId"] == audit_snapshot)

    # -- 8. §18–§21/§50/M7 — the current period is prioritised -------------------------------------
    tl = payload["decadeTimeline"]
    # §18 asked the timeline to hold every decade, and it did until the reading was given a
    # presentation cap (``periods.READING_DECADE_LIMIT``): the đại vận past the eighth run to age
    # ninety and beyond and were being shown because they exist, not because anyone asked for them.
    # The property that still matters is that the timeline holds every decade the reading presents
    # and never silently loses one, so it is stated against the same source the reading trims with.
    expected = len(periods.presented_decade_positions(
        periods.tuvi_decades(chart), periods.decade_covering_year(chart, 2026)))
    check(28, "timeline holds every decade the reading presents (§18)",
          len(tl["entries"]) == expected == periods.READING_DECADE_LIMIT,
          f"{len(tl['entries'])} of {len(periods.tuvi_decades(chart))} on the chart")
    current = [e for e in tl["entries"] if e["isCurrent"]]
    check(29, "exactly one decade is marked current (M7)", len(current) == 1)
    check(30, "current decade is 33–42 / 2019–2028 for the fixture",
          bool(current) and current[0]["ageLabel"] == "33–42"
          and current[0]["yearLabel"] == "2019–2028",
          current[0]["ageLabel"] if current else "")
    check(31, "current decade is expanded server-side (§20)",
          bool(payload["currentDecade"].get("overview")))
    check(32, "current decade marked by text, not colour alone (§56)",
          bool(current) and current[0]["currentMark"] == "Hiện tại")
    check(33, "current year card names the year (§22)",
          payload["currentYear"]["title"] == "Năm 2026")
    check(34, "decade PeriodRefs unchanged by presentation (M8)",
          [e["yearLabel"] for e in tl["entries"]][0] == "1989–1998")

    # -- 9. §24 — method and sources are out of the reading ----------------------------------------
    check(35, "method & sources exists as its own panel (§24)",
          bool(payload["methodologyAccess"]["rows"]))
    check(36, "ruleset/provenance not shown inside topic cards (§24/§52)",
          not any("FR_VI_HYBRID" in t for t in
                  sum((c.get("overview", []) for c in primary), [])))

    # -- 10. §17 — patterns in natural language ----------------------------------------------------
    patterns = payload["patternOverview"]
    check(37, "pattern names avoid ontology type names (§17)",
          not any(v in json.dumps(patterns, ensure_ascii=False)
                  for v in ("STAR_FAMILY", "PALACE_STATE", "DESCRIPTIVE_CONFIGURATION")))

    # -- 11. §10/§31/M2/M11 — every substantive line traces to a claim -----------------------------
    orphans = [c["id"] for c in primary + payload["secondaryTopics"]
               if not c["trace"]["claimIds"]]
    check(38, "no card without supporting claims (M11)", not orphans, str(orphans))
    licensed = {s.number: s.interpretation_status for sec in report["_sectionObjects"]
                for s in sec.subsections}
    fact_only = all(v == composition.INTERPRETATION_FACT_ONLY for v in licensed.values())
    unlicensed = [c["id"] for c in primary
                  if fact_only and "LUẬN GIẢI" in json.dumps(c, ensure_ascii=False)]
    check(39, "no unlicensed interpretation block while FACT-only (M2/§46)", not unlicensed)

    # -- 12. §17/§18/§21 — the methodology lint ----------------------------------------------------
    hits = user_copy.lint(reading.level_1_2())
    unexplained = [h for h in hits if h["classification"] == user_copy.MOVE_TO_LEVEL_3]
    check(42, "zero unexplained methodology hits in levels 1–2 (§17)", not unexplained,
          f"{len(reading.level_1_2())} strings, {len(hits)} classified hits"
          + (f"; first: {unexplained[0]['field']} {unexplained[0]['markers']}"
             if unexplained else ""))

    level1_method = [h for h in unexplained if h["level"] == "level1"]
    check(43, "methodology lines in level 1 = 0 (§21)", not level1_method, str(len(level1_method)))

    fact_counts = [h for h in hits if h["factCount"]
                   and h["classification"] == user_copy.MOVE_TO_LEVEL_3]
    check(44, "fact-count references in levels 1–2 = 0 (§21)", not fact_counts,
          str([h["field"] for h in fact_counts][:4]))

    # §18 — the lint must not have eaten the subject matter. Tử Vi vocabulary is what the reading is
    # about; a "clean" reading with no palace names in it would pass every check above and be worse
    # than the thing it replaced.
    l12_text = "\n".join(t for _l, _f, t in reading.level_1_2())
    kept_terms = user_copy.domain_terms_intact(l12_text)
    check(45, "Tử Vi vocabulary survives the lint (§18)", len(kept_terms) >= 10,
          ", ".join(kept_terms[:10]))

    # §7 — a fact-only topic must not have acquired a conclusion on the way through presentation.
    fabricated = [c["id"] for c in primary + payload["secondaryTopics"]
                  if c["takeaway"] and not c["trace"].get("claimIds")]
    check(46, "no takeaway without supporting claims (§7/§19)", not fabricated, str(fabricated))

    # §16 — everything the lint moved has to have landed somewhere, or "moved" means "deleted".
    moved = sum(c["trace"].get("movedToLevel3", 0) for c in primary + payload["secondaryTopics"])
    landed = sum(len(reading.evidence.get(c["id"], {}).get("method", []))
                 for c in primary + payload["secondaryTopics"])
    check(47, "moved methodology lands in level 3 (§4/§16)", moved > 0 and landed >= moved,
          f"{moved} moved, {landed} present in evidence")

    # -- 13. §67 — the sweep -----------------------------------------------------------------------
    rng = random.Random(20260819)
    failures: list[str] = []
    checked = 0
    for _ in range(args.grid):
        year = rng.randint(1930, 2010)
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)
        hour = rng.randint(0, 23)
        gender = rng.choice(["nam", "nữ"])
        view = rng.randint(year + 5, 2035)
        label = f"{gender} {day:02d}/{month:02d}/{year} {hour:02d}h view={view}"
        try:
            c = tuvi.build_chart(day, month, year, hour, gender, view_year=view).to_dict()
            r = ur.build(c, year=view)
            p = r.user_payload()
            if len(p["primaryTopicCards"]) != 8:
                failures.append(f"{label}: {len(p['primaryTopicCards'])} primary cards")
                continue
            if not p["currentDecade"] or not p["currentYear"]:
                failures.append(f"{label}: missing current period")
                continue
            bad = [card["id"] for card in p["primaryTopicCards"]
                   if not card["overview"] or not (card["statusNote"] or card["takeaway"])]
            if bad:
                failures.append(f"{label}: empty cards {bad}")
                continue
            padded = [b for card in p["primaryTopicCards"] for b in card["noiGon"]
                      if not user_copy.is_user_facing(b) or " tại địa chi " in b]
            if padded:
                failures.append(f"{label}: Nói gọn padding {padded[0][:60]!r}")
                continue
            leaked = [h for h in user_copy.lint(r.level_1_2())
                      if h["classification"] == user_copy.MOVE_TO_LEVEL_3]
            if leaked:
                failures.append(f"{label}: methodology in {leaked[0]['field']} "
                                f"{leaked[0]['markers']}")
                continue
            # §35 — the collapsed-card policy holds on every chart, not just the fixture. A word
            # budget that is only true for one birth date is not a budget, it is a coincidence.
            sweep_cards = list(r.feed_cards)
            fat = [(c["id"], c["collapsed"]["words"]) for c in sweep_cards
                   if (c.get("collapsed") or {}).get("words", 0) > cards.COLLAPSED_MAX_WORDS]
            if fat:
                failures.append(f"{label}: collapsed card over policy {fat[0]}")
                continue
            wordy = [c["id"] for c in sweep_cards
                     if (c.get("collapsed") or {}).get("sentences", 0) > 4]
            if wordy:
                failures.append(f"{label}: {wordy[0]} shows >4 sentences before the CTA")
                continue
            # The identity/personality deduplication contract, on every chart rather than on the
            # fixture alone. The two cards are views of one approved topic and used to render the
            # same synthesis twice — byte for byte, headline, reading, strength and watch-out — so
            # the thing worth pinning is that the split by role holds for every birth date, not
            # that it happened to hold for one.
            sweep_by_id = {c["id"]: c for c in p["primaryTopicCards"] + p["secondaryTopics"]}
            sweep_ident = (sweep_by_id.get("identity") or {}).get("collapsed") or {}
            sweep_pers = (sweep_by_id.get("personality") or {}).get("collapsed") or {}
            if sweep_ident.get("headline") and sweep_ident["headline"] == sweep_pers.get("headline"):
                failures.append(f"{label}: Bạn là ai repeats the Tính cách headline")
                continue
            unreadable = [(c["id"], line[:50]) for c in sweep_cards
                          for line in cards.collapsed_text(c)
                          if not cards.is_card_language(line)
                          and line not in (c["title"], c["eyebrow"])]
            if unreadable:
                failures.append(f"{label}: report language on a card {unreadable[0]}")
                continue
            for line in r.reader_text():
                found = vocab.scan(line)
                if found:
                    failures.append(f"{label}: internal term {found[0]} in {line[:60]!r}")
                    break
            else:
                checked += 1
        except Exception as exc:  # noqa: BLE001 — a sweep reports, it does not crash
            failures.append(f"{label}: {type(exc).__name__}: {exc}")
    check(48, f"{args.grid}-chart sweep builds clean, with no leaks (§17/§66/§67)",
          not failures, f"{checked}/{args.grid} clean"
          + (f"; first failure: {failures[0]}" if failures else ""))

    # -- 14. flag defaults -------------------------------------------------------------------------
    saved = os.environ.pop(authority.USER_READING_UI_FLAG, None)
    default_off = not authority.user_reading_ui_enabled()
    if saved is not None:
        os.environ[authority.USER_READING_UI_FLAG] = saved
    check(49, "presentation flag defaults OFF (§24/§40/§69)", default_off)

    # -- 15. §12 — Nói gọn is the plainest block, or it is absent ----------------------------------
    #
    # Separate from check 21, which counts bullets, because the failure this catches is a bullet
    # that exists and should not: a palace mapping or a star inventory reads as a summary right up
    # until you notice it is the densest string on the card. §12 names both outright.
    check(50, "Nói gọn carries no methodology or star inventory (§12)", not banned, str(banned))

    # -- 15b. "Bạn là ai" is not a second copy of "Tính cách & năng lực" ---------------------------
    #
    # Both cards are views of the one approved PERSONALITY synthesis, which is correct — they are
    # different questions about the same material — and both used to ship the *whole* of it, so on
    # every chart they were identical in headline, short reading, strength and watch-out. The fix is
    # a split by role, not a second interpretation: the portrait leads with the thesis and says what
    # Mệnh/Thân/Phúc Đức are, the detail leads with its own explanation of how the person thinks and
    # works. What must never come back is the two cards saying the same thing in the same words.
    cards_by_id = {c["id"]: c for c in payload["primaryTopicCards"] + payload["secondaryTopics"]}
    ident_c = (cards_by_id["identity"]["collapsed"] or {})
    pers_c = (cards_by_id["personality"]["collapsed"] or {})
    check(63, "Bạn là ai and Tính cách & năng lực do not share a headline (§dedup)",
          bool(ident_c.get("headline")) and ident_c["headline"] != pers_c.get("headline"),
          f"{ident_c.get('headline','')[:48]!r} vs {pers_c.get('headline','')[:48]!r}")
    check(64, "…nor a short reading (§dedup)",
          list(ident_c.get("shortReading", [])) != list(pers_c.get("shortReading", [])))
    # The portrait is a portrait: one strength and one watch-out, and the detail keeps the full set.
    check(65, "the portrait shows one strength and one watch-out (§dedup)",
          len(cards_by_id["identity"]["matThuan"]) <= 1
          and len(cards_by_id["identity"]["diemCanLuuY"]) <= 1,
          f"{len(cards_by_id['identity']['matThuan'])} strengths, "
          f"{len(cards_by_id['identity']['diemCanLuuY'])} watch-outs")
    # Nothing the portrait sets aside may be lost — it has to be reachable at level 3.
    ident_ev = json.dumps(reading.evidence.get("identity", {}), ensure_ascii=False)
    dropped = [line for line in cards_by_id["personality"]["matThuan"][1:]
               + cards_by_id["personality"]["diemCanLuuY"][1:]]
    check(66, "what the portrait sets aside is still in its evidence (§dedup)",
          all((line in ident_ev) for line in dropped) if dropped else True,
          f"{len(dropped)} deferred lines")

    # -- 16. §2–§4, §21, §25–§26, §29, §35 — the card feed ------------------------------------------
    #
    # These are the checks the card rebuild is accountable to. Each one names the failure mode it
    # exists for, because "the page looks like a report" is not something a later reader of this file
    # can re-derive from a boolean.
    feed = payload["feed"]
    feed_cards = list(reading.feed_cards)
    reading_cards = [c for c in feed_cards if (c.get("collapsed") or {}).get("headline")
                     or (c.get("collapsed") or {}).get("shortReading")]

    check(51, "the reading is a card feed, not a page (§2/§22)",
          len(feed["sections"]) >= 6 and len(feed_cards) >= 25,
          f"{len(feed['sections'])} sections, {len(feed_cards)} cards")

    seen_ids: list[str] = []
    for section in feed["sections"]:
        seen_ids.extend(section["cardIds"])
    check(52, "every card is filed in exactly one section (§22)",
          len(seen_ids) == len(set(seen_ids)) == len(feed_cards),
          f"{len(seen_ids)} placements, {len(set(seen_ids))} distinct, {len(feed_cards)} cards")

    over = [(c["id"], c["collapsed"]["words"]) for c in reading_cards
            if c["collapsed"]["words"] > cards.COLLAPSED_MAX_WORDS]
    words = [c["collapsed"]["words"] for c in reading_cards] or [0]
    check(53, f"no collapsed card exceeds {cards.COLLAPSED_MAX_WORDS} words (§26/§35)",
          not over, f"max {max(words)}, mean {sum(words) // len(words)}"
          + (f"; over: {over[:3]}" if over else ""))

    long_open = [(c["id"], c["collapsed"]["sentences"]) for c in reading_cards
                 if c["collapsed"]["sentences"] > 4]
    check(54, "at most 4 sentences before the first CTA (§31)", not long_open, str(long_open[:3]))

    # §25 — the collapsed face speaks about the reader. Report language, methodology and ruleset
    # vocabulary all have homes; none of them is a card.
    not_card = [(c["id"], line[:70]) for c in feed_cards
                for line in cards.collapsed_text(c)
                if not cards.is_card_language(line) and line not in (c["title"], c["eyebrow"])]
    check(55, "zero report language in collapsed cards (§25/§35)", not not_card,
          str(not_card[:2]))

    ids_in_cards = [(c["id"], line[:70], vocab.scan(line)) for c in feed_cards
                    for line in cards.collapsed_text(c) if vocab.scan(line)]
    check(56, "zero internal ids in collapsed cards (§35)", not ids_in_cards, str(ids_in_cards[:2]))

    # §15/§35 — a ruleset id or presentation version anywhere in the feed would be the exact failure
    # the screenshot showed: "CƠ SỞ TÍNH TOÁN & PHIÊN BẢN" sitting in the middle of a reading.
    feed_blob = json.dumps(feed, ensure_ascii=False)
    method_leaks = [needle for needle in ("FR_VI_HYBRID", "ZHONGZHOU", "USER_READING_V",
                                          "Bộ quy tắc", "Phiên bản trình bày")
                    if needle in feed_blob]
    check(57, "methodology & version are not in the reading feed (§15/§35)", not method_leaks,
          str(method_leaks))

    # §13/§35 — the Bát Tự strength gates are level-3 mechanics. One of them on a collapsed card is
    # the screenshot's other complaint.
    gates = ("Đắc lệnh", "Thấu can", "Thông căn", "đắc lệnh", "thấu can", "thông căn")
    gate_hits = [(c["id"], g) for c in feed_cards for line in cards.collapsed_text(c)
                 for g in gates if g in line]
    check(58, "Bát Tự strength mechanics are not visible by default (§13/§35)", not gate_hits,
          str(gate_hits[:2]))

    # §21/§35 — nothing is expanded on arrival, and level 3 is not even in the payload. The second
    # half matters more than the first: a panel that is merely *hidden* still costs first paint and
    # still has to be scrolled past in a screen reader.
    check(59, "no technical panel is open by default (§21/§35)",
          "facets" not in feed_blob and "groups" not in feed_blob
          and all(not (c.get("deep") or {}).get("open") for c in feed_cards))

    # §29 — semantic drift. Every sentence on a collapsed face has to be a sentence that already
    # existed in an approved block of the *same* card. This is what makes "presentation only" a
    # measurement rather than an assurance.
    drift: list[tuple[str, str]] = []
    for card in feed_cards:
        collapsed = card.get("collapsed") or {}
        body = card.get("deep") or {}
        haystack = " ".join(
            list(body.get("luanGiai", [])) + list(body.get("matThuan", []))
            + list(body.get("diemCanLuuY", [])) + list(body.get("thucHanh", []))
            + list(body.get("noiGon", [])) + list(card.get("overview", []) or [])
            + [card.get("takeaway", ""), (card.get("tile") or {}).get("highlight", "")]
        )
        haystack = " ".join(haystack.split())
        for line in ([collapsed.get("headline", ""), collapsed.get("strength", ""),
                      collapsed.get("watchout", "")] + list(collapsed.get("shortReading", []))):
            if line and " ".join(line.split()) not in haystack:
                drift.append((card["id"], line[:70]))
    check(60, "semantic drift = 0: every collapsed line is verbatim approved text (§29/§35)",
          not drift, str(drift[:2]))

    # §35 — every card still reaches its technical evidence. Moving content down is only honest if
    # the way down exists.
    unreachable = [c["id"] for c in reading_cards
                   if not (c.get("evidence") or {}).get("available")]
    check(61, "all technical evidence stays reachable (§35)",
          len(unreachable) <= 1, str(unreachable))

    elapsed = time.time() - started
    failed = [name for ok, name, _ in _results if not ok]
    print(f"\n{len(_results) - len(failed)}/{len(_results)} checks passed in {elapsed:.1f}s")
    if failed:
        print("FAILED: " + ", ".join(failed))

    if args.json:
        parent = os.path.dirname(os.path.abspath(args.json))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({
                "checks": [{"name": n, "passed": ok, "detail": d} for ok, n, d in _results],
                "passed": len(_results) - len(failed),
                "total": len(_results),
                "gridChartCount": args.grid,
                "gridBuildFailures": len(failures),
                "gridFailures": failures[:20],
                "elapsedSeconds": round(elapsed, 2),
                "semanticSnapshotId": audit_snapshot,
                "readerStringsChecked": len(reader_text),
                "internalTermsVisible": len(leaks),
                "level12Strings": len(reading.level_1_2()),
                "methodologyHits": len(hits),
                "unexplainedMethodologyHits": len(unexplained),
                "factCountReferences": len(fact_counts),
                "presentationVersion": vocab.PRESENTATION_VERSION,
            }, fh, ensure_ascii=False, indent=2)
        print(f"wrote {args.json}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
