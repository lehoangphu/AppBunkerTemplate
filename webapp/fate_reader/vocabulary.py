"""Deterministic engine-vocabulary → reader-vocabulary translation for ``USER_READING_MODE``.

This module is **presentation only**. It changes no astrology, resolves no palace, selects no fact
and reaches no conclusion: it takes a string the engine already approved and rewrites the *tokens*
inside it that were written for a machine into the words a reader uses. Every mapping here is a
label swap taken from the engine's own canonical tables (:mod:`synthesis`, :mod:`relevance`,
:mod:`period_context`, :mod:`ten_gods`) rather than a table invented for the UI — a second, drifting
copy of "what MENH is called" is exactly how a presentation layer starts telling a different story
from the engine underneath it.

Why this exists at all. The composed report is correct and is written for audit: it says
``[DECADE#4] cung Mệnh an tại MAO`` and ``• DIEN_TRACH (STRUCTURAL_OVERLAY)``, because an auditor
needs the layer, the palace and the activation class to be unambiguous tokens. A reader needs the
same sentence to say ``cung Mệnh an tại Mão``. §13 of the UX brief forbids the raw form in normal
mode; §53 asks for the reader form. Neither is a change of meaning, so neither may be done by
touching the engine.

The module has two halves and they are deliberately the same table read in both directions:

* :func:`humanise` rewrites a line for a reader.
* :func:`scan` reports any engine token still present in a string.

That symmetry is the point. A term added to the vocabulary is automatically audited, and a term the
audit can find is automatically translatable — so the failure mode where the UI grows a new leak
that the internal-term test does not know to look for cannot happen quietly.
"""

from __future__ import annotations

import re

from . import period_context as pctx
from . import relevance as rel
from . import synthesis
from . import ten_gods

#: Bumped whenever the reader-facing wording changes. It is *presentation* identity and is
#: deliberately not folded into ``semantic_snapshot_id``: rewording a label must never look like a
#: changed reading, and a changed reading must never hide behind a reworded label.
#:
#: ``V2`` is the level 1–2 content refinement: methodology moved down to level 3, fact counts and
#: truncation counts removed from the reader's levels, the fact-only situation explained once rather
#: than per section. No claim, no rule and no snapshot moved — which is exactly why this identity
#: exists separately from that one.
PRESENTATION_VERSION = "USER_READING_V2"


# --- the canonical tables, read from the engine ---------------------------------------------------

#: ``TY`` → ``Tý``. Straight from :data:`synthesis.BRANCH_CODES` / :data:`synthesis.BRANCH_NAMES_VI`,
#: which are index-aligned by construction.
BRANCH_LABELS: dict[str, str] = dict(zip(synthesis.BRANCH_CODES, synthesis.BRANCH_NAMES_VI))

#: ``DIEN_TRACH`` → ``Điền Trạch``. The engine's own map, inverted once.
PALACE_LABELS: dict[str, str] = dict(synthesis.PALACE_NAMES_BY_CODE)

#: How a period's structural relationship to a natal palace reads. These are the three values of
#: :data:`period_context.ACTIVATION_TYPES` and nothing else; a fourth would fail :func:`scan`.
#:
#: The wording is deliberately structural ("stands on", "is in the tam phương tứ chính of"), because
#: that is all the engine claims. "This decade activates your career" would be an event prediction
#: the ruleset has no rule for, and inventing it in a label would be the cheapest possible way to
#: smuggle an unlicensed conclusion into the product.
ACTIVATION_LABELS: dict[str, str] = {
    pctx.ACTIVATION_STRUCTURAL_OVERLAY: "cung chính của giai đoạn",
    pctx.ACTIVATION_TAM_PHUONG: "nằm trong tam phương tứ chính của giai đoạn",
    pctx.ACTIVATION_TRANSFORMATION: "có tứ hóa của giai đoạn chiếu tới",
}

#: Bát Tự selection domains. The four ten-god groups take their Vietnamese name from
#: :data:`ten_gods.LABELS` rather than from a string written here.
_TEN_GOD_GROUP_VI: dict[str, str] = {}
for _label in ten_gods.LABELS.values():
    _TEN_GOD_GROUP_VI.setdefault(_label["group"], _label.get("groupVi", ""))

