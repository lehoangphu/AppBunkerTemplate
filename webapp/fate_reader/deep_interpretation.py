"""Deep interpretation — mechanism, interaction, tension, conditions and development.

Why this module exists
======================

A reading that is *correct* is not automatically a reading that is *interesting*. Before this
module, an axis said:

    FACTS → one thesis → strengths → challenges.

Every sentence in that was approved and every one of them was true, and a reader still finished it
knowing only a list of traits. What was missing is not more text — it is the four things a skilled
reader actually supplies:

1. **cơ chế** — *why* does this tendency arise;
2. **tương tác** — how do several factors change each other's expression;
3. **mâu thuẫn / điều kiện** — which two valid tendencies pull apart, and when each side shows;
4. **sự phát triển** — how the same structure can mature.

This module derives all four from the firings that were already approved. It is a **synthesis
layer, not a second interpretation layer**: it never introduces a meaning, only a *relationship*
between two meanings the chart already declared.

The rule that keeps it honest
=============================

Everything here is one of exactly three things:

* **approved text**, quoted verbatim from a :class:`~fate_reader.product_interpretation.ProductRule`
  (its ``user_summary_vi``, ``positive_expression_vi`` or ``risk_expression_vi``);
* **a declared template** from :data:`DEEP_TEMPLATES`, published through
  :func:`fate_reader.reading_v2.structural_patterns` so the drift checks can assert the complement;
* **per-pair copy from** :data:`TENSION_DETAIL`, which is a closed table keyed by an opposed
  dimension pair — the same shape, and the same authority, as
  :data:`fate_reader.product_synthesis.OPPOSED_DIMENSIONS` beside it.

Nothing is generated per chart. A relationship is emitted **only when the chart declared both of
its sides**, which is what stops the schema in §3 of the brief being filled with invention: a chart
that declared one half of a tension is given no tension, and a firing with no risk half is given no
development path. That is why every record below carries ``supporting_rule_ids`` and
``supporting_claim_ids`` — a mechanism nobody can trace back to an approved firing is a mechanism
this module is not allowed to have produced.

What it does not do
===================

It does not touch canonical calculation, star placement, brightness, Tứ Hóa, Tuần/Triệt,
Mệnh/Thân/Cục, Tràng Sinh, ``PatternMatch``, ``PeriodRef``, the Bát Tự canon or the interpretation
rule registry. It reads their output and says how the pieces relate. The semantic snapshot is
therefore unchanged by construction — this module is downstream of everything the snapshot covers.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import domain_projection as dp
from . import product_interpretation as pi
from . import product_synthesis as ps
from . import synthesis_roles as sr

AUTHORITY = "FR_DEEP_INTERPRETATION_v1"

#: Bumped when the *shape* of a deep record changes. Not a semantic identity — see the module
#: docstring; ``semanticSnapshotId`` still says what the chart means.
DEEP_VERSION = "FR_DEEP_INTERPRETATION_v1.0"


# --- §5: the closed vocabulary of relationships ------------------------------------------------------
#
# The brief lists six shapes an interaction can take, and this is that list. It is closed on purpose:
# "do not let the LLM invent them freely" is only enforceable if the set of things that *can* be said
# about two factors is finite and each member has one derivation.

#: A and B declared the same dimension — the axis says one thing twice, from two directions.
REL_REINFORCES = "REINFORCES"
#: A and B sit on the two halves of an opposed pair — each caps how far the other runs.
REL_LIMITS = "LIMITS"
#: Two factors that both *define* this domain, agreeing on nothing and opposing nothing — they
#: simply run side by side, each shaping a different part of it.
#:
#: The one relation added after the core-binding fix, and added because the fix made its absence
#: measurable rather than because the vocabulary looked short. Once a section's resident chính tinh
#: is bound into the reasoning set, a domain routinely turns out to be defined by **two** cores — a
#: chính tinh pair such as Thiên Tướng + Thất Sát, or a domain core beside a structural one such as
#: Thân cư Phu Thê + Phá Quân. Measured over the six canary charts, 89 of 206 core×core pairs shared
#: no dimension (so ``REINFORCES`` cannot fire) and sat on no declared opposed pair (so ``LIMITS``
#: cannot), and the deep layer said nothing at all about them standing together — including the
#: domain-core-beside-structural-core case that :data:`fate_reader.synthesis_roles.
#: LEAD_REASON_COMPOSED_CORES` already names one layer up.
#:
#: It asserts **co-presence and nothing else**: both meanings were declared by the chart, neither is
#: claimed to act on the other, and no per-pair doctrinal rule is needed or implied. That is exactly
#: the register :data:`fate_reader.causal_guard.COMPOSITIONAL_RELATIONS` already licensed by name —
#: the contract knew about ``PARALLEL_EFFECT`` before the engine could emit one.
REL_PARALLEL_EFFECT = "PARALLEL_EFFECT"
#: A is a modifier landing where B fires — it changes *how* B comes out, not *whether* it is there.
REL_CHANGES_EXPRESSION = "CHANGES_EXPRESSION"
#: A is a chart-wide modifier — it puts a condition on the whole reading rather than on one factor.
REL_CONDITIONS = "CONDITIONS"
#: Both halves of an opposed pair are present *and* the pair has approved tension copy.
REL_TENSION = "TENSION"
#: A reaches this axis from a palace the axis does not own — it pulls the conclusion sideways.
REL_REDIRECTS = "REDIRECTS"

RELATIONSHIP_TYPES: tuple[str, ...] = (
    REL_REINFORCES, REL_LIMITS, REL_PARALLEL_EFFECT, REL_CHANGES_EXPRESSION, REL_CONDITIONS,
    REL_TENSION, REL_REDIRECTS,
)

#: §41 — the scope a record was derived at, stored so a claim can be traced to the reading that
#: made it rather than to "the chart" in general.
SCOPE_AXIS = "axis"
SCOPE_PALACE = "palace"
SCOPE_PERIOD = "period"
SCOPE_OVERVIEW = "overview"

#: The addressable parts of a rendered reading. A section takes the parts that answer *its* own
#: question — see :meth:`DeepInterpretation.render` and §22's "do not repeat 1.1".
SECTION_MECHANISM = "mechanism"
SECTION_RELATIONS = "relations"
SECTION_TENSIONS = "tensions"
SECTION_CONDITIONS = "conditions"
SECTION_TWO_SIDED = "twoSided"
SECTION_DEVELOPMENT = "development"
SECTION_ANCHORS = "anchors"

SECTIONS: tuple[str, ...] = (
    SECTION_MECHANISM, SECTION_RELATIONS, SECTION_TENSIONS, SECTION_CONDITIONS,
    SECTION_TWO_SIDED, SECTION_DEVELOPMENT, SECTION_ANCHORS,
)


# --- §8/§9: what each opposed pair licenses beyond its one-line summary -------------------------------
#
# :data:`fate_reader.product_synthesis.OPPOSED_DIMENSIONS` already carries one approved sentence per
# pair — "hai xu hướng kéo ngược nhau". §8 asks for four more things about the same pair, and §24
# asks the balance section to say, for each tension, *how it shows up*, *when side A dominates*,
# *when side B dominates* and *how the two can work together*.
#
# Those are properties of the **pair**, not of the chart, so they belong in a table exactly like the
# one beside them rather than being written per reading. Keying by the dimension pair is what makes
# that safe: a pair is only ever reached when the chart declared both of its dimensions, so this copy
# cannot be attached to a chart that did not earn it.
#
# ``when_a`` / ``when_b`` are deliberately phrased as *conditions of expression* and not as advice —
# §17 is explicit that "when X happens, this structure tends to express as Y" is the shape, and
# "you should do Y" is not.


@dataclass(frozen=True)
class TensionDetail:
    """The approved copy one opposed pair licenses, beyond its summary sentence."""

    likely_expression_vi: str
    constructive_resolution_vi: str
    when_a_vi: str
    when_b_vi: str


TENSION_DETAIL: dict[tuple[str, str], TensionDetail] = {
    (pi.DIM_STABILITY, pi.DIM_CHANGE): TensionDetail(
        likely_expression_vi=(
            "bước chuyển ít khi đến từ bốc đồng, mà đến từ lúc bạn kết luận rằng cách đang làm "
            "không còn đáng giữ nữa."),
        constructive_resolution_vi=(
            "phần cần giữ và phần cần đổi được tách ra thành hai câu hỏi riêng, thay vì phải chọn "
            "một trong hai cho tất cả."),
        when_a_vi="cái đang có còn chạy được và chi phí thay đổi chưa rõ ràng.",
        when_b_vi="cách làm cũ đã hết dư địa và việc giữ nó bắt đầu tốn hơn việc bỏ.",
    ),
    (pi.DIM_SELF_DIRECTION, pi.DIM_ATTACHMENT): TensionDetail(
        likely_expression_vi=(
            "bạn muốn tự quyết nhưng không muốn quyết một mình, nên khâu khó thường là lúc thông "
            "báo quyết định chứ không phải lúc ra quyết định."),
        constructive_resolution_vi=(
            "quyền quyết và việc chia sẻ thông tin được tách ra: giữ quyền quyết, nhưng cho người "
            "liên quan thấy đường đi trước khi tới đích."),
        when_a_vi="việc thuộc phần bạn chịu trách nhiệm và hậu quả rơi vào bạn.",
        when_b_vi="quan hệ đó là thứ bạn không muốn đánh đổi để đổi lấy một kết quả ngắn hạn.",
    ),
    (pi.DIM_INITIATIVE, pi.DIM_ENERGY_MANAGEMENT): TensionDetail(
        likely_expression_vi=(
            "bạn đẩy được rất mạnh trong một quãng, rồi phải trả lại quãng đó bằng một nhịp chững "
            "mà bên ngoài dễ hiểu nhầm là mất động lực."),
        constructive_resolution_vi=(
            "nhịp làm và nhịp hồi được xếp trong cùng một kế hoạch, nên quãng chững là phần đã "
            "tính trước chứ không phải một sự cố."),
        when_a_vi="việc có mốc rõ và bạn nhìn thấy đích.",
        when_b_vi="việc kéo dài không có mốc, hoặc đã có vài quãng đẩy mạnh liên tiếp trước đó.",
    ),
    (pi.DIM_ADAPTATION, pi.DIM_FRICTION): TensionDetail(
        likely_expression_vi=(
            "bạn thích nghi đủ tốt để chịu được chỗ vướng, nên chỗ vướng đó thường tồn tại lâu hơn "
            "mức cần thiết — không phải vì không thấy, mà vì vẫn xoay được."),
        constructive_resolution_vi=(
            "khả năng thích nghi được dùng để mua thời gian xử lý gốc, thay vì dùng để sống chung "
            "với phần lẽ ra phải sửa."),
        when_a_vi="việc còn xoay được và chi phí xoay còn thấp hơn chi phí sửa.",
        when_b_vi="cùng một chỗ vướng quay lại lần thứ ba, ở những hoàn cảnh khác nhau.",
    ),
    (pi.DIM_EXPRESSION_MODE, pi.DIM_INNER_STABILITY): TensionDetail(
        likely_expression_vi=(
            "phần người khác nhìn thấy và phần bên trong không chạy cùng nhịp, nên cái hao nhất "
            "thường là quãng giữ cho hai phần đó khớp nhau."),
        constructive_resolution_vi=(
            "phần biểu hiện ra ngoài được coi là một việc có chi phí, nên nó được dành cho chỗ "
            "thật sự cần thay vì mặc định bật ở mọi nơi."),
        when_a_vi="hoàn cảnh đòi bạn phải có mặt và phải phản hồi ngay.",
        when_b_vi="bạn có đủ khoảng riêng để phần bên trong ổn lại trước khi phải ra ngoài.",
    ),
}


# --- the declared templates -------------------------------------------------------------------------
#
# Every sentence this module composes. They are declared rather than formatted inline for the same
# reason :data:`fate_reader.product_synthesis.SYNTHESIS_TEMPLATES` is: the reading-level drift checks
# assert that *every* composed sentence is either approved text or one of these, which turns "no
# invented prose" from a habit into a property. Adding a sentence here without adding its template
# fails that check.
#
# They are also written to be **distinctive**. A template like "{a} — {b}" would compile to a regex
# that matches almost anything, quietly widening what the layer is allowed to say; each one below
# therefore carries a fixed, recognisable stem.

TPL_MECHANISM_PAIR = ("Cơ chế phía sau: một phần cấu trúc nhấn vào {theme_a} ({subjects_a}), phần "
                      "khác nhấn vào {theme_b} ({subjects_b}). {noun} vì thế thường là cách dung "
                      "hòa hai yêu cầu đó, hơn là một sở thích riêng lẻ.")
TPL_MECHANISM_SINGLE = ("Cơ chế phía sau: {subjects} cùng nhấn vào {theme}, nên {noun} chủ yếu "
                        "được điều khiển bởi yêu cầu đó chứ không phải bởi hoàn cảnh từng lúc.")

TPL_REL_REINFORCES = ("Cùng chiều: {subject_a} và {subject_b} đều chỉ về {theme}, nên đây là chiều "
                      "lặp lại của lá số chứ không phải một nét lẻ.")
TPL_REL_LIMITS = ("Ghìm nhau: {subject_a} đẩy về phía {theme_a}, còn {subject_b} giữ lại ở "
                  "{theme_b}, nên mức biểu hiện thật thường nằm ở khoảng giữa.")
#: Deliberately built on the same shape as :data:`TPL_TENSION_SIDES` ("… nghiêng về …, còn …"), which
#: the causal-guard suite already carries as a compositional canary. It states two meanings standing
#: beside each other and stops there: no verb in it has either subject acting on the other, which is
#: the only thing that would turn a free composition into a claim needing a rule.
TPL_REL_PARALLEL = ("Song song: {subject_a} nghiêng về {theme_a}, còn {subject_b} nghiêng về "
                    "{theme_b} — hai phần cùng có mặt ở đây, mỗi phần định hình một mặt khác nhau.")
TPL_REL_CHANGES = "Đổi cách biểu hiện: {subject_a} làm {subject_b} ra ngoài theo kiểu khác — {meaning}"
TPL_REL_CONDITIONS = "Điều kiện chung: {subject_a} đặt thêm một điều kiện lên cả phần này — {meaning}"
TPL_REL_REDIRECTS = ("Kéo sang hướng khác: {subject_a} đưa một phần của trục này về phía {domain}, "
                     "nên kết luận ở đây không hoàn toàn đến từ {noun}.")

TPL_TENSION_SIDES = ("Hai bên đều có căn cứ: {subjects_a} nghiêng về {theme_a}, còn {subjects_b} "
                     "nghiêng về {theme_b}.")
TPL_TENSION_SHOWS = "Trong {domain}, mâu thuẫn này thường hiện ra là {likely}"
TPL_TENSION_WHEN_A = "Phần {theme_a} thường thắng thế khi {when_a}"
TPL_TENSION_WHEN_B = "Phần {theme_b} thường thắng thế khi {when_b}"
TPL_TENSION_RESOLVE = "Hai bên làm việc được với nhau khi {resolution}"

TPL_CONDITION_CONSTRUCTIVE = "Mặt biểu hiện thuận thường xuất hiện khi {condition}"
TPL_CONDITION_DIFFICULT = "Mặt dễ mất cân bằng thường xuất hiện khi {condition}"

TPL_TWO_SIDED = ("Cùng một cấu trúc, hai mặt — {subject}. Mặt biểu hiện thuận: {positive} Mặt dễ "
                 "mất cân bằng: {risk}")
TPL_DEVELOPMENT = ("Ở biểu hiện sớm, {subject} dễ nghiêng về: {early} Khi cấu trúc này được dùng "
                   "chín hơn, cùng đặc điểm đó thường chuyển thành: {mature}")
#: §31 — the same two approved halves with **no time in the sentence**. A structure's risk half and
#: its positive half are two ways it expresses, and calling the first "early" and the second "mature"
#: adds a claim about development that no rule made. This is what the reading says unless maturation
#: is actually licensed; see :func:`maturation_licensed`.
TPL_BALANCE_PATH = ("Ở mặt dễ mất cân bằng, {subject} dễ nghiêng về: {risk} Ở mặt biểu hiện thuận, "
                    "cùng đặc điểm đó thường là: {positive}")

TPL_TECHNICAL_ANCHOR = "Căn cứ kỹ thuật — {subject}. Nghĩa trong bản đọc này: {meaning}"

TPL_PERIOD_LOUDER = ("Giai đoạn này làm mâu thuẫn giữa {theme_a} và {theme_b} nghe rõ hơn nền lá "
                     "số: {likely}")
TPL_PERIOD_TASK = "Việc mà giai đoạn này đặt ra là {task}"

TPL_RHYTHM_CONTINUITY = "Từ {from_label} sang {to_label}, mạch chính không đổi: {theme}"
TPL_RHYTHM_SHIFT = ("Từ {from_label} sang {to_label}, trọng tâm chuyển hướng. Trước: {from_theme} "
                    "Sau: {to_theme}")

#: §24 — the longitudinal synthesis 1.5 owes the reader: not how many periods there are, but what
#: changes across the run of them around now. The head names the three phases and the area of life
#: each is centred on; one phase line per phase then quotes that phase's own approved theme after a
#: colon, for the reason :func:`rhythm_lines` gives — a theme is a complete sentence and splicing it
#: into the middle of another one produces prose no drift check can see is broken.
TPL_RHYTHM_ARC = "Ba chặng liền nhau — {labels} — chuyển trọng tâm qua {domains}."
TPL_RHYTHM_ARC_PHASE = "{label}, trọng tâm ở {domain}: {theme}"
TPL_RHYTHM_ARC_STEADY = ("Ba chặng liền nhau — {labels} — giữ trọng tâm ở {domains}, nên thay đổi "
                         "nằm ở cách biểu hiện chứ không ở lĩnh vực.")

#: Part 3 — what a period *does to the natal chart*, which is the one thing a period reading was
#: never saying.
#:
#: A period section used to be the natal reading of the palaces it activates with its subject
#: swapped: "Giai đoạn này nhấn vào X" followed by paragraphs about the person. Every sentence was
#: approved and none of them was about the period, so eight decades read as eight restatements of
#: the same chart and the reader could not tell what the decade had changed.
#:
#: The projection below is a *relationship between two things the chart already declared* — exactly
#: what this module is for. ``period_dims`` are the dimensions declared by the palaces the period
#: runs on; ``natal_dims`` are the chart's own. Their intersection is what the period brings
#: forward, the natal remainder is what it leaves in the background, and the period's palace is the
#: domain that intersection now expresses through. Nothing is added: a dimension the natal chart
#: never declared cannot appear, which is the same gate :func:`for_period` applies to tensions.
TPL_PERIOD_SURFACES = ("Việc {span} làm với nguyên cục là đưa {themes} lên trước — phần vốn đã có "
                       "trong cấu trúc nền, không phải phần giai đoạn thêm vào.")
TPL_PERIOD_RECEDES = ("Đổi lại, {themes} lùi xuống nền: vẫn còn nguyên trong lá số, nhưng {span} ít "
                      "đọc qua phần đó hơn.")
TPL_PERIOD_EXPRESSION = ("Cùng một {theme} của nguyên cục, {span} cho nó biểu hiện chủ yếu qua "
                         "{domain} — cùng một tính chất, khác chỗ hiện ra.")

#: Part 3.0 — the trajectory across the presented đại vận, which is what turns a list of periods
#: into a life. Distinct in scope from :data:`TPL_RHYTHM_ARC`, which 1.5 owns and which reads only
#: the three phases around now: this one reads the whole presented span and says where in it the
#: reader is standing.
TPL_TRAJECTORY_SPAN = ("{count} đại vận đang trình bày là một mạch nối tiếp chứ không phải {count} "
                       "lá số rời nhau: trọng tâm dịch dần từ {first_domain} ở chặng đầu sang "
                       "{last_domain} ở chặng cuối.")
TPL_TRAJECTORY_STEADY = ("{count} đại vận đang trình bày giữ trọng tâm ở {first_domain} suốt cả "
                         "mạch, nên thay đổi giữa các chặng nằm ở cách biểu hiện chứ không ở lĩnh "
                         "vực.")
TPL_TRAJECTORY_POSITION = ("Bạn đang ở chặng thứ {position} trong {count}: phần phía trước là nền "
                           "đã đi qua, phần phía sau là hướng đang tới.")
TPL_STEP_FIRST = "Chặng mở đầu, trọng tâm ở {domain}."
TPL_STEP_SHIFT = "Trọng tâm chuyển sang {domain}."
TPL_STEP_CARRY = "Vẫn ở {domain}, chỗ đổi nằm ở cách biểu hiện."

#: Part 3.1, current period — how it differs from the one before and the one after. §19 already
#: forbade comparing palace *names*; comparing three themes side by side was the next thing along,
#: and it still left the reader to work out the difference themselves. These state the movement.
TPL_STEP_FROM = ("Khác với giai đoạn trước ({from_label}, trọng tâm ở {from_domain}), giai đoạn này "
                 "đưa trọng tâm về {domain}, nên cùng một nguyên cục được đọc qua một cửa khác.")
TPL_STEP_FROM_SAME = ("Giai đoạn trước ({from_label}) cũng xoay quanh {domain}; chỗ khác nhau nằm ở "
                      "cách biểu hiện chứ không ở lĩnh vực.")
TPL_STEP_TO = ("Giai đoạn kế ({to_label}) chuyển trọng tâm sang {to_domain}, nên phần mà mười năm "
               "này làm nổi lên là một quãng có giới hạn chứ không phải nền cố định.")
TPL_STEP_NEW_DIMS = "So với giai đoạn trước, phần mới được đưa lên trước là {themes}."

#: Part 3.2 — the year as a layer **on** the decade, not a second horoscope.
#:
#: The annual reading was composed exactly like a decade's, from its own palaces, with the decade
#: appearing only as a label ("Nằm trong giai đoạn 33–42 tuổi"). Two readings of the same chart at
#: two scales then said much the same thing, and the year's deep block came back word for word
#: identical to the decade's, because both intersect with the same natal tensions.
TPL_YEAR_CARRIES = "Năm {year} đi tiếp mạch của giai đoạn: nó nhấn lại {themes}."
TPL_YEAR_ADDS = ("Ngoài mạch đó, năm {year} kéo {themes} lên trước — phần có sẵn trong nguyên cục "
                 "nhưng không phải trọng tâm của mười năm này.")
#: The same statement when the year carries *nothing* of the decade's own emphasis forward, which is
#: a real and common case. Without it the sentence above opened "Ngoài mạch đó…" with no mạch named
#: anywhere before it — a back-reference to a line that had not been printed.
TPL_YEAR_ADDS_ONLY = ("Năm {year} không đi tiếp mạch chính của giai đoạn mà kéo {themes} lên trước "
                      "— phần có sẵn trong nguyên cục nhưng không phải trọng tâm của mười năm này.")
TPL_YEAR_DOMAIN = ("Trong mười năm xoay quanh {period_domain}, năm {year} dồn chú ý vào "
                   "{year_domain}.")

#: Published so :func:`fate_reader.reading_v2.structural_patterns` can compile them. Order is not
#: significant; completeness is.
DEEP_TEMPLATES: tuple[str, ...] = (
    TPL_MECHANISM_PAIR, TPL_MECHANISM_SINGLE,
    TPL_REL_REINFORCES, TPL_REL_LIMITS, TPL_REL_PARALLEL, TPL_REL_CHANGES, TPL_REL_CONDITIONS,
    TPL_REL_REDIRECTS,
    TPL_TENSION_SIDES, TPL_TENSION_SHOWS, TPL_TENSION_WHEN_A, TPL_TENSION_WHEN_B,
    TPL_TENSION_RESOLVE,
    TPL_CONDITION_CONSTRUCTIVE, TPL_CONDITION_DIFFICULT,
    TPL_TWO_SIDED, TPL_DEVELOPMENT, TPL_BALANCE_PATH, TPL_TECHNICAL_ANCHOR,
    TPL_PERIOD_LOUDER, TPL_PERIOD_TASK,
    TPL_RHYTHM_CONTINUITY, TPL_RHYTHM_SHIFT,
    TPL_RHYTHM_ARC, TPL_RHYTHM_ARC_PHASE, TPL_RHYTHM_ARC_STEADY,
    TPL_PERIOD_SURFACES, TPL_PERIOD_RECEDES, TPL_PERIOD_EXPRESSION,
    TPL_TRAJECTORY_SPAN, TPL_TRAJECTORY_STEADY, TPL_TRAJECTORY_POSITION,
    TPL_STEP_FIRST, TPL_STEP_SHIFT, TPL_STEP_CARRY,
    TPL_STEP_FROM, TPL_STEP_FROM_SAME, TPL_STEP_TO, TPL_STEP_NEW_DIMS,
    TPL_YEAR_CARRIES, TPL_YEAR_ADDS, TPL_YEAR_ADDS_ONLY, TPL_YEAR_DOMAIN,
)


# --- the records ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class InterpretationRelation:
    """One explicit relationship between two approved factors (§5, §41).

    ``relationship_type`` is from :data:`RELATIONSHIP_TYPES`; ``affected_dimension`` and ``scope``
    are stored so a relationship can be traced to *what* it changed and *where* it was derived,
    which is §41's whole requirement.
    """

    relationship_type: str
    subject_a: str
    subject_b: str
    affected_dimension: str
    scope: str
    text: str
    supporting_rule_ids: tuple[str, ...] = ()
    supporting_claim_ids: tuple[str, ...] = ()
    authority: str = AUTHORITY

    def to_dict(self) -> dict:
        return {
            "relationshipType": self.relationship_type,
            "subjectA": self.subject_a,
            "subjectB": self.subject_b,
            "affectedDimension": self.affected_dimension,
            "scope": self.scope,
            "text": self.text,
            "supportingRuleIds": list(self.supporting_rule_ids),
            "supportingClaimIds": list(self.supporting_claim_ids),
            "authority": self.authority,
        }


@dataclass(frozen=True)
class InterpretationTension:
    """§8's record. Emitted only when the chart declared **both** dimensions of an opposed pair."""

    side_a: str
    side_b: str
    shared_domain: str
    likely_expression: str
    constructive_resolution: str
    dimensions: tuple[str, str] = ("", "")
    subjects_a: tuple[str, ...] = ()
    subjects_b: tuple[str, ...] = ()
    #: The user-facing block, in §24's order: both sides exist → how it shows → when A → when B →
    #: how they work together. Composed only from the templates above and this record's own copy.
    lines: tuple[str, ...] = ()
    supporting_rule_ids: tuple[str, ...] = ()
    supporting_claim_ids: tuple[str, ...] = ()
    authority: str = AUTHORITY

    def to_dict(self) -> dict:
        return {
            "sideA": self.side_a,
            "sideB": self.side_b,
            "sharedDomain": self.shared_domain,
            "likelyExpression": self.likely_expression,
            "constructiveResolution": self.constructive_resolution,
            "dimensions": list(self.dimensions),
            "subjectsA": list(self.subjects_a),
            "subjectsB": list(self.subjects_b),
            "lines": list(self.lines),
            "supportingRuleIds": list(self.supporting_rule_ids),
            "supportingClaimIds": list(self.supporting_claim_ids),
            "authority": self.authority,
        }


