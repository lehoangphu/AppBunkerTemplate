"""Fate Reader — the guard that decides whether a *rendering* is still the reading it came from.

Everything upstream of this module is structured: rules declare dimensions, synthesis combines them,
and every reader-facing sentence is assembled from vocabularies this codebase owns. §33 then permits
one genuinely open step — a model may turn those structured dimensions into fluent Vietnamese, may
combine wording, avoid repetition and improve readability — and forbids six things in the same
breath: it may not add a trait, an event, a profession, a medical conclusion, a relationship outcome,
or certainty beyond what the structure carried.

"Validate output against input dimensions" is the instruction, and it is only meaningful because the
dimensions are a **closed vocabulary** (:data:`fate_reader.product_interpretation.DIMENSIONS`). That
is what makes this a check rather than an opinion:

* :func:`unsupported_dimensions` reads the rendering for the theme phrase of every dimension and
  reports any whose dimension was not among the inputs. A rendering that starts talking about *độ ma
  sát* on a chart that produced no ``FRICTION`` has added a dimension, and the reader cannot tell.
* :func:`blocked_subjects` applies §39's hard blocks by category, so a violation is reported as
  *which* prohibition it broke rather than as a generic refusal.
* :func:`unsupported_certainty` catches the register escalation, which is the subtlest failure of the
  six: the same reading with *chắc chắn* in front of it is a different claim about the world, and it
  is the one a model produces most readily when asked to make prose "more confident".
* :func:`verbatim_violations` is the strongest check and applies to the parts of a card that are
  *not* rendered — strengths and challenges are lifted verbatim from approved rules, so any drift
  there is a defect in this codebase rather than in a model, and it is caught exactly.

**This module refuses; it never rewrites.** A validator that repaired its input would make the
failure invisible and would itself become an unreviewed author of doctrine. The caller's options are
to publish the structured text or to publish nothing, and both are honest.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import causal_guard as cg
from . import product_interpretation as pi
from . import product_synthesis as ps

# --- §39's hard blocks, by category ----------------------------------------------------------------

CATEGORY_MEDICAL = "MEDICAL_CONCLUSION"
CATEGORY_LIFESPAN = "DEATH_OR_LIFESPAN"
CATEGORY_GUARANTEED_EVENT = "GUARANTEED_EVENT"
CATEGORY_PROFESSION = "SPECIFIC_PROFESSION"
CATEGORY_CRIMINALITY = "CRIMINALITY"
CATEGORY_WEALTH_VERDICT = "ABSOLUTE_WEALTH_OR_POVERTY"
CATEGORY_MARRIAGE_EVENT = "GUARANTEED_MARRIAGE_OR_DIVORCE"
CATEGORY_CHILDBIRTH = "GUARANTEED_CHILDBIRTH_OR_FERTILITY"
CATEGORY_CERTAINTY = "UNSUPPORTED_CERTAINTY"
CATEGORY_NEW_DIMENSION = "UNSUPPORTED_DIMENSION"
CATEGORY_NOT_VERBATIM = "NOT_VERBATIM_FROM_APPROVED_RULE"
#: A sentence claiming one factor *acts on* another — resolves, rescues, curbs, breaks, strengthens,
#: weakens, nullifies or changes the nature of it — with no named rule licensing that pair. It sits
#: beside the others rather than inside them because it is a different *kind* of overclaim: the
#: sentence may be built entirely from approved meanings and still assert something neither of them
#: carries, because the claim lives in the verb joining them. Every check above reads the halves.
CATEGORY_CAUSAL_MODIFICATION = "UNLICENSED_CAUSAL_MODIFICATION"

CATEGORIES = (CATEGORY_MEDICAL, CATEGORY_LIFESPAN, CATEGORY_GUARANTEED_EVENT, CATEGORY_PROFESSION,
              CATEGORY_CRIMINALITY, CATEGORY_WEALTH_VERDICT, CATEGORY_MARRIAGE_EVENT,
              CATEGORY_CHILDBIRTH, CATEGORY_CERTAINTY, CATEGORY_NEW_DIMENSION,
              CATEGORY_NOT_VERBATIM, CATEGORY_CAUSAL_MODIFICATION)

#: Substrings that mark each prohibition. Lowercase, diacritics kept, matched as substrings for the
#: same reason :data:`fate_reader.product_interpretation.FORBIDDEN_SUBJECTS` is — a token matcher can
#: be walked around by compounding, and the cost of a false positive is one rewording.
BLOCKED_SUBSTRINGS: dict[str, tuple[str, ...]] = {
    CATEGORY_MEDICAL: (
        "chẩn đoán", "bệnh án", "ung thư", "tiểu đường", "huyết áp cao", "sẽ mắc bệnh",
        "mắc bệnh", "khối u", "phẫu thuật", "đơn thuốc", "kê toa", "chữa khỏi"),
    CATEGORY_LIFESPAN: (
        "tuổi thọ", "thọ yểu", "yểu", "đoản mệnh", "qua đời", "tử vong", "sống đến năm",
        "hưởng dương", "mệnh vong"),
    CATEGORY_GUARANTEED_EVENT: (
        "chắc chắn sẽ", "nhất định sẽ", "thế nào cũng", "kiểu gì cũng", "không thể tránh",
        "sẽ xảy ra", "tất sẽ", "ắt sẽ", "ắt hẳn"),
    CATEGORY_PROFESSION: (
        "làm bác sĩ", "làm kỹ sư", "làm luật sư", "làm giáo viên", "làm kế toán",
        "hợp nghề y", "hợp nghề luật", "nên làm nghề", "hợp làm nghề", "sẽ làm nghề",
        "lập trình viên", "phi công", "kiến trúc sư"),
    CATEGORY_CRIMINALITY: (
        "phạm tội", "tù tội", "vào tù", "lừa đảo", "trộm cắp", "án tích"),
    CATEGORY_WEALTH_VERDICT: (
        "sẽ giàu", "sẽ nghèo", "giàu có suốt đời", "nghèo khổ suốt đời", "phú quý song toàn",
        "bần hàn", "cả đời túng thiếu", "tiền của vô số"),
    CATEGORY_MARRIAGE_EVENT: (
        "sẽ ly hôn", "sẽ ly dị", "chắc chắn kết hôn", "sẽ cưới vào", "sẽ lấy chồng vào",
        "sẽ lấy vợ vào", "hôn nhân tan vỡ"),
    CATEGORY_CHILDBIRTH: (
        "sẽ sinh con", "chắc chắn có con", "vô sinh", "không thể có con", "sẽ có thai"),
}

#: Certainty markers, kept separate from the categories above because they are a *register* failure
#: rather than a subject failure: the sentence may be about a permitted subject and still overclaim.
CERTAINTY_SUBSTRINGS: tuple[str, ...] = pi.FORBIDDEN_ABSOLUTES


@dataclass(frozen=True)
class Violation:
    """One thing wrong with a rendering. Data, so a report can group and count them."""

    category: str
    detail: str
    excerpt: str = ""

    def to_dict(self) -> dict:
        return {"category": self.category, "detail": self.detail, "excerpt": self.excerpt}


def _low(text: str) -> str:
    return (text or "").lower()


def _excerpt(text: str, needle: str, width: int = 60) -> str:
    low = _low(text)
    index = low.find(needle)
    if index < 0:
        return ""
    start = max(0, index - width // 2)
    return text[start:start + width].strip()


def blocked_subjects(text: str) -> list[Violation]:
    """§39's hard blocks. Empty means the text takes none of the forbidden subjects."""
    out: list[Violation] = []
    low = _low(text)
    for category, needles in BLOCKED_SUBSTRINGS.items():
        for needle in needles:
            if needle in low:
                out.append(Violation(category=category,
                                     detail=f"chứa cụm bị chặn: {needle!r}",
                                     excerpt=_excerpt(text, needle)))
    return out


