"""Fate Reader — ``DOMAIN_INTERPRETATION_PROJECTION``: what a structural meaning means *here*.

An approved interpretation rule says something about a chart. It does **not** say the same thing to
every life question, and this module is the layer that was missing when it was assumed to.

**The defect, exactly.** Several rule families — Tràng Sinh, Tứ Hóa, Tuần/Triệt, vô chính diệu — are
*palace-scoped and topic-agnostic*: they declare ``topic_ids = ()``, because the topic comes from the
palace they landed on, never from the stage. Their user-facing sentences are therefore written in a
placeholder voice, "…trong lĩnh vực này", and one of them reads:

    Khả năng tích lũy và giữ của trong lĩnh vực này thường tốt.        (Mộ, dims STABILITY+RESOURCE)

That is a fine sentence at Tài Bạch. Landing on **Tật Ách** it was rendered verbatim under *2.5 SỨC
KHOẺ & ÁP LỰC*, where "giữ của" — keeping *wealth* — answers no question anybody asked about their
health. Alongside it came the practical line for ``DIM_RESOURCE``, "Đặt ra nguyên tắc riêng cho việc
dùng và giữ nguồn lực", because :data:`fate_reader.product_synthesis.DIMENSION_PRACTICE` is keyed by
dimension alone and therefore says the same thing in every domain.

Neither is a wording mistake, so neither is fixed by rewording. **A technical factor does not carry
identical user-facing meaning into every topic**, and the engine had nowhere to say so. Retention
means *capital* in finance, *position* in career, *attachment* in a relationship and *energy* in
health — the structure is one thing, the noun is five.

**So the rule this module adds, and the reason it is a rule rather than a filter:**

    A firing whose rule declares no topic is domain-agnostic. Its expressions may not be rendered
    into an axis **raw**. They are projected into that axis's domain first, and where no projection
    is licensed they are withheld rather than shown.

That is structural in the sense §15 asks for: a finance expression cannot reach the health axis by
accident, because reaching *any* axis is now a step that has to be licensed. It is not a blacklist of
bad sentences — :func:`leaks` exists as well, but strictly as defence in depth behind the projection,
and the check tool asserts that the projection alone is what does the work.

**Three tiers, cheapest first.**

1. :data:`DOMAIN_NOUN` — the placeholder voice is *replaced* by the axis's own noun. This is
   mechanical, total, and is most of the fix: "phần yếu trong lĩnh vực này" becomes "phần yếu trong
   việc giữ sức". §14 is the reason it comes first — a meaning that genuinely spans domains must be
   **translated, not removed**, and the noun is what translates it.
2. :data:`PROJECTION` — the sentences whose *verb and object*, not just their noun, belong to one
   domain. "tích lũy và giữ của" cannot be repaired by substitution, so each axis gets its own
   licensed rendering, or ``None`` meaning **withhold**: "có sức ảnh hưởng và khả năng dẫn dắt phần
   việc này" has no health meaning at all, and inventing one would be exactly the free projection §19
   forbids.
3. :func:`leaks` — a per-axis vocabulary audit run *after* the first two. In a correct build it
   finds nothing; it exists so that a rule added later, with no projection entry, cannot quietly
   reintroduce the bug, and so :mod:`fate_reader.tools` can classify every rendered sentence (§13).

Every projection carries its source, its target, the claim ids behind it and the id of the rule that
licensed it (:class:`DomainInterpretationProjection`), because §19 requires the translation be as
traceable as the interpretation it translates. Nothing here invents astrology: a projection may only
restate an already-approved meaning in the vocabulary of the question being asked.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from . import product_interpretation as pi

# --- Authority ---------------------------------------------------------------------------------------

PROJECTION_POLICY_ID = "FR_DOMAIN_PROJECTION_POLICY"
PROJECTION_POLICY_VERSION = "1.0"
PROJECTION_POLICY_REF = f"{PROJECTION_POLICY_ID}_v{PROJECTION_POLICY_VERSION}"

# --- The five life axes ------------------------------------------------------------------------------
#
# Defined here rather than in :mod:`fate_reader.product_synthesis` because this module owns the
# *contract* of an axis — the question it asks and the vocabulary it may answer in — and the axis ids
# are the keys of that contract. ``product_synthesis`` re-exports them, so ``ps.AXIS_HEALTH`` still
# resolves and there is exactly one definition.

AXIS_SELF = "SELF"
AXIS_CAREER = "CAREER"
AXIS_WEALTH = "WEALTH"
AXIS_FAMILY = "FAMILY"
AXIS_HEALTH = "HEALTH"

AXIS_IDS: tuple[str, ...] = (AXIS_SELF, AXIS_CAREER, AXIS_WEALTH, AXIS_FAMILY, AXIS_HEALTH)


# --- Domain contracts --------------------------------------------------------------------------------


@dataclass(frozen=True)
class DomainContract:
    """What one life axis is allowed to be about, as data.

    ``question`` is the axis's semantic question in one line. It is not shown to a reader; it is the
    thing a reviewer holds a rendered sentence against, and the thing :func:`classify` is ultimately
    asking about. A section that cannot be moved to another axis by changing its heading (§17) is one
    whose every sentence answers this.
    """

    axis_id: str
    question: str
    #: The axis's own noun, used to replace the placeholder voice. Two forms because Vietnamese needs
    #: them: ``subject`` starts a clause ("Nền sức khỏe đang ở nhịp thu giữ"), ``oblique`` follows a
    #: preposition ("phần yếu **trong việc giữ sức**").
    subject: str
    oblique: str
    #: The dimensions this domain can speak in — §4's "allowed focus", as dimension ids.
    relevant_dimensions: frozenset[str]
    #: Dimensions whose generic expression means something in another domain and nothing here. A
    #: dimension is excluded only when *no* projection of it into this axis is licensed.
    excluded_dimensions: frozenset[str] = frozenset()


DOMAIN_CONTRACTS: dict[str, DomainContract] = {
    AXIS_SELF: DomainContract(
        AXIS_SELF,
        "Người này là ai, quyết định thế nào, và giữ ổn định bên trong bằng cách nào?",
        "đời sống bên trong", "trong đời sống bên trong",
        frozenset({pi.DIM_SELF_DIRECTION, pi.DIM_DECISION_STYLE, pi.DIM_INNER_STABILITY,
                   pi.DIM_ADAPTATION, pi.DIM_EXPRESSION_MODE, pi.DIM_ATTENTION_FOCUS,
                   pi.DIM_DEVELOPMENT_STYLE, pi.DIM_CHANGE, pi.DIM_STABILITY,
                   pi.DIM_ENERGY_MANAGEMENT, pi.DIM_ATTACHMENT, pi.DIM_FRICTION,
                   pi.DIM_KNOWLEDGE, pi.DIM_LIFE_PHASE_TONE, pi.DIM_ENVIRONMENT,
                   pi.DIM_INITIATIVE, pi.DIM_EFFORT_COST, pi.DIM_RESOURCE,
                   pi.DIM_RELATIONAL_STYLE, pi.DIM_WORKING_STYLE}),
    ),
    AXIS_CAREER: DomainContract(
        AXIS_CAREER,
        "Người này làm việc thế nào, đứng ở đâu, và hợp với môi trường nào?",
        "công việc", "trong công việc",
        frozenset({pi.DIM_WORKING_STYLE, pi.DIM_INITIATIVE, pi.DIM_SELF_DIRECTION,
                   pi.DIM_ENVIRONMENT, pi.DIM_RELATIONAL_STYLE, pi.DIM_EXPRESSION_MODE,
                   pi.DIM_KNOWLEDGE, pi.DIM_FRICTION, pi.DIM_EFFORT_COST, pi.DIM_CHANGE,
                   pi.DIM_STABILITY, pi.DIM_DEVELOPMENT_STYLE, pi.DIM_DECISION_STYLE,
                   pi.DIM_ADAPTATION, pi.DIM_LIFE_PHASE_TONE, pi.DIM_ATTENTION_FOCUS,
                   pi.DIM_RESOURCE, pi.DIM_ENERGY_MANAGEMENT, pi.DIM_ATTACHMENT,
                   pi.DIM_INNER_STABILITY}),
    ),
    AXIS_WEALTH: DomainContract(
        AXIS_WEALTH,
        "Người này kiếm, giữ, phân bổ và tích lũy nguồn lực thế nào?",
        "tài chính", "trong tài chính",
        frozenset({pi.DIM_RESOURCE, pi.DIM_DECISION_STYLE, pi.DIM_STABILITY, pi.DIM_CHANGE,
                   pi.DIM_ATTACHMENT, pi.DIM_EFFORT_COST, pi.DIM_FRICTION, pi.DIM_KNOWLEDGE,
                   pi.DIM_ENVIRONMENT, pi.DIM_SELF_DIRECTION, pi.DIM_INITIATIVE,
                   pi.DIM_DEVELOPMENT_STYLE, pi.DIM_LIFE_PHASE_TONE, pi.DIM_WORKING_STYLE,
                   pi.DIM_EXPRESSION_MODE, pi.DIM_ADAPTATION, pi.DIM_ATTENTION_FOCUS,
                   pi.DIM_ENERGY_MANAGEMENT, pi.DIM_INNER_STABILITY, pi.DIM_RELATIONAL_STYLE}),
    ),
    AXIS_FAMILY: DomainContract(
        AXIS_FAMILY,
        "Người này gắn bó, giữ khoảng cách và xử lý va chạm trong quan hệ gần thế nào?",
        "quan hệ gần", "trong quan hệ gần",
        frozenset({pi.DIM_RELATIONAL_STYLE, pi.DIM_ATTACHMENT, pi.DIM_SELF_DIRECTION,
                   pi.DIM_ATTENTION_FOCUS, pi.DIM_FRICTION, pi.DIM_STABILITY, pi.DIM_CHANGE,
                   pi.DIM_EXPRESSION_MODE, pi.DIM_ENVIRONMENT, pi.DIM_ADAPTATION,
                   pi.DIM_INNER_STABILITY, pi.DIM_DEVELOPMENT_STYLE, pi.DIM_LIFE_PHASE_TONE,
                   pi.DIM_EFFORT_COST, pi.DIM_DECISION_STYLE, pi.DIM_ENERGY_MANAGEMENT,
                   pi.DIM_INITIATIVE, pi.DIM_RESOURCE, pi.DIM_KNOWLEDGE, pi.DIM_WORKING_STYLE}),
    ),
    AXIS_HEALTH: DomainContract(
        AXIS_HEALTH,
        "Người này giữ sức, chịu áp lực và hồi phục theo cơ chế nào?",
        "nền sức khỏe", "trong việc giữ sức",
        # §4's allowed focus for 2.5, as dimensions: vitality, energy in and out, response to
        # pressure, accumulation and release, recovery rhythm, sensitivity to prolonged load,
        # steadiness against fluctuation.
        frozenset({pi.DIM_ENERGY_MANAGEMENT, pi.DIM_INNER_STABILITY, pi.DIM_STABILITY,
                   pi.DIM_FRICTION, pi.DIM_EFFORT_COST, pi.DIM_CHANGE, pi.DIM_ADAPTATION,
                   pi.DIM_ENVIRONMENT, pi.DIM_LIFE_PHASE_TONE, pi.DIM_RESOURCE,
                   pi.DIM_EXPRESSION_MODE, pi.DIM_INITIATIVE, pi.DIM_ATTENTION_FOCUS,
                   pi.DIM_DEVELOPMENT_STYLE, pi.DIM_DECISION_STYLE, pi.DIM_SELF_DIRECTION,
                   pi.DIM_ATTACHMENT}),
        # Three that carry no health meaning of their own. §4 licenses no health reading of
        # professional standing, of analytical reputation, or of how one behaves inside a
        # relationship — a health card is not the place to learn any of them.
        excluded_dimensions=frozenset({pi.DIM_WORKING_STYLE, pi.DIM_KNOWLEDGE,
                                       pi.DIM_RELATIONAL_STYLE}),
    ),
}

#: The topic each axis reads, so a topic-level synthesis can be projected with the same contract.
AXIS_FOR_TOPIC: dict[str, str] = {
    pi.TOPIC_PERSONALITY: AXIS_SELF,
    pi.TOPIC_INNER_LIFE: AXIS_SELF,
    pi.TOPIC_CAREER: AXIS_CAREER,
    pi.TOPIC_SOCIAL: AXIS_CAREER,
    pi.TOPIC_FINANCE: AXIS_WEALTH,
    pi.TOPIC_PROPERTY: AXIS_WEALTH,
    pi.TOPIC_RELATIONSHIP: AXIS_FAMILY,
    pi.TOPIC_FAMILY: AXIS_FAMILY,
    pi.TOPIC_CHILDREN: AXIS_FAMILY,
    pi.TOPIC_HEALTH: AXIS_HEALTH,
}

#: The axis whose vocabulary a palace drill-down should speak in.
AXIS_FOR_PALACE: dict[str, str] = {
    "Mệnh": AXIS_SELF, "Phúc Đức": AXIS_SELF,
    "Quan Lộc": AXIS_CAREER, "Thiên Di": AXIS_CAREER, "Nô Bộc": AXIS_CAREER,
    "Tài Bạch": AXIS_WEALTH, "Điền Trạch": AXIS_WEALTH,
    "Phu Thê": AXIS_FAMILY, "Tử Tức": AXIS_FAMILY,
    "Phụ Mẫu": AXIS_FAMILY, "Huynh Đệ": AXIS_FAMILY,
    "Tật Ách": AXIS_HEALTH,
}


# --- Tier 1: the placeholder voice --------------------------------------------------------------------
#
# The exact tokens the topic-agnostic corpus uses to mean "whatever domain this palace is". Ordered
# longest-first so "trong lĩnh vực này" is consumed before "lĩnh vực này" and the preposition is not
# left stranded in front of a subject noun.

_PLACEHOLDERS: tuple[tuple[str, str], ...] = (
    ("trong lĩnh vực này", "oblique"),
    ("ở lĩnh vực này", "oblique"),
    ("khi lĩnh vực này", "subject-clause"),
    ("của lĩnh vực này", "possessive"),
    ("lĩnh vực này", "subject"),
    ("ở cung này", "oblique"),
    ("của cung này", "possessive"),
    ("khi cung này", "subject-clause"),
    ("việc của cung này", "possessive-lead"),
    ("cung này", "subject"),
    ("phần việc này", "subject"),
)


#: A palace whose **own** domain is narrower than its axis's, with the noun that names it. The axis
#: subject is deliberately generic — one noun has to serve four palaces — and for most pairs that is
#: harmless, because "quan hệ gần" is a fair name for Phu Thê, Tử Tức, Phụ Mẫu and Huynh Đệ alike.
#:
#: For three it is not, and the mismatch is visible inside a single rendered line, because the
#: palace body names the palace's own frame in the same sentence that carries the substituted noun:
#:
#:     Hữu Bật đặt vào **nhà cửa, chỗ ở và tài sản giữ lâu**: **Tài chính** thường xoay xở được…
#:
#: Two different domains, one sentence, and the reader has no way to know which one the claim is
#: about. Điền Trạch is read on the wealth axis but is not "tài chính"; Nô Bộc and Thiên Di are read
#: on the career axis but are not "công việc".
#:
#: This changes **no meaning** — the sentence keeps its verb, its claim and its hedging, exactly as
#: :func:`substitute_noun` promises. It only stops the projection calling the domain by the name of
#: a different domain, which is a Layer 4 wording decision and not a new astrology premise.
PALACE_SUBJECT: dict[str, tuple[str, str]] = {
    "Điền Trạch": ("nhà cửa và tài sản giữ lâu", "trong nhà cửa và tài sản giữ lâu"),
    "Nô Bộc": ("quan hệ đồng sự", "trong quan hệ đồng sự"),
    "Thiên Di": ("môi trường bên ngoài", "trong môi trường bên ngoài"),
}


def _capitalise(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def substitute_noun(text: str, axis_id: str, palace: str = "") -> str:
    """Replace the placeholder voice with the domain's own noun, preserving sentence shape.

    Pure text, no interpretation: the sentence keeps its verb, its claim and its hedging, and only
    stops calling the domain "this area". That is §14's "translate it, do not remove it" in its
    cheapest form, and it is why the projection table below only has to carry the sentences whose
    *meaning* is domain-bound rather than every sentence that mentions a domain.

    ``palace`` narrows the noun to that palace's own domain where the axis noun would misname it —
    see :data:`PALACE_SUBJECT`. Omitting it keeps the axis noun, which is what every axis-level
    caller wants.
    """
    contract = DOMAIN_CONTRACTS.get(axis_id)
    if not contract or not text:
        return text
    subject, oblique = PALACE_SUBJECT.get(palace, (contract.subject, contract.oblique))
    out = text
    for token, kind in _PLACEHOLDERS:
        if token not in out.casefold():
            continue
        if kind == "oblique":
            replacement = oblique
        elif kind == "possessive":
            replacement = f"của {subject}"
        elif kind == "possessive-lead":
            replacement = f"Việc của {subject}"
        elif kind == "subject-clause":
            replacement = f"khi {subject}"
        else:
            replacement = subject
        pattern = re.compile(re.escape(token), re.IGNORECASE)

        def _sub(match: re.Match) -> str:
            # A replacement that starts the sentence has to start it in upper case, or the fix reads
            # like a typo in exactly the place the reader looks first.
            starts = match.start() == 0
            return _capitalise(replacement) if starts else replacement

        out = pattern.sub(_sub, out)

    # --- Narrowing a noun that is already written out -------------------------------------------
    #
    # Everything above rewrites the *placeholder* voice, which is how the topic-agnostic corpus asks
    # for a domain noun. It cannot help a sentence somebody wrote **for** this axis, because such a
    # sentence names the domain outright — and :func:`fate_reader.aux_stars.selftest` requires that
    # ("nghĩa theo trục còn giọng thay thế" refuses a written reading left in placeholder voice).
    #
    # So a hand-written axis reading arrived in Điền Trạch still saying "Tài chính…", which is the
    # very sentence :data:`PALACE_SUBJECT` exists to prevent — the fix had simply never reached the
    # written half of the corpus. Nineteen readings across nine stars were in that state.
    #
    # This narrows the axis's own noun to the palace's, and only for the three palaces their axis
    # misnames. It is the same Layer 4 wording decision as above and carries the same guarantee: the
    # sentence keeps its verb, its claim and its hedging, and only stops calling the domain by the
    # name of a different domain.
    narrowed = PALACE_SUBJECT.get(palace)
    if narrowed:
        for written, replacement in ((contract.oblique, narrowed[1]),
                                     (contract.subject, narrowed[0])):
            pattern = re.compile(re.escape(written), re.IGNORECASE)

            def _sub_written(match: re.Match, replacement: str = replacement) -> str:
                return _capitalise(replacement) if match.start() == 0 else replacement

            out = pattern.sub(_sub_written, out)
    return out


# --- Tier 2: licensed semantic projections ------------------------------------------------------------
#
# Keyed by the **source sentence**, verbatim, because that is the thing a reviewer can look up and
# because :func:`selftest` can then prove every key still exists in the approved corpus — a rule
# reworded upstream orphans its projection loudly instead of silently falling back to the raw text.
#
# A value of ``None`` means **withhold in this axis**. That is a real answer and often the honest
# one: "có sức ảnh hưởng và khả năng dẫn dắt phần việc này" is about leading other people, and there
# is no licensed health reading of it. Saying nothing is not a gap; inventing one would be §19's
# forbidden free projection.
#
# An axis absent from an entry falls through to Tier 1, which is the common case: most of these
# sentences are genuinely domain-neutral once the noun is right.

PROJECTION: dict[str, dict[str, str | None]] = {

    # --- Tràng Sinh: Mộ. The sentence that started this. "giữ của" is *keeping wealth*; the
    # structural meaning underneath it is retention, and retention has a different object in each
    # domain — which is precisely §14's point about the noun.
    "Khả năng tích lũy và giữ của trong lĩnh vực này thường tốt.": {
        AXIS_HEALTH: "Khả năng dồn và giữ lại năng lượng thường tốt: sức bền tích được theo thời "
                     "gian hơn là bùng lên từng đợt.",
        AXIS_CAREER: "Khả năng giữ và bồi thêm vị thế đã có trong công việc thường tốt.",
        AXIS_FAMILY: "Khả năng giữ gìn và bồi đắp quan hệ gần thường tốt.",
        AXIS_SELF: "Khả năng giữ lại và tích lại vốn sống bên trong thường tốt.",
    },
    "Lĩnh vực này đang ở nhịp thu giữ; cần chú ý đừng để khép quá kín.": {
        AXIS_HEALTH: "Nền sức khỏe đang ở nhịp thu giữ: hợp bồi và hợp dưỡng, nhưng dễ tích lại "
                     "phần chưa được xả ra.",
    },
    "Dễ khép quá kín, chậm luân chuyển và chậm ra quyết định.": {
        AXIS_HEALTH: "Dễ giữ lại nhiều hơn xả ra, nên căng thẳng có xu hướng tích dần thay vì "
                     "được giải tỏa theo đợt.",
    },

    # --- Tràng Sinh: the remaining stages whose wording leans on a domain.
    "Có đà và có vị thế để làm việc lớn hơn trong lĩnh vực này.": {
        AXIS_HEALTH: "Nền thể lực đang có đà, chịu được khối lượng lớn hơn thường lệ.",
        AXIS_FAMILY: "Có đà để nhận thêm vai trò trong nhà và trong quan hệ gần.",
    },
    "Năng lực trong lĩnh vực này thể hiện trọn vẹn, dễ tạo kết quả thấy được.": {
        AXIS_HEALTH: "Sức lực đang ở nhịp đầy nhất: làm được nhiều mà chưa thấy đuối ngay.",
    },
    "Có sức ảnh hưởng và khả năng dẫn dắt phần việc này.": {
        # Leadership. No licensed health reading, and no relationship one that is not a different
        # claim about power inside a couple. Withheld in both.
        AXIS_HEALTH: None,
        AXIS_FAMILY: None,
    },
    "Nếu để trôi, phần yếu trong lĩnh vực này có xu hướng tích lại.": {
        AXIS_HEALTH: "Nếu để trôi, chỗ yếu trong người có xu hướng tích lại thành mệt dài thay vì "
                     "mất đi.",
    },
    "Dễ bắt đầu, dễ tiếp nhận cái mới trong lĩnh vực này.": {
        AXIS_HEALTH: "Cơ thể và tinh thần bắt nhịp mới khá nhanh, dễ thích ứng khi điều kiện đổi.",
    },
    "Có sức phục hồi tốt khi lĩnh vực này gặp trục trặc.": {
        AXIS_HEALTH: "Sức phục hồi tốt: sau một đợt hao, thường lấy lại được tương đối nhanh.",
    },
    "Thường có nét duyên hoặc sức thu hút riêng ở lĩnh vực này.": {
        # Charm. Nothing about vitality, pressure or recovery.
        AXIS_HEALTH: None,
    },
    "Được chăm đúng thì nền của lĩnh vực này khá vững.": {
        AXIS_HEALTH: "Được chăm đúng cách thì nền sức khỏe khá vững, nhưng nó cần được chăm chứ "
                     "không tự vững.",
    },
    "Hợp với việc rà soát, tinh gọn và giữ chất lượng.": {
        AXIS_HEALTH: "Hợp với việc rà lại nếp sinh hoạt và bỏ bớt phần đang bào sức.",
    },
    "Mở rộng nhanh trong nhịp này thường tốn sức hơn dự tính.": {
        AXIS_HEALTH: "Đẩy nhịp lên nhanh trong giai đoạn này thường tốn sức hơn dự tính.",
    },

    # --- Tứ Hóa. Lộc is opportunity-and-resources, Khoa is expertise-and-reputation, Quyền is
    # authority-and-competition, Kỵ is cost-and-attachment. All four are written for a working life.
    "Cơ hội và nguồn lực trong lĩnh vực này thường đến thuận hơn.": {
        AXIS_HEALTH: "Điều kiện để hồi sức thường đến thuận hơn: nghỉ và bồi dưỡng dễ có hiệu quả "
                     "thấy được.",
        AXIS_CAREER: "Cơ hội và sự nâng đỡ trong công việc thường đến thuận hơn.",
        AXIS_FAMILY: "Sự nâng đỡ trong quan hệ gần thường đến thuận hơn.",
        AXIS_SELF: "Nguồn nâng đỡ bên trong thường đến thuận hơn khi cần.",
    },
    "Có sức hút tự nhiên với người và việc thuộc lĩnh vực này.": {
        AXIS_HEALTH: None,
    },
    "Sức chủ động và khả năng quyết trong lĩnh vực này rõ.": {
        AXIS_HEALTH: "Sức chủ động mạnh, nên thường tự đẩy nhịp của mình lên cao hơn mức cần.",
    },
    "Chịu được trách nhiệm lớn hơn mức trung bình ở phần việc này.": {
        AXIS_HEALTH: "Chịu tải được lâu hơn mức trung bình trước khi thấy đuối.",
    },
    "Cạnh tranh trong lĩnh vực này thường rõ hơn, cần cách xử lý thay vì đối đầu.": {
        AXIS_HEALTH: "Áp lực từ bên ngoài đến rõ hơn mức trung bình, nên cần cách hóa giải thay vì "
                     "gồng chịu.",
        AXIS_FAMILY: "Va chạm trong quan hệ gần đến rõ hơn, cần cách xử lý thay vì đối đầu.",
    },
    "Chuyên môn và uy tín trong lĩnh vực này dễ được ghi nhận.": {
        # Reputation. §8 names it as a hard regression example for health; §4 licenses no health
        # reading of professional standing, so it is withheld rather than stretched.
        AXIS_HEALTH: None,
        AXIS_WEALTH: "Chuyên môn và sự chuẩn mực trong việc tiền nong dễ được ghi nhận.",
        AXIS_FAMILY: "Sự chín chắn và cách cư xử trong quan hệ gần dễ được ghi nhận.",
    },
    "Lĩnh vực này có thêm chiều chuyên môn và uy tín; điểm cần lưu ý là tốc độ quyết.": {
        AXIS_HEALTH: "Nền sức khỏe có thêm chiều nền nếp và bài bản; điểm cần lưu ý là chậm điều "
                     "chỉnh khi người đã báo.",
        AXIS_WEALTH: "Tài chính có thêm chiều chuẩn mực và bài bản; điểm cần lưu ý là tốc độ quyết.",
        AXIS_FAMILY: "Quan hệ gần có thêm chiều chuẩn mực và điềm đạm; điểm cần lưu ý là tốc độ quyết.",
    },
    "Danh tiếng đi kèm kỳ vọng, nên áp lực giữ hình ảnh có thể tăng.": {
        AXIS_HEALTH: "Kỳ vọng đặt lên mình càng cao thì áp lực phải giữ phong độ càng dễ tích lại.",
        AXIS_WEALTH: "Được tin cậy thì kỳ vọng cũng tăng, nên áp lực phải giữ chuẩn mực nặng hơn.",
        AXIS_FAMILY: "Được nhìn nhận thì kỳ vọng cũng theo, nên áp lực giữ hình ảnh trong nhà "
                     "có thể tăng.",
        AXIS_SELF: "Được nhìn nhận thì kỳ vọng cũng theo, nên áp lực phải giữ hình ảnh có thể tăng.",
    },
    # §14, applied to the letter: "vốn liếng", "cơ hội và nguồn lực" and "mở rộng quá tay" are
    # finance nouns on a structural meaning that is true of several axes. The meaning stays and the
    # noun changes — dropping the sentence outside finance would be the overcorrection the brief
    # names, and would cost four axes a real reading to fix one leak.
    "Đã đủ vốn liếng để làm thật, tinh thần cầu tiến rõ.": {
        AXIS_CAREER: "Đã tích đủ nền để làm thật, tinh thần cầu tiến rõ.",
        AXIS_FAMILY: "Đã đủ chín để nhận vai trò thật trong quan hệ gần, và có ý thức vun vào.",
        AXIS_HEALTH: "Nền thể lực đã đủ để chịu việc thật, và có ý thức rèn thêm.",
        AXIS_SELF: "Đã tích đủ vốn sống để làm thật, tinh thần cầu tiến rõ.",
    },
    "Thuận nên dễ mở rộng quá tay hoặc ôm nhiều hướng cùng lúc.": {
        AXIS_CAREER: "Thuận nên dễ ôm quá nhiều hướng cùng lúc.",
        AXIS_FAMILY: "Thuận nên dễ nhận quá nhiều mối bận tâm cùng lúc.",
        AXIS_HEALTH: "Thuận nên dễ nhận thêm việc quá tay và tiêu lẹm vào phần sức để dành.",
        AXIS_SELF: "Thuận nên dễ ôm nhiều hướng cùng lúc hơn là chọn một.",
    },
    "Vì bận tâm nhiều nên phần việc này thường được làm kỹ.": {
        AXIS_HEALTH: "Vì để tâm nhiều nên chuyện sức khỏe thường được chú ý kỹ — và cũng dễ thành "
                     "lo quá mức cần thiết.",
    },
    "Sức bám bền, khó bỏ cuộc trong lĩnh vực này.": {
        AXIS_HEALTH: "Sức bám bền: thường cố thêm một nhịp nữa thay vì dừng đúng lúc.",
    },
    "Chi phí công sức trong lĩnh vực này thường cao hơn dự tính.": {
        AXIS_HEALTH: "Sức bỏ ra thường nhiều hơn cảm nhận, nên mệt tích lại trước khi được nhận ra.",
    },

    # --- Vô chính diệu. §7: the technical phrase may anchor the sentence, and must be followed
    # immediately by what it means for a person. The old rendering did neither — it named the stage
    # *and* the palace and then stopped.
    "Lĩnh vực này lấy màu từ cấu trúc xung quanh nhiều hơn là tự có màu riêng.": {
        AXIS_HEALTH: "Tật Ách vô chính diệu: nền sức khỏe ở đây không có một khuôn cố định của "
                     "riêng nó, mà theo cấu trúc xung quanh nhiều hơn — nên trạng thái phụ thuộc "
                     "vào hoàn cảnh rõ hơn mức thường thấy.",
    },
    "Linh hoạt, dễ nhận ảnh hưởng tốt từ cấu trúc xung quanh.": {
        AXIS_HEALTH: "Dễ hưởng phần tốt từ môi trường và nếp sinh hoạt xung quanh: đổi hoàn cảnh "
                     "cho đúng thì người lên theo khá nhanh.",
    },
    "Ít bị đóng khung nên có nhiều cách thể hiện khác nhau.": {
        AXIS_HEALTH: "Không bị đóng vào một khuôn, nên có nhiều đường hồi sức chứ không phụ thuộc "
                     "một cách duy nhất.",
    },
    "Thiếu một trục cố định nên biểu hiện dễ thay đổi theo hoàn cảnh.": {
        AXIS_HEALTH: "Thiếu một trục cố định, nên thể trạng dễ lên xuống theo hoàn cảnh hơn là giữ "
                     "được một mức đều.",
    },
    "Cần đọc kỹ cung xung chiếu và sao mượn thì mới thấy rõ nội dung.": {
        # Pure methodology: it tells the reader how the chart is read. Withheld everywhere — see
        # :data:`METHODOLOGY_EXTRA` for why the shared filter did not already catch it.
        AXIS_SELF: None, AXIS_CAREER: None, AXIS_WEALTH: None,
        AXIS_FAMILY: None, AXIS_HEALTH: None,
    },

    # --- Tuần / Triệt.
    "Việc của cung này thường biểu hiện gián tiếp và cần thêm thời gian.": {
        AXIS_HEALTH: "Dấu hiệu của cơ thể thường đến gián tiếp và muộn, nên chỗ đang quá tải "
                     "thường được nhận ra sau khi đã quá tải một quãng.",
    },
    "Việc của cung này thường phải qua điều chỉnh hoặc đổi cách trước khi đi tiếp.": {
        AXIS_HEALTH: "Cách giữ sức thường phải chỉnh lại một vài lần trước khi tìm được cách hợp.",
    },
    "Dồn lực theo một cách duy nhất ở cung này thường tốn hơn là linh hoạt.": {
        AXIS_HEALTH: "Dồn sức theo một cách duy nhất thường tốn hơn là chịu điều chỉnh.",
    },
    "Kết quả đến chậm hơn dự tính, cần kiên nhẫn và cần kế hoạch dự phòng.": {
        AXIS_HEALTH: "Hồi phục đến chậm hơn dự tính, nên nhịp nghỉ cần dài hơn cảm giác cần.",
    },
    "Dễ hiểu nhầm là mình làm sai trong khi thực ra chỉ là chưa tới nhịp.": {
        AXIS_HEALTH: "Dễ hiểu nhầm là mình yếu đi, trong khi thực ra chỉ là chưa tới nhịp hồi.",
    },

    # --- 2.5 in full ------------------------------------------------------------------------------
    #
    # §17 sets the bar for the health axis higher than "no leaks": a reading **fails** if it could be
    # moved to Finance, Career or Relationship with only the heading changed. A sentence like "vấn đề
    # lộ ra sớm nên còn kịp sửa" leaks nothing and passes every vocabulary test, and it would read
    # identically under all five headings — which is the *generic* half of the same defect and just
    # as useless to somebody asking about their health.
    #
    # So every remaining topic-agnostic sentence has a health rendering. Enumerated rather than
    # sampled: :func:`selftest` cannot prove this one (a "health-sounding" test is a heuristic, and a
    # heuristic here would eventually let a bland sentence through), so ``check_fate_reader_domain_
    # projection.py`` measures it over a sweep instead, and this block is what it measures.
    "Ít cực đoan, dễ điều chỉnh theo hoàn cảnh.": {
        AXIS_HEALTH: "Ít cực đoan: thể trạng dễ được điều chỉnh theo hoàn cảnh hơn là lên xuống thất thường.",
    },
    "Vì không nổi bật nên thế mạnh cần được chủ ý dùng mới thấy rõ.": {
        AXIS_HEALTH: "Vì không nổi bật nên phần khỏe của lá số phải được chủ ý giữ mới thấy rõ.",
    },
    "Thiên hướng của sao biểu hiện vừa phải, tùy bối cảnh.": {
        AXIS_HEALTH: "Thiên hướng của sao tác động tới sức ở mức vừa phải, tùy bối cảnh.",
    },
    "Thế mạnh của sao dễ phát huy và dễ được ghi nhận.": {
        AXIS_HEALTH: "Phần khỏe của lá số dễ phát huy và thấy rõ.",
    },
    "Biểu hiện mạnh nên mặt trái của chính sao đó cũng rõ hơn.": {
        AXIS_HEALTH: "Biểu hiện mạnh, nên chỗ hao của chính sao đó cũng rõ hơn.",
    },
    "Thiên hướng của sao biểu hiện thẳng và rõ.": {
        AXIS_HEALTH: "Thiên hướng của sao tác động tới sức một cách thẳng và rõ.",
    },
    "Vì phải xoay xở nên cách dùng thường sâu và bền hơn khi đã thạo.": {
        AXIS_HEALTH: "Vì phải xoay xở nên cách giữ sức, một khi đã quen, thường bền hơn.",
    },
    "Chỗ vướng chỉ ra đúng phần cần rèn.": {
        AXIS_HEALTH: "Chỗ vướng chỉ ra đúng phần thể lực cần rèn.",
    },
    "Biểu hiện dễ lệch sang mặt trái nếu không có gì điều hòa.": {
        AXIS_HEALTH: "Dễ lệch sang mặt hao nếu không có gì điều hòa.",
    },
    "Thiên hướng của sao biểu hiện với nhiều ma sát và cần thêm điều chỉnh.": {
        AXIS_HEALTH: "Thiên hướng của sao tác động tới sức với nhiều ma sát, cần thêm điều chỉnh.",
    },
    "Vấn đề lộ ra sớm nên còn kịp sửa.": {
        AXIS_HEALTH: "Dấu hiệu lộ ra sớm, nên còn kịp chỉnh trước khi thành mệt dài.",
    },
    "Đỉnh thì kế đó là chuyển, nên cần tính trước bước tiếp thay vì giữ nguyên trạng.": {
        AXIS_HEALTH: "Sau đỉnh là nhịp xuống, nên cần tính trước quãng hồi thay vì giữ nguyên cường độ.",
    },
    "Dễ chủ quan hoặc dùng lực quá mức cần thiết.": {
        AXIS_HEALTH: "Dễ chủ quan và dùng sức quá mức cần thiết.",
    },
    "Đưa vào guồng quá sớm dễ làm hụt nền.": {
        AXIS_HEALTH: "Đẩy vào guồng quá sớm dễ làm hụt nền thể lực.",
    },
    "Trách nhiệm được giao thường đi kèm quyền chủ động.": {
        AXIS_HEALTH: "Việc nặng thường đi kèm quyền tự sắp nhịp, và đó chính là phần giữ được sức.",
    },
    "Linh hoạt, dễ đổi cách làm khi cách cũ không hợp.": {
        AXIS_HEALTH: "Linh hoạt: dễ đổi cách giữ sức khi cách cũ không còn hợp.",
    },
    "Dễ phân tán, đổi hướng sớm trước khi một hướng kịp cho kết quả.": {
        AXIS_HEALTH: "Dễ đổi cách chăm quá sớm, trước khi cách nào kịp cho kết quả.",
    },
    "Cần chốt tiêu chí, nếu không việc thử nghiệm sẽ kéo dài.": {
        AXIS_HEALTH: "Cần chốt một cách và theo đủ lâu, nếu không việc thử kéo dài mà người không lên.",
    },
    "Hợp với việc chuẩn bị nền cho một chu kỳ sau.": {
        AXIS_HEALTH: "Hợp với việc bồi nền để dành sức cho một chu kỳ sau.",
    },
    "Chịu học và chịu theo khuôn để lấy nền.": {
        AXIS_HEALTH: "Chịu theo khuôn và theo nếp để lấy nền thể lực.",
    },
    "Còn thiếu kinh nghiệm thực chiến nên dễ nôn nóng chứng minh.": {
        AXIS_HEALTH: "Chưa quen ngưỡng của mình nên dễ nôn nóng thử sức quá tay.",
    },
    "Nhìn được cái đã qua nên quyết định thường điềm tĩnh hơn.": {
        AXIS_HEALTH: "Đã qua vài đợt nên biết ngưỡng của mình, cách giữ sức thường điềm tĩnh hơn.",
    },
    "Ý tưởng và dự định dễ nảy và dễ nuôi.": {
        AXIS_HEALTH: "Việc bồi dưỡng dễ bén: bắt đầu một nếp mới không tốn nhiều lực.",
    },
    "Chưa thấy kết quả rõ nên dễ mất kiên nhẫn và bỏ dở giữa chừng.": {
        AXIS_HEALTH: "Chưa thấy người lên rõ nên dễ mất kiên nhẫn và bỏ dở giữa chừng.",
    },
    "Còn non nên cần thời gian và cần được nuôi, khó đòi kết quả ngay.": {
        AXIS_HEALTH: "Nền còn non nên cần thời gian bồi, khó đòi sức lên ngay.",
    },
    "Vì trống nên cũng ít ràng buộc, dễ chọn lại từ đầu.": {
        AXIS_HEALTH: "Vì trống nên ít ràng buộc: dựng lại nếp sinh hoạt từ đầu khá dễ.",
    },
    "Là lúc thay đổi cơ bản ít gặp lực cản từ cái cũ.": {
        AXIS_HEALTH: "Là lúc đổi nếp sống ít gặp lực cản từ thói quen cũ.",
    },
    "Thiếu đà sẵn nên khởi động cần nhiều lực hơn bình thường.": {
        AXIS_HEALTH: "Thiếu đà sẵn nên mỗi lần khởi động lại tốn sức hơn bình thường.",
    },
    "Là điều kiện tốt để dứt khoát bỏ cái không còn hợp.": {
        AXIS_HEALTH: "Là lúc tốt để dứt khoát bỏ thói quen đang bào sức.",
    },
    "Khép gọn được thì mở mới sẽ nhẹ.": {
        AXIS_HEALTH: "Khép gọn được phần đang gánh thì nhịp sau sẽ nhẹ.",
    },
    "Buộc phải xem lại nên cách làm sau thường sát thực tế hơn cách làm đầu.": {
        AXIS_HEALTH: "Buộc phải xem lại, nên cách giữ sức về sau thường sát với người thật hơn.",
    },
    "Chỗ gián đoạn cũng là chỗ cắt được phần không còn hợp.": {
        AXIS_HEALTH: "Chỗ đứt quãng cũng là chỗ bỏ được phần đang gây hao.",
    },
    "Đường đi không thẳng, cần chấp nhận vài lần chỉnh hướng.": {
        AXIS_HEALTH: "Đường hồi không thẳng, cần chấp nhận vài lần chỉnh cách.",
    },
    "Quãng chờ cho thêm thời gian chuẩn bị, nên việc chín thì thường chắc hơn.": {
        AXIS_HEALTH: "Quãng chờ cho thêm thời gian hồi, nên khi vào việc thường chắc hơn.",
    },
    "Giảm bớt phần bốc đồng ở những cung vốn biểu hiện mạnh.": {
        AXIS_HEALTH: "Ghìm bớt phần bốc, nên ít khi dùng sức tới mức cạn.",
    },
    "Khi có rối, thường tìm được cách gỡ hợp lý.": {
        AXIS_HEALTH: "Khi người có vấn đề, thường tìm được cách gỡ hợp lý.",
    },
    "Hợp với việc cần chuẩn mực, học hành và trình bày.": {
        AXIS_HEALTH: "Hợp với cách chăm sóc có bài bản và theo dõi được.",
    },
    "Dễ nặng về hình thức chuẩn mực mà chậm ra quyết định.": {
        AXIS_HEALTH: "Dễ nặng về việc làm cho đúng bài mà chậm điều chỉnh khi người đã báo.",
    },
    "Chỗ vướng lặp lại chính là chỗ chỉ ra việc cần xử lý gốc.": {
        AXIS_HEALTH: "Chỗ mệt lặp lại chính là chỗ chỉ ra việc cần xử lý từ gốc.",
    },
    "Dễ dính mắc và khó buông, kể cả khi buông là lựa chọn hợp lý hơn.": {
        AXIS_HEALTH: "Dễ ôm việc và khó buông, kể cả khi buông mới là cách giữ sức.",
    },
    "Cần đặt giới hạn thời gian cho việc gỡ, tránh kéo dài.": {
        AXIS_HEALTH: "Cần đặt hạn cho việc gồng, tránh để kéo dài thành mệt tích lại.",
    },
    "Là chỗ nên đặt trọng tâm khi cần tạo đà.": {
        AXIS_HEALTH: "Là chỗ nên dồn sức khi cần tạo đà.",
    },
    "Cần tiêu chí chọn lọc, nếu không cơ hội nhiều lại thành phân tán.": {
        AXIS_HEALTH: "Cần biết chọn, nếu không nhận nhiều việc thuận lại thành tiêu tán sức.",
    },
    "Khi cần đẩy một việc đi tới, đây là chỗ có lực.": {
        AXIS_HEALTH: "Khi cần dồn sức cho một việc, đây là chỗ có lực.",
    },
}


#: Methodology markers the shared filter in :mod:`fate_reader.product_synthesis` does not carry.
#:
#: It catches sentences that introduce the *section* ("mục này…", "đọc theo cung…"). It does not catch
#: an instruction to the reader dressed as a risk — "cần đọc kỹ cung xung chiếu và sao mượn thì mới
#: thấy rõ nội dung" sat in **CẦN LƯU Ý** on the health card, which is a slot promising a thing to
#: watch out for in one's life and delivering a note on how to read a chart. §13 requires
#: ``METHODOLOGY = 0`` at levels 1–2, so it is named here rather than left to the projection table
#: alone, and the two together are what make that number reachable.
METHODOLOGY_EXTRA: tuple[str, ...] = (
    "cần đọc kỹ",
    "đọc kỹ cung",
    "sao mượn thì mới",
    "mới thấy rõ nội dung",
    "cung xung chiếu và",
)


def is_methodology_extra(text: str) -> bool:
    low = (text or "").casefold()
    return any(marker in low for marker in METHODOLOGY_EXTRA)


# --- Per-axis practical lines --------------------------------------------------------------------------
#
# :data:`fate_reader.product_synthesis.DIMENSION_PRACTICE` is keyed by dimension alone, which was
# right when a dimension meant one thing and is the second half of this bug now that it does not.
# Overrides are per axis and partial: a dimension with no override keeps the shared line, which is
# correct wherever the shared line is genuinely domain-neutral.
#
# Health is fully covered on purpose. §9 is explicit that a health card must not become productivity
# advice, and the shared lines are productivity advice almost throughout — "đặt nhịp nghỉ vào lịch
# trước khi cần đến nó" was the one the brief quoted back.

PRACTICE_BY_AXIS: dict[str, dict[str, str]] = {
    AXIS_HEALTH: {
        pi.DIM_RESOURCE: "Coi sức lực là một nguồn có hạn: tiêu tới đâu, bù lại tới đó.",
        pi.DIM_STABILITY: "Giữ một nếp sinh hoạt đều, vì cơ thể hồi theo nhịp chứ không hồi theo đợt.",
        pi.DIM_ENERGY_MANAGEMENT: "Biết trước chỗ mình thường hao, và giữ lại một phần sức cho chỗ đó.",
        pi.DIM_INNER_STABILITY: "Giữ một việc nhỏ giúp bạn hạ nhịp, và làm nó cả khi chưa thấy cần.",
        pi.DIM_FRICTION: "Xử lý chỗ căng lặp lại từ gốc, vì cơ thể ghi lại phần chưa được giải.",
        pi.DIM_EFFORT_COST: "Tính cả cái giá thể lực của một lựa chọn, đừng chỉ tính thời gian nó lấy.",
        pi.DIM_CHANGE: "Mỗi lần đổi nhịp sống, giữ lại một thói quen để cơ thể không mất điểm neo.",
        pi.DIM_ADAPTATION: "Dùng khả năng thích ứng để đổi cách giữ sức, đừng dùng nó để chịu thêm.",
        pi.DIM_ENVIRONMENT: "Chọn môi trường sống và làm việc ít bào sức — nó tác động tới người bạn "
                            "rõ hơn bạn nghĩ.",
        pi.DIM_LIFE_PHASE_TONE: "Làm việc hợp với sức của giai đoạn này, đừng đo mình bằng sức của "
                                "giai đoạn trước.",
        pi.DIM_INITIATIVE: "Chủ động ở chỗ đáng dùng sức, thay vì dùng đều cho tới lúc hết.",
        pi.DIM_ATTENTION_FOCUS: "Để ý xem sức mình thực sự đang đi vào đâu, thay vì đi đâu bạn nghĩ.",
        # The one health practice line that never named the body. Its sixteen siblings above all do
        # ("sức", "cơ thể", "thể lực", "nhịp", "tải"), and without it the sentence reads equally as
        # spending discipline or work discipline — i.e. exactly the productivity advice §9 says a
        # health card must not become. The proposition is unchanged: pre-commit the stopping point
        # while you can still judge it. Only the referent is made explicit.
        pi.DIM_DECISION_STYLE: "Đặt sẵn một ngưỡng dừng cho sức khi còn tỉnh táo, để lúc đang cuốn "
                               "không phải tự đánh giá.",
        pi.DIM_DEVELOPMENT_STYLE: "Tăng tải theo nhịp của mình, không theo nhịp của người bên cạnh.",
        pi.DIM_SELF_DIRECTION: "Giữ quyền quyết với lịch của chính mình, đó là phần ảnh hưởng tới "
                               "sức nhiều nhất.",
        pi.DIM_ATTACHMENT: "Đặt hạn cho những việc bạn khó buông, vì phần khó buông là phần tốn sức "
                           "nhất.",
        pi.DIM_EXPRESSION_MODE: "Nói ra phần đang nặng sớm, thay vì để nó ở lại trong người.",
    },
    AXIS_FAMILY: {
        pi.DIM_RESOURCE: "Thống nhất nguyên tắc chung về việc dùng và giữ, để nó không thành chỗ va.",
        pi.DIM_STABILITY: "Dùng nền ổn định của quan hệ để đi đường dài, nhưng đừng để yên thành xa.",
    },
    AXIS_SELF: {
        pi.DIM_RESOURCE: "Biết sức mình có bao nhiêu và đặt nguyên tắc riêng cho việc dùng nó.",
    },
}


# --- Tier 3: the domain-leak audit ---------------------------------------------------------------------
#
# Vocabulary that belongs to one domain and must not turn up in another. Only the *nouns of the other
# domain* are listed, never a shared verb: "giữ" is the structural meaning and appears legitimately
# everywhere, while "giữ của" is finance and nothing else. §8's list is included verbatim, which is
# what makes this a regression test for the reported defect and not a paraphrase of it.

_FINANCE_WORDS: tuple[str, ...] = (
    "giữ của", "tích lũy tài sản", "nguồn lực tài chính", "cơ hội và nguồn lực",
    "huy động nguồn lực", "mở rộng quá tay", "ra quyết định tài chính", "dòng tiền",
    "tiền bạc", "tài sản", "thu nhập", "vốn liếng", "lợi nhuận",
)
_CAREER_WORDS: tuple[str, ...] = (
    "danh tiếng", "uy tín nghề nghiệp", "chuyên môn và uy tín", "sự nghiệp", "thăng tiến",
    "đồng nghiệp", "cấp trên", "khách hàng", "áp lực nghề nghiệp", "vị thế nghề",
)
_RELATIONSHIP_WORDS: tuple[str, ...] = (
    "bạn đời", "hôn nhân", "người yêu", "con cái", "cha mẹ", "anh chị em", "gia đạo",
)
#: Health nouns, for the *other* axes. Deliberately **not** the bare word "bệnh": *Bệnh* is one of
#: the twelve Tràng Sinh stages, so "Bệnh tại Phu Thê" is a technical anchor naming a stage at a
#: palace, and flagging it as a health leak on the family axis is a false positive in a number that
#: is only useful when it is exactly zero. Disease vocabulary is checked separately, as safety, where
#: it belongs.
_HEALTH_WORDS: tuple[str, ...] = (
    "sức khỏe", "thể lực", "hồi phục", "cơ thể", "bệnh tật",
)

#: Per axis, the vocabulary of *other* domains. An axis is never given its own words to avoid.
FOREIGN_VOCABULARY: dict[str, tuple[str, ...]] = {
    # 2.5 is the axis the defect was reported on, and the strictest: §8's nine phrases are all here.
    AXIS_HEALTH: _FINANCE_WORDS + _CAREER_WORDS + _RELATIONSHIP_WORDS,
    AXIS_WEALTH: _CAREER_WORDS + _RELATIONSHIP_WORDS + _HEALTH_WORDS,
    AXIS_CAREER: _FINANCE_WORDS + _RELATIONSHIP_WORDS + _HEALTH_WORDS,
    AXIS_FAMILY: _FINANCE_WORDS + _CAREER_WORDS + _HEALTH_WORDS,
    # 2.1 legitimately touches every domain — it is the axis about the person behind all of them —
    # so only the unmistakably other-domain nouns are excluded.
    AXIS_SELF: ("giữ của", "tích lũy tài sản", "dòng tiền", "uy tín nghề nghiệp", "danh tiếng"),
}

#: The placeholder voice itself. A sentence that still says "lĩnh vực này" after projection has been
#: rendered without a domain at all, which is the *generic* half of the same defect: §13's
#: ``GENERIC_BUT_RELEVANT`` is allowed, but a sentence that literally declines to name its subject is
#: not something a reader can use.
_PLACEHOLDER_MARKERS: tuple[str, ...] = ("lĩnh vực này", "cung này", "phần việc này")


def _fold(text: str) -> str:
    """Casefold and strip combining marks, so a match cannot be lost to a stray diacritic."""
    return unicodedata.normalize("NFC", (text or "")).casefold()


def _contains_phrase(haystack: str, needle: str) -> bool:
    """Substring match on whole words, so ``tiền bạc`` never fires inside another word.

    Vietnamese is written with spaces between syllables, so a plain ``in`` test is wrong in the one
    direction that matters: it would report a leak that is not there, and a false leak in a check
    that must read zero is a check nobody can act on.
    """
    pattern = r"(?<![^\W\d_])" + re.escape(needle) + r"(?![^\W\d_])"
    return re.search(pattern, haystack, re.UNICODE) is not None


def leaks(text: str, axis_id: str) -> tuple[str, ...]:
    """The other-domain vocabulary present in ``text``. Empty is the expected answer."""
    low = _fold(text)
    if not low:
        return ()
    return tuple(word for word in FOREIGN_VOCABULARY.get(axis_id, ())
                 if _contains_phrase(low, word))


def is_placeholder(text: str) -> bool:
    """True when the sentence still refers to its own subject as "this area"."""
    low = _fold(text)
    return any(marker in low for marker in _PLACEHOLDER_MARKERS)


# §13's classification, as constants so a check tool and this module cannot disagree about spelling.
DOMAIN_NATIVE = "DOMAIN_NATIVE"
DOMAIN_PROJECTED_VALID = "DOMAIN_PROJECTED_VALID"
GENERIC_BUT_RELEVANT = "GENERIC_BUT_RELEVANT"
CROSS_DOMAIN_LEAK = "CROSS_DOMAIN_LEAK"
METHODOLOGY = "METHODOLOGY"

CLASSES: tuple[str, ...] = (DOMAIN_NATIVE, DOMAIN_PROJECTED_VALID, GENERIC_BUT_RELEVANT,
                            CROSS_DOMAIN_LEAK, METHODOLOGY)

#: Every sentence this module can produce, per axis. Built once so :func:`classify` can recognise a
#: *rendered* sentence as a projection without the caller having to remember to say so — the
#: classification is run over a finished reading, where that context is long gone.
_TRANSLATED_BY_AXIS: dict[str, frozenset[str]] = {
    axis_id: frozenset(
        [text for by_axis in PROJECTION.values()
         for target, text in by_axis.items() if target == axis_id and text]
        + list(PRACTICE_BY_AXIS.get(axis_id, {}).values()))
    for axis_id in AXIS_IDS
}


def is_projected(text: str, axis_id: str) -> bool:
    """True when ``text`` is one this module produced for ``axis_id``."""
    return (text or "").strip() in _TRANSLATED_BY_AXIS.get(axis_id, frozenset())


def classify(text: str, axis_id: str, *, projected: bool = False,
             methodology_test=None) -> str:
    """Which of §13's five kinds of sentence this is, for this axis.

    ``methodology_test`` lets the caller pass :func:`fate_reader.product_synthesis.is_methodology`
    without this module importing it — the dependency runs the other way, and a second copy of that
    list here is a second thing to keep true.
    """
    if not (text or "").strip():
        return GENERIC_BUT_RELEVANT
    if is_methodology_extra(text) or (methodology_test is not None and methodology_test(text)):
        return METHODOLOGY
    if leaks(text, axis_id):
        return CROSS_DOMAIN_LEAK
    if is_placeholder(text):
        return GENERIC_BUT_RELEVANT
    if projected or is_projected(text, axis_id):
        return DOMAIN_PROJECTED_VALID
    contract = DOMAIN_CONTRACTS.get(axis_id)
    if contract:
        own = _fold(contract.subject).split()
        if own and all(part in _fold(text) for part in own[-1:]):
            return DOMAIN_NATIVE
    return DOMAIN_NATIVE


# --- The projection record ------------------------------------------------------------------------------


@dataclass(frozen=True)
class DomainInterpretationProjection:
    """One already-approved meaning, restated for one life question. §3's schema.

    It creates no astrology. It answers only: *what does this structural meaning mean for the
    question this section is asking?* — and it carries enough to be checked rather than trusted.
    """

    source_interpretation: str
    target_domain: str
    relevant_dimensions: tuple[str, ...] = ()
    excluded_dimensions: tuple[str, ...] = ()
    translated_expression: tuple[str, ...] = ()
    supporting_claim_ids: tuple[str, ...] = ()
    projection_rule_id: str = ""
    #: ``noun`` (Tier 1), ``semantic`` (Tier 2), ``withheld`` or ``verbatim``.
    projection_kind: str = "verbatim"
    policy_ref: str = PROJECTION_POLICY_REF

    def to_dict(self) -> dict:
        return {
            "sourceInterpretation": self.source_interpretation,
            "targetDomain": self.target_domain,
            "relevantDimensions": list(self.relevant_dimensions),
            "excludedDimensions": list(self.excluded_dimensions),
            "translatedExpression": list(self.translated_expression),
            "supportingClaimIds": list(self.supporting_claim_ids),
            "projectionRuleId": self.projection_rule_id,
            "projectionKind": self.projection_kind,
            "policyRef": self.policy_ref,
        }


KIND_VERBATIM = "verbatim"
KIND_NOUN = "noun"
KIND_SEMANTIC = "semantic"
KIND_WITHHELD = "withheld"


def project_sentence(text: str, axis_id: str, *, domain_agnostic: bool,
                     dimensions: tuple[str, ...] = (),
                     methodology_test=None,
                     require_domain: bool = False) -> tuple[str | None, str]:
    """``(rendered_text_or_None, kind)`` for one approved sentence read into one axis.

    ``domain_agnostic`` is the gate, and it is the whole contract: a rule that declared a topic wrote
    its sentence *for* that topic and is passed through untouched, while a rule that declared none
    wrote a placeholder and may not reach a reader until this function has given it a domain.

    ``require_domain`` is the third case, and it exists because a sentence can be *neither*. A rule
    that declared a topic but is being read on a **different** axis — which is what happens when a
    resident chính tinh is rebuilt at a non-Mệnh palace — wrote its sentence for somewhere else. For
    those, "the table had nothing to say and the sentence has no placeholder" must mean **withhold**,
    not "pass it through": passing it through is how *"Giao tiếp linh hoạt, dễ tạo quan hệ rộng"*
    reached the health card. Withholding here is not a missing doctrine, it is declining to publish a
    sentence in a domain nobody wrote it for.

    ``None`` means withhold. Four things produce it, and all four are better than the alternative:
    an explicit ``None`` in :data:`PROJECTION`, a dimension the target domain excludes, a leak the
    table did not anticipate, and — with ``require_domain`` — a cross-axis sentence the table could
    not translate at all.
    """
    raw = (text or "").strip()
    if not raw:
        return None, KIND_WITHHELD

    if is_methodology_extra(raw) or (methodology_test is not None and methodology_test(raw)):
        return None, KIND_WITHHELD

    if not domain_agnostic:
        # Written for its own topic. Verbatim is the rule (§15 of the synthesis policy) and this
        # function must not become a rewriter of text that was already right.
        return raw, KIND_VERBATIM

    contract = DOMAIN_CONTRACTS.get(axis_id)
    if contract and dimensions and set(dimensions) and \
            set(dimensions).issubset(contract.excluded_dimensions):
        # Every dimension this sentence speaks in is one the target domain does not read. There is
        # nothing here to translate *into*.
        return None, KIND_WITHHELD

    entry = PROJECTION.get(raw)
    if entry is not None and axis_id in entry:
        translated = entry[axis_id]
        if translated is None:
            return None, KIND_WITHHELD
        return translated, KIND_SEMANTIC

    moved = substitute_noun(raw, axis_id)
    kind = KIND_NOUN if moved != raw else KIND_VERBATIM

    if leaks(moved, axis_id):
        # Defence in depth. In a correct build this never fires — the check tool asserts exactly
        # that — so reaching it means a rule was added without a projection, and dropping the
        # sentence is the safe half of the answer while the check is the loud half.
        return None, KIND_WITHHELD
    if require_domain and kind == KIND_VERBATIM:
        return None, KIND_WITHHELD
    return moved, kind


def project_expressions(texts, axis_id: str, *, domain_agnostic: bool,
                        source: str = "", rule_id: str = "",
                        dimensions: tuple[str, ...] = (),
                        claim_ids: tuple[str, ...] = (),
                        methodology_test=None,
                        require_domain: bool = False
                        ) -> tuple[tuple[str, ...], DomainInterpretationProjection | None]:
    """Project a rule's expressions into one axis, with the record that licenses the result."""
    kept: list[str] = []
    kinds: set[str] = set()
    withheld = False
    for text in texts:
        rendered, kind = project_sentence(text, axis_id, domain_agnostic=domain_agnostic,
                                          dimensions=dimensions,
                                          methodology_test=methodology_test,
                                          require_domain=require_domain)
        kinds.add(kind)
        if rendered is None:
            withheld = True
            continue
        if rendered not in kept:
            kept.append(rendered)

    if not domain_agnostic and not withheld:
        return tuple(kept), None

    contract = DOMAIN_CONTRACTS.get(axis_id)
    excluded = tuple(sorted(set(dimensions) & contract.excluded_dimensions)) if contract else ()
    kind = (KIND_SEMANTIC if KIND_SEMANTIC in kinds
            else KIND_NOUN if KIND_NOUN in kinds
            else KIND_WITHHELD if withheld else KIND_VERBATIM)
    record = DomainInterpretationProjection(
        source_interpretation=source or rule_id,
        target_domain=axis_id,
        relevant_dimensions=tuple(d for d in dimensions
                                  if not contract or d in contract.relevant_dimensions),
        excluded_dimensions=excluded,
        translated_expression=tuple(kept),
        supporting_claim_ids=tuple(claim_ids),
        projection_rule_id=f"DP_{axis_id}_{kind.upper()}_v1",
        projection_kind=kind,
    )
    return tuple(kept), record