@dataclass(frozen=True)
class TechnicalAnchor:
    """§2/§14 — a short technical fact, immediately followed by what it means here."""

    subject: str
    palace: str
    meaning: str
    text: str
    supporting_rule_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {"subject": self.subject, "palace": self.palace, "meaning": self.meaning,
                "text": self.text, "supportingRuleIds": list(self.supporting_rule_ids)}


@dataclass(frozen=True)
class DevelopmentStep:
    """§19 — the *same* structure read on both of its sides. Never a growth stage we invented.

    ``licensed`` records whether **developmental** language was allowed for this step (§31). When it
    is false the two halves are stated as two ways the structure expresses, with no claim that one
    precedes the other in time; the field names keep their original spelling so a consumer written
    against the earlier shape still reads, but ``early_expression`` is then simply the risk half.
    """

    subject: str
    early_expression: str
    mature_expression: str
    text: str
    supporting_rule_ids: tuple[str, ...] = ()
    licensed: bool = False

    def to_dict(self) -> dict:
        return {"subject": self.subject, "earlyExpression": self.early_expression,
                "matureExpression": self.mature_expression, "text": self.text,
                "maturationLicensed": self.licensed,
                "supportingRuleIds": list(self.supporting_rule_ids)}


@dataclass(frozen=True)
class DeepInterpretation:
    """§3's structure. Fields are left empty rather than filled — see the module docstring.

    ``narrative`` is the whole record rendered in the order §4–§19 ask for (mechanism → interaction
    → tension → conditions → two sides → development → anchors), ready to be appended to a node
    body. A section that wants only part of it calls :meth:`render`: 1.1 and 1.6 read the same
    chart-wide record, and §22's "do not repeat 1.1" only holds if each takes the part that answers
    its own question.
    """

    scope: str
    scope_id: str
    primary_thesis: str = ""
    base_mechanism: str = ""
    reinforcing_factors: tuple[str, ...] = ()
    counterbalancing_factors: tuple[str, ...] = ()
    tensions: tuple[InterpretationTension, ...] = ()
    expression_conditions: tuple[str, ...] = ()
    constructive_expression: tuple[str, ...] = ()
    difficult_expression: tuple[str, ...] = ()
    development_path: tuple[DevelopmentStep, ...] = ()
    technical_anchors: tuple[TechnicalAnchor, ...] = ()
    relations: tuple[InterpretationRelation, ...] = ()
    summary: str = ""
    narrative: tuple[str, ...] = ()
    dimensions: tuple[str, ...] = ()
    supporting_rule_ids: tuple[str, ...] = ()
    supporting_claim_ids: tuple[str, ...] = ()
    #: The two-sided readings (§18), kept as a field so :meth:`render` can offer them separately.
    two_sided: tuple[str, ...] = ()
    authority: str = AUTHORITY
    deep_version: str = DEEP_VERSION

    @property
    def is_empty(self) -> bool:
        return not (self.base_mechanism or self.tensions or self.relations
                    or self.development_path or self.narrative)

    def render(self, *sections: str, tension_limit: int | None = None) -> tuple[str, ...]:
        """The named sections, in the order given. Unknown names raise rather than render nothing.

        Raising is deliberate. A typo that silently produced an empty block would take depth away
        from a section while every check that counts words still passed — which is precisely the
        class of quiet regression this pass exists to remove.
        """
        out: list[str] = []
        for name in sections:
            if name == SECTION_MECHANISM:
                if self.base_mechanism:
                    out.append(self.base_mechanism)
            elif name == SECTION_RELATIONS:
                out.extend(r.text for r in self.relations)
            elif name == SECTION_TENSIONS:
                chosen = self.tensions if tension_limit is None else self.tensions[:tension_limit]
                for tension in chosen:
                    out.extend(tension.lines)
            elif name == SECTION_CONDITIONS:
                out.extend(self.expression_conditions)
            elif name == SECTION_TWO_SIDED:
                out.extend(self.two_sided)
            elif name == SECTION_DEVELOPMENT:
                out.extend(d.text for d in self.development_path)
            elif name == SECTION_ANCHORS:
                out.extend(a.text for a in self.technical_anchors)
            else:
                raise KeyError(f"phần luận giải sâu không hợp lệ: {name!r}")
        return _dedupe(out)

    def to_dict(self) -> dict:
        return {
            "scope": self.scope,
            "scopeId": self.scope_id,
            "primaryThesis": self.primary_thesis,
            "baseMechanism": self.base_mechanism,
            "reinforcingFactors": list(self.reinforcing_factors),
            "counterbalancingFactors": list(self.counterbalancing_factors),
            "tensions": [t.to_dict() for t in self.tensions],
            "expressionConditions": list(self.expression_conditions),
            "constructiveExpression": list(self.constructive_expression),
            "difficultExpression": list(self.difficult_expression),
            "developmentPath": [d.to_dict() for d in self.development_path],
            "technicalAnchors": [a.to_dict() for a in self.technical_anchors],
            "relations": [r.to_dict() for r in self.relations],
            "summary": self.summary,
            "narrative": list(self.narrative),
            "dimensions": list(self.dimensions),
            "supportingRuleIds": list(self.supporting_rule_ids),
            "supportingClaimIds": list(self.supporting_claim_ids),
            "authority": self.authority,
            "deepVersion": self.deep_version,
        }


