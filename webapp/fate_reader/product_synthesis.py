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

from . import domain_projection as dp
from . import product_interpretation as pi
from . import synthesis_roles as sr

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


#: Scopes that **frame a domain** rather than say anything about *this* chart.
#:
#: A ``PALACE_DOMAIN`` rule answers "what is cung Quan Lộc about?". Every chart with that palace —
#: which is every chart — gets the identical sentence, so it is definitionally the least specific
#: input an axis has. It is still needed: it is where the domain's vocabulary and the palace's
#: ``about`` line come from. What it may not do is **lead**, because a reading led by the one fact
#: that is true of everybody reads as methodology no matter how well the rest is composed.
#:
#: This was not theoretical. :data:`AXIS_FRAMES` orders an axis's palaces, and the lead key sorted by
#: that order *before* scope specificity — so the career axis, whose Quan Lộc holds no chính tinh,
#: opened on ``PR_PALACE_QUAN_LOC_v1`` and told the reader "phần này cho thấy cách đương số làm
#: việc…", which is §8's rejected sentence verbatim. Meanwhile the self axis, whose Mệnh *does* hold
#: chính tinh, opened on Vũ Khúc + Thiên Phủ and read specifically. The difference between the two
#: was never the composition — it was which rule got to speak first.
FRAME_SCOPES: frozenset = frozenset({pi.SCOPE_PALACE_DOMAIN})


def _is_frame(firing: pi.Firing) -> bool:
    """True when this firing describes the *domain* rather than this chart's occupancy of it."""
    return firing.scope in FRAME_SCOPES


def is_frame_firing(firing: pi.Firing) -> bool:
    """:func:`_is_frame`, as a supported name.

    :mod:`fate_reader.deep_interpretation` has to make the same distinction this module does — a
    palace-domain rule frames a domain and may not be read as evidence about *this* chart — and a
    second implementation of it there would be a second answer to the same question. Exported rather
    than reached into so the predicate has one owner.
    """
    return _is_frame(firing)


# --- Methodology, and why it may never reach a reading ---------------------------------------------
#
# §24 of the content brief rejects "Mục này đọc…", "Hệ thống sử dụng…", "Đọc theo cung đang xét…" and
# their relatives from a *user* reading. They are not wrong and they are not noise — they are how the
# engine explains its own reading discipline, and they belong to the technical evidence.
#
# They reach a reader through one specific route, which is worth naming because it is invisible from
# the call site: a rule's ``conditions_vi`` is *entirely* made of them ("Sao ở Quan Lộc cho biết…",
# "Đọc theo cung đang xét, không phải là đánh giá tốt xấu cho cả lá số."), and both the axis node and
# the palace node rendered that field straight into the page. The result was a "Mâu thuẫn / điều kiện
# biểu hiện" block whose last four bullets were a lecture on how to read a palace.
#
# The predicate is a filter and never a rewriter: a sentence it matches is dropped from prose and
# kept in the synthesis record, so nothing is lost and the evidence view can still show it.

_METHODOLOGY_MARKERS: tuple[str, ...] = (
    "phần này cho thấy",       # a palace-domain frame introducing itself
    "mục này",
    "đọc theo cung",
    "đọc kèm",
    "đọc cùng các phần khác",
    "cho biết cách",
    "cho biết kiểu",
    "cho biết đương số",
    "cho biết phong cách",
    "hệ thống sử dụng",
    "bộ quy tắc",
    "dữ kiện đã duyệt",
    "khung phụ thuộc",
    "là yếu tố điều chỉnh",
    "đây là quan hệ nền",
    "là chiều biểu hiện, không phải",
    "không phải một sự việc",
    "không phải là đánh giá tốt xấu",
    "không phải một phán định",
) + dp.METHODOLOGY_EXTRA


def is_methodology(text: str) -> bool:
    """True when a sentence explains *how the reading is made* rather than what the chart says.

    Deliberately a substring test over a closed list rather than anything cleverer. The alternative —
    a heuristic on sentence shape — fails in the direction that costs the most: it would eventually
    drop a real interpretation, and a reading silently missing its conclusion is far worse than one
    carrying a spare line of methodology.

    The list is extended by :data:`fate_reader.domain_projection.METHODOLOGY_EXTRA`, which carries
    the shape this one missed: an instruction to the *reader* wearing a risk's clothes. "Cần đọc kỹ
    cung xung chiếu và sao mượn thì mới thấy rõ nội dung" sat in **CẦN LƯU Ý** on the health card —
    a slot that promises something to watch out for in your life and delivered a note on how to read
    a chart. None of the markers here match it, because they all look for a sentence introducing the
    section rather than one addressing the reader.
    """
    low = (text or "").strip().casefold()
    if not low:
        return False
    return any(marker in low for marker in _METHODOLOGY_MARKERS)


def _readable(items) -> tuple[str, ...]:
    """``items`` with methodology removed, order and wording otherwise untouched."""
    return _dedupe(t for t in items if t and not is_methodology(t))


# --- Domain projection: the same meaning, in the vocabulary of the question being asked ---------------
#
# :mod:`fate_reader.domain_projection` owns the contract; this is the seam it is applied at. The one
# fact that makes the seam correct is a property of the corpus rather than of this module:
#
#   A rule that declares ``topic_ids`` wrote its sentences **for** that topic. A rule that declares
#   none — Tràng Sinh, Tứ Hóa, Tuần/Triệt, vô chính diệu — is *palace-scoped*, wrote them in a
#   placeholder voice ("…trong lĩnh vực này"), and cannot know which domain it will be read into.
#
# So the second kind, and only the second kind, is projected. The first stays verbatim, which keeps
# §15's "synthesis may combine and may not invent" exactly as strict as it was: nothing that was
# written for a domain is rewritten, and nothing that was written for no domain reaches a reader
# without being given one.


def _rule_axes(rule) -> set[str]:
    """The axes a rule's own topics belong to. Empty when the rule declared no topic."""
    return {dp.AXIS_FOR_TOPIC.get(t, "") for t in tuple(rule.topic_ids)} - {""}


def _is_domain_agnostic(firing: pi.Firing, axis_id: str = "") -> bool:
    """True when this firing's wording carries no domain **of the axis now reading it**.

    Two cases, and conflating them is what put personality sentences on the health card.

    A rule that declared *no* topic wrote a placeholder and has always been projected. A rule that
    declared one wrote its sentence *for* that topic — so it is passed through verbatim, which is
    right for as long as the rule is only ever read inside its own topic. That assumption stopped
    holding when :func:`fate_reader.synthesis_roles.domain_core_firings` began rebuilding
    ``PR_STAR_AT_MENH_*`` at non-Mệnh palaces so every domain could see its resident structure. The
    rebuild is correct; what was missed is that the sentence then arrives in an axis nobody wrote it
    for, and the verbatim short-circuit published it there unchanged — *"Giao tiếp linh hoạt, dễ tạo
    quan hệ rộng"* under **2.5 Sức khỏe**.

    So the question is not "did this rule declare a topic" but "is this rule speaking inside its own
    domain **here**". Off its own axis it is treated exactly like a placeholder rule: the projection
    layer must give it this domain, or it is withheld.
    """
    axes = _rule_axes(firing.rule)
    if not axes:
        return True
    return bool(axis_id) and axis_id not in axes