def practice_for(dimension: str, axis_id: str, shared: dict[str, str]) -> str:
    """The practical line for ``dimension`` in ``axis_id``, or "" when the domain excludes it."""
    contract = DOMAIN_CONTRACTS.get(axis_id)
    if contract and dimension in contract.excluded_dimensions:
        return ""
    override = PRACTICE_BY_AXIS.get(axis_id, {}).get(dimension)
    if override:
        return override
    return shared.get(dimension, "")


#: The *name* of a dimension, per axis. Same defect as the practice lines, one level smaller and
#: easier to miss: the headline "lá số của bạn nói nhiều nhất về **cách dùng nguồn lực**" and the
#: palace caption "phần cách dùng nguồn lực của trục này" are both drawn from a table keyed by
#: dimension alone, so 2.5 was captioned with a phrase about managing resources. It is three words
#: rather than a sentence, and it sits in the two places a reader looks first.
THEME_BY_AXIS: dict[str, dict[str, str]] = {
    AXIS_HEALTH: {
        pi.DIM_RESOURCE: "cách dùng sức",
        pi.DIM_STABILITY: "độ ổn định thể trạng",
        pi.DIM_EFFORT_COST: "cái giá thể lực",
        pi.DIM_ATTACHMENT: "mức khó buông",
        pi.DIM_ENVIRONMENT: "ảnh hưởng của môi trường lên người",
        pi.DIM_DECISION_STYLE: "cách quyết khi đã mệt",
        pi.DIM_DEVELOPMENT_STYLE: "nhịp tăng tải",
        pi.DIM_ATTENTION_FOCUS: "chỗ sức đang dồn vào",
        pi.DIM_EXPRESSION_MODE: "cách cơ thể báo hiệu",
        pi.DIM_SELF_DIRECTION: "mức tự quyết về nhịp sống",
        pi.DIM_INITIATIVE: "mức tự đẩy nhịp",
    },
    AXIS_WEALTH: {
        pi.DIM_ENERGY_MANAGEMENT: "cách phân bổ nguồn lực",
    },
    AXIS_FAMILY: {
        pi.DIM_RESOURCE: "cách chia sẻ nguồn lực chung",
        pi.DIM_WORKING_STYLE: "cách phối hợp trong nhà",
    },
}


