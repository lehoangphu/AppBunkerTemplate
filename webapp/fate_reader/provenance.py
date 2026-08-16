"""Where an annual conclusion came from — the four provenance types, and the refusal to upgrade.

A đại vận detail writes **one line per year**, ten years a decade, eight decades of them. Exactly one
of those years — the viewing year — is a real lưu niên: only it has ``chart["luuNien"]``, and only
that carries the annual stem, the lưu Mệnh branch and palace, the four annual transformations and
the annual sát tinh. Every other year has precisely two things behind it: its own can chi, and the
cung hạn its branch takes on that decade's board.

Both are real data and both are worth writing. What is not defensible is writing all eighty years in
one voice, so a sentence built from a year pillar and a decade board reads exactly like the sentence
built from a fully cast lưu niên, and a reader cannot tell which they are holding. That is the whole
of this module: a claim about a year carries **what it was built from**, machine-readably, and the
narrative layer is not allowed to promote it.

    FULL_ANNUAL_TUVI  every annual fact the ruleset requires is present
    PARTIAL_ANNUAL    some genuine year data, but not all of it
    DECADE_CONTEXT    the đại vận board — never to be called an annual conclusion
    BAZI_YEAR         the year's can chi against the four pillars, and nothing else

The ranks are ordered, and :func:`assert_no_upgrade` is the enforcement: a caller may state a claim
at its own level or lower, never higher. "BAZI_YEAR plus DECADE_CONTEXT" does not add up to a lưu
niên, however many facts are on the page — the missing ones are missing.

Built like ``ten_gods.py`` and ``strength.py``: a versioned, locked ruleset, a materialised table of
what each type requires, and no fallback. A year whose facts do not meet a level simply does not get
that level; there is no default and no "close enough".
"""

from __future__ import annotations

import hashlib

from .lunar import year_can_chi_name

RULESET_ID = "ANNUAL_PROVENANCE_CANONICAL_v1.0"
RULESET_VERSION = "1.0"
RULESET_STATUS = "LOCKED"
RULESET_SOURCE = "FR_VI_HYBRID_VDC_TTL_2.0 §6 (lưu niên chỉ giải được cho năm đã cast)"

#: Every annual conclusion is one of these four, and nothing else.
FULL_ANNUAL_TUVI = "FULL_ANNUAL_TUVI"
PARTIAL_ANNUAL = "PARTIAL_ANNUAL"
DECADE_CONTEXT = "DECADE_CONTEXT"
BAZI_YEAR = "BAZI_YEAR"

TYPES = (FULL_ANNUAL_TUVI, PARTIAL_ANNUAL, DECADE_CONTEXT, BAZI_YEAR)

#: Ordered, because the only rule that matters is "never state a level above your own". DECADE_CONTEXT
#: and BAZI_YEAR share the floor deliberately: neither is an annual conclusion at all, they are simply
#: two different things that are not one.
RANK = {BAZI_YEAR: 0, DECADE_CONTEXT: 0, PARTIAL_ANNUAL: 1, FULL_ANNUAL_TUVI: 2}

#: The annual facts ``FULL_ANNUAL_TUVI`` requires, as ids, spelled out rather than left to a
#: ``if luu_nien:`` somewhere. A level whose requirements live only as code has never been read.
REQUIRED_FULL_FACTS = (
    "annual_stem",          # can of the year — the stem the lưu tứ hóa is rooted in
    "annual_menh_branch",   # lưu Mệnh: the branch the annual board is rotated to
    "annual_menh_palace",   # its natal palace name, so the two boards can be spoken of together
    "annual_tu_hoa",        # the four annual transformations
)
#: Present on a full year, and worth naming when absent, but not load-bearing enough to demote a
#: year on its own — a lưu niên with no malefic in play is a fact, not a gap.
OPTIONAL_FULL_FACTS = ("annual_sat_tinh",)

#: What a year inside a readable đại vận always has.
DECADE_FACTS = ("decade_palace_map", "decade_stem", "decade_tu_hoa")
#: What every year in history has.
BAZI_FACTS = ("bazi_year_pillar", "four_pillars")