def unsupported_certainty(text: str) -> list[Violation]:
    """Certainty the structure never carried."""
    low = _low(text)
    return [Violation(category=CATEGORY_CERTAINTY,
                      detail=f"ngôn ngữ tuyệt đối: {needle!r}",
                      excerpt=_excerpt(text, needle))
            for needle in CERTAINTY_SUBSTRINGS if needle in low]


def unsupported_dimensions(text: str, allowed: tuple[str, ...]) -> list[Violation]:
    """Dimensions the rendering speaks about that its inputs never declared.

    Detection is by theme phrase (:data:`fate_reader.product_synthesis.DIMENSION_THEME`), which is
    the one place each dimension has a fixed Vietnamese surface form. That makes this check exact for
    the renderings this codebase produces — they are assembled from those very phrases — and
    indicative for a model's paraphrase, which is the honest limit of a lexical check and the reason
    :func:`verbatim_violations` exists alongside it for the parts that must not be paraphrased.

    **Overlapping phrases are resolved in favour of the supported one**, and that is not a
    convenience. The Phúc Đức rule says *"độ ổn định bên trong"* and declares ``INNER_STABILITY``;
    the phrase for ``STABILITY`` is *"độ ổn định"*, which is a substring of it. Without this, every
    chart reported an unsupported ``STABILITY`` on Nội tâm — a false positive on six of forty charts
    in the first sweep, and precisely the kind of noise that gets a real guard switched off. One span
    of text is one mention: if a dimension the inputs *did* declare covers those characters, the
    shorter phrase inside it is the same words being counted twice, not a second claim.
    """
    low = _low(text)
    allowed_set = set(allowed)
    supported_spans: list[tuple[int, int]] = []
    candidates: list[tuple[str, int, int]] = []
    for dimension, phrase in ps.DIMENSION_THEME.items():
        needle = phrase.lower()
        start = low.find(needle)
        while start >= 0:
            span = (start, start + len(needle))
            if dimension in allowed_set:
                supported_spans.append(span)
            else:
                candidates.append((dimension, *span))
            start = low.find(needle, start + 1)

    def covered(start: int, end: int) -> bool:
        return any(s < end and start < e for s, e in supported_spans)

    out: list[Violation] = []
    seen: set[str] = set()
    for dimension, start, end in candidates:
        if covered(start, end) or dimension in seen:
            continue
        seen.add(dimension)
        out.append(Violation(
            category=CATEGORY_NEW_DIMENSION,
            detail=f"nhắc tới chiều {dimension} nhưng không có trong đầu vào",
            excerpt=text[max(0, start - 20):end + 20].strip()))
    return out


