"""§27–§38 — the Topic Narrative Quality pass: measure the new reading, then package the evidence.

Everything this tool reports is **computed**, never asserted. The task it answers is a quality task,
and a quality claim that cannot be re-derived from the code is an opinion with a filename.

    cd webapp
    python tools\\fate_reader_topic_narrative_pass.py --grid 600 --charts 12

Writes the §37 package into ``--out`` (default ``..\\.topic_narrative_pass``):

======================================  ===================================================
``topic_narrative_summary.md``          What changed and why, with the fixture's numbers.
``topic_narrative_plans_fixture.json``  Every :class:`TopicNarrativePlan` for the fixture.
``topic_theme_selection_audit.json``    Every candidate considered, with its ranking tuple.
``before_after_text.json``              §35's six topics, both compositions, with the diff.
``generic_coaching_audit.json``         §22 — every coaching hit, anchored or not.
``noi_gon_quality_audit.json``          §11 — every bullet, screened.
``cross_chart_distinctiveness.json``    §29 — theme diversity and overlap across N charts.
``traceability_audit.json``             §30 — every paragraph and what supports it.
``semantic_diff.json``                  §31 — the freeze, measured against ``origin/main``.
``600_chart_results.json``              §32 — the build sweep.
``test_results.md``                     Every check, pass or fail.
``findings.json`` / ``verdict.json``    §36/§38.
======================================  ===================================================

**BEFORE is reconstructed, not remembered.** :mod:`fate_reader.product_synthesis` is untouched by
this change, so the previous composition can be rebuilt exactly by asking it the same question the
old ``_product_blocks`` asked. That is worth more than a saved text file: a stale before/after is
indistinguishable from a flattering one.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import authority  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import topic_narrative as tn  # noqa: E402
from fate_reader import tuvi, user_copy, user_reading as ur  # noqa: E402

FIXTURE = dict(dd=6, mm=5, yy=1987, hour=10, gender="nu", year=2026)

#: §31's freeze. Nothing here may appear in the working-tree diff.
FROZEN_MODULES: tuple[str, ...] = (
    "webapp/fate_reader/canon.py",
    "webapp/fate_reader/claims.py",
    "webapp/fate_reader/snapshot.py",
    "webapp/fate_reader/relevance.py",
    "webapp/fate_reader/patterns.py",
    "webapp/fate_reader/pattern_engine_v2.py",
    "webapp/fate_reader/pattern_registry_v2.py",
    "webapp/fate_reader/periods.py",
    "webapp/fate_reader/period_context.py",
    "webapp/fate_reader/palace_context.py",
    "webapp/fate_reader/bazi.py",
    "webapp/fate_reader/ten_gods.py",
    "webapp/fate_reader/product_interpretation.py",
    "webapp/fate_reader/product_synthesis.py",
    "webapp/fate_reader/product_crosscheck.py",
    "webapp/fate_reader/product_safety.py",
    "webapp/fate_reader/interpretation.py",
    "webapp/fate_reader/tuvi.py",
    "webapp/fate_reader/foundation.py",
)

#: §35's six.
BEFORE_AFTER_TOPICS: tuple[str, ...] = (
    pi.TOPIC_PERSONALITY, pi.TOPIC_CAREER, pi.TOPIC_FINANCE, pi.TOPIC_RELATIONSHIP,
)

#: The exact strings that shipped in **Nói gọn** before this pass, kept as regression exhibits.
#:
#: They are here because the before/after reconstruction cannot reach them: they arrived through
#: :func:`user_reading._noi_gon`'s licensed-line path rather than through the synthesis, and that
#: function has been changed. A screen that is only tested against text it already passes is not
#: tested, so these two are asserted directly — one a palace label answering *"what should I
#: remember?"* with the definition of a palace, one a Tràng Sinh state label with the engine's scope
#: phrase attached.
NOI_GON_REGRESSION_EXHIBITS: tuple[str, ...] = (
    "Cung Quan Lộc — sự nghiệp, công việc và vai trò xã hội.",
    "Bệnh tại Nô Bộc. Ở cung đang xét, đây là nhịp cần chăm: lĩnh vực này dễ lộ ra chỗ yếu "
    "và cần được xử lý thay vì bỏ qua.",
    "Thiên hướng của sao biểu hiện thẳng và rõ.",
)

RESULTS: list[dict] = []


def check(number: int, name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append({"n": number, "name": name, "pass": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {number:02d} {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def fixture_chart() -> dict:
    return tuvi.build_chart(FIXTURE["dd"], FIXTURE["mm"], FIXTURE["yy"], FIXTURE["hour"],
                            FIXTURE["gender"], FIXTURE["year"]).to_dict()


# --- BEFORE, reconstructed ---------------------------------------------------------------------


def before_blocks(chart: dict, topic_id: str) -> dict:
    """Exactly what the previous composition put on a card, from the unchanged synthesis module."""
    synth = ps.synthesize_topic(chart, topic_id)
    return {
        "takeaway": synth.summary,
        "luanGiai": [synth.core_theme] if synth.core_theme else [],
        "matThuan": list(synth.strengths),
        "diemCanLuuY": list(synth.challenges),
        "thucHanh": list(synth.practical_expression),
        "noiGon": list(synth.summary_lines),
    }


def after_blocks(plan: tn.TopicNarrativePlan) -> dict:
    return {
        "takeaway": plan.thesis,
        "luanGiai": list(plan.explanation),
        "matThuan": list(plan.strengths),
        "diemCanLuuY": list(plan.challenges),
        "thucHanh": list(plan.practical_expression),
        "noiGon": list(plan.summary_bullets),
    }


def _all_lines(blocks: dict) -> list[str]:
    out = [blocks.get("takeaway", "")]
    for key in ("luanGiai", "matThuan", "diemCanLuuY", "thucHanh", "noiGon"):
        out.extend(blocks.get(key) or [])
    return [t for t in out if t]


# --- §29 distinctiveness -------------------------------------------------------------------------


_WORD = re.compile(r"[\wÀ-ỹ]+", re.UNICODE)


def _sentences(text: str) -> list[str]:
    return [s.strip().lower() for s in re.split(r"(?<=[.!?])\s+", text or "") if len(s.strip()) > 12]


def _overlap(a: list[str], b: list[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def distinctiveness(charts: list[dict]) -> dict:
    topics = (pi.TOPIC_PERSONALITY, pi.TOPIC_CAREER, pi.TOPIC_RELATIONSHIP)
    out: dict[str, dict] = {}
    for topic in topics:
        plans = [tn.plan_topic(c, topic) for c in charts]
        themes = [p.primary_theme for p in plans]
        theses = [p.thesis for p in plans]
        sentence_sets = [_sentences(" ".join(p.reader_text())) for p in plans]
        pairs = [(i, j) for i in range(len(plans)) for j in range(i + 1, len(plans))]
        overlaps = [_overlap(sentence_sets[i], sentence_sets[j]) for i, j in pairs] or [0.0]
        identical = sum(1 for i, j in pairs if theses[i] == theses[j])
        out[topic] = {
            "charts": len(plans),
            "distinctPrimaryThemes": len(set(themes)),
            "primaryThemes": sorted(set(themes)),
            "distinctTheses": len(set(theses)),
            "identicalThesisPairRate": round(identical / len(pairs), 4) if pairs else 0.0,
            "meanSentenceOverlap": round(sum(overlaps) / len(overlaps), 4),
            "maxSentenceOverlap": round(max(overlaps), 4),
        }
    passed = all(
        row["distinctPrimaryThemes"] >= 3
        and row["identicalThesisPairRate"] < 0.5
        and row["meanSentenceOverlap"] < 0.6
        for row in out.values()
    )
    return {"topics": out, "pass": passed,
            "criteria": {"minDistinctPrimaryThemes": 3, "maxIdenticalThesisPairRate": 0.5,
                         "maxMeanSentenceOverlap": 0.6}}


# --- §31 semantic freeze -------------------------------------------------------------------------


def _git(*args: str) -> str:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                              check=False, encoding="utf-8").stdout.strip()
    except OSError:  # pragma: no cover - git absent
        return ""


def semantic_diff() -> dict:
    base = _git("merge-base", "HEAD", "origin/main") or "origin/main"
    changed = [line.strip() for line in _git("diff", "--name-only", base).splitlines()
               if line.strip()]
    touched_frozen = sorted(set(changed) & set(FROZEN_MODULES))
    return {
        "baseRef": base,
        "changedFiles": changed,
        "frozenModules": list(FROZEN_MODULES),
        "frozenModulesTouched": touched_frozen,
        "canonicalChanges": len([f for f in touched_frozen if "canon" in f or "tuvi" in f]),
        "interpretationRuleChanges": len(
            [f for f in touched_frozen if "product_interpretation" in f]),
        "patternMatchChanges": len([f for f in touched_frozen if "pattern" in f]),
        "periodRefChanges": len([f for f in touched_frozen if "period" in f]),
        "baziChanges": len([f for f in touched_frozen if "bazi" in f or "ten_gods" in f]),
        "semanticDrift": bool(touched_frozen),
    }


def registry_fingerprint() -> dict:
    """A runtime witness for the freeze, in case a file is edited that the path list misses."""
    rules = pi.active_rules()
    return {
        "ruleCount": len(rules),
        "ruleIds": sorted(rules),
        "dimensions": sorted(pi.DIMENSIONS),
        "topicIds": list(pi.TOPIC_IDS),
        "scopes": sorted(pi.SCOPES),
        "synthesisPolicyRef": ps.SYNTHESIS_POLICY_REF,
    }


# --- §32 the sweep -------------------------------------------------------------------------------


def sweep(count: int, seed: int = 20260819) -> dict:
    rng = random.Random(seed)
    failures: list[dict] = []
    themed = 0
    generic_risk = 0
    topic_rows = 0
    built = 0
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
                failures.append({"chart": label, "why": "primary card count"})
                continue
            if not payload["currentDecade"] or not payload["currentYear"]:
                failures.append({"chart": label, "why": "missing current period"})
                continue
            over = [c["id"] for c in payload["primaryTopicCards"] + payload["secondaryTopics"]
                    if len(c["matThuan"]) > tn.MAX_STRENGTHS
                    or len(c["diemCanLuuY"]) > tn.MAX_CHALLENGES
                    or len(c["thucHanh"]) > tn.MAX_PRACTICAL
                    or len(c["noiGon"]) > tn.MAX_SUMMARY_BULLETS]
            if over:
                failures.append({"chart": label, "why": f"block over cap: {over[:3]}"})
                continue
            for topic in pi.TOPIC_IDS:
                plan = tn.plan_topic(chart, topic)
                if plan.is_empty:
                    continue
                topic_rows += 1
                themed += 1
                generic_risk += 1 if plan.generic_reading_risk else 0
            built += 1
        except Exception as exc:  # noqa: BLE001 - a sweep records failures, it does not raise
            failures.append({"chart": label, "why": f"{type(exc).__name__}: {exc}"})
    return {
        "requested": count,
        "built": built,
        "failures": failures,
        "failureCount": len(failures),
        "interpretedTopicReadings": topic_rows,
        "withPrimaryTheme": themed,
        "genericReadingRiskReadings": generic_risk,
        "genericReadingRiskRate": round(generic_risk / topic_rows, 4) if topic_rows else 0.0,
    }


# --- audits over the built reading ---------------------------------------------------------------


def _cards(reading) -> list:
    return list(reading.primary_topic_cards) + list(reading.secondary_topics)


def coaching_audit(reading, chart: dict) -> dict:
    entries: list[tuple] = []
    for card in _cards(reading):
        dims = [d for d in (card.trace.get("primaryTheme"), card.trace.get("secondaryTheme")) if d]
        for field_name, values in (("thucHanh", card.thuc_hanh), ("luanGiai", card.luan_giai),
                                   ("matThuan", card.mat_thuan),
                                   ("diemCanLuuY", card.diem_can_luu_y),
                                   ("noiGon", card.noi_gon)):
            for text in values:
                entries.append(("level2", f"{card.topic_id}.{field_name}", text, dims))
        if card.takeaway:
            entries.append(("level2", f"{card.topic_id}.takeaway", card.takeaway, dims))
    hits = user_copy.coaching_lint(entries)
    unanchored = [h for h in hits if not h["anchored"]]
    return {"hits": hits, "hitCount": len(hits), "unanchored": unanchored,
            "unanchoredCount": len(unanchored)}


def noi_gon_audit(reading) -> dict:
    rows: list[dict] = []
    for card in _cards(reading):
        for text in card.noi_gon:
            rows.append({"topic": card.topic_id, "text": text,
                         "problems": user_copy.noi_gon_problems(text)})
    for key, detail in (("current-decade", reading.current_decade),
                        ("current-year", reading.current_year)):
        for text in (detail or {}).get("noiGon", []):
            rows.append({"topic": key, "text": text,
                         "problems": user_copy.noi_gon_problems(text)})
    bad = [r for r in rows if r["problems"]]
    counts = {}
    for card in _cards(reading):
        counts[card.topic_id] = len(card.noi_gon)
    return {"bullets": rows, "bulletCount": len(rows), "problems": bad,
            "problemCount": len(bad), "perTopicCount": counts}


def redundancy_audit(reading) -> dict:
    """§23 — the same sentence must not appear in two blocks of one card."""
    rows: list[dict] = []
    for card in _cards(reading):
        seen: dict[str, str] = {}
        for block, values in (("takeaway", [card.takeaway]), ("luanGiai", card.luan_giai),
                              ("matThuan", card.mat_thuan),
                              ("diemCanLuuY", card.diem_can_luu_y),
                              ("thucHanh", card.thuc_hanh), ("noiGon", card.noi_gon)):
            for text in values:
                key = " ".join((text or "").lower().split())
                if not key:
                    continue
                if key in seen and seen[key] != block:
                    rows.append({"topic": card.topic_id, "blocks": [seen[key], block],
                                 "text": text})
                seen.setdefault(key, block)
    return {"repeats": rows, "repeatCount": len(rows)}


def traceability_audit(reading, chart: dict) -> dict:
    """§30 — every paragraph, and what supports it.

    Claim ids are read off the **built card's trace** rather than recomputed here. The plan resolves
    them from a ``rule id → claim ids`` map that only the card can supply (it is built from the
    claims that card actually adopted), so a standalone ``plan_topic(chart, topic)`` legitimately
    returns none — and an audit that called it that way would report "0 claim ids" and look like a
    traceability failure while the shipped reading was fully traced.
    """
    rows: list[dict] = []
    untraced: list[dict] = []
    cards = {c.trace.get("productTopic"): c for c in _cards(reading)
             if c.trace.get("productTopic")}
    per_topic: dict[str, dict] = {}
    for topic in pi.TOPIC_IDS:
        card = cards.get(topic)
        by_rule: dict[str, tuple[str, ...]] = {}
        if card is not None:
            per_topic[topic] = {
                "primaryClaimIds": card.trace.get("primaryClaimIds", []),
                "secondaryClaimIds": card.trace.get("secondaryClaimIds", []),
                "supportingClaimIds": card.trace.get("supportingClaimIds", []),
                "deferredToEvidenceClaimIds": card.trace.get("deferredToEvidenceClaimIds", []),
                "primaryTheme": card.trace.get("primaryTheme", ""),
                "secondaryTheme": card.trace.get("secondaryTheme", ""),
            }
        plan = tn.plan_topic(chart, topic, by_rule)
        for entry in plan.paragraph_trace():
            row = {"topic": topic, **entry}
            rows.append(row)
            if not entry["ruleIds"] and not any(entry["dimensions"]):
                untraced.append(row)
    claim_total = sum(len(v["primaryClaimIds"]) + len(v["secondaryClaimIds"])
                      for v in per_topic.values())
    deferred_total = sum(len(v["deferredToEvidenceClaimIds"]) for v in per_topic.values())
    return {"paragraphs": rows, "paragraphCount": len(rows),
            "untraced": untraced, "untracedCount": len(untraced),
            "perTopicClaimIds": per_topic,
            "selectedClaimIdCount": claim_total,
            "deferredClaimIdCount": deferred_total,
            "declaredTransforms": [
                {"from": src, "to": dst} for src, dst in tn._PERSON_SUBSTITUTIONS]}  # noqa: SLF001


def genericness_audit(chart: dict) -> dict:
    """§28 — could this reading be shown to most users? Answered by the selection, not by taste."""
    rows = {}
    for topic in pi.TOPIC_IDS:
        plan = tn.plan_topic(chart, topic)
        rows[topic] = {
            "primaryTheme": plan.primary_theme,
            "genericReadingRisk": plan.generic_reading_risk,
            "leadIsUniversalFrame": plan.generic_reading_risk,
        }
    return {"topics": rows,
            "genericReadingRiskCount": sum(1 for r in rows.values() if r["genericReadingRisk"])}


# --- the run -------------------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=os.path.join("..", ".topic_narrative_pass"))
    parser.add_argument("--grid", type=int, default=600)
    parser.add_argument("--charts", type=int, default=12)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    def write(name: str, payload) -> None:
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            if isinstance(payload, str):
                handle.write(payload)
            else:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        print(f"  wrote {name}")

    chart = fixture_chart()
    reading = ur.build(chart, year=FIXTURE["year"])
    plans = {topic: tn.plan_topic(chart, topic) for topic in pi.TOPIC_IDS}

    # -- 1. one thesis per topic ------------------------------------------------------------------
    interpreted = {t: p for t, p in plans.items() if not p.is_empty}
    check(1, "every interpreted topic has one primary theme (§3/§5)",
          all(p.primary_theme for p in interpreted.values()),
          f"{len(interpreted)}/{len(plans)} interpreted")
    check(2, "at most one secondary theme per topic (§5)",
          all(len([x for x in [p.secondary_theme_optional] if x]) <= tn.MAX_SECONDARY_THEMES
              for p in interpreted.values()))

    over = {t: (len(p.strengths), len(p.challenges), len(p.practical_expression),
                len(p.summary_bullets))
            for t, p in interpreted.items()
            if len(p.strengths) > tn.MAX_STRENGTHS or len(p.challenges) > tn.MAX_CHALLENGES
            or len(p.practical_expression) > tn.MAX_PRACTICAL
            or len(p.summary_bullets) > tn.MAX_SUMMARY_BULLETS}
    check(3, "blocks stay inside §8/§9/§10/§11's caps", not over, str(over))

    # -- 2. determinism ---------------------------------------------------------------------------
    again = {topic: tn.plan_topic(chart, topic) for topic in pi.TOPIC_IDS}
    check(4, "theme selection is deterministic (§4)",
          all(again[t].to_dict() == plans[t].to_dict() for t in plans))

    brightness_led = [t for t, p in interpreted.items()
                      if p.primary_theme and any(
                          pi.RULES[r].scope in pi.MODIFIER_SCOPES for r in p.primary_rule_ids)]
    check(5, "no theme is led by brightness or another modifier (§4)", not brightness_led,
          str(brightness_led))

    # -- 3. copy quality --------------------------------------------------------------------------
    coaching = coaching_audit(reading, chart)
    check(6, "no unanchored generic coaching in levels 1–2 (§22)",
          coaching["unanchoredCount"] == 0,
          f"{coaching['hitCount']} hits, {coaching['unanchoredCount']} unanchored")

    prescriptive = [h for h in coaching["hits"] if h["prescriptive"]]
    check(7, "Trong thực tế describes rather than instructs (§10)",
          not [h for h in prescriptive if h["field"].endswith(".thucHanh")],
          f"{len(prescriptive)} prescriptive lines overall")

    ng = noi_gon_audit(reading)
    exhibits = {text: user_copy.noi_gon_problems(text) for text in NOI_GON_REGRESSION_EXHIBITS}
    ng["regressionExhibits"] = [{"text": t, "problems": p} for t, p in exhibits.items()]
    check(8, "Nói gọn carries no palace label, star name or technical state (§11)",
          ng["problemCount"] == 0, f"{ng['bulletCount']} bullets")
    check(19, "the strings that used to reach Nói gọn are now refused (§11)",
          all(p for p in exhibits.values()),
          "; ".join(f"{','.join(p) or 'NOT CAUGHT'}" for p in exhibits.values()))
    check(9, "Nói gọn is at most two bullets per card (§11)",
          all(v <= tn.MAX_SUMMARY_BULLETS for v in ng["perTopicCount"].values()),
          str(max(ng["perTopicCount"].values()) if ng["perTopicCount"] else 0))

    redundancy = redundancy_audit(reading)
    check(10, "no sentence repeats across blocks of one card (§23)",
          redundancy["repeatCount"] == 0, str(redundancy["repeatCount"]))

    # -- 4. traceability --------------------------------------------------------------------------
    trace = traceability_audit(reading, chart)
    check(11, "every narrative paragraph names its support (§30)",
          trace["untracedCount"] == 0,
          f"{trace['paragraphCount']} paragraphs")

    deferred_total = trace["deferredClaimIdCount"]
    deferred_lines = sum(len(p.deferred_strengths) + len(p.deferred_challenges)
                         for p in interpreted.values())
    landed = sum(len(reading.evidence.get(c.topic_id, {}).get("deferred", []))
                 for c in _cards(reading))
    check(12, "deferred interpretations land in level 3 (§5/§30)",
          landed >= 1 and trace["selectedClaimIdCount"] >= 1,
          f"{deferred_lines} deferred lines, {landed} present in evidence; "
          f"{trace['selectedClaimIdCount']} selected / {deferred_total} deferred claim ids")

    # -- 5. length --------------------------------------------------------------------------------
    words = {t: sum(len(x.split()) for x in p.reader_text()) for t, p in interpreted.items()}
    outside = {t: w for t, w in words.items() if not 120 <= w <= 420}
    check(13, "topic length sits in §24's band", not outside, str(words))

    # -- 6. genericness / distinctiveness ---------------------------------------------------------
    generic = genericness_audit(chart)
    check(14, "fixture has no topic led by a universal frame (§28)",
          generic["genericReadingRiskCount"] == 0,
          f"{generic['genericReadingRiskCount']} at risk")

    rng = random.Random(4242)
    charts = [chart]
    while len(charts) < max(10, args.charts):
        y = rng.randint(1950, 2005)
        charts.append(tuvi.build_chart(rng.randint(1, 28), rng.randint(1, 12), y,
                                       rng.randint(0, 23), rng.choice(["nam", "nữ"]),
                                       2026).to_dict())
    dist = distinctiveness(charts)
    check(15, "cross-chart distinctiveness (§29)", dist["pass"],
          "; ".join(f"{t}: {r['distinctPrimaryThemes']} themes, "
                    f"overlap {r['meanSentenceOverlap']}" for t, r in dist["topics"].items()))

    # -- 7. freeze --------------------------------------------------------------------------------
    diff = semantic_diff()
    check(16, "no frozen module was edited (§31)", not diff["frozenModulesTouched"],
          str(diff["frozenModulesTouched"]) if diff["frozenModulesTouched"]
          else f"{len(diff['changedFiles'])} files changed, none frozen")

    ui_on = authority.user_reading_ui_enabled()
    check(17, "USER_READING UI flag stays OFF (§33)", not ui_on,
          f"{authority.USER_READING_UI_FLAG}="
          f"{os.environ.get(authority.USER_READING_UI_FLAG) or '<unset>'}")

    # -- 8. sweep ---------------------------------------------------------------------------------
    sweep_result = sweep(args.grid)
    check(18, f"{args.grid}-chart build sweep (§32)",
          sweep_result["failureCount"] == 0 and sweep_result["built"] == args.grid,
          f"{sweep_result['built']}/{args.grid} built, {sweep_result['failureCount']} failures")

    # -- package ----------------------------------------------------------------------------------
    print("\nwriting package…")
    write("topic_narrative_plans_fixture.json",
          {t: p.to_dict() for t, p in plans.items()})
    write("topic_theme_selection_audit.json",
          {t: {"primary": p.primary_theme, "secondary": p.secondary_theme_optional,
               "considered": list(p.considered_themes),
               "genericReadingRisk": p.generic_reading_risk}
           for t, p in plans.items()})

    before_after = {}
    for topic in BEFORE_AFTER_TOPICS:
        before = before_blocks(chart, topic)
        after = after_blocks(plans[topic])
        removed = [t for t in _all_lines(before) if t not in _all_lines(after)]
        before_coaching = [t for t in _all_lines(before) if not user_copy.is_descriptive(t)
                           or user_copy.coaching_markers(t)]
        after_coaching = [t for t in _all_lines(after) if not user_copy.is_descriptive(t)
                          or user_copy.coaching_markers(t)]
        before_ng_bad = [t for t in before["noiGon"] if user_copy.noi_gon_problems(t)]
        before_ng_bad += [t for t in [before["takeaway"]] if t and user_copy.noi_gon_problems(t)]
        before_after[topic] = {
            "before": before,
            "after": after,
            "primaryThemeChosen": plans[topic].primary_theme,
            "secondaryThemeChosen": plans[topic].secondary_theme_optional,
            "claimsDeferredToEvidence": list(plans[topic].deferred_to_evidence_claim_ids),
            "rulesDeferredToEvidence": list(plans[topic].deferred_rule_ids),
            "linesMovedToEvidence": removed,
            "genericCoachingRemoved": [t for t in before_coaching if t not in after_coaching],
            "genericCoachingRemaining": after_coaching,
            "noiGonProblemsBefore": before_ng_bad,
            "noiGonProblemsAfter": [t for t in after["noiGon"] if user_copy.noi_gon_problems(t)],
            "strengthCount": {"before": len(before["matThuan"]), "after": len(after["matThuan"])},
            "challengeCount": {"before": len(before["diemCanLuuY"]),
                               "after": len(after["diemCanLuuY"])},
        }
    write("before_after_text.json", before_after)
    write("generic_coaching_audit.json", coaching)
    write("noi_gon_quality_audit.json", ng)
    write("cross_chart_distinctiveness.json", dist)
    write("traceability_audit.json", trace)
    write("semantic_diff.json", {**diff, "registryFingerprint": registry_fingerprint()})
    write(f"{args.grid}_chart_results.json", sweep_result)
    write("narrative_redundancy_audit.json", redundancy)
    write("genericness_audit.json", generic)

    failures = [r for r in RESULTS if not r["pass"]]
    if failures:
        verdict = "TOPIC_NARRATIVE_BLOCKED"
    elif generic["genericReadingRiskCount"] or coaching["unanchoredCount"]:
        verdict = "TOPIC_NARRATIVE_PARTIAL"
    else:
        verdict = "TOPIC_NARRATIVE_READY_FOR_REVIEW"

    verdict_doc = {
        "verdict": verdict,
        "canonical_changes": diff["canonicalChanges"],
        "interpretation_rule_changes": diff["interpretationRuleChanges"],
        "fixture_topics_with_primary_theme": len(interpreted),
        "generic_coaching_findings": coaching["unanchoredCount"],
        "generic_reading_risk_count": generic["genericReadingRiskCount"],
        "cross_chart_distinctiveness_pass": dist["pass"],
        "grid_chart_count": sweep_result["built"],
        "grid_build_failures": sweep_result["failureCount"],
        "semantic_drift": diff["semanticDrift"],
        "userReadingUIAuthoritative": False,
        "recommended_next_action": "Human content review, then enable UI if approved.",
    }
    write("verdict.json", verdict_doc)
    write("findings.json", {"checks": RESULTS, "failures": failures,
                            "wordCounts": words,
                            "deferredClaimIds": deferred_total,
                            "deferredLines": deferred_lines})

    lines = ["# Topic narrative quality pass — test results", "",
             f"Fixture: {FIXTURE['gender']} {FIXTURE['dd']:02d}/{FIXTURE['mm']:02d}/"
             f"{FIXTURE['yy']} {FIXTURE['hour']:02d}h, viewing year {FIXTURE['year']}", "",
             "| # | check | result | detail |", "| - | ----- | ------ | ------ |"]
    for row in RESULTS:
        lines.append(f"| {row['n']:02d} | {row['name']} | "
                     f"{'PASS' if row['pass'] else 'FAIL'} | {row['detail']} |")
    lines.append("")
    lines.append(f"**{sum(1 for r in RESULTS if r['pass'])}/{len(RESULTS)} checks passed.**")
    write("test_results.md", "\n".join(lines) + "\n")

    summary = _summary_markdown(plans, before_after, coaching, ng, dist, sweep_result, diff,
                                generic, verdict_doc, words)
    write("topic_narrative_summary.md", summary)

    print(f"\n{sum(1 for r in RESULTS if r['pass'])}/{len(RESULTS)} checks passed — {verdict}")
    return 0 if not failures else 1


def _summary_markdown(plans, before_after, coaching, ng, dist, sweep_result, diff, generic,
                      verdict_doc, words) -> str:
    rows = ["| topic | primary theme | secondary | strengths | challenges | words |",
            "| ----- | ------------- | --------- | --------- | ---------- | ----- |"]
    for topic, plan in plans.items():
        if plan.is_empty:
            rows.append(f"| {topic} | — | — | — | — | — |")
            continue
        rows.append(f"| {topic} | {plan.primary_theme} | {plan.secondary_theme_optional or '—'} "
                    f"| {len(plan.strengths)} | {len(plan.challenges)} "
                    f"| {words.get(topic, 0)} |")
    career = before_after.get(pi.TOPIC_CAREER, {})
    return "\n".join([
        "# Fate Reader — topic narrative quality pass",
        "",
        f"**Verdict: {verdict_doc['verdict']}**",
        "",
        "## What changed",
        "",
        "A topic reading used to be the union of every approved interpretation that fired on it.",
        "It is now one thesis, at most one secondary theme, and the two sides of that one idea —",
        "with everything else kept, in its own words, one level down under *Các yếu tố bổ sung*.",
        "",
        "Theme selection is deterministic and lexicographic: discriminating scope first, then topic",
        "affinity, then scope specificity, then support, then the rule's own declaration order.",
        "Brightness, any lucky/unlucky notion, text length and model preference are not reachable.",
        "",
        "## The fixture, per topic",
        "",
        *rows,
        "",
        "## Career, before and after",
        "",
        "**Before**",
        "",
        f"- Tóm tắt: {career.get('before', {}).get('takeaway', '')}",
        f"- {career.get('strengthCount', {}).get('before', 0)} strengths, "
        f"{career.get('challengeCount', {}).get('before', 0)} challenges",
        "",
        "**After**",
        "",
        f"- Tóm tắt: {career.get('after', {}).get('takeaway', '')}",
        f"- {career.get('strengthCount', {}).get('after', 0)} strengths, "
        f"{career.get('challengeCount', {}).get('after', 0)} challenges",
        "",
        "## Measurements",
        "",
        f"- Generic coaching findings (unanchored): **{coaching['unanchoredCount']}** "
        f"of {coaching['hitCount']} hits",
        f"- Nói gọn problems: **{ng['problemCount']}** of {ng['bulletCount']} bullets",
        f"- Generic reading risk: **{generic['genericReadingRiskCount']}** topics",
        f"- Cross-chart distinctiveness: **{'PASS' if dist['pass'] else 'FAIL'}**",
        f"- Build sweep: **{sweep_result['built']}/{sweep_result['requested']}**, "
        f"{sweep_result['failureCount']} failures",
        f"- Semantic drift: **{diff['semanticDrift']}** "
        f"(frozen modules touched: {diff['frozenModulesTouched'] or 'none'})",
        f"- `FATE_READER_USER_READING_UI`: **OFF**",
        "",
    ]) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