# --- helpers ----------------------------------------------------------------------------------------


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def _sentence_start(text: str) -> str:
    """``text`` with its first letter upper-cased, for a slot that lands after a full stop.

    :data:`TPL_MECHANISM_PAIR` puts ``{noun}`` at the head of its second sentence, and an axis noun
    is stored lower-case because everywhere else it appears mid-sentence. Without this the mechanism
    read "…(Suy tại Quan Lộc). cách bạn làm việc… vì thế thường là…", which is the kind of defect a
    word count cannot see and a reader cannot miss.
    """
    text = _clean(text)
    return (text[:1].upper() + text[1:]) if text else text


def _dedupe(items) -> tuple[str, ...]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        clean = _clean(item)
        if not clean or clean.lower() in seen:
            continue
        seen.add(clean.lower())
        out.append(clean)
    return tuple(out)


def _theme(dim: str) -> str:
    return ps.DIMENSION_THEME.get(dim, "")


def _subjects_for_dimension(firings, dim: str, limit: int = 3) -> tuple[str, ...]:
    """Which chart factors actually declared ``dim``. The traceable half of every claim below."""
    return _dedupe(f.subject_vi for f in firings if dim in tuple(f.rule.dimensions))[:limit]


def _substantive(firings) -> list:
    """Firings that say something about *this* chart, rather than framing the domain.

    One question, asked of :mod:`fate_reader.synthesis_roles` and answered there. It used to be
    asked here, of ``ProductRule.is_modifier``, and that flag answers a *different* question — see
    :data:`fate_reader.synthesis_roles.ATTACHED_SCOPES`. The gap was two scopes wide: a Tứ Hóa and a
    Tràng Sinh stage came back "substantive" here while the roles module called them modifiers, so a
    section built entirely out of them looked complete from inside this layer.

    The result is **core-first**, which is what turns the ordering half of the contract into
    something the derivations below get for free: each of them names "the first factor that declared
    this dimension", so a core that is present leads the relation, the tension and the mechanism
    without any of them knowing what a role is. Modifiers are still in the list — they are evidence
    about this chart, and excluding them would silently drop real readings rather than order them.
    """
    return sr.evidential(firings)


