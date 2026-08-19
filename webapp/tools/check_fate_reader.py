"""Invariant checks for the Fate Reader chart engine — run it, read the last line.

Dev-only, like ``generate_pwa_icons.py``: no test framework is installed in this repo, so the checks
that must never regress live here as one script that exits non-zero when something breaks.

    cd webapp
    python tools\\check_fate_reader.py

Every check below exists because a *shipped reading* got it wrong, and each one is the cheapest
invariant that catches the whole class of error rather than the one instance of it:

1.  **The palace opposite Mệnh hạn is Thiên Di hạn — in every layer, for every period and year.**
    This single assertion catches a reversed palace ring instantly: run the labels the other way and
    the palace facing Mệnh comes out as Huynh Đệ, not Thiên Di.
2.  **A palace label is the same wherever it is produced.** The heading of a đại vận and the year
    lines inside it are generated in different places; a shipped reading had them running in
    opposite directions inside one section.
3.  **Xung is six branches away and tam hợp is four** — and a trine palace is never reported as the
    facing one.
4.  **Tứ hóa is one object per layer.** Each transformation resolves to exactly one palace per
    layer, so no two sentences can put it in two places.
5.  **The "this decade amplifies the natal chart" claim is gated on the stem**, and a period is
    twinned only with periods that share its stem.
6.  **Đẩu Quân follows the declared rule** (nghịch by month from Thái Tuế, then thuận by hour).
7.  **The độ sáng table is one pinned school, complete and unmixed.** All 14 × 12 cells are filled
    with a valid grade, every anchor cell matches the declared source (Vân Đằng Thái Thứ Lang), and
    the comparison column is never used as a source. A shipped chart declared the Vietnamese table
    while carrying three Trung Châu cells (Thái Dương Sửu, Thái Âm Sửu, Thái Âm Tý), so a reader
    could not reproduce it from any one book.
8.  **The Bát Tự luck run is a continuous sexagenary run off the month pillar**, on solar-term ages,
    with a branch on every pillar. The reading layer had been quoting the Tử Vi palace stems in its
    place; those pass a spot check on the first two decades of a 1987 chart and break at the third.
9.  **The Tử Vi palace stem and the Bát Tự luck pillar are separate types**, and the Bát Tự layer
    refuses the Tử Vi one — no Bát Tự line may claim one vận repeats another, because consecutive
    cells of the cycle cannot recur within a lifetime.
10. **Every named interaction rule owes six cases** (§13 of the ruleset refactor): positive,
    near-miss, different palace, different layer, conflict, and no-rule. Each is a reverse test too:
    drop one condition and the rule must go dark, because a rule that fires on a superset of its
    conditions is the over-generalisation the refactor removed.
11. **Rule 0 — no Tử Vi scalars.** No result tag, rule or emitted claim may express cát–hung,
    intensity, resolution or probability as a number, and the validator rejects one in prose.
12. **The five golden fixtures** of the refactor, on the profile it was filed against: Cơ–Cự at Mão
    with Khoa/Kỵ/Triệt in Điền Trạch (fires the one named rule), Thiên Đồng at Hợi with Quyền and
    Tuần in Huynh Đệ (no rule, read apart), a cross-layer star (typed relation, never a verdict),
    the 23-32 đại vận whose Tử Vi Hóa Quyền is Phúc Đức **của bàn đại vận** over natal Quan Lộc —
    the sentence "Hóa Quyền Tử Vi vào Mệnh vận" must be rejected — and an unmatched combination
    returning ``NO_SYNTHESIS_RULE``.
13. **The deleted rules stay deleted.** Automatic "Khoa giải Kỵ", the Cự Môn Hóa Kỵ career
    conclusion, absolute loss / no-loss claims, cross-layer cancellation and invented coefficients
    are each caught in prose — and ordinary, correctly-hedged prose still passes untouched.
14. **The preset declares itself module by module**, each with a source id and an authority level,
    and the PDF stamp carries the ruleset id and the synthesis policy.
15. **Facts carry one palace field per layer** — natal, đại vận and lưu niên — never one shared
    ``palace_name``, which is what produced "vào Mệnh vận" for a Phúc Đức vận palace.
16. **A palace name is derived, carries its cycle, and never stands bare.** Every palace on a record
    equals ``palace_map[layer][branch]`` for the cycle that produced it; two cycles sharing a stem
    (this profile's Nhâm đại vận 1 and 3) stay two records with two different decade palaces; the
    palace's own stem and the transformation's source stem are separate fields; and seven mutation
    tests cover the label grammar, the layer mapping, the unresolved annual year and the focus
    layer.
17. **The reader's copy carries no engine vocabulary and one pronoun.** Rule ids, span ids and the
    ruleset id are scrubbed from prose (including a mistyped one, which is what shipped), ordinary
    prose is left byte-identical, the reader is addressed as "bạn" throughout, and the kinship nouns
    the Huynh Đệ and Phụ Mẫu sections need ("chị gái", "anh em", "bà con") survive untouched.
18. **A reading lock is scoped.** Each lock names the sections that may state it; every other section
    receives it as a silent constraint, so one warning cannot reappear in fifteen places.
19. **Every fact reaches the reader as a token** — thập thần label, chi–frame pair, joined sentence.
20. **The thập thần table is locked, materialised and independently re-derived**, 100/100 cells.
21. **The copy the engine ships is held to §3 too.** `validate_narrative` only ever saw what the
    *model* wrote, so one document carried the summary card's hard-coded "Khoa giải Kỵ, cung đó phải
    luận nhẹ đi" on page 2 and the validated reading's `NO_SYNTHESIS_RULE` for that same pair on
    page 21. Every i18n string in `fate_reader.js` now goes through `synthesis.validate_static_copy`,
    in Vietnamese and English, so a UI string that joins two hóa with a conclusion verb fails here.
22. **A flanking structure is geometry on a chi, and its palace name comes from the resolver.**
    `giapMenh` stored a conclusion about the *natal Mệnh branch*, so on a chart whose Kình–Đà flank
    Ngọ (Thiên Di natally, Lưu Mệnh in 2026, Mệnh đại vận at 63-72) while Mệnh nguyên cục is at Tý,
    it came back **empty** and the reading wrote "Kình Đà giáp bản mệnh" from its own inference. The
    fact now carries no palace at all, every branch is scanned, the brief resolves each through
    `branch_frames`, and prose that gives the flanked chi a name the resolver does not return — or a
    bare "Mệnh" with no board — is rejected.
23. **The canonical fact layer is locked and frame-free.** The same principle as (22), generalised
    and enforced by construction rather than by review: geometry (a star's branch, a flanked branch,
    a branch relation) may not carry a palace name in any form — `canon.CanonicalFact` raises
    `GeometryLeak` — and ``palace_mapping`` is the only family that names a palace, always through
    the one resolver, always scoped to a layer. Branch relations are total and symmetric, and the six
    lục hợp and six lục hại pairs are pinned.
24. **Every rule owes its contract, every combination owes one state, and merging is enforced in
    code.** A rule declares ``output_type``, ``allowed_conclusions`` and ``exceptions`` from finite
    vocabularies; a contested combination (Khoa với Kỵ, Phá Quân với Tuần) has exactly one canonical
    state and a SCHOOL_DEPENDENT one records the school chosen, so the same pair can never be merged
    in one section and read apart in the next; and a conclusion resting on two or more facts is
    refused by the synthesis licence unless a named rule supports it — with the audit catching a
    record that claims a licence it was not given, and a geometry rule unable to be fired by a
    palace's star list at all.
25. **Quan hệ địa chi is computed in exactly one place, covers the whole doctrine, and is not a
    pair.** `fate_reader.relations` is the single table — lục hợp, lục xung, tam hợp, lục hại,
    tương hình (tam hình, vô lễ, tự hình) and tương phá — with a declared precedence, a
    ``participants`` tuple of one, two or three branches, and a lossless
    ``relations_between``. The audit has three parts: the table's own shape and the pinned
    regressions (Tỵ–Thân = LIU_HE, Mão–Tuất = LIU_HE, Tý–Mão = TUONG_HINH, Mão–Ngọ = TUONG_PHA);
    a **source lint** that fails if branch-relation arithmetic (`(x ± 6) % 12`, `abs(...) == 6`,
    a frozenset pair table) reappears anywhere outside that module; and a **timeline sweep** that
    re-derives every relation the engine published — on every palace, every đại vận and the lưu
    niên of every fixture chart — from the canonical answer, so a second implementation cannot be
    right by luck.
26. **An overlapping relation reaches the consumer whole, a partial combination is not a whole one,
    and a tự hình needs two real occurrences.** Tỵ–Thân is a lục hợp *and* a tương hình *and* a
    tương phá, so the pair fact carries `codes[]` and every consumer acts on all of them — a lint
    forbids the narrow `relation()` call outside the canonical layer, because calculating from the
    headline discards two thirds of the answer and cannot fail a test that does not know to look.
    Belonging to a group (`MEMBERSHIP`), forming part of it (`PARTIAL`) and forming all of it
    (`COMPLETE`) are three different claims with three different tokens — `TAM_HOP_PARTIAL` is not
    `TAM_HOP_COMPLETE`. And a formation is evaluated against **occurrences**, not a set of branches,
    so tự hình requires the chi in two real places: an anchor is one cell however many things make
    it interesting, which is what had the engine publishing a tự hình on a board with one Ngọ.
27. **The zyzy audit (A1–A10): the canonical layer was right and its consumers were not.** Ten defects
    were filed against the 6/5/1987 reading, and every one survived because the seam between a
    correct fact and the sentence quoting it had nothing checking it. So: branch ids are unique and
    `Tỵ` never resolves to `Tý` (the tone-stripped lookup that "repaired" *Nô Bộc gốc tại Tỵ* into
    the shipped *Mệnh gốc tại Tỵ*); the four Bát Tự pillars are canonical anchors, so a chi's
    relation to the tứ trụ is an *answer* and "không có quan hệ" is checkable; group completion is
    decided on **distinct** members, so Hợi + Mão + Mão is a PARTIAL Mộc cục missing Mùi rather than
    a complete trine; every relation fact carries the boards its participants came from, so
    [NATAL, ANNUAL, NATAL] is marked mixed and refused by `mixed_layer_synthesis = DENY`; a flanking
    claim scoped to the annual board may not name the chi the *natal* pair flanks; a hóa and a star
    are joined only by `canon.transformation_label`, so "Hóa Khoa Cự Môn" cannot be written for a Cự
    Môn carrying Quyền and Kỵ; every age span comes from one `PeriodRef` (23–32 tuổi is 2009–2018,
    ten ages and ten years, with the Bát Tự pillar on its own clock); the appendix keeps the rule
    *definition* (all six lục hợp, Thìn–Dậu included) apart from what this chart matched; a report is
    one content-addressed snapshot whose cache key carries the registry hash; and `AUDITED` requires
    `SOURCE_PENDING == 0`. Ten mutations — one per filed defect — each have to break at least one of
    these, and a synthetic corpus covers all twelve branches, all six codes and all three completion
    states so none of it is true only for one birth date.
28. **Phase 1 — the foundation facts (`check_phase1_foundation`, tagged 29).** Âm/Dương → đại vận
    direction over all four combinations, the 25-pair Mệnh–Cục matrix, the cục-keyed Tràng Sinh ring
    against the stage stars the engine had already placed, and the type split that stops a Bát Tự
    stage being read as a Tử Vi one.
29. **Phase 2 — one read model per cung (`check_phase2_palace_context`, tagged 30).** Every chart
    yields exactly twelve `PalaceReadingContext`s, one per palace, each citing canonical fact ids
    rather than copying canonical values. The invariants: `opposition(opposition(P)) == P` on all
    twelve, tam hợp is four either side and is **palace geometry**, not the Bát Tự branch relation
    with its PARTIAL/COMPLETE states; adjacency is two neighbours and is *not* a thế giáp, which
    needs a named pair and is `ABSENT` when checked and not found; a tứ hóa enters a context only
    if its own layer *and* cycle match the scope, so a lưu niên hóa landing on a natal cell stays
    out; Tuần/Triệt is position only and keeps its `SOURCE_PENDING` provenance; a borrowed star is
    never a resident one; and `pattern_matches` is `NOT_EVALUATED` — never `ABSENT` — because the
    Pattern Engine is Phase 3A. Ten mutations (M1–M10: swapped Tý/Tỵ, wrong xung, wrong tam hợp,
    two cross-layer leaks, a promoted borrowed star, a status-less facet, a pattern claimed as
    scanned, a duplicated palace and a dropped provenance) each have to break at least one check.
30. **Phase 3A — deterministic pattern detection (`check_phase3a_pattern_engine`, tagged 31).** One
    chart-level Pattern Engine answers a single question — is this cách cục structurally *there*? —
    and everything here defends that boundary. A `PatternMatch` refuses any `qualification_status`
    but `NOT_EVALUATED`, and refuses to rest on a Tuần/Triệt or a tứ hóa at all, so a quality cannot
    reach a completeness. Geometry is derived palace geometry (four tam hợp trục, two tam hợp +
    xung chiếu trục), never "the stars appear somewhere on the chart"; a required star counts only
    where it is **resident inside the declared frame**. Giáp cách read the canonical flank facts and
    vô chính diệu reads Phase 2's own facts, so there is no second resolver. The registry is
    versioned and hashed, and what it cannot yet define — Cự Nhật, Nhật Nguyệt, Phủ Tướng,
    Lộc–Quyền–Khoa — is published as `SOURCE_PENDING` rather than guessed from the name, which is
    what keeps `ABSENT` meaning "scanned the supported registry" instead of "Tử Vi has no cách cục".
    A corpus of fourteen charts puts Mệnh on all twelve cells and produces all three completeness
    states; twelve mutations (M1–M12: a dropped star, a foreign star, right stars in the wrong
    geometry, a cross-layer completion, a promoted borrowed star, a duplicated match, a palace left
    NOT_EVALUATED, hidden registry scope, a source-pending definition treated as verified, a quality
    driving completeness, a forged flank, and a duplicated pattern id) each have to be killed.
31. **Phase 3A.5 — one source of truth for cách cục (`check_phase3a5_pattern_cutover`, tagged 32).**
    A source-of-truth migration, not a new astrology phase. Three detectors could each put a cách's
    name in front of the model — a Mệnh-trine one, a whole-board one needing no palace geometry, and
    a sát-tinh one spanning layers the engine does not build — so "why does it say Tử Phủ Vũ Tướng?"
    had three answers. Now every production pattern assertion resolves to one `PatternClaim` and one
    `PatternMatch`. The four completeness states get four different licences: `COMPLETE` may name the
    cách and say nothing about its worth, `PARTIAL` may only say a part of the structure is present,
    `ABSENT` says nothing at all, and `SOURCE_PENDING` is refused on the record so it can be neither
    confirmed nor denied. A sentence naming a cách may carry no verdict word, because no rule
    licenses one before Phase 3B. The legacy detectors stay computable for regression comparison and
    are proven unreachable from the brief. Ten mutations (M1–M10: both legacy detectors reconnected,
    a model-invented name, `PARTIAL` rendered as complete, `ABSENT` rendered, a source-pending cách
    asserted, a quality adjective, a duplicated claim, a claim pointing at the wrong match, and
    preferring the legacy answer on a chart where the two disagree) each have to be killed.
32. **Source Locking S2 — pattern definition provenance (`check_s2_pattern_definition_sources`,
    tagged 34).** A provenance track, not an astrology one: it audits *who says* that this
    combination of stars in this geometry **is** the named structure, which is a different claim
    from the one the placement source supports. The tests are the nine the track asked for, and
    each is a way a provenance ledger quietly becomes decorative: a placement source satisfying a
    definition (scope guard raises), a `VERIFIED` record missing its edition or page (constructor
    raises), a source that names the stars but not the geometry being rounded up to `VERIFIED`
    (status is derived, so it cannot be), a `SOURCE_CONFLICT` resolved by preference, a
    source-pending cách acquiring a licence it never had, detection output moving under a track
    that may not touch it (registry hash and definition digest are pinned to the pre-S2 freeze),
    a qualification word entering through an audit field, and a non-deterministic package. Every
    one of the 17 registry entries must carry an audit record — an unaudited definition is the
    silence the whole track exists to remove.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fate_reader import (  # noqa: E402
    bazi, canon, claims, compare, layers, llm, pattern_ontology, pattern_sources, patterns, pdf,
    periods, provenance, relations, render, sources, strength, synthesis, ten_gods, tuvi,
)
from fate_reader.llm import (  # noqa: E402
    _chart_brief,
    _clean_output,
    _period_years,
    _ten_god_lines,
    _twin_note,
)
from fate_reader.lunar import year_can_chi  # noqa: E402

# A spread of charts: both genders, yang and yin birth years (which flips the đại vận direction),
# every cục, and two viewing years.
CASES = [
    (5, 2, 1992, 5, "nam", 2026),
    (5, 2, 1992, 5, "nữ", 2026),
    (12, 4, 1983, 9, "nam", 2026),
    (12, 4, 1983, 9, "nữ", 2027),
    (1, 8, 1975, 23, "nam", 2026),
    (28, 11, 1968, 13, "nữ", 2026),
    (30, 6, 2001, 1, "nam", 2026),
    (17, 3, 1957, 17, "nữ", 2026),
]

# Phase 3A scans every cung of every chart, so its corpus has to put Mệnh on all twelve cells —
# CASES reaches seven of them. These five hours of one birth date fill the ring; nothing else about
# them is special, and no expected result is written down for them.
PHASE3A_EXTRA_CASES = [
    (12, 4, 1983, 0, "nam", 2026),
    (12, 4, 1983, 2, "nam", 2026),
    (12, 4, 1983, 4, "nam", 2026),
    (12, 4, 1983, 12, "nam", 2026),
    (12, 4, 1983, 14, "nam", 2026),
]

failures: list[str] = []

def check(condition: bool, message: str) -> None:
    if not condition:
        failures.append(message)


def check_palace_ring(chart: dict, label: str) -> None:
    """(1) and (3): the ring runs nghịch from Mệnh in every layer, so Thiên Di always faces Mệnh."""
    for menh in range(12):
        facing = tuvi.opposite_branch(menh)
        check(
            tuvi.layer_palace_name(facing, menh) == "Thiên Di",
            f"{label}: cung đối diện Mệnh hạn (chi {menh}) phải là Thiên Di, đang là "
            f"{tuvi.layer_palace_name(facing, menh)}",
        )
        check(
            tuvi.layer_palace_name((menh - 1) % 12, menh) == "Huynh Đệ",
            f"{label}: Huynh Đệ phải là chi Mệnh trừ 1 (chiều nghịch), chi {menh}",
        )
        for trine in tuvi.tam_hop_branches(menh):
            check(
                tuvi.branch_relation(trine, menh) == tuvi.REL_TAM_HOP,
                f"{label}: chi {trine} phải là tam hợp của {menh}, không phải xung",
            )
        check(
            tuvi.branch_relation(facing, menh) == tuvi.REL_XUNG,
            f"{label}: chi {facing} phải là xung chiếu của {menh}",
        )


def check_relations(chart: dict, label: str) -> None:
    """(3): the published per-palace table agrees with the two functions, on every palace."""
    by_branch = {p["branch"]: p for p in chart["palaces"]}
    for palace in chart["palaces"]:
        branch = palace["branch"]
        expected = by_branch[tuvi.opposite_branch(branch)]["name"]
        check(
            palace["xungPalace"] == expected,
            f"{label}: {palace['name']} ghi xung = {palace['xungPalace']}, phải là {expected}",
        )
        trine_names = {t["palace"] for t in palace["tamHopPalaces"]}
        expected_trine = {by_branch[b]["name"] for b in tuvi.tam_hop_branches(branch)}
        check(
            trine_names == expected_trine,
            f"{label}: {palace['name']} ghi tam hợp {trine_names}, phải là {expected_trine}",
        )
        check(
            palace["xungPalace"] not in trine_names,
            f"{label}: {palace['name']} có cung vừa là xung vừa là tam hợp — bất khả",
        )


def check_periods(chart: dict, label: str) -> None:
    """(1), (2), (4), (5) across every readable period and every year inside it."""
    periods = chart["daiVan"]
    natal_can = chart["lunar"]["yearName"].split(" ")[0]
    for period in periods:
        menh_branch = period["menhBranch"]
        rows = {r["branch"]: r["hanPalace"] for r in period["hanPalaces"]}

        # (1) the invariant that catches a reversed ring in one comparison
        check(
            rows[tuvi.opposite_branch(menh_branch)] == "Thiên Di",
            f"{label}: đại vận {period['index']} — cung đối diện Mệnh hạn phải là Thiên Di hạn, "
            f"đang là {rows[tuvi.opposite_branch(menh_branch)]}",
        )
        check(
            rows[menh_branch] == "Mệnh",
            f"{label}: đại vận {period['index']} — chính cung phải là Mệnh vận",
        )

        # (2) the table, the hóa lines and the year lines must all agree
        for hoa in period["tuHoa"]:
            if hoa["branch"] >= 0:
                check(
                    hoa["palaceByVan"] == rows[hoa["branch"]],
                    f"{label}: đại vận {period['index']} — {hoa['label']} ghi cung theo vận "
                    f"{hoa['palaceByVan']} nhưng bảng cung hạn ghi {rows[hoa['branch']]}",
                )
        if int(period["startAge"]) <= 80:
            for year in _period_years(chart, period):
                check(
                    year["hanPalace"] == rows[year["branch"]],
                    f"{label}: đại vận {period['index']} năm {year['year']} — dòng năm ghi "
                    f"{year['hanPalace']}, bảng cung hạn ghi {rows[year['branch']]}",
                )
                _, chi = year_can_chi(year["year"])
                check(
                    year["branch"] == chi,
                    f"{label}: năm {year['year']} gán sai địa chi",
                )

        # (4) one palace per hóa, per layer
        for hoa in period["tuHoa"]:
            check(
                isinstance(hoa.get("palace"), str) and isinstance(hoa.get("palaceByVan"), str),
                f"{label}: đại vận {period['index']} — {hoa['label']} thiếu một trong hai lớp cung",
            )

        # (5) the amplification claim, gated on the stem and nothing else
        check(
            period["sameStemAsNatal"] == (period["can"] == natal_can),
            f"{label}: đại vận {period['index']} — cờ trùng can sinh sai "
            f"(can vận {period['can']}, can sinh {natal_can})",
        )
        note = _twin_note(period, periods)
        if period["sameStemAsNatal"]:
            check(
                "TRÙNG can sinh" in note,
                f"{label}: đại vận {period['index']} — thiếu câu khẳng định trùng can sinh",
            )
        else:
            check(
                "KHÁC can sinh" in note and "CẤM" in note,
                f"{label}: đại vận {period['index']} — thiếu câu chặn 'khuếch đại bản mệnh'",
            )
        for twin in period["sameTuHoaAsDetail"]:
            other = next(p for p in periods if p["index"] == twin["index"])
            check(
                other["can"] == period["can"],
                f"{label}: đại vận {period['index']} bị nối với đại vận {twin['index']} khác can "
                f"({other['can']} ≠ {period['can']})",
            )
            check(
                twin["startAge"] == other["startAge"] and twin["can"] == other["can"],
                f"{label}: liên kết trùng tứ hóa ghi sai tuổi/can của đại vận {twin['index']}",
            )
        for other in periods:
            if other["index"] == period["index"]:
                continue
            linked = any(t["index"] == other["index"] for t in period["sameTuHoaAsDetail"])
            check(
                linked == (other["can"] == period["can"]),
                f"{label}: đại vận {period['index']} và {other['index']} — liên kết trùng tứ hóa "
                "không khớp với can cung",
            )


def check_luu_nien(chart: dict, label: str) -> None:
    """(4): the viewing year's four transformations each land in exactly one palace of the year."""
    luu = chart["luuNien"]
    view_chi = luu["menhBranch"]
    for hoa in luu["tuHoa"]:
        if hoa["branch"] < 0:
            continue
        expected = tuvi.layer_palace_name(hoa["branch"], view_chi)
        check(
            hoa["palaceByYear"] == expected,
            f"{label}: lưu {hoa['label']} ghi cung theo năm {hoa['palaceByYear']}, phải là {expected}",
        )
    seen = {}
    for hoa in luu["tuHoa"]:
        seen.setdefault(hoa["label"], set()).add(hoa["palaceByYear"])
    for label_name, palaces in seen.items():
        check(
            len(palaces) == 1,
            f"{label}: lưu {label_name} được gán {len(palaces)} cung theo năm khác nhau",
        )


def check_dau_quan(chart: dict, label: str) -> None:
    """(6): Đẩu Quân = year branch counted nghịch by month, then thuận by hour."""
    month = chart["lunar"]["month"]
    hour_branch = chart["hourBranch"]
    _, year_chi = year_can_chi(chart["lunar"]["year"])
    expected = (year_chi - (month - 1) + hour_branch) % 12
    found = next(
        (
            p["branch"]
            for p in chart["palaces"]
            for s in p["stars"]
            if s["name"] == "Đẩu Quân"
        ),
        None,
    )
    check(
        found == expected,
        f"{label}: Đẩu Quân tại chi {found}, quy tắc đã khai báo cho chi {expected}",
    )


def check_brightness_table() -> None:
    """(7): the độ sáng table is complete, valid, pinned to one school, and never blended.

    Chart-independent, so it runs once rather than per case. The failure it exists to catch is not a
    crash — a wrong grade produces a perfectly well-formed chart that simply reads differently — so
    nothing else in the app can notice it.
    """
    table = tuvi.brightness_table()

    # Complete: every chính tinh, every branch, a valid grade. "Điền đủ 14 × 12 ô."
    check(
        len(table) == 14,
        f"độ sáng: phải có đúng 14 chính tinh, đang có {len(table)}",
    )
    for star, codes in sorted(table.items()):
        check(
            len(codes) == 12,
            f"độ sáng: {star} có {len(codes)} ô, phải đủ 12 địa chi",
        )
        for branch, code in enumerate(codes):
            check(
                code in tuvi.BRIGHTNESS_GRADES,
                f"độ sáng: {star} tại {tuvi.CHI[branch]} = {code!r}, không phải một cấp hợp lệ "
                f"({'/'.join(tuvi.BRIGHTNESS_GRADES)})",
            )
            # No fallback: every cell resolves to a word from this table alone.
            check(
                bool(tuvi._brightness(star, branch)),  # noqa: SLF001 — the engine's own lookup
                f"độ sáng: {star} tại {tuvi.CHI[branch]} không tra ra cấp nào",
            )

    # Pinned: the cells a future edit must not quietly move back to the Trung Châu column.
    for (star, branch), expected in sorted(tuvi.BRIGHTNESS_ANCHORS.items()):
        actual = table.get(star, ())[branch] if star in table else None
        check(
            actual == expected,
            f"độ sáng: {star} tại {tuvi.CHI[branch]} = {actual!r}, bảng đã khóa "
            f"({tuvi.BRIGHTNESS_TABLE_ID}) quy định {expected!r}",
        )

    # Declared: the ruleset must name the source, not a nationality, and must forbid the fallback.
    source = tuvi.RULESET.get("brightnessSource") or {}
    check(
        tuvi.RULESET.get("brightnessTable") == tuvi.BRIGHTNESS_TABLE_ID
        and source.get("rulesetId") == tuvi.BRIGHTNESS_TABLE_ID,
        "độ sáng: RULESET không khai báo đúng ruleset_id của bảng đã khóa",
    )
    check(
        bool(source.get("author")) and bool(source.get("work")),
        "độ sáng: nguồn phải nêu rõ tác giả và tác phẩm, không được gọi chung chung theo quốc gia",
    )
    check(
        source.get("fallback") == "none" and tuvi.RULESET.get("brightnessFallback") == "none",
        "độ sáng: phải khai báo KHÔNG có fallback sang bảng khác",
    )

    # Unmixed: the comparison column is disclosure only. Any cell listed as a Trung Châu difference
    # must actually differ from what this engine uses — a "difference" equal to our own grade would
    # mean a foreign cell had been copied in.
    for (star, branch), alt in sorted(tuvi._BRIGHTNESS_ALT_CELLS.items()):  # noqa: SLF001
        check(
            star in table,
            f"độ sáng: ô đối chiếu nhắc tới sao lạ {star}",
        )
        if star in table:
            check(
                table[star][branch] != alt,
                f"độ sáng: {star} tại {tuvi.CHI[branch]} trùng với cấp {alt!r} của bảng "
                f"{tuvi.BRIGHTNESS_ALT_TABLE_ID} — bảng đã bị lẫn ô của phái khác",
            )
        check(
            alt in tuvi.BRIGHTNESS_GRADES,
            f"độ sáng: cấp đối chiếu {alt!r} của {star} không hợp lệ",
        )


def check_brightness_disclosure(chart: dict, label: str) -> None:
    """(7): every grade a chart publishes comes from the pinned table, and the variance card agrees.

    The chart is what the reading, the PDF and the model all read, so an engine table that is right
    while the published chart is wrong would be invisible everywhere it matters.
    """
    for palace in chart["palaces"]:
        for star in palace["stars"]:
            if star.get("kind") != "chính":
                continue
            expected = tuvi._brightness(star["name"], palace["branch"])  # noqa: SLF001
            check(
                star.get("bright") == expected,
                f"{label}: {star['name']} tại {palace['branchName']} ghi độ sáng "
                f"{star.get('bright')!r}, bảng đã khóa cho {expected!r}",
            )

    for item in chart.get("brightnessVariance") or []:
        check(
            item.get("table") == tuvi.BRIGHTNESS_TABLE_ID
            and item.get("altTable") == tuvi.BRIGHTNESS_ALT_TABLE_ID,
            f"{label}: ô độ sáng lệch phái ghi sai ruleset_id của hai bảng",
        )
        check(
            item.get("grade") != item.get("altGrade"),
            f"{label}: {item.get('star')} tại {item.get('branchName')} công bố hai bảng giống nhau — "
            "không phải một điểm bất đồng",
        )
        check(
            item.get("grade") == tuvi._brightness(item.get("star", ""), item.get("branch", 0)),  # noqa: SLF001
            f"{label}: {item.get('star')} tại {item.get('branchName')} — thẻ đối chiếu không khớp "
            "với độ sáng engine đang dùng",
        )


def check_bazi_luck(chart: dict, label: str) -> None:
    """(8): the Bát Tự luck run is its own system — a continuous sexagenary run off the month pillar.

    Test A of the report that raised this: the app's decade chain must be consecutive cells of the
    lục thập hoa giáp. Substituting the Tử Vi palace stems passed for the first two elements of the
    1987 chart (Nhâm Tý, Quý Sửu) and broke at the third (Nhâm Dần where the cycle requires Giáp
    Dần), which is why "it looks right" was never evidence.
    """
    run = chart.get("baziLuck") or {}
    pillars = run.get("pillars") or []
    check(bool(pillars), f"{label}: thiếu đại vận Bát Tự (baziLuck)")
    if not pillars:
        return

    names = [p["name"] for p in pillars]
    check(len(set(names)) == len(names), f"{label}: đại vận Bát Tự lặp trong một đời: {names}")

    step = 1 if pillars[1]["cell"] == (pillars[0]["cell"] + 1) % 60 else -1
    for prev, cur in zip(pillars, pillars[1:]):
        expected = (prev["cell"] + step) % 60
        check(
            cur["cell"] == expected,
            f"{label}: chuỗi đại vận Bát Tự gãy sau {prev['name']} — phải là "
            f"{tuvi.CAN[expected % 10]} {tuvi.CHI[expected % 12]}, đang là {cur['name']}",
        )

    # The run is seeded from the month pillar, one step in the life direction — never from a palace.
    month = chart["pillars"][1]
    first = pillars[0]
    seeded = (bazi._sexagenary_index(month["canIndex"], month["chiIndex"]) + step) % 60  # noqa: SLF001
    check(
        first["cell"] == seeded,
        f"{label}: vận Bát Tự đầu tiên phải liền kề trụ tháng {month['name']}, đang là "
        f"{first['name']}",
    )

    # Every pillar carries its branch. Storing the stem alone is what made the Tử Vi palace stem look
    # like an acceptable substitute in the first place.
    for pillar in pillars:
        check(
            bool(pillar.get("chi")) and pillar.get("chiIndex") is not None,
            f"{label}: vận Bát Tự {pillar.get('index')} thiếu địa chi — cấm lưu chỉ can",
        )
        check(
            pillar.get("layer") == layers.BAZI_LAYER,
            f"{label}: vận Bát Tự {pillar.get('index')} không khai báo lớp {layers.BAZI_LAYER}",
        )

    # The two systems' decade boundaries are different quantities and must not coincide by accident:
    # Tử Vi opens on the cục (a whole number), Bát Tự on a solar-term count.
    check(
        run.get("startAge") is not None and float(run["startAge"]) > 0,
        f"{label}: khởi vận Bát Tự phải tính từ tiết khí, đang là {run.get('startAge')!r}",
    )
    check(
        abs(float(run["startAge"]) - float(chart["daiVan"][0]["startAge"])) > 1e-9,
        f"{label}: khởi vận Bát Tự trùng khít mốc đại vận Tử Vi ({run.get('startAge')}) — hai hệ "
        "khác nguồn, mốc trùng nghĩa là một hệ đang mượn số của hệ kia",
    )
    check(
        abs(float(run.get("startDays", 0)) / bazi.DAYS_PER_YEAR_OF_LUCK - float(run["startAge"]))
        < 0.02,  # both fields are published rounded to 2 decimals
        f"{label}: khởi vận không khớp quy đổi {bazi.DAYS_PER_YEAR_OF_LUCK} ngày = 1 năm",
    )
    check(
        run.get("termName") in [n for _, n in bazi.SECTIONAL_TERMS],
        f"{label}: khởi vận đếm tới {run.get('termName')!r}, không phải một tiết (sectional term)",
    )


def check_layer_separation(chart: dict, label: str) -> None:
    """(9): the Tử Vi palace stem cannot reach the Bát Tự layer, and no Bát Tự line claims a repeat.

    Test B of the same report: the đại vận stem the reading was interpreting came from Ngũ Hổ Độn —
    a Tử Vi quantity — and was being weighed against the nhật chủ. The block is a type, not a naming
    convention, so this check asserts the type actually refuses.
    """
    for period in chart["daiVan"]:
        check(
            period.get("stemLayer") == layers.ZIWEI_LAYER,
            f"{label}: đại vận {period.get('index')} không khai báo lớp {layers.ZIWEI_LAYER}",
        )
        check(
            isinstance(period.get("can"), layers.ZiWeiPalaceStem),
            f"{label}: can cung đại vận {period.get('index')} không phải ZiWeiPalaceStem — lớp Bát "
            "Tự sẽ không chặn được nó",
        )
        try:
            layers.reject_ziwei_stem(period.get("can"), "check")
            check(False, f"{label}: lớp Bát Tự không chặn can cung Tử Vi {period.get('can')!r}")
        except TypeError:
            pass

    # A luck pillar may not be constructed from a Tử Vi stem, whatever it is spelled.
    try:
        layers.BaziLuckPillar(
            index=1,
            can_index=layers.ZiWeiPalaceStem("Giáp"),
            chi_index=0,
            start_age=0.0,
            end_age=10.0,
            birth_year=2000,
        )
        check(False, f"{label}: BaziLuckPillar nhận được ziwei_palace_stem")
    except (TypeError, ValueError):
        pass

    # Every Bát Tự prompt line is free of the "this vận repeats that one" claim, which is a Tử Vi
    # fact and always false here.
    for line in bazi.luck_lines(chart.get("baziLuck")):
        try:
            bazi.assert_no_repeat_claim(line)
        except bazi.BaziLayerError as exc:
            check(False, f"{label}: dòng Bát Tự chứa phát biểu lặp — {exc}")
    try:
        bazi.assert_no_repeat_claim("vận này trùng tứ hóa với vận kia")
        check(False, f"{label}: assert cấm phát biểu lặp ở lớp Bát Tự không hoạt động")
    except bazi.BaziLayerError:
        pass


def _facts(
    *,
    layer: str = synthesis.LAYER_NATAL,
    branch: int = 3,
    palace: str = "Điền Trạch",
    stars: dict | None = None,
    voids: tuple[str, ...] = (),
) -> synthesis.Facts:
    """A **minimal synthetic** fact set — one palace, only the fields a rule looks at.

    §13 asks for these deliberately: a full chart can fire a rule for a reason other than the one
    under test (some other star in the palace, some other layer), so a near-miss case built from a
    real chart can pass while the rule is broken. These carry nothing but the facts named.
    """
    built: dict[str, dict] = {}
    for code, (brightness, transformation) in (stars or {}).items():
        built[code] = {
            "name": synthesis.STAR_NAMES.get(code, code),
            "system": "chính tinh",
            "brightness": brightness,
            "transformation": transformation,
            "transformation_layer": layer if transformation else "",
        }
    return synthesis.Facts(
        branch=branch,
        branch_code=synthesis.BRANCH_CODES[branch],
        natal_palace=palace if layer == synthesis.LAYER_NATAL else "Quan Lộc",
        decade_palace=palace if layer == synthesis.LAYER_DECADE else "Phúc Đức",
        annual_palace=palace if layer == synthesis.LAYER_ANNUAL else "Phu Thê",
        active_palace=palace,
        active_layer=layer,
        stars=built,
        void_modifiers=list(voids),
    )


_CO_CU_STARS = {"THIEN_CO": ("MIEU", "HOA_KHOA"), "CU_MON": ("MIEU", "HOA_KY")}


def check_named_rule_cases() -> None:
    """(10) The six cases every named interaction rule owes, on ``CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN``.

    Positive, near-miss, different palace, different layer, conflict and no-rule. Each one is a
    *reverse* test as well: drop a condition and the rule must go dark, because a rule that fires on
    a superset of its conditions is exactly the over-generalisation this refactor removed.
    """
    rule_id = "CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN"

    # 1. Positive — every condition met, the rule fires and carries its declared authority.
    positive = _facts(stars=_CO_CU_STARS, voids=("TRIET",))
    record = synthesis.synthesize(positive)
    check(record.rule_id == rule_id, f"named rule: positive case không bật {rule_id}")
    check(
        record.authority_type == synthesis.AUTHORITY_CROSS_SOURCE_PRODUCT_SYNTHESIS,
        "named rule: tổng hợp chéo nguồn phải khai CROSS_SOURCE_PRODUCT_SYNTHESIS, không phải doctrine",
    )
    check(
        "automatic_legal_or_sales_career" in record.forbidden_claims,
        "named rule: rule Cơ–Cự phải cấm kết luận nghề nói/pháp lý/bán hàng",
    )

    # 2. Near-miss — one condition missing (no Triệt) and the rule must go dark.
    near_miss = _facts(stars=_CO_CU_STARS)
    check(
        synthesis.synthesize(near_miss).rule_id == synthesis.NO_SYNTHESIS_RULE,
        "named rule: thiếu Triệt mà rule vẫn bật — điều kiện không được kiểm đủ",
    )
    # …and a wrong brightness is a near miss too.
    check(
        synthesis.match_rule(
            _facts(stars={"THIEN_CO": ("MIEU", "HOA_KHOA"), "CU_MON": ("HAM", "HOA_KY")},
                   voids=("TRIET",))
        )
        is None,
        "named rule: độ sáng khác mà rule vẫn bật",
    )

    # 3. Different palace — same stars, same branch, another palace: no reuse of the narrative.
    other_palace = _facts(palace="Quan Lộc", stars=_CO_CU_STARS, voids=("TRIET",))
    other_record = synthesis.synthesize(other_palace)
    check(
        other_record.rule_id == synthesis.NO_SYNTHESIS_RULE,
        "named rule: cùng sao khác cung mà vẫn dùng lại rule của Điền Trạch",
    )
    check(
        synthesis.RULES[rule_id].narrative_vi not in other_record.narrative_vi,
        "named rule: narrative của cung khác bị tái sử dụng",
    )

    # 4. Different layer — the same combination in the đại vận layer is a different case.
    check(
        synthesis.match_rule(
            _facts(layer=synthesis.LAYER_DECADE, stars=_CO_CU_STARS, voids=("TRIET",))
        )
        is None,
        "named rule: rule lớp NATAL bật cả ở lớp DECADE",
    )

    # 5. Conflict — an excluded condition present (Tuần as well as Triệt) blocks the rule outright.
    check(
        synthesis.match_rule(_facts(stars=_CO_CU_STARS, voids=("TRIET", "TUAN"))) is None,
        "named rule: excluded_conditions (Tuần) không chặn được rule",
    )

    # 6. No-rule — an ordinary combination returns NO_SYNTHESIS_RULE and reads the layers apart.
    plain = _facts(palace="Huynh Đệ", branch=11, stars={"THIEN_DONG": ("DAC", "HOA_QUYEN")},
                   voids=("TUAN",))
    plain_record = synthesis.synthesize(plain)
    check(
        plain_record.rule_id == synthesis.NO_SYNTHESIS_RULE,
        "named rule: tổ hợp không có rule mà không trả NO_SYNTHESIS_RULE",
    )
    check(
        "chưa có quy tắc tổng hợp" in plain_record.narrative_vi,
        "named rule: narrative fallback không nói rõ là chưa có quy tắc tổng hợp",
    )
    check(
        plain_record.result_tags == ["undetermined"],
        "named rule: tổ hợp không có rule phải để nhãn undetermined",
    )


def check_no_scalars() -> None:
    """(11) Rule 0: nothing in the synthesis layer may express cát–hung as a number."""
    for tag in synthesis.RESULT_TAGS:
        check(
            isinstance(tag, str) and not any(ch.isdigit() for ch in tag),
            f"Rule 0: nhãn kết quả {tag!r} chứa số",
        )
    for rule in synthesis.RULES.values():
        for tag in rule.result_tags:
            check(tag in synthesis.RESULT_TAGS, f"Rule 0: {rule.rule_id} dùng nhãn ngoài từ vựng: {tag}")
        for claim in rule.forbidden_claims:
            check(
                claim in synthesis.FORBIDDEN_CLAIMS,
                f"{rule.rule_id}: forbidden claim ngoài từ vựng: {claim}",
            )
        check(
            rule.authority_type in synthesis.AUTHORITY_TYPES,
            f"{rule.rule_id}: authority_type không hợp lệ: {rule.authority_type}",
        )
        for field_name in ("rule_id", "rule_version", "source_id", "source_location"):
            check(bool(getattr(rule, field_name)), f"{rule.rule_id}: thiếu {field_name}")
    # And the validator must actually reject a scalar verdict in prose.
    scored = "Tổng điểm vận hạn 72/100 nên đại vận này tốt."
    codes = {v["code"] for v in synthesis.validate_narrative(scored, {})}
    check(synthesis.VIOLATION_SCALAR in codes, "Rule 0: validator không bắt được tổng điểm x/100")


def check_golden_fixtures(chart: dict) -> None:
    """(12) The five golden fixtures of the ruleset refactor, on the chart that raised it.

    A — Cơ–Cự at Mão with Khoa, Kỵ and Triệt in Điền Trạch fires the one named rule.
    B — Thiên Đồng at Hợi, Đắc, Hóa Quyền, Tuần, Huynh Đệ has no rule and must stay unsynthesised.
    C — Thái Âm/star carrying a hóa in two layers is a typed relation, never a verdict.
    D — Tử Vi Hóa Quyền at Thìn is Phúc Đức of the 23-32 đại vận over natal Quan Lộc, and the old
        sentence naming "Mệnh vận" must be rejected.
    E — a combination with no named rule returns NO_SYNTHESIS_RULE and the narrative reads apart.
    """
    natal = {f.branch: f for f in synthesis.palace_facts(chart, synthesis.LAYER_NATAL)}

    # A — positive, on the real chart rather than a synthetic one.
    mao = natal.get(3)
    check(mao is not None, "golden A: không tìm thấy cung tại Mão")
    if mao is not None:
        record = synthesis.synthesize(mao)
        check(
            record.rule_id == "CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN",
            f"golden A: Cơ–Cự Mão + Khoa/Kỵ + Triệt tại Điền Trạch không bật rule (đang là {record.rule_id})",
        )
        check(
            "resolution_through_records_and_evidence" in record.result_tags,
            "golden A: thiếu nhãn resolution_through_records_and_evidence",
        )
        check(
            record.narrative_span_id.startswith("span_"),
            "golden A: bản ghi không có narrative_span_id để truy ngược",
        )

    # B — Thiên Đồng Hợi, Đắc, Hóa Quyền, Tuần, Huynh Đệ: three independent facts, no synthesis.
    hoi = natal.get(11)
    check(hoi is not None, "golden B: không tìm thấy cung tại Hợi")
    if hoi is not None:
        record = synthesis.synthesize(hoi)
        check(
            record.rule_id == synthesis.NO_SYNTHESIS_RULE,
            "golden B: Thiên Đồng Hợi + Quyền + Tuần bị tổng hợp dù không có rule",
        )
        check("TUAN" in record.void_modifiers, "golden B: modifier Tuần không được ghi lại")
        check(
            "Đắc" in record.narrative_vi and "Hóa Quyền" in record.narrative_vi,
            "golden B: narrative không đọc rời từng lớp (độ sáng, hóa, modifier)",
        )

    # C — cross-layer: relation typed, themes named, interaction left unresolved.
    cross = synthesis.cross_layer_records(chart, 3)
    check(bool(cross), "golden C: không phát hiện quan hệ chéo lớp nào trên lá số này")
    for item in cross:
        check(
            item["relationType"] in synthesis.RELATION_TYPES,
            f"golden C: relation type không hợp lệ: {item['relationType']}",
        )
        check(
            "interaction_unresolved" in item["resultTags"],
            "golden C: tương tác chéo lớp không được đánh dấu là chưa giải quyết",
        )
        check(
            "cross_layer_cancellation" in item["forbiddenClaims"],
            "golden C: chéo lớp không cấm phát biểu 'hóa này xóa hóa kia'",
        )

    # D — the regression the acceptance criteria name outright.
    period = next((p for p in chart["daiVan"] if p["startAge"] == 23), None)
    check(period is not None, "golden D: không tìm thấy đại vận 23-32 tuổi")
    if period is not None:
        quyen = next((h for h in period["tuHoa"] if h["label"] == "Hóa Quyền"), None)
        check(quyen is not None and quyen["star"] == "Tử Vi", "golden D: Hóa Quyền đại vận không phải Tử Vi")
        if quyen is not None:
            check(
                quyen["palaceByVan"] == "Phúc Đức" and quyen["palace"] == "Quan Lộc",
                f"golden D: Tử Vi Hóa Quyền phải là Phúc Đức vận / Quan Lộc gốc, đang là "
                f"{quyen.get('palaceByVan')} / {quyen.get('palace')}",
            )
        wrong = "Khoảng 2012–2015, Hóa Quyền Tử Vi vào Mệnh vận nên vị thế được kích hoạt."
        codes = {v["code"] for v in synthesis.validate_narrative(wrong, chart)}
        check(
            synthesis.VIOLATION_PALACE_TOKEN in codes,
            "golden D: validator KHÔNG từ chối câu 'Hóa Quyền Tử Vi vào Mệnh vận'",
        )
        # The same claim written with a sanctioned label but the wrong palace must fail on the
        # mapping instead — the two checks are different questions and both have to bite.
        mislabelled = (
            "Trong đại vận 23–32 tuổi, Hóa Quyền Tử Vi nằm tại Mệnh của bàn đại vận."
        )
        codes = {v["code"] for v in synthesis.validate_narrative(mislabelled, chart, 3)}
        check(
            synthesis.VIOLATION_LAYER_PALACE in codes,
            "golden D: cung sai nhưng nhãn đúng vẫn lọt qua validator",
        )
        right = (
            "Trong đại vận 23–32 tuổi, Tử Vi Hóa Quyền nằm tại cung Phúc Đức của bàn đại vận ở "
            "Thìn, chồng lên cung gốc Quan Lộc."
        )
        check(
            not synthesis.validate_narrative(right, chart, 3, synthesis.LAYER_DECADE),
            "golden D: câu đúng lại bị validator từ chối",
        )

    # E — every unresolved combination is reported rather than quietly synthesised.
    layer = synthesis.synthesize_chart(chart, 3)
    check(
        layer["counts"]["noSynthesisRule"] == len(layer["noSynthesisRule"]),
        "golden E: số tổ hợp NO_SYNTHESIS_RULE không khớp danh sách báo cáo",
    )
    check(
        layer["counts"]["named"] >= 1,
        "golden E: không có bản ghi nào từ quy tắc có tên trên lá số này",
    )


def check_removed_rules(chart: dict) -> None:
    """(13) The five deleted rules stay deleted, and the validator catches each one in prose."""
    cases = [
        ("Khoa giải Kỵ nên cung này nhẹ hẳn đi.", synthesis.VIOLATION_AUTO_KHOA_GIAI_KY),
        ("Cự Môn Hóa Kỵ miếu địa nên hợp nghề nói, tư vấn, bán hàng.", synthesis.VIOLATION_AUTO_CAREER),
        ("Điền Trạch chắc chắn hao hụt trong giai đoạn này.", synthesis.VIOLATION_ABSOLUTE_CLAIM),
        ("Hóa Khoa đã hóa giải hoàn toàn Kỵ.", synthesis.VIOLATION_CROSS_LAYER_CANCELLATION),
        ("Hệ số Miếu 1.5 nên tổng điểm cao hơn.", synthesis.VIOLATION_SCALAR),
    ]
    for sentence, expected in cases:
        codes = {v["code"] for v in synthesis.validate_narrative(sentence, chart)}
        check(expected in codes, f"removed rules: validator không bắt được {expected} trong: {sentence}")

    # The reverse test: ordinary, correctly-hedged prose must pass untouched, or the validator would
    # be quietly deleting good sentences instead of bad ones.
    clean = (
        "Cung Điền Trạch có Triệt, nên tiến trình giấy tờ khó đi thẳng ngay lần đầu; hồ sơ rõ ràng "
        "là đường xử lý."
    )
    check(not synthesis.validate_narrative(clean, chart), "removed rules: câu hợp lệ bị từ chối")

    ids = {item["rule_id"] for item in synthesis.REMOVED_RULES}
    for expected_id in (
        "LEGACY_HOA_X_BRIGHTNESS_MATRIX",
        "LEGACY_ONLY_KY_MEETS_BRIGHTNESS",
        "LEGACY_VOID_OWNS_SCHOOL",
        "LEGACY_VOID_MEANS_DELAY",
        "LEGACY_AUTO_KHOA_GIAI_KY",
        "LEGACY_CROSS_LAYER_VERDICT",
        "LEGACY_CU_MON_KY_CAREER",
        "LEGACY_SINGLE_PALACE_FIELD",
    ):
        check(expected_id in ids, f"removed rules: {expected_id} không còn được khai báo là đã gỡ")


def check_shipped_copy(chart: dict) -> None:
    """21. The copy the *engine* ships is held to §3, in both languages.

    The defect this pins shipped: `validate_narrative` guards what the model writes, and nothing at
    all guarded what the app writes. So one document carried the summary card's "Hóa Khoa đồng cung
    Hóa Kỵ — Khoa giải Kỵ, cung đó phải luận nhẹ đi" on page 2 and the validated reading's
    `NO_SYNTHESIS_RULE` for that same Hóa Khoa Thiên Phủ + Hóa Kỵ Vũ Khúc pair on page 21. The
    stricter rule was enforced on the layer that could be regenerated and not on the hard-coded one.

    This walks **every** i18n string in `static/js/fate_reader.js`, so it is not a patch on the two
    sentences that were found — any future UI string that joins two hóa with a conclusion verb, in
    Vietnamese or English, fails here before a reader ever sees it.
    """
    source = (
        Path(__file__).resolve().parents[1]
        / "fate_reader" / "static" / "js" / "fate_reader.js"
    ).read_text(encoding="utf-8")
    strings = [
        json.loads(f'"{raw}"')
        for raw in re.findall(r'"[A-Za-z0-9_.]+"\s*:\s*"((?:[^"\\]|\\.)*)"', source)
    ]
    check(len(strings) > 200, f"copy đã ship: chỉ đọc được {len(strings)} chuỗi i18n, nhiều khả năng regex hỏng")
    for text in strings:
        offences = synthesis.validate_static_copy(text)
        check(
            not offences,
            "copy đã ship: chuỗi UI vi phạm §3 "
            f"({', '.join(sorted({o['code'] for o in offences}))}): {text.strip()!r}",
        )

    # The two sentences that actually shipped, pinned as regressions in both languages — and the
    # replacements, which must pass. A guarantee nobody has watched fire is not a guarantee.
    for shipped in (
        " Ở bản này Hóa Khoa đồng cung Hóa Kỵ — Khoa giải Kỵ, cung đó phải luận nhẹ đi.",
        " Theo bảng kia, Hóa Khoa mới đồng cung Hóa Kỵ (Khoa giải Kỵ), nên cung đó sẽ nhẹ hơn bản này.",
        " In this table the Transformation of Status shares a palace with the Transformation of "
        "Obstruction — Khoa giải Kỵ, so that palace must be read as cushioned.",
        # A paraphrase that never names the phrase, which is how this class of defect comes back.
        " In this table the Transformation of Status shares a palace with the Transformation of "
        "Obstruction, so that palace is cushioned.",
        " Hóa Khoa đồng cung nên Hóa Kỵ được làm nhẹ đi.",
    ):
        check(
            bool(synthesis.validate_static_copy(shipped)),
            f"copy đã ship: câu khẳng định tổng hợp không có rule vẫn lọt: {shipped.strip()!r}",
        )
    for allowed in (
        " Ở bản này Hóa Khoa rơi đồng cung với Hóa Kỵ. Đó là một dữ kiện về vị trí, không phải kết "
        "luận: bộ quy tắc chưa có quy tắc có tên cho tổ hợp này, nên hai hóa được đọc thành hai lớp "
        "độc lập.",
        " In this table the Transformation of Status shares a palace with the Transformation of "
        "Obstruction. That co-location is a fact about placement, not a verdict: this ruleset has no "
        "named rule for the pair, so the two are read as separate layers.",
        # Stating the policy is not breaking it.
        "Bộ quy tắc này không có quy tắc có tên cho 'Khoa giải Kỵ'.",
    ):
        check(
            not synthesis.validate_static_copy(allowed),
            f"copy đã ship: câu nêu đúng dữ kiện + trạng thái no-rule lại bị từ chối: {allowed.strip()!r}",
        )

    # And the acceptance criterion as the reporter wrote it: with no named rule for the pair, none of
    # these verdicts may be produced — by the model or by the app.
    for banned in (
        "Hóa Khoa giải Kỵ tại cung này.",
        "Hóa Khoa làm nhẹ Hóa Kỵ ở đây.",
        "Hóa Khoa triệt tiêu Hóa Kỵ.",
        "Hóa Khoa bù lại cho Hóa Kỵ.",
        "Hóa Khoa hóa giải Hóa Kỵ.",
        "Hóa Kỵ khuếch đại Hóa Lộc.",
    ):
        check(
            bool(synthesis.validate_static_copy(banned)) and bool(
                synthesis.validate_narrative(banned, chart)
            ),
            f"synthesis_rule_id == null mà vẫn cho phép kết luận ghép: {banned!r}",
        )


def check_giap_layers(chart: dict) -> None:
    """22. A flanking structure is geometry on a chi, and its palace name comes from the resolver.

    The reported defect: `highlights.giapMenh` was a list of labels computed for the **natal Mệnh
    branch only**. On the profile it was filed against, Kình Dương sits at Mùi and Đà La at Tỵ, so
    the pair flanks **Ngọ** — Thiên Di natally, Lưu Mệnh in 2026, Mệnh của bàn đại vận at 63-72 —
    while Mệnh nguyên cục is at Tý. The field therefore came back **empty**, the engine stated
    nothing, and the reading wrote "Kình Đà giáp bản mệnh" from its own inference: right geometry,
    wrong frame, and no way for any check to see it.

    So this pins the shape rather than the sentence — no stored palace name, every branch scanned,
    and the same chi resolving to a *different* name in each layer through `branch_frames`.
    """
    highlights = chart.get("highlights") or {}
    check("giapMenh" not in highlights, "giáp: trường giapMenh (kết luận theo Mệnh gốc) vẫn còn")
    facts = highlights.get("giapCach")
    check(isinstance(facts, list), "giáp: highlights.giapCach phải là danh sách hình học")

    palace_names = set(tuvi.PALACE_NAMES)
    for fact in facts or []:
        for key, value in fact.items():
            check(
                not (isinstance(value, str) and value in palace_names),
                f"giáp: dữ kiện hình học không được chứa tên cung ({key}={value!r})",
            )
        branch = int(fact["branch"])
        check(
            tuvi.CHI[branch] == fact["branchName"],
            f"giáp: chi và tên chi không khớp ({branch} vs {fact['branchName']})",
        )
        # The flanking is real on the board: one star each side of the flanked branch.
        for star, side in ((fact["beforeStar"], (branch - 1) % 12), (fact["afterStar"], (branch + 1) % 12)):
            here = {s["name"] for p in chart["palaces"] if p["branchName"] == tuvi.CHI[side]
                    for s in p["stars"]}
            check(star in here, f"giáp: {star} phải nằm ở {tuvi.CHI[side]}, không thấy trên lá số")

        frames = synthesis.branch_frames(chart, branch)
        check(len(frames) >= 2, f"giáp: chi {fact['branchName']} phải có tên cung ở từng lớp")
        layers_seen = {f["layer"] for f in frames}
        check(
            synthesis.LAYER_NATAL in layers_seen and synthesis.LAYER_ANNUAL in layers_seen,
            f"giáp: chi {fact['branchName']} thiếu lớp nguyên cục hoặc lưu niên",
        )
        for frame in frames:
            check(
                frame["palace"] == synthesis.palace_map(
                    chart, frame["layer"],
                    None if frame["layer"] != synthesis.LAYER_DECADE
                    else synthesis.current_decade_cycle(chart).cycle_id,
                )[branch],
                f"giáp: tên cung lớp {frame['layer']} của chi {fact['branchName']} không bằng "
                "palace_map của chính lớp đó",
            )

    # The reported fixture, pinned exactly as it was reported: the geometry, and the three names.
    kinh = next(p["branchName"] for p in chart["palaces"]
                for s in p["stars"] if s["name"] == "Kình Dương")
    da = next(p["branchName"] for p in chart["palaces"]
              for s in p["stars"] if s["name"] == "Đà La")
    check((kinh, da) == ("Mùi", "Tỵ"), f"giáp fixture: Kình Dương/Đà La phải ở Mùi/Tỵ, đang là {kinh}/{da}")
    flanked = [f for f in facts or [] if f["pair"] == "giáp Kình Đà"]
    check(len(flanked) == 1 and flanked[0]["branchName"] == "Ngọ",
          f"giáp fixture: Kình–Đà phải giáp chi Ngọ, đang là {[f['branchName'] for f in flanked]}")
    names = {f["layer"]: f["palace"] for f in synthesis.branch_frames(chart, flanked[0]["branch"])}
    check(names.get(synthesis.LAYER_NATAL) == "Thiên Di",
          f"giáp fixture: Ngọ nguyên cục phải là Thiên Di, đang là {names.get(synthesis.LAYER_NATAL)}")
    check(names.get(synthesis.LAYER_ANNUAL) == "Mệnh",
          f"giáp fixture: Ngọ lưu niên 2026 phải là Lưu Mệnh, đang là {names.get(synthesis.LAYER_ANNUAL)}")
    # The same chi, read in the 63-72 decade, is Mệnh của bàn đại vận — the third name of one branch.
    decade = next(c for c in synthesis.decade_cycles(chart) if c.start_age == 63)
    check(
        synthesis.palace_map(chart, synthesis.LAYER_DECADE, decade.cycle_id)[flanked[0]["branch"]]
        == "Mệnh",
        "giáp fixture: Ngọ ở đại vận 63-72 phải là Mệnh đại vận",
    )
    # …and it is NOT Mệnh nguyên cục, which is the sentence that shipped.
    check(
        names.get(synthesis.LAYER_NATAL) != "Mệnh",
        "giáp fixture: 'Kình Đà giáp bản mệnh' phải sai trên lá số này — Mệnh gốc ở Tý",
    )

    # And the brief says all of it, without ever asserting a bare palace.
    #
    # Phase 3A.5 moved the pair's *name* ("giáp Kình Đà") out of this block and into a PatternClaim,
    # because naming a cách is an assertion and this block is geometry. So the line no longer starts
    # with the label; it starts with the two stars, and is selected by the geometry phrase it has
    # always carried. Everything this check is actually about — one line per fact, each naming the
    # flanked chi's palace in every layer — is unchanged.
    brief = _chart_brief(chart)
    giap_lines = [ln for ln in brief.splitlines() if ln.startswith("- ") and "kẹp hai bên chi" in ln]
    check(len(giap_lines) == len(facts or []), "giáp: brief phải in đúng mỗi dữ kiện một dòng")
    for line in giap_lines:
        check("(" in line and ";" in line, f"giáp: dòng brief thiếu tên cung theo từng lớp: {line}")
    check(
        any("Thiên Di gốc" in ln and "Lưu Mệnh năm" in ln for ln in giap_lines),
        "giáp: brief phải nêu cả tên nguyên cục lẫn tên lưu niên của chi bị giáp",
    )
    check(
        not any("giáp Kình Đà" in ln for ln in giap_lines),
        "giáp: tên thế giáp là một mệnh đề cách cục — phải đến từ PatternClaim, không từ khối hình học",
    )

    # The validator half of the same rule: prose may only give the flanked chi a name the resolver
    # returns, and a bare "Mệnh" must say which board's Mệnh it is. The last two cases are the reason
    # the claim pattern is anchored on a giáp *star*: "can Giáp" is a heavenly stem this app names
    # constantly, and a check that fired on it would reject correct sentences all day.
    for sentence, expected in (
        ("Kình Đà giáp bản mệnh nên áp lực hai bên.", True),
        ("Kình Dương và Đà La giáp Tài Bạch gốc.", True),
        ("Thế giáp Kình Đà đè lên Mệnh.", True),
        ("Thế giáp Kình Đà đè lên Lưu Mệnh năm 2026.", False),
        ("Thế giáp Kình Đà ở chi Ngọ, tức Thiên Di gốc.", False),
        ("Đại vận can Giáp Tý mở ra một nhịp khác.", False),
        ("Năm Giáp Thìn có nhiều việc phải quyết.", False),
        ("Chỉ có Thiên Di gốc là đáng chú ý.", False),
    ):
        codes = {
            v["code"] for v in synthesis.validate_narrative(sentence, chart)
            if v["code"] == synthesis.VIOLATION_GIAP_FRAME
        }
        check(
            bool(codes) == expected,
            f"giáp validator: câu {sentence!r} đáng lẽ "
            + ("bị từ chối" if expected else "được chấp nhận"),
        )


def check_annual_provenance(chart: dict) -> None:
    """23. A year knows which data layer produced it, and cannot be promoted to a lưu niên.

    This engine casts a lưu niên for exactly **one** year — the one the chart was cast for. A đại vận
    detail nonetheless writes a line for every year of the decade, in the same voice, so a reader
    cannot tell the fully cast year from the seventy-nine that are a year pillar plus a decade board.
    The report was careful about which failure that is and so is this: those lines are not wrong,
    they are not annual readings, and presenting them as one is the defect.
    """
    check(
        provenance.RULESET_STATUS == "LOCKED" and provenance.RULESET_ID.endswith("v1.0"),
        f"provenance: ruleset phải LOCKED và có phiên bản, đang là {provenance.RULESET_ID}",
    )
    check(
        set(provenance.TYPES) == {
            provenance.FULL_ANNUAL_TUVI, provenance.PARTIAL_ANNUAL,
            provenance.DECADE_CONTEXT, provenance.BAZI_YEAR,
        },
        "provenance: phải có đúng bốn loại provenance",
    )
    # The ranks must order the way the rule needs them, or assert_no_upgrade means nothing.
    check(
        provenance.RANK[provenance.FULL_ANNUAL_TUVI] > provenance.RANK[provenance.PARTIAL_ANNUAL]
        > provenance.RANK[provenance.DECADE_CONTEXT] == provenance.RANK[provenance.BAZI_YEAR],
        "provenance: thứ hạng bốn loại không đúng thứ tự",
    )

    view_year = int((chart.get("viewYear") or {}).get("year"))
    records = provenance.timeline(chart, 80)
    check(bool(records), "provenance: timeline rỗng")
    for record in records:
        for field in ("claimId", "year", "provenanceType", "factIds", "ruleIds", "sourceIds"):
            check(field in record, f"provenance: claim thiếu trường {field}")
        check(
            record["provenanceType"] in provenance.TYPES,
            f"provenance: loại lạ {record['provenanceType']}",
        )
        check(record["claimId"].startswith("claim_"), "provenance: claimId phải truy ngược được")
        check(bool(record["ruleIds"]) and bool(record["sourceIds"]),
              f"provenance: năm {record['year']} không có rule/source id")

    # The whole point, stated as an assertion: exactly the viewing year is full, and nothing else.
    full = provenance.full_years(records)
    check(full == [view_year], f"provenance: chỉ năm xem được là FULL, đang là {full}")
    others = [r for r in records if r["year"] != view_year]
    check(
        all(r["provenanceType"] != provenance.FULL_ANNUAL_TUVI for r in others),
        "provenance: một năm chưa an lưu niên vẫn được xếp FULL_ANNUAL_TUVI",
    )
    check(
        all("annual_tu_hoa" in r["missingFacts"] for r in others),
        "provenance: năm không phải năm xem vẫn tưởng là có lưu tứ hóa",
    )

    # No upgrade — the specific promotion the report named, and the reverse test beside it.
    weak = next(r for r in others)
    try:
        provenance.assert_no_upgrade(weak, provenance.FULL_ANNUAL_TUVI)
        check(False, f"provenance: nâng cấp {weak['year']} lên FULL mà không bị chặn")
    except provenance.ProvenanceError:
        pass
    for same_or_lower in (provenance.PARTIAL_ANNUAL, provenance.DECADE_CONTEXT, provenance.BAZI_YEAR):
        try:
            provenance.assert_no_upgrade(weak, same_or_lower)
        except provenance.ProvenanceError:
            check(False, f"provenance: phát biểu ở mức {same_or_lower} lại bị chặn")
    try:
        provenance.assert_no_upgrade(provenance.annual_claim(chart, view_year),
                                     provenance.FULL_ANNUAL_TUVI)
    except provenance.ProvenanceError:
        check(False, "provenance: năm xem đã đủ dữ kiện mà vẫn bị chặn ở mức FULL")

    # The chart payload carries the summary, so the reader-facing scope card is rendered from data.
    payload = chart.get("annualProvenance") or {}
    check(payload.get("counts", {}).get(provenance.FULL_ANNUAL_TUVI) == 1,
          "provenance: chart payload phải ghi đúng một năm FULL")
    check(payload.get("fullYears") == [view_year], "provenance: payload.fullYears sai")
    check((payload.get("ruleset") or {}).get("status") == "LOCKED",
          "provenance: payload phải mang ruleset đã khoá")

    # The brief tells the model the level of every year line and forbids the upgrade.
    rule = llm._provenance_rule_vi(chart)
    for needle in (provenance.FULL_ANNUAL_TUVI, provenance.PARTIAL_ANNUAL, "KHÔNG NÂNG CẤP", str(view_year)):
        check(needle in rule, f"provenance: brief thiếu {needle!r}")

    # And prose is held to it. The last three must pass: the viewing year may say all of it, a
    # partial year written honestly is fine, and a sentence with no year is not this check's business.
    for sentence, expected in (
        ("Năm 2030, lưu Mệnh vào Quan Lộc nên công việc đổi nhịp.", True),
        ("2033 có lưu Hóa Kỵ chiếu về Tài Bạch.", True),
        ("2031 là năm tốt nhất của đại vận này.", True),
        (f"Năm {view_year}, lưu Mệnh tại Ngọ nên nhịp năm quyết liệt hơn.", False),
        ("2030 Đinh Dậu: xu hướng điều chỉnh cách hợp tác, xét trong bối cảnh đại vận.", False),
        ("Lưu Mệnh năm xem đang ở Thiên Di gốc.", False),
    ):
        codes = {
            v["code"] for v in synthesis.validate_narrative(sentence, chart)
            if v["code"] == synthesis.VIOLATION_ANNUAL_PROVENANCE
        }
        check(
            bool(codes) == expected,
            f"provenance validator: câu {sentence!r} đáng lẽ "
            + ("bị từ chối" if expected else "được chấp nhận"),
        )

    # The reader-facing note names the full year and the count of the rest, in both languages.
    for lang, needle in (("vi", "lưu niên"), ("en", "annual")):
        note = provenance.scope_note(chart, 80, lang)
        check(str(view_year) in note and needle in note,
              f"provenance: scope note ({lang}) không nêu năm đầy đủ: {note!r}")


def check_ruleset_declaration() -> None:
    """(14) Every module of the preset names a source and an authority level, and the id says hybrid."""
    check(
        tuvi.RULESET_ID == synthesis.RULESET_ID == "FR_VI_HYBRID_VDC_TTL_2.1",
        f"ruleset: id phải là FR_VI_HYBRID_VDC_TTL_2.1, đang là {tuvi.RULESET_ID}",
    )
    for key in (
        "star_placement_source",
        "brightness_source",
        "transformation_mapping_source",
        "void_rule_source",
        "palace_rotation_source",
        "synthesis_policy",
    ):
        module = synthesis.MODULES.get(key) or {}
        check(bool(module.get("id")), f"ruleset: module {key} không khai nguồn")
        check(
            module.get("status") in synthesis.AUTHORITY_TYPES,
            f"ruleset: module {key} có authority không hợp lệ: {module.get('status')}",
        )
    check(
        synthesis.PROCESSING_ORDER_AUTHORITY == synthesis.AUTHORITY_PRODUCT_POLICY,
        "ruleset: thứ tự xử lý phải được khai là PRODUCT_POLICY, không phải quy tắc kinh điển",
    )
    check(
        "modules" in tuvi.ruleset() and tuvi.ruleset()["noRuleBehaviour"] == synthesis.NO_SYNTHESIS_RULE,
        "ruleset: lá số không mang bảng module nguồn / hành vi khi không có rule",
    )
    stamp = pdf._ruleset_stamp()
    check(
        synthesis.RULESET_ID in stamp and "FR_CROSS_SOURCE_SYNTHESIS_2.1" in stamp,
        "ruleset: dấu ruleset trên PDF không nêu đủ id và chính sách tổng hợp",
    )


def check_layer_palace_fields(chart: dict) -> None:
    """(15) Facts carry one palace field per layer — never one shared ``palace_name``."""
    for layer in (synthesis.LAYER_NATAL, synthesis.LAYER_DECADE, synthesis.LAYER_ANNUAL):
        for facts in synthesis.palace_facts(chart, layer, 3 if layer == synthesis.LAYER_DECADE else None):
            check(bool(facts.natal_palace), f"{layer}: thiếu natal_palace")
            check(bool(facts.decade_palace), f"{layer}: thiếu decade_palace")
            check(bool(facts.annual_palace), f"{layer}: thiếu annual_palace")
            check(facts.active_layer == layer, f"{layer}: active_layer sai")
            expected = {
                synthesis.LAYER_NATAL: facts.natal_palace,
                synthesis.LAYER_DECADE: facts.decade_palace,
                synthesis.LAYER_ANNUAL: facts.annual_palace,
            }[layer]
            check(
                facts.active_palace == expected,
                f"{layer}: active_palace không phải cung của chính lớp đó",
            )


def check_provenance_and_labels(chart: dict) -> None:
    """(16) The audit layer: cycle identity, derived palaces, label grammar and the annual guard.

    Every check here answers a question the previous refactor left open. A palace name was still a
    *stored* value in places, two transformations from different cycles could look like one, the
    palace stem and the transformation's source stem shared a field, and prose could name a palace
    with no layer on it — each of which lets a correct-looking sentence be about the wrong decade.
    """
    # --- Cycles are distinct, and two cycles sharing a stem are still two cycles ---------------
    ids = [c.cycle_id for c in synthesis.cycles(chart)]
    check(len(ids) == len(set(ids)), f"provenance: cycle_id trùng nhau: {ids}")
    check(
        any(c.layer == synthesis.LAYER_NATAL for c in synthesis.cycles(chart))
        and any(c.layer == synthesis.LAYER_ANNUAL for c in synthesis.cycles(chart)),
        "provenance: thiếu cycle nguyên cục hoặc lưu niên",
    )

    records = synthesis.transformation_records(chart, all_periods=True)
    check(bool(records), "provenance: không có transformation record nào")
    record_ids = [r["recordId"] for r in records]
    check(len(record_ids) == len(set(record_ids)), "provenance: recordId bị trùng")
    for record in records:
        check(bool(record["sourceLayer"]), "provenance: record thiếu source_layer")
        check(bool(record["sourceCycleId"]), "provenance: record thiếu source_cycle_id")
        check(
            bool(record["transformationSourceStem"]),
            "provenance: record thiếu transformation_source_stem",
        )
        check(
            "palaceStemAtBranch" in record,
            "provenance: record thiếu palace_stem_at_branch (không được dùng chung một field stem)",
        )
        # The palace on a record must be the derived one, never a stored value.
        for layer, key in (
            (synthesis.LAYER_NATAL, "natalPalace"),
            (synthesis.LAYER_ANNUAL, "annualPalace"),
        ):
            derived = synthesis.derive_palace(chart, layer, record["targetBranch"])
            check(
                record[key] == derived,
                f"provenance: {key} không khớp palace_map[{layer}] tại chi {record['targetBranch']}",
            )
        derived_decade = synthesis.derive_palace(
            chart, synthesis.LAYER_DECADE, record["targetBranch"], record["decadeCycleId"]
        )
        check(
            record["decadePalace"] == derived_decade,
            "provenance: decadePalace không khớp palace_map[DECADE] của chính cycle đó",
        )

    # --- MUTATION 4: two identical hóa from different cycles must stay two records -------------
    by_pair: dict[tuple[str, str], set] = {}
    for record in records:
        by_pair.setdefault((record["targetStar"], record["transformation"]), set()).add(
            record["sourceCycleId"]
        )
    repeated = {pair: cycle_ids for pair, cycle_ids in by_pair.items() if len(cycle_ids) > 1}
    check(
        bool(repeated),
        "provenance: lá số này phải có ít nhất một hóa lặp ở hai cycle (Nhâm đại vận 1 và 3)",
    )
    for pair, cycle_ids in repeated.items():
        rows = [
            r for r in records if (r["targetStar"], r["transformation"]) == pair
        ]
        check(
            len(rows) == len(cycle_ids),
            f"provenance: {pair} bị gộp — {len(rows)} record cho {len(cycle_ids)} cycle",
        )
        # And they must differ by more than the id: the decade palace moves with the cycle.
        palaces = {r["decadePalace"] for r in rows}
        check(
            len(palaces) > 1 or len(rows) <= 1,
            f"provenance: {pair} ở hai cycle khác nhau nhưng cùng một cung — nghi ngờ bị gộp",
        )

    # --- MUTATION 5: one branch, different palace in different layers --------------------------
    natal_map = synthesis.palace_map(chart, synthesis.LAYER_NATAL)
    annual_map = synthesis.palace_map(chart, synthesis.LAYER_ANNUAL)
    decade_map = synthesis.palace_map(chart, synthesis.LAYER_DECADE, period_index=3)
    differing = [
        branch
        for branch in range(12)
        if len({natal_map[branch], annual_map[branch], decade_map[branch]}) > 1
    ]
    check(
        bool(differing),
        "provenance: không chi nào có cung khác nhau giữa các lớp — bản đồ cung nghi ngờ bị dùng chung",
    )
    check(
        decade_map[4] == "Phúc Đức" and natal_map[4] == "Quan Lộc",
        f"provenance: chi Thìn phải là Phúc Đức (đại vận 3) / Quan Lộc (gốc), đang là "
        f"{decade_map[4]} / {natal_map[4]}",
    )

    # --- The provenance trace carries every column the audit asks for --------------------------
    trace = synthesis.provenance_trace(chart, period_index=3)
    check(bool(trace), "provenance: trace rỗng")
    for row in trace:
        for column in (
            "sourceLayer",
            "sourceCycleId",
            "sourceStem",
            "targetStar",
            "targetBranch",
            "natalPalace",
            "decadePalace",
            "annualPalace",
            "focusLayer",
            "emittedPalaceToken",
        ):
            check(column in row, f"provenance: trace thiếu cột {column}")
        check(bool(row["emittedPalaceToken"]), "provenance: trace thiếu palace token đã emit")

    # --- MUTATIONS 1-3 and the label grammar, in prose -----------------------------------------
    mutations = [
        (
            "annual palace dùng cho hóa đại vận",
            "Trong đại vận 23–32 tuổi, Tử Vi Hóa Quyền nằm tại Phu Thê của bàn đại vận.",
            3,
            None,
            synthesis.VIOLATION_LAYER_PALACE,
        ),
        (
            "natal palace dùng cho hóa đại vận",
            "Trong đại vận 23–32 tuổi, Tử Vi Hóa Quyền nằm tại Quan Lộc của bàn đại vận.",
            3,
            None,
            synthesis.VIOLATION_LAYER_PALACE,
        ),
        (
            "đúng cung nhưng sai hậu tố lớp",
            "Trong đại vận 23–32 tuổi, Tử Vi Hóa Quyền nằm tại Phúc Đức gốc.",
            3,
            None,
            synthesis.VIOLATION_LAYER_PALACE,
        ),
        (
            "tên cung đứng trần",
            "Trong đại vận 23–32 tuổi, Tử Vi Hóa Quyền nằm tại cung Phúc Đức.",
            3,
            None,
            synthesis.VIOLATION_PALACE_TOKEN,
        ),
        (
            "cụm ghép lớp",
            "Trong đại vận 23–32 tuổi, Tử Vi Hóa Quyền vào Mệnh vận.",
            3,
            None,
            synthesis.VIOLATION_PALACE_TOKEN,
        ),
        (
            "cung lưu niên của năm chưa an",
            "Năm 2012, Hóa Quyền Tử Vi đi vào Lưu Mệnh năm 2012.",
            None,
            None,
            synthesis.VIOLATION_ANNUAL_UNRESOLVED,
        ),
        (
            "bỏ qua focus layer của mục",
            "Tử Vi Hóa Quyền đứng ở cung gốc Quan Lộc.",
            3,
            synthesis.LAYER_DECADE,
            synthesis.VIOLATION_FOCUS_LAYER,
        ),
    ]
    for label, sentence, scope, focus, expected in mutations:
        codes = {v["code"] for v in synthesis.validate_narrative(sentence, chart, scope, focus)}
        check(expected in codes, f"mutation '{label}': không bị bắt ({expected}); thấy {codes or 'không có'}")

    # The reverse test: the sanctioned sentence passes, and prose without a hóa is left alone.
    good = (
        "Trong đại vận 23–32 tuổi, Tử Vi Hóa Quyền nằm tại Phúc Đức của bàn đại vận ở Thìn, chồng "
        "lên cung gốc Quan Lộc."
    )
    check(
        not synthesis.validate_narrative(good, chart, 3, synthesis.LAYER_DECADE),
        "mutation: câu đúng nhãn và đúng cung lại bị từ chối",
    )
    check(
        not synthesis.validate_narrative(
            "Cung Điền Trạch có Triệt nên hồ sơ nhà đất hay phải làm lại.", chart
        ),
        "mutation: câu không có tứ hóa mà vẫn bị bắt lỗi tên cung",
    )


def check_reader_copy() -> None:
    """17. The prose a reader receives: no engine ids, one pronoun, kinship nouns intact."""
    cases = [
        (
            "Cơ–Cự tại Mão (CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN) cho thấy một thế đối thoại.",
            ("CO_CU_MAO", "()"),
        ),
        # The typo that shipped. A mistyped id is worse than the id: nothing marks it as internal.
        ("Triệt đóng tại đây [CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIÊN].", ("TRIET_DI", "[]")),
        ("Chưa có quy tắc tổng hợp: NO_SYNTHESIS_RULE.", ("NO_SYNTHESIS_RULE",)),
        ("Bản ghi span_9fa10c3b77de nói điều đó.", ("span_",)),
        ("Bộ quy tắc FR_VI_HYBRID_VDC_TTL_2.1 chốt việc này.", ("FR_VI_HYBRID",)),
        ("Thẩm quyền: CROSS_SOURCE_SYNTHESIS.", ("CROSS_SOURCE_SYNTHESIS",)),
    ]
    for text, banned in cases:
        cleaned = synthesis.strip_internal_ids(text)
        for token in banned:
            check(token not in cleaned, f"mã nội bộ {token!r} còn sót lại: {cleaned!r}")
        check(bool(cleaned.strip()), f"scrub xoá sạch cả câu: {text!r}")

    # Ordinary prose — including the all-caps Vietnamese the reading legitimately uses — must come
    # back byte-identical, or the scrubber is editing readings rather than cleaning them.
    for untouched in (
        "Hóa Kỵ Vũ Khúc tại Điền Trạch gốc, Triệt án ngữ — tiền tụ chậm.",
        "KHÓA ĐỌC BẮT BUỘC của lá số này vẫn được tôn trọng.",
        "Đại vận 3 · 23–32 tuổi (2009–2018): cung Phúc Đức của bàn đại vận.",
    ):
        check(
            synthesis.strip_internal_ids(untouched) == untouched,
            f"scrub sửa cả câu bình thường: {untouched!r} → {synthesis.strip_internal_ids(untouched)!r}",
        )

    swaps = [
        ("Người này nên chọn nghề tự chủ.", "Bạn nên chọn nghề tự chủ."),
        ("Đương số hợp với việc nói.", "Bạn hợp với việc nói."),
        ("Chị nên giữ phần chia cho rõ.", "Bạn nên giữ phần chia cho rõ."),
        ("Bà đã đi qua mười năm đó.", "Bạn đã đi qua mười năm đó."),
    ]
    for before, after in swaps:
        check(
            _clean_output(before) == after,
            f"xưng hô chưa chốt về 'bạn': {before!r} → {_clean_output(before)!r}",
        )
    # Kinship nouns are what the Huynh Đệ and Phụ Mẫu sections are *about*; rewriting them would
    # turn "your elder sister" into "you" and change who the sentence is describing.
    for kept in (
        "Chị gái của bạn là chỗ dựa.",
        "Anh em trong nhà ít khi tranh phần.",
        "Bà con hai bên giữ liên lạc thưa.",
        "Ông bà để lại một nếp nhà.",
    ):
        check(_clean_output(kept) == kept, f"đổi nhầm danh từ thân tộc: {kept!r} → {_clean_output(kept)!r}")
    # A comparison reading is about two people, so the third person there is real.
    check(
        _clean_output("Người này hợp với người kia.", address=False)
        == "Người này hợp với người kia.",
        "bản so sánh không được đổi ngôi",
    )

    # Dropping a rejected sentence must not cost the section its shape: the client finds the tinted
    # conclusion panel by its label at the START of a line, so a flattened reading loses the box.
    shaped = "Câu sai.\nCâu đúng.\n\nNói gọn:\n– Một điều.\n– Hai điều."
    trimmed = synthesis.strip_violations(shaped, [{"sentenceIndex": 0}])
    check("Câu sai." not in trimmed, "câu bị từ chối vẫn còn sau khi lọc")
    check("Câu đúng." in trimmed, "lọc vi phạm xoá nhầm câu hợp lệ")
    check(
        any(line.startswith("Nói gọn:") for line in trimmed.split("\n")),
        f"khối 'Nói gọn' mất vị trí đầu dòng nên không còn dựng được box: {trimmed!r}",
    )
    check(
        trimmed.count("\n") >= 3,
        f"lọc vi phạm làm mất xuống dòng của cả mục: {trimmed!r}",
    )


def check_lock_scope(chart: dict) -> None:
    """18. A reading lock is stated in the sections that own it and silent everywhere else."""
    balance = chart["elementBalance"]
    locks = balance.get("locks") or []
    check(bool(locks), "lá số mẫu không sinh ra khóa đọc nào để kiểm tra phạm vi")
    for lock in locks:
        check(bool(lock.get("say")), f"khóa {lock.get('code')} thiếu phạm vi 'say'")
        check(bool(lock.get("topic")), f"khóa {lock.get('code')} thiếu 'topic'")

    voiced_head = "MỤC NÀY LÀ NƠI ĐƯỢC NÓI RÕ"
    silent_head = "KHÓA ĐỌC NGẦM"
    # Which section owns a lock, and which owns none, are read off the locks rather than hard-coded.
    # This used to name ``tai_bach`` outright, which was only true while the ``peers_over_wealth``
    # lock fired on this fixture. It no longer does: that lock now requires a two-rank gap between
    # two *strength verdicts*, and on this chart Tỷ Kiếp and Tài both come out thiên vượng — so the
    # claim the old count comparison made ("Tỷ Kiếp vượng, Tài nhược", from 4 >= 2 × 2) is exactly
    # the claim the rule declines to make. A pinned section name would have turned that correct
    # silence into a failing check.
    owning = next(
        (s for lock in locks for s in (lock.get("say") or ()) if s and s != "bazi"),
        "tong_quan",
    )
    unowned = next(
        (
            section
            for section in ("hon_nhan", "tai_bach", "quan_loc", "di_chuyen")
            if not any(section in (lock.get("say") or ()) for lock in locks)
        ),
        "hon_nhan",
    )
    for lock in locks:
        own = (lock.get("say") or ("bazi",))[0]
        spoken = "\n".join(_ten_god_lines(balance, (own,)))
        check(
            voiced_head in spoken and lock["vi"] in spoken,
            f"khóa {lock.get('code')} không được nói ở mục {own} của chính nó",
        )
    # A section that owns none of them must receive every lock as a constraint, not as content.
    quiet = "\n".join(_ten_god_lines(balance, (unowned,)))
    check(voiced_head not in quiet, f"mục {unowned} vẫn được lệnh nêu lại khóa đọc")
    check(silent_head in quiet, f"mục {unowned} không nhận được khóa đọc dưới dạng ràng buộc ngầm")
    for lock in locks:
        check(
            lock.get("topic", "") in quiet,
            f"khóa {lock.get('code')} không kèm điều kiện chủ đề khi ở dạng ngầm",
        )
    # And the same must be visible in the brief the section actually receives.
    voiced_brief = _chart_brief(chart, lock_scope=(owning,))
    silent_brief = _chart_brief(chart, lock_scope=(unowned,))
    check(voiced_head in voiced_brief, f"brief của mục {owning} không nêu rõ khóa đọc")
    check(voiced_head not in silent_brief, f"brief của mục {unowned} vẫn nêu lại khóa đọc")


def check_fact_tokens(chart: dict) -> None:
    """19. Every fact reaches prose as a token from the engine, and disagreeing with one is caught.

    Three defects were found in one shipped reading, and all three are the same defect: a fact that
    only existed as prose the model typed.

    * **Thập thần** — the same can labelled Thiên Tài on two pages and Chính Tài on two others.
    * **Hệ quy chiếu** — "mượn … từ Phu Thê gốc" about a chi that is Phụ Mẫu on the natal board and
      Phu Thê only on the đại vận board: the right role wearing the other frame's suffix.
    * **Khoa giải Kỵ** — a conclusion joining two hóa on page 2 that page 21 correctly refused.

    Each is now pinned to a value the engine renders, so this checks the engine's answer, the lint
    that finds a sentence disagreeing with it, the repair that fixes the ones with a single right
    answer, and — the cheapest check of the lot — the document-level one that needs no astrology at
    all: the same fact must be rendered the same way on every page.

    **And the borrow lint is checked in both phrasings.** Every borrow sentence in the original
    corpus named a chi ("Cung Mùi …"), which is precisely how a blind spot survived being tested:
    the lint was reached only through a chi anchor, while the house style writes palaces as §5
    tokens, so "Tật Ách gốc … mượn … từ Phu Thê gốc" — the same claim — went unchecked. Both
    phrasings are exercised here, along with the figure of speech that must *not* be flagged.
    """
    # (a) the stem table itself. Ất khắc Kỷ, both yin → Thiên Tài; Ất khắc Mậu, opposite → Chính Tài.
    check(tuvi.stem_ten_god("Ất", "Kỷ") == "Thiên Tài", "Ất → Kỷ phải là Thiên Tài (cùng cực âm)")
    check(tuvi.stem_ten_god("Ất", "Mậu") == "Chính Tài", "Ất → Mậu phải là Chính Tài (khác cực)")
    check(tuvi.stem_ten_god("Ất", "Ất") == "Tỷ Kiên", "Ất → Ất phải là Tỷ Kiên")
    check(tuvi.stem_ten_god("Giáp", "Kỷ") == "Chính Tài", "Giáp → Kỷ phải là Chính Tài")
    check(tuvi.stem_ten_god("Ất", "Tân") == "Thất Sát", "Ất → Tân phải là Thất Sát")
    check(tuvi.stem_ten_god("Ất", "Nhâm") == "Chính Ấn", "Ất → Nhâm phải là Chính Ấn")
    for day in tuvi.CAN:
        table = tuvi.stem_ten_god_table(day)
        check(len(table) == 10, f"bảng thập thần của nhật can {day} không đủ 10 can")
        for stem, entry in table.items():
            check(
                tuvi.STEM_TEN_GOD_GROUP[entry["label"]] == entry["group"],
                f"nhãn {entry['label']} ({day}→{stem}) không khớp nhóm {entry['group']}",
            )
    table = chart["elementBalance"]["stemTenGods"]
    check(table["Kỷ"]["label"] == "Thiên Tài", "lá số mẫu (nhật can Ất): Kỷ phải là Thiên Tài")
    check(table["Mậu"]["label"] == "Chính Tài", "lá số mẫu (nhật can Ất): Mậu phải là Chính Tài")

    # And the brief must carry it, or the model is still being asked to derive the label itself.
    brief = _chart_brief(chart)
    check("BẢNG THẬP THẦN THEO CAN" in brief, "brief thiếu bảng thập thần theo can")
    check("Kỷ = Thiên Tài" in brief, "brief không in nhãn thập thần đúng cho can Kỷ")

    # (b) the borrow source is named as a chi wearing every frame's role, never as a bare palace.
    sources = synthesis.vo_chinh_dieu_sources(chart)
    check(sources.get(7) == 1, "cung Mùi vô chính diệu phải mượn từ xung chiếu Sửu")
    frames = synthesis.branch_frames_text(chart, 1, 4)
    check("Phụ Mẫu gốc" in frames, f"Sửu phải là Phụ Mẫu gốc, đang là {frames!r}")
    check("Phu Thê của bàn đại vận" in frames, f"Sửu phải là Phu Thê của bàn đại vận 4: {frames!r}")
    check("VÔ CHÍNH DIỆU" in brief and "Phụ Mẫu gốc" in brief,
          "brief không in vai trò theo khung cho cung cho mượn")

    # (c) the three reported sentences, each with the correct forms that must NOT be flagged.
    borrowed_wrong = (
        "Cung Mùi vô chính diệu, mượn Thái Dương và Thái Âm từ Phu Thê gốc, nên năm 2027 gắn với "
        "thỏa thuận và phối hợp thân cận."
    )
    fixed, repairs = synthesis.repair_facts(borrowed_wrong, chart, 4)
    check(
        any(r["kind"] == synthesis.VIOLATION_PALACE_FRAME for r in repairs),
        "lỗi trộn hệ quy chiếu ở câu mượn sao không được phát hiện",
    )
    check("Phu Thê của bàn đại vận" in fixed, f"nhãn khung chưa được sửa: {fixed!r}")
    check("thỏa thuận và phối hợp thân cận" in fixed, "sửa nhãn khung không được đổi câu luận")
    check(not synthesis.validate_narrative(fixed, chart, 4), "câu đã sửa vẫn còn vi phạm")
    for right in (
        "Cung Mùi vô chính diệu, mượn Thái Dương và Thái Âm từ Phụ Mẫu gốc.",
        "Cung Mùi vô chính diệu, mượn Thái Dương và Thái Âm từ Phu Thê của bàn đại vận.",
        "Hóa Khoa Thái Âm tại Sửu, tức Phụ Mẫu gốc, đi vào Phu Thê của bàn đại vận.",
        # One chi, several palaces — only the apposed one is about that cell. A validator that
        # assumed otherwise would delete a correct sentence, which is the worse failure.
        "Mệnh gốc tại Tý, chiếu sang Thiên Di gốc và hợp với Tài Bạch gốc.",
    ):
        found = synthesis.validate_narrative(right, chart, 4)
        check(not found, f"câu đúng bị từ chối: {right!r} → {[v['code'] for v in found]}")

    # An unscoped đại vận claim may not be judged against the decade the reader happens to be in:
    # the same chi is a different palace in every period, so with no period resolvable the check
    # must stand down rather than rewrite a correct sentence about some other decade.
    loose = "Cung Mùi vô chính diệu, mượn Thái Dương và Thái Âm từ Tài Bạch của bàn đại vận."
    check(
        not synthesis.validate_narrative(loose, chart),
        "câu đại vận không xác định được kỳ vẫn bị phán xử theo đại vận hiện tại",
    )
    _, loose_repairs = synthesis.repair_facts(loose, chart)
    check(not loose_repairs, "câu đại vận không xác định được kỳ vẫn bị sửa nhãn")

    # (b2) THE SAME CLAIM WITH NO CHI IN IT. Every borrow sentence above names "Cung Mùi", and that
    # is exactly how the defect survived: the check was reached only through a chi anchor, while the
    # house style writes palaces as tokens. "Tật Ách gốc … từ Phu Thê gốc" and "Cung Mùi … từ Phu Thê
    # gốc" are one claim in two phrasings; the first shipped unchecked. A reader had to re-derive
    # Mùi → xung chiếu Sửu → Sửu là Phụ Mẫu by hand to find out whether to believe it, which is not
    # a thing a reading may ask of the person reading it.
    token_wrong = (
        "Tật Ách gốc vô chính diệu, mượn Thái Dương (Đắc) và Thái Âm (Đắc) từ Phu Thê gốc, nên "
        "năm 2027 gắn với thỏa thuận và phối hợp thân cận."
    )
    check(
        bool(synthesis.validate_narrative(token_wrong, chart, 4)),
        "câu mượn sao viết bằng token cung (không có chi) không được kiểm",
    )
    fixed_token, token_repairs = synthesis.repair_facts(token_wrong, chart, 4)
    check(
        any(r["kind"] == synthesis.VIOLATION_PALACE_FRAME for r in token_repairs),
        "lỗi trộn hệ quy chiếu ở câu mượn sao viết bằng token cung không được sửa",
    )
    check("Phu Thê của bàn đại vận" in fixed_token, f"nhãn khung chưa được sửa: {fixed_token!r}")
    check("thỏa thuận và phối hợp thân cận" in fixed_token, "sửa nhãn khung không được đổi câu luận")
    check(not synthesis.validate_narrative(fixed_token, chart, 4), "câu đã sửa vẫn còn vi phạm")

    # A lender that is wrong in *every* frame has no single right answer, so it is reported and left
    # alone rather than swapped — the same contract the chi-anchored path has always kept.
    absurd = "Tật Ách gốc vô chính diệu, mượn Thái Dương và Thái Âm từ Nô Bộc gốc."
    check(
        any(v["code"] == synthesis.VIOLATION_PALACE_FRAME
            for v in synthesis.validate_narrative(absurd, chart, 4)),
        "cung cho mượn sai ở mọi khung vẫn lọt qua khi câu không nêu chi",
    )
    _, absurd_repairs = synthesis.repair_facts(absurd, chart, 4)
    check(not absurd_repairs, "cung cho mượn sai ở mọi khung không được tự ý sửa")

    for right in (
        # The sentence the reader queried. It is correct — Tật Ách gốc sits at Mùi, xung chiếu is
        # Sửu, and Sửu is Phụ Mẫu on the natal board — and must stay untouched.
        "Tật Ách gốc vô chính diệu, mượn Thái Dương (Đắc) và Thái Âm (Đắc) từ Phụ Mẫu gốc.",
        # The self-evidencing form the brief now asks for: both chi named, so the reader checks the
        # Sửu–Mùi axis where it stands instead of rebuilding the chart to find out.
        "Tật Ách gốc (chi Mùi) vô chính diệu, mượn Thái Dương (Đắc) và Thái Âm (Đắc) từ chi Sửu, "
        "tức Phụ Mẫu gốc.",
        "Tử Tức gốc vô chính diệu, mượn Thiên Cơ (Miếu) và Cự Môn (Miếu) từ Điền Trạch gốc.",
        "Tật Ách gốc vô chính diệu, mượn Thái Dương và Thái Âm từ Phu Thê của bàn đại vận.",
        # Not a star borrow at all. The borrower really is vô chính diệu, so a check keyed on the
        # palace alone would rewrite this figure of speech into a "corrected" sentence.
        "Tật Ách gốc còn non nên phải mượn kinh nghiệm từ Phu Thê gốc.",
        # "chi" introduces a branch, but "chi phối" and "chiếu" are not branches a word away.
        "Cung Thân chi phối nửa sau cuộc đời, Mệnh gốc tại Tý chiếu sang Thiên Di gốc.",
    ):
        found = synthesis.validate_narrative(right, chart, 4)
        check(not found, f"câu đúng bị từ chối: {right!r} → {[v['code'] for v in found]}")

    # The self-evidencing form must be checkable too, not merely allowed.
    self_evident_wrong = (
        "Tật Ách gốc (chi Mùi) vô chính diệu, mượn Thái Dương và Thái Âm từ chi Sửu, tức Phu Thê "
        "gốc."
    )
    check(
        bool(synthesis.validate_narrative(self_evident_wrong, chart, 4)),
        "dạng tự chứng minh nêu sai tên cung cho mượn vẫn lọt",
    )

    # And with no period in scope, a đại vận borrower resolves to no single cell — stand down.
    loose_token = (
        "Tật Ách của bàn đại vận vô chính diệu, mượn Thái Dương và Thái Âm từ Tài Bạch của bàn "
        "đại vận."
    )
    check(
        not synthesis.validate_narrative(loose_token, chart),
        "cung mượn theo đại vận không xác định được kỳ vẫn bị phán xử",
    )

    wrong_god = "Vận Bát Tự Kỷ Dậu 43-52 tuổi: can Kỷ là Chính Tài, tiền đến từ việc quản lý."
    fixed, repairs = synthesis.repair_facts(wrong_god, chart)
    check(
        any(r["kind"] == synthesis.VIOLATION_TEN_GOD_LABEL for r in repairs),
        "nhãn thập thần sai không được phát hiện",
    )
    check("Thiên Tài" in fixed and "Chính Tài" not in fixed, f"nhãn chưa được sửa: {fixed!r}")
    check(
        bool(synthesis.validate_narrative(wrong_god, chart)),
        "validator không chặn nhãn thập thần sai khi không sửa",
    )
    for right in (
        "Can Kỷ là Thiên Tài nên tiền đến từ việc quản lý.",
        "Can Mậu là Chính Tài nên tiền đến đều đặn.",
        # The grouped name says less but says nothing false, so it must be accepted as it stands.
        "Can Kỷ là Tài, tức cái mình nắm được.",
        # A statement about the chi's hidden stem is not a claim about the can. A looser pattern read
        # this as "Kỷ = Thất Sát" and would have "repaired" a true sentence into a false one.
        "Vận Bát Tự Kỷ Dậu — Thất Sát ẩn trong chi Dậu là áp lực từ bên ngoài.",
    ):
        found = synthesis.validate_narrative(right, chart)
        check(not found, f"nhãn thập thần đúng bị từ chối: {right!r}")
    # The engine's own rendering must be the shape the reader recognises, and must pass its own check.
    rendered = "\n".join(bazi.luck_lines(chart.get("baziLuck"), "Ất"))
    check(
        "can Kỷ (Thiên Tài [INDIRECT_WEALTH])" in rendered,
        f"luck_lines không in nhãn thập thần kèm id canonical: {rendered[:200]!r}",
    )
    check(not synthesis.validate_narrative(rendered, chart), "chính dòng engine in ra lại vi phạm")

    joined = "Khoa giải Kỵ nên cung đó phải luận nhẹ đi."
    codes = {v["code"] for v in synthesis.validate_narrative(joined, chart, 1)}
    check(synthesis.VIOLATION_AUTO_KHOA_GIAI_KY in codes, "cụm 'Khoa giải Kỵ' không bị chặn")
    check(len(codes) == 1, f"một lỗi bị báo hai lần: {codes}")
    # The general form: any conclusion verb joining two layers needs a named rule, not just this
    # phrase — a paraphrase was all it took to walk past the literal check.
    for paraphrase in (
        "Hóa Khoa ở đây làm nhẹ Hóa Kỵ cùng cung.",
        "Hóa Lộc bù lại Hóa Kỵ của bàn đại vận.",
        "Hóa Quyền khuếch đại Hóa Kỵ tại cung đó.",
    ):
        codes = {v["code"] for v in synthesis.validate_narrative(paraphrase, chart, 1)}
        check(
            synthesis.VIOLATION_UNLICENSED_SYNTHESIS in codes,
            f"câu ghép lớp không có quy tắc vẫn lọt: {paraphrase!r}",
        )
    check(
        not synthesis.licensed_hoa_pairs(chart),
        "ruleset hiện chưa có quy tắc nào cấp phép ghép hai hóa — không được tự cấp phép",
    )
    for allowed in (
        "Hóa Khoa Thiên Phủ và Hóa Kỵ Vũ Khúc đồng cung nhưng được đọc là hai lớp độc lập.",
        "Khoa không giải được Kỵ ở đây, nên hai lớp vẫn đọc riêng.",
    ):
        found = synthesis.validate_narrative(allowed, chart, 1)
        check(not found, f"câu đúng chính sách bị từ chối: {allowed!r} → {found}")

    # (d) the document check — one fact, one answer, across pages. It needs no astrology and on its
    # own catches both the Kỷ/Mậu drift and the Khoa–Kỵ contradiction.
    doc = {
        "Trang 20": "Vận Bát Tự Kỷ Dậu: can Kỷ là Thiên Tài.",
        "Trang 29": "Sang vận sau, can Kỷ là Chính Tài nên tiền vào đều.",
        "Trang 2": "Khoa giải Kỵ nên cung đó luận nhẹ đi.",
        "Trang 21": "Khoa không giải được Kỵ, hai lớp đọc độc lập.",
    }
    found = synthesis.validate_document(doc, chart)
    kinds = {v["kind"] for v in found}
    check("TEN_GOD" in kinds, "kiểm tra nhất quán không bắt được một can hai nhãn")
    check("SYNTHESIS" in kinds, "kiểm tra nhất quán không bắt được hai câu trả lời cho Khoa–Kỵ")
    check(
        any("Thiên Tài" in (v.get("engine") or "") for v in found),
        "báo cáo mâu thuẫn không nói engine chốt nhãn nào",
    )
    repaired, done = synthesis.repair_document(doc, chart)
    check(bool(done), "sửa theo tài liệu không sửa được gì")
    check(
        not [v for v in synthesis.validate_document(repaired, chart) if v["kind"] == "TEN_GOD"],
        "sau khi sửa vẫn còn một can hai nhãn",
    )
    consistent = {
        "Trang 20": "Can Kỷ là Thiên Tài.",
        "Trang 33": "Can Kỷ là Thiên Tài, tiền đến từ việc quản lý.",
        "Trang 35": "Can Mậu là Chính Tài.",
    }
    check(not synthesis.validate_document(consistent, chart), "tài liệu nhất quán bị báo mâu thuẫn")


def check_ten_god_canonical(chart: dict) -> None:
    """20. The thập thần ruleset is canonical, locked, complete, and the only path to a label.

    A thập thần is a lookup on (nhật can, thiên can), not a judgement — so a chart may not answer it
    two ways. One shipped reading did exactly that on a nhật can Ất chart: Kỷ was Thiên Tài on two
    pages and Chính Tài on two others, Tân was Thất Sát in one place and Chính Quan in another, Mậu
    was labelled both ways. That is a data-architecture defect, not a difference of school, and the
    fix has to be checked as one.

    So this asserts the whole contract rather than a handful of spot values:

    * the ruleset declares a version, a locked status and its source and verification method;
    * the canonical table holds **exactly 100** combinations — no missing key, no unknown key, one
      id per pair — and every id has a complete display in every language;
    * all 100 cells equal an **independent** re-derivation from sinh/khắc and âm dương;
    * all 100 labels reachable through ``tuvi`` are the table's, so there is one calculation path;
    * an unknown stem **raises** ``TenGodLookupError`` — there is no fallback and no default;
    * the same pair resolves identically in every context a stem can appear in on a real chart:
      natal pillar, tàng can, Bát Tự đại vận, lưu niên and the rendered brief.
    """
    # (a) the ruleset is versioned, locked, and says where it comes from and how it was checked.
    check(
        ten_gods.RULESET_VERSION == "BAZI_TEN_GODS_CANONICAL_v1.0",
        f"bộ quy tắc thập thần phải có version, đang là {ten_gods.RULESET_VERSION!r}",
    )
    check(ten_gods.RULESET_STATUS == "LOCKED", "bảng thập thần canonical phải ở trạng thái LOCKED")
    for field in ("rule", "relations", "verification", "combinations"):
        check(
            bool(ten_gods.RULESET_SOURCE.get(field)),
            f"metadata nguồn của bảng thập thần thiếu trường {field}",
        )
    check(
        ten_gods.RULESET_SOURCE["combinations"] == 100,
        "metadata phải khai đúng 100 tổ hợp",
    )

    # (b) shape: 10 × 10, no missing or unknown key, one id per pair, every id displayable.
    problems = ten_gods.verify_table()
    check(not problems, "bảng thập thần canonical không tự kiểm được: " + "; ".join(problems[:5]))
    check(len(ten_gods.CANONICAL) == 10, "bảng canonical phải có đúng 10 nhật can")
    cells = sum(len(row) for row in ten_gods.CANONICAL.values())
    check(cells == 100, f"bảng canonical phải có đúng 100 ô, đang có {cells}")
    for ten_god_id, entry in ten_gods.LABELS.items():
        check(ten_god_id in ten_gods.TEN_GOD_IDS, f"id lạ trong bảng nhãn: {ten_god_id}")
        for lang in ("vi", "zh", "en"):
            check(bool(entry.get(lang)), f"{ten_god_id} thiếu nhãn {lang}")
    check(
        len({e["vi"] for e in ten_gods.LABELS.values()}) == 10,
        "10 id phải cho 10 nhãn tiếng Việt khác nhau",
    )

    # (c) 100/100 against an independent derivation, and 100/100 through the public API.
    matched = 0
    for day in ten_gods.STEMS:
        for target in ten_gods.STEMS:
            expected = ten_gods.derive(day, target)
            got = ten_gods.CANONICAL[day][target]
            check(got == expected, f"{day}→{target}: bảng ghi {got}, quy tắc cho {expected}")
            check(
                ten_gods.lookup(day, target) == expected,
                f"{day}→{target}: lookup() không trả đúng id canonical",
            )
            check(
                tuvi.stem_ten_god(day, target) == ten_gods.LABELS[expected]["vi"],
                f"{day}→{target}: tuvi.stem_ten_god không đi qua bảng canonical",
            )
            check(
                tuvi.stem_ten_god_id(day, target) == expected,
                f"{day}→{target}: tuvi.stem_ten_god_id không đi qua bảng canonical",
            )
            if got == expected:
                matched += 1
    check(matched == 100, f"phải khớp 100/100 tổ hợp, đang khớp {matched}/100")

    # The three pairs from the bug report, named so a regression says which one broke.
    for day, target, want in (
        ("Ất", "Kỷ", "Thiên Tài"),
        ("Ất", "Tân", "Thất Sát"),
        ("Ất", "Mậu", "Chính Tài"),
    ):
        got = tuvi.stem_ten_god(day, target)
        check(got == want, f"nhật chủ {day}: {target} phải là {want}, đang là {got}")

    # (d) no fallback: an unknown stem stops, it does not default and it does not ask anyone.
    for bad in ("Xyz", "", 99):
        try:
            ten_gods.lookup("Ất", bad)
        except ten_gods.TenGodLookupError:
            pass
        else:
            check(False, f"lookup phải ném TenGodLookupError cho can không hợp lệ: {bad!r}")

    # (d2) one wrong cell must fail the build. The verification runs at import, so this mutates a
    #      single cell, confirms it is caught, and puts it back — the guarantee is worth nothing if
    #      nobody has ever seen it fire.
    original = ten_gods.CANONICAL["Ất"]["Kỷ"]
    ten_gods.CANONICAL["Ất"]["Kỷ"] = "DIRECT_WEALTH"
    try:
        mutated = ten_gods.verify_table()
        check(
            any("Ất/Kỷ" in problem for problem in mutated),
            "sửa sai một ô của bảng canonical mà verify_table() không phát hiện",
        )
    finally:
        ten_gods.CANONICAL["Ất"]["Kỷ"] = original
    check(not ten_gods.verify_table(), "bảng canonical không được khôi phục sau mutation test")

    # (e) context invariance: every stem that appears anywhere on a real chart resolves to the one
    #     id, whichever layer it turned up in. This is the assertion the bug report actually asks
    #     for — not "is the table right" but "does the same pair answer the same everywhere".
    balance = chart["elementBalance"]
    day_can = balance["dayMaster"]["can"]
    table = balance["stemTenGods"]
    seen: dict[str, set[str]] = {}

    def record(context: str, stem: str) -> None:
        if not stem:
            return
        seen.setdefault(stem, set()).add(ten_gods.lookup(day_can, stem))
        entry = table.get(stem) or {}
        check(
            entry.get("id") == ten_gods.lookup(day_can, stem),
            f"{context}: can {stem} trong bảng lá số không khớp bảng canonical",
        )

    for pillar in chart.get("pillars") or []:
        record("tứ trụ", str(pillar.get("can") or ""))
        for hidden in pillar.get("hiddenStems") or pillar.get("tangCan") or []:
            record("tàng can", str(hidden))
    for pillar in (chart.get("baziLuck") or {}).get("pillars") or []:
        record("đại vận Bát Tự", str(pillar.get("can") or ""))
    for year in range(1987, 2071):
        record("lưu niên", tuvi.CAN[year_can_chi(year)[0]])

    for stem, ids in seen.items():
        check(
            len(ids) == 1,
            f"can {stem} nhận {len(ids)} nhãn thập thần khác nhau trong cùng một lá số: {sorted(ids)}",
        )
    check(len(seen) == 10, f"kiểm bất biến phải chạm đủ 10 thiên can, mới chạm {len(seen)}")

    # (f) and the brief the narrative reads must carry the id, not just the Vietnamese label, plus
    #     the lock that forbids recomputing it. A label alone is something a model can re-derive and
    #     believe it copied; an id is a value it can only have been given.
    brief = _chart_brief(chart)
    check("CANONICAL_FACT_LOCK" in brief, "brief thiếu khóa dữ kiện CANONICAL_FACT_LOCK")
    check("[INDIRECT_WEALTH]" in brief, "brief không in id canonical bên cạnh nhãn thập thần")
    check(
        ten_gods.RULESET_VERSION in brief,
        "brief không nêu version bộ quy tắc thập thần đang khóa",
    )
    check(
        "KHÔNG được TỰ TÍNH LẠI" in brief,
        "brief không cấm narrative tự tính lại nhãn thập thần",
    )


def check_canonical_facts(chart: dict) -> None:
    """(19) The canonical fact layer: locked, frame-free geometry and one palace resolver.

    Item 5 of the rule-layer redesign says palace *geometry* and palace *naming* are two different
    things, and the reason it is a check rather than a convention is that the fused form reads
    perfectly: "Kình Đà giáp bản mệnh" looks like one fact and is really a geometry fact welded to a
    natal palace name — true on one board, wrong on the other two, and unnoticeable in prose. So the
    fusion is refused at construction and asserted here from both ends: a geometry fact may not carry
    a palace name, and ``palace_mapping`` must be the only family that does.
    """
    layer = canon.canonical_facts(chart, 3)

    palace_names = set(synthesis.PALACE_CODES) | set(synthesis.PALACE_CODES.values())
    for family in canon.GEOMETRY_FAMILIES:
        for fact in layer["families"][family]:
            blob = json.dumps(fact, ensure_ascii=False)
            leaked = sorted(name for name in palace_names if name in blob)
            check(
                not leaked,
                f"canon: dữ kiện hình học {fact['factId']} mang tên cung {leaked}",
            )
            check(not fact["layer"], f"canon: {fact['factId']} là hình học nhưng có layer")

    # …and the constructor really refuses one, rather than the families merely happening not to.
    try:
        canon.CanonicalFact(
            family=canon.FAMILY_FLANKED_BRANCH, subject="KINH_DA", value="NGO",
            detail={"palace": "Mệnh"},
        )
        check(False, "canon: dựng được dữ kiện hình học mang tên cung — GeometryLeak không chặn")
    except canon.GeometryLeak:
        pass
    try:
        canon.CanonicalFact(
            family=canon.FAMILY_BRANCH_RELATION, subject="TY_THAN", value="LIU_HE",
            layer=synthesis.LAYER_NATAL,
        )
        check(False, "canon: dữ kiện hình học nhận được layer")
    except canon.GeometryLeak:
        pass

    # Only palace_mapping names a palace, and every name it gives equals the one resolver's answer
    # for that layer — no second rotation anywhere.
    for fact in layer["families"][canon.FAMILY_PALACE_MAPPING]:
        detail = fact["detail"]
        expected = synthesis.derive_palace(
            chart, detail["layer"], detail["branch"], detail.get("cycleId") or None
        )
        check(
            fact["value"] == expected,
            f"canon: {fact['factId']} gọi tên cung {fact['value']}, palace_map trả {expected}",
        )

    # Branch relations are total, symmetric and correct on the pairs the doctrine names.
    for a in range(12):
        for b in range(12):
            code = canon.branch_relation(a, b)
            check(code in canon.BRANCH_RELATIONS, f"canon: quan hệ lạ {code} cho {a}-{b}")
            check(
                code == canon.branch_relation(b, a),
                f"canon: quan hệ {a}-{b} không đối xứng",
            )
    for a, b in ((0, 1), (2, 11), (3, 10), (4, 9), (5, 8), (6, 7)):
        check(
            canon.branch_relation(a, b) == canon.REL_LIU_HE,
            f"canon: {a}-{b} phải là lục hợp",
        )
    for a, b in ((0, 7), (1, 6), (2, 5), (3, 4), (8, 11), (9, 10)):
        check(
            canon.branch_relation(a, b) == canon.REL_LUC_HAI,
            f"canon: {a}-{b} phải là lục hại",
        )
    check(canon.branch_relation(0, 6) == canon.REL_LUC_XUNG, "canon: Tý–Ngọ phải là lục xung")
    check(canon.branch_relation(0, 4) == canon.REL_TAM_HOP, "canon: Tý–Thìn phải là tam hợp")
    check(canon.branch_relation(0, 2) == canon.REL_NO_RELATION, "canon: Tý–Dần phải là không quan hệ")

    # A flank is a genuine pinch: one member either side of the named branch, on one board.
    for fact in layer["families"][canon.FAMILY_FLANKED_BRANCH]:
        detail = fact["detail"]
        branch = detail["branch"]
        sides = {detail["left"]["branch"], detail["right"]["branch"]}
        check(
            sides == {(branch - 1) % 12, (branch + 1) % 12},
            f"canon: {fact['factId']} không thực sự giáp hai bên {branch}",
        )

    # The two spellings of a fact id — the fact layer's and the synthesis layer's — must be one.
    ids = set(layer["index"])
    for facts in synthesis.palace_facts(chart, synthesis.LAYER_NATAL):
        if not facts.stars:
            continue
        for fact_id in synthesis._fact_ids(facts):  # noqa: SLF001 — the grammar is the contract.
            if fact_id.startswith("star_position:"):
                check(
                    fact_id in ids,
                    f"canon: id {fact_id} do synthesis sinh ra không khớp lớp dữ kiện chuẩn",
                )


def check_branch_relation_layer() -> None:
    """(25a) The canonical relation table itself: shape, coverage, precedence and the pins.

    The table is small enough to state completely, so it is asserted completely rather than sampled.
    """
    # Coverage — every code the doctrine names has at least one group, and the two that were missing
    # entirely before this check existed are named explicitly so they cannot quietly go away again.
    for code in (relations.REL_LIU_HE, relations.REL_LUC_XUNG, relations.REL_TAM_HOP,
                 relations.REL_LUC_HAI, relations.REL_TUONG_HINH, relations.REL_TUONG_PHA):
        check(code in relations.BRANCH_RELATIONS, f"relations: thiếu mã quan hệ {code}")
        check(bool(relations.groups_for(code)), f"relations: mã {code} không có nhóm nào")

    expected_counts = {
        relations.REL_LUC_XUNG: 6,
        relations.REL_LIU_HE: 6,
        relations.REL_TAM_HOP: 4,
        relations.REL_LUC_HAI: 6,
        relations.REL_TUONG_HINH: 7,   # 2 tam hình + 1 vô lễ + 4 tự hình
        relations.REL_TUONG_PHA: 6,
    }
    for code, want in expected_counts.items():
        got = len(relations.groups_for(code))
        check(got == want, f"relations: {code} phải có {want} nhóm, đang có {got}")

    # The data model: participants, not "the pair". A group is sorted, unique, 1–3 members, and its
    # kind agrees with its size — which is what lets tự hình (one) and tam hình (three) exist at all.
    ids: set[str] = set()
    for group in relations.GROUPS:
        members = group.participants
        check(
            list(members) == sorted(set(members)) and 1 <= len(members) <= 3,
            f"relations: nhóm {group.group_id} có participants bất thường {members}",
        )
        check(all(0 <= b <= 11 for b in members), f"relations: {group.group_id} có chi ngoài 0–11")
        expected_kind = {1: relations.KIND_SELF, 2: relations.KIND_PAIR, 3: relations.KIND_TRIAD}
        check(
            group.kind == expected_kind[len(members)],
            f"relations: {group.group_id} khai kind={group.kind} nhưng có {len(members)} chi",
        )
        check(group.group_id not in ids, f"relations: trùng group_id {group.group_id}")
        check(bool(group.table_id), f"relations: {group.group_id} không khai bảng nguồn")
        ids.add(group.group_id)

    # Total, symmetric, and inside the declared vocabulary — on all 144 ordered pairs.
    for a in range(12):
        for b in range(12):
            code = relations.relation(a, b)
            check(code in relations.BRANCH_RELATIONS, f"relations: mã lạ {code} cho {a}-{b}")
            check(code == relations.relation(b, a), f"relations: {a}-{b} không đối xứng")
            check(
                relations.relation(a, b) == canon.branch_relation(a, b),
                f"relations: canon và relations trả lời khác nhau cho {a}-{b}",
            )
            if a != b:
                codes = relations.relation_codes(a, b)
                check(
                    (codes[0] if codes else relations.REL_NO_RELATION) == code,
                    f"relations: mã công bố cho {a}-{b} không phải mã đầu theo thứ tự ưu tiên",
                )
                # Lossless: nothing a group knows about the pair is dropped by the precedence.
                for group in relations.relations_between(a, b):
                    check(
                        group.code in codes,
                        f"relations: nhóm {group.group_id} phủ {a}-{b} nhưng không có trong codes",
                    )

    # Every branch has exactly one facing, one lục hợp and two trine partners — the generators and
    # the tables are two views of one doctrine and may not disagree.
    for b in range(12):
        check(relations.opposite(b) == (b + 6) % 12, f"relations: xung của {b} sai")
        check(
            relations.relation(b, relations.opposite(b)) == relations.REL_LUC_XUNG,
            f"relations: {b} và chi đối diện không phải lục xung",
        )
        partner = relations.liu_he_partner(b)
        check(
            relations.relation(b, partner) == relations.REL_LIU_HE,
            f"relations: lục hợp của {b} là {partner} nhưng bảng không xác nhận",
        )
        for trine in relations.trine_partners(b):
            check(
                relations.relation(b, trine) == relations.REL_TAM_HOP,
                f"relations: {b}-{trine} phải là tam hợp",
            )

    # (3) The pinned regressions from the task — the four that were wrong or unanswerable before.
    pins = (
        (5, 8, relations.REL_LIU_HE, "Tỵ – Thân"),
        (3, 10, relations.REL_LIU_HE, "Mão – Tuất"),
        (0, 3, relations.REL_TUONG_HINH, "Tý – Mão"),
        (3, 6, relations.REL_TUONG_PHA, "Mão – Ngọ"),
    )
    for a, b, want, label in pins:
        got = relations.relation(a, b)
        check(got == want, f"relations: {label} phải là {want}, đang là {got}")

    # …and the precedence that makes two of those pins non-obvious, stated as its own assertion.
    # Tỵ–Thân is a lục hợp *and* a tương hình *and* a tương phá; the pin above is only meaningful
    # alongside the fact that the engine still knows about the other two.
    ty_than = {g.code for g in relations.relations_between(5, 8)}
    check(
        ty_than == {relations.REL_LIU_HE, relations.REL_TUONG_HINH, relations.REL_TUONG_PHA},
        f"relations: Tỵ – Thân phải đồng thời là lục hợp / tương hình / tương phá, đang là {ty_than}",
    )
    check(
        relations.relation(2, 11) == relations.REL_LIU_HE,
        "relations: Dần – Hợi là lục hợp (thắng tương phá) theo thứ tự ưu tiên",
    )
    check(
        relations.relation(2, 5) == relations.REL_LUC_HAI,
        "relations: Dần – Tỵ là lục hại (thắng tương hình) theo thứ tự ưu tiên",
    )
    check(
        relations.relation(7, 10) == relations.REL_TUONG_HINH,
        "relations: Mùi – Tuất là tương hình (thắng tương phá) theo thứ tự ưu tiên",
    )

    # (4) Multi-branch groups: a tam hình only exists when all three are on the board, and a tự hình
    # only when the branch is there twice. Neither can be asked of a pair, which is the point.
    vo_an = [g.group_id for g in relations.relations_among([2, 5, 8])
             if g.code == relations.REL_TUONG_HINH]
    check(vo_an == ["TUONG_HINH:DAN_TI_THAN"], f"relations: tam hình Dần–Tỵ–Thân không thành: {vo_an}")
    check(
        not [g for g in relations.relations_among([2, 5]) if g.kind == relations.KIND_TRIAD],
        "relations: tam hình thành lập khi mới có hai chi",
    )
    tri_the = [g.group_id for g in relations.relations_among([1, 7, 10])
               if g.code == relations.REL_TUONG_HINH]
    check(tri_the == ["TUONG_HINH:SUU_MUI_TUAT"], f"relations: tam hình Sửu–Mùi–Tuất không thành: {tri_the}")
    for branch in (4, 6, 9, 11):
        selves = [g.group_id for g in relations.relations_among([branch, branch])]
        check(
            selves == [f"TUONG_HINH:{relations.branch_code(branch)}"],
            f"relations: tự hình của chi {branch} không thành: {selves}",
        )
        check(
            not relations.relations_among([branch]),
            f"relations: chi {branch} một mình đã thành tự hình",
        )
        check(
            relations.relation(branch, branch) == relations.REL_SAME_BRANCH,
            f"relations: {branch}-{branch} phải công bố SAME_BRANCH theo thứ tự ưu tiên",
        )

    # Bad input is a real answer, not an exception.
    for bad in (None, -1, "x"):
        check(
            relations.relation(bad, 0) == relations.REL_NO_RELATION,
            f"relations: đầu vào {bad!r} phải trả NO_RELATION",
        )

    # The consumers' projections, pinned one pair per code. ``compare`` used to test a two-branch
    # ``frozenset`` for membership of a list of **three**-branch tam hợp frozensets, which can never
    # be true — so the strongest harmony it declares was silently unreachable and a trine pairing
    # read as "no branch relation at all". Reading the answer from the canonical layer fixed it, and
    # this pins the fix rather than leaving it to be re-broken. Both projections return a **list**,
    # because an overlapping pair is more than one thing at once.
    projections = (
        (0, 4, [compare.SIGNAL_BRANCH_TAM_HOP], [compare.SIGNAL_MENH_HARMONY], "Tý – Thìn"),
        (0, 1, [compare.SIGNAL_BRANCH_LUC_HOP], [compare.SIGNAL_MENH_HARMONY], "Tý – Sửu"),
        (0, 6, [compare.SIGNAL_BRANCH_LUC_XUNG], [compare.SIGNAL_MENH_XUNG], "Tý – Ngọ"),
        (0, 7, [compare.SIGNAL_BRANCH_LUC_HAI], [], "Tý – Mùi"),
        (0, 0, [compare.SIGNAL_BRANCH_SAME], [compare.SIGNAL_MENH_SAME], "Tý – Tý"),
        (0, 3, [compare.SIGNAL_BRANCH_TUONG_HINH], [], "Tý – Mão (tương hình)"),
        (3, 6, [compare.SIGNAL_BRANCH_TUONG_PHA], [], "Mão – Ngọ (tương phá)"),
        # The overlapping pair: the harmony *and* both frictions, never the headline alone.
        (5, 8, [compare.SIGNAL_BRANCH_LUC_HOP, compare.SIGNAL_BRANCH_TUONG_HINH,
                compare.SIGNAL_BRANCH_TUONG_PHA], [compare.SIGNAL_MENH_HARMONY], "Tỵ – Thân"),
    )
    for a, b, branch_signals, menh_signals, name in projections:
        bins: list[list] = [[], [], []]
        got = compare._branch_points(a, b, "vi", *bins)  # noqa: SLF001 — the projection is the contract.
        check(list(got) == branch_signals,
              f"compare: con giáp {name} phải cho {branch_signals}, đang cho {list(got)}")
        bins = [[], []]
        got = compare._menh_points(a, b, "vi", *bins)  # noqa: SLF001
        check(list(got) == menh_signals,
              f"compare: cung Mệnh {name} phải cho {menh_signals}, đang cho {list(got)}")

    # …and the overlapping pair must actually put both frictions in front of the reader, not merely
    # return their signal codes.
    harmonies: list = []
    conflicts: list = []
    compare._branch_points(5, 8, "vi", harmonies, conflicts, [])  # noqa: SLF001
    check(
        len(harmonies) == 1 and len(conflicts) == 2,
        f"compare: Tỵ – Thân phải nêu 1 điểm hợp và 2 điểm khắc, đang nêu "
        f"{len(harmonies)}/{len(conflicts)}",
    )

    # ``tuvi``'s four display words are a declared projection of the seven codes, and it must stay a
    # projection: a code with no entry would silently read as "không liên hệ".
    for code in relations.BRANCH_RELATIONS:
        check(
            code in tuvi._REL_FROM_CANONICAL,  # noqa: SLF001 — the table is the contract.
            f"tuvi: mã {code} không có trong bảng chiếu sang từ hiển thị",
        )


#: Branch-relation arithmetic, as it looks in source. Six is only ever xung chiếu and the trine test
#: is only ever tam hợp, so either one appearing outside the canonical module is a second
#: implementation by definition — which is exactly how three of them accumulated.
_RELATION_ARITHMETIC = {
    "chi đối diện (x ± 6) % 12": re.compile(r"[+\-]\s*6\s*\)\s*%\s*12"),
    "phép thử xung % 12 == 6": re.compile(r"%\s*12\s*==\s*6\b"),
    "phép thử xung abs(...) == 6": re.compile(r"abs\s*\([^()]*\)\s*==\s*6\b"),
    "phép thử tam hợp % 12 in (4, 8)": re.compile(r"%\s*12\s+in\s*\(\s*4\s*,\s*8\s*\)"),
    "sinh tam hợp (x+4, x+8) % 12": re.compile(r"\+\s*4\s*\)\s*%\s*12.*\+\s*8\s*\)\s*%\s*12"),
    "bảng cặp chi frozenset": re.compile(r"frozenset\s*\(\s*[({]\s*\d+\s*,\s*\d+\s*[)}]"),
}

#: The only file allowed to contain it.
_RELATION_SOURCE = "relations.py"


def check_branch_relation_sources() -> None:
    """(25b) The source lint: no branch-relation logic outside the canonical layer.

    A behavioural check can only prove that the copies currently *agree*; it cannot stop a fourth one
    being added tomorrow. This walks the engine's own source and fails on the arithmetic itself, which
    is the only form of "there is exactly one implementation" that survives the next change.
    """
    package = Path(__file__).resolve().parents[1] / "fate_reader"
    scanned = 0
    for path in sorted(package.glob("*.py")):
        if path.name == _RELATION_SOURCE:
            continue
        scanned += 1
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for label, pattern in _RELATION_ARITHMETIC.items():
                if pattern.search(line):
                    check(
                        False,
                        f"relations: {path.name}:{number} tự tính quan hệ địa chi ({label}) — "
                        f"phải gọi fate_reader.relations: {line.strip()[:90]}",
                    )
    check(scanned >= 10, f"relations: lint chỉ quét được {scanned} module — đường dẫn sai?")
    check(
        (package / _RELATION_SOURCE).is_file(),
        "relations: không tìm thấy lớp quan hệ địa chi chuẩn",
    )


#: Which anchor each published relation field is measured against. Stated here so the sweep below
#: re-derives the answer from the canonical layer instead of trusting the field it is checking.
_RELATION_FIELD_ANCHORS = ("relMenh", "relQuan", "relLuuMenh")


def check_branch_relation_timeline(chart: dict, label: str) -> None:
    """(25c) The timeline sweep: every relation the engine published, re-derived.

    Natal palaces, every đại vận and the lưu niên — including the tứ hóa rows, which are where the
    relation decides whether a claim may be made at all (``shapesCore``). One walk over the finished
    chart, so a field that is added later is covered the day it appears.
    """
    menh = int((chart.get("menh") or {}).get("branch", -1))
    quan = (menh - tuvi.PALACE_NAMES.index("Quan Lộc")) % 12 if menh >= 0 else -1
    luu_menh = int((chart.get("luuNien") or {}).get("menhBranch", -1))
    anchors = {"relMenh": menh, "relQuan": quan, "relLuuMenh": luu_menh}
    allowed = {tuvi.REL_SAME, tuvi.REL_TAM_HOP, tuvi.REL_XUNG, tuvi.REL_NONE}

    seen = 0

    def visit(node, path: str) -> None:
        nonlocal seen
        if isinstance(node, dict):
            fields = [key for key in _RELATION_FIELD_ANCHORS if key in node]
            if fields:
                branch = node.get("branch")
                check(
                    isinstance(branch, int),
                    f"{label}: {path} công bố quan hệ nhưng không kèm chi để kiểm chứng",
                )
                for key in fields:
                    value = node.get(key)
                    anchor = anchors.get(key, -1)
                    check(value in allowed, f"{label}: {path}.{key} dùng từ lạ {value!r}")
                    if isinstance(branch, int) and anchor >= 0:
                        seen += 1
                        expected = tuvi.branch_relation(branch, anchor)
                        check(
                            value == expected,
                            f"{label}: {path}.{key} = {value!r}, lớp chuẩn trả {expected!r} "
                            f"(chi {branch} so với {anchor})",
                        )
                if "shapesCore" in node:
                    reaches = (node.get("relMenh") != tuvi.REL_NONE
                               or node.get("relQuan") != tuvi.REL_NONE)
                    check(
                        bool(node.get("shapesCore")) == reaches,
                        f"{label}: {path}.shapesCore không khớp quan hệ đã công bố",
                    )
            for key, value in node.items():
                visit(value, f"{path}.{key}")
        elif isinstance(node, list):
            for index, value in enumerate(node):
                visit(value, f"{path}[{index}]")

    visit(chart, "chart")
    check(seen > 0, f"{label}: không tìm thấy trường quan hệ nào để kiểm — sweep đã hỏng?")

    # The published per-palace table, on every layer that publishes one: the facing palace and the
    # two trines must be the canonical answer, and the two sets may never intersect.
    tables = [("nguyên cục", chart.get("palaceRelations") or [])]
    for period in chart.get("daiVan") or []:
        rows = period.get("palaceRelations")
        if rows:
            tables.append((f"đại vận {period.get('index')}", rows))
    for layer_label, rows in tables:
        by_branch = {row.get("branch"): row for row in rows if isinstance(row.get("branch"), int)}
        for branch, row in by_branch.items():
            facing = by_branch.get(relations.opposite(branch))
            if facing:
                check(
                    row.get("xungPalace") == facing.get("palace"),
                    f"{label}/{layer_label}: chi {branch} ghi xung = {row.get('xungPalace')}, "
                    f"lớp chuẩn trả {facing.get('palace')}",
                )
            trine_names = {t.get("palace") for t in row.get("tamHopPalaces") or []}
            expected = {by_branch[b].get("palace") for b in relations.trine_partners(branch)
                        if b in by_branch}
            check(
                trine_names == expected,
                f"{label}/{layer_label}: chi {branch} ghi tam hợp {trine_names}, "
                f"lớp chuẩn trả {expected}",
            )
            check(
                row.get("xungPalace") not in trine_names,
                f"{label}/{layer_label}: chi {branch} có cung vừa xung vừa tam hợp — bất khả",
            )


def check_branch_relation_facts(chart: dict) -> None:
    """(25d) The fact layer speaks the same table, carries every code, and states what is formed."""
    layer = canon.canonical_facts(chart, 3)
    facts = layer["families"][canon.FAMILY_BRANCH_RELATION]
    check(bool(facts), "canon: lá số không sinh ra dữ kiện quan hệ địa chi nào")
    for fact in facts:
        detail = fact["detail"]
        members = detail.get("participants") or []
        check(
            1 <= len(members) <= 3 and list(members) == sorted(set(members)),
            f"canon: {fact['factId']} có participants bất thường {members}",
        )
        check(
            fact["value"] in canon.BRANCH_RELATIONS,
            f"canon: {fact['factId']} mang mã lạ {fact['value']}",
        )
        check(
            detail.get("sourceId") == relations.SOURCE_ID,
            f"canon: {fact['factId']} không khai nguồn bảng quan hệ",
        )
        status = detail.get("formationStatus") or detail.get("status")
        check(
            status in relations.FORMATION_STATUSES,
            f"canon: {fact['factId']} khai trạng thái tổ hợp lạ {status!r}",
        )
        if status == relations.FORMATION_MEMBERSHIP:
            a, b = members
            expected = relations.view(a, b)
            check(
                fact["value"] == expected.primary,
                f"canon: {fact['factId']} = {fact['value']}, lớp chuẩn trả {expected.primary}",
            )
            # The lossless contract: the fact must carry every code, not only the headline.
            check(
                tuple(detail.get("codes") or ()) == expected.codes,
                f"canon: {fact['factId']} khai codes {detail.get('codes')}, phải là "
                f"{list(expected.codes)}",
            )
            check(
                tuple(detail.get("alsoCodes") or ()) == expected.also_codes,
                f"canon: {fact['factId']} bỏ mất quan hệ đồng thời {list(expected.also_codes)}",
            )
        else:
            check(
                bool(detail.get("token")) and detail["token"].endswith(status),
                f"canon: {fact['factId']} thiếu token tổ hợp",
            )
            check(
                isinstance(detail.get("occurrenceIds"), list) and detail["occurrenceIds"],
                f"canon: {fact['factId']} không nói tổ hợp được hình thành từ đâu",
            )
            if status == relations.FORMATION_PARTIAL:
                check(
                    bool(detail.get("missing")),
                    f"canon: {fact['factId']} khai PARTIAL nhưng không thiếu chi nào",
                )
            else:
                check(
                    not detail.get("missing"),
                    f"canon: {fact['factId']} khai COMPLETE nhưng còn thiếu chi",
                )

    # A synthetic board that really does hold a tam hình produces a three-branch fact, so the shape
    # is proven rather than merely available: the fixtures need not happen to contain one.
    trio = canon.branch_relations_among([2, 5, 8, 0])
    triads = [g for g in trio if g.kind == relations.KIND_TRIAD]
    check(
        any(g.code == relations.REL_TUONG_HINH for g in triads),
        "canon: bàn có đủ Dần–Tỵ–Thân nhưng không sinh nhóm tam hình",
    )

    # An anchor is one cell however many things make it interesting. Reading its reason set as a
    # multiset published a tự hình on a board that has one Ngọ, so no fact may claim a tự hình
    # unless the chi really occurs twice.
    for fact in facts:
        detail = fact["detail"]
        if detail.get("formationName") != "TU_HINH":
            continue
        check(
            len(detail.get("occurrenceIds") or []) >= 2,
            f"canon: {fact['factId']} khai tự hình từ {detail.get('occurrenceIds')} — "
            "một chi xuất hiện một lần không phải tự hình",
        )


def check_branch_relation_formations() -> None:
    """(26) The three risks an overlapping, partial or repeated relation raises.

    (1) An overlapping pair must reach a consumer whole. (2) Belonging to a group, forming part of
    it and forming all of it are three different claims. (3) Tự hình needs two *independent*
    occurrences, and tương hình has a direction the symmetric codes do not.
    """
    # (1) Overlap — every code, and a consumer contract that cannot silently read only the headline.
    ty_than = relations.view(5, 8)
    check(
        list(ty_than.codes) == [relations.REL_LIU_HE, relations.REL_TUONG_HINH,
                                relations.REL_TUONG_PHA],
        f"relations: Tỵ–Thân phải trả đủ ba mã, đang trả {list(ty_than.codes)}",
    )
    check(ty_than.overlapping, "relations: Tỵ–Thân phải được đánh dấu là quan hệ chồng lấn")
    check(
        list(ty_than.also_codes) == [relations.REL_TUONG_HINH, relations.REL_TUONG_PHA],
        "relations: alsoCodes của Tỵ–Thân phải giữ đủ tương hình và tương phá",
    )
    for a, b in ((0, 6), (0, 4), (0, 7)):
        view = relations.view(a, b)
        check(
            view.primary == view.codes[0] and not view.overlapping,
            f"relations: cặp {a}-{b} không chồng lấn nhưng view khai khác",
        )

    # (2) Membership / partial / complete, with the tokens the pins name.
    def tokens(occurrences) -> list[str]:
        return [f.token for f in relations.formations(occurrences)]

    check(
        relations.REL_TAM_HOP in relations.relation_codes(11, 3),
        "relations: Hợi–Mão phải thuộc cùng nhóm tam hợp (MEMBERSHIP)",
    )
    hoi_mao = tokens([11, 3])
    check(
        hoi_mao == ["TAM_HOP_PARTIAL"],
        f"relations: Hợi–Mão phải là TAM_HOP_PARTIAL, đang là {hoi_mao}",
    )
    check(
        "TAM_HOP_COMPLETE" not in hoi_mao,
        "relations: Hợi–Mão không được là tam hợp đầy đủ",
    )
    hoi_mao_mui = tokens([11, 3, 7])
    check(
        "TAM_HOP_COMPLETE" in hoi_mao_mui,
        f"relations: Hợi–Mão–Mùi phải là TAM_HOP_COMPLETE, đang là {hoi_mao_mui}",
    )
    dan_ty_than = tokens([2, 5, 8])
    check(
        "TAM_HINH_COMPLETE" in dan_ty_than,
        f"relations: Dần–Tỵ–Thân phải là TAM_HINH_COMPLETE, đang là {dan_ty_than}",
    )
    check(
        tokens([2, 5]) and all(not t.startswith("TAM_HINH_COMPLETE") for t in tokens([2, 5])),
        "relations: Dần–Tỵ mới hai chi không được là tam hình đầy đủ",
    )
    # A two-branch group is all or nothing — PARTIAL can only ever describe a triad.
    for formation in relations.formations([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]):
        if formation.status == relations.FORMATION_PARTIAL:
            check(
                formation.group.kind == relations.KIND_TRIAD,
                f"relations: {formation.group.group_id} khai PARTIAL nhưng không phải bộ ba",
            )

    # (3) Tự hình: two independent occurrences, counted, and never from one.
    check(not tokens([4]), "relations: một Thìn không được thành tự hình")
    check(
        not tokens([relations.Occurrence(4, "PILLAR:Năm")]),
        "relations: một occurrence Thìn không được thành tự hình",
    )
    two_thin = relations.formations([
        relations.Occurrence(4, "PILLAR:Năm"), relations.Occurrence(4, "PILLAR:Giờ"),
    ])
    check(
        [f.token for f in two_thin] == ["TU_HINH_COMPLETE"],
        f"relations: hai Thìn ở hai trụ phải là TU_HINH_COMPLETE, đang là "
        f"{[f.token for f in two_thin]}",
    )
    check(two_thin[0].count == 1, f"relations: hai Thìn phải đếm 1 lần tự hình, đang {two_thin[0].count}")
    check(
        sorted(two_thin[0].occurrence_ids) == ["PILLAR:Giờ", "PILLAR:Năm"],
        f"relations: tự hình không truy được nguồn, đang {two_thin[0].occurrence_ids}",
    )
    four_thin = relations.formations([relations.Occurrence(4, f"PILLAR:{i}") for i in range(4)])
    check(four_thin[0].count == 2, f"relations: bốn Thìn phải đếm 2 lần, đang {four_thin[0].count}")
    for branch in (0, 1, 2, 3, 5, 7, 8, 10):
        check(
            not relations.formations([relations.Occurrence(branch, "A"),
                                      relations.Occurrence(branch, "B")]),
            f"relations: chi {branch} không có tự hình nhưng lại thành tổ hợp khi lặp",
        )

    # …and the earlier bug this exposed: a pairwise question about one branch must not answer with
    # the pair groups that branch merely belongs to.
    check(
        [g.group_id for g in relations.relations_between(4, 4)] == ["TUONG_HINH:THIN"],
        f"relations: relations_between(4,4) trả {[g.group_id for g in relations.relations_between(4, 4)]}",
    )

    # Direction: tương hình carries the classical cycle, the symmetric codes carry none.
    directions = {
        "TUONG_HINH:DAN_TI_THAN": ((2, 5), (5, 8), (8, 2)),
        "TUONG_HINH:SUU_MUI_TUAT": ((1, 10), (10, 7), (7, 1)),
        "TUONG_HINH:TY_MAO": ((0, 3), (3, 0)),
    }
    by_id = {g.group_id: g for g in relations.GROUPS}
    for group_id, edges in directions.items():
        group = by_id.get(group_id)
        check(group is not None, f"relations: thiếu nhóm {group_id}")
        if group is not None:
            check(
                group.directed_edges == edges,
                f"relations: {group_id} khai hướng {group.directed_edges}, phải là {edges}",
            )
    for group in relations.GROUPS:
        if group.code != relations.REL_TUONG_HINH:
            check(
                not group.directed,
                f"relations: {group.group_id} là quan hệ đối xứng nhưng lại khai hướng",
            )
        else:
            check(group.directed, f"relations: {group.group_id} là tương hình nhưng không khai hướng")
            for start, end in group.directed_edges:
                check(
                    start in group.participants and end in group.participants,
                    f"relations: {group.group_id} có cạnh {start}->{end} ngoài nhóm",
                )


#: Reading only the headline code is the defect this audit exists to prevent, so the narrow call is
#: allowed in exactly two places: the canonical layer itself, and ``canon``, which uses it to choose
#: the headline a fact publishes (and publishes the full ``codes`` list beside it).
_HEADLINE_ONLY_CALLS = re.compile(r"(?:_?relations|canon)\.(?:relation|branch_relation)\s*\(")
_HEADLINE_CALLERS_ALLOWED = {"relations.py", "canon.py"}


def check_branch_relation_consumer_contract() -> None:
    """(26b) No consumer may calculate from the headline code alone.

    The behavioural pins above prove today's consumers read every code. This is what stops the next
    one quietly going back to :func:`relations.relation`, which for an overlapping pair discards two
    thirds of the answer and cannot fail a test that does not know to look.
    """
    package = Path(__file__).resolve().parents[1] / "fate_reader"
    for path in sorted(package.glob("*.py")):
        if path.name in _HEADLINE_CALLERS_ALLOWED:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            if _HEADLINE_ONLY_CALLS.search(line):
                check(
                    False,
                    f"relations: {path.name}:{number} tính toán từ mã đại diện — phải đọc đủ "
                    f"codes[] qua view()/relation_codes(): {line.strip()[:90]}",
                )


def check_branch_relation_formation_sweep(chart: dict, label: str) -> None:
    """(26c) The timeline sweep for formations: what the board publishes is what it forms."""
    layer = canon.canonical_facts(chart, 3)
    facts = layer["families"][canon.FAMILY_BRANCH_RELATION]
    pairs = [f for f in facts
             if (f["detail"].get("formationStatus") == relations.FORMATION_MEMBERSHIP)]
    formed = [f for f in facts if f not in pairs]

    for fact in pairs:
        detail = fact["detail"]
        a, b = detail["participants"]
        expected = relations.view(a, b)
        check(
            tuple(detail["codes"]) == expected.codes,
            f"{label}: {fact['factId']} khai codes {detail['codes']}, lớp chuẩn trả "
            f"{list(expected.codes)}",
        )

    for fact in formed:
        detail = fact["detail"]
        group = next((g for g in relations.GROUPS if g.group_id == detail["groupId"]), None)
        check(group is not None, f"{label}: {fact['factId']} khai nhóm không có thật")
        if group is None:
            continue
        present = set(detail.get("present") or [])
        check(
            present <= set(group.participants) and len(present) >= 2 or group.kind == relations.KIND_SELF,
            f"{label}: {fact['factId']} khai present {sorted(present)} ngoài nhóm",
        )
        if detail["status"] == relations.FORMATION_COMPLETE and group.kind != relations.KIND_SELF:
            check(
                present == set(group.participants),
                f"{label}: {fact['factId']} khai COMPLETE nhưng chỉ có {sorted(present)}",
            )
        check(
            detail["token"] == group.token(detail["status"]),
            f"{label}: {fact['factId']} token {detail['token']} không khớp nhóm",
        )


def check_rule_layer(chart: dict) -> None:
    """(20) The redesigned rule layer: every rule owes its contract, every combination one state.

    Three separate promises, each of which was broken by the shape this replaced:

    1. A rule declares what it may produce (``output_type``), what it licenses
       (``allowed_conclusions``) and where it stops (``exceptions``) — so an authorised conclusion
       can be told from an elaboration.
    2. A combination has exactly **one** canonical state. "Khoa giải Kỵ" in one section and "two
       independent layers" in the next is the defect; a ``SCHOOL_DEPENDENT`` entry must therefore
       record the school chosen, and must never resolve to a merge.
    3. The synthesis licence is enforced **in code**. Two or more facts joined without a supporting
       rule is refused by :func:`synthesis.synthesis_licence` and caught by
       :func:`synthesis.audit_synthesis`, not merely discouraged by the prompt.
    """
    for rule in synthesis.RULES.values():
        check(
            rule.output_type in synthesis.OUTPUT_TYPES,
            f"{rule.rule_id}: output_type không hợp lệ: {rule.output_type}",
        )
        check(
            rule.combination_status in synthesis.COMBINATION_STATUSES,
            f"{rule.rule_id}: combination_status không hợp lệ: {rule.combination_status}",
        )
        check(bool(rule.allowed_conclusions), f"{rule.rule_id}: không khai allowed_conclusions")
        check(bool(rule.title_vi), f"{rule.rule_id}: không có tiêu đề cho phần phụ lục")
        for code in rule.allowed_conclusions:
            check(
                code in synthesis.CONCLUSIONS,
                f"{rule.rule_id}: kết luận ngoài từ vựng: {code}",
            )
        for code in rule.exceptions:
            check(code in synthesis.EXCEPTIONS, f"{rule.rule_id}: ngoại lệ ngoài từ vựng: {code}")
        for family in rule.input_families:
            check(family in canon.FAMILIES, f"{rule.rule_id}: họ dữ kiện lạ: {family}")
        if rule.combination_status == synthesis.STATUS_SCHOOL_DEPENDENT:
            check(
                bool(rule.school_choice),
                f"{rule.rule_id}: SCHOOL_DEPENDENT nhưng không ghi trường phái đã chọn",
            )
        # No rule id, span id or version may sit in the sentence a reader gets.
        check(
            rule.rule_id not in rule.narrative_vi and synthesis.RULESET_ID not in rule.narrative_vi,
            f"{rule.rule_id}: mã nội bộ lọt vào câu dành cho người đọc",
        )

    # Every combination names a rule that exists, and a contested one never resolves to a merge.
    for key, entry in synthesis.COMBINATIONS.items():
        check(entry["rule_id"] in synthesis.RULES, f"tổ hợp {key}: rule_id không tồn tại")
        state = synthesis.combination_state(key)
        check(state["status"] in synthesis.COMBINATION_STATUSES, f"tổ hợp {key}: trạng thái lạ")
        if state["status"] in (synthesis.STATUS_SCHOOL_DEPENDENT, synthesis.STATUS_SEPARATE_READ):
            check(
                state["decision"] == synthesis.STATUS_SEPARATE_READ,
                f"tổ hợp {key}: tổ hợp gây tranh cãi mà lại được ghép",
            )
    unknown = synthesis.combination_state("KHONG_CO_THAT+KHONG_CO_THAT@SAME_CELL")
    check(
        unknown["status"] == synthesis.STATUS_NO_RULE
        and unknown["rule_id"] == synthesis.NO_SYNTHESIS_RULE,
        "tổ hợp lạ phải trả NO_RULE, không được đoán",
    )

    # The licence: one fact needs none, two facts need a supporting rule.
    single = synthesis.synthesis_licence(["star_position:PHA_QUAN=TUAT"])
    check(single.granted and single.status == synthesis.SINGLE_FACT, "giấy phép: một dữ kiện phải được")
    khoa_ky = synthesis.synthesis_licence(
        ["transformation:HOA_KHOA@THIEN_CO@NATAL=MAO", "transformation:HOA_KY@CU_MON@NATAL=MAO"],
        "HOA_KHOA+HOA_KY@SAME_CELL",
    )
    check(
        not khoa_ky.granted and khoa_ky.status == synthesis.STATUS_SCHOOL_DEPENDENT,
        "giấy phép: Khoa với Kỵ phải bị từ chối ghép và phải khai là SCHOOL_DEPENDENT",
    )
    check(
        khoa_ky.rule_id == "RULE_HUA_KE_HUA_JI_SAME_PALACE_v1",
        "giấy phép: quyết định Khoa–Kỵ phải trỏ về quy tắc có tên của nó",
    )
    flank = synthesis.synthesis_licence(
        ["star_position:KINH_DUONG=TY", "star_position:DA_LA=TUAT"], "KINH_DUONG+DA_LA@FLANK"
    )
    check(flank.granted, "giấy phép: thế giáp Kình Đà có quy tắc mà vẫn bị từ chối")
    nothing = synthesis.synthesis_licence(["a:1=X", "b:2=Y"], "A+B@NOWHERE")
    check(
        not nothing.granted and nothing.status == synthesis.STATUS_NO_RULE,
        "giấy phép: tổ hợp không có quy tắc phải bị từ chối",
    )

    # The audit catches a merged record that claims a licence it was not given…
    forged = {
        "ruleId": "CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN",
        "narrativeSpanId": "span_test",
        "synthesisLicence": {"granted": False, "factIds": ["a:1=X", "b:2=Y"], "reasonVi": "test"},
    }
    check(
        any(v["code"] == synthesis.VIOLATION_UNLICENSED_SYNTHESIS
            for v in synthesis.audit_synthesis([forged])),
        "audit: bản ghi ghép không phép mà không bị bắt",
    )
    # …and passes a real chart, whose records are all built through the licence.
    records = synthesis.chart_records(chart, 3)
    check(not synthesis.audit_synthesis(records), "audit: lá số thật lại có bản ghi ghép không phép")
    for record in records:
        licence = record.get("synthesisLicence") or {}
        check(bool(licence), f"bản ghi {record['narrativeSpanId']} không mang giấy phép tổng hợp")
        check(
            record.get("combinationStatus") in synthesis.COMBINATION_STATUSES
            or record.get("combinationStatus") == synthesis.SINGLE_FACT,
            f"bản ghi {record['narrativeSpanId']} có trạng thái tổ hợp lạ",
        )
        if not licence.get("granted") and len(licence.get("factIds") or []) > 1:
            check(
                bool(record.get("separateReadings")),
                f"bản ghi {record['narrativeSpanId']} bị từ chối ghép nhưng không có câu đọc rời",
            )

    # A geometry rule must never be fired by a palace's star list — the matcher fails closed on a
    # condition it cannot read, which is what keeps one registry safe for two kinds of rule.
    for rule_id in ("RULE_KINH_DA_FLANK_PALACE_v1", "RULE_BRANCH_LIU_HE_v1",
                    "RULE_PALACE_LAYER_RESOLUTION_v1"):
        rule = synthesis.RULES[rule_id]
        check(
            rule.output_type not in synthesis._FACTS_MATCHED_OUTPUTS,  # noqa: SLF001
            f"{rule_id}: quy tắc hình học lại nằm trong nhóm khớp theo cung",
        )
    for layer_name in (synthesis.LAYER_NATAL, synthesis.LAYER_DECADE, synthesis.LAYER_ANNUAL):
        for facts in synthesis.palace_facts(chart, layer_name, 3):
            matched = synthesis.match_rule(facts)
            check(
                matched is None or matched.output_type in synthesis._FACTS_MATCHED_OUTPUTS,  # noqa: SLF001
                f"match_rule trả quy tắc hình học cho cung {facts.active_palace}",
            )

    # The appendix: real rules, real sources, and no engine vocabulary in the reader's own sentence.
    basis = synthesis.reading_basis(chart, 3)
    check(bool(basis["rules"]), "phụ lục: không liệt kê được quy tắc nào")
    check(not basis["audit"], "phụ lục: audit tổng hợp không sạch")
    check(
        basis["rulesetId"] == synthesis.RULESET_ID and basis["pipeline"][0] == "raw_birth_data",
        "phụ lục: không khai đúng bộ quy tắc và dây chuyền xử lý",
    )
    for rule in basis["rules"]:
        check(bool(rule["sourceId"]), f"phụ lục: {rule['ruleId']} không có nguồn")
        check(bool(rule["appliedTo"]), f"phụ lục: {rule['ruleId']} không nói áp dụng cho cái gì")
    check(
        synthesis.BASIS_TITLE_VI not in synthesis.brief_lines(chart, 3)[0],
        "phụ lục: tiêu đề phụ lục lọt vào brief của model",
    )


def check_strength_traceability(chart: dict) -> None:
    """21. No strength word without a rule id — counts and strengths are separate quantities.

    The engine told the reader, on the summary card, that the element column is an inventory ("Cột
    đếm là bảng kiểm kê") and then asserted further down the same reading::

        Tỷ Kiếp vượng (Mộc = 4) đi kèm Tài nhược (Thổ = 2)

    That sentence was produced by ``peers >= wealth * 2``. A count, compared with another count,
    printed in the vocabulary of a strength calculation — with no nguyệt lệnh, no thông căn, no tàng
    can and nothing to trace. The complaint was precise about which failure that is: not necessarily
    a wrong verdict, but a verdict the pipeline never proved.

    So this check asserts the separation itself, in both directions:

    * the two quantities are **named apart** on the chart — ``elementOccurrenceCount`` /
      ``tenGodOccurrenceCount`` against ``dayMasterStrength`` / ``tenGodStrength``;
    * the strength ruleset is versioned, locked, and its 25 seasonal cells match an **independent**
      re-derivation — and a single mutated cell fails, checked by mutating one;
    * its element/tàng-can tables agree with ``tuvi``'s, since they are a deliberate second copy;
    * **every** verdict on a real chart carries ``strengthRuleId``, its gates and its evidence;
    * ``strength.word()`` refuses anything that does not — a bare dict, a count, a hand-made label;
    * no lock may use "vượng"/"nhược" unless it names the rule that licensed it;
    * a count and a verdict genuinely disagree somewhere in the fixtures, so the check would notice
      if the strength layer quietly collapsed back into a count comparison;
    * and the brief prints the derivation, not just the conclusion.
    """
    # (a) the ruleset is versioned, locked and declares what it does not do.
    check(
        strength.RULESET_VERSION == "BAZI_STRENGTH_CANONICAL_v1.0",
        f"bộ quy tắc mạnh yếu phải có version, đang là {strength.RULESET_VERSION!r}",
    )
    check(strength.RULESET_STATUS == "LOCKED", "bộ quy tắc mạnh yếu phải ở trạng thái LOCKED")
    for field in ("rule", "seasonal", "grading", "notCounted", "notImplemented", "verification"):
        check(
            bool(strength.RULESET_SOURCE.get(field)),
            f"metadata bộ quy tắc mạnh yếu thiếu trường {field}",
        )

    # (b) 25 cells, all of them equal to an independent derivation, and a wrong one is caught.
    problems = strength.verify_tables()
    check(not problems, "bảng mùa không tự kiểm được: " + "; ".join(problems[:5]))
    cells = sum(len(row) for row in strength.SEASONAL_TABLE.values())
    check(cells == 25, f"bảng mùa phải có đúng 25 ô, đang có {cells}")
    for month_element in strength.ELEMENTS:
        for element in strength.ELEMENTS:
            expected = strength.derive_seasonal_state(month_element, element)
            got = strength.SEASONAL_TABLE[month_element][element]
            check(got == expected, f"mùa {month_element}/{element}: bảng {got}, quy tắc {expected}")
    # The classical spring row, named so a regression says which cell broke.
    for element, want in (
        ("Mộc", "PROSPEROUS"), ("Hỏa", "SUPPORTED"), ("Thủy", "RESTING"),
        ("Kim", "TRAPPED"), ("Thổ", "DEAD"),
    ):
        got = strength.seasonal_state("Mộc", element)
        check(got == want, f"tháng Mộc: {element} phải là {want}, đang là {got}")

    original = strength.SEASONAL_TABLE["Mộc"]["Hỏa"]
    strength.SEASONAL_TABLE["Mộc"]["Hỏa"] = "DEAD"
    try:
        mutated = strength.verify_tables()
        check(
            any("Mộc/Hỏa" in problem for problem in mutated),
            "sửa sai một ô bảng mùa mà verify_tables() không phát hiện",
        )
    finally:
        strength.SEASONAL_TABLE["Mộc"]["Hỏa"] = original
    check(not strength.verify_tables(), "bảng mùa không được khôi phục sau mutation test")

    # (c) the deliberate second copy of the element tables must agree with tuvi's, or the module is
    #     verifying itself against a chart the engine does not have.
    check(
        list(strength.CAN_ELEMENT) == list(tuvi._CAN_ELEMENT),
        "bảng hành của thiên can trong strength.py đã lệch khỏi tuvi.py",
    )
    check(
        list(strength.CHI_ELEMENT) == list(tuvi._CHI_ELEMENT),
        "bảng hành của địa chi trong strength.py đã lệch khỏi tuvi.py",
    )
    for chi, hidden in strength.TANG_CAN.items():
        check(
            list(hidden) == list(tuvi._TANG_CAN[chi]),
            f"tàng can của chi {chi} trong strength.py đã lệch khỏi tuvi.py",
        )
    check(
        sorted(strength.ELEMENTS) == sorted(tuvi.ELEMENTS),
        "danh sách ngũ hành trong strength.py đã lệch khỏi tuvi.py",
    )

    # (d) the two quantities are separate keys with separate names on every fixture chart.
    seen_disagreement = False
    for dd, mm, yy, hour, gender, view in CASES:
        one = tuvi.build_chart(dd, mm, yy, hour, gender, view).to_dict()
        label = f"{dd}/{mm}/{yy} {hour}h {gender}"
        balance = one["elementBalance"]
        for key in (
            "elementOccurrenceCount", "tenGodOccurrenceCount",
            "dayMasterStrength", "tenGodStrength", "strengthRuleset",
        ):
            check(key in balance, f"{label}: elementBalance thiếu khóa {key}")
        check(
            balance["elementOccurrenceCount"] == balance["counts"],
            f"{label}: element_occurrence_count phải bằng bảng đếm",
        )
        check(
            balance["tenGodOccurrenceCount"] == balance["tenGodCounts"],
            f"{label}: ten_god_occurrence_count phải bằng bảng đếm thập thần",
        )

        verdicts = [balance["dayMasterStrength"]] + list(balance["tenGodStrength"].values())
        for verdict in verdicts:
            check(
                verdict.get("strengthRuleId") in strength.RULE_IDS,
                f"{label}: một phán định mạnh yếu không có strength_rule_id",
            )
            check(
                len(verdict.get("gates") or []) == 3,
                f"{label}: phán định {verdict.get('verdict')} phải kèm đủ 3 cửa",
            )
            for gate in verdict["gates"]:
                check(bool(gate.get("evidence")), f"{label}: cửa {gate.get('id')} không có dẫn chứng")
                check(
                    gate.get("id") in strength.GATE_QUESTION,
                    f"{label}: cửa lạ {gate.get('id')}",
                )
            # The word must still be obtainable, and must equal what the verdict says.
            check(
                strength.word(verdict) == verdict["verdictVi"],
                f"{label}: strength.word() không khớp phán định",
            )
            # And the grading must be exactly the gates, never anything else.
            if verdict["verdict"] != "ABSENT":
                check(
                    verdict["verdict"] == strength.VERDICT_BY_GATES[verdict["gatesPassed"]],
                    f"{label}: phán định không khớp số cửa đạt",
                )

        # (e) the count and the verdict must be capable of disagreeing — the whole point. A chart
        #     where the most-counted ten god is not the strongest one, or the least-counted is not
        #     the weakest, proves the verdict is not the tally in disguise.
        counts = balance["tenGodOccurrenceCount"]
        ranks = {g: v["rank"] for g, v in balance["tenGodStrength"].items()}
        if counts and ranks:
            by_count = sorted(counts, key=lambda g: counts[g], reverse=True)
            by_rank = sorted(ranks, key=lambda g: ranks[g], reverse=True)
            if by_count[0] != by_rank[0]:
                seen_disagreement = True

        # (f) no lock may spend the strength vocabulary without naming its rule.
        for lock in balance.get("locks") or []:
            text = lock["vi"].lower().replace("đế vượng", "")
            if "vượng" in text or "nhược" in text:
                check(
                    lock.get("strengthRuleId") in strength.RULE_IDS
                    and str(lock["strengthRuleId"]) in lock["vi"],
                    f"{label}: khóa {lock['code']} dùng chữ mạnh yếu mà không nêu strength_rule_id",
                )
    check(
        seen_disagreement,
        "trong toàn bộ ca kiểm thử, thập thần nhiều chữ nhất luôn trùng thập thần mạnh nhất — "
        "phán định mạnh yếu có nguy cơ vẫn chỉ là bảng đếm đội lốt",
    )

    # (g) the word cannot be obtained without a verdict. This is the guarantee, so it is fired.
    for bad in (None, {}, {"verdict": "STRONG"}, {"strengthRuleId": "made-up", "verdict": "STRONG"}):
        try:
            strength.word(bad)
        except strength.StrengthRuleError:
            pass
        else:
            check(False, f"strength.word() phải ném StrengthRuleError với {bad!r}")

    # (h) and the brief must print the derivation, not just the conclusion — a verdict computed and
    #     then dropped before rendering is the traceability half of the defect.
    brief = _chart_brief(chart)
    check("TRẠNG THÁI MẠNH YẾU" in brief, "brief thiếu khối trạng thái mạnh yếu")
    check("STRENGTH_RULE_LOCK" in brief, "brief thiếu khóa STRENGTH_RULE_LOCK")
    check(
        strength.RULESET_VERSION in brief,
        "brief không nêu version bộ quy tắc mạnh yếu đang khóa",
    )
    check(
        strength.DAY_MASTER_RULE_ID in brief and strength.TEN_GOD_RULE_ID in brief,
        "brief không in mã quy tắc bên cạnh phán định mạnh yếu",
    )
    check("DAC_LENH" in brief and "THONG_CAN" in brief, "brief không in các cửa của phán định")
    check(
        "element_occurrence_count" in brief and "ten_god_occurrence_count" in brief,
        "brief không gọi tên hai bảng đếm tách khỏi lớp mạnh yếu",
    )
    check(
        "KHÔNG được suy mạnh yếu từ số đếm" in brief,
        "brief không cấm narrative suy mạnh yếu từ số đếm",
    )


def check_render_structure(chart: dict) -> None:
    """23. A block may not conclude without a premise — BUILD_FAIL on four structural shapes.

    A reviewer reading a shipped profile found blocks that assert something without ever having said
    the thing they assert it from. Four concrete shapes, none of them a matter of taste::

        page 4 opens   "cả bốn chỉ ảnh hưởng gián tiếp…"       the sentence defining "cả bốn" is gone
        Bạn bè         "Trục giao tiếp: • nhưng Huynh Đệ gốc…"  a contrast with nothing to contrast
        Gia đình       "Tứ hóa:" → "chưa có quy tắc tổng hợp…"  a heading whose subject never arrives
        Con cái        "Thế chiếu: → <kết luận>"                a conclusion whose premise is missing

    The report was right that this is render validation rather than prompt engineering, and the
    reason is stronger than it needed to be: in three of those four cases the model *did* write the
    premise and a later pass removed it — `strip_violations` dropping the sentence a "nhưng"
    answered, `strip_internal_ids` taking the clause its aside lived in, a repair narrowing a line
    until only the disclaimer was left. No prompt can reach that. A structural check catches it every
    time, which is why the two rules it specified are implemented as written::

        section.premises.length == 0 && section.conclusions.length > 0  => BUILD_FAIL
        sentence startsWith("nhưng"|"đồng thời"|"tuy vậy")
            && no previous clause in same block                         => BUILD_FAIL

    What this asserts, in both directions:

    * each of the four reported shapes fails, under its own code — a regression names the shape;
    * sound prose of the same surface form does **not** fail, which is the half that matters most:
      a false positive here deletes a real paragraph from a real reading;
    * the ambiguity trap is pinned. Vietnamese bare "nên" is the modal *should* far more often than
      *therefore*, so "Lời khuyên: nên giữ nhịp đều" must survive, and does;
    * the runtime repair leaves good text **byte-identical**, is idempotent, and never invents;
    * the two conclusion-only blocks this app ships by design (`Nói gọn`, `Nói bằng hình ảnh`) are
      exempt by name and keep their shape;
    * every i18n string the app ships, and the chart brief the model reads, parse clean — so the
      gate is not going to start eating engine-authored copy;
    * and the whole pipeline is checked end to end through ``llm._clean_output``, because the render
      gate is only worth anything if it runs *after* the passes that cause the fault.
    """
    # (a) the four reported shapes, each under its own code.
    reported = (
        (
            "Bạn bè — liên từ đối lập không có vế trước",
            "Trục giao tiếp: nhưng Huynh Đệ gốc lại nằm ở thế khác.",
            render.VIOLATION_DANGLING_CONNECTIVE,
        ),
        (
            "Bạn bè — cùng lỗi ở dạng gạch đầu dòng",
            "• đồng thời Huynh Đệ gốc lại nằm ở thế khác.",
            render.VIOLATION_DANGLING_CONNECTIVE,
        ),
        (
            "Con cái — kết luận không có tiền đề",
            "Thế chiếu:\n→ nên bạn thường phải tự xoay xở một mình.",
            render.VIOLATION_CONCLUSION_WITHOUT_PREMISE,
        ),
        (
            "Gia đình — tiêu đề không có nội dung",
            "Tứ hóa: hai lớp được đọc độc lập, chưa có quy tắc tổng hợp cho tổ hợp này.",
            render.VIOLATION_LABEL_WITHOUT_BODY,
        ),
        (
            "Trang 4 — quy chiếu về tập hợp chưa từng nêu",
            "Cả bốn chỉ ảnh hưởng gián tiếp tới cung này.",
            render.VIOLATION_DANGLING_ANAPHOR,
        ),
    )
    for label, text, expected in reported:
        codes = {v["code"] for v in render.validate(text)}
        check(expected in codes, f"{label}: phải BUILD_FAIL với {expected}, đang là {sorted(codes)}")
        fixed, repairs = render.repair(text)
        check(bool(repairs), f"{label}: repair không xử lý gì")
        check(
            not render.validate(fixed),
            f"{label}: sau khi sửa vẫn còn lỗi cấu trúc: {render.validate(fixed)}",
        )

    # (b) the same surface forms, sound — none of these may fail, because a false positive here
    #     deletes a real paragraph from a real reading.
    sound = (
        "Thiên Phủ đóng tại Dậu và giữ độ sáng Miếu. Vì vậy giai đoạn này đi lên đều.",
        "Trục giao tiếp: Thiên Cơ ở Mão sáng. Nhưng Huynh Đệ gốc lại nằm ở thế khác.",
        "Bốn hóa của vận này đều rơi ra ngoài. Cả bốn chỉ ảnh hưởng gián tiếp tới cung này.",
        "Tứ hóa: Hóa Khoa vào Thiên Phủ tại Tý. Hóa Kỵ vào Vũ Khúc cùng cung.",
        # The ambiguity trap: bare "nên" is the modal "should", not "therefore".
        "Lời khuyên: nên giữ nhịp đều và không dồn việc.",
        "Nói gọn:\n– Bạn hợp với việc tự quyết.\n– Nên giữ nhịp đều, đừng dồn một lúc.",
        f"{llm.PLAIN_LABEL_VI}:\n– Bạn hợp với việc tự quyết.",
        f"{llm.DAI_VAN_STORY_LABEL_VI}:\n– Một cái cây có gốc chắc trong mùa khô.",
        f"{llm.PLAIN_LABEL_EN}:\n– You do better when you decide for yourself.",
    )
    for text in sound:
        offences = render.validate(text)
        check(not offences, f"đoạn văn hợp lệ bị báo lỗi cấu trúc {offences}: {text!r}")
        fixed, repairs = render.repair(text)
        check(fixed == text and not repairs, f"đoạn văn hợp lệ bị sửa: {text!r} → {fixed!r}")

    # (c) idempotence — a second pass over repaired text must be a no-op.
    once, _ = render.repair(
        "Thiên Phủ tại Dậu.\n\nThế chiếu:\n→ nên bạn tự xoay xở.\n\n"
        f"{llm.PLAIN_LABEL_VI}:\n– Bạn hợp việc tự quyết."
    )
    twice, again = render.repair(once)
    check(twice == once and not again, "repair không idempotent")
    check(llm.PLAIN_LABEL_VI in once, "repair đã xóa mất khối kết luận hợp lệ 'Nói gọn'")
    check("Thiên Phủ tại Dậu." in once, "repair đã xóa mất đoạn văn hợp lệ")

    # (d) the end-to-end path. The gate is only worth anything if it runs after the passes that
    #     cause the fault, so this goes through the real last-mile function with the real scrubber.
    raw = (
        "Thế chiếu: (NO_SYNTHESIS_RULE)\n→ nên bạn thường phải tự xoay xở.\n\n"
        f"{llm.PLAIN_LABEL_VI}:\n– Bạn hợp việc tự quyết."
    )
    scrubbed = synthesis.strip_internal_ids(raw)
    check(
        bool(render.validate(scrubbed)),
        "bộ scrub id không còn tạo ra khối gãy — fixture này đã hết tác dụng, cần cập nhật",
    )
    shipped = llm._clean_output(raw, "vi")
    check(
        not render.validate(shipped),
        f"_clean_output vẫn trả về khối gãy: {render.validate(shipped)}",
    )
    check(llm.PLAIN_LABEL_VI in shipped, "_clean_output đã xóa mất khối 'Nói gọn' hợp lệ")

    # (e) engine-authored copy must parse clean, or the gate would start eating the app's own words.
    source = (
        Path(__file__).resolve().parents[1]
        / "fate_reader" / "static" / "js" / "fate_reader.js"
    ).read_text(encoding="utf-8")
    strings = [
        json.loads(f'"{raw_string}"')
        for raw_string in re.findall(r'"[A-Za-z0-9_.]+"\s*:\s*"((?:[^"\\]|\\.)*)"', source)
    ]
    check(len(strings) > 200, f"chỉ đọc được {len(strings)} chuỗi i18n, nhiều khả năng regex hỏng")
    for text in strings:
        offences = render.validate(text)
        check(
            not offences,
            "copy đã ship bị render gate từ chối "
            f"({', '.join(sorted({o['code'] for o in offences}))}): {text.strip()!r}",
        )
    brief_offences = render.validate(_chart_brief(chart))
    check(
        not brief_offences,
        f"brief của engine bị render gate từ chối: {brief_offences[:2]}",
    )


# ---------------------------------------------------------------------------------------------------
# 26. The zyzy audit — canonical facts, layer scope, group completion, timeline and the release gate.
#
# The 2026 audit of the 6/5/1987 profile filed ten defects (A1–A10). Every one of them turned out to
# be a *consumer* fault sitting on top of a correct canonical layer: the arithmetic was right and the
# thing reading it was not. So these checks are deliberately written against the seams rather than
# against the tables — the branch ids, the pillar-context relation answer, the layer signature, the
# PeriodRef, the appendix split and the release gate — plus the ten mutations of §C4, each of which
# must break at least one of them.
# ---------------------------------------------------------------------------------------------------


def check_branch_identity() -> None:
    """A1/A2 — twelve branches, twelve ids, and Tý never answers for Tỵ."""
    codes = list(relations._BRANCH_CODES)
    check(len(set(codes)) == 12, f"internal id địa chi phải đôi một khác nhau, đang là {codes}")
    check(
        relations.branch_code(0) != relations.branch_code(5),
        "Tý và Tỵ đang dùng chung một internal id — đúng lỗi A2",
    )
    for index in range(12):
        name = relations.branch_vi(index)
        check(
            synthesis.branch_from_text(name) == index,
            f"branch_from_text('{name}') phải trả về {index}, đang là "
            f"{synthesis.branch_from_text(name)}",
        )
    # The tone-stripped form is genuinely ambiguous, so the resolver must refuse rather than pick.
    check(
        synthesis.branch_from_text("Ty") == -1,
        "'Ty' không dấu là nhập nhằng giữa Tý và Tỵ; resolver phải từ chối chứ không được đoán",
    )
    check(
        synthesis._strip_tones("Tý") == synthesis._strip_tones("Tỵ"),
        "giả định của test sai: Tý và Tỵ phải trùng nhau khi bỏ dấu",
    )


def check_relation_registry_contract() -> None:
    """A7 — the registry declares its own shape, and the shape is the classical one."""
    for code, expected in relations.GROUP_COUNTS.items():
        actual = len(relations.groups_for(code))
        check(actual == expected, f"{code} phải có {expected} nhóm, đang có {actual}")
    check(
        len(relations.GROUPS) == relations.GROUP_TOTAL,
        f"registry phải có {relations.GROUP_TOTAL} nhóm, đang có {len(relations.GROUPS)}",
    )
    liu_he = {
        tuple(sorted(group.participants)) for group in relations.groups_for(relations.REL_LIU_HE)
    }
    check(
        (4, 9) in liu_he,
        "lục hợp thiếu cặp Thìn–Dậu — đúng lỗi A7",
    )
    check(len(relations.registry_hash()) == 16, "registry_hash phải là một chuỗi hash ổn định")
    manifest = relations.registry_manifest()
    check(
        len(manifest) == len(relations.GROUPS),
        "registry_manifest phải liệt kê TOÀN BỘ nhóm, không phải nhóm đã khớp",
    )
    # 12 × 12, total and symmetric — and every answer re-derived from GROUPS rather than trusted.
    # Re-derivation is what catches a consumer (or a monkeypatch) answering from its own table: a
    # second implementation can be well-formed and still disagree, and "well-formed" is all a check
    # on the shape of the value can ever prove.
    for a in range(12):
        for b in range(12):
            code = relations.relation(a, b)
            check(
                code in relations.BRANCH_RELATIONS,
                f"quan hệ {a}-{b} trả về mã lạ: {code}",
            )
            check(
                code == relations.relation(b, a),
                f"quan hệ {a}-{b} không đối xứng",
            )
            covering = [
                group.code for group in relations.GROUPS
                if group.covers(a, b) and group.kind != relations.KIND_SELF
            ]
            if a == b:
                expected = relations.REL_SAME_BRANCH
            else:
                expected = next(
                    (c for c in relations.PRECEDENCE if c in covering),
                    relations.REL_NO_RELATION,
                )
            check(
                code == expected,
                f"quan hệ {relations.branch_vi(a)}–{relations.branch_vi(b)} phải là {expected} "
                f"theo bảng chuẩn + PRECEDENCE, đang là {code}",
            )
    # The four pinned regressions of the precedence declaration.
    for a, b, expected in (
        (5, 8, relations.REL_LIU_HE),        # Tỵ – Thân: binding beats breaking
        (3, 10, relations.REL_LIU_HE),       # Mão – Tuất
        (0, 3, relations.REL_TUONG_HINH),    # Tý – Mão, vô lễ
        (3, 6, relations.REL_TUONG_PHA),     # Mão – Ngọ
    ):
        check(
            relations.relation(a, b) == expected,
            f"{relations.branch_vi(a)}–{relations.branch_vi(b)} phải là {expected}, đang là "
            f"{relations.relation(a, b)}",
        )


def check_group_completion() -> None:
    """A4 — completion is decided on distinct members; a repeated chi only raises multiplicity."""
    partial = relations.resolve_group_status("TAM_HOP:MAO_MUI_HOI", [11, 3, 3])
    check(partial is not None, "không tra được nhóm TAM_HOP:MAO_MUI_HOI")
    check(
        partial.completion_status == relations.COMPLETION_PARTIAL,
        f"Hợi + Mão + Mão phải là PARTIAL, đang là {partial.completion_status} — đúng lỗi A4",
    )
    check(list(partial.missing) == [7], f"phải thiếu Mùi, đang thiếu {list(partial.missing)}")
    check(
        partial.multiplicity.get(3) == 2,
        f"Mão phải có multiplicity 2, đang là {partial.multiplicity.get(3)}",
    )
    complete = relations.resolve_group_status("TAM_HOP:MAO_MUI_HOI", [11, 3, 7])
    check(
        complete.completion_status == relations.COMPLETION_COMPLETE,
        "Hợi + Mão + Mùi phải là COMPLETE",
    )
    none = relations.resolve_group_status("TAM_HOP:MAO_MUI_HOI", [0, 5])
    check(none.completion_status == relations.COMPLETION_NONE, "Tý + Tỵ không chạm nhóm Mộc cục")
    check(
        relations.resolve_group_status("TAM_HOP:MAO_MUI_HOI", []) is not None,
        "resolve_group_status phải trả lời được cả trên board rỗng",
    )
    check(
        relations.group_by_id("NO_SUCH_GROUP") is None
        and relations.resolve_group_status("NO_SUCH_GROUP", [0]) is None,
        "group id lạ phải trả None, không được đoán",
    )


def check_pillar_relations(chart: dict) -> None:
    """A3 — every vận chi has a canonical answer against the tứ trụ, and none of them is empty."""
    pillars = canon.pillar_branches(chart)
    check(
        pillars == [3, 5, 3, 5],
        f"tứ trụ của lá số này phải là Mão·Tỵ·Mão·Tỵ, đang là {pillars}",
    )
    # Exactly the table the audit filed under A3.
    expected = {
        7: {3: relations.REL_TAM_HOP},                     # Mùi – Mão
        8: {5: relations.REL_LIU_HE},                      # Thân – Tỵ
        9: {3: relations.REL_LUC_XUNG, 5: relations.REL_TAM_HOP},   # Dậu – Mão / Dậu – Tỵ
        10: {3: relations.REL_LIU_HE},                     # Tuất – Mão
        11: {3: relations.REL_TAM_HOP, 5: relations.REL_LUC_XUNG},  # Hợi – Mão / Hợi – Tỵ
        0: {3: relations.REL_TUONG_HINH},                  # Tý – Mão
        1: {5: relations.REL_TAM_HOP},                     # Sửu – Tỵ
    }
    for branch, wanted in expected.items():
        answer = canon.pillar_relations(chart, branch)
        check(
            not answer["isEmpty"],
            f"{relations.branch_vi(branch)} bị báo là không có quan hệ với tứ trụ — đúng lỗi A3",
        )
        got = {pair["pillarBranch"]: pair["dominant"] for pair in answer["pairs"]}
        for pillar_branch, code in wanted.items():
            check(
                got.get(pillar_branch) == code,
                f"{relations.branch_vi(branch)}–{relations.branch_vi(pillar_branch)} phải là "
                f"{code}, đang là {got.get(pillar_branch)}",
            )
    # A4 in its filed form: Hợi against Mão·Tỵ·Mão·Tỵ is a partial Mộc cục missing Mùi.
    hoi = canon.pillar_relations(chart, 11)
    moc = next(g for g in hoi["groups"] if g["groupId"] == "TAM_HOP:MAO_MUI_HOI")
    check(
        moc["completionStatus"] == relations.COMPLETION_PARTIAL and moc["missingVi"] == ["Mùi"],
        f"Hợi + Mão + Mão phải là PARTIAL thiếu Mùi, đang là {moc['completionStatus']} "
        f"thiếu {moc['missingVi']} — đúng lỗi A4",
    )
    check(
        moc["multiplicity"].get("MAO") == 2,
        "hai Mão phải hiện ra là multiplicity 2, không phải hai thành viên phân biệt",
    )


def check_relation_layers(chart: dict) -> None:
    """A6 — a relation fact carries the boards its participants came from, and mixed is marked."""
    facts = canon.branch_relation_facts(chart)
    for fact in facts:
        check(
            "layerSignature" in fact.detail and "mixedLayer" in fact.detail,
            f"dữ kiện quan hệ {fact.subject} thiếu layer signature",
        )
        # Completion reaches a consumer in exactly one of the two canonical shapes: a pair fact
        # carries ``groupStatus`` (how complete each group it belongs to is), a formation fact
        # carries ``status`` + ``missing`` directly. Demanding both would be a second representation
        # of one thing, which is the defect, not the fix.
        check(
            "groupStatus" in fact.detail
            or (
                fact.detail.get("status") in relations.FORMATION_STATUSES
                and "missing" in fact.detail
            ),
            f"dữ kiện quan hệ {fact.subject} không nói được nhóm của nó đã đủ bộ hay chưa",
        )
    hoa_cuc = [f for f in facts if f.subject == "DAN_NGO_TUAT"]
    check(bool(hoa_cuc), "không tìm thấy dữ kiện Dần–Ngọ–Tuất trên lá số này")
    if hoa_cuc:
        fact = hoa_cuc[0]
        check(
            fact.detail["mixedLayer"] is True,
            "Dần(NATAL) – Ngọ(ANNUAL 2026) – Tuất(NATAL) phải bị đánh dấu mixedLayer — đúng lỗi A6",
        )
        check(
            fact.detail.get("diagnosticOnly") is True,
            "nhóm trộn lớp chỉ được giữ làm geometric diagnostic, không được dùng để tổng hợp",
        )
    check(
        synthesis.MIXED_LAYER_SYNTHESIS == synthesis.POLICY_DENY,
        "chính sách mặc định phải là mixed_layer_synthesis = DENY",
    )
    check(
        not synthesis.layer_signature_allows(["NATAL", "NATAL", "NATAL"], []),
        "rule khai same-layer không được phép khớp trên tập dữ kiện trộn lớp",
    )
    check(
        synthesis.layer_signature_allows(["NATAL"], ["NATAL", "ANNUAL"]),
        "rule khai NATAL phải khớp được khi các bên cùng có lớp NATAL",
    )
    check(
        synthesis.layer_signature_allows(["NATAL", "ANNUAL"], []),
        "một cross-layer rule khai rõ hai lớp thì mới được phép chạy trên dữ kiện trộn lớp",
    )


def check_period_refs(chart: dict) -> None:
    """A9 — one canonical period per đại vận, ten ages and ten years, two systems kept apart."""
    decades = periods.tuvi_decades(chart)
    check(len(decades) == 12, f"phải có 12 đại vận, đang có {len(decades)}")
    for period in decades:
        span = period.end_year_inclusive - period.start_year_inclusive + 1
        check(
            span == periods.TUVI_DECADE_LENGTH,
            f"{period.period_id} phủ {span} năm, phải là {periods.TUVI_DECADE_LENGTH}",
        )
        check(period.age_system == periods.AGE_TUOI_MU, f"{period.period_id} phải dùng tuổi mụ")
    target = periods.decade_for_ages(chart, 23, 32)
    check(target is not None, "không tra được đại vận 23–32 tuổi")
    check(
        (target.start_year_inclusive, target.end_year_inclusive) == (2009, 2018),
        f"23–32 tuổi phải là 2009–2018, đang là {target.start_year_inclusive}–"
        f"{target.end_year_inclusive} — đúng lỗi A9",
    )
    check(
        target.year_for_age(23) == 2009 and target.year_for_age(32) == 2018,
        "year_for_age phải khớp với hai đầu của khoảng",
    )
    # An eleven-year decade may not be constructed at all.
    try:
        periods.PeriodRef(
            system=periods.SYSTEM_TUVI_DECADE,
            age_system=periods.AGE_TUOI_MU,
            birth_year=1987,
            start_age=23,
            end_age=33,
        )
    except periods.PeriodError:
        pass
    else:
        check(False, "PeriodRef phải từ chối một đại vận Tử Vi dài 11 tuổi")
    # And the Bát Tự pillar is a different object on a different clock.
    pillars = (chart.get("baziLuck") or {}).get("pillars") or []
    if pillars:
        luck = periods.bazi_luck(chart, pillars[0])
        check(
            luck.system == periods.SYSTEM_BAZI_LUCK_PILLAR
            and luck.age_system == periods.AGE_DECIMAL,
            "trụ đại vận Bát Tự phải mang hệ và thang tuổi riêng",
        )
        check(
            luck.label_vi != target.label_vi,
            "hai hệ phải có nhãn khác nhau để không bị nhập vào cùng một khoảng năm",
        )
    try:
        periods.PeriodRef(
            system=periods.SYSTEM_TUVI_DECADE,
            age_system=periods.AGE_DECIMAL,
            birth_year=1987,
            start_age=23,
            end_age=32,
        )
    except periods.PeriodError:
        pass
    else:
        check(False, "đại vận Tử Vi không được mang thang tuổi thập phân của Bát Tự")


def check_release_gate() -> None:
    """A10 — AUDITED requires zero SOURCE_PENDING, and nothing may override that."""
    status = synthesis.report_status()
    pending = synthesis.source_pending_modules()
    check(
        status["sourcePendingCount"] == len(pending),
        "số module chưa khóa nguồn phải khớp với danh sách",
    )
    if pending:
        check(
            status["status"] == synthesis.REPORT_STATUS_DRAFT_UNVERIFIED_SOURCE,
            f"còn {len(pending)} module SOURCE_PENDING thì trạng thái phải là "
            f"{synthesis.REPORT_STATUS_DRAFT_UNVERIFIED_SOURCE}, đang là {status['status']} — "
            "đúng lỗi A10",
        )
    else:
        check(
            status["status"] == synthesis.REPORT_STATUS_AUDITED,
            "đã khóa đủ nguồn thì trạng thái phải là AUDITED",
        )
    check(
        relations.SOURCE_ID in set(canon.FACT_SOURCES.values()),
        f"{relations.SOURCE_ID} phải có mặt trong source inventory của lớp dữ kiện "
        f"({sorted(set(canon.FACT_SOURCES.values()))})",
    )


def check_basis_split(chart: dict) -> None:
    """A7/A8 — the appendix keeps rule definitions and actual matches apart, and both are derived."""
    basis = synthesis.reading_basis(chart)
    check("ruleDefinitions" in basis, "appendix thiếu phần định nghĩa quy tắc (full applicability)")
    check("relationMatches" in basis, "appendix thiếu phần đối chiếu thực tế trên lá số")
    check("reportStatus" in basis, "appendix thiếu trạng thái phát hành (AUDITED / DRAFT)")
    definitions = {item["code"]: item for item in basis["ruleDefinitions"]}
    for code, expected in relations.GROUP_COUNTS.items():
        entry = definitions.get(code)
        check(entry is not None, f"phần định nghĩa thiếu hẳn mã {code}")
        if entry is not None:
            check(
                entry["actualCount"] == expected,
                f"{code} phải khai đủ {expected} nhóm trong phần định nghĩa, đang là "
                f"{entry['actualCount']}",
            )
    liu_he = definitions.get(relations.REL_LIU_HE) or {"groups": []}
    pairs = {tuple(group["participantsVi"]) for group in liu_he["groups"]}
    check(
        ("Thìn", "Dậu") in pairs,
        "phần định nghĩa Lục Hợp vẫn thiếu Thìn–Dậu — đúng lỗi A7",
    )
    # Every match must be traceable to a fact id, and none may be a hand-written entry.
    fact_ids = set(canon.canonical_facts(chart)["index"])
    for match in basis["relationMatches"]:
        check(
            match["factId"] in fact_ids,
            f"đối chiếu quan hệ {match['factId']} không truy được về dữ kiện chuẩn — appendix phải "
            "sinh từ execution trace, không viết tay",
        )
    check(
        len(basis["relationMatches"]) < len(relations.GROUPS) * 2,
        "phần đối chiếu đang liệt kê nhiều hơn số khớp thật, nhiều khả năng đã trộn với định nghĩa",
    )


def check_snapshot(chart: dict) -> None:
    """B1/B9 — one immutable snapshot, content-addressed, with the registry hash in its cache key."""
    first = canon.report_snapshot(chart)
    second = canon.report_snapshot(chart)
    check(
        first["snapshotId"] == second["snapshotId"],
        "hai lần tính cùng một lá số phải cho cùng snapshot_id",
    )
    for key in (
        "snapshotId", "inputHash", "rulesetId", "rulesetVersion",
        "relationRegistryVersion", "relationRegistryHash", "sourceRegistryHash",
        "canonicalFacts", "reportStatus",
    ):
        check(key in first, f"snapshot thiếu trường bắt buộc {key}")
    other = canon.report_snapshot(tuvi.build_chart(5, 2, 1992, 5, "nam", 2026).to_dict())
    check(
        other["snapshotId"] != first["snapshotId"],
        "hai lá số khác nhau không được ra cùng một snapshot_id",
    )
    key = canon.snapshot_cache_key(chart)
    check(
        relations.registry_hash() in key and relations.REGISTRY_VERSION in key,
        f"cache key phải chứa relation registry version và hash, đang là {key}",
    )


def check_zyzy_prose(chart: dict) -> None:
    """C3 — the sentences the audit filed are rejected, and the corrected ones pass untouched."""
    filed = [
        ("A1", "Đại vận này có Hóa Khoa Cự Môn – Hóa Kỵ Cự Môn cùng đóng tại Mão.",
         synthesis.VIOLATION_TRANSFORMATION_PAIR),
        ("A2", "Mệnh gốc tại Tỵ nên bạn hay phải xoay xở một mình.",
         synthesis.VIOLATION_ANCHOR_BRANCH),
        ("A2", "Giai đoạn này rời khỏi Mệnh gốc tại Tỵ.",
         synthesis.VIOLATION_ANCHOR_BRANCH),
        ("A3", "Mùi không có quan hệ với Mão, Tỵ trong tứ trụ.",
         synthesis.VIOLATION_FALSE_NO_RELATION),
        ("A3", "Thân không có quan hệ với Mão, Tỵ.",
         synthesis.VIOLATION_FALSE_NO_RELATION),
        ("A3", "Tuất không có quan hệ với tứ trụ.",
         synthesis.VIOLATION_FALSE_NO_RELATION),
        ("A3", "Hợi không có quan hệ với bốn chi gốc.",
         synthesis.VIOLATION_FALSE_NO_RELATION),
        ("A4", "Hợi cùng Mão năm và Mão ngày làm thành thế hội ba chi.",
         synthesis.VIOLATION_GROUP_NOT_COMPLETE),
        ("A5", "Lưu Mệnh năm 2026 tại Ngọ bị L.Kình – L.Đà giáp.",
         synthesis.VIOLATION_GIAP_LAYER),
        ("A9", "Đại vận 23–32 tuổi, khoảng 2010–2020, là quãng bạn lập nghiệp.",
         synthesis.VIOLATION_PERIOD_SPAN),
    ]
    for issue, sentence, expected in filed:
        codes = {v["code"] for v in synthesis.validate_narrative(sentence, chart)}
        check(
            expected in codes,
            f"{issue}: câu đã ship '{sentence}' phải bị chặn bằng {expected}, đang là "
            f"{sorted(codes) or 'không bị chặn gì cả'}",
        )

    corrected = [
        "Hóa Quyền Cự Môn của đại vận và Hóa Kỵ Cự Môn của nguyên cục được đọc độc lập.",
        "Mệnh của bàn đại vận 53–62 tại Tỵ, đóng trên Nô Bộc gốc tại Tỵ.",
        "Hợi và Mão cùng thuộc nhóm Tam Hợp Hợi–Mão–Mùi, nhưng chưa đủ bộ vì thiếu Mùi.",
        "Kình Dương và Đà La nguyên cục giáp Thiên Di gốc tại Ngọ.",
        "Đại vận Tử Vi 23–32 tuổi: 2009–2018.",
        "Bạn thường tự xoay xở khi gặp việc khó, và điều đó khiến bạn vững hơn.",
    ]
    for sentence in corrected:
        violations = synthesis.validate_narrative(sentence, chart)
        check(
            not violations,
            f"câu đã sửa đúng lại bị chặn: '{sentence}' → "
            f"{[v['code'] for v in violations]}",
        )

    # The deterministic renderer is the only thing allowed to join a hóa to a star.
    facts = [
        f for f in canon.transformation_facts(chart)
        if f.detail.get("starCode") == "CU_MON"
    ]
    labels = {canon.transformation_label(f) for f in facts}
    check(
        "Hóa Khoa Cự Môn" not in labels,
        f"renderer sinh ra nhãn sai: {sorted(labels)} — đúng lỗi A1",
    )
    check(
        "Hóa Quyền Cự Môn" in labels and "Hóa Kỵ Cự Môn" in labels,
        f"renderer phải sinh đủ Hóa Quyền và Hóa Kỵ cho Cự Môn, đang là {sorted(labels)}",
    )
    qualified = {canon.transformation_label_with_layer(f) for f in facts}
    check(
        "Hóa Quyền Cự Môn của đại vận" in qualified,
        f"nhãn phải mang được lớp của chu kỳ sinh ra nó, đang là {sorted(qualified)}",
    )


def check_zyzy_mutations(chart: dict) -> None:
    """C4 — ten deliberate mutations, each of which at least one check above must catch.

    A mutation that still passes means the suite is decorative. Each block below breaks exactly one
    invariant, asserts that something fails, and restores the module state before the next one.
    """
    def fails(fn, *args) -> bool:
        before = len(failures)
        fn(*args)
        broke = len(failures) > before
        del failures[before:]
        return broke

    # 1. Hóa Quyền Cự Môn → Hóa Khoa Cự Môn.
    check(
        synthesis.VIOLATION_TRANSFORMATION_PAIR
        in {
            v["code"]
            for v in synthesis.validate_narrative("Hóa Khoa Cự Môn của đại vận.", chart)
        },
        "mutation 1 (Quyền→Khoa cho Cự Môn) không bị bắt",
    )

    # 2. Tý and Tỵ sharing one internal id.
    original_codes = relations._BRANCH_CODES
    try:
        relations._BRANCH_CODES = tuple(
            "TY" if index in (0, 5) else code for index, code in enumerate(original_codes)
        )
        check(fails(check_branch_identity), "mutation 2 (Tý và Tỵ dùng chung id) không bị bắt")
    finally:
        relations._BRANCH_CODES = original_codes

    # 3. Thìn–Dậu removed from lục hợp.
    original_groups = relations.GROUPS
    original_by_code = relations._GROUPS_BY_CODE
    try:
        relations.GROUPS = tuple(
            group for group in original_groups
            if not (group.code == relations.REL_LIU_HE and set(group.participants) == {4, 9})
        )
        relations._GROUPS_BY_CODE = {
            code: tuple(g for g in relations.GROUPS if g.code == code)
            for code in relations.PRECEDENCE
        }
        check(
            fails(check_relation_registry_contract),
            "mutation 3 (xóa Thìn–Dậu khỏi lục hợp) không bị bắt",
        )
    finally:
        relations.GROUPS = original_groups
        relations._GROUPS_BY_CODE = original_by_code

    # 4. Hợi + Mão + Mão counted as a complete trine.
    original_resolve = relations.resolve_group_status
    try:
        def lenient(group_id, context_branches):
            match = original_resolve(group_id, context_branches)
            if match is None:
                return None
            occurrences = [b for b in context_branches if b in set(match.group.participants)]
            if len(occurrences) >= 3:
                return relations.RelationGroupMatch(
                    group=match.group,
                    present_distinct=match.present_distinct,
                    multiplicity=match.multiplicity,
                    missing=(),
                    completion_status=relations.COMPLETION_COMPLETE,
                )
            return match

        relations.resolve_group_status = lenient
        check(fails(check_group_completion), "mutation 4 (đếm trùng Mão thành đủ bộ) không bị bắt")
    finally:
        relations.resolve_group_status = original_resolve

    # 5. The annual Kình–Đà pair allowed to flank Ngọ.
    check(
        synthesis.VIOLATION_GIAP_LAYER
        in {
            v["code"]
            for v in synthesis.validate_narrative(
                "Năm 2026, L.Kình Dương và L.Đà La giáp cung tại Ngọ.", chart
            )
        },
        "mutation 5 (cho cặp lưu giáp Ngọ) không bị bắt",
    )

    # 6. Mixed-layer synthesis allowed.
    original_policy = synthesis.MIXED_LAYER_SYNTHESIS
    try:
        synthesis.MIXED_LAYER_SYNTHESIS = synthesis.POLICY_ALLOW
        check(
            fails(check_relation_layers, chart),
            "mutation 6 (cho phép tổng hợp [NATAL, ANNUAL, NATAL]) không bị bắt",
        )
    finally:
        synthesis.MIXED_LAYER_SYNTHESIS = original_policy

    # 7. A consumer answering from its own relation table.
    original_relation = relations.relation
    try:
        relations.relation = lambda a, b: relations.REL_NO_RELATION
        check(
            fails(check_relation_registry_contract),
            "mutation 7 (consumer dùng bảng quan hệ riêng) không bị bắt",
        )
    finally:
        relations.relation = original_relation

    # 8. A cache key that ignores the registry hash.
    original_key = canon.snapshot_cache_key
    try:
        canon.snapshot_cache_key = lambda chart, period_index=None: "static-key"
        check(fails(check_snapshot, chart), "mutation 8 (cache bỏ qua registry hash) không bị bắt")
    finally:
        canon.snapshot_cache_key = original_key

    # 9. 2009–2018 rewritten as 2010–2020.
    check(
        synthesis.VIOLATION_PERIOD_SPAN
        in {
            v["code"]
            for v in synthesis.validate_narrative("Đại vận 23–32 tuổi là 2010–2020.", chart)
        },
        "mutation 9 (đổi 2009–2018 thành 2010–2020) không bị bắt",
    )

    # 10. An AUDITED build while a module is still SOURCE_PENDING.
    original_status = synthesis.report_status
    try:
        synthesis.report_status = lambda: {
            "status": synthesis.REPORT_STATUS_AUDITED,
            "sourcePendingCount": len(synthesis.source_pending_modules()),
            "sourcePending": synthesis.source_pending_modules(),
        }
        check(
            fails(check_release_gate),
            "mutation 10 (build AUDITED dù còn SOURCE_PENDING) không bị bắt",
        )
    finally:
        synthesis.report_status = original_status


def check_relation_corpus() -> None:
    """C5 — a synthetic corpus, so nothing above can be true only for 6/5/1987.

    Every branch, every code, every completion state, one/two/three occurrences, and both charts in
    which Tý and Tỵ appear together. No fixture here is keyed on a birth date, a name or a filename.
    """
    seen_codes: set[str] = set()
    for a in range(12):
        for b in range(12):
            seen_codes.update(relations.relation_codes(a, b))
            seen_codes.add(relations.relation(a, b))
    for code in relations.PRECEDENCE:
        check(code in seen_codes, f"corpus 12×12 không phủ được mã {code}")
    check(
        relations.REL_SAME_BRANCH in seen_codes,
        "corpus phải phủ cả SAME_BRANCH",
    )

    # Completion in all three states, for every tam hợp group.
    for group in relations.groups_for(relations.REL_TAM_HOP):
        members = list(group.participants)
        none = relations.resolve_group_status(group.group_id, [])
        partial = relations.resolve_group_status(group.group_id, members[:1] * 3)
        complete = relations.resolve_group_status(group.group_id, members)
        check(none.completion_status == relations.COMPLETION_NONE, f"{group.group_id}: NONE sai")
        check(
            partial.completion_status == relations.COMPLETION_PARTIAL,
            f"{group.group_id}: một chi lặp ba lần vẫn phải là PARTIAL",
        )
        check(
            complete.completion_status == relations.COMPLETION_COMPLETE,
            f"{group.group_id}: đủ ba chi phân biệt phải là COMPLETE",
        )

    # Tự hình needs the branch twice, and nothing else does.
    for group in relations.groups_for(relations.REL_TUONG_HINH):
        if group.kind != relations.KIND_SELF:
            continue
        one = relations.resolve_group_status(group.group_id, list(group.participants))
        two = relations.resolve_group_status(group.group_id, list(group.participants) * 2)
        check(
            one.completion_status == relations.COMPLETION_PARTIAL,
            f"{group.group_id}: một lần xuất hiện chưa thành tự hình",
        )
        check(
            two.completion_status == relations.COMPLETION_COMPLETE,
            f"{group.group_id}: hai lần xuất hiện phải thành tự hình",
        )

    # Charts across genders, yang and yin years, and a chart carrying both Tý and Tỵ.
    for dd, mm, yy, hour, gender, view in CASES:
        chart = tuvi.build_chart(dd, mm, yy, hour, gender, view).to_dict()
        label = f"{dd}/{mm}/{yy} {hour}h {gender}"
        for period in periods.tuvi_decades(chart):
            span = period.end_year_inclusive - period.start_year_inclusive + 1
            check(
                span == periods.TUVI_DECADE_LENGTH,
                f"{label}: {period.period_id} phủ {span} năm",
            )
        pillars = canon.pillar_branches(chart)
        check(len(pillars) == 4, f"{label}: phải có đủ bốn trụ, đang có {len(pillars)}")
        for branch in range(12):
            answer = canon.pillar_relations(chart, branch)
            check(
                isinstance(answer["isEmpty"], bool),
                f"{label}: pillar_relations({branch}) phải trả lời dứt khoát",
            )
            if answer["pairs"]:
                check(
                    not answer["isEmpty"],
                    f"{label}: {relations.branch_vi(branch)} có cặp quan hệ mà vẫn báo isEmpty",
                )
        for fact in canon.branch_relation_facts(chart):
            check(
                "mixedLayer" in fact.detail,
                f"{label}: dữ kiện {fact.subject} thiếu layer signature",
            )


#: Reverse parsing that survives, and why. §1 asks for the list explicitly, and a list that lives in
#: a commit message is a list nobody reads — so it is here, next to the check that enforces it.
#:
#: The claim path has none: a technical clause is engine-authored, carried by ``[[CLAIM:id]]`` and
#: substituted by :meth:`claims.ClaimSet.render`, so there is nothing to read back. What remains is
#: **defence in depth over model-authored connective prose**, which no token layer can remove: the
#: model can still type a technical word of its own accord, and only an inspection of the text will
#: notice. The difference is that these no longer *decide* what a claim is — they only report that
#: something outside the claim layer said something it should not.
_REVERSE_PARSING_KEPT = {
    "synthesis.branch_from_text": (
        "kept — refuses the ambiguous Tý/Tỵ pair rather than guessing, and is now only reached by "
        "the prose validator, never by the claim path"
    ),
    "synthesis.validate_narrative": (
        "kept — a backstop over model-authored prose; the claim renderer is what produces technical "
        "clauses, so this can no longer be the only thing standing between a wrong claim and a reader"
    ),
    "claims.unclaimed_technical_terms": (
        "new, and the only prose inspection this layer owns — set membership over protected terms, "
        "not an attempt to understand a sentence"
    ),
}


def check_claim_layer() -> None:
    """(27) The claim token layer: one clause, one claim_id, and a deterministic renderer.

    §1 of the audit. The pipeline must run one way — canonical facts → approved claims → tokens →
    renderer — so a technical clause in the finished document traces back through a single hop
    rather than through a regex's opinion of the sentence it appears in.
    """
    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    claim_set = claims.build(chart)

    check(bool(claim_set.approved), "claims: lá số không sinh ra mệnh đề nào")
    check(
        claim_set.snapshot_id == canon.report_snapshot(chart)["snapshotId"],
        "claims: tập mệnh đề không gắn với snapshot của chính lá số",
    )

    # Every claim is traceable and well formed: an id, a kind, text, and something to trace it to.
    for claim in claim_set.approved.values():
        check(claim.kind in claims.KINDS, f"claims: {claim.claim_id} mang kind lạ {claim.kind}")
        check(bool(claim.text_vi.strip()), f"claims: {claim.claim_id} không có nội dung")
        check(
            bool(claim.fact_ids) or claim.kind == claims.KIND_SYNTHESIS,
            f"claims: {claim.claim_id} không truy được về dữ kiện nào",
        )
        check(
            claim.snapshot_id == claim_set.snapshot_id,
            f"claims: {claim.claim_id} gắn snapshot khác với tập",
        )
        check(
            claim.token == f"[[CLAIM:{claim.claim_id}]]",
            f"claims: {claim.claim_id} sinh token sai dạng",
        )

    # The six things the model may not write must each have at least one claim to write them for it.
    for kind in (claims.KIND_STAR, claims.KIND_TRANSFORMATION, claims.KIND_PALACE,
                 claims.KIND_RELATION, claims.KIND_PERIOD, claims.KIND_FLANK):
        check(
            bool(claim_set.by_kind(kind)),
            f"claims: không có mệnh đề nào thuộc loại {kind} — model sẽ phải tự viết",
        )

    # One clause, one claim_id: a token expands to exactly one approved claim, deterministically.
    sample = sorted(claim_set.approved.values(), key=lambda c: c.claim_id)[:3]
    draft = "Năm 2026, " + ", ".join(c.token for c in sample) + ", nên cần thận trọng."
    first, problems = claim_set.render(draft)
    second, _ = claim_set.render(draft)
    check(not problems, f"claims: bản nháp hợp lệ vẫn bị từ chối: {problems}")
    check(first == second, "claims: renderer không tất định — hai lần render cho hai kết quả")
    for claim in sample:
        check(claim.text_vi in first, f"claims: token {claim.claim_id} không được thay bằng nội dung")
    check("[[CLAIM:" not in first, "claims: renderer để sót token trong bản đã render")

    # An unknown token is reported, not shipped. Leaving it in place would print "[[CLAIM:…]]" to a
    # reader; leaving it silent would let a claim vanish with no record.
    rendered, problems = claim_set.render("Câu này [[CLAIM:c_khong_ton_tai]] có vấn đề.")
    check(
        [p.violation_code for p in problems] == [claims.VIOLATION_UNKNOWN_CLAIM],
        f"claims: token lạ không bị bắt: {problems}",
    )
    check("[[CLAIM:" not in rendered, "claims: token lạ vẫn lọt vào bản đã render")

    # A protected term written by the model itself — outside any token — is caught.
    loose = "Cự Môn Hóa Kỵ tại Mệnh gốc nên năm nay khó khăn."
    found = claims.unclaimed_technical_terms(loose, claim_set, chart)
    check(
        any(item["code"] == claims.VIOLATION_UNTOKENISED_TERM for item in found),
        "claims: cụm kỹ thuật do model tự viết không bị phát hiện",
    )
    # …and the same words *inside* a token are not, because there they are the engine's own.
    hoa = claim_set.by_kind(claims.KIND_TRANSFORMATION)[0]
    check(
        not claims.unclaimed_technical_terms(f"Năm nay {hoa.token} là điểm đáng chú ý.",
                                             claim_set, chart),
        "claims: nội dung trong token bị coi là do model tự viết",
    )

    # The kept reverse-parsing sites are the declared ones, and the claim layer itself has none.
    source = (Path(__file__).resolve().parents[1] / "fate_reader" / "claims.py").read_text(
        encoding="utf-8"
    )
    for banned in ("branch_from_text", "_strip_tones("):
        check(
            banned not in source.split('"""', 2)[-1],
            f"claims: lớp mệnh đề vẫn đọc ngược văn bản qua {banned}",
        )
    check(
        "synthesis.branch_from_text" in _REVERSE_PARSING_KEPT,
        "claims: danh sách reverse parsing được giữ lại chưa khai báo",
    )
    # Each kept site must still exist and still carry a reason — a stale entry is worse than none,
    # because it claims a decision was reviewed when the code it describes has gone.
    engine = Path(__file__).resolve().parents[1] / "fate_reader"
    for site, reason in _REVERSE_PARSING_KEPT.items():
        module, _, symbol = site.partition(".")
        path = engine / f"{module}.py"
        check(path.is_file(), f"claims: site reverse parsing {site} trỏ tới module không có thật")
        if path.is_file():
            check(
                symbol in path.read_text(encoding="utf-8"),
                f"claims: {site} đã biến mất nhưng vẫn nằm trong danh sách giữ lại",
            )
        check(bool(reason.strip()), f"claims: {site} không nêu lý do được giữ lại")


def check_rejected_claims() -> None:
    """(27b) A refused claim is a record, not an absence — and it names its replacement.

    §2. "No bad sentences" and "no sentences" look identical from outside, so every refusal carries
    ``claim_id``, ``violation_code``, ``fact_ids``, ``layer_signature``, ``reason`` and ``section``,
    and the two-way test is possible: the refused wording must be gone **and** the sanctioned
    replacement must be present.
    """
    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    claim_set = claims.build(chart)
    rejected = claim_set.rejected
    check(bool(rejected), "claims: không có mệnh đề nào bị từ chối — cổng chặn có đang chạy không?")

    required = ("claimId", "violationCode", "factIds", "layerSignature", "reason", "section")
    for record in (r.to_dict() for r in rejected):
        for key in required:
            check(key in record, f"claims: bản ghi từ chối thiếu trường {key}")
        check(
            record["violationCode"] in claims.VIOLATION_CODES,
            f"claims: mã vi phạm lạ {record['violationCode']}",
        )
        check(bool(str(record["reason"]).strip()), f"claims: {record['claimId']} không nêu lý do")
        check(
            isinstance(record["layerSignature"], dict),
            f"claims: {record['claimId']} không khai layer_signature",
        )

    # Every family of refusal the engine can produce is actually produced by the fixture, so the
    # artefact is exercised rather than merely possible.
    codes = {r.violation_code for r in rejected}
    for code in (claims.VIOLATION_UNLICENSED_SYNTHESIS, claims.VIOLATION_CROSS_LAYER,
                 claims.VIOLATION_UNVERIFIED_SOURCE):
        check(code in codes, f"claims: fixture không sinh ra bản ghi từ chối loại {code}")

    # The two-way test. A refusal that names a replacement must name one that exists and is
    # approved — otherwise "the bad sentence is gone" is satisfied by deleting the paragraph.
    replaced = [r for r in rejected if r.replaced_by]
    check(bool(replaced), "claims: không refusal nào nêu mệnh đề thay thế")
    for record in replaced:
        replacement = claim_set.get(record.replaced_by)
        check(
            replacement is not None,
            f"claims: {record.claim_id} trỏ tới mệnh đề thay thế {record.replaced_by} không tồn tại",
        )
        if replacement is not None:
            check(
                bool(replacement.text_vi.strip()),
                f"claims: mệnh đề thay thế {replacement.claim_id} rỗng — xóa nội dung không phải là sửa",
            )
            rendered, _ = claim_set.render(replacement.token)
            check(
                rendered.strip() == replacement.text_vi.strip(),
                f"claims: mệnh đề thay thế {replacement.claim_id} không render đúng nội dung",
            )

    # A refused claim must not also be approved: the two lists are exclusive by construction.
    approved_ids = set(claim_set.approved)
    for record in rejected:
        check(
            record.claim_id not in approved_ids,
            f"claims: {record.claim_id} vừa bị từ chối vừa được duyệt",
        )


def check_snapshot_consumers() -> None:
    """(27c) Every consumer of one chart reads the same snapshot — checked, not assumed.

    §4, and the reason it is worth a check of its own: before this, nothing published the snapshot
    at all. It was computed and read by no consumer, so "they all use the same body" could only be
    tested as "they all return 200", which is exactly what the audit says is not enough.
    """
    try:
        import app as flask_app  # noqa: PLC0415 — importing the app is the point of this check.
    except TypeError as exc:
        # The deployment target is Python 3.14. On an older interpreter an unrelated blueprint's
        # PEP 604 annotations fail at import, which would turn this into a failure about the wrong
        # thing. Say so loudly rather than skipping quietly — an unexercised gate that prints
        # nothing is indistinguishable from a passing one.
        if sys.version_info < (3, 10):
            print(
                f"  [skipped] check_snapshot_consumers: app import needs Python ≥3.10 "
                f"(running {sys.version_info.major}.{sys.version_info.minor}): {exc}"
            )
            return
        raise

    client = flask_app.app.test_client()
    payload = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

    response = client.post("/fate_reader/api/chart", json=payload)
    check(response.status_code == 200, f"snapshot: /api/chart trả {response.status_code}")
    body = response.get_json() or {}
    chart = body.get("chart") or {}
    api_stamp = chart.get("provenance")
    check(isinstance(api_stamp, dict), "snapshot: /api/chart không công bố provenance")
    if not isinstance(api_stamp, dict):
        return

    expected = canon.provenance(tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict())
    consumers = {"/api/chart": api_stamp, "canon.provenance": expected}

    basis = synthesis.reading_basis(chart)
    consumers["appendix (reading_basis)"] = basis.get("provenance") or {}

    from tools import fate_reader_audit_artifacts as artifacts  # noqa: PLC0415

    consumers["audit artifacts"] = artifacts.build()["execution_trace"]["provenance"]

    for name, stamp in consumers.items():
        check(isinstance(stamp, dict) and bool(stamp), f"snapshot: {name} không công bố provenance")
        for key in canon.PROVENANCE_KEYS:
            check(key in (stamp or {}), f"snapshot: {name} thiếu {key}")
            if key in (stamp or {}) and key in expected:
                check(
                    stamp[key] == expected[key],
                    f"snapshot: {name} khai {key}={stamp[key]!r}, snapshot chuẩn là "
                    f"{expected[key]!r}",
                )

    # The PDF is a consumer too: its appendix must carry the same snapshot id in its rendered text.
    section = None
    try:
        section = flask_app.app.view_functions and None
    except Exception:  # pragma: no cover
        section = None
    from fate_reader import api as fr_api  # noqa: PLC0415

    doc = {"chartData": chart, "sections": []}
    rendered = fr_api._basis_section(doc, "vi")  # noqa: SLF001 — the appendix is the contract.
    check(rendered is not None, "snapshot: PDF appendix không dựng được")
    if rendered is not None:
        blob = "\n".join(rendered["lines"])
        check(
            expected["snapshotId"] in blob,
            "snapshot: phụ lục PDF không in snapshot id — bản in và bản web không đối chiếu được",
        )
        check(
            expected["relationRegistryHash"] in blob,
            "snapshot: phụ lục PDF không in registry hash",
        )


def check_frozen_oracles() -> None:
    """(27d) Independent oracles: the expectation is hand-written, never read from the registry.

    §5. A test that builds its expectation from ``relations.GROUPS`` proves that ``relations.GROUPS``
    equals itself. Every table in ``tools/fate_reader_oracles.py`` was typed from the doctrine, so a
    wrong edit to the engine fails there rather than quietly redefining "correct". Comparisons are
    exact **sets**, because a count still matches when two rows are swapped.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fate_reader_oracles as oracle  # noqa: PLC0415

    # …and the oracle really is independent: it must not import the engine at all.
    source = (Path(__file__).resolve().parent / "fate_reader_oracles.py").read_text(
        encoding="utf-8"
    )
    check(
        "from fate_reader" not in source and "import fate_reader" not in source,
        "oracle: bảng đối chiếu lại import chính engine mà nó kiểm — không còn độc lập",
    )

    # 1. The twelve branches, exactly.
    for index, name, code in oracle.BRANCHES:
        check(relations.branch_vi(index) == name,
              f"oracle: chi {index} phải là {name}, engine trả {relations.branch_vi(index)}")
        check(relations.branch_code(index) == code,
              f"oracle: mã chi {index} phải là {code}, engine trả {relations.branch_code(index)}")
    check(len(oracle.BRANCHES) == 12, "oracle: bảng địa chi không đủ 12 dòng")

    # 2. All 35 relation groups, as an exact set.
    engine_groups = {group.group_id for group in relations.GROUPS}
    check(
        engine_groups == set(oracle.RELATION_GROUPS),
        f"oracle: nhóm quan hệ lệch — thiếu {sorted(set(oracle.RELATION_GROUPS) - engine_groups)}, "
        f"thừa {sorted(engine_groups - set(oracle.RELATION_GROUPS))}",
    )
    directed = {g.group_id: tuple(g.directed_edges) for g in relations.GROUPS if g.directed}
    check(
        directed == {k: tuple(v) for k, v in oracle.DIRECTED_GROUPS.items()},
        "oracle: tập nhóm có hướng lệch với bảng đóng băng",
    )

    # 3. The tứ hóa table, all ten stems — and its school, because three cells are contested and a
    # table that does not name its school will "fail" a correct engine.
    check(
        tuvi.TU_HOA_TABLE_ID == oracle.TU_HOA_SCHOOL,
        f"oracle: bảng tứ hóa engine khai {tuvi.TU_HOA_TABLE_ID}, bảng đóng băng theo "
        f"{oracle.TU_HOA_SCHOOL}",
    )
    check(
        tuvi.TU_HOA_ALT_TABLE_ID == oracle.TU_HOA_ALT_SCHOOL,
        f"oracle: trường phái thay thế engine khai {tuvi.TU_HOA_ALT_TABLE_ID}, bảng đóng băng theo "
        f"{oracle.TU_HOA_ALT_SCHOOL}",
    )
    engine_table = tuvi._TU_HOA  # noqa: SLF001 — the table is the contract.
    stems = list(oracle.TU_HOA)
    check(len(stems) == 10, "oracle: bảng tứ hóa không đủ 10 can")
    for index, stem in enumerate(stems):
        check(
            tuple(engine_table[index]) == oracle.TU_HOA[stem],
            f"oracle: tứ hóa can {stem} phải là {oracle.TU_HOA[stem]}, engine trả "
            f"{tuple(engine_table[index])}",
        )
    engine_alt = tuvi._TU_HOA_ALT  # noqa: SLF001
    alt_by_stem = {stems[index]: tuple(row) for index, row in engine_alt.items()}
    check(
        alt_by_stem == {k: tuple(v) for k, v in oracle.TU_HOA_ALT.items()},
        f"oracle: các ô tứ hóa tranh chấp lệch bảng đóng băng: engine {alt_by_stem}",
    )

    # 4. Palace rotation — nghịch from Mệnh, in every one of the twelve possible Mệnh positions.
    for menh in range(12):
        got = tuple(tuvi.layer_palace_name((menh - i) % 12, menh) for i in range(12))
        check(
            got == oracle.PALACE_ROTATION,
            f"oracle: vòng cung với Mệnh tại chi {menh} lệch bảng đóng băng: {got}",
        )

    # 5. Period boundaries of the audit's own fixture.
    chart = tuvi.build_chart(*oracle.PERIOD_FIXTURE).to_dict()
    check(
        chart["cuc"] == oracle.PERIOD_CUC,
        f"oracle: cục của lá số mẫu phải là {oracle.PERIOD_CUC}, engine trả {chart['cuc']}",
    )
    spans = tuple((period["startAge"], period["endAge"]) for period in chart["daiVan"])
    check(
        spans == oracle.PERIOD_BOUNDARIES,
        f"oracle: mốc đại vận lệch bảng đóng băng: {spans}",
    )


def check_source_locking_s1() -> None:
    """Source Locking S1 — §14 A–H. Provenance may move; a calculation may not.

    The order matters. D (no calculation drift) runs on a chart built the same way the frozen corpus
    builds it, because every other assertion here is only interesting if the numbers underneath them
    did not change: an audit that quietly re-placed a star while improving its citation would be
    worse than no audit.
    """
    # -- A. A VERIFIED source record must actually carry the §6 fields ---------------------------
    for source_id, record in sources.SOURCES.items():
        if record.review_status == sources.REVIEW_VERIFIED:
            check(not record.missing_for_verified(),
                  f"s1: {source_id} tự nhận VERIFIED nhưng còn thiếu "
                  f"{record.missing_for_verified()}")
        check(bool(record.proposition.strip()),
              f"s1: {source_id} không khóa mệnh đề nào")
        check(bool(record.content_hash),
              f"s1: {source_id} không có content hash")
    # …and the constructor must refuse a fabricated one, or the rule above is only a convention.
    try:
        sources.SourceRecord(source_id="S1_FAKE", scope=sources.SCOPE_PLACEMENT,
                             proposition="bịa", review_status=sources.REVIEW_VERIFIED)
        check(False, "s1: dựng được SourceRecord VERIFIED không có ấn bản/trang — chốt chặn hỏng")
    except sources.SourceError:
        pass

    # -- B. A placement source may not authorise an interpretation claim -------------------------
    for source_id, record in sources.SOURCES.items():
        if record.scope != sources.SCOPE_PLACEMENT:
            continue
        check(not sources.may_license(source_id, sources.SCOPE_INTERPRETATION),
              f"s1: nguồn vị trí {source_id} lại cấp phép cho mệnh đề ý nghĩa")
        check(not sources.may_license(source_id, sources.SCOPE_QUALIFICATION),
              f"s1: nguồn vị trí {source_id} lại cấp phép cho mệnh đề định phẩm")
        check(sources.may_license(source_id, sources.SCOPE_PLACEMENT),
              f"s1: nguồn vị trí {source_id} không cấp phép nổi cho chính mệnh đề vị trí")
    for legacy in sources.LEGACY_MAP:
        for scope in sources.SCOPES:
            check(not sources.may_license(legacy, scope),
                  f"s1: id gộp {legacy} vẫn viện dẫn trực tiếp được cho {scope}")

    # -- C. Every placement claim resolves to a scoped source id ---------------------------------
    #
    # And every star the engine can place is in the inventory: an inventory that silently absorbs an
    # unknown star keeps reporting the same family count while the engine grows a new rule.
    for case in CASES:
        chart = tuvi.build_chart(*case).to_dict()
        label = f"{case[0]}/{case[1]}/{case[2]} {case[3]}h {case[4]}"
        for palace in chart["palaces"]:
            for star in palace["stars"]:
                family = sources.family_for_star(star["name"], star.get("kind", ""))
                check(family is not None,
                      f"s1[{label}]: sao {star['name']!r} (kind {star.get('kind')!r}) không thuộc "
                      "họ quy tắc nào trong inventory")
        claim_set = claims.build(chart)
        for claim in claim_set.approved.values():
            if claim.kind == claims.KIND_PRODUCT_INTERPRETATION:
                # A product interpretation rests on a named ACTIVE policy rule, not on an edition,
                # so demanding a source id of it would demand a *false* citation. The equivalent
                # obligation is checked instead, and it is the stronger of the two: the rule must be
                # in the registry and must pass the same gate every non-fact claim passes.
                ok, reason = claims.interpretation_publishable(claim)
                check(bool(claim.rule_id) and ok,
                      f"s1[{label}]: claim {claim.claim_id} (PRODUCT_INTERPRETATION) "
                      f"không hợp lệ: {reason or 'thiếu rule_id'}")
                continue
            check(bool(claim.source_ids),
                  f"s1[{label}]: claim {claim.claim_id} ({claim.kind}) không có sourceIds")
        for record in canon.fact_objects(chart):
            fact = record.to_dict()
            detail = fact.get("detail") or {}
            if fact["family"] == canon.FAMILY_STAR_POSITION:
                scoped = sources.source_for_star(str(detail.get("star") or ""))
                check(scoped in sources.SOURCES,
                      f"s1[{label}]: {detail.get('star')} vẫn truy về id gộp {scoped}")
            elif fact["family"] == canon.FAMILY_VOID_POSITION:
                scoped = sources.source_for_void(str(detail.get("void") or ""))
                check(scoped in sources.SOURCES and
                      sources.SOURCES[scoped].scope == sources.SCOPE_PLACEMENT,
                      f"s1[{label}]: {detail.get('void')} không truy về bản ghi VỊ TRÍ")

    # -- D. No calculation drift ------------------------------------------------------------------
    #
    # A frozen oracle, transcribed by hand from the placements as they stood at the S1 freeze, and
    # deliberately **not** read back out of the tables it is checking: the first draft of this test
    # compared the built chart against ``tuvi._TRIET``, which is the very table a drifting edit would
    # change, so it agreed with itself no matter what moved. One representative star per rule family
    # is enough — a placement bug that leaves every one of these alone is not a placement bug.
    drift_chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    placed: dict[str, list[int]] = {}
    for palace in drift_chart["palaces"]:
        for star in palace["stars"]:
            placed.setdefault(star["name"], []).append(palace["branch"])
    frozen_positions = {
        "Tử Vi": [4], "Thiên Phủ": [0], "Thiên Cơ": [3], "Thái Dương": [1], "Vũ Khúc": [0],
        "Thiên Đồng": [11], "Liêm Trinh": [8], "Thái Âm": [1], "Tham Lang": [2], "Cự Môn": [3],
        "Thiên Tướng": [4], "Thiên Lương": [5], "Thất Sát": [6], "Phá Quân": [10],
        "Lộc Tồn": [6], "Kình Dương": [7], "Đà La": [5], "Văn Xương": [5], "Văn Khúc": [9],
        "Tả Phụ": [7], "Hữu Bật": [7], "Thiên Khôi": [11], "Thiên Việt": [9], "Địa Không": [6],
        "Địa Kiếp": [4], "Hỏa Tinh": [2], "Linh Tinh": [5], "Thiên Mã": [5], "Đẩu Quân": [5],
        "Thiên La": [4], "Địa Võng": [10], "Trường Sinh": [11], "Thái Tuế": [3], "Bác Sĩ": [6],
        "Tuần": [10, 11], "Triệt": [2, 3],
    }
    for star, branches in frozen_positions.items():
        check(sorted(placed.get(star, [])) == branches,
              f"s1: {star} chuyển từ địa chi {branches} sang {sorted(placed.get(star, []))} — "
              "một vòng audit NGUỒN không được đổi phép tính (§1, §14.D)")
    # The two void placements are also checked against the *independent* classical tables, so the
    # frozen oracle above and the outside world have to agree with each other as well.
    check(sorted(sources.CLASSICAL_TUAN_BY_GIAP_BRANCH[0]) == frozen_positions["Tuần"],
          "s1: oracle Tuần của lá số Đinh Mão không khớp bảng tuần giáp độc lập")
    check(sorted(sources.CLASSICAL_TRIET_BY_STEM[3]) == frozen_positions["Triệt"],
          "s1: oracle Triệt của lá số Đinh Mão không khớp bảng Triệt độc lập")

    # -- E. Source conflicts never rewrite the engine ---------------------------------------------
    conflicts = [fid for fid, fam in sources.FAMILIES.items()
                 if fam.review_status == sources.REVIEW_CONFLICT]
    check(sorted(conflicts) == sources.go_no_go()["source_conflicts"],
          "s1: danh sách SOURCE_CONFLICT không khớp giữa registry và go/no-go")
    check(not sources.go_no_go()["calculation_changes"],
          "s1: S1 khai có thay đổi phép tính — S1 không được sửa engine (§1)")

    # -- F. Partial support never verifies a whole family -----------------------------------------
    for family_id, family in sources.FAMILIES.items():
        record = family.source
        if record.review_status in (sources.REVIEW_VERIFIED, sources.REVIEW_PARTIALLY_VERIFIED):
            continue
        check(record.review_status in (sources.REVIEW_SOURCE_PENDING,
                                       sources.REVIEW_NEEDS_REVIEW, sources.REVIEW_CONFLICT),
              f"s1: {family_id} có trạng thái nguồn lạ {record.review_status!r}")
    # The two differential checks are the whole evidence for the two PARTIALLY_VERIFIED void
    # families, so they are executed rather than trusted.
    diff = sources.differential_checks()
    check(diff["tuan"]["allMatch"],
          f"s1: đối chiếu Tuần không còn khớp ({diff['tuan']['matched']}/"
          f"{diff['tuan']['checked']}) — bằng chứng cho FR_TUAN_PLACEMENT_v1.0 đã mất")
    check(diff["triet"]["allMatch"],
          f"s1: đối chiếu Triệt không còn khớp ({diff['triet']['matched']}/"
          f"{diff['triet']['checked']}) — bằng chứng cho FR_TRIET_PLACEMENT_v1.0 đã mất")
    for family_id in ("FAM_TUAN_PLACEMENT", "FAM_TRIET_PLACEMENT"):
        check(sources.FAMILIES[family_id].review_status == sources.REVIEW_PARTIALLY_VERIFIED,
              f"s1: {family_id} phải là PARTIALLY_VERIFIED — có đối chiếu, chưa có trang")

    # -- G. Unsourced interpretation keeps the report honest --------------------------------------
    interpretation = sources.SOURCES["FR_TUAN_TRIET_INTERPRETATION_v1.0"]
    check(interpretation.scope == sources.SCOPE_INTERPRETATION,
          "s1: bản ghi ý nghĩa Tuần/Triệt phải mang phạm vi INTERPRETATION")
    check(interpretation.review_status == sources.REVIEW_SOURCE_PENDING,
          "s1: S1 không được khóa nguồn Ý NGHĨA Tuần/Triệt (§5)")
    gate_chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    gate = claims.build(gate_chart).release_gate()
    check(gate["status"] == sources.GATE_DRAFT_UNVERIFIED_SOURCE,
          "s1: cổng phát hành theo claim đã dùng phải giữ DRAFT_UNVERIFIED_SOURCE khi chưa có "
          "nguồn nào VERIFIED")
    check(gate["verifiedCount"] == 0,
          f"s1: cổng báo có {gate['verifiedCount']} nguồn VERIFIED — S1 không khóa được nguồn nào")
    check(synthesis.report_status()["status"] == synthesis.REPORT_STATUS_DRAFT_UNVERIFIED_SOURCE,
          "s1: trạng thái phát hành toàn repo không được đổi bởi một vòng provenance")

    # -- H. Clean room: the same input gives the same facts ----------------------------------------
    first, second = (tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict() for _ in range(2))
    check(canon.report_snapshot(first)["snapshotId"] == canon.report_snapshot(second)["snapshotId"],
          "s1: cùng một input cho hai snapshotId khác nhau")
    check(claims.build(first).used_source_ids() == claims.build(second).used_source_ids(),
          "s1: cùng một input cho hai tập nguồn khác nhau")

    # -- The inventory is complete and internally consistent ---------------------------------------
    for family_id, family in sources.FAMILIES.items():
        check(family.source_id in sources.SOURCES,
              f"s1: {family_id} trỏ tới nguồn không tồn tại {family.source_id}")
        check(family.source.scope == sources.SCOPE_PLACEMENT,
              f"s1: {family_id} là họ VỊ TRÍ nhưng nguồn của nó mang phạm vi {family.source.scope}")
        for function in family.functions:
            check(hasattr(tuvi, function) or function in ("build_chart",),
                  f"s1: {family_id} khai hàm {function} không có trong tuvi.py")
        for table in family.tables:
            check(hasattr(tuvi, table),
                  f"s1: {family_id} khai bảng {table} không có trong tuvi.py")
    for legacy, scoped_ids in sources.LEGACY_MAP.items():
        check(bool(scoped_ids), f"s1: id gộp {legacy} không ánh xạ tới id nào — mất provenance")
        for scoped in scoped_ids:
            check(scoped in sources.SOURCES, f"s1: {legacy} → {scoped} không tồn tại")
    check(len(sources.manifest()["registryHash"]) == 16, "s1: registry không có hash")


def check_release_gate_policy() -> None:
    """(27e) The gate stays shut until every source is edition-and-page locked.

    §6. Two invariants, both of which are policy rather than arithmetic and so can be changed by
    accident: the report may not call itself audited while a source is open, and mixed-layer
    synthesis stays ``DENY``.
    """
    status = synthesis.report_status()
    pending = status.get("sourcePending") or []
    if pending:
        check(
            status["status"] == synthesis.REPORT_STATUS_DRAFT_UNVERIFIED_SOURCE,
            f"gate: còn {len(pending)} nguồn chưa khóa nhưng trạng thái là {status['status']}",
        )
    check(
        status.get("mixedLayerSynthesis") == "DENY",
        f"gate: mixedLayerSynthesis phải là DENY, đang là {status.get('mixedLayerSynthesis')}",
    )
    # Every pending source must say what it is missing, or "pending" is not actionable.
    for item in pending:
        for key in ("key", "id", "name", "note"):
            check(bool(item.get(key)), f"gate: nguồn chưa khóa thiếu trường {key}: {item}")

    # No rule may be licensed across two layers while the policy is DENY — the gate is on the data,
    # not only on the status string.
    # No cross-layer pair may be licensed while the policy is DENY. This is the invariant on the
    # *data* rather than on the status string: a rule could be added tomorrow that merges a natal
    # hóa with a decade one, and the policy string would still read DENY.
    for fixture in ((6, 5, 1987, 10, "nữ", 2026), (12, 4, 1983, 9, "nam", 2026)):
        chart = tuvi.build_chart(*fixture).to_dict()
        layer = synthesis.synthesize_chart(chart)
        for pair in layer.get("crossLayer") or ():
            check(
                pair.get("ruleId") == synthesis.NO_SYNTHESIS_RULE,
                f"gate: cặp chéo lớp {pair.get('star')} được cấp phép bởi {pair.get('ruleId')} "
                f"trong khi mixedLayerSynthesis=DENY",
            )
            check(
                "cross_layer_cancellation" in (pair.get("forbiddenClaims") or ()),
                f"gate: cặp chéo lớp {pair.get('star')} không cấm kết luận triệt tiêu chéo lớp",
            )

    # …and no named rule may license a merge across layers.
    for rule in synthesis.RULES.values():
        if rule.combination_status != synthesis.STATUS_SUPPORTED_SYNTHESIS:
            continue
        check(
            "cross_layer_cancellation" not in rule.allowed_conclusions,
            f"gate: {rule.rule_id} cho phép kết luận triệt tiêu chéo lớp",
        )

    # And the claim layer publishes the block, so an auditor sees which claims hold the gate shut.
    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    blockers = [r for r in claims.build(chart).rejected
                if r.violation_code == claims.VIOLATION_UNVERIFIED_SOURCE]
    check(
        len(blockers) == len(pending),
        f"gate: {len(pending)} nguồn chưa khóa nhưng chỉ {len(blockers)} bản ghi chặn phát hành",
    )


def check_claim_pipeline_closed() -> None:
    """(28) The chain is closed: PDF technical facts ⊆ approved claims ⊆ canonical facts.

    Five defects were filed against this pipeline and every one of them was a *seam*, not a wrong
    sentence — a place where something true could reach the reader without anything behind it:

    1. the snapshot covered one decade while the document rendered twelve, so 32 of 48 tứ hóa
       appeared in the PDF with no canonical fact and therefore no approved claim;
    2. the PDF renderer cut a paragraph mid-word to enforce a character bound;
    3. claim ids were hashed from too little payload, so seven distinct refusals collided;
    4. cross-layer refusals cited fact ids composed in the claim layer that resolved to nothing;
    5. claims carried empty ``sourceIds`` although the snapshot's registry knew every family's source.
    """
    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    snapshot = canon.report_snapshot(chart)
    index = snapshot["canonicalFacts"]["index"]
    claim_set = claims.build(chart)

    # (1) the snapshot is a snapshot of the *report*: every rendered period's facts are in it.
    check(snapshot["scope"] == "REPORT", f"chain: snapshot scope là {snapshot['scope']}, phải là REPORT")
    licensed = claims.approved_transformations(claim_set)
    rendered = {(hoa["label"], hoa["star"])
                for period in (chart.get("daiVan") or [])
                for hoa in (period.get("tuHoa") or [])}
    rendered |= {(hoa["label"], hoa["star"])
                 for hoa in ((chart.get("luuNien") or {}).get("tuHoa") or [])}
    rendered |= {(hoa["label"], hoa["star"]) for hoa in (chart.get("tuHoa") or [])}
    missing = sorted(rendered - licensed)
    check(
        not missing,
        f"chain: {len(missing)} tứ hóa được render nhưng không có approved claim: {missing[:4]}",
    )

    # …and the containment in the other direction: no claim rests on a fact the snapshot lacks.
    problems = claims.audit_chain(claim_set, index)
    check(not problems, f"chain: {len(problems)} claim trỏ ra ngoài canonical snapshot: {problems[:2]}")

    # A document that states a licensed pair passes; one that invents a pair is a BUILD FAIL.
    good = {"sections": [{"title": "Đại vận", "lines": [
        "Giai đoạn này có " + ", ".join(f"{h} {s}" for h, s in sorted(licensed)[:4]) + "."]}]}
    check(not claims.audit_document(good, claim_set),
          "chain: tài liệu chỉ nêu các mệnh đề đã duyệt mà vẫn bị báo lỗi")
    invented = {"sections": [{"title": "x", "lines": ["Năm nay Hóa Kỵ Tử Vi rất nặng."]}]}
    found = claims.audit_document(invented, claim_set)
    check(
        [f["code"] for f in found] == [claims.VIOLATION_UNCLAIMED_FACT],
        f"chain: mệnh đề kỹ thuật bịa ra không bị bắt: {found}",
    )

    # (3) ids are unique in both lists, and a differing payload under one id is a hard failure.
    for label, records in (("approved", list(claim_set.approved.values())),
                           ("rejected", claim_set.rejected)):
        ids = [r.claim_id for r in records]
        duplicates = {i for i in ids if ids.count(i) > 1}
        check(not duplicates, f"chain: {label}_claims có claimId trùng: {sorted(duplicates)[:4]}")
    sample = sorted(claim_set.approved.values(), key=lambda c: c.claim_id)[0]
    twin = claims.ApprovedClaim(claim_id=sample.claim_id, kind=sample.kind,
                                text_vi=sample.text_vi + " (khác)", fact_ids=sample.fact_ids,
                                snapshot_id=sample.snapshot_id)
    try:
        claims._dedupe([sample, twin])  # noqa: SLF001 — the gate is the contract.
        check(False, "chain: hai payload khác nhau dùng chung claimId mà không HARD FAIL")
    except claims.ClaimIdCollision:
        pass
    # …while the *same* payload twice is one claim, not two.
    check(
        len(claims._dedupe([sample, sample])) == 1,  # noqa: SLF001
        "chain: cùng một claim xuất hiện hai lần lại không được gộp",
    )

    # (5) provenance reaches every technical claim that has a fact with a source. A product
    # interpretation is excluded by *kind*, not by an empty-source special case: it is not a
    # technical claim, it cites a policy rule rather than an edition, and a blanket rule here would
    # force every product rule to name a source it does not have.
    sourceless = [c for c in claim_set.approved.values()
                  if not c.source_ids
                  and c.kind != claims.KIND_PRODUCT_INTERPRETATION
                  and any(not f.startswith("period:") for f in c.fact_ids)]
    check(
        not sourceless,
        f"chain: {len(sourceless)} claim kỹ thuật có sourceIds rỗng dù fact có nguồn: "
        f"{[c.claim_id for c in sourceless[:3]]}",
    )
    for claim in claim_set.approved.values():
        for source in claim.source_ids:
            check(bool(source), f"chain: {claim.claim_id} khai nguồn rỗng")


def check_pdf_never_truncates() -> None:
    """(28b) The renderer splits a long paragraph; it does not cut one, and it never loses a section.

    The filed symptom was a bullet ending "… còn Hóa Kỵ Li" at the foot of page 7 followed by a new
    section. The cause was one expression — ``text[:MAX_LINE_CHARS]`` in ``_clean`` — enforcing a
    bound by destroying the middle of a sentence, with no error and no ellipsis.
    """
    tail = "còn Hóa Kỵ Liêm Trinh ở cuối câu."
    long_paragraph = "Đại vận 33–42 có Cự Môn " + ("nội dung dài " * 700) + tail
    check(len(long_paragraph) > pdf.MAX_LINE_CHARS,
          "pdf: fixture không đủ dài để chạm giới hạn — test vô nghĩa")

    doc = {"title": "t", "sections": [{"title": "s", "lines": [long_paragraph]}]}
    data = pdf._normalise(doc)  # noqa: SLF001 — normalisation is where content was lost.
    lines = data["sections"][0]["lines"]
    check(len(lines) > 1, "pdf: đoạn văn quá dài không được tách thành nhiều đoạn")
    check(
        lines[-1].endswith(tail),
        f"pdf: phần đuôi của đoạn văn bị mất, đang kết thúc bằng {lines[-1][-40:]!r}",
    )
    joined = " ".join(lines)
    check(
        all(word in joined for word in ("Cự Môn", "Hóa Kỵ", "Liêm Trinh")),
        "pdf: nội dung kỹ thuật biến mất khi tách đoạn",
    )
    check(not data["dropped"], f"pdf: nội dung bị bỏ mà không báo: {data['dropped']}")

    if pdf.is_available():
        rendered = pdf.build(doc)
        check(bool(rendered), "pdf: không dựng được tài liệu hợp lệ")
        check(not pdf.verify_complete(data, rendered),
              "pdf: hậu kiểm báo mất nội dung trên một tài liệu hợp lệ")

        # …and hitting a cap is a BUILD FAIL, not a silent deletion.
        oversize = {"title": "t", "sections": [{"title": f"s{i}", "lines": ["x"]}
                                               for i in range(pdf.MAX_SECTIONS + 3)]}
        try:
            pdf.build(oversize)
            check(False, "pdf: vượt MAX_SECTIONS mà vẫn dựng được — nội dung bị xóa im lặng")
        except pdf.PdfError:
            pass


def check_phase1_foundation() -> None:
    """(29) Phase 1: foundation facts, Section 2, and the guarantees that make them safe.

    Additive round. The tests below are arranged around the four things that could go wrong: a fact
    that is not deterministic, a Tử Vi stage that can be confused with a Bát Tự one, a technical
    clause with no claim, and a plain summary that invents.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fate_reader_oracles as oracle  # noqa: PLC0415

    from fate_reader import foundation, section2  # noqa: PLC0415

    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()

    # --- B. Yin/Yang → decade direction, over every combination, from enums not strings ---------
    for polarity, gender_code in oracle.DECADE_DIRECTION:
        code = foundation.YinYangProfileCode[f"{polarity}_{gender_code}"]
        got = foundation._DIRECTION[code]  # noqa: SLF001 — the table is the contract.
        check(
            got.value == oracle.DECADE_DIRECTION[(polarity, gender_code)],
            f"phase1: {polarity} {gender_code} phải đi "
            f"{oracle.DECADE_DIRECTION[(polarity, gender_code)]}, đang là {got.value}",
        )
    check(len(foundation._DIRECTION) == 4, "phase1: bảng chiều đại vận phải có đủ 4 tổ hợp")  # noqa: SLF001

    profile = foundation.yin_yang_profile(chart)
    check(profile is not None, "phase1: không dựng được YinYangProfile cho lá số mẫu")
    if profile is not None:
        check(isinstance(profile.year_stem_polarity, foundation.Polarity),
              "phase1: polarity phải là enum, không phải chuỗi")
        check(isinstance(profile.decade_direction, foundation.Direction),
              "phase1: direction phải là enum")
        # …and it must agree with the direction the existing đại vận ordering already used, on every
        # fixture chart and both genders. This is what makes it a publication, not a second opinion.
        for day, month, year, hour, gender, view in CASES:
            other = tuvi.build_chart(day, month, year, hour, gender, view).to_dict()
            got = foundation.yin_yang_profile(other)
            check(got is not None, f"phase1: {day}/{month}/{year} {gender} không có profile")
            if got is None:
                continue
            periods_list = other.get("daiVan") or []
            if len(periods_list) >= 2:
                first, second = periods_list[0]["menhBranch"], periods_list[1]["menhBranch"]
                forward = (second - first) % 12 == 1
                expected = (foundation.Direction.THUAN if forward
                            else foundation.Direction.NGHICH)
                check(
                    got.decade_direction == expected,
                    f"phase1: {day}/{month}/{year} {gender} — profile nói "
                    f"{got.decade_direction.value} nhưng đại vận đang đi "
                    f"{expected.value}",
                )

    # --- C. Mệnh–Cục, the whole 25-pair matrix, against a hand-written oracle -------------------
    for menh_element, row in oracle.MENH_CUC_MATRIX.items():
        for cuc_element, expected in row.items():
            got = foundation.element_relation(menh_element, cuc_element)
            check(
                got == expected,
                f"phase1: {menh_element}/{cuc_element} phải là {expected}, đang là {got}",
            )
    check(
        foundation.element_relation("Kim", "Không phải hành") is None,
        "phase1: hành không hợp lệ phải trả None, không đoán",
    )
    relation = foundation.menh_cuc_relation(chart)
    check(relation is not None and relation.relation in foundation.MENH_CUC_RELATIONS,
          "phase1: MenhCucRelationFact của lá số mẫu không hợp lệ")

    # --- D. Tràng Sinh: placement, and the type split that stops a Bát Tự stage getting in ------
    check(
        foundation.TRANG_SINH_START == oracle.TRANG_SINH_START_BY_CUC,
        f"phase1: bảng khởi Trường Sinh lệch oracle: {foundation.TRANG_SINH_START}",
    )
    check(
        tuple(stage.value for stage in foundation.TUVI_STAGE_ORDER) == oracle.TRANG_SINH_STAGES,
        "phase1: thứ tự 12 trạng thái lệch oracle",
    )
    stages = foundation.trang_sinh_facts(chart)
    check(len(stages) == 12, f"phase1: phải có đủ 12 trạng thái, đang có {len(stages)}")
    check(len({fact.branch for fact in stages}) == 12,
          "phase1: 12 trạng thái phải nằm trên 12 địa chi khác nhau")

    # The placement must equal the stage stars the chart engine already placed — Phase 1 publishes
    # existing behaviour and must not become a second opinion about it.
    for day, month, year, hour, gender, view in CASES:
        other = tuvi.build_chart(day, month, year, hour, gender, view).to_dict()
        placed = {}
        for palace in other["palaces"]:
            for star in palace["stars"]:
                if star["name"] in foundation.TUVI_STAGE_VI.values():
                    placed[star["name"]] = palace["branch"]
        mine = {fact.stage_vi: fact.branch for fact in foundation.trang_sinh_facts(other)}
        check(
            placed == mine,
            f"phase1: {day}/{month}/{year} {gender} — vòng Tràng Sinh lệch với sao engine đã an",
        )

    # **The type split.** Two enums, no common base, not equal, and not coercible.
    check(
        foundation.TuViTrangSinhStage is not foundation.BaziChangShengStage,
        "phase1: hai vòng 12 trạng thái đang dùng chung một type",
    )
    check(
        foundation.TuViTrangSinhStage.LAM_QUAN != foundation.BaziChangShengStage.LAM_QUAN,
        "phase1: stage Tử Vi và stage Bát Tự so sánh bằng nhau — type split không có tác dụng",
    )
    check(
        not issubclass(foundation.TuViTrangSinhStage, foundation.BaziChangShengStage.__class__.__mro__[1])
        or foundation.TuViTrangSinhStage.__mro__[1] is foundation.BaziChangShengStage.__mro__[1],
        "phase1: quan hệ kế thừa giữa hai enum không như khai báo",
    )
    for fact in stages:
        check(
            isinstance(fact.stage, foundation.TuViTrangSinhStage),
            f"phase1: {fact.fact_id} mang stage không phải TuViTrangSinhStage",
        )
        check(fact.to_dict()["ring"] == "TUVI_CUC",
              f"phase1: {fact.fact_id} không khai rõ vòng nào")

    # --- E. Foundation context: every facet checked, no ambiguity -------------------------------
    context = foundation.natal_foundation_context(chart)
    check(len(context.facets) == 4, "phase1: NatalFoundationContext phải có đủ 4 facet")
    for facet in context.facets:
        check(facet.status in foundation.FACET_STATUSES,
              f"phase1: facet {facet.name} mang status lạ {facet.status}")
        check(
            facet.status != foundation.STATUS_PRESENT or bool(facet.fact_ids),
            f"phase1: facet {facet.name} khai PRESENT nhưng không có fact nào",
        )
        check(
            facet.status not in (foundation.STATUS_ABSENT, foundation.STATUS_SOURCE_PENDING)
            or bool(facet.note),
            f"phase1: facet {facet.name} khai {facet.status} nhưng không nói vì sao",
        )
    check(context.completeness in foundation.COMPLETENESS_STATES,
          f"phase1: completeness lạ {context.completeness}")
    # The context references facts; it must not copy canonical values into a second table.
    blob = json.dumps(context.to_dict(), ensure_ascii=False)
    check("stageVi" not in blob and "menhElement" not in blob,
          "phase1: context đang sao chép giá trị chuẩn thay vì tham chiếu fact id")

    # --- G. Claims: every Section 2 technical clause has one, and it resolves --------------------
    section = section2.build_section(chart)
    catalogue = section["_claimObjects"]
    foundation_index = foundation.foundation_facts(chart)
    seen_ids: set = set()
    for claim in catalogue.values():
        check(bool(claim.fact_ids), f"phase1: claim {claim.claim_id} không truy về fact nào")
        for fact_id in claim.fact_ids:
            check(
                fact_id in foundation_index,
                f"phase1: claim {claim.claim_id} trỏ tới fact {fact_id} không có trong lớp nền tảng",
            )
        check(bool(claim.source_ids) and all(claim.source_ids),
              f"phase1: claim {claim.claim_id} có sourceIds rỗng dù fact có nguồn")
        check(bool(claim.rule_id), f"phase1: claim {claim.claim_id} không khai rule_id")
        check(bool(claim.rule_version), f"phase1: claim {claim.claim_id} không khai rule_version")
        check(claim.snapshot_id == section["snapshotId"],
              f"phase1: claim {claim.claim_id} gắn snapshot khác section")
        check(claim.claim_id not in seen_ids, f"phase1: claimId trùng {claim.claim_id}")
        seen_ids.add(claim.claim_id)

    # Every technical line rendered in Section 2 is a claim's own text — not formatted by the section.
    for sub in section["subsections"]:
        allowed = {catalogue[cid].text_vi for cid in sub["technicalClaimIds"] if cid in catalogue}
        allowed |= {c.text_vi for c in section["_transformationClaims"].values()}
        for line in sub["technicalLinesVi"]:
            check(
                line in allowed,
                f"phase1: mục {sub['number']} in một mệnh đề kỹ thuật không thuộc claim nào: "
                f"{line[:60]!r}",
            )

    # --- H. Plain summary: paraphrase only, no new facts, no stronger certainty ------------------
    for subsection in section["_subsectionObjects"]:
        records = [catalogue[cid] for cid in subsection.technical_claim_ids if cid in catalogue]
        if subsection.number == section2.SUBSECTION_TU_HOA:
            records = list(section["_transformationClaims"].values())
        problems = section2.summary_violations(subsection.summary, records)
        check(not problems, f"phase1: tóm tắt mục {subsection.number} vi phạm: {problems[:2]}")
        check(
            set(subsection.summary.claim_ids) <= set(subsection.approved_claim_ids),
            f"phase1: tóm tắt mục {subsection.number} viện dẫn claim ngoài mục",
        )

    # …and the mutations the audit names, each of which must be caught.
    base = section["_subsectionObjects"][1]          # 2.2, a single-claim subsection
    records = [catalogue[cid] for cid in base.technical_claim_ids]

    def mutated(text: str) -> list[str]:
        return section2.summary_violations(
            section2.PlainLanguageSummary(subsection=base.number,
                                          claim_ids=base.summary.claim_ids, text_vi=text),
            records)

    check(bool(mutated(base.summary.text_vi + " Tử Vi cũng nằm ở đây.")),
          "phase1: tóm tắt thêm một sao không có trong claim mà không bị bắt")
    check(bool(mutated(base.summary.text_vi + " Hóa Kỵ ở cung này.")),
          "phase1: tóm tắt thêm một Hóa mà không bị bắt")
    check(bool(mutated(base.summary.text_vi + " Điều này chắc chắn đúng.")),
          "phase1: tóm tắt tăng mức chắc chắn mà không bị bắt")
    check(bool(mutated(base.summary.text_vi + " Năm nay sẽ xảy ra biến động lớn.")),
          "phase1: tóm tắt thêm dự đoán sự kiện mà không bị bắt")
    check(
        bool(section2.summary_violations(
            section2.PlainLanguageSummary(subsection=base.number, claim_ids=("c_khong_co",),
                                          text_vi=base.summary.text_vi), records)),
        "phase1: tóm tắt viện dẫn claim lạ mà không bị bắt",
    )

    # --- I. Bát Tự cross-check: present, canonical, and unlicensed by default --------------------
    for sub in section["subsections"]:
        cross = sub["crossCheck"]
        check(cross["verdict"] in section2.CROSSCHECK_VERDICTS,
              f"phase1: verdict lạ {cross['verdict']}")
        check(
            cross["verdict"] == section2.CROSSCHECK_NO_DIRECT_CORRESPONDENCE
            or bool(cross["ruleId"]),
            f"phase1: mục {sub['number']} kết luận {cross['verdict']} mà không có quy tắc có tên",
        )
        check(bool(cross["baziLinesVi"]),
              f"phase1: mục {sub['number']} không hiển thị đối chiếu Bát Tự")
    check(
        not section2.CORRESPONDENCE_RULES,
        "phase1: đã có quy tắc tương ứng Tử Vi–Bát Tự, nhưng Phase 1 chưa được phép thêm",
    )

    # --- Section shape --------------------------------------------------------------------------
    numbers = [sub["number"] for sub in section["subsections"]]
    check(numbers == ["2.1", "2.2", "2.3", "2.4"],
          f"phase1: Section 2 phải có đúng bốn mục theo thứ tự, đang là {numbers}")
    rendered = section2.render_lines(section)
    for label in ("A. Dữ kiện kỹ thuật", "B. Luận giải Tử Vi", "C. Đối chiếu Bát Tự",
                  "D. Tóm tắt dễ hiểu"):
        check(sum(1 for line in rendered if line.startswith(label)) == 4,
              f"phase1: lớp {label!r} phải xuất hiện ở cả bốn mục")


def _phase2_problems(chart: dict, context, builder, scope, index: dict) -> list[str]:
    """Everything that must be true of one :class:`PalaceReadingContext`, as a list of what is not.

    Written as a verifier rather than as inline assertions because the mutation tests need to run the
    *same* rules over a deliberately broken context: a mutation that no verifier objects to is a
    mutation nothing was checking. Every entry below is one of the ten mutations' targets.
    """
    from fate_reader import palace_context as pc  # noqa: PLC0415

    problems: list[str] = []
    branch = context.palace_ref.branch_id
    label = f"{context.palace_ref.palace_id}@{context.palace_ref.branch_code}"

    # 1. No invented facts: every referenced id exists in the canonical index of this chart.
    for facet in context.facets:
        if facet.name == "borrowed_stars":
            continue  # its ids are borrow records; the star ids they cite are checked below
        for fact_id in facet.fact_ids:
            if fact_id not in index:
                problems.append(f"{label}: {facet.name} tham chiếu fact không có thật {fact_id!r}")

    # 2. Bản cung — every resident star really stands on this cell, and says so both ways.
    for fact_id in context.resident_star_fact_ids:
        fact = index.get(fact_id) or {}
        detail = fact.get("detail") or {}
        if int(detail.get("branch", -1)) != branch:
            problems.append(f"{label}: sao {fact_id!r} không tọa thủ chi {branch}")
        if fact.get("value") != synthesis.BRANCH_CODES[branch]:
            problems.append(
                f"{label}: mã chi của {fact_id!r} là {fact.get('value')!r}, không phải "
                f"{synthesis.BRANCH_CODES[branch]!r}"
            )
        if str(detail.get("kind")) != scope.board:
            problems.append(f"{label}: sao {fact_id!r} thuộc bàn {detail.get('kind')}, không phải {scope.board}")

    # 3. Xung chiếu — exactly one, always six away.
    refs = context.opposition.palace_refs
    if len(refs) != 1 or refs[0].branch_id != (branch + 6) % 12:
        problems.append(f"{label}: xung chiếu phải là đúng một cung cách sáu, đang là "
                        f"{[r.branch_id for r in refs]}")

    # 4. Tam hợp — exactly two, four either side, and never the facing cell.
    trine = {ref.branch_id for ref in context.tam_hop.palace_refs}
    if trine != {(branch + 4) % 12, (branch + 8) % 12}:
        problems.append(f"{label}: tam hợp phải là {{{(branch + 4) % 12}, {(branch + 8) % 12}}}, "
                        f"đang là {sorted(trine)}")
    if context.tam_hop.detail.get("geometryType") != str(pc.PALACE_TAM_HOP):
        problems.append(f"{label}: tam hợp không khai đúng loại hình học cung Tử Vi")

    # 5. Giáp cung — exactly two neighbours, wrapping round the board.
    adjacent = {ref.branch_id for ref in context.adjacency.palace_refs}
    if adjacent != {(branch - 1) % 12, (branch + 1) % 12}:
        problems.append(f"{label}: hai cung giáp phải là {{{(branch - 1) % 12}, {(branch + 1) % 12}}}, "
                        f"đang là {sorted(adjacent)}")

    # 6. Tứ hóa — this layer's, this cycle's, and no other's.
    for fact_id in context.transformations.fact_ids:
        fact = index.get(fact_id) or {}
        if fact.get("layer") != scope.layer_type:
            problems.append(f"{label}: tứ hóa {fact_id!r} thuộc lớp {fact.get('layer')!r} lọt vào "
                            f"context lớp {scope.layer_type}")
        cycle = str((fact.get("detail") or {}).get("sourceCycleId") or "")
        if cycle and scope.layer_instance_id and cycle != scope.layer_instance_id:
            problems.append(f"{label}: tứ hóa {fact_id!r} thuộc vận {cycle!r}, không phải "
                            f"{scope.layer_instance_id!r}")

    # 7. Thế giáp — the flanking pair must stand on the same board as the cung it pinches.
    for fact_id in context.flank_patterns.fact_ids:
        fact = index.get(fact_id) or {}
        detail = fact.get("detail") or {}
        if str(detail.get("kind")) != scope.board:
            problems.append(f"{label}: thế giáp {fact_id!r} thuộc bàn {detail.get('kind')}, "
                            f"không cùng lớp với cung")
        if int(detail.get("branch", -1)) != branch:
            problems.append(f"{label}: thế giáp {fact_id!r} kẹp chi khác")

    # 8. Tuần/Triệt — position only. A modifier that has grown a meaning is a Phase 2 violation.
    if context.void_modifiers.detail.get("interpretation") is not None:
        problems.append(f"{label}: facet Tuần/Triệt đang mang diễn giải, Phase 2 chỉ ghi vị trí")

    # 9. Sao mượn không bao giờ là sao tọa thủ.
    resident = set(context.resident_star_fact_ids)
    borrowed = {fact.star_fact_id for fact in context.borrowed_star_facts}
    if resident & borrowed:
        problems.append(f"{label}: sao mượn bị tính thành sao tọa thủ: {sorted(resident & borrowed)}")
    for record in context.borrowed_star_facts:
        if record.target_palace_ref.branch_id != branch:
            problems.append(f"{label}: bản ghi mượn sao trỏ sai cung đích")
        if record.source_palace_ref.branch_id != (branch + 6) % 12:
            problems.append(f"{label}: cung cho mượn phải là cung xung chiếu")
        if record.star_fact_id not in index:
            problems.append(f"{label}: sao mượn {record.star_fact_id!r} không có trong lớp chuẩn")
    if len(borrowed) != len(context.borrowed_star_facts):
        problems.append(f"{label}: cùng một sao mượn được đếm hai lần")

    # 10. Cách cục chưa được quét, và phải nói đúng bằng từ đó.
    if context.pattern_matches.status != pc.STATUS_NOT_EVALUATED:
        problems.append(f"{label}: pattern_matches phải là NOT_EVALUATED ở Phase 2, đang là "
                        f"{context.pattern_matches.status}")
    if context.completeness.patterns_checked:
        problems.append(f"{label}: patterns_checked phải là false khi chưa có Pattern Engine")

    # 11. Provenance không được rơi mất.
    if not context.source_ids:
        problems.append(f"{label}: context không khai source id nào")
    for facet in context.facets:
        if facet.provenance not in pc.PROVENANCES:
            problems.append(f"{label}: facet {facet.name} mất provenance")
    return problems


def check_phase2_palace_context() -> None:
    """(30) Phase 2: one deterministic read model per cung, and the ten mutations that break it.

    The order every reading follows — bản cung, tam hợp, xung chiếu, giáp cung, tứ hóa, Tuần/Triệt,
    vô chính diệu, cách cục — is now a data structure rather than a habit. These tests are arranged
    around the four ways that could go wrong: a facet that copies a canonical value instead of
    citing it, a fact from the wrong board, a negative that is really an unasked question, and a
    borrowed star quietly promoted to a resident one.
    """
    from fate_reader import foundation, palace_context as pc  # noqa: PLC0415

    zyzy = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()

    # --- B. Twelve contexts per chart, on twelve distinct cells --------------------------------
    corpus = [(f"{d}/{m}/{y} {h}h {g}", tuvi.build_chart(d, m, y, h, g, v).to_dict())
              for d, m, y, h, g, v in CASES] + [("6/5/1987 10h nữ", zyzy)]
    seen_menh: set[int] = set()
    seen_void: set[str] = set()
    vcd_seen = non_vcd_seen = flank_seen = no_flank_seen = False
    multi_hoa_seen = False

    for label, chart in corpus:
        builder = pc.PalaceContextBuilder(chart)
        scope = pc.natal_scope(chart)
        index = canon.canonical_facts(chart, None, all_periods=True)["index"]
        context_set = builder.natal_set()

        check(len(context_set.contexts_by_palace_id) == 12,
              f"phase2: {label} phải có đúng 12 palace context, đang có "
              f"{len(context_set.contexts_by_palace_id)}")
        check(set(context_set.contexts_by_palace_id) == set(synthesis.PALACE_NAMES_BY_CODE),
              f"phase2: {label} thiếu hoặc thừa mã cung trong bộ context")
        branches = [c.palace_ref.branch_id for c in context_set.contexts_by_palace_id.values()]
        check(sorted(branches) == list(range(12)),
              f"phase2: {label} — 12 context phải nằm trên 12 chi khác nhau, đang là {sorted(branches)}")
        ids = [c.context_id for c in context_set.contexts_by_palace_id.values()]
        check(len(set(ids)) == 12, f"phase2: {label} có context_id trùng nhau")

        # Tý và Tỵ trong cùng một lá số phải là hai context khác nhau, không cùng mã.
        codes = {c.palace_ref.branch_id: c.palace_ref.branch_code
                 for c in context_set.contexts_by_palace_id.values()}
        check(codes.get(0) == "TY" and codes.get(5) == "TI",
              f"phase2: {label} — Tý và Tỵ phải mang hai mã chi khác nhau, đang là "
              f"{codes.get(0)} / {codes.get(5)}")

        for context in context_set.contexts_by_palace_id.values():
            problems = _phase2_problems(chart, context, builder, scope, index)
            for problem in problems:
                check(False, f"phase2: {label} — {problem}")
            check(context.snapshot_id == canon.report_snapshot(chart)["snapshotId"],
                  f"phase2: {label} — context không trỏ về snapshot hiện hành")
            check(context.layer_signature == scope.signature,
                  f"phase2: {label} — layer signature sai")
            check(context.completeness.required_checked,
                  f"phase2: {label} — {context.palace_ref.palace_id} còn facet bắt buộc chưa kiểm")
            check(context.completeness.status in (pc.COMPLETE_FOR_PHASE2,
                                                  pc.COMPLETENESS_SOURCE_PENDING),
                  f"phase2: {label} — completeness {context.completeness.status}")
            # C. Bản cung phải khớp đúng với lớp chuẩn, không thừa không thiếu.
            expected = tuple(f.fact_id for f in builder.stars_at(context.palace_ref.branch_id, scope))
            check(context.resident_star_fact_ids == expected,
                  f"phase2: {label} — sao tọa thủ {context.palace_ref.palace_id} lệch lớp chuẩn")
            if context.borrowed_stars.status == pc.STATUS_PRESENT:
                vcd_seen = True
            if context.borrowed_stars.status == pc.STATUS_NOT_APPLICABLE:
                non_vcd_seen = True
            if context.flank_patterns.status == pc.STATUS_PRESENT:
                flank_seen = True
            if context.flank_patterns.status == pc.STATUS_ABSENT:
                no_flank_seen = True
            if len(context.transformations.fact_ids) >= 2:
                multi_hoa_seen = True
            for fact_id in context.void_modifiers.fact_ids:
                seen_void.add(str((index[fact_id] or {}).get("subject")))

        menh = context_set.contexts_by_palace_id["MENH"].palace_ref.branch_id
        seen_menh.add(menh)

    # --- M. Regression corpus: every Mệnh position, both VCD states, both voids, both flanks ----
    for hour in range(1, 25, 2):
        if len(seen_menh) >= 12:
            break
        for month in (1, 4, 7, 10):
            other = tuvi.build_chart(12, month, 1990, hour, "nam", 2026).to_dict()
            seen_menh.add(pc.PalaceContextBuilder(other).natal_set()
                          .contexts_by_palace_id["MENH"].palace_ref.branch_id)
    check(len(seen_menh) == 12,
          f"phase2: bộ hồi quy phải phủ đủ 12 vị trí Mệnh, mới có {sorted(seen_menh)}")
    check(vcd_seen and non_vcd_seen, "phase2: bộ hồi quy thiếu ca vô chính diệu hoặc ca có chính tinh")
    check(flank_seen and no_flank_seen, "phase2: bộ hồi quy thiếu ca có thế giáp hoặc ca không có")
    check(seen_void >= {"TUAN", "TRIET"}, f"phase2: bộ hồi quy phải phủ cả Tuần lẫn Triệt, mới có {seen_void}")
    check(multi_hoa_seen, "phase2: bộ hồi quy thiếu ca một cung mang từ hai tứ hóa trở lên")

    # --- N. Property tests, over all twelve cells of a real board -------------------------------
    builder = pc.PalaceContextBuilder(zyzy)
    scope = pc.natal_scope(zyzy)
    index = canon.canonical_facts(zyzy, None, all_periods=True)["index"]
    contexts = {c.palace_ref.branch_id: c for c in builder.natal_set().contexts_by_palace_id.values()}
    for branch, context in contexts.items():
        facing = context.opposition.palace_refs[0].branch_id
        back = contexts[facing].opposition.palace_refs[0].branch_id
        check(back == branch, f"phase2: xung chiếu không đối hợp — {branch} → {facing} → {back}")
        check(facing != branch, f"phase2: chi {branch} tự xung chính mình")
        check(branch not in {ref.branch_id for ref in context.adjacency.palace_refs},
              f"phase2: chi {branch} tự giáp chính mình")
        check(branch not in {ref.branch_id for ref in context.tam_hop.palace_refs},
              f"phase2: chi {branch} tự tam hợp chính mình")
        for partner in context.tam_hop.palace_refs:
            others = {ref.branch_id for ref in contexts[partner.branch_id].tam_hop.palace_refs}
            check(branch in others,
                  f"phase2: tam hợp không đối xứng — {branch} nhận {partner.branch_id} nhưng không ngược lại")
        check(facing not in {ref.branch_id for ref in context.tam_hop.palace_refs},
              f"phase2: cung xung chiếu của {branch} bị xếp vào tam hợp")

    # D. …and the palace trine must not be decided by the Bát Tự branch-relation completion logic.
    check(pc.PalaceTamHopGeometry is not pc.BaziBranchTamHop,
          "phase2: hai loại tam hợp đang dùng chung một type")
    check(str(pc.PALACE_TAM_HOP) != str(pc.BAZI_TAM_HOP) and pc.PALACE_TAM_HOP != pc.BAZI_TAM_HOP,
          "phase2: hai loại tam hợp so sánh bằng nhau — type split không có tác dụng")
    try:
        pc.reject_bazi_tam_hop(pc.BAZI_TAM_HOP, "test")
        check(False, "phase2: tam hợp Bát Tự phải bị từ chối khi dùng làm hình học cung")
    except TypeError:
        pass
    pc.reject_bazi_tam_hop(pc.PALACE_TAM_HOP, "test")  # must not raise
    # A trine partner is a trine partner whether or not anything stands in it: every one of the
    # twelve cells has exactly two, while relations.formations finds a completed tam hợp on only
    # some boards. Borrowing that PARTIAL/COMPLETE logic here would make geometry chart-dependent.
    for branch in range(12):
        check(len(contexts[branch].tam_hop.palace_refs) == 2,
              f"phase2: chi {branch} phải có đúng hai cung tam hợp bất kể có sao hay không")

    # --- G. Flank: a real one, a real absence, and the same-layer invariant ----------------------
    flanked = [c for c in contexts.values() if c.flank_patterns.status == pc.STATUS_PRESENT]
    empty = [c for c in contexts.values() if c.flank_patterns.status == pc.STATUS_ABSENT]
    check(bool(flanked) and bool(empty),
          "phase2: lá số mẫu phải có cả cung bị giáp lẫn cung đã kiểm mà không bị giáp")
    for context in empty:
        check(not context.flank_patterns.fact_ids and context.flank_patterns.detail.get("note"),
              f"phase2: {context.palace_ref.palace_id} khai ABSENT nhưng không nói đã kiểm cái gì")

    # --- I. Void: exact facts, provenance kept, no interpretation anywhere -----------------------
    for context in contexts.values():
        expected = tuple(f.fact_id for f in builder.voids_at(context.palace_ref.branch_id))
        check(context.void_modifiers.fact_ids == expected,
              f"phase2: Tuần/Triệt của {context.palace_ref.palace_id} lệch lớp chuẩn")
        if expected:
            check(context.void_modifiers.provenance == pc.PROVENANCE_SOURCE_PENDING,
                  "phase2: Tuần/Triệt phải giữ provenance SOURCE_PENDING của module nguồn")
        blob = json.dumps(context.void_modifiers.to_dict(), ensure_ascii=False).lower()
        for word in ("làm chậm", "giảm", "hóa giải", "xóa", "sở hữu"):
            check(word not in blob,
                  f"phase2: facet Tuần/Triệt của {context.palace_ref.palace_id} đang diễn giải ({word})")

    # --- J. Vô chính diệu / mượn sao: the engine's own resolver, and no second one ---------------
    sources = synthesis.vo_chinh_dieu_sources(zyzy)
    for branch, context in contexts.items():
        if branch in sources:
            check(context.borrowed_stars.status in (pc.STATUS_PRESENT, pc.STATUS_ABSENT),
                  f"phase2: cung vô chính diệu {branch} phải nói rõ mượn được gì")
            check(context.borrowed_stars.detail.get("sourceBranchId") == sources[branch],
                  f"phase2: cung cho mượn của {branch} phải là {sources[branch]}")
            check(not context.self_palace.detail["chinhTinhFactIds"],
                  f"phase2: cung {branch} vô chính diệu nhưng vẫn có chính tinh tọa thủ")
        else:
            check(context.borrowed_stars.status == pc.STATUS_NOT_APPLICABLE,
                  f"phase2: cung {branch} có chính tinh nên facet mượn sao phải là NOT_APPLICABLE")
            check(not context.borrowed_star_facts,
                  f"phase2: cung {branch} không vô chính diệu mà vẫn mượn sao")

    # --- K. Facet status: five words, and a missing one is never read as ABSENT ------------------
    check(set(pc.FACET_STATUSES) == {"PRESENT", "ABSENT", "NOT_APPLICABLE", "NOT_EVALUATED",
                                     "SOURCE_PENDING"},
          f"phase2: từ vựng status phải đủ năm giá trị, đang là {pc.FACET_STATUSES}")
    check(pc.FACET_STATUSES is foundation.FACET_STATUSES,
          "phase2: phải dùng lại đúng từ vựng status của Phase 1, không dựng bảng thứ hai")
    check(issubclass(pc.PalaceFacet, foundation.ContextFacet),
          "phase2: PalaceFacet phải kế thừa ContextFacet của Phase 1")
    for bad in (None, "", "MISSING", "absent"):
        try:
            pc.PalaceFacet(name="x", status=bad)
            check(False, f"phase2: facet với status {bad!r} phải bị từ chối, không được hiểu là ABSENT")
        except pc.FacetStatusError:
            pass
    try:
        pc.PalaceFacet(name="x", status=pc.STATUS_ABSENT, fact_ids=("a",))
        check(False, "phase2: facet ABSENT mà vẫn mang fact id phải bị từ chối")
    except pc.FacetStatusError:
        pass

    # --- L. Pattern engine is not here yet, and says so ------------------------------------------
    for context in contexts.values():
        check(context.pattern_matches.status == pc.STATUS_NOT_EVALUATED
              and context.pattern_matches.detail.get("patternsChecked") is False
              and not context.completeness.patterns_checked,
              f"phase2: cách cục của {context.palace_ref.palace_id} phải là NOT_EVALUATED")
        check(context.pattern_matches.status != pc.STATUS_ABSENT,
              "phase2: chưa quét cách cục thì không được nói ABSENT")

    # --- The read model must not become a second source of truth ---------------------------------
    blob = json.dumps(contexts[0].to_dict(), ensure_ascii=False)
    for leaked in ('"brightness"', '"starCode": "TU_VI"', '"stars"', '"palaceStemAtBranch"'):
        check(leaked not in blob,
              f"phase2: context đang sao chép giá trị chuẩn ({leaked}) thay vì tham chiếu fact id")
    # …and it must reference the current snapshot without inventing a competing one.
    check(contexts[0].snapshot_id == canon.report_snapshot(zyzy)["snapshotId"],
          "phase2: context phải trỏ về snapshot_id hiện hành")
    check(pc.MIGRATION_REQUIREMENT ==
          "UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_COMPOSITION",
          "phase2: yêu cầu migration snapshot phải được ghi lại")
    before = canon.report_snapshot(zyzy)["snapshotId"]
    pc.natal_palace_contexts(zyzy)
    check(canon.report_snapshot(zyzy)["snapshotId"] == before,
          "phase2: dựng context không được làm đổi snapshot")

    # --- Determinism: two clean runs give the same bytes -----------------------------------------
    first = json.dumps(pc.natal_palace_contexts(zyzy).to_dict(), ensure_ascii=False, sort_keys=True)
    second = json.dumps(pc.natal_palace_contexts(zyzy).to_dict(), ensure_ascii=False, sort_keys=True)
    check(first == second, "phase2: dựng lại cùng một lá số phải cho kết quả y hệt")

    # --- §16 Tràng Sinh: one canonical table, imported by both ------------------------------------
    check(tuvi._TRANG_SINH_START is foundation.TRANG_SINH_START,  # noqa: SLF001 — that is the point
          "phase2: bảng khởi Trường Sinh phải là một nguồn duy nhất cho cả tuvi lẫn foundation")

    # --- O. Mutation tests: ten breaks, each killed by a named check ------------------------------
    import copy  # noqa: PLC0415
    import dataclasses  # noqa: PLC0415

    honest = contexts[0]
    check(not _phase2_problems(zyzy, honest, builder, scope, index),
          "phase2: context đúng mà verifier vẫn báo lỗi — mutation test sẽ vô nghĩa")

    def killed(name: str, context, mutated_index: dict | None = None) -> None:
        problems = _phase2_problems(zyzy, context, builder, scope, mutated_index or index)
        check(bool(problems), f"phase2: mutation {name} không bị test nào bắt")

    # M1 — Tý/Tỵ swapped: the fact says one cell, its code says the other.
    m1_index = copy.deepcopy(index)
    m1_index[honest.resident_star_fact_ids[0]]["value"] = "TI"
    killed("M1 (đổi Tý/Tỵ)", honest, m1_index)

    # M2 — wrong opposition palace.
    killed("M2 (xung chiếu sai)", dataclasses.replace(
        honest, opposition=dataclasses.replace(
            honest.opposition, palace_refs=(builder.palace_ref(4, scope),))))

    # M3 — a trine partner that is not one.
    killed("M3 (tam hợp sai cung)", dataclasses.replace(
        honest, tam_hop=dataclasses.replace(
            honest.tam_hop,
            palace_refs=(builder.palace_ref(3, scope), builder.palace_ref(8, scope)))))

    # M4 — an annual transformation carried into a natal context.
    annual = [f for f in builder.transformations if f.layer == synthesis.LAYER_ANNUAL]
    check(bool(annual), "phase2: lá số mẫu phải có tứ hóa lưu niên để chạy mutation M4")
    killed("M4 (tứ hóa lưu niên lọt vào nguyên cục)", dataclasses.replace(
        honest, transformations=dataclasses.replace(
            honest.transformations, status=pc.STATUS_PRESENT,
            fact_ids=(annual[0].fact_id,))))
    decade = [f for f in builder.transformations if f.layer == synthesis.LAYER_DECADE]
    check(bool(decade), "phase2: lá số mẫu phải có tứ hóa đại vận để chạy mutation M4b")
    killed("M4b (tứ hóa đại vận lọt vào nguyên cục)", dataclasses.replace(
        honest, transformations=dataclasses.replace(
            honest.transformations, status=pc.STATUS_PRESENT,
            fact_ids=(decade[0].fact_id,))))
    # …and the builder itself refuses to be pointed at the wrong board at all.
    try:
        pc.build_palace_context(zyzy, honest.palace_ref, pc.annual_scope(zyzy))
        check(False, "phase2: dựng context nguyên cục với scope lưu niên phải bị từ chối")
    except pc.LayerLeak:
        pass
    # …and a leaked fact is filtered even when it is injected into the board the builder reads.
    leaky = pc.PalaceContextBuilder(zyzy)
    leaky.transformations = list(leaky.transformations)
    for fact in annual:
        leaky.transformations.append(canon.CanonicalFact(
            family=fact.family, subject=fact.subject,
            value=synthesis.BRANCH_CODES[honest.palace_ref.branch_id],
            layer=synthesis.LAYER_ANNUAL,
            detail={**fact.detail, "branch": honest.palace_ref.branch_id},
        ))
    leaked_context = leaky.build(honest.palace_ref, scope)
    check(leaked_context.transformations.fact_ids == honest.transformations.fact_ids,
          "phase2: tứ hóa lưu niên nằm cùng chi vẫn lọt vào context nguyên cục")

    # M5 — a lưu-niên flanking pair used for a natal cung.
    luu_flanks = [f for f in builder.flanks if str(f.detail.get("kind")) == canon.KIND_LUU]
    if luu_flanks:
        killed("M5 (thế giáp lưu niên cho cung nguyên cục)", dataclasses.replace(
            honest, flank_patterns=dataclasses.replace(
                honest.flank_patterns, status=pc.STATUS_PRESENT,
                fact_ids=(luu_flanks[0].fact_id,))))
        cross = pc.PalaceContextBuilder(zyzy)
        target = cross.build_at(int(luu_flanks[0].detail["branch"]), scope)
        for fact_id in target.flank_patterns.fact_ids:
            check(str((index[fact_id]["detail"]).get("kind")) == canon.KIND_NATAL,
                  "phase2: context nguyên cục đang nhận thế giáp của bàn lưu niên")

    # M6 — a borrowed star promoted to a resident one.
    vcd = next((c for c in contexts.values() if c.borrowed_star_facts), None)
    check(vcd is not None, "phase2: lá số mẫu phải có cung vô chính diệu để chạy mutation M6")
    if vcd is not None:
        killed("M6 (sao mượn thành sao tọa thủ)", dataclasses.replace(
            vcd, resident_star_fact_ids=vcd.resident_star_fact_ids
            + (vcd.borrowed_star_facts[0].star_fact_id,)))
        killed("M6b (đếm sao mượn hai lần)", dataclasses.replace(
            vcd, borrowed_star_facts=vcd.borrowed_star_facts + (vcd.borrowed_star_facts[0],)))

    # M7 — a facet with no status, read as ABSENT. Refused at construction, so the mutation cannot
    # even be built; that is the strongest form of "killed".
    try:
        pc.PalaceFacet(name="flank_patterns", status=None)
        check(False, "phase2: mutation M7 (thiếu status) phải bị từ chối ngay khi dựng facet")
    except pc.FacetStatusError:
        pass

    # M8 — cách cục tuyên bố đã quét trong khi chưa có engine.
    killed("M8 (cách cục bị coi là đã quét)", dataclasses.replace(
        honest, pattern_matches=dataclasses.replace(
            honest.pattern_matches, status=pc.STATUS_ABSENT)))
    killed("M8b (patterns_checked = true)", dataclasses.replace(
        honest, completeness=dataclasses.replace(honest.completeness, patterns_checked=True)))

    # M9 — a board with a duplicated palace.
    duplicated = dict(builder.natal_set().contexts_by_palace_id)
    duplicated.pop("MENH")
    try:
        pc.NatalPalaceContextSet(snapshot_id=honest.snapshot_id, layer_signature=scope.signature,
                                 contexts_by_palace_id=duplicated)
        check(False, "phase2: mutation M9 (thiếu một cung) phải bị từ chối")
    except pc.PalaceContextError:
        pass
    doubled = dict(builder.natal_set().contexts_by_palace_id)
    doubled["THIEN_DI"] = doubled["MENH"]
    try:
        pc.NatalPalaceContextSet(snapshot_id=honest.snapshot_id, layer_signature=scope.signature,
                                 contexts_by_palace_id=doubled)
        check(False, "phase2: mutation M9b (một chi mang hai cung) phải bị từ chối")
    except pc.PalaceContextError:
        pass

    # M10 — provenance dropped.
    killed("M10 (mất source id)", dataclasses.replace(honest, source_ids=()))
    try:
        pc.PalaceFacet(name="x", status=pc.STATUS_PRESENT, fact_ids=("a",), provenance="")
        check(False, "phase2: mutation M10b (mất provenance) phải bị từ chối")
    except pc.FacetStatusError:
        pass


def _phase3a_problems(chart: dict, context_set, pattern_set, index: dict) -> list[str]:
    """Re-derive every Phase 3A claim from the canonical layer, and list what does not hold.

    Independent on purpose. It reads ``canon.star_position_facts``, ``canon.flank_facts`` and
    ``synthesis.vo_chinh_dieu_sources`` directly rather than asking the engine what it found — a
    verifier built out of the thing it verifies agrees with every mutation of it.
    """
    from fate_reader import palace_context as pc, patterns as pt  # noqa: PLC0415

    problems: list[str] = []

    # Where every natal star really is, and which palace really borrows.
    resident: dict[int, dict[str, str]] = {b: {} for b in range(12)}
    for fact in canon.star_position_facts(chart):
        if str(fact.detail.get("kind")) != canon.KIND_NATAL:
            continue
        resident[int(fact.detail["branch"])][str(fact.detail["starCode"])] = fact.fact_id
    natal_star_ids = {fid for cell in resident.values() for fid in cell.values()}
    vcd_branches = sorted(synthesis.vo_chinh_dieu_sources(chart))
    flank_by_pair: dict[str, set[int]] = {}
    flank_ids: dict[str, set[str]] = {}
    for fact in canon.flank_facts(chart):
        if str(fact.detail.get("kind")) != canon.KIND_NATAL:
            continue
        pair = str(fact.detail.get("pair") or "")
        flank_by_pair.setdefault(pair, set()).add(int(fact.detail["branch"]))
        flank_ids.setdefault(pair, set()).add(fact.fact_id)
    borrowed_ids = {
        star.star_fact_id
        for context in context_set.contexts_by_palace_id.values()
        for star in context.borrowed_star_facts
    }

    # --- the set itself --------------------------------------------------------------------------
    seen: set[str] = set()
    for match in pattern_set.pattern_matches:
        if match.pattern_id in seen:
            problems.append(f"cách {match.pattern_id} có hai match trên một lá số")
        seen.add(match.pattern_id)
        if match.pattern_id in pt.REGISTRY_MANIFEST.source_pending_pattern_ids:
            problems.append(f"{match.pattern_id}: định nghĩa chưa khóa nguồn mà vẫn được đánh giá")
        if match.layer_signature != pc.LAYER_NATAL:
            problems.append(f"{match.pattern_id}: match ở lớp {match.layer_signature}")
        if match.qualification_status != pt.QUALIFICATION_NOT_EVALUATED:
            problems.append(f"{match.pattern_id}: đã định phẩm trong Phase 3A")
        for fact_id in tuple(match.fact_ids) + tuple(match.actual_star_fact_ids):
            if str(fact_id).split(":", 1)[0] not in pt.ALLOWED_FACT_FAMILIES:
                problems.append(f"{match.pattern_id}: dựa trên dữ kiện định phẩm {fact_id}")
            if fact_id not in index:
                problems.append(f"{match.pattern_id}: dữ kiện {fact_id} ngoài snapshot hiện hành")
            elif str((index[fact_id].get("detail") or {}).get("kind")) == canon.KIND_LUU:
                problems.append(f"{match.pattern_id}: hoàn thành bằng dữ kiện lớp lưu {fact_id}")
        for fact_id in match.resident_star_fact_ids:
            if str(fact_id).startswith("borrowed_star:"):
                problems.append(f"{match.pattern_id}: dùng id sao mượn tổng hợp {fact_id}")
            if fact_id not in natal_star_ids:
                problems.append(f"{match.pattern_id}: {fact_id} không phải sao nguyên cục")
    missing_scan = set(pt.REGISTRY_MANIFEST.supported_pattern_ids) - seen
    if missing_scan:
        problems.append(f"registry được hỗ trợ nhưng không quét: {sorted(missing_scan)}")
    if (pt.REGISTRY_MANIFEST.source_pending_pattern_ids
            and pattern_set.registry_coverage_status != pt.COVERAGE_SOURCE_PENDING):
        problems.append("còn định nghĩa chưa khóa nguồn mà coverage lại tuyên bố đầy đủ")

    # --- each match, re-derived ------------------------------------------------------------------
    for match in pattern_set.pattern_matches:
        definition = pt.DEFINITIONS[match.pattern_id]
        branches = [int(b) for b in (match.actual_geometry.get("branchIds") or [])]
        refs = sorted(int(ref.branch_id) for ref in match.affected_palace_refs)

        if definition.geometry_type == pt.GEOM_FLANK:
            real = sorted(flank_by_pair.get(definition.flank_pair, ()))
            if match.completeness == pt.COMPLETE:
                if refs != real:
                    problems.append(
                        f"{match.pattern_id}: giáp ở {refs} nhưng dữ kiện chuẩn nói {real}")
                if set(match.fact_ids) != flank_ids.get(definition.flank_pair, set()):
                    problems.append(
                        f"{match.pattern_id}: không trích đúng dữ kiện giáp chuẩn")
            elif real:
                problems.append(f"{match.pattern_id}: ABSENT nhưng bàn có thế giáp ở {real}")
            continue

        if definition.geometry_type == pt.GEOM_PALACE_STATE:
            if match.completeness == pt.COMPLETE and refs != vcd_branches:
                problems.append(
                    f"{match.pattern_id}: vô chính diệu ở {refs} nhưng chart nói {vcd_branches}")
            if match.completeness == pt.ABSENT and vcd_branches:
                problems.append(f"{match.pattern_id}: ABSENT nhưng có cung vô chính diệu")
            for fact_id in match.borrowed_star_fact_ids:
                if fact_id not in borrowed_ids:
                    problems.append(f"{match.pattern_id}: sao mượn {fact_id} không do Phase 2 cấp")
            continue

        # Star-frame cách: every required star must be resident *inside the declared frame*.
        found = {code: fid for b in branches for code, fid in resident[b].items()
                 if code in definition.required_stars}
        for code in {c for c in match.actual_geometry.get("starBranches") or ()}:
            if code not in found:
                problems.append(f"{match.pattern_id}: khai {code} trong khung mà bàn không có")
        for fact_id in set(match.actual_star_fact_ids) | set(match.resident_star_fact_ids):
            if fact_id not in found.values():
                problems.append(
                    f"{match.pattern_id}: dùng {fact_id} nhưng sao đó không tọa thủ trong khung "
                    f"{match.actual_geometry.get('axisId')}")
        expected = pt.COMPLETE if len(found) == len(definition.required_stars) else (
            pt.PARTIAL if found else pt.ABSENT)
        if branches and set(match.actual_star_fact_ids) != set(found.values()):
            problems.append(
                f"{match.pattern_id}: trích {sorted(match.actual_star_fact_ids)} nhưng khung "
                f"{match.actual_geometry.get('axisId')} thực sự giữ {sorted(found.values())}")
        if branches and match.completeness != expected:
            problems.append(
                f"{match.pattern_id}: completeness={match.completeness} nhưng khung "
                f"{match.actual_geometry.get('axisId')} có {sorted(found)} / "
                f"{sorted(definition.required_stars)} → {expected}")
        stated = {str(item.get("value")) for item in match.missing_requirements
                  if item.get("kind") == pt.MISSING_STAR}
        really = set(definition.required_stars) - set(found)
        if branches and stated != really:
            problems.append(
                f"{match.pattern_id}: khai thiếu {sorted(stated)} nhưng thực sự thiếu "
                f"{sorted(really)}")
        if match.completeness != pt.ABSENT:
            best = max((len({c for c in definition.required_stars
                             if any(c in resident[b] for b in frame)})
                        for _, frame in pt.candidate_frames(definition)), default=0)
            if len(found) < best:
                problems.append(
                    f"{match.pattern_id}: chọn khung có {len(found)} sao trong khi có khung {best}")
        for branch in refs:
            if not any(fid in match.actual_star_fact_ids for fid in resident[branch].values()):
                problems.append(f"{match.pattern_id}: chỉ vào cung {branch} không giữ sao nào của cách")

    # --- the contexts that reference them ---------------------------------------------------------
    known = {match.pattern_match_id for match in pattern_set.pattern_matches}
    for palace_id, context in sorted(context_set.contexts_by_palace_id.items()):
        facet = context.pattern_matches
        if facet.status == pc.STATUS_NOT_EVALUATED or not context.completeness.patterns_checked:
            problems.append(f"{palace_id}: cách cục vẫn NOT_EVALUATED sau khi Phase 3A chạy")
        ids = list(facet.detail.get("patternMatchIds") or ())
        if set(ids) - known:
            problems.append(f"{palace_id}: tham chiếu match không tồn tại: {sorted(set(ids) - known)}")
        expected_ids = [m.pattern_match_id
                        for m in pattern_set.matches_for_branch(int(context.palace_ref.branch_id))]
        if sorted(ids) != sorted(expected_ids):
            problems.append(f"{palace_id}: tham chiếu {sorted(ids)} thay vì {sorted(expected_ids)}")
        if ids and facet.status != pc.STATUS_PRESENT:
            problems.append(f"{palace_id}: có match nhưng status là {facet.status}")
        if not ids and facet.status == pc.STATUS_PRESENT:
            problems.append(f"{palace_id}: không có match nào nhưng status là PRESENT")
        if facet.detail.get("registryCoverageStatus") != pattern_set.registry_coverage_status:
            problems.append(f"{palace_id}: không công bố phạm vi registry")
    return problems


def _phase3a_borrow_probe(pt):
    """A real chart where the borrowed-star rule is the thing that decides the answer.

    The shipped registry's chính-tinh cách use tam hợp **plus xung chiếu**, and that frame is closed
    under opposition — so a vô-chính-diệu cung inside it always borrows from a cung that is also
    inside it, and the borrow can never change a verdict. A trine-only frame is not closed, which is
    the one shape where ``borrowed_star_policy`` actually bites. Built here rather than asserted,
    because a rule with no executable case is a comment.

    Returns ``(match, borrowed_star_code)`` or ``None``.
    """
    from fate_reader import palace_context as pc  # noqa: PLC0415

    for case in CASES + PHASE3A_EXTRA_CASES:
        chart = tuvi.build_chart(*case).to_dict()
        context_set = pc.natal_palace_contexts(chart)
        index = canon.canonical_facts(chart, None, all_periods=True)["index"]
        engine = pt.PatternEngine(context_set, index)
        for axis in pt.trine_axes():
            for branch in axis:
                for code in sorted(engine.borrowed_ids.get(branch, {})):
                    if any(code in engine.resident_ids[b] for b in axis):
                        continue
                    partner = next(
                        (c for b in sorted(axis) for c in sorted(engine.resident_ids[b])), None)
                    if not partner or partner == code:
                        continue
                    probe = pt.PatternDefinition(
                        pattern_id="PROBE_TRINE_BORROW", version="0.0", name_vi="probe",
                        required_stars=(partner, code),
                        required_geometry={"type": pt.GEOM_PALACE_TRINE, "members": "probe"},
                        resident_star_requirement=pt.RESIDENT_REQUIRED,
                        borrowed_star_policy=pt.BORROWED_DIAGNOSTIC,
                        allowed_layers=(pc.LAYER_NATAL,), source_id="probe",
                        authority=pt.AUTHORITY_ENGINE_FORMALIZED, source_status=pt.SOURCE_LOCKED,
                        detection_rule_id="probe")
                    match = engine._detect(probe)  # noqa: SLF001 — probing the rule is the point
                    if match.borrowed_star_fact_ids:
                        return match, code
    return None


def check_phase3a_pattern_engine() -> None:
    """(31) Phase 3A: a cách cục either exists on this board or it does not, and nothing more.

    The engine answers exactly one question — **is this structure here?** — and the tests are
    arranged around the four ways that question gets silently upgraded into a different one: a
    quality that changes a completeness, a borrowed star that completes a cách, a star from another
    layer or another cell that counts anyway, and an "ABSENT" that means "we do not support that"
    rather than "it is not there".
    """
    import copy  # noqa: PLC0415
    import dataclasses  # noqa: PLC0415

    from fate_reader import palace_context as pc, patterns as pt  # noqa: PLC0415

    zyzy = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()

    # --- B. Registry: ids unique, manifest honest, scope published ---------------------------------
    ids = [d.pattern_id for d in pt.DEFINITION_LIST]
    check(len(ids) == len(set(ids)), "phase3a: registry cách cục có pattern_id trùng nhau")
    check(len(pt.DEFINITIONS) == len(pt.DEFINITION_LIST),
          "phase3a: bảng tra registry mất định nghĩa so với danh sách")
    manifest = pt.REGISTRY_MANIFEST
    check(set(manifest.supported_pattern_ids) | set(manifest.source_pending_pattern_ids) == set(ids),
          "phase3a: manifest không phủ hết registry — phạm vi quét bị giấu")
    check(not (set(manifest.supported_pattern_ids) & set(manifest.source_pending_pattern_ids)),
          "phase3a: một cách vừa được hỗ trợ vừa chưa khóa nguồn")
    check(bool(manifest.unsupported_named_patterns),
          "phase3a: phải liệt kê cách có tên mà engine cố ý không quét")
    check(manifest.hash == pt.PatternRegistryManifest(
        registry_id=manifest.registry_id, version=manifest.version,
        supported_pattern_ids=manifest.supported_pattern_ids,
        source_pending_pattern_ids=manifest.source_pending_pattern_ids,
        unsupported_named_patterns=manifest.unsupported_named_patterns).hash,
        "phase3a: hash manifest không tái lập được")
    for definition in pt.DEFINITION_LIST:
        check(definition.source_status in pt.SOURCE_STATES,
              f"phase3a: {definition.pattern_id} không khai rõ trạng thái nguồn")
        check(definition.allowed_layers == (pc.LAYER_NATAL,),
              f"phase3a: {definition.pattern_id} phải khai lớp NATAL cho Phase 3A")
        check(definition.borrowed_star_policy == pt.BORROWED_DIAGNOSTIC,
              f"phase3a: {definition.pattern_id} cho phép sao mượn mà không có luật riêng có nguồn")
        if definition.supported:
            check(bool(definition.detection_rule_id) and bool(definition.source_id),
                  f"phase3a: {definition.pattern_id} được hỗ trợ nhưng thiếu rule id hoặc source id")
        else:
            check(bool(definition.note),
                  f"phase3a: {definition.pattern_id} chưa khóa nguồn thì phải nói thiếu gì")
    for pattern_id in ("CU_NHAT", "NHAT_NGUYET", "PHU_TUONG", "LOC_QUYEN_KHOA"):
        check(pattern_id in manifest.source_pending_pattern_ids,
              f"phase3a: {pattern_id} chưa có định nghĩa khóa nguồn nên không được quét")
    # A definition may not be invented from a pattern's name: an unknown star is refused outright.
    try:
        pt.PatternDefinition(
            pattern_id="X", version="1.0", name_vi="X", required_stars=("KHONG_CO_SAO_NAY",),
            required_geometry={"type": pt.GEOM_SAME_PALACE},
            resident_star_requirement=pt.RESIDENT_REQUIRED,
            borrowed_star_policy=pt.BORROWED_DIAGNOSTIC, allowed_layers=(pc.LAYER_NATAL,),
            source_id="s", authority=pt.AUTHORITY_ENGINE_FORMALIZED,
            source_status=pt.SOURCE_LOCKED, detection_rule_id="r")
        check(False, "phase3a: định nghĩa với sao ngoài registry phải bị từ chối")
    except pt.PatternError:
        pass

    # --- C. Geometry is the palace's, derived, and never 'somewhere on the chart' -------------------
    axes = pt.trine_axes()
    check(len(axes) == 4 and all(len(a) == 3 for a in axes),
          f"phase3a: phải có đúng 4 trục tam hợp cung, đang là {axes}")
    for axis in axes:
        for branch in axis:
            check(set(relations.trine_partners(branch)) | {branch} == set(axis),
                  f"phase3a: trục {axis} không phải tam hợp cung của chi {branch}")
    wide = pt.trine_opposition_axes()
    check(len(wide) == 2 and all(len(a) == 6 for a in wide),
          f"phase3a: tam hợp + xung chiếu phải cho 2 trục 6 cung, đang là {wide}")
    for axis in wide:
        for branch in axis:
            check(relations.opposite(branch) in axis,
                  f"phase3a: trục {axis} thiếu cung xung chiếu của {branch}")
    check(str(pt.DEFINITIONS["TU_PHU_VU_TUONG"].required_geometry["geometryType"])
          == str(pc.PALACE_TAM_HOP),
          "phase3a: hình học cách cục phải mang kiểu tam hợp CUNG, không phải tam hợp chi Bát Tự")
    try:
        pc.reject_bazi_tam_hop(pc.BAZI_TAM_HOP, "phase3a geometry")
        check(False, "phase3a: hình học Bát Tự phải bị từ chối ở lớp cách cục")
    except TypeError:
        pass

    # --- D. The corpus: every Mệnh position, and all three completeness states ---------------------
    # CASES alone lands Mệnh on seven of the twelve cells; the five extra hours fill the ring, so
    # "every Mệnh position" is a fact about this corpus rather than a hope about that one.
    corpus = [(f"{d}/{m}/{y} {h}h {g}", tuvi.build_chart(d, m, y, h, g, v).to_dict())
              for d, m, y, h, g, v in CASES + PHASE3A_EXTRA_CASES] + [("6/5/1987 10h nữ", zyzy)]
    menh_branches: set[int] = set()
    states_seen: set[str] = set()
    facet_states: set[str] = set()
    vcd_seen = borrowed_seen = void_seen = partial_named = False
    ty_ti_seen: set[str] = set()

    for label, chart in corpus:
        context_set, pattern_set = pt.natal_reading_model(chart)
        problems = _phase3a_problems(chart, context_set, pattern_set, canon.canonical_facts(
            chart, None, all_periods=True)["index"])
        check(not problems, f"phase3a: {label} — {problems[:3]}")

        check(pattern_set.snapshot_id == canon.report_snapshot(chart)["snapshotId"],
              f"phase3a: {label} — bộ cách cục phải trỏ về snapshot hiện hành")
        check(pattern_set.layer_signature == pc.LAYER_NATAL,
              f"phase3a: {label} — Phase 3A chỉ dựng lớp nguyên cục")
        check(len(pattern_set.pattern_matches) == len(pt.REGISTRY_MANIFEST.supported_pattern_ids),
              f"phase3a: {label} — mỗi cách được hỗ trợ phải có đúng một match")

        menh_branches.add(int(context_set.contexts_by_palace_id["MENH"].palace_ref.branch_id))
        for match in pattern_set.pattern_matches:
            states_seen.add(match.completeness)
            if match.completeness == pt.PARTIAL and match.missing_requirements:
                partial_named = True
        for context in context_set.contexts_by_palace_id.values():
            facet_states.add(context.pattern_matches.status)
            code = context.palace_ref.branch_code
            if code in ("TY", "TI"):
                ty_ti_seen.add(code)
        vcd = next(m for m in pattern_set.pattern_matches if m.pattern_id == "VO_CHINH_DIEU")
        vcd_seen = vcd_seen or vcd.completeness == pt.COMPLETE
        borrowed_seen = borrowed_seen or bool(vcd.borrowed_star_fact_ids)
        void_seen = void_seen or bool(canon.void_facts(chart))

    check(len(menh_branches) == 12,
          f"phase3a: corpus phải phủ đủ 12 vị trí Mệnh, đang có {sorted(menh_branches)}")
    for state in (pt.COMPLETE, pt.PARTIAL, pt.ABSENT):
        check(state in states_seen, f"phase3a: corpus không có ca nào {state}")
    check(partial_named, "phase3a: PARTIAL phải nói rõ thiếu thành phần nào")
    check(pc.STATUS_NOT_EVALUATED not in facet_states,
          "phase3a: không cung nguyên cục nào được còn NOT_EVALUATED sau khi quét")
    check({pc.STATUS_PRESENT, pc.STATUS_ABSENT} <= facet_states,
          f"phase3a: corpus phải có cả cung khớp lẫn cung không khớp, đang là {facet_states}")
    check(vcd_seen and borrowed_seen, "phase3a: corpus phải có vô chính diệu và sao mượn")
    check(void_seen, "phase3a: corpus phải có Tuần/Triệt trên bàn (chỉ ghi nhận, chưa định phẩm)")
    check(ty_ti_seen == {"TY", "TI"}, "phase3a: corpus phải phân biệt Tý và Tỵ")

    # --- E. Determinism, and no drift into the existing report -------------------------------------
    before = canon.report_snapshot(zyzy)["snapshotId"]
    contexts, pattern_set = pt.natal_reading_model(zyzy)
    check(canon.report_snapshot(zyzy)["snapshotId"] == before,
          "phase3a: quét cách cục không được làm đổi snapshot")
    first = json.dumps(pattern_set.to_dict(), ensure_ascii=False, sort_keys=True)
    second = json.dumps(pt.natal_reading_model(zyzy)[1].to_dict(), ensure_ascii=False, sort_keys=True)
    check(first == second, "phase3a: quét lại cùng một lá số phải cho kết quả y hệt")
    # Phase 2's own builder is untouched — anyone who only ran Phase 2 still gets NOT_EVALUATED.
    phase2 = pc.natal_palace_contexts(zyzy)
    check(all(c.pattern_matches.status == pc.STATUS_NOT_EVALUATED
              for c in phase2.contexts_by_palace_id.values()),
          "phase3a: Phase 2 vẫn phải trả NOT_EVALUATED khi engine chưa chạy")
    # …and the match set never copies a canonical value it should be citing.
    blob = json.dumps(pattern_set.to_dict(), ensure_ascii=False)
    for leaked in ('"brightness"', '"transformationVi"', '"void"'):
        check(leaked not in blob,
              f"phase3a: bộ cách cục đang sao chép giá trị định phẩm ({leaked})")

    # --- F. Detection is not qualification ----------------------------------------------------------
    honest = next(m for m in pattern_set.pattern_matches if m.completeness == pt.COMPLETE)
    for word in sorted(pt.FORBIDDEN_QUALIFICATIONS):
        try:
            dataclasses.replace(honest, qualification_status=word)
            check(False, f"phase3a: định phẩm {word} phải bị từ chối trong Phase 3A")
        except pt.PatternQualificationLeak:
            pass
    check(all(m.qualification_status == pt.QUALIFICATION_NOT_EVALUATED
              for m in pattern_set.pattern_matches),
          "phase3a: mọi match phải mang qualification_status = NOT_EVALUATED")
    # A Tuần/Triệt or a tứ hóa may not reach a completeness verdict at all.
    for family in (canon.FAMILY_VOID_POSITION, canon.FAMILY_TRANSFORMATION):
        bad = next((f.fact_id for f in canon.fact_objects(zyzy) if f.family == family), None)
        check(bad is not None, f"phase3a: lá số mẫu phải có dữ kiện {family} để chạy kiểm tra")
        if bad:
            try:
                dataclasses.replace(honest, fact_ids=honest.fact_ids + (bad,))
                check(False, f"phase3a: dữ kiện {family} không được vào một match")
            except pt.PatternGeometryLeak:
                pass

    # --- G. Chart level: one match, many referring palaces ------------------------------------------
    multi = next((m for m in pattern_set.pattern_matches if len(m.affected_palace_refs) > 1), None)
    check(multi is not None, "phase3a: lá số mẫu phải có cách trải trên nhiều cung")
    if multi is not None:
        holders = [c for c in contexts.contexts_by_palace_id.values()
                   if multi.pattern_match_id in (c.pattern_matches.detail.get("patternMatchIds") or ())]
        check(len(holders) == len(multi.affected_palace_refs),
              "phase3a: các cung phải cùng trỏ về một pattern_match_id, không mỗi cung một bản")
        check(len({m.pattern_match_id for m in pattern_set.pattern_matches
                   if m.pattern_id == multi.pattern_id}) == 1,
              "phase3a: một cách nhiều cung vẫn chỉ được có một match")

    # --- H. ABSENT is scoped, never 'Tử Vi has no cách cục' ------------------------------------------
    absent_facet = next((c.pattern_matches for c in contexts.contexts_by_palace_id.values()
                         if c.pattern_matches.status == pc.STATUS_ABSENT), None)
    if absent_facet is not None:
        check(absent_facet.detail.get("registryCoverageStatus") == pt.COVERAGE_SOURCE_PENDING,
              "phase3a: cung ABSENT phải công bố registry còn nguồn treo")
        check(bool(absent_facet.detail.get("sourcePendingPatternIds")),
              "phase3a: cung ABSENT phải nói còn cách nào chưa đánh giá được")
        check(not absent_facet.fact_ids, "phase3a: facet ABSENT không được mang fact id")
    check(pattern_set.registry_coverage_status == pt.COVERAGE_SOURCE_PENDING,
          "phase3a: còn định nghĩa chưa khóa nguồn thì coverage phải là SOURCE_PENDING")

    # --- I. Flank and VCD reuse Phase 2, never a second resolver ------------------------------------
    flank = next(m for m in pattern_set.pattern_matches if m.pattern_id == "GIAP_KINH_DA")
    if flank.completeness == pt.COMPLETE:
        canonical = {f.fact_id for f in canon.flank_facts(zyzy)
                     if str(f.detail.get("pair")) == "KINH_DA"
                     and str(f.detail.get("kind")) == canon.KIND_NATAL}
        check(set(flank.fact_ids) == canonical,
              "phase3a: cách giáp phải trích đúng dữ kiện giáp chuẩn, không tự tính lại")
    vcd = next(m for m in pattern_set.pattern_matches if m.pattern_id == "VO_CHINH_DIEU")
    check(sorted(int(r.branch_id) for r in vcd.affected_palace_refs)
          == sorted(synthesis.vo_chinh_dieu_sources(zyzy)),
          "phase3a: cách vô chính diệu phải trùng đúng dữ kiện Phase 2, không có resolver thứ hai")
    for fact_id in vcd.borrowed_star_fact_ids:
        check(any(fact_id == s.star_fact_id
                  for c in contexts.contexts_by_palace_id.values()
                  for s in c.borrowed_star_facts),
              "phase3a: sao mượn trong cách VCD không do Phase 2 cấp")

    # --- J. Mutations: twelve breaks, each killed by a named check ------------------------------------
    index = canon.canonical_facts(zyzy, None, all_periods=True)["index"]
    check(not _phase3a_problems(zyzy, contexts, pattern_set, index),
          "phase3a: bộ đúng mà verifier vẫn báo lỗi — mutation test sẽ vô nghĩa")

    def mutate(matches) -> object:
        return dataclasses.replace(pattern_set, pattern_matches=tuple(matches))

    def killed(name: str, mutated_set=None, mutated_contexts=None) -> None:
        problems = _phase3a_problems(zyzy, mutated_contexts or contexts,
                                     mutated_set or pattern_set, index)
        check(bool(problems), f"phase3a: mutation {name} không bị test nào bắt")

    group = next(m for m in pattern_set.pattern_matches
                 if m.pattern_id == "TU_PHU_VU_TUONG" and m.completeness == pt.COMPLETE)
    others = [m for m in pattern_set.pattern_matches if m.pattern_id != group.pattern_id]

    # M1 — a required star dropped, but the cách still calls itself COMPLETE.
    killed("M1 (mất một sao bắt buộc)", mutate(others + [dataclasses.replace(
        group, actual_star_fact_ids=group.actual_star_fact_ids[:-1],
        resident_star_fact_ids=group.resident_star_fact_ids[:-1])]))

    # M2 — a star that is not part of the cách counted towards it.
    stranger = next(f.fact_id for f in canon.star_position_facts(zyzy)
                    if str(f.detail.get("kind")) == canon.KIND_NATAL
                    and f.fact_id not in group.actual_star_fact_ids
                    and str(f.detail["starCode"]) not in group.required_stars)
    killed("M2 (thêm sao lạ vào cách)", mutate(others + [dataclasses.replace(
        group, actual_star_fact_ids=group.actual_star_fact_ids + (stranger,))]))

    # M3 — the right stars, the wrong geometry: the frame is moved off the cells they stand on.
    wrong_axis = next(axis for axis in pt.trine_opposition_axes()
                      if set(axis) != set(group.actual_geometry["branchIds"]))
    killed("M3 (đúng sao, sai hình học)", mutate(others + [dataclasses.replace(
        group, actual_geometry={**group.actual_geometry, "branchIds": list(wrong_axis)})]))

    # M4 — a lưu-niên star completing a natal cách.
    luu = next(f.fact_id for f in canon.star_position_facts(zyzy)
               if str(f.detail.get("kind")) == canon.KIND_LUU)
    killed("M4 (hoàn thành bằng sao lớp lưu)", mutate(others + [dataclasses.replace(
        group, actual_star_fact_ids=group.actual_star_fact_ids + (luu,),
        fact_ids=group.fact_ids + (luu,))]))

    # M5 — a borrowed star promoted to a resident one to finish a cách.
    borrowed_star = next((s for c in contexts.contexts_by_palace_id.values()
                          for s in c.borrowed_star_facts), None)
    check(borrowed_star is not None, "phase3a: lá số mẫu phải có sao mượn để chạy mutation M5")
    if borrowed_star is not None:
        # The synthetic borrowed id belongs to no allowed fact family, so the match refuses to hold
        # it at all — the strongest form of "killed".
        try:
            dataclasses.replace(
                group, resident_star_fact_ids=group.resident_star_fact_ids + (borrowed_star.fact_id,),
                fact_ids=group.fact_ids + (borrowed_star.fact_id,))
            check(False, "phase3a: mutation M5 (sao mượn thành sao tọa thủ) phải bị từ chối")
        except pt.PatternGeometryLeak:
            pass
        # …and lending the star's *own* id into a cách it does not stand in is caught too.
        outsider = next(
            (fid for c in contexts.contexts_by_palace_id.values() for s in c.borrowed_star_facts
             for fid in (s.star_fact_id,)
             if fid not in group.actual_star_fact_ids), None)
        if outsider:
            killed("M5b (mượn sao của cung khác vào cách)", mutate(others + [dataclasses.replace(
                group, resident_star_fact_ids=group.resident_star_fact_ids + (outsider,),
                actual_star_fact_ids=group.actual_star_fact_ids + (outsider,))]))
        check(all(d.borrowed_star_policy == pt.BORROWED_DIAGNOSTIC for d in pt.DEFINITION_LIST),
              "phase3a: không định nghĩa nào được cho sao mượn hoàn thành cách mà thiếu nguồn")

    # …and the rule is exercised, not merely declared. A trine-only cách is *not* closed under
    # xung chiếu, so a vô-chính-diệu cung inside it can borrow a required chính tinh from outside —
    # the one shape where the borrow policy actually decides the answer. It must decide PARTIAL.
    borrow_probe = _phase3a_borrow_probe(pt)
    check(borrow_probe is not None,
          "phase3a: không dựng được ca kiểm thử cho luật sao mượn — luật sẽ không được chạy")
    if borrow_probe is not None:
        probe_match, probe_code = borrow_probe
        check(probe_match.completeness == pt.PARTIAL,
              f"phase3a: sao mượn đã hoàn thành cách ({probe_match.completeness}) — "
              f"borrowed_star_policy=DIAGNOSTIC bị bỏ qua")
        check(any(item.get("kind") == pt.MISSING_RESIDENT and item.get("value") == probe_code
                  for item in probe_match.missing_requirements),
              "phase3a: thiếu vì chỉ có sao mượn thì phải nói đúng lý do đó")
        check(bool(probe_match.borrowed_star_fact_ids),
              "phase3a: sao mượn phải được ghi làm chẩn đoán chứ không bị bỏ đi")

    # M6 — the same cách matched twice, one copy per palace. Refused at construction.
    try:
        pt.NatalPatternSet(
            snapshot_id=pattern_set.snapshot_id, layer_signature=pattern_set.layer_signature,
            pattern_matches=pattern_set.pattern_matches + (group,),
            detection_version=pt.DETECTION_VERSION,
            registry_coverage_status=pattern_set.registry_coverage_status,
            manifest=pt.REGISTRY_MANIFEST)
        check(False, "phase3a: mutation M6 (một cách hai match) phải bị từ chối ngay khi dựng")
    except pt.PatternError:
        pass

    # M7 — a palace left NOT_EVALUATED after the scan.
    stale = dict(contexts.contexts_by_palace_id)
    victim = stale["MENH"]
    stale["MENH"] = dataclasses.replace(
        victim,
        pattern_matches=pc.PalaceFacet(name="pattern_matches", status=pc.STATUS_NOT_EVALUATED,
                                       palace_refs=(victim.palace_ref,),
                                       detail={"patternsChecked": False}),
        completeness=dataclasses.replace(victim.completeness, patterns_checked=False))
    killed("M7 (còn NOT_EVALUATED sau khi quét)", mutated_contexts=pc.NatalPalaceContextSet(
        snapshot_id=contexts.snapshot_id, layer_signature=contexts.layer_signature,
        contexts_by_palace_id=stale))

    # M8 — an unsupported cách quietly read as ABSENT: coverage rounded up to complete.
    killed("M8 (giấu phạm vi registry)", dataclasses.replace(
        pattern_set, registry_coverage_status=pt.COVERAGE_COMPLETE))

    # M9 — a source-pending definition evaluated as if it were verified.
    pending = pt.DEFINITIONS["CU_NHAT"]
    killed("M9 (định nghĩa treo nguồn bị coi là đã khóa)", mutate(
        list(pattern_set.pattern_matches) + [dataclasses.replace(
            group, pattern_id=pending.pattern_id,
            pattern_match_id=group.pattern_match_id + ":CU_NHAT")]))

    # M10 — a quality changing a completeness. Both halves are refused at construction.
    try:
        dataclasses.replace(group, completeness=pt.PARTIAL, missing_requirements=())
        check(False, "phase3a: mutation M10 (PARTIAL mà không nói thiếu gì) phải bị từ chối")
    except pt.PatternError:
        pass
    try:
        dataclasses.replace(group, completeness=pt.COMPLETE, missing_requirements=(
            {"kind": pt.MISSING_STAR, "value": "TU_VI", "reason": "Hóa Kỵ"},))
        check(False, "phase3a: mutation M10b (COMPLETE mà vẫn thiếu) phải bị từ chối")
    except pt.PatternError:
        pass

    # M11 — a flanking cách computed from two star positions instead of the canonical flank fact.
    if flank.completeness == pt.COMPLETE:
        forged = tuple(f.fact_id for f in canon.star_position_facts(zyzy)
                       if str(f.detail.get("starCode")) in ("KINH_DUONG", "DA_LA")
                       and str(f.detail.get("kind")) == canon.KIND_NATAL)
        killed("M11 (bỏ qua flank resolver chuẩn)", mutate(
            [m for m in pattern_set.pattern_matches if m.pattern_id != flank.pattern_id]
            + [dataclasses.replace(flank, fact_ids=forged)]))

    # M12 — two definitions sharing a pattern id.
    duplicated = pt.DEFINITION_LIST + (pt.DEFINITIONS["SAT_PHA_THAM"],)
    dup_ids = [d.pattern_id for d in duplicated]
    check(len(dup_ids) != len(set(dup_ids)),
          "phase3a: mutation M12 (trùng pattern_id) phải phát hiện được từ danh sách registry")
    dup_map = {d.pattern_id: d for d in duplicated}
    check(len(dup_map) != len(duplicated),
          "phase3a: registry phải bắt được pattern_id trùng khi dựng bảng tra")

    # --- K. Nothing narrative, and the shipped report is untouched ------------------------------------
    source = (Path(__file__).resolve().parents[1] / "fate_reader" / "patterns.py").read_text(
        encoding="utf-8")
    for banned in ("import llm", "from . import llm", "openai", "render_", "def narrative"):
        check(banned not in source,
              f"phase3a: Pattern Engine không được dính tới lớp văn bản ({banned})")
    for reader in ('get("brightness")', "get('brightness')", '["brightness"]', "['brightness']"):
        check(reader not in source,
              "phase3a: engine không được đọc độ sáng — đó là nguyên liệu định phẩm của Phase 3B")
    brief_before = json.dumps(_chart_brief(zyzy), ensure_ascii=False, sort_keys=True)
    pt.natal_reading_model(zyzy)
    check(json.dumps(_chart_brief(zyzy), ensure_ascii=False, sort_keys=True) == brief_before,
          "phase3a: quét cách cục không được làm đổi bản tóm tắt mà báo cáo đang dùng")
    copy.deepcopy(pattern_set)  # the whole set must survive a deep copy — no live chart references


def check_phase3a5_pattern_cutover() -> None:
    """(32) Phase 3A.5: exactly one authoritative path for saying "cách cục X exists".

    Not a new astrology phase — a source-of-truth migration. Before it, three detectors could each
    put a cách's name in front of the model: a Mệnh-trine one, a whole-board one that required no
    palace geometry at all, and a sát-tinh one that spanned layers the Pattern Engine does not build.
    They disagreed with each other, and a reader asking "why does it say Tử Phủ Vũ Tướng?" had three
    possible answers. These tests are the proof that there is now one.

    **Superseded in part by S2.6.** The property under test is unchanged and still the point — one
    path, no orphan assertion, no qualification, and a gate on the artefact the reader keeps. What
    moved is *which registry* is authoritative: the claim layer now reads
    ``FR_PATTERN_REGISTRY@2.0``, so every expectation phrased in terms of V1 concept ids is restated
    against V2 here rather than deleted. V1's own immutability is still asserted (part A), because
    "V1 is preserved for comparison" is a claim S2.6 makes and must therefore keep true.
    """
    from fate_reader import (  # noqa: PLC0415
        pattern_engine_v2 as e2, pattern_registry_v2 as v2, patterns as pt,
    )

    import dataclasses  # noqa: PLC0415

    zyzy = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    corpus = [(f"{d}/{m}/{y} {h}h {g}", tuvi.build_chart(d, m, y, h, g, v).to_dict())
              for d, m, y, h, g, v in CASES + PHASE3A_EXTRA_CASES] + [("6/5/1987 10h nữ", zyzy)]

    # The exemplar chart carries one COMPLETE named pattern and one PARTIAL, which is what parts E–J
    # need. It is not zyzy any more, and that is itself the correction: under V2, zyzy has **no**
    # named cách at all — every one V1 asserted for it was a star family, a conjunction or an
    # unanchored flank geometry.
    exemplar = tuvi.build_chart(12, 4, 1983, 14, "nam", 2026).to_dict()
    multi_chart = tuvi.build_chart(12, 4, 1983, 2, "nam", 2026).to_dict()

    # --- A. Regression: V1 is preserved, untouched, and still deterministic ------------------------
    check(pt.REGISTRY_MANIFEST.hash == "5efc3edc44b4318a",
          f"phase3a5: registry cách cục V1 đã đổi ({pt.REGISTRY_MANIFEST.hash}) — S2.6 phải giữ V1 "
          f"nguyên vẹn cho migration/đối chiếu")
    check(len(pt.REGISTRY_MANIFEST.supported_pattern_ids) == 13
          and len(pt.REGISTRY_MANIFEST.source_pending_pattern_ids) == 4,
          "phase3a5: số lượng cách V1 được hỗ trợ / treo nguồn đã đổi")
    first = json.dumps(pt.natal_reading_model(zyzy)[1].to_dict(), ensure_ascii=False, sort_keys=True)
    second = json.dumps(pt.natal_reading_model(zyzy)[1].to_dict(), ensure_ascii=False, sort_keys=True)
    check(first == second, "phase3a5: kết quả Pattern Engine V1 không còn tất định")
    v2_first = json.dumps(e2.natal_ontology_set(zyzy).to_dict(), ensure_ascii=False, sort_keys=True)
    v2_second = json.dumps(e2.natal_ontology_set(zyzy).to_dict(), ensure_ascii=False, sort_keys=True)
    check(v2_first == v2_second, "phase3a5: kết quả Pattern Engine V2 không tất định")

    # --- B. The claim layer: one claim per match, tracing to it ------------------------------------
    claim_set = claims.build(exemplar)
    _, ontology_set = e2.natal_reading_model_v2(exemplar)
    pattern_claims = claim_set.by_kind(claims.KIND_PATTERN)
    named = [m for m in ontology_set.pattern_matches
             if m.completeness in (pt.COMPLETE, pt.PARTIAL) and v2.assertion_terms_v2(m.pattern_id)]
    check(len(pattern_claims) == len(named),
          f"phase3a5: {len(named)} cách có thể gọi tên nhưng chỉ có {len(pattern_claims)} claim")
    for claim in pattern_claims:
        check(bool(claim.fact_ids), f"phase3a5: {claim.claim_id} không mang fact id nào")
        check(bool(claim.rule_id) and bool(claim.rule_version),
              f"phase3a5: {claim.claim_id} không nói luật nào sinh ra nó")
        check(claim.snapshot_id == ontology_set.snapshot_id,
              f"phase3a5: {claim.claim_id} trỏ về snapshot khác")
        owners = [m for m in ontology_set.pattern_matches
                  if set(m.fact_ids) == set(claim.fact_ids)]
        check(len(owners) >= 1, f"phase3a5: {claim.claim_id} không truy về PatternMatch nào")
    check(len({c.claim_id for c in pattern_claims}) == len(pattern_claims),
          "phase3a5: có hai claim cách cục trùng id")
    # …and a concept that is declared but cannot be evaluated is refused on the record rather than
    # passed over in silence.
    pending = [r for r in claim_set.rejected
               if r.violation_code == claims.VIOLATION_PATTERN_SOURCE_PENDING]
    check(len(pending) == len(v2.MANIFEST.pending_concept_ids),
          "phase3a5: concept chưa dựng được phải được ghi nhận là bị từ chối, không phải im lặng")

    # --- C. One source of truth: nothing in the brief is an orphan assertion -----------------------
    legacy_only_names = {"Tử Phủ Vũ Tướng Liêm"}
    for label, chart in corpus:
        brief = _chart_brief(chart)
        chart_claims = claims.build(chart)
        licensed = dict(claims.approved_patterns(chart_claims))
        licensed.update(claims.licensed_ontology_terms(chart_claims))
        for term in claims.all_watched_terms():
            if term in brief:
                check(term in licensed,
                      f"phase3a5: {label} — brief nêu {term!r} mà không có claim nào cấp phép")
        for name in legacy_only_names:
            check(name not in brief,
                  f"phase3a5: {label} — tên cách của detector cũ ({name}) vẫn vào brief")
        check(not claims.audit_document([brief], chart_claims),
              f"phase3a5: {label} — brief chứa mệnh đề cách cục không có claim")
        # The block itself must be there, so "no leak" is not just "no cách cục at all".
        check("CÁCH CỤC — nguồn duy nhất" in brief,
              f"phase3a5: {label} — brief thiếu khối cách cục của Pattern Engine")

    # --- D. Legacy detectors: still computable, no production reach --------------------------------
    check(bool(tuvi._CACH_CUC) and bool(tuvi._CHINH_TINH_FAMILIES),  # noqa: SLF001 — the point
          "phase3a5: detector cũ bị xóa — phải giữ lại để đối chiếu hồi quy")
    legacy_lines = "\n".join(llm._legacy_sat_cach_cuc_lines(zyzy))  # noqa: SLF001
    check(bool(legacy_lines), "phase3a5: lá số mẫu phải có cách sát tinh cũ để đối chiếu")
    brief = _chart_brief(zyzy)
    check(llm._sat_cach_cuc_lines(zyzy) == [],  # noqa: SLF001
          "phase3a5: khối cách cục sát tinh cũ phải bị cắt khỏi brief")
    zyzy_claims = claims.build(zyzy)
    zyzy_licensed = dict(claims.approved_patterns(zyzy_claims))
    zyzy_licensed.update(claims.licensed_ontology_terms(zyzy_claims))
    for item in zyzy.get("cachCucSatTinh") or ():
        name = str(item.get("name") or "")
        if name and name not in zyzy_licensed:
            check(name not in brief,
                  f"phase3a5: tên cách cũ {name!r} vẫn lọt vào brief qua đường khác")
    # …including the annual and decade notes, which used to carry the name into the same brief.
    for note in ((zyzy.get("luuNien") or {}).get("focus") or {}).get("notes") or ():
        check("Cách sát tinh" not in str(note),
              f"phase3a5: ghi chú lưu niên vẫn gọi tên cách cũ: {note}")
    for period in zyzy.get("daiVan") or ():
        for note in period.get("tuHoaNotes") or ():
            check("Cách sát tinh" not in str(note),
                  f"phase3a5: ghi chú đại vận vẫn gọi tên cách cũ: {note}")

    # --- E. The four states, and what each may say -------------------------------------------------
    complete = next((c for c in pattern_claims if claims.PARTIAL_MARKER_VI not in c.text_vi), None)
    partial = next((c for c in pattern_claims if claims.PARTIAL_MARKER_VI in c.text_vi), None)
    check(complete is not None, "phase3a5: lá số mẫu phải có một cách COMPLETE để kiểm chính sách")
    check(partial is not None, "phase3a5: lá số mẫu phải có một cách PARTIAL để kiểm chính sách")
    if complete is None or partial is None:
        return
    complete_term = next(t for t in claims.all_watched_terms() if t in complete.text_vi)
    check(not claims.audit_document([complete.text_vi], claim_set),
          "phase3a5: COMPLETE phải được phép gọi tên cách")
    check(not claims.audit_document([partial.text_vi], claim_set),
          "phase3a5: cách diễn đạt PARTIAL của engine phải hợp lệ")
    partial_term = next(t for t in claims.all_watched_terms() if t in partial.text_vi)
    bare = f"Lá số có {partial_term} rõ rệt."
    codes = {v["code"] for v in claims.audit_document([bare], claim_set)}
    check(claims.VIOLATION_PATTERN_UNCLAIMED in codes,
          f"phase3a5: PARTIAL bị render như đã thành cách mà không bị chặn: {bare}")
    absent = next(m for m in ontology_set.pattern_matches
                  if m.completeness == pt.ABSENT and v2.assertion_terms_v2(m.pattern_id))
    absent_term = v2.assertion_terms_v2(absent.pattern_id)[0]
    check(absent_term not in claims.approved_patterns(claim_set),
          "phase3a5: cách ABSENT không được có claim")
    codes = {v["code"] for v in claims.audit_document([f"Lá số có {absent_term}."], claim_set)}
    check(claims.VIOLATION_PATTERN_UNCLAIMED in codes,
          "phase3a5: cách ABSENT được render mà không bị chặn")
    for pending_id in v2.MANIFEST.pending_concept_ids:
        for term in v2.assertion_terms_v2(pending_id) or ():
            for sentence in (f"Lá số có {term}.", f"Lá số không có {term}."):
                codes = {v["code"] for v in claims.audit_document([sentence], claim_set)}
                check(bool(codes),
                      f"phase3a5: concept chưa dựng được khẳng định/phủ nhận mà không bị chặn: "
                      f"{sentence}")

    # --- F. No qualification may enter ---------------------------------------------------------------
    for quality in ("rất mạnh", "rất đẹp", "bị phá", "thành cách", "rất xấu"):
        sentence = f"{complete.text_vi}, {quality}."
        codes = {v["code"] for v in claims.audit_document([sentence], claim_set)}
        check(claims.VIOLATION_PATTERN_QUALITY in codes,
              f"phase3a5: định phẩm {quality!r} đứng cạnh tên cách mà không bị chặn")
    for claim in claim_set.by_kind(claims.KIND_PATTERN) + claim_set.by_kind(
            claims.KIND_STAR_FAMILY) + claim_set.by_kind(claims.KIND_DESCRIPTIVE):
        check(not claims.pattern_quality_violations(claim.text_vi),
              f"phase3a5: chính claim {claim.claim_id} lại chứa định phẩm")
    # …and the guard does not fire on words of other layers that merely look alike.
    for innocent in ("Năm Quý Mão có nhiều việc.", "Cung Phúc Đức có Thái Âm miếu.",
                     "Thân cư Phu Thê, Mệnh vượng ở Tý."):
        check(not claims.pattern_quality_violations(innocent),
              f"phase3a5: cảnh báo giả trên câu không nói về cách cục: {innocent}")

    # --- G. One match, one claim, however many palaces reference it -----------------------------------
    multi_claims = claims.build(multi_chart)
    multi_set = e2.natal_ontology_set(multi_chart)
    multi = next(m for m in multi_set.pattern_matches if len(m.affected_palace_refs) > 2)
    owning = [c for c in multi_claims.by_kind(claims.KIND_PATTERN)
              if set(c.fact_ids) == set(multi.fact_ids)]
    check(len(owning) == 1,
          f"phase3a5: cách {multi.pattern_id} trải trên {len(multi.affected_palace_refs)} cung "
          f"nhưng có {len(owning)} claim — phải đúng một")

    # --- H. Legacy disagreement: production follows the new engine -----------------------------------
    disagreements = 0
    disagreement_case: tuple[str, dict, str] | None = None
    for label, chart in corpus:
        chart_claims = claims.build(chart)
        licensed = claims.approved_patterns(chart_claims)
        for legacy in (chart.get("highlights") or {}).get("cachCuc") or ():
            name = str(legacy.get("name") or "")
            if not legacy.get("complete"):
                continue
            if licensed.get(name) != "COMPLETE":
                disagreements += 1
                disagreement_case = disagreement_case or (label, chart, name)
        for family in (chart.get("highlights") or {}).get("chinhTinhFamilies") or ():
            if not family.get("complete"):
                continue
            name = str(family.get("name") or "")
            if licensed.get(name) != "COMPLETE":
                disagreements += 1
                disagreement_case = disagreement_case or (label, chart, name)
    check(disagreements > 0,
          "phase3a5: không tìm được ca nào hai engine bất đồng — bài kiểm tra này chưa chứng minh gì")

    # --- I. End to end: the document a reader keeps ---------------------------------------------------
    from fate_reader import api as fr_api  # noqa: PLC0415

    doc = {
        "chartData": exemplar,
        "sections": [
            {"title": "Sự nghiệp", "lines": [
                "Lá số có Cự Nhật rất mạnh.",
                "Cung Mệnh có Tử Vi toạ thủ.",
                f"{complete.text_vi}.",
                "Tử Phủ Vũ Tướng bị phá.",
                "Lá số có Tử Phủ Vũ Tướng Liêm đủ bộ.",
                "Cung Mệnh có cách vô chính diệu.",
            ]},
        ],
    }
    gated = fr_api._document_gate(doc)  # noqa: SLF001 — the gate is the thing under test
    kept = gated["sections"][0]["lines"]
    check("Cung Mệnh có Tử Vi toạ thủ." in kept, "phase3a5: cổng xuất bản xoá cả câu vô hại")
    check(any(complete_term in line for line in kept),
          "phase3a5: cổng xuất bản xoá cả mệnh đề cách cục hợp lệ")
    for banned in ("Cự Nhật", "bị phá", "Tử Phủ Vũ Tướng Liêm", "có cách vô chính diệu"):
        check(not any(banned in line for line in kept),
              f"phase3a5: cổng xuất bản để lọt {banned!r} vào tài liệu người đọc giữ lại")
    check(not claims.audit_document(
        [{"title": "Sự nghiệp", "lines": kept}], claim_set),
        "phase3a5: tài liệu sau cổng vẫn còn mệnh đề cách cục không có claim")

    # --- J. Mutations: ten breaks, each killed by a named check -----------------------------------------
    def killed(name: str, sentences, expect: str) -> None:
        codes = {v["code"] for v in claims.audit_document(list(sentences), claim_set)}
        check(expect in codes, f"phase3a5: mutation {name} không bị test nào bắt (thấy {codes})")

    # M1 / M2 — the legacy detectors reconnected to the brief. The case is a real disagreement found
    # in the corpus above: a cách the old detector calls complete and the new engine does not.
    check(disagreement_case is not None,
          "phase3a5: cần một ca detector cũ bất đồng với engine để chạy mutation M1")
    if disagreement_case is not None:
        label, chart, name = disagreement_case
        codes = {v["code"] for v in claims.audit_document(
            [f"Lá số có cách {name} đủ bộ."], claims.build(chart))}
        check(bool(codes),
              f"phase3a5: mutation M1 (nối lại _CACH_CUC vào brief, {label}: {name}) "
              f"không bị test nào bắt")
    killed("M2 (nối lại _CHINH_TINH_FAMILIES)", ["Lá số có Tử Phủ Vũ Tướng Liêm đủ bộ."],
           claims.VIOLATION_PATTERN_UNCLAIMED)
    # M3 — the model invents a cách name.
    killed("M3 (model tự đặt tên cách)", ["Mệnh này rõ ràng là Phủ Tướng."],
           claims.VIOLATION_DEPRECATED_CONCEPT)
    # M4 — PARTIAL rendered as COMPLETE.
    killed("M4 (PARTIAL render thành COMPLETE)", [f"Lá số có {partial_term}."],
           claims.VIOLATION_PATTERN_UNCLAIMED)
    # M5 — ABSENT rendered at all.
    killed("M5 (render cách ABSENT)", [f"Lá số có {absent_term}."],
           claims.VIOLATION_PATTERN_UNCLAIMED)
    # M6 — a source-pending cách asserted as fact.
    killed("M6 (cách treo nguồn thành sự thật)", ["Cách Lộc Quyền Khoa hội đủ ở Mệnh."],
           claims.VIOLATION_DEPRECATED_CONCEPT)
    # M7 — a quality adjective on a licensed cách.
    killed("M7 (thêm định phẩm)", [f"{complete.text_vi}, rất mạnh."],
           claims.VIOLATION_PATTERN_QUALITY)
    # M8 — two claims for one match. The claim layer's id is content-addressed, so a second claim
    # carrying different text under the same semantic payload cannot coexist with the first: the
    # dedupe gate raises rather than picking one. That is the strongest form of "killed".
    try:
        claims._dedupe(  # noqa: SLF001 — the dedupe gate is the thing under test
            [complete, dataclasses.replace(complete, text_vi=complete.text_vi + " (bản sao)")])
        check(False, "phase3a5: mutation M8 (nhân đôi claim cho một match) phải bị từ chối")
    except claims.ClaimIdCollision:
        pass
    check(len(claims._dedupe([complete, complete])) == 1,  # noqa: SLF001
          "phase3a5: hai bản ghi y hệt của một claim phải gộp làm một")
    # M9 — a claim pointing at a match it does not rest on.
    forged = dataclasses.replace(complete, fact_ids=("star_position:KHONG_CO=TY",))
    check(not any(set(forged.fact_ids) == set(m.fact_ids) for m in ontology_set.pattern_matches),
          "phase3a5: mutation M9 (claim trỏ sai PatternMatch) không bị bắt")
    # M10 — the legacy answer preferred over the engine's, on a chart where they differ.
    check(disagreements > 0 and complete_term in claims.approved_patterns(claim_set),
          "phase3a5: mutation M10 (chọn kết quả detector cũ) không có ca kiểm chứng")

    # --- O. The API payload is production too -----------------------------------------------------
    # The quietest producer of all, and the one the first pass of this phase missed: `/api/chart`
    # published the computed chart verbatim, legacy pattern fields included. A cách cục verdict a
    # client can read is a production assertion whether or not a sentence was ever built from it —
    # §12 names the route for exactly that reason. The fields stay on the computed body (the
    # regression comparison needs them) and leave at the boundary.
    from fate_reader import api as _api  # noqa: PLC0415

    for label, chart in corpus:
        published = _api._public_chart(chart)  # noqa: SLF001 — the boundary is the thing under test
        check("cachCucSatTinh" not in published,
              f"phase3a5 [{label}]: payload API vẫn công bố cachCucSatTinh của detector cũ")
        check("cachCuc" not in (published.get("highlights") or {}),
              f"phase3a5 [{label}]: payload API vẫn công bố highlights.cachCuc")
        check("chinhTinhFamilies" not in (published.get("highlights") or {}),
              f"phase3a5 [{label}]: payload API vẫn công bố highlights.chinhTinhFamilies")
        check("cachCucSatTinh" not in (published.get("luuNien") or {}),
              f"phase3a5 [{label}]: payload API vẫn công bố cách cục lưu niên của detector cũ")
        check(all("cachCucSatTinh" not in (p or {}) for p in published.get("daiVan") or ()),
              f"phase3a5 [{label}]: payload API vẫn công bố cách cục đại vận của detector cũ")
        # Stripping must not touch the computed body other consumers share.
        check("cachCucSatTinh" in chart,
              f"phase3a5 [{label}]: _public_chart sửa thẳng vào thân lá số dùng chung")

    published = _api._public_chart(exemplar)  # noqa: SLF001
    block = published.get("patterns") or {}
    check(block.get("registryHash") == v2.MANIFEST.hash,
          "phase3a5: khối patterns của payload không mang hash registry V2 hiện hành")
    check(block.get("registryV1Hash") == pt.REGISTRY_MANIFEST.hash,
          "phase3a5: khối patterns phải công bố cả hash V1 để đối chiếu được")
    payload_claims = block.get("claims") or []
    check(len(payload_claims) == len(pattern_claims),
          f"phase3a5: payload công bố {len(payload_claims)} claim cách cục, tập đã duyệt có "
          f"{len(pattern_claims)}")
    approved_ids = {c.claim_id for c in pattern_claims}
    for record in payload_claims:
        check(record.get("claimId") in approved_ids,
              f"phase3a5: payload công bố claim {record.get('claimId')} không có trong tập đã duyệt")
        check(bool(record.get("factIds")),
              f"phase3a5: claim {record.get('claimId')} trong payload không truy được dữ kiện")
    check(len(block.get("sourcePending") or []) == len(v2.MANIFEST.pending_concept_ids),
          "phase3a5: payload không công bố đủ các concept chưa dựng dưới dạng từ chối")
    # And no name the payload *asserts* may be one the claim set does not license. The scan is over
    # the approved block only: the source-pending records are refusals, and a refusal has to name
    # what it refuses or an auditor cannot tell which definition is unlocked.
    blob = json.dumps(payload_claims, ensure_ascii=False)
    licensed = set(claims.approved_patterns(claim_set))
    for term in claims.all_watched_terms():
        if term in licensed:
            continue
        check(term not in blob,
              f"phase3a5: payload công bố tên cách {term!r} mà không có claim nào cấp phép")
    for record in block.get("sourcePending") or []:
        check(record.get("violationCode") == claims.VIOLATION_PATTERN_SOURCE_PENDING,
              "phase3a5: bản ghi treo nguồn trong payload không mang mã từ chối đúng")


def check_s2_pattern_definition_sources() -> None:
    """(34) Source Locking S2: a pattern *definition* needs a source that defines patterns.

    S1's finding was a category error — every shipped definition cites the star **placement**
    source, which supports "this star sits in this cell" and nothing about what a named structure
    is. These tests defend the ledger that records that, and every one of them is a way the ledger
    could quietly stop being evidence: a placement source counting anyway, a `VERIFIED` written
    without the chain that makes it verifiable, a partial geometry rounded up, a conflict resolved
    by preference, and — the one this track is most at risk of — detection moving while nobody was
    looking at it, because a provenance pass is not supposed to be able to.
    """
    import hashlib as _hashlib  # noqa: PLC0415
    import json as _json  # noqa: PLC0415

    from fate_reader import pattern_sources as ps  # noqa: PLC0415

    placement = synthesis.MODULES["star_placement_source"]["id"]
    scoped_placement = sources.LEGACY_MAP[placement][0]

    # --- A. A placement source may not satisfy a definition ---------------------------------------
    # Two refusals, and they are different: the umbrella id S1 retired is refused for everything,
    # and the scoped record that replaced it is refused for anything but placement. The registry
    # cites the first, so repointing it at the second would not fix the definition's provenance.
    for source_id in (placement, scoped_placement):
        try:
            ps.assert_scope(source_id, ps.SCOPE_PATTERN_DEFINITION)
            check(False, f"s2: {source_id} phải bị từ chối khi dùng làm nguồn định nghĩa cách cục")
        except ps.ScopeViolation:
            pass
    ps.assert_scope(scoped_placement, ps.SCOPE_STAR_PLACEMENT)  # its own scope still works
    check(ps.ScopeViolation is sources.ScopeViolation,
          "s2: phải dùng đúng một loại ScopeViolation với S1, không dựng hệ scope thứ hai")
    check(ps.SCOPE_PATTERN_DEFINITION in sources.SCOPES,
          "s2: scope định nghĩa cách cục phải nằm trong bảng scope của S1")
    try:
        ps.assert_scope("KHONG_KHAI_SCOPE_NAO", ps.SCOPE_PATTERN_DEFINITION)
        check(False, "s2: nguồn chưa khai scope phải bị TỪ CHỐI, không được mặc định cho qua")
    except ps.ScopeViolation:
        pass
    check(ps.SCOPE_PATTERN_DEFINITION not in ps.source_scopes(placement),
          "s2: nguồn an sao không được khai scope định nghĩa cách cục")

    findings = ps.scope_findings()
    check(len(findings) == len(patterns.DEFINITION_LIST),
          "s2: bản kiểm scope phải phủ hết registry cách cục")
    check(set(ps.unlicensed_pattern_ids()) == set(patterns.REGISTRY_MANIFEST.supported_pattern_ids),
          f"s2: đúng 13 cách được hỗ trợ đang trích nguồn không cấp phép nổi cho định nghĩa, đang "
          f"là {sorted(ps.unlicensed_pattern_ids())}")
    check(all(f["verdict"] == "NO_SOURCE" for f in findings
              if f["patternId"] in patterns.REGISTRY_MANIFEST.source_pending_pattern_ids),
          "s2: bốn cách treo nguồn phải được ghi là không trích nguồn nào")
    check(not any(f["canLicenseDefinition"] for f in findings),
          "s2: hiện chưa định nghĩa nào có nguồn đúng scope — nếu có thì phải là một thay đổi có review")

    # --- B. VERIFIED requires the whole chain ------------------------------------------------------
    good = dict(
        evidence_id="EV_TEST", pattern_id="SAT_PHA_THAM", proposition="mệnh đề",
        source_id="PATTERN_DEFINITION_ZWDS_QUANSHU_v1", title="t", author="a",
        edition="ấn bản X", publisher="p", publication_year="1990", page_or_section="§Cốt Tủy Phú",
        school="Tam Hợp", support=ps.SUPPORT_DIRECT, evidence_tier=ps.TIER_PRIMARY,
        reviewer_status=ps.REVIEW_VERIFIED, states_geometry=True,
    )
    ps.PatternDefinitionEvidence(**good)  # the complete chain is accepted
    for missing in ("edition", "page_or_section", "proposition", "school"):
        try:
            ps.PatternDefinitionEvidence(**{**good, missing: ""})
            check(False, f"s2: VERIFIED thiếu {missing} phải bị từ chối")
        except ValueError:
            pass
    for bad in ({"support": ps.SUPPORT_PARTIAL}, {"support": ps.SUPPORT_INDIRECT},
                {"evidence_tier": ps.TIER_TERTIARY}):
        try:
            ps.PatternDefinitionEvidence(**{**good, **bad})
            check(False, f"s2: VERIFIED với {bad} phải bị từ chối")
        except ValueError:
            pass
    try:
        ps.PatternDefinitionEvidence(**{**good, "source_id": placement,
                                        "reviewer_status": ps.REVIEW_NEEDS_REVIEW})
        check(False, "s2: không được ghi bằng chứng định nghĩa trích nguồn an sao")
    except ps.ScopeViolation:
        pass

    # --- C. Partial geometry can never reach VERIFIED ----------------------------------------------
    verified_evidence = ps.PatternDefinitionEvidence(**good)
    no_geometry = ps.PatternDefinitionEvidence(**{**good, "evidence_id": "EV_TEST_NG",
                                                  "states_geometry": False})
    stars_only = ps.PatternDefinitionAudit(
        pattern_id="SAT_PHA_THAM",
        sourced=ps.SourcedDefinition(
            pattern_id="SAT_PHA_THAM",
            required_stars=patterns.DEFINITIONS["SAT_PHA_THAM"].required_stars,
            geometry=ps.GEOM_STAR_FAMILY_ONLY),
        evidence=(no_geometry,))
    check(stars_only.status() != ps.DEF_VERIFIED,
          "s2: nguồn chỉ xác nhận bộ sao mà không nói hình học thì không được thành VERIFIED")
    check(stars_only.status() == ps.DEF_PARTIALLY_VERIFIED,
          f"s2: nguồn xác nhận một phần phải là PARTIALLY_VERIFIED, đang là {stars_only.status()}")

    # A complete, geometry-stating, verified record on a definition the engine implements the same
    # way *is* allowed to be VERIFIED — otherwise the ladder has no top and the gate proves nothing.
    full = ps.PatternDefinitionAudit(
        pattern_id="SAT_PHA_THAM",
        sourced=ps.SourcedDefinition(
            pattern_id="SAT_PHA_THAM",
            required_stars=patterns.DEFINITIONS["SAT_PHA_THAM"].required_stars,
            geometry=patterns.DEFINITIONS["SAT_PHA_THAM"].geometry_type,
            resident_policy=ps.CMP_MATCH, borrowed_policy=ps.CMP_MATCH, layer_scope=ps.CMP_MATCH),
        evidence=(verified_evidence,))
    check(full.status() == ps.DEF_VERIFIED,
          f"s2: chuỗi dẫn nguồn đầy đủ và khớp engine phải đạt VERIFIED, đang là {full.status()}")

    # --- D. A conflict cannot be resolved by preference --------------------------------------------
    conflicted = ps.PatternDefinitionAudit(
        pattern_id="SAT_PHA_THAM", sourced=full.sourced, evidence=(verified_evidence,),
        conflict_note="hai nguồn nói khác nhau")
    check(conflicted.status() == ps.DEF_SOURCE_CONFLICT,
          "s2: có xung đột nguồn thì không được thành VERIFIED, dù bằng chứng kia đầy đủ")
    reviewer_conflict = ps.PatternDefinitionAudit(
        pattern_id="SAT_PHA_THAM", sourced=full.sourced,
        evidence=(verified_evidence,
                  ps.PatternDefinitionEvidence(**{**good, "evidence_id": "EV_TEST_C",
                                                  "reviewer_status": ps.REVIEW_CONFLICT})))
    check(reviewer_conflict.status() == ps.DEF_SOURCE_CONFLICT,
          "s2: reviewer đánh dấu CONFLICT thì trạng thái phải là SOURCE_CONFLICT")

    # --- E. A source-pending cách gains no licence from S2 -----------------------------------------
    for pattern_id in patterns.REGISTRY_MANIFEST.source_pending_pattern_ids:
        check(not patterns.DEFINITIONS[pattern_id].supported,
              f"s2: {pattern_id} vẫn phải là chưa khóa nguồn — S2 không cấp phép quét")
        check(ps.AUDITS[pattern_id].status() != ps.DEF_VERIFIED,
              f"s2: {pattern_id} không được thành VERIFIED khi định nghĩa chưa có trong engine")
    check(hasattr(claims, "VIOLATION_PATTERN_SOURCE_PENDING"),
          "s2: cổng từ chối PatternClaim cho cách treo nguồn phải còn nguyên")

    # --- F/G. Detection did not move ---------------------------------------------------------------
    # Pinned to the pre-S2 freeze. S2 is a provenance track: if either of these moves, something in
    # the audit reached the engine, and the whole package is void.
    frozen_registry_hash = "5efc3edc44b4318a"
    frozen_definitions_digest = (
        "55b038f43b9449bc85a119993389e4908a3d23ddb9f6548ee176289154ab63f2")
    check(patterns.REGISTRY_MANIFEST.hash == frozen_registry_hash,
          f"s2: hash registry detection đã đổi ({patterns.REGISTRY_MANIFEST.hash} ≠ "
          f"{frozen_registry_hash}) — S2 không được đụng vào detection")
    digest = _hashlib.sha256(_json.dumps(
        [d.to_dict() for d in patterns.DEFINITION_LIST],
        ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    check(digest == frozen_definitions_digest,
          f"s2: định nghĩa cách cục đã đổi ({digest} ≠ {frozen_definitions_digest})")

    # --- H. No qualification enters through the ledger ---------------------------------------------
    payload = _json.dumps([ps.AUDITS[p].to_dict() for p in ps.audited_pattern_ids()],
                          ensure_ascii=False)
    for word in patterns.FORBIDDEN_QUALIFICATIONS:
        check(f'"{word}"' not in payload,
              f"s2: từ định phẩm {word} lọt vào bản ghi provenance — định phẩm là Phase 3B")
    check("qualification" not in payload.lower(),
          "s2: bản ghi provenance không được mang trường định phẩm nào")
    _, pattern_set = patterns.natal_reading_model(
        tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict())
    check(all(m.qualification_status == patterns.QUALIFICATION_NOT_EVALUATED
              for m in pattern_set.pattern_matches),
          "s2: mọi PatternMatch vẫn phải là NOT_EVALUATED")

    # --- I. Deterministic, and complete ------------------------------------------------------------
    check(ps.audit_hash() == ps.audit_hash(), "s2: audit hash không tất định")
    check(ps.summary() == ps.summary(), "s2: summary không tất định")
    check(not ps.missing_audits(),
          f"s2: còn cách chưa được audit: {list(ps.missing_audits())} — mọi mục registry phải có "
          f"bản ghi S2")
    check(len(ps.AUDITS) == len(patterns.DEFINITION_LIST),
          "s2: số bản ghi audit phải bằng số định nghĩa trong registry")
    for pattern_id, audit in ps.AUDITS.items():
        check(audit.status() in ps.DEF_STATES, f"s2: {pattern_id} có trạng thái lạ {audit.status()}")
        comparison = audit.comparison()
        check(comparison["overallStatus"] in ps.OVERALL_STATES,
              f"s2: {pattern_id} có overallStatus lạ {comparison['overallStatus']}")
        check(comparison["engineDefinition"]["requiredStars"]
              == list(patterns.DEFINITIONS[pattern_id].required_stars),
              f"s2: {pattern_id} — định nghĩa engine trong bản so sánh không khớp registry thật")
        for record in audit.evidence:
            check(ps.SCOPE_PATTERN_DEFINITION in ps.source_scopes(record.source_id),
                  f"s2: bằng chứng {record.evidence_id} trích nguồn ngoài scope định nghĩa")
            if record.evidence_tier == ps.TIER_TERTIARY:
                check(record.support == ps.SUPPORT_INDIRECT
                      and record.reviewer_status != ps.REVIEW_VERIFIED,
                      f"s2: {record.evidence_id} là nguồn không rõ xuất xứ nên chỉ được dùng để "
                      f"định vị nguồn gốc")
    # Editions are candidates, not a decision: nothing may be marked RECOMMENDED without the
    # metadata that would let a reviewer check it.
    for candidate in ps.EDITION_CANDIDATES:
        if candidate.recommendation == ps.EDITION_RECOMMENDED:
            check(bool(candidate.publisher and candidate.year and candidate.edition),
                  f"s2: ấn bản {candidate.candidate_id} được đề xuất mà thiếu metadata xuất bản")
def check_phase3b1_qualification() -> None:
    """(33) Phase 3B.1: the qualification socket exists, and it interprets nothing.

    Phase 3B0 counted the pattern-qualification rules this repository can cite to an edition and a
    page, and the count was zero. This phase builds the pipeline that a sourced rule will one day
    plug into — observations, unresolved ingredients, a rule contract, a finite effect vocabulary,
    an aggregate — and ships it with an **empty** rule registry.

    That combination is the thing worth testing. Infrastructure with no doctrine is exactly the
    state in which doctrine is easiest to invent by accident: a Miếu becomes SUPPORTS_PATTERN, a Hóa
    Kỵ becomes WEAKENS_PATTERN, two modifiers cancel, and a cát/sát tally appears — none of it with a
    source, all of it indistinguishable afterwards from something that was read in a book. So every
    one of those fourteen shortcuts is attempted here and has to raise.

    The opposite failure is tested too: a socket that refuses everything is not a socket. A synthetic
    VERIFIED rule is pushed through the same path and must produce a real effect, so "no effects" is
    proven to be a statement about the sources available and not about broken plumbing.
    """
    import dataclasses  # noqa: PLC0415

    from fate_reader import patterns as pt, qualification as q  # noqa: PLC0415

    zyzy = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    corpus = [(f"{d}/{m}/{y} {h}h {g}", tuvi.build_chart(d, m, y, h, g, v).to_dict())
              for d, m, y, h, g, v in CASES] + [("6/5/1987 10h nữ", zyzy)]

    _, pattern_set = pt.natal_reading_model(zyzy)
    families = (canon.canonical_facts(zyzy) or {}).get("families") or {}
    qual_set = q.natal_qualification_set(zyzy, pattern_set)

    def killed(name: str, call, expected) -> None:
        """A mutation is killed when the code raises the *named* error, not any error."""
        try:
            call()
        except expected:
            return
        except Exception as exc:  # noqa: BLE001 — a wrong error is a wrong test, and must say so
            check(False, f"phase3b1: mutation {name} bị chặn nhầm chỗ ({type(exc).__name__}: {exc})")
            return
        check(False, f"phase3b1: mutation {name} không bị bắt")

    # --- A. Regression: detection did not move ------------------------------------------------------
    check(pt.REGISTRY_MANIFEST.hash == "5efc3edc44b4318a",
          f"phase3b1: registry cách cục đã đổi ({pt.REGISTRY_MANIFEST.hash}) — 3B.1 chỉ thêm hạ tầng "
          f"định phẩm, không được chạm vào phát hiện")
    before = pt.natal_reading_model(zyzy)[1]
    q.natal_qualification_set(zyzy, before)
    after = pt.natal_reading_model(zyzy)[1]
    q.assert_detection_unchanged(before, after)
    check(json.dumps(before.to_dict(), sort_keys=True, ensure_ascii=False)
          == json.dumps(after.to_dict(), sort_keys=True, ensure_ascii=False),
          "phase3b1: PatternMatch outputs đã đổi sau khi chạy định phẩm")
    # …and the production narrative's own input is byte-identical either side of the pass.
    brief_before = _chart_brief(zyzy)
    q.natal_qualification_set(zyzy)
    check(_chart_brief(zyzy) == brief_before,
          "phase3b1: brief sản xuất đổi sau khi chạy định phẩm — phase này phải là audit thuần")
    check(all(term not in brief_before for term in
              ("QualificationEffect", "SUPPORTS_PATTERN", "WEAKENS_PATTERN", "ObservedPattern")),
          "phase3b1: từ vựng định phẩm đã rò vào brief người đọc")

    # --- B. Observations: real facts, no invented ones ------------------------------------------------
    index = {str(f.get("factId")) for facts in families.values() for f in facts or ()}
    check(len(qual_set.observed) > 0, "phase3b1: lá số mẫu phải quan sát được nguyên liệu nào đó")
    seen_types = set()
    for ingredient in qual_set.observed:
        seen_types.add(ingredient.ingredient_type)
        check(ingredient.ingredient_type in q.INGREDIENT_TYPES,
              f"phase3b1: loại nguyên liệu lạ {ingredient.ingredient_type}")
        for fact_id in ingredient.fact_ids:
            check(fact_id in index,
                  f"phase3b1: {ingredient.ingredient_id} dựng trên dữ kiện không có thật: {fact_id}")
        check(ingredient.layer_signature == pattern_set.layer_signature,
              f"phase3b1: {ingredient.ingredient_id} mang lớp khác bộ cách cục")
        check(ingredient.observation_status == q.OBSERVED,
              f"phase3b1: {ingredient.ingredient_id} không còn là quan sát thuần")
        owner = pattern_set.by_id.get(ingredient.pattern_match_id)
        check(owner is not None,
              f"phase3b1: {ingredient.ingredient_id} không truy về PatternMatch nào")
        if owner is not None:
            branches = {int(r.branch_id) for r in owner.affected_palace_refs}
            for ref in ingredient.palace_refs:
                check(int(ref.get("branchId", -1)) in branches,
                      f"phase3b1: {ingredient.ingredient_id} trỏ vào cung ngoài cách")
    for kind in (q.ING_STAR_BRIGHTNESS, q.ING_TRANSFORMATION, q.ING_VOID, q.ING_FLANK):
        check(kind in seen_types,
              f"phase3b1: lá số mẫu phải quan sát được {kind} thì bài kiểm tra mới chứng minh gì")
    brightness = [i for i in qual_set.observed if i.ingredient_type == q.ING_STAR_BRIGHTNESS]
    for ingredient in brightness:
        check(bool(ingredient.detail.get("brightness")),
              f"phase3b1: {ingredient.ingredient_id} là quan sát độ sáng mà không mang độ sáng")

    # --- C. No effect without a rule, and nothing silently dropped -------------------------------------
    check(qual_set.effects == (), "phase3b1: có QualificationEffect trong khi chưa có quy tắc nào")
    accounted = {u.observed_ingredient_id for u in qual_set.unresolved}
    check(accounted == {i.ingredient_id for i in qual_set.observed},
          "phase3b1: có nguyên liệu quan sát được không được ghi là chưa giải quyết")
    for record in qual_set.unresolved:
        check(record.reason in q.UNRESOLVED_REASONS,
              f"phase3b1: lý do lạ {record.reason}")
        check(record.reason == q.UNRESOLVED_NO_APPROVED_RULE,
              f"phase3b1: registry rỗng thì mọi lý do phải là NO_APPROVED_RULE, thấy {record.reason}")
        check(bool(record.candidate_rule_family),
              f"phase3b1: {record.ingredient_id} không nói họ quy tắc nào sẽ giải quyết nó")

    # --- D. The registry is, and stays, empty of executable rules -------------------------------------
    manifest = q.registry_manifest()
    check(manifest["executable_verified_rules"] == [],
          f"phase3b1: registry đã có quy tắc chạy được: {manifest['executable_verified_rules']}")
    check(manifest["defined_rules"] == [],
          f"phase3b1: Phase 3B0 đếm được 0 quy tắc định phẩm có nguồn; registry đang khai "
          f"{manifest['defined_rules']} — nếu thật sự có quy tắc đã VERIFIED thì phải dừng lại và "
          f"báo cáo, không bật im lặng")
    check(q.executable_rules() == (), "phase3b1: executable_rules() không rỗng")
    check(q.FAKE_NEUTRAL_EFFECT not in q.EFFECT_TYPES,
          "phase3b1: NO_DOCUMENTED_EFFECT nằm trong từ vựng tác động")
    for word in ("GOOD", "BAD", "LUCKY", "UNLUCKY", "RICH", "POOR"):
        check(word not in q.EFFECT_TYPES, f"phase3b1: từ vựng tác động chứa phán xét {word}")

    # --- E. Status: SOURCE_PENDING or NOT_APPLICABLE, never a verdict ----------------------------------
    for qual in qual_set.qualifications:
        check(qual.qualification_status in q.QUALIFICATION_STATUSES,
              f"phase3b1: {qual.pattern_id} mang trạng thái {qual.qualification_status}")
        match = pattern_set.by_id[qual.pattern_match_id]
        if match.completeness in (pt.COMPLETE, pt.PARTIAL) and qual.observed_ingredient_ids:
            check(qual.qualification_status == q.QUAL_SOURCE_PENDING,
                  f"phase3b1: {qual.pattern_id} có nguyên liệu nhưng không phải SOURCE_PENDING")
        if match.completeness == pt.ABSENT:
            check(qual.qualification_status == q.QUAL_NOT_APPLICABLE,
                  f"phase3b1: cách ABSENT {qual.pattern_id} lại có việc để định phẩm")
    dumped = json.dumps(qual_set.to_dict(), ensure_ascii=False)
    for verdict in ("QUALIFIED", "WEAKENED", "MIXED", "NO_DOCUMENTED_EFFECT"):
        check(f'"{verdict}"' not in dumped,
              f"phase3b1: kết quả có chứa {verdict} — Phase 3B.1 chưa được phép kết luận")

    # --- The socket does work: a VERIFIED rule produces a real effect ----------------------------------
    live_match = next(m for m in pattern_set.pattern_matches
                      if any(i.ingredient_type == q.ING_STAR_BRIGHTNESS
                             and i.pattern_match_id == m.pattern_match_id
                             for i in qual_set.observed))
    live_ingredients = tuple(i for i in qual_set.observed
                             if i.pattern_match_id == live_match.pattern_match_id
                             and i.ingredient_type == q.ING_STAR_BRIGHTNESS)
    verified = q.PatternQualificationRule(
        rule_id="TEST_RULE_BRIGHTNESS_v1", version="1.0",
        pattern_scope=(live_match.pattern_id,), ingredient_type=q.ING_STAR_BRIGHTNESS,
        conditions={"brightness": "MIEU"}, allowed_layers=(live_match.layer_signature,),
        effect_type=q.EFFECT_SUPPORTS, source_ids=("TEST_SOURCE_v1",),
        authority=q.AUTHORITY_SOURCE_LOCKED, source_status=q.RULE_SOURCE_VERIFIED,
        test_oracle_id="TEST_ORACLE_1")
    effect = q.apply_rule(verified, live_match, live_ingredients)
    check(effect.effect_type == q.EFFECT_SUPPORTS and bool(effect.source_ids),
          "phase3b1: quy tắc đã khóa nguồn vẫn không sinh được tác động — socket hỏng, "
          "và 'không có tác động nào' sẽ là một câu nói về đường ống chứ không phải về nguồn")
    with_rule = q.evaluate(pattern_set, families, rules=(verified,))
    check(len(with_rule.effects) >= 1,
          "phase3b1: evaluate() không chạy quy tắc đã khóa nguồn")
    check(all(e.rule_id == verified.rule_id for e in with_rule.effects),
          "phase3b1: tác động sinh ra không truy về quy tắc đã cấp phép")
    q.assert_detection_unchanged(pattern_set, pt.natal_reading_model(zyzy)[1])

    # --- F..N. The fourteen mutations ------------------------------------------------------------------
    star_fact = next(f for f in families[canon.FAMILY_STAR_POSITION]
                     if (f.get("detail") or {}).get("brightness"))
    brightness_ing = live_ingredients[0]

    def bare_effect(effect_type: str, rule_id: str = ""):
        return lambda: q.QualificationEffect(
            effect_id="EFFECT:mutation", pattern_match_id=live_match.pattern_match_id,
            rule_id=rule_id, input_ingredient_ids=(brightness_ing.ingredient_id,),
            input_fact_ids=brightness_ing.fact_ids, effect_type=effect_type,
            source_ids=("TEST_SOURCE_v1",), layer_signature=live_match.layer_signature)

    # M1 / M2 — brightness decides for itself. Miếu is a grade, not a verdict.
    killed("M1 (Miếu tự sinh SUPPORTS_PATTERN)", bare_effect(q.EFFECT_SUPPORTS),
           q.QualificationDoctrineLeak)
    killed("M2 (Hãm tự sinh WEAKENS_PATTERN)", bare_effect(q.EFFECT_WEAKENS),
           q.QualificationDoctrineLeak)
    # M3 / M4 — tứ hóa decides for itself. That the mapping is sourced does not source its effect.
    hoa = next(i for i in qual_set.observed if i.ingredient_type == q.ING_TRANSFORMATION)
    killed("M3 (Hóa Lộc tự sinh SUPPORTS_PATTERN)", lambda: q.QualificationEffect(
        effect_id="EFFECT:mutation", pattern_match_id=hoa.pattern_match_id, rule_id="",
        input_ingredient_ids=(hoa.ingredient_id,), input_fact_ids=hoa.fact_ids,
        effect_type=q.EFFECT_SUPPORTS, source_ids=("WANG_TINGZHI_ZHONGZHOU_v1.0",),
        layer_signature=hoa.layer_signature), q.QualificationDoctrineLeak)
    killed("M4 (Hóa Kỵ tự sinh WEAKENS_PATTERN)", lambda: q.QualificationEffect(
        effect_id="EFFECT:mutation", pattern_match_id=hoa.pattern_match_id, rule_id="",
        input_ingredient_ids=(hoa.ingredient_id,), input_fact_ids=hoa.fact_ids,
        effect_type=q.EFFECT_WEAKENS, source_ids=("WANG_TINGZHI_ZHONGZHOU_v1.0",),
        layer_signature=hoa.layer_signature), q.QualificationDoctrineLeak)
    # M5 — Triệt breaks the cách. A placement source is not a qualification source.
    void = next(i for i in qual_set.observed if i.ingredient_type == q.ING_VOID)
    killed("M5 (Triệt tự phá cách)", lambda: q.QualificationEffect(
        effect_id="EFFECT:mutation", pattern_match_id=void.pattern_match_id, rule_id="",
        input_ingredient_ids=(void.ingredient_id,), input_fact_ids=void.fact_ids,
        effect_type=q.EFFECT_WEAKENS, source_ids=("FR_TUAN_TRIET_MODIFIER_v2.0",),
        layer_signature=void.layer_signature), q.QualificationDoctrineLeak)
    # M6 — a generic cát/sát tally, in a condition and in an observation's own detail.
    killed("M6a (điểm cát/sát trong điều kiện quy tắc)", lambda: q.PatternQualificationRule(
        rule_id="TEST_RULE_SCORE", version="1.0", pattern_scope=(), ingredient_type=q.ING_VOID,
        conditions={"benefic_count": 2, "malefic_count": 1}, allowed_layers=("NATAL",),
        effect_type=q.EFFECT_WEAKENS, source_ids=(), authority=q.AUTHORITY_SOURCE_PENDING,
        source_status=q.RULE_SOURCE_PENDING), q.QualificationScoreLeak)
    killed("M6b (điểm số trong quan sát)", lambda: dataclasses.replace(
        brightness_ing, detail={"brightness": "Miếu", "score": 3}), q.QualificationScoreLeak)
    killed("M6c (thang điểm lồng sâu)", lambda: q.reject_scoring(
        "mutation", {"a": {"b": [{"strength": "cao"}]}}), q.QualificationScoreLeak)
    # M7 — two effects cancel with nothing named saying they may.
    killed("M7a (chính sách triệt tiêu tự đặt)",
           lambda: q.resolve_conflicts((), policy="CANCEL_OPPOSITES"),
           q.QualificationDoctrineLeak)
    pending_precedence = q.PatternQualificationRule(
        rule_id="TEST_RULE_PRECEDENCE", version="1.0", pattern_scope=(),
        ingredient_type=q.ING_STAR_BRIGHTNESS, conditions={}, allowed_layers=("NATAL",),
        effect_type=q.EFFECT_CREATES_TENSION, source_ids=(),
        authority=q.AUTHORITY_SOURCE_PENDING, source_status=q.RULE_SOURCE_PENDING)
    killed("M7b (thứ tự ưu tiên chưa khóa nguồn)",
           lambda: q.resolve_conflicts((), precedence_rule=pending_precedence),
           q.QualificationSourceLeak)
    killed("M7c (conflict_policy ngoài từ vựng)", lambda: q.PatternQualificationRule(
        rule_id="TEST_RULE_POLICY", version="1.0", pattern_scope=(),
        ingredient_type=q.ING_VOID, conditions={}, allowed_layers=("NATAL",),
        effect_type=q.EFFECT_WEAKENS, source_ids=("TEST_SOURCE_v1",),
        authority=q.AUTHORITY_SOURCE_LOCKED, source_status=q.RULE_SOURCE_VERIFIED,
        conflict_policy="HIGHEST_AUTHORITY_WINS", test_oracle_id="TEST_ORACLE_2"),
        q.QualificationDoctrineLeak)
    # M8 / M9 — a rule that is not source-locked runs anyway.
    pending_rule = dataclasses.replace(verified, rule_id="TEST_RULE_PENDING", source_ids=(),
                                       authority=q.AUTHORITY_SOURCE_PENDING,
                                       source_status=q.RULE_SOURCE_PENDING, test_oracle_id="")
    conflict_rule = dataclasses.replace(verified, rule_id="TEST_RULE_CONFLICT", source_ids=(),
                                        authority=q.AUTHORITY_SOURCE_PENDING,
                                        source_status=q.RULE_SOURCE_CONFLICT, test_oracle_id="")
    killed("M8 (quy tắc SOURCE_PENDING chạy)",
           lambda: q.apply_rule(pending_rule, live_match, live_ingredients),
           q.QualificationSourceLeak)
    killed("M9 (quy tắc SOURCE_CONFLICT chạy)",
           lambda: q.apply_rule(conflict_rule, live_match, live_ingredients),
           q.QualificationSourceLeak)
    for rule, reason in ((pending_rule, q.UNRESOLVED_SOURCE_PENDING),
                         (conflict_rule, q.UNRESOLVED_SOURCE_CONFLICT)):
        blocked = q.evaluate(pattern_set, families, rules=(rule,))
        check(blocked.effects == (),
              f"phase3b1: {rule.rule_id} không chạy được nhưng evaluate() vẫn sinh tác động")
        by_id = {i.ingredient_id: i.ingredient_type for i in blocked.observed}
        reasons = {u.reason for u in blocked.unresolved
                   if by_id.get(u.observed_ingredient_id) == q.ING_STAR_BRIGHTNESS}
        check(reasons == {reason},
              f"phase3b1: {rule.rule_id} phải làm nguyên liệu mang lý do {reason}, thấy {reasons}")
    # M10 — the decade's or the year's hóa qualifies a natal cách.
    other_layer = next(f for f in families[canon.FAMILY_TRANSFORMATION]
                       if q.fact_layer(f) not in ("", pattern_set.layer_signature))
    refs = {int(r.branch_id): [r.to_dict()] for r in live_match.affected_palace_refs}
    killed("M10a (hóa khác lớp thành nguyên liệu)",
           lambda: q._ingredient(live_match, q.ING_TRANSFORMATION, other_layer,  # noqa: SLF001
                                 pattern_set.snapshot_id, refs),
           q.QualificationLayerLeak)
    cross = dataclasses.replace(brightness_ing, layer_signature="DECADE#3")
    killed("M10b (nguyên liệu khác lớp đi qua quy tắc)",
           lambda: q.apply_rule(verified, live_match, (cross,)), q.QualificationLayerLeak)
    tx_by_id = {str(f.get("factId")): f for f in families.get(canon.FAMILY_TRANSFORMATION, [])}
    for ingredient in qual_set.observed:
        if ingredient.ingredient_type != q.ING_TRANSFORMATION:
            continue
        fact = tx_by_id.get(ingredient.fact_ids[0])
        check(fact is not None and q.fact_layer(fact) == pattern_set.layer_signature,
              f"phase3b1: bộ quan sát đã nuốt một hóa của lớp khác: {ingredient.ingredient_id}")
    # M11 — qualification moves a completeness verdict.
    complete_match = next(m for m in pattern_set.pattern_matches if m.completeness == pt.COMPLETE)
    mutated = dataclasses.replace(
        pattern_set,
        pattern_matches=tuple(
            dataclasses.replace(m, completeness=pt.PARTIAL,
                                missing_requirements=({"kind": pt.MISSING_STAR, "star": "X"},))
            if m.pattern_id == complete_match.pattern_id else m
            for m in pattern_set.pattern_matches))
    killed("M11 (định phẩm đổi completeness)",
           lambda: q.assert_detection_unchanged(pattern_set, mutated), q.DetectionMutation)
    # M12 — an ingredient nobody can explain is quietly dropped.
    killed("M12 (nguyên liệu bị bỏ im lặng)", lambda: q.PatternQualificationSet(
        snapshot_id=qual_set.snapshot_id, layer_signature=qual_set.layer_signature,
        observed=(brightness_ing,), unresolved=(), effects=(), qualifications=()),
        q.QualificationDoctrineLeak)
    # M13 — the honest-looking lie: "we know it does nothing".
    killed("M13a (NO_DOCUMENTED_EFFECT thành tác động)",
           bare_effect(q.FAKE_NEUTRAL_EFFECT, rule_id="TEST_RULE_BRIGHTNESS_v1"),
           q.QualificationDoctrineLeak)
    killed("M13b (NO_DOCUMENTED_EFFECT thành quy tắc)", lambda: q.PatternQualificationRule(
        rule_id="TEST_RULE_NEUTRAL", version="1.0", pattern_scope=(),
        ingredient_type=q.ING_VOID, conditions={}, allowed_layers=("NATAL",),
        effect_type=q.FAKE_NEUTRAL_EFFECT, source_ids=("TEST_SOURCE_v1",),
        authority=q.AUTHORITY_SOURCE_LOCKED, source_status=q.RULE_SOURCE_VERIFIED,
        test_oracle_id="TEST_ORACLE_3"), q.QualificationDoctrineLeak)
    # M14 — a user-facing quality claim. Removed by the 3A.5 gate, and now also counted.
    claim_set = claims.build(zyzy)
    quality_line = "Lá số có Sát Phá Tham rất mạnh."
    codes = {v["code"] for v in claims.audit_document([quality_line], claim_set)}
    check(claims.VIOLATION_PATTERN_QUALITY in codes,
          "phase3b1: câu định phẩm cách cục không còn bị cổng 3A.5 chặn")
    incidents = q.narrative_incidents(quality_line, qual_set)
    check(len(incidents) == 1
          and incidents[0]["code"] == q.INCIDENT_UNLICENSED_QUALIFICATION,
          f"phase3b1: mutation M14 (định phẩm ra bản đọc) không được ghi nhận: {incidents}")
    check(not q.narrative_incidents("Cung Mệnh có Tử Vi toạ thủ.", qual_set),
          "phase3b1: cảnh báo giả trên câu không định phẩm cách nào")
    from fate_reader import api as fr_api  # noqa: PLC0415

    gated = fr_api._pattern_gate(  # noqa: SLF001 — the gate is the thing under test
        [{"title": "Sự nghiệp", "text": f"{quality_line}\nCung Mệnh có Tử Vi toạ thủ."}], zyzy)
    check("rất mạnh" not in gated[0]["text"],
          "phase3b1: cổng xuất bản để lọt mệnh đề định phẩm chưa có quy tắc")
    check("Cung Mệnh có Tử Vi toạ thủ." in gated[0]["text"],
          "phase3b1: cổng xuất bản xoá cả câu vô hại — xóa câu không được là cơ chế chính")

    # --- O. Clean room: two fresh runs, one answer -------------------------------------------------
    for label, chart in corpus:
        first = q.natal_qualification_set(chart)
        second = q.natal_qualification_set(chart)
        check(first.hash == second.hash,
              f"phase3b1: {label} — hai lần chạy cho hai kết quả hạ tầng định phẩm khác nhau")
        check(first.effects == () and q.executable_rules() == (),
              f"phase3b1: {label} — sinh ra tác động trong khi registry chưa có quy tắc nào")
        counts = first.counts()
        check(counts["unresolvedIngredients"] == counts["observedIngredients"],
              f"phase3b1: {label} — {counts['observedIngredients']} quan sát nhưng chỉ "
              f"{counts['unresolvedIngredients']} được ghi là chưa giải quyết")
        for qual in first.qualifications:
            check(qual.qualification_status in q.QUALIFICATION_STATUSES,
                  f"phase3b1: {label} — {qual.pattern_id}: {qual.qualification_status}")
        q.assert_detection_unchanged(pt.natal_reading_model(chart)[1],
                                     pt.natal_reading_model(chart)[1])

    # --- §12/§13: what this phase was told not to touch ---------------------------------------------
    check(len(pt.REGISTRY_MANIFEST.source_pending_pattern_ids) == 4,
          "phase3b1: bốn cách treo nguồn (Cự Nhật, Nhật Nguyệt, Phủ Tướng, Lộc Quyền Khoa) đã đổi")
    for pending_id in pt.REGISTRY_MANIFEST.source_pending_pattern_ids:
        check(pending_id not in {qual.pattern_id for qual in qual_set.qualifications},
              f"phase3b1: cách treo nguồn {pending_id} đã được đưa vào định phẩm")
    source = (Path(__file__).resolve().parents[1] / "fate_reader" / "qualification.py").read_text(
        encoding="utf-8")
    for taboo in ("CAT_TINH", "SAT_TINH", "benefic_count =", "malefic_count ="):
        check(taboo not in source,
              f"phase3b1: module định phẩm tự dựng phân loại cát/sát ({taboo})")


def check_s25_pattern_ontology() -> None:
    """(35) Source Locking S2.5: a design phase, and the two ways one goes wrong.

    A design phase fails in exactly two directions. It can **touch production** — and then it was
    not a design phase, it was an unreviewed change wearing one's clothes; the V1 registry hash and
    the shadow evaluator's reachability are pinned for that. Or it can **decide nothing** — a
    package of categories that renames the problem, a "product decision required" with no
    recommendation attached, a migration map with holes in it. Both are tested here, and the second
    is the one that looks like work.

    The ontology's own invariants are the third thing: a family must never be detectable as one
    pattern, a palace state must never masquerade as a named one, and no definition may be the
    union of two schools — which is the shape a disagreement takes when someone wants it to go away.
    """
    import json as _json  # noqa: PLC0415

    from fate_reader import pattern_ontology as po  # noqa: PLC0415

    concepts = po.v1_concept_ids()

    # --- B/C. Production is untouched --------------------------------------------------------------
    check(patterns.REGISTRY_MANIFEST.hash == "5efc3edc44b4318a",
          f"s2.5: hash registry V1 đã đổi ({patterns.REGISTRY_MANIFEST.hash}) — design phase không "
          f"được chạm vào detection")
    check(po.REGISTRY_V2_ID.endswith("-DRAFT"),
          "s2.5: registry V2 phải mang nhãn DRAFT")
    check(po.REGISTRY_V2_ID != f"{patterns.REGISTRY_ID}@{patterns.REGISTRY_VERSION}",
          "s2.5: draft V2 không được trùng id với registry đang chạy")

    # --- D. The shadow evaluator cannot reach production --------------------------------------------
    # A shadow that production can import is not a shadow. Checked by reading the package rather
    # than by trusting the import graph to stay this way.
    package = Path(__file__).resolve().parents[1] / "fate_reader"
    for path in sorted(package.glob("*.py")):
        if path.name in ("pattern_ontology.py", "pattern_ontology_records.py"):
            continue
        body = path.read_text(encoding="utf-8")
        check("pattern_ontology" not in body,
              f"s2.5: {path.name} nhắc tới pattern_ontology — shadow evaluator phải nằm ngoài "
              f"đường chạy của sản phẩm")
    check("import" in (package / "pattern_ontology.py").read_text(encoding="utf-8"),
          "s2.5: không đọc được module ontology")

    # --- E. Every V1 concept has exactly one decision and one migration -----------------------------
    check(not po.missing_decisions(),
          f"s2.5: còn concept chưa có quyết định: {list(po.missing_decisions())}")
    check(not po.missing_migrations(),
          f"s2.5: còn concept chưa có migration: {list(po.missing_migrations())}")
    check(len(po.CONCEPT_DECISIONS) == len(concepts) == 17,
          f"s2.5: phải có đúng 17 quyết định, đang là {len(po.CONCEPT_DECISIONS)}")

    # --- F/G/H. Every draft entry declares what it is ----------------------------------------------
    for entry in po.V2_DRAFT:
        check(entry.ontology_type in po.ONTOLOGY_TYPES,
              f"s2.5: {entry.pattern_id} không khai ontology_type hợp lệ")
        if entry.ontology_type != po.PATTERN_FAMILY:
            check(entry.variant_id in po.VARIANTS,
                  f"s2.5: {entry.pattern_id} không khai biến thể doctrine")
            check(bool(entry.school),
                  f"s2.5: {entry.pattern_id} không khai trường phái")
        check(entry.decision_status in po.DECISION_STATES,
              f"s2.5: {entry.pattern_id} có decision_status lạ")
        # H: a union of schools is what a disagreement looks like when someone wants it gone.
        schools = [s for s in po.VARIANT_SCHOOLS.values() if s and s in entry.school]
        check(len(schools) <= 1,
              f"s2.5: {entry.pattern_id} mang nhiều trường phái trong một định nghĩa")
    for concept in concepts:
        for entry in [e for e in po.V2_DRAFT if e.migration_from_v1 == concept]:
            check(entry.pattern_id != concept or concept in ("CU_NHAT", "NHAT_NGUYET"),
                  f"s2.5: {entry.pattern_id} tái dùng id V1 dù ngữ nghĩa đã đổi")

    # A union definition must be refused at construction, not merely absent from the draft.
    try:
        po.PatternDefinitionVariant(
            pattern_id="X", variant_id=po.VARIANT_CLASSICAL, ontology_type=po.NAMED_PATTERN,
            display_name_vi="X", school="")
        check(False, "s2.5: định nghĩa không khai trường phái phải bị từ chối")
    except po.OntologyError:
        pass
    try:
        po.PatternDefinitionVariant(
            pattern_id="X", variant_id=po.VARIANT_CLASSICAL, ontology_type=po.NAMED_PATTERN,
            display_name_vi="X", school="s", required_transformations=("HOA_LOC",))
        check(False, "s2.5: định nghĩa dùng tứ hóa mà không phải TRANSFORMATION_PATTERN phải bị từ chối")
    except po.OntologyError:
        pass

    # --- I. A family is never one pattern ----------------------------------------------------------
    for family_id in ("CU_NHAT", "NHAT_NGUYET"):
        decision = po.CONCEPT_DECISIONS[family_id]
        check(decision.ontology_type == po.PATTERN_FAMILY,
              f"s2.5: {family_id} phải là PATTERN_FAMILY")
        entries = [e for e in po.V2_DRAFT if e.pattern_id == family_id]
        check(all(e.ontology_type == po.PATTERN_FAMILY for e in entries),
              f"s2.5: {family_id} vẫn còn một định nghĩa dò được như một cách")
        check(len(decision.new_pattern_ids) >= 2,
              f"s2.5: {family_id} là họ thì phải nêu các cách con")

    # --- J. A palace state may not masquerade as a named pattern -----------------------------------
    vcd = po.CONCEPT_DECISIONS["VO_CHINH_DIEU"]
    check(vcd.ontology_type == po.PALACE_STATE and vcd.action == po.ACTION_SPLIT,
          "s2.5: vô chính diệu phải được tách thành trạng thái cung và cách có tên")
    ids = {e.pattern_id: e for e in po.V2_DRAFT if e.migration_from_v1 == "VO_CHINH_DIEU"}
    check("PALACE_VO_CHINH_DIEU" in ids and "MENH_VO_CHINH_DIEU" in ids,
          "s2.5: phải có đủ hai id sau khi tách vô chính diệu")
    check(ids["PALACE_VO_CHINH_DIEU"].ontology_type == po.PALACE_STATE,
          "s2.5: PALACE_VO_CHINH_DIEU phải là PALACE_STATE")
    check(ids["MENH_VO_CHINH_DIEU"].ontology_type == po.NAMED_PATTERN,
          "s2.5: MENH_VO_CHINH_DIEU phải là NAMED_PATTERN")
    check("VO_CHINH_DIEU" not in {e.pattern_id for e in po.V2_DRAFT},
          "s2.5: id cũ không được tái dùng khi nghĩa đã đổi")

    # --- K. A transformation pattern declares its tứ hóa school ------------------------------------
    check(po.SCHOOL_POLICY.get("policyId") == "TRANSFORMATION_PATTERN_MUST_USE_ACTIVE_TU_HOA_SCHOOL",
          "s2.5: phải có chính sách tương tác tứ hóa")
    for entry in po.V2_DRAFT:
        if entry.ontology_type == po.TRANSFORMATION_PATTERN:
            check(bool(entry.required_transformations),
                  f"s2.5: {entry.pattern_id} là TRANSFORMATION_PATTERN mà không nêu hóa nào")
            check(bool(entry.blocking_prerequisite),
                  f"s2.5: {entry.pattern_id} phải nói rõ vì sao chưa dựng được (Phase 3A cấm tứ hóa)")

    # --- Product decisions actually decide ----------------------------------------------------------
    check(len(po.PRODUCT_DECISIONS) >= 8,
          f"s2.5: phải trả lời hết các câu hỏi sản phẩm, đang có {len(po.PRODUCT_DECISIONS)}")
    for decision in po.PRODUCT_DECISIONS:
        check(len(decision.options) >= 2,
              f"s2.5: {decision.decision_id} phải nêu ít nhất hai lựa chọn")
        check(len(decision.evidence_for_each_option) == len(decision.options),
              f"s2.5: {decision.decision_id} thiếu bằng chứng cho một lựa chọn")
        if decision.confidence == po.CONFIDENCE_NONE:
            check(not decision.recommended_option,
                  f"s2.5: {decision.decision_id} NO_RECOMMENDATION mà vẫn chọn sẵn")
        else:
            check(decision.recommended_option in decision.options,
                  f"s2.5: {decision.decision_id} phải khuyến nghị một lựa chọn có thật")
            check(bool(decision.recommendation_reason.strip()),
                  f"s2.5: {decision.decision_id} khuyến nghị mà không nêu lý do")
    check(bool(po.EDITION_DECISION.get("recommendation")),
          "s2.5: phải trả lời rõ về ấn bản")
    check(po.EDITION_DECISION.get("physicalVerificationRequired") is True,
          "s2.5: chưa cầm bản in thì không được coi là đã xác minh")

    # --- L. Deterministic, and the shadow really is a shadow ---------------------------------------
    check(po.design_hash() == po.design_hash(), "s2.5: design hash không tất định")
    zyzy = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    _, pattern_set = patterns.natal_reading_model(zyzy)
    before = _json.dumps(pattern_set.to_dict(), ensure_ascii=False, sort_keys=True)
    rows = po.shadow_evaluate(zyzy, pattern_set)
    after = _json.dumps(pattern_set.to_dict(), ensure_ascii=False, sort_keys=True)
    check(before == after, "s2.5: shadow evaluator đã làm thay đổi PatternMatch — nó phải chỉ đọc")
    check(rows == po.shadow_evaluate(zyzy, pattern_set), "s2.5: shadow evaluator không tất định")
    check(bool(rows), "s2.5: shadow evaluator không mô phỏng được gì")
    for row in rows:
        check(row["transition"] in po.TRANSITIONS,
              f"s2.5: chuyển trạng thái lạ {row['transition']}")
    # The corpus may price a proposal; it may never choose one. A retirement that the corpus would
    # have argued against is exactly the case that proves the rule is being followed.
    retired = {r["patternIdV2"] for r in rows if r["transition"] == po.TRANSITION_RETIRED}
    check("SAT_PHA_THAM_FAMILY" in retired,
          "s2.5: Sát Phá Tham phải được hạ khỏi pattern engine dù nó là cách hay xuất hiện nhất")

    # --- No qualification, still --------------------------------------------------------------------
    payload = _json.dumps([po.CONCEPT_DECISIONS[c].to_dict() for c in concepts]
                          + [e.to_dict() for e in po.V2_DRAFT], ensure_ascii=False)
    for word in patterns.FORBIDDEN_QUALIFICATIONS:
        check(f'"{word}"' not in payload,
              f"s2.5: từ định phẩm {word} lọt vào gói quyết định")


def check_s26_pattern_semantic_correction() -> None:
    """(36) Source Locking S2.6: the ontology stops being a proposal.

    S2.5 was a design phase and its whole discipline was *not touching production*. S2.6 is the
    opposite phase, and it therefore fails in the opposite directions. It can **change too little** —
    a V2 registry that exists beside V1 while the narrative still says "cách Sát Phá Tham", which is
    a rename with extra files. Or it can **change too much** — inventing the doctrine that the
    approved decisions deliberately left open, which is worse than the defect being fixed because a
    fabricated definition is indistinguishable from a sourced one once it ships.

    So a semantic change is *expected* here, and the test is not "did anything move" but "did
    everything that moved trace to an approved decision". :func:`_s26_corpus_diff` computes that,
    and ``unexpected_changes == []`` is the acceptance criterion (§21.15).

    The rest is the ontology's own invariants, now enforced on running code rather than on a draft:
    a family is never detectable, a star family never produces a PatternClaim, a palace state never
    borrows a pattern's wording, a named giáp form never fires on a cung that is not Mệnh, and a
    transformation pattern may not run on a tứ hóa table other than the chart's own.
    """
    from fate_reader import (  # noqa: PLC0415
        pattern_engine_v2 as e2, pattern_registry_v2 as v2, patterns as pt, qualification as qual,
    )

    corpus = [(f"{d}/{m}/{y} {h}h {g}", tuvi.build_chart(d, m, y, h, g, v).to_dict())
              for d, m, y, h, g, v in CASES + PHASE3A_EXTRA_CASES]
    corpus.append(("6/5/1987 10h nữ", tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()))
    exemplar = tuvi.build_chart(12, 4, 1983, 14, "nam", 2026).to_dict()

    # --- B. Registry V2 exists and V1 is preserved (§21.1) -----------------------------------------
    check(v2.REGISTRY_V2_ID == "FR_PATTERN_REGISTRY@2.0",
          f"s2.6: id registry V2 sai: {v2.REGISTRY_V2_ID}")
    check(not v2.REGISTRY_V2_ID.endswith("-DRAFT"),
          "s2.6: registry V2 vẫn mang nhãn DRAFT — S2.6 là phase sửa, không phải phase đề xuất")
    check(pt.REGISTRY_MANIFEST.hash == "5efc3edc44b4318a",
          f"s2.6: registry V1 đã bị sửa ({pt.REGISTRY_MANIFEST.hash}) — V1 phải còn nguyên cho "
          f"migration/đối chiếu")
    check(v2.MANIFEST.v1_registry_hash == pt.REGISTRY_MANIFEST.hash,
          "s2.6: manifest V2 không ghi đúng hash V1")
    check(v2.MANIFEST.hash == v2.MANIFEST.hash and len(v2.MANIFEST.hash) == 16,
          "s2.6: hash registry V2 không tất định")
    check(len(v2.CONCEPT_LIST) == len(v2.CONCEPTS),
          "s2.6: registry V2 có concept_id trùng nhau")
    for concept in v2.CONCEPT_LIST:
        check(concept.concept_id not in pt.DEFINITIONS,
              f"s2.6: {concept.concept_id} tái dùng id V1 dù ngữ nghĩa đã đổi")
        check(concept.ontology_type in v2.ONTOLOGY_TYPES,
              f"s2.6: {concept.concept_id} không khai ontology_type hợp lệ")
        check(concept.status in v2.STATUSES, f"s2.6: {concept.concept_id} có status lạ")
        if concept.ontology_type != v2.PATTERN_FAMILY:
            check(concept.variant_id in v2.VARIANTS,
                  f"s2.6: {concept.concept_id} không khai biến thể doctrine")
            check(bool(concept.school), f"s2.6: {concept.concept_id} không khai trường phái")
            schools = [s for s in v2.VARIANT_SCHOOLS.values() if s and s in concept.school]
            check(len(schools) <= 1,
                  f"s2.6: {concept.concept_id} mang nhiều trường phái trong một định nghĩa")
    # A definition without a school, or one that unions two, must be refused at construction.
    for bad, why in (
        ({"school": ""}, "không khai trường phái"),
        ({"required_transformations": ("HOA_KY",)}, "dùng tứ hóa mà không phải TRANSFORMATION_PATTERN"),
    ):
        kwargs = {"concept_id": "X_TEST", "ontology_type": v2.NAMED_PATTERN,
                  "variant_id": v2.VARIANT_CLASSICAL, "display_name_vi": "X",
                  "school": v2.VARIANT_SCHOOLS[v2.VARIANT_CLASSICAL],
                  "geometry": v2.GEOM_PALACE_STATE,
                  "target_constraints": (v2.TARGET_MENH,), "status": v2.STATUS_ACTIVE}
        kwargs.update(bad)
        try:
            v2.ConceptV2(**kwargs)
            check(False, f"s2.6: định nghĩa {why} phải bị từ chối")
        except v2.RegistryV2Error:
            pass

    # --- C. Star families are no longer named patterns (§21.5) --------------------------------------
    for family_id in ("TU_PHU_VU_TUONG_FAMILY", "SAT_PHA_THAM_FAMILY"):
        concept = v2.CONCEPTS[family_id]
        check(concept.ontology_type == v2.STAR_FAMILY, f"s2.6: {family_id} phải là STAR_FAMILY")
        check(not concept.target_constraints,
              f"s2.6: {family_id} neo cung đích — neo vào là quay lại thành cách có tên")
        check(bool(concept.structural_relation),
              f"s2.6: {family_id} phải nêu quan hệ cấu trúc")
    for label, chart in corpus:
        ontology_set = e2.natal_ontology_set(chart)
        ids = {m.pattern_id for m in ontology_set.pattern_matches}
        for family_id in ("TU_PHU_VU_TUONG_FAMILY", "SAT_PHA_THAM_FAMILY"):
            check(family_id not in ids,
                  f"s2.6 [{label}]: {family_id} vẫn sinh PatternMatch")
        claim_set = claims.build(chart)
        for claim in claim_set.by_kind(claims.KIND_STAR_FAMILY):
            check(claim.ontology_type == v2.STAR_FAMILY,
                  f"s2.6 [{label}]: claim bộ sao không khai ontology_type")
            check("cách" not in claim.text_vi.lower(),
                  f"s2.6 [{label}]: claim bộ sao dùng chữ 'cách': {claim.text_vi}")
            # S2.7 changed what the right answer is here, and the check is written so the change is
            # legible rather than invisible. The S2.6 property still holds — the engine's own family
            # wording is correctly typed and no ontology/deprecation/quality gate touches it. What is
            # new is that a star family is DIAGNOSTIC_ONLY, so the *only* code the gate may raise for
            # it is the S2.7 one, and it must raise exactly that one.
            codes = {v["code"] for v in claims.audit_document([claim.text_vi], claim_set)}
            check(codes == {claims.VIOLATION_DIAGNOSTIC_ONLY_ASSERTED},
                  f"s2.6 [{label}]: cách diễn đạt bộ sao của engine phải chỉ bị chặn bởi "
                  f"{claims.VIOLATION_DIAGNOSTIC_ONLY_ASSERTED} (S2.7 §16), đang là {sorted(codes)}")
        for claim in claim_set.by_kind(claims.KIND_PATTERN):
            check(v2.CONCEPTS[claim.concept_id].ontology_type in v2.DOCTRINAL_PATTERN_TYPES,
                  f"s2.6 [{label}]: PatternClaim cấp cho {claim.concept_id}, không phải cách có tên")

    # --- D. Descriptive configurations are reportable, never a cách (§21.6) -------------------------
    claim_set = claims.build(exemplar)
    for concept_id in ("KHONG_KIEP_DONG_CUNG_CONFIG", "HOA_LINH_DONG_CUNG_CONFIG",
                       "GIAP_KINH_DA_CONFIG"):
        concept = v2.CONCEPTS[concept_id]
        check(concept.ontology_type == v2.DESCRIPTIVE_CONFIGURATION,
              f"s2.6: {concept_id} phải là DESCRIPTIVE_CONFIGURATION")
        check(not concept.target_constraints,
              f"s2.6: {concept_id} neo cung đích")
        for term in v2.assertion_terms_v2(concept_id):
            codes = {v["code"] for v in claims.audit_document(
                [f"Lá số có cách {term} rất rõ."], claim_set)}
            check(claims.VIOLATION_ONTOLOGY_TYPE in codes
                  or claims.VIOLATION_PATTERN_UNCLAIMED in codes,
                  f"s2.6: {term!r} được gọi là 'cách' mà không bị chặn (thấy {codes})")

    # --- E. A named flank form requires Mệnh as its target (§21.7) ---------------------------------
    flank_named = [c for c in v2.ACTIVE_CONCEPTS if c.ontology_type == v2.FLANK_PATTERN]
    check(len(flank_named) == 5,
          f"s2.6: phải có đúng 5 giáp cách có tên chạy được, đang có {len(flank_named)}")
    for concept in flank_named:
        check(v2.TARGET_MENH in concept.target_constraints,
              f"s2.6: {concept.concept_id} là giáp cách có tên mà không neo Mệnh")
    proved_target = False
    for label, chart in corpus:
        ontology_set = e2.natal_ontology_set(chart)
        menh_branches = {int(r.branch_id) for m in ontology_set.pattern_matches
                         for r in m.affected_palace_refs
                         if v2.CONCEPTS[m.pattern_id].ontology_type == v2.FLANK_PATTERN}
        for match in ontology_set.pattern_matches:
            if v2.CONCEPTS[match.pattern_id].ontology_type != v2.FLANK_PATTERN:
                continue
            if match.completeness != pt.COMPLETE:
                continue
            for ref in match.affected_palace_refs:
                check(ref.palace_name == "Mệnh",
                      f"s2.6 [{label}]: {match.pattern_id} khớp ở cung {ref.palace_name}, không "
                      f"phải Mệnh")
        # The same geometry at a non-Mệnh cung must still be reported — as a configuration.
        configs = [c for c in ontology_set.descriptive_configurations
                   if c.configuration_type == v2.GEOM_FLANK]
        for config in configs:
            ref = config.target_palace_ref
            if ref is not None and ref.palace_name != "Mệnh":
                proved_target = True
        _ = menh_branches
    check(proved_target,
          "s2.6: không có ca nào thế giáp nhắm cung khác Mệnh — chưa chứng minh được phần tách")

    # --- F. Kình–Đà named form stays pending (§21.8, D6) --------------------------------------------
    kinh_da = v2.CONCEPTS["GIAP_KINH_DA_HOA_KY_MENH"]
    check(kinh_da.ontology_type == v2.TRANSFORMATION_PATTERN,
          "s2.6: bản có tên của Kình–Đà phải là TRANSFORMATION_PATTERN")
    check(kinh_da.status == v2.STATUS_ARCHITECTURE_PENDING,
          "s2.6: bản có tên của Kình–Đà phải chờ kiến trúc, không được dựng trong S2.6")
    check("GIAP_KINH_DA_MENH" not in v2.CONCEPTS,
          "s2.6: không được dựng giáp cách có tên cho Kình–Đà trong S2.6")
    check("GIAP_KINH_DA_CONFIG" in v2.CONCEPTS,
          "s2.6: hình học Kình–Đà bất kỳ cung vẫn phải được giữ như cấu hình mô tả")
    check(all(c.status != v2.STATUS_ACTIVE
              for c in v2.CONCEPT_LIST if c.ontology_type == v2.TRANSFORMATION_PATTERN),
          "s2.6: có transformation pattern được kích hoạt — S2.6 không dựng cái nào")

    # --- G. Vô chính diệu: the split is real (§21.9, D7) --------------------------------------------
    palace_state = v2.CONCEPTS["PALACE_VO_CHINH_DIEU"]
    menh_vcd = v2.CONCEPTS["MENH_VO_CHINH_DIEU"]
    check(palace_state.ontology_type == v2.PALACE_STATE,
          "s2.6: PALACE_VO_CHINH_DIEU phải là PALACE_STATE")
    check(menh_vcd.ontology_type == v2.NAMED_PATTERN,
          "s2.6: MENH_VO_CHINH_DIEU phải là NAMED_PATTERN")
    check("VO_CHINH_DIEU" not in v2.CONCEPTS,
          "s2.6: id V1 VO_CHINH_DIEU không được tái dùng")
    check(v2.LEGACY_MIGRATION["VO_CHINH_DIEU"].action == v2.ACTION_SPLIT,
          "s2.6: VO_CHINH_DIEU phải được ghi là SPLIT trong migration map")
    for label, chart in corpus:
        ontology_set = e2.natal_ontology_set(chart)
        states = {int(s.palace_ref.branch_id) for s in ontology_set.palace_states}
        menh_matches = [m for m in ontology_set.pattern_matches
                        if m.pattern_id == "MENH_VO_CHINH_DIEU"]
        check(len(menh_matches) == 1, f"s2.6 [{label}]: MENH_VO_CHINH_DIEU phải được quét đúng 1 lần")
        match = menh_matches[0]
        menh_ref = [r for m in ontology_set.pattern_matches for r in m.affected_palace_refs
                    if r.palace_name == "Mệnh"]
        if match.completeness == pt.COMPLETE:
            check(all(r.palace_name == "Mệnh" for r in match.affected_palace_refs),
                  f"s2.6 [{label}]: MENH_VO_CHINH_DIEU khớp ở cung không phải Mệnh")
            check(int(match.affected_palace_refs[0].branch_id) in states,
                  f"s2.6 [{label}]: Mệnh vô chính diệu nhưng không có PalaceState tương ứng — "
                  f"hai resolver đang bất đồng")
        _ = menh_ref
        # There is exactly one VCD resolver: every palace state traces to Phase 2's borrow facet.
        for state in ontology_set.palace_states:
            check(bool(state.fact_ids),
                  f"s2.6 [{label}]: trạng thái cung không truy về dữ kiện nào")
    codes = {v["code"] for v in claims.audit_document(
        ["Cung Mệnh có cách vô chính diệu."], claim_set)}
    check(claims.VIOLATION_ONTOLOGY_TYPE in codes,
          f"s2.6: trạng thái cung được render như một cách mà không bị chặn (thấy {codes})")
    check(not claims.audit_document(["Cung Tật Ách (MUI) vô chính diệu."], claim_set),
          "s2.6: cách nói đúng về trạng thái cung lại bị chặn")

    # --- H. Cơ Nguyệt Đồng Lương uses the approved target/branch constraints (§21.10) ---------------
    cndl = v2.CONCEPTS["CO_NGUYET_DONG_LUONG_MENH_DAN_THAN"]
    check(v2.TARGET_MENH in cndl.target_constraints, "s2.6: CNDL phải neo cung đích = Mệnh")
    check(tuple(cndl.branch_constraints) == (v2.DAN, v2.THAN),
          f"s2.6: CNDL phải đòi Mệnh tại Dần/Thân, đang là {cndl.branch_constraints}")
    positives = negatives = 0
    for label, chart in corpus:
        ontology_set = e2.natal_ontology_set(chart)
        match = next(m for m in ontology_set.pattern_matches
                     if m.pattern_id == "CO_NGUYET_DONG_LUONG_MENH_DAN_THAN")
        menh_branch = None
        for palace in chart.get("palaces") or []:
            if str(palace.get("name") or "") == "Mệnh":
                menh_branch = int(palace["branch"])
        if menh_branch in (v2.DAN, v2.THAN):
            positives += 1
        else:
            negatives += 1
            check(match.completeness == pt.ABSENT,
                  f"s2.6 [{label}]: Mệnh tại chi {menh_branch} mà CNDL vẫn khớp — ràng buộc "
                  f"Dần/Thân không có hiệu lực")
            check(any("MENH_BRANCH" in str(item.get("value")) for item in match.missing_requirements),
                  f"s2.6 [{label}]: CNDL vắng mặt nhưng không nói vì chi của Mệnh")
    check(positives > 0 and negatives > 0,
          f"s2.6: corpus phải có cả ca Mệnh Dần/Thân lẫn ca ngoài đó ({positives}/{negatives})")

    # --- I. Mã đầu đới kiếm: the variant is chosen, the definition is not productionized (D4) -------
    mddk = v2.CONCEPTS["MA_DAU_DOI_KIEM_VIETNAMESE"]
    check(mddk.variant_id == v2.VARIANT_VIETNAMESE,
          "s2.6: D4 chọn biến thể Việt Nam — registry phải ghi đúng biến thể đó")
    check(mddk.status == v2.STATUS_SOURCE_PENDING,
          "s2.6: định nghĩa còn mơ hồ thì phải giữ SOURCE_PENDING, không được đoán")
    check(len(mddk.blocking_prerequisite) > 200,
          "s2.6: blocker của Mã đầu đới kiếm phải nói rõ chính xác thiếu gì")
    check("MA_DAU_DOI_KIEM_CLASSICAL" not in v2.CONCEPTS
          and "MA_DAU_DOI_KIEM_ZHONGZHOU" not in v2.CONCEPTS,
          "s2.6: không được hợp nhất/dựng song song các biến thể trường phái khác")

    # --- J. Pending families stay pending (§21.11, §10) ---------------------------------------------
    for family_id in ("CU_NHAT_FAMILY", "NHAT_NGUYET_FAMILY", "PHU_TUONG_FAMILY",
                      "TAM_KY_GIA_HOI_FAMILY"):
        concept = v2.CONCEPTS[family_id]
        check(concept.ontology_type == v2.PATTERN_FAMILY, f"s2.6: {family_id} phải là PATTERN_FAMILY")
        check(concept.status == v2.STATUS_METADATA_ONLY,
              f"s2.6: {family_id} không bao giờ được dò như một cách")
        check(len(concept.children) >= 2, f"s2.6: {family_id} là họ thì phải nêu các cách con")
        for child in concept.children:
            check(child not in v2.CONCEPTS,
                  f"s2.6: cách con {child} của họ pending đã được dựng — §10 cấm")
    for label, chart in corpus:
        ids = {m.pattern_id for m in e2.natal_ontology_set(chart).pattern_matches}
        for family_id in ("CU_NHAT_FAMILY", "NHAT_NGUYET_FAMILY", "PHU_TUONG_FAMILY",
                          "TAM_KY_GIA_HOI_FAMILY"):
            check(family_id not in ids, f"s2.6 [{label}]: họ cách {family_id} lại sinh PatternMatch")

    # --- K. The active tứ hóa school policy is enforced, not merely declared (§21.12, D9) -----------
    from fate_reader import foundation as _foundation  # noqa: PLC0415

    check(v2.TU_HOA_SCHOOL_POLICY["policyId"] == "TRANSFORMATION_PATTERN_MUST_USE_ACTIVE_TU_HOA_SCHOOL",
          "s2.6: thiếu chính sách tứ hóa")
    check(v2.ACTIVE_TU_HOA_SCHOOL == _foundation.SOURCE_TRANSFORMATION,
          "s2.6: chính sách so với một bảng tứ hóa KHÁC bảng đang chạy — phải đọc từ foundation")
    try:
        v2.ConceptV2(
            concept_id="X_CROSS_SCHOOL", ontology_type=v2.TRANSFORMATION_PATTERN,
            variant_id=v2.VARIANT_CLASSICAL, display_name_vi="X",
            school="Tam Hợp phái (三合派) — 紫微斗數全書",
            required_transformations=("HOA_KY",), geometry=v2.GEOM_FLANK,
            target_constraints=(v2.TARGET_MENH,), tu_hoa_school="MOT_BANG_KHAC_v9",
            status=v2.STATUS_ACTIVE)
        check(False, "s2.6: transformation pattern lệch bảng tứ hóa phải bị từ chối")
    except v2.RegistryV2Error:
        pass
    try:
        v2.ConceptV2(
            concept_id="X_ACTIVE_TRANSFORM", ontology_type=v2.TRANSFORMATION_PATTERN,
            variant_id=v2.VARIANT_CLASSICAL, display_name_vi="X",
            school="Tam Hợp phái (三合派) — 紫微斗數全書",
            required_transformations=("HOA_KY",), geometry=v2.GEOM_FLANK,
            target_constraints=(v2.TARGET_MENH,), tu_hoa_school=v2.ACTIVE_TU_HOA_SCHOOL,
            status=v2.STATUS_ACTIVE)
        check(False, "s2.6: S2.6 không được kích hoạt transformation pattern nào")
    except v2.RegistryV2Error:
        pass

    # --- L. Legacy ids cannot reach production (§13, §21) ------------------------------------------
    check(len(v2.LEGACY_MIGRATION) == len(pt.DEFINITIONS) == 17,
          f"s2.6: migration map phải phủ đủ 17 concept V1, đang có {len(v2.LEGACY_MIGRATION)}")
    for old_id, migration in v2.LEGACY_MIGRATION.items():
        check(migration.production_reachable is False,
              f"s2.6: id V1 {old_id} vẫn còn đường tới sản phẩm")
        check(v2.legacy_id_production_reachability(old_id) is False,
              f"s2.6: {old_id} báo còn tới được sản phẩm")
        meta = v2.deprecation_metadata(old_id)
        check(meta["status"] == "DEPRECATED" and meta["legacyIdProductionReachability"] is False,
              f"s2.6: metadata deprecation của {old_id} không đúng")
        check(bool(migration.semantic_change), f"s2.6: {old_id} không nói ngữ nghĩa đã đổi thế nào")
    reclassified = [m for m in v2.LEGACY_MIGRATION.values() if m.action == v2.ACTION_RECLASSIFY]
    split = [m for m in v2.LEGACY_MIGRATION.values() if m.action == v2.ACTION_SPLIT]
    check(len(reclassified) >= 5 and len(split) >= 7,
          f"s2.6: số RECLASSIFY/SPLIT không khớp quyết định đã duyệt ({len(reclassified)}/{len(split)})")
    # A retired name asserted with its old semantics is refused wherever it appears.
    for sentence in ("Lá số có cách Mã đầu đới kiếm.", "Mệnh này rõ ràng là Phủ Tướng.",
                     "Cách Lộc Quyền Khoa hội đủ ở Mệnh."):
        codes = {v["code"] for v in claims.audit_document([sentence], claim_set)}
        check(claims.VIOLATION_DEPRECATED_CONCEPT in codes
              or claims.VIOLATION_PATTERN_UNCLAIMED in codes,
              f"s2.6: tên concept V1 đã nghỉ vẫn lọt qua cổng: {sentence} ({codes})")

    # --- M. Claim types are ontology-specific and may not borrow each other's wording (§12) --------
    for label, chart in corpus:
        chart_claims = claims.build(chart)
        for kind, expected in ((claims.KIND_PATTERN, v2.DOCTRINAL_PATTERN_TYPES),
                               (claims.KIND_STAR_FAMILY, (v2.STAR_FAMILY,)),
                               (claims.KIND_DESCRIPTIVE, (v2.DESCRIPTIVE_CONFIGURATION,)),
                               (claims.KIND_PALACE_STATE, (v2.PALACE_STATE,))):
            for claim in chart_claims.by_kind(kind):
                check(claim.ontology_type in expected,
                      f"s2.6 [{label}]: claim {kind} mang ontology_type {claim.ontology_type}")
                check(claim.concept_id in v2.CONCEPTS,
                      f"s2.6 [{label}]: claim {kind} trỏ về concept không có trong V2")
                check(claims.ONTOLOGY_CLAIM_KIND[claim.ontology_type] == kind,
                      f"s2.6 [{label}]: {claim.concept_id} được publish sai loại claim")
                if kind != claims.KIND_PATTERN:
                    # The PatternClaim template's signature, not a stray word: "cấu trúc X có đủ
                    # trên bàn nguyên cục" is the sentence that asserts a named structure, and no
                    # other claim kind may produce it.
                    check("có đủ trên bàn nguyên cục" not in claim.text_vi,
                          f"s2.6 [{label}]: claim {kind} mượn khuôn chữ của PatternClaim")
                    check(not claims.rendered_as_named_pattern(claim.text_vi,
                                                               claim.text_vi.split(" tại ")[0]),
                          f"s2.6 [{label}]: claim {kind} tự gọi mình là một cách")

    # --- N. No cross-layer completion, and no qualification (§21.4) ---------------------------------
    for label, chart in corpus:
        ontology_set = e2.natal_ontology_set(chart)
        check(ontology_set.layer_signature == "NATAL",
              f"s2.6 [{label}]: bộ ontology không ở lớp nguyên cục")
        for match in ontology_set.pattern_matches:
            check(match.qualification_status == pt.QUALIFICATION_NOT_EVALUATED,
                  f"s2.6 [{label}]: {match.pattern_id} mang định phẩm")
            for fact_id in match.fact_ids:
                check(not str(fact_id).startswith("LUU_"),
                      f"s2.6 [{label}]: {match.pattern_id} hoàn thành bằng dữ kiện lớp lưu")
        blob = json.dumps(ontology_set.to_dict(), ensure_ascii=False)
        for word in pt.FORBIDDEN_QUALIFICATIONS:
            check(f'"{word}"' not in blob,
                  f"s2.6 [{label}]: từ định phẩm {word} lọt vào bộ ontology")

    # --- Phase 3B.1 still works, on V2 matches -------------------------------------------------------
    qual_set = qual.natal_qualification_set(exemplar)
    _, exemplar_set = e2.natal_reading_model_v2(exemplar)
    check({q.pattern_id for q in qual_set.qualifications}
          == {m.pattern_id for m in exemplar_set.pattern_matches},
          "s2.6: Phase 3B.1 không còn quan sát đúng tập cách của V2")
    check(all(q.qualification_status in (qual.QUAL_SOURCE_PENDING, qual.QUAL_NOT_APPLICABLE)
              for q in qual_set.qualifications),
          "s2.6: định phẩm sinh trạng thái ngoài SOURCE_PENDING/NOT_APPLICABLE")
    qual.assert_detection_unchanged(exemplar_set, e2.natal_ontology_set(exemplar))

    # --- L(corpus). The semantic diff: every change traces to an approved decision (§18, §21.15) ----
    diff = _s26_corpus_diff(corpus)
    check(diff["unexpectedChanges"] == [],
          f"s2.6: thay đổi ngữ nghĩa không truy được về quyết định đã duyệt: "
          f"{diff['unexpectedChanges'][:5]}")
    check(diff["counts"].get("RETIRED", 0) > 0,
          "s2.6: không có concept nào bị hạ khỏi pattern engine — bản sửa chưa xảy ra")
    check(diff["counts"].get("COMPLETE_TO_ABSENT", 0) > 0,
          "s2.6: không có cách nào mất đi do ràng buộc cung đích — neo Mệnh chưa có hiệu lực")
    for row in diff["rows"]:
        check(bool(row["reason"]), f"s2.6: dòng diff {row['conceptV1']} không nêu lý do")
        check(row["category"] in _S26_DIFF_CATEGORIES,
              f"s2.6: phân loại diff lạ: {row['category']}")

    # --- M. Clean room: two fresh runs are identical (§19M) -----------------------------------------
    for label, chart in corpus[:3]:
        first = json.dumps(claims.build(chart).to_dict(), ensure_ascii=False, sort_keys=True)
        second = json.dumps(claims.build(chart).to_dict(), ensure_ascii=False, sort_keys=True)
        check(first == second, f"s2.6 [{label}]: hai lần chạy sạch cho kết quả khác nhau")

    # --- Mutations: twelve breaks, each killed by a named check --------------------------------------
    mutations = _s26_mutations(exemplar, claim_set)
    for name, killed_by in sorted(mutations.items()):
        check(bool(killed_by), f"s2.6: mutation {name} không bị test nào bắt")


#: The categories §18 requires every corpus difference to fall into. A change outside them is by
#: definition unexplained, which is what ``UNEXPECTED_CHANGE`` means.
_S26_DIFF_CATEGORIES = (
    "UNCHANGED", "RECLASSIFIED", "RENAMED", "SPLIT", "COMPLETE_TO_ABSENT", "COMPLETE_TO_PARTIAL",
    "PARTIAL_TO_COMPLETE", "RETIRED", "NEW_MATCH", "PENDING",
)


def _s26_corpus_diff(corpus) -> dict:
    """Run V1 and V2 side by side over the corpus and classify every difference.

    §18's real requirement is not the table — it is that the table cannot be written without an
    approved decision behind each row. So the reason is looked up in
    :data:`pattern_registry_v2.LEGACY_MIGRATION`, which carries the decision id, and a row whose V1
    concept has no migration entry is an ``UNEXPECTED_CHANGE`` by construction rather than by
    judgement.
    """
    from fate_reader import (  # noqa: PLC0415
        pattern_engine_v2 as e2, pattern_registry_v2 as v2, patterns as pt,
    )

    rows: list[dict] = []
    unexpected: list[dict] = []
    counts: dict[str, int] = {}
    for label, chart in corpus:
        _, v1_set = pt.natal_reading_model(chart)
        v2_set = e2.natal_ontology_set(chart)
        v1_by_id = {m.pattern_id: m for m in v1_set.pattern_matches}
        v2_by_id = {m.pattern_id: m for m in v2_set.pattern_matches}
        families = {f.family_id for f in v2_set.star_families}
        configs = {c.concept_id for c in v2_set.descriptive_configurations}
        states = {s.concept_id for s in v2_set.palace_states}

        for old_id in pt.DEFINITIONS:
            migration = v2.LEGACY_MIGRATION.get(old_id)
            v1_match = v1_by_id.get(old_id)
            v1_state = v1_match.completeness if v1_match else "NOT_SCANNED"
            if migration is None:
                unexpected.append({"case": label, "conceptV1": old_id,
                                   "reason": "không có bản ghi migration"})
                continue
            new_ids = list(migration.new_concept_ids)
            v2_named = [i for i in new_ids if i in v2_by_id]
            v2_other = [i for i in new_ids if i in families | configs | states]
            v2_pending = [i for i in new_ids
                          if i in v2.CONCEPTS and v2.CONCEPTS[i].status in v2.PENDING_STATUSES]
            v2_family = [i for i in new_ids
                         if i in v2.CONCEPTS and v2.CONCEPTS[i].ontology_type == v2.PATTERN_FAMILY]

            if v2_named:
                new_state = max((v2_by_id[i].completeness for i in v2_named),
                                key=lambda s: (s == pt.COMPLETE, s == pt.PARTIAL))
            elif v2_other:
                new_state = "REPORTED_AS_" + v2.CONCEPTS[v2_other[0]].ontology_type
            elif v2_family:
                new_state = "FAMILY_METADATA"
            elif v2_pending:
                new_state = "PENDING"
            else:
                new_state = pt.ABSENT

            if v2_other and not v2_named:
                category = "RECLASSIFIED"
            elif v2_family and not v2_named:
                category = "RECLASSIFIED"
            elif not v2_named and not v2_other and not v2_family:
                category = "PENDING" if v2_pending else "RETIRED"
            elif v1_state == new_state:
                category = "UNCHANGED"
            elif v1_state == pt.COMPLETE and new_state == pt.ABSENT:
                category = "COMPLETE_TO_ABSENT"
            elif v1_state == pt.COMPLETE and new_state == pt.PARTIAL:
                category = "COMPLETE_TO_PARTIAL"
            elif v1_state == pt.PARTIAL and new_state == pt.COMPLETE:
                category = "PARTIAL_TO_COMPLETE"
            elif v1_state == pt.ABSENT and new_state in (pt.COMPLETE, pt.PARTIAL):
                category = "NEW_MATCH"
            elif migration.action == v2.ACTION_SPLIT:
                category = "SPLIT"
            elif migration.action == v2.ACTION_RENAME:
                category = "RENAMED"
            else:
                category = "RECLASSIFIED"

            # Star families and conjunctions retire from the pattern engine but stay reported; the
            # diff must say which, or "RETIRED" would read as "the app forgot about it".
            if category == "RETIRED" and (v2_other or v2_family):
                category = "RECLASSIFIED"

            counts[category] = counts.get(category, 0) + 1
            rows.append({
                "case": label,
                "conceptV1": old_id,
                "v1Status": v1_state,
                "v2ConceptIds": new_ids,
                "v2Ontology": sorted({v2.CONCEPTS[i].ontology_type for i in new_ids
                                      if i in v2.CONCEPTS}),
                "v2Status": new_state,
                "category": category,
                "action": migration.action,
                "decisionId": migration.decision_id,
                "reason": migration.semantic_change,
                "oldClaim": pt.assertion_terms(old_id)[0] if pt.assertion_terms(old_id) else "",
                "newClaim": ", ".join(
                    v2.assertion_terms_v2(i)[0] for i in new_ids
                    if i in v2.CONCEPTS and v2.assertion_terms_v2(i)
                ),
                "expectedCorrection": True,
            })
    return {"rows": rows, "counts": counts, "unexpectedChanges": unexpected}


def _s26_mutations(chart: dict, claim_set) -> dict:
    """The twelve breaks §20 names, each one attempted for real and each one required to be caught.

    A mutation test is only worth anything if the mutation is actually *applied*: eleven of these
    build the broken artefact — a forbidden concept, a wrong wording, a resurrected id — and record
    which check refused it. Nothing here mutates the shipped registry; every attempt is constructed
    in isolation and thrown away.
    """
    from fate_reader import (  # noqa: PLC0415
        pattern_engine_v2 as e2, pattern_registry_v2 as v2, patterns as pt,
    )

    out: dict[str, str] = {}

    def _codes(sentence: str) -> set:
        return {v["code"] for v in claims.audit_document([sentence], claim_set)}

    # M1 / M2 — Sát Phá Tham and Tử Phủ Vũ Tướng restored as named patterns.
    for name, term in (("M1", "Sát Phá Tham"), ("M2", "Tử Phủ Vũ Tướng")):
        codes = _codes(f"Lá số có cách {term} rất rõ.")
        out[f"{name} ({term} phục hồi thành cách có tên)"] = (
            "gate" if (claims.VIOLATION_ONTOLOGY_TYPE in codes
                       or claims.VIOLATION_PATTERN_UNCLAIMED in codes) else "")
        concept = v2.CONCEPTS[f"{'SAT_PHA_THAM' if name == 'M1' else 'TU_PHU_VU_TUONG'}_FAMILY"]
        try:
            v2.ConceptV2(**{**concept.__dict__, "target_constraints": (v2.TARGET_MENH,)})
            out[f"{name} ({term} phục hồi thành cách có tên)"] = ""
        except v2.RegistryV2Error:
            pass

    # M3 — a descriptive conjunction rendered as a cách.
    codes = _codes("Lá số có cách Không Kiếp đồng cung.")
    out["M3 (cấu hình mô tả render thành cách)"] = (
        "gate" if (claims.VIOLATION_ONTOLOGY_TYPE in codes
                   or claims.VIOLATION_PATTERN_UNCLAIMED in codes) else "")

    # M4 — a non-Mệnh flank rendered as a named giáp pattern.
    codes = _codes("Cung Nô Bộc có cách giáp Không Kiếp.")
    out["M4 (giáp cung khác Mệnh render thành cách có tên)"] = (
        "gate" if codes else "")
    try:
        v2.ConceptV2(concept_id="X_FLANK_ANY", ontology_type=v2.FLANK_PATTERN,
                     variant_id=v2.VARIANT_CLASSICAL, display_name_vi="X",
                     school="Tam Hợp phái (三合派) — 紫微斗數全書", geometry=v2.GEOM_FLANK,
                     status=v2.STATUS_ACTIVE)
        out["M4 (giáp cung khác Mệnh render thành cách có tên)"] = ""
    except v2.RegistryV2Error:
        pass

    # M5 — Cơ Nguyệt Đồng Lương ignoring the Dần/Thân constraint.
    cndl = v2.CONCEPTS["CO_NGUYET_DONG_LUONG_MENH_DAN_THAN"]
    killed = ""
    for _label, other in ((None, chart),):
        menh = None
        for palace in other.get("palaces") or []:
            if str(palace.get("name") or "") == "Mệnh":
                menh = int(palace["branch"])
        if menh not in (v2.DAN, v2.THAN):
            match = next(m for m in e2.natal_ontology_set(other).pattern_matches
                         if m.pattern_id == cndl.concept_id)
            killed = "engine" if match.completeness == pt.ABSENT else ""
        else:
            killed = "engine"
    out["M5 (CNDL bỏ qua điều kiện Dần/Thân)"] = killed

    # M6 — the old VO_CHINH_DIEU semantics reused under the old id.
    out["M6 (tái dùng ngữ nghĩa VO_CHINH_DIEU cũ)"] = (
        "registry" if "VO_CHINH_DIEU" not in v2.CONCEPTS
        and v2.LEGACY_MIGRATION["VO_CHINH_DIEU"].production_reachable is False else "")
    try:
        v2.ConceptV2(concept_id="VO_CHINH_DIEU", ontology_type=v2.PALACE_STATE,
                     variant_id=v2.VARIANT_CLASSICAL, display_name_vi="X",
                     school="Tam Hợp phái (三合派) — 紫微斗數全書", geometry=v2.GEOM_PALACE_STATE,
                     resident_policy=pt.RESIDENT_NOT_APPLICABLE, status=v2.STATUS_ACTIVE)
        out["M6 (tái dùng ngữ nghĩa VO_CHINH_DIEU cũ)"] = ""
    except v2.RegistryV2Error:
        pass

    # M7 — a palace state rendered with a pattern's template.
    codes = _codes("Cung Mệnh có cách vô chính diệu.")
    out["M7 (trạng thái cung dùng khuôn chữ của cách)"] = (
        "gate" if claims.VIOLATION_ONTOLOGY_TYPE in codes else "")

    # M8 — a retired V1 claim reaching the model.
    codes = _codes("Lá số có cách Mã đầu đới kiếm.")
    out["M8 (claim V1 đã nghỉ vẫn tới LLM)"] = (
        "gate" if (claims.VIOLATION_DEPRECATED_CONCEPT in codes
                   or claims.VIOLATION_PATTERN_UNCLAIMED in codes) else "")

    # M9 — a cross-school transformation pattern allowed.
    try:
        v2.ConceptV2(concept_id="X_M9", ontology_type=v2.TRANSFORMATION_PATTERN,
                     variant_id=v2.VARIANT_CLASSICAL, display_name_vi="X",
                     school="Tam Hợp phái (三合派) — 紫微斗數全書",
                     required_transformations=("HOA_KY",), geometry=v2.GEOM_FLANK,
                     target_constraints=(v2.TARGET_MENH,), tu_hoa_school="BANG_KHAC_v1",
                     status=v2.STATUS_ACTIVE)
        out["M9 (transformation pattern khác trường phái được chạy)"] = ""
    except v2.RegistryV2Error:
        out["M9 (transformation pattern khác trường phái được chạy)"] = "registry"

    # M10 — two schools unioned into one definition.
    try:
        v2.ConceptV2(concept_id="X_M10", ontology_type=v2.NAMED_PATTERN,
                     variant_id=v2.VARIANT_CLASSICAL, display_name_vi="X",
                     school=(v2.VARIANT_SCHOOLS[v2.VARIANT_CLASSICAL] + " + "
                             + v2.VARIANT_SCHOOLS[v2.VARIANT_ZHONGZHOU]),
                     geometry=v2.GEOM_PALACE_STATE, target_constraints=(v2.TARGET_MENH,),
                     status=v2.STATUS_ACTIVE)
        out["M10 (hợp nhất hai trường phái trong một định nghĩa)"] = ""
    except v2.RegistryV2Error:
        out["M10 (hợp nhất hai trường phái trong một định nghĩa)"] = "registry"

    # M11 — a legacy id silently redefined.
    try:
        v2.ConceptV2(concept_id="SAT_PHA_THAM", ontology_type=v2.STAR_FAMILY,
                     variant_id=v2.VARIANT_ZHONGZHOU, display_name_vi="X",
                     school=v2.VARIANT_SCHOOLS[v2.VARIANT_ZHONGZHOU],
                     structural_relation="x", status=v2.STATUS_ACTIVE)
        out["M11 (id V1 bị định nghĩa lại im lặng)"] = ""
    except v2.RegistryV2Error:
        out["M11 (id V1 bị định nghĩa lại im lặng)"] = "registry"

    # M12 — an unexplained corpus difference accepted. Simulated by handing the classifier a chart
    # whose V1 concept has no migration entry; the classifier must call it unexpected rather than
    # quietly categorising it.
    original = dict(v2.LEGACY_MIGRATION)
    try:
        v2.LEGACY_MIGRATION.pop("SAT_PHA_THAM", None)
        probe = _s26_corpus_diff([("mutation", chart)])
        out["M12 (chấp nhận diff không giải thích được)"] = (
            "diff" if probe["unexpectedChanges"] else "")
    finally:
        v2.LEGACY_MIGRATION.clear()
        v2.LEGACY_MIGRATION.update(original)
    return out


def check_s27_pattern_data_model() -> None:
    """(37) Source Locking S2.7: the data model gets exact, and the astrology does not move.

    S2.6 put the ontology into production. What it left behind were four places where the *record*
    was weaker than the verdict it carried, and every one of them is a thing that is invisible until
    somebody audits a sentence and cannot get from it to a fact:

    1. **Vô chính diệu was inferred sideways.** The only ids a VCD claim could cite were the borrowed
       stars — which sit in the facing cung. So a statement about palace X was proved with palace Y's
       stars, and "checked, has a chính tinh" was byte-identical to "never looked".
    2. **Ân Quang and Thiên Quý were placed but unnameable.** ``tuvi.py`` has always put them on the
       board deterministically; the canonical layer had no code for them, so no definition could
       mention them and no claim could cite their position.
    3. **Every descriptive configuration cited one umbrella source.** ``FR_AN_SAO_CLASSICAL_v1.0``
       stands for twenty-five different placement rules, none of which says anything about "Kình
       Dương and Đà La stand either side of this cung". S1 had already split it into scoped records;
       the configurations never migrated.
    4. **Existence was importance.** Sát Phá Tham is on *every* chart ever cast, was correctly typed
       as a star family by S2.6, and still reached the model — because being real was enough to be
       handed over.

    The hard gate is §1: this is a *data model* phase, so a single COMPLETE/PARTIAL/ABSENT that moves
    is a failure, not a deliverable. What is allowed to move is provenance — which fact a claim
    points at, and which source id stands behind it — plus the two canonical star codes, plus a
    quieter brief. Nothing is deleted (§15): a ``DIAGNOSTIC_ONLY`` concept keeps its record, its
    claim and its appendix line, and loses exactly one thing, the main brief.
    """
    from fate_reader import (  # noqa: PLC0415
        canon as canon_mod, palace_context as pc, palace_state as ps, pattern_engine_v2 as e2,
        pattern_registry_v2 as v2, patterns as pt, reportability as rp, sources as src,
    )

    corpus = [(f"{d}/{m}/{y} {h}h {g}", tuvi.build_chart(d, m, y, h, g, v).to_dict())
              for d, m, y, h, g, v in CASES + PHASE3A_EXTRA_CASES]
    corpus.append(("6/5/1987 10h nữ", tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()))
    exemplar = tuvi.build_chart(12, 4, 1983, 14, "nam", 2026).to_dict()

    # --- §17. No doctrine change: the registry's SEMANTIC half is frozen ---------------------------
    #
    # S2.7 does change metadata — one blocking prerequisite stopped being true the moment Ân Quang
    # and Thiên Quý were canonicalised, and leaving a false statement in the registry would be worse
    # than moving a hash. So the hash is split: ``hash`` covers the whole concept and is therefore a
    # metadata hash, and ``semantic_hash`` covers only the fields that decide what matches. This is
    # the one that may not move, and it is pinned here.
    frozen_semantic_hash = "632fc5322ba1743d"
    check(v2.MANIFEST.semantic_hash == frozen_semantic_hash,
          f"s2.7: hash NGỮ NGHĨA của registry V2 đã đổi ({v2.MANIFEST.semantic_hash} ≠ "
          f"{frozen_semantic_hash}) — S2.7 chỉ được đổi metadata, không được đổi định nghĩa")
    check(v2.MANIFEST.semantic_hash != v2.MANIFEST.hash,
          "s2.7: hash ngữ nghĩa trùng hash metadata — hai con số phải phủ hai tập trường khác nhau, "
          "nếu không thì việc tách chúng ra không chứng minh được gì")
    for field_name in ("note", "blockingPrerequisite", "sourceIds", "displayNameVi", "sourceStatus"):
        check(field_name not in v2.SEMANTIC_FIELDS,
              f"s2.7: {field_name!r} lọt vào SEMANTIC_FIELDS — metadata mà nằm trong hash ngữ nghĩa "
              f"thì hash ấy không còn nói được điều gì về detection")
    check(pt.REGISTRY_MANIFEST.hash == "5efc3edc44b4318a",
          f"s2.7: registry V1 đã bị sửa ({pt.REGISTRY_MANIFEST.hash})")

    # --- §5–6. Ân Quang / Thiên Quý: canonical identity, zero placement drift ------------------------
    for code in canon_mod.S27_CANONICALISED_STAR_CODES:
        check(code in canon_mod.ALL_STAR_NAMES,
              f"s2.7: {code} chưa có trong bảng sao chuẩn")
    check(canon_mod.ALL_STAR_CODES.get("Ân Quang") == "AN_QUANG"
          and canon_mod.ALL_STAR_CODES.get("Thiên Quý") == "THIEN_QUY",
          "s2.7: hai sao mới không ánh xạ đúng tên → mã")
    check(len({c for c in canon_mod.ALL_STAR_CODES.values()}) == len(canon_mod.ALL_STAR_CODES),
          "s2.7: mã sao chuẩn bị trùng")
    # Placement is arithmetic on Văn Xương / Văn Khúc and the lunar day, so it is re-derivable from
    # the chart itself. Deriving it here rather than trusting the fact is the whole zero-drift test:
    # canonicalisation must add a *name*, never move a star.
    for label, chart in corpus:
        index = canon_mod.canonical_facts(chart, None, all_periods=True)["index"]
        placed = {}
        for palace in chart.get("palaces") or ():
            for star in palace.get("stars") or ():
                if str(star.get("name")) in ("Ân Quang", "Thiên Quý"):
                    placed[str(star["name"])] = int(palace["branch"])
        for name, code in (("Ân Quang", "AN_QUANG"), ("Thiên Quý", "THIEN_QUY")):
            branch = placed.get(name)
            check(branch is not None, f"s2.7 [{label}]: lá số không an {name}")
            fact_id = f"star_position:{code}={canon_mod.BRANCH_CODES[branch % 12]}"
            check(fact_id in index,
                  f"s2.7 [{label}]: {name} có trên bàn nhưng không sinh dữ kiện chuẩn {fact_id}")
            detail = (index[fact_id].get("detail") or {})
            check(detail.get("system") == "phụ tinh",
                  f"s2.7 [{label}]: {name} bị xếp thành chính tinh — canonicalisation không được "
                  f"đổi hệ sao")
            check("brightness" not in detail,
                  f"s2.7 [{label}]: {name} mang độ sáng — S2.7 không thêm luận giải")
        check(src.source_for_star("Ân Quang") == "FR_AN_PHU_TINH_NGAY_v1.0"
              and src.source_for_star("Thiên Quý") == "FR_AN_PHU_TINH_NGAY_v1.0",
              "s2.7: hai sao mới không truy về bản ghi nguồn có phạm vi của nhóm an theo NGÀY")
    # §20.F — no PatternDefinition silently begins using them.
    for concept in v2.CONCEPT_LIST:
        for code in canon_mod.S27_CANONICALISED_STAR_CODES:
            check(code not in concept.required_stars,
                  f"s2.7: {concept.concept_id} đã lặng lẽ dùng {code} — thêm sao vào một định nghĩa "
                  f"là THÊM học thuyết, và §17 cấm")
    check(v2.CONCEPTS["QUY_TINH_GIAP_MENH"].status == v2.STATUS_PREREQUISITE_PENDING,
          "s2.7: QUY_TINH_GIAP_MENH đã được kích hoạt — canonicalisation mở được nửa hạ tầng của "
          "prerequisite, nửa còn lại là doctrine và S2.7 không được chọn")

    # --- §2–4. The main-star state fact ---------------------------------------------------------------
    for label, chart in corpus:
        context_set = pc.natal_palace_contexts(chart)
        index = canon_mod.canonical_facts(chart, None, all_periods=True)["index"]
        states = ps.natal_main_star_states(context_set, index)

        # A. exactly twelve, one per cung, no missing and no duplicate
        check(len(states) == 12, f"s2.7 [{label}]: có {len(states)} dữ kiện trạng thái, phải là 12")
        branches = [int(s.palace_ref.branch_id) for s in states]
        check(sorted(branches) == list(range(12)),
              f"s2.7 [{label}]: 12 trạng thái không phủ đủ 12 chi: {sorted(branches)}")

        by_branch = ps.by_branch(states)
        for branch, state in sorted(by_branch.items()):
            context = context_set.by_branch(branch)
            # B. the count matches the canonical resident partition, fact for fact
            resident = tuple(context.self_palace.detail.get("chinhTinhFactIds") or ())
            check(tuple(state.resident_main_star_fact_ids) == resident,
                  f"s2.7 [{label}] chi {branch}: dữ kiện chính tinh của trạng thái không khớp bản "
                  f"phân hoạch của Phase 2")
            check(state.main_star_count == len(resident),
                  f"s2.7 [{label}] chi {branch}: main_star_count sai")
            for fact_id in state.resident_main_star_fact_ids:
                fact = index.get(fact_id) or {}
                check((fact.get("detail") or {}).get("system") == "chính tinh",
                      f"s2.7 [{label}] chi {branch}: {fact_id} không phải chính tinh")
            # E / F. the XOR, both directions
            if state.main_star_count == 0:
                check(state.state == ps.STATE_VO_CHINH_DIEU,
                      f"s2.7 [{label}] chi {branch}: 0 chính tinh mà không phải VO_CHINH_DIEU")
            else:
                check(state.state == ps.STATE_HAS_MAIN_STAR,
                      f"s2.7 [{label}] chi {branch}: có chính tinh mà không phải HAS_MAIN_STAR")
            # C. borrowed stars never change the state, and never appear in its evidence
            borrowed = {f.star_fact_id for f in context.borrowed_star_facts}
            check(not (borrowed & set(state.resident_main_star_fact_ids)),
                  f"s2.7 [{label}] chi {branch}: sao mượn lọt vào bằng chứng của trạng thái cung")
            if borrowed:
                check(state.state == ps.STATE_VO_CHINH_DIEU,
                      f"s2.7 [{label}] chi {branch}: có sao mượn thì cung phải là VO_CHINH_DIEU — "
                      f"nếu sao mượn làm cung thành HAS_MAIN_STAR thì trạng thái đã bị suy từ cung "
                      f"khác")
            # D. the facing cung is never primary evidence
            facing = canon_mod.opposite_branch(branch)
            facing_stars = {
                fid for fid in
                (context_set.by_branch(facing).self_palace.detail.get("chinhTinhFactIds") or ())
            }
            check(not (facing_stars & set(state.resident_main_star_fact_ids)),
                  f"s2.7 [{label}] chi {branch}: dùng chính tinh của cung xung chiếu làm bằng chứng")
            # §9 — no umbrella id anywhere on a state fact
            check(canon_mod.FACT_SOURCES[canon_mod.FAMILY_STAR_POSITION] not in state.source_ids,
                  f"s2.7 [{label}] chi {branch}: trạng thái cung vẫn trích nguồn ô dù")

        # G / H. the two consumers, kept apart
        _, ontology_set = e2.natal_reading_model_v2(chart)
        state_ids = {s.fact_id for s in ontology_set.main_star_states}
        check(len(ontology_set.main_star_states) == 12,
              f"s2.7 [{label}]: bộ ontology không mang đủ 12 dữ kiện trạng thái")
        vcd_branches = {int(s.palace_ref.branch_id) for s in ontology_set.main_star_states
                        if s.vo_chinh_dieu}
        record_branches = {int(r.palace_ref.branch_id) for r in ontology_set.palace_states}
        check(vcd_branches == record_branches,
              f"s2.7 [{label}]: PALACE_VO_CHINH_DIEU không khớp trạng thái: {vcd_branches} ≠ "
              f"{record_branches}")
        for record in ontology_set.palace_states:
            check(record.state_fact_id in state_ids,
                  f"s2.7 [{label}]: PALACE_STATE trỏ tới một dữ kiện trạng thái không tồn tại")
            check(tuple(record.fact_ids) == (record.state_fact_id,),
                  f"s2.7 [{label}]: bằng chứng của PALACE_STATE không phải là DUY NHẤT dữ kiện "
                  f"trạng thái của chính cung ấy: {record.fact_ids}")
            check(record.main_star_count == 0,
                  f"s2.7 [{label}]: PALACE_STATE vô chính diệu mà main_star_count ≠ 0")
            check(not (set(record.borrowed_star_fact_ids) & set(record.fact_ids)),
                  f"s2.7 [{label}]: sao mượn nằm trong bằng chứng của trạng thái cung")
        menh_match = ontology_set.by_concept.get("MENH_VO_CHINH_DIEU")
        if menh_match is not None and menh_match.completeness == pt.COMPLETE:
            check(tuple(menh_match.fact_ids) and all(
                      fid in state_ids for fid in menh_match.fact_ids),
                  f"s2.7 [{label}]: MENH_VO_CHINH_DIEU vẫn tự chứng minh bằng sao của cung xung "
                  f"chiếu thay vì bằng trạng thái của chính cung Mệnh")
            check(menh_match.pattern_id != "PALACE_VO_CHINH_DIEU"
                  and v2.CONCEPTS["MENH_VO_CHINH_DIEU"].ontology_type == v2.NAMED_PATTERN
                  and v2.CONCEPTS["PALACE_VO_CHINH_DIEU"].ontology_type == v2.PALACE_STATE,
                  "s2.7: MENH_VO_CHINH_DIEU và PALACE_VO_CHINH_DIEU đã bị gộp lại làm một")

    # A state fact that contradicts its own inputs must be impossible to construct.
    ref = pc.natal_palace_contexts(exemplar).by_branch(0).palace_ref
    for bad, why in (
        ({"main_star_count": 1, "resident_main_star_fact_ids": ()}, "đếm ≠ số dữ kiện"),
        ({"main_star_count": 0, "resident_main_star_fact_ids": (), "state": "HAS_MAIN_STAR"},
         "0 chính tinh mà khai HAS_MAIN_STAR"),
        ({"main_star_count": 1, "resident_main_star_fact_ids": ("star_position:TU_VI=TY",),
          "state": "VO_CHINH_DIEU"}, "có chính tinh mà khai VO_CHINH_DIEU"),
        ({"state": "SOMETHING_ELSE"}, "trạng thái lạ"),
    ):
        kwargs = {"fact_id": "x", "snapshot_id": "s", "palace_ref": ref,
                  "layer_signature": pc.LAYER_NATAL, "resident_main_star_fact_ids": (),
                  "main_star_count": 0, "state": ps.STATE_VO_CHINH_DIEU}
        kwargs.update(bad)
        try:
            ps.PalaceMainStarStateFact(**kwargs)
            check(False, f"s2.7: dựng được dữ kiện trạng thái sai ({why})")
        except ps.PalaceStateError:
            pass

    # --- §7–9. Descriptive configuration provenance ------------------------------------------------------
    umbrella = e2.LEGACY_UMBRELLA_SOURCE_ID
    check(umbrella == "FR_AN_SAO_CLASSICAL_v1.0", f"s2.7: id ô dù sai: {umbrella}")
    seen_configs = 0
    for label, chart in corpus:
        index = canon_mod.canonical_facts(chart, None, all_periods=True)["index"]
        _, ontology_set = e2.natal_reading_model_v2(chart)
        for config in ontology_set.descriptive_configurations:
            seen_configs += 1
            prov = config.provenance
            check(prov is not None,
                  f"s2.7 [{label}]: {config.configuration_id} không mang ConfigurationProvenance")
            # A. every input fact resolves
            check(tuple(prov.input_fact_ids) == tuple(config.fact_ids),
                  f"s2.7 [{label}]: provenance không nêu đúng dữ kiện đầu vào của cấu hình")
            for fact_id in prov.input_fact_ids:
                check(fact_id in index,
                      f"s2.7 [{label}]: dữ kiện đầu vào {fact_id} không có trong snapshot")
            # B. the geometry rule resolves, and the same-layer rule is stated
            check(all(rule in v2.GEOMETRY_DERIVATION_RULES for rule in prov.derivation_rule_ids),
                  f"s2.7 [{label}]: quy tắc suy dẫn lạ: {prov.derivation_rule_ids}")
            check(v2.RULE_SAME_LAYER in prov.derivation_rule_ids,
                  f"s2.7 [{label}]: provenance không khai quy tắc cùng lớp")
            expected_geometry = (v2.RULE_GEOMETRY_ADJACENCY_FLANK
                                 if config.configuration_type == v2.GEOM_FLANK
                                 else v2.RULE_GEOMETRY_SAME_PALACE)
            check(expected_geometry in prov.derivation_rule_ids,
                  f"s2.7 [{label}]: {config.configuration_id} khai sai quy tắc hình học")
            # C. sourceIds derive from the facts and rules — never supplied
            derived, _fell_back = e2._scoped_sources_for(index, config.fact_ids)  # noqa: SLF001
            check(tuple(config.source_ids) == derived,
                  f"s2.7 [{label}]: sourceIds của {config.configuration_id} không được SUY từ dữ "
                  f"kiện đầu vào")
            # D. no legacy umbrella as authoritative provenance
            check(umbrella not in config.source_ids,
                  f"s2.7 [{label}]: {config.configuration_id} vẫn trích {umbrella}")
            check(prov.provenance_status != e2.PROVENANCE_UMBRELLA_FALLBACK,
                  f"s2.7 [{label}]: {config.configuration_id} rơi về nguồn ô dù")
            # E. SOURCE_PENDING propagates honestly — pending because a NAMED record is unlocked
            if prov.provenance_status == e2.PROVENANCE_SOURCE_PENDING:
                check(bool(prov.unlocked_source_ids),
                      f"s2.7 [{label}]: khai SOURCE_PENDING mà không nêu bản ghi nào chưa khóa")
                for sid in prov.unlocked_source_ids:
                    check(sid in src.SOURCES,
                          f"s2.7 [{label}]: bản ghi chưa khóa {sid} không có trong registry nguồn")
            # F. a placement source can never authorise a named-pattern doctrine
            for sid in config.source_ids:
                record = src.SOURCES.get(sid)
                check(record is not None and record.scope == src.SCOPE_PLACEMENT,
                      f"s2.7 [{label}]: {sid} không phải nguồn AN SAO có phạm vi")
    check(seen_configs > 0, "s2.7: corpus không sinh cấu hình mô tả nào — bài kiểm tra rỗng")

    # §9 applies to every V2 record that cites a placement, not only to configurations. A star
    # family's members are canonical star positions with scoped records of their own, so the
    # umbrella has no business on one either.
    for label, chart in corpus:
        _, ontology_set = e2.natal_reading_model_v2(chart)
        for family in ontology_set.star_families:
            check(umbrella not in family.source_ids,
                  f"s2.7 [{label}]: bộ sao {family.family_id} vẫn trích {umbrella}")
            check(any(sid in src.SOURCES for sid in family.source_ids),
                  f"s2.7 [{label}]: bộ sao {family.family_id} không trích bản ghi an sao có phạm vi "
                  f"nào cho các thành viên của nó")
    for label, chart in corpus[:4]:
        claim_set = claims.build(chart)
        for claim in claim_set.approved.values():
            if claim.concept_id:
                check(umbrella not in claim.source_ids,
                      f"s2.7 [{label}]: claim {claim.claim_id} ({claim.concept_id}) vẫn mang nguồn "
                      f"ô dù {umbrella}")

    # A configuration may not be constructed with a source its own inputs do not support.
    sample_ref = pc.natal_palace_contexts(exemplar).by_branch(0).palace_ref
    good_prov = e2.ConfigurationProvenance(
        configuration_id="c", input_fact_ids=("star_position:DIA_KHONG=TY",),
        derivation_rule_ids=(v2.RULE_GEOMETRY_SAME_PALACE, v2.RULE_SAME_LAYER),
        source_ids=("FR_AN_KHONG_KIEP_v1.0",), provenance_status=e2.PROVENANCE_SOURCE_PENDING,
        unlocked_source_ids=("FR_AN_KHONG_KIEP_v1.0",))
    try:
        e2.DescriptiveConfiguration(
            configuration_id="c", concept_id="KHONG_KIEP_DONG_CUNG_CONFIG",
            configuration_type=v2.GEOM_SAME_PALACE, display_name_vi="x",
            fact_ids=("star_position:DIA_KHONG=TY",), geometry={}, palace_refs=(sample_ref,),
            target_palace_ref=sample_ref, layer_signature=pc.LAYER_NATAL, snapshot_id="s",
            source_ids=(umbrella,), provenance=good_prov)
        check(False, "s2.7: dựng được cấu hình mà sourceIds không khớp provenance đã suy ra")
    except e2.PatternEngineV2Error:
        pass
    try:
        e2.ConfigurationProvenance(
            configuration_id="c", input_fact_ids=("star_position:DIA_KHONG=TY",),
            derivation_rule_ids=(v2.RULE_SAME_LAYER,), source_ids=(umbrella,),
            provenance_status=e2.PROVENANCE_SOURCE_PENDING)
        check(False, "s2.7: dựng được provenance mang nguồn ô dù mà không khai fallback")
    except e2.PatternEngineV2Error:
        pass

    # --- §10–16. Reportability -----------------------------------------------------------------------------
    # A. every V2 concept has an explicit policy
    for concept in v2.CONCEPT_LIST:
        check(concept.concept_id in rp.REPORTABILITY,
              f"s2.7: {concept.concept_id} không có chính sách reportability")
        check(rp.reportability(concept.concept_id) in rp.REPORTABILITIES,
              f"s2.7: {concept.concept_id} có mức reportability lạ")
        check(bool(rp.reason(concept.concept_id)),
              f"s2.7: {concept.concept_id} có chính sách mà không có lý do")
    # B. nothing defaults to ALWAYS_REPORT
    check(rp.ALWAYS_REPORT_CONCEPT_IDS == (),
          f"s2.7: có concept mang ALWAYS_REPORT ({list(rp.ALWAYS_REPORT_CONCEPT_IDS)}) — §11 đòi "
          f"một quyết định sản phẩm rõ ràng và chưa có quyết định nào")
    check(rp.ALWAYS_REPORT not in rp.DEFAULT_BY_ONTOLOGY.values(),
          "s2.7: một loại ontology mặc định ALWAYS_REPORT")
    for kind in v2.ONTOLOGY_TYPES:
        check(kind in rp.DEFAULT_BY_ONTOLOGY, f"s2.7: ontology {kind} chưa khai mặc định")
    # §12 — the two families are the decision this policy exists for
    for family_id in ("SAT_PHA_THAM_FAMILY", "TU_PHU_VU_TUONG_FAMILY"):
        check(rp.reportability(family_id) == rp.DIAGNOSTIC_ONLY,
              f"s2.7: {family_id} không phải DIAGNOSTIC_ONLY — S2.7 chưa có relevance engine nên "
              f"§12 chọn bản an toàn")
        check(not rp.may_reach_main_brief(family_id),
              f"s2.7: {family_id} vẫn đi được vào brief chính")
    check(not rp.RELEVANCE_POLICY_S27["relevanceEngineImplemented"],
          "s2.7: chính sách khai đã có relevance engine — S2.7 không xây")
    check(v2.STAR_FAMILY not in rp.RELEVANCE_POLICY_S27["approvedOntologyTypes"],
          "s2.7: bộ sao được duyệt sẵn 'liên quan' — một bộ sao trải khắp bàn thì không có chỗ nào "
          "để liên quan tới")
    # §11 — a pending concept is diagnostic whatever its ontology says
    for concept in v2.PENDING_CONCEPTS:
        check(rp.reportability(concept.concept_id) == rp.DIAGNOSTIC_ONLY,
              f"s2.7: concept chưa dựng được {concept.concept_id} lại được phép vào bản luận")
    # §13 — reportability is not qualification
    policy_text = json.dumps(rp.policy_registry(), ensure_ascii=False)
    for banned in ("brightness", "độ sáng", "Tuần", "Triệt", "cát", "hung", "Hóa Kỵ"):
        check(banned not in policy_text,
              f"s2.7: chính sách reportability nhắc tới {banned!r} — đó là nguyên liệu định phẩm "
              f"(Phase 3B), không phải căn cứ để quyết định có nên hiển thị")

    # C / G. DIAGNOSTIC_ONLY leaves the brief and nothing else
    for label, chart in corpus:
        claim_set = claims.build(chart)
        ontology_claims = [c for c in claim_set.approved.values() if c.concept_id]
        check(ontology_claims, f"s2.7 [{label}]: không có claim ontology nào")
        for claim in ontology_claims:
            check(claim.reportability == rp.reportability(claim.concept_id),
                  f"s2.7 [{label}]: claim {claim.claim_id} mang reportability sai")
            check(claim.may_reach_main_brief == rp.may_reach_main_brief(claim.concept_id),
                  f"s2.7 [{label}]: claim {claim.claim_id} tính sai quyền vào brief")
        # G — the record still exists. This is §15: reportability never deletes a fact.
        _, ontology_set = e2.natal_reading_model_v2(chart)
        family_ids = {f.family_id for f in ontology_set.star_families}
        family_claims = {c.concept_id for c in claim_set.by_kind(claims.KIND_STAR_FAMILY)}
        check(family_ids == family_claims,
              f"s2.7 [{label}]: một bộ sao DIAGNOSTIC_ONLY đã bị xóa khỏi tập claim thay vì chỉ bị "
              f"giữ ngoài brief: {family_ids} ≠ {family_claims}")

        brief = "\n".join(llm._pattern_claim_lines(chart))  # noqa: SLF001
        for concept_id in rp.diagnostic_only_concept_ids():
            for term in v2.assertion_terms_v2(concept_id):
                check(term not in brief,
                      f"s2.7 [{label}]: brief chính vẫn nêu {term!r} ({concept_id} là "
                      f"{rp.DIAGNOSTIC_ONLY})")
        # …and what IS allowed still arrives, or the policy has simply gagged the reading.
        for claim in claim_set.by_kind(claims.KIND_PALACE_STATE):
            check(claim.may_reach_main_brief,
                  f"s2.7 [{label}]: trạng thái cung bị chặn khỏi brief — §25 không cho phép bản "
                  f"luận im lặng về vô chính diệu")

    # D / E / F. §16 containment — the three category errors stay caught, plus the new one
    claim_set = claims.build(exemplar)
    for term, why in (("Sát Phá Tham", "bộ sao"), ("Không Kiếp đồng cung", "cấu hình mô tả"),
                      ("vô chính diệu", "trạng thái cung")):
        codes = {v["code"] for v in claims.audit_document([f"Lá số có cách {term} rõ ràng."],
                                                          claim_set)}
        check(codes & {claims.VIOLATION_ONTOLOGY_TYPE, claims.VIOLATION_PATTERN_UNCLAIMED},
              f"s2.7: gọi {why} {term!r} là 'cách' mà cổng không chặn")
    codes = {v["code"] for v in claims.audit_document(
        ["Bộ sao Sát Phá Tham hiện diện trong cấu trúc lá số."], claim_set)}
    check(claims.VIOLATION_DIAGNOSTIC_ONLY_ASSERTED in codes,
          "s2.7: câu đúng kiểu, đúng chữ, có claim thật — nhưng concept là DIAGNOSTIC_ONLY và cổng "
          "vẫn cho qua")
    check(claims.VIOLATION_DIAGNOSTIC_ONLY_ASSERTED in claims.VIOLATION_CODES,
          "s2.7: mã vi phạm mới không được khai trong VIOLATION_CODES")
    clean = "Cung Mệnh (Tuất) có Thiên Đồng tọa thủ, và bạn đọc bản luận theo cung đó."
    check(not claims.reportability_violations(clean, claim_set),
          "s2.7: văn hợp lệ bị cổng reportability chặn nhầm")

    # --- §21. The chain still closes, with the derived fact declared rather than waved through -------
    exercised_dangling = 0
    for label, chart in corpus[:4]:
        claim_set = claims.build(chart)
        index = canon_mod.canonical_facts(chart, None, all_periods=True)["index"]
        problems = claims.audit_chain(claim_set, index)
        check(not problems, f"s2.7 [{label}]: chuỗi claim → dữ kiện bị đứt: {problems[:2]}")
        check(claim_set.derived_facts,
              f"s2.7 [{label}]: claim set không công bố dữ kiện suy dẫn nào")
        check(len(claim_set.derived_facts) == 12,
              f"s2.7 [{label}]: phải công bố đúng 12 dữ kiện suy dẫn, đang có "
              f"{len(claim_set.derived_facts)}")
        for fact_id, inputs in claim_set.derived_facts.items():
            check(fact_id.startswith(canon_mod.FAMILY_PALACE_MAIN_STAR_STATE),
                  f"s2.7 [{label}]: dữ kiện suy dẫn lạ: {fact_id}")
            for source_fact_id in inputs:
                check(source_fact_id in index,
                      f"s2.7 [{label}]: dữ kiện suy dẫn dựa trên {source_fact_id} không có trong "
                      f"snapshot")
        # A derived fact with a dangling input must be reported, not skipped by prefix. It has to be
        # a derived fact a claim actually *cites* — breaking one nothing points at proves nothing,
        # which is the shape of test that passes while the check it guards is dead. Not every chart
        # has a vô chính diệu cung, so the loop counts how many really exercised it.
        cited = sorted({fid for c in claim_set.approved.values() for fid in c.fact_ids
                        if fid in claim_set.derived_facts})
        if not cited:
            continue
        exercised_dangling += 1
        broken = claims.ClaimSet(
            snapshot_id=claim_set.snapshot_id,
            approved=claim_set.approved,
            rejected=claim_set.rejected,
            ruleset_id=claim_set.ruleset_id,
            ruleset_version=claim_set.ruleset_version,
            derived_facts={**claim_set.derived_facts,
                           cited[0]: ("star_position:KHONG_CO_THAT=TY",)},
        )
        check(claims.audit_chain(broken, index),
              f"s2.7 [{label}]: dữ kiện suy dẫn có đầu vào treo mà audit_chain vẫn cho qua")
    check(exercised_dangling > 0,
          "s2.7: không lá số nào trong 4 lá đầu có trạng thái vô chính diệu được claim trích — "
          "bài kiểm tra đầu vào treo đã chạy rỗng")

    # --- §23. Mutations --------------------------------------------------------------------------------
    mutations = _s27_mutations(exemplar)
    check(len(mutations) == 12, f"s2.7: phải có 12 mutation, đang có {len(mutations)}")
    for name, caught_by in sorted(mutations.items()):
        check(bool(caught_by), f"s2.7 mutation không bị bắt: {name}")

    print(f"fate_reader: s2.7 — 12 dữ kiện trạng thái chính tinh × {len(corpus)} lá số, "
          f"{seen_configs} cấu hình mô tả đã chuyển provenance, "
          f"{len(rp.diagnostic_only_concept_ids())} concept DIAGNOSTIC_ONLY, "
          f"hash ngữ nghĩa registry V2 {v2.MANIFEST.semantic_hash} không đổi.")


def _s27_mutations(chart: dict) -> dict:
    """The twelve breaks §23 names, each attempted for real and each required to be caught.

    Nothing here mutates shipped state that outlives the function: every attempt builds a broken
    artefact in isolation, or monkey-patches inside a ``try/finally`` that puts the original back.
    """
    from fate_reader import (  # noqa: PLC0415
        canon as canon_mod, palace_context as pc, palace_state as ps, pattern_engine_v2 as e2,
        pattern_registry_v2 as v2, reportability as rp,
    )

    out: dict[str, str] = {}
    context_set = pc.natal_palace_contexts(chart)
    index = canon_mod.canonical_facts(chart, None, all_periods=True)["index"]
    ref = context_set.by_branch(0).palace_ref
    claim_set = claims.build(chart)

    def _state(**kwargs) -> str:
        base = {"fact_id": "x", "snapshot_id": "s", "palace_ref": ref,
                "layer_signature": pc.LAYER_NATAL, "resident_main_star_fact_ids": (),
                "main_star_count": 0, "state": ps.STATE_VO_CHINH_DIEU}
        base.update(kwargs)
        try:
            ps.PalaceMainStarStateFact(**base)
            return ""
        except ps.PalaceStateError:
            return "PalaceMainStarStateFact.__post_init__"

    # M1 — a borrowed star makes a vô chính diệu palace look occupied.
    vcd = [s for s in ps.natal_main_star_states(context_set, index) if s.vo_chinh_dieu]
    if vcd:
        branch = int(vcd[0].palace_ref.branch_id)
        borrowed = tuple(f.star_fact_id for f in context_set.by_branch(branch).borrowed_star_facts)
        out["M1 (sao mượn làm cung hết vô chính diệu)"] = _state(
            resident_main_star_fact_ids=borrowed, main_star_count=len(borrowed),
            state=ps.STATE_VO_CHINH_DIEU) or ""
        # …and the record that would carry it must refuse the borrowed ids as evidence.
        if not out["M1 (sao mượn làm cung hết vô chính diệu)"] and borrowed:
            try:
                e2.PalaceStateRecord(
                    palace_state_id="p", concept_id="PALACE_VO_CHINH_DIEU",
                    state=ps.STATE_VO_CHINH_DIEU, display_name_vi="x", palace_ref=ref,
                    fact_ids=("palace_main_star_state:s:NATAL:TY", *borrowed),
                    layer_signature=pc.LAYER_NATAL, snapshot_id="s",
                    state_fact_id="palace_main_star_state:s:NATAL:TY",
                    borrowed_star_fact_ids=borrowed)
                out["M1 (sao mượn làm cung hết vô chính diệu)"] = ""
            except e2.PatternEngineV2Error:
                out["M1 (sao mượn làm cung hết vô chính diệu)"] = "PalaceStateRecord"
    else:  # pragma: no cover — the exemplar is chosen to have one
        out["M1 (sao mượn làm cung hết vô chính diệu)"] = "n/a"

    # M2 — the facing palace's stars used as proof of vô chính diệu.
    out["M2 (dùng sao cung xung chiếu làm bằng chứng)"] = ""
    try:
        e2.PalaceStateRecord(
            palace_state_id="p", concept_id="PALACE_VO_CHINH_DIEU", state=ps.STATE_VO_CHINH_DIEU,
            display_name_vi="x", palace_ref=ref, fact_ids=("star_position:TU_VI=TY",),
            layer_signature=pc.LAYER_NATAL, snapshot_id="s",
            state_fact_id="palace_main_star_state:s:NATAL:TY")
    except e2.PatternEngineV2Error:
        out["M2 (dùng sao cung xung chiếu làm bằng chứng)"] = "PalaceStateRecord"

    # M3 — a missing palace state silently ignored.
    out["M3 (thiếu một trạng thái cung mà vẫn đi tiếp)"] = ""
    partial = pc.NatalPalaceContextSet.__new__(pc.NatalPalaceContextSet)
    object.__setattr__(partial, "snapshot_id", context_set.snapshot_id)
    object.__setattr__(partial, "layer_signature", context_set.layer_signature)
    object.__setattr__(partial, "contexts_by_palace_id", dict(
        list(context_set.contexts_by_palace_id.items())[:11]))
    try:
        ps.natal_main_star_states(partial, index)
    except ps.PalaceStateError:
        out["M3 (thiếu một trạng thái cung mà vẫn đi tiếp)"] = "natal_main_star_states"

    # M4 — two states for one cung.
    out["M4 (hai trạng thái cho một cung)"] = ""
    only = ps.natal_main_star_states(context_set, index)[0]
    try:
        ps.by_branch((only, only))
    except ps.PalaceStateError:
        out["M4 (hai trạng thái cho một cung)"] = "palace_state.by_branch"

    # M5 / M6 — Ân Quang / Thiên Quý moved by canonicalisation.
    for name, star, code in (("M5", "Ân Quang", "AN_QUANG"), ("M6", "Thiên Quý", "THIEN_QUY")):
        placed = None
        for palace in chart.get("palaces") or ():
            for entry in palace.get("stars") or ():
                if str(entry.get("name")) == star:
                    placed = int(palace["branch"])
        expected = f"star_position:{code}={canon_mod.BRANCH_CODES[(placed or 0) % 12]}"
        out[f"{name} ({star} bị xê dịch)"] = (
            "zero-drift oracle" if placed is not None and expected in index else "")

    # M7 — a descriptive configuration falls back to the legacy umbrella.
    out["M7 (cấu hình mô tả dùng nguồn ô dù)"] = ""
    try:
        e2.ConfigurationProvenance(
            configuration_id="c", input_fact_ids=("star_position:DIA_KHONG=TY",),
            derivation_rule_ids=(v2.RULE_GEOMETRY_SAME_PALACE, v2.RULE_SAME_LAYER),
            source_ids=(e2.LEGACY_UMBRELLA_SOURCE_ID,),
            provenance_status=e2.PROVENANCE_SOURCE_PENDING)
    except e2.PatternEngineV2Error:
        out["M7 (cấu hình mô tả dùng nguồn ô dù)"] = "ConfigurationProvenance"

    # M8 — the geometry provenance dropped.
    out["M8 (bỏ quy tắc hình học khỏi provenance)"] = ""
    try:
        e2.ConfigurationProvenance(
            configuration_id="c", input_fact_ids=("star_position:DIA_KHONG=TY",),
            derivation_rule_ids=(), source_ids=("FR_AN_KHONG_KIEP_v1.0",),
            provenance_status=e2.PROVENANCE_SOURCE_PENDING)
    except e2.PatternEngineV2Error:
        out["M8 (bỏ quy tắc hình học khỏi provenance)"] = "ConfigurationProvenance"

    # M9 — a star family defaults to ALWAYS_REPORT.
    original = dict(rp.DEFAULT_BY_ONTOLOGY)
    try:
        rp.DEFAULT_BY_ONTOLOGY[v2.STAR_FAMILY] = rp.ALWAYS_REPORT
        rebuilt = rp._build()  # noqa: SLF001 — rebuilding is the mutation
        # The override in CONCEPT_OVERRIDES is what must survive a careless default change.
        out["M9 (bộ sao mặc định ALWAYS_REPORT)"] = (
            "CONCEPT_OVERRIDES" if rebuilt["SAT_PHA_THAM_FAMILY"][0] == rp.DIAGNOSTIC_ONLY else "")
    finally:
        rp.DEFAULT_BY_ONTOLOGY.clear()
        rp.DEFAULT_BY_ONTOLOGY.update(original)

    # M10 — a DIAGNOSTIC_ONLY concept reaches the main brief.
    codes = {v["code"] for v in claims.audit_document(
        ["Bộ sao Sát–Phá–Tham hiện diện trong cấu trúc lá số tại Mệnh."], claim_set)}
    out["M10 (DIAGNOSTIC_ONLY lọt vào bản luận)"] = (
        "reportability gate" if claims.VIOLATION_DIAGNOSTIC_ONLY_ASSERTED in codes else "")

    # M11 — reportability changes a PatternMatch.
    _, before_set = e2.natal_reading_model_v2(chart)
    before = {m.pattern_id: m.completeness for m in before_set.pattern_matches}
    original_overrides = dict(rp.CONCEPT_OVERRIDES)
    original_map = dict(rp.REPORTABILITY)
    try:
        for concept_id in list(rp.REPORTABILITY):
            rp.REPORTABILITY[concept_id] = (rp.DIAGNOSTIC_ONLY, "mutation")
        _, after_set = e2.natal_reading_model_v2(chart)
        after = {m.pattern_id: m.completeness for m in after_set.pattern_matches}
        out["M11 (reportability làm đổi PatternMatch)"] = (
            "detection is independent" if before == after else "")
    finally:
        rp.CONCEPT_OVERRIDES.clear()
        rp.CONCEPT_OVERRIDES.update(original_overrides)
        rp.REPORTABILITY.clear()
        rp.REPORTABILITY.update(original_map)

    # M12 — a palace state rendered as a named cách.
    codes = {v["code"] for v in claims.audit_document(
        ["Cung Mệnh có cách vô chính diệu rất đẹp."], claim_set)}
    out["M12 (trạng thái cung được gọi là cách)"] = (
        "ontology gate" if claims.VIOLATION_ONTOLOGY_TYPE in codes else "")
    return out


def check_llm_failover() -> None:
    """The reading layer falls over from main luna to the backup deployment — and says so.

    Main luna shares one Azure resource, one endpoint and one key with the realtime deployments and
    FLUX, so a rotated key, an exhausted quota or a regional outage takes the whole reading layer
    with it. The backup is a copy of the same deployment on a different resource in a different
    subscription with its own key, which is the only reason it is worth having.

    Each assertion below is a way the failover could be present and still be useless:

    1.  With main healthy the backup is never touched — a failover that fires on the happy path is
        just a second bill and a second thing to be wrong.
    2.  A main that cannot answer (dead socket, 5xx, rotated key) is fallen over from, and the
        reader gets an answer instead of "Lỗi kết nối".
    3.  A *malformed request* is never failed over. The backup rejects it identically, so trying it
        only doubles the reader's wait and buries our own bug under a second failure.
    4.  After a failover, main is not re-timed-out on every call: the order flips for a cooldown.
        A detail reading waits 180s on the wire, so without this an unresponsive main costs every
        section three minutes before the backup is even asked.
    5.  The cooldown is a *preference*, never an exclusion — main is still tried, and one success on
        it clears the cooldown at once. A breaker that can exclude an endpoint is able to turn a
        one-sided outage into a total one.
    6.  When both are down, the error reported is **main's**, because that is the endpoint an
        operator has to act on.
    7.  An environment carrying only the backup is a working reader, not a disabled one.
    """
    import io
    import os
    import urllib.error
    import urllib.request

    names = (
        "AZURE_OPENAI_LUNA_ENDPOINT", "AZURE_OPENAI_LUNA_KEY", "AZURE_OPENAI_LUNA_DEPLOYMENT",
        "AZURE_OPENAI_TERRA_ENDPOINT", "AZURE_OPENAI_TERRA_KEY", "AZURE_OPENAI_TERRA_DEPLOYMENT",
        "AZURE_OPENAI_LUNA_BACKUP_ENDPOINT", "AZURE_OPENAI_LUNA_BACKUP_KEY",
        "AZURE_OPENAI_LUNA_BACKUP_DEPLOYMENT",
    )
    saved = {name: os.environ.get(name) for name in names}
    real_request = llm._request
    real_urlopen = urllib.request.urlopen
    real_max_retries = llm._MAX_RETRIES
    calls: list[str] = []

    def configure(main: bool, backup: bool) -> None:
        for name in names:
            os.environ.pop(name, None)
        if main:
            os.environ["AZURE_OPENAI_LUNA_ENDPOINT"] = "https://main.invalid/openai/v1/responses"
            os.environ["AZURE_OPENAI_LUNA_KEY"] = "k-main"
            os.environ["AZURE_OPENAI_LUNA_DEPLOYMENT"] = "gpt-5.6-luna"
        if backup:
            os.environ["AZURE_OPENAI_LUNA_BACKUP_ENDPOINT"] = "https://backup.invalid/openai/v1/responses"
            os.environ["AZURE_OPENAI_LUNA_BACKUP_KEY"] = "k-backup"
            os.environ["AZURE_OPENAI_LUNA_BACKUP_DEPLOYMENT"] = "gpt-5.6-luna"

    def transport(down: set[str]):
        def _request(label, url, key, body, timeout):
            calls.append(label)
            if label in down:
                raise llm._Unusable(llm.LLMError(f"{label} không trả lời"), "simulated outage")
            return json.dumps({"output_text": f"reply from {label}"})
        return _request

    def ask(down: set[str]) -> tuple[str | None, str | None, list[str]]:
        calls.clear()
        llm._request = transport(down)
        try:
            return llm._respond("i", "u", 100), None, list(calls)
        except llm.LLMError as exc:
            return None, str(exc), list(calls)
        finally:
            llm._request = real_request

    try:
        configure(main=True, backup=True)
        check(llm.has_backup(), "failover: backup luna phải được nhận là đã cấu hình")
        check(llm.is_enabled(), "failover: có cả hai endpoint thì lớp luận giải phải bật")

        # 1. Main healthy — the backup is never called.
        llm._note_main_up()
        text, error, seen = ask(down=set())
        check(seen == ["luna"], f"failover: main khỏe thì chỉ gọi luna, đang gọi {seen}")
        check(text == "reply from luna", f"failover: phải trả về đáp án của luna, đang là {text!r}")

        # 2. Main unusable — the backup answers, so the reader still gets a reading.
        llm._note_main_up()
        text, error, seen = ask(down={"luna"})
        check(
            seen == ["luna", "luna-backup"],
            f"failover: main hỏng thì phải chuyển sang backup, đang gọi {seen}",
        )
        check(
            text == "reply from luna-backup" and error is None,
            f"failover: backup phải trả lời thay, đang là {text!r} / {error!r}",
        )

        # 4. …and the next call prefers the backup instead of timing out on main again.
        check(llm._main_in_cooldown(), "failover: sau một lần hỏng, main phải vào cooldown")
        text, error, seen = ask(down=set())
        check(
            seen == ["luna-backup"],
            f"failover: trong cooldown phải hỏi backup trước, đang gọi {seen}",
        )

        # 5. The cooldown is a preference: main is still tried, and one success clears it.
        text, error, seen = ask(down={"luna-backup"})
        check(
            seen == ["luna-backup", "luna"] and text == "reply from luna",
            f"failover: cooldown không được loại main ra, đang gọi {seen} → {text!r}",
        )
        check(not llm._main_in_cooldown(), "failover: main trả lời được thì phải xóa cooldown ngay")

        # 6. Both down — main's error is the one reported.
        llm._note_main_up()
        text, error, seen = ask(down={"luna", "luna-backup"})
        check(
            text is None and error is not None and "luna không trả lời" in error,
            f"failover: hỏng cả hai thì phải báo lỗi của main, đang là {error!r}",
        )

        # 7. Backup alone is a working reader.
        configure(main=False, backup=True)
        llm._note_main_up()
        check(llm.is_enabled(), "failover: chỉ có backup thì lớp luận giải vẫn phải bật")
        text, error, seen = ask(down=set())
        check(
            seen == ["luna-backup"] and text == "reply from luna-backup",
            f"failover: chỉ có backup thì phải dùng backup, đang gọi {seen}",
        )

        # Nothing configured at all is still a clean, explained refusal — not a crash.
        configure(main=False, backup=False)
        check(not llm.is_enabled(), "failover: không cấu hình gì thì lớp luận giải phải tắt")
        text, error, seen = ask(down=set())
        check(
            text is None and seen == [] and error is not None,
            f"failover: chưa cấu hình thì phải báo lỗi cấu hình, đang là {text!r} / {error!r}",
        )

        # 3. Status classification, at the layer that actually reads the HTTP code: a request fault
        #    raises straight out, a resource fault is offered to the next endpoint.
        configure(main=True, backup=True)
        llm._note_main_up()
        llm._MAX_RETRIES = 0

        def urlopen_raising(status: int):
            def _urlopen(request, timeout=None):
                raise urllib.error.HTTPError(
                    "https://main.invalid", status, "boom", None, io.BytesIO(b'{"error":"boom"}')
                )
            return _urlopen

        def classify(status: int) -> str:
            urllib.request.urlopen = urlopen_raising(status)
            try:
                llm._request("luna", "https://main.invalid", "k", b"{}", 5)
            except llm._Unusable:
                return "failover"
            except llm.LLMError:
                return "raise"
            finally:
                urllib.request.urlopen = real_urlopen
            return "ok"

        for status in (400, 413, 422):
            outcome = classify(status)
            check(
                outcome == "raise",
                f"failover: HTTP {status} là lỗi yêu cầu của ta, không được chuyển sang backup "
                f"(đang {outcome})",
            )
        for status in (401, 403, 404, 429, 500, 503):
            outcome = classify(status)
            check(
                outcome == "failover",
                f"failover: HTTP {status} là tài nguyên không dùng được, phải chuyển sang backup "
                f"(đang {outcome})",
            )

        def urlopen_dead(request, timeout=None):
            raise urllib.error.URLError("connection refused")

        urllib.request.urlopen = urlopen_dead
        try:
            llm._request("luna", "https://main.invalid", "k", b"{}", 5)
            outcome = "ok"
        except llm._Unusable:
            outcome = "failover"
        except llm.LLMError:
            outcome = "raise"
        finally:
            urllib.request.urlopen = real_urlopen
        check(
            outcome == "failover",
            f"failover: socket chết phải chuyển sang backup (đang {outcome})",
        )
    finally:
        llm._request = real_request
        llm._MAX_RETRIES = real_max_retries
        urllib.request.urlopen = real_urlopen
        llm._note_main_up()
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def check_phase3c_unified_snapshot() -> None:
    """(38) Phase 3C: one semantic identity, and two other identities it is not.

    Every layer of the engine already stamped ``snapshot_id`` onto its records. Not one of them
    helped *decide* it. ``canon.report_snapshot`` hashed the canonical facts, the ruleset and the
    registries, and the seven layers built on top of that — foundation, palace contexts, palace
    states, Pattern Registry V2 results, star families and descriptive configurations, the
    qualification pass, and Bát Tự — merely quoted the answer back. So a reading could have changed
    its pattern matches, its palace states or its whole Bát Tự and kept the *same* snapshot id, and
    every consistency check in this file would have gone on passing. That is the defect this phase
    exists to close, and it is invisible by construction: nothing looks wrong when an id that was
    never going to move does not move.

    Three things are checked here, and the third is the one that makes the first two worth having:

    1. **The id covers everything deterministic.** Each of the eleven components genuinely
       participates — proved by mutation, not by reading the constant list.
    2. **The id covers nothing else.** A page number, a display name, a note or a timestamp must not
       move it; those belong to ``provenance_hash`` and ``report_build_id``, which must move.
    3. **The identity is not an input to itself.** Every record id in this app is
       ``<kind>:<snapshot_id>:<layer>:<concept>``, and some of them are nested inside a geometry
       blob, so a naive hash of the layers would have hashed the very id it was deriving. The build
       verifies that the components are identical whichever identity the layers carry.
    """
    from fate_reader import snapshot as sn  # noqa: PLC0415
    from fate_reader import (  # noqa: PLC0415
        cache as fr_cache, pattern_engine_v2 as e2, pattern_registry_v2 as v2, qualification as ql,
    )
    import dataclasses  # noqa: PLC0415
    import os  # noqa: PLC0415

    base_chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    sn.clear_cache()
    base = sn.build(base_chart, verify_binding=True)

    # -- §3/§4: the aggregate exists and every declared component is in it ---------------------------
    check(
        base.schema_version == 2 and base.schema_id == "FR_UNIFIED_SEMANTIC_SNAPSHOT",
        f"3C: snapshot schema phải là FR_UNIFIED_SEMANTIC_SNAPSHOT v2, đang là "
        f"{base.schema_id} v{base.schema_version}",
    )
    for name in sn.SEMANTIC_COMPONENTS:
        check(
            bool(base.component_hashes.get(name)),
            f"3C: component {name} không có hash — không tham gia semantic identity",
        )
    for layer in ("foundation_context", "palace_context_set", "ontology_set", "qualification_set"):
        check(
            getattr(base, layer) is not None,
            f"3C: snapshot không giữ lớp {layer} — consumer sẽ phải tự dựng lại (vi phạm §11)",
        )
    check(len(base.palace_main_star_states) == 12,
          f"3C: phải có 12 trạng thái chính tinh, đang có {len(base.palace_main_star_states)}")

    # -- §13: every record carries the unified identity, not a placeholder or a stale one ------------
    bound_records = [
        ("NatalPalaceContextSet", base.palace_context_set),
        ("NatalFoundationContext", base.foundation_context),
        ("NatalOntologySet", base.ontology_set),
        ("PatternQualificationSet", base.qualification_set),
    ]
    for label, record in bound_records:
        check(
            getattr(record, "snapshot_id", "") == base.semantic_snapshot_id,
            f"3C §13: {label} mang snapshot {getattr(record, 'snapshot_id', '')!r}, "
            f"phải là {base.semantic_snapshot_id!r}",
        )
    for match in base.ontology_set.pattern_matches:
        check(
            sn.PENDING_IDENTITY not in match.pattern_match_id,
            f"3C §13: {match.pattern_id} còn mang identity tạm — snapshot chưa được gắn lại",
        )
    for state in base.palace_main_star_states:
        check(state.snapshot_id == base.semantic_snapshot_id,
              f"3C §13: PalaceMainStarStateFact mang snapshot khác report")

    # -- §14: Bát Tự is in the same semantic universe ------------------------------------------------
    check(
        bool(base.bazi.get("pillars")) and len(base.bazi["pillars"]) == 4,
        "3C §14: BaziSnapshot phải mang đủ tứ trụ",
    )
    check(
        bool(base.bazi.get("luckRun", {}).get("pillars")),
        "3C §14: BaziSnapshot phải mang đại vận Bát Tự mà bản luận dùng",
    )
    check(
        base.bazi["rulesets"]["layer"] == layers.BAZI_LAYER,
        "3C §14: BaziSnapshot phải khai đúng lớp bazi_luck_pillar",
    )
    bazi_moved = sn.build(
        tuvi.build_chart(6, 5, 1987, 10, "nam", 2026).to_dict()
    ).component_hashes["bazi"]
    check(
        bazi_moved != base.component_hashes["bazi"],
        "3C §14: đổi giới tính không làm đổi hash Bát Tự — đại vận Bát Tự không nằm trong identity",
    )

    # -- §15: the two ten-year systems stay separate -------------------------------------------------
    check(
        set(base.period_refs) == {periods.SYSTEM_TUVI_DECADE, periods.SYSTEM_BAZI_LUCK_PILLAR},
        f"3C §15: period model phải tách đúng hai hệ, đang là {sorted(base.period_refs)}",
    )
    for row in base.period_refs[periods.SYSTEM_TUVI_DECADE]:
        check(row["ageSystem"] == periods.AGE_TUOI_MU,
              "3C §15: đại vận Tử Vi phải dùng tuổi mụ trong identity")
    for row in base.period_refs[periods.SYSTEM_BAZI_LUCK_PILLAR]:
        check(row["ageSystem"] == periods.AGE_DECIMAL,
              "3C §15: đại vận Bát Tự phải dùng tuổi thập phân trong identity")
    # …and a period label is display, so it must not be inside the hash.
    period_blob = sn.canonical_json(base.period_refs)
    for prose in ("spanVi", "label"):
        check(prose not in period_blob,
              f"3C §5: period identity còn mang {prose} — nhãn hiển thị không được vào semantic id")

    # -- §23 change sensitivity: the id moves when the astrology moves --------------------------------
    sensitivity = [
        ("giờ sinh", (6, 5, 1987, 12, "nữ", 2026)),
        ("giới tính", (6, 5, 1987, 10, "nam", 2026)),
        ("ngày sinh", (7, 5, 1987, 10, "nữ", 2026)),
        ("năm xem", (6, 5, 1987, 10, "nữ", 2027)),
        ("lá số khác", (5, 2, 1992, 5, "nam", 2026)),
    ]
    for label, args in sensitivity:
        other = sn.build(tuvi.build_chart(*args).to_dict())
        check(
            other.semantic_snapshot_id != base.semantic_snapshot_id,
            f"3C §23: đổi {label} không làm đổi semantic_snapshot_id — identity không phủ dữ kiện đó",
        )
        check(
            other.provenance_hash == base.provenance_hash,
            f"3C §6: đổi {label} làm đổi provenance_hash — bằng chứng nguồn không phụ thuộc lá số",
        )
        check(
            other.report_build_id != base.report_build_id,
            f"3C §20: đổi {label} không làm đổi report_build_id",
        )

    # §16 — the viewing year is an annual fact, so it must move the id and only the annual components.
    annual = sn.build(tuvi.build_chart(6, 5, 1987, 10, "nữ", 2027).to_dict())
    moved = {n for n in sn.SEMANTIC_COMPONENTS
             if annual.component_hashes[n] != base.component_hashes[n]}
    check(
        "chart_facts" in moved,
        "3C §16: đổi năm xem không làm đổi chart_facts — dữ kiện lưu niên không nằm trong identity",
    )
    check(
        not (moved - {"input_identity", "chart_facts"}),
        f"3C §16: đổi năm xem làm xê dịch cả {sorted(moved)} — chỉ lớp lưu niên được đổi",
    )

    # -- §24 non-semantic stability: the id must NOT move for evidence or wording ---------------------
    original_sources = dict(canon.FACT_SOURCES)
    key = sorted(canon.FACT_SOURCES)[0]
    canon.FACT_SOURCES[key] = f"{canon.FACT_SOURCES[key]}#tr.221"
    sn.clear_cache()
    paged = sn.build(base_chart)
    canon.FACT_SOURCES.clear()
    canon.FACT_SOURCES.update(original_sources)
    sn.clear_cache()
    check(
        paged.semantic_snapshot_id == base.semantic_snapshot_id,
        "3C §6/§24 (M5): khóa số trang làm đổi semantic_snapshot_id — nguồn không phải ngữ nghĩa",
    )
    check(
        paged.provenance_hash != base.provenance_hash,
        "3C §24: khóa số trang KHÔNG làm đổi provenance_hash — bằng chứng không được ghi lại",
    )
    check(
        paged.report_build_id != base.report_build_id,
        "3C §20: đổi provenance không làm đổi report_build_id",
    )

    concept_id = sorted(v2.CONCEPTS)[0]
    concept = v2.CONCEPTS[concept_id]
    v2.CONCEPTS[concept_id] = dataclasses.replace(
        concept, display_name_vi=f"{concept.display_name_vi} (đã sửa chữ)"
    )
    sn.clear_cache()
    reworded = sn.build(base_chart)
    v2.CONCEPTS[concept_id] = concept
    sn.clear_cache()
    check(
        reworded.semantic_snapshot_id == base.semantic_snapshot_id,
        "3C §24 (M6): đổi tên hiển thị làm đổi semantic_snapshot_id — chữ nghĩa không phải ngữ nghĩa",
    )
    check(
        reworded.provenance_hash != base.provenance_hash,
        "3C (M13): đổi metadata registry không làm đổi provenance_hash — metadata hash bị bỏ quên",
    )
    check(
        sn.build(base_chart).semantic_snapshot_id == base.semantic_snapshot_id,
        "3C: bỏ đột biến ra mà identity không quay lại — hash không tất định",
    )

    # -- §8/§22 clean room: a second, fresh interpreter must agree ------------------------------------
    import subprocess  # noqa: PLC0415

    probe = (
        "import sys; sys.path.insert(0, r'%s');"
        "from fate_reader import tuvi, snapshot as sn;"
        "s = sn.build(tuvi.build_chart(6,5,1987,10,'nữ',2026).to_dict());"
        "print(s.semantic_snapshot_id, s.provenance_hash, s.report_build_id);"
        "print(' '.join(s.component_hashes[n] for n in sn.SEMANTIC_COMPONENTS))"
        % str(Path(__file__).resolve().parents[1])
    )
    runs = []
    for _ in range(2):
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-c", probe],
            capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, "PYTHONHASHSEED": "random", "PYTHONIOENCODING": "utf-8"},
        )
        check(result.returncode == 0, f"3C §22: clean-room run lỗi: {result.stderr[-400:]}")
        if result.returncode == 0:
            runs.append(result.stdout.strip().splitlines())
    if len(runs) == 2:
        check(runs[0] == runs[1],
              f"3C §22: hai tiến trình sạch cho hai kết quả khác nhau: {runs[0]} ≠ {runs[1]}")
        check(
            runs[0][0].split()[0] == base.semantic_snapshot_id,
            f"3C §22: tiến trình sạch cho {runs[0][0].split()[0]}, tiến trình này cho "
            f"{base.semantic_snapshot_id} — PYTHONHASHSEED đang lọt vào identity",
        )

    # No wall-clock anywhere in the identity: §8 and §20 both forbid it, and a timestamp is the one
    # impurity that passes every same-process test and fails in production a day later.
    identity_blob = sn.canonical_json(
        {
            "components": base.component_hashes,
            "build": base.report_build_components,
            "input": base.input_identity,
            "bazi": base.bazi,
            "periods": base.period_refs,
        }
    )
    for stamp in ("createdAt", "generatedAt", "timestamp", "renderedAt", "builtAt"):
        check(stamp not in identity_blob, f"3C §8: identity chứa trường thời gian {stamp!r}")
    check(
        re.search(r"\d{4}-\d{2}-\d{2}", identity_blob) is None,
        "3C §8: identity chứa một ngày ISO — cùng một lá số sẽ đổi id vào ngày mai",
    )

    # -- §25 cross-consumer: every consumer resolves the same identity --------------------------------
    try:
        import app as flask_app  # noqa: PLC0415
    except TypeError as exc:
        if sys.version_info < (3, 10):
            print(f"  [skipped] check_phase3c_unified_snapshot: app import needs ≥3.10: {exc}")
            return
        raise

    client = flask_app.app.test_client()
    response = client.post(
        "/fate_reader/api/chart",
        json={"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026},
    )
    check(response.status_code == 200, f"3C §25: /api/chart trả {response.status_code}")
    api_stamp = ((response.get_json() or {}).get("chart") or {}).get("provenance") or {}

    basis = synthesis.reading_basis(base_chart)
    claim_set = claims.build(base_chart)
    from tools import fate_reader_audit_artifacts as artifacts  # noqa: PLC0415

    consumers = {
        "/api/chart": api_stamp.get("semanticSnapshotId"),
        "canon.provenance": canon.provenance(base_chart).get("semanticSnapshotId"),
        "appendix (reading_basis)": (basis.get("provenance") or {}).get("semanticSnapshotId"),
        "audit artifacts": (
            artifacts.build()["execution_trace"]["provenance"].get("semanticSnapshotId")
        ),
        "claims": claim_set.semantic_snapshot_id,
        "snapshot.build": base.semantic_snapshot_id,
    }
    for name, value in consumers.items():
        check(
            value == base.semantic_snapshot_id,
            f"3C §25 (M9): {name} khai semantic snapshot {value!r}, bản chuẩn là "
            f"{base.semantic_snapshot_id!r} — hai consumer không cùng một vũ trụ ngữ nghĩa",
        )
    for name, value in {
        "/api/chart": api_stamp.get("reportBuildId"),
        "appendix": (basis.get("provenance") or {}).get("reportBuildId"),
    }.items():
        check(value == base.report_build_id,
              f"3C §25: {name} khai report_build_id khác bản chuẩn")

    # §21 — the identities are published in the audit appendix, not in the reader's narrative.
    from fate_reader import api as fr_api  # noqa: PLC0415

    rendered = fr_api._basis_section({"chartData": base_chart, "sections": []}, "vi")  # noqa: SLF001
    check(rendered is not None, "3C §21: phụ lục không dựng được")
    if rendered is not None:
        blob = "\n".join(rendered["lines"])
        for label, value in (
            ("semantic snapshot", base.semantic_snapshot_id),
            ("provenance", base.provenance_hash),
            ("report build", base.report_build_id),
        ):
            check(value in blob, f"3C §21: phụ lục không in {label}")
        for name in sn.SEMANTIC_COMPONENTS:
            check(base.component_hashes[name] in blob,
                  f"3C §9: phụ lục không in component hash {name}")

    # -- §26 stale object: mixing two snapshots is a hard failure -------------------------------------
    other_chart = tuvi.build_chart(5, 2, 1992, 5, "nam", 2026).to_dict()
    other = sn.build(other_chart)
    for label, left, right in (
        ("PatternMatch A + claim builder B", base.semantic_snapshot_id, other.semantic_snapshot_id),
        ("BaziSnapshot A + TuVi B", base.component_hashes["bazi"], other.component_hashes["bazi"]),
    ):
        raised = False
        try:
            sn.assert_same_snapshot(left, right, label)
        except sn.StaleSnapshotReference:
            raised = True
        check(raised, f"3C §26: {label} không bị chặn — bản ghi cũ dùng lại được ở snapshot khác")
    raised = False
    try:
        claims.build(other_chart).assert_bound_to(base.semantic_snapshot_id)
    except sn.StaleSnapshotReference:
        raised = True
    check(raised, "3C §12 (M14): claim của snapshot A được nhận ở snapshot B")
    # …and an empty binding must fail too, or a degraded build would silently pass every check.
    raised = False
    try:
        sn.assert_same_snapshot("", base.semantic_snapshot_id, "binding rỗng")
    except sn.StaleSnapshotReference:
        raised = True
    check(raised, "3C §12: binding rỗng vẫn qua được assert — hướng suy biến không an toàn")
    for match in base.ontology_set.pattern_matches[:1]:
        raised = False
        try:
            sn.assert_bound(match, other)
        except sn.StaleSnapshotReference:
            raised = True
        check(raised, "3C §26: PatternMatch của snapshot A không bị chặn ở snapshot B")
        sn.assert_bound(match, base, "PatternMatch")  # the positive case must not raise

    # -- §19 cache keys ------------------------------------------------------------------------------
    key_a = fr_cache._key("aspects", "vi", 0, base_chart)  # noqa: SLF001
    key_b = fr_cache._key("aspects", "vi", 0, other_chart)  # noqa: SLF001
    check(key_a != key_b, "3C §19: hai lá số dùng chung một cache key")
    canon.FACT_SOURCES[key] = f"{canon.FACT_SOURCES[key]}#tr.999"
    sn.clear_cache()
    key_after = fr_cache._key("aspects", "vi", 0, base_chart)  # noqa: SLF001
    canon.FACT_SOURCES.clear()
    canon.FACT_SOURCES.update(original_sources)
    sn.clear_cache()
    check(
        key_after != key_a,
        "3C §19 (M10): cache key không đổi khi report_build_id đổi — bản luận cũ vẫn phục vụ được "
        "sau khi đổi học thuyết, đúng lỗi mà key này được sinh ra để chặn",
    )
    check(
        fr_cache._key("aspects", "vi", 0, base_chart) == key_a,  # noqa: SLF001
        "3C §19: cache key không tất định",
    )

    # -- §28 mutations M1–M14: each one must be killed by an assertion above or here ------------------
    #
    # M1–M4 and M11 are the "is this component really in the id?" family, and they are checked by
    # *removing* the component's hash from the derivation rather than by reading the constant tuple —
    # a list that names a component proves nothing about whether the code uses it.
    for code, component in (
        ("M1", "palace_contexts"),
        ("M2", "patterns"),
        ("M3", "bazi"),
        ("M4", "periods"),
        ("M11", "chart_facts"),
        ("M1b", "palace_states"),
        ("M2b", "star_families"),
        ("M2c", "descriptive_configurations"),
        ("M3b", "qualifications"),
        ("M4b", "foundation"),
        ("M11b", "input_identity"),
    ):
        omitted = dict(base.component_hashes)
        omitted[component] = "0000000000000000"
        check(
            sn._semantic_id(  # noqa: SLF001
                omitted, base.ruleset_id, base.ruleset_version
            ) != base.semantic_snapshot_id,
            f"3C §28 {code}: bỏ {component} khỏi hash mà semantic_snapshot_id không đổi — "
            f"lớp này chỉ THAM CHIẾU snapshot chứ không tham gia tạo ra nó",
        )

    # M2/M13 — the pattern component must carry the registry's *semantic* hash, never its metadata one.
    patterns_blob = sn.canonical_json(
        sn._component_patterns(base.ontology_set)  # noqa: SLF001
    )
    check(
        v2.MANIFEST.semantic_hash in patterns_blob,
        "3C §28 M2: component cách cục không mang semantic hash của registry V2",
    )
    check(
        v2.MANIFEST.hash not in patterns_blob,
        "3C §28 M13: component cách cục mang METADATA hash của registry — đúng thứ S2.7 đã tách ra, "
        "và là cách kín đáo nhất để một lần đổi chữ trở thành một lần đổi ngữ nghĩa",
    )
    check(
        v2.MANIFEST.hash in sn.canonical_json(sn._provenance_state()),  # noqa: SLF001
        "3C §6: metadata hash của registry không nằm trong provenance — nó phải ở đâu đó",
    )

    # M7 — an astrology fact that moves must move the id. Checked at the fact layer, not the input:
    # the input tests above could all be satisfied by hashing the birth data alone.
    facts_only = dict(base.component_hashes)
    facts_only["chart_facts"] = sn.digest({"mutated": True})
    check(
        sn._semantic_id(  # noqa: SLF001
            facts_only, base.ruleset_id, base.ruleset_version
        ) != base.semantic_snapshot_id,
        "3C §28 M7: đổi dữ kiện chuẩn mà semantic_snapshot_id không đổi",
    )

    # M8 — a stale PatternMatch is structurally detectable, because its id is snapshot-scoped.
    check(
        all(base.semantic_snapshot_id in m.pattern_match_id
            for m in base.ontology_set.pattern_matches),
        "3C §28 M8: pattern_match_id không mang snapshot — bản ghi cũ không phân biệt được",
    )

    # M12 — the build id must not contain a timestamp: two builds a moment apart must agree.
    sn.clear_cache()
    check(
        sn.build(base_chart).report_build_id == base.report_build_id,
        "3C §28 M12: report_build_id đổi giữa hai lần dựng — có dấu thời gian lọt vào",
    )

    # -- §18 migration map ---------------------------------------------------------------------------
    mapping = sn.migration_map()
    check(bool(mapping.get("fields")), "3C §18: không có migration map")
    legacy = {row["legacy"]: row for row in mapping["fields"]}
    check(
        "provenance.snapshotId" in legacy
        and legacy["provenance.snapshotId"]["meaningChanged"] is False,
        "3C §18: snapshotId cũ bị định nghĩa lại trong im lặng",
    )
    check(
        base.legacy_snapshot_id == canon.report_snapshot(base_chart)["snapshotId"],
        "3C §18: legacySnapshotId không còn bằng giá trị cũ — consumer bên ngoài sẽ hỏng",
    )
    check(
        base.legacy_snapshot_id != base.semantic_snapshot_id,
        "3C: id cũ và id mới trùng nhau — nghĩa là identity mới không phủ thêm gì",
    )
    policy = sn.identity_policy()
    check(
        set(policy["identities"]) == {
            "semantic_snapshot_id", "provenance_hash", "report_build_id"
        },
        "3C §7: identity policy phải khai đúng ba identity",
    )
    check(
        policy["identities"]["semantic_snapshot_id"]["components"] == list(sn.SEMANTIC_COMPONENTS),
        "3C §7: policy khai khác với thứ code thực sự dùng",
    )

    # -- §8 canonicalisation: the serialiser itself ---------------------------------------------------
    check(
        sn.digest({"a": 1, "b": 2}) == sn.digest({"b": 2, "a": 1}),
        "3C §8: thứ tự khóa làm đổi hash",
    )
    check(
        sn.digest({"s": {3, 1, 2}}) == sn.digest({"s": {2, 3, 1}}),
        "3C §8: thứ tự duyệt set làm đổi hash",
    )
    check(sn.digest({"f": 0.0}) == sn.digest({"f": -0.0}), "3C §8: -0.0 và 0.0 cho hai hash")
    check(
        sn.digest({"snapshotId": "A", "x": 1}) == sn.digest({"snapshotId": "B", "x": 1}),
        "3C §8: khóa identity chưa bị loại khỏi hash — id sẽ là đầu vào của chính nó",
    )
    raised = False
    try:
        sn.digest({"f": float("nan")})
    except sn.SnapshotError:
        raised = True
    check(raised, "3C §8: float không ổn định (nan) không bị từ chối")
    raised = False
    try:
        sn.digest({"o": object()})
    except sn.SnapshotError:
        raised = True
    check(raised, "3C §8: đối tượng không tuần tự hóa được lọt vào hash (địa chỉ bộ nhớ)")
    check(
        sn._scrub({"id": "pattern_match:ABC:NATAL:X"}, "ABC")  # noqa: SLF001
        == {"id": f"pattern_match:{sn.SCOPE_TOKEN}:NATAL:X"},
        "3C: địa chỉ có gắn snapshot không được trung hòa — vòng lặp identity sẽ quay lại",
    )

    # -- §27 no astrology drift: the pre-3C answers are untouched --------------------------------------
    #
    # The whole phase is identity plumbing, so the surrounding checks in this file are the real
    # regression gate. What is asserted here is the specific promise §2 makes: the legacy snapshot
    # and everything under it are byte-identical to what they were, so nothing downstream of them can
    # have moved either.
    for day, month, year, hour, gender, view in CASES:
        chart = tuvi.build_chart(day, month, year, hour, gender, view).to_dict()
        label = f"{day}/{month}/{year} {hour}h {gender} xem {view}"
        legacy_snapshot = canon.report_snapshot(chart)
        unified = sn.build(chart)
        check(
            unified.legacy_snapshot_id == legacy_snapshot["snapshotId"],
            f"3C §27: {label} — snapshot cũ đã xê dịch, phase này không được đụng vào nó",
        )
        check(
            unified.ruleset_id == legacy_snapshot["rulesetId"]
            and unified.ruleset_version == legacy_snapshot["rulesetVersion"],
            f"3C §27: {label} — ruleset đã đổi",
        )
        # The V2 detection result is the most valuable thing not to have moved, so it is compared
        # against a set built the old way, outside the snapshot.
        _, independent = e2.natal_reading_model_v2(chart)
        check(
            sorted((m.pattern_id, m.completeness) for m in independent.pattern_matches)
            == sorted((m.pattern_id, m.completeness)
                      for m in unified.ontology_set.pattern_matches),
            f"3C §27: {label} — PatternMatch đi qua snapshot khác với PatternMatch dựng thẳng",
        )
        check(
            unified.qualification_set.counts()["observedIngredients"]
            == ql.natal_qualification_set(chart, independent).counts()["observedIngredients"],
            f"3C §27: {label} — số nguyên liệu định phẩm đã đổi",
        )

    print(
        f"  phase3c — {len(sn.SEMANTIC_COMPONENTS)} semantic component, "
        f"semantic {base.semantic_snapshot_id} / provenance {base.provenance_hash} / "
        f"build {base.report_build_id}, legacy {base.legacy_snapshot_id} giữ nguyên."
    )

def check_phase3d_relevance() -> None:
    """(39) Phase 3D: selection that cannot quietly become interpretation.

    Every layer below this one answers "what is true of this chart?". This one answers "which of
    those truths does *this section* read?" — and the failure it exists to prevent has no symptom.
    An engine that starts letting brightness, Hóa Kỵ, cát/sát or Bát Tự strength nudge what gets
    selected still returns a plausible list, still passes every consistency check in this file, and
    still produces a report nobody can tell from a correct one. It has simply stopped answering the
    question it claims to answer.

    So the checks below are arranged around the three ways that could happen:

    1. **By reading something it must not.** §35 — the module is linted for interpretation signals,
       and the ranking is proved reproducible from the facet/role table *alone*, so nothing else can
       have contributed to it.
    2. **By selecting something it must not.** §28–§33 — a section reads exactly its declared cung,
       a relevant cung is referenced whole rather than reduced to its resident stars, a natal
       section cannot receive a đại vận fact, a đại vận section cannot receive its neighbour's, and
       Bát Tự is selected by declared domain rather than by resemblance.
    3. **By hiding that it failed.** §23 — a section whose required dependency is missing is
       ``ERROR``, never a thin ``COMPLETE``; and every claim it refuses says which of the six
       reasons applied.
    """
    from fate_reader import relevance as rl  # noqa: PLC0415
    from fate_reader import claims as fr_claims  # noqa: PLC0415
    from fate_reader import palace_context as pc  # noqa: PLC0415
    from fate_reader import (  # noqa: PLC0415
        pattern_registry_v2 as v2, reportability as rp, snapshot as sn,
    )
    import dataclasses  # noqa: PLC0415

    base_chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    sn.clear_cache()
    snap = sn.build(base_chart)
    claim_set = fr_claims.build(base_chart)
    sets = rl.build_all(snap, base_chart, claim_set=claim_set)

    fact_index = snap.canonical_facts["index"]
    known_facts = set(fact_index) | set(snap.foundation_context.fact_ids)
    known_facts |= {s.fact_id for s in snap.palace_main_star_states}
    for context in snap.palace_context_set.contexts_by_palace_id.values():
        known_facts |= set(context.fact_ids)
        known_facts |= {b.fact_id for b in context.borrowed_star_facts}

    def _palace_of(subject: str) -> str:
        """``NATAL|cycle|MENH@TY#tam_hop`` → ``MENH``. Only palace-facet subjects have this shape."""
        if "|" not in subject or "@" not in subject:
            return ""
        return subject.rsplit("|", 1)[-1].split("@")[0]

    def _facet_of(subject: str) -> str:
        return subject.split("#")[-1] if "#" in subject and "@" in subject else ""

    # -- §3/§4: the registry itself ------------------------------------------------------------------
    rl.validate_registry()
    check(len(rl.SECTION_IDS) == len(set(rl.SECTION_IDS)),
          "3D §3: section id bị trùng — id phải ổn định và duy nhất")
    check(all(s.isupper() and " " not in s for s in rl.SECTION_IDS),
          "3D §3: section id phải machine-readable (HOA, không dấu cách)")
    for definition in rl.SECTION_DEPENDENCIES.values():
        check(definition.authority in rl.RELEVANCE_AUTHORITIES,
              f"3D §27: {definition.section_id} khai authority {definition.authority} — phụ thuộc "
              f"mục là chính sách sản phẩm/khung, không phải học thuyết văn bản")
        for rule_id in definition.relevance_rules:
            check(rl.RULES[rule_id].authority != rl.AUTHORITY_TEXTUAL_DOCTRINE,
                  f"3D §27: quy tắc {rule_id} viện dẫn học thuyết văn bản cho một cách nhóm UX")

    # -- §28: section dependencies, exactly -----------------------------------------------------------
    expected_topics = {
        "TOPIC_PERSONALITY": (("MENH", "PHUC_DUC"), ()),
        "TOPIC_CAREER": (("MENH", "QUAN_LOC"), ("TAI_BACH", "THIEN_DI", "NO_BOC")),
        "TOPIC_FINANCE": (("TAI_BACH",), ("MENH", "QUAN_LOC", "DIEN_TRACH", "PHUC_DUC")),
        "TOPIC_RELATIONSHIP": (("PHU_THE",), ("MENH", "PHUC_DUC", "TU_TUC")),
        "TOPIC_FAMILY": (("PHU_MAU", "HUYNH_DE"), ("PHUC_DUC", "MENH")),
        "TOPIC_CHILDREN": (("TU_TUC",), ("MENH", "PHUC_DUC", "PHU_THE")),
        "TOPIC_SOCIAL": (("NO_BOC",), ("THIEN_DI", "MENH", "QUAN_LOC")),
        "TOPIC_PROPERTY": (("DIEN_TRACH",), ("TAI_BACH", "QUAN_LOC", "PHUC_DUC")),
        "TOPIC_HEALTH": (("TAT_ACH",), ("MENH", "PHUC_DUC")),
        "TOPIC_INNER_LIFE": (("PHUC_DUC",), ("MENH", "TAT_ACH")),
    }
    for section_id, (primary, support) in expected_topics.items():
        definition = rl.SECTION_DEPENDENCIES[section_id]
        check(tuple(definition.primary_palaces) == primary,
              f"3D §6: {section_id} cung chính phải là {primary}, đang là "
              f"{definition.primary_palaces}")
        check(tuple(definition.supporting_palaces) == support,
              f"3D §6: {section_id} cung hỗ trợ phải là {support}, đang là "
              f"{definition.supporting_palaces}")
    check(set(rl.TOPIC_SECTION_IDS) == set(expected_topics),
          f"3D §6: danh sách chủ đề lệch — {sorted(set(rl.TOPIC_SECTION_IDS) ^ set(expected_topics))}")

    than_palace = rl.RelevanceContext(snapshot=snap, chart=base_chart).than_palace_id
    check(bool(than_palace), "3D §5: không phân giải được cung an Thân")
    for section_id, definition in rl.SECTION_DEPENDENCIES.items():
        if not definition.palaces_select_context or definition.period_scope != rl.PERIOD_SCOPE_NONE:
            continue
        selected = {_palace_of(r.subject_ref) for r in sets[section_id].records}
        selected.discard("")
        allowed = set(definition.palaces)
        if definition.than_role:
            allowed.add(than_palace)
        check(selected <= allowed,
              f"3D §28: {section_id} kéo vào cung ngoài phụ thuộc: {sorted(selected - allowed)}")
        check(set(definition.primary_palaces) <= selected,
              f"3D §28: {section_id} thiếu cung chính {sorted(set(definition.primary_palaces) - selected)}")
        check(set(definition.supporting_palaces) <= selected,
              f"3D §28: {section_id} thiếu cung hỗ trợ "
              f"{sorted(set(definition.supporting_palaces) - selected)}")
    check("MENH" not in {_palace_of(r.subject_ref) for r in sets["CORE_MENH"].contextual_records},
          "3D §5: CORE_MENH không được dựng nhóm 'mọi cung đều liên quan'")
    check(not sets["CORE_MENH"].contextual_records,
          "3D §5: CORE_MENH chỉ đọc chính cung Mệnh — không có cung hỗ trợ generic")

    # -- §7/§29: the palace formula survives selection --------------------------------------------------
    menh_facets = {_facet_of(r.subject_ref) for r in sets["CORE_MENH"].records
                   if _palace_of(r.subject_ref) == "MENH"}
    for facet_name in pc.FACET_NAMES:
        if facet_name == "pattern_matches":
            continue
        check(facet_name in menh_facets,
              f"3D §7/§29: cung Mệnh đã liên quan nhưng không tham chiếu facet {facet_name} — "
              f"công thức bản cung → tam hợp → xung → giáp → tứ hóa → Tuần/Triệt → VCD bị cắt")
    check(any(r.reason_code == rl.REASON_PATTERN_AFFECTS_PALACE
              for r in sets["CORE_MENH"].records),
          "3D §7: cung Mệnh không có đường tham chiếu cách cục nào")
    for section_id, relevance_set in sets.items():
        unknown = [f for f in relevance_set.fact_ids
                   if not f.startswith("bazi:") and f not in known_facts]
        check(not unknown,
              f"3D §2/§29: {section_id} tham chiếu dữ kiện không có trong snapshot {unknown[:3]} — "
              f"lớp liên quan chỉ được CHỌN, không được tạo dữ kiện mới")

    # -- §30: reportability -----------------------------------------------------------------------------
    diagnostic_concepts = set(rp.diagnostic_only_concept_ids())
    check({"SAT_PHA_THAM_FAMILY", "TU_PHU_VU_TUONG_FAMILY"} <= diagnostic_concepts,
          "3D §12: hai họ sao phải còn DIAGNOSTIC_ONLY — Phase 3D không được tự cấp phép cho chúng")
    for section_id, relevance_set in sets.items():
        for claim_id in relevance_set.allowed_claim_ids:
            claim = claim_set.approved[claim_id]
            check(claim.reportability != rp.DIAGNOSTIC_ONLY,
                  f"3D §30: {section_id} cho phép claim DIAGNOSTIC_ONLY {claim_id}")
            check(claim.may_reach_main_brief,
                  f"3D §30: {section_id} cho phép claim không được vào bản luận chính {claim_id}")
        for record in relevance_set.diagnostic_records:
            for claim_id in relevance_set.allowed_claim_ids:
                claim = claim_set.approved[claim_id]
                check(not (set(claim.fact_ids) & set(record.fact_ids) and
                           not set(claim.fact_ids) <= set(relevance_set.narrative_fact_ids)),
                      f"3D §30: {section_id} claim {claim_id} tựa vào dữ kiện chỉ có ở nhóm chẩn đoán")
    always = [cid for cid in v2.CONCEPTS if rp.reportability(cid) == rp.ALWAYS_REPORT]
    check(not always,
          f"3D §11: hiện chưa concept nào được ALWAYS_REPORT, đang có {always} — Phase 3D không "
          f"được đổi chính sách S2.7 chỉ để có nội dung")
    check(len(snap.canonical_facts["index"]) == len(fact_index),
          "3D §30: dựng tập liên quan làm đổi số dữ kiện chuẩn — reportability không được đụng vào "
          "sự tồn tại của dữ kiện")

    # -- §18/§31: layers ---------------------------------------------------------------------------------
    natal_only = sets["FOUNDATION_NATAL_TRANSFORMATIONS"]
    for fact_id in natal_only.fact_ids:
        check(rl.fact_layer(fact_id, fact_index) == rl.LAYER_NATAL,
              f"3D §14/§31: mục tứ hóa nguyên cục nhận dữ kiện lớp "
              f"{rl.fact_layer(fact_id, fact_index)} ({fact_id})")
    for section_id in (*rl.CORE_SECTION_IDS, *rl.TOPIC_SECTION_IDS):
        definition = rl.SECTION_DEPENDENCIES[section_id]
        for fact_id in sets[section_id].fact_ids:
            layer = rl.fact_layer(fact_id, fact_index)
            check(layer in definition.allowed_layers,
                  f"3D §31: mục nguyên cục {section_id} nhận dữ kiện lớp {layer} ({fact_id})")
            check(layer not in (rl.LAYER_DECADE, rl.LAYER_ANNUAL),
                  f"3D §31: mục nguyên cục {section_id} nhận dữ kiện lớp vận/niên ({fact_id})")
    for section_id, relevance_set in sets.items():
        for record in relevance_set.records:
            layers = {rl.fact_layer(f, fact_index) for f in record.fact_ids}
            layers.discard(rl.LAYER_UNSCOPED)
            check(len(layers) <= 1,
                  f"3D §18: một RelevanceRecord của {section_id} gộp nhiều lớp {sorted(layers)} — "
                  f"chọn từ nhiều lớp thì phải là nhiều bản ghi, không phải một")
    check(rl.MIXED_LAYER_SYNTHESIS == "DENY",
          "3D §18: mixedLayerSynthesis phải còn DENY")

    # -- §16/§17/§32: periods --------------------------------------------------------------------------
    decade = sets["DECADE"]
    check(decade.period_ref.get("periodId", "").startswith("TUVI_DECADE:4:"),
          f"3D §16: đại vận của năm 2026 phải là đại vận 4 (33-42), đang là {decade.period_ref}")
    decade_layers = {str((fact_index.get(f) or {}).get("layer") or "") for f in decade.fact_ids}
    leaked = {layer for layer in decade_layers
              if layer.startswith("DECADE#") and layer != "DECADE#4"}
    check(not leaked, f"3D §32: mục đại vận rò dữ kiện của đại vận khác: {sorted(leaked)}")
    check("DECADE#4" in decade_layers,
          "3D §16: mục đại vận không chứa bàn cung của chính đại vận đó — bộ lọc kỳ hạn đang lọc "
          "sạch cả thứ đáng lẽ phải giữ, nên phép thử rò rỉ ở trên không chứng minh được gì")
    check(sum(1 for r in decade.records if r.subject_ref.startswith("period_transformations")) == 1,
          "3D §16: mục đại vận phải có đúng một bản ghi tứ hóa của chính đại vận đó")
    decade_hoa = [r for r in decade.records if r.subject_ref.startswith("period_transformations")][0]
    check(decade_hoa.fact_ids and all(
        canon.transformation_label(fact_index[f]) for f in decade_hoa.fact_ids),
        "3D §16/§23: đại vận 4 không có tứ hóa nào — mục mỏng đi trong im lặng")
    for fact_id in decade_hoa.fact_ids:
        cycle = (fact_index[fact_id].get("detail") or {}).get("sourceCycleId") or ""
        check(cycle.rsplit(":", 1)[-1] == "Quý",
              f"3D §32: tứ hóa đại vận 4 (can Quý) lẫn chu kỳ {cycle}")

    annual = sets["ANNUAL"]
    check(annual.period_ref.get("annualYear") == 2026,
          f"3D §17: lưu niên phải buộc vào năm xem 2026, đang là {annual.period_ref}")
    nested = annual.period_ref.get("decade") or {}
    check(int(nested.get("startYearInclusive", 0)) <= 2026 <= int(nested.get("endYearInclusive", 0)),
          f"3D §17/§32: lưu niên 2026 phải lồng trong đại vận chứa nó, đang là {nested}")
    annual_layers = {str((fact_index.get(f) or {}).get("layer") or "") for f in annual.fact_ids}
    year_leak = {layer for layer in annual_layers
                 if layer.startswith("ANNUAL:") and layer != "ANNUAL:2026"}
    check(not year_leak, f"3D §17: mục lưu niên rò dữ kiện năm khác: {sorted(year_leak)}")
    decade_leak = {layer for layer in annual_layers
                   if layer.startswith("DECADE#") and layer != "DECADE#4"}
    check(not decade_leak,
          f"3D §32: mục lưu niên rò bàn đại vận khác: {sorted(decade_leak)}")

    other = rl.build_section(snap, "DECADE", base_chart, claim_set=claim_set, decade_index=5)
    check(other.period_ref.get("periodId", "").startswith("TUVI_DECADE:5:"),
          "3D §16: không chọn được đại vận theo chỉ số tường minh")
    check(other.fact_ids != decade.fact_ids,
          "3D §16: hai đại vận khác nhau cho ra cùng một tập dữ kiện")

    # -- §19/§20/§33: Bát Tự ------------------------------------------------------------------------------
    bazi_section = sets["BAZI_CROSS_CHECK"]
    check(bazi_section.bazi_records, "3D §19: mục đối chiếu Bát Tự không chọn được dữ kiện nào")
    for relevance_set in sets.values():
        for record in relevance_set.bazi_records:
            check(record.reason_code == rl.REASON_BAZI_DOMAIN_MATCH,
                  f"3D §19: bản ghi Bát Tự mang reason {record.reason_code}")
            check(record.layer_signature == rl.LAYER_BAZI,
                  "3D §20: bản ghi Bát Tự phải khai lớp BAZI")
            for fact_id in record.fact_ids:
                check(fact_id.startswith("bazi:"),
                      f"3D §20: dữ kiện Bát Tự {fact_id} không trỏ vào snapshot.bazi")
                path = fact_id.split(":", 1)[1]
                check(rl._resolve_bazi_path(snap.bazi, path) is not None,  # noqa: SLF001
                      f"3D §20: đường dẫn Bát Tự {path} không giải được trong snapshot — "
                      f"dữ kiện Bát Tự phải đến TỪ snapshot, không được tính lại")
    check(not sets["TOPIC_HEALTH"].bazi_records,
          "3D §19: mục sức khỏe không được dựng tương ứng Bát Tự — không bịa tương ứng y học")
    check(rl.SECTION_DEPENDENCIES["TOPIC_HEALTH"].undefined_bazi_note,
          "3D §19: mục sức khỏe phải GHI RÕ vì sao không có miền Bát Tự, không im lặng")
    check(not sets["TOPIC_RELATIONSHIP"].bazi_records,
          "3D §19: quan hệ chưa có miền Bát Tự được khung định nghĩa — không được đoán")
    check(rl.SECTION_DEPENDENCIES["TOPIC_RELATIONSHIP"].undefined_bazi_note,
          "3D §19: mục quan hệ phải ghi lại câu hỏi sản phẩm thay vì bịa miền")
    career_domains = {r.subject_ref for r in sets["TOPIC_CAREER"].bazi_records}
    check("bazi_domain:OFFICER" in career_domains and "bazi_domain:WEALTH" in career_domains,
          f"3D §19: sự nghiệp phải chọn Quan/Sát và Tài, đang có {sorted(career_domains)}")
    for relevance_set in sets.values():
        blob = json.dumps(relevance_set.to_dict(), ensure_ascii=False)
        for verdict in rl.CROSS_CHECK_RESULTS:
            check(verdict not in blob,
                  f"3D §19: tập liên quan đã ghi kết luận đối chiếu {verdict} — BAZI_DOMAIN_MATCH "
                  f"chỉ nói 'cùng chủ đề', không nói 'Bát Tự xác nhận Tử Vi'")
    again = rl.build_all(snap, base_chart, claim_set=claim_set)
    check(again["TOPIC_CAREER"].to_dict() == sets["TOPIC_CAREER"].to_dict(),
          "3D §33/§25: hai lần dựng cho ra hai kết quả — lớp liên quan phải tất định")

    # -- §21/§34: the summary contract ------------------------------------------------------------------
    for section_id, relevance_set in sets.items():
        check(set(relevance_set.summary_allowed_claim_ids) <= set(relevance_set.allowed_claim_ids),
              f"3D §21/§34: {section_id} có claim tóm tắt nằm ngoài tập kỹ thuật")
    check(sets["PLAIN_LANGUAGE_SUMMARY"].completeness == rl.PARTIAL_UNSUPPORTED,
          "3D §21: mục tóm tắt mới chỉ có hợp đồng — không được báo COMPLETE khi chưa dựng gì")
    check(not sets["PLAIN_LANGUAGE_SUMMARY"].fact_ids,
          "3D §21: lớp tóm tắt không được nhận dữ kiện thô")

    # -- §8/§9/§35: relevance is not importance ------------------------------------------------------------
    check(not rl.interpretation_lint(),
          f"3D §8/§35: relevance.py đang đọc tín hiệu diễn giải: {rl.interpretation_lint()}")
    record_fields = {f.name for f in dataclasses.fields(rl.RelevanceRecord)}
    for banned in ("score", "weight", "rank", "importance", "priority"):
        check(not any(banned in name for name in record_fields),
              f"3D §9: RelevanceRecord có trường {banned} — không được có thang điểm nào")
    check(tuple(rl.RELEVANCE_TYPES) ==
          ("PRIMARY", "DIRECT", "STRUCTURAL_SUPPORT", "CONTEXTUAL", "DIAGNOSTIC"),
          f"3D §9: thang phân loại phải đúng 5 bậc đã khai, đang là {rl.RELEVANCE_TYPES}")

    # The ladder itself, pinned. Asking the engine what its own table says and then checking the
    # output matches it proves only that the engine is self-consistent — a table edited to rank a
    # facet by something else would satisfy that happily. So the expected mapping is written out
    # here, once, and every later comparison is made against *this* rather than against the module.
    expected_facet_types = {
        "self_palace": rl.PRIMARY,
        "transformations": rl.DIRECT,
        "void_modifiers": rl.DIRECT,
        "borrowed_stars": rl.DIRECT,
        "tam_hop": rl.STRUCTURAL_SUPPORT,
        "opposition": rl.STRUCTURAL_SUPPORT,
        "adjacency": rl.STRUCTURAL_SUPPORT,
        "flank_patterns": rl.STRUCTURAL_SUPPORT,
        "pattern_matches": rl.STRUCTURAL_SUPPORT,
    }
    check(set(expected_facet_types) == set(pc.FACET_NAMES),
          "3D §7: bảng xếp hạng facet không phủ đúng 9 facet của công thức bản cung")
    for facet_name, expected_type in expected_facet_types.items():
        check(rl.facet_relevance_type(facet_name, rl.PRIMARY) == expected_type,
              f"3D §15/§35: facet {facet_name} ở cung CHÍNH phải là {expected_type}, đang là "
              f"{rl.facet_relevance_type(facet_name, rl.PRIMARY)}")
        check(rl.facet_relevance_type(facet_name, rl.CONTEXTUAL) == rl.CONTEXTUAL,
              f"3D §6/§35: facet {facet_name} ở cung HỖ TRỢ phải là CONTEXTUAL, đang là "
              f"{rl.facet_relevance_type(facet_name, rl.CONTEXTUAL)}")
    for section_id, relevance_set in sets.items():
        definition = rl.SECTION_DEPENDENCIES[section_id]
        if not definition.palaces_select_context:
            continue
        for record in relevance_set.records:
            facet_name = _facet_of(record.subject_ref)
            palace_id = _palace_of(record.subject_ref)
            if not facet_name or not palace_id:
                continue
            role = (rl.PRIMARY if record.reason_code == rl.REASON_PRIMARY_PALACE
                    or facet_name != "self_palace" and palace_id in definition.primary_palaces
                    else rl.CONTEXTUAL)
            if palace_id in definition.primary_palaces or (
                definition.than_role == rl.PRIMARY and palace_id == than_palace
            ):
                role = rl.PRIMARY
            elif palace_id in definition.supporting_palaces:
                role = rl.CONTEXTUAL
            else:
                continue
            expected_type = (expected_facet_types[facet_name] if role == rl.PRIMARY
                             else rl.CONTEXTUAL)
            check(record.relevance_type == expected_type,
                  f"3D §35: {section_id}/{record.subject_ref} xếp hạng "
                  f"{record.relevance_type} nhưng vị trí cấu trúc của nó nói {expected_type} — "
                  f"có thứ khác đã ảnh hưởng thứ hạng")

    # -- §23: a missing required dependency is ERROR, never a thin section -------------------------------
    class _MissingPalace:
        """The context set minus one cung — the shape §23 asks about, without touching the engine."""

        def __init__(self, inner, drop: str) -> None:
            self.contexts_by_palace_id = {
                k: v for k, v in inner.contexts_by_palace_id.items() if k != drop
            }
            self.layer_signature = inner.layer_signature
            self.snapshot_id = inner.snapshot_id

        def by_branch(self, branch: int):
            for context in self.contexts_by_palace_id.values():
                if context.palace_ref.branch_id == int(branch):
                    return context
            raise pc.PalaceContextError(f"không có context cho chi {branch}")

    broken = dataclasses.replace(
        snap, palace_context_set=_MissingPalace(snap.palace_context_set, "QUAN_LOC")
    )
    career_broken = rl.build_section(broken, "TOPIC_CAREER", base_chart)
    check(career_broken.completeness == rl.ERROR,
          f"3D §23: thiếu context Quan Lộc mà mục sự nghiệp vẫn báo "
          f"{career_broken.completeness} — mục mỏng đi trong im lặng")
    finance_broken = rl.build_section(broken, "TOPIC_FINANCE", base_chart)
    check(finance_broken.completeness == rl.PARTIAL_UNSUPPORTED,
          f"3D §23: Quan Lộc là cung HỖ TRỢ của tài chính nên phải là PARTIAL_UNSUPPORTED, "
          f"đang là {finance_broken.completeness}")
    check(sets["FOUNDATION_YINYANG"].completeness == rl.COMPLETE,
          "3D §23: mục âm dương đủ dữ kiện mà không báo COMPLETE")
    check(sets["CORE_MENH"].completeness == rl.PARTIAL_SOURCE_PENDING,
          f"3D §23: context cung còn treo nguồn thì mục phải là PARTIAL_SOURCE_PENDING, đang là "
          f"{sets['CORE_MENH'].completeness}")

    # -- §22: every exclusion is explainable ---------------------------------------------------------------
    used_reasons: set[str] = set()
    for relevance_set in sets.values():
        for claim_id in relevance_set.excluded_claim_ids:
            check(claim_id in relevance_set.exclusion_reasons,
                  f"3D §22: {relevance_set.section_id} loại claim {claim_id} mà không nêu lý do")
        used_reasons |= set(relevance_set.exclusion_reasons.values())
    check(used_reasons <= set(rl.EXCLUSION_REASONS),
          f"3D §22: lý do loại trừ ngoài danh mục {sorted(used_reasons - set(rl.EXCLUSION_REASONS))}")
    check(rl.EXCLUDED_DIAGNOSTIC_ONLY in used_reasons and
          rl.EXCLUDED_NOT_IN_SECTION_DEPENDENCY in used_reasons,
          f"3D §22: hai lý do loại trừ chính chưa bao giờ được dùng — đang có {sorted(used_reasons)}")

    # -- §26: nothing user-facing --------------------------------------------------------------------------
    debug = rl.relevance_debug(sets)
    check(debug["registryHash"] == rl.registry_hash() and debug["sections"],
          "3D §26: relevance_debug.json không dựng được")
    markdown = rl.relevance_debug_markdown(sets)
    check(markdown.startswith("# Relevance debug") and "CORE_MENH" in markdown,
          "3D §26: relevance_debug.md không dựng được")
    check("relevance" not in (Path(__file__).parent.parent / "fate_reader" / "pdf.py")
          .read_text(encoding="utf-8"),
          "3D §26: pdf.py đã biết tới lớp liên quan — Phase 3D không được đụng vào bản luận sản phẩm")
    check("relevance" not in (Path(__file__).parent.parent / "fate_reader" / "render.py")
          .read_text(encoding="utf-8"),
          "3D §26: render.py đã biết tới lớp liên quan — Phase 3D chưa được vào khâu soạn bản luận")

    # -- §36: the corpus, so nothing above is true only for 6/5/1987 ------------------------------------------
    than_palaces: set[str] = set()
    completeness_seen: set[str] = set()
    for dd, mm, yy, hour, gender, view in CASES:
        chart = tuvi.build_chart(dd, mm, yy, hour, gender, view).to_dict()
        label = f"{dd}/{mm}/{yy} {hour}h {gender} xem {view}"
        chart_snapshot = sn.build(chart)
        chart_claims = fr_claims.build(chart)
        chart_sets = rl.build_all(chart_snapshot, chart, claim_set=chart_claims)
        check(set(chart_sets) == set(rl.SECTION_IDS),
              f"3D §36: {label} không dựng đủ mọi mục")
        chart_index = chart_snapshot.canonical_facts["index"]
        for section_id, relevance_set in chart_sets.items():
            completeness_seen.add(relevance_set.completeness)
            check(relevance_set.semantic_snapshot_id == chart_snapshot.semantic_snapshot_id,
                  f"3D §10: {label}/{section_id} mang semantic_snapshot_id khác snapshot")
            check(relevance_set.provenance_hash == chart_snapshot.provenance_hash,
                  f"3D §10: {label}/{section_id} mang provenance_hash khác snapshot")
            check(set(relevance_set.summary_allowed_claim_ids)
                  <= set(relevance_set.allowed_claim_ids),
                  f"3D §34: {label}/{section_id} tóm tắt rộng hơn phần kỹ thuật")
            for record in relevance_set.records:
                layers = {rl.fact_layer(f, chart_index) for f in record.fact_ids
                          if not f.startswith("bazi:")}
                layers.discard(rl.LAYER_UNSCOPED)
                check(len(layers) <= 1,
                      f"3D §18: {label}/{section_id} có bản ghi trộn lớp {sorted(layers)}")
        than_palaces.add(
            rl.RelevanceContext(snapshot=chart_snapshot, chart=chart).than_palace_id
        )
        decade_set = chart_sets["DECADE"]
        check(decade_set.period_ref.get("periodId"),
              f"3D §36: {label} không buộc được mục đại vận vào một PeriodRef")
        annual_set = chart_sets["ANNUAL"]
        check(annual_set.period_ref.get("annualYear") == view,
              f"3D §36: {label} mục lưu niên buộc sai năm {annual_set.period_ref}")
    check(len(than_palaces) > 1,
          f"3D §5/§36: cung an Thân giống nhau trên cả corpus ({than_palaces}) — nghi ngờ bị "
          f"hard-code thay vì phân giải theo lá số")
    check({rl.COMPLETE, rl.PARTIAL_SOURCE_PENDING, rl.PARTIAL_UNSUPPORTED} <= completeness_seen,
          f"3D §23: corpus chưa chạm đủ các trạng thái completeness, mới thấy {completeness_seen}")

    # -- §37: mutations. Each one is a way this layer could stop being a selection layer. -------------------
    def _mutation(label: str, fn) -> None:
        try:
            fn()
        except (rl.RelevanceError, rl.SectionDependencyError, rl.RelevanceLeak):
            return
        check(False, f"3D mutation {label}: KHÔNG bị bắt")

    def _m1() -> None:
        rl.RelevanceRule("RULE_X", rl.AUTHORITY_TEXTUAL_DOCTRINE, "1.0", "viện dẫn cổ thư")

    def _m2() -> None:
        rl.RelevanceRecord(
            relevance_id="r_x", semantic_snapshot_id=snap.semantic_snapshot_id,
            section_id="CORE_MENH", subject_ref="x", fact_ids=(), claim_ids=(),
            relevance_type="IMPORTANT", reason_code=rl.REASON_PRIMARY_PALACE,
            rule_id=rl.RULE_PRIMARY_PALACE, layer_signature=rl.LAYER_NATAL, reportability="",
            provenance_hash=snap.provenance_hash,
        )

    def _m3() -> None:
        rl.RelevanceRecord(
            relevance_id="r_x", semantic_snapshot_id=snap.semantic_snapshot_id,
            section_id="CORE_MENH", subject_ref="x", fact_ids=(), claim_ids=(),
            relevance_type=rl.PRIMARY, reason_code=rl.REASON_PATTERN_AFFECTS_PALACE,
            rule_id=rl.RULE_ONTOLOGY_ELIGIBILITY, layer_signature=rl.LAYER_NATAL,
            reportability=rp.DIAGNOSTIC_ONLY, provenance_hash=snap.provenance_hash,
        )

    def _m4() -> None:
        rl.assert_summary_subset(("c_a",), ("c_a", "c_b"))


    def _m6() -> None:
        dataclasses.replace(sets["CORE_MENH"], excluded_claim_ids=("c_a",), exclusion_reasons={})

    def _m7() -> None:
        allowed = sets["CORE_MENH"].allowed_claim_ids
        dataclasses.replace(
            sets["CORE_MENH"], excluded_claim_ids=allowed[:1],
            exclusion_reasons={allowed[0]: rl.EXCLUDED_WRONG_LAYER},
        )

    def _m8() -> None:
        rl.SectionDependencyDefinition(section_id="CORE_MENH", primary_palaces=("THAN",))

    def _m9() -> None:
        rl.RelevanceRecord(
            relevance_id="r_x", semantic_snapshot_id=snap.semantic_snapshot_id,
            section_id="CORE_MENH", subject_ref="x", fact_ids=(), claim_ids=(),
            relevance_type=rl.PRIMARY, reason_code="LOOKS_IMPORTANT",
            rule_id=rl.RULE_PRIMARY_PALACE, layer_signature=rl.LAYER_NATAL, reportability="",
            provenance_hash=snap.provenance_hash,
        )

    def _m10() -> None:
        rl.fact_layer("mystery_fact:SOMETHING=ELSE", fact_index)

    def _m11() -> None:
        rl.SectionDependencyDefinition(
            section_id="TOPIC_HEALTH", primary_palaces=("TAT_ACH",),
            bazi_domains=(rl.BAZI_DOMAIN_WEALTH,), relevance_rules=(rl.RULE_PRIMARY_PALACE,),
        )
        original = rl.SECTION_DEPENDENCIES["TOPIC_HEALTH"]
        rl.SECTION_DEPENDENCIES["TOPIC_HEALTH"] = dataclasses.replace(
            original, bazi_domains=(rl.BAZI_DOMAIN_WEALTH,)
        )
        try:
            rl.validate_registry()
        finally:
            rl.SECTION_DEPENDENCIES["TOPIC_HEALTH"] = original

    def _m12() -> None:
        rl.SectionDependencyDefinition(
            section_id="CORE_MENH", primary_palaces=("MENH",), supporting_palaces=("MENH",)
        )

    def _m13() -> None:
        dataclasses.replace(sets["CORE_MENH"], direct_records=sets["CORE_MENH"].primary_records)

    def _m14() -> None:
        original = rl.SECTION_DEPENDENCIES["CORE_MENH"]
        rl.SECTION_DEPENDENCIES["CORE_MENH"] = dataclasses.replace(
            original, period_scope=rl.PERIOD_SCOPE_DECADE
        )
        try:
            rl.validate_registry()
        finally:
            rl.SECTION_DEPENDENCIES["CORE_MENH"] = original

    def _m15() -> None:
        dataclasses.replace(
            sets["CORE_MENH"],
            summary_allowed_claim_ids=(*sets["CORE_MENH"].allowed_claim_ids, "c_not_selected"),
        )

    for label, fn in (
        ("M1 quy tắc viện dẫn học thuyết văn bản", _m1),
        ("M2 thang phân loại lạ", _m2),
        ("M3 concept DIAGNOSTIC_ONLY được nâng hạng", _m3),
        ("M4 tóm tắt rộng hơn phần kỹ thuật", _m4),
        ("M6 loại trừ không nêu lý do", _m6),
        ("M7 claim vừa được phép vừa bị loại", _m7),
        ("M8 'THAN' làm mã cung", _m8),
        ("M9 reason code tự chế", _m9),
        ("M10 dữ kiện không phân loại được lớp", _m10),
        ("M11 khai miền Bát Tự mà thiếu quy tắc", _m11),
        ("M12 cung vừa chính vừa hỗ trợ", _m12),
        ("M13 bản ghi nằm sai nhóm", _m13),
        ("M14 period_scope không cho phép lớp đại vận", _m14),
        ("M15 claim tóm tắt chưa được chọn", _m15),
    ):
        _mutation(label, fn)

    check(bool(rl.interpretation_lint(source="def rank(f):\n    return f['brightness']\n")),
          "3D M5: lint không bắt được việc đọc độ sáng trong lớp liên quan")
    check(bool(rl.interpretation_lint(source="def rank(f):\n    return f.dayMasterStrength\n")),
          "3D M5: lint không bắt được việc đọc mạnh yếu Bát Tự trong lớp liên quan")
    check(bool(rl.interpretation_lint(source="relevance_score = 1\n")),
          "3D M5: lint không bắt được thang điểm liên quan")

    rl.validate_registry()
    print(
        f"  phase3d — {len(rl.SECTION_IDS)} mục, registry {rl.REGISTRY_ID}@{rl.REGISTRY_VERSION} "
        f"hash {rl.registry_hash()}, {len(rl.RULES)} quy tắc "
        f"({len({r.authority for r in rl.RULES.values()})} loại thẩm quyền, không có "
        f"TEXTUAL_DOCTRINE), 5 bậc phân loại và 0 thang điểm."
    )


def check_phase4a_composition() -> None:
    """Phase 4A §33–§39 — the report is composed of claims, and the server owns its shape.

    Every check here is the executable form of one paragraph of the Phase 4A brief, and the ones
    that look pedantic are the ones that caught something. ``check_section1_no_recalculation`` is the
    clearest example: it does not assert that Section 1 prints the right ``cục``, it asserts that the
    printed value *is* the snapshot's value and that mutating the prose cannot move it — because a
    section which merely happens to agree with the snapshot today is a section that can silently stop
    agreeing tomorrow.
    """
    from fate_reader import (  # noqa: PLC0415 — Phase 4A modules, imported where they are used
        composition as cmp, composition_registry as creg, palace_context as pc,
        pattern_registry_v2 as v2, relevance as rl, reportability as rp, section1, section3,
        section4, snapshot as sn,
    )

    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    built = sn.build(chart)
    report = cmp.build_report(chart)
    sections = {s.section_id: s for s in report["_sectionObjects"]}
    ctx = report["_context"]
    catalogue = ctx.catalogue

    # --- §33: the server owns the composition ---------------------------------------------------

    definition = creg.DEFINITION
    check(definition.sections == ("INPUT_AND_STRUCTURE", "FOUNDATION", "CORE_MENH_THAN_PHUC",
                                  "PATTERNS_AND_HIGHLIGHTS", "TOPICS", "NATAL_SYNTHESIS",
                                  "DECADE", "ANNUAL"),
          f"4A §33: thứ tự section do server quyết định, đang là {definition.sections}")
    check(definition.required_sections == definition.sections,
          "4A §33: mọi section trong composition đều phải là bắt buộc")
    check([s.section_id for s in report["_sectionObjects"]] == list(definition.sections),
          "4A §33: báo cáo dựng không đúng thứ tự server khai")

    def _rejects(requested, why: str) -> None:
        try:
            definition.assert_client_selection(requested)
        except creg.CompositionError:
            return
        check(False, f"4A §33: {why}")

    _rejects(["INPUT_AND_STRUCTURE"], "client bỏ được section bắt buộc")
    _rejects(list(definition.sections) + ["INPUT_AND_STRUCTURE"], "section id lặp lại vẫn được nhận")
    _rejects(list(definition.sections) + ["NO_SUCH_SECTION"], "section id lạ vẫn được nhận")
    check(definition.assert_client_selection(list(reversed(definition.sections)))
          == definition.sections,
          "4A §33: client đảo thứ tự mà server không áp lại thứ tự của mình")

    # The composition version has to reach report_build_id, and must reach *nothing else*. §26 wants
    # exactly one of the three identities to move, so both halves are asserted.
    check(sn.REPORT_COMPOSITION_VERSION == creg.COMPOSITION_VERSION_ID,
          "4A §33: snapshot không dùng chung phiên bản composition với registry")
    baseline = sn.digest({
        "semantic": built.semantic_snapshot_id, "provenance": built.provenance_hash,
        "composition": sn.REPORT_COMPOSITION_VERSION, "compositionRegistry": creg.registry_hash(),
        "narrative": sn.NARRATIVE_POLICY_VERSION, "claimRenderer": sn.CLAIM_RENDERER_VERSION,
    })
    moved = sn.digest({
        "semantic": built.semantic_snapshot_id, "provenance": built.provenance_hash,
        "composition": sn.REPORT_COMPOSITION_VERSION, "compositionRegistry": "0" * 16,
        "narrative": sn.NARRATIVE_POLICY_VERSION, "claimRenderer": sn.CLAIM_RENDERER_VERSION,
    })
    check(baseline == built.report_build_id,
          "4A §33: report_build_id không gồm hash registry composition")
    check(moved != built.report_build_id,
          "4A §33: đổi nội dung composition mà report_build_id không đổi")
    # §26 frozen: Phase 3C's identities for this fixture, which Phase 4A must not have moved.
    check(built.semantic_snapshot_id == "463fe46fbe7009b7",
          f"4A §26: semantic_snapshot_id đã đổi ({built.semantic_snapshot_id}) — dữ kiện tử vi "
          f"không được thay đổi trong Phase 4A, phải dừng lại và điều tra")
    check(built.provenance_hash == "0a16e798eabf3520",
          f"4A §26: provenance_hash đã đổi ({built.provenance_hash}) mà registry nguồn không đổi")
    check(built.report_build_id != "e4929b3ebd203252",
          "4A §26: report_build_id PHẢI đổi vì composition và narrative policy đã đổi")

    # --- §5: claim ids migrated to the semantic snapshot ----------------------------------------

    check(catalogue.semantic_snapshot_id == built.semantic_snapshot_id,
          "4A §5: catalogue claim không gắn với semantic_snapshot_id hiện hành")
    check(len(catalogue.legacy_to_semantic) >= len(ctx.claim_set.approved),
          "4A §5: migration map không phủ hết claim đã duyệt — lịch sử audit bị đứt")
    other = sn.build(tuvi.build_chart(5, 2, 1992, 5, "nam", 2026).to_dict())
    same_payload = dict(kind="STAR_POSITION", fact_ids=("f1",), rule_id="R1",
                        layer_signature={"layers": ["NATAL"]})
    check(cmp.semantic_claim_id(built.semantic_snapshot_id, **same_payload)
          != cmp.semantic_claim_id(other.semantic_snapshot_id, **same_payload),
          "4A §5: hai lá số khác nhau sinh cùng một semantic claim id — id không suy từ snapshot")
    check(cmp.semantic_claim_id(built.semantic_snapshot_id, **same_payload)
          == cmp.semantic_claim_id(built.semantic_snapshot_id, **same_payload),
          "4A §5: semantic claim id không tất định")
    # Phase 4C §3 — the section is no longer part of the identity, and this is the check that says
    # so. Under Phase 4A's policy the same proposition adopted by two sections got two ids, which is
    # the duplication §3 forbids and the reason a reverse lookup could only ever name one adopter.
    import inspect  # noqa: PLC0415 — only needed for this one signature assertion
    check("section_role" not in inspect.signature(cmp.semantic_claim_id).parameters,
          "4C §3: semantic_claim_id vẫn nhận section_role — id claim không được phụ thuộc vào ai "
          "đọc nó, nếu không một claim dùng ở bốn mục lại thành bốn claim")
    try:
        cmp.semantic_claim_id("", **same_payload)
        check(False, "4A §5: sinh được claim id khi không có semantic_snapshot_id")
    except cmp.CompositionError:
        pass

    # --- §34: claim-first, and an unknown token is a hard failure -------------------------------

    for section in report["_sectionObjects"]:
        for claim_id in (*section.technical_claim_ids, *section.summary_claim_ids):
            check(claim_id.startswith(cmp.SEMANTIC_CLAIM_PREFIX),
                  f"4A §5: {section.section_id} còn dùng claim id cũ {claim_id}")
            check(catalogue.get(claim_id) is not None,
                  f"4A §34: {section.section_id} tham chiếu claim {claim_id} không có trong tập duyệt")
        for sub in section.subsections:
            approved_text = {catalogue.get(cid).text_vi for cid in sub.technical_claim_ids}
            # §34 — no orphan technical assertion. The only line allowed to stand without a claim is
            # the one that asserts nothing *about the chart*: the note that Phase 3D selected no
            # highlight, which is a statement about the engine. An exclusion list here is precisely
            # how an orphan would hide, and one did — the Thân placement shipped as a bare line until
            # this check stopped forgiving it.
            extra = [
                line for line in sub.technical_lines_vi
                if line not in approved_text
                and not any(text.rstrip(".") in line for text in approved_text)
                and line != "Phase 3D chưa chọn cấu trúc nào vào nhóm nổi bật cho lá số này."
            ]
            check(not extra,
                  f"4A §34: {section.section_id}/{sub.number} có mệnh đề kỹ thuật không claim nào "
                  f"đỡ: {extra[:2]}")
            if sub.summary is not None:
                leak = set(sub.summary.claim_ids) - set(sub.approved_claim_ids)
                check(not leak,
                      f"4A §22: {section.section_id}/{sub.number} tóm tắt dùng claim ngoài mục "
                      f"{sorted(leak)}")

    real_id = sections["INPUT_AND_STRUCTURE"].technical_claim_ids[0]
    check(catalogue.render(f"X {claims.claim_token(real_id)} Y").strip().startswith("X "),
          "4A §4: renderer không thay được token hợp lệ")
    for bad in (f"{cmp.SEMANTIC_CLAIM_PREFIX}deadbeefdead", "c_5e46f3ed20ee"):
        try:
            catalogue.render(f"Câu có {claims.claim_token(bad)} bên trong.")
            check(False, f"4A §34: token lạ {bad} không FAIL — renderer đã nuốt mất mệnh đề")
        except cmp.UnknownClaimToken:
            pass

    problems = cmp.validate_draft(
        f"A {claims.claim_token('c_5e46f3ed20ee')} B", catalogue=catalogue,
        allowed_claim_ids=(real_id,))
    check(any(p["code"] == cmp.VIOLATION_LEGACY_TOKEN for p in problems),
          "4A §5: draft dùng claim id cũ mà không bị chặn")
    problems = cmp.validate_draft(
        f"A {claims.claim_token(real_id)} B", catalogue=catalogue, allowed_claim_ids=())
    check(any(p["code"] == cmp.VIOLATION_TOKEN_NOT_ALLOWED for p in problems),
          "4A §20: draft chèn claim ngoài tập liên quan của section mà không bị chặn")

    # §31/§32 — a model that keeps failing costs prose, never the report.
    def _always_bad(_violations):
        return f"Sai {claims.claim_token('c_nope')} rồi."

    out = cmp.compose_narrative(_always_bad, catalogue=catalogue, allowed_claim_ids=(real_id,),
                                fallback_lines=("Bản dựng tất định.",))
    check(out["source"] == "DETERMINISTIC" and len(out["attempts"]) == 2,
          f"4A §31: draft sai phải bị từ chối, thử lại đúng MỘT lần rồi rơi về bản tất định, "
          f"đang là {out['source']}/{len(out['attempts'])} lượt")

    def _raises(_violations):
        raise RuntimeError("model down")

    out = cmp.compose_narrative(_raises, catalogue=catalogue, allowed_claim_ids=(real_id,),
                                fallback_lines=("Bản dựng tất định.",))
    check(out["source"] == "DETERMINISTIC",
          "4A §32: mô hình hỏng vẫn phải ra được báo cáo hợp lệ về kỹ thuật")
    check(all(cmp.deterministic_section_lines(s) for s in report["_sectionObjects"]),
          "4A §32: có section không dựng được nếu không có mô hình")

    # --- §35: SECTION 1 echoes the snapshot and cannot recalculate -------------------------------

    values = section1.structure_values(chart)
    identity = built.input_identity
    check(values["lunarDay"] == identity["lunar"]["day"]
          and values["lunarMonth"] == identity["lunar"]["month"]
          and values["lunarYear"] == identity["lunar"]["year"],
          "4A §35: ngày âm lịch của Section 1 không khớp UnifiedSemanticSnapshot")
    check(values["hourBranch"] == identity["hourBranch"],
          "4A §35: chi giờ của Section 1 không khớp snapshot")
    check(values["gender"] == identity["gender"],
          "4A §35: giới tính của Section 1 không khớp snapshot")
    check(values["locationUsed"] is False and values["timezoneUsed"] is False,
          "4A §7: Section 1 phải nói rõ lá số không dùng kinh độ/múi giờ")
    check(values["cucName"] == chart["cucName"] and values["cuc"] == chart["cuc"],
          "4A §35: cục của Section 1 không khớp lá số")

    section_one = sections["INPUT_AND_STRUCTURE"]
    check(section_one.interpretation_claim_ids == (),
          "4A §7: Section 1 không được có lớp luận giải")
    mutated = dict(chart)
    mutated["highlights"] = dict(chart["highlights"])
    mutated["highlights"]["menhStars"] = ["KHÔNG PHẢI SAO NÀY"]
    check(section1.structure_values(mutated)["cucName"] == values["cucName"],
          "4A §35: đổi phần văn/tóm lược lại đổi được giá trị kỹ thuật của Section 1")

    # --- §36: SECTION 2 ---------------------------------------------------------------------------

    foundation_section = sections["FOUNDATION"]
    numbers = [sub.number for sub in foundation_section.subsections]
    check(numbers == ["2.1", "2.2", "2.3", "2.4"],
          f"4A §8: Section 2 phải có đủ bốn tiểu mục, đang là {numbers}")
    text_2_1 = " ".join(foundation_section.subsections[0].technical_lines_vi)
    check("Âm Nữ" in text_2_1 and "thuận" in text_2_1,
          f"4A §36: YinYangProfile của lá số 6/5/1987 nữ phải là Âm Nữ / thuận, đang là {text_2_1!r}")
    text_2_2 = " ".join(foundation_section.subsections[1].technical_lines_vi)
    check("Hỏa" in text_2_2 and "Mộc" in text_2_2,
          f"4A §36: quan hệ Mệnh–Cục phải nêu đủ hai hành, đang là {text_2_2!r}")
    check("thuận lợi" not in text_2_2,
          "4A §8: CỤC SINH MỆNH bị tự động dịch thành 'cuộc đời thuận lợi' mà không có quy tắc")
    for sub in foundation_section.subsections:
        # §35 inverts what this used to assert. The foundation is now *required* to interpret all
        # four facets, so "FACT_ONLY everywhere" is the failure and SOURCED is the expectation — and
        # SOURCED is only meaningful if it is backed by claims whose rules really are publishable,
        # which is what the second half checks. Asserting the status alone would let a subsection
        # declare a reading it does not have.
        check(sub.interpretation_status == cmp.INTERPRETATION_SOURCED,
              f"4A §35: {sub.number} vẫn FACT_ONLY — phần nền phải có luận giải sản phẩm")
        check(bool(sub.interpretation_claim_ids),
              f"4A §35: {sub.number} khai SOURCED nhưng không có claim luận giải nào")
    tu_hoa_claims = [catalogue.get(cid) for cid in foundation_section.subsections[3].technical_claim_ids]
    for claim in tu_hoa_claims:
        layers = tuple((claim.layer_signature or {}).get("layers") or ())
        check(layers == ("NATAL",),
              f"4A §36: tứ hóa 2.4 lẫn lớp vận — {claim.text_vi!r} mang lớp {layers}")
    check(all("Chang Sheng" not in line and "Bát Tự" not in line
              for line in foundation_section.subsections[2].technical_lines_vi),
          "4A §36: vòng Tràng Sinh Tử Vi bị lẫn Trường Sinh Bát Tự")

    # --- §37: SECTION 3 ---------------------------------------------------------------------------

    core = sections["CORE_MENH_THAN_PHUC"]
    numbers = [sub.number for sub in core.subsections]
    check(numbers == ["3.1", "3.2", "3.3", "3.4"],
          f"4A §10: Section 3 phải có 3.1–3.4, đang là {numbers}")
    for sub in core.subsections[:3]:
        checked = sub.facets_checked
        missing = [name for name in pc.FACET_NAMES if name not in checked]
        check(not missing,
              f"4A §11/§37: {sub.number} không chứng minh đã kiểm facet {missing}")
        not_evaluated = [n for n, status in checked.items() if status == pc.STATUS_NOT_EVALUATED]
        check(not not_evaluated,
              f"4A §11: {sub.number} còn facet chưa ai kiểm: {not_evaluated}")
    than_lines = " ".join(core.subsections[1].technical_lines_vi
                          + core.subsections[1].interpretation_lines_vi)
    check("30" not in than_lines or "KHÔNG" in than_lines,
          "4A §12: Section 3.2 dùng luật cứng 'Mệnh trước 30 / Thân sau 30'")
    check("THAN_AS_LIFE_AFTER_THIRTY" in core.blocked_assertions,
          "4A §12: Section 3 không ghi nhận đã từ chối luật mốc 30 tuổi")
    for blocked in section3.PHUC_BLOCKED_ASSERTIONS:
        check(blocked in core.blocked_assertions,
              f"4A §13: Section 3 không ghi nhận đã từ chối kết luận {blocked}")
    phuc_text = " ".join(core.subsections[2].technical_lines_vi)
    for forbidden in ("thọ", "tổ tiên", "nghiệp"):
        check(forbidden not in phuc_text,
              f"4A §13: Phúc Đức bị tự động chuyển thành kết luận {forbidden!r} mà không có quy tắc")
    check(core.synthesis is not None and core.synthesis.output_claim_ids == (),
          "4A §14: 3.4 sinh claim kỹ thuật mới trong khi chưa có quy tắc tổng hợp có tên")
    check(core.synthesis.synthesis_rule_ids == tuple(sorted(cmp.SYNTHESIS_RULES)),
          "4A §14: 3.4 khai quy tắc tổng hợp không có trong registry")
    diagnostic_terms = set(rp.diagnostic_only_terms())
    core_text = " ".join(
        line for sub in core.subsections
        for line in (*sub.technical_lines_vi, *sub.interpretation_lines_vi))
    for term in diagnostic_terms:
        check(term not in core_text,
              f"4A §37: khái niệm DIAGNOSTIC_ONLY {term!r} rò vào Section 3")

    # --- §38: SECTION 4 ---------------------------------------------------------------------------

    patterns_section = sections["PATTERNS_AND_HIGHLIGHTS"]
    section4_text = " ".join(
        line for sub in patterns_section.subsections
        for line in (*sub.technical_lines_vi, *sub.interpretation_lines_vi))
    for claim_id in patterns_section.technical_claim_ids:
        claim = catalogue.get(claim_id)
        if not claim.ontology_type:
            continue
        check(claim.ontology_type in section4.NARRATIVE_TYPES,
              f"4A §38: Section 4 kể loại {claim.ontology_type} không được vào bản luận")
        check(claim.reportability != rp.DIAGNOSTIC_ONLY,
              f"4A §38: khái niệm DIAGNOSTIC_ONLY {claim.concept_id} vào bản luận")
    for term in diagnostic_terms:
        check(term not in section4_text,
              f"4A §38: bộ sao chẩn đoán {term!r} vào bản luận Section 4")
    for term in v2.DEPRECATED_ASSERTION_TERMS:
        check(term not in section4_text,
              f"4A §38: tên khái niệm V1 đã nghỉ {term!r} còn trong Section 4")
    for term in diagnostic_terms:
        check(not claims.rendered_as_named_pattern(section4_text, term),
              f"4A §17: {term!r} bị viết như một 'cách'")
    offending = cmp.qualification_violations(section4_text)
    check(not offending,
          f"4A §18: Section 4 dùng chữ định phẩm {offending} khi chưa có quy tắc đã kiểm chứng")
    for blocked in section4.BLOCKED_ASSERTIONS:
        check(blocked in patterns_section.blocked_assertions,
              f"4A §18: Section 4 không ghi nhận đã từ chối {blocked}")
    check(any(b.startswith("DIAGNOSTIC_ONLY_WITHHELD:") for b in patterns_section.blocked_assertions),
          "4A §20: Section 4 không công bố các khái niệm DIAGNOSTIC_ONLY đã giữ lại")

    # --- §39: the Bát Tự cross-check is a mandatory slot, and an honest one ----------------------

    bazi_set = ctx.bazi()
    allowed_bazi = set()
    for record in bazi_set.bazi_records:
        allowed_bazi.update(record.fact_ids)
    for section in report["_sectionObjects"]:
        check(section.bazi_cross_check is not None,
              f"4A §39: {section.section_id} thiếu ô đối chiếu Bát Tự bắt buộc")
        for sub in section.subsections:
            cross = sub.cross_check
            check(cross is not None,
                  f"4A §39: {section.section_id}/{sub.number} thiếu ô đối chiếu Bát Tự")
            check(cross.verdict == cmp.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE,
                  f"4A §39: {sub.number} kết luận tương ứng {cross.verdict} trong khi registry "
                  f"quy tắc liên hệ hai hệ đang rỗng")
            check(cross.rule_id == "",
                  f"4A §39: {sub.number} viện dẫn quy tắc liên hệ {cross.rule_id!r} không có thật")
            stray = set(cross.bazi_fact_ids) - allowed_bazi
            check(not stray,
                  f"4A §39: {sub.number} trích dữ kiện Bát Tự ngoài lựa chọn của Phase 3D: "
                  f"{sorted(stray)[:2]}")
    check(cmp.CROSS_SYSTEM_RULES == {},
          "4A §21: registry quy tắc liên hệ hai hệ không còn rỗng — mọi verdict phải khai nguồn")

    # --- §25: the status object tells the two failures apart ------------------------------------

    status = cmp.report_status(report["_sectionObjects"])
    check(status.status == cmp.STATUS_COMPLETE_WITH_SOURCE_PENDING,
          f"4A §25: báo cáo giữ đúng các mệnh đề chưa đủ nguồn thì phải là "
          f"COMPLETE_WITH_SOURCE_PENDING, đang là {status.status}")
    check(not status.incomplete_sections,
          f"4A §25: còn section chưa hoàn thành {status.incomplete_sections}")
    truncated = cmp.report_status([s for s in report["_sectionObjects"]
                                   if s.section_id != "CORE_MENH_THAN_PHUC"])
    check(truncated.status == cmp.STATUS_ERROR
          and "CORE_MENH_THAN_PHUC" in truncated.incomplete_sections,
          "4A §25: thiếu hẳn một section bắt buộc mà báo cáo vẫn không ERROR")

    # --- Mutations: each one must be caught -----------------------------------------------------

    def _mutation(label: str, fn) -> None:
        try:
            fn()
        except (cmp.CompositionError, creg.CompositionError, rl.RelevanceError):
            return
        check(False, f"4A mutation {label}: không bị bắt")

    _mutation("M1 — ReportSection mang claim id cũ", lambda: cmp.ReportSection(
        section_id="X", title_vi="x", semantic_snapshot_id=built.semantic_snapshot_id,
        provenance_hash="p", relevance_set_id="r", technical_claim_ids=("c_5e46f3ed20ee",),
        completeness=rl.COMPLETE, source_status=cmp.SOURCE_LOCKED))
    _mutation("M2 — tóm tắt dùng claim ngoài section", lambda: cmp.ReportSection(
        section_id="X", title_vi="x", semantic_snapshot_id=built.semantic_snapshot_id,
        provenance_hash="p", relevance_set_id="r",
        technical_claim_ids=(f"{cmp.SEMANTIC_CLAIM_PREFIX}aaaaaaaaaaaa",),
        summary_claim_ids=(f"{cmp.SEMANTIC_CLAIM_PREFIX}bbbbbbbbbbbb",),
        completeness=rl.COMPLETE, source_status=cmp.SOURCE_LOCKED))
    _mutation("M3 — ReportSection không có semantic_snapshot_id", lambda: cmp.ReportSection(
        section_id="X", title_vi="x", semantic_snapshot_id="", provenance_hash="p",
        relevance_set_id="r", completeness=rl.COMPLETE, source_status=cmp.SOURCE_LOCKED))
    _mutation("M4 — tổng hợp sinh claim mới mà không có quy tắc",
              lambda: cmp.CoreProfileSynthesis(input_claim_ids=("a",), synthesis_rule_ids=(),
                                               output_claim_ids=("b",)))
    _mutation("M5 — kết luận tương ứng Bát Tự mà không có quy tắc",
              lambda: cmp.BaziCrossCheck(subsection="3.1", verdict=cmp.CROSS_CHECK_SUPPORTS))
    _mutation("M6 — khai SOURCED mà không có claim luận giải",
              lambda: cmp.Subsection(number="9.9", title_vi="x",
                                     interpretation_status=cmp.INTERPRETATION_SOURCED))
    _mutation("M7 — slot FUTURE lại khai relevance section",
              lambda: creg.SectionSlot(section_id="X", order=99, state=creg.STATE_FUTURE,
                                       title_vi="x", relevance_section_ids=("CORE_MENH",)))
    _mutation("M8 — slot đã migrate mà không dựng từ relevance set",
              lambda: creg.SectionSlot(section_id="X", order=99, state=creg.STATE_REQUIRED,
                                       title_vi="x"))
    _mutation("M9 — hai slot trùng thứ tự", lambda: creg.ReportCompositionDefinition(
        slots=(creg.SectionSlot("A", 1, creg.STATE_REQUIRED, "a", ("CORE_MENH",)),
               creg.SectionSlot("B", 1, creg.STATE_REQUIRED, "b", ("CORE_PHUC",)))))
    _mutation("M10 — hai slot trùng id", lambda: creg.ReportCompositionDefinition(
        slots=(creg.SectionSlot("A", 1, creg.STATE_REQUIRED, "a", ("CORE_MENH",)),
               creg.SectionSlot("A", 2, creg.STATE_REQUIRED, "b", ("CORE_PHUC",)))))
    _mutation("M11 — composition không có section bắt buộc nào",
              lambda: creg.ReportCompositionDefinition(
                  slots=(creg.SectionSlot("A", 1, creg.STATE_FUTURE, "a"),)))
    _mutation("M12 — trạng thái báo cáo lạ",
              lambda: cmp.ReportCompositionStatus(composition_version="2.0", status="FINE"))

    # A second chart, because a composition that only works on the fixture it was written against is
    # not a composition. Determinism is checked on the same chart built twice.
    for fixture in ((5, 2, 1992, 5, "nam", 2026), (12, 11, 1975, 3, "nam", 2026)):
        other_chart = tuvi.build_chart(*fixture).to_dict()
        other_report = cmp.build_report(other_chart)
        check(other_report["status"]["status"] in (cmp.STATUS_COMPLETE,
                                                   cmp.STATUS_COMPLETE_WITH_SOURCE_PENDING),
              f"4A: lá số {fixture} không dựng được báo cáo hợp lệ")
        check(len(other_report["sections"]) == len(creg.DEFINITION.sections),
              f"4A: lá số {fixture} thiếu section")
        again = cmp.build_report(tuvi.build_chart(*fixture).to_dict())
        check(json.dumps(again["sections"], ensure_ascii=False, sort_keys=True)
              == json.dumps(other_report["sections"], ensure_ascii=False, sort_keys=True),
              f"4A: composition không tất định trên lá số {fixture}")

    print(
        f"  phase4a — composition {creg.COMPOSITION_VERSION_ID} hash {creg.registry_hash()}, "
        f"{len(definition.required_sections)} section bắt buộc / "
        f"{len(definition.future_sections)} section để lại cho 4B–4C, "
        f"{len(catalogue.legacy_to_semantic)} claim đã migrate sang id ngữ nghĩa, "
        f"{len(cmp.SYNTHESIS_RULES)} quy tắc tổng hợp và {len(cmp.CROSS_SYSTEM_RULES)} quy tắc "
        f"liên hệ hai hệ."
    )


def check_phase4b_topics() -> None:
    """Phase 4B §36–§43 — the ten topic readings, and the mutations that must break them.

    The shape of this suite follows the brief's own order, and the mutations are the load-bearing
    half. A composition that merely *happens* to say nothing about divorce today is not the same as
    one that cannot; §38–§42 ask for the second, so each of those blocks poses the forbidden claim
    directly and requires the type system or a guard to refuse it.
    """
    import os  # noqa: PLC0415 — only this check reads the environment

    from fate_reader import (  # noqa: PLC0415 — Phase 4B modules, imported where they are used
        composition as cmp, composition_registry as creg, palace_context as pc,
        pattern_engine_v2 as e2, pattern_registry_v2 as v2, relevance as rl, reportability as rp,
        snapshot as sn, topics as tp,
    )

    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    built = sn.build(chart)
    report = cmp.build_report(chart)
    ctx = report["_context"]
    catalogue = ctx.catalogue
    definition = creg.DEFINITION
    section = {s.section_id: s for s in report["_sectionObjects"]}["TOPICS"]
    built_topics = tp.build_topics(ctx)
    by_topic = {t.slot.topic_id: t for t in built_topics}

    # --- §1: which topics moved, and which deliberately did not ---------------------------------

    check(definition.topic_ids == ("PERSONALITY", "CAREER", "FINANCE", "RELATIONSHIP", "FAMILY",
                                   "CHILDREN", "SOCIAL", "PROPERTY", "HEALTH", "INNER_LIFE"),
          f"4B §1: mười chủ đề phải đúng thứ tự brief, đang là {definition.topic_ids}")
    check(definition.future_sections == (),
          f"4C §26: composition không được còn section FUTURE nào, đang là "
          f"{definition.future_sections}")
    check(len(section.subsections) == 10,
          f"4B §1: TOPICS phải có đủ 10 tiểu mục, đang có {len(section.subsections)}")

    # --- §2: the freeze. Nothing about the astrology may have moved -----------------------------

    check(built.semantic_snapshot_id == "463fe46fbe7009b7",
          f"4B §2: semantic_snapshot_id đã đổi ({built.semantic_snapshot_id}) — PHASE4B_BLOCKED, "
          f"Phase 4B không được đụng vào dữ kiện tử vi")
    check(built.provenance_hash == "0a16e798eabf3520",
          f"4B §2: provenance_hash đã đổi ({built.provenance_hash}) mà registry nguồn không đổi")
    check(built.report_build_id != "99211ecad9038eee",
          "4B §31: report_build_id PHẢI đổi vì composition chủ đề đã tham gia vào nó")
    moved = sn.digest({
        "semantic": built.semantic_snapshot_id, "provenance": built.provenance_hash,
        "composition": sn.REPORT_COMPOSITION_VERSION, "compositionRegistry": "0" * 16,
        "narrative": sn.NARRATIVE_POLICY_VERSION, "claimRenderer": sn.CLAIM_RENDERER_VERSION,
    })
    check(moved != built.report_build_id,
          "4B §31: registry chủ đề không tham gia vào report_build_id")

    # --- §3: the server owns the topic structure ------------------------------------------------

    def _rejects_topics(requested, why: str) -> None:
        try:
            definition.assert_client_topics(requested)
        except creg.TopicError:
            return
        check(False, f"4B §3: {why}")

    _rejects_topics(["CAREER"], "client bỏ được chủ đề bắt buộc")
    _rejects_topics([*definition.topic_ids, "CAREER"], "topic id lặp lại vẫn được nhận")
    _rejects_topics([*definition.topic_ids, "ASTROLOGY_HOROSCOPE"],
                    "client tiêm được chủ đề tự nghĩ ra")
    check(definition.assert_client_topics(list(reversed(definition.topic_ids)))
          == definition.topic_ids,
          "4B §3: client đảo thứ tự chủ đề mà server không áp lại thứ tự của mình")
    check([sub.number for sub in section.subsections]
          == [definition.topic(t).number for t in definition.topic_ids],
          "4B §3: TOPICS dựng không đúng thứ tự server khai")
    # Section ids are stable; only the display heading may move. Proving it needs the id to survive
    # a heading change, which is exactly what a renamed title must not disturb.
    renamed = creg.TopicSlot(creg.TOPIC_CAREER, 2, "5.2", "Công việc & sự nghiệp", "TOPIC_CAREER")
    check(renamed.topic_id == definition.topic(creg.TOPIC_CAREER).topic_id
          and renamed.relevance_section_id
          == definition.topic(creg.TOPIC_CAREER).relevance_section_id,
          "4B §3: đổi tiêu đề hiển thị lại làm đổi id chủ đề")

    # --- §4: one dependency registry, and Phase 3D wins -----------------------------------------

    for slot in definition.ordered_topics:
        check(slot.relevance_section_id in rl.SECTION_DEPENDENCIES,
              f"4B §4: chủ đề {slot.topic_id} trỏ tới mục phụ thuộc {slot.relevance_section_id} "
              f"không có trong registry Phase 3D")
    check(definition.topic_ids == tuple(
        definition.topic_for_relevance(s).topic_id
        for s in creg.TOPIC_RELEVANCE_SECTION_IDS),
        "4B §4: ánh xạ chủ đề ↔ mục phụ thuộc không phải song ánh")
    # The framework the brief printed, checked against the registry that owns it. A mismatch is not
    # a test failure to be edited away — §4 says the Phase 3D registry wins, so this is the place
    # the two are compared rather than silently allowed to drift.
    expected = {
        creg.TOPIC_CAREER: (("MENH", "QUAN_LOC"), ("TAI_BACH", "THIEN_DI", "NO_BOC")),
        creg.TOPIC_FINANCE: (("TAI_BACH",), ("MENH", "QUAN_LOC", "DIEN_TRACH", "PHUC_DUC")),
        creg.TOPIC_RELATIONSHIP: (("PHU_THE",), ("MENH", "PHUC_DUC", "TU_TUC")),
        creg.TOPIC_FAMILY: (("PHU_MAU", "HUYNH_DE"), ("PHUC_DUC", "MENH")),
        creg.TOPIC_CHILDREN: (("TU_TUC",), ("MENH", "PHUC_DUC", "PHU_THE")),
        creg.TOPIC_SOCIAL: (("NO_BOC",), ("THIEN_DI", "MENH", "QUAN_LOC")),
        creg.TOPIC_PROPERTY: (("DIEN_TRACH",), ("TAI_BACH", "QUAN_LOC", "PHUC_DUC")),
        creg.TOPIC_HEALTH: (("TAT_ACH",), ("MENH", "PHUC_DUC")),
        creg.TOPIC_INNER_LIFE: (("PHUC_DUC",), ("MENH", "TAT_ACH")),
    }
    for topic_id, (primary, supporting) in expected.items():
        dep = rl.SECTION_DEPENDENCIES[definition.topic(topic_id).relevance_section_id]
        check(tuple(dep.primary_palaces) == primary and tuple(dep.supporting_palaces) == supporting,
              f"4B §4: khung cung của {topic_id} lệch khỏi registry Phase 3D — "
              f"{dep.primary_palaces}/{dep.supporting_palaces}")

    # --- §5: one palace formula, proved applied -------------------------------------------------

    for topic in built_topics:
        checked = topic.subsection.facets_checked
        palaces = {key.split(".", 1)[0] for key in checked}
        check(palaces, f"4B §5: {topic.slot.topic_id} không đọc cung nào")
        for palace_id in palaces:
            missing = [name for name in pc.FACET_NAMES
                       if f"{palace_id}.{name}" not in checked]
            check(not missing,
                  f"4B §5/§37: {topic.slot.topic_id}/{palace_id} không chứng minh đã kiểm facet "
                  f"{missing}")
        stale = [key for key, status in checked.items() if status == pc.STATUS_NOT_EVALUATED]
        check(not stale,
              f"4B §37: {topic.slot.topic_id} còn facet chưa ai kiểm: {stale[:3]}")
    # §37 — every palace a topic reads is the *same* PalaceReadingContext object the engine built,
    # not a resident-star lookup of its own. The mutation is posed by comparing against Phase 2.
    context_set, _ontology = e2.natal_reading_model_v2(chart, built.semantic_snapshot_id)
    known_refs = {c.context_id for c in context_set.contexts_by_palace_id.values()}
    for topic in built_topics:
        refs = (*topic.reading_context.primary_palace_context_refs,
                *topic.reading_context.supporting_palace_context_refs)
        check(refs, f"4B §5: {topic.slot.topic_id} không tham chiếu PalaceReadingContext nào")
        stray = [r for r in refs if r not in known_refs]
        check(not stray,
              f"4B §5: {topic.slot.topic_id} dùng context lạ {stray[:2]} — có resolver cung thứ hai")

    # --- §6: the read model is a read model -----------------------------------------------------

    for topic in built_topics:
        rc = topic.reading_context
        check(rc.semantic_snapshot_id == built.semantic_snapshot_id
              and rc.provenance_hash == built.provenance_hash,
              f"4B §6: TopicReadingContext của {rc.topic_id} không gắn với snapshot hiện hành")
        check(rc.relevance_set_id.startswith(topic.slot.relevance_section_id)
              and rl.registry_hash() in rc.relevance_set_id,
              f"4B §6: relevance_set_id của {rc.topic_id} không nêu đúng mục và phiên bản registry")
        check(rc.technical_claim_ids == topic.subsection.technical_claim_ids,
              f"4B §6: read model của {rc.topic_id} lệch khỏi tiểu mục đã dựng")

    def _mutation(label: str, fn) -> None:
        try:
            fn()
        except (tp.TopicError, cmp.CompositionError, creg.CompositionError, rl.RelevanceError):
            return
        check(False, f"4B mutation {label}: không bị bắt")

    _mutation("M1 — TopicReadingContext không gắn snapshot", lambda: tp.TopicReadingContext(
        semantic_snapshot_id="", provenance_hash="p", topic_id="CAREER", relevance_set_id="r"))
    _mutation("M2 — một cung vừa chính vừa hỗ trợ", lambda: tp.TopicReadingContext(
        semantic_snapshot_id="s", provenance_hash="p", topic_id="CAREER", relevance_set_id="r",
        primary_palace_context_refs=("ctx:MENH",), supporting_palace_context_refs=("ctx:MENH",)))
    _mutation("M3 — read model mang claim id cũ", lambda: tp.TopicReadingContext(
        semantic_snapshot_id="s", provenance_hash="p", topic_id="CAREER", relevance_set_id="r",
        technical_claim_ids=("c_5e46f3ed20ee",)))

    # --- §7, §36: claim-first, with no orphan technical assertion -------------------------------

    for topic in built_topics:
        sub = topic.subsection
        approved = {catalogue.get(cid).text_vi for cid in sub.technical_claim_ids
                    if catalogue.get(cid)}
        orphan = [line for line in sub.technical_lines_vi if line not in approved]
        check(not orphan,
              f"4B §36: {topic.slot.topic_id} có mệnh đề kỹ thuật không claim nào đỡ: {orphan[:2]}")
        for claim_id in sub.technical_claim_ids:
            claim = catalogue.get(claim_id)
            check(claim is not None,
                  f"4B §7: {topic.slot.topic_id} tham chiếu claim {claim_id} ngoài tập đã duyệt")
            check(claim_id.startswith(cmp.SEMANTIC_CLAIM_PREFIX),
                  f"4B §7: {topic.slot.topic_id} còn dùng claim id cũ {claim_id}")
            check(claim.reportability != rp.DIAGNOSTIC_ONLY,
                  f"4B §9: khái niệm DIAGNOSTIC_ONLY {claim.concept_id} vào bản luận chủ đề")
        allowed_facts = set(ctx.relevance(topic.slot.relevance_section_id).fact_ids)
        for claim_id in sub.technical_claim_ids:
            stray = set(catalogue.get(claim_id).fact_ids) - allowed_facts
            check(not stray,
                  f"4B §36: {topic.slot.topic_id} dùng fact ngoài SectionRelevanceSet: "
                  f"{sorted(stray)[:2]}")

    # §36 — no unrelated palace leakage. A topic's facts must come from palaces its dependency
    # names; the check is on the relevance set's own subject refs, which is where a leak would land.
    # ``than_role`` is part of that declaration: a topic that declares one legitimately reads
    # whichever cung holds Thân on *this* chart, so the allowance is resolved rather than listed.
    than_palace = rl.RelevanceContext(snapshot=built, chart=chart).than_palace_id
    for topic in built_topics:
        relevance_set = ctx.relevance(topic.slot.relevance_section_id)
        dep = rl.SECTION_DEPENDENCIES[topic.slot.relevance_section_id]
        allowed_palaces = set(dep.palaces)
        if dep.than_role:
            allowed_palaces.add(than_palace)
        for record in relevance_set.records:
            if record.relevance_type == rl.DIAGNOSTIC or "|" not in record.subject_ref:
                continue
            palace_id = tp._palace_id(record.subject_ref)  # noqa: SLF001
            if not palace_id or palace_id.startswith("bazi"):
                continue
            check(palace_id in allowed_palaces,
                  f"4B §36: {topic.slot.topic_id} nhận dữ kiện từ cung {palace_id} ngoài phụ thuộc")

    # --- §8, §10, §38: four layers, and interpretation only from a rule -------------------------

    for topic in built_topics:
        sub = topic.subsection
        # §34's coverage target, asserted per topic rather than counted in aggregate: a total that
        # said "9 of 10 interpreted" would pass while the same topic failed on every chart.
        check(sub.interpretation_status == cmp.INTERPRETATION_SOURCED,
              f"4B §34: {topic.slot.topic_id} vẫn FACT_ONLY — không đạt mục tiêu phủ luận giải")
        check(bool(sub.interpretation_claim_ids),
              f"4B §8/§10: {topic.slot.topic_id} khai SOURCED mà không có claim luận giải")
        check(sub.interpretation_lines_vi,
              f"4B §8: {topic.slot.topic_id} thiếu lớp B")
        check(sub.cross_check is not None,
              f"4B §8/§24: {topic.slot.topic_id} thiếu ô đối chiếu Bát Tự bắt buộc")
        check(sub.summary is not None and sub.summary.text_vi,
              f"4B §8/§26: {topic.slot.topic_id} thiếu phần tóm tắt dễ hiểu")
    check(cmp.INTERPRETATION_RULES == {},
          "4B §10: registry quy tắc luận giải không còn rỗng — mọi lớp B phải khai nguồn")
    _mutation("M4 — chủ đề khai luận giải SOURCED mà không có claim",
              lambda: cmp.Subsection(number="5.2", title_vi="x",
                                     interpretation_status=cmp.INTERPRETATION_SOURCED))
    _mutation("M5 — kết luận Bát Tự SUPPORTS mà không có quy tắc liên hệ",
              lambda: cmp.BaziCrossCheck(subsection="5.2", verdict=cmp.CROSS_CHECK_SUPPORTS))
    _mutation("M6 — TopicConclusion có nội dung mà không dẫn claim",
              lambda: tp.TopicConclusion(topic_id="CAREER", strengths=("mạnh về tổ chức",)))
    _mutation("M7 — TopicConclusion khai độ tin cậy mà không dẫn claim",
              lambda: tp.TopicConclusion(topic_id="CAREER", confidence="HIGH"))
    _mutation("M8 — trạng thái chủ đề lạ",
              lambda: tp.TopicSectionStatus(topic_id="CAREER", status="FINE"))
    _mutation("M9 — thiếu phụ thuộc mà không phải ERROR", lambda: tp.TopicSectionStatus(
        topic_id="CAREER", required_dependencies=("QUAN_LOC",), resolved_dependencies=(),
        status=tp.TOPIC_COMPLETE))
    _mutation("M10 — chủ đề không khai mục phụ thuộc nào",
              lambda: creg.TopicSlot("X", 99, "9.9", "x", ""))
    _mutation("M11 — hai chủ đề trùng id", lambda: creg.ReportCompositionDefinition(
        topics=(creg.TopicSlot("A", 1, "9.1", "a", "TOPIC_CAREER"),
                creg.TopicSlot("A", 2, "9.2", "b", "TOPIC_FINANCE"))))
    _mutation("M12 — hai chủ đề trùng thứ tự", lambda: creg.ReportCompositionDefinition(
        topics=(creg.TopicSlot("A", 1, "9.1", "a", "TOPIC_CAREER"),
                creg.TopicSlot("B", 1, "9.2", "b", "TOPIC_FINANCE"))))

    # --- §9: the engine orders the facts, and the priority is Phase 3D's ------------------------

    for topic in built_topics:
        relevance_set = ctx.relevance(topic.slot.relevance_section_id)
        ranks = []
        for claim_id in topic.subsection.technical_claim_ids:
            claim = catalogue.get(claim_id)
            tier = tp._tier_of(claim, relevance_set)  # noqa: SLF001
            ranks.append(rl.RELEVANCE_ORDER.get(tier, len(rl.RELEVANCE_ORDER) + 1))
        check(ranks == sorted(ranks),
              f"4B §9: {topic.slot.topic_id} không xếp theo PRIMARY → DIRECT → STRUCTURAL_SUPPORT "
              f"→ CONTEXTUAL")
        narrated = set(topic.subsection.technical_lines_vi)
        for claim_id in topic.subsection.technical_claim_ids:
            claim = catalogue.get(claim_id)
            tier = tp._tier_of(claim, relevance_set)  # noqa: SLF001
            if claim.text_vi in narrated:
                allowed_tiers = tp.NARRATIVE_TIERS_BY_TOPIC.get(
                    topic.slot.topic_id, tp.NARRATIVE_TIERS)
                check(tier in allowed_tiers,
                      f"4B §9: {topic.slot.topic_id} kể dữ kiện bậc {tier} vào phần trình bày chính")

    # --- §12, §27: PERSONALITY does not reprint Section 3 ---------------------------------------

    core = {s.section_id: s for s in report["_sectionObjects"]}["CORE_MENH_THAN_PHUC"]
    core_lines = {line for sub in core.subsections for line in sub.technical_lines_vi}
    personality = by_topic[creg.TOPIC_PERSONALITY].subsection
    check(len(personality.technical_lines_vi) < len(core_lines),
          f"4B §27: PERSONALITY chép lại nguyên khối kỹ thuật của Mục 3 "
          f"({len(personality.technical_lines_vi)} vs {len(core_lines)} dòng)")
    check(personality.technical_claim_ids,
          "4B §27: PERSONALITY không tham chiếu claim nào — tham chiếu là cách thay cho chép lại")
    check(any("Mệnh – Thân – Phúc" in line for line in personality.interpretation_lines_vi),
          "4B §27: PERSONALITY không dẫn người đọc về mục Mệnh – Thân – Phúc")

    # --- §24, §25, §39: the Bát Tự slot ---------------------------------------------------------

    for topic in built_topics:
        cross = topic.subsection.cross_check
        relevance_set = ctx.relevance(topic.slot.relevance_section_id)
        check(cross.verdict == cmp.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE,
              f"4B §24: {topic.slot.topic_id} kết luận {cross.verdict} trong khi registry quy tắc "
              f"liên hệ hai hệ đang rỗng")
        check(cross.rule_id == "",
              f"4B §24: {topic.slot.topic_id} viện dẫn quy tắc liên hệ không có thật")
        selected = set()
        for record in relevance_set.bazi_records:
            selected.update(record.fact_ids)
        check(set(cross.bazi_fact_ids) <= selected,
              f"4B §39: {topic.slot.topic_id} trích dữ kiện Bát Tự ngoài lựa chọn Phase 3D")
        dep = rl.SECTION_DEPENDENCIES[topic.slot.relevance_section_id]
        if not dep.bazi_domains:
            check(topic.status.bazi_cross_check_status == tp.BAZI_SLOT_EMPTY_DOMAIN
                  and not cross.bazi_fact_ids,
                  f"4B §25: {topic.slot.topic_id} không khai miền Bát Tự nào mà vẫn dựng được đối "
                  f"chiếu — đây là chỗ cấm bịa tương ứng")
            check(cross.note_vi == tp.EMPTY_BAZI_NOTE_VI,
                  f"4B §25: {topic.slot.topic_id} không nói rõ ruleset chưa có đối chiếu Bát Tự")
        check(topic.status.bazi_cross_check_status in tp.BAZI_SLOT_STATUSES,
              f"4B §24: {topic.slot.topic_id} thiếu trạng thái ô đối chiếu")
    for topic_id in (creg.TOPIC_HEALTH, creg.TOPIC_RELATIONSHIP):
        status = by_topic[topic_id].status
        check(status.bazi_cross_check_status == tp.BAZI_SLOT_EMPTY_DOMAIN,
              f"4B §25: {topic_id} phải giữ miền Bát Tự trống đúng như registry khai")
        check(f"BAZI_DOMAIN_UNDEFINED_BY_REGISTRY:{topic_id}"
              in by_topic[topic_id].blocked_assertions,
              f"4B §25: {topic_id} không ghi nhận registry cố ý để trống miền Bát Tự")

    # --- §20, §41: health safety ----------------------------------------------------------------

    health = by_topic[creg.TOPIC_HEALTH]
    # The assertive layers only. §41 forbids *predicting* a disease, a lifespan or a death, and the
    # layer that says the section will not do those things has to be able to name them — scanning it
    # for the same words would make the disclaimer indistinguishable from the prediction.
    health_text = " ".join((*health.subsection.technical_lines_vi,
                            health.subsection.summary.text_vi,
                            health.subsection.cross_check.note_vi))
    for forbidden in ("ung thư", "đột quỵ", "tâm thần", "tử vong", "qua đời", "tuổi thọ",
                      "chẩn đoán", "mắc bệnh", "sẽ bệnh"):
        check(forbidden not in health_text.lower(),
              f"4B §41: mục sức khỏe nói {forbidden!r} — astrology không được chẩn đoán y khoa")
    disclaimer = " ".join(health.subsection.interpretation_lines_vi)
    check("không phải chẩn đoán y khoa" in disclaimer.lower(),
          "4B §20: mục sức khỏe không nói rõ đây không phải chẩn đoán y khoa")
    for promise in ("ung thư", "đột quỵ"):
        check(promise not in disclaimer.lower(),
              f"4B §41: lời rào đón của mục sức khỏe vẫn gọi tên bệnh {promise!r}")
    for blocked in ("HEALTH_AS_DISEASE_DIAGNOSIS", "HEALTH_AS_LIFESPAN_PREDICTION",
                    "HEALTH_AS_DEATH_PREDICTION", "HEALTH_AS_EXACT_MEDICAL_EVENT",
                    "HEALTH_AS_INVENTED_BAZI_CORRESPONDENCE"):
        check(blocked in health.blocked_assertions,
              f"4B §41: mục sức khỏe không ghi nhận đã từ chối {blocked}")

    # --- §13–§21: every topic records what it refused -------------------------------------------

    for topic in built_topics:
        for blocked in tp.BLOCKED_EVERY_TOPIC:
            check(blocked in topic.blocked_assertions,
                  f"4B §10: {topic.slot.topic_id} không ghi nhận đã từ chối {blocked}")
        for blocked in tp.BLOCKED_BY_TOPIC.get(topic.slot.topic_id, ()):
            check(blocked in topic.blocked_assertions,
                  f"4B: {topic.slot.topic_id} không ghi nhận đã từ chối {blocked}")
        check(blocked in section.blocked_assertions,
              f"4B §29: TOPICS không tổng hợp lại các mệnh đề đã từ chối của {topic.slot.topic_id}")

    # --- §22, §42: ontology, and §23: no qualification bypass -----------------------------------

    topics_text = " ".join(
        line for sub in section.subsections
        for line in (*sub.technical_lines_vi, *sub.interpretation_lines_vi,
                     (sub.summary.text_vi if sub.summary else ""),
                     (sub.cross_check.note_vi if sub.cross_check else "")))
    offending = cmp.qualification_violations(topics_text)
    check(not offending,
          f"4B §23: văn chủ đề dùng chữ định phẩm {offending} khi Phase 3B chưa có quy tắc")
    diagnostic_terms = set(rp.diagnostic_only_terms())
    for term in diagnostic_terms:
        check(term not in topics_text,
              f"4B §22: bộ sao chẩn đoán {term!r} vào bản luận chủ đề")
        check(not claims.rendered_as_named_pattern(topics_text, term),
              f"4B §42: {term!r} bị viết như một 'cách' trong chủ đề")
    for term in v2.DEPRECATED_ASSERTION_TERMS:
        check(term not in topics_text,
              f"4B §22: tên khái niệm V1 đã nghỉ {term!r} còn trong chủ đề")
    try:
        tp.assert_no_qualification("CAREER", ("Cách mạnh và rất tốt đẹp.",))
        check(False, "4B §23/§42: chữ định phẩm lọt qua được văn chủ đề")
    except tp.TopicError:
        pass

    # --- §26, §40: the summary may not add anything ---------------------------------------------

    for topic in built_topics:
        sub = topic.subsection
        leak = set(sub.summary.claim_ids) - set(sub.approved_claim_ids)
        check(not leak,
              f"4B §26: tóm tắt của {topic.slot.topic_id} dùng claim ngoài mục {sorted(leak)}")
        relevance_set = ctx.relevance(topic.slot.relevance_section_id)
        summary_allowed = set(relevance_set.summary_allowed_claim_ids)
        for claim_id in sub.summary.claim_ids:
            check(topic.legacy_claim_ids.get(claim_id, "") in summary_allowed,
                  f"4B §26: tóm tắt của {topic.slot.topic_id} dùng claim ngoài "
                  f"SummaryAllowedClaimSet")
        summary_text = sub.summary.text_vi
        approved_text = " ".join(catalogue.get(cid).text_vi for cid in sub.summary.claim_ids
                                 if catalogue.get(cid))
        for word in ("sẽ ", "chắc chắn", "nhất định"):
            check(word not in summary_text.lower(),
                  f"4B §40: tóm tắt của {topic.slot.topic_id} nâng mức chắc chắn bằng {word!r}")
        check(len(summary_text) <= len(approved_text) + 200,
              f"4B §40: tóm tắt của {topic.slot.topic_id} dài hơn hẳn các claim nó được phép dùng")
    _mutation("M13 — section tóm tắt bằng claim ngoài mục", lambda: cmp.ReportSection(
        section_id="TOPICS", title_vi="x", semantic_snapshot_id=built.semantic_snapshot_id,
        provenance_hash="p", relevance_set_id="r",
        technical_claim_ids=(f"{cmp.SEMANTIC_CLAIM_PREFIX}aaaaaaaaaaaa",),
        summary_claim_ids=(f"{cmp.SEMANTIC_CLAIM_PREFIX}bbbbbbbbbbbb",),
        completeness=rl.COMPLETE, source_status=cmp.SOURCE_LOCKED))

    # --- §30: completeness says which kind of finished ------------------------------------------

    for topic in built_topics:
        status = topic.status
        check(status.status in tp.TOPIC_STATUSES,
              f"4B §30: {topic.slot.topic_id} có trạng thái lạ")
        check(status.status != tp.TOPIC_ERROR,
              f"4B §30: {topic.slot.topic_id} ERROR — {status.required_dependencies} không giải "
              f"được thành cung nào")
        missing = [d for d in status.required_dependencies
                   if d not in status.resolved_dependencies]
        check(not missing,
              f"4B §30: {topic.slot.topic_id} thiếu cung chính {missing}")
        check(status.technical_complete,
              f"4B §30: {topic.slot.topic_id} không có dữ kiện kỹ thuật nào")

    # --- §32, §34: dual pipeline, flag off, and no model in the loop ----------------------------

    check(creg.FRAMEWORKS == ("OLD_REPORT", "NEW_FRAMEWORK_V1"),
          "4B §32: phải giữ được cả hai khung để đối chiếu")
    check(report["framework"] == creg.FRAMEWORK_NEW,
          "4B §32: báo cáo mới không tự khai đúng khung của nó")
    check(not (os.getenv("FATE_READER_NEW_FRAMEWORK") or "").strip(),
          "4B §32: cờ FATE_READER_NEW_FRAMEWORK phải mặc định TẮT trong Phase 4B")
    lines = cmp.deterministic_section_lines(section)
    check(len(lines) > 10 * 4,
          f"4B §34: TOPICS không dựng được đầy đủ nếu không có mô hình ({len(lines)} dòng)")
    for topic in built_topics:
        check(any(topic.slot.title_vi in line for line in lines),
              f"4B §34: bản dựng tất định thiếu tiêu đề chủ đề {topic.slot.topic_id}")

    # --- §35: no period migration ---------------------------------------------------------------

    for topic in built_topics:
        relevance_set = ctx.relevance(topic.slot.relevance_section_id)
        check(not relevance_set.period_ref,
              f"4B §35: {topic.slot.topic_id} mang PeriodRef — Phase 4B là nguyên cục/lõi")
        dep = rl.SECTION_DEPENDENCIES[topic.slot.relevance_section_id]
        check(dep.period_scope == rl.PERIOD_SCOPE_NONE,
              f"4B §35: {topic.slot.topic_id} khai phạm vi vận")
        for layer in (rl.LAYER_DECADE, rl.LAYER_ANNUAL):
            check(layer not in dep.allowed_layers,
                  f"4B §35: {topic.slot.topic_id} cho phép lớp {layer}")

    # --- §43: identity, across the corpus, and determinism --------------------------------------

    for fixture in ((5, 2, 1992, 5, "nam", 2026), (12, 11, 1975, 3, "nam", 2026),
                    (23, 9, 2001, 0, "nữ", 2026)):
        other_chart = tuvi.build_chart(*fixture).to_dict()
        other = cmp.build_report(other_chart)
        other_section = {s.section_id: s for s in other["_sectionObjects"]}["TOPICS"]
        check(len(other_section.subsections) == 10,
              f"4B §43: lá số {fixture} thiếu chủ đề")
        check(other_section.semantic_snapshot_id == other["semanticSnapshotId"],
              f"4B §43: TOPICS của lá số {fixture} không gắn cùng semantic snapshot")
        for sub in other_section.subsections:
            check(sub.cross_check is not None and sub.summary is not None,
                  f"4B §43: lá số {fixture}/{sub.number} thiếu lớp bắt buộc")
        again = cmp.build_report(tuvi.build_chart(*fixture).to_dict())
        again_section = [s for s in again["sections"] if s["sectionId"] == "TOPICS"]
        now_section = [s for s in other["sections"] if s["sectionId"] == "TOPICS"]
        check(json.dumps(again_section, ensure_ascii=False, sort_keys=True)
              == json.dumps(now_section, ensure_ascii=False, sort_keys=True),
              f"4B §43: chủ đề không tất định trên lá số {fixture}")

    print(
        f"  phase4b — composition {creg.COMPOSITION_VERSION_ID} hash {creg.registry_hash()}, "
        f"{len(definition.topic_ids)} chủ đề đã migrate, "
        f"{sum(len(t.subsection.technical_claim_ids) for t in built_topics)} claim kỹ thuật, "
        f"{sum(1 for t in built_topics if t.status.bazi_cross_check_status == tp.BAZI_SLOT_EMPTY_DOMAIN)}"
        f"/{len(built_topics)} chủ đề có miền Bát Tự trống đúng chủ ý, "
        f"{len(section.blocked_assertions)} mệnh đề đã từ chối, "
        f"{len(cmp.INTERPRETATION_RULES)} quy tắc luận giải và "
        f"{len(cmp.CROSS_SYSTEM_RULES)} quy tắc liên hệ hai hệ."
    )


def check_phase4c_periods() -> None:
    """Phase 4C §31–§39 — đại vận, lưu niên, the natal synthesis, and the mutations that must break.

    The order follows the brief. The mutations are again the load-bearing half: a section that
    happens not to predict a divorce today is not the same object as one that cannot, and §38 asks
    for the second. Each block below therefore poses the forbidden thing directly and requires a
    type or a guard to refuse it.
    """
    import os  # noqa: PLC0415 — only this check reads the environment

    from fate_reader import (  # noqa: PLC0415 — Phase 4C modules, imported where they are used
        annual as an, composition as cmp, composition_registry as creg, decade as dec,
        natal_synthesis as nsyn, period_context as pctx, periods as prd, relevance as rl,
        snapshot as sn,
    )

    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    built = sn.build(chart)
    report = cmp.build_report(chart)
    ctx = report["_context"]
    catalogue = ctx.catalogue
    definition = creg.DEFINITION
    sections = {s.section_id: s for s in report["_sectionObjects"]}
    decades = dec.build_decades(ctx)
    years = an.build_years(ctx)
    # The fact index the engine itself selected from. ``snapshot.canonical_facts`` is the component
    # document — families and scope — and only ``["index"]`` under it is keyed by fact id, so a
    # check reading the outer dict silently finds nothing and passes on an empty set.
    fact_index = pctx.relevance_context(ctx).fact_index

    # --- §2, §36: the astrology did not move ----------------------------------------------------

    check(built.semantic_snapshot_id == "463fe46fbe7009b7",
          f"4C §2: semantic_snapshot_id đã đổi ({built.semantic_snapshot_id}) — PHASE4C_BLOCKED, "
          f"Phase 4C không được đụng vào dữ kiện tử vi")
    check(built.provenance_hash == "0a16e798eabf3520",
          f"4C §2: provenance_hash đã đổi ({built.provenance_hash}) mà registry nguồn không đổi")
    check(built.report_build_id != "9ddcb371b7c2fbf0",
          "4C §27: report_build_id PHẢI đổi so với Phase 4B vì composition đã đầy đủ tám mục")
    for section in report["_sectionObjects"]:
        check(section.semantic_snapshot_id == built.semantic_snapshot_id,
              f"4C §36: {section.section_id} không gắn cùng một semantic snapshot")

    # --- §3: claim adoption is many-to-many, and there is no first-adopter map -------------------

    import inspect  # noqa: PLC0415 — the signature is the assertion

    check("section_role" not in inspect.signature(cmp.semantic_claim_id).parameters,
          "4C §3: id claim còn phụ thuộc section — một claim dùng ở nhiều mục lại thành nhiều claim")
    check("roles" not in inspect.signature(cmp.migrate_claims).parameters,
          "4C §3: migrate_claims còn nhận bản đồ vai trò 'người nhận đầu tiên'")
    adoption = catalogue.adoption_map()
    check(adoption["sharedClaimCount"] > 0,
          "4C §3: không claim nào được nhiều mục nhận — quan hệ nhiều-nhiều chưa thật sự chạy")
    check(adoption["maxSectionsPerClaim"] >= 3,
          f"4C §31: chưa có claim nào được ≥3 mục nhận (đang là "
          f"{adoption['maxSectionsPerClaim']}) — không kiểm được ca nhiều mục cùng nhận")
    shared = [r for r in catalogue.adoption_records() if len(r.section_ids) >= 3]
    for record in shared[:20]:
        for section_id in record.section_ids:
            check(record.semantic_claim_id in catalogue.claims_adopted_by(section_id),
                  f"4C §31: {section_id} nhận claim {record.semantic_claim_id} nhưng không tra "
                  f"ngược lại được — vẫn còn mô hình người-nhận-đầu-tiên")
            check(catalogue.is_adopted_by(record.semantic_claim_id, section_id),
                  f"4C §31: quan hệ nhận claim không đối xứng ở {section_id}")
        legacy = catalogue.legacy_for(record.semantic_claim_id)
        if legacy:
            check(catalogue.semantic_for(legacy) == record.semantic_claim_id,
                  f"4C §3: bản đồ id cũ ↔ id ngữ nghĩa không còn một-đối-một cho {legacy}")
    # §3 — the latent Section 3 fallback is gone. Its signature was `summary_records or migrated[:4]`,
    # which silently summarised the first four claims whenever adoption resolution came back empty.
    section3_source = (Path(__file__).resolve().parents[1] / "fate_reader" / "section3.py"
                       ).read_text(encoding="utf-8")
    check("summary_records or migrated" not in section3_source,
          "4C §3: Section 3 còn đường dự phòng che lỗi tra cứu adoption")

    # --- §4, §26: the composition is complete, server-owned, and has no FUTURE slot --------------

    check(definition.sections == ("INPUT_AND_STRUCTURE", "FOUNDATION", "CORE_MENH_THAN_PHUC",
                                  "PATTERNS_AND_HIGHLIGHTS", "TOPICS", "NATAL_SYNTHESIS",
                                  "DECADE", "ANNUAL"),
          f"4C §4: composition phải đủ tám mục đúng thứ tự, đang là {definition.sections}")
    check(definition.future_sections == (),
          f"4C §26: còn section FUTURE trong composition: {definition.future_sections}")
    check(report["status"]["status"] in (cmp.STATUS_COMPLETE, cmp.STATUS_COMPLETE_FACT_ONLY,
                                         cmp.STATUS_COMPLETE_WITH_SOURCE_PENDING),
          f"4C §26: trạng thái báo cáo {report['status']['status']} không nằm trong bộ cho phép")
    check(not report["status"]["incompleteSections"],
          f"4C §26: còn mục chưa dựng {report['status']['incompleteSections']}")
    check(cmp.STATUS_COMPLETE_FACT_ONLY in cmp.REPORT_STATUSES,
          "4C §26: thiếu trạng thái COMPLETE_FACT_ONLY")
    try:
        definition.assert_client_selection(["INPUT_AND_STRUCTURE", "TOPICS"])
        check(False, "4C §4: client bỏ được mục bắt buộc")
    except creg.CompositionError:
        pass

    # --- §5, §6: the natal synthesis concluded nothing -------------------------------------------

    synthesis_section = sections[creg.SECTION_NATAL_SYNTHESIS]
    model = nsyn.build_context(ctx)
    check(model.output_claim_ids == (),
          "4C §5: tổng hợp nguyên cục sinh claim mới trong khi SYNTHESIS_RULES rỗng")
    check(model.synthesis_rule_ids == (),
          "4C §5: SYNTHESIS_RULES không còn rỗng — mọi kết luận tổng hợp phải khai quy tắc")
    check(len(synthesis_section.subsections) == len(nsyn.PART_ORDER),
          f"4C §6: tổng hợp phải có đủ {len(nsyn.PART_ORDER)} phần A–F")
    synth_text = " ".join(
        line for sub in synthesis_section.subsections
        for line in (*sub.interpretation_lines_vi, *sub.technical_lines_vi)
    ).lower()
    for word in nsyn.AMPLIFYING_WORDS_VI:
        check(word not in synth_text,
              f"4C §5: tổng hợp dùng chữ khuếch đại {word!r} — 'lặp lại' không thành 'mạnh hơn'")
    for word in ("chưa đủ", "chưa có"):
        check(word in synth_text,
              "4C §6.F: tổng hợp không nói ra phần chưa đủ căn cứ bằng lời thường")
    for code in ("SYNTHESIS_RULES_EMPTY", "FACT_ONLY", "SOURCE_PENDING"):
        check(code not in synth_text,
              f"4C §6.F: mã nội bộ {code!r} lọt vào văn bản người đọc")

    # --- §7–§9: every decade has a read model, and the layers do not leak ------------------------

    registry_decades = (built.period_refs or {}).get(prd.SYSTEM_TUVI_DECADE) or []
    check(len(decades) == len(registry_decades),
          f"4C §22: dựng {len(decades)} đại vận nhưng registry khai {len(registry_decades)} — "
          f"không được chỉ dựng đại vận hiện hành")
    check(sum(1 for d in decades if d.is_current) <= 1,
          "4C §22: nhiều hơn một đại vận được đánh dấu hiện hành")
    claims_by_layer: dict[str, set[str]] = {}
    for decade in decades:
        rc = decade.reading_context
        signature = rc.binding.signature
        check(signature == f"{rl.LAYER_DECADE}#{decade.period.index}",
              f"4C §9: chữ ký lớp {signature} không khớp chỉ số đại vận")
        check(rc.period_ref.system == prd.SYSTEM_TUVI_DECADE,
              "4C §6: DecadeReadingContext không mang PeriodRef Tử Vi")
        check(rc.decade_menh_palace_ref != "",
              f"4C §8.1: {signature} không xác định được cung Mệnh đại vận")
        check(rc.natal_palace_under_decade_menh != "",
              f"4C §8.2: {signature} không xác định được cung nguyên cục bị Mệnh đại vận chồng lên")
        check(set(rc.steps) == set(pctx.DECADE_STEPS),
              f"4C §8: {signature} không ghi đủ 11 bước đọc")
        for step, state in rc.steps.items():
            check(state in pctx.STEP_STATES, f"4C §8: bước {step} có trạng thái lạ {state!r}")
            check(state != pctx.STEP_NOT_CHECKED,
                  f"4C §8: {signature} bỏ qua bước {step} — không được bỏ bước vì văn ngắn hơn")
        claims_by_layer[signature] = set(decade.subsection.technical_claim_ids)
        for claim_id in decade.subsection.technical_claim_ids:
            claim = catalogue.get(claim_id)
            check(claim is not None, f"4C §24: {signature} dẫn claim {claim_id} không có trong tập")
            check(claim.layer_signature.get("signature") == signature,
                  f"4C §9: claim {claim_id} của {signature} mang chữ ký lớp "
                  f"{claim.layer_signature.get('signature')!r}")
            check(bool(claim.fact_ids),
                  f"4C §24: claim {claim_id} của {signature} không dẫn dữ kiện nào")
            for fact_id in claim.fact_ids:
                fact = fact_index.get(fact_id) or {}
                check(str(fact.get("layer")) == signature,
                      f"4C §9: claim của {signature} dẫn dữ kiện lớp {fact.get('layer')!r}")
        for fact_id in rc.transformation_fact_refs:
            fact = fact_index.get(fact_id) or {}
            check(str(fact.get("layer")) == signature,
                  f"4C §9: {signature} nhận tứ hóa của lớp {fact.get('layer')!r} — rò rỉ đại vận kề")
    # §32 — no claim may appear under two decades. This is the adjacent-decade leak, checked on the
    # finished product rather than on the selector, because that is where it would be visible.
    layer_ids = list(claims_by_layer)
    for i, left in enumerate(layer_ids):
        for right in layer_ids[i + 1:]:
            shared_claims = claims_by_layer[left] & claims_by_layer[right]
            check(not shared_claims,
                  f"4C §9/§32: {left} và {right} dùng chung claim {sorted(shared_claims)[:2]}")

    # --- §10: a natal star is never a decade resident --------------------------------------------

    for decade in decades:
        for activation in decade.reading_context.activations:
            check(activation.activation_type in pctx.ACTIVATION_TYPES,
                  "4C §18: loại kích hoạt chưa khai")
            check(activation.rule_id != "",
                  f"4C §18: kích hoạt {activation.activation_id} không có quy tắc")
            check(bool(activation.fact_ids),
                  f"4C §18: kích hoạt {activation.activation_id} không dẫn dữ kiện")
        for claim_id in decade.subsection.technical_claim_ids:
            claim = catalogue.get(claim_id)
            check(claim.kind in (pctx.KIND_DECADE_MAPPING, pctx.KIND_DECADE_TRANSFORMATION,
                                 pctx.KIND_PERIOD_ACTIVATION),
                  f"4C §10: claim đại vận mang loại {claim.kind!r} — sao nguyên cục không được ghi "
                  f"thành sao tọa thủ của đại vận")

    # --- §11, §12, §19: no mixed-layer pattern, no verdict, no event ------------------------------

    check(cmp.PERIOD_PATTERN_RULES == {},
          "4C §11: registry cách cục theo lớp không còn rỗng — mọi cách phải khai quy tắc")
    check(cmp.CROSS_LAYER_SYNTHESIS_RULES == {},
          "4C §17: tổng hợp xuyên lớp không còn bị từ chối mặc định")
    check(cmp.EVENT_PREDICTION_RULES == {},
          "4C §19: registry dự đoán sự kiện không còn rỗng")
    period_text = " ".join(
        line
        for section_id in (creg.SECTION_DECADE, creg.SECTION_ANNUAL)
        for sub in sections[section_id].subsections
        for line in (*sub.technical_lines_vi, *sub.interpretation_lines_vi,
                     *(sub.cross_check.bazi_lines_vi if sub.cross_check else ()),
                     (sub.summary.text_vi if sub.summary else ""))
    ).lower()
    for word in dec.PERIOD_VERDICT_WORDS_VI:
        check(word not in period_text,
              f"4C §12: mục giai đoạn nói {word!r} khi chưa có quy tắc luận giải")
    for word in dec.EVENT_WORDS_VI:
        check(word not in period_text,
              f"4C §19: mục giai đoạn dự đoán sự kiện {word!r} khi chưa có quy tắc")
    check("hình thành cách" not in period_text,
          "4C §11: mục giai đoạn nói đại vận/lưu niên 'hình thành cách' bằng cách trộn hai lớp")

    # --- §13, §34: the two clocks stay two --------------------------------------------------------

    for decade in decades:
        cross = decade.cross_check
        check(cross.verdict == pctx.CROSS_CHECK_NONE,
              f"4C §13: đại vận {decade.period.index} kết luận {cross.verdict} khi chưa có quy tắc")
        check(cross.rule_id == "", "4C §13: viện dẫn quy tắc liên hệ hai hệ không có thật")
        for pillar in cross.bazi_periods:
            check(pillar.system == prd.SYSTEM_BAZI_LUCK_PILLAR,
                  "4C §34: ô đối chiếu nhận period không phải trụ vận Bát Tự")
            check(pillar.age_system == prd.AGE_DECIMAL,
                  "4C §34: trụ vận Bát Tự bị ép sang hệ tuổi mụ của Tử Vi")
            check((pillar.start_year_inclusive, pillar.end_year_inclusive)
                  != (decade.period.start_year_inclusive, decade.period.end_year_inclusive),
                  f"4C §34: trụ vận Bát Tự bị ép trùng đúng mốc đại vận Tử Vi "
                  f"{decade.period.period_id}")
        if cross.overlap_years:
            check(cross.verdict == pctx.CROSS_CHECK_NONE,
                  "4C §34: chồng lấn năm bị nâng thành SUPPORTS")
    check(any(d.cross_check.bazi_periods for d in decades),
          "4C §13: không đại vận nào đối chiếu được trụ vận Bát Tự — ô đối chiếu là bắt buộc")

    # --- §14–§16, §23, §33: the annual section is one year, inside one decade ---------------------

    check(len(years) == 1,
          f"4C §23: báo cáo sản xuất chỉ dựng năm đang xem, đang dựng {len(years)} năm")
    annual_one = years[0]
    view_year = ((chart.get("viewYear") or {}).get("year"))
    check(annual_one.year == int(view_year),
          f"4C §33: mục lưu niên dựng năm {annual_one.year} thay vì năm xem {view_year}")
    arc = annual_one.reading_context
    check(arc.binding.signature == f"{rl.LAYER_ANNUAL}:{annual_one.year}",
          "4C §16: chữ ký lớp lưu niên không mang đúng năm")
    check(arc.active_decade_period_ref is not None,
          "4C §16: lưu niên không buộc được vào đại vận đang hiệu lực")
    check(arc.active_decade_period_ref.covers_year(annual_one.year),
          "4C §15.1: năm xem không nằm trong đại vận mà mục này khai")
    check(arc.annual_menh_palace_ref != "", "4C §15.2: không xác định được Lưu Mệnh")
    check(set(arc.steps) == set(pctx.ANNUAL_STEPS), "4C §15: không ghi đủ 12 bước đọc lưu niên")
    for step, state in arc.steps.items():
        check(state != pctx.STEP_NOT_CHECKED, f"4C §15: bỏ qua bước {step}")
    for claim_id in annual_one.subsection.technical_claim_ids:
        claim = catalogue.get(claim_id)
        check(claim.layer_signature.get("signature") == arc.binding.signature,
              f"4C §16: claim {claim_id} không mang chữ ký lớp của đúng năm")
        for fact_id in claim.fact_ids:
            fact = fact_index.get(fact_id) or {}
            check(str(fact.get("layer")) == arc.binding.signature,
                  f"4C §16: claim lưu niên dẫn dữ kiện lớp {fact.get('layer')!r} — rò rỉ năm kề")
    # §33 — two adjacent years must not share a single annual fact.
    other_year = an.build_year(ctx, annual_one.year + 1)
    check(other_year.reading_context.binding.signature != arc.binding.signature,
          "4C §16: hai năm liền kề dùng chung chữ ký lớp")
    overlap = set(annual_one.subsection.technical_claim_ids) & set(
        other_year.subsection.technical_claim_ids)
    check(not overlap,
          f"4C §16/§33: {annual_one.year} và {annual_one.year + 1} dùng chung claim "
          f"{sorted(overlap)[:2]}")

    # --- §17: selection across layers, never synthesis --------------------------------------------

    annual_section = sections[creg.SECTION_ANNUAL]
    for sub in annual_section.subsections:
        for claim_id in sub.technical_claim_ids:
            claim = catalogue.get(claim_id)
            check(not claim.layer_signature.get("mixed"),
                  f"4C §17: claim lưu niên {claim_id} khai trộn lớp mà không có quy tắc tổng hợp")

    # --- §37: no orphan technical assertion anywhere in the three new sections -------------------

    for section_id in (creg.SECTION_NATAL_SYNTHESIS, creg.SECTION_DECADE, creg.SECTION_ANNUAL):
        section = sections[section_id]
        for sub in section.subsections:
            approved = {catalogue.get(cid).text_vi for cid in sub.technical_claim_ids
                        if catalogue.get(cid)}
            orphans = [line for line in sub.technical_lines_vi if line not in approved]
            check(not orphans,
                  f"4C §37: {section_id}/{sub.number} có mệnh đề kỹ thuật không claim nào đỡ: "
                  f"{orphans[:2]}")
            if sub.summary is not None:
                leak = set(sub.summary.claim_ids) - set(sub.approved_claim_ids)
                check(not leak,
                      f"4C §21: {section_id}/{sub.number} tóm tắt bằng claim ngoài mục")
                for word in ("sẽ ", "chắc chắn", "nhất định"):
                    check(word not in sub.summary.text_vi.lower(),
                          f"4C §21: tóm tắt {sub.number} nâng mức chắc chắn bằng {word!r}")

    # --- §28: the flag stays off ------------------------------------------------------------------

    from fate_reader import api as fr_api  # noqa: PLC0415 — the flag lives on the blueprint module

    check(not fr_api.new_framework_authoritative()
          or bool(os.getenv(fr_api.NEW_FRAMEWORK_FLAG)),
          "4C §28: cờ FATE_READER_NEW_FRAMEWORK phải mặc định TẮT sau Phase 4C")

    # --- §43: determinism, on a second chart ------------------------------------------------------

    again = cmp.build_report(chart)
    for section_id in (creg.SECTION_NATAL_SYNTHESIS, creg.SECTION_DECADE, creg.SECTION_ANNUAL):
        first = [s for s in report["sections"] if s["sectionId"] == section_id]
        second = [s for s in again["sections"] if s["sectionId"] == section_id]
        check(json.dumps(first, ensure_ascii=False, sort_keys=True)
              == json.dumps(second, ensure_ascii=False, sort_keys=True),
              f"4C §43: {section_id} không tất định")

    # --- §38: the fourteen mutations ---------------------------------------------------------------

    def _mutation(label: str, fn) -> None:
        try:
            fn()
        except (pctx.PeriodContextError, dec.DecadeError, an.AnnualError, nsyn.SynthesisError,
                cmp.CompositionError, creg.CompositionError, rl.RelevanceError, prd.PeriodError):
            return
        check(False, f"4C mutation {label}: không bị bắt")

    first_decade = decades[0]
    binding = first_decade.reading_context.binding

    _mutation("M1 — id claim quay lại phụ thuộc người nhận đầu tiên", lambda: cmp.adopt(
        catalogue,
        claims.ApprovedClaim(
            claim_id="", kind=pctx.KIND_DECADE_MAPPING, text_vi="một nội dung khác hẳn",
            fact_ids=tuple(catalogue.get(first_decade.subsection.technical_claim_ids[0]).fact_ids),
            rule_id=pctx.RULE_PERIOD_FACT, rule_version=pctx.RULE_PERIOD_VERSION,
            layer_signature=binding.layer_signature()),
        adopter="X/1/A_TECHNICAL"))
    _mutation("M2 — dữ kiện đại vận kề lọt vào claim", lambda: pctx.period_claim(
        catalogue, kind=pctx.KIND_DECADE_MAPPING, text_vi="x", fact_ids=(),
        binding=binding, adopter="X/1/A_TECHNICAL"))
    _mutation("M3 — lớp lưu niên sai dạng", lambda: pctx.LayerBinding(
        layer_type=rl.LAYER_ANNUAL, signature="2027"))
    _mutation("M4 — lớp đại vận mang chữ ký lưu niên", lambda: pctx.LayerBinding(
        layer_type=rl.LAYER_DECADE, signature=f"{rl.LAYER_ANNUAL}:2026"))
    _mutation("M5 — kích hoạt không có quy tắc", lambda: pctx.LayerActivation(
        source_layer=rl.LAYER_DECADE, source_ref="DECADE#1", target_natal_palace_ref="MENH",
        activation_type=pctx.ACTIVATION_STRUCTURAL_OVERLAY, rule_id=""))
    _mutation("M6 — kích hoạt không nói rõ cung nào", lambda: pctx.LayerActivation(
        source_layer=rl.LAYER_DECADE, source_ref="DECADE#1", target_natal_palace_ref="",
        activation_type=pctx.ACTIVATION_STRUCTURAL_OVERLAY))
    _mutation("M7 — trụ vận Bát Tự bị ép sang hệ tuổi Tử Vi", lambda: prd.PeriodRef(
        system=prd.SYSTEM_BAZI_LUCK_PILLAR, age_system=prd.AGE_TUOI_MU, birth_year=1987,
        start_age=3.4, end_age=13.4))
    _mutation("M8 — chồng lấn được nâng thành SUPPORTS", lambda: pctx.BaziPeriodCrossCheck(
        tuvi_period=first_decade.period, bazi_periods=(),
        verdict=rl.CROSS_CHECK_SUPPORTS, rule_id=""))
    _mutation("M9 — ô đối chiếu Bát Tự nhận đại vận Tử Vi", lambda: pctx.BaziPeriodCrossCheck(
        tuvi_period=first_decade.period, bazi_periods=(first_decade.period,)))
    _mutation("M10 — tổng hợp sinh claim mới mà không có quy tắc",
              lambda: nsyn.NatalSynthesisContext(
                  semantic_snapshot_id="s", provenance_hash="p",
                  output_claim_ids=("sc_aaaaaaaaaaaa",), synthesis_rule_ids=()))
    _mutation("M11 — mục giai đoạn dùng claim id cũ", lambda: cmp.ReportSection(
        section_id=creg.SECTION_DECADE, title_vi="x",
        semantic_snapshot_id=built.semantic_snapshot_id, provenance_hash="p", relevance_set_id="r",
        technical_claim_ids=("c_5e46f3ed20ee",), completeness=rl.COMPLETE,
        source_status=cmp.SOURCE_LOCKED))
    _mutation("M12 — composition thiếu mục bắt buộc",
              lambda: definition.assert_client_selection(["INPUT_AND_STRUCTURE"]))
    _mutation("M13 — mệnh đề đại vận không có claim", lambda: dec._assert_period_language(  # noqa: SLF001
        "test", ("Đại vận này phát tài lớn.",)))
    _mutation("M14 — lưu niên dự đoán sự kiện", lambda: an._assert_annual_language(  # noqa: SLF001
        "test", ("Năm nay sẽ kết hôn.",)))
    # …and the synthesis amplification guard, which is the sentence §5 names outright.
    _mutation("M15 — 'lặp lại nên mạnh hơn'", lambda: nsyn._assert_no_amplification(  # noqa: SLF001
        ("Dữ kiện này lặp lại ở ba mục nên càng mạnh.",)))

    print(
        f"  phase4c — composition {creg.COMPOSITION_VERSION_ID} hash {creg.registry_hash()}, "
        f"{len(decades)} đại vận + {len(years)} năm lưu niên đã migrate, "
        f"{sum(len(d.subsection.technical_claim_ids) for d in decades)} claim đại vận, "
        f"{adoption['sharedClaimCount']}/{adoption['claimCount']} claim được nhiều mục cùng nhận "
        f"(nhiều nhất {adoption['maxSectionsPerClaim']} mục), "
        f"{len(sections[creg.SECTION_DECADE].blocked_assertions)} mệnh đề đại vận đã từ chối, "
        f"{len(cmp.SYNTHESIS_RULES)} quy tắc tổng hợp và "
        f"{len(cmp.EVENT_PREDICTION_RULES)} quy tắc dự đoán sự kiện."
    )


def main() -> int:
    check_llm_failover()
    check_brightness_table()
    check_named_rule_cases()
    check_no_scalars()
    check_ruleset_declaration()
    check_branch_relation_layer()
    check_branch_relation_sources()
    check_claim_layer()
    check_rejected_claims()
    check_frozen_oracles()
    check_release_gate_policy()
    check_source_locking_s1()
    check_snapshot_consumers()
    check_claim_pipeline_closed()
    check_pdf_never_truncates()
    check_phase1_foundation()
    check_phase2_palace_context()
    check_phase3a_pattern_engine()
    check_phase3a5_pattern_cutover()
    check_phase3b1_qualification()
    check_s2_pattern_definition_sources()
    check_s25_pattern_ontology()
    check_s26_pattern_semantic_correction()
    check_s27_pattern_data_model()
    check_phase3c_unified_snapshot()
    check_phase3d_relevance()
    check_phase4a_composition()
    check_phase4b_topics()
    check_phase4c_periods()
    check_branch_relation_formations()
    check_branch_relation_consumer_contract()
    check_branch_identity()
    check_relation_registry_contract()
    check_group_completion()
    check_release_gate()
    check_relation_corpus()
    for dd, mm, yy, hour, gender, view in CASES:
        chart = tuvi.build_chart(dd, mm, yy, hour, gender, view).to_dict()
        label = f"{dd}/{mm}/{yy} {hour}h {gender} xem {view}"
        check_palace_ring(chart, label)
        check_relations(chart, label)
        check_periods(chart, label)
        check_luu_nien(chart, label)
        check_dau_quan(chart, label)
        check_brightness_disclosure(chart, label)
        check_bazi_luck(chart, label)
        check_layer_separation(chart, label)
        check_branch_relation_timeline(chart, label)
        check_branch_relation_formation_sweep(chart, label)

    # The chart that raised the bug, pinned: its Bát Tự run is Bính Ngọ onwards from the month pillar
    # Ất Tỵ, and its 43-52 Tử Vi decade sits on Kỷ Dậu / Canh Tuất — not on the Giáp / Ất palace stems
    # the reading was quoting.
    zyzy = tuvi.build_chart(6, 5, 1987, 10, "nữ", 2026).to_dict()
    expected_run = [
        "Bính Ngọ", "Đinh Mùi", "Mậu Thân", "Kỷ Dậu",
        "Canh Tuất", "Tân Hợi", "Nhâm Tý", "Quý Sửu",
    ]
    actual_run = [p["name"] for p in (zyzy["baziLuck"]["pillars"] or [])][:8]
    check(
        actual_run == expected_run,
        f"6/5/1987 nữ: chuỗi đại vận Bát Tự phải là {expected_run}, đang là {actual_run}",
    )
    start_age = float(zyzy["baziLuck"]["startAge"])
    check(
        9.5 <= start_age <= 11.5,
        f"6/5/1987 nữ: khởi vận Bát Tự phải quanh 10 tuổi rưỡi (tiết Mang Chủng), đang là {start_age}",
    )
    overlap = [p["name"] for p in bazi.pillars_overlapping(zyzy["baziLuck"], 43, 52)]
    check(
        overlap == ["Kỷ Dậu", "Canh Tuất"],
        f"6/5/1987 nữ: quãng 43-52 tuổi phải rơi vào Kỷ Dậu rồi Canh Tuất, đang là {overlap}",
    )

    # The ruleset refactor's own fixtures, on that same chart — it is the profile the refactor was
    # filed against, and it carries all five golden cases (Cơ–Cự Mão with Khoa/Kỵ/Triệt in Điền
    # Trạch, Thiên Đồng Hợi with Quyền and Tuần in Huynh Đệ, a cross-layer star, and the 23-32 đại
    # vận whose Tử Vi Hóa Quyền is Phúc Đức vận over natal Quan Lộc).
    check_golden_fixtures(zyzy)
    check_removed_rules(zyzy)
    check_layer_palace_fields(zyzy)
    check_provenance_and_labels(zyzy)
    check_reader_copy()
    check_lock_scope(zyzy)
    check_fact_tokens(zyzy)
    check_ten_god_canonical(zyzy)
    check_shipped_copy(zyzy)
    check_giap_layers(zyzy)
    check_strength_traceability(zyzy)
    check_annual_provenance(zyzy)
    check_render_structure(zyzy)
    check_canonical_facts(zyzy)
    check_branch_relation_timeline(zyzy, "6/5/1987 10h nữ xem 2026")
    check_branch_relation_facts(zyzy)
    check_branch_relation_formation_sweep(zyzy, "6/5/1987 10h nữ xem 2026")
    check_rule_layer(zyzy)
    # The 2026 audit of this same profile — A1..A10, then the ten mutations that must break them.
    check_pillar_relations(zyzy)
    check_relation_layers(zyzy)
    check_period_refs(zyzy)
    check_basis_split(zyzy)
    check_snapshot(zyzy)
    check_zyzy_prose(zyzy)
    check_zyzy_mutations(zyzy)

    if failures:
        print(f"{len(failures)} lỗi:")
        for message in failures:
            print("  -", message)
        return 1
    print(
        f"OK — {len(CASES)} lá số, mọi bất biến cung hạn / xung / tam hợp / tứ hóa đều đúng; "
        f"bảng độ sáng {tuvi.BRIGHTNESS_TABLE_ID} đủ 14×12 ô và không lẫn phái khác; "
        "đại vận Bát Tự liên tục trong vòng 60, khởi vận theo tiết khí, và lớp Bát Tự chặn được "
        f"ziwei_palace_stem; ruleset {synthesis.RULESET_ID} khai đủ 6 module nguồn, "
        f"{len(synthesis.RULES)} quy tắc có tên đều khai đủ hợp đồng (output_type, kết luận được "
        f"phép, ngoại lệ, trạng thái tổ hợp) và quy tắc tổ hợp cung đi qua đủ 6 ca kiểm thử, "
        f"{len(synthesis.REMOVED_RULES)} "
        "quy tắc đã gỡ vẫn bị validator chặn, 5 golden fixture đều đúng, lớp provenance "
        "(cycle id, palace map, nhãn cung, 7 mutation test) đã được kiểm, bản đọc của người dùng "
        "sạch mã nội bộ và chốt một ngôi xưng hô, khóa đọc chỉ nói ở mục của chính nó, và mọi dữ "
        "kiện (nhãn thập thần, cặp chi–khung, câu ghép hai lớp) đều đi qua token của engine — sai "
        "một nhãn thì bị bắt, sửa được thì sửa, và cùng một dữ kiện không được ghi hai kiểu trong "
        f"một bản đọc; bảng thập thần {ten_gods.RULESET_VERSION} ({ten_gods.RULESET_STATUS}) khớp "
        "100/100 tổ hợp với suy dẫn độc lập, cùng một cặp cho cùng một nhãn ở tứ trụ / tàng can / "
        "đại vận Bát Tự / lưu niên, không có đường fallback, và sai một ô là fail; toàn bộ copy "
        "do engine ship (mọi chuỗi i18n của fate_reader.js, cả tiếng Việt lẫn tiếng Anh) đều qua "
        "§3 — không có quy tắc có tên thì không câu nào, kể cả nhãn UI, được kết luận Khoa giải Kỵ; "
        "và thế giáp là hình học theo CHI — dữ kiện không mang tên cung, tên cung do palace-layer "
        "resolver trả về theo từng lớp, nên 'Kình Đà giáp bản mệnh' bị từ chối trên lá số mà "
        "Kình–Đà giáp chi Ngọ còn Mệnh nguyên cục ở Tý; "
        f"và bộ quy tắc mạnh yếu {strength.RULESET_VERSION} ({strength.RULESET_STATUS}) khớp 25/25 "
        "ô bảng mùa với suy dẫn độc lập, mọi phán định đều kèm strength_rule_id, ba cửa và dẫn "
        "chứng, số đếm tách hẳn khỏi mạnh yếu, và không lấy được chữ vượng/nhược nếu không có "
        "phán định; mọi kết luận về một NĂM đều mang provenance "
        f"({provenance.RULESET_ID}, {provenance.RULESET_STATUS}) — chỉ năm đã an đủ lưu niên mới "
        "được đọc như kết luận lưu niên đầy đủ, các năm còn lại là can chi năm + bàn đại vận, "
        "không được nâng cấp và không được xếp hạng với nhau; "
        "render gate chặn khối gãy — kết luận không tiền đề, liên từ đối lập không "
        "vế trước, tiêu đề không nội dung, quy chiếu không tiền ngữ đều BUILD_FAIL, văn hợp lệ "
        "không bị đụng tới, và _clean_output không trả về khối gãy nào; "
        f"và lớp dữ kiện chuẩn ({len(canon.FAMILIES)} họ) khóa sẵn vị trí sao, thế giáp, "
        "quan hệ địa chi và tên cung theo từng lớp — hình học không dựng được nếu mang tên cung, và "
        "mọi kết luận ghép từ hai dữ kiện trở lên đều phải có giấy phép tổng hợp, tổ hợp gây tranh "
        "cãi thì chốt một trạng thái duy nhất; "
        f"và quan hệ địa chi chỉ được tính ở một nơi — {len(relations.GROUPS)} nhóm chuẩn phủ đủ "
        "lục hợp / lục xung / tam hợp / lục hại / tương hình (tam hình, vô lễ, tự hình) / tương phá, "
        "mỗi nhóm mang participants 1–3 chi, thứ tự ưu tiên được khai rõ (Tỵ–Thân = LIU_HE, "
        "Mão–Tuất = LIU_HE, Tý–Mão = TUONG_HINH, Mão–Ngọ = TUONG_PHA), lint mã nguồn chặn mọi phép "
        "tính quan hệ nằm ngoài fate_reader.relations, và toàn bộ trường quan hệ mà engine công bố "
        "trên 9 lá số (nguyên cục, đại vận, lưu niên, tứ hóa) đều được suy lại từ lớp chuẩn; "
        "và quan hệ chồng lấn đến tay consumer nguyên vẹn — Tỵ–Thân trả đủ LIU_HE + TUONG_HINH + "
        "TUONG_PHA, lint cấm mọi consumer tính toán từ mã đại diện, ba mức MEMBERSHIP / PARTIAL / "
        "COMPLETE được phân biệt (Hợi–Mão = TAM_HOP_PARTIAL, Hợi–Mão–Mùi = TAM_HOP_COMPLETE, "
        "Dần–Tỵ–Thân = TAM_HINH_COMPLETE), tương hình khai đủ hướng quan hệ, và tự hình chỉ thành "
        "khi một chi có ít nhất hai occurrence độc lập (một Thìn thì không, hai Thìn ở hai trụ thì "
        "có); "
        "và đợt audit zyzy (A1–A10) đã khóa các mối nối: 12 internal id địa chi đôi một khác nhau "
        "nên Tỵ không còn bị đọc thành Tý, tứ trụ Bát Tự là anchor chuẩn nên 'không có quan hệ' là "
        "một câu kiểm chứng được, đủ bộ tính trên thành viên PHÂN BIỆT (Hợi + Mão + Mão là PARTIAL "
        "thiếu Mùi), mọi dữ kiện quan hệ mang layer signature nên [NATAL, ANNUAL, NATAL] bị đánh "
        f"dấu trộn lớp và bị chặn bởi mixed_layer_synthesis = {synthesis.MIXED_LAYER_SYNTHESIS}, "
        "thế giáp lưu niên không được mượn chi bị cặp nguyên cục giáp, nhãn 'Hóa + tên sao' chỉ do "
        "renderer sinh từ chính dữ kiện, mọi mốc năm đọc từ một PeriodRef duy nhất (23–32 tuổi = "
        f"2009–2018, đúng {periods.TUVI_DECADE_LENGTH} tuổi / {periods.TUVI_DECADE_LENGTH} năm), "
        f"appendix tách hẳn định nghĩa quy tắc (đủ {relations.GROUP_COUNTS[relations.REL_LIU_HE]} "
        "cặp lục hợp, có Thìn–Dậu) khỏi phần đã khớp, báo cáo là một snapshot content-addressed có "
        "registry hash trong cache key, trạng thái phát hành hiện là "
        f"{synthesis.report_status()['status']} — và 10 mutation của §C4 đều bị bắt; "
        "và Phase 2 dựng đúng 12 PalaceReadingContext cho mỗi lá số — bản cung / tam hợp / xung "
        "chiếu / giáp cung / tứ hóa / Tuần–Triệt / vô chính diệu đều được kiểm và khai rõ trạng "
        "thái, tam hợp cung là hình học riêng (không mượn PARTIAL/COMPLETE của quan hệ chi Bát "
        "Tự), tứ hóa chỉ vào context khi đúng cả lớp lẫn vận, sao mượn không bao giờ thành sao tọa "
        "thủ, cách cục vẫn là NOT_EVALUATED (khác hẳn ABSENT) khi chỉ chạy Phase 2, "
        "context chỉ tham chiếu fact id của snapshot hiện hành và 10 mutation M1–M10 đều bị bắt; "
        "và Phase 3A quét cách cục một lần ở cấp lá số — "
        f"{len(patterns.REGISTRY_MANIFEST.supported_pattern_ids)} cách được hỗ trợ "
        f"(registry {patterns.REGISTRY_ID}@{patterns.REGISTRY_VERSION}, hash "
        f"{patterns.REGISTRY_MANIFEST.hash}), "
        f"{len(patterns.REGISTRY_MANIFEST.source_pending_pattern_ids)} cách còn treo nguồn được "
        "công bố chứ không bị đoán từ tên, một cách nhiều cung vẫn chỉ có một PatternMatch mà các "
        "cung cùng trỏ về, hình học là hình học CUNG được suy ra chứ không phải 'sao xuất hiện đâu "
        "đó trên bàn', sao mượn không hoàn thành cách nào, không cách nào hoàn thành bằng dữ kiện "
        "lớp lưu, giáp cách và vô chính diệu đọc thẳng dữ kiện chuẩn của Phase 2 chứ không có "
        "resolver thứ hai, độ sáng / Tuần–Triệt / tứ hóa bị chặn khỏi mọi phán định tồn tại "
        "(định phẩm là Phase 3B), ABSENT luôn đi kèm phạm vi registry, không cung nguyên cục nào "
        "còn NOT_EVALUATED, và 12 mutation M1–M12 đều bị bắt; "
        "và Phase 3A.5 đã dời nguồn sự thật về cách cục — mọi mệnh đề cách cục trong sản phẩm đều "
        "truy về đúng một PatternClaim và đúng một PatternMatch, brief không còn nhận tên cách từ "
        "detector cũ (_CACH_CUC, _CHINH_TINH_FAMILIES, cachCucSatTinh vẫn tính được nhưng chỉ để "
        "đối chiếu hồi quy), COMPLETE được gọi tên mà không được khen chê, PARTIAL chỉ được nói là "
        "một phần cấu trúc, ABSENT không vào bản luận, cách chưa khóa nguồn không được khẳng định "
        "lẫn phủ nhận, câu nào gọi tên cách thì không được mang chữ định phẩm, cổng xuất bản gỡ "
        "mọi mệnh đề cách cục không có claim, và 10 mutation M1–M10 đều bị bắt; "
        "và Phase 3B.1 đã dựng ổ cắm định phẩm mà không cắm học thuyết nào vào — mỗi độ sáng, tứ "
        "hóa, Tuần–Triệt, thế giáp, sao mượn và sao đồng cung quanh một cách đều được ghi thành "
        "ObservedPatternIngredient truy về canonical fact có thật, mọi nguyên liệu không có quy tắc "
        "nào nói tới đều được ghi rõ là chưa giải quyết (không rơi mất, không hóa thành "
        "NO_DOCUMENTED_EFFECT), registry quy tắc định phẩm rỗng nên số quy tắc chạy được và số "
        "QualificationEffect đều bằng 0, cách có nguyên liệu thì SOURCE_PENDING và cách ABSENT thì "
        "NOT_APPLICABLE — không có QUALIFIED/WEAKENED/MIXED, một quy tắc đã khóa nguồn vẫn sinh "
        "được tác động (nên 'không tác động nào' là câu nói về nguồn chứ không phải về đường ống), "
        "định phẩm không đổi được completeness, không có thang điểm cát/sát, không có nguyên liệu "
        "khác lớp, cổng xuất bản ghi nhận UNLICENSED_PATTERN_QUALIFICATION thay vì chỉ lặng lẽ xóa "
        "câu, và 14 mutation M1–M14 đều bị bắt; "
        "và Source Locking S2 đã tách nguồn ĐỊNH NGHĨA CÁCH CỤC khỏi nguồn AN SAO — "
        f"{pattern_sources.scope_violation_count()} định nghĩa đang trích một nguồn an sao để "
        "chứng minh một mệnh đề về cách cục, đó là lỗi phạm trù và assert_scope chặn nó bằng "
        "ScopeViolation; mỗi mục registry có đúng một bản ghi audit "
        f"({len(pattern_sources.AUDITS)}/{len(patterns.DEFINITION_LIST)}), trạng thái được SUY RA "
        "từ bằng chứng chứ không có ô nào để ghi VERIFIED vào, VERIFIED đòi đủ ấn bản + trang/mục "
        "+ mệnh đề + trường phái + hình học nên nguồn chỉ xác nhận bộ sao mãi mãi là "
        "PARTIALLY_VERIFIED, xung đột nguồn không giải được bằng thiên vị, nguồn không rõ xuất xứ "
        "chỉ dùng để định vị bản gốc — và toàn bộ đợt audit không làm xê dịch một PatternMatch nào "
        f"(hash registry {patterns.REGISTRY_MANIFEST.hash} và digest định nghĩa đều khớp bản đóng "
        "băng trước S2); "
        "và Source Locking S2.5 đã hỏi câu khác hẳn — không phải 'khóa nguồn cho 13 cách đang có' "
        "mà 'những khái niệm này thật ra là cái gì' — nên một loại PatternDefinition duy nhất được "
        f"tách thành {len(pattern_ontology.ONTOLOGY_TYPES)} loại có hợp đồng riêng: Sát Phá Tham và "
        "Tử Phủ Vũ Tướng hạ xuống STAR_FAMILY (ba sao Sát Phá Tham VĨNH VIỄN hội tam hợp nên phát "
        "hiện chúng đúng trên mọi lá số và không mang tin), hai cặp đồng cung hạ xuống "
        "DESCRIPTIVE_CONFIGURATION, sáu giáp cách tách thành bản neo MỆNH có tên cộng hình học mô "
        "tả, vô chính diệu tách thành trạng thái cung và MENH_VO_CHINH_DIEU với id MỚI, hai tên "
        "gộp thành PATTERN_FAMILY không bao giờ dò được như một cách, Lộc–Quyền–Khoa thành "
        f"TRANSFORMATION_PATTERN phải khai bảng tứ hóa đang chạy — {len(pattern_ontology.CONCEPT_DECISIONS)}"
        f"/{len(patterns.DEFINITION_LIST)} concept có đúng một quyết định và một migration, "
        f"{len(pattern_ontology.PRODUCT_DECISIONS)} câu hỏi sản phẩm đều kèm khuyến nghị có lý do, "
        "không định nghĩa nào là hợp của hai trường phái, shadow evaluator chỉ đọc và không module "
        "sản phẩm nào import được nó, và registry V1 vẫn nguyên si vì S2.5 là phase quyết định chứ "
        "không phải phase sửa; và Source Locking S2.6 đã đem ontology đó vào sản xuất — "
        "FR_PATTERN_REGISTRY@2.0 với 26 concept (18 chạy, 4 khai mà chưa dựng, 4 họ cách), V1 "
        "còn nguyên để đối chiếu và 17/17 id cũ không còn đường tới bản luận; Tử Phủ Vũ Tướng "
        "và Sát Phá Tham thành StarFamilyMatch (mô tả được, không được gọi là cách), hai cặp "
        "đồng cung và sáu thế giáp bất kỳ cung thành DescriptiveConfiguration, năm giáp cách có "
        "tên chỉ khớp khi chính cung MỆNH bị giáp, Cơ Nguyệt Đồng Lương đòi Mệnh tại Dần/Thân "
        "trên tam phương tứ chính của chính nó, vô chính diệu tách thành trạng thái cung và "
        "MENH_VO_CHINH_DIEU, Kình–Đà giáp Hóa Kỵ và Mã đầu đới kiếm được KHAI kèm blocker thay "
        "vì đoán, chính sách tứ hóa chặn mọi định nghĩa lệch bảng đang chạy ngay lúc dựng, mỗi "
        "loại ontology có claim và khuôn chữ riêng, cổng xuất bản bắt được cả 'gọi bộ sao là "
        "cách' lẫn tên concept V1 đã nghỉ, mọi khác biệt V1→V2 trên corpus đều truy về một "
        "quyết định đã duyệt (unexpected_changes = []), và 12 mutation M1–M12 đều bị bắt; "
        "và lớp gọi mô hình có đường dự phòng: main luna hỏng (socket chết, 401/403/404, 429/5xx) "
        "thì tự chuyển sang bản backup ở subscription khác và người đọc vẫn có bài luận, main khỏe "
        "thì không bao giờ đụng tới backup, lỗi yêu cầu sai (400/413/422) thì không chuyển vì "
        "backup cũng từ chối y hệt, sau một lần hỏng main vào cooldown để không phải chờ hết "
        "timeout trên mọi lượt sau — nhưng cooldown chỉ là ưu tiên chứ không loại main ra, và "
        "hỏng cả hai thì lỗi báo về là lỗi của main; "
        "và Phase 4B đã đem MƯỜI chủ đề nguyên cục lên đường ống claim-first mà không xê dịch một "
        "dữ kiện tử vi nào — semantic_snapshot_id và provenance_hash đứng yên, chỉ report_build_id "
        "đổi vì registry chủ đề tham gia vào nó; cấu trúc chủ đề do server sở hữu (client không bỏ, "
        "không nhân đôi, không đảo, không tiêm được chủ đề nào) trong khi phụ thuộc cung vẫn đọc "
        "thẳng từ registry Phase 3D chứ không có registry thứ hai, mọi cung đi qua đúng một "
        "PalaceReadingContext và đủ chín facet được chứng minh đã kiểm, mọi dòng kỹ thuật đều có "
        "claim đã duyệt đỡ (0 mệnh đề mồ côi trên bốn lá số) và được xếp theo bậc PRIMARY → DIRECT "
        "→ STRUCTURAL_SUPPORT của Phase 3D chứ không do mô hình chọn, không một lượt gọi mô hình "
        "nào trong toàn bộ mục nên bản dựng tất định là đường duy nhất, ô đối chiếu Bát Tự là bắt "
        "buộc nhưng 8/10 chủ đề giữ miền trống ĐÚNG như registry cố ý khai (sức khỏe và tình cảm "
        "nằm trong số đó) và không verdict nào lên được SUPPORTS khi chưa có quy tắc liên hệ, mục "
        "sức khỏe không gọi tên bệnh / tuổi thọ / tử vong ở mọi lớp khẳng định mà vẫn phải nói rõ "
        "đây không phải chẩn đoán y khoa, tóm tắt không thêm sao / cung / hóa / cách / dự đoán nào "
        "ngoài SummaryAllowedClaimSet, TopicConclusion từ chối mọi nội dung không dẫn claim; "
        "và Phase 4C đã đóng nốt composition — tám mục, không còn slot FUTURE nào, "
        "semantic_snapshot_id và provenance_hash vẫn đứng yên trong khi report_build_id đổi. Lỗi "
        "nhận claim của 4B được sửa tận gốc: section_role rời khỏi id claim nên một mệnh đề dùng ở "
        "bốn mục vẫn là MỘT claim, adoption thành quan hệ nhiều-nhiều tra được cả hai chiều, và "
        "đường dự phòng âm thầm tóm tắt bừa của Section 3 bị gỡ vì tra cứu bên dưới không còn đoán "
        "nữa. Tổng hợp nguyên cục chỉ biên tập chứ không kết luận khi SYNTHESIS_RULES còn rỗng — "
        "'lặp lại ở nhiều mục' không được viết thành 'nên mạnh hơn'. Mọi đại vận đều đi qua một "
        "DecadeReadingContext với đủ 11 bước đọc được ghi trạng thái (bỏ bước là fail, không phải "
        "là văn ngắn hơn), lớp nhận diện bằng định danh có kiểu DECADE#n + PeriodRef + "
        "sourceCycleId nên DECADE#2 và DECADE#4 không dùng chung một claim nào, sao nguyên cục "
        "dưới cung đại vận được ghi thành kích hoạt có quy tắc chứ không thành sao tọa thủ của đại "
        "vận, và không cách cục nào được hoàn thành bằng cách trộn hai lớp; lưu niên chỉ dựng đúng "
        "năm xem, buộc vào đúng đại vận đang hiệu lực, và năm kề không chia được một dữ kiện nào; "
        "đối chiếu Bát Tự là bắt buộc cho mọi đại vận nhưng hai hệ giữ nguyên mốc của mình — trụ "
        "vận không bị ép về biên đại vận Tử Vi và chồng lấn năm không được nâng thành SUPPORTS; "
        "không mục giai đoạn nào nói tốt/xấu hay dự đoán cưới hỏi, mất việc, bệnh tật; và 15 "
        "mutation M1–M15 đều bị bắt — trong khi cờ FATE_READER_NEW_FRAMEWORK vẫn TẮT mặc định, "
        "bản NEW_FRAMEWORK chỉ dựng song song để soát."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