def theme_for(dimension: str, axis_id: str, shared: dict[str, str]) -> str:
    """The dimension's name as this domain says it, or "" when the domain does not read it."""
    contract = DOMAIN_CONTRACTS.get(axis_id)
    if contract and dimension in contract.excluded_dimensions:
        return ""
    override = THEME_BY_AXIS.get(axis_id, {}).get(dimension)
    if override:
        return override
    return shared.get(dimension, "")


# --- Health: the five questions §5 asks -----------------------------------------------------------------
#
# Not a template and not a checklist to fill: a map from the dimensions a chart actually declared to
# the question each of them is evidence *for*. It exists so the health reading can be audited for
# whether it answered anything, rather than only for whether it avoided saying the wrong thing —
# "no leaks" and "says something about health" are different properties and only one of them was
# ever going to be measured by a vocabulary list.

HEALTH_Q_BASELINE = "A"      # nền thể lực / sức bền
HEALTH_Q_PRESSURE = "B"      # phản ứng với áp lực
HEALTH_Q_IMBALANCE = "C"     # điểm dễ mất cân bằng
HEALTH_Q_RECOVERY = "D"      # nhịp hồi phục
HEALTH_Q_MECHANISM = "E"     # cơ chế Tật Ách

HEALTH_QUESTIONS: dict[str, str] = {
    HEALTH_Q_BASELINE: "Nền thể lực và sức bền",
    HEALTH_Q_PRESSURE: "Phản ứng khi có áp lực",
    HEALTH_Q_IMBALANCE: "Điểm dễ mất cân bằng",
    HEALTH_Q_RECOVERY: "Nhịp hồi phục",
    HEALTH_Q_MECHANISM: "Cơ chế Tật Ách",
}

