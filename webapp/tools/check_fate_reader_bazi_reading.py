"""Check the Bát Tự **reading integration** — the three gaps §23–§32 left open.

Run::

    python webapp\\tools\\check_fate_reader_bazi_reading.py

Scope, and why it is this scope
===============================

`check_fate_reader_bazi.py` already proves the Bát Tự *interpretation* is sound: the registry, the
technical states, the §41 boundary rules and the §10 Dụng Thần gate. None of that is repeated here.
This file checks the three things that shipped *without*, each of which fails silently:

1. **§23/§24 — the reading is reachable.** ``POST /api/bazi-reading`` served a complete Bát Tự
   reading and no page called it, so a reader met the old door and nothing else. From the reader's
   side an interpretation nobody can navigate to is indistinguishable from one that was never
   written, and no existing check could tell the two apart.
2. **§26–§28 — time.** There was no luck-pillar and no annual reading at all, and §28's "the Bát Tự
   clock is its own" is the kind of invariant that is only ever broken by someone being helpful.
3. **§29–§32 — the cross-check.** It still compared five small ten-god-group readings, so it
   answered ``NO_CLEAR_SIGNAL`` almost everywhere while a full second opinion sat unused.

The distribution check is the one worth explaining
==================================================

Check 20 asserts that no single verdict takes more than half of all cross-checks over a sweep. That
is not a style rule. A comparison that answers the same way every time carries no information
whatever its answer is, and it is *easy* to build: with both sides declaring several dimensions from
one closed vocabulary, "do they overlap at all?" is close to arithmetically guaranteed to be yes.
Measured at a threshold of one shared dimension, `REINFORCES` took nine of ten topics on the
reference chart. §30 says do not force agreement; this check is that sentence made executable.
"""

from __future__ import annotations

import collections
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import bazi_periods as bpd  # noqa: E402
from fate_reader import bazi_reading as br  # noqa: E402
from fate_reader import bazi_states as bst  # noqa: E402
from fate_reader import cards  # noqa: E402
from fate_reader import product_crosscheck as pc  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_safety as safety  # noqa: E402
from fate_reader import tuvi  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

SWEEP: tuple[tuple[int, int, int, int, str], ...] = (
    (6, 5, 1987, 10, "nữ"),
    (14, 2, 1990, 7, "nam"),
    (3, 11, 1978, 22, "nữ"),
    (28, 7, 2001, 15, "nam"),
    (9, 9, 1965, 4, "nữ"),
    (21, 1, 1995, 12, "nam"),
)

PASSED = 0
FAILED: list[str] = []


def check(num: int, title: str, ok: bool, detail: str = "") -> bool:
    global PASSED
    print(f"[{'PASS' if ok else 'FAIL'}] {num:02d} {title}" + (f" — {detail}" if detail else ""))
    if ok:
        PASSED += 1
    else:
        FAILED.append(f"{num:02d} {title}")
    return ok


def chart_for(day, month, year, hour, gender, view=2026) -> dict:
    return tuvi.build_chart(day, month, year, hour, gender, view).to_dict()


def fixture_chart() -> dict:
    return chart_for(FIXTURE["day"], FIXTURE["month"], FIXTURE["year"], FIXTURE["hour"],
                     FIXTURE["gender"], FIXTURE["viewYear"])


