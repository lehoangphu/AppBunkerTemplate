"""Fate Reader — ``FR_PRODUCT_INTERPRETATION_POLICY_v1.0``, the product interpretation rule set.

:mod:`fate_reader.interpretation` answers *what may we assert because a named edition says it*, and
it answers honestly: four rules, one scope, and a product in which every reader topic is
``FACT_ONLY``. That is a correct answer to a question about **licensing**. It is the wrong answer to
the question a reader actually asks, which is *"điều này có ý nghĩa gì đối với tôi?"*.

This module is the product's own answer. It carries a separate authority — ``PRODUCT_INTERPRETATION``
— and the difference between the two is stated once, here, because collapsing them is the only way
this can go wrong:

===========================  ==============================================================
``SOURCE_BACKED_INTERPRETATION``  a named edition, at a locatable page, says this proposition.
``PRODUCT_INTERPRETATION``        Fate Reader's own reviewed interpretive policy says this.
===========================  ==============================================================

Both are interpretation and neither is a fact. What a product rule drops is the *bibliographic* pin;
what it emphatically does **not** drop is everything that makes an interpretation checkable:

* it has a **named, versioned rule id**, so a sentence a reader sees can always be traced back to
  the policy that authorised it;
* it declares the **exact technical state** it reads (:attr:`ProductRule.input_conditions`) as data,
  so a rule cannot quietly widen to a chart it was not written for;
* it fires only when the deterministic engine produces that state, so its inputs are canonical facts
  and nothing else;
* it is **closed**: the model downstream may rephrase its dimensions and may not add a fifteenth one.

Three things about its shape are load-bearing.

1. **Interpretation is downstream of fact, always.** Nothing in this module computes astrology.
   Every rule takes a state the engine already published — a yin/yang profile, a Mệnh–Cục relation,
   a Tràng Sinh stage, a resident chính tinh, a Tứ Hóa landing, a palace, a brightness band — and
   says what the product's policy holds it to mean. A rule that had to *derive* its own input would
   be a second engine, and a second engine is a second answer.

2. **The content model has six parts and every rule fills all of them**
   (:class:`ProductRule`): cấu trúc, trạng thái, luận giải, mặt thuận, điểm cần lưu ý, nói gọn. Not
   every part is displayed separately, but a rule that can only say what is *good* about a
   configuration is a horoscope, and one that can only say what is *risky* is a warning label. The
   dataclass refuses a rule missing either side, so the balance is structural rather than editorial.

3. **Hedged, not vague.** :data:`FORBIDDEN_ABSOLUTES` is checked against every string this module
   ships, at import time. A reading that says *"chắc chắn"* has stopped being an interpretation and
   become a prediction, which is the one thing a chart cannot support. The prescribed register is
   *có xu hướng / thường / dễ / thiên về / trong điều kiện…* — decisive about tendency, silent about
   outcome.

**What is deliberately absent**, because each is a way to manufacture certainty this policy does not
have: any event, date or outcome; any profession; any medical conclusion; any scalar score, fortune
number or ranking; "Khoa giải Kỵ" or any other automatic cancellation; and any rule keyed to more
than the one technical state it names. Synthesis across rules exists, but it lives in
:mod:`fate_reader.product_synthesis` and may only combine what rules here have already said.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import canon, foundation

# --- Authority ---------------------------------------------------------------------------------------

#: This module's authority. Distinct from :data:`fate_reader.sources.AUTHORITY_PRIMARY_TEXT` and from
#: the source-locked interpretation authority, and never merged with either: a reader-facing sentence
#: is allowed to come from product policy, but a *claim about provenance* must not.
AUTHORITY_PRODUCT_INTERPRETATION = "PRODUCT_INTERPRETATION"
#: Synthesis of several product interpretations belonging to one topic. See
#: :mod:`fate_reader.product_synthesis`.
AUTHORITY_PRODUCT_SYNTHESIS = "PRODUCT_INTERPRETATION_SYNTHESIS"
#: A comparison between an approved Tử Vi interpretation and an approved Bát Tự one.
AUTHORITY_PRODUCT_CROSSCHECK = "PRODUCT_CROSSCHECK"

AUTHORITIES = (AUTHORITY_PRODUCT_INTERPRETATION, AUTHORITY_PRODUCT_SYNTHESIS,
               AUTHORITY_PRODUCT_CROSSCHECK)

#: The policy every rule in this module belongs to. One id, one version, bumped as a unit — a reader
#: who is told "this came from policy v1.0" can be shown exactly this file at that version.
POLICY_ID = "FR_PRODUCT_INTERPRETATION_POLICY"
POLICY_VERSION = "1.0"
POLICY_REF = f"{POLICY_ID}_v{POLICY_VERSION}"

#: Rule statuses. Only ``ACTIVE`` may reach a reader; the others exist so a decision that was taken
#: can be seen to have been taken.
STATUS_ACTIVE = "ACTIVE"
STATUS_DRAFT = "DRAFT"
STATUS_WITHDRAWN = "WITHDRAWN"
RULE_STATUSES = (STATUS_ACTIVE, STATUS_DRAFT, STATUS_WITHDRAWN)
PUBLISHABLE_STATUSES = frozenset({STATUS_ACTIVE})


# --- Scopes ------------------------------------------------------------------------------------------

SCOPE_YIN_YANG = "YIN_YANG_PROFILE"
SCOPE_MENH_CUC = "MENH_CUC_RELATION"
SCOPE_TRANG_SINH = "TRANG_SINH_STAGE"
SCOPE_TU_HOA = "NATAL_TU_HOA"
SCOPE_STAR_AT_MENH = "STAR_AT_MENH"
SCOPE_THAN_CU = "THAN_CU"
SCOPE_PALACE_DOMAIN = "PALACE_DOMAIN"
SCOPE_TUAN_TRIET = "TUAN_TRIET"
SCOPE_BRIGHTNESS = "BRIGHTNESS"
SCOPE_VO_CHINH_DIEU = "VO_CHINH_DIEU"

SCOPES = (SCOPE_YIN_YANG, SCOPE_MENH_CUC, SCOPE_TRANG_SINH, SCOPE_TU_HOA, SCOPE_STAR_AT_MENH,
          SCOPE_THAN_CU, SCOPE_PALACE_DOMAIN, SCOPE_TUAN_TRIET, SCOPE_BRIGHTNESS,
          SCOPE_VO_CHINH_DIEU)

#: Scopes whose output modifies *how* another rule's tendency expresses, rather than asserting a
#: tendency of its own. Kept as data because the distinction decides whether a rule may stand alone
#: as a reading — a modifier that is published on its own is a sentence about the chart's plumbing.
MODIFIER_SCOPES = frozenset({SCOPE_TUAN_TRIET, SCOPE_BRIGHTNESS, SCOPE_VO_CHINH_DIEU})

#: Scopes whose topics are decided **per chart**, by the palace the state landed on, rather than
#: declared on the rule. A Tràng Sinh stage and a Tứ Hóa transformation mean something about *where*
#: they fell, so one rule legitimately feeds Sự nghiệp on one chart and Tài chính on another. The
#: alternative is twelve copies of each rule saying the same sentence, which is twelve places for
#: them to drift apart.
PALACE_SCOPED_SCOPES = frozenset({SCOPE_TRANG_SINH, SCOPE_TU_HOA})

#: The order a reader should meet these in, most specific first, modifiers last. It is here rather
#: than in the presentation layer because getting it wrong is not a cosmetic problem: sorted by rule
#: id, ``PR_BRIGHTNESS_STRONG_v1`` sorts before everything, so the "Bạn là ai" card opened with
#: *"Mức sáng: Miếu/Vượng/Đắc"* — a remark about how a tendency expresses, offered before the
#: tendency it modifies had been stated at all. A modifier that leads is worse than a modifier that
#: is missing.
SCOPE_READING_ORDER: tuple[str, ...] = (
    SCOPE_STAR_AT_MENH,
    SCOPE_THAN_CU,
    SCOPE_PALACE_DOMAIN,
    SCOPE_TU_HOA,
    SCOPE_TRANG_SINH,
    SCOPE_MENH_CUC,
    SCOPE_YIN_YANG,
    SCOPE_VO_CHINH_DIEU,
    SCOPE_TUAN_TRIET,
    SCOPE_BRIGHTNESS,
)

_READING_ORDER_INDEX = {scope: i for i, scope in enumerate(SCOPE_READING_ORDER)}


def reading_order(rule_id: str) -> int:
    """Where a rule's output belongs in a reader-facing sequence. Unknown rules sort last."""
    rule = RULES.get(rule_id) if "RULES" in globals() else None
    if rule is None:
        return len(SCOPE_READING_ORDER)
    return _READING_ORDER_INDEX.get(rule.scope, len(SCOPE_READING_ORDER))


# --- Topics ------------------------------------------------------------------------------------------
#
# These are :mod:`fate_reader.composition_registry` slot ids — the engine's own vocabulary — not the
# lowercase reader-facing ids in :data:`fate_reader.user_reading.TOPICS`. Using the wrong one fails
# *silently*: the rule fires, builds a claim, and is admitted to no topic at all.

TOPIC_PERSONALITY = "PERSONALITY"
TOPIC_CAREER = "CAREER"
TOPIC_FINANCE = "FINANCE"
TOPIC_RELATIONSHIP = "RELATIONSHIP"
TOPIC_FAMILY = "FAMILY"
TOPIC_CHILDREN = "CHILDREN"
TOPIC_SOCIAL = "SOCIAL"
TOPIC_PROPERTY = "PROPERTY"
TOPIC_HEALTH = "HEALTH"
TOPIC_INNER_LIFE = "INNER_LIFE"

TOPIC_IDS = (TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_FINANCE, TOPIC_RELATIONSHIP, TOPIC_FAMILY,
             TOPIC_CHILDREN, TOPIC_SOCIAL, TOPIC_PROPERTY, TOPIC_HEALTH, TOPIC_INNER_LIFE)

#: Which topic each palace's domain rule feeds. One palace may feed more than one topic; a topic is
#: fed by more than one palace. Declared once so a palace rule and a topic synthesis cannot disagree
#: about which is which.
PALACE_TOPICS: dict[str, tuple[str, ...]] = {
    "Mệnh": (TOPIC_PERSONALITY,),
    "Huynh Đệ": (TOPIC_FAMILY, TOPIC_SOCIAL),
    "Phu Thê": (TOPIC_RELATIONSHIP,),
    "Tử Tức": (TOPIC_CHILDREN,),
    "Tài Bạch": (TOPIC_FINANCE,),
    "Tật Ách": (TOPIC_HEALTH,),
    "Thiên Di": (TOPIC_SOCIAL,),
    "Nô Bộc": (TOPIC_SOCIAL,),
    "Quan Lộc": (TOPIC_CAREER,),
    "Điền Trạch": (TOPIC_PROPERTY,),
    "Phúc Đức": (TOPIC_INNER_LIFE,),
    "Phụ Mẫu": (TOPIC_FAMILY,),
}


# --- Interpretation dimensions --------------------------------------------------------------------------
#
# The closed vocabulary a rule may speak in. It exists so that "the model added a dimension" is a
# checkable proposition rather than a matter of taste: :mod:`fate_reader.product_synthesis` and the
# LLM validator both work against this list, and a dimension that is not here cannot be introduced
# downstream by anything.

DIM_DEVELOPMENT_STYLE = "DEVELOPMENT_STYLE"
DIM_ADAPTATION = "ADAPTATION"
DIM_SELF_DIRECTION = "SELF_DIRECTION"
DIM_EFFORT_COST = "EFFORT_COST"
DIM_RESOURCE = "RESOURCE"
DIM_INITIATIVE = "INITIATIVE"
DIM_KNOWLEDGE = "KNOWLEDGE"
DIM_FRICTION = "FRICTION"
DIM_ATTACHMENT = "ATTACHMENT"
DIM_STABILITY = "STABILITY"
DIM_CHANGE = "CHANGE"
DIM_RELATIONAL_STYLE = "RELATIONAL_STYLE"
DIM_WORKING_STYLE = "WORKING_STYLE"
DIM_DECISION_STYLE = "DECISION_STYLE"
DIM_ATTENTION_FOCUS = "ATTENTION_FOCUS"
DIM_INNER_STABILITY = "INNER_STABILITY"
DIM_ENVIRONMENT = "ENVIRONMENT"
DIM_EXPRESSION_MODE = "EXPRESSION_MODE"
DIM_ENERGY_MANAGEMENT = "ENERGY_MANAGEMENT"
DIM_LIFE_PHASE_TONE = "LIFE_PHASE_TONE"

DIMENSIONS = (
    DIM_DEVELOPMENT_STYLE, DIM_ADAPTATION, DIM_SELF_DIRECTION, DIM_EFFORT_COST, DIM_RESOURCE,
    DIM_INITIATIVE, DIM_KNOWLEDGE, DIM_FRICTION, DIM_ATTACHMENT, DIM_STABILITY, DIM_CHANGE,
    DIM_RELATIONAL_STYLE, DIM_WORKING_STYLE, DIM_DECISION_STYLE, DIM_ATTENTION_FOCUS,
    DIM_INNER_STABILITY, DIM_ENVIRONMENT, DIM_EXPRESSION_MODE, DIM_ENERGY_MANAGEMENT,
    DIM_LIFE_PHASE_TONE,
)


# --- The register ----------------------------------------------------------------------------------------

#: Words that turn a tendency into a verdict. Checked against every shipped string at import time, so
#: a rule written in the wrong register cannot reach a reader — and so this is a *test*, not a style
#: note someone has to remember while editing.
#:
#: ``"hoàn toàn"`` is on the list and ``"hoàn thành"`` is not, which is why the check is a substring
#: match on lowercase-with-diacritics rather than a token match: Vietnamese compounds would let a
#: token matcher miss "khônghoàn toàn"-style constructions, and a false positive here costs one
#: rewording while a false negative ships a fortune verdict.
FORBIDDEN_ABSOLUTES: tuple[str, ...] = (
    "hoàn toàn",
    "chắc chắn",
    "nhất định",
    "100%",
    "số phận bắt buộc",
    "bắt buộc phải",
    "luôn luôn",
    "không bao giờ",
    "tất yếu",
    "định mệnh",
    "vô phương",
)

#: The register this policy prescribes. Not enforced (a rule may legitimately phrase a tendency
#: without any of them), but reported by :func:`register_report` so drift is visible.
PREFERRED_HEDGES: tuple[str, ...] = (
    "có xu hướng", "thường", "dễ", "thiên về", "trong điều kiện", "khi", "càng", "phần nhiều",
    "nghiêng về", "hay",
)

#: Subjects a product interpretation may never take, whatever the register. These are §39's hard
#: blocks, expressed as substrings that appear in the *shipped* text; the semantic guard lives in
#: :mod:`fate_reader.product_safety`, and this list is the cheap structural half of it.
#:
#: The match is deliberately blunt, and it costs something worth naming: it also refuses a *denial*.
#: The Tật Ách rule originally read "không phải một chẩn đoán" — a disclaimer, and exactly the right
#: thing to say — and was rejected for containing the word. The rule was reworded rather than the
#: check loosened, because a negation-aware matcher is a matcher that can be talked around, and the
#: asymmetry is stark: a false positive costs one rewording at authoring time, while a false
#: negative ships a medical claim to a reader.
FORBIDDEN_SUBJECTS: tuple[str, ...] = (
    "tuổi thọ", "yểu", "đoản mệnh", "qua đời", "tử vong", "ung thư", "bệnh án", "chẩn đoán",
    "ly hôn", "ly dị", "phá sản", "tù tội", "phạm tội", "vô sinh", "sẽ sinh con", "sẽ cưới",
    "sẽ giàu", "sẽ nghèo", "giàu có suốt đời",
)


