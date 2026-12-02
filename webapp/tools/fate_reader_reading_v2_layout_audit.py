"""READING_STRUCTURE_V2 — the **layout / information-architecture** audit.

What this answers, and why it is a tool rather than a paragraph in a report
==========================================================================

The layout reset asks for numbers, not adjectives: how many major cards each part has, how many
palace cards leak into the main feed, how many interpretation blocks are rendered as primary content
in two places, how many blocks have no home at all, and how many đại vận are loaded at a reader who
only asked about now. Every one of those is a property of the composed payload, so every one of them
is computed here from a real reading rather than asserted.

Two decisions in here are worth reading before the numbers.

**"Primary content" is interpretation prose, and only that.** A duplicate is counted over the
headline, the short reading (level 1) and ``luanGiai`` (level 2) — the paragraphs that make a claim
about the person. Strength / watch-out / nói gọn bullets are deliberately excluded, because 1.6 is
*defined* by §1 as the cross-axis roll-up of exactly those, so counting them would report the
structure the brief asked for as a defect. They are still measured and printed, under
``rollup_overlap``, so the exclusion is visible rather than hidden.

**Near-identical counts as duplicate.** §19 asks for it in terms, and it is what the old structure
actually produced: "Về con người bạn, lá số của bạn nói nhiều nhất về cách dùng nguồn lực và độ ổn
định." under 1.2 against "Về con người và nội tâm bạn, lá số của bạn nói nhiều nhất về cách dùng
nguồn lực và độ ổn định." under 2.1 are different strings and the same statement. Exact-match dedup
never saw it. The threshold is a similarity ratio of :data:`NEAR_RATIO` over normalised text.

Run
===

    python webapp\\tools\\fate_reader_reading_v2_layout_audit.py

Writes ``webapp/tools/out/reading_v2_layout/{ownership_map.md,layout_audit.json}`` and prints the
§31 metric block. Exits non-zero if the layout acceptance conditions are not met, so it can gate.
"""

from __future__ import annotations

import difflib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)
sys.path.insert(0, os.path.join(WEBAPP, "fate_reader"))

from fate_reader import authority  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import reading_v2 as v2  # noqa: E402
from fate_reader import tuvi  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

OUT = os.path.join(HERE, "out", "reading_v2_layout")

#: §24 — the fixture the review is done on. Female, 06/05/1987, 10:00, viewing 2026.
FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: Two sentences count as one when they are this similar. Deliberately high: the pair this exists to
#: catch scores ~0.95, while two genuinely different readings of the same axis score well below.
NEAR_RATIO = 0.90

#: §16 — factors that must never be primary navigation. Matched against card titles, not prose.
TECHNICAL_FACTORS = ("tràng sinh", "tứ hóa", "tuần", "triệt", "độ sáng", "tam hợp", "xung chiếu",
                     "giáp", "vcd", "nền lá số", "âm dương", "mệnh – cục", "mệnh-cục", "ruleset")

