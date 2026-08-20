"""``FR_BAZI_PRODUCT_INTERPRETATION_POLICY_v1.0`` — approved meaning for Bát Tự technical states.

**What this module is for.** The Bát Tự engine has been correct and silent. It locks all 100 thập
thần cells, it locks the seasonal table and the three strength gates, it computes the luck run from
real solar terms — and a normal reader was shown a luck-pillar table and the sentence "Bát Tự được
xem song song trong phần này." Everything that would let someone answer *what does my Bát Tự say
about me* stayed inside the engine.

This module is the missing authority layer, and it is deliberately a **copy of the shape** that
already works for Tử Vi in :mod:`fate_reader.product_interpretation`:

    CANONICAL BAZI FACTS → BAZI TECHNICAL STATES → **BAZI PRODUCT INTERPRETATION** → SYNTHESIS

*The Tử Vi module is not imported for its rules and is not modified.* It is imported for its closed
vocabularies — dimensions, topic ids, and the two forbidden-language lists — because a second copy of
those would drift, and a Bát Tự reading that uses a dimension Tử Vi has never heard of cannot be
cross-checked against it later.

**The authority rule, stated once.** A ``PRODUCT_INTERPRETATION`` does not need an edition and a page
for every proposition, and this policy does not pretend otherwise. What it does require, of every
rule, without exception:

===========================  =====================================================================
``rule_id`` / ``version``    a name that can be quoted in a report and traced in a diff
``input_fact_types``         which canonical fact families it reads
``input_conditions``         the **exact technical state**, as data a test can evaluate
``scope``                    which family it belongs to
``dimensions``               approved meaning dimensions, from the closed shared vocabulary
``luan_giai_vi``             the approved meaning
``positive_expression_vi``   how it expresses well
``risk_expression_vi``       what it costs
``conditions_vi``            limitations that must travel with the meaning
``user_summary_vi``          the one line a reader carries away
===========================  =====================================================================

**The LLM may phrase an approved meaning. It may not invent one.** Every string a reader sees comes
from a rule in this registry; the model's licence is prose, never propositions (§38). Nothing in this
module calls a model, and the reading is complete without one.

**What is deliberately not here.** No rule reads a Dụng Thần, a Hỷ or a Kỵ thần — the engine has no
deterministic method for them and :func:`bazi_states.dung_than_audit` gates them at
``DUNG_THAN_NOT_READY``. No rule assigns a 格局. :func:`_assert_audit` refuses to build the registry
if either capability ever appears to exist without the rules being reviewed for it, so the gate
cannot rot into a comment.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import bazi_states as _states
from . import product_interpretation as _pi

# --- Policy identity -----------------------------------------------------------------------------

POLICY_ID = "FR_BAZI_PRODUCT_INTERPRETATION_POLICY"
POLICY_VERSION = "1.0"
POLICY_REF = f"{POLICY_ID}_v{POLICY_VERSION}"

#: Authority levels. The same six the Tử Vi policy uses, re-exported so a Bát Tự record and a Tử Vi
#: record can be compared without translating between two spellings of one idea.
AUTHORITY_CANONICAL_FACT = "CANONICAL_FACT"
AUTHORITY_SOURCE_BACKED = "SOURCE_BACKED_INTERPRETATION"
AUTHORITY_PRODUCT_INTERPRETATION = _pi.AUTHORITY_PRODUCT_INTERPRETATION
AUTHORITY_PRODUCT_SYNTHESIS = _pi.AUTHORITY_PRODUCT_SYNTHESIS
AUTHORITY_PRODUCT_CROSSCHECK = _pi.AUTHORITY_PRODUCT_CROSSCHECK
AUTHORITY_UNSUPPORTED = "UNSUPPORTED"

STATUS_ACTIVE = _pi.STATUS_ACTIVE
STATUS_DRAFT = _pi.STATUS_DRAFT
STATUS_WITHDRAWN = _pi.STATUS_WITHDRAWN

# --- Scopes --------------------------------------------------------------------------------------

SCOPE_DAY_MASTER = "BAZI_DAY_MASTER"
SCOPE_DAY_MASTER_STRENGTH = "BAZI_DAY_MASTER_STRENGTH"
SCOPE_TEN_GOD_GROUP = "BAZI_TEN_GOD_GROUP"
SCOPE_TEN_GOD_EXACT = "BAZI_TEN_GOD_EXACT"

#: Reading order, and therefore **thesis order**. The strength verdict leads because it is the one
#: statement that re-colours every other one: the same Thực Thương means a different thing to a day
#: master that can carry it and to one that cannot. The day master's own nature comes last of the
#: three chart-wide families on purpose — §6 is explicit that it is the baseline, not the reading,
#: and leading on it is how every Ất Mộc chart ends up with the same paragraph (§33).
SCOPE_READING_ORDER: tuple[str, ...] = (
    SCOPE_DAY_MASTER_STRENGTH,
    SCOPE_TEN_GOD_GROUP,
    SCOPE_DAY_MASTER,
    SCOPE_TEN_GOD_EXACT,
)

# Shared closed vocabularies. Imported, never redefined — see the module docstring.
DIMENSIONS = _pi.DIMENSIONS
TOPIC_IDS = _pi.TOPIC_IDS
D = _pi  # short alias so the rule table below stays readable

TOPIC_PERSONALITY = _pi.TOPIC_PERSONALITY
TOPIC_CAREER = _pi.TOPIC_CAREER
TOPIC_FINANCE = _pi.TOPIC_FINANCE
TOPIC_RELATIONSHIP = _pi.TOPIC_RELATIONSHIP
TOPIC_FAMILY = _pi.TOPIC_FAMILY
TOPIC_SOCIAL = _pi.TOPIC_SOCIAL
TOPIC_HEALTH = _pi.TOPIC_HEALTH
TOPIC_INNER_LIFE = _pi.TOPIC_INNER_LIFE


class BaziRuleError(ValueError):
    """A Bát Tự product rule is malformed, overclaiming, or fires on a capability that does not exist."""


# --- The rule record -----------------------------------------------------------------------------


@dataclass(frozen=True)
class BaziProductRule:
    """One approved Bát Tự product interpretation: one technical state, one meaning, six parts.

    The field names deliberately match :class:`product_interpretation.ProductRule`. Two registries
    with the same shape can be read by one renderer, checked by one linter and compared by one
    cross-check; two registries with the same *purpose* and different shapes cannot.

    The constructor enforces what the policy above promises, at construction rather than at render
    time, so a rule that overclaims cannot exist in the registry even transiently.
    """

    rule_id: str
    rule_version: str
    scope: str
    input_fact_types: tuple[str, ...]
    input_conditions: dict
    trang_thai_vi: str
    luan_giai_vi: str
    positive_expression_vi: tuple[str, ...]
    risk_expression_vi: tuple[str, ...]
    user_summary_vi: str
    dimensions: tuple[str, ...]
    topic_ids: tuple[str, ...]
    conditions_vi: tuple[str, ...] = ()
    authority: str = AUTHORITY_PRODUCT_INTERPRETATION
    status: str = STATUS_ACTIVE
    policy_ref: str = POLICY_REF
    note: str = ""

    def all_text(self) -> tuple[str, ...]:
        return (
            (self.trang_thai_vi, self.luan_giai_vi, self.user_summary_vi)
            + tuple(self.positive_expression_vi)
            + tuple(self.risk_expression_vi)
            + tuple(self.conditions_vi)
        )

    def __post_init__(self) -> None:
        if self.scope not in SCOPE_READING_ORDER:
            raise BaziRuleError(f"{self.rule_id}: scope lạ: {self.scope!r}")
        if not self.input_fact_types:
            raise BaziRuleError(f"{self.rule_id}: rule không có đầu vào dữ kiện")
        if not self.input_conditions:
            raise BaziRuleError(f"{self.rule_id}: rule không có điều kiện trạng thái kỹ thuật")
        # Both halves of the balance are required. A rule with only upside is an advert, and one with
        # only downside is a warning; neither is an interpretation.
        if not self.positive_expression_vi:
            raise BaziRuleError(f"{self.rule_id}: thiếu MẶT THUẬN")
        if not self.risk_expression_vi:
            raise BaziRuleError(f"{self.rule_id}: thiếu ĐIỂM CẦN LƯU Ý")
        if not self.user_summary_vi:
            raise BaziRuleError(f"{self.rule_id}: thiếu NÓI GỌN")
        unknown = [d for d in self.dimensions if d not in DIMENSIONS]
        if unknown:
            raise BaziRuleError(f"{self.rule_id}: dimension ngoài từ vựng đóng: {unknown}")
        if not self.dimensions:
            raise BaziRuleError(f"{self.rule_id}: rule không khai báo dimension nào")
        unknown_topics = [t for t in self.topic_ids if t not in TOPIC_IDS]
        if unknown_topics:
            raise BaziRuleError(f"{self.rule_id}: topic lạ: {unknown_topics}")
        if not self.topic_ids:
            raise BaziRuleError(f"{self.rule_id}: rule không thuộc topic nào")
        # §39. The same two blunt lists the Tử Vi policy uses, applied to the same shipped strings.
        bad_abs: list[str] = []
        bad_sub: list[str] = []
        for text in self.all_text():
            bad_abs.extend(_pi._scan(text, _pi.FORBIDDEN_ABSOLUTES))
            bad_sub.extend(_pi._scan(text, _pi.FORBIDDEN_SUBJECTS))
        if bad_abs:
            raise BaziRuleError(f"{self.rule_id}: ngôn ngữ tuyệt đối bị cấm: {sorted(set(bad_abs))}")
        if bad_sub:
            raise BaziRuleError(f"{self.rule_id}: chủ đề bị cấm: {sorted(set(bad_sub))}")


def _rule(**kwargs) -> BaziProductRule:
    return BaziProductRule(**kwargs)


# --- Family A: the ten nhật chủ (§6) --------------------------------------------------------------
#
# One rule per day master. §6 asks for behavioural orientation, flexibility vs directness, expression
# style, decision tendency, strengths and shadow — and closes with the sentence this family is
# shaped by: *Day Master is the baseline, not the whole reading*. So every rule here is written to be
# **combined**, never to stand alone: its dimensions are the ones a strength verdict and a ten god
# profile then qualify, and SCOPE_READING_ORDER puts it behind both.

_DAY_MASTER_RULES: tuple[BaziProductRule, ...] = (
    _rule(
        rule_id="BPR_DAY_MASTER_GIAP_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Giáp"},
        trang_thai_vi="Nhật chủ Giáp — Mộc dương, thân cây lớn.",
        luan_giai_vi=(
            "Giáp là Mộc dương: hướng đi lên, đi thẳng và giữ một trục rõ ràng. Người mang nhật chủ "
            "này thường có cảm giác cần một hướng để tiến tới, và làm việc tốt nhất khi biết mình "
            "đang đi về đâu. Cách xử lý vấn đề thiên về đối diện trực tiếp hơn là đi vòng."
        ),
        positive_expression_vi=(
            "Giữ được hướng dài hạn, ít bị kéo lệch bởi việc trước mắt.",
            "Đáng tin trong vai trò cần người đứng mũi chịu sào, nói được làm được.",
            "Khi đã chọn, thường theo đến nơi thay vì bỏ giữa chừng.",
        ),
        risk_expression_vi=(
            "Đi thẳng nên dễ va, nhất là khi hoàn cảnh cần uốn theo một chút.",
            "Khi hướng đã định mà thực tế đổi, việc quay đầu thường tốn sức hơn người khác.",
        ),
        user_summary_vi="Cần một hướng rõ để đi, và đi thẳng hơn là đi vòng.",
        dimensions=(D.DIM_SELF_DIRECTION, D.DIM_DEVELOPMENT_STYLE, D.DIM_DECISION_STYLE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_INNER_LIFE),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
    _rule(
        rule_id="BPR_DAY_MASTER_AT_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Ất"},
        trang_thai_vi="Nhật chủ Ất — Mộc âm, cây mềm, dây leo.",
        luan_giai_vi=(
            "Ất là Mộc âm: vẫn là hướng sinh trưởng, nhưng đi bằng cách uốn theo chỗ có thể đi được "
            "thay vì xuyên qua. Người mang nhật chủ này thường bền hơn là cứng — chịu được hoàn cảnh "
            "không thuận trong thời gian dài, và tìm đường lách thay vì đối đầu. Sức của Ất nằm ở "
            "chỗ nó không gãy."
        ),
        positive_expression_vi=(
            "Thích nghi nhanh với môi trường và với người, ít tiêu hao vì va chạm.",
            "Bền bỉ trong việc dài, chịu được giai đoạn chưa có kết quả.",
            "Biết mượn thế của hoàn cảnh và của người khác thay vì làm một mình.",
        ),
        risk_expression_vi=(
            "Uốn theo lâu ngày dễ thành khó nói rõ mình muốn gì.",
            "Khi cần một quyết định dứt khoát, việc chọn có thể bị kéo dài hơn cần thiết.",
        ),
        user_summary_vi="Mềm mà bền: đi vòng được, chịu được, nhưng cần tự nhắc mình muốn gì.",
        dimensions=(D.DIM_ADAPTATION, D.DIM_SELF_DIRECTION, D.DIM_STABILITY),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_INNER_LIFE),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
    _rule(
        rule_id="BPR_DAY_MASTER_BINH_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Bính"},
        trang_thai_vi="Nhật chủ Bính — Hỏa dương, ánh sáng toả rộng.",
        luan_giai_vi=(
            "Bính là Hỏa dương: sáng ra ngoài, và sáng đều. Người mang nhật chủ này thường để lộ "
            "trạng thái của mình khá nhanh, nhiệt với việc và với người, và có khả năng làm ấm cả "
            "một nhóm. Cách nghĩ thiên về cởi mở và bao quát hơn là giữ kín và soi kỹ."
        ),
        positive_expression_vi=(
            "Truyền được năng lượng cho nhóm, dễ khiến việc khởi động.",
            "Thẳng thắn và ít giấu, nên người xung quanh biết đang đứng ở đâu với mình.",
            "Nhìn được bức tranh chung thay vì kẹt trong chi tiết.",
        ),
        risk_expression_vi=(
            "Toả nhiều thì hao nhiều — dễ cạn sức sau một đợt dốc hết mình.",
            "Cảm xúc lộ ra nhanh, đôi khi trước khi kịp cân nhắc lời.",
        ),
        user_summary_vi="Sáng và ấm ra bên ngoài; việc cần giữ là nhịp, không phải nhiệt.",
        dimensions=(D.DIM_EXPRESSION_MODE, D.DIM_ENERGY_MANAGEMENT, D.DIM_INITIATIVE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_SOCIAL, TOPIC_INNER_LIFE),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
    _rule(
        rule_id="BPR_DAY_MASTER_DINH_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Đinh"},
        trang_thai_vi="Nhật chủ Đinh — Hỏa âm, ngọn đèn soi gần.",
        luan_giai_vi=(
            "Đinh là Hỏa âm: không toả rộng mà soi kỹ một vùng. Người mang nhật chủ này thường tinh "
            "ý với chi tiết và với người, ấm theo cách riêng tư hơn là theo cách ồn ào, và bền hơn "
            "vẻ ngoài cho thấy. Cách nghĩ thiên về chăm chút và làm cho đúng."
        ),
        positive_expression_vi=(
            "Nhìn ra chi tiết và sắc thái mà người khác bỏ qua.",
            "Giữ được sự ấm áp lâu dài trong quan hệ gần.",
            "Làm việc cần độ tinh và độ kiên nhẫn tốt hơn việc cần bùng nổ.",
        ),
        risk_expression_vi=(
            "Soi kỹ dễ thành nghĩ nhiều, nhất là về chuyện đã qua.",
            "Ngọn đèn cần được che gió: môi trường quá ồn hoặc quá áp lực làm hao nhanh.",
        ),
        user_summary_vi="Soi gần và soi kỹ; cần môi trường yên để giữ được sáng.",
        dimensions=(D.DIM_ATTENTION_FOCUS, D.DIM_INNER_STABILITY, D.DIM_RELATIONAL_STYLE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_RELATIONSHIP, TOPIC_INNER_LIFE),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
    _rule(
        rule_id="BPR_DAY_MASTER_MAU_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Mậu"},
        trang_thai_vi="Nhật chủ Mậu — Thổ dương, đất dày, núi đê.",
        luan_giai_vi=(
            "Mậu là Thổ dương: chịu tải và giữ chỗ. Người mang nhật chủ này thường là chỗ dựa của "
            "người khác trước khi tự nhận mình cần chỗ dựa, đổi chậm và đổi có lý do. Cách nghĩ "
            "thiên về ổn định, thực tế và bền vững hơn là mới lạ."
        ),
        positive_expression_vi=(
            "Gánh được việc nặng và việc dài mà không đổ.",
            "Là điểm ổn định trong nhóm hoặc trong nhà khi mọi thứ xáo trộn.",
            "Quyết định thường đứng được lâu vì đã cân nhắc kỹ.",
        ),
        risk_expression_vi=(
            "Đổi chậm nên dễ giữ một cách làm quá lâu sau khi nó hết hợp.",
            "Nhận gánh quen tay, đến lúc quá tải mới nói.",
        ),
        user_summary_vi="Vững và chịu tải; điều cần tập là buông bớt và đổi sớm hơn.",
        dimensions=(D.DIM_STABILITY, D.DIM_EFFORT_COST, D.DIM_CHANGE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_FAMILY, TOPIC_CAREER),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
    _rule(
        rule_id="BPR_DAY_MASTER_KY_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Kỷ"},
        trang_thai_vi="Nhật chủ Kỷ — Thổ âm, đất vườn, đất trồng.",
        luan_giai_vi=(
            "Kỷ là Thổ âm: không chặn dòng mà nuôi cây. Người mang nhật chủ này thường dung nạp "
            "được nhiều loại người và nhiều loại việc, và thấy dễ chịu khi mình có ích cho ai đó. "
            "Cách nghĩ thiên về thực tế, mềm và điều hoà hơn là đặt ra chuẩn cứng."
        ),
        positive_expression_vi=(
            "Làm cho người khác lớn lên — nuôi việc, nuôi người, nuôi quan hệ.",
            "Dung hoà được các bên khác nhau mà không phải thắng ai.",
            "Xoay xở thực tế tốt trong điều kiện không lý tưởng.",
        ),
        risk_expression_vi=(
            "Nhận vào nhiều quá thì đất bạc: cho đi liên tục mà không bù lại.",
            "Ranh giới dễ mờ, nên việc của người khác hay thành việc của mình.",
        ),
        user_summary_vi="Nuôi và dung hoà; việc cần giữ là ranh giới của chính mình.",
        dimensions=(D.DIM_RELATIONAL_STYLE, D.DIM_ADAPTATION, D.DIM_RESOURCE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_FAMILY, TOPIC_RELATIONSHIP),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
    _rule(
        rule_id="BPR_DAY_MASTER_CANH_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Canh"},
        trang_thai_vi="Nhật chủ Canh — Kim dương, kim loại thô chưa mài.",
        luan_giai_vi=(
            "Canh là Kim dương: dứt khoát, cắt được. Người mang nhật chủ này thường thấy rõ đâu là "
            "vấn đề và muốn xử lý luôn, chịu được va chạm và không ngại nói thẳng. Cách quyết định "
            "thiên về nhanh và rõ hơn là cân đi cân lại."
        ),
        positive_expression_vi=(
            "Quyết được những việc người khác ngại quyết.",
            "Giữ được nguyên tắc dưới áp lực, không dễ bị lung lay.",
            "Xử lý khủng hoảng tốt hơn xử lý việc lặp đi lặp lại.",
        ),
        risk_expression_vi=(
            "Cắt nhanh nên đôi khi cắt cả phần còn dùng được, kể cả trong quan hệ.",
            "Lời thẳng dễ để lại vết mà mình không nhận ra.",
        ),
        user_summary_vi="Dứt khoát và chịu va; điều cần thêm là một nhịp chậm trước khi cắt.",
        dimensions=(D.DIM_DECISION_STYLE, D.DIM_FRICTION, D.DIM_INITIATIVE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_SOCIAL),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
    _rule(
        rule_id="BPR_DAY_MASTER_TAN_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Tân"},
        trang_thai_vi="Nhật chủ Tân — Kim âm, kim đã tinh luyện.",
        luan_giai_vi=(
            "Tân là Kim âm: sắc ở chỗ tinh chứ không ở chỗ nặng. Người mang nhật chủ này thường có "
            "yêu cầu cao về chất lượng và về hình thức, nhạy với cái chưa chỉn chu, và làm việc "
            "cần độ chính xác tốt hơn việc cần sức. Cách nghĩ thiên về chọn lọc."
        ),
        positive_expression_vi=(
            "Chuẩn cao, nên sản phẩm làm ra thường sạch và đáng tin.",
            "Nhận ra sai lệch nhỏ từ sớm, trước khi nó thành sai lệch lớn.",
            "Giữ được phong thái riêng trong môi trường đông người.",
        ),
        risk_expression_vi=(
            "Chuẩn cao áp lên chính mình thành khó hài lòng.",
            "Nhạy với lời nhận xét hơn vẻ ngoài thể hiện.",
        ),
        user_summary_vi="Tinh và chọn lọc; cần hạ chuẩn với chính mình trước khi hạ với người khác.",
        dimensions=(D.DIM_ATTENTION_FOCUS, D.DIM_EXPRESSION_MODE, D.DIM_INNER_STABILITY),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_INNER_LIFE),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
    _rule(
        rule_id="BPR_DAY_MASTER_NHAM_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Nhâm"},
        trang_thai_vi="Nhật chủ Nhâm — Thủy dương, sông lớn, biển.",
        luan_giai_vi=(
            "Nhâm là Thủy dương: rộng và động. Người mang nhật chủ này thường cần không gian, khó "
            "chịu khi bị bó vào một khuôn hẹp, và nghĩ theo hướng liên kết nhiều thứ lại với nhau. "
            "Cách làm việc thiên về linh hoạt và tìm đường mới hơn là đi lại đường cũ."
        ),
        positive_expression_vi=(
            "Nối được những mảng tưởng không liên quan thành một hướng đi.",
            "Xoay chuyển nhanh khi tình thế đổi.",
            "Chịu được tình thế còn mơ hồ tốt hơn phần đông.",
        ),
        risk_expression_vi=(
            "Rộng mà không có bờ thì tản: nhiều hướng cùng lúc, ít hướng đi tới cùng.",
            "Nhu cầu tự do dễ bị người gần đọc thành thiếu cam kết.",
        ),
        user_summary_vi="Rộng và linh hoạt; thứ cần nhất là bờ — một khuôn tự đặt cho mình.",
        dimensions=(D.DIM_CHANGE, D.DIM_ADAPTATION, D.DIM_ENVIRONMENT),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_RELATIONSHIP),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
    _rule(
        rule_id="BPR_DAY_MASTER_QUY_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER,
        input_fact_types=("bazi_day_master",),
        input_conditions={"stem": "Quý"},
        trang_thai_vi="Nhật chủ Quý — Thủy âm, mưa và sương, nước thấm.",
        luan_giai_vi=(
            "Quý là Thủy âm: không cuốn mà thấm. Người mang nhật chủ này thường cảm nhận sớm và "
            "sâu, giữ nhiều thứ ở bên trong, và ảnh hưởng tới người khác theo cách chậm mà lâu. "
            "Cách nghĩ thiên về quan sát trước, kết luận sau."
        ),
        positive_expression_vi=(
            "Đọc được không khí và tâm trạng của người khác sớm.",
            "Thấm việc nhanh — học bằng cách ngấm chứ không cần dạy kỹ.",
            "Bền theo kiểu nước: không ồn nhưng đi được xa.",
        ),
        risk_expression_vi=(
            "Giữ trong nhiều quá thì tự mình gánh phần lẽ ra nên nói ra.",
            "Nhận vào cảm xúc của người xung quanh rồi tưởng là của mình.",
        ),
        user_summary_vi="Thấm và cảm sớm; việc cần tập là nói ra thay vì giữ lại.",
        dimensions=(D.DIM_INNER_STABILITY, D.DIM_KNOWLEDGE, D.DIM_RELATIONAL_STYLE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_INNER_LIFE, TOPIC_RELATIONSHIP),
        conditions_vi=("Nhật chủ là nền, không phải toàn bộ lá số — phần mạnh yếu và thập thần bên dưới mới nói người này dùng nền đó ra sao.",),
    ),
)


# --- Family B: nhật chủ mạnh yếu (§7) -------------------------------------------------------------
#
# Four rules, one per verdict the locked strength engine actually produces. ``ABSENT`` is not here:
# it is a state of an *element in the chart*, and a day master is present in its own chart by
# definition, so a rule for it would be a rule that can never fire.
#
# §7 is explicit about what this family may not do — "do NOT simply say strong = good, weak = bad" —
# and the four rules below are written against that. Each says the same four things in its own terms:
# how well the person carries their own element, how much of the direction comes from inside, how
# much the environment matters, and whether the structure tends to want support or release.

_STRENGTH_RULES: tuple[BaziProductRule, ...] = (
    _rule(
        rule_id="BPR_DM_STRENGTH_STRONG_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER_STRENGTH,
        input_fact_types=("bazi_day_master_strength",),
        input_conditions={"strengthVerdict": "STRONG"},
        trang_thai_vi="Nhật chủ vượng — qua cả ba cửa: đắc lệnh, đắc địa, đắc thế.",
        luan_giai_vi=(
            "Cả ba cửa đều thuận, nên nhật chủ tự đứng được: mùa nâng, có gốc trong địa chi, và có "
            "can trợ ở thiên can. Trong thực tế, điều này thường đọc ra thành một người tự đi được "
            "mà không cần dựa nhiều, và giữ được hướng của mình khi hoàn cảnh đổi. Đổi lại, cấu "
            "trúc này thường cần chỗ để xả ra hơn là cần thêm người nâng."
        ),
        positive_expression_vi=(
            "Tự chủ cao: quyết được và chịu trách nhiệm được với quyết định của mình.",
            "Chịu được áp lực và môi trường khắc nghiệt lâu hơn phần đông.",
            "Ít phụ thuộc vào việc ai đó phải nâng đỡ mới đi được.",
        ),
        risk_expression_vi=(
            "Đủ sức nên dễ ôm việc, và ôm lâu hơn mức cần thiết.",
            "Khi không có chỗ xả — việc để làm, thứ để tạo ra — sức thừa dễ quay vào bên trong.",
        ),
        user_summary_vi="Tự đứng được; thứ cần tìm là chỗ để dùng sức, không phải chỗ để dựa.",
        dimensions=(D.DIM_SELF_DIRECTION, D.DIM_ENERGY_MANAGEMENT, D.DIM_STABILITY),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_INNER_LIFE),
        conditions_vi=(
            "Vượng ở đây là một phán định kỹ thuật về việc nhật chủ có được nâng hay không, không phải một lời khen.",
        ),
    ),
    _rule(
        rule_id="BPR_DM_STRENGTH_LEANING_STRONG_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER_STRENGTH,
        input_fact_types=("bazi_day_master_strength",),
        input_conditions={"strengthVerdict": "LEANING_STRONG"},
        trang_thai_vi="Nhật chủ thiên vượng — qua hai trong ba cửa.",
        luan_giai_vi=(
            "Hai cửa thuận, một cửa không. Nhật chủ đứng được bằng chính nó trong phần lớn tình "
            "huống, nhưng vẫn có một mặt mà hoàn cảnh nói lớn tiếng hơn. Đây thường là cấu trúc "
            "vừa đủ tự chủ để không bị cuốn, vừa còn đủ nhạy để không đóng lại — và cửa nào không "
            "qua thì chính chỗ đó là chỗ cần điều kiện bên ngoài."
        ),
        positive_expression_vi=(
            "Tự đi được nhưng vẫn hợp tác được, không phải chọn một trong hai.",
            "Giữ được mình trong môi trường mạnh mà không phải dựng tường.",
            "Đủ sức để nhận việc lớn, đủ mềm để nhận góp ý.",
        ),
        risk_expression_vi=(
            "Vì phần lớn thời gian tự lo được nên hay quên rằng có một mặt cần được hỗ trợ.",
            "Cửa không qua thường là chỗ hao sức âm thầm, không thành sự cố nên không ai để ý.",
        ),
        user_summary_vi="Đủ tự chủ, còn một mặt cần điều kiện bên ngoài — biết nó ở đâu là đủ.",
        dimensions=(D.DIM_SELF_DIRECTION, D.DIM_ADAPTATION, D.DIM_EFFORT_COST),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_INNER_LIFE),
        conditions_vi=(
            "Thiên vượng là phán định hai-trên-ba cửa, không phải một mức điểm — phần cơ sở bên dưới nói rõ cửa nào không qua.",
        ),
    ),
    _rule(
        rule_id="BPR_DM_STRENGTH_LEANING_WEAK_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER_STRENGTH,
        input_fact_types=("bazi_day_master_strength",),
        input_conditions={"strengthVerdict": "LEANING_WEAK"},
        trang_thai_vi="Nhật chủ thiên nhược — qua một trong ba cửa.",
        luan_giai_vi=(
            "Một cửa thuận, hai cửa không. Nhật chủ có chỗ bám nhưng chưa dày, nên môi trường, "
            "người xung quanh và thời điểm nói khá lớn tiếng trong kết quả. Cấu trúc này thường "
            "đọc ra thành người đi cùng người khác thì xa hơn đi một mình, và được lợi rõ khi có "
            "nền — kiến thức, chỗ dựa, một khuôn làm việc ổn định."
        ),
        positive_expression_vi=(
            "Nhạy với hoàn cảnh, nên chọn đúng thời điểm và đúng người tốt hơn.",
            "Học và nhận hỗ trợ dễ, ít bị cái tôi chắn đường.",
            "Hợp tác tự nhiên, làm trong nhóm thường ra kết quả hơn làm đơn độc.",
        ),
        risk_expression_vi=(
            "Khi môi trường xấu đi, sức chống chịu xuống nhanh hơn mình tưởng.",
            "Nhận quá nhiều việc nặng cùng lúc thì phần hao là phần sức khoẻ và tinh thần.",
        ),
        user_summary_vi="Đi cùng người và có nền thì xa hơn hẳn đi một mình.",
        dimensions=(D.DIM_ENVIRONMENT, D.DIM_RESOURCE, D.DIM_ENERGY_MANAGEMENT),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_HEALTH, TOPIC_INNER_LIFE),
        conditions_vi=(
            "Thiên nhược là phán định về việc nhật chủ được nâng tới đâu, không phải một nhận xét về năng lực.",
        ),
    ),
    _rule(
        rule_id="BPR_DM_STRENGTH_WEAK_v1",
        rule_version="1.0",
        scope=SCOPE_DAY_MASTER_STRENGTH,
        input_fact_types=("bazi_day_master_strength",),
        input_conditions={"strengthVerdict": "WEAK"},
        trang_thai_vi="Nhật chủ nhược — không qua cửa nào trong ba.",
        luan_giai_vi=(
            "Không cửa nào thuận: mùa không nâng, không có gốc trong địa chi, không có can trợ. "
            "Cấu trúc này nói rằng phần lớn lực trong lá số nằm ở những thứ *khác* nhật chủ — nên "
            "cách đi hiệu quả thường là mượn lực thay vì chống lại nó: dựa vào nền, vào người, vào "
            "hệ thống, và chọn môi trường thay vì cố đổi môi trường."
        ),
        positive_expression_vi=(
            "Rất nhạy với dòng chảy xung quanh, nên bắt nhịp và bắt cơ hội tốt.",
            "Hợp vai trò đi cùng một hệ thống mạnh hơn là vai trò tự dựng từ đầu một mình.",
            "Ít bị cái tôi cản, nên học nhanh và xoay hướng nhanh.",
        ),
        risk_expression_vi=(
            "Gánh việc quá sức trong thời gian dài là chỗ hao lớn nhất của cấu trúc này.",
            "Khi xung quanh đổi nhịp liên tục, cảm giác về hướng của mình dễ bị mờ.",
        ),
        user_summary_vi="Mượn lực thì đi được xa; chọn môi trường quan trọng hơn cố sức.",
        dimensions=(D.DIM_ENVIRONMENT, D.DIM_ADAPTATION, D.DIM_EFFORT_COST),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_HEALTH, TOPIC_INNER_LIFE),
        conditions_vi=(
            "Nhược là phán định kỹ thuật về ba cửa, không phải một lời đánh giá về người.",
        ),
    ),
)


# --- Family C: the five human dimensions (§12) -----------------------------------------------------
#
# Twenty rules: five thập thần groups × four prominence states. This is the family that carries §9
# (five elements *in relation to the day master*) and §12 (the ten gods grouped into something a
# reader recognises) at once — because on any given chart the two are the same statement. ``Tài`` is
# a group of two gods, and it is also whichever element the day master controls; naming the element
# beside the group is what keeps the reading chart-specific instead of a lookup on the group name.
#
# ``ABSENT_OR_MINIMAL`` is a rule, not a gap. A missing force is one of the most informative things a
# chart says, and leaving it unwritten is how "you have no Ấn" became "you have no way to recover"
# in an earlier reading — a claim about *recovery* extracted from a fact about *inheritance*.

_GROUP_RULES: tuple[BaziProductRule, ...] = (
    # --- PEERS / Tỷ Kiếp -------------------------------------------------------------------------
    _rule(
        rule_id="BPR_GROUP_PEERS_PROMINENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "PEERS", "prominence": "PROMINENT"},
        trang_thai_vi="Tỷ Kiếp nổi rõ — nhóm bản thân, tự chủ và đồng đẳng đang mạnh.",
        luan_giai_vi=(
            "Lực cùng hành với nhật chủ nổi rõ trong lá số, và nó có mặt ở chỗ nhìn thấy được. "
            "Trong thực tế, điều này thường đọc ra thành nhu cầu tự quyết cao: làm theo cách của "
            "mình, khó chịu khi bị kèm sát, và cần được tin trước khi được kiểm. Anh em, bạn bè, "
            "cộng sự cũng đóng vai trò lớn — vừa là chỗ dựa vừa là chỗ va."
        ),
        positive_expression_vi=(
            "Tự lo được phần việc của mình mà không cần ai đứng sau nhắc.",
            "Đứng cùng người ngang hàng tốt: hợp tác kiểu đối tác hơn là kiểu cấp trên cấp dưới.",
            "Giữ được lập trường khi bị ép.",
        ),
        risk_expression_vi=(
            "Tự chủ mạnh dễ thành khó chia việc và khó nhận người cùng làm.",
            "Nhóm đồng đẳng đông thì phần chia cũng nhiều — cạnh tranh và chia sẻ nguồn lực là chuyện thường trực.",
        ),
        user_summary_vi="Cần được tự quyết; bạn bè cộng sự vừa là lực đẩy vừa là chỗ phải chia.",
        dimensions=(D.DIM_SELF_DIRECTION, D.DIM_RELATIONAL_STYLE, D.DIM_FRICTION),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_SOCIAL, TOPIC_FINANCE, TOPIC_RELATIONSHIP),
    ),
    _rule(
        rule_id="BPR_GROUP_PEERS_PRESENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "PEERS", "prominence": "PRESENT"},
        trang_thai_vi="Tỷ Kiếp có mặt — tự chủ đủ dùng, không lấn.",
        luan_giai_vi=(
            "Nhóm bản thân có mặt ở mức vừa: đủ để giữ được chính kiến, chưa tới mức phải làm mọi "
            "thứ theo ý mình. Người có cấu trúc này thường vừa làm việc nhóm được vừa tự chạy "
            "được, và chọn cái nào là tuỳ việc chứ không tuỳ tính."
        ),
        positive_expression_vi=(
            "Chuyển được giữa làm cùng người và làm một mình mà không thấy khó.",
            "Có chính kiến nhưng vẫn nghe được ý khác.",
        ),
        risk_expression_vi=(
            "Vì linh hoạt nên đôi khi để người khác quyết hộ những việc đáng lẽ tự quyết.",
            "Trong nhóm mạnh, tiếng nói riêng dễ bị lẫn.",
        ),
        user_summary_vi="Tự chủ vừa đủ: làm nhóm được, tự chạy được, chọn theo việc.",
        dimensions=(D.DIM_SELF_DIRECTION, D.DIM_ADAPTATION),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_SOCIAL, TOPIC_RELATIONSHIP),
    ),
    _rule(
        rule_id="BPR_GROUP_PEERS_WEAK_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "PEERS", "prominence": "WEAKLY_EXPRESSED"},
        trang_thai_vi="Tỷ Kiếp mờ nhạt — lực đồng đẳng có nhưng không nói lớn.",
        luan_giai_vi=(
            "Nhóm bản thân có trong lá số nhưng không nổi lên. Người có cấu trúc này thường ít đặt "
            "cái tôi ra trước, dễ nhường, và định hướng của mình hay hình thành theo hoàn cảnh và "
            "theo người xung quanh hơn là tự phát."
        ),
        positive_expression_vi=(
            "Dễ hợp tác, ít tạo va chạm không cần thiết.",
            "Ít bị cái tôi che mắt nên nhìn tình huống tương đối khách quan.",
        ),
        risk_expression_vi=(
            "Nhường quen thành khó đòi phần của mình, kể cả phần chính đáng.",
            "Khi phải tự quyết một mình, cảm giác chông chênh rõ hơn người khác.",
        ),
        user_summary_vi="Ít đặt cái tôi ra trước; việc cần tập là đòi phần của mình.",
        dimensions=(D.DIM_SELF_DIRECTION, D.DIM_ATTACHMENT),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_SOCIAL, TOPIC_INNER_LIFE, TOPIC_RELATIONSHIP),
    ),
    _rule(
        rule_id="BPR_GROUP_PEERS_ABSENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "PEERS", "prominence": "ABSENT_OR_MINIMAL"},
        trang_thai_vi="Tỷ Kiếp khuyết — hành cùng nhật chủ không xuất hiện.",
        luan_giai_vi=(
            "Không có lực đồng đẳng nào trong tứ trụ ngoài chính nhật chủ. Điều này nói rằng cấu "
            "trúc không có sẵn một nhóm ngang hàng để dựa vào hay để chia với — chứ không nói rằng "
            "người này không có bạn. Trong thực tế nó thường đọc ra thành đi một mình khá sớm, và "
            "quan hệ ngang hàng là thứ được xây chứ không phải thứ có sẵn."
        ),
        positive_expression_vi=(
            "Ít phải chia phần: nguồn lực đến thì phần lớn thuộc về mình.",
            "Sớm quen với việc tự chịu trách nhiệm.",
        ),
        risk_expression_vi=(
            "Khi cần một người ngang hàng để dựa, chỗ đó thường trống.",
            "Việc gì cũng tự làm thì trần công việc thấp hơn mức đáng lẽ đạt được.",
        ),
        user_summary_vi="Không có sẵn nhóm ngang hàng — quan hệ đồng đẳng là thứ phải chủ động dựng.",
        dimensions=(D.DIM_SELF_DIRECTION, D.DIM_RESOURCE, D.DIM_ATTACHMENT),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_SOCIAL, TOPIC_FINANCE, TOPIC_RELATIONSHIP),
        conditions_vi=("Khuyết là nói về cấu trúc lá số, không phải nói về số lượng bạn bè ngoài đời.",),
    ),
    # --- OUTPUT / Thực Thương --------------------------------------------------------------------
    _rule(
        rule_id="BPR_GROUP_OUTPUT_PROMINENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "OUTPUT", "prominence": "PROMINENT"},
        trang_thai_vi="Thực Thương nổi rõ — nhóm thể hiện và tạo ra đang mạnh.",
        luan_giai_vi=(
            "Hành mà nhật chủ sinh ra nổi rõ: đây là cửa xả của lá số, và nó đang mở. Người có cấu "
            "trúc này thường cần *làm ra* một cái gì đó — nói, viết, dạy, thiết kế, xây — mới thấy "
            "dễ chịu, và ý tưởng đến nhanh hơn khả năng thực hiện hết. Cách nghĩ thiên về tự tìm "
            "cách của mình hơn là làm theo cách được giao."
        ),
        positive_expression_vi=(
            "Tạo ra được: sản phẩm, cách làm mới, cách diễn đạt riêng.",
            "Truyền đạt tốt — thứ mình hiểu thì làm cho người khác hiểu được.",
            "Có chỗ xả nên áp lực ít đọng lại thành ứ.",
        ),
        risk_expression_vi=(
            "Xả nhiều thì hao nhiều, nhất là khi việc chưa xong đã sang ý mới.",
            "Không thích bị bảo phải làm thế nào, nên dễ va với khuôn và với người cầm chuẩn.",
        ),
        user_summary_vi="Cần chỗ để tạo ra và nói ra; thiếu chỗ đó là thấy bí.",
        dimensions=(D.DIM_EXPRESSION_MODE, D.DIM_INITIATIVE, D.DIM_ENERGY_MANAGEMENT),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_INNER_LIFE, TOPIC_RELATIONSHIP),
    ),
    _rule(
        rule_id="BPR_GROUP_OUTPUT_PRESENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "OUTPUT", "prominence": "PRESENT"},
        trang_thai_vi="Thực Thương có mặt — cửa thể hiện mở vừa.",
        luan_giai_vi=(
            "Nhóm thể hiện có mặt ở mức vừa: nói được, làm ra được, nhưng không phải là thứ chi "
            "phối cả lá số. Người có cấu trúc này thường thể hiện khi cần thay vì thể hiện liên tục."
        ),
        positive_expression_vi=(
            "Diễn đạt được điều mình nghĩ mà không phải gồng.",
            "Có sức sáng tạo dùng được trong công việc thường ngày.",
        ),
        risk_expression_vi=(
            "Khi bận, phần sáng tạo là phần bị cắt đầu tiên và cắt mà không thấy tiếc.",
            "Ý hay dễ để đó vì chưa đủ thôi thúc đẩy nó ra ngoài.",
        ),
        user_summary_vi="Thể hiện được khi cần; giữ cho nó một chỗ cố định thì lợi hơn.",
        dimensions=(D.DIM_EXPRESSION_MODE, D.DIM_WORKING_STYLE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_RELATIONSHIP),
    ),
    _rule(
        rule_id="BPR_GROUP_OUTPUT_WEAK_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "OUTPUT", "prominence": "WEAKLY_EXPRESSED"},
        trang_thai_vi="Thực Thương mờ nhạt — cửa xả hẹp.",
        luan_giai_vi=(
            "Nhóm thể hiện có nhưng không nổi. Người có cấu trúc này thường nghĩ nhiều hơn nói, và "
            "phần bên trong ít khi được đưa ra ngoài đầy đủ. Kết quả hay tốt, nhưng quá trình thì "
            "ít ai thấy."
        ),
        positive_expression_vi=(
            "Kín và chắc: ít nói trước, làm rồi mới đưa ra.",
            "Ít bị phân tán bởi nhu cầu được nhìn thấy.",
        ),
        risk_expression_vi=(
            "Không có cửa xả thì áp lực đọng lại bên trong.",
            "Việc mình làm dễ bị đánh giá thấp hơn thực tế vì không được nói ra.",
        ),
        user_summary_vi="Nghĩ nhiều hơn nói; mở một cửa xả cố định là thứ đáng làm.",
        dimensions=(D.DIM_EXPRESSION_MODE, D.DIM_INNER_STABILITY),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_INNER_LIFE, TOPIC_HEALTH, TOPIC_RELATIONSHIP),
    ),
    _rule(
        rule_id="BPR_GROUP_OUTPUT_ABSENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "OUTPUT", "prominence": "ABSENT_OR_MINIMAL"},
        trang_thai_vi="Thực Thương khuyết — hành nhật chủ sinh ra không xuất hiện.",
        luan_giai_vi=(
            "Cấu trúc không có sẵn cửa xả. Điều này nói rằng năng lượng của nhật chủ ít có đường ra "
            "tự nhiên trong lá số — nên cách thể hiện thường phải học và phải dựng, chứ không tự "
            "đến. Nó không nói rằng người này không sáng tạo."
        ),
        positive_expression_vi=(
            "Ít bị cuốn theo nhu cầu thể hiện, nên tập trung vào việc được lâu.",
            "Nói ít nên khi nói thường có trọng lượng.",
        ),
        risk_expression_vi=(
            "Không có đường ra thì phần dồn nén dễ tích lại và ra vào lúc không chọn.",
            "Khó cho người khác biết mình đang nghĩ gì, kể cả người gần.",
        ),
        user_summary_vi="Không có cửa xả sẵn — phải tự mở một cái và giữ nó.",
        dimensions=(D.DIM_EXPRESSION_MODE, D.DIM_ENERGY_MANAGEMENT, D.DIM_INNER_STABILITY),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_INNER_LIFE, TOPIC_HEALTH, TOPIC_RELATIONSHIP),
        conditions_vi=("Khuyết là nói về cấu trúc lá số, không phải một nhận xét về khả năng sáng tạo.",),
    ),
    # --- WEALTH / Tài ----------------------------------------------------------------------------
    _rule(
        rule_id="BPR_GROUP_WEALTH_PROMINENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "WEALTH", "prominence": "PROMINENT"},
        trang_thai_vi="Tài nổi rõ — nhóm nguồn lực và triển khai đang mạnh.",
        luan_giai_vi=(
            "Hành mà nhật chủ khắc chế nổi rõ: nguồn lực, việc cụ thể và phần vật chất chiếm nhiều "
            "chỗ trong lá số. Người có cấu trúc này thường có cảm giác rõ về giá trị của thứ mình "
            "đang cầm, quy được ý tưởng thành việc làm được, và quan tâm tới kết quả đo được hơn "
            "là tới quá trình."
        ),
        positive_expression_vi=(
            "Triển khai tốt: biến kế hoạch thành thứ chạy được.",
            "Nhìn ra cơ hội thực tế và định giá được nó.",
            "Quản được thứ mình có, ít để rơi rớt.",
        ),
        risk_expression_vi=(
            "Nhiều việc và nhiều nguồn lực cùng lúc thì phần gánh cũng nặng theo.",
            "Dễ lấy kết quả đo được làm thước đo duy nhất, kể cả cho những thứ không đo được.",
        ),
        user_summary_vi="Làm ra và quản được nguồn lực; nhớ rằng không phải thứ gì cũng đo bằng con số.",
        dimensions=(D.DIM_RESOURCE, D.DIM_WORKING_STYLE, D.DIM_EFFORT_COST),
        topic_ids=(TOPIC_FINANCE, TOPIC_CAREER, TOPIC_PERSONALITY),
    ),
    _rule(
        rule_id="BPR_GROUP_WEALTH_PRESENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "WEALTH", "prominence": "PRESENT"},
        trang_thai_vi="Tài có mặt — quan hệ với nguồn lực ở mức vừa.",
        luan_giai_vi=(
            "Nhóm nguồn lực có mặt nhưng không chi phối. Người có cấu trúc này thường lo được phần "
            "vật chất của mình mà không để nó thành trung tâm, và cân giữa việc kiếm và việc sống "
            "tương đối tự nhiên."
        ),
        positive_expression_vi=(
            "Đủ thực tế để không bỏ quên phần tiền bạc.",
            "Không bị nguồn lực dẫn dắt quyết định lớn.",
        ),
        risk_expression_vi=(
            "Vì không cấp bách nên kế hoạch tài chính dài hạn hay bị hoãn.",
            "Cơ hội đến mà không nắm vì chưa thấy đủ cần.",
        ),
        user_summary_vi="Quan hệ với tiền ở mức vừa; cái thiếu thường là kế hoạch dài hạn.",
        dimensions=(D.DIM_RESOURCE, D.DIM_STABILITY),
        topic_ids=(TOPIC_FINANCE, TOPIC_CAREER),
    ),
    _rule(
        rule_id="BPR_GROUP_WEALTH_WEAK_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "WEALTH", "prominence": "WEAKLY_EXPRESSED"},
        trang_thai_vi="Tài mờ nhạt — nguồn lực có nhưng không nổi.",
        luan_giai_vi=(
            "Nhóm nguồn lực có trong lá số nhưng không nói lớn. Người có cấu trúc này thường không "
            "lấy vật chất làm động cơ chính, và phần tiền bạc hay được xử lý theo kiểu đủ dùng thay "
            "vì theo kiểu tích luỹ."
        ),
        positive_expression_vi=(
            "Ít bị tiền dẫn dắt, nên chọn việc theo tiêu chí khác và giữ được tiêu chí đó.",
            "Sống gọn, ít nhu cầu thừa.",
        ),
        risk_expression_vi=(
            "Không để ý thì phần tích luỹ mỏng dần theo thời gian.",
            "Định giá công sức của mình thấp hơn thực tế.",
        ),
        user_summary_vi="Tiền không phải động cơ chính; đổi lại cần chủ động hơn với phần tích luỹ.",
        dimensions=(D.DIM_RESOURCE, D.DIM_ATTENTION_FOCUS),
        topic_ids=(TOPIC_FINANCE, TOPIC_PERSONALITY),
    ),
    _rule(
        rule_id="BPR_GROUP_WEALTH_ABSENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "WEALTH", "prominence": "ABSENT_OR_MINIMAL"},
        trang_thai_vi="Tài khuyết — hành nhật chủ khắc chế không xuất hiện.",
        luan_giai_vi=(
            "Cấu trúc không có sẵn nhóm nguồn lực. Nói đúng phạm vi: lá số không có sẵn một kênh "
            "vật chất, nên quan hệ với tiền bạc và với việc cụ thể là thứ được học và được dựng "
            "chứ không phải thứ đến tự nhiên. Nó không nói về mức sống của một người."
        ),
        positive_expression_vi=(
            "Ít bị vật chất chi phối, nên tự do hơn khi chọn hướng.",
            "Tập trung được vào phần giá trị không đo bằng tiền.",
        ),
        risk_expression_vi=(
            "Việc quản lý phần vật chất cần một hệ thống bên ngoài, vì cấu trúc không tự nhắc.",
            "Dễ bỏ qua phần định giá công sức của mình cho tới khi thành vấn đề.",
        ),
        user_summary_vi="Không có kênh vật chất sẵn — cần một hệ thống rõ để quản phần đó.",
        dimensions=(D.DIM_RESOURCE, D.DIM_ATTENTION_FOCUS, D.DIM_STABILITY),
        topic_ids=(TOPIC_FINANCE, TOPIC_CAREER),
        conditions_vi=("Khuyết là nói về cấu trúc lá số, không phải nói về mức sống hay thu nhập.",),
    ),
    # --- OFFICER / Quan Sát ------------------------------------------------------------------------
    _rule(
        rule_id="BPR_GROUP_OFFICER_PROMINENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "OFFICER", "prominence": "PROMINENT"},
        trang_thai_vi="Quan Sát nổi rõ — nhóm trách nhiệm, chuẩn mực và áp lực đang mạnh.",
        luan_giai_vi=(
            "Hành khắc chế nhật chủ nổi rõ: chuẩn mực, trách nhiệm và áp lực là một phần thường "
            "trực của lá số này. Người có cấu trúc này thường tự đặt yêu cầu cao cho mình trước khi "
            "ai kịp đặt, làm việc có kỷ luật, và quen với việc phải đáp ứng một cái chuẩn nào đó."
        ),
        positive_expression_vi=(
            "Đáng tin trong việc có ràng buộc: giao là yên tâm.",
            "Chịu được áp lực và làm được trong môi trường yêu cầu cao.",
            "Có ý thức rõ về giới hạn và về nguyên tắc.",
        ),
        risk_expression_vi=(
            "Áp lực thường trực thì phần hao là sức khoẻ và giấc ngủ trước khi là hiệu suất.",
            "Chuẩn cao đặt lên chính mình dễ thành khó buông, khó nghỉ.",
        ),
        user_summary_vi="Trách nhiệm và chuẩn mực nói lớn; việc cần học là cho phép mình dừng.",
        dimensions=(D.DIM_FRICTION, D.DIM_EFFORT_COST, D.DIM_WORKING_STYLE),
        topic_ids=(TOPIC_CAREER, TOPIC_PERSONALITY, TOPIC_HEALTH, TOPIC_RELATIONSHIP),
    ),
    _rule(
        rule_id="BPR_GROUP_OFFICER_PRESENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "OFFICER", "prominence": "PRESENT"},
        trang_thai_vi="Quan Sát có mặt — có chuẩn, chưa tới mức đè.",
        luan_giai_vi=(
            "Nhóm trách nhiệm có mặt ở mức vừa: đủ để có kỷ luật và có ý thức về chuẩn, chưa tới "
            "mức biến mọi việc thành nghĩa vụ. Người có cấu trúc này thường làm việc trong khuôn "
            "được mà không thấy khuôn là gánh nặng."
        ),
        positive_expression_vi=(
            "Làm việc có kỷ luật mà không phải gồng.",
            "Nhận trách nhiệm ở mức mình gánh được.",
        ),
        risk_expression_vi=(
            "Khi môi trường lỏng, tự đặt kỷ luật cho mình khó hơn một chút.",
            "Chuẩn có sẵn nhưng chưa đủ mạnh để giữ khi bị đẩy.",
        ),
        user_summary_vi="Có kỷ luật vừa đủ; khi môi trường lỏng thì cần tự dựng khuôn.",
        dimensions=(D.DIM_WORKING_STYLE, D.DIM_STABILITY),
        topic_ids=(TOPIC_CAREER, TOPIC_PERSONALITY, TOPIC_RELATIONSHIP),
    ),
    _rule(
        rule_id="BPR_GROUP_OFFICER_WEAK_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "OFFICER", "prominence": "WEAKLY_EXPRESSED"},
        trang_thai_vi="Quan Sát mờ nhạt — ràng buộc bên ngoài không nói lớn.",
        luan_giai_vi=(
            "Nhóm trách nhiệm có nhưng mờ. Người có cấu trúc này thường không chịu áp lực từ chuẩn "
            "bên ngoài nhiều, và hướng đi hay do mình đặt hơn là do khuôn đặt. Kỷ luật, nếu có, là "
            "kỷ luật tự chọn."
        ),
        positive_expression_vi=(
            "Tự do hơn trong cách chọn đường, ít bị chuẩn của người khác kéo.",
            "Ít lo lắng vì kỳ vọng bên ngoài.",
        ),
        risk_expression_vi=(
            "Không có khuôn ngoài thì phải tự dựng khuôn, và việc đó tốn sức đều đặn.",
            "Trong môi trường nhiều quy tắc, cảm giác bị gò rõ hơn người khác.",
        ),
        user_summary_vi="Ít bị chuẩn ngoài đè; đổi lại kỷ luật phải tự đặt.",
        dimensions=(D.DIM_WORKING_STYLE, D.DIM_ENVIRONMENT),
        topic_ids=(TOPIC_CAREER, TOPIC_PERSONALITY, TOPIC_RELATIONSHIP),
    ),
    _rule(
        rule_id="BPR_GROUP_OFFICER_ABSENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "OFFICER", "prominence": "ABSENT_OR_MINIMAL"},
        trang_thai_vi="Quan Sát khuyết — hành khắc chế nhật chủ không xuất hiện.",
        luan_giai_vi=(
            "Cấu trúc không có sẵn lực ràng buộc. Lá số không tự mang theo một cái chuẩn bên ngoài, "
            "nên khuôn và kỷ luật là thứ người này chọn lấy chứ không phải thứ chịu đựng. Điều đó "
            "vừa là chỗ tự do vừa là chỗ phải tự lo."
        ),
        positive_expression_vi=(
            "Ít bị áp lực chuẩn mực làm mệt.",
            "Chọn đường theo ý mình mà không phải cãi với một khuôn có sẵn.",
        ),
        risk_expression_vi=(
            "Việc dài hơi cần một khuôn để bám, và khuôn đó phải tự dựng từ đầu.",
            "Khi bị đặt vào môi trường kỷ luật chặt, phần thích ứng tốn sức hơn hẳn.",
        ),
        user_summary_vi="Không có khuôn sẵn — tự dựng một cái là việc đáng đầu tư.",
        dimensions=(D.DIM_WORKING_STYLE, D.DIM_ENVIRONMENT, D.DIM_STABILITY),
        topic_ids=(TOPIC_CAREER, TOPIC_PERSONALITY, TOPIC_RELATIONSHIP),
        conditions_vi=("Khuyết là nói về cấu trúc lá số, không phải nói về mức độ có trách nhiệm của một người.",),
    ),
    # --- RESOURCE / Ấn ----------------------------------------------------------------------------
    _rule(
        rule_id="BPR_GROUP_RESOURCE_PROMINENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "RESOURCE", "prominence": "PROMINENT"},
        trang_thai_vi="Ấn nổi rõ — nhóm học hỏi, tư duy và chỗ dựa đang mạnh.",
        luan_giai_vi=(
            "Hành sinh ra nhật chủ nổi rõ: kiến thức, sự che chở và nền tảng là phần lớn trong lá "
            "số này. Người có cấu trúc này thường học được và học sâu, có chỗ dựa để lùi về, và "
            "xử lý vấn đề bằng cách hiểu nó trước khi động vào."
        ),
        positive_expression_vi=(
            "Học nhanh và giữ được thứ đã học, dùng lại được.",
            "Có nền để lùi về khi cần, nên hồi phục tốt sau va vấp.",
            "Suy nghĩ có chiều sâu, ít quyết vội.",
        ),
        risk_expression_vi=(
            "Hiểu trước khi làm dễ thành hiểu mãi mà chưa làm.",
            "Có chỗ dựa quen thì bước ra khỏi nó khó hơn.",
        ),
        user_summary_vi="Học và nghĩ là thế mạnh; việc cần canh là lúc chuyển từ hiểu sang làm.",
        dimensions=(D.DIM_KNOWLEDGE, D.DIM_RESOURCE, D.DIM_INNER_STABILITY),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_FAMILY, TOPIC_INNER_LIFE),
    ),
    _rule(
        rule_id="BPR_GROUP_RESOURCE_PRESENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "RESOURCE", "prominence": "PRESENT"},
        trang_thai_vi="Ấn có mặt — có nền học hỏi và chỗ dựa ở mức vừa.",
        luan_giai_vi=(
            "Nhóm học hỏi có mặt nhưng không chi phối. Người có cấu trúc này thường học đủ để làm "
            "được việc rồi bắt tay vào làm, và có chỗ dựa nhưng không sống dựa vào nó."
        ),
        positive_expression_vi=(
            "Cân được giữa học và làm.",
            "Nhận hỗ trợ khi cần mà không thành phụ thuộc.",
        ),
        risk_expression_vi=(
            "Khi việc khó lên, nền hiện có có thể mỏng hơn mức cần.",
            "Dễ dừng học sớm vì đã đủ dùng cho hiện tại.",
        ),
        user_summary_vi="Nền vừa đủ; đầu tư thêm vào phần học là thứ trả lại rõ.",
        dimensions=(D.DIM_KNOWLEDGE, D.DIM_DEVELOPMENT_STYLE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER),
    ),
    _rule(
        rule_id="BPR_GROUP_RESOURCE_WEAK_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "RESOURCE", "prominence": "WEAKLY_EXPRESSED"},
        trang_thai_vi="Ấn mờ nhạt — nền và chỗ dựa có nhưng mỏng.",
        luan_giai_vi=(
            "Nhóm học hỏi có trong lá số nhưng không nổi. Người có cấu trúc này thường học bằng "
            "cách làm hơn là bằng cách được dạy, và ít khi chờ có đủ nền mới bắt đầu."
        ),
        positive_expression_vi=(
            "Bắt tay vào việc nhanh, học từ thực tế.",
            "Ít phụ thuộc vào việc phải có ai đó hướng dẫn.",
        ),
        risk_expression_vi=(
            "Nền mỏng thì việc lớn dễ chạm trần sớm hơn.",
            "Khi mệt, chỗ để lùi về không rõ ràng.",
        ),
        user_summary_vi="Học bằng cách làm; điểm cần bù là một cái nền có hệ thống.",
        dimensions=(D.DIM_KNOWLEDGE, D.DIM_EFFORT_COST),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_INNER_LIFE),
    ),
    _rule(
        rule_id="BPR_GROUP_RESOURCE_ABSENT_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_GROUP,
        input_fact_types=("bazi_ten_god_group_strength",),
        input_conditions={"groupId": "RESOURCE", "prominence": "ABSENT_OR_MINIMAL"},
        trang_thai_vi="Ấn khuyết — hành sinh ra nhật chủ không xuất hiện.",
        luan_giai_vi=(
            "Cấu trúc không có sẵn nguồn nuôi từ bên ngoài. Nói đúng phạm vi: lá số không mang theo "
            "một kênh thừa hưởng — nền, sự che chở, cái có sẵn để dựa vào — nên những thứ đó là thứ "
            "tự xây. Nó không nói rằng người này không hồi phục được; một người có gốc chắc vẫn hồi "
            "phục bằng chính gốc của mình."
        ),
        positive_expression_vi=(
            "Tự lập sớm và tự lập thật, không chờ ai bọc.",
            "Học thẳng từ việc, nên thứ học được là thứ dùng được.",
        ),
        risk_expression_vi=(
            "Không có nguồn nuôi sẵn thì việc nạp lại phải chủ động sắp xếp.",
            "Khi kiệt sức, chỗ lùi về là thứ phải tự chuẩn bị trước chứ không có sẵn.",
        ),
        user_summary_vi="Không có nền cho sẵn — tự xây nền và tự sắp lịch nạp lại.",
        dimensions=(D.DIM_KNOWLEDGE, D.DIM_RESOURCE, D.DIM_ENERGY_MANAGEMENT),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_FAMILY, TOPIC_HEALTH),
        conditions_vi=(
            "Khuyết là nói về cấu trúc lá số. Nó nói rằng không có kênh thừa hưởng, không nói rằng người này thiếu khả năng phục hồi.",
        ),
    ),
)


# --- Family D: the ten exact gods (§11) ------------------------------------------------------------
#
# The group is a coarser true statement; the exact god is the fact. ``ten_gods.py`` says it plainly —
# prose may soften "Thiên Tài" to "nhóm Tài", but may not spend the group's licence on a different
# exact label. So a reading that stopped at the five groups would be true and would say less than the
# engine knows.
#
# These fire only on a god **visible in a thiên can** of the tứ trụ. A god that exists only inside a
# branch is real, and it is not what the reader can see; leading on it produces a paragraph that
# cannot be checked against the chart on screen. The day pillar's own stem is excluded — a day master
# is not a Tỷ Kiên of itself.

_EXACT_RULES: tuple[BaziProductRule, ...] = (
    _rule(
        rule_id="BPR_TEN_GOD_PEER_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "PEER"},
        trang_thai_vi="Tỷ Kiên lộ ở thiên can — bản thân cùng cực với nhật chủ.",
        luan_giai_vi=(
            "Tỷ Kiên là lực cùng hành và cùng cực với nhật chủ: giống mình, đi cùng chiều với mình. "
            "Nó thường đọc ra thành người cùng chí hướng, và thành sức bền để giữ lập trường."
        ),
        positive_expression_vi=(
            "Có người đi cùng đường mà không phải giải thích nhiều.",
            "Giữ được điều mình cho là đúng khi bị đẩy.",
        ),
        risk_expression_vi=(
            "Giống nhau quá thì cùng nhìn sót một chỗ.",
            "Chia phần với người cùng vai là chuyện thường xuyên.",
        ),
        user_summary_vi="Có lực đồng hành cùng chí hướng, và có phần phải chia.",
        dimensions=(D.DIM_SELF_DIRECTION, D.DIM_RELATIONAL_STYLE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_SOCIAL),
    ),
    _rule(
        rule_id="BPR_TEN_GOD_ROB_WEALTH_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "ROB_WEALTH"},
        trang_thai_vi="Kiếp Tài lộ ở thiên can — đồng đẳng khác cực.",
        luan_giai_vi=(
            "Kiếp Tài cùng hành với nhật chủ nhưng khác cực: gần mình mà không giống mình. Nó "
            "thường đọc ra thành quan hệ ngang hàng có tính cạnh tranh, và thành sức đẩy khi có "
            "người để so."
        ),
        positive_expression_vi=(
            "Có đối trọng nên tiến nhanh hơn khi làm một mình.",
            "Dám tranh phần khi cần thay vì lùi.",
        ),
        risk_expression_vi=(
            "Nguồn lực chung dễ bị chia theo cách mình không chọn.",
            "So sánh nhiều thì mệt, nhất là khi so với người gần.",
        ),
        user_summary_vi="Có đối trọng ngang hàng: vừa là động lực vừa là chỗ phải chia.",
        dimensions=(D.DIM_FRICTION, D.DIM_RESOURCE),
        topic_ids=(TOPIC_SOCIAL, TOPIC_FINANCE),
    ),
    _rule(
        rule_id="BPR_TEN_GOD_EATING_GOD_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "EATING_GOD"},
        trang_thai_vi="Thực Thần lộ ở thiên can — cửa thể hiện ôn hoà.",
        luan_giai_vi=(
            "Thực Thần là thứ nhật chủ sinh ra theo cách thuận: thể hiện đều, không gắt. Nó thường "
            "đọc ra thành khả năng làm ra sản phẩm một cách bền bỉ, và thành cách nói dễ nghe."
        ),
        positive_expression_vi=(
            "Tạo ra được đều đặn thay vì bùng lên rồi tắt.",
            "Diễn đạt ôn hoà, người nghe dễ tiếp nhận.",
        ),
        risk_expression_vi=(
            "Êm quá thì thiếu cạnh, khó tạo đột phá khi cần.",
            "Dễ hài lòng ở mức đủ, nên ít khi đẩy tới giới hạn.",
        ),
        user_summary_vi="Thể hiện đều và dễ nghe; cạnh sắc là thứ phải thêm vào.",
        dimensions=(D.DIM_EXPRESSION_MODE, D.DIM_STABILITY),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER),
    ),
    _rule(
        rule_id="BPR_TEN_GOD_HURTING_OFFICER_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "HURTING_OFFICER"},
        trang_thai_vi="Thương Quan lộ ở thiên can — cửa thể hiện sắc.",
        luan_giai_vi=(
            "Thương Quan là thứ nhật chủ sinh ra theo cách nghịch: thể hiện có cạnh, và có xu hướng "
            "đi ngược cái khuôn sẵn có. Nó thường đọc ra thành tài riêng và thành sự khó chịu với "
            "quy tắc mà mình không thấy có lý."
        ),
        positive_expression_vi=(
            "Có chất riêng rõ, làm khác được và làm hay được.",
            "Nhìn ra chỗ vô lý trong cách làm cũ.",
        ),
        risk_expression_vi=(
            "Đi ngược khuôn thì va với người giữ khuôn.",
            "Lời sắc dễ để lại vết dù không cố ý.",
        ),
        user_summary_vi="Có chất riêng và có cạnh; chỗ tốn là quan hệ với người cầm chuẩn.",
        dimensions=(D.DIM_EXPRESSION_MODE, D.DIM_FRICTION),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_SOCIAL),
    ),
    _rule(
        rule_id="BPR_TEN_GOD_INDIRECT_WEALTH_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "INDIRECT_WEALTH"},
        trang_thai_vi="Thiên Tài lộ ở thiên can — nguồn lực dạng động.",
        luan_giai_vi=(
            "Thiên Tài là nguồn lực nhật chủ khắc chế theo cách cùng cực: đến theo đợt và theo cơ "
            "hội hơn là theo lịch. Nó thường đọc ra thành nhạy với cơ hội và rộng tay với tiền."
        ),
        positive_expression_vi=(
            "Nhìn ra cơ hội mà người khác chưa thấy.",
            "Xoay được nguồn lực nhanh khi cần.",
        ),
        risk_expression_vi=(
            "Vào theo đợt thì ra cũng theo đợt, nên dòng tiền dễ trồi sụt.",
            "Rộng tay lúc thuận thì lúc nghịch mỏng.",
        ),
        user_summary_vi="Nguồn lực đến theo cơ hội; cái cần là kỷ luật giữ lại.",
        dimensions=(D.DIM_RESOURCE, D.DIM_CHANGE),
        topic_ids=(TOPIC_FINANCE, TOPIC_CAREER),
    ),
    _rule(
        rule_id="BPR_TEN_GOD_DIRECT_WEALTH_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "DIRECT_WEALTH"},
        trang_thai_vi="Chính Tài lộ ở thiên can — nguồn lực dạng đều.",
        luan_giai_vi=(
            "Chính Tài là nguồn lực nhật chủ khắc chế theo cách khác cực: đến đều, đổi lấy công sức "
            "bỏ ra. Nó thường đọc ra thành quan hệ thực tế và có trách nhiệm với tiền bạc."
        ),
        positive_expression_vi=(
            "Giữ được và tích được, ít rơi rớt.",
            "Tính toán thực tế, ít bị hứa hẹn cuốn đi.",
        ),
        risk_expression_vi=(
            "Đều đặn quen tay thì ngại cơ hội cần liều.",
            "Đo mọi thứ bằng công sức bỏ ra dễ thành khó nghỉ.",
        ),
        user_summary_vi="Kiếm và giữ đều tay; chỗ cần cân là lúc đáng liều.",
        dimensions=(D.DIM_RESOURCE, D.DIM_STABILITY),
        topic_ids=(TOPIC_FINANCE, TOPIC_CAREER),
    ),
    _rule(
        rule_id="BPR_TEN_GOD_SEVEN_KILLINGS_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "SEVEN_KILLINGS"},
        trang_thai_vi="Thất Sát lộ ở thiên can — áp lực dạng thẳng.",
        luan_giai_vi=(
            "Thất Sát là lực khắc chế nhật chủ theo cách cùng cực: đến thẳng và đến mạnh. Nó thường "
            "đọc ra thành sức chịu áp lực cao và thành phản xạ hành động nhanh khi bị dồn."
        ),
        positive_expression_vi=(
            "Càng bị ép càng bật, làm được việc người khác né.",
            "Quyết nhanh trong tình huống gấp.",
        ),
        risk_expression_vi=(
            "Sống trong áp lực lâu thì phần hao rơi vào sức khoẻ và giấc ngủ.",
            "Phản xạ nhanh dễ thành phản ứng trước khi kịp cân nhắc.",
        ),
        user_summary_vi="Chịu và bật được dưới áp lực; cái phải canh là mức tích luỹ mệt.",
        dimensions=(D.DIM_FRICTION, D.DIM_INITIATIVE, D.DIM_ENERGY_MANAGEMENT),
        topic_ids=(TOPIC_CAREER, TOPIC_PERSONALITY, TOPIC_HEALTH),
    ),
    _rule(
        rule_id="BPR_TEN_GOD_DIRECT_OFFICER_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "DIRECT_OFFICER"},
        trang_thai_vi="Chính Quan lộ ở thiên can — chuẩn mực dạng ôn hoà.",
        luan_giai_vi=(
            "Chính Quan là lực khắc chế nhật chủ theo cách khác cực: đến như một cái khuôn có lý "
            "hơn là như một sức ép. Nó thường đọc ra thành ý thức trách nhiệm và thành khả năng "
            "làm việc trong tổ chức."
        ),
        positive_expression_vi=(
            "Giữ được cam kết và giữ được vai trò.",
            "Làm việc trong hệ thống thuận, được tin giao.",
        ),
        risk_expression_vi=(
            "Trọng khuôn thì ngại phá khuôn cả khi khuôn đã cũ.",
            "Kỳ vọng của người khác dễ thành thước đo của chính mình.",
        ),
        user_summary_vi="Hợp vai có trách nhiệm rõ; nhớ tách kỳ vọng của người khác khỏi của mình.",
        dimensions=(D.DIM_WORKING_STYLE, D.DIM_STABILITY),
        topic_ids=(TOPIC_CAREER, TOPIC_PERSONALITY),
    ),
    _rule(
        rule_id="BPR_TEN_GOD_INDIRECT_RESOURCE_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "INDIRECT_RESOURCE"},
        trang_thai_vi="Thiên Ấn lộ ở thiên can — nguồn nuôi dạng riêng.",
        luan_giai_vi=(
            "Thiên Ấn là thứ sinh ra nhật chủ theo cách cùng cực: nuôi bằng đường không thông "
            "thường. Nó thường đọc ra thành kiểu học riêng, quan tâm tới thứ ít người quan tâm, và "
            "trực giác đi trước lập luận."
        ),
        positive_expression_vi=(
            "Học được thứ khó và thứ lệch dòng chính.",
            "Trực giác tốt về việc và về người.",
        ),
        risk_expression_vi=(
            "Nuôi kiểu riêng nên đôi khi thiếu phần nền chuẩn mà việc lớn cần.",
            "Nghĩ sâu dễ thành nghĩ vòng.",
        ),
        user_summary_vi="Học và cảm theo đường riêng; nền chuẩn là phần cần bù.",
        dimensions=(D.DIM_KNOWLEDGE, D.DIM_ATTENTION_FOCUS),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_INNER_LIFE),
    ),
    _rule(
        rule_id="BPR_TEN_GOD_DIRECT_RESOURCE_v1",
        rule_version="1.0",
        scope=SCOPE_TEN_GOD_EXACT,
        input_fact_types=("bazi_visible_ten_god",),
        input_conditions={"tenGodId": "DIRECT_RESOURCE"},
        trang_thai_vi="Chính Ấn lộ ở thiên can — nguồn nuôi dạng chính thống.",
        luan_giai_vi=(
            "Chính Ấn là thứ sinh ra nhật chủ theo cách khác cực: nuôi bằng đường chính — nền, thầy, "
            "kiến thức có hệ thống, sự che chở. Nó thường đọc ra thành chỗ dựa ổn định và thành "
            "cách học có bài bản."
        ),
        positive_expression_vi=(
            "Có nền vững để đứng lên, và biết cách bồi nền.",
            "Được hỗ trợ đúng lúc từ người đi trước.",
        ),
        risk_expression_vi=(
            "Nền êm thì bước ra khỏi nó chậm hơn.",
            "Chờ đủ điều kiện mới làm dễ thành chờ lâu.",
        ),
        user_summary_vi="Có nền và biết bồi nền; việc cần canh là lúc rời nền để tự đi.",
        dimensions=(D.DIM_KNOWLEDGE, D.DIM_RESOURCE),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_FAMILY, TOPIC_CAREER),
    ),
)


# --- The registry --------------------------------------------------------------------------------

_ALL_RULE_GROUPS = (_DAY_MASTER_RULES, _STRENGTH_RULES, _GROUP_RULES, _EXACT_RULES)

RULES: dict[str, BaziProductRule] = {}
for _group in _ALL_RULE_GROUPS:
    for _r in _group:
        if _r.rule_id in RULES:
            raise BaziRuleError(f"rule id trùng: {_r.rule_id}")
        RULES[_r.rule_id] = _r
del _group, _r


def _assert_registry() -> None:
    """Refuse to import a registry with a hole in it, or one that has outrun the engine.

    Two different failures, both silent if unchecked. **Coverage**: a day master, a strength verdict
    or a group/prominence pair with no rule produces a chart that reads as though that part of it did
    not exist — and the missing one is by definition the case nobody looked at. **Capability drift**:
    a rule that claims a dụng thần or a 格局 would be publishing a conclusion this deployment cannot
    derive, which is the exact thing §10 and §15 gate. So the audit is asserted against, not read.
    """
    from . import ten_gods as tg  # noqa: PLC0415 — import-light at module scope

    missing: list[str] = []
    for stem in tg.STEMS:
        if not any(r.input_conditions.get("stem") == stem for r in _DAY_MASTER_RULES):
            missing.append(f"day master {stem}")
    for verdict in ("STRONG", "LEANING_STRONG", "LEANING_WEAK", "WEAK"):
        if not any(r.input_conditions.get("strengthVerdict") == verdict for r in _STRENGTH_RULES):
            missing.append(f"strength {verdict}")
    for group_id in _states.GROUP_ORDER:
        for prominence in _states.PROMINENCE_IDS:
            hit = any(
                r.input_conditions.get("groupId") == group_id
                and r.input_conditions.get("prominence") == prominence
                for r in _GROUP_RULES
            )
            if not hit:
                missing.append(f"group {group_id}/{prominence}")
    for ten_god_id in tg.TEN_GOD_IDS:
        if not any(r.input_conditions.get("tenGodId") == ten_god_id for r in _EXACT_RULES):
            missing.append(f"ten god {ten_god_id}")
    if missing:
        raise BaziRuleError(f"{POLICY_REF}: thiếu rule cho: {missing}")

    audit = _states.engine_audit()
    forbidden_keys = ("dungThan", "hyThan", "kyThan", "cachCuc", "structure")
    for rule in RULES.values():
        for key in forbidden_keys:
            if key in rule.input_conditions:
                raise BaziRuleError(
                    f"{rule.rule_id}: rule đọc {key!r}, nhưng engine không có phương pháp tất định "
                    f"cho phần đó (audit: dungThan={audit['dungThan']}, "
                    f"classicalStructure={audit['classicalStructure']})"
                )


_assert_registry()


def publishable(rule_id: str) -> tuple[bool, str]:
    """Whether a rule may reach a reader, and why not when it may not."""
    rule = RULES.get(rule_id)
    if rule is None:
        return False, f"không có rule {rule_id}"
    if rule.status != STATUS_ACTIVE:
        return False, f"{rule_id} ở trạng thái {rule.status}"
    return True, ""


# --- Firing --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class BaziFiring:
    """One rule that this chart satisfies, with what it matched on.

    ``fact_refs`` is what makes the reading traceable (§37): every firing names the canonical facts
    and the locked ruleset that put the chart into the state the rule required, so a paragraph can be
    walked back to a stem and a gate rather than to whoever wrote the sentence.

    ``salience`` is how loud this firing is *within its own family*, lower being louder. It exists
    because ordering by ``rule_id`` inside a family orders by the alphabet: every chart fires exactly
    one rule per thập thần group, ``BPR_GROUP_OFFICER_…`` sorts first, and the synthesis layer's
    second theme therefore came from Quan Sát on almost every chart regardless of whether Quan Sát
    was doing anything. Measured over twelve diverse charts that produced **three** distinct theme
    pairs; with salience it is the prominent group that leads, which is what the chart actually says.
    """

    rule_id: str
    scope: str
    subject_vi: str
    state_id: str
    fact_refs: tuple[str, ...]
    topic_ids: tuple[str, ...]
    dimensions: tuple[str, ...] = ()
    evidence_vi: tuple[str, ...] = field(default_factory=tuple)
    salience: int = 0

    @property
    def rule(self) -> BaziProductRule:
        return RULES[self.rule_id]


def _fire(rule_id: str, *, scope: str, subject_vi: str, state_id: str,
          fact_refs: tuple[str, ...], evidence_vi: tuple[str, ...] = (),
          salience: int = 0) -> BaziFiring | None:
    ok, _why = publishable(rule_id)
    if not ok:
        return None
    rule = RULES[rule_id]
    return BaziFiring(
        rule_id=rule_id, scope=scope, subject_vi=subject_vi, state_id=state_id,
        fact_refs=fact_refs, topic_ids=rule.topic_ids, dimensions=rule.dimensions,
        evidence_vi=tuple(evidence_vi), salience=salience,
    )


#: Fixed order for stems, so two runs over one chart produce byte-identical firings.
_STEM_RULE = {
    "Giáp": "BPR_DAY_MASTER_GIAP_v1", "Ất": "BPR_DAY_MASTER_AT_v1",
    "Bính": "BPR_DAY_MASTER_BINH_v1", "Đinh": "BPR_DAY_MASTER_DINH_v1",
    "Mậu": "BPR_DAY_MASTER_MAU_v1", "Kỷ": "BPR_DAY_MASTER_KY_v1",
    "Canh": "BPR_DAY_MASTER_CANH_v1", "Tân": "BPR_DAY_MASTER_TAN_v1",
    "Nhâm": "BPR_DAY_MASTER_NHAM_v1", "Quý": "BPR_DAY_MASTER_QUY_v1",
}
_STRENGTH_RULE = {
    "STRONG": "BPR_DM_STRENGTH_STRONG_v1",
    "LEANING_STRONG": "BPR_DM_STRENGTH_LEANING_STRONG_v1",
    "LEANING_WEAK": "BPR_DM_STRENGTH_LEANING_WEAK_v1",
    "WEAK": "BPR_DM_STRENGTH_WEAK_v1",
}
_GROUP_RULE_SUFFIX = {
    "PROMINENT": "PROMINENT", "PRESENT": "PRESENT",
    "WEAKLY_EXPRESSED": "WEAK", "ABSENT_OR_MINIMAL": "ABSENT",
}
_EXACT_RULE = {
    "PEER": "BPR_TEN_GOD_PEER_v1", "ROB_WEALTH": "BPR_TEN_GOD_ROB_WEALTH_v1",
    "EATING_GOD": "BPR_TEN_GOD_EATING_GOD_v1", "HURTING_OFFICER": "BPR_TEN_GOD_HURTING_OFFICER_v1",
    "INDIRECT_WEALTH": "BPR_TEN_GOD_INDIRECT_WEALTH_v1", "DIRECT_WEALTH": "BPR_TEN_GOD_DIRECT_WEALTH_v1",
    "SEVEN_KILLINGS": "BPR_TEN_GOD_SEVEN_KILLINGS_v1", "DIRECT_OFFICER": "BPR_TEN_GOD_DIRECT_OFFICER_v1",
    "INDIRECT_RESOURCE": "BPR_TEN_GOD_INDIRECT_RESOURCE_v1", "DIRECT_RESOURCE": "BPR_TEN_GOD_DIRECT_RESOURCE_v1",
}


def evaluate(chart: dict, states: dict | None = None) -> list[BaziFiring]:
    """Every publishable Bát Tự product rule this chart satisfies.

    Reads only :mod:`fate_reader.bazi_states`, which in turn reads only what the locked engine
    published. No model is called, no number is weighted, and the result is sorted, so two runs over
    one chart produce byte-identical firings — the same determinism guarantee
    ``product_interpretation.evaluate`` makes for Tử Vi.
    """
    st = states or _states.bazi_states(chart)
    out: list[BaziFiring] = []

    # A — the strength verdict. First, because it re-colours everything below it.
    dm = st["dayMaster"]
    verdict = dm.get("strengthVerdict", "")
    rid = _STRENGTH_RULE.get(verdict)
    if rid:
        gates = f"{dm.get('gatesPassed', 0)}/{dm.get('gatesTotal', 3)} cửa"
        fired = _fire(
            rid, scope=SCOPE_DAY_MASTER_STRENGTH,
            subject_vi=f"nhật chủ {dm.get('stem', '')} {dm.get('strengthVerdictVi', '')}",
            state_id=verdict,
            fact_refs=(dm.get("strengthRuleId", ""), dm.get("ruleset", "")),
            evidence_vi=(
                f"{gates}: nguyệt lệnh {dm.get('monthBranch', '')} "
                f"(hành {dm.get('monthElement', '')}) → {dm.get('element', '')} "
                f"ở trạng thái {dm.get('seasonalStateVi', '')}.",
            ),
        )
        if fired:
            out.append(fired)

    # B — the five groups, in fixed order.
    for group_id in _states.GROUP_ORDER:
        group = st["groups"][group_id]
        suffix = _GROUP_RULE_SUFFIX.get(group["prominence"])
        if not suffix:
            continue
        rid = f"BPR_GROUP_{group_id}_{suffix}_v1"
        fired = _fire(
            rid, scope=SCOPE_TEN_GOD_GROUP,
            subject_vi=f"{group['groupVi']} ({group['element']}) {group['prominenceVi']}",
            state_id=group["prominence"],
            fact_refs=(group.get("strengthRuleId", ""),),
            # Loudest first, ties broken by the fixed group order — so the ordering is a fact about
            # the chart and is still identical on two runs.
            salience=(
                -_states.PROMINENCE_RANK.get(group["prominence"], 0) * 10
                + _states.GROUP_ORDER.index(group_id)
            ),
            evidence_vi=(
                f"{group['groupVi']} là hành {group['element']} với nhật chủ này; "
                f"phán định {group.get('strengthVerdictVi', '')}, "
                f"{group.get('gatesPassed', 0)}/3 cửa, đếm {group.get('occurrenceCount', 0)} chữ.",
            ),
        )
        if fired:
            out.append(fired)

    # C — the day master's own nature. Third on purpose: §6 calls it the baseline, not the reading.
    rid = _STEM_RULE.get(dm.get("stem", ""))
    if rid:
        fired = _fire(
            rid, scope=SCOPE_DAY_MASTER,
            subject_vi=f"nhật chủ {dm.get('stem', '')} {dm.get('element', '')}",
            state_id=dm.get("stem", ""),
            fact_refs=(dm.get("ruleset", ""),),
            evidence_vi=(
                f"Nhật can {dm.get('stem', '')} — {dm.get('element', '')} "
                f"{dm.get('polarityVi', '')}.",
            ),
        )
        if fired:
            out.append(fired)

    # D — the exact gods visible in the stems, in canonical id order.
    from . import ten_gods as tg  # noqa: PLC0415

    visible = st["visibleTenGods"]
    for ten_god_id in tg.TEN_GOD_IDS:
        entry = visible.get(ten_god_id)
        if not entry:
            continue
        rid = _EXACT_RULE.get(ten_god_id)
        if not rid:
            continue
        where = ", ".join(entry.get("pillars") or [])
        fired = _fire(
            rid, scope=SCOPE_TEN_GOD_EXACT,
            subject_vi=f"{entry['tenGodVi']} ({'/'.join(entry.get('stems') or [])})",
            state_id=ten_god_id,
            fact_refs=(entry.get("ruleset", ""),),
            evidence_vi=(f"{entry['tenGodVi']} lộ ở thiên can trụ {where}.",),
        )
        if fired:
            out.append(fired)

    order = {scope: i for i, scope in enumerate(SCOPE_READING_ORDER)}
    out.sort(key=lambda f: (order.get(f.scope, len(order)), f.salience, f.rule_id))
    return out


def registry_report() -> dict:
    """What the registry contains, as data — for the check script and for a maintenance page."""
    by_scope: dict[str, int] = {}
    for rule in RULES.values():
        by_scope[rule.scope] = by_scope.get(rule.scope, 0) + 1
    return {
        "policyRef": POLICY_REF,
        "ruleCount": len(RULES),
        "byScope": by_scope,
        "authority": AUTHORITY_PRODUCT_INTERPRETATION,
        "dungThanPublished": False,
        "classicalStructurePublished": False,
    }