def _scan(text: str, needles: tuple[str, ...]) -> list[str]:
    low = (text or "").lower()
    return [n for n in needles if n in low]


# --- The rule record -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ProductRule:
    """One approved product interpretation: one technical state, one meaning, six parts.

    ``input_conditions`` is a dict rather than prose for the same reason it is in
    :mod:`fate_reader.interpretation`: a condition a human reads is a condition a test cannot check.
    ``dimensions`` is drawn from the closed :data:`DIMENSIONS` vocabulary so that downstream
    synthesis and the LLM validator can both ask "did anything new appear?" mechanically.

    The constructor refuses a rule that is missing either half of the balance
    (``positive_expression`` / ``risk_expression``) or that carries a forbidden absolute. Both are
    validated here, at construction, so an unbalanced or overclaiming rule cannot exist in the
    registry even transiently.
    """

    rule_id: str
    rule_version: str
    scope: str
    #: The canonical fact families this rule reads. Never empty — a rule with no factual input is
    #: not an interpretation of anything.
    input_fact_types: tuple[str, ...]
    #: The exact technical state, as data.
    input_conditions: dict
    #: TRẠNG THÁI — the state, named in the reader's vocabulary.
    trang_thai_vi: str
    #: LUẬN GIẢI — what the policy holds this state to mean. Two to four sentences.
    luan_giai_vi: str
    #: MẶT THUẬN — how the tendency expresses well.
    positive_expression_vi: tuple[str, ...]
    #: ĐIỂM CẦN LƯU Ý — how it costs.
    risk_expression_vi: tuple[str, ...]
    #: NÓI GỌN — one line a reader can carry away.
    user_summary_vi: str
    dimensions: tuple[str, ...]
    topic_ids: tuple[str, ...]
    #: Framing that must travel with the meaning, e.g. "đọc theo cung đang xét". Displayed when
    #: present; its job is to stop a scoped meaning being read as a universal one.
    conditions_vi: tuple[str, ...] = ()
    authority: str = AUTHORITY_PRODUCT_INTERPRETATION
    status: str = STATUS_ACTIVE
    policy_ref: str = POLICY_REF
    note: str = ""

    def __post_init__(self) -> None:
        if self.scope not in SCOPES:
            raise ValueError(f"{self.rule_id}: scope {self.scope!r} không hợp lệ")
        if self.status not in RULE_STATUSES:
            raise ValueError(f"{self.rule_id}: status {self.status!r} không hợp lệ")
        if self.authority not in AUTHORITIES:
            raise ValueError(f"{self.rule_id}: authority {self.authority!r} không hợp lệ")
        if not self.input_fact_types:
            raise ValueError(f"{self.rule_id}: không khai báo dữ kiện đầu vào")
        if not self.input_conditions:
            raise ValueError(f"{self.rule_id}: không khai báo trạng thái kỹ thuật đầu vào")
        for dim in self.dimensions:
            if dim not in DIMENSIONS:
                raise ValueError(f"{self.rule_id}: dimension {dim!r} ngoài từ vựng đã đóng")
        if not self.dimensions:
            raise ValueError(f"{self.rule_id}: không khai báo chiều luận giải")
        if self.status == STATUS_ACTIVE:
            if not self.luan_giai_vi.strip():
                raise ValueError(f"{self.rule_id}: ACTIVE mà không có luận giải")
            if not self.positive_expression_vi:
                raise ValueError(f"{self.rule_id}: ACTIVE mà không có mặt thuận")
            if not self.risk_expression_vi:
                raise ValueError(f"{self.rule_id}: ACTIVE mà không có điểm cần lưu ý")
            if not self.user_summary_vi.strip():
                raise ValueError(f"{self.rule_id}: ACTIVE mà không có nói gọn")
            if (not self.topic_ids and self.scope not in MODIFIER_SCOPES
                    and self.scope not in PALACE_SCOPED_SCOPES):
                raise ValueError(f"{self.rule_id}: ACTIVE mà không thuộc chủ đề nào")
        bad_abs: list[str] = []
        bad_sub: list[str] = []
        for text in self.all_text():
            bad_abs.extend(_scan(text, FORBIDDEN_ABSOLUTES))
            bad_sub.extend(_scan(text, FORBIDDEN_SUBJECTS))
        if bad_abs:
            raise ValueError(f"{self.rule_id}: ngôn ngữ tuyệt đối bị cấm: {sorted(set(bad_abs))}")
        if bad_sub:
            raise ValueError(f"{self.rule_id}: chủ đề bị cấm: {sorted(set(bad_sub))}")

    def all_text(self) -> tuple[str, ...]:
        """Every string this rule can put in front of a reader."""
        return (self.trang_thai_vi, self.luan_giai_vi, self.user_summary_vi,
                *self.positive_expression_vi, *self.risk_expression_vi, *self.conditions_vi)

    @property
    def is_modifier(self) -> bool:
        return self.scope in MODIFIER_SCOPES

    def to_dict(self) -> dict:
        return {
            "ruleId": self.rule_id,
            "ruleVersion": self.rule_version,
            "scope": self.scope,
            "inputFactTypes": list(self.input_fact_types),
            "inputConditions": dict(self.input_conditions),
            "trangThaiVi": self.trang_thai_vi,
            "luanGiaiVi": self.luan_giai_vi,
            "positiveExpressionVi": list(self.positive_expression_vi),
            "riskExpressionVi": list(self.risk_expression_vi),
            "conditionsVi": list(self.conditions_vi),
            "userSummaryVi": self.user_summary_vi,
            "dimensions": list(self.dimensions),
            "topicIds": list(self.topic_ids),
            "authority": self.authority,
            "status": self.status,
            "policyRef": self.policy_ref,
            "isModifier": self.is_modifier,
            "note": self.note,
        }


_FAM_STAR = canon.FAMILY_STAR_POSITION
_FAM_PALACE = canon.FAMILY_PALACE_MAPPING
_FAM_TRANSFORM = canon.FAMILY_TRANSFORMATION
_FAM_VOID = canon.FAMILY_VOID_POSITION

# --- A. ÂM DƯƠNG THUẬN / NGHỊCH ---------------------------------------------------------------------------
#
# The engine already publishes the profile (:func:`foundation.yin_yang_profile`) and the đại vận
# direction that follows from it. This family says what the product holds that relationship to mean,
# and it is deliberately about *how development proceeds* rather than about *when*: §8A forbids
# attaching a rigid "before 30" claim, and the reason is that no rule here computes an age. A meaning
# with a number in it that nothing derived is the cheapest kind of false precision.

#: Profile code → (label, direction is thuận). Derived from :mod:`fate_reader.foundation` rather than
#: restated, so the two can never disagree about which combination runs which way.
_YIN_YANG_THUAN = {
    foundation.YinYangProfileCode.DUONG_NAM: True,
    foundation.YinYangProfileCode.AM_NU: True,
    foundation.YinYangProfileCode.AM_NAM: False,
    foundation.YinYangProfileCode.DUONG_NU: False,
}

_YIN_YANG_LABEL_VI = {
    foundation.YinYangProfileCode.DUONG_NAM: "Dương Nam",
    foundation.YinYangProfileCode.DUONG_NU: "Dương Nữ",
    foundation.YinYangProfileCode.AM_NAM: "Âm Nam",
    foundation.YinYangProfileCode.AM_NU: "Âm Nữ",
}

_THUAN_LUAN_GIAI = (
    "Cấu trúc này cho thấy hướng phát triển thường đi cùng chiều với hoàn cảnh sẵn có. "
    "Đương số có xu hướng tiến lên theo những lối đã mở, tận dụng được nền tảng, quan hệ và "
    "cơ hội mà môi trường đưa tới, nên đường đi phần nhiều liền mạch hơn là phải bẻ hướng. "
    "Nhịp trưởng thành vì thế thiên về tích lũy dần thay vì bật lên từ va chạm."
)
_NGHICH_LUAN_GIAI = (
    "Cấu trúc này cho thấy con đường phát triển thường không đi trọn theo hoàn cảnh sẵn có. "
    "Đương số có xu hướng phải tự thích nghi, tự tìm hướng đi và dùng nhiều nỗ lực cá nhân để "
    "tạo thế chủ động, nhất là ở những giai đoạn mà môi trường chưa dọn sẵn đường. "
    "Đường đi vì thế dễ có khúc quanh, và mỗi khúc quanh thường mang lại một cách làm mới."
)


def _yin_yang_rule(code: foundation.YinYangProfileCode) -> ProductRule:
    thuan = _YIN_YANG_THUAN[code]
    label = _YIN_YANG_LABEL_VI[code]
    state = "Âm Dương Thuận Lý" if thuan else "Âm Dương Nghịch Lý"
    return ProductRule(
        rule_id=f"PR_YIN_YANG_{code.value}_v1",
        rule_version="1.0",
        scope=SCOPE_YIN_YANG,
        input_fact_types=("yin_yang_profile",),
        input_conditions={"profileCode": code.value,
                          "decadeDirection": "THUAN" if thuan else "NGHICH"},
        trang_thai_vi=f"{label} — {state}.",
        luan_giai_vi=(_THUAN_LUAN_GIAI if thuan else _NGHICH_LUAN_GIAI),
        positive_expression_vi=(
            ("Thuận theo đà sẵn có nên giữ được nhịp ổn định và ít tiêu hao khi khởi động.",
             "Dễ tận dụng nền tảng, người đỡ đầu và cơ hội đến từ môi trường quen thuộc.",
             "Kế hoạch dài hơi thường bám được đường, ít phải làm lại từ đầu.")
            if thuan else
            ("Quá trình va chạm với hoàn cảnh có thể rèn tính tự chủ, sức bền và khả năng ứng biến.",
             "Thường sớm hình thành chính kiến riêng và cách làm riêng thay vì đi theo khuôn có sẵn.",
             "Khi đã tự mở được một lối, đương số giữ lối đó rất vững vì hiểu rõ vì sao mình chọn.")
        ),
        risk_expression_vi=(
            ("Dễ đi theo quán tính của hoàn cảnh và chậm đặt câu hỏi mình thật sự muốn gì.",
             "Khi môi trường đổi nhịp, việc tự xoay hướng có thể mất nhiều thời gian hơn dự tính.")
            if thuan else
            ("Dễ cảm thấy mình phải tự giải quyết quá nhiều hoặc khó thuận theo môi trường.",
             "Nỗ lực cá nhân cao nên chi phí sức lực lớn, cần chủ động giữ sức thay vì gồng liên tục.")
        ),
        user_summary_vi=(
            "Đường phát triển thiên về đi cùng chiều hoàn cảnh và tích lũy dần."
            if thuan else
            "Đường phát triển thiên về tự thân xoay chuyển hoàn cảnh hơn là được hoàn cảnh dọn sẵn."
        ),
        dimensions=(DIM_DEVELOPMENT_STYLE, DIM_ADAPTATION,
                    DIM_SELF_DIRECTION if not thuan else DIM_STABILITY,
                    DIM_EFFORT_COST),
        topic_ids=(TOPIC_PERSONALITY, TOPIC_INNER_LIFE),
        conditions_vi=("Đây là nhịp phát triển chung, không gắn với một mốc tuổi cụ thể nào.",),
    )


YIN_YANG_RULES: tuple[ProductRule, ...] = tuple(
    _yin_yang_rule(code) for code in (
        foundation.YinYangProfileCode.DUONG_NAM, foundation.YinYangProfileCode.DUONG_NU,
        foundation.YinYangProfileCode.AM_NAM, foundation.YinYangProfileCode.AM_NU)
)


# --- B. MỆNH – CỤC ------------------------------------------------------------------------------------------
#
# All five states, because four of five is a registry that silently answers "no interpretation" for
# whichever chart drew the missing one. The relation is computed by :func:`foundation.menh_cuc_relation`
# from two elements the engine already publishes; nothing here recomputes ngũ hành.

_MENH_CUC_CONTENT: dict[str, dict] = {
    foundation.RELATION_CUC_SINH_MENH: {
        "luan_giai": (
            "Quan hệ này cho thấy nền tảng và hoàn cảnh xuất phát thường nuôi dưỡng được hướng "
            "đi của đương số. Nguồn lực, môi trường học tập hay người đi trước có xu hướng tiếp "
            "sức thay vì cản, nên bước khởi động thường đỡ nhọc hơn. Sức bật vì thế đến từ việc "
            "biết dùng cái đang có, hơn là từ việc phải tự dựng tất cả."),
        "positive": (
            "Dễ nhận được hỗ trợ, tài nguyên hoặc cơ hội đúng lúc từ nền tảng sẵn có.",
            "Khởi động một việc mới thường ít tốn sức hơn so với mặt bằng chung.",
            "Có điều kiện đi đường dài vì hậu phương tương đối vững."),
        "risk": (
            "Dễ quen với thuận lợi nên khả năng chịu va đập cần được rèn thêm một cách chủ động.",
            "Khi nguồn hỗ trợ giảm, đương số có thể mất một nhịp để tự đứng vững."),
        "summary": "Nền tảng có xu hướng tiếp sức cho hướng đi; điểm cần rèn là khả năng tự đứng.",
        "dims": (DIM_RESOURCE, DIM_STABILITY, DIM_DEVELOPMENT_STYLE),
    },
    foundation.RELATION_MENH_SINH_CUC: {
        "luan_giai": (
            "Quan hệ này cho thấy đương số có xu hướng cho đi nhiều vào việc, vào tổ chức hoặc "
            "vào những người quanh mình. Năng lượng chảy từ bản thân ra hoàn cảnh, nên thành quả "
            "thường mang dấu ấn công sức cá nhân rất rõ. Đổi lại, việc giữ lại phần cho chính "
            "mình cần được đặt thành một việc phải làm chứ không để tự nhiên."),
        "positive": (
            "Làm việc có tâm, dễ được tin cậy vì phần đóng góp thật và thấy được.",
            "Có khả năng gây dựng và nuôi một việc từ giai đoạn còn khó.",
            "Quan hệ hợp tác thường bền vì đương số cho trước và giữ lời."),
        "risk": (
            "Dễ tiêu hao vì gánh phần việc hoặc phần lo vượt quá mức cần thiết.",
            "Có xu hướng đặt nhu cầu của việc lên trước nhu cầu của bản thân trong thời gian dài."),
        "summary": "Cho đi nhiều vào việc và vào người; cần chủ động giữ lại phần sức cho mình.",
        "dims": (DIM_EFFORT_COST, DIM_RESOURCE, DIM_WORKING_STYLE),
    },
    foundation.RELATION_TUONG_HOA: {
        "luan_giai": (
            "Quan hệ này cho thấy giữa bản thân và hoàn cảnh không có thế kéo căng rõ "
            "rệt. Đương số có xu hướng vận hành đều, ít cực đoan, và thường tìm được điểm cân "
            "bằng giữa cái mình muốn và cái hoàn cảnh cho phép. Sức mạnh của cấu trúc này nằm ở "
            "độ bền, còn động lực bứt phá thường phải đến từ một lựa chọn có ý thức."),
        "positive": (
            "Giữ được nhịp ổn định, ít bị hoàn cảnh cuốn theo chiều cực đoan.",
            "Dễ hòa nhập nhiều môi trường khác nhau mà không mất mình.",
            "Thích hợp với những việc cần đi lâu và cần giữ chất lượng đều."),
        "risk": (
            "Ít áp lực nội tại nên động lực thay đổi có thể đến chậm.",
            "Dễ dừng ở mức đủ tốt trong khi vẫn còn dư địa để đi xa hơn."),
        "summary": "Bản thân và hoàn cảnh tương đối hòa; điểm cần chủ động là động lực bứt lên.",
        "dims": (DIM_STABILITY, DIM_ADAPTATION, DIM_DEVELOPMENT_STYLE),
    },
    foundation.RELATION_MENH_KHAC_CUC: {
        "luan_giai": (
            "Quan hệ này cho thấy đương số có xu hướng muốn nắn hoàn cảnh theo ý mình thay vì "
            "thuận theo nó. Điều này tạo ra sức chủ động rất rõ và cũng tạo ra ma sát: môi trường "
            "ít khi tự nhường đường, nên phần lớn kết quả đến sau một quá trình đẩy. Cấu trúc này "
            "mạnh khi đương số chọn đúng chỗ để dùng lực, và tốn kém khi dùng lực ở mọi chỗ."),
        "positive": (
            "Chủ động, dám đặt luật chơi riêng thay vì chờ hoàn cảnh sắp đặt.",
            "Sức bền tốt trước áp lực, có khả năng xoay chuyển tình thế đang bất lợi.",
            "Khi đã quyết thì theo được đến cùng."),
        "risk": (
            "Tiêu hao lớn vì phải đẩy nhiều, dễ mệt mà không nhận ra.",
            "Có xu hướng muốn kiểm soát quá mức những phần vốn không nằm trong tay mình.",
            "Khó thuận theo môi trường ngay cả khi thuận theo là lựa chọn rẻ hơn."),
        "summary": "Thiên về chủ động nắn hoàn cảnh; điểm cần lưu ý là chọn chỗ để dùng lực.",
        "dims": (DIM_SELF_DIRECTION, DIM_FRICTION, DIM_EFFORT_COST, DIM_INITIATIVE),
    },
    foundation.RELATION_CUC_KHAC_MENH: {
        "luan_giai": (
            "Quan hệ này cho thấy hoàn cảnh thường đặt ra điều kiện trước, và đương số phải làm "
            "việc bên trong khuôn đó. Sức ép từ môi trường tới sớm và tới đều, nên khả năng chịu "
            "đựng cùng khả năng tìm khe hở để đi thường được rèn từ khá sớm. Cấu trúc này phát "
            "huy khi đương số học cách dùng chính khuôn khổ ấy làm đòn bẩy."),
        "positive": (
            "Khả năng chịu áp lực và thích nghi với ràng buộc thường tốt hơn mặt bằng chung.",
            "Thực tế, biết lượng sức và biết tìm đường đi trong điều kiện hạn chế.",
            "Thành quả đạt được thường vững vì đã qua sàng lọc."),
        "risk": (
            "Dễ có cảm giác bị bó, và cảm giác đó có thể làm nhụt ý định dài hạn.",
            "Có xu hướng hạ thấp mong muốn của mình cho vừa hoàn cảnh, kể cả khi không cần thiết.",
            "Cần chủ động tạo khoảng thở, nếu không áp lực tích lại theo thời gian."),
        "summary": "Hoàn cảnh đặt điều kiện trước; sức mạnh nằm ở khả năng biến ràng buộc thành đòn bẩy.",
        "dims": (DIM_ENVIRONMENT, DIM_ADAPTATION, DIM_EFFORT_COST, DIM_INNER_STABILITY),
    },
}