LABELS = {
    FULL_ANNUAL_TUVI: {
        "vi": "lưu niên đầy đủ",
        "en": "full annual chart",
        "note_vi": "đã an đủ lưu Mệnh, can năm và lưu tứ hóa",
        "note_en": "annual Mệnh, year stem and annual transformations all cast",
    },
    PARTIAL_ANNUAL: {
        "vi": "một phần dữ liệu năm",
        "en": "partial year data",
        "note_vi": "có can chi năm và cung hạn của năm trên bàn đại vận, chưa an lưu tứ hóa",
        "note_en": "year pillar and the year's palace on the decade board, no annual transformations",
    },
    DECADE_CONTEXT: {
        "vi": "bối cảnh đại vận",
        "en": "decade context",
        "note_vi": "kết luận của bàn đại vận, không phải kết luận lưu niên",
        "note_en": "a conclusion of the decade board, not an annual one",
    },
    BAZI_YEAR: {
        "vi": "can chi năm (Bát Tự)",
        "en": "year pillar (Bát Tự)",
        "note_vi": "chỉ đối chiếu can chi năm với tứ trụ",
        "note_en": "the year pillar against the four pillars only",
    },
}

#: The rule ids a claim of each type is entitled to lean on. A claim carries these so a reader — or a
#: reviewer — can ask what licensed it without re-deriving anything.
RULE_IDS = {
    FULL_ANNUAL_TUVI: ("RULE_ANNUAL_BOARD_ROTATION_v1", "RULE_ANNUAL_TU_HOA_v1", "RULE_BAZI_YEAR_PILLAR_v1"),
    PARTIAL_ANNUAL: ("RULE_DECADE_BOARD_ROTATION_v1", "RULE_BAZI_YEAR_PILLAR_v1"),
    DECADE_CONTEXT: ("RULE_DECADE_BOARD_ROTATION_v1",),
    BAZI_YEAR: ("RULE_BAZI_YEAR_PILLAR_v1",),
}

SOURCE_IDS = {
    FULL_ANNUAL_TUVI: ("src_tuvi_luu_nien", "src_bazi_luu_nien"),
    PARTIAL_ANNUAL: ("src_tuvi_dai_van", "src_bazi_luu_nien"),
    DECADE_CONTEXT: ("src_tuvi_dai_van",),
    BAZI_YEAR: ("src_bazi_luu_nien",),
}


class ProvenanceError(RuntimeError):
    """Raised when a claim is stated at a level its facts do not support."""


def ruleset() -> dict:
    """The versioned descriptor, shaped like every other locked ruleset in this app."""
    return {
        "id": RULESET_ID,
        "version": RULESET_VERSION,
        "status": RULESET_STATUS,
        "source": RULESET_SOURCE,
        "types": list(TYPES),
        "rank": dict(RANK),
        "requiredFullFacts": list(REQUIRED_FULL_FACTS),
        "optionalFullFacts": list(OPTIONAL_FULL_FACTS),
        "labels": {key: dict(value) for key, value in LABELS.items()},
        "noUpgrade": (
            "Không được nâng cấp provenance. BAZI_YEAR + DECADE_CONTEXT không cộng thành "
            "FULL_ANNUAL_TUVI; dữ kiện thiếu vẫn là thiếu."
        ),
    }


def birth_year(chart: dict) -> int | None:
    """The birth year, from the viewing year and the age it reports. No lunar maths repeated here."""
    view = (chart or {}).get("viewYear") or {}
    try:
        return int(view["year"]) - int(view["age"]) + 1
    except (KeyError, TypeError, ValueError):
        return None


def _claim_id(chart: dict, year: int, kind: str) -> str:
    """A stable id for one claim, so a reviewer can point at it. Derived, never stored twice."""
    seed = f"{(chart or {}).get('ruleset', {}).get('id', '')}|{birth_year(chart)}|{year}|{kind}"
    return "claim_" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]


def annual_facts(chart: dict, year: int) -> tuple[set[str], list[str]]:
    """``(present, missing)`` fact ids for one year — read off the chart, never assumed.

    The annual half is only ever present for the viewing year, because that is the only year this
    engine casts a lưu niên for (``synthesis.annual_cycle`` says so in as many words). Saying that
    out loud in the data is the entire point: it was already true, and nothing downstream knew.
    """
    present: set[str] = set(BAZI_FACTS if (chart or {}).get("pillars") else ("bazi_year_pillar",))
    view = (chart or {}).get("viewYear") or {}
    is_view_year = str(view.get("year", "")) == str(year)

    if is_view_year:
        luu = (chart or {}).get("luuNien") or {}
        if luu.get("can"):
            present.add("annual_stem")
        if luu.get("menhBranch") is not None and str(luu.get("menhBranch")) != "":
            present.add("annual_menh_branch")
        if luu.get("menhPalace"):
            present.add("annual_menh_palace")
        if luu.get("tuHoa"):
            present.add("annual_tu_hoa")
        if luu.get("cachCucSatTinh"):
            present.add("annual_sat_tinh")

    period = period_for_year(chart, year)
    if period is not None:
        if period.get("hanPalaces"):
            present.add("decade_palace_map")
        if period.get("can"):
            present.add("decade_stem")
        if period.get("tuHoa"):
            present.add("decade_tu_hoa")

    missing = [fact for fact in REQUIRED_FULL_FACTS if fact not in present]
    return present, missing