def _project(texts, firing: pi.Firing, axis_id: str, sink: list | None = None) -> tuple[str, ...]:
    """Project one firing's expressions into ``axis_id``, recording the projection in ``sink``."""
    cross_axis = bool(_rule_axes(firing.rule)) and _is_domain_agnostic(firing, axis_id)
    kept, record = dp.project_expressions(
        texts, axis_id,
        domain_agnostic=_is_domain_agnostic(firing, axis_id),
        source=firing.rule_id,
        rule_id=firing.rule_id,
        dimensions=tuple(firing.rule.dimensions),
        methodology_test=is_methodology,
        require_domain=cross_axis,
    )
    if record is not None and sink is not None:
        sink.append(record)
    return kept


def _project_one(text: str, firing: pi.Firing, axis_id: str) -> str:
    """One sentence, projected. "" when the domain withholds it.

    Deliberately **without** ``require_domain``, unlike :func:`_project`. This path carries the core
    identity — ``user_summary_vi`` and ``luan_giai_vi`` — and an identity is a statement about the
    *structure*, which is the same structure whichever domain is reading it; that is the same
    argument that lets a chính tinh's độ sáng travel with it into every palace. Requiring a domain
    here withheld the thesis of any palace whose resident core had no translation, and a section with
    no identity at all is a worse answer than one whose identity is stated in general terms.

    The expression halves are the opposite case and are gated: they say what the structure *looks
    like here*, so a sentence written for another domain is simply wrong in this one.
    """
    rendered, _kind = dp.project_sentence(
        text, axis_id, domain_agnostic=_is_domain_agnostic(firing, axis_id),
        dimensions=tuple(firing.rule.dimensions), methodology_test=is_methodology)
    return rendered or ""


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


def _clean_sentence(text: str) -> str:
    """One approved sentence, whitespace-normalised. Never rewritten — only trimmed."""
    return " ".join((text or "").split())


def _lower_first(text: str) -> str:
    """An approved sentence lowercased at its first letter, for use after a colon.

    The only edit any of this makes to approved wording, and it is deliberately the smallest one
    that exists: a sentence embedded after "Cách biểu hiện có điều kiện:" reads as a fragment, and
    capitalising mid-clause is the tell that a list was pasted rather than a sentence written.

    It leaves a **proper noun** alone, which it did not have to before the projection layer existed:
    a health sentence may now open on the palace it is about, and "tật Ách vô chính diệu" is a typo
    rather than a fragment. Two capitalised words in a row is what a Vietnamese palace name looks
    like — Tật Ách, Phúc Đức, Quan Lộc, Thiên Di — and no approved sentence starts with two ordinary
    capitalised words, so the test is both sufficient and cheap.
    """
    text = _clean_sentence(text)
    if not text:
        return text
    words = text.split(" ", 2)
    if len(words) >= 2 and words[0][:1].isupper() and words[1][:1].isupper():
        return text
    return text[:1].lower() + text[1:]


def _ordered_dimensions(firings: list[pi.Firing], key=None) -> tuple[str, ...]:
    """Dimensions this topic's inputs declared, most specific input first, then by frequency.

    Order matters because ``core_theme`` names the first two, and "most specific input first" is
    what stops every topic on every chart opening with *nhịp phát triển* — which is what happens
    when the chart-wide Âm Dương rule is allowed to lead.

    ``key`` lets an axis order its inputs the same way it orders its lead — substance before frame,
    on-axis before off-axis. Without it the theme is named by whichever rule sorts first on scope
    alone, which for an axis is a ``PALACE_DOMAIN`` frame: the career axis was announced as being
    about *sức chủ động và phong cách làm việc* by the Quan Lộc frame rule, i.e. by a sentence that
    is identical on every chart ever built. Same closed vocabulary either way; only the evidence
    that gets to vote changes.
    """
    counts: dict[str, int] = {}
    first_seen: dict[str, int] = {}
    for index, firing in enumerate(sorted(firings, key=key or _priority)):
        for dim in firing.rule.dimensions:
            counts[dim] = counts.get(dim, 0) + 1
            first_seen.setdefault(dim, index)
    return tuple(sorted(counts, key=lambda d: (first_seen[d], -counts[d], d)))


def ordered_dimensions(firings: list[pi.Firing], key=None) -> tuple[str, ...]:
    """:func:`_ordered_dimensions`, as a supported name for :mod:`fate_reader.deep_interpretation`.

    The deep layer names a mechanism from the dimensions a scope declared, and it must order them
    exactly as the synthesis does or a section's mechanism would be about a different pair of
    dimensions than its own thesis.
    """
    return _ordered_dimensions(firings, key)


