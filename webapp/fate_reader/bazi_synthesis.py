"""``BaziTopicInterpretation`` — one Bát Tự topic, one thesis, traced to the rules that made it.

**The discipline this module exists to enforce is subtraction.** Ten rules fire on a typical chart
and every one of them is true. A reading that prints all ten is not a reading — it is the registry
with the ids removed, and it is exactly what "generic Bát Tự" (§33) looks like from the inside: every
Ất Mộc chart gets the same four paragraphs because every Ất Mộc chart fires the same day-master rule.

So this module does what :mod:`fate_reader.product_synthesis` does for Tử Vi: it picks **one lead**,
lets an optional second theme in, and spends the rest of the rules on evidence rather than on
paragraphs.

    firings for a topic → lead by scope priority → thesis → strengths / challenges / practical → nói gọn

**Why the strength verdict leads.** :data:`bazi_interpretation.SCOPE_READING_ORDER` puts
``BAZI_DAY_MASTER_STRENGTH`` first, and that is the whole of what makes two Ất Mộc charts read
differently. The same Thực Thương means one thing to a day master that can carry it and another to
one that cannot; leading on the day master instead would put the identical sentence at the top of
every chart sharing a nhật can, which §33 names as the failure and §34 measures.

**The fields are the brief's, not ours.** ``primary_theme``, ``secondary_theme_optional``,
``input_interpretation_claim_ids``, ``thesis``, ``explanation``, ``strengths``, ``challenges``,
``practical_expression``, ``summary`` — §22 lists them and they are reproduced exactly, because a
record that renames a field is a record nobody can check against the specification that asked for it.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import bazi_interpretation as bpi
from . import bazi_states as _states

SYNTHESIS_VERSION = "FR_BAZI_TOPIC_SYNTHESIS_v1.0"
AUTHORITY = bpi.AUTHORITY_PRODUCT_SYNTHESIS

#: The topics a Bát Tự reading answers. Drawn from the shared Tử Vi topic vocabulary so the two
#: systems can be compared later without a translation table (§29–§31 are not built yet; keeping the
#: ids identical is what leaves that door open at no cost).
TOPIC_IDS = (
    bpi.TOPIC_PERSONALITY,
    bpi.TOPIC_CAREER,
    bpi.TOPIC_FINANCE,
    bpi.TOPIC_RELATIONSHIP,
    bpi.TOPIC_FAMILY,
    bpi.TOPIC_SOCIAL,
    bpi.TOPIC_HEALTH,
    bpi.TOPIC_INNER_LIFE,
)

#: How each topic introduces itself. The lead clause of the thesis, so the reader knows which part of
#: their life is being talked about before they are told anything about it.
_TOPIC_FRAME: dict[str, dict[str, str]] = {
    bpi.TOPIC_PERSONALITY: {"noun": "tính cách", "lead": "Về cách nghĩ và cách hành xử"},
    bpi.TOPIC_CAREER: {"noun": "sự nghiệp", "lead": "Về công việc"},
    bpi.TOPIC_FINANCE: {"noun": "tài chính", "lead": "Về tiền bạc và nguồn lực"},
    bpi.TOPIC_RELATIONSHIP: {"noun": "tình cảm", "lead": "Về quan hệ tình cảm"},
    bpi.TOPIC_FAMILY: {"noun": "gia đình", "lead": "Về gia đình và người thân"},
    bpi.TOPIC_SOCIAL: {"noun": "quan hệ xã hội", "lead": "Về bạn bè và quan hệ ngang hàng"},
    bpi.TOPIC_HEALTH: {"noun": "sức khoẻ", "lead": "Về nhịp sống và sức khoẻ"},
    bpi.TOPIC_INNER_LIFE: {"noun": "nội tâm", "lead": "Về đời sống bên trong"},
}

#: One phrase per dimension — what the reading is *about* when that dimension is in play. Two of
#: these become the primary and secondary theme, which is why the vocabulary is closed: a theme that
#: could be phrased freely is a theme that cannot be compared across charts or across systems.
DIMENSION_THEME: dict[str, str] = {
    bpi.D.DIM_SELF_DIRECTION: "mức tự chủ",
    bpi.D.DIM_DEVELOPMENT_STYLE: "cách phát triển",
    bpi.D.DIM_DECISION_STYLE: "cách ra quyết định",
    bpi.D.DIM_ADAPTATION: "khả năng thích nghi",
    bpi.D.DIM_STABILITY: "độ ổn định",
    bpi.D.DIM_CHANGE: "nhịp thay đổi",
    bpi.D.DIM_EXPRESSION_MODE: "cách thể hiện",
    bpi.D.DIM_INITIATIVE: "sức khởi động",
    bpi.D.DIM_ENERGY_MANAGEMENT: "cách giữ sức",
    bpi.D.DIM_RESOURCE: "quan hệ với nguồn lực",
    bpi.D.DIM_KNOWLEDGE: "cách học và tích luỹ",
    bpi.D.DIM_FRICTION: "cách chịu áp lực",
    bpi.D.DIM_WORKING_STYLE: "cách làm việc",
    bpi.D.DIM_RELATIONAL_STYLE: "cách ở với người",
    bpi.D.DIM_ATTACHMENT: "mức gắn bó",
    bpi.D.DIM_ATTENTION_FOCUS: "chỗ đặt chú ý",
    bpi.D.DIM_INNER_STABILITY: "sự vững bên trong",
    bpi.D.DIM_ENVIRONMENT: "vai trò của môi trường",
    bpi.D.DIM_EFFORT_COST: "cái giá của nỗ lực",
    bpi.D.DIM_LIFE_PHASE_TONE: "màu của giai đoạn",
}

_PRIORITY_INDEX = {scope: i for i, scope in enumerate(bpi.SCOPE_READING_ORDER)}


@dataclass(frozen=True)
class BaziTopicInterpretation:
    """One topic of the Bát Tự reading. Field names are §22's, exactly.

    ``input_interpretation_claim_ids`` carries the rule ids that produced this topic — that is the
    traceability chain §37 requires, and it is why nothing here stores prose that did not come from a
    rule. Anything a reader is shown can be walked back: paragraph → this record → rule id →
    ``input_conditions`` → the technical state → the locked canonical fact.
    """

    topic_id: str
    primary_theme: str
    secondary_theme_optional: str
    input_interpretation_claim_ids: tuple[str, ...]
    thesis: str
    explanation: tuple[str, ...]
    strengths: tuple[str, ...]
    challenges: tuple[str, ...]
    practical_expression: tuple[str, ...]
    summary: tuple[str, ...]
    dimensions: tuple[str, ...] = ()
    fact_refs: tuple[str, ...] = ()
    authority: str = AUTHORITY
    policy_ref: str = bpi.POLICY_REF
    synthesis_version: str = SYNTHESIS_VERSION

    def to_dict(self) -> dict:
        return {
            "topicId": self.topic_id,
            "primaryTheme": self.primary_theme,
            "secondaryTheme": self.secondary_theme_optional,
            "inputInterpretationClaimIds": list(self.input_interpretation_claim_ids),
            "thesis": self.thesis,
            "explanation": list(self.explanation),
            "strengths": list(self.strengths),
            "challenges": list(self.challenges),
            "practicalExpression": list(self.practical_expression),
            "summary": list(self.summary),
            "dimensions": list(self.dimensions),
            "factRefs": list(self.fact_refs),
            "authority": self.authority,
            "policyRef": self.policy_ref,
            "synthesisVersion": self.synthesis_version,
        }


def _priority(firing: bpi.BaziFiring) -> int:
    return _PRIORITY_INDEX.get(firing.scope, len(_PRIORITY_INDEX))


def _dedupe(items) -> tuple[str, ...]:
    """Keep first occurrence, drop repeats. Two rules can legitimately reach the same sentence."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = (item or "").strip()
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    return tuple(out)