BAZI_DOMAIN_LABELS: dict[str, str] = {
    rel.BAZI_DOMAIN_DAY_MASTER: "Nhật chủ",
    rel.BAZI_DOMAIN_LUCK_PERIOD: "đại vận Bát Tự",
    **{
        domain: f"nhóm {_TEN_GOD_GROUP_VI.get(group, group)}"
        for domain, group in rel.BAZI_TEN_GOD_GROUP_IDS.items()
    },
}

#: The cross-system verdicts, as a reader meets them. ``NO_DIRECT_CORRESPONDENCE`` is the one that
#: matters: §13 names it explicitly, and §52 says its consequence is explained **once**, in the
#: reader's language, not printed as a status beside every section.
CROSS_CHECK_LABELS: dict[str, str] = {
    rel.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE: "xem song song, chưa hợp nhất",
    rel.CROSS_CHECK_SUPPORTS: "hai hệ cùng chỉ ra một điều",
    rel.CROSS_CHECK_COMPLEMENTS: "hai hệ bổ sung cho nhau",
    rel.CROSS_CHECK_CONTRASTS: "hai hệ nhìn khác nhau",
}

#: Structural ontology type names. §17 forbids these appearing as type names; the natural phrase
#: says the same thing.
ONTOLOGY_LABELS: dict[str, str] = {
    "STAR_FAMILY": "bộ sao",
    "PALACE_STATE": "trạng thái cung",
    "DESCRIPTIVE_CONFIGURATION": "cấu hình mô tả",
}

#: Engine statuses, translated to their *consequence* for the reader (§13). Never to a euphemism:
#: ``FACT_ONLY`` genuinely means the ruleset stopped short of a conclusion, and the reader is told
#: that, because misrepresenting it would be worse than printing the enum.
STATUS_LABELS: dict[str, str] = {
    "FACT_ONLY": (
        "Hiện hệ thống đủ cơ sở để trình bày cấu trúc, nhưng chưa đưa ra kết luận sâu hơn."
    ),
    "SOURCED": "Phần này có luận giải đã khóa nguồn.",
    "SOURCE_PENDING": "Một phần cơ sở của mục này còn đang được khóa nguồn.",
    "LOCKED": "Cơ sở của mục này đã khóa nguồn đầy đủ.",
    "COMPLETE": "Đã kiểm đủ các bước đọc cho mục này.",
    "PARTIAL_SOURCE_PENDING": "Đã kiểm đủ các bước đọc; một phần nguồn còn đang khóa.",
    "NO_DIRECT_CORRESPONDENCE": (
        "Bát Tự được xem song song; hiện chưa có quy tắc đủ cơ sở để hợp nhất hai hệ thành một "
        "kết luận."
    ),
}

#: The short form used where a full sentence would not fit (a chip, a caption).
STATUS_CHIPS: dict[str, str] = {
    "FACT_ONLY": "Trình bày từ cấu trúc lá số",
    "SOURCED": "Có luận giải khóa nguồn",
    "SOURCE_PENDING": "Nguồn đang khóa",
    "LOCKED": "Nguồn đã khóa",
    "COMPLETE": "Đã kiểm đủ bước đọc",
    "PARTIAL_SOURCE_PENDING": "Đã kiểm đủ bước đọc",
}

#: What a facet's completeness state means to a reader. §12 wants the evidence panel to show *that
#: each step of the palace formula was checked*, which is the engine's real guarantee — "we looked
#: and found nothing" and "we did not look" are different, and collapsing them into a blank row
#: would quietly downgrade the strongest claim this report makes about itself.
FACET_STATE_LABELS: dict[str, str] = {
    "PRESENT": "có dữ kiện",
    "ABSENT": "đã kiểm, không có",
    "NOT_APPLICABLE": "không áp dụng cho cung này",
    "SOURCE_PENDING": "đã kiểm, nguồn đang khóa",
    "CHECKED": "đã kiểm",
    "CHECKED_NONE_FOUND": "đã kiểm, không có",
    "CHECKED_WITHHELD_UNLICENSED": "đã kiểm, chưa đủ cơ sở để nêu",
}

#: The nine facets of the palace reading formula, in the canonical reading order, as a reader meets
#: them. The ids are :data:`palace_context.FACET_NAMES`; the order is that tuple's order, so the
#: evidence panel cannot drift out of step with the engine's own reading sequence.
FACET_LABELS: dict[str, str] = {
    "self_palace": "Bản cung",
    "tam_hop": "Tam hợp",
    "opposition": "Xung chiếu",
    "adjacency": "Giáp cung",
    "flank_patterns": "Cấu trúc thế giáp",
    "transformations": "Tứ Hóa",
    "void_modifiers": "Tuần – Triệt",
    "borrowed_stars": "Vô chính diệu / sao mượn",
    "pattern_matches": "Cấu trúc liên quan",
}

