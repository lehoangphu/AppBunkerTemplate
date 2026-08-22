"""Does the V2 reading actually explain *why*, and does every explanation trace to an approved rule?

The deep-interpretation pass added mechanism, interaction, tension, conditions and development to
:mod:`fate_reader.reading_v2`. Word counts went up, and word counts are exactly what this pass must
not be judged by — §36 of the brief says so in terms ("do not pad to hit length; depth comes from
relationships, not word count"). So this suite checks the two properties that a longer reading can
have and a padded one cannot:

* **it is relational** — every deepened section names a mechanism, an interaction or a tension, and
  those vary across charts rather than being the same paragraph with different nouns (§40);
* **it is traceable** — every mechanism, tension and development step carries the approved rule ids
  it was derived from, and cites no rule the chart did not fire (§41).

It also guards the three failures the pass itself introduced and had to be corrected for, because
each of them was invisible to every check that already existed:

* a tension whose sides are named by ``PALACE_DOMAIN`` frames, which is identical on every chart;
* the same approved sentence pair rendered twice in one section under two different headings;
* a template slot landing after a full stop without being capitalised.

Run::

    python webapp\\tools\\check_fate_reader_deep_interpretation.py
    python webapp\\tools\\check_fate_reader_deep_interpretation.py --charts 12
"""

from __future__ import annotations

import argparse
import io
import os
import re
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
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import reading_v2 as v2  # noqa: E402
from fate_reader import synthesis_roles as sr  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