def _menh_cuc_rule(relation: str) -> ProductRule:
    content = _MENH_CUC_CONTENT[relation]
    return ProductRule(
        rule_id=f"PR_MENH_CUC_{relation}_v1",
        rule_version="1.0",
        scope=SCOPE_MENH_CUC,
        input_fact_types=("menh_cuc_relation",),
        input_conditions={"relation": relation},
        trang_thai_vi=foundation.MENH_CUC_LABELS_VI[relation] + ".",
        luan_giai_vi=content["luan_giai"],
        positive_expression_vi=content["positive"],
        risk_expression_vi=content["risk"],
        user_summary_vi=content["summary"],
        dimensions=content["dims"],
        topic_ids=(TOPIC_PERSONALITY, TOPIC_CAREER, TOPIC_INNER_LIFE),
        conditions_vi=("Đây là quan hệ nền giữa bản mệnh và cục, đọc cùng các phần khác của lá số.",),
    )


MENH_CUC_RULES: tuple[ProductRule, ...] = tuple(
    _menh_cuc_rule(rel) for rel in foundation.MENH_CUC_RELATIONS)


# --- C. TRÀNG SINH -----------------------------------------------------------------------------------------
#
# Twelve stages, each scoped to *the palace being read* rather than to the life as a whole. §8C is
# explicit that a stage must not become a universal good/bad verdict, and the scoping is what
# prevents it: "Mộ at Tài Bạch" is a statement about how the finance domain tends to behave, not a
# statement that the person is in decline.

_TRANG_SINH_CONTENT: dict[foundation.TuViTrangSinhStage, dict] = {
    foundation.TuViTrangSinhStage.TRANG_SINH: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp khởi đầu: lĩnh vực này có xu hướng mở ra, còn "
                      "mới và còn nhiều khả năng định hình. Sức sống tốt nhưng chưa định hình rõ."),
        "positive": ("Dễ bắt đầu, dễ tiếp nhận cái mới trong lĩnh vực này.",
                     "Có sức phục hồi tốt khi lĩnh vực này gặp trục trặc."),
        "risk": ("Còn non nên cần thời gian và cần được nuôi, khó đòi kết quả ngay.",),
        "summary": "Lĩnh vực này đang ở nhịp mở đầu, giàu khả năng nhưng chưa định hình.",
        "dims": (DIM_LIFE_PHASE_TONE, DIM_CHANGE),
    },
    foundation.TuViTrangSinhStage.MOC_DUC: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp thử và gạn: lĩnh vực này dễ có thay đổi, thử "
                      "nghiệm và điều chỉnh trước khi ổn định. Hình thức và sức hút thường nổi "
                      "trước chiều sâu."),
        "positive": ("Linh hoạt, dễ đổi cách làm khi cách cũ không hợp.",
                     "Thường có nét duyên hoặc sức thu hút riêng ở lĩnh vực này."),
        "risk": ("Dễ phân tán, đổi hướng sớm trước khi một hướng kịp cho kết quả.",
                 "Cần chốt tiêu chí, nếu không việc thử nghiệm sẽ kéo dài."),
        "summary": "Lĩnh vực này đang ở nhịp thử nghiệm và điều chỉnh, cần chốt tiêu chí để đi xa.",
        "dims": (DIM_CHANGE, DIM_EXPRESSION_MODE),
    },
    foundation.TuViTrangSinhStage.QUAN_DOI: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp chuẩn bị vào việc: lĩnh vực này bắt đầu có "
                      "hình hài, có kỷ luật và có mục tiêu rõ hơn."),
        "positive": ("Đã đủ vốn liếng để làm thật, tinh thần cầu tiến rõ.",
                     "Chịu học và chịu theo khuôn để lấy nền."),
        "risk": ("Còn thiếu kinh nghiệm thực chiến nên dễ nôn nóng chứng minh.",),
        "summary": "Lĩnh vực này đang vào nhịp chuẩn bị và tích lũy để làm thật.",
        "dims": (DIM_LIFE_PHASE_TONE, DIM_WORKING_STYLE),
    },
    foundation.TuViTrangSinhStage.LAM_QUAN: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp vào guồng: lĩnh vực này có điều kiện phát huy, "
                      "vai trò và trách nhiệm rõ ràng hơn trước."),
        "positive": ("Có đà và có vị thế để làm việc lớn hơn trong lĩnh vực này.",
                     "Trách nhiệm được giao thường đi kèm quyền chủ động."),
        "risk": ("Guồng chạy nhanh nên dễ ôm quá tay và bỏ qua nhịp nghỉ.",),
        "summary": "Lĩnh vực này đang vào guồng, có đà và có vai trò rõ.",
        "dims": (DIM_INITIATIVE, DIM_WORKING_STYLE),
    },
    foundation.TuViTrangSinhStage.DE_VUONG: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp mạnh nhất của vòng: lĩnh vực này biểu hiện đầy "
                      "đủ và rõ ràng. Sức làm tốt, đồng thời cũng là lúc dễ dùng quá sức."),
        "positive": ("Năng lực trong lĩnh vực này thể hiện trọn vẹn, dễ tạo kết quả thấy được.",
                     "Có sức ảnh hưởng và khả năng dẫn dắt phần việc này."),
        "risk": ("Đỉnh thì kế đó là chuyển, nên cần tính trước bước tiếp thay vì giữ nguyên trạng.",
                 "Dễ chủ quan hoặc dùng lực quá mức cần thiết."),
        "summary": "Lĩnh vực này đang ở nhịp mạnh; nên tính sẵn bước chuyển tiếp theo.",
        "dims": (DIM_INITIATIVE, DIM_ENERGY_MANAGEMENT),
    },
    foundation.TuViTrangSinhStage.SUY: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp lắng lại sau cao điểm: lĩnh vực này thiên về "
                      "giữ và tinh chỉnh hơn là mở rộng."),
        "positive": ("Hợp với việc rà soát, tinh gọn và giữ chất lượng.",
                     "Nhìn được cái đã qua nên quyết định thường điềm tĩnh hơn."),
        "risk": ("Mở rộng nhanh trong nhịp này thường tốn sức hơn dự tính.",),
        "summary": "Lĩnh vực này hợp giữ và tinh chỉnh hơn là mở rộng gấp.",
        "dims": (DIM_LIFE_PHASE_TONE, DIM_ENERGY_MANAGEMENT),
    },
    foundation.TuViTrangSinhStage.BENH: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp cần chăm: lĩnh vực này dễ lộ ra chỗ yếu và cần "
                      "được xử lý thay vì bỏ qua."),
        "positive": ("Vấn đề lộ ra sớm nên còn kịp sửa.",
                     "Là lúc thích hợp để bỏ bớt phần đang gây hao."),
        "risk": ("Nếu để trôi, phần yếu trong lĩnh vực này có xu hướng tích lại.",),
        "summary": "Lĩnh vực này đang cần được chăm và xử lý phần yếu, không nên để trôi.",
        "dims": (DIM_ENERGY_MANAGEMENT, DIM_FRICTION),
    },
    foundation.TuViTrangSinhStage.TU: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp khép một chu kỳ: cách làm cũ trong lĩnh vực "
                      "này thường đã hết dư địa và cần được thay bằng cách khác."),
        "positive": ("Là điều kiện tốt để dứt khoát bỏ cái không còn hợp.",
                     "Khép gọn được thì mở mới sẽ nhẹ."),
        "risk": ("Cố giữ nguyên cách cũ trong nhịp này thường tốn sức mà ít kết quả.",),
        "summary": "Lĩnh vực này đang khép một chu kỳ; đổi cách làm dễ hơn là cố giữ.",
        "dims": (DIM_CHANGE, DIM_LIFE_PHASE_TONE),
    },
    foundation.TuViTrangSinhStage.MO: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp thu và cất: lĩnh vực này thiên về tích trữ, "
                      "gói lại và giữ gìn hơn là phô ra."),
        "positive": ("Khả năng tích lũy và giữ của trong lĩnh vực này thường tốt.",
                     "Hợp với việc chuẩn bị nền cho một chu kỳ sau."),
        "risk": ("Dễ khép quá kín, chậm luân chuyển và chậm ra quyết định.",),
        "summary": "Lĩnh vực này đang ở nhịp thu giữ; cần chú ý đừng để khép quá kín.",
        "dims": (DIM_STABILITY, DIM_RESOURCE),
    },
    foundation.TuViTrangSinhStage.TUYET: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp trống giữa hai chu kỳ: lĩnh vực này ít lực đẩy "
                      "sẵn có, nên cái gì xảy ra phần nhiều đến từ chủ động của đương số."),
        "positive": ("Vì trống nên cũng ít ràng buộc, dễ chọn lại từ đầu.",
                     "Là lúc thay đổi cơ bản ít gặp lực cản từ cái cũ."),
        "risk": ("Thiếu đà sẵn nên khởi động cần nhiều lực hơn bình thường.",),
        "summary": "Lĩnh vực này đang ở khoảng trống giữa hai chu kỳ, chủ động là yếu tố quyết định.",
        "dims": (DIM_CHANGE, DIM_SELF_DIRECTION),
    },
    foundation.TuViTrangSinhStage.THAI: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp hình thành ngầm: lĩnh vực này đang tạo hình "
                      "bên trong trước khi biểu hiện ra ngoài."),
        "positive": ("Việc chuẩn bị âm thầm trong nhịp này thường cho kết quả về sau.",
                     "Ý tưởng và dự định dễ nảy và dễ nuôi."),
        "risk": ("Chưa thấy kết quả rõ nên dễ mất kiên nhẫn và bỏ dở giữa chừng.",),
        "summary": "Lĩnh vực này đang hình thành ngầm; nuôi tiếp thì về sau mới rõ.",
        "dims": (DIM_LIFE_PHASE_TONE, DIM_CHANGE),
    },
    foundation.TuViTrangSinhStage.DUONG: {
        "luan_giai": ("Ở cung đang xét, đây là nhịp nuôi dưỡng: lĩnh vực này cần được bồi thêm "
                      "trước khi đưa vào vận hành đầy đủ."),
        "positive": ("Được chăm đúng thì nền của lĩnh vực này khá vững.",
                     "Thường có người hoặc điều kiện hỗ trợ trong giai đoạn này."),
        "risk": ("Đưa vào guồng quá sớm dễ làm hụt nền.",),
        "summary": "Lĩnh vực này đang ở nhịp bồi nền, chưa nên thúc quá nhanh.",
        "dims": (DIM_RESOURCE, DIM_LIFE_PHASE_TONE),
    },
}


def _trang_sinh_rule(stage: foundation.TuViTrangSinhStage) -> ProductRule:
    content = _TRANG_SINH_CONTENT[stage]
    return ProductRule(
        rule_id=f"PR_TRANG_SINH_{stage.value}_v1",
        rule_version="1.0",
        scope=SCOPE_TRANG_SINH,
        input_fact_types=("tuvi_trang_sinh", _FAM_PALACE),
        input_conditions={"stage": stage.value, "ring": "TUVI_CUC"},
        trang_thai_vi=f"Vòng Tràng Sinh: {foundation.TUVI_STAGE_VI[stage]}.",
        luan_giai_vi=content["luan_giai"],
        positive_expression_vi=content["positive"],
        risk_expression_vi=content["risk"],
        user_summary_vi=content["summary"],
        dimensions=content["dims"],
        topic_ids=(),
        conditions_vi=("Đọc theo cung đang xét, không phải là đánh giá tốt xấu cho cả lá số.",),
        note="Scoped to the palace being read; the topic comes from that palace, never from the stage.",
    )


TRANG_SINH_RULES: tuple[ProductRule, ...] = tuple(
    _trang_sinh_rule(stage) for stage in foundation.TUVI_STAGE_ORDER)


# --- D. NATAL TỨ HÓA ----------------------------------------------------------------------------------------
#
# Four transformations, four dimensions, and **no interaction rules**: §8D forbids an automatic
# "Khoa giải Kỵ", and the registry has no mechanism that could express one — a rule reads exactly one
# transformation. Each is a tendency in the domain the transformation lands on, never an event.