def _ordered_dimensions(firings: list[bpi.BaziFiring]) -> tuple[str, ...]:
    """Dimensions in reading order, most authoritative firing first, each appearing once.

    Taking them from the *sorted* firings rather than from a tally is deliberate: a tally would let
    three low-priority rules outvote the strength verdict, which is the union-everything failure this
    module exists to avoid.
    """
    out: list[str] = []
    for firing in sorted(firings, key=lambda f: (_priority(f), f.salience, f.rule_id)):
        for dim in firing.dimensions:
            if dim not in out:
                out.append(dim)
    return tuple(out)


def _themes(ordered: list[bpi.BaziFiring]) -> tuple[str, str]:
    """The primary and optional secondary theme — **from two different families, on purpose.**

    The thesis sentence says *"lá Bát Tự của bạn nói nhiều nhất về X và Y"*, so X has to be what this
    chart actually says most. That is the **loudest thập thần group**, not the strength verdict: the
    verdict is the frame the reading is read in (which is why it still supplies the meaning in
    ``explanation``), but it has four values, and a headline that varies over four values across a
    whole population is a headline that says nothing about the person.

    This was measured, twice. Taking the first two dimensions of the ordered list gave **two**
    distinct theme pairs over twelve diverse charts, because the lead is always the strength rule and
    a rule's dimensions are a fixed tuple. Taking the second from the next family gave **four**,
    because firings inside a family were ordered by ``rule_id`` — i.e. by the alphabet — so Quan Sát
    led on nearly every chart whether or not it was doing anything. ``BaziFiring.salience`` fixed the
    ordering; this function fixes which end of it the headline comes from.

    So: **primary** from the most salient thập thần group in this topic — five groups × four
    prominence states — and **secondary** from the lead, which is the frame. Both are drawn from the
    closed :data:`DIMENSION_THEME` vocabulary, so they stay comparable across charts and, later,
    across systems.
    """
    if not ordered:
        return "", ""

    def first_theme(firing: bpi.BaziFiring) -> str:
        return next((DIMENSION_THEME[d] for d in firing.dimensions if d in DIMENSION_THEME), "")

    lead = ordered[0]
    loudest = next((f for f in ordered if f.scope == bpi.SCOPE_TEN_GOD_GROUP), None)

    primary = first_theme(loudest) if loudest is not None else ""
    if not primary:
        primary = first_theme(lead)
    secondary = ""
    for firing in ordered:
        if firing is loudest:
            continue
        candidate = first_theme(firing)
        if candidate and candidate != primary:
            secondary = candidate
            break
    return primary, secondary


