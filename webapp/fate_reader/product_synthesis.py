"""Fate Reader — ``PRODUCT_INTERPRETATION_SYNTHESIS``: one useful reading per topic.

:mod:`fate_reader.product_interpretation` produces a set of approved statements about a chart. A
reader does not want a set. They want one answer to *"điều này nói gì về tôi?"*, per topic, and this
module is the step that turns the former into the latter.

**The one rule that shapes everything here: synthesis may combine, and may not invent.** Every field
of a :class:`TopicInterpretation` is derived from claims that fired, and the object carries the ids
of those claims so the derivation can be checked rather than trusted. §15 puts it exactly: synthesis
must remain traceable to its input interpretation claims, and the model downstream may not "freely
infer a fourth idea".

That is easy to say and easy to violate accidentally, so the mechanism is arranged so that violating
it is *hard*:

* ``strengths`` / ``challenges`` / ``conditions`` are **taken verbatim** from the input rules. They
  are a deduplicated union, never a paraphrase, so there is nothing for a new idea to hide in.
* ``core_theme`` and ``summary`` are assembled from two closed vocabularies — the topic's own frame
  (:data:`TOPIC_FRAME`) and the dimension phrases (:data:`DIMENSION_THEME`) — keyed by dimensions
  that a firing actually declared. No dimension, no phrase.
* ``practical_expression`` is keyed the same way (:data:`DIMENSION_PRACTICE`). A practical line is
  therefore never advice about the topic in general; it is the practical face of a dimension this
  chart produced.
* There is **no scalar** anywhere — no score, no fortune number, no ranking (§16). The absence is
  structural: no field of :class:`TopicInterpretation` holds a number, so there is nothing to
  populate later "just for sorting".

**Which rule leads.** A topic usually has several inputs and they are not equally close to it.
:data:`SCOPE_PRIORITY` decides, and the ordering is not arbitrary: a chính tinh at Mệnh describes
the person, Thân cư says where their attention concentrates, a palace rule frames the domain, a Tứ
Hóa marks what is emphasised there, a Tràng Sinh stage tones it, and the two chart-wide foundations
sit last because they are true of everything and therefore distinguish nothing. Reading a topic
"led" by the most general fact available is how every topic ends up sounding the same.

Layers (§28–§29) work identically: natal is the baseline, decade is context, annual is emphasis, and
the synthesis across them is thematic only. Nothing here produces an event, a date or an outcome.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import product_interpretation as pi

# --- Authority and identity --------------------------------------------------------------------------

AUTHORITY = pi.AUTHORITY_PRODUCT_SYNTHESIS
SYNTHESIS_POLICY_ID = "FR_PRODUCT_SYNTHESIS_POLICY"
SYNTHESIS_POLICY_VERSION = "1.0"
SYNTHESIS_POLICY_REF = f"{SYNTHESIS_POLICY_ID}_v{SYNTHESIS_POLICY_VERSION}"

#: Which input a topic reading should be led by, most specific first. See the module docstring.
SCOPE_PRIORITY: tuple[str, ...] = (
    pi.SCOPE_STAR_AT_MENH,
    pi.SCOPE_THAN_CU,
    pi.SCOPE_PALACE_DOMAIN,
    pi.SCOPE_TU_HOA,
    pi.SCOPE_TRANG_SINH,
    pi.SCOPE_MENH_CUC,
    pi.SCOPE_YIN_YANG,
)

_PRIORITY_INDEX = {scope: i for i, scope in enumerate(SCOPE_PRIORITY)}


def _priority(firing: pi.Firing) -> int:
    return _PRIORITY_INDEX.get(firing.scope, len(SCOPE_PRIORITY))


# --- The two closed vocabularies -----------------------------------------------------------------------

#: What each topic is *about*, in the reader's terms, and the question its reading has to answer.
#: §17–§22 each specify a topic's questions; this is that specification as data, so a topic cannot
#: quietly answer a different question than the one it promised.
TOPIC_FRAME: dict[str, dict] = {
    pi.TOPIC_PERSONALITY: {
        "noun": "con người và thiên hướng của bạn",
        "lead": "Về con người bạn",
        "asks": ("thiên hướng nền", "cách phản ứng", "cách ra quyết định"),
    },
    pi.TOPIC_CAREER: {
        "noun": "cách bạn làm việc và đi đường nghề",
        "lead": "Về sự nghiệp",
        "asks": ("phong cách làm việc", "quan hệ với trách nhiệm", "môi trường hợp",
                 "cách phối hợp", "cách áp lực nghề nghiệp biểu hiện"),
    },
    pi.TOPIC_FINANCE: {
        "noun": "cách bạn tiếp cận tiền bạc và nguồn lực",
        "lead": "Về tài chính",
        "asks": ("cách kiếm", "cách giữ và quản lý", "quan hệ giữa tự chủ tài chính và động lực"),
    },
    pi.TOPIC_RELATIONSHIP: {
        "noun": "cách bạn ở trong một mối quan hệ gần",
        "lead": "Về tình cảm",
        "asks": ("kiểu quan hệ", "nhu cầu tình cảm", "độ độc lập và gắn bó",
                 "chỗ hợp", "chỗ dễ va"),
    },
    pi.TOPIC_FAMILY: {
        "noun": "quan hệ với gia đình và người thân",
        "lead": "Về gia đình",
        "asks": ("quan hệ với cha mẹ", "quan hệ với anh chị em", "cách gia đình tác động tới bạn"),
    },
    pi.TOPIC_CHILDREN: {
        "noun": "quan hệ với con cái và thế hệ sau",
        "lead": "Về con cái",
        "asks": ("cách nuôi dạy", "kỳ vọng", "cách trao lại"),
    },
    pi.TOPIC_SOCIAL: {
        "noun": "cách bạn ở giữa bạn bè, cộng sự và môi trường bên ngoài",
        "lead": "Về quan hệ xã hội",
        "asks": ("kiểu bạn bè và cộng sự", "ranh giới xã hội", "cách môi trường bên ngoài đối đãi"),
    },
    pi.TOPIC_PROPERTY: {
        "noun": "quan hệ của bạn với nhà cửa và tài sản giữ lâu",
        "lead": "Về nhà cửa",
        "asks": ("gắn bó với chỗ ở", "xu hướng ổn định hay chuyển", "thái độ với tài sản"),
    },
    pi.TOPIC_HEALTH: {
        "noun": "cách bạn chịu áp lực và giữ sức",
        "lead": "Về sức khỏe",
        "asks": ("kiểu căng thẳng", "cách quản trị năng lượng", "chỗ thường hao trước"),
    },
    pi.TOPIC_INNER_LIFE: {
        "noun": "đời sống bên trong của bạn",
        "lead": "Về đời sống bên trong",
        "asks": ("nguồn ổn định", "cách hồi phục", "điều khiến bạn thấy yên"),
    },
}

#: One theme phrase per dimension. Used to build ``core_theme``: the dimensions a chart's firings
#: declared *are* the theme, so a chart that produced no ``DIM_FRICTION`` can never be told its
#: career is about friction.
DIMENSION_THEME: dict[str, str] = {
    pi.DIM_DEVELOPMENT_STYLE: "nhịp phát triển",
    pi.DIM_ADAPTATION: "khả năng thích nghi",
    pi.DIM_SELF_DIRECTION: "mức tự quyết",
    pi.DIM_EFFORT_COST: "chi phí công sức",
    pi.DIM_RESOURCE: "cách dùng nguồn lực",
    pi.DIM_INITIATIVE: "sức chủ động",
    pi.DIM_KNOWLEDGE: "chiều tri thức và phân tích",
    pi.DIM_FRICTION: "độ ma sát",
    pi.DIM_ATTACHMENT: "mức gắn bó",
    pi.DIM_STABILITY: "độ ổn định",
    pi.DIM_CHANGE: "nhịp thay đổi",
    pi.DIM_RELATIONAL_STYLE: "cách ở trong quan hệ",
    pi.DIM_WORKING_STYLE: "phong cách làm việc",
    pi.DIM_DECISION_STYLE: "cách ra quyết định",
    pi.DIM_ATTENTION_FOCUS: "trọng tâm chú ý",
    pi.DIM_INNER_STABILITY: "ổn định bên trong",
    pi.DIM_ENVIRONMENT: "quan hệ với môi trường",
    pi.DIM_EXPRESSION_MODE: "cách biểu hiện",
    pi.DIM_ENERGY_MANAGEMENT: "cách giữ sức",
    pi.DIM_LIFE_PHASE_TONE: "sắc thái của giai đoạn",
}

#: The practical face of each dimension — what a reader can actually *do* with it. Keyed by dimension
#: rather than by topic on purpose: advice keyed by topic would be the same advice for everyone who
#: opens that topic, which is a leaflet rather than a reading.
DIMENSION_PRACTICE: dict[str, str] = {
    pi.DIM_DEVELOPMENT_STYLE: "Chọn nhịp đi hợp với cách bạn vốn phát triển, thay vì mượn nhịp của người khác.",
    pi.DIM_ADAPTATION: "Dùng khả năng thích nghi làm lợi thế, nhưng đặt trước vài điều bạn không đổi.",
    pi.DIM_SELF_DIRECTION: "Giữ quyền quyết ở những việc thật sự quan trọng, và buông phần còn lại.",
    pi.DIM_EFFORT_COST: "Tính trước chi phí công sức của mỗi lựa chọn, đừng chỉ tính kết quả.",
    pi.DIM_RESOURCE: "Đặt ra nguyên tắc riêng cho việc dùng và giữ nguồn lực, rồi theo nguyên tắc đó.",
    pi.DIM_INITIATIVE: "Dùng sức chủ động ở chỗ có đòn bẩy, thay vì dùng đều ở mọi chỗ.",
    pi.DIM_KNOWLEDGE: "Biến thế mạnh phân tích thành kết luận có thể hành động, đừng dừng ở việc hiểu.",
    pi.DIM_FRICTION: "Xử lý chỗ ma sát lặp lại từ gốc, vì nó sẽ quay lại nếu chỉ gỡ phần ngọn.",
    pi.DIM_ATTACHMENT: "Đặt giới hạn thời gian cho những việc bạn dễ mắc lại.",
    pi.DIM_STABILITY: "Tận dụng nền ổn định để làm việc dài, nhưng đừng để ổn định thành đứng yên.",
    pi.DIM_CHANGE: "Mỗi lần đổi hướng, giữ lại một thứ để phần tích lũy không bị mất.",
    pi.DIM_RELATIONAL_STYLE: "Nói rõ nhu cầu của mình sớm, thay vì chờ người khác đoán.",
    pi.DIM_WORKING_STYLE: "Chọn môi trường cho phép bạn làm theo cách bạn làm tốt nhất.",
    pi.DIM_DECISION_STYLE: "Đặt sẵn tiêu chí trước khi phải quyết, để lúc gấp không quyết theo cảm tính.",
    pi.DIM_ATTENTION_FOCUS: "Biết trọng tâm của mình nằm ở đâu và chủ động phân bổ thời gian theo đó.",
    pi.DIM_INNER_STABILITY: "Giữ một thói quen nhỏ giúp bạn quay về trạng thái yên khi mọi thứ rối.",
    pi.DIM_ENVIRONMENT: "Chọn môi trường có chủ ý, vì môi trường tác động tới bạn rõ hơn bạn nghĩ.",
    pi.DIM_EXPRESSION_MODE: "Chú ý cách nói và cách thể hiện, vì nó quyết định phần lớn cách bạn được hiểu.",
    pi.DIM_ENERGY_MANAGEMENT: "Đặt nhịp nghỉ vào lịch trước khi cần đến nó.",
    pi.DIM_LIFE_PHASE_TONE: "Làm việc hợp với sắc thái của giai đoạn hiện tại, đừng ép nhịp.",
}


# --- The synthesis record ------------------------------------------------------------------------------


@dataclass(frozen=True)
class TopicInterpretation:
    """§16's schema. No scalar score, no fortune score, and no field that could hold one."""

    topic_id: str
    input_interpretation_claim_ids: tuple[str, ...]
    core_theme: str
    strengths: tuple[str, ...]
    challenges: tuple[str, ...]
    conditions: tuple[str, ...]
    practical_expression: tuple[str, ...]
    summary: str
    #: NÓI GỌN as separate lines rather than one string. Two rules' summaries concatenated made a
    #: three-clause, two-semicolon sentence — which is exactly the shape ``user_copy.is_technical_list``
    #: identifies as an engine row-dump, and it identified it correctly: the plainest block on the
    #: card had become its densest string. They are separate bullets now, and the joined form is not
    #: reachable.
    summary_lines: tuple[str, ...] = ()
    #: The rules that produced the inputs. Not required by §16, carried anyway: a claim id is opaque
    #: and a rule id is the thing a reviewer can look up.
    input_rule_ids: tuple[str, ...] = ()
    dimensions: tuple[str, ...] = ()
    authority: str = AUTHORITY
    policy_ref: str = SYNTHESIS_POLICY_REF

    @property
    def is_empty(self) -> bool:
        """No approved input. The topic then reads structurally, exactly as it did before."""
        return not self.input_rule_ids

    def to_dict(self) -> dict:
        return {
            "topicId": self.topic_id,
            "inputInterpretationClaimIds": list(self.input_interpretation_claim_ids),
            "inputRuleIds": list(self.input_rule_ids),
            "coreTheme": self.core_theme,
            "strengths": list(self.strengths),
            "challenges": list(self.challenges),
            "conditions": list(self.conditions),
            "practicalExpression": list(self.practical_expression),
            "summary": self.summary,
            "summaryLines": list(self.summary_lines),
            "dimensions": list(self.dimensions),
            "authority": self.authority,
            "policyRef": self.policy_ref,
        }