_TU_HOA_CONTENT: dict[str, dict] = {
    "Hóa Lộc": {
        "luan_giai": ("Hóa khí này đưa thêm nguồn lực và sức hút vào lĩnh vực mà nó rơi vào. Ở đó "
                      "đương số có xu hướng dễ tìm được cơ hội, dễ được tạo điều kiện, và cũng dễ "
                      "dồn sự quan tâm về phía ấy hơn các phần khác."),
        "positive": ("Cơ hội và nguồn lực trong lĩnh vực này thường đến thuận hơn.",
                     "Có sức hút tự nhiên với người và việc thuộc lĩnh vực này.",
                     "Là chỗ nên đặt trọng tâm khi cần tạo đà."),
        "risk": ("Thuận nên dễ mở rộng quá tay hoặc ôm nhiều hướng cùng lúc.",
                 "Cần tiêu chí chọn lọc, nếu không cơ hội nhiều lại thành phân tán."),
        "summary": "Lĩnh vực này có thêm nguồn lực và cơ hội; nên chọn lọc thay vì ôm hết.",
        "dims": (DIM_RESOURCE, DIM_DEVELOPMENT_STYLE),
    },
    "Hóa Quyền": {
        "luan_giai": ("Hóa khí này đưa thêm quyền chủ động và trách nhiệm vào lĩnh vực mà nó rơi "
                      "vào. Ở đó đương số có xu hướng muốn nắm phần quyết, đồng thời cũng nhận "
                      "phần áp lực và phần cạnh tranh nhiều hơn."),
        "positive": ("Sức chủ động và khả năng quyết trong lĩnh vực này rõ.",
                     "Chịu được trách nhiệm lớn hơn mức trung bình ở phần việc này.",
                     "Khi cần đẩy một việc đi tới, đây là chỗ có lực."),
        "risk": ("Dễ căng vì muốn kiểm soát phần vốn không thuộc quyền mình.",
                 "Cạnh tranh trong lĩnh vực này thường rõ hơn, cần cách xử lý thay vì đối đầu."),
        "summary": "Lĩnh vực này có thêm quyền chủ động và cũng thêm áp lực.",
        "dims": (DIM_INITIATIVE, DIM_SELF_DIRECTION, DIM_FRICTION),
    },
    "Hóa Khoa": {
        "luan_giai": ("Hóa khí này đưa thêm chiều tri thức, danh tiếng và khả năng gỡ rối vào lĩnh "
                      "vực mà nó rơi vào. Ở đó đương số có xu hướng làm việc bài bản hơn, được "
                      "nhìn nhận qua chuyên môn hoặc qua cách xử lý chỉn chu."),
        "positive": ("Chuyên môn và uy tín trong lĩnh vực này dễ được ghi nhận.",
                     "Khi có rối, thường tìm được cách gỡ hợp lý.",
                     "Hợp với việc cần chuẩn mực, học hành và trình bày."),
        "risk": ("Dễ nặng về hình thức chuẩn mực mà chậm ra quyết định.",
                 "Danh tiếng đi kèm kỳ vọng, nên áp lực giữ hình ảnh có thể tăng."),
        "summary": "Lĩnh vực này có thêm chiều chuyên môn và uy tín; điểm cần lưu ý là tốc độ quyết.",
        "dims": (DIM_KNOWLEDGE, DIM_EXPRESSION_MODE),
    },
    "Hóa Kỵ": {
        "luan_giai": ("Hóa khí này đưa thêm ma sát, sự dính mắc và chi phí công sức vào lĩnh vực mà nó "
                      "rơi vào. Ở đó đương số thường bận tâm nhiều hơn, làm kỹ hơn và cũng dễ mắc "
                      "lại lâu hơn ở những chuyện nhỏ. Đây là chiều tiêu hao, không phải một phán "
                      "định về kết quả."),
        "positive": ("Vì bận tâm nhiều nên phần việc này thường được làm kỹ.",
                     "Chỗ vướng lặp lại chính là chỗ chỉ ra việc cần xử lý gốc.",
                     "Sức bám bền, khó bỏ cuộc trong lĩnh vực này."),
        "risk": ("Dễ dính mắc và khó buông, kể cả khi buông là lựa chọn hợp lý hơn.",
                 "Chi phí công sức trong lĩnh vực này thường cao hơn dự tính.",
                 "Cần đặt giới hạn thời gian cho việc gỡ, tránh kéo dài."),
        "summary": "Lĩnh vực này có thêm ma sát và dính mắc; đặt giới hạn cho việc gỡ là điều cần.",
        "dims": (DIM_FRICTION, DIM_ATTACHMENT, DIM_EFFORT_COST),
    },
}

TU_HOA_LABELS = ("Hóa Lộc", "Hóa Quyền", "Hóa Khoa", "Hóa Kỵ")

_TU_HOA_CODE = {"Hóa Lộc": "LOC", "Hóa Quyền": "QUYEN", "Hóa Khoa": "KHOA", "Hóa Kỵ": "KY"}


def _tu_hoa_rule(label: str) -> ProductRule:
    content = _TU_HOA_CONTENT[label]
    return ProductRule(
        rule_id=f"PR_TU_HOA_{_TU_HOA_CODE[label]}_v1",
        rule_version="1.0",
        scope=SCOPE_TU_HOA,
        input_fact_types=(_FAM_TRANSFORM, _FAM_PALACE),
        input_conditions={"transformation": label, "layer": canon.LAYER_NATAL},
        trang_thai_vi=f"{label} (bản mệnh).",
        luan_giai_vi=content["luan_giai"],
        positive_expression_vi=content["positive"],
        risk_expression_vi=content["risk"],
        user_summary_vi=content["summary"],
        dimensions=content["dims"],
        topic_ids=(),
        conditions_vi=("Đọc theo cung mà hóa khí rơi vào; là chiều biểu hiện, không phải một sự việc.",),
        note="No interaction with any other transformation. §8D forbids an automatic Khoa giải Kỵ.",
    )


TU_HOA_RULES: tuple[ProductRule, ...] = tuple(_tu_hoa_rule(label) for label in TU_HOA_LABELS)

# --- 9. MỆNH — ALL FOURTEEN CHÍNH TINH ------------------------------------------------------------------------
#
# §9 asks for core tendencies, strength expression, shadow/risk, working style and — where supported —
# decision style, for every one of the fourteen. All fourteen are ACTIVE here, and that is the whole
# difference between this registry and the source-locked one: :mod:`fate_reader.interpretation` had to
# withhold 天府, 破軍, 七殺 and three others because the *source sentences* are wealth verdicts,
# character insults and lifespan claims that §12/§16 forbid, and softening a source proposition would
# have been mutating it. A product rule has no such constraint, because it is not claiming to
# reproduce a source sentence at all — it states the product's own reading of the star's disposition,
# in the product's own register, and stands or falls on that.
#
# What is still forbidden, and is not merely softened: no profession, no wealth level, no lifespan,
# no event. "Thất Sát ở Mệnh" produces a working style, never a fate.

_STAR_AT_MENH_CONTENT: dict[str, dict] = {
    "Tử Vi": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng đứng vào vị trí trung tâm và giữ chuẩn mực "
                      "cho việc mình làm. Đương số thường có yêu cầu cao với bản thân, muốn phần "
                      "việc của mình chỉnh tề, và ở đâu cũng dễ được trông vào như người điều phối. "
                      "Cách quyết thiên về cân nhắc thể diện và cục diện chung hơn là chỉ nhìn cái lợi trước mắt."),
        "positive": ("Có khả năng đứng ở vị trí điều phối và giữ được chuẩn cho tập thể.",
                     "Tạo được uy tín và cảm giác tin cậy ở người xung quanh.",
                     "Bền chí với những việc cần giữ hình ảnh và chất lượng lâu dài."),
        "risk": ("Kỳ vọng cao nên dễ tự tạo áp lực và khó hài lòng với mức đủ.",
                 "Cần người trợ lực; khi phải làm một mình phần việc chi tiết thì dễ đuối.",
                 "Có xu hướng ngại vị trí phụ ngay cả khi vị trí ấy đang là lựa chọn hợp lý."),
        "summary": "Thiên về vai trò trung tâm và giữ chuẩn; cần người phối hợp để đỡ phần chi tiết.",
        "dims": (DIM_SELF_DIRECTION, DIM_WORKING_STYLE, DIM_DECISION_STYLE),
    },
    "Thiên Cơ": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng nghĩ nhiều, tính nhiều phương án và thích "
                      "nghi nhanh. Đương số thường nhìn ra chuyển động sớm hơn người khác và dễ tìm "
                      "được cách đi vòng khi đường thẳng bị chặn. Quyết định thiên về phân tích và "
                      "hay được xem lại khi có dữ kiện mới."),
        "positive": ("Nhạy bén, học nhanh và bắt được cơ hội sớm.",
                     "Nhiều phương án dự phòng nên ít khi bị dồn vào thế bí.",
                     "Hợp với việc cần tính toán, thiết kế và điều chỉnh liên tục."),
        "risk": ("Nghĩ nhiều nên dễ chậm chốt, hoặc chốt rồi lại mở ra xem lại.",
                 "Đổi hướng sớm khiến một số việc chưa kịp cho kết quả.",
                 "Tâm trí ít khi nghỉ, cần chủ động tạo khoảng lặng."),
        "summary": "Thiên về nghĩ nhanh và nhiều phương án; điểm cần rèn là chốt và theo tới cùng.",
        "dims": (DIM_KNOWLEDGE, DIM_ADAPTATION, DIM_DECISION_STYLE),
    },
    "Thái Dương": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng hướng ra ngoài, gánh vác và cho đi. "
                      "Đương số thường đứng ở chỗ dễ thấy, sẵn sàng nhận phần trách nhiệm cho người "
                      "khác, và lấy việc mình có ích làm động lực chính. Cách làm thiên về công "
                      "khai, rõ ràng, không ưa vòng vo."),
        "positive": ("Nhiệt thành, có sức lan tỏa và dễ tập hợp người quanh mình.",
                     "Dám nhận trách nhiệm và làm gương bằng việc thật.",
                     "Thẳng thắn nên quan hệ ít khúc mắc ngầm."),
        "risk": ("Cho đi nhiều nên dễ tiêu hao, nhất là khi phần đóng góp ít được ghi nhận.",
                 "Thẳng quá mức có thể làm người nghe khó tiếp nhận.",
                 "Dễ ôm phần lo của người khác vượt quá sức mình."),
        "summary": "Thiên về gánh vác và cho đi; cần giữ sức và chọn chỗ để dồn nhiệt tình.",
        "dims": (DIM_EXPRESSION_MODE, DIM_EFFORT_COST, DIM_RELATIONAL_STYLE),
    },
    "Vũ Khúc": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng thực tế, dứt khoát và coi trọng kết quả cụ "
                      "thể. Đương số thường làm nhiều hơn nói, đo việc bằng cái làm được, và có kỷ "
                      "luật với chính mình. Quyết định nhanh, dựa trên tính toán được mất rõ ràng "
                      "hơn là dựa trên cảm tính."),
        "positive": ("Dứt khoát, kỷ luật và làm thật, ít hứa suông.",
                     "Quản lý nguồn lực chặt, biết đặt việc theo thứ tự ưu tiên.",
                     "Chịu được việc khó và việc dài mà không cần ai thúc."),
        "risk": ("Cứng trong giao tiếp nên dễ bị hiểu là lạnh hoặc khó gần.",
                 "Dồn nén cảm xúc, ít chia sẻ phần đang nặng.",
                 "Đo mọi thứ bằng hiệu quả có thể làm hẹp lựa chọn ở việc cần mềm."),
        "summary": "Thiên về thực tế và dứt khoát; điểm cần lưu ý là phần mềm trong quan hệ.",
        "dims": (DIM_DECISION_STYLE, DIM_WORKING_STYLE, DIM_RESOURCE),
    },
    "Thiên Đồng": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng ôn hòa, dễ chịu và biết tìm phần nhẹ "
                      "nhàng trong đời sống. Đương số thường ít gây xung đột, thích môi trường êm "
                      "và có khả năng phục hồi tinh thần khá tốt sau chuyện không vui."),
        "positive": ("Dễ gần, ít va chạm, giữ được hòa khí quanh mình.",
                     "Biết hưởng và biết cân bằng, ít tự đày mình.",
                     "Phục hồi tinh thần nhanh nên đi được đường dài."),
        "risk": ("Thiếu áp lực thì dễ trì hoãn và chậm khởi động.",
                 "Ngại va chạm nên có lúc nhận phần thiệt cho êm chuyện.",
                 "Cần mục tiêu tự đặt, nếu không dễ trôi theo hoàn cảnh."),
        "summary": "Thiên về ôn hòa và cân bằng; động lực cần được tự đặt thay vì chờ áp lực.",
        "dims": (DIM_RELATIONAL_STYLE, DIM_INNER_STABILITY, DIM_INITIATIVE),
    },
    "Liêm Trinh": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng sống theo nguyên tắc và làm việc với "
                      "cường độ cao bên trong. Đương số thường có chuẩn riêng khá chặt, đã theo thì "
                      "theo tới nơi, và phản ứng mạnh khi thấy nguyên tắc bị chạm. Bề ngoài có thể "
                      "điềm đạm trong khi bên trong khá quyết liệt."),
        "positive": ("Có nguyên tắc rõ và giữ được nguyên tắc dưới áp lực.",
                     "Làm việc tới cùng, không bỏ dở giữa chừng.",
                     "Có sức hấp dẫn riêng ở sự sắc nét và dứt khoát."),
        "risk": ("Căng thẳng nội tâm dễ tích lại vì ít bộc lộ ra ngoài.",
                 "Khi bị chạm nguyên tắc thì phản ứng dễ mạnh hơn mức tình huống cần.",
                 "Chuẩn chặt có thể thành khắt khe với bản thân và với người."),
        "summary": "Thiên về nguyên tắc và cường độ cao; cần lối xả cho phần căng bên trong.",
        "dims": (DIM_SELF_DIRECTION, DIM_FRICTION, DIM_INNER_STABILITY),
    },
    "Thiên Phủ": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng ổn định, biết giữ và biết thu vén. "
                      "Đương số thường là chỗ dựa cho người khác, thận trọng trước rủi ro, và thích "
                      "xây nền chắc trước khi mở rộng. Quyết định thiên về an toàn và tính đường lui."),
        "positive": ("Đáng tin, giữ được cái đã có và ít để thất thoát.",
                     "Điềm tĩnh trong biến động, là chỗ dựa cho người quanh mình.",
                     "Xây nền kỹ nên những gì dựng lên thường bền."),
        "risk": ("Thủ thế nên có lúc bỏ lỡ cơ hội cần quyết nhanh.",
                 "Ngại mạo hiểm khiến bước chuyển đến chậm hơn cần thiết.",
                 "Giữ nhiều dễ thành nặng gánh, cần biết buông bớt phần không còn dùng."),
        "summary": "Thiên về ổn định và giữ gìn; điểm cần lưu ý là tốc độ khi cơ hội đòi quyết nhanh.",
        "dims": (DIM_STABILITY, DIM_RESOURCE, DIM_DECISION_STYLE),
    },
    "Thái Âm": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng tinh tế, hướng nội và chú ý tới cảm nhận "
                      "của người khác. Đương số thường làm việc kỹ ở phần chi tiết, có thẩm mỹ "
                      "riêng, và thích cách tiếp cận mềm hơn là đối đầu trực diện."),
        "positive": ("Tinh tế, chu đáo và nhớ những chi tiết người khác bỏ qua.",
                     "Có gu và khả năng tạo ra không gian dễ chịu quanh mình.",
                     "Chăm sóc người thân kỹ, quan hệ gần thường sâu."),
        "risk": ("Nghĩ ngợi nhiều, dễ chịu ảnh hưởng bởi không khí xung quanh.",
                 "Cảm xúc lên xuống có thể làm nhịp làm việc không đều.",
                 "Ngại nói thẳng nên có lúc để bụng thay vì xử lý sớm."),
        "summary": "Thiên về tinh tế và hướng nội; cần chủ động nói ra thay vì để bụng.",
        "dims": (DIM_EXPRESSION_MODE, DIM_RELATIONAL_STYLE, DIM_INNER_STABILITY),
    },
    "Tham Lang": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng nhiều ham thích, nhiều mối quan tâm và "
                      "sức sống mạnh. Đương số thường giao tiếp tốt, học được nhiều thứ cùng lúc, "
                      "và bị hấp dẫn bởi cái mới. Quyết định dễ chịu ảnh hưởng của hứng thú tại thời điểm đó."),
        "positive": ("Đa năng, xoay xở tốt và bắt nhịp nhanh với môi trường mới.",
                     "Giao tiếp linh hoạt, dễ tạo quan hệ rộng.",
                     "Sức sống và độ nhiệt cao, kéo được không khí đi lên."),
        "risk": ("Dàn trải nhiều hướng nên khó dồn đủ lực cho một hướng.",
                 "Dễ bị cuốn theo cái đang hấp dẫn mà rời mục tiêu đã đặt.",
                 "Cần tiêu chí chọn, nếu không cơ hội nhiều lại thành phân tâm."),
        "summary": "Thiên về đa năng và giao tiếp rộng; điểm cần lưu ý là chọn một hướng để dồn lực.",
        "dims": (DIM_ADAPTATION, DIM_RELATIONAL_STYLE, DIM_DECISION_STYLE),
    },
    "Cự Môn": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng phân tích, đặt câu hỏi và dùng lời nói làm "
                      "công cụ chính. Đương số thường nhìn ra chỗ chưa ổn trước khi người khác thấy, "
                      "và không dễ chấp nhận một câu trả lời chưa đủ. Quyết định dựa nhiều trên lập luận."),
        "positive": ("Phân tích sắc, phát hiện vấn đề sớm và nói có căn cứ.",
                     "Hợp với việc cần thuyết phục, giải thích hoặc phản biện.",
                     "Không dễ bị dẫn dắt bởi lập luận hời hợt."),
        "risk": ("Hoài nghi nhiều nên dễ mệt và dễ làm người đối diện thấy bị chất vấn.",
                 "Lời nói có sức nặng nên khi nói lúc đang căng thì dễ để lại vết.",
                 "Dễ vướng hiểu lầm nếu không nói rõ ý định phía sau câu hỏi."),
        "summary": "Thiên về phân tích và lời nói sắc; cần chú ý cách nói để tránh hiểu lầm.",
        "dims": (DIM_KNOWLEDGE, DIM_EXPRESSION_MODE, DIM_FRICTION),
    },
    "Thiên Tướng": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng phò tá, điều phối và giữ công bằng. "
                      "Đương số thường là người đứng giữa làm cho việc chạy, coi trọng chữ tín và "
                      "hình thức đúng mực. Quyết định thiên về cân nhắc các bên hơn là áp đặt."),
        "positive": ("Đáng tin, điều phối tốt và giữ được hòa khí trong nhóm.",
                     "Coi trọng chữ tín nên hợp tác lâu dài thường thuận.",
                     "Chỉn chu, làm việc có trước có sau."),
        "risk": ("Nể nang nên khó từ chối, dễ nhận thêm phần việc không thuộc mình.",
                 "Vai trò biểu hiện rõ hay mờ tùy bối cảnh và người cùng làm.",
                 "Cân nhắc nhiều bên có thể làm chậm quyết định cần dứt khoát."),
        "summary": "Thiên về điều phối và giữ chữ tín; cần rèn khả năng từ chối đúng lúc.",
        "dims": (DIM_RELATIONAL_STYLE, DIM_WORKING_STYLE, DIM_ENVIRONMENT),
    },
    "Thiên Lương": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng che chở, có chính kiến và thiên về "
                      "nguyên tắc lớn. Đương số thường được tìm đến khi có chuyện rối, có khả năng "
                      "nhìn xa và trấn tĩnh tình huống. Cách nghĩ thiên về đúng sai hơn là hơn thua."),
        "positive": ("Che chở được người khác và giữ được bình tĩnh khi việc rối.",
                     "Có chính kiến, không dễ chạy theo đám đông.",
                     "Nhìn xa nên lời khuyên thường dùng được."),
        "risk": ("Ôm việc của người khác nên dễ nặng gánh.",
                 "Nghiêng về khuyên bảo có thể khiến người nghe thấy bị dạy.",
                 "Chậm buông những chuyện lẽ ra không cần giữ."),
        "summary": "Thiên về che chở và nguyên tắc; điểm cần lưu ý là biết dừng việc ôm giúp.",
        "dims": (DIM_RELATIONAL_STYLE, DIM_SELF_DIRECTION, DIM_EFFORT_COST),
    },
    "Thất Sát": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng quyết liệt, tự lập và dám đi vào việc khó. "
                      "Đương số thường tự xoay sớm, chịu được áp lực cao và không thích bị quản chi "
                      "tiết. Quyết định nhanh và dứt, ít khi lưỡng lự lâu."),
        "positive": ("Dám làm, dám nhận việc khó mà người khác né.",
                     "Chịu áp lực tốt và giữ được đầu lạnh khi tình thế gấp.",
                     "Tự lập sớm nên ít phụ thuộc vào hoàn cảnh."),
        "risk": ("Nóng và dứt khoát quá nhanh có thể bỏ qua phương án mềm hơn.",
                 "Có xu hướng tự gánh một mình nên dễ đơn độc và hao sức.",
                 "Cần chủ động giữ nhịp nghỉ, vì cường độ làm việc thường cao."),
        "summary": "Thiên về quyết liệt và tự lập; cần giữ sức và chấp nhận trợ lực.",
        "dims": (DIM_INITIATIVE, DIM_SELF_DIRECTION, DIM_ENERGY_MANAGEMENT),
    },
    "Phá Quân": {
        "luan_giai": ("Cấu trúc này cho thấy xu hướng phá cũ để dựng mới. Đương số ít khi bằng "
                      "lòng với cách làm đã quen, sẵn sàng làm lại từ đầu khi thấy hướng cũ hết dư "
                      "địa, và thường mở được lối riêng. Đổi lại, nhịp sống có nhiều đoạn chuyển hơn bình thường."),
        "positive": ("Dám thay đổi và dám làm lại, ít bị trói vào cái cũ.",
                     "Mở được lối riêng ở chỗ người khác thấy bế tắc.",
                     "Sức bật mạnh sau mỗi lần đổi hướng."),
        "risk": ("Đổi nhiều nên phần tích lũy dễ bị ngắt quãng.",
                 "Hao tổn công sức khi phá trước lúc phương án mới đủ rõ.",
                 "Cần một cái neo dài hạn để những lần đổi hướng cộng dồn thành kết quả."),
        "summary": "Thiên về đổi mới và làm lại; cần một cái neo dài hạn để tích lũy không bị ngắt.",
        "dims": (DIM_CHANGE, DIM_INITIATIVE, DIM_DEVELOPMENT_STYLE),
    },
}

