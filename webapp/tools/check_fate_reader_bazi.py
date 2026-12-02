"""Fate Reader — prove the Bát Tự reading is a reading, and that it did not overreach.

**Dev-only**, like the other ``check_fate_reader*`` scripts. It needs no server, no browser and no
database: everything under test is a pure function of a chart, which is the property that makes the
Bát Tự interpretation layer checkable at all.

    python webapp\\tools\\check_fate_reader_bazi.py

The failures this guards against are the ones the brief spends most of its length on, and every one
of them is silent:

* **A hole in the registry.** A day master, a strength verdict or a group/prominence pair with no
  rule produces a chart that reads as though that part of it did not exist — and the missing one is
  by definition the case nobody looked at.
* **Overreach.** ``Dụng Thần`` and ``格局`` do not exist in this engine (§10, §15). A layer that
  starts publishing either has invented a conclusion, and a confident invented conclusion is worse
  than an absent one.
* **Level 3 leaking into Level 1** (§5). The first card must not lead on ``Đắc lệnh ×`` /
  ``Thấu can ✓`` / ``score = 4``. Those are true and they are not a reading.
* **A generic reading** (§33, §34). If every Ất Mộc chart gets essentially the same paragraphs, the
  layer is a lookup on the nhật can wearing the clothes of an interpretation — which is exactly the
  substitution this app has shipped before. This is measured over twelve charts, not asserted.
* **Untraceable prose** (§37). Every paragraph must walk back to a rule id and a canonical fact.
* **Tử Vi drift** (§40). This phase adds Bát Tự. It does not touch Tử Vi, and "did not touch" is
  checked rather than intended.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fate_reader import bazi_interpretation as bpi  # noqa: E402
from fate_reader import bazi_states as bstates  # noqa: E402
from fate_reader import bazi_synthesis as bsyn  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import strength as strength_rules  # noqa: E402
from fate_reader import ten_gods  # noqa: E402
from fate_reader import tuvi  # noqa: E402

FAILURES: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"  {'PASS' if condition else 'FAIL'}  {label}" + (f"   [{detail}]" if detail else ""))
    if not condition:
        FAILURES.append(label)


#: §35's main fixture — the same birth every other user-reading check uses, so a regression here and
#: a regression there describe the same person.
MAIN_FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: Twelve diverse births for §34. Spread across decades, months, hours and both genders so the day
#: masters, the seasonal states and the luck directions all vary — a "diverse" set that happened to
#: share a month would measure nothing, because the month branch is what decides đắc lệnh.
DIVERSE = (
    {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ"},
    {"day": 14, "month": 1, "year": 1990, "hour": 3, "gender": "nam"},
    {"day": 28, "month": 7, "year": 1975, "hour": 21, "gender": "nữ"},
    {"day": 2, "month": 11, "year": 1968, "hour": 6, "gender": "nam"},
    {"day": 19, "month": 3, "year": 1995, "hour": 14, "gender": "nữ"},
    {"day": 30, "month": 9, "year": 2001, "hour": 23, "gender": "nam"},
    {"day": 11, "month": 6, "year": 1983, "hour": 1, "gender": "nữ"},
    {"day": 23, "month": 12, "year": 1979, "hour": 17, "gender": "nam"},
    {"day": 8, "month": 2, "year": 2004, "hour": 9, "gender": "nữ"},
    {"day": 17, "month": 8, "year": 1962, "hour": 12, "gender": "nam"},
    {"day": 5, "month": 4, "year": 1998, "hour": 19, "gender": "nữ"},
    {"day": 25, "month": 10, "year": 1971, "hour": 4, "gender": "nam"},
)


def build(spec: dict) -> dict:
    return tuvi.build_chart(
        spec["day"], spec["month"], spec["year"], spec["hour"], spec["gender"],
        view_year=spec.get("viewYear", 2026),
    ).to_dict()


def all_strings(payload) -> list[str]:
    """Every string anywhere in a payload — what a reader could conceivably be shown."""
    out: list[str] = []
    if isinstance(payload, str):
        out.append(payload)
    elif isinstance(payload, dict):
        for value in payload.values():
            out.extend(all_strings(value))
    elif isinstance(payload, (list, tuple)):
        for value in payload:
            out.extend(all_strings(value))
    return out


# --- 1. The registry -----------------------------------------------------------------------------


def test_registry() -> None:
    print("\n1. The rule registry is complete and none of it overclaims")
    report = bpi.registry_report()
    check("the policy is named and versioned",
          report["policyRef"] == "FR_BAZI_PRODUCT_INTERPRETATION_POLICY_v1.0", report["policyRef"])

    # §6 / §7 / §11 / §12: every state the engine can produce has an approved meaning. The import of
    # bazi_interpretation already asserts this; repeating it here is what makes the guarantee visible
    # in a run rather than only in a traceback nobody sees.
    covered_stems = {r.input_conditions.get("stem") for r in bpi.RULES.values()}
    check("all ten nhật chủ have a rule", set(ten_gods.STEMS) <= covered_stems,
          str(sorted(set(ten_gods.STEMS) - covered_stems)))
    covered_verdicts = {r.input_conditions.get("strengthVerdict") for r in bpi.RULES.values()}
    want_verdicts = {"STRONG", "LEANING_STRONG", "LEANING_WEAK", "WEAK"}
    check("all four strength verdicts have a rule", want_verdicts <= covered_verdicts,
          str(sorted(want_verdicts - covered_verdicts)))
    covered_gods = {r.input_conditions.get("tenGodId") for r in bpi.RULES.values()}
    check("all ten thập thần have a rule", set(ten_gods.TEN_GOD_IDS) <= covered_gods,
          str(sorted(set(ten_gods.TEN_GOD_IDS) - covered_gods)))
    pairs = {
        (r.input_conditions.get("groupId"), r.input_conditions.get("prominence"))
        for r in bpi.RULES.values()
    }
    want_pairs = {(g, p) for g in bstates.GROUP_ORDER for p in bstates.PROMINENCE_IDS}
    check("every group × prominence pair has a rule", want_pairs <= pairs,
          str(sorted(want_pairs - pairs)[:4]))

    # Both halves of the balance, on every rule. A rule with only upside is an advert.
    unbalanced = [r.rule_id for r in bpi.RULES.values()
                  if not r.positive_expression_vi or not r.risk_expression_vi]
    check("every rule carries both MẶT THUẬN and ĐIỂM CẦN LƯU Ý", not unbalanced, str(unbalanced[:3]))

    # §22's closed vocabularies, shared with Tử Vi rather than copied.
    stray_dims = sorted({d for r in bpi.RULES.values() for d in r.dimensions if d not in pi.DIMENSIONS})
    check("no rule invents a dimension", not stray_dims, str(stray_dims))
    stray_topics = sorted({t for r in bpi.RULES.values() for t in r.topic_ids if t not in pi.TOPIC_IDS})
    check("no rule invents a topic", not stray_topics, str(stray_topics))


# --- 2. The two gates ----------------------------------------------------------------------------


def test_gates() -> None:
    print("\n2. Dụng Thần and 格局 are gated, not guessed")
    audit = bstates.engine_audit()
    check("the audit records that no Dụng Thần method exists", audit["dungThan"] is False)
    check("and that no classical structure engine exists", audit["classicalStructure"] is False)

    chart = build(MAIN_FIXTURE)
    states = bstates.bazi_states(chart)
    check("the gate verdict is DUNG_THAN_NOT_READY",
          states["dungThan"]["verdict"] == bstates.DUNG_THAN_NOT_READY,
          states["dungThan"]["verdict"])
    check("and nothing is published from it", states["dungThan"]["published"] is False)

    # §15: what *is* reported must not borrow the authority of a 格局.
    check("the structure report names itself as not classical",
          states["structure"]["kind"] == bstates.STRUCTURE_NOT_CLASSICAL,
          states["structure"]["kind"])
    check("and says so in the payload", states["structure"]["isClassicalStructure"] is False)

    # The whole shipped reading, scanned. A dụng thần *conclusion* must not appear anywhere in it —
    # not in a rule, not in a thesis, not in a summary. The gate's own note is excluded from the
    # scan and checked separately below: it names all three deliberately, to tell the reader what
    # this reading does not conclude, and a matcher that cannot tell a disclaimer from a conclusion
    # would force the disclaimer out — which is the wrong way round.
    reading = bsyn.reading(chart)
    gate_note = set(all_strings(reading["overview"]["dungThan"]))
    # The structure note says "không phải một cách cục theo nghĩa cổ điển" for the same reason: it is
    # the disclaimer §15 asks for, and it has to be allowed to name the thing it is disclaiming.
    gate_note.add(reading["overview"].get("structureNoteVi", ""))
    shipped = [s for s in all_strings(reading["overview"]) + all_strings(reading["topics"])
               if s not in gate_note]
    text = " ".join(shipped).lower()
    for banned in ("dụng thần", "hỷ thần", "kỵ thần", "cách cục", "thành cách"):
        check(f"no published conclusion mentioning {banned!r}", banned not in text)
    # The gate itself is required to be mentioned, so the reader knows why.
    check("the reader is told the gate exists",
          "dụng thần" in " ".join(gate_note).lower())
    check("and that the structure report is not a classical one",
          "cách cục" in reading["overview"].get("structureNoteVi", "").lower())


# --- 3. Level 1 is a reading, not evidence -------------------------------------------------------


def test_levels() -> None:
    print("\n3. The first card answers the big picture, and hides the machinery")
    chart = build(MAIN_FIXTURE)
    reading = bsyn.reading(chart)
    overview = reading["overview"]

    check("it names the nhật chủ in words", overview["dayMasterVi"].startswith("Ất"),
          overview["dayMasterVi"])
    check("and the strength verdict in words", overview["stateVi"] == "thiên vượng",
          overview["stateVi"])
    check("there is a headline", bool(overview["headline"]), overview["headline"][:60])
    check("a 2–4 sentence reading", 2 <= len(overview["reading"]) <= 4, str(len(overview["reading"])))
    check("at least one strength", len(overview["strengths"]) >= 1)
    check("at least one watch-out", len(overview["watchouts"]) >= 1)
    check("and a CTA into the deeper reading", bool(overview["cta"]), overview["cta"])

    # §5's explicit list of what may not lead. These belong at Level 3, behind "Xem cơ sở Bát Tự".
    level1 = " ".join(
        [overview["headline"], overview["stateVi"]]
        + list(overview["reading"]) + list(overview["strengths"]) + list(overview["watchouts"])
    )
    for term in ("Đắc lệnh", "Thấu can", "Thông căn", "Đắc địa", "Đắc thế", "score", "gate"):
        check(f"Level 1 does not lead with {term!r}", term not in level1)

    # …and Level 3 still has all of it, because hiding is not deleting.
    evidence = " ".join(all_strings(reading["states"]))
    for term in ("Đắc lệnh", "Thông căn", "Đắc thế"):
        check(f"Level 3 still carries {term!r}", term in evidence)


# --- 4. Traceability ----------------------------------------------------------------------------


def test_traceability() -> None:
    print("\n4. Every paragraph walks back to a rule and a canonical fact")
    chart = build(MAIN_FIXTURE)
    reading = bsyn.reading(chart)

    for topic_id, topic in reading["topics"].items():
        ids = topic["inputInterpretationClaimIds"]
        check(f"{topic_id} cites at least one rule", bool(ids))
        unknown = [rid for rid in ids if rid not in bpi.RULES]
        check(f"{topic_id} cites only real rules", not unknown, str(unknown))
        check(f"{topic_id} carries a thesis", bool(topic["thesis"]))
        check(f"{topic_id} has one primary theme", bool(topic["primaryTheme"]))
        # §36: one primary theme, one optional secondary. Never a list of five.
        check(f"{topic_id} has at most one secondary theme",
              isinstance(topic["secondaryTheme"], str))
        check(f"{topic_id} traces to a locked ruleset", bool(topic["factRefs"]), str(topic["factRefs"]))

    firings = bpi.evaluate(chart)
    stamped = [f.rule_id for f in firings if not any(f.fact_refs)]
    check("every firing names the ruleset that produced its state", not stamped, str(stamped[:3]))

    # The rulesets a Bát Tự claim may cite. Anything else means a state was derived somewhere it
    # should not have been.
    allowed = {ten_gods.RULESET_VERSION, strength_rules.RULESET_VERSION,
               strength_rules.DAY_MASTER_RULE_ID, strength_rules.TEN_GOD_RULE_ID}
    cited = {ref for f in firings for ref in f.fact_refs if ref}
    check("and cites only the locked Bát Tự rulesets", cited <= allowed, str(sorted(cited - allowed)))


# --- 5. Safety ----------------------------------------------------------------------------------


def test_safety() -> None:
    print("\n5. Nothing shipped crosses a hard block")
    chart = build(MAIN_FIXTURE)
    reading = bsyn.reading(chart)
    shipped = all_strings(reading["overview"]) + all_strings(reading["topics"])
    for needles, what in ((pi.FORBIDDEN_ABSOLUTES, "absolute"), (pi.FORBIDDEN_SUBJECTS, "subject")):
        hits = sorted({n for text in shipped for n in pi._scan(text, needles)})
        check(f"no forbidden {what} in the shipped reading", not hits, str(hits))

    # Every rule in the registry, not only the ones this chart happened to fire.
    hits = sorted({
        n for rule in bpi.RULES.values() for text in rule.all_text()
        for n in pi._scan(text, pi.FORBIDDEN_ABSOLUTES + pi.FORBIDDEN_SUBJECTS)
    })
    check("and none anywhere in the registry", not hits, str(hits))

    # §21: Bát Tự health stays conservative. The health topic may talk about nhịp and hao sức; it
    # may not name a condition or a prognosis, which the subject list above already blocks.
    health = reading["topics"].get("HEALTH")
    if health:
        text = " ".join(all_strings(health)).lower()
        for banned in ("bệnh", "chữa", "thuốc"):
            check(f"the health topic avoids {banned!r}", banned not in text)


# --- 6. The LLM boundary -------------------------------------------------------------------------


def test_llm_boundary() -> None:
    print("\n6. The reading is complete without a model")
    # §38: the model may phrase, never decide. The cheapest possible proof is that the whole
    # interpretation path does not import llm at all — so there is no call site to audit.
    for module in (bstates, bpi, bsyn):
        src = Path(module.__file__).read_text(encoding="utf-8")
        check(f"{Path(module.__file__).name} does not import llm",
              "import llm" not in src and "from .llm" not in src and "from . import llm" not in src)
    # …and that the layer really is model-free *behaviourally*. `fate_reader.llm` is imported by the
    # package's own ``__init__`` for the audit routes, so a subprocess import proves nothing about
    # this layer — it measures the package. The claim worth checking is the one §38 actually makes:
    # turn the model off and the reading does not change, because nothing ever asked it anything.
    from fate_reader import llm as _llm  # noqa: PLC0415

    chart = build(MAIN_FIXTURE)
    with_model = all_strings(bsyn.reading(chart))
    original = _llm.is_enabled
    try:
        _llm.is_enabled = lambda: False  # type: ignore[assignment]
        without_model = all_strings(bsyn.reading(chart))
    finally:
        _llm.is_enabled = original  # type: ignore[assignment]
    check("the reading is byte-identical with the model disabled", with_model == without_model)

    # Determinism: two runs over one chart are byte-identical, so nothing sampled anything.
    chart = build(MAIN_FIXTURE)
    first = bsyn.reading(chart)
    second = bsyn.reading(chart)
    check("two runs over one chart are identical",
          all_strings(first) == all_strings(second))


# --- 7. Distinctiveness (§33, §34) ---------------------------------------------------------------


def signature(reading: dict) -> tuple:
    overview = reading["overview"]
    topics = reading["topics"]
    return (
        overview["dayMasterVi"],
        overview["stateVi"],
        tuple(overview["reading"]),
        topics.get("PERSONALITY", {}).get("primaryTheme", ""),
        topics.get("CAREER", {}).get("primaryTheme", ""),
        topics.get("FINANCE", {}).get("primaryTheme", ""),
    )


def test_distinctiveness() -> None:
    print("\n7. Twelve charts, twelve readings — not twelve copies")
    readings = []
    for spec in DIVERSE:
        chart = build(spec)
        readings.append((spec, bsyn.reading(chart)))

    check("twelve charts built", len(readings) == 12, str(len(readings)))

    day_masters = [r["overview"]["dayMasterVi"] for _s, r in readings]
    states = [r["overview"]["stateVi"] for _s, r in readings]
    signatures = [signature(r) for _s, r in readings]
    overviews = [tuple(r["overview"]["reading"]) for _s, r in readings]

    check("the day masters vary", len(set(day_masters)) >= 6,
          f"{len(set(day_masters))} distinct: {sorted(set(day_masters))}")
    check("the strength verdicts vary", len(set(states)) >= 2,
          f"{len(set(states))} distinct: {sorted(set(states))}")
    check("the overview readings are distinct", len(set(overviews)) >= 8,
          f"{len(set(overviews))}/12 distinct")
    check("the whole signatures are distinct", len(set(signatures)) >= 10,
          f"{len(set(signatures))}/12 distinct")

    # The one that matters, and the one §34 states as the block condition: two people who share a
    # nhật can must not receive the same reading. If they do, the layer is a lookup on the day
    # master and everything else is decoration.
    by_stem: dict[str, list[tuple]] = {}
    for (_spec, r) in readings:
        by_stem.setdefault(r["overview"]["dayMasterVi"], []).append(tuple(r["overview"]["reading"]))
    collisions = [stem for stem, items in by_stem.items() if len(items) > 1 and len(set(items)) == 1]
    check("QUALITY gate: charts sharing a nhật chủ read differently", not collisions,
          f"identical for: {collisions}")

    shared = {stem: items for stem, items in by_stem.items() if len(items) > 1}
    if shared:
        print(f"        (nhật chủ shared by more than one chart: {sorted(shared)})")

    # §36 gives a reader one primary theme and an optional secondary, so the **pair** is what they
    # actually see in the thesis and the pair is what has to vary. Measuring the primary alone is
    # measuring the strength verdict, which has four values — it would report "not diverse" on a
    # perfectly diverse population, and it did, which is how the two-different-families rule in
    # `bazi_synthesis._themes` came to be written.
    pairs = {
        (r["topics"].get(t, {}).get("primaryTheme", ""),
         r["topics"].get(t, {}).get("secondaryTheme", ""))
        for _s, r in readings for t in ("PERSONALITY", "CAREER")
    }
    check("the theme pairs vary across charts", len(pairs) >= 6,
          f"{len(pairs)} distinct: {sorted(pairs)[:4]}")
    theses = {r["topics"].get("PERSONALITY", {}).get("thesis", "") for _s, r in readings}
    check("the personality thesis varies", len(theses) >= 5, f"{len(theses)}/12 distinct")


# --- 8. Tử Vi did not drift (§40) ----------------------------------------------------------------


def test_no_tuvi_drift() -> None:
    print("\n8. This phase added Bát Tự and did not touch Tử Vi")
    # No Bát Tự rule leaked into the Tử Vi registry, and vice versa. The two id prefixes make this
    # checkable rather than a matter of trust.
    tuvi_ids = set(pi.RULES)
    bazi_ids = set(bpi.RULES)
    check("no Bát Tự rule id in the Tử Vi registry",
          not any(rid.startswith("BPR_") for rid in tuvi_ids))
    check("no Tử Vi rule id in the Bát Tự registry",
          not any(rid.startswith("PR_") for rid in bazi_ids))
    check("the two registries are disjoint", not (tuvi_ids & bazi_ids), str(sorted(tuvi_ids & bazi_ids)[:3]))

    # The Tử Vi module does not import the Bát Tự one — the dependency is one-way, so building a
    # Bát Tự reading cannot change a Tử Vi one.
    src = Path(pi.__file__).read_text(encoding="utf-8")
    check("product_interpretation does not import the Bát Tự layer",
          "bazi_interpretation" not in src and "bazi_states" not in src)

    # And the locked engines are untouched: their own verifiers still pass.
    check("the thập thần table still verifies", not ten_gods.verify_table())
    check("the strength tables still verify", not strength_rules.verify_tables())


# --- 9. The main fixture (§35) -------------------------------------------------------------------


def test_main_fixture() -> None:
    print("\n9. The main fixture reads end to end")
    chart = build(MAIN_FIXTURE)
    reading = bsyn.reading(chart)
    states = reading["states"]

    check("nhật chủ is Ất Mộc", states["dayMaster"]["stem"] == "Ất", states["dayMaster"]["stem"])
    check("the four pillars are the known ones",
          [f"{p['can']} {p['chi']}" for p in chart["pillars"]]
          == ["Đinh Mão", "Ất Tỵ", "Ất Mão", "Tân Tỵ"],
          str([f"{p['can']} {p['chi']}" for p in chart["pillars"]]))
    check("Ấn is khuyết on this chart",
          states["groups"]["RESOURCE"]["prominence"] == "ABSENT_OR_MINIMAL",
          states["groups"]["RESOURCE"]["prominence"])

    # The question §35 says the reader must be able to answer without opening Level 3.
    wanted = ("PERSONALITY", "CAREER", "FINANCE", "RELATIONSHIP", "INNER_LIFE")
    missing = [t for t in wanted if t not in reading["topics"]]
    check("every headline topic has a reading", not missing, str(missing))
    check("the overview is answerable on its own",
          len(" ".join(reading["overview"]["reading"])) > 200,
          str(len(" ".join(reading["overview"]["reading"]))))

    print("\n        --- BÁT TỰ TỔNG QUAN, as the reader sees it ---")
    ov = reading["overview"]
    print(f"        {ov['dayMasterLabelVi']}: {ov['dayMasterVi']}    "
          f"{ov['stateLabelVi']}: {ov['stateVi']}")
    print(f"        {ov['headline']}")
    for line in ov["reading"]:
        print(f"          {line}")


def main() -> int:
    for test in (
        test_registry, test_gates, test_levels, test_traceability, test_safety,
        test_llm_boundary, test_distinctiveness, test_no_tuvi_drift, test_main_fixture,
    ):
        test()
    print("\n" + ("ALL CHECKS PASSED" if not FAILURES else f"FAILED ({len(FAILURES)}):"))
    for label in FAILURES:
        print(f"  - {label}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    # The output is Vietnamese and a Windows console defaults to cp1252, which raises rather than
    # mangling — so an encoding slip would abort at the first PASS line instead of showing a result.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    raise SystemExit(main())