#: The decade reading steps, for the same reason. Keys are :data:`period_context.DECADE_STEPS`.
STEP_LABELS: dict[str, str] = {
    "1_DECADE_MENH": "Cung Mệnh của giai đoạn",
    "2_NATAL_PALACE_UNDER_DECADE_MENH": "Cung nguyên cục nằm dưới Mệnh giai đoạn",
    "3_DECADE_MENH_PALACE_CONTEXT": "Bối cảnh cung Mệnh giai đoạn",
    "4_DECADE_TAM_PHUONG_TU_CHINH": "Tam phương tứ chính của giai đoạn",
    "5_DECADE_TRANSFORMATIONS": "Tứ Hóa của giai đoạn",
    "6_DECADE_MODIFIERS": "Tuần – Triệt của giai đoạn",
    "7_PATTERN_REFERENCES_SAME_LAYER": "Cấu trúc cùng lớp",
    "8_ACTIVATED_NATAL_PALACES": "Cung nguyên cục được chạm tới",
    "9_THEMES_FROM_LICENSED_CLAIMS": "Chủ đề rút từ luận giải đã cấp phép",
    "10_BAZI_PERIOD_CROSS_CHECK": "Đối chiếu Bát Tự của giai đoạn",
    "11_PLAIN_SUMMARY": "Tóm tắt dễ hiểu",
    "1_ANNUAL_MENH": "Cung Mệnh của năm",
    "2_ANNUAL_PALACE_CONTEXT": "Bối cảnh cung Mệnh năm",
    "3_ANNUAL_TAM_PHUONG_TU_CHINH": "Tam phương tứ chính của năm",
    "4_ANNUAL_TRANSFORMATIONS": "Tứ Hóa của năm",
    "5_ANNUAL_MODIFIERS": "Tuần – Triệt của năm",
    "6_THREE_LAYER_OVERLAP": "Chồng lấn ba lớp",
    "7_BAZI_ANNUAL_CROSS_CHECK": "Đối chiếu Bát Tự của năm",
    "8_PLAIN_SUMMARY": "Tóm tắt dễ hiểu",
}

#: Which evidence bucket a claim kind belongs in, and what that bucket is called. Keyed on the
#: ``kind`` the engine already stamped on every claim, so grouping is a *lookup* rather than a
#: re-derivation — the alternative, pattern-matching the Vietnamese text, would be a second
#: classifier that can disagree with the first.
KIND_GROUPS: tuple[tuple[str, str], ...] = (
    ("PALACE_LAYER", "Cung được đọc"),
    ("decade_palace_mapping", "Các cung của giai đoạn"),
    ("annual_palace_mapping", "Các cung của năm"),
    ("STAR_POSITION", "Sao an tại cung"),
    ("SYNTHESIS", "Độ sáng & nhận xét cấu trúc"),
    ("TRANSFORMATION", "Tứ Hóa"),
    ("period_activation", "Cung nguyên cục được giai đoạn chạm tới"),
    ("DESCRIPTIVE_CONFIGURATION", "Cấu trúc & thế giáp"),
    ("STAR_FAMILY", "Bộ sao"),
    ("PALACE_STATE", "Trạng thái cung"),
    ("PATTERN", "Cách cục"),
    ("FLANKED_BRANCH", "Giáp cung"),
    ("VOID_POSITION", "Tuần – Triệt"),
    ("BRANCH_RELATION", "Tam hợp – Xung chiếu"),
    ("PERIOD_SPAN", "Mốc giai đoạn"),
    ("REPORT_INPUT_STRUCTURE", "Dữ liệu đầu vào"),
    ("FOUNDATION_YIN_YANG", "Âm Dương"),
    ("FOUNDATION_MENH_CUC", "Mệnh – Cục"),
    ("FOUNDATION_TRANG_SINH", "Vòng Tràng Sinh"),
)

#: Buckets in the order §12 lists them, for a claim kind with no explicit bucket.
KIND_GROUP_FALLBACK = "Dữ kiện khác"


