"""Fate Reader — the Bát Tự reading at **scale**: §34 distinctiveness and §38's 600-chart sweep.

``check_fate_reader_bazi_reading.py`` proves the section is *correct* on a handful of charts: the
cards exist, the levels are right, the cross-check cites both sides, Tử Vi did not move. It is the
right shape of test and it cannot answer two questions that only volume can:

* **§34 — are the readings actually different?** *"Test at least 12 diverse Bát Tự charts… If
  readings are mostly identical: QUALITY_BLOCKED."* A card that renders beautifully and says the
  same thing to everyone passes every structural check ever written, and is worthless. Twelve charts
  is the smallest number at which "mostly identical" is a measurement rather than an impression.
* **§38 — does it build for everyone?** 600 charts, across eighty years of births, both genders and
  every hour. Six charts cannot find the case where a chart has no ten-god group above
  ``WEAKLY_EXPRESSED``, or where the luck run has not started, or where a topic synthesis returns
  nothing — and each of those is a real chart belonging to a real person.

It also covers §9, which arrived with :mod:`fate_reader.bazi_interactions`: the interaction registry
must **not** fire on every chart. That is the section's own opening instruction — *"Do NOT implement
interaction just because two groups both exist"* — and it is a property of the distribution, so it
is measured here rather than asserted on one chart.

    $env:PYTHONIOENCODING = "utf-8"
    python webapp\\tools\\check_fate_reader_bazi_sweep.py
"""

from __future__ import annotations

import itertools
import json
import os
import random
import re
import sys
import time

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_REPO, "webapp"))

from fate_reader import bazi_interactions as bix  # noqa: E402
from fate_reader import bazi_reading as br  # noqa: E402
from fate_reader import bazi_states as bst  # noqa: E402
from fate_reader import product_crosscheck as pcc  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import tuvi  # noqa: E402

OUT = os.environ.get("FR_BAZI_SWEEP_OUT", os.path.join(_REPO, ".bazi_sweep_package"))
os.makedirs(OUT, exist_ok=True)

VIEW_YEAR = 2026
SWEEP_CHARTS = int(os.environ.get("FR_BAZI_SWEEP_N", "600"))

#: §34 — twelve charts spread across the three axes it names: different day masters, different
#: strength verdicts, different ten-god prominence. Ordinary birth dates, not adversarial ones: a
#: distinctiveness test passed only by extreme inputs says nothing about the readings real readers
#: get. The first is §33's main fixture.
DIVERSE = (
    (6, 5, 1987, 10, "nu"),
    (14, 11, 1990, 3, "nam"),
    (2, 2, 1975, 20, "nu"),
    (23, 7, 1968, 6, "nam"),
    (9, 9, 1999, 14, "nu"),
    (30, 12, 1982, 1, "nam"),
    (17, 3, 2001, 18, "nu"),
    (11, 6, 1959, 9, "nam"),
    (28, 8, 1994, 22, "nu"),
    (4, 4, 1971, 12, "nam"),
    (21, 10, 2005, 5, "nu"),
    (15, 1, 1963, 16, "nam"),
)

#: §5/§30 — what may never appear on a collapsed card. The strength gates by name, a rule id, a
#: ruleset version, a raw prominence constant.
MECHANICS = (
    (r"Đắc lệnh|Đắc địa|Đắc thế|Thấu can|Thông căn", "strength-gate-named"),
    (r"\bBPR_[A-Z0-9_]+|\bBPX_[A-Z0-9_]+|\bPR_BAZI_[A-Z0-9_]+", "rule-id"),
    (r"BAZI_[A-Z_]+_v\d|FR_BAZI_[A-Z_]+", "ruleset-version"),
    (r"\bPROMINENT\b|\bABSENT_OR_MINIMAL\b|\bWEAKLY_EXPRESSED\b", "prominence-constant"),
)

#: §2 — a dụng thần **claim**, matched per sentence and only outside a denial.
#:
#: The distinction is the whole test. §2 asks for two things a substring scan cannot both satisfy:
#: publish no Dụng/Hỷ/Kỵ conclusion, *and* tell the reader the gate is closed rather than silently
#: omitting it. The engine's own note therefore says "…không kết luận dụng thần / hỷ thần / kỵ thần",
#: which a substring scan reports as a leak — and the tempting repair is deleting the sentence, i.e.
#: passing the test by removing the disclosure the test exists to protect.
DUNG_THAN_CLAIM = (r"dụng thần", r"hỷ thần", r"kỵ thần", r"hành (?:hỷ|kỵ|dụng)",
                   r"nên dùng hành", r"hành cần dùng")
DENIAL = (r"không kết luận", r"chưa kết luận", r"chưa mở", r"chưa có", r"không công bố",
          r"không suy ra", r"NOT_READY", r"tệ hơn là không có", r"không phải kết luận",
          r"chưa đủ")

#: §10 — a classical-structure claim.
CLASSICAL_CLAIM = (r"cách cục là", r"thuộc cách\b", r"格局", r"chính cách\b", r"biến cách\b")