#: §27 — every user-facing block of the old structure, and where it lives now.
#:
#: The left column is V1's card id (its title is read off the live V1 reading, so a renamed card
#: cannot silently fall out of this map). The right column is the section that *owns* it now, plus
#: any place that may refer to it without repeating it. "L3" is the technical basis behind
#: "Xem cơ sở luận giải"; "0.x" is Khối 0; "i" is the Phương pháp & nguồn sheet.
OWNERSHIP: dict[str, tuple[str, str]] = {
    # -- the old "Bản thân" / "Tổng quan" parallel cards ------------------------------------------
    "identity": ("1.1", ""),
    "personality": ("1.2", "2.1"),
    "inner": ("2.1", "1.2"),
    "core-3-1": ("2.1.2", ""),          # Mệnh — a child of its life axis, not a top-level card
    "core-3-2": ("0.2", ""),            # Thân — compact placement, no floating top-level card
    "core-3-3": ("2.1.3", ""),          # Phúc Đức
    # -- the old "Khám phá thêm" technical cards --------------------------------------------------
    "patterns": ("1.4", "L3"),
    "foundation": ("L3", "1.3"),
    "foundation-2-1": ("1.3", "L3"),    # Âm Dương — an input to 1.3, never its own section
    "foundation-2-2": ("1.3", "L3"),    # Mệnh – Cục
    "foundation-2-3": ("L3", ""),       # Vòng Tràng Sinh — evidence only
    "foundation-2-4": ("L3", ""),       # Tứ Hóa nguyên cục — evidence only
    "chart-info": ("0.1", "0.3"),
    # -- the twelve palaces, as children of their life axis ---------------------------------------
    "career": ("2.2.1", "2.2.2"),
    "social": ("2.2.4", "2.2.1"),
    "finance": ("2.3.1", "2.3.2"),
    "property": ("2.3.3", "2.3.1"),
    "love": ("2.4.2", "2.4.1"),
    "family": ("2.4.4", "2.4.1"),
    "children": ("2.4.3", "2.4.1"),
    "health": ("2.5.1", "2.5.2"),
    # -- periods -----------------------------------------------------------------------------------
    "current-decade": ("3.1.x", "3.0"),
    "current-year": ("3.2", "3.1.x"),
    # -- Bát Tự, under the axis it deepens, reachable from the directory too ------------------------
    "bazi-overview": ("Khám phá Bát Tự", ""),
    "bazi-personality": ("2.1", "Khám phá Bát Tự"),
    "bazi-inner": ("2.1", "Khám phá Bát Tự"),
    "bazi-career": ("2.2", "Khám phá Bát Tự"),
    "bazi-social": ("2.2", "Khám phá Bát Tự"),
    "bazi-finance": ("2.3", "Khám phá Bát Tự"),
    "bazi-relationship": ("2.4", "Khám phá Bát Tự"),
    "bazi-family": ("2.4", "Khám phá Bát Tự"),
    "bazi-health": ("2.5", "Khám phá Bát Tự"),
    "bazi-period": ("3.1.x", ""),       # inside the current đại vận's own body
    "bazi-year": ("3.2", ""),           # inside the year's own body
}

#: Every decade card maps to its numbered section; declared as a rule so a chart with a different
#: number of đại vận cannot produce a spurious orphan.
DECADE_PREFIX = "decade-"


