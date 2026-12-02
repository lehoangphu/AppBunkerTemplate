"""Dependency report for the Fate Reader ruleset refactor — what changed, and what is still open.

Dev-only, like ``check_fate_reader.py``. §14 of the refactor asks that dependent content be
regenerated from the new rules rather than edited sentence by sentence, and that the change come
with a report naming: the rules that were removed and why, what replaced them, every synthesis
record the new ruleset produces for a chart (with its rule id, facts, authority level and narrative
span id), and every combination still answering ``NO_SYNTHESIS_RULE``.

    cd webapp
    python tools\\fate_reader_dependency_report.py 6 5 1987 10 nữ 2026 --period 3
    python tools\\fate_reader_dependency_report.py 6 5 1987 10 nữ 2026 --json

The default birth data is the profile the refactor was filed against. ``--json`` prints the machine
readable report (the same object ``POST /fate_reader/api/synthesis`` with ``report: true`` returns),
which is what a regeneration pass should consume; without it you get the human summary.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fate_reader import synthesis, tuvi  # noqa: E402


def _print_trace(report: dict) -> None:
    """§1 — the provenance trace, printed before anything is changed."""
    print("\nPROVENANCE TRACE (mỗi dòng là một narrative span có tứ hóa và tên cung):")
    header = (
        f"{'source_layer':<8} {'source_cycle_id':<26} {'src_stem':<8} {'palace_stem':<11} "
        f"{'hóa':<10} {'sao':<12} {'chi':<6} {'natal':<11} {'decade':<11} {'annual':<11} "
        f"{'focus':<7} token"
    )
    print(header)
    print("-" * len(header))
    for row in report.get("provenanceTrace") or []:
        print(
            f"{row['sourceLayer']:<8} {row['sourceCycleId']:<26} {row['sourceStem']:<8} "
            f"{row['palaceStemAtBranch']:<11} {row['transformation']:<10} {row['targetStar']:<12} "
            f"{row['targetBranch']:<6} {row['natalPalace']:<11} {row['decadePalace']:<11} "
            f"{row['annualPalace']:<11} {row['focusLayer']:<7} {row['emittedPalaceToken']}"
        )


def _print_human(report: dict) -> None:
    print(f"Ruleset: {report['rulesetId']} v{report['version']}")
    print("\nModule nguồn:")
    for key, module in report["modules"].items():
        print(f"  - {key}: {module['id']} [{module['status']}]")
        print(f"      {module['note']}")

    print("\nQuy tắc đã GỠ (không được quay lại):")
    for removed in report["removedRules"]:
        print(f"  - {removed['rule_id']}: {removed['what']}")
        print(f"      vì: {removed['why']}")
        print(f"      thay bằng: {removed['replacement']}")

    print("\nBản ghi tổng hợp trên lá số này:")
    for span in report["spans"]:
        print(
            f"  - [{span['ruleId']}] {span['activeLayer']} · {span['activePalace']} "
            f"(nguyên cục {span['natalPalace']} / đại vận {span['decadePalace']} / lưu niên "
            f"{span['annualPalace']}) · {', '.join(span['stars'])}"
        )
        print(f"      nhãn: {', '.join(span['resultTags'])} · thẩm quyền: {span['authorityType']}")
        print(f"      span: {span['narrativeSpanId']}")
        print(f"      câu: {span['narrativeVi']}")

    print("\nQuan hệ chéo lớp (chưa có quy tắc có tên):")
    for cross in report["crossLayer"]:
        print(
            f"  - {cross['star']}: {cross['relationType']} — "
            f"{cross['natal']['value']} ({cross['natal']['palace']}) gặp "
            f"{cross['other']['value']} ({cross['other']['layer']}, "
            f"{cross['other']['layerPalace'] or cross['other']['palace']}) · "
            f"nhãn: {', '.join(cross['resultTags'])}"
        )

    print("\nTổ hợp còn NO_SYNTHESIS_RULE:")
    for open_case in report["openCombinations"]:
        print(
            f"  - {open_case['activeLayer']} · {open_case['activePalace']} "
            f"({open_case['branchCode']}) · {', '.join(open_case['stars'])} · "
            f"hóa: {open_case['transformations'] or 'không'} · "
            f"modifier: {', '.join(open_case['voidModifiers']) or 'không'}"
        )

    counts = report["counts"]
    print(
        f"\nTổng: {counts['records']} bản ghi — {counts['named']} từ quy tắc có tên, "
        f"{counts['noSynthesisRule']} chưa có quy tắc, {counts['crossLayer']} quan hệ chéo lớp."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day", nargs="?", type=int, default=6)
    parser.add_argument("month", nargs="?", type=int, default=5)
    parser.add_argument("year", nargs="?", type=int, default=1987)
    parser.add_argument("hour", nargs="?", type=int, default=10)
    parser.add_argument("gender", nargs="?", default="nữ")
    parser.add_argument("view", nargs="?", type=int, default=2026)
    parser.add_argument("--period", type=int, default=None, help="chỉ số đại vận cần đưa vào báo cáo")
    parser.add_argument("--json", action="store_true", help="in báo cáo dạng JSON")
    parser.add_argument(
        "--trace",
        action="store_true",
        help="chỉ in provenance trace (§1) — đọc trước khi sửa bất cứ thứ gì",
    )
    args = parser.parse_args()

    chart = tuvi.build_chart(
        args.day, args.month, args.year, args.hour, args.gender, args.view
    ).to_dict()
    report = synthesis.dependency_report(chart, args.period)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.trace:
        _print_trace(report)
    else:
        _print_trace(report)
        _print_human(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
