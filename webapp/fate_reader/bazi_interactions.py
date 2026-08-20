"""Fate Reader — ``BAZI_PRODUCT_INTERACTION``: the few ten-god pairs that mean something together.

§9 asks for a *small* set of interactions and then says the thing that makes the section hard:
**"Do NOT implement interaction just because two groups both exist."** Almost every chart has two
groups present. An interaction registry built on co-presence fires on nearly every chart, says
something true and unspecific about all of them, and is indistinguishable from a horoscope.

So each rule here carries an explicit, deterministic technical condition — a **minimum prominence on
both sides**, read from the locked strength ruleset via
:func:`fate_reader.bazi_states.ten_god_group_states`. Nothing is inferred from element counts,
nothing is asked of a model, and a pair that does not clear both thresholds simply does not fire.

**These are not 格局 (§10).** A classical structure is a doctrine this engine does not compute, and
:data:`fate_reader.bazi_states.STRUCTURE_NOT_CLASSICAL` stays exactly as it is. What is published
here is a *product* statement about two ten-god groups that are both loud in one chart, authored once
and selected deterministically — which is a different and much smaller claim.

**Why each rule carries three phrasings.** A rule with one sentence gives every chart that fires it
the same paragraph, which §34's distinctiveness test is designed to catch. The three are chosen by
which side is louder — both equal, left louder, right louder — a fact already computed by the locked
ruleset. It adds no doctrine: it says which of the two the chart is *leading* with, which is exactly
what a reader would ask next.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import bazi_states as _states
from . import product_interpretation as pi

INTERACTION_POLICY_ID = "FR_BAZI_PRODUCT_INTERACTION_POLICY"
INTERACTION_POLICY_VERSION = "1.0"
INTERACTION_POLICY_REF = f"{INTERACTION_POLICY_ID}_v{INTERACTION_POLICY_VERSION}"

#: §10, as a constant rather than a comment, so anything rendering an interaction can say what kind
#: of object it is holding without a lookup and without guessing.
INTERACTION_KIND = "BAZI_PRODUCT_INTERACTION"

#: What an interaction is explicitly **not**. Published beside the records for the same reason
#: :data:`fate_reader.bazi_states.STRUCTURE_NOT_CLASSICAL` is published beside the structure state.
NOT_CLASSICAL = _states.STRUCTURE_NOT_CLASSICAL

#: The prominence a group must reach before it can take part in an interaction at all. ``PRESENT``,
#: not ``WEAKLY_EXPRESSED``: a group that is barely there is not half of a relationship, and a
#: threshold one step lower would fire three or four interactions on nearly every chart — the failure
#: §9 names in its second sentence.
MIN_RANK = _states.PROMINENCE_RANK["PRESENT"]

EMPHASIS_BALANCED = "BALANCED"
EMPHASIS_LEFT = "LEFT_LEADS"
EMPHASIS_RIGHT = "RIGHT_LEADS"
EMPHASES = (EMPHASIS_BALANCED, EMPHASIS_LEFT, EMPHASIS_RIGHT)


@dataclass(frozen=True)
class BaziInteractionRule:
    """One approved interaction between two ten-god groups.

    ``limitations_vi`` is not decoration. §9 requires each interaction to declare what it does *not*
    license, and a record with nowhere to put that would push it into prose that no audit can read.
    """

    rule_id: str
    left_group: str
    right_group: str
    title_vi: str
    condition_vi: str
    meaning_vi: dict[str, str]
    positive_expression_vi: tuple[str, ...]
    risk_expression_vi: tuple[str, ...]
    limitations_vi: str
    dimensions: tuple[str, ...]
    topic_ids: tuple[str, ...]
    kind: str = INTERACTION_KIND
    policy_ref: str = INTERACTION_POLICY_REF
    structure_note: str = NOT_CLASSICAL

    def __post_init__(self) -> None:
        for group in (self.left_group, self.right_group):
            if group not in _states.GROUP_IDS:
                raise ValueError(f"{self.rule_id}: nhóm {group!r} không hợp lệ")
        for dim in self.dimensions:
            if dim not in pi.DIMENSIONS:
                raise ValueError(f"{self.rule_id}: chiều {dim!r} ngoài từ vựng đã đóng")
        for topic in self.topic_ids:
            if topic not in pi.TOPIC_IDS:
                raise ValueError(f"{self.rule_id}: chủ đề {topic!r} không hợp lệ")
        missing = [e for e in EMPHASES if not self.meaning_vi.get(e)]
        if missing:
            raise ValueError(f"{self.rule_id}: thiếu cách diễn đạt cho {missing}")
        bad = pi._scan(  # noqa: SLF001 — the same guard the product rules use, deliberately shared
            " ".join([*self.meaning_vi.values(), *self.positive_expression_vi,
                      *self.risk_expression_vi, self.limitations_vi]),
            pi.FORBIDDEN_ABSOLUTES + pi.FORBIDDEN_SUBJECTS,
        )
        if bad:
            raise ValueError(f"{self.rule_id}: ngôn ngữ bị cấm {bad}")

    def to_dict(self) -> dict:
        return {
            "ruleId": self.rule_id,
            "kind": self.kind,
            "leftGroup": self.left_group,
            "rightGroup": self.right_group,
            "titleVi": self.title_vi,
            "conditionVi": self.condition_vi,
            "meaningVi": dict(self.meaning_vi),
            "positiveExpressionVi": list(self.positive_expression_vi),
            "riskExpressionVi": list(self.risk_expression_vi),
            "limitationsVi": self.limitations_vi,
            "dimensions": list(self.dimensions),
            "topicIds": list(self.topic_ids),
            "policyRef": self.policy_ref,
            "structureNote": self.structure_note,
        }


_CONDITION = ("Cả hai nhóm đều đạt mức 'có mặt' trở lên theo bộ quy tắc mạnh yếu đã khóa "
              "(BAZI_STRENGTH_CANONICAL_v1.0)")

RULES: dict[str, BaziInteractionRule] = {}


def _add(rule: BaziInteractionRule) -> None:
    RULES[rule.rule_id] = rule


_add(BaziInteractionRule(
    rule_id="BPX_OUTPUT_TO_WEALTH_v1",
    left_group="OUTPUT", right_group="WEALTH",
    title_vi="Thực Thương sinh Tài — cái làm ra nuôi cái giữ được",
    condition_vi=_CONDITION + "; Thực Thương sinh Tài theo quan hệ ngũ hành.",
    meaning_vi={
        EMPHASIS_BALANCED: ("Phần thể hiện và phần nguồn lực trong lá số đứng ngang nhau, nên cái "
                            "làm ra thường đi thẳng thành cái giữ được: việc mình tạo ra có đường "
                            "chuyển thành kết quả cụ thể thay vì dừng ở ý tưởng."),
        EMPHASIS_LEFT: ("Phần thể hiện nói lớn hơn phần nguồn lực, nên lá số nghiêng về làm ra "
                        "trước rồi mới tính đến chuyện giữ: sức tạo là chỗ mạnh, còn đường từ "
                        "'làm được' sang 'giữ được' là chỗ cần dựng thêm."),
        EMPHASIS_RIGHT: ("Phần nguồn lực nói lớn hơn phần thể hiện, nên lá số có chỗ chứa trước khi "
                         "có cái để chứa: việc quản và giữ đi trước, còn nhịp tạo ra cái mới là "
                         "phần cần chủ động mở."),
    },
    positive_expression_vi=(
        "Việc mình nghĩ ra thường có đường đi tới kết quả đo được, không dừng ở giai đoạn nói.",
        "Khi có chỗ để bộc lộ, phần nguồn lực cũng chuyển động theo chứ không nằm yên.",
    ),
    risk_expression_vi=(
        "Dồn sức vào phần làm ra mà bỏ trống khâu giữ thì kết quả dễ trôi qua tay.",
        "Khi phần thể hiện chạy quá nhanh, nguồn lực bị kéo mỏng theo nhiều hướng cùng lúc.",
    ),
    limitations_vi=("Đây là quan hệ giữa hai nhóm thập thần trong lá số gốc, không phải một kết "
                    "luận về mức thu nhập hay một sự kiện tài chính cụ thể."),
    dimensions=(pi.DIM_EXPRESSION_MODE, pi.DIM_RESOURCE, pi.DIM_INITIATIVE),
    topic_ids=(pi.TOPIC_CAREER, pi.TOPIC_FINANCE, pi.TOPIC_PERSONALITY),
))

_add(BaziInteractionRule(
    rule_id="BPX_OFFICER_WITH_RESOURCE_v1",
    left_group="OFFICER", right_group="RESOURCE",
    title_vi="Quan Sát và Ấn — áp lực gặp chỗ dựa",
    condition_vi=_CONDITION + "; Quan Sát sinh Ấn theo quan hệ ngũ hành.",
    meaning_vi={
        EMPHASIS_BALANCED: ("Trách nhiệm và chỗ dựa trong lá số cân nhau, nên áp lực bên ngoài "
                            "thường được chuyển thành hiểu biết: cái khó đi qua rồi để lại kinh "
                            "nghiệm chứ không chỉ để lại mệt."),
        EMPHASIS_LEFT: ("Phần trách nhiệm nói lớn hơn phần chỗ dựa, nên lá số hay ở thế nhận việc "
                        "trước khi kịp chuẩn bị nền: học được nhiều, nhưng học trong lúc đang gánh."),
        EMPHASIS_RIGHT: ("Phần chỗ dựa nói lớn hơn phần trách nhiệm, nên lá số có nền trước khi có "
                         "sức ép: hiểu biết tích trước, và thường cần một việc đủ nặng mới dùng hết."),
    },
    positive_expression_vi=(
        "Áp lực có chỗ để tiêu hoá, nên việc khó thường để lại năng lực chứ không chỉ để lại căng thẳng.",
        "Khi phải nhận trách nhiệm, có nền hiểu biết phía sau để dựa vào.",
    ),
    risk_expression_vi=(
        "Khi trách nhiệm dồn nhanh hơn tốc độ tích nền, dễ rơi vào thế lúc nào cũng đang đuổi theo.",
        "Dựa vào nền quá lâu mà không nhận việc thật thì phần hiểu biết ít có dịp kiểm chứng.",
    ),
    limitations_vi=("Nói về cách lá số tiếp nhận áp lực và nâng đỡ, không phải một kết luận về chức "
                    "vụ, bằng cấp hay kết quả thi cử."),
    dimensions=(pi.DIM_FRICTION, pi.DIM_KNOWLEDGE, pi.DIM_WORKING_STYLE),
    topic_ids=(pi.TOPIC_CAREER, pi.TOPIC_INNER_LIFE, pi.TOPIC_PERSONALITY),
))

_add(BaziInteractionRule(
    rule_id="BPX_WEALTH_WITH_OFFICER_v1",
    left_group="WEALTH", right_group="OFFICER",
    title_vi="Tài và Quan Sát — nguồn lực gắn với trách nhiệm",
    condition_vi=_CONDITION + "; Tài sinh Quan Sát theo quan hệ ngũ hành.",
    meaning_vi={
        EMPHASIS_BALANCED: ("Nguồn lực và trách nhiệm trong lá số đi cùng nhau, nên những gì nắm "
                            "giữ được thường kèm theo một phần việc phải chịu: có được cái gì thì "
                            "cũng đứng tên phần đó."),
        EMPHASIS_LEFT: ("Phần nguồn lực nói lớn hơn phần trách nhiệm, nên lá số thường có chỗ xoay "
                        "trước khi bị ràng: chủ động được nhiều hơn, và ràng buộc đến sau."),
        EMPHASIS_RIGHT: ("Phần trách nhiệm nói lớn hơn phần nguồn lực, nên lá số hay đứng ở thế "
                         "phải gánh trước khi có đủ chỗ xoay: khuôn khổ tới trước, nguồn lực theo sau."),
    },
    positive_expression_vi=(
        "Nguồn lực có chỗ dùng thật, gắn vào một việc có tên chứ không nằm rời.",
        "Vị trí và trách nhiệm thường đi kèm khả năng thu xếp phương tiện cho nó.",
    ),
    risk_expression_vi=(
        "Khi trách nhiệm lớn hơn phần chủ động được, dễ ở thế chịu ràng buộc mà ít đường xoay.",
        "Dùng nguồn lực để đổi lấy vị trí quá sớm thì phần dự trữ mỏng đi.",
    ),
    limitations_vi=("Nói về quan hệ giữa nguồn lực và ràng buộc trong lá số, không kết luận về tài "
                    "sản, chức vụ hay bất kỳ sự kiện nào."),
    dimensions=(pi.DIM_RESOURCE, pi.DIM_WORKING_STYLE, pi.DIM_ENVIRONMENT),
    topic_ids=(pi.TOPIC_CAREER, pi.TOPIC_FINANCE),
))

_add(BaziInteractionRule(
    rule_id="BPX_PEERS_WITH_WEALTH_v1",
    left_group="PEERS", right_group="WEALTH",
    title_vi="Tỷ Kiếp và Tài — phần mình và phần nắm giữ",
    condition_vi=_CONDITION + "; Tỷ Kiếp khắc Tài theo quan hệ ngũ hành.",
    meaning_vi={
        EMPHASIS_BALANCED: ("Phần tự chủ và phần nguồn lực đứng ngang nhau, nên chuyện tiền bạc "
                            "trong lá số luôn có mặt người khác trong đó: chia, góp, cạnh tranh — "
                            "hiếm khi là việc một mình."),
        EMPHASIS_LEFT: ("Phần tự chủ nói lớn hơn phần nguồn lực, nên lá số nghiêng về tự quyết cách "
                        "dùng, và phần giữ lại thường phải chủ động bảo vệ."),
        EMPHASIS_RIGHT: ("Phần nguồn lực nói lớn hơn phần tự chủ, nên lá số có chỗ để xoay, và câu "
                         "hỏi thường là dùng nó theo ý mình đến đâu."),
    },
    positive_expression_vi=(
        "Tự quyết được cách dùng nguồn lực của mình, ít phải hỏi ý một chỗ dựa cố định.",
        "Làm chung, góp vốn hay chia phần là chuyện quen thuộc chứ không phải chuyện lạ.",
    ),
    risk_expression_vi=(
        "Nguồn lực dễ bị chia nhiều đường, nên phần giữ lại cần được đặt ra thành nguyên tắc.",
        "Cạnh tranh ngang hàng quanh cùng một nguồn có thể làm quan hệ căng lên.",
    ),
    limitations_vi=("Nói về quan hệ giữa tự chủ và nguồn lực, không phải một kết luận về giàu nghèo "
                    "hay về mất mát tài sản."),
    dimensions=(pi.DIM_SELF_DIRECTION, pi.DIM_RESOURCE, pi.DIM_RELATIONAL_STYLE),
    topic_ids=(pi.TOPIC_FINANCE, pi.TOPIC_SOCIAL, pi.TOPIC_PERSONALITY),
))

_add(BaziInteractionRule(
    rule_id="BPX_RESOURCE_WITH_PEERS_v1",
    left_group="RESOURCE", right_group="PEERS",
    title_vi="Ấn và Tỷ Kiếp — nền phía sau và hướng đi của mình",
    condition_vi=_CONDITION + "; Ấn sinh Tỷ Kiếp theo quan hệ ngũ hành.",
    meaning_vi={
        EMPHASIS_BALANCED: ("Nền phía sau và phần tự đi cân nhau, nên cái học được thường chuyển "
                            "thẳng thành cách làm của riêng mình chứ không dừng ở chỗ biết."),
        EMPHASIS_LEFT: ("Phần nền nói lớn hơn phần tự đi, nên lá số tích trước rồi mới bước: chắc "
                        "chân, và đôi khi cần một lần tự quyết để nền ấy có chỗ dùng."),
        EMPHASIS_RIGHT: ("Phần tự đi nói lớn hơn phần nền, nên lá số bước trước rồi bổ nền sau: đi "
                         "nhanh, và phần nền là thứ cần chủ động quay lại lấp."),
    },
    positive_expression_vi=(
        "Cái học được có chỗ dùng ngay vào hướng đi của chính mình.",
        "Có nền phía sau nên những lần tự quyết ít khi bắt đầu từ số không.",
    ),
    risk_expression_vi=(
        "Nền quá dày mà ít bước ra thì phần tự chủ ít được thử.",
        "Đi nhanh hơn tốc độ tích nền thì mỗi bước đều tốn sức hơn mức cần.",
    ),
    limitations_vi=("Nói về quan hệ giữa nền tảng và tự chủ trong lá số, không kết luận về học vấn "
                    "hay về một quyết định cụ thể."),
    dimensions=(pi.DIM_KNOWLEDGE, pi.DIM_SELF_DIRECTION, pi.DIM_DEVELOPMENT_STYLE),
    topic_ids=(pi.TOPIC_PERSONALITY, pi.TOPIC_INNER_LIFE, pi.TOPIC_CAREER),
))


@dataclass(frozen=True)
class BaziInteractionFiring:
    """One interaction this chart actually satisfies, with the evidence that made it fire."""

    rule_id: str
    left_group: str
    right_group: str
    left_prominence: str
    right_prominence: str
    emphasis: str
    title_vi: str
    meaning_vi: str
    positive_expression_vi: tuple[str, ...]
    risk_expression_vi: tuple[str, ...]
    limitations_vi: str
    evidence_vi: tuple[str, ...]
    dimensions: tuple[str, ...]
    topic_ids: tuple[str, ...]

    @property
    def rule(self) -> BaziInteractionRule:
        return RULES[self.rule_id]

    def to_dict(self) -> dict:
        return {
            "ruleId": self.rule_id,
            "kind": INTERACTION_KIND,
            "leftGroup": self.left_group,
            "rightGroup": self.right_group,
            "leftProminence": self.left_prominence,
            "rightProminence": self.right_prominence,
            "emphasis": self.emphasis,
            "titleVi": self.title_vi,
            "meaningVi": self.meaning_vi,
            "positiveExpressionVi": list(self.positive_expression_vi),
            "riskExpressionVi": list(self.risk_expression_vi),
            "limitationsVi": self.limitations_vi,
            "evidenceVi": list(self.evidence_vi),
            "dimensions": list(self.dimensions),
            "topicIds": list(self.topic_ids),
            "policyRef": INTERACTION_POLICY_REF,
            "structureNote": NOT_CLASSICAL,
        }


def _rank(groups: dict, group_id: str) -> int:
    state = groups.get(group_id) or {}
    return _states.PROMINENCE_RANK.get(str(state.get("prominence") or ""), 0)


def evaluate(chart: dict, states: dict = None) -> list:
    """Every interaction this chart licenses, in registry order.

    An empty list is a perfectly ordinary answer and is the right one for a chart with only one loud
    group. Padding it would be the failure §9 opens with.
    """
    st = states or _states.bazi_states(chart)
    groups = st.get("groups") or {}
    out = []
    for rule_id, rule in RULES.items():
        left_rank = _rank(groups, rule.left_group)
        right_rank = _rank(groups, rule.right_group)
        if left_rank < MIN_RANK or right_rank < MIN_RANK:
            continue
        if left_rank == right_rank:
            emphasis = EMPHASIS_BALANCED
        elif left_rank > right_rank:
            emphasis = EMPHASIS_LEFT
        else:
            emphasis = EMPHASIS_RIGHT
        left = groups[rule.left_group]
        right = groups[rule.right_group]
        out.append(BaziInteractionFiring(
            rule_id=rule_id,
            left_group=rule.left_group,
            right_group=rule.right_group,
            left_prominence=str(left.get("prominence") or ""),
            right_prominence=str(right.get("prominence") or ""),
            emphasis=emphasis,
            title_vi=rule.title_vi,
            meaning_vi=rule.meaning_vi[emphasis],
            positive_expression_vi=rule.positive_expression_vi,
            risk_expression_vi=rule.risk_expression_vi,
            limitations_vi=rule.limitations_vi,
            evidence_vi=(
                f"{left.get('groupVi')} — {left.get('prominenceVi')} "
                f"({left.get('strengthVerdictVi')}, {left.get('gatesPassed')}/3 cửa)",
                f"{right.get('groupVi')} — {right.get('prominenceVi')} "
                f"({right.get('strengthVerdictVi')}, {right.get('gatesPassed')}/3 cửa)",
            ),
            dimensions=rule.dimensions,
            topic_ids=rule.topic_ids,
        ))
    return out


def firings_for_topic(firings, topic_id: str) -> list:
    """The subset of :func:`evaluate`'s answer that speaks to one topic."""
    return [f for f in firings if topic_id in f.topic_ids]


def registry_report() -> dict:
    """What ``bazi_interaction_rules.json`` publishes."""
    return {
        "policyRef": INTERACTION_POLICY_REF,
        "kind": INTERACTION_KIND,
        "structureNote": NOT_CLASSICAL,
        "minProminenceRank": MIN_RANK,
        "minProminence": "PRESENT",
        "emphases": list(EMPHASES),
        "ruleCount": len(RULES),
        "rules": [r.to_dict() for r in RULES.values()],
    }