CHINH_TINH: tuple[str, ...] = tuple(_STAR_AT_MENH_CONTENT)


def _star_at_menh_rule(star_vi: str) -> ProductRule:
    content = _STAR_AT_MENH_CONTENT[star_vi]
    code = canon.ALL_STAR_CODES.get(star_vi, "") or star_vi
    return ProductRule(
        rule_id=f"PR_STAR_AT_MENH_{code}_v1",
        rule_version="1.0",
        scope=SCOPE_STAR_AT_MENH,
        input_fact_types=(_FAM_STAR, _FAM_PALACE),
        input_conditions={"star": star_vi, "starCode": code, "system": "chính tinh",
                          "palace": "Mệnh", "layer": canon.LAYER_NATAL},
        trang_thai_vi=f"{star_vi} thủ Mệnh.",
        luan_giai_vi=content["luan_giai"],
        positive_expression_vi=content["positive"],
        risk_expression_vi=content["risk"],
        user_summary_vi=content["summary"],
        dimensions=content["dims"],
        topic_ids=(TOPIC_PERSONALITY,),
        conditions_vi=("Là thiên hướng của bản thân, đọc cùng các cung khác của lá số.",),
        note="No profession, wealth level or lifespan is derived from a single star (§9).",
    )


STAR_AT_MENH_RULES: tuple[ProductRule, ...] = tuple(
    _star_at_menh_rule(star) for star in CHINH_TINH)


# --- 10. THÂN CƯ --------------------------------------------------------------------------------------------
#
# Six placements, read as *where action and attention increasingly concentrate* — never as an age.
# §10 forbids the automatic "after 30" claim for the same reason §8A does: nothing here computes it.

_THAN_CU_CONTENT: dict[str, dict] = {
    "Mệnh": {
        "luan_giai": ("Vị trí này cho thấy trọng tâm hành động dồn về chính bản thân đương số. "
                      "Cái mình muốn, cái mình chọn và cách mình xoay xở là trục chính, nên phần "
                      "lớn chuyển biến trong đời thường bắt đầu từ một quyết định của chính mình."),
        "positive": ("Tính tự quyết cao, ít phụ thuộc vào người khác để bắt đầu.",
                     "Bản thân và hướng đi tương đối nhất quán."),
        "risk": ("Ít lực đẩy từ bên ngoài nên khi mình chững thì việc cũng chững.",
                 "Dễ ôm hết vào mình thay vì chia bớt."),
        "summary": "Trọng tâm đời sống dồn vào chính bản thân và những lựa chọn của mình.",
        "dims": (DIM_ATTENTION_FOCUS, DIM_SELF_DIRECTION),
        "topics": (TOPIC_PERSONALITY,),
    },
    "Phúc Đức": {
        "luan_giai": ("Vị trí này cho thấy trọng tâm dần nghiêng về đời sống tinh thần: cảm "
                      "giác an ổn bên trong, giá trị sống và chất lượng của sự thụ hưởng. Đương số "
                      "thường lấy sự yên trong lòng làm thước đo cuối cùng cho một lựa chọn."),
        "positive": ("Biết mình cần gì để yên, nên ít chạy theo tiêu chuẩn của người khác.",
                     "Khả năng hồi phục tinh thần tốt, có nền để đi đường dài."),
        "risk": ("Khi trong lòng chưa yên thì các mặt khác dễ bị kéo theo.",
                 "Dễ ưu tiên cảm giác dễ chịu hơn việc cần làm."),
        "summary": "Đời sống tinh thần và cảm giác an ổn trở thành trục quan trọng.",
        "dims": (DIM_ATTENTION_FOCUS, DIM_INNER_STABILITY),
        "topics": (TOPIC_INNER_LIFE,),
    },
    "Quan Lộc": {
        "luan_giai": ("Vị trí này cho thấy trọng tâm dồn về sự nghiệp và vai trò xã hội. "
                      "Công việc không chỉ là kế sinh nhai mà còn là nơi đương số định nghĩa mình, "
                      "nên phần lớn năng lượng và sự chú ý sẽ chảy về hướng đó."),
        "positive": ("Đầu tư cho sự nghiệp bền bỉ, dễ đi xa trong nghề.",
                     "Trách nhiệm với việc cao, được tin giao phần quan trọng."),
        "risk": ("Cân bằng công việc và phần đời riêng cần được giữ có ý thức.",
                 "Khi công việc trục trặc, cảm giác về giá trị bản thân dễ bị ảnh hưởng theo."),
        "summary": "Sự nghiệp và vai trò xã hội trở thành trục hành động chính.",
        "dims": (DIM_ATTENTION_FOCUS, DIM_WORKING_STYLE),
        "topics": (TOPIC_CAREER,),
    },
    "Tài Bạch": {
        "luan_giai": ("Vị trí này cho thấy nguồn lực tài chính, sự tự chủ và việc quản trị "
                      "vật chất trở thành một trục quan trọng của hành động và quyết định. Đương số "
                      "thường tính tới yếu tố nguồn lực khá sớm trong mỗi lựa chọn."),
        "positive": ("Ý thức về nguồn lực rõ, chủ động trong việc tạo và giữ.",
                     "Khả năng tự chủ tài chính thường được xây từ sớm."),
        "risk": ("Cảm giác về giá trị bản thân hoặc về an toàn dễ bị buộc chặt vào tiền.",
                 "Cần phân biệt giữa đủ an toàn và tích thêm cho yên tâm."),
        "summary": "Tài chính và sự tự chủ vật chất trở thành trục quyết định quan trọng.",
        "dims": (DIM_ATTENTION_FOCUS, DIM_RESOURCE),
        "topics": (TOPIC_FINANCE,),
    },
    "Thiên Di": {
        "luan_giai": ("Vị trí này cho thấy trọng tâm nghiêng ra bên ngoài: môi trường, sự di "
                      "chuyển và các mối quan hệ rộng. Đương số thường bộc lộ mình rõ nhất khi ra "
                      "khỏi phạm vi quen thuộc, và cơ hội cũng hay đến từ đó."),
        "positive": ("Thích nghi tốt với môi trường mới, quan hệ rộng.",
                     "Cơ hội thường đến qua sự di chuyển và tiếp xúc bên ngoài."),
        "risk": ("Ở lâu trong một khuôn hẹp dễ thấy bí bách.",
                 "Nhiều di chuyển thì phần ổn định bên trong cần được chăm riêng."),
        "summary": "Môi trường bên ngoài và sự di chuyển trở thành trục quan trọng.",
        "dims": (DIM_ATTENTION_FOCUS, DIM_ENVIRONMENT),
        "topics": (TOPIC_SOCIAL,),
    },
    "Phu Thê": {
        "luan_giai": ("Vị trí này cho thấy quan hệ đôi lứa và người bạn đời trở thành một "
                      "trục quan trọng của đời sống. Chất lượng của mối quan hệ gần có xu hướng "
                      "ảnh hưởng rõ tới nhịp sống, tinh thần và cả các lựa chọn khác của đương số."),
        "positive": ("Coi trọng quan hệ gần, đầu tư thật cho đời sống chung.",
                     "Khi mối quan hệ thuận, các mặt khác cũng được tiếp sức rõ rệt."),
        "risk": ("Dễ đặt nhiều kỳ vọng vào một người, nên biến động trong quan hệ tác động mạnh.",
                 "Cần giữ một phần độc lập riêng bên cạnh đời sống chung."),
        "summary": "Quan hệ bạn đời trở thành trục quan trọng, ảnh hưởng rõ tới các mặt khác.",
        "dims": (DIM_ATTENTION_FOCUS, DIM_RELATIONAL_STYLE, DIM_ATTACHMENT),
        "topics": (TOPIC_RELATIONSHIP,),
    },
}

THAN_CU_PALACES: tuple[str, ...] = tuple(_THAN_CU_CONTENT)

_PALACE_CODE = {
    "Mệnh": "MENH", "Huynh Đệ": "HUYNH_DE", "Phu Thê": "PHU_THE", "Tử Tức": "TU_TUC",
    "Tài Bạch": "TAI_BACH", "Tật Ách": "TAT_ACH", "Thiên Di": "THIEN_DI", "Nô Bộc": "NO_BOC",
    "Quan Lộc": "QUAN_LOC", "Điền Trạch": "DIEN_TRACH", "Phúc Đức": "PHUC_DUC",
    "Phụ Mẫu": "PHU_MAU",
}