#: §38's review fixture. Named, not defaulted — every number this suite reports is about this chart.
FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: §40 asks for at least twelve diverse charts. Spread across both genders, all four seasons, both
#: halves of the day and sixty years, so "the mechanisms vary" is a claim about structure rather
#: than about one family of birthdays.
CANARY: tuple[dict, ...] = (
    {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ"},
    {"day": 21, "month": 11, "year": 1990, "hour": 3, "gender": "nam"},
    {"day": 2, "month": 1, "year": 1975, "hour": 23, "gender": "nữ"},
    {"day": 14, "month": 7, "year": 2001, "hour": 16, "gender": "nam"},
    {"day": 29, "month": 2, "year": 1980, "hour": 8, "gender": "nữ"},
    {"day": 9, "month": 9, "year": 1968, "hour": 12, "gender": "nam"},
    {"day": 17, "month": 3, "year": 1995, "hour": 19, "gender": "nữ"},
    {"day": 30, "month": 12, "year": 1963, "hour": 5, "gender": "nam"},
    {"day": 11, "month": 6, "year": 2008, "hour": 21, "gender": "nữ"},
    {"day": 25, "month": 8, "year": 1972, "hour": 1, "gender": "nam"},
    {"day": 4, "month": 10, "year": 1999, "hour": 14, "gender": "nữ"},
    {"day": 18, "month": 4, "year": 1984, "hour": 7, "gender": "nam"},
)

PASSED = 0
FAILED = 0


def check(number: int, name: str, ok: bool, detail: str = "") -> bool:
    global PASSED, FAILED
    if ok:
        PASSED += 1
    else:
        FAILED += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {number:02d} {name}" + (f" — {detail}" if detail else ""))
    return ok


def build(spec: dict, view_year: int = 2026):
    chart = tuvi.build_chart(spec["day"], spec["month"], spec["year"], spec["hour"],
                             spec["gender"], view_year=view_year).to_dict()
    report = composition.build_report(chart, year=view_year)
    v1 = ur.build(chart, year=view_year, report=report)
    return chart, v2.build(chart, year=view_year, report=report, reading=v1)


def norm(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def deep_records(reading) -> dict[str, dict]:
    """Every node that carries a deep record, keyed by node id."""
    return {nid: node["deep"] for nid, node in reading.nodes.items() if node.get("deep")}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--charts", type=int, default=len(CANARY),
                        help="how many canary charts to sweep (§40 asks for 12)")
    args = parser.parse_args()
    started = time.time()

    chart, reading = build(FIXTURE)
    records = deep_records(reading)
    # Every rule the reading is entitled to read. ``pi.evaluate`` emits a per-star firing only for
    # Mệnh, so a non-Mệnh palace's resident chính tinh is absent from it by construction — the
    # canonical activation record is deliberately left alone (see ``synthesis_roles.
    # domain_core_firings``). Those cores are nonetheless facts of this chart: the star is resident,
    # the rule is publishable, and both the synthesis and the deep layer now read them. Comparing
    # against ``evaluate`` alone would therefore report the core-binding fix as a traceability
    # breach, which is the opposite of what it is.
    fired = {f.rule_id for f in pi.evaluate(chart)}
    #: Every rule the reading is *entitled* to read, which is wider than what ``evaluate`` emits.
    #: ``evaluate`` publishes a per-star firing only for Mệnh, so a non-Mệnh palace's resident chính
    #: tinh is absent from it by construction — the canonical activation record is deliberately left
    #: alone (see ``synthesis_roles.domain_core_firings``). Those cores are nonetheless facts of this
    #: chart: the star is resident and the rule is publishable, and both the synthesis and the deep
    #: layer now read them. Comparing citations against ``fired`` alone would report the core-binding
    #: fix as a traceability breach, which is the opposite of what it is — while check 26 still holds
    #: ``fired`` itself to being unchanged, which is the property that actually matters.
    readable = {f.rule_id
                for f in sr.bind_domain_cores(chart, ps.PALACE_FRAME, pi.evaluate(chart))}

    # -- 1. the vocabulary is closed ---------------------------------------------------------------
    #
    # Seven since ``PARALLEL_EFFECT`` was added — two cores that both define a domain, agreeing on
    # nothing and opposing nothing. The count is asserted rather than derived on purpose: this is the
    # gate that makes adding a relation kind a deliberate act with a reviewed derivation behind it.
    check(1, "the relationship vocabulary is closed and non-empty",
          len(di.RELATIONSHIP_TYPES) == 7 and len(set(di.RELATIONSHIP_TYPES)) == 7,
          ", ".join(di.RELATIONSHIP_TYPES))
    check(2, "every declared template is published to the drift guard",
          all(t in di.DEEP_TEMPLATES for t in (
              di.TPL_MECHANISM_PAIR, di.TPL_MECHANISM_SINGLE, di.TPL_TENSION_SIDES,
              di.TPL_REL_PARALLEL,
              di.TPL_TWO_SIDED, di.TPL_DEVELOPMENT, di.TPL_TECHNICAL_ANCHOR)),
          f"{len(di.DEEP_TEMPLATES)} templates")
    patterns = v2.structural_patterns()
    check(3, "the reading compiles the deep templates into its structural patterns",
          len(patterns) >= len(di.DEEP_TEMPLATES), f"{len(patterns)} patterns")
    check(4, "every opposed pair with tension copy names both of its dimensions",
          all(a in pi.DIMENSIONS and b in pi.DIMENSIONS for a, b in di.TENSION_DETAIL),
          f"{len(di.TENSION_DETAIL)} pairs")
    check(5, "every tension pair is one the synthesis already recognises",
          all(any(pair == (a, b) for a, b, _ in ps.OPPOSED_DIMENSIONS)
              for pair in di.TENSION_DETAIL))

    # -- 2. the fixture's §38 sections actually gained depth ---------------------------------------
    deepened = ["overview:portrait", "overview:mechanism", "overview:environment",
                "overview:balance", "axis:SELF", "axis:CAREER", "axis:WEALTH", "axis:FAMILY",
                "axis:HEALTH"]
    missing = [nid for nid in deepened
               if not ((reading.nodes.get(nid) or {}).get("body") or {}).get("chieuSau")]
    check(6, "every §38 axis and overview section carries a synthesis block", not missing,
          ", ".join(missing) or f"{len(deepened)} sections")

    palaces = [nid for nid in reading.nodes if nid.startswith("palace:")]
    with_deep = [nid for nid in palaces
                 if ((reading.nodes[nid].get("body") or {}).get("chieuSau"))]
    check(7, "palace drill-downs explain their own mechanism",
          len(with_deep) >= max(1, len(palaces) // 2),
          f"{len(with_deep)}/{len(palaces)} palaces")

    check(8, "the current đại vận says what the period makes louder",
          any(node.get("isCurrent") and (node.get("body") or {}).get("chieuSau")
              for nid, node in reading.nodes.items() if nid.startswith("period:")),
          "")

    rhythm_body = (reading.nodes.get("overview:rhythm") or {}).get("body") or {}
    check(9, "1.5 compares periods by theme rather than listing palace names",
          bool(rhythm_body.get("chieuSau")), f"{len(rhythm_body.get('chieuSau') or [])} lines")

    # -- 3. the thesis guard is not weakened -------------------------------------------------------
    #
    # Checks 23/25 of the V2 suite cap ``luanGiai`` at two paragraphs so integration can never decay
    # back into one paragraph per factor. The synthesis lives in its own block precisely so that cap
    # keeps its original value; asserting it here as well means a future edit cannot quietly move
    # the deep lines back and relax the cap to make room.
    over = [nid for nid, node in reading.nodes.items()
            if len(((node.get("body") or {}).get("luanGiai")) or []) > 2
            and (nid.startswith("axis:") or nid.startswith("palace:"))]
    check(10, "the synthesis did not inflate the thesis block", not over, ", ".join(over[:3]))

    # -- 4. §41 traceability -----------------------------------------------------------------------
    untraceable: list[str] = []
    foreign: list[str] = []
    for nid, record in records.items():
        for tension in record.get("tensions") or []:
            if not tension.get("supportingRuleIds"):
                untraceable.append(f"{nid} tension {tension.get('sideA')}")
            foreign.extend(f"{nid}:{r}" for r in tension.get("supportingRuleIds") or []
                           if r not in readable)
        for step in record.get("developmentPath") or []:
            if not step.get("supportingRuleIds"):
                untraceable.append(f"{nid} development {step.get('subject')}")
            foreign.extend(f"{nid}:{r}" for r in step.get("supportingRuleIds") or []
                           if r not in readable)
        for relation in record.get("relations") or []:
            if not relation.get("supportingRuleIds"):
                untraceable.append(f"{nid} relation {relation.get('relationshipType')}")
            foreign.extend(f"{nid}:{r}" for r in relation.get("supportingRuleIds") or []
                           if r not in readable)
    check(11, "every tension, relation and development step names the rules behind it",
          not untraceable, "; ".join(untraceable[:3]))
    check(12, "no record cites a rule this chart never fired", not foreign,
          "; ".join(foreign[:3]))

    bad_type = [r.get("relationshipType") for record in records.values()
                for r in record.get("relations") or []
                if r.get("relationshipType") not in di.RELATIONSHIP_TYPES]
    check(13, "every relationship uses the closed vocabulary", not bad_type,
          ", ".join(str(t) for t in bad_type[:3]))

    bad_scope = [r.get("scope") for record in records.values()
                 for r in record.get("relations") or []
                 if r.get("scope") not in (di.SCOPE_AXIS, di.SCOPE_PALACE, di.SCOPE_PERIOD,
                                           di.SCOPE_OVERVIEW)]
    check(14, "every relationship records the scope it was derived at", not bad_scope,
          ", ".join(str(s) for s in bad_scope[:3]))

    # -- 5. a tension is never manufactured --------------------------------------------------------
    #
    # A ``PALACE_DOMAIN`` frame declares dimensions like every other rule, and every chart has the
    # same frames — so a tension with a frame on one side reads identically on every chart ever
    # built, which is §8's "do not manufacture oppositions" happening while every other check passes.
    frame_subjects = {norm(f.subject_vi) for f in pi.evaluate(chart) if ps.is_frame_firing(f)}
    framed = [f"{nid}:{s}" for nid, record in records.items()
              for tension in record.get("tensions") or []
              for s in (tension.get("subjectsA") or []) + (tension.get("subjectsB") or [])
              if norm(s) in frame_subjects]
    check(15, "no tension is held up by a domain frame both sides of every chart share",
          not framed, "; ".join(framed[:3]))

    one_sided = [f"{nid}:{t.get('sideA')}" for nid, record in records.items()
                 for t in record.get("tensions") or []
                 if not (t.get("subjectsA") and t.get("subjectsB"))]
    check(16, "every tension names real factors on both sides", not one_sided,
          "; ".join(one_sided[:3]))

    # A factor that declared both dimensions of a pair is legitimate, but printing it on both sides
    # makes the sentence contradict itself rather than describe a pull — "… Đế Vượng tại Điền Trạch
    # …, còn … Đế Vượng tại Điền Trạch …".
    both_sides = [f"{nid}:{s}" for nid, record in records.items()
                  for t in record.get("tensions") or []
                  for s in set(t.get("subjectsA") or []) & set(t.get("subjectsB") or [])]
    check(17, "no factor is named on both sides of the same tension", not both_sides,
          "; ".join(both_sides[:3]))

    # -- 6. no block says the same thing twice -----------------------------------------------------
    #
    # The two-sided reading (§18) and the development path (§19) are built from the *same* two
    # approved halves of a firing. Given the same firing they emit the same sentences in a different
    # order, a few lines apart — padding, and exactly what §36 warns against.
    repeats: list[str] = []
    for nid, record in records.items():
        subjects = {norm(s.get("subject", "")) for s in record.get("developmentPath") or []}
        for text in record.get("twoSided") or []:
            for subject in subjects:
                if subject and subject in norm(text):
                    repeats.append(f"{nid}:{subject}")
    check(18, "a structure is never read twice, once as two sides and once as development",
          not repeats, "; ".join(repeats[:3]))

    duplicated: list[str] = []
    for nid, node in reading.nodes.items():
        body = node.get("body") or {}
        seen: set[str] = set()
        for text in list(body.get("luanGiai") or []) + list(body.get("chieuSau") or []):
            key = norm(text)
            if key and key in seen:
                duplicated.append(f"{nid}: {text[:50]}")
            seen.add(key)
    check(19, "no sentence appears twice in one section", not duplicated,
          "; ".join(duplicated[:3]))

    # -- 7. the prose is well formed ----------------------------------------------------------------
    #
    # A template slot that lands after a full stop and is filled with a lower-case noun produces
    # "…(Suy tại Quan Lộc). cách bạn làm việc…". No word count, no drift check and no lint can see
    # that; a reader sees nothing else.
    lowercase_starts: list[str] = []
    for nid, node in reading.nodes.items():
        for text in (node.get("body") or {}).get("chieuSau") or []:
            for fragment in re.split(r"(?<=[.!?])\s+", text)[1:]:
                first = fragment.strip()[:1]
                if first and first.isalpha() and first.islower():
                    lowercase_starts.append(f"{nid}: …{fragment[:40]}")
    check(20, "no sentence in the synthesis block starts lower-case", not lowercase_starts,
          "; ".join(lowercase_starts[:3]))

    empty = [nid for nid, record in records.items()
             if not (record.get("baseMechanism") or record.get("tensions")
                     or record.get("relations") or record.get("narrative"))]
    check(21, "no node carries an empty deep record", not empty, ", ".join(empty[:3]))

    # -- 8. §40 the cross-chart canary ---------------------------------------------------------------
    #
    # The failure this is aimed at is a reading that is deep in form and identical in content: the
    # same mechanism sentence on every chart with the star names swapped. So the mechanisms and the
    # tension sets are collected across charts and required to *vary*.
    mechanisms: dict[str, set[str]] = {}
    tension_sets: set[tuple] = set()
    charts_built = 0
    per_chart_relations: list[int] = []
    canary_records: list[dict] = []
    for spec in CANARY[:max(1, args.charts)]:
        try:
            other_chart, other = build(spec)
        except Exception as exc:  # noqa: BLE001 — a chart that cannot build is a real failure here
            check(90 + charts_built, f"canary chart {spec} builds", False, str(exc)[:80])
            continue
        charts_built += 1
        other_records = deep_records(other)
        canary_records.append(other_records)
        relations = sum(len(r.get("relations") or []) for r in other_records.values())
        per_chart_relations.append(relations)
        for nid, record in other_records.items():
            if record.get("baseMechanism"):
                mechanisms.setdefault(nid, set()).add(norm(record["baseMechanism"]))
        tension_sets.add(tuple(sorted(
            tuple(t.get("dimensions") or ()) for r in other_records.values()
            for t in r.get("tensions") or ())))

    check(22, f"all {charts_built} canary charts build a deep reading",
          charts_built == max(1, args.charts), f"{charts_built} charts")
    varying = {nid: values for nid, values in mechanisms.items() if len(values) > 1}
    check(23, "the base mechanism differs across charts rather than being one template",
          len(varying) >= max(1, len(mechanisms) // 2),
          f"{len(varying)}/{len(mechanisms)} sections vary")
    check(24, "the set of tensions differs across charts", len(tension_sets) > 1,
          f"{len(tension_sets)} distinct tension sets over {charts_built} charts")
    check(25, "every canary chart produced at least one explicit interaction",
          all(count > 0 for count in per_chart_relations),
          f"min {min(per_chart_relations) if per_chart_relations else 0} relations")

    # -- 9. the engine is untouched -------------------------------------------------------------------
    #
    # The pass is a synthesis layer over approved firings, so the firing set itself must be the same
    # before and after reading it. Cheap to assert and the single most important property here.
    after = {f.rule_id for f in pi.evaluate(chart)}
    check(26, "reading the chart deeply did not change what the chart fired", after == fired,
          f"{len(after)} rules")

    # -- 10. the pair sentence must name two different factors ---------------------------------------
    #
    # TPL_MECHANISM_PAIR claims "một phần cấu trúc … phần khác …", so the same factor in both
    # brackets makes the sentence contradict itself rather than the chart. It is invisible to every
    # other guard here: the wording is an approved template, the drift check passes, the sentence
    # varies across charts, and it reads as fluent Vietnamese. Only the two subject lists being
    # equal gives it away — and on the reference chart they were: "một phần cấu trúc nhấn vào mức
    # gắn bó (Thân cư Phu Thê), phần khác nhấn vào cách ở trong quan hệ (Thân cư Phu Thê)".
    #
    # A subject may itself carry brackets — "Hóa Kỵ (Thiên Đồng) tại Mệnh" — so both the bracket
    # match and the comma split have to respect one level of nesting. Reading them naively finds
    # the *inner* name instead, which reports a star against the transformation sitting on it as
    # though they were one factor: a false alarm on a sentence that is doing exactly its job.
    bracket = r"((?:[^()]|\([^()]*\))*)"
    pair_re = re.compile(r"một phần cấu trúc nhấn vào .+? \(" + bracket + r"\), "
                         r"phần khác nhấn vào .+? \(" + bracket + r"\)\.")

    def subjects(text: str) -> set[str]:
        """Split a rendered subject list on its top-level commas only."""
        out, depth, current = [], 0, ""
        for char in text:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            if char == "," and depth == 0:
                out.append(current)
                current = ""
                continue
            current += char
        out.append(current)
        return {part.strip() for part in out if part.strip()}

    self_contradicting: list[str] = []
    labelled = [("fixture", records)]
    labelled += [(f"canary{index}", bag) for index, bag in enumerate(canary_records)]
    for source, bag in labelled:
        for nid, record in bag.items():
            found = pair_re.search(record.get("baseMechanism") or "")
            if not found:
                continue
            shared = subjects(found.group(1)) & subjects(found.group(2))
            if shared:
                self_contradicting.append(f"{source}/{nid}: {', '.join(sorted(shared))}")
    check(27, "no base mechanism names the same factor as both of its two 'different parts'",
          not self_contradicting,
          f"{len(self_contradicting)} offenders :: " + "; ".join(self_contradicting[:3]))


    total = PASSED + FAILED
    print()
    print(f"{PASSED}/{total} checks passed in {time.time() - started:.1f}s")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