def _dedupe(items) -> tuple[str, ...]:
    out: list[str] = []
    for item in items:
        text = (item or "").strip()
        if text and text not in out:
            out.append(text)
    return tuple(out)


def _ordered_dimensions(firings: list[pi.Firing]) -> tuple[str, ...]:
    """Dimensions this topic's inputs declared, most specific input first, then by frequency.

    Order matters because ``core_theme`` names the first two, and "most specific input first" is
    what stops every topic on every chart opening with *nhịp phát triển* — which is what happens
    when the chart-wide Âm Dương rule is allowed to lead.
    """
    counts: dict[str, int] = {}
    first_seen: dict[str, int] = {}
    for index, firing in enumerate(sorted(firings, key=_priority)):
        for dim in firing.rule.dimensions:
            counts[dim] = counts.get(dim, 0) + 1
            first_seen.setdefault(dim, index)
    return tuple(sorted(counts, key=lambda d: (first_seen[d], -counts[d], d)))


def synthesize_topic(chart: dict, topic_id: str,
                     claim_ids_by_rule: dict[str, tuple[str, ...]] | None = None
                     ) -> TopicInterpretation:
    """One topic's product reading, from the product rules this chart fired.

    ``claim_ids_by_rule`` maps a rule id to the claim ids that carried it, so the synthesis can cite
    claims rather than only rules. It is optional because the synthesis is meaningful without the
    claim layer — the audit tools call it directly on a chart — but when the caller has the claim
    set, §15's traceability is recorded in the object rather than reconstructed later.
    """
    firings = [f for f in pi.firings_for_topic(chart, topic_id) if not f.rule.is_modifier]
    modifiers = [f for f in pi.firings_for_topic(chart, topic_id) if f.rule.is_modifier]
    frame = TOPIC_FRAME.get(topic_id, {"noun": topic_id, "lead": topic_id, "asks": ()})

    if not firings:
        return TopicInterpretation(
            topic_id=topic_id, input_interpretation_claim_ids=(), core_theme="", strengths=(),
            challenges=(), conditions=(), practical_expression=(), summary="", summary_lines=())

    ordered = sorted(firings, key=lambda f: (_priority(f), f.rule_id, f.palace))
    lead = ordered[0]
    dims = _ordered_dimensions(firings)

    theme_bits = [DIMENSION_THEME[d] for d in dims[:2] if d in DIMENSION_THEME]
    core_theme = (
        f"{frame['lead']}, lá số của bạn nói nhiều nhất về {' và '.join(theme_bits)}."
        if theme_bits else f"{frame['lead']}, đây là phần nói về {frame['noun']}."
    )
    core_theme += " " + lead.rule.luan_giai_vi

    strengths = _dedupe(s for f in ordered for s in f.rule.positive_expression_vi)
    challenges = _dedupe(c for f in ordered for c in f.rule.risk_expression_vi)
    # A modifier contributes only its framing and its own two halves — it never leads and never
    # supplies the theme, because it has no tendency of its own to be the theme of.
    strengths += _dedupe(s for f in modifiers for s in f.rule.positive_expression_vi)
    challenges += _dedupe(c for f in modifiers for c in f.rule.risk_expression_vi)
    conditions = _dedupe(c for f in (ordered + modifiers) for c in f.rule.conditions_vi)

    practical = _dedupe(DIMENSION_PRACTICE[d] for d in dims if d in DIMENSION_PRACTICE)

    summary_lines = _dedupe(f.rule.user_summary_vi for f in ordered[:2])
    summary = summary_lines[0] if summary_lines else ""

    rule_ids = tuple(dict.fromkeys(f.rule_id for f in ordered + modifiers))
    claim_ids: tuple[str, ...] = ()
    if claim_ids_by_rule:
        claim_ids = _dedupe(cid for rid in rule_ids for cid in claim_ids_by_rule.get(rid, ()))

    return TopicInterpretation(
        topic_id=topic_id,
        input_interpretation_claim_ids=claim_ids,
        input_rule_ids=rule_ids,
        core_theme=core_theme,
        strengths=_dedupe(strengths)[:6],
        challenges=_dedupe(challenges)[:6],
        conditions=conditions[:4],
        practical_expression=practical[:4],
        summary=summary,
        summary_lines=summary_lines,
        dimensions=dims,
    )