def _than_cu_rule(palace: str) -> ProductRule:
    content = _THAN_CU_CONTENT[palace]
    return ProductRule(
        rule_id=f"PR_THAN_CU_{_PALACE_CODE[palace]}_v1",
        rule_version="1.0",
        scope=SCOPE_THAN_CU,
        input_fact_types=(_FAM_PALACE,),
        input_conditions={"than": True, "palace": palace, "layer": canon.LAYER_NATAL},
        trang_thai_vi=f"Thân cư {palace}.",
        luan_giai_vi=content["luan_giai"],
        positive_expression_vi=content["positive"],
        risk_expression_vi=content["risk"],
        user_summary_vi=content["summary"],
        dimensions=content["dims"],
        topic_ids=content["topics"],
        conditions_vi=("Là trục chú ý dần rõ theo thời gian, không gắn với một mốc tuổi cụ thể.",),
    )


THAN_CU_RULES: tuple[ProductRule, ...] = tuple(
    _than_cu_rule(palace) for palace in THAN_CU_PALACES)

# --- 11/12. EVERY PALACE HAS A FUNCTIONAL MEANING ------------------------------------------------------------
#
# All twelve, because §12 says all twelve. Each states what domain the palace *is*, what a positive
# expression of it looks like, what tension there looks like, and how a resident star's tendency is
# read once it lands there. That last part is what stops the star rules and the palace rules being
# two unrelated lists: a palace rule is the frame, a star rule is the content, and the synthesis in
# :mod:`fate_reader.product_synthesis` is allowed to put them together precisely because both are
# approved interpretations of the same chart.

_PALACE_CONTENT: dict[str, dict] = {
    "Mệnh": {
        "domain": "bản thân, thiên hướng và cách đương số bước vào cuộc sống",
        "luan_giai": ("Đây là cung gốc: nó cho thấy thiên hướng, cách phản ứng và cái nhìn nền của "
                      "đương số. Mọi phần khác của lá số đều được đọc trong quan hệ với nó, nên "
                      "hiểu đúng phần này thì các phần còn lại cũng sáng ra theo."),
        "positive": ("Hiểu mình và đi đúng thiên hướng thì các mặt khác dễ thuận theo.",),
        "risk": ("Khi cung này chịu nhiều ma sát, cảm giác về phương hướng dễ bị lung lay.",),
        "star_frame": "Sao ở Mệnh cho biết thiên hướng nền của đương số.",
        "summary": "Đây là chỗ đọc ra thiên hướng gốc của bạn; các phần khác đều soi lại vào đây.",
        "dims": (DIM_SELF_DIRECTION, DIM_DEVELOPMENT_STYLE),
    },
    "Phụ Mẫu": {
        "domain": "cha mẹ, người đi trước và nền giáo dưỡng ban đầu",
        "luan_giai": ("Phần này cho thấy quan hệ của đương số với cha mẹ và với lớp người đi trước, "
                      "cùng ảnh hưởng của nền giáo dưỡng ban đầu lên cách đương số nhìn thẩm quyền, "
                      "khuôn phép và sự chỉ dẫn."),
        "positive": ("Quan hệ với người đi trước thuận thì có chỗ dựa và có người chỉ đường.",),
        "risk": ("Khi cung này căng, khoảng cách hoặc kỳ vọng giữa hai thế hệ dễ thành áp lực.",),
        "star_frame": "Sao ở Phụ Mẫu cho biết sắc thái của quan hệ với cha mẹ và người đi trước.",
        "summary": "Cách bạn nhìn khuôn phép và sự chỉ dẫn thường mang dấu của nền giáo dưỡng ban đầu.",
        "dims": (DIM_RELATIONAL_STYLE, DIM_ENVIRONMENT),
    },
    "Phúc Đức": {
        "domain": "đời sống tinh thần, khả năng phục hồi và nền tảng gia tộc",
        "luan_giai": ("Phần này cho thấy độ ổn định bên trong của đương số, khả năng hồi phục sau "
                      "biến động, và cái nền văn hóa – gia tộc mà đương số mang theo. Đây cũng là "
                      "chỗ quyết định một kết quả đã đạt được có giữ được lâu hay không."),
        "positive": ("Nền tinh thần vững thì chịu được biến động và giữ được thành quả.",),
        "risk": ("Khi cung này bất ổn, đương số dễ mệt trong lòng dù bên ngoài vẫn ổn.",),
        "star_frame": "Sao ở Phúc Đức cho biết cách đương số tìm sự yên ổn và phục hồi.",
        "summary": "Nền tinh thần quyết định bạn giữ được thành quả tới đâu và hồi lại nhanh hay chậm.",
        "dims": (DIM_INNER_STABILITY, DIM_ENERGY_MANAGEMENT),
    },
    "Điền Trạch": {
        "domain": "nhà cửa, nơi ở và tài sản cố định",
        "luan_giai": ("Phần này cho thấy quan hệ của đương số với chỗ ở, với tài sản giữ lâu và với "
                      "nhu cầu có một không gian thuộc về mình. Không gian sống ổn hay động thường "
                      "kéo theo nhịp của nhiều mặt khác."),
        "positive": ("Có chỗ ở ổn định và hợp ý thì nhịp sống chung cũng ổn theo.",),
        "risk": ("Khi cung này động, việc chuyển chỗ hoặc thay đổi không gian sống dễ lặp lại.",),
        "star_frame": "Sao ở Điền Trạch cho biết cách đương số gắn bó và sắp đặt không gian sống.",
        "summary": "Chỗ ở ổn hay động thường kéo theo nhịp của nhiều mặt khác trong đời sống.",
        "dims": (DIM_STABILITY, DIM_ENVIRONMENT),
    },
    "Quan Lộc": {
        "domain": "sự nghiệp, công việc và vai trò xã hội",
        "luan_giai": ("Phần này cho thấy cách đương số làm việc, quan hệ với trách nhiệm và vị trí "
                      "mà đương số hướng tới trong môi trường nghề nghiệp. Đây là chỗ năng lực cá "
                      "nhân gặp yêu cầu của môi trường, nên mức khớp giữa hai bên quyết định phần "
                      "lớn nhịp đi của con đường nghề."),
        "positive": ("Khi hợp việc và hợp môi trường, năng lực được dùng đúng chỗ và đi xa.",),
        "risk": ("Khi cung này căng, áp lực nghề nghiệp dễ lan sang các mặt khác của đời sống.",),
        "star_frame": "Sao ở Quan Lộc cho biết phong cách làm việc và môi trường hợp với đương số.",
        "summary": "Nghề đi nhanh hay chậm phần nhiều tùy mức khớp giữa cách bạn làm và nơi bạn làm.",
        "dims": (DIM_WORKING_STYLE, DIM_INITIATIVE),
    },
    "Nô Bộc": {
        "domain": "bạn bè, cộng sự và mạng lưới quanh mình",
        "luan_giai": ("Phần này cho thấy chất lượng mạng lưới quanh đương số — bạn bè, cộng sự, "
                      "người cùng làm — và cách đương số cho và nhận trong những quan hệ ấy. Phần "
                      "lớn cơ hội và phần lớn phiền toái đều đi qua đây."),
        "positive": ("Mạng lưới tốt thì cơ hội và trợ lực đến qua người quen.",),
        "risk": ("Khi cung này lệch, đương số dễ cho nhiều hơn nhận hoặc chọn nhầm người đồng hành.",),
        "star_frame": "Sao ở Nô Bộc cho biết kiểu quan hệ cộng sự mà đương số thường gặp.",
        "summary": "Phần lớn cơ hội và phần lớn phiền toái đều đi qua mạng lưới quanh bạn.",
        "dims": (DIM_RELATIONAL_STYLE, DIM_ENVIRONMENT),
    },
    "Thiên Di": {
        "domain": "môi trường bên ngoài, di chuyển và cách thế giới đối đãi",
        "luan_giai": ("Phần này cho thấy đương số khi ra ngoài phạm vi quen thuộc: cách thích nghi, "
                      "cách được người khác nhìn nhận và những gì thường đến qua sự di chuyển. Với "
                      "nhiều người, đây là nơi bộc lộ rõ hơn cả ở nhà."),
        "positive": ("Ra ngoài thuận thì cơ hội mở rộng và tầm nhìn cũng mở theo.",),
        "risk": ("Khi cung này động mạnh, nhịp sống dễ nhiều xáo trộn và cần điểm neo.",),
        "star_frame": "Sao ở Thiên Di cho biết đương số biểu hiện thế nào khi ra khỏi vùng quen.",
        "summary": "Bạn thường bộc lộ rõ hơn khi ra khỏi vùng quen, và cơ hội hay đến từ đó.",
        "dims": (DIM_ENVIRONMENT, DIM_ADAPTATION),
    },
    "Tật Ách": {
        "domain": "sức khỏe, cách chịu áp lực và những chỗ dễ hao",
        "luan_giai": ("Phần này cho thấy cách cơ thể và tinh thần của đương số phản ứng với áp lực, "
                      "cùng những chỗ thường hao sức trước tiên. Đây là chiều quản trị năng lượng, "
                      "không phải một kết luận y khoa."),
        "positive": ("Biết chỗ mình dễ hao thì việc giữ sức chủ động hơn.",),
        "risk": ("Khi làm việc quá nhịp, các dấu hiệu mệt thường xuất hiện ở đúng những chỗ ấy.",),
        "star_frame": "Sao ở Tật Ách cho biết kiểu áp lực mà đương số nhạy cảm hơn cả.",
        "summary": "Biết trước chỗ mình dễ hao là cách giữ sức chủ động nhất, không phải một kết luận y khoa.",
        "dims": (DIM_ENERGY_MANAGEMENT, DIM_INNER_STABILITY),
    },
    "Tài Bạch": {
        "domain": "tiền bạc, nguồn lực và cách quản trị vật chất",
        "luan_giai": ("Phần này cho thấy cách đương số kiếm, giữ và dùng nguồn lực, cùng quan hệ "
                      "giữa mức tự chủ tài chính và động lực cá nhân. Cách kiếm và cách giữ có ăn "
                      "khớp với nhau hay không thường quan trọng hơn con số ở một thời điểm."),
        "positive": ("Cách kiếm và cách giữ ăn khớp nhau thì nguồn lực tích được đều.",),
        "risk": ("Khi cung này căng, dòng tiền dễ vào ra thất thường và cần kỷ luật riêng.",),
        "star_frame": "Sao ở Tài Bạch cho biết cách đương số tiếp cận tiền bạc và nguồn lực.",
        "summary": "Cách kiếm và cách giữ có ăn khớp nhau hay không thường quan trọng hơn con số nhất thời.",
        "dims": (DIM_RESOURCE, DIM_DECISION_STYLE),
    },
    "Tử Tức": {
        "domain": "con cái, thế hệ sau và những gì mình gây dựng rồi trao lại",
        "luan_giai": ("Phần này cho thấy quan hệ của đương số với con cái và với thế hệ sau, cùng "
                      "cách đương số nuôi dưỡng một cái gì đó rồi để nó tự lớn — điều cũng đúng với "
                      "những việc mình gây dựng rồi trao lại."),
        "positive": ("Quan hệ với thế hệ sau thuận thì việc nuôi dưỡng nhẹ và có kết quả.",),
        "risk": ("Khi cung này căng, kỳ vọng và cách dạy dễ trở thành chỗ va chạm.",),
        "star_frame": "Sao ở Tử Tức cho biết cách đương số nuôi dạy và trao lại.",
        "summary": "Cách bạn nuôi rồi để cho tự lớn định phần lớn quan hệ với thế hệ sau.",
        "dims": (DIM_RELATIONAL_STYLE, DIM_ATTENTION_FOCUS),
    },
    "Phu Thê": {
        "domain": "bạn đời, quan hệ đôi lứa và đời sống chung",
        "luan_giai": ("Phần này cho thấy kiểu quan hệ gần mà đương số hướng tới, nhu cầu tình cảm "
                      "phía sau nó, và cách hai người vận hành đời sống chung. Mức khớp giữa nhu "
                      "cầu của hai bên thường quan trọng hơn việc ai đúng ai sai."),
        "positive": ("Khi nhu cầu hai bên gặp nhau, quan hệ trở thành nguồn tiếp sức rõ rệt.",),
        "risk": ("Khi cung này căng, khác biệt về nhịp sống hoặc kỳ vọng dễ thành mâu thuẫn lặp lại.",),
        "star_frame": "Sao ở Phu Thê cho biết kiểu bạn đời và kiểu quan hệ mà đương số thường gặp.",
        "summary": "Mức khớp giữa nhu cầu hai bên thường quyết định nhiều hơn chuyện ai đúng ai sai.",
        "dims": (DIM_RELATIONAL_STYLE, DIM_ATTACHMENT),
    },
    "Huynh Đệ": {
        "domain": "anh chị em, người ngang hàng và quan hệ cộng tác gần",
        "luan_giai": ("Phần này cho thấy quan hệ của đương số với anh chị em và với những người "
                      "ngang hàng — nơi đương số học cách chia sẻ, cạnh tranh lành mạnh và phối hợp "
                      "với người ở cùng vị thế với mình."),
        "positive": ("Quan hệ ngang hàng thuận thì có người cùng gánh và cùng bàn.",),
        "risk": ("Khi cung này lệch, việc so sánh hoặc phân chia trách nhiệm dễ thành khúc mắc.",),
        "star_frame": "Sao ở Huynh Đệ cho biết cách đương số phối hợp với người ngang hàng.",
        "summary": "Quan hệ ngang hàng là nơi bạn rèn cách chia sẻ và phối hợp với người cùng vị thế.",
        "dims": (DIM_RELATIONAL_STYLE, DIM_ENVIRONMENT),
    },
}

PALACE_NAMES: tuple[str, ...] = tuple(_PALACE_CONTENT)


def _palace_rule(palace: str) -> ProductRule:
    content = _PALACE_CONTENT[palace]
    return ProductRule(
        rule_id=f"PR_PALACE_{_PALACE_CODE[palace]}_v1",
        rule_version="1.0",
        scope=SCOPE_PALACE_DOMAIN,
        input_fact_types=(_FAM_PALACE,),
        input_conditions={"palace": palace, "layer": canon.LAYER_NATAL},
        trang_thai_vi=f"Cung {palace} — {content['domain']}.",
        luan_giai_vi=content["luan_giai"],
        positive_expression_vi=content["positive"],
        risk_expression_vi=content["risk"],
        user_summary_vi=content["summary"],
        dimensions=content["dims"],
        topic_ids=PALACE_TOPICS[palace],
        conditions_vi=(content["star_frame"],),
    )


PALACE_RULES: tuple[ProductRule, ...] = tuple(_palace_rule(p) for p in PALACE_NAMES)


# --- 24/25/26. THE THREE MODIFIERS ---------------------------------------------------------------------------
#
# Tuần/Triệt, brightness and vô chính diệu are **modifiers**: they change how an approved tendency
# expresses, and they assert no tendency of their own. That is why they carry no ``topic_ids`` and why
# :data:`MODIFIER_SCOPES` exists — a modifier published on its own would be a sentence about the
# chart's machinery, and §24 in particular is emphatic that Triệt is not a verdict.

