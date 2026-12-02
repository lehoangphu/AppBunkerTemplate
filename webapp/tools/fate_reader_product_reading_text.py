"""§36/§43 — the complete user-facing text for one chart, exactly as a reader would meet it.

The point of this tool is that it is **not** a summary. §36 asks for the real text of the main
fixture so a human can decide whether the reading says anything, and a report that paraphrased it
would be answering a different question. So this prints every reader-visible string of the built
reading, in reading order, and nothing else — no claim ids, no rule ids, no counts.

    python tools\\fate_reader_product_reading_text.py
    python tools\\fate_reader_product_reading_text.py --dd 6 --mm 5 --yy 1987 --hour 10 \\
        --gender nu --year 2026 --out ..\\.product_interpretation_v1\\reading.txt

The default is the product fixture: **06/05/1987 10:00 nữ, viewing year 2026**.
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import tuvi, user_reading  # noqa: E402

RULE = "=" * 78
THIN = "-" * 78


def _block(out: list[str], title: str, lines, bullet: str = "  • ") -> None:
    items = [x for x in (lines or []) if x]
    if not items:
        return
    out.append(f"{title}:")
    for item in items:
        out.append(f"{bullet}{item}")
    out.append("")


def _card(out: list[str], card) -> None:
    out.append(RULE)
    out.append(card.title.upper())
    if card.kicker:
        out.append(card.kicker)
    out.append(THIN)
    if card.takeaway:
        out.append(f"Tóm tắt: {card.takeaway}")
        out.append("")
    _block(out, "Tổng quan", card.overview, bullet="  ")
    _block(out, "Luận giải", card.luan_giai, bullet="  ")
    _block(out, "Mặt thuận", card.mat_thuan)
    _block(out, "Điểm cần lưu ý", card.diem_can_luu_y)
    _block(out, "Trong thực tế", card.thuc_hanh)
    _block(out, "Nói gọn", card.noi_gon)
    bazi = card.bazi or {}
    bazi_lines = [x for x in (bazi.get("lines") or []) if x]
    if bazi.get("note") or bazi_lines:
        out.append("Bát Tự:")
        for line in bazi_lines:
            out.append(f"  • {line}")
        if bazi.get("note"):
            out.append(f"  {bazi['note']}")
        out.append("")
    if card.status_note:
        out.append(f"[{card.status_note}]")
        out.append("")
    out.append("▼ Xem cơ sở luận giải"
               + (f" ({card.evidence_count} nhóm)" if card.evidence_count else ""))
    out.append("")


def render(dd: int, mm: int, yy: int, hour: int, gender: str, year: int) -> str:
    chart = tuvi.build_chart(dd, mm, yy, hour, gender, year).to_dict()
    reading = user_reading.build(chart, year=year)

    out: list[str] = []
    out.append(RULE)
    out.append(f"FATE READER — BẢN ĐỌC ĐẦY ĐỦ  ·  {dd:02d}/{mm:02d}/{yy} {hour:02d}h "
               f"{'nữ' if gender.startswith('n') and gender != 'nam' else 'nam'}  ·  năm xem {year}")
    out.append(RULE)
    out.append("")

    identity = reading.identity or {}
    if identity:
        out.append("THÔNG TIN LÁ SỐ")
        for fact in identity.get("facts") or []:
            out.append(f"  {fact.get('label')}: {fact.get('value')}")
        if identity.get("currentDecadeLabel"):
            out.append(f"  Đại vận hiện tại: {identity['currentDecadeLabel']}")
        out.append("")

    overview = reading.overview or {}
    if overview:
        out.append(RULE)
        out.append("TRANG ĐẦU")
        out.append(THIN)
        if overview.get("takeaway"):
            out.append(f"Tóm tắt: {overview['takeaway']}")
            out.append("")
        for para in overview.get("paragraphs") or []:
            out.append(f"  {para}")
        if overview.get("statusNote"):
            out.append("")
            out.append(f"[{overview['statusNote']}]")
        out.append("")

    for card in list(reading.primary_topic_cards) + list(reading.secondary_topics):
        _card(out, card)

    for detail, heading in ((reading.current_decade, "GIAI ĐOẠN HIỆN TẠI"),
                            (reading.current_year, f"NĂM {year}")):
        if not detail:
            continue
        out.append(RULE)
        out.append(heading)
        for key in ("ageLabel", "yearLabel", "decadeContext"):
            if detail.get(key):
                out.append(str(detail[key]))
        out.append(THIN)
        if detail.get("takeaway"):
            out.append(f"Tóm tắt: {detail['takeaway']}")
            out.append("")
        _block(out, "Tổng quan", detail.get("overview"), bullet="  ")
        _block(out, "Luận giải", detail.get("luanGiai"), bullet="  ")
        _block(out, "Mặt thuận", detail.get("matThuan"))
        _block(out, "Điểm cần lưu ý", detail.get("diemCanLuuY"))
        _block(out, "Trong thực tế", detail.get("thucHanh"))
        _block(out, detail.get("activatedTitle") or "Các lĩnh vực được kích hoạt",
               detail.get("activated"))
        _block(out, "Nói gọn", detail.get("noiGon"))
        if detail.get("statusNote"):
            out.append(f"[{detail['statusNote']}]")
            out.append("")

    return "\n".join(out).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dd", type=int, default=6)
    parser.add_argument("--mm", type=int, default=5)
    parser.add_argument("--yy", type=int, default=1987)
    parser.add_argument("--hour", type=int, default=10)
    parser.add_argument("--gender", default="nu")
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    text = render(args.dd, args.mm, args.yy, args.hour, args.gender, args.year)
    if args.out:
        parent = os.path.dirname(os.path.abspath(args.out))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
        print(f"wrote {args.out} ({len(text)} chars)")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