def synthesize_all(chart: dict,
                   claim_ids_by_rule: dict[str, tuple[str, ...]] | None = None
                   ) -> dict[str, TopicInterpretation]:
    """Every topic, keyed by composition-registry topic id."""
    return {topic: synthesize_topic(chart, topic, claim_ids_by_rule) for topic in pi.TOPIC_IDS}


# --- 28/29. Period readings ------------------------------------------------------------------------------
#
# Natal is the baseline, the decade is context, the year is emphasis. The synthesis across the three
# is **thematic only**: it says what a period tends to emphasise, never what will happen in it.
# Nothing in this section reads or produces a date, and the palaces a period activates come from the
# engine's own period mapping rather than from anything computed here.


@dataclass(frozen=True)
class PeriodInterpretation:
    """A decade or a year, read thematically. §28/§29's output shape."""

    period_kind: str
    label: str
    core_theme: str
    emphasised_areas: tuple[str, ...]
    strengths: tuple[str, ...]
    challenges: tuple[str, ...]
    navigation: tuple[str, ...]
    summary: str
    #: See :attr:`TopicInterpretation.summary_lines` — a period joins its inputs the same way and
    #: would grow the same list-shaped sentence.
    summary_lines: tuple[str, ...] = ()
    input_rule_ids: tuple[str, ...] = ()
    input_interpretation_claim_ids: tuple[str, ...] = ()
    authority: str = AUTHORITY
    policy_ref: str = SYNTHESIS_POLICY_REF

    @property
    def is_empty(self) -> bool:
        return not self.input_rule_ids

    def to_dict(self) -> dict:
        return {
            "periodKind": self.period_kind,
            "label": self.label,
            "coreTheme": self.core_theme,
            "emphasisedAreas": list(self.emphasised_areas),
            "strengths": list(self.strengths),
            "challenges": list(self.challenges),
            "navigation": list(self.navigation),
            "summary": self.summary,
            "summaryLines": list(self.summary_lines),
            "inputRuleIds": list(self.input_rule_ids),
            "inputInterpretationClaimIds": list(self.input_interpretation_claim_ids),
            "authority": self.authority,
            "policyRef": self.policy_ref,
        }