def synthesize_topic(
    topic_id: str,
    firings: list[bpi.BaziFiring],
    states: dict | None = None,
) -> BaziTopicInterpretation | None:
    """One topic's interpretation, or ``None`` when no rule speaks to it on this chart.

    ``None`` is a real answer and is not padded. A topic with nothing behind it must not be given a
    paragraph of general advice — that is precisely the "fortune-cookie" output §36 rules out, and it
    is worse than an absent card because the reader cannot tell the two apart.
    """
    relevant = [f for f in firings if topic_id in f.topic_ids]
    if not relevant:
        return None

    ordered = sorted(relevant, key=lambda f: (_priority(f), f.salience, f.rule_id))
    lead = ordered[0]
    frame = _TOPIC_FRAME.get(topic_id, {"noun": "phần này", "lead": "Về phần này"})

    dims = _ordered_dimensions(relevant)
    primary, secondary = _themes(ordered)
    if not primary:
        primary = frame["noun"]

    if secondary:
        thesis = f"{frame['lead']}, lá Bát Tự của bạn nói nhiều nhất về {primary} và {secondary}."
    else:
        thesis = f"{frame['lead']}, lá Bát Tự của bạn nói nhiều nhất về {primary}."

    # The lead rule supplies the meaning. Every other rule supplies evidence — expressions, not
    # theses. That asymmetry is the whole of "thesis-first".
    explanation = [lead.rule.luan_giai_vi]
    for firing in ordered[1:3]:
        explanation.append(firing.rule.trang_thai_vi + " " + firing.rule.user_summary_vi)

    strengths: list[str] = []
    challenges: list[str] = []
    conditions: list[str] = []
    for firing in ordered:
        strengths.extend(firing.rule.positive_expression_vi)
        challenges.extend(firing.rule.risk_expression_vi)
        conditions.extend(firing.rule.conditions_vi)

    # "Trong thực tế" is the strengths and the watch-outs turned into the one sentence a reader can
    # act on, and it is drawn from the same rules rather than invented — hence the summaries.
    practical = [f.rule.user_summary_vi for f in ordered[:3]]

    return BaziTopicInterpretation(
        topic_id=topic_id,
        primary_theme=primary,
        secondary_theme_optional=secondary,
        input_interpretation_claim_ids=tuple(f.rule_id for f in ordered),
        thesis=thesis,
        explanation=_dedupe(explanation),
        strengths=_dedupe(strengths)[:4],
        challenges=_dedupe(challenges)[:3],
        practical_expression=_dedupe(practical),
        summary=_dedupe([lead.rule.user_summary_vi] + list(conditions))[:3],
        dimensions=dims,
        fact_refs=_dedupe([ref for f in ordered for ref in f.fact_refs]),
    )


def synthesize(chart: dict, states: dict | None = None) -> dict[str, BaziTopicInterpretation]:
    """Every topic this chart has something to say about, keyed by topic id."""
    st = states or _states.bazi_states(chart)
    firings = bpi.evaluate(chart, st)
    out: dict[str, BaziTopicInterpretation] = {}
    for topic_id in TOPIC_IDS:
        topic = synthesize_topic(topic_id, firings, st)
        if topic is not None:
            out[topic_id] = topic
    return out


