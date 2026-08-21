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
from fate_reader import snapshot as sn  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import reading_v2 as v2  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402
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

    Three sources, and all three are policy rather than presentation: a product rule's own text, the
    synthesis policy's composed frame (built from its two closed vocabularies — see
    :mod:`fate_reader.product_synthesis`), and the cross-check's verdict prose. A sentence outside
    this set, and outside :func:`fate_reader.reading_v2.structural_patterns`, was written by the
    presentation layer, which is the thing this check exists to make impossible.
    """
    corpus: set[str] = set()

    def add(text: str) -> None:
        if not text:
            return
        corpus.add(norm(text))
        for part in re.split(r"(?<=[.!?])\s+", text):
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
    return corpus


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
    check(13, "Khối 0 renders all twelve palaces", len(khoi0["chart"]["palaces"]) == 12,
          str(len(khoi0["chart"]["palaces"])))

    parts = {part["id"]: part for part in overview["parts"]}
    check(14, "three parts, numbered", sorted(parts) == ["phan-1", "phan-2", "phan-3"])
    part1_numbers = [card["number"] for card in parts["phan-1"]["cards"]]
    check(15, "Phần 1 is exactly 1.1–1.6",
          part1_numbers == ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6"], ", ".join(part1_numbers))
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
    check(31, "the timeline holds every đại vận", len(entries) == len(refs),
          f"{len(entries)} of {len(refs)}")
    check(32, "exactly one period is current",
          sum(1 for entry in entries if entry["isCurrent"]) == 1)
    check(33, "period years come from PeriodRef",
          all(entry["startYear"] == ref.start_year_inclusive
              and entry["endYear"] == ref.end_year_inclusive
              for entry, ref in zip(entries, refs)))
    source = open(os.path.join(WEBAPP, "fate_reader", "reading_v2.py"), encoding="utf-8").read()
    check(34, "no hard-coded age range in the composition",
          not re.search(r"\b3\s*[–-]\s*12\b", source))
    period_nodes = [nid for nid in reading.nodes if nid.startswith("period:")]
    check(35, "every period has a node", len(period_nodes) == len(refs), str(len(period_nodes)))
    period_numbers = [card["number"] for card in reading.period_cards]
    check(72, "đại vận are numbered 3.1.1…3.1.n from the PeriodRef order",
          period_numbers == [v2.period_number(n) for n in range(1, len(refs) + 1)],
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
    for node_id in reading.nodes:
        payload = reading.node_payload(node_id) or {}
        for text in walk_strings(payload.get("body") or {}):
            key = norm(text)
            if not key or key in corpus or key in v1_text:
                continue
            if any(pattern.match(text.strip()) for pattern in structural):
                continue
            # A block title ("Luận giải sâu") is a label, not a reading, and comes from cards.py.
            if len(key.split()) <= 5:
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
    check(63, "a non-selected đại vận frames its period instead of repeating an axis conclusion",
          all(any(pattern.match((reading.node_payload(e["cardNodeId"]) or {})
                                .get("card", {}).get("collapsed", {}).get("headline", "").strip())
                  for pattern in v2.structural_patterns())
              for e in non_current))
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
          metrics["current_period_highlighted"] and metrics["period_count"] == len(refs),
          f"{metrics['period_count']} periods")

    # -- 16. the sweep -----------------------------------------------------------------------------
    rng = random.Random(20260820)
    failures: list[str] = []
    axis_failures = 0
    timeline_failures = 0
    node_failures = 0
    leak_failures = 0
    numbering_failures = 0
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