PERIOD_DECADE = "CURRENT_DECADE"
PERIOD_YEAR = "CURRENT_YEAR"

_PERIOD_LEAD = {
    PERIOD_DECADE: "Giai đoạn hiện tại",
    PERIOD_YEAR: "Năm nay",
}


def synthesize_period(chart: dict, period_kind: str, label: str, palaces: tuple[str, ...],
                      claim_ids_by_rule: dict[str, tuple[str, ...]] | None = None
                      ) -> PeriodInterpretation:
    """One period, read from the natal meanings of the palaces it activates.

    The palaces are passed in by the caller, which already knows them from the engine's period
    mapping — this module never derives a period boundary, an age or a date. What it adds is the
    *meaning* of those palaces, which is the same product interpretation the topics use, so a period
    reading can never say something the natal reading would not.
    """
    firings = [f for f in pi.evaluate(chart)
               if f.palace in palaces and not f.rule.is_modifier]
    modifiers = [f for f in pi.evaluate(chart)
                 if f.palace in palaces and f.rule.is_modifier]
    if not firings:
        return PeriodInterpretation(period_kind=period_kind, label=label, core_theme="",
                                    emphasised_areas=palaces, strengths=(), challenges=(),
                                    navigation=(), summary="")

    ordered = sorted(firings, key=lambda f: (_priority(f), f.rule_id, f.palace))
    dims = _ordered_dimensions(firings)
    theme_bits = [DIMENSION_THEME[d] for d in dims[:2] if d in DIMENSION_THEME]
    lead_in = _PERIOD_LEAD.get(period_kind, label)

    core_theme = (
        f"{lead_in} nghiêng về {' và '.join(theme_bits)}." if theme_bits
        else f"{lead_in} được đọc theo các cung được kích hoạt."
    )
    core_theme += " " + ordered[0].rule.luan_giai_vi

    strengths = _dedupe(s for f in ordered for s in f.rule.positive_expression_vi)
    challenges = _dedupe(c for f in ordered + modifiers for c in f.rule.risk_expression_vi)
    navigation = _dedupe(DIMENSION_PRACTICE[d] for d in dims if d in DIMENSION_PRACTICE)

    summaries = _dedupe(f.rule.user_summary_vi for f in ordered[:2])
    rule_ids = tuple(dict.fromkeys(f.rule_id for f in ordered + modifiers))
    claim_ids: tuple[str, ...] = ()
    if claim_ids_by_rule:
        claim_ids = _dedupe(cid for rid in rule_ids for cid in claim_ids_by_rule.get(rid, ()))

    return PeriodInterpretation(
        period_kind=period_kind,
        label=label,
        core_theme=core_theme,
        emphasised_areas=palaces,
        strengths=strengths[:5],
        challenges=challenges[:5],
        navigation=navigation[:4],
        summary=(summaries[0] if summaries else ""),
        summary_lines=summaries,
        input_rule_ids=rule_ids,
        input_interpretation_claim_ids=claim_ids,
    )