_TUAN_TRIET_CONTENT: dict[str, dict] = {
    "Tuần": {
        "luan_giai": ("Yếu tố này đặt lên cung một quãng ngăn: việc thuộc cung này thường không biểu hiện "
                      "thẳng và sớm như cấu trúc gợi ý, mà cần thêm thời gian hoặc thêm một bước "
                      "trung gian. Đây là điều chỉnh về cách và nhịp biểu hiện, không phải một phán "
                      "định về kết quả."),
        "positive": ("Quãng chờ cho thêm thời gian chuẩn bị, nên việc chín thì thường chắc hơn.",
                     "Giảm bớt phần bốc đồng ở những cung vốn biểu hiện mạnh."),
        "risk": ("Kết quả đến chậm hơn dự tính, cần kiên nhẫn và cần kế hoạch dự phòng.",
                 "Dễ hiểu nhầm là mình làm sai trong khi thực ra chỉ là chưa tới nhịp."),
        "summary": "Việc của cung này thường biểu hiện gián tiếp và cần thêm thời gian.",
        "dims": (DIM_EXPRESSION_MODE, DIM_LIFE_PHASE_TONE),
    },
    "Triệt": {
        "luan_giai": ("Yếu tố này đặt lên cung một chỗ gián đoạn: việc thuộc cung này thường phải qua "
                      "điều chỉnh, làm lại hoặc đổi cách trước khi đi tiếp. Đây là điều chỉnh về "
                      "cách biểu hiện, không phải dấu hiệu của thất bại và không gắn với một mốc "
                      "tuổi cố định nào."),
        "positive": ("Buộc phải xem lại nên cách làm sau thường sát thực tế hơn cách làm đầu.",
                     "Chỗ gián đoạn cũng là chỗ cắt được phần không còn hợp."),
        "risk": ("Đường đi không thẳng, cần chấp nhận vài lần chỉnh hướng.",
                 "Dồn lực theo một cách duy nhất ở cung này thường tốn hơn là linh hoạt."),
        "summary": "Việc của cung này thường phải qua điều chỉnh hoặc đổi cách trước khi đi tiếp.",
        "dims": (DIM_CHANGE, DIM_EXPRESSION_MODE),
    },
}


def _tuan_triet_rule(name: str) -> ProductRule:
    content = _TUAN_TRIET_CONTENT[name]
    code = "TUAN" if name == "Tuần" else "TRIET"
    return ProductRule(
        rule_id=f"PR_{code}_v1",
        rule_version="1.0",
        scope=SCOPE_TUAN_TRIET,
        input_fact_types=(_FAM_PALACE, _FAM_VOID),
        input_conditions={"marker": name, "layer": canon.LAYER_NATAL},
        trang_thai_vi=f"{name} án ngữ cung đang xét.",
        luan_giai_vi=content["luan_giai"],
        positive_expression_vi=content["positive"],
        risk_expression_vi=content["risk"],
        user_summary_vi=content["summary"],
        dimensions=content["dims"],
        topic_ids=(),
        conditions_vi=("Là yếu tố điều chỉnh cách biểu hiện, đọc kèm nội dung của cung.",),
        note="Modifier only. Never 'Triệt = thất bại', never a fixed age (§24).",
    )


TUAN_TRIET_RULES: tuple[ProductRule, ...] = tuple(
    _tuan_triet_rule(name) for name in ("Tuần", "Triệt"))


#: Brightness band → the three-way policy of §25. Bands are the engine's own labels.
BRIGHTNESS_BANDS: dict[str, tuple[str, ...]] = {
    "STRONG": ("Miếu", "Vượng", "Đắc"),
    "NEUTRAL": ("Bình",),
    "WEAK": ("Hãm",),
}

_BRIGHTNESS_CONTENT: dict[str, dict] = {
    "STRONG": {
        "luan_giai": ("Ở mức sáng này, thiên hướng của sao biểu hiện tương đối thẳng và mạch lạc: "
                      "cái sao đó vốn giỏi thì dễ dùng được, và người ngoài cũng dễ nhận ra. Mức "
                      "sáng nói về cách biểu hiện, không nói người tốt hay xấu."),
        "positive": ("Thế mạnh của sao dễ phát huy và dễ được ghi nhận.",
                     "Ít phải bù trừ nên chi phí công sức thấp hơn."),
        "risk": ("Biểu hiện mạnh nên mặt trái của chính sao đó cũng rõ hơn.",),
        "summary": "Thiên hướng của sao biểu hiện thẳng và rõ.",
    },
    "NEUTRAL": {
        "luan_giai": ("Ở mức sáng này, thiên hướng của sao biểu hiện vừa phải và pha trộn: có lúc "
                      "rõ, có lúc mờ, tùy bối cảnh và tùy các yếu tố đi kèm."),
        "positive": ("Ít cực đoan, dễ điều chỉnh theo hoàn cảnh.",),
        "risk": ("Vì không nổi bật nên thế mạnh cần được chủ ý dùng mới thấy rõ.",),
        "summary": "Thiên hướng của sao biểu hiện vừa phải, tùy bối cảnh.",
    },
    "WEAK": {
        "luan_giai": ("Ở mức sáng này, thiên hướng của sao biểu hiện với nhiều ma sát hơn: vẫn là "
                      "thiên hướng ấy, nhưng để dùng được thì cần thêm điều kiện, thêm điều chỉnh "
                      "hoặc thêm công sức. Đây không phải là dấu hiệu của thất bại."),
        "positive": ("Vì phải xoay xở nên cách dùng thường sâu và bền hơn khi đã thạo.",
                     "Chỗ vướng chỉ ra đúng phần cần rèn."),
        "risk": ("Chi phí công sức cao hơn, cần chọn chỗ dùng thay vì dùng ở mọi chỗ.",
                 "Biểu hiện dễ lệch sang mặt trái nếu không có gì điều hòa."),
        "summary": "Thiên hướng của sao biểu hiện với nhiều ma sát và cần thêm điều chỉnh.",
    },
}


def _brightness_rule(band: str) -> ProductRule:
    content = _BRIGHTNESS_CONTENT[band]
    return ProductRule(
        rule_id=f"PR_BRIGHTNESS_{band}_v1",
        rule_version="1.0",
        scope=SCOPE_BRIGHTNESS,
        input_fact_types=(_FAM_STAR, _FAM_PALACE),
        input_conditions={"band": band, "labels": list(BRIGHTNESS_BANDS[band])},
        trang_thai_vi="Mức sáng: " + "/".join(BRIGHTNESS_BANDS[band]) + ".",
        luan_giai_vi=content["luan_giai"],
        positive_expression_vi=content["positive"],
        risk_expression_vi=content["risk"],
        user_summary_vi=content["summary"],
        dimensions=(DIM_EXPRESSION_MODE, DIM_EFFORT_COST),
        topic_ids=(),
        conditions_vi=("Điều chỉnh cách biểu hiện của sao, không phải điểm số và không phải đánh giá con người.",),
        note="No numeric scoring (§25). Miếu is not 'a good person'; Hãm is not 'failure'.",
    )


BRIGHTNESS_RULES: tuple[ProductRule, ...] = tuple(
    _brightness_rule(band) for band in ("STRONG", "NEUTRAL", "WEAK"))


VO_CHINH_DIEU_RULE = ProductRule(
    rule_id="PR_VO_CHINH_DIEU_v1",
    rule_version="1.0",
    scope=SCOPE_VO_CHINH_DIEU,
    input_fact_types=(_FAM_PALACE, _FAM_STAR),
    input_conditions={"voChinhDieu": True, "layer": canon.LAYER_NATAL},
    trang_thai_vi="Cung vô chính diệu.",
    luan_giai_vi=("Cung không có chính tinh nên nội dung của nó được đọc nhiều hơn từ cấu trúc "
                  "xung quanh: cung xung chiếu, tam hợp và các sao mượn. Lĩnh vực này vì thế biểu "
                  "hiện phụ thuộc bối cảnh rõ hơn các cung khác — nó nhận màu từ nơi khác thay vì "
                  "tự có một màu cố định. Đây không phải là một khiếm khuyết."),
    positive_expression_vi=("Linh hoạt, dễ nhận ảnh hưởng tốt từ cấu trúc xung quanh.",
                            "Ít bị đóng khung nên có nhiều cách thể hiện khác nhau."),
    risk_expression_vi=("Thiếu một trục cố định nên biểu hiện dễ thay đổi theo hoàn cảnh.",
                        "Cần đọc kỹ cung xung chiếu và sao mượn thì mới thấy rõ nội dung."),
    user_summary_vi="Lĩnh vực này lấy màu từ cấu trúc xung quanh nhiều hơn là tự có màu riêng.",
    dimensions=(DIM_ENVIRONMENT, DIM_EXPRESSION_MODE, DIM_ADAPTATION),
    topic_ids=(),
    conditions_vi=("Đọc cùng cung xung chiếu, tam hợp và sao mượn; không phải là dấu hiệu xấu.",),
    note="§26 — VCD is never called inherently bad.",
)

VO_CHINH_DIEU_RULES: tuple[ProductRule, ...] = (VO_CHINH_DIEU_RULE,)

# --- The registry ------------------------------------------------------------------------------------------

_ALL_RULE_GROUPS: tuple[tuple[ProductRule, ...], ...] = (
    YIN_YANG_RULES, MENH_CUC_RULES, TRANG_SINH_RULES, TU_HOA_RULES, STAR_AT_MENH_RULES,
    THAN_CU_RULES, PALACE_RULES, TUAN_TRIET_RULES, BRIGHTNESS_RULES, VO_CHINH_DIEU_RULES,
)

RULES: dict[str, ProductRule] = {}
for _group in _ALL_RULE_GROUPS:
    for _rule in _group:
        if _rule.rule_id in RULES:
            raise ValueError(f"rule id trùng: {_rule.rule_id}")
        RULES[_rule.rule_id] = _rule
del _group, _rule


def publishable(rule_id: str) -> tuple[bool, str]:
    """May this rule be asserted to a reader? ``(ok, reason)``.

    The gate is deliberately *shorter* than :func:`fate_reader.interpretation.publishable`, and the
    difference is the whole product decision this module records: there is no provenance check,
    because a product interpretation does not rest on an edition. What remains is the part that
    still has to be true — the rule exists in this registry, and a human has marked it ``ACTIVE``.

    It is a function rather than an attribute read so that the gate has exactly one implementation,
    and so :mod:`fate_reader.claims` can ask this registry the same question it asks the other one.
    """
    rule = RULES.get(rule_id)
    if rule is None:
        return False, f"{rule_id} is in no product interpretation registry"
    if rule.status not in PUBLISHABLE_STATUSES:
        return False, f"{rule_id} has status {rule.status}"
    if rule.authority != AUTHORITY_PRODUCT_INTERPRETATION:
        return False, f"{rule_id} carries authority {rule.authority}, not a product interpretation"
    return True, ""


def active_rules() -> dict[str, ProductRule]:
    return {rid: rule for rid, rule in RULES.items() if publishable(rid)[0]}


# --- Firing ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Firing:
    """One rule that matched one chart, with the canonical facts that satisfied it.

    ``topic_ids`` is on the firing rather than read off the rule because two families derive their
    topics from *where they landed on this chart* rather than from the rule: a Tràng Sinh stage and a
    Tứ Hóa transformation mean something about the palace they fell in, and the same rule therefore
    feeds different topics on different charts. A rule whose topics were fixed would have to be
    duplicated twelve times to say the same thing.
    """

    rule_id: str
    scope: str
    #: What the rule matched, in the reader's vocabulary — a star, a palace, a stage, a state.
    subject_vi: str
    #: The natal palace this firing is scoped to, when it has one. ``""`` for chart-wide families.
    palace: str
    fact_ids: tuple[str, ...]
    topic_ids: tuple[str, ...]
    #: Filled in for a modifier, naming the firing it modifies, so a modifier is never orphaned.
    modifies: str = ""

    @property
    def rule(self) -> ProductRule:
        return RULES[self.rule_id]

    @property
    def state_vi(self) -> str:
        """The TRẠNG THÁI line for *this* firing, which is not always the rule's own.

        A rule's ``trang_thai_vi`` is written without a chart in front of it, so for the families
        that can only land in one place ("Cục sinh Mệnh", "Cung Quan Lộc — …") it is already exact.
        For everything else it is necessarily generic — ``PR_TRIET_v1`` says "Triệt án ngữ cung đang
        xét" and ``PR_BRIGHTNESS_STRONG_v1`` says "Mức sáng: Miếu/Vượng/Đắc" — and printing that to a
        reader tells them a modifier applies while withholding *what it applies to*, which is the
        only part they needed.

        ``SCOPE_STAR_AT_MENH`` is the one scope whose state line names a **palace**, and the rule id
        is the reason it has to be computed rather than asserted. :func:`product_interpretation.
        evaluate` only ever fires those rules at Mệnh, but they are the atomic meaning of the star,
        so :func:`fate_reader.synthesis_roles.domain_core_firings` legitimately rebuilds the same
        approved rule as the resident ``DOMAIN_CORE`` of *any* palace — Layer 3 projecting a premise,
        not inventing one. A state line hard-coded to "thủ Mệnh" then contradicted the chart it was
        describing: measured on one chart, **13 of 13** rebuilt cores announced "… thủ Mệnh" while
        sitting at Huynh Đệ, Phu Thê, Tài Bạch, Quan Lộc and the rest.

        Nothing rendered it yet, which is exactly why it is worth fixing here rather than in the
        consumer that would eventually have shipped it: the false sentence was already built and was
        one caller away from a reader. Reading ``self.palace`` cannot change what a claim says —
        every firing that reaches :mod:`fate_reader.claims` comes from ``evaluate``, where this
        scope is Mệnh by construction — so the claim text, ``semanticSnapshotId`` and
        ``provenanceHash`` are untouched.
        """
        if self.scope in (SCOPE_PALACE_DOMAIN, SCOPE_MENH_CUC, SCOPE_YIN_YANG):
            return self.rule.trang_thai_vi
        if self.scope == SCOPE_STAR_AT_MENH:
            if self.palace and self.palace != "Mệnh":
                return f"{self.subject_vi} tại cung {self.palace}."
            return f"{self.subject_vi} thủ Mệnh."
        if self.scope == SCOPE_BRIGHTNESS:
            return f"{self.subject_vi} — mức sáng."
        return f"{self.subject_vi}."

    def to_dict(self) -> dict:
        return {"ruleId": self.rule_id, "scope": self.scope, "subjectVi": self.subject_vi,
                "stateVi": self.state_vi, "palace": self.palace, "factIds": list(self.fact_ids),
                "topicIds": list(self.topic_ids), "modifies": self.modifies}


def _palace_by_name(chart: dict) -> dict[str, dict]:
    return {str(p.get("name") or ""): p for p in (chart.get("palaces") or [])}


def _palace_fact_index(chart: dict) -> dict[str, str]:
    """``{palace name: fact id}``, built once.

    :func:`_palace_fact_id` and :func:`_star_fact_id` each rebuild the whole canonical fact list to
    answer one lookup, and :func:`evaluate` asks thousands of times per reading — 7,471 rebuilds of
    ``palace_mapping_facts`` and 2,687 of ``star_position_facts`` in one V2 build, which profiled as
    ~9 of its ~10 seconds. Indexing once per call is the same answer, computed once. Kept as helpers
    beside the originals rather than replacing them, because the single-lookup form is still the
    right shape for the handful of callers outside this loop.
    """
    return {str(f.detail.get("palace") or ""): f.fact_id
            for f in canon.palace_mapping_facts(chart)
            if f.layer == canon.LAYER_NATAL}


def _star_fact_index(chart: dict) -> dict[tuple[str, int], str]:
    """``{(star code, branch): fact id}``, built once. See :func:`_palace_fact_index`."""
    out: dict[tuple[str, int], str] = {}
    for fact in canon.star_position_facts(chart):
        head, _, _ = fact.fact_id.partition("=")
        family, _, code = head.partition(":")
        if family != _FAM_STAR:
            continue
        key = (code, int(fact.detail.get("branch", -1)))
        out.setdefault(key, fact.fact_id)
    return out


def _palace_fact_id(chart: dict, palace_name: str) -> str:
    for fact in canon.palace_mapping_facts(chart):
        if (fact.layer == canon.LAYER_NATAL
                and fact.detail.get("palace") == palace_name):
            return fact.fact_id
    return ""