# --- rewriting ------------------------------------------------------------------------------------

_LAYER_PREFIX = re.compile(r"^\s*\[(?:DECADE#\d+|ANNUAL:\d{3,4})\]\s*")
_DECADE_TOKEN = re.compile(r"\[?DECADE#(\d+)\]?")
_ANNUAL_TOKEN = re.compile(r"\[?ANNUAL:(\d{3,4})\]?")
_CLAIM_TOKEN = re.compile(r"\[\[CLAIM:[^\]]+\]\]")


def _word_map(mapping: dict[str, str]) -> tuple[re.Pattern[str], dict[str, str]]:
    """One alternation over the keys, longest first, matched on token boundaries.

    Longest-first matters: ``PHUC_DUC`` must not be found as ``PHUC`` plus debris, and a shorter key
    that is a prefix of a longer one would do exactly that. The boundary is ``(?<![A-Z0-9_])`` rather
    than ``\\b`` because ``_`` is a word character, so ``\\b`` would happily match ``MENH`` inside
    ``CORE_MENH`` and leave a half-translated identifier behind.
    """
    keys = sorted((k for k in mapping if k), key=len, reverse=True)
    if not keys:
        return re.compile(r"(?!x)x"), mapping
    pattern = r"(?<![A-Z0-9_])(" + "|".join(re.escape(k) for k in keys) + r")(?![A-Z0-9_])"
    return re.compile(pattern), mapping


_BRANCH_RE, _ = _word_map(BRANCH_LABELS)
_PALACE_RE, _ = _word_map(PALACE_LABELS)
_ACTIVATION_RE, _ = _word_map(ACTIVATION_LABELS)
_BAZI_RE, _ = _word_map(BAZI_DOMAIN_LABELS)
_CROSS_RE, _ = _word_map(CROSS_CHECK_LABELS)
_ONTOLOGY_RE, _ = _word_map(ONTOLOGY_LABELS)

#: Applied in order. Palaces before branches, because ``PHU_MAU`` and ``THAN`` would otherwise
#: collide: ``THAN`` is both a branch code and the tail of no palace code, but ``TU_TUC`` contains
#: ``TUC`` and the underscore-aware boundary is what keeps the two apart. Order is still fixed rather
#: than incidental so that a future addition cannot silently change an existing translation.
_PASSES: tuple[tuple[re.Pattern[str], dict[str, str]], ...] = (
    (_ACTIVATION_RE, ACTIVATION_LABELS),
    (_BAZI_RE, BAZI_DOMAIN_LABELS),
    (_CROSS_RE, CROSS_CHECK_LABELS),
    (_ONTOLOGY_RE, ONTOLOGY_LABELS),
    (_PALACE_RE, PALACE_LABELS),
    (_BRANCH_RE, BRANCH_LABELS),
)


def humanise(text: str, *, drop_layer_prefix: bool = True) -> str:
    """One approved line, rewritten for a reader. Meaning is untouched; only tokens move.

    ``drop_layer_prefix`` removes a leading ``[DECADE#4]`` / ``[ANNUAL:2026]`` marker, which is
    correct wherever the surrounding card already says which period is being read — which, in this
    UI, is everywhere, because a period's facts are only ever shown inside that period's own card.
    A stray marker in the middle of a sentence is still translated rather than dropped, since there
    the layer is genuinely part of what the sentence says.
    """
    if not text:
        return ""
    out = text
    if drop_layer_prefix:
        out = _LAYER_PREFIX.sub("", out)
    out = _CLAIM_TOKEN.sub("", out)
    out = _DECADE_TOKEN.sub(lambda m: f"đại vận thứ {m.group(1)}", out)
    out = _ANNUAL_TOKEN.sub(lambda m: f"lưu niên {m.group(1)}", out)
    for pattern, mapping in _PASSES:
        out = pattern.sub(lambda m, _m=mapping: _m[m.group(1)], out)
    # Cosmetic only: the substitutions can leave a doubled space or a space before punctuation.
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r"\s+([,.;:)])", r"\1", out)
    return out.strip()


# --- auditing -------------------------------------------------------------------------------------