# --- Life axes and palaces (READING_STRUCTURE_V2) ---------------------------------------------------------
#
# V2 reads a chart by **life axis** rather than by isolated topic, and its central rule is that a
# modifier — brightness, Tuần/Triệt, a Tứ Hóa, a void — is *evidence inside one thesis*, never an
# essay of its own. That rule is already how :func:`synthesize_topic` works, so the axis and palace
# readings below are the same mechanism over a wider input set rather than a second policy:
#
# * the inputs are the union of the axis's topics and its palaces, deduplicated by (rule, palace);
# * ``core_theme`` still comes from the dimensions those inputs *declared*, through the same two
#   closed vocabularies, so an axis can never be told about a dimension no rule produced;
# * strengths, challenges and conditions are still the verbatim union — there is nothing here for a
#   new idea to hide in, which is the property that makes "integrated" safe rather than creative.
#
# What is genuinely new is only the *frame*: an axis asks one question of several palaces at once,
# and that question has to be stated somewhere. It is stated as data, for the same reason
# :data:`TOPIC_FRAME` is.


@dataclass(frozen=True)
class AxisFrame:
    """One life axis: the question it answers, and the approved inputs it may read."""

    axis_id: str
    title_vi: str
    lead: str
    noun: str
    topic_ids: tuple[str, ...]
    palaces: tuple[str, ...]
    #: The palaces whose drill-down cards sit under this axis, in reading order. A superset of
    #: nothing — it *is* ``palaces``, kept separate only because the axis may read a palace for
    #: context (Thân's palace) that it does not give a card of its own.
    detail_palaces: tuple[str, ...] = ()


AXIS_SELF = "SELF"
AXIS_CAREER = "CAREER"
AXIS_WEALTH = "WEALTH"
AXIS_FAMILY = "FAMILY"
AXIS_HEALTH = "HEALTH"

#: §7–§11 of the V2 brief, as data. The palace lists are the brief's own: 2.1 reads Mệnh and Phúc
#: Đức, 2.2 reads Quan Lộc, Thiên Di and Nô Bộc, and so on. They are not re-derived from
#: :data:`fate_reader.product_interpretation.PALACE_TOPICS`, because that map answers a different
#: question ("which topic does this palace feed?") and an axis is allowed to read a palace whose
#: topic sits elsewhere — Thiên Di feeds SOCIAL but belongs on the career axis, which is exactly the
#: integration the brief asks for.
AXIS_FRAMES: tuple[AxisFrame, ...] = (
    AxisFrame(AXIS_SELF, "Con người và nội tâm", "Về con người và nội tâm bạn",
              "con người bạn và đời sống bên trong",
              (pi.TOPIC_PERSONALITY, pi.TOPIC_INNER_LIFE),
              ("Mệnh", "Phúc Đức"), ("Mệnh", "Phúc Đức")),
    AxisFrame(AXIS_CAREER, "Sự nghiệp và xã hội", "Về sự nghiệp và chỗ đứng xã hội",
              "cách bạn làm việc và ở giữa người khác",
              (pi.TOPIC_CAREER, pi.TOPIC_SOCIAL),
              ("Quan Lộc", "Thiên Di", "Nô Bộc"), ("Quan Lộc", "Thiên Di", "Nô Bộc")),
    AxisFrame(AXIS_WEALTH, "Tài chính và tài sản", "Về tài chính và tài sản",
              "cách bạn tạo, giữ và tích lũy nguồn lực",
              (pi.TOPIC_FINANCE, pi.TOPIC_PROPERTY),
              ("Tài Bạch", "Điền Trạch"), ("Tài Bạch", "Điền Trạch")),
    AxisFrame(AXIS_FAMILY, "Tình cảm và gia đình", "Về tình cảm và gia đình",
              "quan hệ gần và nền gia đạo của bạn",
              (pi.TOPIC_RELATIONSHIP, pi.TOPIC_CHILDREN, pi.TOPIC_FAMILY),
              ("Phu Thê", "Tử Tức", "Phụ Mẫu", "Huynh Đệ"),
              ("Phu Thê", "Tử Tức", "Phụ Mẫu", "Huynh Đệ")),
    AxisFrame(AXIS_HEALTH, "Sức khỏe và áp lực", "Về sức khỏe và cách chịu áp lực",
              "cách bạn giữ sức và chịu áp lực",
              (pi.TOPIC_HEALTH,), ("Tật Ách",), ("Tật Ách",)),
)

AXIS_FRAME: dict[str, AxisFrame] = {frame.axis_id: frame for frame in AXIS_FRAMES}
AXIS_IDS: tuple[str, ...] = tuple(frame.axis_id for frame in AXIS_FRAMES)

#: What each palace's drill-down is *about*, in the reader's words. Purpose copy, never a reading:
#: "cung Quan Lộc — công việc và vai trò" describes a palace; "bạn hợp nghề kỹ thuật" would be an
#: interpretation, and this table is not allowed to contain one.
PALACE_FRAME: dict[str, str] = {
    "Mệnh": "nền tính cách và cách bạn ra quyết định",
    "Phụ Mẫu": "quan hệ với cha mẹ và bề trên",
    "Phúc Đức": "nền phúc đức, chỗ dựa tinh thần và đời sống bên trong",
    "Điền Trạch": "nhà cửa, chỗ ở và tài sản giữ lâu",
    "Quan Lộc": "công việc, sự nghiệp và vai trò xã hội",
    "Nô Bộc": "bạn bè, cộng sự và người cùng làm",
    "Thiên Di": "môi trường bên ngoài và cách bạn ở giữa nó",
    "Tật Ách": "sức khỏe, áp lực và chỗ thường hao trước",
    "Tài Bạch": "nguồn tiền và cách bạn dùng nguồn lực",
    "Tử Tức": "con cái và thế hệ sau",
    "Phu Thê": "bạn đời và quan hệ đôi lứa",
    "Huynh Đệ": "anh chị em và người ngang hàng",
}