# --- Domain projection: a palace-scoped sentence, in the vocabulary of that palace's domain ----------
#
# This module composes its own prose out of a firing's approved halves rather than going through
# :func:`fate_reader.product_synthesis.synthesize_axis`, so the projection applied there does not
# reach it — and the deepest, most specific card in the product was the one still saying "khả năng
# tích lũy và giữ của" under **Tật Ách**. Fixing the axis and not the drill-down would have left the
# leak exactly one tap away from where it was reported.
#
# The key is the **palace the firing landed on**, not the section being built, and that difference
# matters: the chart-wide nodes (`overview:mechanism`, `overview:portrait`) mix factors from every
# palace, so there is no single domain for the *section* — but every individual sentence in them is
# attributed to a palace, and therefore does have one.


def _axis_of(firing) -> str:
    return dp.AXIS_FOR_PALACE.get(getattr(firing, "palace", "") or "", "")


def _say(text: str, firing) -> str:
    """One approved sentence, rendered in the domain of the palace it came from. "" if withheld."""
    axis_id = _axis_of(firing)
    if not axis_id:
        return _clean(text)
    rendered, _kind = dp.project_sentence(
        text, axis_id, domain_agnostic=not tuple(firing.rule.topic_ids),
        dimensions=tuple(firing.rule.dimensions), methodology_test=ps.is_methodology)
    return _clean(rendered or "")


def _first_say(texts, firing) -> str:
    """The first of ``texts`` that survives projection.

    Not ``_say(texts[0])``: a withheld first sentence would otherwise silently cost the reader the
    whole two-sided reading below, when the rule's *second* approved half says the same structural
    thing and projects perfectly well.
    """
    for text in tuple(texts or ()):
        said = _say(text, firing)
        if said:
            return said
    return ""


def _claim_ids(rule_ids, claim_ids_by_rule) -> tuple[str, ...]:
    if not claim_ids_by_rule:
        return ()
    return _dedupe(cid for rid in rule_ids for cid in claim_ids_by_rule.get(rid, ()))


# --- §5: the interaction records --------------------------------------------------------------------