def _chart(spec):
    dd, mm, yy, hh, gender = spec
    return tuvi.build_chart(dd, mm, yy, hh, gender, VIEW_YEAR).to_dict()


def _claims(text: str, patterns) -> list:
    """Patterns matched per sentence, skipping sentences that deny the thing they name."""
    hits = []
    for sentence in re.split(r"(?<=[.!?;])\s+|\n", text):
        if not sentence.strip():
            continue
        if any(re.search(marker, sentence, re.IGNORECASE) for marker in DENIAL):
            continue
        for pattern in patterns:
            if re.search(pattern, sentence, re.IGNORECASE) and pattern not in hits:
                hits.append(pattern)
    return hits


def _collapsed_text(reading: dict) -> str:
    out = []
    for card in reading.get("cards") or ():
        collapsed = card.get("collapsed") or {}
        out += [card.get("title", ""), card.get("eyebrow", ""), collapsed.get("headline", ""),
                collapsed.get("strength", ""), collapsed.get("watchout", "")]
        out += list(collapsed.get("shortReading") or [])
    return "\n".join(t for t in out if t)


def _card_body(reading: dict, card_id: str) -> str:
    card = next((c for c in (reading.get("cards") or ()) if c.get("id") == card_id), None)
    if card is None:
        return ""
    collapsed = card.get("collapsed") or {}
    return "\n".join([collapsed.get("headline", "")]
                     + list(collapsed.get("shortReading") or [])
                     + [collapsed.get("strength", ""), collapsed.get("watchout", "")])


CHECKS: list = []


def check(number: int, title: str, ok: bool, detail="") -> bool:
    CHECKS.append({"n": number, "title": title, "pass": bool(ok), "detail": detail})
    mark = "PASS" if ok else "FAIL"
    line = f"[{mark}] {number} {title}"
    if detail != "":
        line += f" — {detail}"
    print(line)
    return bool(ok)