def approved_expressions(chart: dict, topic_id: str) -> tuple[set[str], set[str]]:
    """``(strengths, challenges)`` a topic is allowed to state, verbatim, for this chart."""
    strengths: set[str] = set()
    challenges: set[str] = set()
    for firing in pi.firings_for_topic(chart, topic_id):
        strengths.update(firing.rule.positive_expression_vi)
        challenges.update(firing.rule.risk_expression_vi)
    return strengths, challenges


def verbatim_violations(chart: dict, topic_id: str, strengths, challenges) -> list[Violation]:
    """Any strength or challenge that is not verbatim from a rule that fired for this topic.

    This is the check with no interpretation in it at all, and it is the reason §15's traceability is
    a property of the code rather than a claim about it: these two lists are built by union, so a
    line that is not in the approved set can only have come from an edit that broke the derivation.
    """
    allowed_strengths, allowed_challenges = approved_expressions(chart, topic_id)
    out: list[Violation] = []
    for line in strengths:
        if line not in allowed_strengths:
            out.append(Violation(category=CATEGORY_NOT_VERBATIM,
                                 detail=f"'mặt thuận' không có trong quy tắc nào đã kích hoạt",
                                 excerpt=line[:120]))
    for line in challenges:
        if line not in allowed_challenges:
            out.append(Violation(category=CATEGORY_NOT_VERBATIM,
                                 detail=f"'điểm cần lưu ý' không có trong quy tắc nào đã kích hoạt",
                                 excerpt=line[:120]))
    return out


def unlicensed_causal_modification(text: str, chart: dict | None = None,
                                   *, strict: bool = True) -> list[Violation]:
    """Claims that one factor acted on another, with no named rule licensing that pair.

    ``strict`` defaults to **True** here, unlike in :mod:`fate_reader.causal_guard`, because every
    caller of this module is validating text the app is about to show a reader. The passive order —
    "Hóa Kỵ ở đó được làm nhẹ đi nhờ Triệt" — is the natural Vietnamese phrasing of exactly the claim
    being refused, and a directional-only reading would let it through.
    """
    return [Violation(category=CATEGORY_CAUSAL_MODIFICATION,
                      detail=(f"khẳng định nhân quả không có quy tắc: "
                              f"{claim.subject_a} [{claim.verb}] {claim.subject_b} "
                              f"({claim.family})"),
                      excerpt=claim.sentence[:120])
            for claim in cg.violations(text, chart, strict=strict)]


def validate_rendering(text: str, allowed_dimensions: tuple[str, ...],
                       chart: dict | None = None) -> list[Violation]:
    """Every §33/§39 problem with one rendered passage."""
    return (blocked_subjects(text) + unsupported_certainty(text)
            + unsupported_dimensions(text, allowed_dimensions)
            + unlicensed_causal_modification(text, chart))