def _star_fact_id(chart: dict, star_vi: str, branch: int) -> str:
    code = canon.ALL_STAR_CODES.get(star_vi, "")
    wanted = f"{_FAM_STAR}:{code}="
    for fact in canon.star_position_facts(chart):
        if fact.fact_id.startswith(wanted) and int(fact.detail.get("branch", -1)) == branch:
            return fact.fact_id
    return ""


def _all_palace_fact_ids(chart: dict) -> tuple[str, ...]:
    return tuple(f.fact_id for f in canon.palace_mapping_facts(chart)
                 if f.layer == canon.LAYER_NATAL)


def _nonempty(*ids: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(i for i in ids if i))


def evaluate(chart: dict) -> list[Firing]:
    """Every publishable product rule this chart satisfies.

    Reads state the engine already published and nothing else. The families are evaluated in a fixed
    order and the result is sorted, so two runs over one chart produce byte-identical firings — which
    is what makes the rule set testable at all.
    """
    out: list[Firing] = []
    palaces = _palace_by_name(chart)
    menh = palaces.get("Mệnh")

    # Index the canonical facts once and shadow the two single-lookup helpers for the rest of this
    # function. Same answers, same fact ids, same ordering — see :func:`_palace_fact_index` for why.
    _palace_index = _palace_fact_index(chart)
    _star_index = _star_fact_index(chart)

    def _palace_fact_id(_chart: dict, palace_name: str) -> str:  # noqa: F811 — deliberate shadow
        return _palace_index.get(palace_name, "")

    def _star_fact_id(_chart: dict, star_vi: str, branch: int) -> str:  # noqa: F811 — deliberate
        return _star_index.get((canon.ALL_STAR_CODES.get(star_vi, ""), int(branch)), "")

    # A — Âm Dương. Chart-wide, so it cites the Mệnh mapping as its anchor fact.
    profile = foundation.yin_yang_profile(chart)
    if profile is not None:
        rid = f"PR_YIN_YANG_{profile.profile_code.value}_v1"
        if publishable(rid)[0]:
            out.append(Firing(
                rule_id=rid, scope=SCOPE_YIN_YANG,
                subject_vi=_YIN_YANG_LABEL_VI[profile.profile_code],
                palace="", fact_ids=_nonempty(_palace_fact_id(chart, "Mệnh")),
                topic_ids=RULES[rid].topic_ids))

    # B — Mệnh/Cục.
    relation = foundation.menh_cuc_relation(chart)
    if relation is not None:
        rid = f"PR_MENH_CUC_{relation.relation}_v1"
        if publishable(rid)[0]:
            out.append(Firing(
                rule_id=rid, scope=SCOPE_MENH_CUC, subject_vi=relation.label_vi,
                palace="Mệnh", fact_ids=_nonempty(_palace_fact_id(chart, "Mệnh")),
                topic_ids=RULES[rid].topic_ids))

    # C — Tràng Sinh, one firing per natal palace, scoped to that palace (§8C).
    stage_by_branch = {f.branch: f.stage for f in foundation.trang_sinh_facts(chart)}
    for name, palace in palaces.items():
        stage = stage_by_branch.get(int(palace.get("branch", -1)))
        if stage is None:
            continue
        rid = f"PR_TRANG_SINH_{stage.value}_v1"
        if not publishable(rid)[0]:
            continue
        out.append(Firing(
            rule_id=rid, scope=SCOPE_TRANG_SINH,
            subject_vi=f"{foundation.TUVI_STAGE_VI[stage]} tại {name}",
            palace=name, fact_ids=_nonempty(_palace_fact_id(chart, name)),
            topic_ids=PALACE_TOPICS.get(name, ())))

    # D — natal Tứ Hóa, scoped to the palace each transformation lands on.
    for entry in chart.get("tuHoa") or []:
        label = str(entry.get("label") or "")
        rid = f"PR_TU_HOA_{_TU_HOA_CODE.get(label, '')}_v1"
        if not publishable(rid)[0]:
            continue
        palace_name = str(entry.get("palace") or "")
        star = str(entry.get("star") or "")
        branch = int(entry.get("branch", -1))
        out.append(Firing(
            rule_id=rid, scope=SCOPE_TU_HOA,
            subject_vi=f"{label} ({star}) tại {palace_name}" if palace_name else label,
            palace=palace_name,
            fact_ids=_nonempty(_star_fact_id(chart, star, branch),
                               _palace_fact_id(chart, palace_name)),
            topic_ids=PALACE_TOPICS.get(palace_name, ())))

    # 9 — chính tinh at Mệnh.
    if menh is not None:
        branch = int(menh.get("branch", -1))
        for star in menh.get("stars") or []:
            if star.get("kind") != "chính":
                continue
            star_vi = str(star.get("name") or "")
            code = canon.ALL_STAR_CODES.get(star_vi, "") or star_vi
            rid = f"PR_STAR_AT_MENH_{code}_v1"
            if not publishable(rid)[0]:
                continue
            star_fact = _star_fact_id(chart, star_vi, branch)
            if not star_fact:
                continue
            out.append(Firing(
                rule_id=rid, scope=SCOPE_STAR_AT_MENH, subject_vi=star_vi, palace="Mệnh",
                fact_ids=_nonempty(star_fact, _palace_fact_id(chart, "Mệnh")),
                topic_ids=RULES[rid].topic_ids))

            # 25 — brightness modifies how that star's tendency expresses. Fires only alongside a
            # star rule, never on its own, so it can never become a sentence about the machinery.
            band = brightness_band(str(star.get("bright") or ""))
            if band:
                brid = f"PR_BRIGHTNESS_{band}_v1"
                if publishable(brid)[0]:
                    out.append(Firing(
                        rule_id=brid, scope=SCOPE_BRIGHTNESS,
                        subject_vi=f"{star_vi} ({star.get('bright')})", palace="Mệnh",
                        fact_ids=_nonempty(star_fact, _palace_fact_id(chart, "Mệnh")),
                        topic_ids=(), modifies=rid))

    # 25b — the same brightness, at every *other* palace a chính tinh sits in.
    #
    # This is a reasoning gap being closed, not doctrine being added. The FACT (`star.bright`) is on
    # every palace of the chart, and the Knowledge (:data:`BRIGHTNESS_BANDS` and the three
    # ``PR_BRIGHTNESS_*`` rules) is written about *"thiên hướng của sao"* — the star's own tendency —
    # with no reference to Mệnh anywhere in it. Firing it only at Mệnh meant Thái Dương Hãm at Quan
    # Lộc was read with exactly the wording of Thái Dương Miếu, because the state the engine had
    # already computed never reached the sentence.
    #
    # Three properties keep it a modifier rather than a second core:
    #
    # * **No new rule family.** The same three band rules, the same ``SCOPE_BRIGHTNESS``, the same
    #   ``EXPRESSION_MODIFIER`` role. 14 × 12 rules is what this deliberately is not.
    # * **It modifies the palace's own rule**, exactly as vô chính diệu (§26) and Tuần/Triệt (§24)
    #   already do. At Mệnh it keeps modifying ``PR_STAR_AT_MENH_*``, because there the star itself
    #   has a rule to modify and attaching to the palace instead would silently re-anchor a firing
    #   that has read correctly all along.
    # * **A modifier carries no topic**, so it is admitted only through the firing it modifies
    #   (:func:`_admitted_modifiers`), and can never become a paragraph of its own.
    for name, palace in palaces.items():
        if name == "Mệnh":
            continue
        prid = f"PR_PALACE_{_PALACE_CODE.get(name, '')}_v1"
        if not publishable(prid)[0]:
            continue
        branch = int(palace.get("branch", -1))
        for star in palace.get("stars") or []:
            if star.get("kind") != "chính":
                continue
            band = brightness_band(str(star.get("bright") or ""))
            if not band:
                continue
            brid = f"PR_BRIGHTNESS_{band}_v1"
            if not publishable(brid)[0]:
                continue
            star_vi = str(star.get("name") or "")
            star_fact = _star_fact_id(chart, star_vi, branch)
            if not star_fact:
                continue
            out.append(Firing(
                rule_id=brid, scope=SCOPE_BRIGHTNESS,
                subject_vi=f"{star_vi} ({star.get('bright')})", palace=name,
                fact_ids=_nonempty(star_fact, _palace_fact_id(chart, name)),
                topic_ids=(), modifies=prid))

    # 10 — Thân cư.
    for name, palace in palaces.items():
        if not palace.get("isThan"):
            continue
        rid = f"PR_THAN_CU_{_PALACE_CODE.get(name, '')}_v1"
        if not publishable(rid)[0]:
            continue
        out.append(Firing(
            rule_id=rid, scope=SCOPE_THAN_CU, subject_vi=f"Thân cư {name}", palace=name,
            fact_ids=_nonempty(_palace_fact_id(chart, name), _palace_fact_id(chart, "Mệnh")),
            topic_ids=RULES[rid].topic_ids))

    # 12 — every palace's functional meaning.
    for name in palaces:
        rid = f"PR_PALACE_{_PALACE_CODE.get(name, '')}_v1"
        if not publishable(rid)[0]:
            continue
        out.append(Firing(
            rule_id=rid, scope=SCOPE_PALACE_DOMAIN, subject_vi=f"Cung {name}", palace=name,
            fact_ids=_nonempty(_palace_fact_id(chart, name)),
            topic_ids=PALACE_TOPICS.get(name, ())))

    # 26 — vô chính diệu, per palace.
    for name, palace in palaces.items():
        if not palace.get("voChinhDieu"):
            continue
        if not publishable(VO_CHINH_DIEU_RULE.rule_id)[0]:
            continue
        out.append(Firing(
            rule_id=VO_CHINH_DIEU_RULE.rule_id, scope=SCOPE_VO_CHINH_DIEU,
            subject_vi=f"{name} vô chính diệu", palace=name,
            fact_ids=_nonempty(_palace_fact_id(chart, name)), topic_ids=(),
            modifies=f"PR_PALACE_{_PALACE_CODE.get(name, '')}_v1"))

    # 24 — Tuần / Triệt, per palace they sit on.
    branch_palace = {int(p.get("branch", -1)): n for n, p in palaces.items()}
    for fact in canon.void_facts(chart):
        marker = str(fact.detail.get("void") or "")
        rid = "PR_TUAN_v1" if marker == "Tuần" else "PR_TRIET_v1" if marker == "Triệt" else ""
        if not rid or not publishable(rid)[0]:
            continue
        name = branch_palace.get(int(fact.detail.get("branch", -1)), "")
        if not name:
            continue
        out.append(Firing(
            rule_id=rid, scope=SCOPE_TUAN_TRIET, subject_vi=f"{marker} tại {name}", palace=name,
            fact_ids=_nonempty(fact.fact_id, _palace_fact_id(chart, name)), topic_ids=(),
            modifies=f"PR_PALACE_{_PALACE_CODE.get(name, '')}_v1"))

    return sorted(out, key=lambda f: (f.scope, f.rule_id, f.palace, f.subject_vi))


def brightness_band(label: str) -> str:
    """Which of the three §25 bands a brightness label falls in. ``""`` when unlabelled."""
    for band, labels in BRIGHTNESS_BANDS.items():
        if label in labels:
            return band
    return ""


def firings_for_topic(chart: dict, topic_id: str) -> list[Firing]:
    """The firings one reader topic may carry, modifiers included.

    A modifier declares no topic of its own, so it is admitted **through the firing it modifies** —
    which is the only way it can appear without becoming a free-standing sentence about the chart's
    machinery. A modifier whose target did not fire for this topic is dropped.
    """
    firings = evaluate(chart)
    primary = [f for f in firings if topic_id in f.topic_ids and not f.rule.is_modifier]
    keys = {(f.rule_id, f.palace) for f in primary}
    modifiers = [f for f in firings
                 if f.rule.is_modifier and f.modifies and (f.modifies, f.palace) in keys]
    return primary + modifiers


def firings_for_palace(chart: dict, palace: str) -> list[Firing]:
    """Everything approved about one palace. Used by the foundation and period readings."""
    return [f for f in evaluate(chart) if f.palace == palace]


# --- Reporting ------------------------------------------------------------------------------------------------


def summary() -> dict:
    by_scope: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for rule in RULES.values():
        by_scope[rule.scope] = by_scope.get(rule.scope, 0) + 1
        by_status[rule.status] = by_status.get(rule.status, 0) + 1
    return {
        "policyRef": POLICY_REF,
        "policyId": POLICY_ID,
        "policyVersion": POLICY_VERSION,
        "ruleCount": len(RULES),
        "publishableRuleCount": len(active_rules()),
        "byScope": dict(sorted(by_scope.items())),
        "byStatus": dict(sorted(by_status.items())),
        "modifierScopes": sorted(MODIFIER_SCOPES),
        "dimensions": list(DIMENSIONS),
        "topicIds": list(TOPIC_IDS),
    }


def inventory() -> list[dict]:
    """Every rule, as data. What a reviewer reads instead of the source of this module."""
    return [RULES[rid].to_dict() for rid in sorted(RULES)]


def register_report() -> dict:
    """Whether the shipped text keeps to the register this policy prescribes.

    Absolutes and forbidden subjects are already impossible (:meth:`ProductRule.__post_init__`
    raises), so what this adds is the *positive* half: how many rules actually hedge. A registry
    that passed the prohibition and hedged in none of its rules would be writing verdicts in
    permitted words, and the prohibition alone cannot see that.
    """
    hedged = 0
    unhedged: list[str] = []
    for rule in RULES.values():
        text = " ".join(rule.all_text()).lower()
        if any(h in text for h in PREFERRED_HEDGES):
            hedged += 1
        else:
            unhedged.append(rule.rule_id)
    return {
        "ruleCount": len(RULES),
        "hedgedRuleCount": hedged,
        "unhedgedRuleIds": sorted(unhedged),
        "forbiddenAbsolutes": list(FORBIDDEN_ABSOLUTES),
        "forbiddenSubjects": list(FORBIDDEN_SUBJECTS),
    }


def selftest() -> list[str]:
    """Invariants that must hold for the registry itself. Returns the failures, empty when clean."""
    problems: list[str] = []
    for rid, rule in RULES.items():
        if rule.rule_id != rid:
            problems.append(f"{rid}: rule_id không khớp khóa registry")
        if rule.policy_ref != POLICY_REF:
            problems.append(f"{rid}: policy_ref {rule.policy_ref} không thuộc {POLICY_REF}")
        for topic in rule.topic_ids:
            if topic not in TOPIC_IDS:
                problems.append(f"{rid}: topic {topic} không có trong composition registry")
        if rule.is_modifier and rule.topic_ids:
            problems.append(f"{rid}: rule điều chỉnh không được tự khai chủ đề")
        if not rule.is_modifier and rule.status == STATUS_ACTIVE and not rule.topic_ids:
            if rule.scope not in PALACE_SCOPED_SCOPES:
                problems.append(f"{rid}: rule nội dung nhưng không thuộc chủ đề nào")
    for palace in PALACE_NAMES:
        if palace not in PALACE_TOPICS:
            problems.append(f"cung {palace} không có ánh xạ chủ đề")
    return problems


#: Raised at import time rather than discovered by a test, because a registry that violates its own
#: invariants must not be importable — every consumer of this module treats it as trustworthy.
_PROBLEMS = selftest()
if _PROBLEMS:  # pragma: no cover - a broken edit to this module
    raise ValueError("product interpretation registry không hợp lệ: " + "; ".join(_PROBLEMS))
del _PROBLEMS