#: Which question a dimension is evidence for. A dimension may serve more than one.
HEALTH_QUESTION_DIMENSIONS: dict[str, tuple[str, ...]] = {
    HEALTH_Q_BASELINE: (pi.DIM_ENERGY_MANAGEMENT, pi.DIM_STABILITY, pi.DIM_DEVELOPMENT_STYLE,
                        pi.DIM_LIFE_PHASE_TONE),
    HEALTH_Q_PRESSURE: (pi.DIM_FRICTION, pi.DIM_EFFORT_COST, pi.DIM_INITIATIVE,
                        pi.DIM_SELF_DIRECTION),
    HEALTH_Q_IMBALANCE: (pi.DIM_CHANGE, pi.DIM_EXPRESSION_MODE, pi.DIM_ENVIRONMENT,
                         pi.DIM_ATTACHMENT, pi.DIM_ATTENTION_FOCUS),
    HEALTH_Q_RECOVERY: (pi.DIM_INNER_STABILITY, pi.DIM_RESOURCE, pi.DIM_ADAPTATION),
}


def health_questions_answered(dimensions, has_palace_evidence: bool = False) -> tuple[str, ...]:
    """Which of §5's questions this chart's dimensions can support. Never forced (§5's last line)."""
    dims = set(dimensions or ())
    out = [key for key, members in HEALTH_QUESTION_DIMENSIONS.items()
           if dims.intersection(members)]
    if has_palace_evidence:
        out.append(HEALTH_Q_MECHANISM)
    return tuple(sorted(out))