def _relations(firings, dims: tuple[str, ...], scope: str, scope_id: str, noun: str,
               on_axis_palaces: tuple[str, ...] = (), claim_ids_by_rule=None
               ) -> tuple[InterpretationRelation, ...]:
    """Every relationship the chart itself declared, in the closed vocabulary of §5.

    Each branch has one derivation and one template, and none of them can fire on a chart that
    declared only one side — which is the difference between reporting an interaction and inventing
    one.
    """
    out: list[InterpretationRelation] = []
    subs = _substantive(firings)
    mods = [f for f in firings if sr.is_modifier_role(f)]
    present = set(dims)
    #: One pair of factors gets **one** relation. Two branches can both fire on the same two rules —
    #: a chính tinh pair that agrees on one dimension and sits on an opposed pair in another does it
    #: routinely — and the result reads as a contradiction rather than as two true facts: "Cùng
    #: chiều: Thiên Cơ và Cự Môn…" immediately followed by "Ghìm nhau: Thiên Cơ… còn Cự Môn…". The
    #: chart is not confused; the section is. Core-binding did not create this, it made it common,
    #: which is reason enough to close it here rather than leave it for a reader to reconcile.
    used_pairs: set[frozenset] = set()

    # REINFORCES — the same dimension declared by two distinct rules.
    for dim in dims:
        agreeing = [f for f in subs if dim in tuple(f.rule.dimensions)]
        if len({f.rule_id for f in agreeing}) < 2:
            continue
        a, b = agreeing[0], next(f for f in agreeing if f.rule_id != agreeing[0].rule_id)
        rule_ids = (a.rule_id, b.rule_id)
        used_pairs.add(frozenset(rule_ids))
        out.append(InterpretationRelation(
            relationship_type=REL_REINFORCES, subject_a=a.subject_vi, subject_b=b.subject_vi,
            affected_dimension=dim, scope=scope,
            text=TPL_REL_REINFORCES.format(subject_a=a.subject_vi, subject_b=b.subject_vi,
                                           theme=_theme(dim)),
            supporting_rule_ids=rule_ids,
            supporting_claim_ids=_claim_ids(rule_ids, claim_ids_by_rule)))
        break  # one is a reading; six is a table

    # LIMITS — the two halves of an opposed pair, each named by the factor that declared it.
    for dim_a, dim_b, _summary in ps.OPPOSED_DIMENSIONS:
        if not (dim_a in present and dim_b in present):
            continue
        left = [f for f in subs if dim_a in tuple(f.rule.dimensions)]
        right = [f for f in subs if dim_b in tuple(f.rule.dimensions)]
        # The first pair on each side that is two *different* factors and has not already been
        # spoken about. Searching rather than taking ``left[0]``/``right[0]`` matters: when the head
        # of each side is the pair REINFORCES just used, taking the head would either repeat it or
        # drop a real opposition that a lower-ranked factor genuinely carries.
        pair = next(((x, y) for x in left for y in right
                     if x.rule_id != y.rule_id
                     and frozenset((x.rule_id, y.rule_id)) not in used_pairs), None)
        if pair is None:
            continue
        rule_ids = (pair[0].rule_id, pair[1].rule_id)
        used_pairs.add(frozenset(rule_ids))
        out.append(InterpretationRelation(
            relationship_type=REL_LIMITS, subject_a=pair[0].subject_vi,
            subject_b=pair[1].subject_vi, affected_dimension=dim_b, scope=scope,
            text=TPL_REL_LIMITS.format(subject_a=pair[0].subject_vi, theme_a=_theme(dim_a),
                                       subject_b=pair[1].subject_vi, theme_b=_theme(dim_b)),
            supporting_rule_ids=rule_ids,
            supporting_claim_ids=_claim_ids(rule_ids, claim_ids_by_rule)))
        break

    # PARALLEL_EFFECT — two cores that both define this domain, agreeing on nothing and opposing
    # nothing. Placed after REINFORCES and LIMITS on purpose: those two say something more specific
    # about the same pair when they can fire at all, and this must never stand in front of either.
    #
    # Restricted to core × core. A modifier beside a core is already CHANGES_EXPRESSION, and a
    # modifier beside a modifier is the displacement the ordering contract forbids — so widening
    # this would either duplicate a relation or manufacture one. Both sides declared their own
    # meaning; the record adds only that they are both here.
    cores = [f for f in subs if sr.role_for(f) in sr.CORE_ROLES]
    opposed_pairs = {frozenset((a, b)) for a, b, _s in ps.OPPOSED_DIMENSIONS}
    emitted = False
    for i, a in enumerate(cores):
        if emitted:
            break
        for b in cores[i + 1:]:
            if a.rule_id == b.rule_id:
                continue
            dims_a, dims_b = set(a.rule.dimensions), set(b.rule.dimensions)
            if dims_a & dims_b:
                continue                                   # REINFORCES says it better
            if any(frozenset((x, y)) in opposed_pairs for x in dims_a for y in dims_b):
                continue                                   # LIMITS says it better
            dim_a = next((d for d in tuple(a.rule.dimensions) if _theme(d)), "")
            dim_b = next((d for d in tuple(b.rule.dimensions) if _theme(d)), "")
            if not dim_a or not dim_b:
                continue                                   # half a sentence is worse than none
            rule_ids = (a.rule_id, b.rule_id)
            if frozenset(rule_ids) in used_pairs:
                continue                                   # one pair, one relation
            used_pairs.add(frozenset(rule_ids))
            out.append(InterpretationRelation(
                relationship_type=REL_PARALLEL_EFFECT, subject_a=a.subject_vi,
                subject_b=b.subject_vi, affected_dimension=dim_a, scope=scope,
                text=TPL_REL_PARALLEL.format(subject_a=a.subject_vi, theme_a=_theme(dim_a),
                                             subject_b=b.subject_vi, theme_b=_theme(dim_b)),
                supporting_rule_ids=rule_ids,
                supporting_claim_ids=_claim_ids(rule_ids, claim_ids_by_rule)))
            emitted = True
            break

    # CHANGES_EXPRESSION — a modifier landing where a substantive firing is. §10's requirement that a
    # modifier alters HOW the base tendency shows, rather than being appended as its own bullet.
    #
    # ``subs`` is core-first and now also contains the modifier roles, so the target is the core when
    # the palace has one and the next best evidence when it does not — and a modifier can never be
    # its own target, which is the one shape this pairing must not produce. A pair already spoken
    # about above is skipped and the next candidate tried, so the more structural statement keeps the
    # pair and this branch still gets to say something rather than repeating it.
    for mod in mods:
        target = next((f for f in subs
                       if f.palace and f.palace == mod.palace and f.rule_id != mod.rule_id
                       and frozenset((mod.rule_id, f.rule_id)) not in used_pairs), None)
        if target is None:
            continue
        meaning = _say(mod.rule.user_summary_vi, mod)
        if not meaning:
            continue
        rule_ids = (mod.rule_id, target.rule_id)
        used_pairs.add(frozenset(rule_ids))
        out.append(InterpretationRelation(
            relationship_type=REL_CHANGES_EXPRESSION, subject_a=mod.subject_vi,
            subject_b=target.subject_vi,
            affected_dimension=(tuple(mod.rule.dimensions) or ("",))[0], scope=scope,
            text=TPL_REL_CHANGES.format(subject_a=mod.subject_vi, subject_b=target.subject_vi,
                                        meaning=meaning),
            supporting_rule_ids=rule_ids,
            supporting_claim_ids=_claim_ids(rule_ids, claim_ids_by_rule)))
        break

    # CONDITIONS — a modifier with nothing on its palace to attach to conditions the whole reading.
    for mod in mods:
        if any(f.palace and f.palace == mod.palace and f.rule_id != mod.rule_id for f in subs):
            continue
        meaning = _say(mod.rule.user_summary_vi, mod)
        if not meaning:
            continue
        out.append(InterpretationRelation(
            relationship_type=REL_CONDITIONS, subject_a=mod.subject_vi, subject_b=noun,
            affected_dimension=(tuple(mod.rule.dimensions) or ("",))[0], scope=scope,
            text=TPL_REL_CONDITIONS.format(subject_a=mod.subject_vi, meaning=meaning),
            supporting_rule_ids=(mod.rule_id,),
            supporting_claim_ids=_claim_ids((mod.rule_id,), claim_ids_by_rule)))
        break

    # REDIRECTS — a firing that reaches this axis from a palace the axis does not own. Reported, not
    # suppressed: it is precisely why the conclusion is not purely about this domain.
    if on_axis_palaces:
        for firing in subs:
            if not firing.palace or firing.palace in on_axis_palaces:
                continue
            domain = ps.PALACE_FRAME.get(firing.palace, "")
            if not domain:
                continue
            out.append(InterpretationRelation(
                relationship_type=REL_REDIRECTS, subject_a=firing.subject_vi, subject_b=noun,
                affected_dimension=(tuple(firing.rule.dimensions) or ("",))[0], scope=scope,
                text=TPL_REL_REDIRECTS.format(subject_a=firing.subject_vi, domain=domain,
                                              noun=noun),
                supporting_rule_ids=(firing.rule_id,),
                supporting_claim_ids=_claim_ids((firing.rule_id,), claim_ids_by_rule)))
            break

    return tuple(out)


# --- §8/§9/§24: the tension records ------------------------------------------------------------------


def build_tensions(firings, dims: tuple[str, ...], domain: str, claim_ids_by_rule=None,
                   limit: int = 4) -> tuple[InterpretationTension, ...]:
    """Every opposed pair the chart declared **both** halves of, as a full §8 record.

    ``limit`` is §24's "2–4 most meaningful", and meaningful here is mechanical: pairs are taken in
    :data:`fate_reader.product_synthesis.OPPOSED_DIMENSIONS` order, which is stable, and a pair with
    no approved detail copy is skipped rather than half-rendered.
    """
    present = set(dims)
    subs = _substantive(firings)
    out: list[InterpretationTension] = []
    for dim_a, dim_b, _summary in ps.OPPOSED_DIMENSIONS:
        if not (dim_a in present and dim_b in present):
            continue
        detail = TENSION_DETAIL.get((dim_a, dim_b))
        if detail is None:
            continue
        subjects_a = _subjects_for_dimension(subs, dim_a)
        # A factor that declared *both* dimensions is a real thing — a Tràng Sinh stage can carry
        # initiative and energy management at once — but naming it on both sides reads as a
        # contradiction in the sentence rather than in the chart ("… Đế Vượng tại Điền Trạch …, còn
        # … Đế Vượng tại Điền Trạch …"). Side A keeps it and side B is named by what is left.
        subjects_b = tuple(s for s in _subjects_for_dimension(subs, dim_b, limit=6)
                           if s not in subjects_a)[:3]
        if not subjects_a or not subjects_b:
            # One side of the pair reached the dimension list without a *substantive* factor behind
            # it — a ``PALACE_DOMAIN`` frame declares dimensions too, and every chart has the same
            # frames. Naming one as a side of this chart's tension would manufacture the opposition
            # §8 forbids, and would read identically on every chart ever built. So the pair simply
            # does not become a tension.
            continue
        theme_a, theme_b = _theme(dim_a), _theme(dim_b)
        lines = (
            TPL_TENSION_SIDES.format(subjects_a=", ".join(subjects_a), theme_a=theme_a,
                                     subjects_b=", ".join(subjects_b), theme_b=theme_b),
            TPL_TENSION_SHOWS.format(domain=domain, likely=detail.likely_expression_vi),
            TPL_TENSION_WHEN_A.format(theme_a=theme_a, when_a=detail.when_a_vi),
            TPL_TENSION_WHEN_B.format(theme_b=theme_b, when_b=detail.when_b_vi),
            TPL_TENSION_RESOLVE.format(resolution=detail.constructive_resolution_vi),
        )
        rule_ids = _dedupe(
            f.rule_id for f in subs
            if dim_a in tuple(f.rule.dimensions) or dim_b in tuple(f.rule.dimensions))
        out.append(InterpretationTension(
            side_a=theme_a, side_b=theme_b, shared_domain=domain,
            likely_expression=detail.likely_expression_vi,
            constructive_resolution=detail.constructive_resolution_vi,
            dimensions=(dim_a, dim_b), subjects_a=subjects_a, subjects_b=subjects_b,
            lines=lines, supporting_rule_ids=rule_ids,
            supporting_claim_ids=_claim_ids(rule_ids, claim_ids_by_rule)))
        if len(out) >= limit:
            break
    return tuple(out)


# --- §4: the base mechanism --------------------------------------------------------------------------