def main() -> int:
    started = time.time()
    chart = fixture_chart()
    section = br.build(chart)
    reading = ur.build(chart, year=2026)
    payload = reading.user_payload()

    # -- 1. §23/§24 — the reading is in the feed a reader actually uses ----------------------------
    sections = {s["id"]: s for s in payload["feed"]["sections"]}
    check(1, "the Bát Tự reading is a section of the reading feed (§23)",
          br.SECTION_ID in sections, str(list(sections)))
    check(2, "its cards ship in the payload the page already fetches (§23)",
          len(sections.get(br.SECTION_ID, {}).get("cardIds", [])) >= 8,
          f"{len(sections.get(br.SECTION_ID, {}).get('cardIds', []))} cards")
    feed_ids = {c["id"] for c in payload["feed"]["cards"]}
    check(3, "every card named by the section is really in the feed (§23)",
          all(cid in feed_ids for cid in sections.get(br.SECTION_ID, {}).get("cardIds", [])))
    check(4, "baziAccess reports the reading as available (§23)",
          payload["baziAccess"]["available"] and len(payload["baziAccess"]["cards"]) >= 8)

    feed_cards = [c for c in payload["feed"]["cards"] if c["id"].startswith("bazi-")]
    check(5, "every card has a headline, one strength and one watch-out (§23)",
          all(c["collapsed"]["headline"] and c["collapsed"]["strength"]
              and c["collapsed"]["watchout"] for c in feed_cards))
    check(6, "no collapsed card exceeds the card budget (§26/§35)",
          all(c["collapsed"]["words"] <= cards.COLLAPSED_MAX_WORDS for c in feed_cards),
          f"max {max((c['collapsed']['words'] for c in feed_cards), default=0)}")

    # §29 — semantic drift. Every collapsed line has to exist verbatim in that card's own body,
    # which is what makes "presentation only" a measurement rather than an assurance.
    drift = []
    for card in feed_cards:
        collapsed = card.get("collapsed") or {}
        body = card.get("deep") or {}
        hay = " ".join(" ".join(body.get(k, []) or []) for k in
                       ("luanGiai", "matThuan", "diemCanLuuY", "thucHanh", "noiGon"))
        hay = " ".join(hay.split())
        for line in ([collapsed.get("headline", ""), collapsed.get("strength", ""),
                      collapsed.get("watchout", "")] + list(collapsed.get("shortReading", []))):
            if line and " ".join(line.split()) not in hay:
                drift.append((card["id"], line[:60]))
    check(7, "semantic drift = 0: every collapsed line is verbatim approved text (§29)",
          not drift, str(drift[:2]))

    # §33 — a feed of cards that all open the same way is one card printed nine times.
    openings = [(c["collapsed"].get("shortReading") or [""])[0] for c in feed_cards]
    check(8, "no two cards open with the same sentence (§33)",
          len(set(openings)) == len(openings),
          f"{len(set(openings))} distinct of {len(openings)}")

    # -- 2. §5/§25 — the disclosure levels ---------------------------------------------------------
    overview = next((c for c in feed_cards if c["id"] == br.CARD_OVERVIEW), None)
    check(9, "the overview is the first Bát Tự card (§5)",
          bool(overview) and sections[br.SECTION_ID]["cardIds"][0] == br.CARD_OVERVIEW)
    gates = ("Đắc lệnh", "Thấu can", "Thông căn", "Đắc địa", "score")
    face = " ".join(cards.collapsed_text(overview or {}))
    check(10, "the overview does not lead with the strength mechanics (§5)",
          not any(g in face for g in gates), face[:70])
    check(11, "it names the day master and the state in words (§5)",
          bool(overview) and "Nhật chủ" in overview["eyebrow"]
          and any(w in overview["eyebrow"] for w in ("vượng", "nhược")),
          (overview or {}).get("eyebrow", ""))
    check(12, "level 3 is offered on every card (§25)",
          all(c["evidence"]["available"] for c in feed_cards))
    blob = str(payload)
    check(13, "level 3 is not in the level-1 payload (§21/M3)",
          "'groups'" not in blob and "'facets'" not in blob)
    basis = reading.evidence_payload(br.CARD_OVERVIEW)
    check(14, "level 3 is reachable through the existing evidence route (§25)",
          basis is not None and bool(basis.get("groups")),
          ", ".join(g["title"] for g in (basis or {}).get("groups", [])))
    check(15, "the gates live there, in full (§8/§25)",
          any("Đắc lệnh" in line for g in (basis or {}).get("groups", []) for line in g["lines"]))
    check(16, "level 3 renders no rule ids or state ids (§35)",
          not any(tok in line for g in (basis or {}).get("groups", [])
                  for line in g["lines"] for tok in ("BPR_", "_v1", "PROMINENT", "ABSENT")))

    # -- 3. §26–§28 — the periods ------------------------------------------------------------------
    periods = bpd.periods(chart)
    check(17, "the current Bát Tự luck pillar is interpreted (§26)",
          periods["period"] is not None and not periods["period"].is_empty
          and bool(periods["period"].explanation),
          periods["period"].name if periods["period"] else "")
    check(18, "the viewing year is interpreted in that context (§27)",
          periods["year"] is not None and not periods["year"].is_empty,
          periods["year"].name if periods["year"] else "")
    pillar = bpd.current_luck_pillar(chart)
    start_age = float((pillar or {}).get("startAge") or 0.0)
    check(19, "the Bát Tự clock keeps its own boundaries (§28)",
          pillar is not None and abs(start_age - round(start_age)) > 0.01,
          f"startAge={start_age} against {len(chart.get('daiVan') or ())} Tử Vi đại vận")
    check(20, "a period emphasises and never predicts (§26/§27)",
          all(bool(p.limitations) and all("sẽ xảy ra" not in line for line in p.explanation)
              for p in periods.values() if p))
    check(21, "both period cards are in the feed (§23)",
          {br.CARD_PERIOD, br.CARD_YEAR} <= feed_ids)

    # -- 4. §29–§32 — the cross-check ---------------------------------------------------------------
    verdicts = {t: x.verdict for t, x in pc.crosscheck_all(chart).items()}
    check(22, "the cross-check speaks for most topics rather than staying silent (§32)",
          sum(1 for v in verdicts.values() if v != pc.VERDICT_NO_CLEAR_SIGNAL) >= 7, str(verdicts))
    check(23, "it cites both sides whenever it is not silent (§30)",
          all(x.tuvi_rule_ids and x.bazi_rule_ids for x in pc.crosscheck_all(chart).values()
              if x.verdict != pc.VERDICT_NO_CLEAR_SIGNAL))
    check(24, "the Bát Tự side of the comparison is the real policy, not the legacy stub (§29)",
          any(any(rid.startswith("BPR_") for rid in x.bazi_rule_ids)
              for x in pc.crosscheck_all(chart).values()))

    tally: collections.Counter = collections.Counter()
    for day, month, year, hour, gender in SWEEP:
        for x in pc.crosscheck_all(chart_for(day, month, year, hour, gender)).values():
            tally[x.verdict] += 1
    total = sum(tally.values())
    top = tally.most_common(1)[0] if tally else ("", 0)
    check(25, "no single verdict dominates the comparison (§30 — do not force agreement)",
          total and top[1] <= total * 0.5, f"{dict(tally)}; top {top[0]} {top[1]}/{total}")
    check(26, "all four verdicts are reachable (§30)", len(tally) == 4, str(sorted(tally)))

    # §32 — the placeholder is no longer the product's answer about Bát Tự.
    section_text = " ".join(br.reader_text(section)) + " " + payload["baziAccess"]["lede"]
    check(27, "the Bát Tự section no longer says the two systems are merely viewed in parallel (§32)",
          "được xem song song" not in section_text)

    # -- 5. §39 — safety, over the surface this change actually added --------------------------------
    violations = []
    for line in br.reader_text(section):
        violations.extend(safety.blocked_subjects(line))
        violations.extend(safety.unsupported_certainty(line))
    for period in periods.values():
        if not period:
            continue
        for line in (period.explanation + period.opportunities + period.pressures
                     + period.practical_expression + period.limitations):
            violations.extend(safety.blocked_subjects(line))
            violations.extend(safety.unsupported_certainty(line))
    check(28, "no blocked subject and no unsupported certainty in the new surface (§39)",
          not violations, str([v.category for v in violations[:3]]))

    # -- 6. §40 — the Tử Vi side has not drifted -----------------------------------------------------
    tuvi_firings = [f.rule_id for f in pi.evaluate(chart)]
    dai_van_before = [(d.get("index"), d.get("startAge")) for d in chart.get("daiVan") or ()]
    br.build(chart)
    ur.build(chart, year=2026)
    check(29, "Tử Vi firings are unchanged by building the Bát Tự section (§40)",
          [f.rule_id for f in pi.evaluate(chart)] == tuvi_firings, f"{len(tuvi_firings)} firings")
    check(30, "Tử Vi PeriodRefs are unchanged (§40)",
          [(d.get("index"), d.get("startAge")) for d in chart.get("daiVan") or ()]
          == dai_van_before, f"{len(dai_van_before)} đại vận")

    # -- 7. determinism, and honest degradation ------------------------------------------------------
    check(31, "the section is deterministic and needs no model (§38)",
          br.reader_text(br.build(fixture_chart())) == br.reader_text(br.build(fixture_chart())))
    broken = ur._bazi_access({})
    check(32, "a chart the section cannot read degrades instead of raising",
          isinstance(broken, dict) and not broken["available"] and bool(broken["note"]),
          broken.get("note", "")[:60])
    check(33, "the Dụng Thần gate is still reported to the reader (§10)",
          str((section.get("dungThan") or {}).get("verdict") or "") == bst.DUNG_THAN_NOT_READY
          and any(bst.DUNG_THAN_NOT_READY not in t and "dụng thần" in t.lower()
                  for t in br.reader_text(section)),
          str((section.get("dungThan") or {}).get("verdict") or ""))

    elapsed = time.time() - started
    print(f"\n{PASSED}/{PASSED + len(FAILED)} checks passed in {elapsed:.1f}s")
    if FAILED:
        print("FAILED: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
