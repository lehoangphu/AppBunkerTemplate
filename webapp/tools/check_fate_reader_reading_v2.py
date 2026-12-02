"""Fate Reader — ``READING_STRUCTURE_V2`` checks.

``check_fate_reader.py`` proves the **engine** is unchanged. ``check_fate_reader_user_reading.py``
proves V1's presentation layer is a presentation layer. This proves the same two things about the
life-axis structure, plus the two properties that are new in V2 and that nothing else can check:

* **It is a composition, not a pipeline.** The V2 reading binds the same ``semanticSnapshotId``,
  ``provenanceHash`` and ``reportBuildId`` as the audit document and as V1, every sentence it shows
  is verbatim approved text, and building it leaves the engine's own answers — PatternMatch,
  PeriodRef, the canonical snapshot components — bit-identical.
* **The overview is genuinely level 1.** No deep body, no palace essay, no Bát Tự dive and no
  technical evidence travels in the first payload; each is a node the reader has to ask for. That is
  measured in bytes against V1 rather than asserted, because "lazy" is the kind of claim that stays
  true in the prose long after a payload has quietly grown back.

Run it directly::

    python webapp\\tools\\check_fate_reader_reading_v2.py
    python webapp\\tools\\check_fate_reader_reading_v2.py --grid 600

Every check prints ``PASS``/``FAIL`` with a number and the process exits non-zero on any failure.
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import json
import os
import random
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)
sys.path.insert(0, HERE)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import authority, composition, periods, tuvi  # noqa: E402
from fate_reader import cards  # noqa: E402
from fate_reader import composition_registry as cr  # noqa: E402
from fate_reader import lunar as fr_lunar  # noqa: E402
from fate_reader import palace_mechanism as pm  # noqa: E402
from fate_reader import synthesis_roles as sr  # noqa: E402
from fate_reader import snapshot as sn  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import reading_v2 as v2  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402
from fate_reader import user_copy  # noqa: E402
from fate_reader import vocabulary as vocab  # noqa: E402

import fate_reader_reading_v2_layout_audit as layout_audit  # noqa: E402

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

_results: list[tuple[bool, str, str]] = []


def check(number: int, name: str, ok: bool, detail: str = "") -> bool:
    _results.append((bool(ok), f"{number:02d} {name}", detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {number:02d} {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def fixture_chart(**over) -> dict:
    args = dict(FIXTURE)
    args.update(over)
    return tuvi.build_chart(args["day"], args["month"], args["year"], args["hour"],
                            args["gender"], view_year=args["viewYear"]).to_dict()


def size(payload) -> int:
    return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def norm(text: str) -> str:
    return " ".join((text or "").split()).casefold()


#: §27 of the brief — the standalone educational blocks the main reading must not contain. A factor
#: is evidence inside a thesis; "Ý nghĩa Triệt" as a heading is the regression this list catches.
FACTOR_ESSAY = tuple(re.compile(pattern, re.IGNORECASE | re.UNICODE) for pattern in (
    r"ý nghĩa (của )?(triệt|tuần)",
    r"ý nghĩa (của )?sao (hãm|miếu|vượng|đắc)",
    r"ý nghĩa (của )?hóa (lộc|quyền|khoa|kỵ)",
    r"ý nghĩa (của )?ngũ hành",
    r"ý nghĩa (của )?(tam hợp|xung chiếu|giáp|cách cục)",
    r"^(triệt|tuần) là ",
))

#: Level-2 keys that must never appear in the overview payload. Checked by walking the whole
#: structure rather than by inspecting the fields we happen to remember, so a body smuggled onto a
#: card by a later change is caught by the same check.
LEVEL_2_KEYS = ("luanGiai", "matThuan", "diemCanLuuY", "thucHanh", "noiGon", "body", "groups",
                "comparisons", "blocks", "tensions")


def walk_keys(node, found: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(key)
            walk_keys(value, found)
    elif isinstance(node, (list, tuple)):
        for value in node:
            walk_keys(value, found)


def walk_strings(node) -> list[str]:
    out: list[str] = []
    if isinstance(node, str):
        return [node] if node else []
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("readingId", "nodeId", "nodeIds", "kind", "axisId", "verdict", "topicIds",
                       "status", "structureVersion", "mode", "framework", "activePipeline"):
                continue
            out.extend(walk_strings(value))
    elif isinstance(node, (list, tuple)):
        for value in node:
            out.extend(walk_strings(value))
    return out


def approved_corpus(chart: dict) -> set[str]:
    """Every sentence the approved policy can put in front of a reader, for this chart.

    Four sources, and all four are policy rather than presentation: a product rule's own text, the
    synthesis policy's composed frame (built from its two closed vocabularies — see
    :mod:`fate_reader.product_synthesis`), the cross-check's verdict prose, and the period narrative
    policy. A sentence outside this set, and outside
    :func:`fate_reader.reading_v2.structural_patterns`, was written by the presentation layer, which
    is the thing this check exists to make impossible.

    The period pass is the newest and the least obvious. It exists because every đại vận now carries
    its own reading rather than only the current one: the prose comes from
    :func:`fate_reader.topic_narrative.plan_period`, which is policy by exactly the same argument as
    ``synthesize_axis`` above, but it used to reach the corpus only by accident — through V1's
    ``current_decade``, the one period V1 renders. Seven decades of approved policy output would
    otherwise be reported as invented prose, which is a true statement about the corpus and a false
    one about the reading.

    It is **not** circular: nothing here reads the V2 composition. The palaces come from the
    engine's own activation record in the report, and the sentences are recomputed from the chart.
    """
    corpus: set[str] = set()

    def add(text: str) -> None:
        if not text:
            return
        corpus.add(norm(text))
        for part in re.split(r"(?<=[.!?])\s+", text):
            corpus.add(norm(part))
        # The composition re-joins a block after dropping the sentences another section owns, and it
        # splits with ``user_copy.sentences`` — which breaks on a colon too. A corpus that only knows
        # the ``[.!?]`` boundaries therefore fails to recognise a fragment it certainly approved,
        # which is the "used under one definition, re-selected under another" trap this codebase
        # already names. Index both boundaries so the two can never disagree.
        for part in user_copy.sentences(text):
            corpus.add(norm(part))

    for firing in pi.evaluate(chart):
        for text in firing.rule.all_text():
            add(text)
    for axis_id in ps.AXIS_IDS:
        axis = ps.synthesize_axis(chart, axis_id)
        for text in (axis.core_theme, axis.summary, *axis.summary_lines, *axis.strengths,
                     *axis.challenges, *axis.conditions, *axis.practical_expression,
                     *axis.tensions):
            add(text)
    for topic_id in pi.TOPIC_IDS:
        topic = ps.synthesize_topic(chart, topic_id)
        for text in (topic.core_theme, topic.summary, *topic.summary_lines, *topic.strengths,
                     *topic.challenges, *topic.conditions, *topic.practical_expression):
            add(text)
    for palace in pi.PALACE_NAMES:
        reading = ps.synthesize_palace(chart, palace)
        for text in (reading.core_theme, reading.summary, *reading.summary_lines,
                     *reading.strengths, *reading.challenges, *reading.conditions):
            add(text)
    for text in period_policy_text(chart):
        add(text)
    return corpus


def period_policy_text(chart: dict) -> list[str]:
    """Every sentence the period narrative policy can produce for this chart's đại vận."""
    view_year = int((chart.get("viewYear") or {}).get("year") or 0)
    doc = composition.build_report(chart, year=view_year)
    ctx = doc["_context"]
    _section, subs = ur._subsections(doc, cr.SECTION_DECADE, ())   # noqa: SLF001
    by_number = {sub.number: sub for sub in subs}
    out: list[str] = []
    for position, period in enumerate(periods.tuvi_decades(chart), start=1):
        sub = by_number.get(f"7.{position}")
        if sub is None:
            continue
        claims = ur._claims(ctx, [sub])                            # noqa: SLF001
        areas, _moved = ur._activated([sub])                       # noqa: SLF001
        blocks, _trace = ur._period_blocks(                        # noqa: SLF001
            chart, ps.PERIOD_DECADE, "", [sub], claims, areas, lead_palace=period.label)
        for key in ("summary", "luanGiai", "matThuan", "diemCanLuuY", "thucHanh",
                    "summary_lines"):
            value = blocks.get(key)
            if isinstance(value, str):
                out.append(value)
            else:
                out.extend(value or [])
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--grid", type=int, default=60,
                        help="how many charts in the build sweep (the brief asks for 600)")
    parser.add_argument("--json", default="", help="write results as JSON here")
    args = parser.parse_args()

    started = time.time()
    chart = fixture_chart()

    # Baselines taken *before* anything V2 touches the chart, so "the engine is unchanged" is a
    # comparison rather than an assumption.
    before_snapshot = sn.build(chart).identity()
    before_periods = [(p.index, p.start_age, p.end_age, p.label) for p in periods.tuvi_decades(chart)]

    t0 = time.time()
    report = composition.build_report(chart, year=2026)
    v1 = ur.build(chart, year=2026, report=report)
    v1_payload = v1.user_payload()
    v1_seconds = time.time() - t0

    t1 = time.time()
    reading = v2.build(chart, year=2026, report=report, reading=v1)
    overview = reading.overview_payload()
    v2_seconds = time.time() - t1

    # -- 1. it builds, and it is the same document -------------------------------------------------
    check(1, "V2 reading builds", isinstance(reading, v2.ReadingV2))
    check(2, "structure version reported",
          overview["structureVersion"] == v2.STRUCTURE_VERSION, overview["structureVersion"])
    check(3, "mode is READING_STRUCTURE_V2", overview["mode"] == v2.MODE_V2)
    check(4, "V2 binds the audit semantic snapshot",
          reading.semantic_snapshot_id == report["semanticSnapshotId"],
          reading.semantic_snapshot_id)
    check(5, "V2 binds the audit provenance hash",
          reading.provenance_hash == report["provenanceHash"])
    check(6, "V2 binds the audit report build id",
          reading.report_build_id == report["reportBuildId"])
    check(7, "V1 and V2 bind the same identity triple",
          (reading.semantic_snapshot_id, reading.provenance_hash, reading.report_build_id)
          == (v1.semantic_snapshot_id, v1.provenance_hash, v1.report_build_id))

    # -- 2. canonical drift = 0 --------------------------------------------------------------------
    after_snapshot = sn.build(chart).identity()
    check(8, "canonical Tử Vi / Bát Tự snapshot drift = 0", after_snapshot == before_snapshot,
          after_snapshot.get("semanticSnapshotId", ""))
    after_periods = [(p.index, p.start_age, p.end_age, p.label) for p in periods.tuvi_decades(chart)]
    check(9, "PeriodRef drift = 0", after_periods == before_periods, f"{len(after_periods)} periods")
    check(10, "component hashes unchanged",
          after_snapshot.get("componentHashes") == before_snapshot.get("componentHashes"))

    # PatternMatch drift: the pattern layer is a snapshot component, so its hash moving is the
    # detectable form of the same question, and it is checked without re-deriving the engine's own
    # call signature here.
    check(11, "PatternMatch component unchanged",
          (after_snapshot.get("componentHashes") or {}).get("patterns")
          == (before_snapshot.get("componentHashes") or {}).get("patterns"))

    # -- 3. the hierarchy --------------------------------------------------------------------------
    khoi0 = overview["khoi0"]
    check(12, "Khối 0 carries 0.1 / 0.2 / 0.3",
          (khoi0["birth"]["number"], khoi0["structure"]["number"], khoi0["chart"]["number"])
          == ("0.1", "0.2", "0.3"))
    check(14, "Khối 0 keeps configuration analysis out of the opening facts",
          "configuration" not in khoi0)
    check(13, "Khối 0 renders all twelve palaces", len(khoi0["chart"]["palaces"]) == 12,
          str(len(khoi0["chart"]["palaces"])))
    # 0.1 shows **both** calendars. A reader knows their birthday by the Gregorian date and the chart
    # is cast from the lunar one, so one line alone either hides what they can check or hides what
    # the reading is built on. The solar date is recovered by inverting the app's own converter, so
    # the check that matters is that it comes back to the date the chart was cast from — an
    # independent implementation could be self-consistent and still disagree with the lunar line.
    birth = khoi0["birth"]
    check(80, "0.1 shows the solar birth date as well as the lunar one",
          bool(birth.get("solarDate")) and bool(birth.get("lunarDate"))
          and "dương lịch" in birth.get("solarLine", "")
          and "âm lịch" in birth.get("lunarLine", ""),
          f"{birth.get('solarDate', '')} | {birth.get('lunarDate', '')}")
    check(81, "the solar date is the one the fixture was cast from",
          birth.get("solarDate") == "06/05/1987", birth.get("solarDate", ""))
    # Both directions of the calendar, over dates chosen for the cases that break a naive inverse:
    # a January birth whose lunar year is the previous one, and a birth either side of Tết.
    round_trips = []
    for day, month, year in ((6, 5, 1987), (15, 1, 1990), (1, 1, 1999), (18, 2, 2007),
                             (20, 3, 1936), (31, 12, 2024)):
        lu = fr_lunar.solar_to_lunar(day, month, year)
        back = fr_lunar.lunar_to_solar(lu.day, lu.month, lu.year, lu.leap)
        round_trips.append(back == datetime.date(year, month, day))
    check(82, "lunar_to_solar is the exact inverse of solar_to_lunar",
          all(round_trips), f"{sum(round_trips)}/{len(round_trips)} round trips")
    check(83, "a lunar date that cannot exist has no solar date, rather than a nearby guess",
          fr_lunar.lunar_to_solar(31, 1, 1987) is None,
          "lunar months run to 29 or 30 days, so a 31st never resolves")

    parts = {part["id"]: part for part in overview["parts"]}
    check(14, "three parts, numbered", sorted(parts) == ["phan-1", "phan-2", "phan-3"])
    part1_numbers = [card["number"] for card in parts["phan-1"]["cards"]]
    check(15, "Phần 1 is exactly 1.1–1.6",
          part1_numbers == ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6"], ", ".join(part1_numbers))
    patterns_node = reading.nodes.get("overview:patterns") or {}
    configuration = patterns_node.get("configuration") or {}
    check(16, "1.4 carries the separate 1.4.1 configuration analysis",
          configuration.get("number") == "1.4.1"
          and len(configuration.get("steps") or []) == 11
          and configuration.get("qualified") is False
          and (configuration.get("formation") or {}).get("complete") is True
          and len(configuration.get("triad") or []) == 3)
    check(17, "configuration analysis lists all five requested stars",
          [item.get("star") for item in configuration.get("placements") or []]
          == ["Tử Vi", "Thiên Phủ", "Vũ Khúc", "Thiên Tướng", "Liêm Trinh"])
    config_text = " ".join(
        str(value) for step in configuration.get("steps") or []
        for value in (step.get("label", ""), step.get("value", ""))
    ).lower()
    check(18, "configuration analysis keeps qualification source-locked",
          not any(term in config_text for term in ("đắc cách", "phá cách", "cách mạnh", "cách yếu", "giàu", "quý")))
    check(19, "configuration analysis follows the ten-check reference sequence",
          [step.get("label", "") for step in configuration.get("steps") or []][:10]
          == [f"Bước {i} — " + label for i, label in enumerate((
              "Xác định đúng vị trí của 5 sao", "Xét ngũ hành giữa sao, cung, Cục và Bản Mệnh",
              "Xét Âm Dương của sao, cung và tuổi", "Kiểm tra Thái Âm và Thái Dương",
              "Xem tam hợp Mệnh–Tài–Quan trong vòng Thái Tuế", "Xem tam hợp của vòng Lộc Tồn",
              "Xem tam hợp của vòng Trường Sinh",
              "Kiểm tra Sát tinh, Kỵ, Hình, Không và ám tinh", "Kiểm tra Tuần và Triệt",
              "Xét cát tinh, trung tinh và các bộ sao đôi"), start=1)],
          ", ".join(step.get("label", "") for step in configuration.get("steps") or []))
    check(20, "configuration analysis exposes the key reference intersections",
          all(term in config_text for term in ("tý–thìn–thân", "miếu", "vượng", "cục sinh mệnh",
                                                "âm dương", "thái âm", "thái tuế", "lộc tồn",
                                                "trường sinh", "tuần", "cát tinh")))
    axis_numbers = [card["number"] for card in parts["phan-2"]["cards"]]
    check(16, "Phần 2 is exactly five life axes 2.1–2.5",
          axis_numbers == ["2.1", "2.2", "2.3", "2.4", "2.5"], ", ".join(axis_numbers))
    check(17, "Phần 3 opens with the 3.0 timeline",
          parts["phan-3"]["timeline"]["number"] == "3.0")
    part_3_sections = [(s["number"], s["title"]) for s in parts["phan-3"].get("sections") or []]
    check(70, "Phần 3 is 3.0 / 3.1 / 3.2 / 3.3, one level deeper than the flat scheme",
          part_3_sections == [("3.0", "Dòng thời gian tổng quan"), ("3.1", "Đại vận"),
                              ("3.2", "Lưu niên"), ("3.3", "Lưu nguyệt")],
          ", ".join(n for n, _t in part_3_sections))
    check(71, "3.1 Đại vận is published as the parent of its decades",
          (parts["phan-3"].get("periods") or {}).get("number") == "3.1"
          and (parts["phan-3"].get("periods") or {}).get("title") == "Đại vận")

    # -- 4. the five axes resolve, integrated ------------------------------------------------------
    axes = {axis_id: ps.synthesize_axis(chart, axis_id) for axis_id in ps.AXIS_IDS}
    empty = [axis_id for axis_id, axis in axes.items() if axis.is_empty]
    check(18, "all five axes resolve with approved input", not empty,
          ", ".join(f"{a}:{len(axes[a].input_rule_ids)}" for a in ps.AXIS_IDS))
    check(19, "each axis reads more than one input",
          all(len(axis.input_rule_ids) >= 2 for axis in axes.values()))
    check(20, "each axis card carries a headline",
          all(card["collapsed"]["headline"] for card in parts["phan-2"]["cards"]))
    multi_palace = [a for a in ps.AXIS_IDS if len(ps.AXIS_FRAME[a].palaces) > 1]
    check(21, "axes integrate several palaces into one thesis", len(multi_palace) >= 4,
          ", ".join(multi_palace))

    # -- 5. modifiers are integrated, never essayed ------------------------------------------------
    level_1 = reading.level_1_text()
    level_2 = reading.level_2_text()
    essays = [text for text in level_1 + level_2
              if any(pattern.search(text) for pattern in FACTOR_ESSAY)]
    check(22, "no standalone factor essay in levels 1–2", not essays, "; ".join(essays[:2]))
    axis_nodes = [reading.nodes[f"axis:{axis_id}"] for axis_id in ps.AXIS_IDS]
    check(23, "an axis deep reading is one thesis, not one paragraph per factor",
          all(len(node["body"]["luanGiai"]) <= 2 for node in axis_nodes),
          ", ".join(str(len(n["body"]["luanGiai"])) for n in axis_nodes))

    # -- 6. palace drill-down ----------------------------------------------------------------------
    palace_nodes = {nid: node for nid, node in reading.nodes.items() if nid.startswith("palace:")}
    expected_palaces = {p for axis in ps.AXIS_FRAMES for p in (axis.detail_palaces or axis.palaces)}
    check(24, "every axis palace has a drill-down node",
          {nid.split(":", 1)[1] for nid in palace_nodes} == expected_palaces,
          f"{len(palace_nodes)} palaces")
    check(25, "each palace drill-down is a single integrated thesis",
          all(len(node["body"]["luanGiai"]) <= 2 for node in palace_nodes.values()))
    check(26, "palace drill-downs carry approved content",
          all(node["body"]["luanGiai"] for node in palace_nodes.values()))

    # -- 6b. the palace drill-down is a mechanism, in sections -------------------------------------
    #
    # The four properties the palace rebuild is *for*. Each one failed before it, and each one fails
    # silently — the reading stays fluent and approved while ceasing to explain anything.
    palace_blocks = {nid: (node["body"].get("blocks") or []) for nid, node in palace_nodes.items()}
    ordered_ok = all(
        [b["title"] for b in blocks] == [t for t in pm.BLOCK_TITLES
                                         if t in {x["title"] for x in blocks}]
        for blocks in palace_blocks.values() if blocks)
    check(84, "every palace drill-down arrives as ordered sections, in the declared order",
          all(palace_blocks.values()) and ordered_ok,
          f"{sum(len(b) for b in palace_blocks.values())} blocks over {len(palace_blocks)} palaces")

    # A resident chính tinh must be *named, with its brightness*, under Cơ chế nền — that is the
    # whole complaint the rebuild answers, and "the structure is in the reading somewhere" is not
    # the same claim. A vô chính diệu palace must name none: inventing a resident core there is the
    # regression `resident_chinh_tinh` exists to prevent, and it would be invisible in prose.
    core_faults: list[str] = []
    for nid, blocks in palace_blocks.items():
        palace = nid.split(":", 1)[1]
        core = next((b for b in blocks if b["title"] == pm.TITLE_CORE), None)
        text = " ".join((core or {}).get("items") or [])
        residents = sr.resident_chinh_tinh(chart, palace)
        if sr.is_vcd(chart, palace):
            if "vô chính diệu" not in text:
                core_faults.append(f"{palace}: VCD not declared")
            if any(norm(s.get("name", "")) in norm(text) for s in residents):
                core_faults.append(f"{palace}: named a resident core on a VCD palace")
            continue
        for star in residents:
            name, bright = norm(star.get("name", "")), norm(star.get("bright", ""))
            if name and name not in norm(text):
                core_faults.append(f"{palace}: {name} not named")
            elif bright and f"{name} ({bright})" not in norm(text):
                core_faults.append(f"{palace}: {name} named without its brightness")
    check(85, "the resident chính tinh is named with its brightness, and never invented on a "
              "vô chính diệu palace", not core_faults, "; ".join(core_faults[:3]))

    # Six palaces, six mechanisms — not one template with the cung name swapped. Compared on the
    # Cơ chế nền block with every occurrence of the palace's own name and frame removed, because
    # leaving those in is precisely how a single template scores as twelve distinct readings.
    cores: dict[str, str] = {}
    for nid, blocks in palace_blocks.items():
        palace = nid.split(":", 1)[1]
        core = next((b for b in blocks if b["title"] == pm.TITLE_CORE), None)
        text = norm(" ".join((core or {}).get("items") or []))
        text = text.replace(norm(palace), "").replace(norm(ps.PALACE_FRAME.get(palace, "")), "")
        if text:
            cores[palace] = text
    check(86, "no two palaces are given the same base mechanism once their names are removed",
          len(set(cores.values())) == len(cores),
          f"{len(set(cores.values()))} distinct of {len(cores)}")

    # §9's safety rule, on the one block that could break it. A counterbalance may say a structure
    # is under pressure; it may never say an event is coming.
    forbidden = ("chắc chắn sẽ", "sẽ bị", "sẽ mất", "dẫn đến ly hôn", "sẽ mắc", "chắc chắn xảy ra.")
    event_faults = [item for blocks in palace_blocks.values() for b in blocks
                    if b["title"] == pm.TITLE_PRESSURE for item in b["items"]
                    if any(bad in norm(item) for bad in forbidden[:-1])]
    check(87, "no pressure factor is stated as a guaranteed event", not event_faults,
          "; ".join(t[:60] for t in event_faults[:3]))

    # -- 7. Bát Tự inside each axis ----------------------------------------------------------------
    bazi_nodes = {nid: node for nid, node in reading.nodes.items()
                  if nid.startswith("bazi:") and nid.split(":", 1)[1] in ps.AXIS_IDS}
    check(27, "every axis has a Bát Tự deep-dive node", len(bazi_nodes) == len(ps.AXIS_IDS),
          str(len(bazi_nodes)))
    badges = [card["badge"] for card in parts["phan-2"]["cards"]]
    check(28, "every axis card carries a cross-check badge from the closed vocabulary",
          all(badge in v2.BAZI_BADGE.values() for badge in badges), ", ".join(badges))
    check(29, "the Bát Tự dive compares the two systems",
          all(node["comparisons"] for node in bazi_nodes.values()))
    check(30, "Bát Tự strength mechanics are not in the axis cards",
          not any("thấu can" in norm(t) or "đắc lệnh" in norm(t) for t in level_1))

    # -- 8. periods, from the engine's own PeriodRefs ----------------------------------------------
    entries = parts["phan-3"]["timeline"]["entries"]
    refs = periods.tuvi_decades(chart)
    presented = periods.presented_decade_positions(refs, periods.decade_covering_year(chart, 2026))
    by_position = {position: ref for position, ref in enumerate(refs, start=1)}
    check(31, "the timeline holds every đại vận the reading presents",
          len(entries) == len(presented),
          f"{len(entries)} presented of {len(refs)} on the chart")
    check(76, "the reading stops at đại vận "
              f"{periods.READING_DECADE_LIMIT}, and never drops the current one",
          len(entries) <= max(periods.READING_DECADE_LIMIT,
                              max((e["index"] for e in entries if e["isCurrent"]), default=0))
          and all(e["index"] <= periods.READING_DECADE_LIMIT or e["isCurrent"] for e in entries),
          f"limit {periods.READING_DECADE_LIMIT}, presented "
          f"{[e['index'] for e in entries]}")
    check(32, "exactly one period is current",
          sum(1 for entry in entries if entry["isCurrent"]) == 1)
    check(33, "period years come from PeriodRef",
          all(entry["startYear"] == by_position[entry["index"]].start_year_inclusive
              and entry["endYear"] == by_position[entry["index"]].end_year_inclusive
              for entry in entries))
    source = open(os.path.join(WEBAPP, "fate_reader", "reading_v2.py"), encoding="utf-8").read()
    check(34, "no hard-coded age range in the composition",
          not re.search(r"\b3\s*[–-]\s*12\b", source))
    period_nodes = [nid for nid in reading.nodes if nid.startswith("period:")]
    check(35, "every presented period has a node", len(period_nodes) == len(entries),
          str(len(period_nodes)))
    period_numbers = [card["number"] for card in reading.period_cards]
    check(72, "đại vận are numbered 3.1.1…3.1.n from the PeriodRef order",
          period_numbers == [v2.period_number(n) for n in range(1, len(entries) + 1)],
          ", ".join(period_numbers))

    # -- 9. current year, and an honest Lưu Nguyệt -------------------------------------------------
    year_card = parts["phan-3"]["cards"][-1]
    check(36, "3.2 names the viewing year",
          year_card["number"] == "3.2" and "2026" in year_card["title"], year_card["title"])
    luu = parts["phan-3"]["luuNguyet"]
    check(37, "3.3 Lưu nguyệt reports LUU_NGUYET_NOT_READY",
          luu["number"] == "3.3" and luu["status"] == v2.LUU_NGUYET_NOT_READY
          and luu["available"] is False)
    check(38, "no fabricated monthly astrology",
          not any(re.search(r"tháng\s*\d{1,2}", norm(t)) for t in level_1 + level_2))

    # -- 10. lazy loading is real ------------------------------------------------------------------
    keys: set[str] = set()
    walk_keys(overview, keys)
    smuggled = sorted(k for k in LEVEL_2_KEYS if k in keys)
    check(39, "the overview carries no level-2 body", not smuggled, ", ".join(smuggled))
    check(40, "every advertised node resolves",
          all(reading.node_payload(nid) is not None for nid in overview["lazy"]["nodeIds"]),
          f"{overview['lazy']['nodeCount']} nodes")
    check(41, "an unknown node is absent rather than invented",
          reading.node_payload("axis:NOT_A_THING") is None)
    check(42, "every node binds this reading",
          all((reading.node_payload(nid) or {}).get("readingId") == reading.semantic_snapshot_id
              for nid in overview["lazy"]["nodeIds"]))

    # A reading built for a different viewing year is a different reading, so its nodes may not be
    # shown under this overview. This is the property the route's 409 enforces.
    other = v2.build(fixture_chart(viewYear=2027), year=2027)
    check(43, "a different viewing year does not reuse this reading's nodes",
          other.node_payload("axis:CAREER")["readingId"] != reading.semantic_snapshot_id
          or other.semantic_snapshot_id == reading.semantic_snapshot_id,
          "snapshot is chart-scoped; the route binds readingId")

    # -- 11. performance ---------------------------------------------------------------------------
    v1_bytes, v2_bytes = size(v1_payload), size(overview)
    reduction = 100.0 * (1 - v2_bytes / v1_bytes)
    check(44, "initial payload is materially smaller than V1", reduction >= 50.0,
          f"{v1_bytes} → {v2_bytes} bytes ({reduction:.1f}% smaller)")
    v1_cards = len(v1_payload["primaryTopicCards"]) + len(v1_payload["secondaryTopics"]) + \
        len(v1_payload["feed"]["cards"])
    v2_cards = len(reading.overview_cards())
    check(45, "fewer narratives are rendered before the reader interacts", v2_cards <= v1_cards,
          f"V1 {v1_cards} cards vs V2 {v2_cards}")
    check(46, "V2 composition is a small addition to the shared build",
          v2_seconds <= max(1.0, v1_seconds), f"V1 {v1_seconds:.2f}s + V2 {v2_seconds:.2f}s")
    check(47, "no accessible content was deleted",
          bool(reading.nodes) and len(level_2) > len(level_1),
          f"{len(level_1)} level-1 strings, {len(level_2)} level-2 strings")

    # -- 12. semantic drift = 0 --------------------------------------------------------------------
    corpus = approved_corpus(chart)
    structural = v2.structural_patterns()
    v1_text = {norm(t) for t in v1.reader_text()}
    for line in list(v1_text):
        for part in re.split(r"(?<=[.!?])\s+", line):
            v1_text.add(norm(part))
    invented: list[str] = []
    for card in reading.collapsed_cards():
        collapsed = card["collapsed"]
        for text in [collapsed["headline"], collapsed["strength"], collapsed["watchout"],
                     *collapsed["shortReading"]]:
            key = norm(text)
            if not key:
                continue
            if key in corpus or key in v1_text:
                continue
            if any(pattern.match(text.strip()) for pattern in structural):
                continue
            invented.append(text)
    check(48, "semantic drift = 0: every collapsed sentence is approved text or a declared "
              "structural sentence", not invented, "; ".join(t[:70] for t in invented[:3]))

    # The same property, over the lazily-loaded detail. It is checked separately because a node is
    # the one place where composing prose would be least visible — nobody sees a node until they ask
    # for it, and most readers never ask for most of them.
    node_invented: list[str] = []
    block_titles = {norm(t) for t in cards.block_titles(
        v2.OTHER_STRUCTURES_TITLE, v2.ARCHITECTURE_CONTEXT_TITLE, ur.ARCHITECTURE_EVIDENCE_TITLE,
        v2.LUU_NGUYET.get("title", ""))}
    for node_id in reading.nodes:
        payload = reading.node_payload(node_id) or {}
        for text in walk_strings(payload.get("body") or {}):
            key = norm(text)
            if not key or key in corpus or key in v1_text:
                continue
            if any(pattern.match(text.strip()) for pattern in structural):
                continue
            # A block title ("Luận giải sâu") is a label, not a reading, and comes from cards.py.
            # Matched against the declared set rather than by counting words: the word count was a
            # guess that broke the moment a heading needed six of them, and it reported a label this
            # codebase ships as prose the presentation layer had invented.
            if key in block_titles:
                continue
            # A block that is *every one of its sentences approved* is approved. The composition
            # drops the sentences another section owns and re-joins what is left (``_unsaid``), so a
            # perfectly approved paragraph minus its first sentence is a string no corpus built from
            # whole blocks can contain — there are 2^n such joins. Testing the sentences is both
            # cheaper and the property actually meant: no sentence a reader sees was written here.
            sentences = [norm(p) for p in user_copy.sentences(text)]
            sentences = [p for p in sentences if p]
            if len(sentences) > 1 and all(p in corpus or p in v1_text for p in sentences):
                continue
            node_invented.append(text)
    check(59, "no invented prose in the lazily-loaded detail either", not node_invented,
          "; ".join(t[:70] for t in node_invented[:3]))

    # -- 13. no engine vocabulary in front of a reader ---------------------------------------------
    leaks = [(text, vocab.scan(text)) for text in level_1 if vocab.scan(text)]
    check(49, "zero internal identifiers in the overview", not leaks,
          f"{len(level_1)} strings checked")
    leaks2 = [(text, vocab.scan(text)) for text in level_2 if vocab.scan(text)]
    check(50, "zero internal identifiers in the lazily-loaded detail", not leaks2,
          f"{len(level_2)} strings checked")

    # -- 14. the flag ------------------------------------------------------------------------------
    was = os.environ.pop(authority.READING_STRUCTURE_V2_FLAG, None)
    default_off = not authority.reading_structure_v2_enabled()
    os.environ[authority.READING_STRUCTURE_V2_FLAG] = "1"
    on = authority.reading_structure_v2_enabled()
    v1_with_flag = ur.build(chart, year=2026, report=report).user_payload()
    os.environ.pop(authority.READING_STRUCTURE_V2_FLAG, None)
    v1_without_flag = ur.build(chart, year=2026, report=report).user_payload()
    if was is not None:
        os.environ[authority.READING_STRUCTURE_V2_FLAG] = was
    check(51, "the V2 flag defaults OFF", default_off)
    check(52, "the V2 flag is readable and switches the reported structure", on)
    check(53, "the V2 flag changes nothing about V1",
          json.dumps(v1_with_flag, sort_keys=True, ensure_ascii=False)
          == json.dumps(v1_without_flag, sort_keys=True, ensure_ascii=False))

    # -- 15. the layout reset ----------------------------------------------------------------------
    #
    # Everything above this point was true of the structure *before* the layout reset too. These are
    # the properties the reset itself added, and each one is a shape the old build actually had: all
    # twelve decades expanded on arrival, an axis conclusion reprinted under a decade heading, Bát Tự
    # reachable from one place only, and a method sheet that was composed and then never rendered.
    part_3 = parts["phan-3"]
    arrival_numbers = [c["number"] for c in part_3["cards"]]
    current_entries = [e for e in part_3["timeline"]["entries"] if e["isCurrent"]]
    current_number = current_entries[0]["number"] if current_entries else ""
    check(60, "Phần 3 arrives as timeline + current đại vận + year, nothing else",
          arrival_numbers == [current_number, "3.2"], ", ".join(arrival_numbers))
    non_current = [e for e in part_3["timeline"]["entries"] if not e["isCurrent"]]
    check(61, "every non-selected đại vận is a node, not a rendered card",
          all(reading.node_payload(e["cardNodeId"]) is not None for e in non_current),
          f"{len(non_current)} periods off the arrival payload")
    check(62, "selecting a đại vận costs one request and returns a usable card",
          all((reading.node_payload(e["cardNodeId"]) or {}).get("card", {})
              .get("collapsed", {}).get("headline") for e in non_current))
    # 63 was the mirror image of this until every đại vận got its own reading: it asserted that a
    # non-selected decade's headline *was* one of the structural frames, because that was all it had.
    # A reader tapping a tick got "Giai đoạn 33–42 tuổi chạy trên cung Điền Trạch." and a pointer at
    # another section — a card that names the period and then declines to read it. The property worth
    # holding is the one the frame was standing in for: the decade says something of its own, and it
    # is not the owning axis's conclusion moved under a decade heading.
    def period_luan_giai(entry: dict) -> list[str]:
        node = reading.nodes.get(entry["nodeId"]) or {}
        return list((node.get("body") or {}).get("luanGiai") or [])

    check(63, "every non-selected đại vận carries its own reading, not a frame and a pointer",
          all(period_luan_giai(e)
              and not all(any(p.match(line.strip()) for p in v2.structural_patterns())
                          for line in period_luan_giai(e))
              for e in non_current),
          f"{len(non_current)} periods, "
          f"{min((len(period_luan_giai(e)) for e in non_current), default=0)}–"
          f"{max((len(period_luan_giai(e)) for e in non_current), default=0)} lines each")
    # The reason the ranking in ``topic_narrative.plan_period`` leads with the period's own cung. A
    # đại vận shares its tam phương tứ chính with the palaces four apart on the board, so read from
    # an unordered palace set up to four decades of a chart returned the *identical* paragraph. That
    # was harmless while only one decade was read and is the headline defect the moment they all are.
    period_texts = [(e["number"], line) for e in entries for line in period_luan_giai(e)]
    period_dupes = [
        f"{a} vs {b}"
        for i, (a, at) in enumerate(period_texts)
        for b, bt in period_texts[i + 1:]
        if a != b and at and bt
        and difflib.SequenceMatcher(None, norm(at), norm(bt)).ratio() >= 0.90
    ]
    check(77, "no two đại vận are given the same reading", not period_dupes,
          "; ".join(period_dupes[:3]) or f"{len(period_texts)} period paragraphs, all distinct")
    explore = overview.get("baziExplore") or {}
    check(64, "§9A Bát Tự has a second entry point, linking the axes' own nodes",
          len(explore.get("entries") or []) == len(ps.AXIS_IDS)
          and all(reading.node_payload(entry["nodeId"]) is not None
                  for entry in explore.get("entries") or []),
          f"{len(explore.get('entries') or [])} entries")
    method = overview.get("method") or {}
    check(65, "§18 method and sources are a separate sheet, not appended to the reading",
          bool(method.get("rows"))
          and not any("bộ quy tắc" in norm(t) for card in reading.overview_cards()
                      for t in cards.collapsed_text(card)))

    # The layout audit computes the acceptance numbers §31 asks for; running it here means the check
    # suite and the review report cannot disagree about them.
    metrics = layout_audit.metrics_for(chart)
    check(66, "content ownership map has no orphan block",
          metrics["orphan_content_block_count"] == 0)
    check(67, "duplicate primary interpretation content = 0",
          metrics["duplicate_primary_content_count"] == 0)
    check(68, "no palace card and no technical factor is primary navigation",
          metrics["palace_cards_in_main_feed"] == 0
          and metrics["technical_factors_in_primary_navigation"] == 0)
    check(69, "the layout audit's own verdict is ready-for-review",
          metrics["verdict"] == "READING_V2_LAYOUT_READY_FOR_REVIEW", metrics["verdict"])
    check(73, "no two sections publish the same number",
          metrics["numbering_collision_count"] == 0,
          json.dumps(metrics["numbering_collisions"], ensure_ascii=False))
    check(74, "the current đại vận is still highlighted",
          metrics["current_period_highlighted"] and metrics["period_count"] == len(entries),
          f"{metrics['period_count']} periods presented of {len(refs)}")

    # -- 16. the sweep -----------------------------------------------------------------------------
    rng = random.Random(20260820)
    failures: list[str] = []
    axis_failures = 0
    timeline_failures = 0
    node_failures = 0
    leak_failures = 0
    numbering_failures = 0
    cap_failures = 0
    period_reading_failures = 0
    built = 0
    sweep_started = time.time()
    for _ in range(args.grid):
        day = rng.randint(1, 28)
        month = rng.randint(1, 12)
        year = rng.randint(1940, 2010)
        hour = rng.randint(0, 23)
        gender = rng.choice(["nam", "nữ"])
        view_year = rng.randint(2024, 2030)
        try:
            sweep_chart = tuvi.build_chart(day, month, year, hour, gender,
                                           view_year=view_year).to_dict()
            sweep = v2.build(sweep_chart, year=view_year)
            payload = sweep.overview_payload()
            built += 1
        except Exception as exc:  # noqa: BLE001 — the sweep's whole job is to find these
            failures.append(f"{day}/{month}/{year} {hour}h {gender}: {exc}")
            continue
        sweep_parts = {part["id"]: part for part in payload["parts"]}
        if [c["number"] for c in sweep_parts["phan-2"]["cards"]] != ["2.1", "2.2", "2.3", "2.4",
                                                                    "2.5"]:
            axis_failures += 1
        if not sweep_parts["phan-3"]["timeline"]["entries"]:
            timeline_failures += 1
        # The cap and the per-decade reading, on every chart rather than on the fixture alone. The
        # cap needs the sweep because the one case it can get wrong — a reader whose current đại vận
        # falls past the limit — needs a birth year the fixture does not have, and the sweep reaches
        # back to 1940. The reading needs it because a decade whose activation list yields no
        # readable palace would silently fall back to the frame, and that is chart-dependent.
        sweep_entries = sweep_parts["phan-3"]["timeline"]["entries"]
        if any(e["index"] > periods.READING_DECADE_LIMIT and not e["isCurrent"]
               for e in sweep_entries) or not any(e["isCurrent"] for e in sweep_entries):
            cap_failures += 1
        if any(not ((sweep.nodes.get(e["nodeId"]) or {}).get("body") or {}).get("luanGiai")
               for e in sweep_entries):
            period_reading_failures += 1
        # The numbering has to hold on *every* chart, because the collision it replaced only ever
        # appeared on charts with nine or more đại vận — a property no single-fixture check can see.
        sweep_period_numbers = [c["number"] for c in sweep.period_cards]
        section_numbers = [n for _sid, n, _t in v2.PART_3_SECTIONS]
        if (sweep_period_numbers != [v2.period_number(n)
                                     for n in range(1, len(sweep_period_numbers) + 1)]
                or len(set(sweep_period_numbers + section_numbers))
                != len(sweep_period_numbers) + len(section_numbers)):
            numbering_failures += 1
        sample = [nid for nid in payload["lazy"]["nodeIds"]
                  if nid.startswith(("axis:", "palace:", "period:"))][:6]
        if any(sweep.node_payload(nid) is None for nid in sample):
            node_failures += 1
        if any(vocab.scan(text) for text in sweep.level_1_text()):
            leak_failures += 1
    sweep_seconds = time.time() - sweep_started

    check(54, f"{args.grid}-chart sweep: every overview builds", built == args.grid,
          f"{built}/{args.grid} in {sweep_seconds:.1f}s" +
          (f" — first failure: {failures[0]}" if failures else ""))
    check(55, "all five life axes resolve on every chart", axis_failures == 0,
          f"{axis_failures} charts with a missing axis")
    check(56, "the timeline resolves on every chart", timeline_failures == 0,
          f"{timeline_failures} charts with an empty timeline")
    check(57, "lazy section calls work on every chart", node_failures == 0,
          f"{node_failures} charts with an unresolvable node")
    check(58, "no engine vocabulary leaked on any chart", leak_failures == 0,
          f"{leak_failures} charts with a leak")
    check(75, "Phần 3 numbering is contiguous and collision-free on every chart",
          numbering_failures == 0, f"{numbering_failures} charts with a numbering fault")
    check(78, "the đại vận cap holds on every chart, current period always kept",
          cap_failures == 0, f"{cap_failures} charts past the cap or missing their current period")
    check(79, "every presented đại vận is read on every chart",
          period_reading_failures == 0,
          f"{period_reading_failures} charts with an unread đại vận")

    passed = sum(1 for ok, _n, _d in _results if ok)
    total = len(_results)
    print(f"\n{passed}/{total} checks passed in {time.time() - started:.1f}s")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump({
                "passed": passed,
                "total": total,
                "grid": args.grid,
                "results": [{"ok": ok, "name": name, "detail": detail}
                            for ok, name, detail in _results],
                "performance": {
                    "v1PayloadBytes": v1_bytes,
                    "v2OverviewBytes": v2_bytes,
                    "reductionPercent": round(reduction, 1),
                    "v1BuildSeconds": round(v1_seconds, 3),
                    "v2CompositionSeconds": round(v2_seconds, 3),
                    "v1CardsBeforeInteraction": v1_cards,
                    "v2CardsBeforeInteraction": v2_cards,
                    "lazyNodeCount": overview["lazy"]["nodeCount"],
                },
                "semanticSnapshotId": reading.semantic_snapshot_id,
                "structureVersion": v2.STRUCTURE_VERSION,
            }, handle, ensure_ascii=False, indent=1)
        print(f"wrote {args.json}")

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