def main() -> int:
    started = time.time()
    charts = [_chart(spec) for spec in DIVERSE]
    readings = [br.build(c) for c in charts]
    states = [bst.bazi_states(c) for c in charts]

    # --- §34 distinctiveness ---------------------------------------------------------------------
    surfaces = {"overview": br.CARD_OVERVIEW, "personality": "bazi-personality",
                "career": "bazi-career", "finance": "bazi-finance", "period": br.CARD_PERIOD}
    distinct = {}
    for name, card_id in surfaces.items():
        bodies = [b for b in (_card_body(r, card_id) for r in readings) if b]
        unique = len(set(bodies))
        ratio = unique / len(bodies) if bodies else 0.0
        pairs = list(itertools.combinations(bodies, 2))
        distinct[name] = {"charts": len(bodies), "unique": unique,
                          "uniqueRatio": round(ratio, 3),
                          "identicalPairs": sum(1 for a, b in pairs if a == b)}

    ok = True
    number = itertools.count(1)
    for name, data in distinct.items():
        # "Mostly identical" is §34's block condition. Half the charts sharing one body is mostly
        # identical by any reading of the word, so a clear majority must be distinct.
        ok &= check(next(number), f"§34 {name} readings are not mostly identical",
                    data["uniqueRatio"] >= 0.5,
                    f"{data['unique']}/{data['charts']} distinct ({data['uniqueRatio']})")

    ok &= check(next(number), "§34 the twelve charts really are diverse",
                len({s["dayMaster"]["stem"] for s in states}) >= 6
                and len({s["dayMaster"]["strengthVerdict"] for s in states}) >= 2
                and len({tuple(s["structure"]["leadGroups"]) for s in states}) >= 4,
                f"{len({s['dayMaster']['stem'] for s in states})} nhật chủ, "
                f"{len({s['dayMaster']['strengthVerdict'] for s in states})} thế, "
                f"{len({tuple(s['structure']['leadGroups']) for s in states})} cấu trúc dẫn")

    # --- §9 the interaction registry ---------------------------------------------------------------
    fired = [bix.evaluate(c, s) for c, s in zip(charts, states)]
    counts = [len(f) for f in fired]
    ok &= check(next(number), "§9 interactions do not fire on every chart",
                min(counts) < len(bix.RULES),
                f"per chart: {counts} of {len(bix.RULES)} rules")
    ok &= check(next(number), "§9 every interaction that fires cleared both thresholds",
                all(bst.PROMINENCE_RANK[f.left_prominence] >= bix.MIN_RANK
                    and bst.PROMINENCE_RANK[f.right_prominence] >= bix.MIN_RANK
                    for group in fired for f in group))
    ok &= check(next(number), "§9 every rule declares a condition, a limitation and three phrasings",
                all(r.condition_vi and r.limitations_vi
                    and all(r.meaning_vi.get(e) for e in bix.EMPHASES)
                    for r in bix.RULES.values()),
                f"{len(bix.RULES)} rules")
    ok &= check(next(number), "§10 an interaction is BAZI_PRODUCT_INTERACTION, not a classical structure",
                all(r.kind == bix.INTERACTION_KIND
                    and r.structure_note == bst.STRUCTURE_NOT_CLASSICAL
                    for r in bix.RULES.values())
                and all(_claims("\n".join(br.reader_text(r)), CLASSICAL_CLAIM) == []
                        for r in readings))
    ok &= check(next(number), "§9 the emphasis really varies across charts",
                len({f.emphasis for group in fired for f in group}) >= 2,
                sorted({f.emphasis for group in fired for f in group}))

    # --- §5/§2/§35 over all twelve --------------------------------------------------------------
    mech = []
    for reading in readings:
        mech += [name for pattern, name in MECHANICS
                 if re.search(pattern, _collapsed_text(reading), re.IGNORECASE)]
    ok &= check(next(number), "§5 no strength mechanics on any collapsed card", not mech, sorted(set(mech)))

    leaks = []
    for reading in readings:
        leaks += _claims("\n".join(br.reader_text(reading)), DUNG_THAN_CLAIM)
    ok &= check(next(number), "§2 no dụng thần claim outside a denial", not leaks, sorted(set(leaks)))
    ok &= check(next(number), "§2 the gate is still disclosed rather than silently omitted",
                all(any(re.search(r"dụng thần", t, re.IGNORECASE) for t in br.reader_text(r))
                    for r in readings))

    bad = []
    for reading in readings:
        bad += pi._scan("\n".join(br.reader_text(reading)),  # noqa: SLF001
                        pi.FORBIDDEN_ABSOLUTES + pi.FORBIDDEN_SUBJECTS)
    ok &= check(next(number), "§35 no forbidden language anywhere a reader can see", not bad, sorted(set(bad)))

    # --- §38 the sweep ----------------------------------------------------------------------------
    rng = random.Random(20260820)
    built = 0
    failures = []
    period_card = 0
    year_card = 0
    empty_interactions = 0
    verdicts = {v: 0 for v in pcc.VERDICTS}
    sweep_started = time.time()
    for _ in range(SWEEP_CHARTS):
        yy, mm, dd = rng.randint(1940, 2015), rng.randint(1, 12), rng.randint(1, 28)
        hh, gender = rng.randint(0, 23), rng.choice(("nam", "nu"))
        try:
            chart = tuvi.build_chart(dd, mm, yy, hh, gender, VIEW_YEAR).to_dict()
            reading = br.build(chart)
            built += 1
            ids = reading.get("cardIds") or []
            if br.CARD_PERIOD in ids:
                period_card += 1
            if br.CARD_YEAR in ids:
                year_card += 1
            if not reading.get("interactions"):
                empty_interactions += 1
            # §32 — the comparison must not crash when one side has no signal, which on a random
            # chart is the *common* case rather than an edge one.
            for cc in pcc.crosscheck_all(chart).values():
                verdicts[cc.verdict] += 1
        except Exception as exc:  # noqa: BLE001 — the sweep's whole job is to catch anything
            failures.append({"birth": [dd, mm, yy, hh, gender],
                             "error": f"{type(exc).__name__}: {exc}"})
    sweep_seconds = round(time.time() - sweep_started, 1)

    ok &= check(next(number), f"§38 every one of {SWEEP_CHARTS} charts builds a Bát Tự reading",
                built == SWEEP_CHARTS and not failures,
                f"{built}/{SWEEP_CHARTS} in {sweep_seconds}s"
                + (f", first failure {failures[0]}" if failures else ""))
    ok &= check(next(number), "§38 the current luck pillar resolves where applicable",
                period_card > 0, f"{period_card}/{SWEEP_CHARTS}")
    ok &= check(next(number), "§38 the viewing year resolves", year_card > 0, f"{year_card}/{SWEEP_CHARTS}")
    ok &= check(next(number), "§38 the cross-check survives one side having no signal",
                verdicts[pcc.VERDICT_NO_CLEAR_SIGNAL] > 0, verdicts)
    ok &= check(next(number), "§9 a chart with no licensed interaction is a normal answer",
                empty_interactions > 0, f"{empty_interactions}/{SWEEP_CHARTS} charts fire none")

    report = {
        "checks": CHECKS,
        "passed": sum(1 for c in CHECKS if c["pass"]),
        "total": len(CHECKS),
        "distinctiveness": distinct,
        "diverseCharts": [list(s) for s in DIVERSE],
        "dayMasters": [s["dayMaster"]["stem"] for s in states],
        "strengths": [s["dayMaster"]["strengthVerdict"] for s in states],
        "leadGroups": [s["structure"]["leadGroups"] for s in states],
        "interactionsPerChart": counts,
        "interactionRegistry": bix.registry_report(),
        "sweep": {"charts": SWEEP_CHARTS, "built": built, "failures": failures[:20],
                  "periodCard": period_card, "yearCard": year_card,
                  "chartsWithNoInteraction": empty_interactions,
                  "crosscheckVerdicts": verdicts, "seconds": sweep_seconds},
        "seconds": round(time.time() - started, 1),
    }
    with open(os.path.join(OUT, "bazi_sweep_results.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)

    print(f"\n{report['passed']}/{report['total']} checks passed in {report['seconds']}s")
    print(f"Package: {OUT}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