def synthesize_topic(chart: dict, topic_id: str,
                     claim_ids_by_rule: dict[str, tuple[str, ...]] | None = None
                     ) -> TopicInterpretation:
    """One topic's product reading, from the product rules this chart fired.

    ``claim_ids_by_rule`` maps a rule id to the claim ids that carried it, so the synthesis can cite
    claims rather than only rules. It is optional because the synthesis is meaningful without the
    claim layer — the audit tools call it directly on a chart — but when the caller has the claim
    set, §15's traceability is recorded in the object rather than reconstructed later.
    """
    firings = [f for f in pi.firings_for_topic(chart, topic_id) if not sr.is_attached(f)]
    modifiers = [f for f in pi.firings_for_topic(chart, topic_id) if sr.is_attached(f)]
    frame = TOPIC_FRAME.get(topic_id, {"noun": topic_id, "lead": topic_id, "asks": ()})

    if not firings:
        return TopicInterpretation(
            topic_id=topic_id, input_interpretation_claim_ids=(), core_theme="", strengths=(),
            challenges=(), conditions=(), practical_expression=(), summary="", summary_lines=())

    ordered = sorted(firings, key=lambda f: (_priority(f), f.rule_id, f.palace))
    lead = ordered[0]
    dims = _ordered_dimensions(firings)
    # A topic reads in the vocabulary of the axis it belongs to, for the same reason the axis does:
    # a Tràng Sinh stage landing on Tật Ách has no idea it is answering a health question.
    axis_id = dp.AXIS_FOR_TOPIC.get(topic_id, "")

    theme_bits = [t for t in (dp.theme_for(d, axis_id, DIMENSION_THEME) for d in dims[:2]) if t]
    core_theme = (
        f"{frame['lead']}, lá số của bạn nói nhiều nhất về {' và '.join(theme_bits)}."
        if theme_bits else f"{frame['lead']}, đây là phần nói về {frame['noun']}."
    )
    core_theme += " " + _project_one(lead.rule.luan_giai_vi, lead, axis_id)

    strengths = _dedupe(s for f in ordered
                        for s in _project(f.rule.positive_expression_vi, f, axis_id))
    challenges = _dedupe(c for f in ordered
                         for c in _project(f.rule.risk_expression_vi, f, axis_id))
    # A modifier contributes only its framing and its own two halves — it never leads and never
    # supplies the theme, because it has no tendency of its own to be the theme of.
    strengths += _dedupe(s for f in modifiers
                         for s in _project(f.rule.positive_expression_vi, f, axis_id))
    challenges += _dedupe(c for f in modifiers
                          for c in _project(f.rule.risk_expression_vi, f, axis_id))
    conditions = _dedupe(c for f in (ordered + modifiers) for c in f.rule.conditions_vi)

    practical = _dedupe(dp.practice_for(d, axis_id, DIMENSION_PRACTICE) for d in dims)

    summary_lines = _dedupe(_project_one(f.rule.user_summary_vi, f, axis_id) for f in ordered[:2])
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
    #: §22's counterbalance record, and §5's conditions of expression, at period scope. A decade that
    #: holds two opposed pulls is the most useful thing a period reading can say, and flattening it
    #: to whichever pull sorted first is the failure §22 names.
    tensions: tuple[str, ...] = ()
    conditions_of_expression: tuple[str, ...] = ()
    #: §25's period contract, the same shape the axis and palace readings carry. ``domain_palace`` is
    #: the palace the period is centred on — question A of "which domain, what is natally there,
    #: what modifies it" — and ``base_structure`` is what that palace actually holds.
    domain_palace: str = ""
    base_structure: str = ""
    structural_embedding: str = ""
    lead_role: str = ""
    lead_reason: str = ""
    dimensions: tuple[str, ...] = ()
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
            "tensions": list(self.tensions),
            "conditionsOfExpression": list(self.conditions_of_expression),
            "domainPalace": self.domain_palace,
            "baseStructure": self.base_structure,
            "structuralEmbedding": self.structural_embedding,
            "leadRole": self.lead_role,
            "leadReason": self.lead_reason,
            "dimensions": list(self.dimensions),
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
               if f.palace in palaces and not sr.is_attached(f)]
    modifiers = [f for f in pi.evaluate(chart)
                 if f.palace in palaces and sr.is_attached(f)]
    if not firings:
        return PeriodInterpretation(period_kind=period_kind, label=label, core_theme="",
                                    emphasised_areas=palaces, strengths=(), challenges=(),
                                    navigation=(), summary="")

    # §25: the period hierarchy, in the brief's own order — (A) which domain is this period centred
    # on, (B) what natal structure is there, (C) what else participates, (D) what modifies it,
    # (E) the resulting life-phase thesis. The caller passes the activated palaces with the centred
    # one first, straight off the engine's ``PeriodRef``, so (A) is read rather than derived.
    #
    # (B) was missing entirely and is the same defect the palace readings had: the engine emits a
    # per-star firing only for Mệnh, so a decade running on Điền Trạch had no ``DOMAIN_CORE`` among
    # its inputs and the reading opened on whatever Tứ Hóa or Tràng Sinh stage sorted first — §26's
    # rejected "Hóa khí này đưa thêm ma sát…" before the reader knows what area of life is being
    # modified. Rebuilding the resident core from the same approved content Mệnh uses gives the
    # period a domain to lead with; a vô chính diệu palace yields none and is left as it was.
    domain_palace = next((p for p in palaces if p), "")
    if not any(sr.is_domain_core(f) for f in firings):
        existing = {(f.rule_id, f.palace) for f in firings}
        rebuilt = [f for palace in palaces
                   for f in sr.domain_core_firings(chart, palace)
                   if (f.rule_id, f.palace) not in existing]
        if rebuilt:
            firings = rebuilt + firings

    # Palace order is the period's own — the centred palace first — so a core sitting on a
    # participating palace can never outrank the core of the palace the decade is actually about.
    palace_order = {palace: index for index, palace in enumerate(palaces)}

    def _period_key(firing: pi.Firing) -> tuple:
        return (1 if _is_frame(firing) else 0,
                0 if sr.is_core(firing) else 1,
                0 if sr.is_domain_core(firing) else 1,
                palace_order.get(firing.palace, len(palace_order)),
                _priority(firing), firing.rule_id, firing.palace)

    ordered = sorted(firings, key=_period_key)
    substantive = [f for f in ordered if not _is_frame(f)]
    core_leads = bool(ordered) and sr.is_core(ordered[0])
    composed_cores = core_leads and any(sr.is_domain_core(f) for f in substantive) \
        and any(sr.is_structural_core(f) for f in substantive)
    dims = _ordered_dimensions(firings, key=_period_key)
    theme_bits = [DIMENSION_THEME[d] for d in dims[:2] if d in DIMENSION_THEME]
    lead_in = _PERIOD_LEAD.get(period_kind, label)

    # §26: what this period is fundamentally about **in life terms**, before any modifier and before
    # the dimension vocabulary. The words are :data:`PALACE_FRAME`'s existing purpose copy — the same
    # sentence the palace's own card uses — so this names the area of life without inventing a second
    # answer to "what is Điền Trạch about".
    domain_frame = PALACE_FRAME.get(domain_palace, "")
    core_theme = (
        TPL_PERIOD_DOMAIN.format(lead_in=lead_in, frame=domain_frame) if domain_frame
        else ""
    )
    core_theme = (core_theme + " " if core_theme else "") + (
        (TPL_PERIOD_DIMENSIONS.format(themes=" và ".join(theme_bits)) if core_theme
         else f"{lead_in} nghiêng về {' và '.join(theme_bits)}.") if theme_bits
        else f"{lead_in} được đọc theo các cung được kích hoạt."
    )

    # §17–§21: a period must be a *life-phase interpretation*, not a list of activated palaces. The
    # activated palaces are the input, and the previous reading led on their domain frames — which is
    # how "giai đoạn này kích hoạt Thiên Di, Phu Thê…" became the reading rather than its evidence.
    # Leading on what is actually *in* those palaces on this chart turns the same inputs into a
    # statement about the decade.
    #
    # DOMAIN FIRST, MODIFIER SECOND (§25): once a core leads, a Tràng Sinh stage or a Tứ Hóa is a
    # condition on that structure rather than a phase-tendency of its own, so it is pulled out of the
    # body and attached below — exactly as it is on an axis and a palace.
    body = list(substantive or ordered)
    demoted: list[pi.Firing] = []
    if core_leads:
        demoted = [f for f in body[1:] if sr.is_timing_or_transformation(f)]
        body = [body[0]] + [f for f in body[1:] if not sr.is_timing_or_transformation(f)]
    if composed_cores:
        body = body[:1] + [f for f in body[1:] if sr.is_structural_core(f)] + \
               [f for f in body[1:] if not sr.is_structural_core(f)]
    phase_lines: list[str] = []
    for firing in body[:3]:
        text = _clean_sentence(firing.rule.user_summary_vi)
        if text and text not in phase_lines and not is_methodology(text):
            phase_lines.append(text)
    modifier_meanings = _readable(f.rule.user_summary_vi for f in (demoted + list(modifiers)))
    if modifier_meanings:
        phase_lines.append(TPL_MODIFIER_CONDITION.format(meaning=modifier_meanings[0]))
    tension_lines = _tensions(dims)
    if tension_lines:
        phase_lines.append(tension_lines[0])
    core_theme += " " + (" ".join(phase_lines) if phase_lines
                         else _clean_sentence(ordered[0].rule.luan_giai_vi))

    strengths = _dedupe([s for f in substantive for s in f.rule.positive_expression_vi]
                        + [s for f in ordered if _is_frame(f)
                           for s in f.rule.positive_expression_vi])
    challenges = _dedupe([c for f in substantive + modifiers for c in f.rule.risk_expression_vi]
                         + [c for f in ordered if _is_frame(f)
                            for c in f.rule.risk_expression_vi])
    navigation = _dedupe(DIMENSION_PRACTICE[d] for d in dims if d in DIMENSION_PRACTICE)

    summaries = _readable(f.rule.user_summary_vi for f in (body or substantive or ordered)[:2])
    rule_ids = tuple(dict.fromkeys(f.rule_id for f in ordered + modifiers))
    claim_ids: tuple[str, ...] = ()
    if claim_ids_by_rule:
        claim_ids = _dedupe(cid for rid in rule_ids for cid in claim_ids_by_rule.get(rid, ()))

    lead_role = sr.COMPOSED_CORE if composed_cores else sr.role_for(ordered[0])
    if composed_cores:
        lead_reason = sr.LEAD_REASON_COMPOSED_CORES
    elif core_leads:
        lead_reason = sr.LEAD_REASON_RESIDENT_CORE
    elif sr.is_vcd(chart, domain_palace):
        lead_reason = sr.LEAD_REASON_VCD
    else:
        lead_reason = sr.LEAD_REASON_NO_CORE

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
        tensions=tension_lines,
        conditions_of_expression=modifier_meanings,
        domain_palace=domain_palace,
        base_structure=sr.base_structure(chart, domain_palace),
        structural_embedding=sr.structural_embedding(substantive),
        lead_role=lead_role,
        lead_reason=lead_reason,
        dimensions=dims,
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


