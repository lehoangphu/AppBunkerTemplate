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
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fate_reader import bazi, layers, tuvi  # noqa: E402
from fate_reader.llm import _period_years, _twin_note  # noqa: E402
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


def main() -> int:
    check_brightness_table()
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

    if failures:
        print(f"{len(failures)} lỗi:")
        for message in failures:
            print("  -", message)
        return 1
    print(
        f"OK — {len(CASES)} lá số, mọi bất biến cung hạn / xung / tam hợp / tứ hóa đều đúng; "
        f"bảng độ sáng {tuvi.BRIGHTNESS_TABLE_ID} đủ 14×12 ô và không lẫn phái khác; "
        "đại vận Bát Tự liên tục trong vòng 60, khởi vận theo tiết khí, và lớp Bát Tự chặn được "
        "ziwei_palace_stem."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