@dataclass(frozen=True)
class AxisInterpretation:
    """One life axis, read as a single thesis. Same schema discipline as :class:`TopicInterpretation`.

    ``palace_roles`` is the one field that has no analogue there, and it is what stops the axis
    becoming a list: it says, per palace, which part of the axis's own thesis that palace carries, so
    a drill-down card can be introduced by its role rather than restating the axis.
    """

    axis_id: str
    title_vi: str
    core_theme: str
    strengths: tuple[str, ...]
    challenges: tuple[str, ...]
    conditions: tuple[str, ...]
    practical_expression: tuple[str, ...]
    summary: str
    summary_lines: tuple[str, ...] = ()
    #: §6's MÂU THUẪN — the two pulls this axis holds at once, when its inputs declared a pair that
    #: is genuinely opposed. Derived from :data:`OPPOSED_DIMENSIONS`, never written per chart.
    tensions: tuple[str, ...] = ()
    palace_roles: tuple[tuple[str, str], ...] = ()
    input_rule_ids: tuple[str, ...] = ()
    input_interpretation_claim_ids: tuple[str, ...] = ()
    dimensions: tuple[str, ...] = ()
    topic_ids: tuple[str, ...] = ()
    palaces: tuple[str, ...] = ()
    authority: str = AUTHORITY
    policy_ref: str = SYNTHESIS_POLICY_REF

    @property
    def is_empty(self) -> bool:
        return not self.input_rule_ids

    def to_dict(self) -> dict:
        return {
            "axisId": self.axis_id,
            "titleVi": self.title_vi,
            "coreTheme": self.core_theme,
            "strengths": list(self.strengths),
            "challenges": list(self.challenges),
            "conditions": list(self.conditions),
            "practicalExpression": list(self.practical_expression),
            "summary": self.summary,
            "summaryLines": list(self.summary_lines),
            "tensions": list(self.tensions),
            "palaceRoles": [{"palace": p, "role": r} for p, r in self.palace_roles],
            "inputRuleIds": list(self.input_rule_ids),
            "inputInterpretationClaimIds": list(self.input_interpretation_claim_ids),
            "dimensions": list(self.dimensions),
            "topicIds": list(self.topic_ids),
            "palaces": list(self.palaces),
            "authority": self.authority,
            "policyRef": self.policy_ref,
        }


@dataclass(frozen=True)
class PalaceInterpretation:
    """One palace, read as one thesis rather than one paragraph per factor (§12 of the V2 brief)."""

    palace: str
    about: str
    core_theme: str
    strengths: tuple[str, ...]
    challenges: tuple[str, ...]
    conditions: tuple[str, ...]
    summary: str
    summary_lines: tuple[str, ...] = ()
    #: The modifiers that shaped this reading — Tuần/Triệt, brightness, VCD. Named so a reader can
    #: see *that* they were weighed, without being given an essay on each. The essay, if anyone
    #: wants it, is level 3.
    modifier_subjects: tuple[str, ...] = ()
    input_rule_ids: tuple[str, ...] = ()
    dimensions: tuple[str, ...] = ()
    authority: str = AUTHORITY
    policy_ref: str = SYNTHESIS_POLICY_REF

    @property
    def is_empty(self) -> bool:
        return not self.input_rule_ids

    def to_dict(self) -> dict:
        return {
            "palace": self.palace,
            "about": self.about,
            "coreTheme": self.core_theme,
            "strengths": list(self.strengths),
            "challenges": list(self.challenges),
            "conditions": list(self.conditions),
            "summary": self.summary,
            "summaryLines": list(self.summary_lines),
            "modifierSubjects": list(self.modifier_subjects),
            "inputRuleIds": list(self.input_rule_ids),
            "dimensions": list(self.dimensions),
            "authority": self.authority,
            "policyRef": self.policy_ref,
        }


#: Pairs of dimensions that pull against each other, and the one sentence each pair licenses. §6 of
#: the V2 brief asks for "mâu thuẫn nội tại / hai xu hướng kéo ngược nhau", and this is the only
#: honest way to produce one: a tension may be *reported* when the chart declared both halves of a
#: pair, and may never be written for a chart that declared one.
OPPOSED_DIMENSIONS: tuple[tuple[str, str, str], ...] = (
    (pi.DIM_STABILITY, pi.DIM_CHANGE,
     "Lá số vừa nghiêng về giữ ổn định vừa nghiêng về đổi nhịp, nên chỗ khó thường là lúc phải chọn "
     "giữa hai cái đều đúng."),
    (pi.DIM_SELF_DIRECTION, pi.DIM_ATTACHMENT,
     "Mức tự quyết và mức gắn bó cùng mạnh, nên căng thẳng hay nằm ở chỗ giữ quyền quyết mà vẫn "
     "muốn giữ quan hệ."),
    (pi.DIM_INITIATIVE, pi.DIM_ENERGY_MANAGEMENT,
     "Sức chủ động mạnh đi cùng nhu cầu giữ sức, nên nhịp làm và nhịp hồi thường phải được tính "
     "trong cùng một kế hoạch."),
    (pi.DIM_ADAPTATION, pi.DIM_FRICTION,
     "Khả năng thích nghi cao đi cùng chỗ ma sát lặp lại, nên phần thích nghi dễ che mất phần cần "
     "xử lý từ gốc."),
    (pi.DIM_EXPRESSION_MODE, pi.DIM_INNER_STABILITY,
     "Cách biểu hiện ra ngoài và nhu cầu yên bên trong không cùng nhịp, nên chỗ hao thường là "
     "khoảng giữa hai cái đó."),
)


def _axis_firings(chart: dict, frame: AxisFrame) -> tuple[list[pi.Firing], list[pi.Firing]]:
    """Every approved firing this axis may read, deduplicated, split into leads and modifiers.

    The union is taken over the axis's topics **and** its palaces because those two routes answer
    different questions and neither is a superset of the other: a topic collects what the policy
    filed under it, a palace collects what landed there on *this* chart. Deduplication is by
    ``(rule_id, palace)`` rather than by rule, because the same rule firing in two palaces is two
    facts about this chart, not one repeated.
    """
    seen: set[tuple[str, str]] = set()
    leads: list[pi.Firing] = []
    modifiers: list[pi.Firing] = []
    candidates: list[pi.Firing] = []
    for topic_id in frame.topic_ids:
        candidates.extend(pi.firings_for_topic(chart, topic_id))
    for palace in frame.palaces:
        candidates.extend(pi.firings_for_palace(chart, palace))
    for firing in candidates:
        key = (firing.rule_id, firing.palace)
        if key in seen:
            continue
        seen.add(key)
        (modifiers if firing.rule.is_modifier else leads).append(firing)
    return leads, modifiers