#: The five life axes. Defined by :mod:`fate_reader.domain_projection`, which owns each axis's domain
#: contract — the question it asks and the vocabulary it may answer in — and re-exported here so
#: ``ps.AXIS_HEALTH`` keeps resolving for every caller that already uses it. One definition, two
#: names, and no way for the contract and the frame to disagree about which axes exist.
AXIS_SELF = dp.AXIS_SELF
AXIS_CAREER = dp.AXIS_CAREER
AXIS_WEALTH = dp.AXIS_WEALTH
AXIS_FAMILY = dp.AXIS_FAMILY
AXIS_HEALTH = dp.AXIS_HEALTH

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
    #: §5's required synthesis logic, as data. The brief asks for it to *exist* whether or not every
    #: label is shown, and that is the point: a reading whose base tendency, reinforcement,
    #: counterbalance and conditions cannot be named separately has not synthesised anything, however
    #: well the paragraph reads. Auditing prose is guesswork; auditing these is arithmetic.
    base_tendency: str = ""
    thesis: str = ""
    reinforcing: tuple[str, ...] = ()
    counterbalancing: tuple[str, ...] = ()
    conditions_of_expression: tuple[str, ...] = ()
    #: §11's base-thesis contract, as data. ``base_structure`` names the resident structure the
    #: thesis is built on (a factual "what is actually here" line, never user prose);
    #: ``structural_embedding`` names the chart-structural facts that say how central that domain is
    #: in the life — a different question, so it is a different field rather than a competitor for
    #: the same one; ``lead_role`` is the semantic role of the factor that led (see :mod:
    #: `fate_reader.synthesis_roles`), or ``COMPOSED_CORE`` when both cores were composed; and
    #: ``lead_reason`` is the named justification §10/§38 require whenever a modifier leads a section.
    base_structure: str = ""
    structural_embedding: str = ""
    lead_role: str = ""
    lead_reason: str = ""
    strength: str = ""
    watch_out: str = ""
    #: The subjects that were weighed but did not reach the prose, and why nothing is lost by that:
    #: they remain here and in the technical evidence. §15's "CONSIDERED does not require each term
    #: to appear in prose" is only honest if what was considered is recoverable.
    deferred_subjects: tuple[str, ...] = ()
    input_rule_ids: tuple[str, ...] = ()
    input_interpretation_claim_ids: tuple[str, ...] = ()
    dimensions: tuple[str, ...] = ()
    topic_ids: tuple[str, ...] = ()
    palaces: tuple[str, ...] = ()
    #: §19's traceability for the *translation*, not only for the interpretation. Each record says
    #: which approved meaning was read into this domain, which dimensions licensed it, which were
    #: excluded, and what came out — so "the health card says something about energy rather than
    #: about money" is auditable rather than a matter of reading the paragraph and agreeing.
    projections: tuple[dp.DomainInterpretationProjection, ...] = ()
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
            "baseTendency": self.base_tendency,
            "thesis": self.thesis,
            "reinforcing": list(self.reinforcing),
            "counterbalancing": list(self.counterbalancing),
            "conditionsOfExpression": list(self.conditions_of_expression),
            "baseStructure": self.base_structure,
            "structuralEmbedding": self.structural_embedding,
            "leadRole": self.lead_role,
            "leadReason": self.lead_reason,
            "strength": self.strength,
            "watchOut": self.watch_out,
            "deferredSubjects": list(self.deferred_subjects),
            "inputRuleIds": list(self.input_rule_ids),
            "inputInterpretationClaimIds": list(self.input_interpretation_claim_ids),
            "dimensions": list(self.dimensions),
            "topicIds": list(self.topic_ids),
            "palaces": list(self.palaces),
            "projections": [p.to_dict() for p in self.projections],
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
    #: §11's base-thesis contract for a palace drill-down. Same meaning as on
    #: :class:`AxisInterpretation`: the resident structure the reading is built on, the structural
    #: facts that say how central it is, the role of the leading factor, and the named justification
    #: when a modifier leads.
    base_structure: str = ""
    structural_embedding: str = ""
    lead_role: str = ""
    lead_reason: str = ""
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
            "baseStructure": self.base_structure,
            "structuralEmbedding": self.structural_embedding,
            "leadRole": self.lead_role,
            "leadReason": self.lead_reason,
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


# --- Integration: how two approved facts are allowed to become one conclusion ------------------------
#
# §4 of the content brief is the whole of this section: *integration is not concatenation*. "Sao A
# nghĩa là X. Sao B nghĩa là Y. Triệt nghĩa là Z." is three approved facts and no reading, and it is
# what a deduplicated union of ``positive_expression_vi`` produces by construction — which is exactly
# what the axis reading was before this.
#
# The temptation is to fix it by writing better prose per chart. That is forbidden here for a good
# reason (a synthesis that may write cannot be checked), so integration is done the only other way
# available: **by stating the relationship between two approved facts, in a closed vocabulary, and
# only when the chart itself declared that relationship.**
#
# Two relationships are licensed, and they are the two the brief names:
#
# * **reinforcement** — two on-axis factors declared the *same* dimension, so the axis says one thing
#   twice from two directions. That is a stronger signal than either alone and the reader should be
#   told so, naming both sources.
# * **counterbalance** — the chart declared both halves of an :data:`OPPOSED_DIMENSIONS` pair. §22 is
#   emphatic that this is more useful than picking a winner, so nothing here collapses it.
#
# A modifier gets a third treatment, and it is the one §4 asks for directly: it does not get its own
# paragraph, it gets a **clause attached to the base tendency**, so it reads as a condition on how
# that tendency expresses rather than as another item in a list.
#
# All three are declared templates. That is not decoration: :func:`fate_reader.reading_v2.
# structural_patterns` publishes them, and check 48/59 fails on any composed sentence that is neither
# approved text nor one of them — so a future edit cannot quietly widen what synthesis may say.
TPL_REINFORCED = "Hai phần của trục này chỉ cùng một hướng — {theme} — qua {subjects}."
TPL_MODIFIER_CONDITION = "Cách biểu hiện có điều kiện: {meaning}"
TPL_PALACE_CONTRIBUTION = "Trong trục này, {palace} là {role}."
#: §26 — what a period is fundamentally about, in life terms, before any modifier touches it. The
#: ``{frame}`` is :data:`PALACE_FRAME`'s existing purpose copy for the palace the period is centred
#: on, so this states the area of life without becoming a second answer to what that palace covers.
TPL_PERIOD_DOMAIN = "{lead_in} xoay quanh {frame}."
#: The dimension headline once :data:`TPL_PERIOD_DOMAIN` has already named the period. Saying
#: "Giai đoạn hiện tại" twice in consecutive sentences reads as a stutter, and §32 asks a better
#: hierarchy to make the reading shorter rather than longer.
TPL_PERIOD_DIMENSIONS = "Trọng tâm nghiêng về {themes}."

