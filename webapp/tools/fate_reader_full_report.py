"""Generate the zyzy reading end to end and export it as a PDF with its audit artefacts.

    cd webapp
    python tools\\fate_reader_full_report.py [outdir]

Regenerates the 6/5/1987 nữ giờ Tỵ chart viewed in 2026, runs the **whole** interpretation in the
structure the app itself defines — eleven aspect summaries, eleven deep details, the đại vận overview
in its declared parts, and a detail per readable period — and renders the result through the same
``pdf.build`` the export route uses, with an audit appendix carrying the snapshot, the registry
hashes, the claim counts and every rejected claim.

Two things are deliberate:

**The reading is cached to disk per section.** Each section is one call to a realtime-billed model and
the whole report is roughly thirty of them; a crash on section 28 must not re-pay for the first 27.
The cache key is the snapshot id, so a chart or ruleset change invalidates it rather than silently
serving a reading of a different body.

**A section that fails is written into the report as a failure, not dropped.** A missing section in a
PDF is indistinguishable from a section the engine had nothing to say about, and this document is the
artefact someone argues over months later.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from fate_reader import canon, claims, llm, pdf, synthesis, tuvi  # noqa: E402
from tools import fate_reader_audit_artifacts as artifacts  # noqa: E402

FIXTURE = (6, 5, 1987, 10, "nữ", 2026)
LANG = "vi"


def _cache_path(out_dir: Path, snapshot_id: str) -> Path:
    return out_dir / f"reading_cache_{snapshot_id}.json"


def _load_cache(path: Path) -> dict:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def _call(cache: dict, path: Path, key: str, fn) -> str:
    """One cached section. Failures are recorded as text so they reach the document."""
    if key in cache:
        return cache[key]
    started = time.time()
    try:
        value = (fn() or "").strip()
    except Exception as exc:  # noqa: BLE001 — a failed section must be visible, not missing.
        value = f"[KHÔNG DỰNG ĐƯỢC PHẦN NÀY: {type(exc).__name__}: {exc}]"
    cache[key] = value
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"    {key}: {len(value)} chars in {time.time() - started:.1f}s")
    return value


def _lines(text: str) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def build_report(out_dir: Path) -> dict:
    day, month, year, hour, gender, view = FIXTURE
    chart = tuvi.build_chart(day, month, year, hour, gender, view).to_dict()
    snapshot = canon.report_snapshot(chart)
    stamp = canon.provenance(chart)
    claim_set = claims.build(chart)
    cache_file = _cache_path(out_dir, snapshot["snapshotId"])
    cache = _load_cache(cache_file)

    print(f"  snapshot {snapshot['snapshotId']} · {stamp['reportStatus']} · llm={llm.is_enabled()}")

    sections: list[dict] = []

    # 1 — the chart's own deterministic facts, before any model has spoken.
    sections.append({
        "title": "Lá số và dữ kiện gốc",
        "lines": [
            f"{pdf.HEADING}Ngày sinh",
            f"{day:02d}/{month:02d}/{year} giờ {chart['hourName']} · {gender} · xem năm {view}",
            f"Âm lịch: ngày {chart['lunar']['day']} tháng {chart['lunar']['month']}"
            f"{' (nhuận)' if chart['lunar'].get('leap') else ''} năm {chart['lunar']['yearName']}",
            f"{pdf.HEADING}Cục và bản mệnh",
            f"{chart['cucName']} · bản mệnh {chart['banMenh']['name']}",
            f"Mệnh tại {chart['menh']['branchName']} · Thân tại {chart['than']['branchName']}",
            f"{pdf.HEADING}Tứ trụ",
            " · ".join(f"{p['label']}: {p['can']} {p['chi']}" for p in chart["pillars"]),
        ],
    })

    # 2 — the eleven aspects, summary then deep detail, in the app's own order and grouping.
    aspect_labels = {a["key"]: a["label"] for a in llm.aspects()}
    summaries: dict[str, str] = {}
    for index, group in enumerate(llm.summary_groups()):
        print(f"  summary group {index + 1}/{len(llm.summary_groups())}: {group}")
        key = f"summary_group_{index}"
        if key not in cache:
            try:
                got = llm.interpret_aspects_subset(chart, group, LANG) or {}
            except Exception as exc:  # noqa: BLE001
                got = {k: f"[KHÔNG DỰNG ĐƯỢC: {type(exc).__name__}: {exc}]" for k in group}
            cache[key] = json.dumps(got, ensure_ascii=False)
            cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        summaries.update(json.loads(cache[key]))

    for aspect in llm.aspects():
        key = aspect["key"]
        print(f"  aspect detail: {key}")
        detail = _call(cache, cache_file, f"detail_{key}",
                       lambda k=key: llm.interpret_aspect_detail(chart, k, LANG))
        lines = [f"{pdf.HEADING}Tóm tắt", *_lines(summaries.get(key, "")),
                 f"{pdf.HEADING}Luận chi tiết", *_lines(detail)]
        sections.append({"title": aspect_labels.get(key, key), "lines": lines})

    # 3 — đại vận: the declared overview parts, then one detail per readable period.
    overview_lines: list[str] = []
    for part in llm.dai_van_overview_parts(chart):
        part_id = part.get("id") or part.get("key") or ""
        print(f"  dai van part: {part_id}")
        text = _call(cache, cache_file, f"daivan_part_{part_id}",
                     lambda p=part_id: llm.interpret_dai_van_part(chart, p, LANG))
        overview_lines.append(f"{pdf.HEADING}" + str(
            part.get("label")
            or ("Đại vận " + "–".join(str(i) for i in (part.get("periods") or []))
                if part.get("periods") else part_id)
        ))
        overview_lines.extend(_lines(text))
    sections.append({"title": "Đại vận — tổng quan", "lines": overview_lines})

    for period in llm.dai_van_periods(chart):
        index = int(period.get("index", 0))
        label = (f"Đại vận {index}: {period.get('startAge')}–{period.get('endAge')} tuổi "
                 f"({period.get('startYear')}–{period.get('endYear')}) — "
                 f"{period.get('menhPalace')} tại {period.get('branchName')}")
        print(f"  dai van detail: {index}")
        text = _call(cache, cache_file, f"daivan_detail_{index}",
                     lambda i=index: llm.interpret_dai_van_detail(chart, i, LANG))
        sections.append({"title": label, "lines": _lines(text)})

    # 4 — the audit appendix. The five artefacts are attached to the mail in full; what belongs in a
    # document a person reads is the identity of the build and every claim the engine refused.
    payload = claim_set.to_dict()
    audit_lines = [
        f"{pdf.HEADING}Ảnh chụp bản dựng (snapshot)",
        f"snapshot_id: {stamp['snapshotId']}",
        f"input_hash: {stamp['inputHash']}",
        f"ruleset: {stamp['rulesetId']} v{stamp['rulesetVersion']}",
        f"relation_registry: {stamp['relationRegistryVersion']} / {stamp['relationRegistryHash']}",
        f"source_registry_hash: {stamp['sourceRegistryHash']}",
        f"trạng thái phát hành: {stamp['reportStatus']} · tổng hợp chéo lớp: "
        f"{stamp['mixedLayerSynthesis']}",
        f"{pdf.HEADING}Mệnh đề đã duyệt",
        f"Tổng: {payload['counts']['approved']} — "
        + ", ".join(f"{k} {v}" for k, v in payload["counts"]["byKind"].items() if v),
        f"{pdf.HEADING}Mệnh đề bị từ chối ({payload['counts']['rejected']})",
    ]
    by_code: dict[str, list] = {}
    for record in payload["rejected"]:
        by_code.setdefault(record["violationCode"], []).append(record)
    for code, records in sorted(by_code.items()):
        audit_lines.append(f"{code} — {len(records)}")
        for record in records:
            reason = record["reason"].replace("\n", " ")
            audit_lines.append(f"  · {record['claimId']}: {reason}")
            if record["replacedBy"]:
                replacement = claim_set.get(record["replacedBy"])
                if replacement is not None:
                    audit_lines.append(f"    thay bằng: {replacement.text_vi}")
    status = synthesis.report_status()
    audit_lines.append(f"{pdf.HEADING}Nguồn chưa khóa ấn bản")
    for pending in status.get("sourcePending") or ():
        audit_lines.append(f"  · {pending['id']} — {pending['name']}")
    audit_lines.append(
        "Các tệp canonical_facts.json, approved_claims.json, rejected_claims.json, "
        "execution_trace.json và snapshot.json được gửi kèm cùng email này."
    )
    sections.append({"title": "Phụ lục kiểm toán", "lines": audit_lines})

    doc = {
        "title": f"Fate Reader — lá số {day:02d}/{month:02d}/{year}, xem năm {view}",
        "lang": LANG,
        "chartData": chart,
        "sections": sections,
    }
    return {"doc": doc, "chart": chart, "snapshot": snapshot, "provenance": stamp}


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd() / "audit-artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)

    print("generating the audit artefacts…")
    for name, payload in artifacts.build(FIXTURE).items():
        path = out_dir / f"{name}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
                        encoding="utf-8")
        print(f"  {path.name}  ({path.stat().st_size / 1024:.1f} KB)")

    print("generating the reading…")
    built = build_report(out_dir)

    # Rendered through the export route's own basis appendix, so the printed document carries the
    # same provenance block the live page and the artefacts do.
    from fate_reader import api as fr_api  # noqa: PLC0415

    basis = fr_api._basis_section(built["doc"], LANG)  # noqa: SLF001
    if basis:
        built["doc"]["sections"].append(basis)

    data = pdf.build(built["doc"])
    out = out_dir / "fate_reader_zyzy_full.pdf"
    out.write_bytes(data)
    print(f"\n{out}  ({len(data) / 1024:.1f} KB, {len(built['doc']['sections'])} sections)")
    print(f"snapshot {built['provenance']['snapshotId']} · {built['provenance']['reportStatus']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
