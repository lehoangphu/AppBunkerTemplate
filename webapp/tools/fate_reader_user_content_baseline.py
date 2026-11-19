"""Measure ``USER_READING_V1`` levels 1–2 with the V2 detector, so before/after is one measurement.

§21 asks for a before/after, and a before/after is worth nothing if the two halves are measured
differently — or worse, if the *before* half is a number somebody remembered. So this script holds
the **detector** constant and varies only the **content**:

.. code-block:: powershell

    git worktree add --detach Q:\\temp\\fr-baseline <commit that shipped V1>
    Copy-Item webapp\\fate_reader\\user_copy.py Q:\\temp\\fr-baseline\\webapp\\fate_reader\\
    $env:FR_BASELINE_WEBAPP = "Q:\\temp\\fr-baseline\\webapp"
    $env:FR_BASELINE_OUT    = ".user_content_package\\v1_baseline.json"
    python webapp\\tools\\fate_reader_user_content_baseline.py
    git worktree remove --force Q:\\temp\\fr-baseline

It imports the *old* commit's ``user_reading`` and the *new* branch's ``user_copy`` — which is why
``user_copy.py`` has to be copied in: it did not exist at that commit. The chart, the year and
therefore the semantic snapshot are identical on both sides, so every difference the table reports
is a difference in copy.

V1 has no ``level_entries``: it predates the idea of labelling a string with its disclosure level.
The levels are reconstructed here from V1's own payload shape, which is unambiguous — the whole
``user_payload`` is levels 1 and 2 by construction (§27 puts evidence in a separate request), the
overview block and the card tiles are level 1, and everything else on a card is level 2. Keeping the
reconstruction here rather than in the shipped model is deliberate: it is archaeology about one old
commit, and it should not look like a supported API.
"""

from __future__ import annotations

import json
import os
import sys

BASE = os.environ["FR_BASELINE_WEBAPP"]
sys.path.insert(0, BASE)
os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import composition, tuvi  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402
from fate_reader import user_copy  # noqa: E402
from fate_reader import vocabulary as vocab  # noqa: E402


def entries(reading):
    out = []

    def add(level, field, value):
        if isinstance(value, str):
            if value:
                out.append((level, field, value))
        elif isinstance(value, (list, tuple)):
            for i, item in enumerate(value):
                add(level, f"{field}[{i}]", item)

    ov = reading.overview
    add("level1", "overview.takeaway", ov.get("takeaway", ""))
    add("level1", "overview.paragraphs", ov.get("paragraphs", []))
    add("level1", "overview.statusNote", ov.get("statusNote", ""))

    for card in list(reading.primary_topic_cards) + list(reading.secondary_topics):
        cid = card.topic_id
        add("level1", f"card[{cid}].title", card.title)
        for key, value in card.tile.items():
            add("level1", f"card[{cid}].tile.{key}", value)
        add("level2", f"card[{cid}].kicker", card.kicker)
        add("level2", f"card[{cid}].takeaway", card.takeaway)
        add("level2", f"card[{cid}].overview", card.overview)
        add("level2", f"card[{cid}].noiGon", card.noi_gon)
        add("level2", f"card[{cid}].bazi.lines", card.bazi.get("lines", []))
        add("level2", f"card[{cid}].bazi.note", card.bazi.get("note", ""))
        add("level2", f"card[{cid}].statusNote", card.status_note)

    for block in reading.core_profile.get("blocks", []):
        add("level2", f"core[{block.get('id', '')}].overview", block.get("overview", []))

    add("level2", "patternOverview.lede", reading.pattern_overview.get("lede", ""))
    add("level2", "patternOverview.items", reading.pattern_overview.get("items", []))
    add("level2", "patternOverview.note", reading.pattern_overview.get("note", ""))

    add("level2", "decadeTimeline.lede", reading.decade_timeline.get("lede", ""))
    for entry in reading.decade_timeline.get("entries", []):
        eid = entry.get("id", "")
        add("level2", f"decade[{eid}].focus", entry.get("focus", ""))
        add("level2", f"decade[{eid}].overview", entry.get("overview", []))

    for label, block in (("currentDecade", reading.current_decade),
                         ("currentYear", reading.current_year)):
        if not block:
            continue
        for key in ("takeaway", "decadeContext", "statusNote"):
            add("level2", f"{label}.{key}", block.get(key, ""))
        for key in ("overview", "activated", "noiGon"):
            add("level2", f"{label}.{key}", block.get(key, []))
        bazi = block.get("bazi") or {}
        add("level2", f"{label}.bazi.lines", bazi.get("lines", []))
        add("level2", f"{label}.bazi.note", bazi.get("note", ""))

    return out


def measure(rows, level):
    subset = [r for r in rows if r[0] == level]
    hits = user_copy.lint(subset)
    unexplained = [h for h in hits if h["classification"] == user_copy.MOVE_TO_LEVEL_3]
    return {
        "level": level,
        "strings": len(subset),
        "characters": sum(len(t) for _l, _f, t in subset),
        "methodologyLines": len(unexplained),
        "factCountReferences": len([h for h in unexplained if h["factCount"]]),
        "rawTechnicalLists": len([h for h in unexplained if "technical-list" in h["markers"]]),
        "rawInternalTerms": len([1 for _l, _f, t in subset if vocab.scan(t)]),
        "findings": unexplained[:40],
    }


def main() -> int:
    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", view_year=2026).to_dict()
    report = composition.build_report(chart, year=2026)
    reading = ur.build(chart, year=2026, report=report)
    rows = entries(reading)

    noi_gon = []
    for card in list(reading.primary_topic_cards) + list(reading.secondary_topics):
        noi_gon.append({"topicId": card.topic_id, "bulletCount": len(card.noi_gon),
                        "bullets": list(card.noi_gon)})

    bazi_notes = sorted({card.bazi.get("note", "") for card in
                         list(reading.primary_topic_cards) + list(reading.secondary_topics)})

    payload = {
        "presentationVersion": vocab.PRESENTATION_VERSION,
        "semanticSnapshotId": report["semanticSnapshotId"],
        "provenanceHash": report["provenanceHash"],
        "level1": measure(rows, "level1"),
        "level2": measure(rows, "level2"),
        "noiGon": noi_gon,
        "baziDistinctNotes": bazi_notes,
        "licensedInterpretationSentences": 0,
    }
    out = os.environ["FR_BASELINE_OUT"]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    print(json.dumps({
        "presentationVersion": payload["presentationVersion"],
        "level1": {k: v for k, v in payload["level1"].items() if k != "findings"},
        "level2": {k: v for k, v in payload["level2"].items() if k != "findings"},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