def _tensions(dims: tuple[str, ...]) -> tuple[str, ...]:
    present = set(dims)
    return tuple(text for a, b, text in OPPOSED_DIMENSIONS if a in present and b in present)


def synthesize_axis(chart: dict, axis_id: str,
                    claim_ids_by_rule: dict[str, tuple[str, ...]] | None = None
                    ) -> AxisInterpretation:
    """One life axis, read as a single integrated thesis over all of its approved inputs."""
    frame = AXIS_FRAME.get(axis_id)
    if frame is None:
        raise KeyError(f"trục không hợp lệ: {axis_id!r}")

    leads, modifiers = _axis_firings(chart, frame)
    if not leads:
        return AxisInterpretation(
            axis_id=axis_id, title_vi=frame.title_vi, core_theme="", strengths=(), challenges=(),
            conditions=(), practical_expression=(), summary="", topic_ids=frame.topic_ids,
            palaces=frame.palaces)

    # Which firing leads the thesis. Scope priority is the same rule :func:`synthesize_topic` uses,
    # with one addition an axis needs and a topic does not: a firing from a palace **this axis does
    # not read** is ranked last. Without it the career axis opened on Huynh Đệ — a real, approved
    # firing that reaches the axis through the SOCIAL topic, and a sentence about siblings is not an
    # answer to "how do you work?". Ordering within the axis follows the brief's own palace order, so
    # the wealth axis leads on Tài Bạch rather than on whichever rule happened to sort first.
    palace_order = {palace: index for index, palace in enumerate(frame.palaces)}

    def _lead_key(firing: pi.Firing) -> tuple:
        on_axis = 0 if (not firing.palace or firing.palace in palace_order) else 1
        return (on_axis, palace_order.get(firing.palace, len(palace_order)), _priority(firing),
                firing.rule_id)

    ordered = sorted(leads, key=_lead_key)
    dims = _ordered_dimensions(leads)
    theme_bits = [DIMENSION_THEME[d] for d in dims[:2] if d in DIMENSION_THEME]
    core_theme = (
        f"{frame.lead}, lá số của bạn nói nhiều nhất về {' và '.join(theme_bits)}."
        if theme_bits else f"{frame.lead}, đây là phần nói về {frame.noun}."
    )
    core_theme += " " + ordered[0].rule.luan_giai_vi

    strengths = _dedupe(s for f in ordered for s in f.rule.positive_expression_vi)
    challenges = _dedupe(c for f in ordered for c in f.rule.risk_expression_vi)
    strengths += _dedupe(s for f in modifiers for s in f.rule.positive_expression_vi)
    challenges += _dedupe(c for f in modifiers for c in f.rule.risk_expression_vi)
    conditions = _dedupe(c for f in (ordered + modifiers) for c in f.rule.conditions_vi)
    practical = _dedupe(DIMENSION_PRACTICE[d] for d in dims if d in DIMENSION_PRACTICE)
    summary_lines = _dedupe(f.rule.user_summary_vi for f in ordered[:2])

    # Which palace carries which part of the thesis. Taken from the dimensions that palace's own
    # firings declared, so it is a statement about this chart rather than a caption.
    roles: list[tuple[str, str]] = []
    for palace in frame.detail_palaces or frame.palaces:
        own = [f for f in leads + modifiers if f.palace == palace and not f.rule.is_modifier]
        own_dims = _ordered_dimensions(own) if own else ()
        bits = [DIMENSION_THEME[d] for d in own_dims[:2] if d in DIMENSION_THEME]
        if bits:
            roles.append((palace, f"phần {' và '.join(bits)} của trục này"))
        else:
            roles.append((palace, PALACE_FRAME.get(palace, "")))

    rule_ids = tuple(dict.fromkeys(f.rule_id for f in ordered + modifiers))
    claim_ids: tuple[str, ...] = ()
    if claim_ids_by_rule:
        claim_ids = _dedupe(cid for rid in rule_ids for cid in claim_ids_by_rule.get(rid, ()))

    return AxisInterpretation(
        axis_id=axis_id,
        title_vi=frame.title_vi,
        core_theme=core_theme,
        strengths=_dedupe(strengths)[:6],
        challenges=_dedupe(challenges)[:6],
        conditions=conditions[:4],
        practical_expression=practical[:4],
        summary=(summary_lines[0] if summary_lines else ""),
        summary_lines=summary_lines,
        tensions=_tensions(dims),
        palace_roles=tuple(roles),
        input_rule_ids=rule_ids,
        input_interpretation_claim_ids=claim_ids,
        dimensions=dims,
        topic_ids=frame.topic_ids,
        palaces=frame.palaces,
    )