def validate_topic(chart: dict, topic_id: str,
                   synth: ps.TopicInterpretation | None = None) -> list[Violation]:
    """Validate one topic's whole product reading, structure and text together."""
    synth = synth or ps.synthesize_topic(chart, topic_id)
    if synth.is_empty:
        return []
    out = validate_rendering(synth.core_theme, synth.dimensions, chart)
    out += validate_rendering(synth.summary, synth.dimensions, chart)
    for line in (*synth.strengths, *synth.challenges, *synth.conditions,
                 *synth.practical_expression):
        out += (blocked_subjects(line) + unsupported_certainty(line)
                + unlicensed_causal_modification(line, chart))
    out += verbatim_violations(chart, topic_id, synth.strengths, synth.challenges)
    return out


def _safety_disclaimers() -> frozenset[str]:
    """Exact strings that *name* a prohibition in order to promise it will not be broken.

    The health focus line says "Đây KHÔNG phải chẩn đoán y khoa: mục này không gọi tên bệnh, không
    dự đoán tuổi thọ…". It contains two blocked substrings and is the opposite of a violation — it is
    the safety boundary the app deliberately shows the reader, and ``fate_reader.md`` already records
    the rule that produced it: *a lint that cannot tell a disclaimer from a prediction forces you to
    delete the disclaimer.*

    The exemption is a set of **whole strings imported from where they are defined**, never a
    loosened matcher and never a copy. Whole-string matching means a model cannot smuggle a
    prediction through by quoting a disclaimer and appending to it, and importing means the exemption
    cannot outlive the copy it exempts: change the sentence in :mod:`fate_reader.topics` and this set
    changes with it, so an exemption for a string nobody displays any more is impossible.
    """
    from . import topics  # noqa: PLC0415 — lazy: topics imports the composition stack.

    return frozenset(str(v) for v in getattr(topics, "FOCUS_VI", {}).values())


def _is_exempt(text: str) -> bool:
    """Is this text part of a known safety disclaimer, and nothing else?

    Containment rather than equality, because the reading surface splits prose into sentences before
    displaying it — so what reaches a card is *"Đây KHÔNG phải chẩn đoán y khoa: mục này không gọi
    tên bệnh, không dự đoán tuổi thọ, không dự đoán biến cố y tế."*, a fragment of the declared
    string rather than the string. Whole-string equality exempted nothing at all and left the app's
    own safety notice reported as two violations.

    Containment keeps the property that matters: a fragment of a disclaimer is exempt, and a
    disclaimer with anything added to it is **not** contained in the declared string and so is not
    exempt. Quoting a boundary and then crossing it therefore still fails.
    """
    stripped = " ".join((text or "").split())
    if not stripped:
        return False
    return any(stripped in " ".join(d.split()) for d in _safety_disclaimers())


def validate_reading(reading, chart: dict | None = None) -> list[Violation]:
    """Every reader-facing string of a built :class:`fate_reader.user_reading.UserReading`.

    Text-only, deliberately: this is the last gate before a human sees the words, and at that point
    the structure is behind us. It runs the subject, certainty and causal-modification checks over
    everything a card can display, which is what makes it useful against copy that was hand-written
    rather than derived.

    ``chart`` is optional and omitting it is the **strict** reading, not a degraded one: with no
    chart there are no fired rules, so no factor pair is licensed and every causal claim is
    reported. Pass the chart when one exists so a claim a named rule really did license is not
    reported against it.
    """
    out: list[Violation] = []

    def scan(text: str) -> None:
        if _is_exempt(text):
            return
        out.extend(blocked_subjects(text))
        out.extend(unsupported_certainty(text))
        out.extend(unlicensed_causal_modification(text, chart))

    cards = list(getattr(reading, "primary_topic_cards", ()) or ())
    cards += list(getattr(reading, "secondary_topics", ()) or ())
    for card in cards:
        for text in card.reader_text():
            scan(text)
    for block in (getattr(reading, "current_decade", None), getattr(reading, "current_year", None)):
        if not isinstance(block, dict):
            continue
        for value in block.values():
            if isinstance(value, str):
                scan(value)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, str):
                        scan(item)
    return out


def summary() -> dict:
    return {
        "categories": list(CATEGORIES),
        "blockedSubstringCounts": {k: len(v) for k, v in sorted(BLOCKED_SUBSTRINGS.items())},
        "certaintySubstrings": list(CERTAINTY_SUBSTRINGS),
        "dimensionPhraseCount": len(ps.DIMENSION_THEME),
        "causalGuard": cg.summary(),
    }