# --- The overview (§5) ---------------------------------------------------------------------------


def overview(chart: dict, states: dict | None = None) -> dict:
    """**BÁT TỰ TỔNG QUAN** — the first card, answering the big picture.

    §5 dictates the shape and, just as firmly, what may not lead it: ``Đắc lệnh ×``, ``Thấu can ✓``,
    ``score = 4``. Those are Level 3 material. What a reader gets here is the nhật chủ, the strength
    verdict in words, a headline, a short interpretation, one strength, one watch-out — and the
    technical evidence sits behind ``Xem cơ sở Bát Tự`` where it belongs.
    """
    st = states or _states.bazi_states(chart)
    firings = bpi.evaluate(chart, st)
    dm = st["dayMaster"]
    structure = st["structure"]

    lead = next((f for f in firings if f.scope == bpi.SCOPE_DAY_MASTER_STRENGTH), None)
    nature = next((f for f in firings if f.scope == bpi.SCOPE_DAY_MASTER), None)
    groups = [f for f in firings if f.scope == bpi.SCOPE_TEN_GOD_GROUP]

    lead_groups = [st["groups"][gid] for gid in structure["leadGroups"]]
    lead_names = " và ".join(g["groupVi"] for g in lead_groups) if lead_groups else ""

    headline_bits = []
    if nature:
        headline_bits.append(nature.rule.user_summary_vi)
    if lead:
        headline_bits.append(lead.rule.user_summary_vi)
    headline = headline_bits[0] if headline_bits else ""

    reading: list[str] = []
    if lead:
        reading.append(lead.rule.luan_giai_vi)
    if lead_names:
        reading.append(
            f"Trong lá số này, phần nói lớn tiếng nhất là {lead_names} — tức là "
            + ", ".join(_states.GROUP_HUMAN_VI[g["groupId"]] for g in lead_groups)
            + "."
        )
    absent = [st["groups"][gid] for gid in structure["absentGroups"]]
    if absent:
        reading.append(
            "Nhóm "
            + ", ".join(g["groupVi"] for g in absent)
            + " khuyết trong tứ trụ, nghĩa là lá số không mang sẵn phần đó — nó là thứ được xây "
            "chứ không phải thứ có sẵn."
        )

    strengths = _dedupe([s for f in ([lead] if lead else []) + groups for s in f.rule.positive_expression_vi])
    watchouts = _dedupe([r for f in ([lead] if lead else []) + groups for r in f.rule.risk_expression_vi])

    return {
        "synthesisVersion": SYNTHESIS_VERSION,
        "titleVi": "BÁT TỰ CỦA BẠN",
        "dayMasterLabelVi": "Nhật chủ",
        "dayMasterVi": f"{dm['stem']} {dm['element']}",
        "stateLabelVi": "Trạng thái",
        "stateVi": dm["strengthVerdictVi"],
        "headline": headline,
        "reading": tuple(reading),
        "strengthLabelVi": "Điểm mạnh",
        "strengths": strengths[:3],
        "watchoutLabelVi": "Cần lưu ý",
        "watchouts": watchouts[:3],
        "structureLabelVi": structure["labelVi"],
        "structureNoteVi": structure["noteVi"],
        "cta": "Xem luận giải Bát Tự",
        "evidenceCta": "Xem cơ sở Bát Tự",
        "inputInterpretationClaimIds": tuple(f.rule_id for f in firings),
        # The gate travels with the reading rather than being omitted from it: a reader who has heard
        # of dụng thần should find out here that this reading does not conclude one, and why.
        "dungThan": {
            "verdict": st["dungThan"]["verdict"],
            "published": st["dungThan"]["published"],
            "labelVi": st["dungThan"]["labelVi"],
            "noteVi": st["dungThan"]["noteVi"],
        },
    }


def reading(chart: dict) -> dict:
    """The whole Bát Tự reading for one chart: overview, topics, and the states behind them."""
    st = _states.bazi_states(chart)
    topics = synthesize(chart, st)
    return {
        "synthesisVersion": SYNTHESIS_VERSION,
        "policyRef": bpi.POLICY_REF,
        "statesVersion": st["statesVersion"],
        "overview": overview(chart, st),
        "topics": {tid: t.to_dict() for tid, t in topics.items()},
        "states": st,
    }