def _mechanism(firings, dims: tuple[str, ...], noun: str) -> str:
    """*Why* the tendency arises, named from the dimensions the chart's own factors declared.

    Two dimensions give the interesting answer — a tendency that is the resolution of two demands —
    and one gives the honest small one. Nothing is said when no factor can be named for a dimension,
    because "your structure emphasises X" with no X behind it is the generic sentence this whole
    pass exists to remove.

    **The two demands must be carried by two different factors**, which is the same rule
    :func:`build_tensions` applies one section below and for the same reason. One factor routinely
    declares both halves of a pair — ``Thân cư Phu Thê`` carries attachment *and* conduct — and
    naming it on both sides of :data:`TPL_MECHANISM_PAIR` produces a sentence that contradicts
    itself rather than the chart: "một phần cấu trúc nhấn vào mức gắn bó (Thân cư Phu Thê), phần
    khác nhấn vào cách ở trong quan hệ (Thân cư Phu Thê)". The template's whole claim is that these
    are *different parts*, so side A keeps the shared factor and side B has to be something else. If
    nothing else is left, the two dimensions are one demand wearing two names, and the single is
    then the honest answer rather than a fallback.
    """
    subs = _substantive(firings)
    named = [(d, _subjects_for_dimension(subs, d, limit=2)) for d in dims if _theme(d)]
    named = [(d, s) for d, s in named if s]
    if not named:
        return ""
    dim_a, subjects_a = named[0]
    for dim_b, _ in named[1:]:
        # Re-read side B wider than the pair needs, so that dropping the overlap falls back to this
        # dimension's *next* factor instead of losing the pair to a single shared one.
        subjects_b = tuple(s for s in _subjects_for_dimension(subs, dim_b, limit=6)
                           if s not in subjects_a)[:2]
        if not subjects_b:
            continue
        return TPL_MECHANISM_PAIR.format(theme_a=_theme(dim_a), subjects_a=", ".join(subjects_a),
                                         theme_b=_theme(dim_b), subjects_b=", ".join(subjects_b),
                                         noun=_sentence_start(noun))
    return TPL_MECHANISM_SINGLE.format(subjects=", ".join(subjects_a), theme=_theme(dim_a),
                                       noun=noun)


# --- §18: the two sides of one structure -------------------------------------------------------------


def _two_sided(firings, limit: int = 2) -> tuple[tuple[str, str], ...]:
    """The same firing's positive and risk halves, said together, with the subject it came from.

    Listing strengths and challenges in two separate blocks is what makes them read as two different
    findings. §18's point is that they are one: the structure that produces the strength is the
    structure that produces the difficulty, and a reader who is shown that learns something a list
    cannot tell them.

    Returns ``(subject, text)`` pairs so :func:`_development` can pick *different* structures. Both
    read the same two approved halves of a firing, so given the same firing they say the same two
    sentences twice in one section — which is exactly the mechanical concatenation §35 rejects.
    """
    out: list[tuple[str, str]] = []
    for firing in _substantive(firings):
        positive = _first_say(firing.rule.positive_expression_vi, firing)
        risk = _first_say(firing.rule.risk_expression_vi, firing)
        if not positive or not risk:
            continue
        out.append((firing.subject_vi,
                    TPL_TWO_SIDED.format(subject=firing.subject_vi, positive=positive, risk=risk)))
        if len(out) >= limit:
            break
    return tuple(out)


# --- §19: the development path -----------------------------------------------------------------------


#: §31A — the rules whose doctrine explicitly licenses a **maturation** reading: "this structure's
#: difficult half is an earlier form of its constructive half, and the constructive half arrives with
#: use". It is empty on this ruleset, and that is the finding rather than an omission: not one
#: approved rule says anything about a structure changing over a lifetime. The set exists so that a
#: rule which *does* say it can turn the wording on by being listed, instead of the wording being
#: reintroduced by hand for every rule at once — which is how it got there in the first place.
MATURATION_LICENSED_RULE_IDS: frozenset[str] = frozenset()


def maturation_licensed(firing, temporal_support: bool = False) -> bool:
    """§31 — may this structure's two halves be described as *early* and *mature*?

    Only on one of the two grounds §31 allows: the rule's own doctrine licenses maturation
    (:data:`MATURATION_LICENSED_RULE_IDS`), or the caller is reading a temporal layer that actually
    supports the transition and says so. Absent both, the halves are two ways the structure
    expresses, and the reading says exactly that.
    """
    if getattr(firing, "rule_id", "") in MATURATION_LICENSED_RULE_IDS:
        return True
    return bool(temporal_support)


def _development(firings, limit: int = 2, avoid: tuple[str, ...] = (),
                 temporal_support: bool = False) -> tuple[DevelopmentStep, ...]:
    """How one structure's two sides read, derived from its *own* halves and nothing else.

    §19 is explicit that development must come from the two-sided reading of the same structure or
    from approved temporal context — not from invented psychological stages. So the two halves are
    that firing's approved risk half and its approved positive half, and a firing missing either half
    yields no step at all.

    §31 is the correction on top of that. Having the two halves does **not** license calling one of
    them *early* and the other *mature*: that is a claim about development over time, and it was
    being made automatically for every structure on every chart. Nothing on this ruleset supports it
    — see :data:`MATURATION_LICENSED_RULE_IDS` — so the halves are now stated as two ways the same
    structure expresses, which is what the two halves actually are.

    ``avoid`` names the subjects §18 already used. A structure read twice — once as "two sides" and
    once here — produces the same two approved sentences in a different order, and a reader
    experiences that as padding rather than as depth.
    """
    skip = {s.casefold() for s in avoid}
    out: list[DevelopmentStep] = []
    for firing in _substantive(firings):
        if firing.subject_vi.casefold() in skip:
            continue
        early = _first_say(firing.rule.risk_expression_vi, firing)
        mature = _first_say(firing.rule.positive_expression_vi, firing)
        if not early or not mature:
            continue
        licensed = maturation_licensed(firing, temporal_support=temporal_support)
        text = (TPL_DEVELOPMENT.format(subject=firing.subject_vi, early=early, mature=mature)
                if licensed
                else TPL_BALANCE_PATH.format(subject=firing.subject_vi, risk=early,
                                             positive=mature))
        out.append(DevelopmentStep(
            subject=firing.subject_vi, early_expression=early, mature_expression=mature,
            text=text, supporting_rule_ids=(firing.rule_id,), licensed=licensed))
        if len(out) >= limit:
            break
    return tuple(out)


# --- §2/§14: technical anchors ------------------------------------------------------------------------


def _anchors(firings, limit: int = 3, avoid: str = "") -> tuple[TechnicalAnchor, ...]:
    """Short technical evidence, each immediately translated. Never evidence followed by evidence.

    ``avoid`` is the text the section already leads with. An anchor whose meaning is a sentence the
    thesis has already used adds a technical label and no information — "Căn cứ kỹ thuật — Suy tại
    Quan Lộc. Nghĩa: …" quoting a line the reader met three paragraphs earlier is the anchor
    pattern's failure mode, and §2 is explicit that evidence exists to reach a meaning rather than
    to be restated.
    """
    said = _clean(avoid).casefold()
    out: list[TechnicalAnchor] = []
    for firing in _substantive(firings):
        meaning = _say(firing.rule.user_summary_vi, firing)
        if not meaning or (said and meaning.casefold() in said):
            continue
        out.append(TechnicalAnchor(
            subject=firing.subject_vi, palace=firing.palace, meaning=meaning,
            text=TPL_TECHNICAL_ANCHOR.format(subject=firing.subject_vi, meaning=meaning),
            supporting_rule_ids=(firing.rule_id,)))
        if len(out) >= limit:
            break
    return tuple(out)


# --- §16/§17: conditions of expression ---------------------------------------------------------------


def _conditions(tensions: tuple[InterpretationTension, ...]) -> tuple[str, ...]:
    """When the constructive side shows, and when the difficult one does.

    Taken from the tension records rather than from ``conditions_vi``, and that is deliberate: a
    rule's ``conditions_vi`` is methodology ("đọc theo cung đang xét…") and answers a different
    question. A tension's two ``when`` clauses are the only place in the approved material that says
    *under what circumstances* one side of a real structural pull dominates.

    Because it is derived from a tension, it is **redundant beside one** — see :func:`_narrative`,
    which renders it only for a section that is not already showing the tension in full. Kept as a
    field regardless, so §3's ``expression_conditions`` is real and traceable rather than a slot.
    """
    out: list[str] = []
    for tension in tensions:
        detail = TENSION_DETAIL.get(tension.dimensions)  # type: ignore[arg-type]
        if detail is None:
            continue
        out.append(TPL_CONDITION_CONSTRUCTIVE.format(condition=detail.constructive_resolution_vi))
        out.append(TPL_CONDITION_DIFFICULT.format(condition=detail.when_b_vi))
        break
    return tuple(out)


# --- assembling one deep reading ----------------------------------------------------------------------


def _narrative(mechanism: str, relations, tensions, conditions, two_sided, development,
               anchors) -> tuple[str, ...]:
    """The record in the order §4–§19 ask a section to be read in.

    Mechanism first because it answers *why*; interactions next because they are what makes several
    facts one reading; tension, then conditions, then the two sides of the same structure, then how
    it matures. Technical anchors sit last so the section is never *led* by terminology — §2 allows
    the vocabulary and requires the meaning to arrive with it.

    Conditions are dropped when a tension is present, because :func:`_conditions` is derived from
    exactly that tension's own copy: rendering both puts the same two sentences on the page twice,
    a few lines apart, which reads as padding and is what §36's "depth comes from relationships, not
    word count" is warning about.
    """
    lines: list[str] = []
    if mechanism:
        lines.append(mechanism)
    lines.extend(r.text for r in relations)
    for tension in tensions:
        lines.extend(tension.lines)
    if not tensions:
        lines.extend(conditions)
    lines.extend(text for _subject, text in two_sided)
    lines.extend(d.text for d in development)
    lines.extend(a.text for a in anchors)
    return _dedupe(lines)