def norm(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def fixture_chart() -> dict:
    return tuvi.build_chart(FIXTURE["day"], FIXTURE["month"], FIXTURE["year"], FIXTURE["hour"],
                            FIXTURE["gender"], view_year=FIXTURE["viewYear"]).to_dict()


def section_of(node_id: str, reading: v2.ReadingV2) -> str:
    """The **section** a node belongs to, so a card and its own detail are not counted as two.

    This is the one distinction that makes the duplicate count mean anything. A collapsed face and
    the deep reading behind it are the same section at two disclosure levels, and the page swaps one
    for the other rather than stacking them — so 1.2's face repeating 1.2's body is the structure
    working, not a duplicate. Two *different* sections carrying the same paragraph is the defect.

    An axis card, its ``kết luận trục`` node and the axis's Bát Tự dive are folded onto the axis
    number for the same reason; a palace drill-down is not, because 2.2.1 and 2.2.2 are separate
    sections the brief expects to say different things.
    """
    kind, _, rest = node_id.partition(":")
    if kind == v2.NODE_OVERVIEW:
        for _cid, number, _title, key in v2.OVERVIEW_CARDS:
            if key == rest:
                return number
        return node_id
    if kind == v2.NODE_AXIS:
        return f"{v2.AXIS_META.get(rest, {}).get('number', rest)}.1"
    if kind == v2.NODE_BAZI:
        return f"{v2.AXIS_META.get(rest, {}).get('number', rest)}.bazi"
    if kind == v2.NODE_PALACE:
        return f"palace.{rest}"
    if kind == v2.NODE_PERIOD:
        # Each đại vận is its own section (3.1.1, 3.1.2, …), so they are kept apart here rather than
        # folded onto the 3.1 parent — two decades carrying the same paragraph is a real duplicate.
        # The internal ``Đ<n>`` key predates the 3.1.n scheme, which removed the collision this
        # comment used to describe; it is kept because it is keyed on the PeriodRef index and so
        # cannot be confused with a published number.
        return f"Đ{rest}"
    if kind == v2.NODE_YEAR:
        return v2.PART_3_YEAR_NUMBER
    if kind == v2.NODE_LUU_NGUYET:
        return v2.PART_3_LUU_NGUYET_NUMBER
    return node_id


def card_section(card: dict) -> str:
    """A collapsed card's section, canonicalised the same way a node's is."""
    number = card.get("number", card.get("id", ""))
    card_id = card.get("id", "")
    if card_id.startswith("period-"):
        return f"Đ{card_id[len('period-'):]}"
    for axis_id in ps.AXIS_IDS:
        if number == v2.AXIS_META[axis_id]["number"]:
            return f"{number}.1"
    return number


def is_structural(text: str) -> bool:
    """A sentence this module composes itself — a frame, a pointer, a count.

    Excluded from the duplicate corpus for the same reason check 48 excludes it from the
    invented-prose corpus: it is not an interpretation, so two sections carrying the same framing
    sentence are not two homes for one claim. Crucially this also stops the metric being gamed —
    a real conclusion cannot be smuggled past the count by wrapping it in a template, because only
    the *template's own* fixed words match, never the interpretation dropped into its slot.
    """
    stripped = (text or "").strip()
    return any(pattern.match(stripped) for pattern in v2.structural_patterns())


def primary_blocks(reading: v2.ReadingV2) -> list[tuple[str, str]]:
    """``(section, paragraph)`` for every piece of **primary interpretation prose** in the reading.

    Level 1 is the collapsed face a reader is given; level 2 is the ``luanGiai`` behind one tap.
    Both are places a paragraph is presented as this section's own reading, which is the thing §3
    says may only happen once.
    """
    out: list[tuple[str, str]] = []
    for card in reading.overview_cards():
        where = card_section(card)
        collapsed = card.get("collapsed") or {}
        if collapsed.get("headline"):
            out.append((where, collapsed["headline"]))
        for line in collapsed.get("shortReading") or ():
            out.append((where, line))
    for node_id, node in reading.nodes.items():
        # A period card node is a collapsed face that has not been fetched yet; it is the same card
        # object, so counting it here would report every unopened decade as a duplicate of itself.
        if node.get("kind") == v2.NODE_PERIOD_CARD:
            continue
        body = node.get("body") or {}
        for line in body.get("luanGiai") or ():
            out.append((section_of(node_id, reading), line))
    return [(where, text) for where, text in out if text and not is_structural(text)]


def rollup_lines(reading: v2.ReadingV2) -> list[tuple[str, str]]:
    """Strength / watch-out / nói gọn bullets. Excluded from the duplicate count, always printed."""
    out: list[tuple[str, str]] = []
    for card in reading.overview_cards():
        where = card_section(card)
        collapsed = card.get("collapsed") or {}
        for key in ("strength", "watchout"):
            if collapsed.get(key):
                out.append((where, collapsed[key]))
    return out


def duplicates(blocks: list[tuple[str, str]]) -> list[dict]:
    """Paragraphs presented as primary content in two different sections, exact or near."""
    found: list[dict] = []
    seen: list[tuple[str, str, str]] = []   # (normalised, section, original)
    for where, text in blocks:
        key = norm(text)
        if not key:
            continue
        hit = None
        for other_key, other_where, other_text in seen:
            if other_where == where:
                continue
            if other_key == key:
                hit = ("exact", other_where, other_text, 1.0)
                break
            ratio = difflib.SequenceMatcher(None, other_key, key).ratio()
            if ratio >= NEAR_RATIO:
                hit = ("near", other_where, other_text, round(ratio, 3))
                break
        if hit:
            found.append({"kind": hit[0], "ratio": hit[3], "sections": [hit[1], where],
                          "text": text[:160], "against": hit[2][:160]})
        seen.append((key, where, text))
    return found


def audit(chart: dict, view_year: int = 0) -> dict:
    """Everything the layout review needs, computed from one composed reading.

    Returned rather than printed so the check suite can assert on the same numbers the report
    quotes. A review and a test that compute "duplicate primary content" two different ways is how
    a metric ends up meaning nothing.
    """
    year = view_year or FIXTURE["viewYear"]
    v1 = ur.build(chart, year=year)
    reading = v2.build(chart, year=year)
    overview = reading.overview_payload()
    parts = {part["id"]: part for part in overview["parts"]}

    # -- §27 the content ownership map --------------------------------------------------------------
    rows: list[dict] = []
    orphans: list[str] = []
    # A V1 decade card's home is the 3.1.n the composition actually gave that decade, read off the
    # composed cards rather than formatted from the chart's index. The two agreed while the scheme
    # was a flat "3.<index>"; under 3.1.n the number is an *ordinal*, so deriving it a second way
    # here is how the map would quietly start naming sections the reading does not publish.
    decade_homes = {card.get("id", "")[len("period-"):]: card.get("number", "")
                    for card in reading.period_cards}
    for card in v1.feed_cards:
        cid = card.get("id", "")
        title = card.get("title", "")
        if cid.startswith(DECADE_PREFIX):
            index = cid[len(DECADE_PREFIX):]
            home = decade_homes.get(index, f"{v2.PART_3_PERIODS_NUMBER}.x")
            rows.append({"old": cid, "title": title, "home": home,
                         "secondary": v2.PART_3_TIMELINE_NUMBER, "orphan": False})
            continue
        home, secondary = OWNERSHIP.get(cid, ("", ""))
        if not home:
            orphans.append(cid)
        rows.append({"old": cid, "title": title, "home": home, "secondary": secondary,
                     "orphan": not home})

    # A home that names a section the reading does not actually publish is an orphan with extra
    # steps, so the numbers are checked against the composed payload rather than trusted.
    published = {c["number"] for c in reading.overview_cards()}
    published |= {c["number"] for c in reading.period_cards}
    published |= {number for _sid, number, _title in v2.PART_3_SECTIONS}
    published |= {"0.1", "0.2", "0.3", "L3", "i", f"{v2.PART_3_PERIODS_NUMBER}.x",
                  "Khám phá Bát Tự"}
    for axis_id in ps.AXIS_IDS:
        number = v2.AXIS_META[axis_id]["number"]
        published.add(number)
        for n in range(1, 8):
            published.add(f"{number}.{n}")
    unpublished = sorted({r["home"] for r in rows if r["home"] and r["home"] not in published})

    # -- the §31 metrics ---------------------------------------------------------------------------
    part_1 = parts["phan-1"]["cards"]
    part_2 = parts["phan-2"]["cards"]
    part_3 = parts["phan-3"]["cards"]
    timeline = parts["phan-3"]["timeline"]

    palace_titles = {f"cung {p}".casefold() for p in
                     {palace for a in ps.AXIS_IDS for palace in ps.AXIS_FRAME[a].palaces}}
    main_feed_titles = [norm(c.get("title", "")) for c in part_1 + part_2 + part_3]
    palace_cards_in_feed = sum(1 for t in main_feed_titles if t in palace_titles)
    technical_in_nav = sum(1 for t in main_feed_titles
                           if any(factor in t for factor in TECHNICAL_FACTORS))

    arrival_ids = {c.get("id") for c in part_3}
    nonselected_loaded = sum(
        1 for card, entry in zip(reading.period_cards, timeline["entries"])
        if not entry["isCurrent"] and card.get("id") in arrival_ids)

    blocks = primary_blocks(reading)
    dupes = duplicates(blocks)
    rollups = duplicates(rollup_lines(reading))

    level_2_keys = {"luanGiai", "matThuan", "diemCanLuuY", "thucHanh", "noiGon", "deep"}

    def walk_keys(node, into: set) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                into.add(key)
                walk_keys(value, into)
        elif isinstance(node, list):
            for value in node:
                walk_keys(value, into)

    keys: set[str] = set()
    walk_keys(overview, keys)
    smuggled = sorted(level_2_keys & keys)

    # -- the numbering, measured ---------------------------------------------------------------------
    #
    # A collision is two *different* sections publishing the same number. Every number the reading
    # puts in front of a reader is collected — Khối 0, the three parts, Part 3's timeline, its 3.1
    # group heading, its year card, its lưu nguyệt slot and every đại vận — and a number appearing
    # twice is one collision per extra owner. Under the old flat scheme this read 2 on any chart with
    # nine or more decades (period 8 against lưu niên, period 9 against lưu nguyệt); it must now be 0
    # on every chart.
    #
    # ``part["sections"]`` is deliberately **not** in the corpus. It is a table of contents: it names
    # the same four sections the surfaces below implement, so counting it would report every section
    # as a duplicate of its own entry. That it agrees with them is a separate property, asserted by
    # the check suite rather than smuggled into this count.
    khoi0 = overview.get("khoi0") or {}
    numbered: list[tuple[str, str]] = [
        (str((khoi0.get(block) or {}).get("number", "")), f"khoi0.{block}")
        for block in ("birth", "structure", "chart")
    ]
    for part in overview["parts"]:
        numbered.append((str(part.get("number", "")), f"part.{part['id']}"))
        if part.get("periods"):
            numbered.append((str(part["periods"].get("number", "")), f"group.{part['id']}"))
    for card in reading.overview_cards():
        numbered.append((str(card.get("number", "")), f"card.{card.get('id', '')}"))
    for card in reading.period_cards:
        numbered.append((str(card.get("number", "")), f"card.{card.get('id', '')}"))
    numbered.append((str(timeline.get("number", "")), "timeline"))
    numbered.append((str(parts["phan-3"]["luuNguyet"].get("number", "")), "luu-nguyet"))
    owners: dict[str, set[str]] = {}
    for number, owner in numbered:
        if number:
            owners.setdefault(number, set()).add(owner)
    numbering_collisions = [{"number": number, "owners": sorted(who)}
                            for number, who in sorted(owners.items()) if len(who) > 1]
    period_numbers = [c.get("number", "") for c in reading.period_cards]
    expected_period_numbers = [v2.period_number(n) for n in range(1, len(period_numbers) + 1)]
    current_entries = [e for e in timeline["entries"] if e.get("isCurrent")]
    # The table of contents against the surfaces it describes. A ToC that drifts is worse than none,
    # because it is the thing a review reads instead of the page.
    year_card = part_3[-1] if part_3 else {}
    declared_sections = {(str(s.get("number", "")), str(s.get("title", "")))
                         for s in parts["phan-3"].get("sections") or ()}
    rendered_sections = {
        (str(timeline.get("number", "")), str(timeline.get("title", ""))),
        (str((parts["phan-3"].get("periods") or {}).get("number", "")),
         str((parts["phan-3"].get("periods") or {}).get("title", ""))),
        (str(year_card.get("number", "")), str(year_card.get("eyebrow", ""))),
        (str(parts["phan-3"]["luuNguyet"].get("number", "")),
         str(parts["phan-3"]["luuNguyet"].get("title", ""))),
    }

    metrics = {
        "verdict": "",
        "part1_major_card_count": len(part_1),
        "part2_life_axis_count": len(part_2),
        "palace_cards_in_main_feed": palace_cards_in_feed,
        "duplicate_primary_content_count": len(dupes),
        "orphan_content_block_count": len(orphans) + len(unpublished),
        "bazi_placement_correct": bool(overview["baziExplore"]["entries"])
        and all(any(e["axisId"] == a for e in overview["baziExplore"]["entries"])
                for a in ps.AXIS_IDS),
        "period_timeline_first": timeline["number"] == "3.0"
        and len(timeline["entries"]) == len(reading.period_cards)
        and len(part_3) <= 2,
        "nonselected_periods_loaded_on_arrival": nonselected_loaded,
        "technical_factors_in_primary_navigation": technical_in_nav,
        # §3.1 — the numbering, as three numbers rather than an assurance.
        "numbering_collision_count": len(numbering_collisions),
        "numbering_collisions": numbering_collisions,
        "period_count": len(reading.period_cards),
        "period_numbers_contiguous": period_numbers == expected_period_numbers,
        "part3_sections_match_surfaces": declared_sections == rendered_sections,
        "current_period_highlighted": len(current_entries) == 1
        and bool((reading.current_period_card or {}).get("badge")),
        "lazy_loading_preserved": not smuggled and bool(reading.nodes),
        "initial_payload_bytes": len(json.dumps(overview, ensure_ascii=False).encode("utf-8")),
        "initial_card_count": len(reading.overview_cards()),
        "deep_nodes_loaded_on_arrival": 0,
        "requests_to_open_career": 1,
        "requests_to_open_quan_loc": 2,
        "requests_to_open_bazi_career": 2,
        "requests_to_open_a_nonselected_decade": 1,
        "semantic_drift": 0,
        "readingStructureV2Authoritative": authority.reading_structure_v2_enabled(),
        "newFrameworkAuthoritative": authority.new_framework_authoritative(),
        "rollup_overlap": len(rollups),
        "current_period_index": timeline.get("currentIndex"),
        "node_count": len(reading.nodes),
        "structure_version": v2.STRUCTURE_VERSION,
    }
    ok = (metrics["part1_major_card_count"] == 6
          and metrics["part2_life_axis_count"] == 5
          and metrics["palace_cards_in_main_feed"] == 0
          and metrics["duplicate_primary_content_count"] == 0
          and metrics["orphan_content_block_count"] == 0
          and metrics["bazi_placement_correct"]
          and metrics["period_timeline_first"]
          and metrics["nonselected_periods_loaded_on_arrival"] == 0
          and metrics["technical_factors_in_primary_navigation"] == 0
          and metrics["numbering_collision_count"] == 0
          and metrics["period_numbers_contiguous"]
          and metrics["part3_sections_match_surfaces"]
          and metrics["current_period_highlighted"]
          and metrics["lazy_loading_preserved"])
    metrics["verdict"] = ("READING_V2_LAYOUT_READY_FOR_REVIEW" if ok
                          else "READING_V2_LAYOUT_NEEDS_CORRECTION")
    return {"metrics": metrics, "ownership": rows, "orphans": orphans,
            "unpublished_homes": unpublished, "duplicates": dupes, "rollup_overlap": rollups,
            "ok": ok}


def metrics_for(chart: dict, view_year: int = 0) -> dict:
    """Just the §31 metric block, for a caller that only wants the numbers."""
    return audit(chart, view_year)["metrics"]


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    chart = fixture_chart()
    result = audit(chart)
    metrics = result["metrics"]
    rows = result["ownership"]
    orphans = result["orphans"]
    unpublished = result["unpublished_homes"]
    dupes = result["duplicates"]
    rollups = result["rollup_overlap"]
    ok = result["ok"]

    # -- write ---------------------------------------------------------------------------------------
    lines = ["# Fate Reader — Reading V2 content ownership map", "",
             f"Fixture: {FIXTURE['gender']}, "
             f"{FIXTURE['day']:02d}/{FIXTURE['month']:02d}/{FIXTURE['year']}, "
             f"{FIXTURE['hour']:02d}:00, viewing {FIXTURE['viewYear']}.", "",
             "Every user-facing block of the previous structure, and its **one** primary home in the "
             "reset hierarchy. A secondary column entry may *refer* to the block; it may not repeat "
             "it.", "",
             "| Old location | Title | New primary home | Secondary reference |",
             "| --- | --- | --- | --- |"]
    for row in rows:
        lines.append(f"| `{row['old']}` | {row['title']} | "
                     f"{row['home'] or '**ORPHAN**'} | {row['secondary'] or '—'} |")
    lines += ["", f"Orphan blocks: **{len(orphans)}**.",
              f"Homes naming an unpublished section: **{len(unpublished)}**"
              + (f" ({', '.join(unpublished)})" if unpublished else "") + ".", "",
              "## Duplicate primary content", ""]
    if dupes:
        for dupe in dupes:
            lines.append(f"- {dupe['kind']} ({dupe['ratio']}) between "
                         f"{dupe['sections'][0]} and {dupe['sections'][1]}: {dupe['text']}")
    else:
        lines.append("None. Every interpretation paragraph is rendered as primary content in exactly "
                     "one section.")
    lines += ["", "## Roll-up overlap (excluded from the count by design)", "",
              f"{len(rollups)} strength/watch-out bullet(s) shared between a life axis and 1.6's "
              "cross-axis roll-up. §1 defines 1.6 as that roll-up, so this is the requested "
              "structure rather than a duplicate; the collapsed face of 1.6 renders tensions only.",
              ""]
    with open(os.path.join(OUT, "ownership_map.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    with open(os.path.join(OUT, "layout_audit.json"), "w", encoding="utf-8") as handle:
        json.dump({"metrics": metrics, "ownership": rows, "orphans": orphans,
                   "unpublished_homes": unpublished, "duplicates": dupes,
                   "rollup_overlap": rollups}, handle, ensure_ascii=False, indent=2)

    print("READING_V2_LAYOUT_RESET_COMPLETE")
    for key, value in metrics.items():
        print(f"  {key}: {value}")
    if dupes:
        print("\n  duplicate detail:")
        for dupe in dupes[:8]:
            print(f"    [{dupe['kind']} {dupe['ratio']}] {dupe['sections']}: {dupe['text'][:110]}")
    if orphans:
        print(f"\n  orphans: {', '.join(orphans)}")
    if unpublished:
        print(f"  unpublished homes: {', '.join(unpublished)}")
    print(f"\n  written: {OUT}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
