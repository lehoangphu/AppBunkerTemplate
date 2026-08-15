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
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fate_reader import tuvi  # noqa: E402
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


def main() -> int:
    for dd, mm, yy, hour, gender, view in CASES:
        chart = tuvi.build_chart(dd, mm, yy, hour, gender, view).to_dict()
        label = f"{dd}/{mm}/{yy} {hour}h {gender} xem {view}"
        check_palace_ring(chart, label)
        check_relations(chart, label)
        check_periods(chart, label)
        check_luu_nien(chart, label)
        check_dau_quan(chart, label)

    if failures:
        print(f"{len(failures)} lỗi:")
        for message in failures:
            print("  -", message)
        return 1
    print(f"OK — {len(CASES)} lá số, mọi bất biến cung hạn / xung / tam hợp / tứ hóa đều đúng.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