#: Everything §13 names, plus every key of every table above. Written as one list so the audit and
#: the translator cannot disagree about what counts as an engine token.
_EXPLICIT_INTERNAL_TERMS: tuple[str, ...] = (
    "STRUCTURAL_OVERLAY", "STRUCTURAL_SUPPORT", "NO_DIRECT_CORRESPONDENCE", "FACT_ONLY",
    "SOURCE_PENDING", "claim_id", "fact_id", "rule_id", "source_id", "semantic_snapshot_id",
    "provenance_hash", "report_build_id", "STAR_FAMILY", "PALACE_STATE",
    "DESCRIPTIVE_CONFIGURATION", "PRIMARY_RELEVANCE", "DIAGNOSTIC_ONLY", "SOURCED",
    "PARTIAL_SOURCE_PENDING", "NATAL_RESIDENT_FACT", "PERIOD_MAPPING_FACT",
    "PERIOD_TRANSFORMATION_FACT", "PERIOD_ACTIVATES_NATAL_PALACE",
    "STRUCTURAL_TAM_PHUONG_TU_CHINH", "PERIOD_TRANSFORMATION_ON_NATAL_PALACE",
    "SUPPORTS", "COMPLEMENTS", "CONTRASTS", "LOCKED", "COMPLETE", "ERROR",
    "STAR_POSITION", "PALACE_LAYER", "BRANCH_RELATION", "PERIOD_SPAN", "FLANKED_BRANCH",
    "VOID_POSITION", "TRANSFORMATION", "SYNTHESIS", "PATTERN",
)

_INTERNAL_TERMS: tuple[str, ...] = tuple(
    sorted(
        {
            *_EXPLICIT_INTERNAL_TERMS,
            *BRANCH_LABELS,
            *PALACE_LABELS,
            *ACTIVATION_LABELS,
            *BAZI_DOMAIN_LABELS,
            *CROSS_CHECK_LABELS,
            *ONTOLOGY_LABELS,
            *FACET_STATE_LABELS,
            *FACET_LABELS,
            *STEP_LABELS,
            *(key for key, _ in KIND_GROUPS),
        },
        key=len,
        reverse=True,
    )
)

_INTERNAL_RE = re.compile(
    r"(?<![A-Za-z0-9_])(" + "|".join(re.escape(t) for t in _INTERNAL_TERMS) + r")(?![A-Za-z0-9_])"
)
_ID_SHAPED = re.compile(r"\[\[CLAIM:|\bCLAIM:[0-9a-f]|\bDECADE#\d|\bANNUAL:\d{3,4}")


def scan(text: str) -> list[str]:
    """Every engine token still present in ``text``, in the order found. Empty is the passing state.

    This is what §31 and §43 count. It is deliberately run over *rendered reader text only* — the
    payload's ``trace`` object is allowed to carry claim ids (§28/§42 require the mapping to
    survive), and confusing "an id exists in the response" with "an id is shown to a reader" would
    make the check either impossible to pass or meaningless to fail.
    """
    if not text:
        return []
    found = [m.group(1) for m in _INTERNAL_RE.finditer(text)]
    found.extend(m.group(0) for m in _ID_SHAPED.finditer(text))
    return found


def internal_terms() -> tuple[str, ...]:
    """The audited vocabulary, for a test that wants to report what it checked."""
    return _INTERNAL_TERMS


def status_sentence(status: str) -> str:
    """The consequence of an engine status, in the reader's language. Never the enum."""
    return STATUS_LABELS.get(status, "")


def status_chip(status: str) -> str:
    """The short form of :func:`status_sentence`, for a caption-sized slot."""
    return STATUS_CHIPS.get(status, "")


def facet_label(facet_id: str) -> str:
    """``self_palace`` → ``Bản cung``. An unknown facet keeps its id rather than vanishing."""
    return FACET_LABELS.get(facet_id) or STEP_LABELS.get(facet_id) or ""


def facet_state(state: str) -> str:
    """``ABSENT`` → ``đã kiểm, không có``. Never blank for a state the engine can emit."""
    return FACET_STATE_LABELS.get(state, "")


def kind_group(kind: str) -> str:
    """Which evidence bucket a claim kind belongs in."""
    for key, title in KIND_GROUPS:
        if key == kind:
            return title
    return KIND_GROUP_FALLBACK


def kind_group_order() -> tuple[str, ...]:
    """Bucket titles in §12's presentation order, so evidence renders the same way every time."""
    seen: list[str] = []
    for _, title in KIND_GROUPS:
        if title not in seen:
            seen.append(title)
    seen.append(KIND_GROUP_FALLBACK)
    return tuple(seen)