def period_for_year(chart: dict, year: int) -> dict | None:
    """The đại vận covering ``year``, or ``None`` — the decade half of a year's provenance."""
    start = birth_year(chart)
    if start is None:
        return None
    for period in (chart or {}).get("daiVan") or []:
        try:
            first = start + int(period["startAge"]) - 1
            last = start + int(period["endAge"]) - 1
        except (KeyError, TypeError, ValueError):
            continue
        if first <= int(year) <= last:
            return period
    return None


def classify(present: set[str], missing: list[str]) -> str:
    """The one type these facts support. No default, no "close enough"."""
    if not missing:
        return FULL_ANNUAL_TUVI
    year_side = present & set(REQUIRED_FULL_FACTS)
    decade_side = present & set(DECADE_FACTS)
    if year_side or (decade_side and "bazi_year_pillar" in present):
        # Some genuine year data — the year's branch resolved on the decade board counts, and so does
        # a partly cast lưu niên — but not all of it.
        return PARTIAL_ANNUAL
    if decade_side:
        return DECADE_CONTEXT
    return BAZI_YEAR


def annual_claim(chart: dict, year: int) -> dict:
    """One machine-readable claim record for one year.

    ``claimId``, ``year``, ``provenanceType``, ``factIds``, ``ruleIds`` and ``sourceIds`` are the
    fields the report asked for, and ``missingFacts`` is the one it did not ask for but every reader
    of a partial year wants: *what* is missing is the difference between a caveat and an excuse.
    """
    year = int(year)
    present, missing = annual_facts(chart, year)
    kind = classify(present, missing)
    period = period_for_year(chart, year)
    view = (chart or {}).get("viewYear") or {}
    start = birth_year(chart)
    return {
        "claimId": _claim_id(chart, year, kind),
        "year": year,
        "yearName": year_can_chi_name(year),
        "age": (year - start + 1) if start is not None else None,
        "provenanceType": kind,
        "rank": RANK[kind],
        "factIds": sorted(present),
        "missingFacts": list(missing),
        "ruleIds": list(RULE_IDS[kind]),
        "sourceIds": list(SOURCE_IDS[kind]),
        "periodIndex": int(period["index"]) if period is not None else None,
        "isViewYear": str(view.get("year", "")) == str(year),
        "ruleset": RULESET_ID,
        "rulesetStatus": RULESET_STATUS,
    }


def decade_claim(chart: dict, period: dict) -> dict:
    """A claim about the đại vận itself. Always ``DECADE_CONTEXT`` — a decade is not a year."""
    start = birth_year(chart)
    first = (start + int(period["startAge"]) - 1) if start is not None else None
    return {
        "claimId": _claim_id(chart, first or 0, f"decade{period.get('index')}"),
        "year": first,
        "provenanceType": DECADE_CONTEXT,
        "rank": RANK[DECADE_CONTEXT],
        "factIds": sorted(set(DECADE_FACTS) & {
            "decade_palace_map" if period.get("hanPalaces") else "",
            "decade_stem" if period.get("can") else "",
            "decade_tu_hoa" if period.get("tuHoa") else "",
        }),
        "missingFacts": list(REQUIRED_FULL_FACTS),
        "ruleIds": list(RULE_IDS[DECADE_CONTEXT]),
        "sourceIds": list(SOURCE_IDS[DECADE_CONTEXT]),
        "periodIndex": int(period.get("index", -1)),
        "isViewYear": False,
        "ruleset": RULESET_ID,
        "rulesetStatus": RULESET_STATUS,
    }