def synthesize_palace(chart: dict, palace: str) -> PalaceInterpretation:
    """One palace, integrated. Modifiers are named, never given a paragraph each (§12/§27)."""
    firings = pi.firings_for_palace(chart, palace)
    leads = [f for f in firings if not f.rule.is_modifier]
    modifiers = [f for f in firings if f.rule.is_modifier]
    about = PALACE_FRAME.get(palace, "")
    if not leads:
        return PalaceInterpretation(
            palace=palace, about=about, core_theme="", strengths=(), challenges=(), conditions=(),
            summary="", modifier_subjects=_dedupe(f.subject_vi for f in modifiers))

    ordered = sorted(leads, key=lambda f: (_priority(f), f.rule_id))
    dims = _ordered_dimensions(leads)
    theme_bits = [DIMENSION_THEME[d] for d in dims[:2] if d in DIMENSION_THEME]
    core_theme = (
        f"Cung {palace} — {about}. " if about else f"Cung {palace}. "
    )
    core_theme += (
        f"Ở lá số này, phần nổi rõ là {' và '.join(theme_bits)}. " if theme_bits else ""
    )
    core_theme += ordered[0].rule.luan_giai_vi

    strengths = _dedupe(s for f in ordered + modifiers for s in f.rule.positive_expression_vi)
    challenges = _dedupe(c for f in ordered + modifiers for c in f.rule.risk_expression_vi)
    conditions = _dedupe(c for f in ordered + modifiers for c in f.rule.conditions_vi)
    summary_lines = _dedupe(f.rule.user_summary_vi for f in ordered[:2])

    return PalaceInterpretation(
        palace=palace,
        about=about,
        core_theme=core_theme,
        strengths=strengths[:4],
        challenges=challenges[:4],
        conditions=conditions[:3],
        summary=(summary_lines[0] if summary_lines else ""),
        summary_lines=summary_lines,
        modifier_subjects=_dedupe(f.subject_vi for f in modifiers),
        input_rule_ids=tuple(dict.fromkeys(f.rule_id for f in ordered + modifiers)),
        dimensions=dims,
    )


# --- Reporting -------------------------------------------------------------------------------------------


def coverage(chart: dict) -> dict:
    """Which topics this chart can be given a product reading for. §34's measurement."""
    out: dict[str, dict] = {}
    for topic in pi.TOPIC_IDS:
        synth = synthesize_topic(chart, topic)
        out[topic] = {
            "interpreted": not synth.is_empty,
            "inputRuleCount": len(synth.input_rule_ids),
            "dimensionCount": len(synth.dimensions),
            "strengthCount": len(synth.strengths),
            "challengeCount": len(synth.challenges),
        }
    interpreted = sum(1 for row in out.values() if row["interpreted"])
    return {"topics": out, "interpretedCount": interpreted, "topicCount": len(pi.TOPIC_IDS)}


def selftest() -> list[str]:
    """Invariants of the synthesis vocabularies themselves."""
    problems: list[str] = []
    for topic in pi.TOPIC_IDS:
        if topic not in TOPIC_FRAME:
            problems.append(f"topic {topic} không có khung câu hỏi")
    for dim in pi.DIMENSIONS:
        if dim not in DIMENSION_THEME:
            problems.append(f"dimension {dim} không có cụm chủ đề")
        if dim not in DIMENSION_PRACTICE:
            problems.append(f"dimension {dim} không có gợi ý thực hành")
    for scope in pi.SCOPES:
        if scope in pi.MODIFIER_SCOPES:
            continue
        if scope not in _PRIORITY_INDEX:
            problems.append(f"scope {scope} không có thứ tự ưu tiên")
    # Every phrase this module can ship must keep to the same register the rules do.
    for source in (DIMENSION_THEME, DIMENSION_PRACTICE):
        for key, text in source.items():
            bad = pi._scan(text, pi.FORBIDDEN_ABSOLUTES + pi.FORBIDDEN_SUBJECTS)  # noqa: SLF001
            if bad:
                problems.append(f"{key}: ngôn ngữ bị cấm {bad}")
    for topic, frame in TOPIC_FRAME.items():
        bad = pi._scan(" ".join([frame["noun"], frame["lead"], *frame["asks"]]),  # noqa: SLF001
                       pi.FORBIDDEN_ABSOLUTES + pi.FORBIDDEN_SUBJECTS)
        if bad:
            problems.append(f"{topic}: ngôn ngữ bị cấm {bad}")
    # --- the V2 axis/palace vocabularies, held to exactly the same standard -----------------------
    for palace in pi.PALACE_NAMES:
        if palace not in PALACE_FRAME:
            problems.append(f"cung {palace} không có mô tả")
    for axis in AXIS_FRAMES:
        if not axis.topic_ids:
            problems.append(f"trục {axis.axis_id} không đọc chủ đề nào")
        for topic in axis.topic_ids:
            if topic not in pi.TOPIC_IDS:
                problems.append(f"trục {axis.axis_id}: chủ đề {topic} không tồn tại")
        for palace in axis.palaces + axis.detail_palaces:
            if palace not in pi.PALACE_NAMES:
                problems.append(f"trục {axis.axis_id}: cung {palace} không tồn tại")
        bad = pi._scan(" ".join([axis.title_vi, axis.lead, axis.noun]),  # noqa: SLF001
                       pi.FORBIDDEN_ABSOLUTES + pi.FORBIDDEN_SUBJECTS)
        if bad:
            problems.append(f"{axis.axis_id}: ngôn ngữ bị cấm {bad}")
    # Every topic must be readable through some axis, or V2 would silently drop a reading V1 shows.
    covered = {topic for axis in AXIS_FRAMES for topic in axis.topic_ids}
    for topic in pi.TOPIC_IDS:
        if topic not in covered:
            problems.append(f"chủ đề {topic} không thuộc trục nào")
    for text in list(PALACE_FRAME.values()) + [t for _a, _b, t in OPPOSED_DIMENSIONS]:
        bad = pi._scan(text, pi.FORBIDDEN_ABSOLUTES + pi.FORBIDDEN_SUBJECTS)  # noqa: SLF001
        if bad:
            problems.append(f"mô tả trục/cung: ngôn ngữ bị cấm {bad}")
    for a, b, _text in OPPOSED_DIMENSIONS:
        for dim in (a, b):
            if dim not in pi.DIMENSIONS:
                problems.append(f"cặp đối lập dùng dimension lạ: {dim}")
    return problems


_PROBLEMS = selftest()
if _PROBLEMS:  # pragma: no cover - a broken edit to this module
    raise ValueError("product synthesis policy không hợp lệ: " + "; ".join(_PROBLEMS))
del _PROBLEMS