def for_axis(chart: dict, axis_id: str, axis=None, claim_ids_by_rule=None) -> DeepInterpretation:
    """§21–§28's quality bar for one life axis, as a record."""
    frame = ps.AXIS_FRAME.get(axis_id)
    if frame is None:
        raise KeyError(f"trục không hợp lệ: {axis_id!r}")
    if axis is None:
        axis = ps.synthesize_axis(chart, axis_id, claim_ids_by_rule)
    leads, modifiers = ps.axis_firings(chart, frame)
    # §10/§13: the resident chính tinh of each palace on this axis, bound in **before** anything is
    # derived. ``product_synthesis`` rebuilds it for the lead ordering and stops there, so without
    # this the deep layer reasons over a set with no core in it and composes a mechanism, a relation
    # and a tension out of a frame plus modifiers — for a palace that plainly has a chính tinh. A vô
    # chính diệu palace yields none and is left exactly as it was (§19).
    firings = sr.bind_domain_cores(chart, frame.palaces, leads + modifiers)
    palace_order = tuple(frame.palaces)
    on_axis = [f for f in firings if not f.palace or f.palace in palace_order] or firings
    dims = axis.dimensions or ps.ordered_dimensions(leads)

    # Tensions are detected over *every* firing the axis read, not just the on-axis ones, because
    # ``dims`` is computed the same way — and the axis's own thesis already names the tension that
    # follows from it. Restricting the detection to on-axis palaces made the thesis promise a pull
    # ("vừa nghiêng về giữ ổn định vừa nghiêng về đổi nhịp") that the deep block below it then never
    # explained, which is worse than either saying it twice or not saying it at all. Mechanism and
    # anchors stay on-axis: those answer "what is this axis about", where an off-axis factor is a
    # distraction rather than a missing half.
    tensions = build_tensions(firings, dims, frame.noun, claim_ids_by_rule)
    relations = _relations(on_axis, dims, SCOPE_AXIS, axis_id, frame.noun,
                           on_axis_palaces=palace_order, claim_ids_by_rule=claim_ids_by_rule)
    mechanism = _mechanism(on_axis, dims, frame.noun)
    conditions = _conditions(tensions)
    two_sided = _two_sided(on_axis)
    development = _development(on_axis, avoid=tuple(s for s, _t in two_sided))
    anchors = _anchors(on_axis, avoid=axis.core_theme)
    rule_ids = _dedupe(f.rule_id for f in firings)

    return DeepInterpretation(
        scope=SCOPE_AXIS, scope_id=axis_id,
        primary_thesis=axis.thesis or axis.core_theme,
        base_mechanism=mechanism,
        reinforcing_factors=axis.reinforcing,
        counterbalancing_factors=axis.counterbalancing,
        tensions=tensions,
        expression_conditions=conditions,
        constructive_expression=axis.strengths,
        difficult_expression=axis.challenges,
        development_path=development,
        technical_anchors=anchors,
        relations=relations,
        summary=axis.summary,
        two_sided=tuple(t for _s, t in two_sided),
        narrative=_narrative(mechanism, relations, tensions, conditions, two_sided, development,
                             anchors),
        dimensions=dims,
        supporting_rule_ids=rule_ids,
        supporting_claim_ids=_claim_ids(rule_ids, claim_ids_by_rule),
    )


def for_palace(chart: dict, palace: str, axis_role: str = "", reading=None,
               claim_ids_by_rule=None) -> DeepInterpretation:
    """§29 — the palace drill-down explains the *mechanism* under the axis thesis.

    It is allowed to be more technical than the axis card, so the anchors are kept, but it is still
    a reading: the mechanism and the palace's half of any tension come first.
    """
    if reading is None:
        reading = ps.synthesize_palace(chart, palace, axis_role=axis_role)
    # Same binding as :func:`for_axis`, and for the same reason — see the note there.
    firings = sr.bind_domain_cores(chart, (palace,), pi.firings_for_palace(chart, palace))
    dims = reading.dimensions or ps.ordered_dimensions(
        [f for f in firings if not sr.is_attached(f)])
    domain = ps.PALACE_FRAME.get(palace, palace)

    tensions = build_tensions(firings, dims, domain, claim_ids_by_rule, limit=2)
    relations = _relations(firings, dims, SCOPE_PALACE, palace, domain,
                           claim_ids_by_rule=claim_ids_by_rule)
    mechanism = _mechanism(firings, dims, domain)
    conditions = _conditions(tensions)
    two_sided = _two_sided(firings, limit=1)
    development = _development(firings, limit=1, avoid=tuple(s for s, _t in two_sided))
    anchors = _anchors(firings, limit=2, avoid=reading.core_theme)
    rule_ids = _dedupe(f.rule_id for f in firings)

    return DeepInterpretation(
        scope=SCOPE_PALACE, scope_id=palace,
        primary_thesis=reading.core_theme,
        base_mechanism=mechanism,
        tensions=tensions,
        expression_conditions=conditions,
        constructive_expression=reading.strengths,
        difficult_expression=reading.challenges,
        development_path=development,
        technical_anchors=anchors,
        relations=relations,
        summary=reading.summary,
        two_sided=tuple(t for _s, t in two_sided),
        narrative=_narrative(mechanism, relations, tensions, conditions, two_sided, development,
                             anchors),
        dimensions=dims,
        supporting_rule_ids=rule_ids,
        supporting_claim_ids=_claim_ids(rule_ids, claim_ids_by_rule),
    )


def for_chart(chart: dict, dims: tuple[str, ...] = (), noun: str = "lá số này",
              claim_ids_by_rule=None, limit: int = 4) -> DeepInterpretation:
    """The whole-chart record behind §21 (chân dung), §22 (cơ chế) and §24 (mâu thuẫn).

    Reads every approved firing rather than one axis's, because the portrait's job is the structure
    as a whole and a tension that lives across two axes is invisible from inside either.
    """
    firings = list(pi.evaluate(chart))
    if not dims:
        dims = ps.ordered_dimensions([f for f in firings if not sr.is_attached(f)])
    tensions = build_tensions(firings, dims, noun, claim_ids_by_rule, limit=limit)
    relations = _relations(firings, dims, SCOPE_OVERVIEW, "chart", noun,
                           claim_ids_by_rule=claim_ids_by_rule)
    mechanism = _mechanism(firings, dims, noun)
    conditions = _conditions(tensions)
    two_sided = _two_sided(firings)
    development = _development(firings, avoid=tuple(s for s, _t in two_sided))
    anchors = _anchors(firings, avoid=mechanism)
    rule_ids = _dedupe(f.rule_id for f in firings)

    return DeepInterpretation(
        scope=SCOPE_OVERVIEW, scope_id="chart",
        base_mechanism=mechanism,
        tensions=tensions,
        expression_conditions=conditions,
        development_path=development,
        technical_anchors=anchors,
        relations=relations,
        two_sided=tuple(t for _s, t in two_sided),
        narrative=_narrative(mechanism, relations, tensions, conditions, two_sided, development,
                             anchors),
        dimensions=dims,
        supporting_rule_ids=rule_ids,
        supporting_claim_ids=_claim_ids(rule_ids, claim_ids_by_rule),
    )


def for_period(chart: dict, period_dims: tuple[str, ...], natal_dims: tuple[str, ...],
               label: str, domain: str = "giai đoạn này",
               claim_ids_by_rule=None) -> DeepInterpretation:
    """§30/§32 — what the period makes louder, and the structural task that follows from it.

    ``period_dims`` are the dimensions the period's own approved firings declared and ``natal_dims``
    those of the chart. The *intersection* is the whole idea: a period does not add a tension, it
    turns up one that was already in the structure, and a tension the natal chart never declared is
    not made real by a decade landing on it.
    """
    firings = list(pi.evaluate(chart))
    shared = tuple(d for d in period_dims if d in set(natal_dims))
    tensions = build_tensions(firings, shared, domain, claim_ids_by_rule, limit=2)
    lines: list[str] = []
    for tension in tensions:
        detail = TENSION_DETAIL.get(tension.dimensions)  # type: ignore[arg-type]
        if detail is None:
            continue
        lines.append(TPL_PERIOD_LOUDER.format(theme_a=tension.side_a, theme_b=tension.side_b,
                                              likely=detail.likely_expression_vi))
        lines.append(TPL_PERIOD_TASK.format(task=detail.constructive_resolution_vi))
    rule_ids = _dedupe(t_id for t in tensions for t_id in t.supporting_rule_ids)
    return DeepInterpretation(
        scope=SCOPE_PERIOD, scope_id=label,
        tensions=tensions,
        narrative=_dedupe(lines),
        dimensions=shared,
        supporting_rule_ids=rule_ids,
        supporting_claim_ids=_claim_ids(rule_ids, claim_ids_by_rule),
    )


def _join_themes(dims, limit: int = 2) -> str:
    """Approved dimension names, joined. Never more than ``limit`` — a list is not an argument.

    Joined with a comma rather than *và* when either name already contains one, because several of
    them do: ``KNOWLEDGE`` is "chiều tri thức và phân tích", so the natural join produced "chiều tri
    thức và phân tích và độ ma sát" — a sentence a reader has to parse twice to find where the first
    name ends.
    """
    names = list(dict.fromkeys(n for n in (_theme(d) for d in dims) if n))[:limit]
    if len(names) > 1 and any(" và " in name for name in names):
        return ", ".join(names)
    return " và ".join(names)


def period_projection(period_dims: tuple[str, ...], natal_dims: tuple[str, ...], *,
                      scope_dims: tuple[str, ...] = (), span: str = "mười năm này",
                      domain: str = "") -> tuple[str, ...]:
    """What a period does to the natal chart: what it surfaces, what it leaves, where it shows.

    This is the period section's **main argument**, and until it existed there was none — a period
    reading was the natal reading of the palaces it activates, so it could only ever restate the
    chart under a new heading. See :data:`TPL_PERIOD_SURFACES` for why that happened.

    Three statements, in a fixed order, and each is a relation between two facts already on the
    record rather than a new premise:

    * ``period_dims`` — the themes the period's published reading actually led with — intersected
      with the natal chart's own is what this period brings forward, so a period can never introduce
      a tendency, and the projection can never name a different emphasis from the thesis above it;
    * the natal dimensions the period does not touch **at all** are what recedes. The denominator is
      ``scope_dims``, every dimension the period's whole activation set declares, not the two it
      leads with: a dimension the decade reaches through its tam phương has not gone quiet merely
      because it is not the headline, and saying it had would be false about the same chart;
    * the period's palace is the *domain* through which the surfaced dimension now expresses, which
      is §30's "changes expression" stated for the reader instead of only for the audit.

    An unknown palace yields no dimensions and therefore no projection, which correctly gives that
    period nothing rather than a manufactured sentence.
    """
    natal_set = set(natal_dims)
    touched = set(scope_dims) | set(period_dims)
    surfaced = [d for d in dict.fromkeys(period_dims) if d in natal_set]
    receded = [d for d in dict.fromkeys(natal_dims) if d not in touched]
    out: list[str] = []
    if surfaced:
        out.append(TPL_PERIOD_SURFACES.format(span=span, themes=_join_themes(surfaced)))
    if surfaced and receded:
        out.append(TPL_PERIOD_RECEDES.format(span=span, themes=_join_themes(receded)))
    if surfaced and domain:
        out.append(TPL_PERIOD_EXPRESSION.format(span=span, theme=_theme(surfaced[0]),
                                                domain=domain))
    return _dedupe(out)