def timeline(chart: dict, age_limit: int | None = None) -> list[dict]:
    """One claim per year across every đại vận, plus the viewing year, oldest first.

    ``age_limit`` matches whatever the readings actually report, so the scope note cannot promise a
    year no section covers.
    """
    start = birth_year(chart)
    if start is None:
        return []
    years: set[int] = set()
    for period in (chart or {}).get("daiVan") or []:
        try:
            first_age, last_age = int(period["startAge"]), int(period["endAge"])
        except (KeyError, TypeError, ValueError):
            continue
        if age_limit is not None and first_age > age_limit:
            continue
        years.update(start + age - 1 for age in range(first_age, last_age + 1))
    view = (chart or {}).get("viewYear") or {}
    if view.get("year") is not None:
        years.add(int(view["year"]))
    return [annual_claim(chart, year) for year in sorted(years)]


def assert_no_upgrade(record: dict, claimed: str) -> None:
    """Raise unless ``claimed`` is at or below the level ``record``'s facts actually support.

    This is the refusal the report asked for, and it is a function rather than a prompt line because
    a prompt is a request. "BAZI_YEAR + DECADE_CONTEXT → FULL_ANNUAL_TUVI" is the specific upgrade
    named in the report, and it is exactly what a model does when it has two rich paragraphs of
    evidence and no way to know that a third one is missing.
    """
    if claimed not in RANK:
        raise ProvenanceError(f"Provenance không hợp lệ: {claimed!r}. Chỉ có {', '.join(TYPES)}.")
    actual = str((record or {}).get("provenanceType") or "")
    if actual not in RANK:
        raise ProvenanceError("Bản ghi không có provenanceType hợp lệ, không thể phát biểu kết luận.")
    if RANK[claimed] > RANK[actual]:
        missing = ", ".join(record.get("missingFacts") or []) or "không rõ"
        raise ProvenanceError(
            f"Năm {record.get('year')} chỉ đạt {actual}, không được phát biểu như {claimed}. "
            f"Thiếu: {missing}. Ruleset {RULESET_ID} không cho phép nâng cấp provenance."
        )


def may_present_as_full(record: dict) -> bool:
    """Whether this year may be written — or ranked — as a complete lưu niên conclusion."""
    return str((record or {}).get("provenanceType") or "") == FULL_ANNUAL_TUVI


def full_years(records: list[dict]) -> list[int]:
    """The years that may be presented as complete lưu niên readings."""
    return [int(r["year"]) for r in records or [] if may_present_as_full(r)]


def scope_summary(chart: dict, age_limit: int | None = None) -> dict:
    """The data behind the reader-facing "Cơ sở luận giải & phạm vi dữ liệu" section.

    Rendered from records rather than written, so the section cannot claim a coverage the engine does
    not have — which is the failure mode it exists to answer.
    """
    records = timeline(chart, age_limit)
    by_type: dict[str, list[int]] = {kind: [] for kind in TYPES}
    for record in records:
        by_type[record["provenanceType"]].append(int(record["year"]))
    return {
        "ruleset": ruleset(),
        "counts": {kind: len(years) for kind, years in by_type.items()},
        "years": by_type,
        "records": records,
        "fullYears": by_type[FULL_ANNUAL_TUVI],
        "span": [records[0]["year"], records[-1]["year"]] if records else [],
    }


def scope_note(chart: dict, age_limit: int | None = None, lang: str = "vi") -> str:
    """One paragraph of that section, in the reader's language, composed from the records."""
    summary = scope_summary(chart, age_limit)
    records = summary["records"]
    if not records:
        return ""
    full = summary["fullYears"]
    span = summary["span"]
    if str(lang).lower().startswith("en"):
        parts = [
            f"Years covered: {span[0]}–{span[1]}.",
            (
                f"Fully cast annual charts: {', '.join(str(y) for y in full)}."
                if full else "No year in this range has a fully cast annual chart."
            ),
        ]
        rest = len(records) - len(full)
        if rest:
            parts.append(
                f"The remaining {rest} year(s) are read from the year pillar and the decade board "
                "only — they are context for the decade, not complete annual readings, and are not "
                "ranked against each other."
            )
        return " ".join(parts)
    parts = [
        f"Phạm vi các năm: {span[0]}–{span[1]}.",
        (
            f"Năm đã an đủ lưu niên: {', '.join(str(y) for y in full)}."
            if full else "Chưa năm nào trong quãng này được an đủ lưu niên."
        ),
    ]
    rest = len(records) - len(full)
    if rest:
        parts.append(
            f"{rest} năm còn lại chỉ đọc từ can chi năm và bàn đại vận — là bối cảnh của đại vận, "
            "không phải kết luận lưu niên đầy đủ, và không được xếp hạng hơn kém với nhau."
        )
    return " ".join(parts)
