"""§44 — the BEFORE / AFTER package for the deep-interpretation pass, on the review fixture.

A content pass cannot be accepted by a test. What a test *can* do is put the two versions of the
same section side by side, with the machinery that produced the second one shown next to it, so a
human reviewer answers §39's eight questions against evidence instead of against a word count.

BEFORE is not a stored snapshot. It is the same reading rendered with the deep layer switched off,
built from the same chart in the same process — so the diff is the pass and nothing else. A stored
baseline would drift silently the first time anything upstream changed, and would then be showing a
"before" that never existed.

Run::

    python webapp\\tools\\fate_reader_deep_interpretation_package.py
    python webapp\\tools\\fate_reader_deep_interpretation_package.py --out some\\dir
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)
os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from fate_reader import composition, tuvi  # noqa: E402
from fate_reader import deep_interpretation as di  # noqa: E402
from fate_reader import reading_v2 as v2  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: §38's review list, mapped onto the nodes that carry each section. ``palace:`` entries are the
#: three drill-downs the brief names explicitly (2.2.2, 2.3.3, 2.4.2).
SECTIONS: tuple[tuple[str, str], ...] = (
    ("1.1 Chân dung tổng thể", "overview:portrait"),
    ("1.2 Cơ chế bản thân", "overview:mechanism"),
    ("1.3 Quan hệ với môi trường", "overview:environment"),
    ("1.5 Nhịp cuộc đời", "overview:rhythm"),
    ("1.6 Điểm mạnh / mất cân bằng / mâu thuẫn", "overview:balance"),
    ("2.1 Con người & nội tâm", "axis:SELF"),
    ("2.2 Sự nghiệp & xã hội", "axis:CAREER"),
    ("2.2.2 Chi tiết cung Quan Lộc", "palace:Quan Lộc"),
    ("2.3 Tài chính & tài sản", "axis:WEALTH"),
    ("2.3.3 Chi tiết cung Điền Trạch", "palace:Điền Trạch"),
    ("2.4 Tình cảm & gia đình", "axis:FAMILY"),
    ("2.4.2 Chi tiết cung Phu Thê", "palace:Phu Thê"),
    ("2.5 Sức khỏe & áp lực", "axis:HEALTH"),
    ("3.8 Lưu niên", ""),          # resolved at run time from the view year
)


def build(view_year: int):
    chart = tuvi.build_chart(FIXTURE["day"], FIXTURE["month"], FIXTURE["year"], FIXTURE["hour"],
                             FIXTURE["gender"], view_year=view_year).to_dict()
    report = composition.build_report(chart, year=view_year)
    v1 = ur.build(chart, year=view_year, report=report)
    return chart, v2.build(chart, year=view_year, report=report, reading=v1)


def body_text(node: dict) -> tuple[list[str], list[str]]:
    body = node.get("body") or {}
    return list(body.get("luanGiai") or []), list(body.get("chieuSau") or [])


def words(lines) -> int:
    return sum(len(line.split()) for line in lines)


def current_period_node(reading) -> str:
    for nid, node in reading.nodes.items():
        if nid.startswith("period:") and node.get("isCurrent"):
            return nid
    return ""


def render(reading, view_year: int) -> tuple[str, list[dict]]:
    """The package as text, and the same thing as rows for the JSON summary."""
    out: list[str] = []
    rows: list[dict] = []
    sections = [(title, nid) for title, nid in SECTIONS if nid]
    sections.insert(-0 or len(sections), ("Đại vận hiện tại", current_period_node(reading)))
    sections.append((f"3.8 Lưu niên {view_year}", f"year:{view_year}"))

    out.append("FATE READER — V2 DEEP INTERPRETATION PASS")
    out.append("BEFORE / AFTER, on the review fixture: nữ, 06/05/1987, 10:00, viewing year "
               f"{view_year}.")
    out.append("")
    out.append("BEFORE is the same reading with the deep layer removed — thesis, strengths and")
    out.append("challenges. AFTER adds the synthesis block: mechanism, interaction, tension, when")
    out.append("each side shows, the two sides of one structure, and how it matures.")
    out.append("=" * 100)

    for title, nid in sections:
        node = reading.nodes.get(nid) or {}
        if not node:
            continue
        thesis, synthesis = body_text(node)
        record = node.get("deep") or {}
        out.append("")
        out.append("=" * 100)
        out.append(f"{title}   [{nid}]")
        out.append("=" * 100)
        out.append("")
        out.append(f"--- BEFORE ({words(thesis)} tokens) " + "-" * 60)
        for line in thesis:
            out.append(f"  {line}")
        out.append("")
        out.append(f"--- AFTER: adds {len(synthesis)} paragraphs ({words(synthesis)} tokens) "
                   + "-" * 30)
        for line in synthesis:
            out.append(f"  {line}")
        out.append("")
        out.append("--- THE MACHINERY BEHIND IT " + "-" * 60)
        out.append(f"  primary thesis      : {record.get('primaryThesis', '') or '—'}")
        out.append(f"  base mechanism      : {record.get('baseMechanism', '') or '—'}")
        out.append(f"  reinforcing factors : {', '.join(record.get('reinforcingFactors') or []) or '—'}")
        out.append("  counterbalancing    : "
                   f"{', '.join(record.get('counterbalancingFactors') or []) or '—'}")
        for relation in record.get("relations") or []:
            out.append(f"  relation            : {relation['relationshipType']} "
                       f"[{relation['affectedDimension'] or '—'}] "
                       f"{relation['subjectA']} → {relation['subjectB']}  "
                       f"rules={','.join(relation['supportingRuleIds'])}")
        for tension in record.get("tensions") or []:
            out.append(f"  tension             : {tension['sideA']} ↔ {tension['sideB']} "
                       f"in {tension['sharedDomain']}")
            out.append(f"      side A from     : {', '.join(tension['subjectsA'])}")
            out.append(f"      side B from     : {', '.join(tension['subjectsB'])}")
            out.append(f"      rules           : {', '.join(tension['supportingRuleIds'])}")
        for step in record.get("developmentPath") or []:
            out.append(f"  development       : {step['subject']}  "
                       f"rules={','.join(step['supportingRuleIds'])}")
        for anchor in record.get("technicalAnchors") or []:
            out.append(f"  technical anchor  : {anchor['subject']} "
                       f"({anchor['palace'] or 'chart-wide'})")
        out.append(f"  supporting rules    : {len(record.get('supportingRuleIds') or [])}")

        rows.append({
            "section": title,
            "nodeId": nid,
            "beforeParagraphs": len(thesis),
            "beforeTokens": words(thesis),
            "afterParagraphs": len(synthesis),
            "afterTokens": words(synthesis),
            "relations": len(record.get("relations") or []),
            "tensions": len(record.get("tensions") or []),
            "developmentSteps": len(record.get("developmentPath") or []),
            "technicalAnchors": len(record.get("technicalAnchors") or []),
            "supportingRuleIds": len(record.get("supportingRuleIds") or []),
        })
    return "\n".join(out), rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=os.path.join(WEBAPP, "..", "artifacts",
                                                      "fate_reader_deep_interpretation"))
    args = parser.parse_args()
    started = time.time()
    view_year = FIXTURE["viewYear"]

    _chart, reading = build(view_year)
    text, rows = render(reading, view_year)

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "fixture_before_after.txt"), "w", encoding="utf-8") as handle:
        handle.write(text + "\n")
    summary = {
        "fixture": FIXTURE,
        "structureVersion": reading.structure_version,
        "deepVersion": di.DEEP_VERSION,
        "readingId": reading.semantic_snapshot_id,
        "sections": rows,
        "totals": {
            "sections": len(rows),
            "sectionsDeepened": sum(1 for r in rows if r["afterParagraphs"]),
            "relations": sum(r["relations"] for r in rows),
            "tensions": sum(r["tensions"] for r in rows),
            "developmentSteps": sum(r["developmentSteps"] for r in rows),
        },
        "seconds": round(time.time() - started, 2),
    }
    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)

    print(f"wrote {out}")
    print(f"  {summary['totals']['sectionsDeepened']}/{summary['totals']['sections']} sections "
          "carry a synthesis block")
    print(f"  {summary['totals']['relations']} explicit interactions, "
          f"{summary['totals']['tensions']} tensions, "
          f"{summary['totals']['developmentSteps']} development steps")
    for row in rows:
        print(f"  {row['section']:<44} {row['beforeTokens']:>5} → "
              f"{row['beforeTokens'] + row['afterTokens']:>5} tokens")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