#: The suffix :func:`synthesize_axis` puts on a palace role so it reads correctly as a caption
#: beneath the axis ("phần sức chủ động của trục này"). Inside :data:`TPL_PALACE_CONTRIBUTION` the
#: axis has already been named, so the suffix is stripped rather than said twice.
_ROLE_SUFFIX = " của trục này"

#: Every sentence this module composes rather than quotes. Published so the drift check can assert
#: the complement — see :func:`fate_reader.reading_v2.structural_patterns`.
SYNTHESIS_TEMPLATES: tuple[str, ...] = (
    TPL_REINFORCED, TPL_MODIFIER_CONDITION, TPL_PALACE_CONTRIBUTION, TPL_PERIOD_DOMAIN,
    TPL_PERIOD_DIMENSIONS,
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
        (modifiers if sr.is_attached(firing) else leads).append(firing)
    return leads, modifiers


def _tensions(dims: tuple[str, ...]) -> tuple[str, ...]:
    present = set(dims)
    return tuple(text for a, b, text in OPPOSED_DIMENSIONS if a in present and b in present)


def axis_firings(chart: dict, frame: AxisFrame) -> tuple[list[pi.Firing], list[pi.Firing]]:
    """:func:`_axis_firings`, as a supported name.

    The deep layer reads exactly the firings the axis read — if it re-derived them it could explain
    a mechanism built from evidence the axis itself never saw, which is the one way a "deeper"
    reading can end up saying something the reading above it does not.
    """
    return _axis_firings(chart, frame)


def _counterbalanced_dims(dims: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    present = set(dims)
    return tuple((a, b) for a, b, _ in OPPOSED_DIMENSIONS if a in present and b in present)


def tensions_for_dimensions(tensions: tuple[str, ...], dims) -> tuple[str, ...]:
    """Those of ``tensions`` whose opposed pair touches ``dims``.

    Lets an axis pass its counterbalances down to the palaces that actually produce one of the two
    pulls, so a drill-down explains its half of the tension rather than repeating the axis's. A
    palace that declared neither dimension is given nothing, which is the point — a tension shown
    everywhere means nothing anywhere.
    """
    present = set(dims or ())
    keep: list[str] = []
    for a, b, text in OPPOSED_DIMENSIONS:
        if text in (tensions or ()) and (a in present or b in present):
            keep.append(text)
    return tuple(keep)


def _reinforcement(base: pi.Firing, others: list[pi.Firing]) -> tuple[str, tuple[str, ...]]:
    """The dimension the base tendency is said *twice* over, and who says it.

    Reinforcement is only claimed when two distinct on-axis inputs declared the same dimension, so a
    chart whose factors happen to point in different directions is never told they agree. Returns the
    dimension and the subjects, or ``("", ())`` when nothing genuinely reinforces.
    """
    base_dims = tuple(base.rule.dimensions)
    for dim in base_dims:
        agreeing = [f for f in others if dim in f.rule.dimensions and f.rule_id != base.rule_id]
        if agreeing:
            subjects = _dedupe([base.subject_vi] + [f.subject_vi for f in agreeing])
            return dim, subjects[:3]
    return "", ()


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
    # with two additions an axis needs and a topic does not.
    #
    # The first is the brief's own palace order, so the wealth axis leads on Tài Bạch rather than on
    # whichever rule happened to sort first, and a firing from a palace **this axis does not read**
    # is ranked last — without it the career axis opened on Huynh Đệ, a real approved firing that
    # reaches the axis through the SOCIAL topic, and a sentence about siblings is not an answer to
    # "how do you work?".
    #
    # The second is :data:`FRAME_SCOPES`, and it sorts **before** palace order rather than after.
    # That ordering is the whole correction: a palace-domain rule is the most on-axis input there is
    # and also the least informative, so any key that consults position before specificity hands the
    # thesis to the one sentence every chart shares. Reading it the other way round means the career
    # axis now opens on what is actually at Quan Lộc on *this* chart.
    palace_order = {palace: index for index, palace in enumerate(frame.palaces)}

    def _lead_key(firing: pi.Firing) -> tuple:
        on_axis = 0 if (not firing.palace or firing.palace in palace_order) else 1
        # §10/§13: within the on-axis inputs a resident domain core outranks a modifier regardless of
        # which palace it sits in — the career axis's Tử Vi at Quan Lộc and the wealth axis's core at
        # Điền Trạch both lead over a Tràng Sinh stage that merely happens to sit on an earlier palace.
        # Palace order still breaks ties within the cores and within the non-cores, so "wealth opens
        # on Tài Bạch" holds whenever Tài Bạch itself carries the core.
        #
        # ``core_order`` sorts the domain core ahead of the structural core *inside* the core band.
        # That is not a precedence between rival leads — both are kept, and neither can displace the
        # other — it is the composition order the two roles imply: the identity says what the
        # domain's mechanism is, and the embedding then says how central that mechanism is in the
        # life. Stated the other way round the reader is told how important something is before
        # being told what it is. Without this the order fell out of palace position, so an embedding
        # on an earlier palace silently became the thesis of a domain defined somewhere else.
        core_rank = 0 if sr.is_core(firing) else 1
        core_order = 0 if sr.is_domain_core(firing) else 1
        return (1 if _is_frame(firing) else 0, on_axis, core_rank, core_order,
                palace_order.get(firing.palace, len(palace_order)), _priority(firing),
                firing.rule_id)

    # --- §10/§13: a resident domain core outranks a modifier that would otherwise lead ------------
    #
    # The engine emits a per-star firing only for Mệnh, so a non-Mệnh palace's resident chính tinh
    # structure is invisible here and a Tràng Sinh stage (Suy tại Quan Lộc) or a Tứ Hóa was leading
    # the thesis while the structure that *defines* the domain barely participated. When — and only
    # when — no ``DOMAIN_CORE`` is present at all, we rebuild the missing firings from the same
    # approved star content Mệnh uses and let them lead by their scope. A palace with no resident
    # chính tinh (vô chính diệu, e.g. Tật Ách) yields no core, so its reading is left exactly as it
    # was — which is what keeps the VCD health reading from regressing (§19).
    #
    # The gate asks for a **domain** core rather than any core, because a ``STRUCTURAL_CORE`` in the
    # lead is not the domain's identity — it is how deeply that domain sits in the life, which is a
    # different question and not a substitute answer. See :func:`synthesize_palace`.
    lead_reason = ""
    _provisional = sorted(leads, key=_lead_key)
    if _provisional and not any(sr.is_domain_core(f) for f in leads):
        existing = {(f.rule_id, f.palace) for f in leads}
        core_firings: list[pi.Firing] = []
        for palace in frame.palaces:
            for firing in sr.domain_core_firings(chart, palace):
                if (firing.rule_id, firing.palace) not in existing:
                    core_firings.append(firing)
        if core_firings:
            leads = core_firings + leads

    ordered = sorted(leads, key=_lead_key)
    core_leads = bool(ordered) and sr.is_core(ordered[0])
    substantive = [f for f in ordered if not _is_frame(f)]
    on_axis = [f for f in ordered if not f.palace or f.palace in palace_order]
    on_axis_substantive = [f for f in substantive
                           if not f.palace or f.palace in palace_order] or substantive
    on_axis_modifiers = [f for f in modifiers
                         if not f.palace or f.palace in palace_order] or modifiers

    # A composed thesis is one that actually *contains* both halves, so the test is run over the
    # inputs this axis will read — not over every firing that reached it. The career axis inherits
    # Mệnh–Cục, a structural core sitting on Mệnh, which is off-axis here and never reaches the
    # prose; calling that a composition would have recorded a contract the reading does not honour
    # and quietly excused the axis from naming a reason.
    composed_cores = core_leads and any(sr.is_domain_core(f) for f in on_axis_substantive) \
        and any(sr.is_structural_core(f) for f in on_axis_substantive)
    if composed_cores:
        lead_reason = sr.LEAD_REASON_COMPOSED_CORES
    elif core_leads:
        lead_reason = sr.LEAD_REASON_RESIDENT_CORE

    # The *theme* is named from every input including the frames, and deliberately so. A frame rule's
    # dimensions say what the domain is about — phong cách làm việc, quan hệ với môi trường — and that
    # is exactly the right vocabulary for a headline that promises "what your chart says most about
    # your career". Ordering the theme by substance instead put the career axis under *sắc thái của
    # giai đoạn*, a true statement about its Tràng Sinh stages and a strange thing to call a career.
    # Frames may name the subject; they may not draw the conclusion. Those are different jobs and the
    # correction only takes the second one away from them.
    dims = _ordered_dimensions(leads)
    theme_bits = [t for t in (dp.theme_for(d, axis_id, DIMENSION_THEME) for d in dims[:2]) if t]
    core_theme = (
        f"{frame.lead}, lá số của bạn nói nhiều nhất về {' và '.join(theme_bits)}."
        if theme_bits else f"{frame.lead}, đây là phần nói về {frame.noun}."
    )

    # --- the thesis, built as base ► relationship ► counterpart -------------------------------------
    #
    # Each sentence is either approved verbatim or a declared template. What makes the result a
    # *synthesis* rather than a list is that the middle sentence exists only when the chart declared
    # the relationship it names, and the sentences either side are the two facts it relates.
    base = ordered[0]
    base_tendency = "" if _is_frame(base) else _clean_sentence(
        _project_one(base.rule.user_summary_vi, base, axis_id))
    thesis_parts: list[str] = []
    if base_tendency:
        thesis_parts.append(base_tendency)

    reinforced_dim, reinforcing = _reinforcement(base, on_axis_substantive[1:]) \
        if not _is_frame(base) else ("", ())
    if reinforced_dim and reinforced_dim in DIMENSION_THEME and len(reinforcing) > 1:
        thesis_parts.append(TPL_REINFORCED.format(theme=DIMENSION_THEME[reinforced_dim],
                                                  subjects=", ".join(reinforcing)))
    # When a resident core leads, a Tràng Sinh stage or a Tứ Hóa is a *condition* on how that core
    # expresses, not a rival tendency — so it is pulled out of the counterpart slot (which is for a
    # genuinely independent structure) and attached below as a condition. A subject already named as
    # reinforcement is not repeated as the counterpart either. Off the core-led path nothing changes,
    # which is what keeps the self and health axes bit-identical.
    counter_pool = on_axis_substantive[1:]
    demoted_modifiers: list[pi.Firing] = []
    if core_leads:
        demoted_modifiers = [f for f in counter_pool if sr.is_timing_or_transformation(f)]
        counter_pool = [f for f in counter_pool
                        if not sr.is_timing_or_transformation(f)
                        and (sr.is_structural_core(f) or f.subject_vi not in reinforcing)]
    if composed_cores:
        # The embedding is the second half of a composed thesis, not a candidate for the counterpart
        # slot competing on equal terms with whatever else is on the axis. Hoisting it guarantees the
        # reader is told what the domain is *and* how central it is, which is the whole point of
        # composing the two cores instead of picking one.
        counter_pool = [f for f in counter_pool if sr.is_structural_core(f)] + \
                       [f for f in counter_pool if not sr.is_structural_core(f)]
    counter = ""
    for firing in counter_pool:
        text = _clean_sentence(_project_one(firing.rule.user_summary_vi, firing, axis_id))
        if text and text != base_tendency and not is_methodology(text):
            counter = text
            break
    if counter:
        thesis_parts.append(counter)

    # §4's actual requirement: a modifier changes how the base tendency expresses, so it is attached
    # to the thesis as a condition rather than given a paragraph of its own further down the page.
    # Only on-axis modifiers qualify: a Tuần sitting on Huynh Đệ reaches the career axis through the
    # SOCIAL topic, and "việc của cung này biểu hiện gián tiếp" then reads as a condition on a career
    # it was never describing.
    cond_sources = list(on_axis_modifiers)
    if core_leads and demoted_modifiers:
        cond_sources = demoted_modifiers + [f for f in on_axis_modifiers
                                            if f not in demoted_modifiers]
    conditions_of_expression = _readable(
        _project_one(f.rule.user_summary_vi, f, axis_id) for f in cond_sources)
    if conditions_of_expression:
        thesis_parts.append(TPL_MODIFIER_CONDITION.format(
            meaning=_lower_first(conditions_of_expression[0])))

    tension_lines = _tensions(dims)
    if tension_lines:
        thesis_parts.append(tension_lines[0])

    if thesis_parts:
        core_theme += " " + " ".join(thesis_parts)
    else:
        # Nothing substantive on this axis — the frame is all there is, and saying so plainly beats
        # dressing a domain description up as a conclusion.
        core_theme += " " + _clean_sentence(_project_one(base.rule.luan_giai_vi, base, axis_id))

    # Strengths and challenges stay verbatim **for the rules that wrote them for this domain**, and
    # are projected into it for the rules that did not — see :func:`_project`. The order in which
    # they are offered is a content decision, not a formatting one: a card shows the first of each,
    # so whatever sorts first *is* the reading for most people. On-axis substance first, then on-axis
    # modifiers, then off-axis substance, and the domain frames last. A frame rule's "positive
    # expression" is the domain's generic upside ("khi hợp việc và hợp môi trường, năng lực được
    # dùng đúng chỗ"), which is true of everyone and was reliably winning that slot.
    off_axis = [f for f in substantive if f not in on_axis_substantive]
    strength_order = on_axis_substantive + on_axis_modifiers + off_axis + \
        [f for f in modifiers if f not in on_axis_modifiers] + [f for f in ordered if _is_frame(f)]
    projections: list[dp.DomainInterpretationProjection] = []
    strengths = _dedupe(s for f in strength_order
                        for s in _project(f.rule.positive_expression_vi, f, axis_id, projections))
    challenges = _dedupe(c for f in strength_order
                         for c in _project(f.rule.risk_expression_vi, f, axis_id, projections))
    conditions = _dedupe(c for f in (ordered + modifiers) for c in f.rule.conditions_vi)
    # The practical block is keyed by dimension **and by axis**. Keyed by dimension alone it said
    # "đặt ra nguyên tắc riêng cho việc dùng và giữ nguồn lực" under 2.5 — advice about money on a
    # health card — and "đặt nhịp nghỉ vào lịch trước khi cần đến nó", which §9 quotes as the shape a
    # health reading must not take: coaching in place of interpretation.
    practical = _dedupe(dp.practice_for(d, axis_id, DIMENSION_PRACTICE) for d in dims)
    # §9's "advice, if any, is secondary and minimal" — on the health axis the reading explains the
    # chart and the practical block is a short tail, not a second body of equal weight.
    practical_limit = 2 if axis_id == AXIS_HEALTH else 4

    # NÓI GỌN summarises **meaning**, so it is taken from the substantive inputs. Led by a frame rule
    # it produced §25's rejected shape — a restatement of what the section is about.
    summary_lines = _readable(
        _project_one(f.rule.user_summary_vi, f, axis_id)
        for f in (on_axis_substantive or substantive or ordered)[:2])

    # Which palace carries which part of the thesis. Taken from the dimensions that palace's own
    # firings declared, so it is a statement about this chart rather than a caption.
    roles: list[tuple[str, str]] = []
    for palace in frame.detail_palaces or frame.palaces:
        own = [f for f in leads + modifiers
               if f.palace == palace and not sr.is_attached(f) and not _is_frame(f)]
        own_dims = _ordered_dimensions(own) if own else ()
        bits = [t for t in (dp.theme_for(d, axis_id, DIMENSION_THEME) for d in own_dims[:2]) if t]
        if bits:
            roles.append((palace, f"phần {' và '.join(bits)} của trục này"))
        else:
            roles.append((palace, PALACE_FRAME.get(palace, "")))

    rule_ids = tuple(dict.fromkeys(f.rule_id for f in ordered + modifiers))
    claim_ids: tuple[str, ...] = ()
    if claim_ids_by_rule:
        claim_ids = _dedupe(cid for rid in rule_ids for cid in claim_ids_by_rule.get(rid, ()))

    counter_subjects = _dedupe(
        f.subject_vi for f in on_axis_substantive
        if any(d in tuple(f.rule.dimensions) for pair in _counterbalanced_dims(dims) for d in pair))

    # §11/§36 contract: record what the thesis was built on and why this factor led. When a core
    # leads, ``lead_reason`` is already set; when a modifier leads it must say why no core was
    # available, so the audit can require a named justification for every modifier-led section (§38).
    lead_role = sr.COMPOSED_CORE if composed_cores else sr.role_for(base)
    base_struct = sr.base_structure(chart, base.palace) if getattr(base, "palace", "") else ""
    embedding = sr.structural_embedding(on_axis_substantive)
    if not lead_reason:
        if sr.is_core_lead(lead_role):
            lead_reason = sr.LEAD_REASON_RESIDENT_CORE
        elif any(not sr.resident_chinh_tinh(chart, p) and sr.is_vcd(chart, p)
                 for p in frame.palaces):
            lead_reason = sr.LEAD_REASON_VCD
        else:
            lead_reason = sr.LEAD_REASON_NO_CORE

    return AxisInterpretation(
        axis_id=axis_id,
        title_vi=frame.title_vi,
        core_theme=core_theme,
        strengths=strengths[:6],
        challenges=challenges[:6],
        conditions=conditions[:4],
        practical_expression=practical[:practical_limit],
        summary=(summary_lines[0] if summary_lines else ""),
        summary_lines=summary_lines,
        tensions=tension_lines,
        palace_roles=tuple(roles),
        base_tendency=base_tendency,
        thesis=(" ".join(thesis_parts) if thesis_parts else ""),
        reinforcing=reinforcing,
        counterbalancing=counter_subjects,
        conditions_of_expression=conditions_of_expression,
        base_structure=base_struct,
        structural_embedding=embedding,
        lead_role=lead_role,
        lead_reason=lead_reason,
        strength=(strengths[0] if strengths else ""),
        watch_out=(challenges[0] if challenges else ""),
        deferred_subjects=_dedupe(f.subject_vi for f in ordered + modifiers),
        input_rule_ids=rule_ids,
        input_interpretation_claim_ids=claim_ids,
        dimensions=dims,
        topic_ids=frame.topic_ids,
        palaces=frame.palaces,
        projections=tuple(projections),
    )


def palace_firings(chart: dict, palace: str) -> tuple[list[pi.Firing], list[pi.Firing]]:
    """Every approved firing this palace reads, split into leads and modifiers.

    The resident ``DOMAIN_CORE`` rebuild lives here rather than in each caller so a palace's factor
    set has exactly one definition. :func:`synthesize_palace` composes the thesis from it and
    :mod:`fate_reader.palace_mechanism` groups the same firings by role; the two disagreeing about
    which factors the palace even reads would put a structure in one section of the drill-down and
    not in the other, which is the class of bug that is invisible until someone reads both.
    """
    firings = pi.firings_for_palace(chart, palace)
    leads = [f for f in firings if not sr.is_attached(f)]
    modifiers = [f for f in firings if sr.is_attached(f)]
    if leads and not any(sr.is_domain_core(f) for f in leads):
        existing = {(f.rule_id, f.palace) for f in leads}
        core_firings = [f for f in sr.domain_core_firings(chart, palace)
                        if (f.rule_id, f.palace) not in existing]
        if core_firings:
            leads = core_firings + leads
    return leads, modifiers


def palace_meaning(firing: pi.Firing, axis_id: str) -> str:
    """One approved ``user_summary_vi``, projected into ``axis_id``'s domain and tidied.

    The public form of what :func:`synthesize_palace` does inline, so a second composer reads a
    factor's meaning through the *same* projection rather than quoting the raw corpus sentence and
    reintroducing the placeholder voice ("ở lĩnh vực này") the projection layer exists to resolve.
    """
    return _clean_sentence(_project_one(firing.rule.user_summary_vi, firing, axis_id))


def synthesize_palace(chart: dict, palace: str, axis_role: str = "") -> PalaceInterpretation:
    """One palace, integrated. Modifiers are named, never given a paragraph each (§12/§27).

    ``axis_role`` is §12's contract made mechanical. A drill-down must answer *"why did this palace
    cause the axis conclusion above?"*, not *"what does this palace mean in Tử Vi?"* — and the second
    question is precisely what a ``PALACE_DOMAIN`` rule answers, which is why it led this reading and
    why the result opened "Cung Quan Lộc — công việc, sự nghiệp và vai trò xã hội. … Phần này cho
    thấy cách đương số làm việc…". Passing the role the axis already assigned this palace lets the
    drill-down open on its contribution instead, with the domain frame demoted to context.
    """
    leads, modifiers = palace_firings(chart, palace)
    about = PALACE_FRAME.get(palace, "")
    if not leads:
        return PalaceInterpretation(
            palace=palace, about=about, core_theme="", strengths=(), challenges=(), conditions=(),
            summary="", modifier_subjects=_dedupe(f.subject_vi for f in modifiers))

    # §10/§13: when the palace's own leading factor is a modifier (a Tràng Sinh stage, a frame)
    # rather than a resident core, :func:`palace_firings` has already rebuilt the missing
    # ``DOMAIN_CORE`` from this palace's resident chính tinh so it can lead the drill-down. A vô
    # chính diệu palace yields none, so its borrowed-star reading is untouched (§19).
    #
    # The gate there is "no **domain** core is present", not "nothing core-ish leads", and that
    # distinction is the whole of this correction. ``DOMAIN_CORE`` and ``STRUCTURAL_CORE`` answer
    # different questions — *what is this domain's mechanism* versus *how deeply is this domain
    # embedded in the life* — so a structural core standing at the front is not evidence that the
    # domain's identity is already in the reading. It was not: at Phu Thê, Thân cư led and Phá Quân
    # was never admitted at all, so the reading said the relationship is central and never said what
    # kind of relationship mechanism the chart actually carries. Reading the gate on the domain core
    # alone admits both, and :data:`SCOPE_PRIORITY` then composes them identity-first with the
    # embedding immediately after.
    #
    # It lives in :func:`palace_firings` rather than here so the drill-down's mechanism sections
    # group the identical factor set this thesis was composed from.
    composed_cores = False
    lead_reason = ""
    ordered = sorted(leads, key=lambda f: (1 if _is_frame(f) else 0, _priority(f), f.rule_id))
    # A core led — natively or after the rebuild above. This is what licenses the demotion of timing
    # and transformation modifiers out of the body and into a condition (§12): they say *how* the
    # structure expresses, so they may only be read once the structure has been stated.
    core_leads = bool(ordered) and sr.is_core(ordered[0])
    composed_cores = core_leads and any(sr.is_domain_core(f) for f in leads) \
        and any(sr.is_structural_core(f) for f in leads)
    if composed_cores:
        lead_reason = sr.LEAD_REASON_COMPOSED_CORES
    elif core_leads:
        lead_reason = sr.LEAD_REASON_RESIDENT_CORE
    substantive = [f for f in ordered if not _is_frame(f)]
    dims = _ordered_dimensions(leads, key=lambda f: (1 if _is_frame(f) else 0, _priority(f)))
    # A drill-down speaks in its palace's own domain. Tật Ách's card carried "khả năng tích lũy và
    # giữ của" for the same reason the axis above it did, and fixing only the axis would have left
    # the leak one tap away.
    axis_id = dp.AXIS_FOR_PALACE.get(palace, "")
    theme_bits = [t for t in (dp.theme_for(d, axis_id, DIMENSION_THEME) for d in dims[:2]) if t]

    parts: list[str] = []
    if axis_role:
        role = axis_role.strip()
        if role.endswith(_ROLE_SUFFIX):
            role = role[: -len(_ROLE_SUFFIX)]
        parts.append(TPL_PALACE_CONTRIBUTION.format(palace=f"cung {palace}", role=role))
    elif theme_bits:
        parts.append(f"Cung {palace} — {about}." if about else f"Cung {palace}.")

    lead = (substantive or ordered)[0]
    lead_meaning = _clean_sentence(_project_one(lead.rule.user_summary_vi, lead, axis_id))
    if lead_meaning and not is_methodology(lead_meaning):
        parts.append(lead_meaning)
    # When a core leads, a Tràng Sinh stage or Tứ Hóa is a condition on the core, not a second
    # tendency to list — so it is pulled out of the body and attached as a condition below.
    rest = (substantive or ordered)[1:]
    demoted_modifiers: list[pi.Firing] = []
    if core_leads:
        demoted_modifiers = [f for f in rest if sr.is_timing_or_transformation(f)]
        rest = [f for f in rest if not sr.is_timing_or_transformation(f)]
    if composed_cores:
        # The composition contract: identity, then embedding, then everything else. ``rest`` is in
        # scope-priority order, which puts a Tràng Sinh stage ahead of Mệnh–Cục, so without this the
        # structural core could be pushed past the two-sentence body budget by a factor that only
        # says *how* the structure expresses. The embedding is half the thesis; it is not optional.
        rest = [f for f in rest if sr.is_structural_core(f)] + \
               [f for f in rest if not sr.is_structural_core(f)]
    for firing in rest[:2]:
        text = _clean_sentence(_project_one(firing.rule.user_summary_vi, firing, axis_id))
        if text and text not in parts and not is_methodology(text):
            parts.append(text)
    cond_sources = demoted_modifiers + list(modifiers) if core_leads else list(modifiers)
    modifier_meanings = _readable(_project_one(f.rule.user_summary_vi, f, axis_id)
                                  for f in cond_sources)
    if modifier_meanings:
        parts.append(TPL_MODIFIER_CONDITION.format(meaning=modifier_meanings[0]))
    if not parts:
        parts.append(_clean_sentence(_project_one(lead.rule.luan_giai_vi, lead, axis_id)))
    core_theme = " ".join(parts)

    strengths = _dedupe([s for f in substantive + modifiers
                         for s in _project(f.rule.positive_expression_vi, f, axis_id)]
                        + [s for f in ordered if _is_frame(f)
                           for s in _project(f.rule.positive_expression_vi, f, axis_id)])
    challenges = _dedupe([c for f in substantive + modifiers
                          for c in _project(f.rule.risk_expression_vi, f, axis_id)]
                         + [c for f in ordered if _is_frame(f)
                            for c in _project(f.rule.risk_expression_vi, f, axis_id)])
    conditions = _dedupe(c for f in ordered + modifiers for c in f.rule.conditions_vi)
    summary_lines = _readable(_project_one(f.rule.user_summary_vi, f, axis_id)
                              for f in (substantive or ordered)[:2])

    lead_role = sr.COMPOSED_CORE if composed_cores else sr.role_for(lead)
    base_struct = sr.base_structure(chart, palace)
    embedding = sr.structural_embedding(leads)
    if not lead_reason:
        if sr.is_core_lead(lead_role):
            lead_reason = sr.LEAD_REASON_RESIDENT_CORE
        elif sr.is_vcd(chart, palace):
            lead_reason = sr.LEAD_REASON_VCD
        else:
            lead_reason = sr.LEAD_REASON_NO_CORE

    return PalaceInterpretation(
        palace=palace,
        about=about,
        core_theme=core_theme,
        strengths=strengths[:4],
        challenges=challenges[:4],
        conditions=conditions[:3],
        summary=(summary_lines[0] if summary_lines else ""),
        summary_lines=summary_lines,
        modifier_subjects=_dedupe(f.subject_vi for f in (demoted_modifiers + list(modifiers))),
        base_structure=base_struct,
        structural_embedding=embedding,
        lead_role=lead_role,
        lead_reason=lead_reason,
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