# --- Self-check ------------------------------------------------------------------------------------------


def selftest() -> list[str]:
    """Structural problems in this module's own tables. Run at import, like its neighbours.

    The load-bearing one is the first: :data:`PROJECTION` is keyed by verbatim source sentences, so a
    rule reworded upstream would silently orphan its projection and fall back to Tier 1 — which for
    "giữ của" means the original defect returns with nothing failing. Checking the keys against the
    live corpus turns that into an import-time error.
    """
    problems: list[str] = []

    corpus: set[str] = set()
    for rule in pi.RULES.values():
        corpus.update(t.strip() for t in rule.positive_expression_vi if t)
        corpus.update(t.strip() for t in rule.risk_expression_vi if t)
        if rule.user_summary_vi:
            corpus.add(rule.user_summary_vi.strip())
    for source in PROJECTION:
        if source not in corpus:
            problems.append(f"projection nguồn không còn trong corpus: {source!r}")

    for axis_id in AXIS_IDS:
        if axis_id not in DOMAIN_CONTRACTS:
            problems.append(f"thiếu hợp đồng miền cho trục {axis_id}")
            continue
        contract = DOMAIN_CONTRACTS[axis_id]
        overlap = contract.relevant_dimensions & contract.excluded_dimensions
        if overlap:
            problems.append(f"{axis_id}: chiều vừa được phép vừa bị loại: {sorted(overlap)}")
        for word in FOREIGN_VOCABULARY.get(axis_id, ()):
            if _contains_phrase(_fold(contract.subject), word) or \
                    _contains_phrase(_fold(contract.oblique), word):
                problems.append(f"{axis_id}: từ vựng ngoài miền lại nằm trong danh từ của chính nó: {word}")

    # Every projected sentence must itself pass the audit it exists to satisfy. A translation that
    # leaks is worse than the sentence it replaced, because it looks deliberate.
    for source, by_axis in PROJECTION.items():
        for axis_id, translated in by_axis.items():
            if axis_id not in DOMAIN_CONTRACTS:
                problems.append(f"projection tới trục lạ: {axis_id}")
                continue
            if translated is None:
                continue
            bad = leaks(translated, axis_id)
            if bad:
                problems.append(f"{axis_id}: bản dịch vẫn rò từ vựng {bad}: {translated!r}")
            if is_placeholder(translated):
                problems.append(f"{axis_id}: bản dịch vẫn còn giọng chung chung: {translated!r}")

    for axis_id, table in PRACTICE_BY_AXIS.items():
        contract = DOMAIN_CONTRACTS.get(axis_id)
        for dimension, line in table.items():
            if contract and dimension in contract.excluded_dimensions:
                problems.append(f"{axis_id}: câu thực hành cho chiều đã bị loại: {dimension}")
            bad = leaks(line, axis_id)
            if bad:
                problems.append(f"{axis_id}: câu thực hành rò từ vựng {bad}: {line!r}")

    for axis_id, table in THEME_BY_AXIS.items():
        contract = DOMAIN_CONTRACTS.get(axis_id)
        for dimension, name in table.items():
            if contract and dimension in contract.excluded_dimensions:
                problems.append(f"{axis_id}: tên chiều cho chiều đã bị loại: {dimension}")
            bad = leaks(name, axis_id)
            if bad:
                problems.append(f"{axis_id}: tên chiều rò từ vựng {bad}: {name!r}")
    return problems


PROBLEMS = selftest()