def period_step(entries: list[dict], index: int) -> tuple[str, ...]:
    """How the period at ``index`` differs from the one before it and the one after it.

    ``entries`` is the 3.0 list — each ``{label, domain, dims}`` — so the comparison is between two
    readings, never between two palace names (§19). Where the domain moves, the movement is stated;
    where it does not, the sentence says the change is in expression rather than in area, which is
    the true answer and the one a reader cannot derive from two identical domain names.

    ``TPL_STEP_NEW_DIMS`` is the dimension-level half: what this period puts forward that the
    previous one did not. It is the difference of two intersections both already gated on the natal
    chart, so it cannot name anything the chart did not declare.
    """
    if not (0 <= index < len(entries)):
        return ()
    here = entries[index]
    domain = _clean(here.get("domain", ""))
    out: list[str] = []
    if index > 0:
        before = entries[index - 1]
        from_domain = _clean(before.get("domain", ""))
        from_label = _clean(before.get("label", ""))
        if from_label and domain and from_domain:
            out.append(TPL_STEP_FROM_SAME.format(from_label=from_label, domain=domain)
                       if from_domain == domain
                       else TPL_STEP_FROM.format(from_label=from_label, from_domain=from_domain,
                                                 domain=domain))
        new_dims = [d for d in (here.get("dims") or ()) if d not in set(before.get("dims") or ())]
        if new_dims:
            out.append(TPL_STEP_NEW_DIMS.format(themes=_join_themes(new_dims)))
    if index + 1 < len(entries):
        after = entries[index + 1]
        to_domain = _clean(after.get("domain", ""))
        to_label = _clean(after.get("label", ""))
        if to_label and to_domain and to_domain != domain:
            out.append(TPL_STEP_TO.format(to_label=to_label, to_domain=to_domain))
    return _dedupe(out)


def period_move(entries: list[dict], index: int) -> str:
    """One clause per tick on 3.0, so the timeline reads as a movement rather than a list.

    The tick already carried its own theme, which says what a period *is*. What made 3.0 a list was
    that nothing said how one tick follows from the one before it — so the reader met eight
    self-contained periods and had to assemble the trajectory themselves.
    """
    if not (0 <= index < len(entries)):
        return ""
    domain = _clean(entries[index].get("domain", ""))
    if not domain:
        return ""
    if index == 0:
        return TPL_STEP_FIRST.format(domain=domain)
    before = _clean(entries[index - 1].get("domain", ""))
    if not before:
        return TPL_STEP_FIRST.format(domain=domain)
    return (TPL_STEP_CARRY.format(domain=domain) if before == domain
            else TPL_STEP_SHIFT.format(domain=domain))


def period_trajectory(entries: list[dict]) -> tuple[str, ...]:
    """3.0 — the whole presented span as one movement, and where the reader stands in it.

    Deliberately a different statement from :func:`rhythm_arc`, which 1.5 owns: that one reads the
    three phases around now and quotes each phase's theme, this one reads the full presented span at
    the level of *area of life* only. Two scopes, two homes, no repeated sentence.

    It names the two ends and not every stop. An earlier version chained all eight domains with
    arrows, which is what a trajectory looks like in a diagram and, in Vietnamese prose made of
    eight approved multi-clause phrases, is a sentence nobody finishes — a list again, with a verb
    in front of it. Each tick carries its own step line (:func:`period_move`), so the intermediate
    stops are on the timeline where a reader can walk them.
    """
    usable = [e for e in entries if _clean(e.get("domain", ""))]
    if len(usable) < 2:
        return ()
    first = _clean(usable[0].get("domain", ""))
    last = _clean(usable[-1].get("domain", ""))
    out = [TPL_TRAJECTORY_STEADY.format(count=len(entries), first_domain=first) if first == last
           else TPL_TRAJECTORY_SPAN.format(count=len(entries), first_domain=first,
                                           last_domain=last)]
    position = next((i for i, e in enumerate(entries) if e.get("isCurrent")), -1)
    if position >= 0 and len(entries) > 1:
        out.append(TPL_TRAJECTORY_POSITION.format(position=position + 1, count=len(entries)))
    return _dedupe(out)


def year_in_period(year_dims: tuple[str, ...], period_dims: tuple[str, ...],
                   natal_dims: tuple[str, ...], *, year: int, year_domain: str = "",
                   period_domain: str = "") -> tuple[str, ...]:
    """§32, completed — the year read as a layer on the đại vận rather than beside it.

    The annual section had the decade only as a label. What it owes the reader is the relation:
    which part of what the decade already reaches this year turns up again, and which part it adds
    from the natal chart that the decade does not reach at all. Both halves are intersections with
    ``natal_dims``, so the year cannot introduce anything either — it is the third layer of
    *nguyên cục → đại vận → lưu niên* and never a horoscope of its own.

    ``period_dims`` is the decade's **whole activation scope**, not the two dimensions it leads
    with. Compared against the headline pair alone, four charts in five came back "the year does not
    continue the decade's line", because two dimensions out of twenty rarely contain another two —
    a framing that is technically true, reads as a negative verdict, and would have been the answer
    almost every year on almost every chart. Against what the decade actually touches, the split
    says something: inside the decade's territory, or outside it.

    A year whose emphasis the chart never declared yields nothing here, which is the honest answer
    and is why this returns a tuple rather than a paragraph with a fallback.
    """
    natal_set = set(natal_dims)
    period_set = set(period_dims)
    grounded = [d for d in dict.fromkeys(year_dims) if d in natal_set]
    carries = [d for d in grounded if d in period_set]
    adds = [d for d in grounded if d not in period_set]
    out: list[str] = []
    if carries:
        out.append(TPL_YEAR_CARRIES.format(year=year, themes=_join_themes(carries)))
    if adds:
        out.append((TPL_YEAR_ADDS if carries else TPL_YEAR_ADDS_ONLY).format(
            year=year, themes=_join_themes(adds)))
    if out and year_domain and period_domain and year_domain != period_domain:
        out.append(TPL_YEAR_DOMAIN.format(period_domain=period_domain, year=year,
                                          year_domain=year_domain))
    return _dedupe(out)


def rhythm_lines(entries: list[dict]) -> tuple[str, ...]:
    """§31 — compare consecutive periods by *theme*, not by palace name.

    ``entries`` is a list of ``{"label": …, "theme": …}``. A pair whose theme is unchanged is
    continuity and a pair whose theme moved is a turning point; both are stated, and neither invents
    a reason for the change.

    A theme is a **complete approved sentence**, terminal punctuation included, so it is quoted
    after a colon rather than spliced into the middle of one. Splicing produced "…trọng tâm chuyển
    từ Lĩnh vực này đang ở nhịp mở đầu, giàu khả năng nhưng chưa định hình. sang Lĩnh vực này có
    thêm nguồn lực…" — a broken sentence that no drift check can see, because every word in it is
    approved text.
    """
    out: list[str] = []
    for previous, current in zip(entries, entries[1:]):
        from_theme = _clean(previous.get("theme", ""))
        to_theme = _clean(current.get("theme", ""))
        from_label = _clean(previous.get("label", ""))
        to_label = _clean(current.get("label", ""))
        if not (from_theme and to_theme and from_label and to_label):
            continue
        if from_theme == to_theme:
            out.append(TPL_RHYTHM_CONTINUITY.format(from_label=from_label, to_label=to_label,
                                                    theme=from_theme))
        else:
            out.append(TPL_RHYTHM_SHIFT.format(from_label=from_label, to_label=to_label,
                                               from_theme=from_theme, to_theme=to_theme))
    return _dedupe(out)


def rhythm_arc(entries: list[dict], span: int = 3) -> tuple[str, ...]:
    """§24 — what changes across the run of phases around now, as an actual longitudinal synthesis.

    ``entries`` is the same list :func:`rhythm_lines` reads, each carrying ``label``, ``theme`` and —
    added for this — ``domain``, the area of life that phase is centred on, plus ``isCurrent``. The
    window is the current phase plus the one either side, which on the reference chart is the
    23–32 → 33–42 → 43–52 the brief names and on any other chart is whatever three phases actually
    surround now.

    1.5 previously carried the number of periods, the current one and metadata — all true, and none
    of it an answer to "what changes across these phases". This states the movement: the head names
    the three phases and the domain each is centred on, and each phase then quotes its own approved
    theme after a colon, for the reason :func:`rhythm_lines` gives — a theme is a complete sentence
    and splicing it into the middle of another one produces prose no drift check can see is broken.

    Nothing is inferred about *why* a phase changes. That would be prediction, not reading.
    """
    usable = [e for e in entries if _clean(e.get("label", "")) and _clean(e.get("theme", ""))]
    if len(usable) < 2:
        return ()
    current_index = next((i for i, e in enumerate(usable) if e.get("isCurrent")), 0)
    half = max(1, span // 2)
    start = max(0, min(current_index - half, len(usable) - span))
    window = usable[max(0, start):max(0, start) + span]
    if len(window) < 2:
        return ()

    labels = " → ".join(_clean(e.get("label", "")) for e in window)
    named = [d for d in (_clean(e.get("domain", "")) for e in window) if d]
    out: list[str] = []
    if named and len(set(named)) == 1:
        out.append(TPL_RHYTHM_ARC_STEADY.format(labels=labels, domains=named[0]))
    elif named:
        # Consecutive duplicates collapse, so the head reads as a movement rather than a list that
        # names the same place twice in a row.
        ordered: list[str] = []
        for domain in named:
            if not ordered or ordered[-1] != domain:
                ordered.append(domain)
        out.append(TPL_RHYTHM_ARC.format(labels=labels, domains=" → ".join(ordered)))
    for entry in window:
        domain = _clean(entry.get("domain", ""))
        if not domain:
            continue
        out.append(TPL_RHYTHM_ARC_PHASE.format(
            label=_clean(entry.get("label", "")), domain=domain,
            theme=_clean(entry.get("theme", ""))))
    return _dedupe(out)


