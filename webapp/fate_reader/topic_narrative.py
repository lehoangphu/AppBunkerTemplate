"""Fate Reader — ``TOPIC_NARRATIVE_PLAN``: one thesis per topic, then depth, instead of a union.

:mod:`fate_reader.product_synthesis` answers *"what may this topic say?"* and answers it correctly:
every approved rule that fired, deduplicated, capped, traceable. What it cannot answer is *"what
matters most here?"* — and a reading that never answers that is a list of true things standing next
to each other.

The measured shape of the problem, on the product fixture's **Sự nghiệp** card: three firings, six
strengths, four challenges, four lines of advice, and no hierarchy at all. Quality control, seeing
the past clearly, receiving support, starting new things cheaply and having a solid rear base were
all approved and all unrelated. A reader met five theses and remembered none.

So this module adds the missing step. It does **not** interpret:

* it introduces no astrology meaning, reads no fact, and evaluates no rule of its own;
* every sentence it ships is either an approved rule's own text, or a phrase from one of the closed
  vocabularies below keyed by a **dimension a firing actually declared** — the same mechanism
  :mod:`product_synthesis` already uses for ``core_theme``;
* nothing it drops is deleted. A claim that loses the selection is recorded in
  :attr:`TopicNarrativePlan.deferred_to_evidence_claim_ids` and keeps its place in level 3.

Theme selection is deterministic, and the ordering is the whole design
=====================================================================

The model is given no say in which idea leads (§4). Candidates are ranked on a **lexicographic
tuple**, not a weighted score, so "why did this theme win?" has an exact answer that a test can
assert and a reviewer can read:

``(discriminating, topic affinity, scope specificity, support, declaration order, dimension id)``

1. **Discriminating first.** A scope is *universal* when it fires on every chart regardless of what
   the chart says — ``PALACE_DOMAIN`` is the only one: every chart has all twelve palaces, so
   ``PR_PALACE_QUAN_LOC_v1`` fires for everybody and its dimensions are the same for everybody.
   Letting it lead is the single fastest way to give every reader the same reading, which is exactly
   what §28's genericness test looks for. It stays as the **fallback** — a topic whose only input is
   its palace frame gets a frame-led reading and is flagged
   :attr:`TopicNarrativePlan.generic_reading_risk`, because the honest answer there is a flag rather
   than manufactured specificity.
2. **Topic affinity.** :data:`TOPIC_DIMENSION_AFFINITY` is :data:`product_synthesis.TOPIC_FRAME`'s
   *"asks"* expressed as dimensions: which axes this topic actually promised to talk about. Without
   it the personality card led on *cách dùng nguồn lực* — approved, supported, and not an answer to
   "bạn là ai".
3. **Scope specificity**, straight from :data:`product_synthesis.SCOPE_PRIORITY`, so a star at Mệnh
   outranks a chart-wide foundation for the same reason it already does upstream.
4. **Support** — how many independent firings declared the dimension.
5. **The lead rule's own declaration order**, before the alphabet, because a rule lists its
   dimensions most-characteristic-first and that is a policy author's judgement rather than noise.

What is deliberately *not* in the ranking, per §4: brightness, any lucky/unlucky notion, text length,
and anything a model preferred. None of them is reachable — no candidate carries a brightness band, a
score or a length.

One primary, at most one secondary (§5)
=======================================

Everything else is deferred. Strengths and challenges are then taken **only from the firings that
carry the selected themes**, which is what makes them two sides of one idea rather than two
independent lists: the shadow of *cách bạn phân bổ sức* is written by the same rule as its strength.

Each block has exactly one job (§23) and this module keeps them apart:

===================  ===========================================================================
``thesis``           The one sentence. Topic subject + the primary theme's predicate.
``explanation``      Depth: the chart's own approved prose, then the axis developed, then the
                     secondary theme, then what activates or limits it.
``strengths`` /      The two-sided expression of the *selected* themes, verbatim from the rules.
``challenges``
``practical_``       How it shows up in behaviour — **descriptive** (§10). Never the advice
``expression``       :data:`product_synthesis.DIMENSION_PRACTICE` ships, which is keyed the same
                     way but writes *"Đặt nhịp nghỉ vào lịch trước khi cần đến nó"* — §10's own
                     example of what a reading should not say.
``summary_bullets``  What to remember. Approved ``user_summary_vi`` only, screened by
                     :func:`user_copy.is_noi_gon_ready` so a palace label or a star inventory can
                     never land in the plainest block on the card.
===================  ===========================================================================

There is no LLM anywhere in this path, so §25's prohibitions ("may not choose a new theme, may not
introduce a dimension, may not add advice") are structural rather than validated: the composition is
this module, and this module is deterministic. §26's fallback is therefore the same object.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import product_crosscheck
from . import product_interpretation as pi
from . import product_synthesis as ps
from . import synthesis_roles as sr
from . import user_copy

# --- Authority and identity ------------------------------------------------------------------------

AUTHORITY = pi.AUTHORITY_PRODUCT_SYNTHESIS
NARRATIVE_POLICY_ID = "FR_TOPIC_NARRATIVE_POLICY"
NARRATIVE_POLICY_VERSION = "1.0"
NARRATIVE_POLICY_REF = f"{NARRATIVE_POLICY_ID}_v{NARRATIVE_POLICY_VERSION}"

#: §5/§8/§9/§10/§11 as numbers, in one place, so a cap is a fact rather than a slice literal buried
#: in a comprehension.
MAX_SECONDARY_THEMES = 1
MAX_STRENGTHS = 3
MAX_CHALLENGES = 3
MAX_PRACTICAL = 2
MAX_SUMMARY_BULLETS = 2
MAX_EXPLANATION_PARAGRAPHS = 4

#: Scopes that fire on **every** chart, so which rule fires carries no information about this chart.
#: See the module docstring: this is the whole defence against §28's genericness risk, and it is one
#: entry rather than a judgement call — every other family is keyed to a state a chart may or may not
#: have.
UNIVERSAL_SCOPES: frozenset[str] = frozenset({pi.SCOPE_PALACE_DOMAIN})

_SPECIFICITY = {scope: len(ps.SCOPE_PRIORITY) - i for i, scope in enumerate(ps.SCOPE_PRIORITY)}


# --- Closed vocabulary 1: what each topic's thesis is *about* ---------------------------------------

#: The grammatical subject of a topic's thesis. Written so that every predicate in
#: :data:`DIMENSION_THESIS` completes it into one sentence — which is why *Sự nghiệp của bạn* rather
#: than *Về sự nghiệp*, and why finance is *chuyện tiền bạc* rather than *cách bạn kiếm và giữ nguồn
#: lực* (that phrasing collided with the RESOURCE predicate and produced a sentence that defined a
#: thing in terms of itself).
TOPIC_SUBJECT: dict[str, str] = {
    pi.TOPIC_PERSONALITY: "Con người bạn",
    pi.TOPIC_CAREER: "Sự nghiệp của bạn",
    pi.TOPIC_FINANCE: "Chuyện tiền bạc của bạn",
    pi.TOPIC_RELATIONSHIP: "Quan hệ gần của bạn",
    pi.TOPIC_FAMILY: "Quan hệ của bạn với gia đình",
    pi.TOPIC_CHILDREN: "Quan hệ của bạn với thế hệ sau",
    pi.TOPIC_SOCIAL: "Chỗ đứng của bạn giữa bạn bè và cộng sự",
    pi.TOPIC_PROPERTY: "Quan hệ của bạn với chỗ ở và tài sản giữ lâu",
    pi.TOPIC_HEALTH: "Sức bền của bạn",
    pi.TOPIC_INNER_LIFE: "Đời sống bên trong của bạn",
}

#: §4's *topic relevance* and *direct topic applicability*, as data.
#:
#: Each entry is :data:`product_synthesis.TOPIC_FRAME`'s ``asks`` written in the dimension
#: vocabulary — the axes the topic already promised to answer on. A dimension outside its topic's
#: set can still lead when nothing in the set fired; it is a preference, not a filter, because
#: filtering would silently empty a card whose only approved input happens to sit off-frame.
TOPIC_DIMENSION_AFFINITY: dict[str, frozenset[str]] = {
    pi.TOPIC_PERSONALITY: frozenset({
        pi.DIM_DECISION_STYLE, pi.DIM_EXPRESSION_MODE, pi.DIM_DEVELOPMENT_STYLE,
        pi.DIM_ADAPTATION, pi.DIM_SELF_DIRECTION, pi.DIM_INNER_STABILITY,
    }),
    pi.TOPIC_CAREER: frozenset({
        pi.DIM_WORKING_STYLE, pi.DIM_INITIATIVE, pi.DIM_SELF_DIRECTION, pi.DIM_ENVIRONMENT,
        pi.DIM_EFFORT_COST, pi.DIM_ENERGY_MANAGEMENT,
    }),
    pi.TOPIC_FINANCE: frozenset({
        pi.DIM_RESOURCE, pi.DIM_DECISION_STYLE, pi.DIM_SELF_DIRECTION, pi.DIM_STABILITY,
        pi.DIM_CHANGE,
    }),
    pi.TOPIC_RELATIONSHIP: frozenset({
        pi.DIM_RELATIONAL_STYLE, pi.DIM_ATTACHMENT, pi.DIM_EXPRESSION_MODE,
        pi.DIM_SELF_DIRECTION, pi.DIM_FRICTION,
    }),
    pi.TOPIC_FAMILY: frozenset({
        pi.DIM_RELATIONAL_STYLE, pi.DIM_ATTACHMENT, pi.DIM_ENVIRONMENT, pi.DIM_FRICTION,
        pi.DIM_STABILITY,
    }),
    pi.TOPIC_CHILDREN: frozenset({
        pi.DIM_RELATIONAL_STYLE, pi.DIM_ATTENTION_FOCUS, pi.DIM_ATTACHMENT,
        pi.DIM_DEVELOPMENT_STYLE,
    }),
    pi.TOPIC_SOCIAL: frozenset({
        pi.DIM_RELATIONAL_STYLE, pi.DIM_ENVIRONMENT, pi.DIM_EXPRESSION_MODE, pi.DIM_FRICTION,
        pi.DIM_ADAPTATION,
    }),
    pi.TOPIC_PROPERTY: frozenset({
        pi.DIM_STABILITY, pi.DIM_ATTACHMENT, pi.DIM_RESOURCE, pi.DIM_CHANGE,
        pi.DIM_ENVIRONMENT,
    }),
    pi.TOPIC_HEALTH: frozenset({
        pi.DIM_ENERGY_MANAGEMENT, pi.DIM_EFFORT_COST, pi.DIM_INNER_STABILITY,
        pi.DIM_LIFE_PHASE_TONE, pi.DIM_STABILITY,
    }),
    pi.TOPIC_INNER_LIFE: frozenset({
        pi.DIM_INNER_STABILITY, pi.DIM_ATTENTION_FOCUS, pi.DIM_EXPRESSION_MODE,
        pi.DIM_ADAPTATION, pi.DIM_DEVELOPMENT_STYLE,
    }),
}


# --- Closed vocabulary 2: the thesis, the depth, and how it shows up --------------------------------

#: The predicate half of a thesis, one per dimension. Completes any :data:`TOPIC_SUBJECT`.
#:
#: §6's bar is that a thesis be specific, useful and **not generic self-help**. What makes these
#: specific is not the wording — it is that a chart reaches one of twenty of them by way of a rule
#: that fired, and that the two-sided clause names both faces of the same axis instead of offering
#: an instruction.
DIMENSION_THESIS: dict[str, str] = {
    pi.DIM_DEVELOPMENT_STYLE:
        "đi theo nhịp tích lũy hơn là nhịp bứt phá, nên phần lớn kết quả đến từ việc giữ được "
        "một hướng đủ lâu.",
    pi.DIM_ADAPTATION:
        "dựa nhiều vào khả năng đổi cách làm cho hợp hoàn cảnh, nên cả chỗ mạnh lẫn chỗ hụt "
        "đều nằm ở tốc độ thích nghi.",
    pi.DIM_SELF_DIRECTION:
        "phát huy tốt nhất khi bạn có đủ quyền chủ động để tổ chức mọi việc theo cách mình thấy "
        "hiệu quả, và chững lại khi phần quyết định nằm ở người khác.",
    pi.DIM_EFFORT_COST:
        "chịu ảnh hưởng rõ từ chi phí công sức của mỗi lựa chọn, nên cái giá phải trả thường "
        "quan trọng ngang với kết quả.",
    pi.DIM_RESOURCE:
        "xoay quanh cách bạn huy động và giữ nguồn lực, hơn là quanh việc đang có bao nhiêu.",
    pi.DIM_INITIATIVE:
        "được quyết định phần nhiều bởi chỗ bạn chọn ra tay: dồn sức vào nơi có đòn bẩy thì đi "
        "xa, dàn đều ra mọi chỗ thì mòn dần.",
    pi.DIM_KNOWLEDGE:
        "nghiêng về chiều hiểu và phân tích, nên phần bạn đóng góp rõ nhất là lúc cái hiểu đó "
        "thành một kết luận dùng được.",
    pi.DIM_FRICTION:
        "thường xoay quanh vài chỗ ma sát lặp lại, nên gỡ đúng gốc có giá trị hơn xử lý từng lần.",
    pi.DIM_ATTACHMENT:
        "chịu ảnh hưởng rõ từ mức gắn bó của bạn: gắn đủ sâu thì bền, gắn quá chặt thì khó buông "
        "đúng lúc.",
    pi.DIM_STABILITY:
        "đứng trên một nền tương đối ổn định, nên chỗ mạnh là đi được đường dài và chỗ cần để ý "
        "là phản ứng lúc nền bị lay.",
    pi.DIM_CHANGE:
        "đi qua nhiều nhịp đổi hướng, nên thứ quyết định là phần tích lũy bạn giữ lại được sau "
        "mỗi lần đổi.",
    pi.DIM_RELATIONAL_STYLE:
        "được định hình bởi cách bạn ở trong quan hệ nhiều hơn là bởi việc gặp ai.",
    pi.DIM_WORKING_STYLE:
        "phụ thuộc nhiều vào mức khớp giữa cách bạn làm và nơi bạn làm.",
    pi.DIM_DECISION_STYLE:
        "mang dấu rõ của cách bạn ra quyết định: có tiêu chí sẵn thì bạn dứt khoát, thiếu tiêu chí "
        "thì bạn cân nhắc lâu hơn mức cần.",
    pi.DIM_ATTENTION_FOCUS:
        "bị chi phối bởi chỗ bạn thực sự dồn chú ý, nên trọng tâm nằm ở đâu thì kết quả nghiêng "
        "về đó.",
    pi.DIM_INNER_STABILITY:
        "dựa vào mức yên bên trong nhiều hơn là vào điều kiện bên ngoài.",
    pi.DIM_ENVIRONMENT:
        "chịu tác động của môi trường rõ hơn mức thường thấy, nên chỗ bạn đứng có sức nặng ngang "
        "với việc bạn làm.",
    pi.DIM_EXPRESSION_MODE:
        "phụ thuộc nhiều vào cách bạn thể hiện: nói ra rõ thì được hiểu đúng, để ngầm thì dễ bị "
        "đọc lệch.",
    pi.DIM_ENERGY_MANAGEMENT:
        "phụ thuộc vào cách bạn phân bổ sức: giữ được nhịp thì đi dài, dồn quá nhanh thì hụt ở "
        "đoạn sau.",
    pi.DIM_LIFE_PHASE_TONE:
        "đang mang sắc thái riêng của nhịp hiện tại, nên đi hợp nhịp cho kết quả khác hẳn ép nhịp.",
}

#: §7 — the axis developed instead of a fifth idea added: what it looks like in behaviour, and what
#: kind of condition brings it out. One paragraph, keyed by dimension, and deliberately **not**
#: keyed by topic: an axis behaves the same way wherever it shows up, and a per-topic copy would be
#: twenty tables that drift apart.
DIMENSION_DEPTH: dict[str, str] = {
    pi.DIM_DEVELOPMENT_STYLE:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn đi từng bước và ngại nhảy cóc; cái đã "
        "làm được giữ lại gần như trọn vẹn. Nó thành lợi thế ở những việc cần thời gian mới thấy "
        "kết quả, và thành điểm nghẽn khi hoàn cảnh đòi một quyết định gấp.",
    pi.DIM_ADAPTATION:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn đổi cách làm nhanh hơn đổi mục tiêu. "
        "Nó thành lợi thế trong môi trường hay biến động, và thành điểm nghẽn khi việc đòi một "
        "cách làm cố định đủ lâu để người khác dựa vào.",
    pi.DIM_SELF_DIRECTION:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn muốn nắm phần quyết định về cách làm, "
        "kể cả khi không tranh phần quyết định về mục tiêu. Nó thành lợi thế ở nơi có trách nhiệm "
        "rõ kèm quyền tương ứng, và thành điểm nghẽn ở nơi quy trình cứng hoặc bị quyết thay.",
    pi.DIM_EFFORT_COST:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn cân nhắc cái giá trước khi nhận việc, "
        "và tự gánh phần khó khi đã nhận. Nó thành lợi thế ở việc nặng và dài, và thành điểm "
        "nghẽn khi trách nhiệm tăng nhanh hơn nguồn lực.",
    pi.DIM_RESOURCE:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn để ý nguồn lực đi vào đi ra hơn là để ý "
        "con số tại một thời điểm. Nó thành lợi thế khi có nguyên tắc riêng để theo, và thành "
        "điểm nghẽn khi nguồn vào bấp bênh mà cách giữ vẫn như cũ.",
    pi.DIM_INITIATIVE:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn ra tay sớm thay vì chờ đủ điều kiện. "
        "Nó thành lợi thế ở giai đoạn cần người mở đường, và thành điểm nghẽn khi sức chủ động "
        "được rải đều ra quá nhiều việc cùng lúc.",
    pi.DIM_KNOWLEDGE:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn muốn hiểu đủ rồi mới đi tiếp. Nó thành "
        "lợi thế ở việc cần độ chính xác, và thành điểm nghẽn khi việc hiểu kéo dài thay cho việc "
        "chốt.",
    pi.DIM_FRICTION:
        "Trong hành vi, điều này thường hiện ra ở chỗ vài tình huống lặp lại gây căng theo cùng "
        "một kiểu. Nó thành lợi thế khi bạn nhận ra khuôn lặp và xử lý từ gốc, và thành điểm "
        "nghẽn khi mỗi lần chỉ gỡ phần ngọn.",
    pi.DIM_ATTACHMENT:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn ở lại lâu với người và việc mình đã "
        "chọn. Nó thành lợi thế ở quan hệ và cam kết dài, và thành điểm nghẽn khi cái đã hết vai "
        "trò vẫn được giữ.",
    pi.DIM_STABILITY:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn dựng nền trước khi mở rộng. Nó thành "
        "lợi thế ở việc cần độ tin cậy, và thành điểm nghẽn khi ổn định chuyển dần thành đứng yên.",
    pi.DIM_CHANGE:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn đổi hướng khi thấy hướng cũ hết dư địa. "
        "Nó thành lợi thế ở giai đoạn chuyển, và thành điểm nghẽn khi mỗi lần đổi lại bắt đầu gần "
        "như từ đầu.",
    pi.DIM_RELATIONAL_STYLE:
        "Trong hành vi, điều này thường hiện ra ở khoảng cách bạn giữ và ở cách bạn xử lý lúc có "
        "chuyện. Nó thành lợi thế khi hai bên hiểu đúng nhu cầu của nhau, và thành điểm nghẽn khi "
        "nhu cầu được để cho người kia tự đoán.",
    pi.DIM_WORKING_STYLE:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn làm tốt hẳn lên khi cách làm được tôn "
        "trọng. Nó thành lợi thế ở môi trường hợp, và thành điểm nghẽn khi phải chạy theo một "
        "cách làm không phải của mình trong thời gian dài.",
    pi.DIM_DECISION_STYLE:
        "Trong hành vi, điều này thường hiện ra ở nhịp bạn chốt một việc. Nó thành lợi thế khi "
        "tiêu chí đã rõ từ trước, và thành điểm nghẽn khi phải quyết gấp mà chưa có tiêu chí nào "
        "để dựa.",
    pi.DIM_ATTENTION_FOCUS:
        "Trong hành vi, điều này thường hiện ra ở chỗ một lĩnh vực hút gần hết chú ý của bạn. Nó "
        "thành lợi thế khi lĩnh vực đó đúng là trọng tâm của giai đoạn, và thành điểm nghẽn khi "
        "các mặt còn lại bị bỏ trống quá lâu.",
    pi.DIM_INNER_STABILITY:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn tự lấy lại thăng bằng mà ít cần bên "
        "ngoài can thiệp. Nó thành lợi thế lúc hoàn cảnh xáo trộn, và thành điểm nghẽn khi phần "
        "khó được giữ kín tới mức không ai đỡ được.",
    pi.DIM_ENVIRONMENT:
        "Trong hành vi, điều này thường hiện ra ở chỗ chất lượng môi trường quanh bạn ảnh hưởng "
        "tới kết quả rõ hơn bạn nghĩ. Nó thành lợi thế ở nơi hợp, và thành điểm nghẽn khi bạn cố "
        "bù bằng nỗ lực cá nhân cho một chỗ đứng không hợp.",
    pi.DIM_EXPRESSION_MODE:
        "Trong hành vi, điều này thường hiện ra ở khoảng cách giữa điều bạn nghĩ và điều bạn nói "
        "ra. Nó thành lợi thế khi bạn nói đúng lúc và đúng mức, và thành điểm nghẽn khi phần quan "
        "trọng được để ngầm.",
    pi.DIM_ENERGY_MANAGEMENT:
        "Trong hành vi, điều này thường hiện ra ở chỗ bạn chịu được cường độ cao trong một khoảng, "
        "rồi cần một quãng chùng. Nó thành lợi thế khi nhịp làm và nhịp hồi được tính vào cùng "
        "một kế hoạch, và thành điểm nghẽn khi quãng chùng bị dồn về cuối.",
    pi.DIM_LIFE_PHASE_TONE:
        "Trong hành vi, điều này thường hiện ra ở chỗ cùng một cố gắng cho kết quả khác nhau tùy "
        "nhịp. Nó thành lợi thế khi việc được chọn hợp với sắc thái của giai đoạn, và thành điểm "
        "nghẽn khi nhịp bị ép nhanh hơn cái nó chịu được.",
}

#: §10 — **Trong thực tế**: how the axis shows up, described rather than prescribed.
#:
#: This table exists because :data:`product_synthesis.DIMENSION_PRACTICE` is advice, and §10 names
#: one of its lines — *"Đặt nhịp nghỉ vào lịch trước khi cần đến nó."* — as the example of what a
#: reading should stop doing. That table is left exactly as it is: it is the audit path's vocabulary
#: and changing it would be a semantic edit to a frozen module. This one replaces it in the reader's
#: path, and every entry is screened by :func:`user_copy.is_descriptive` at import time so an
#: instruction cannot re-enter through a later edit.
DIMENSION_MANIFESTATION: dict[str, str] = {
    pi.DIM_DEVELOPMENT_STYLE:
        "Việc đi đều tay thường cho kết quả tốt hơn hẳn những đợt tăng tốc ngắn.",
    pi.DIM_ADAPTATION:
        "Khi hoàn cảnh đổi, bạn thường tìm được cách làm mới trước khi người khác kịp thấy vấn đề.",
    pi.DIM_SELF_DIRECTION:
        "Cùng một khối lượng việc, kết quả khác hẳn nhau giữa nơi bạn được tự sắp xếp và nơi bạn "
        "phải làm theo quy trình của người khác.",
    pi.DIM_EFFORT_COST:
        "Khi trách nhiệm tăng nhanh, xu hướng tự gánh nhiều việc có thể làm áp lực tích tụ rõ hơn.",
    pi.DIM_RESOURCE:
        "Nguồn lực của bạn hiếm khi thiếu hẳn, nhưng dễ bị chia nhỏ ra nhiều chỗ cùng lúc.",
    pi.DIM_INITIATIVE:
        "Bạn thường là người khởi động, và cũng thường là người còn lại lúc việc đã nguội.",
    pi.DIM_KNOWLEDGE:
        "Bạn hay thấy trước phần rủi ro mà người khác chưa nhìn ra, đôi khi sớm hơn lúc nó cần "
        "được nói.",
    pi.DIM_FRICTION:
        "Những chuyện gây căng cho bạn thường lặp lại theo một khuôn khá giống nhau.",
    pi.DIM_ATTACHMENT:
        "Bạn thường ở lại lâu hơn mức cần với người và việc đã gắn bó.",
    pi.DIM_STABILITY:
        "Bạn chịu được quãng dài mà ít sụt phong độ, nhưng một thay đổi đột ngột lấy của bạn nhiều "
        "sức hơn nó lấy của người khác.",
    pi.DIM_CHANGE:
        "Đường đi của bạn có nhiều khúc rẽ, và mỗi khúc thường mang lại một cách làm khác trước.",
    pi.DIM_RELATIONAL_STYLE:
        "Người gần bạn thường phải đoán nhu cầu của bạn nhiều hơn là được nghe bạn nói ra.",
    pi.DIM_WORKING_STYLE:
        "Chất lượng công việc của bạn thay đổi theo môi trường rõ hơn là theo mức cố gắng.",
    pi.DIM_DECISION_STYLE:
        "Quyết định của bạn nhanh khi tiêu chí đã rõ, và kéo dài khi phải vừa quyết vừa xây tiêu chí.",
    pi.DIM_ATTENTION_FOCUS:
        "Trong một giai đoạn, phần lớn tâm trí của bạn thường dồn về một lĩnh vực duy nhất.",
    pi.DIM_INNER_STABILITY:
        "Bạn giữ được vẻ bình thường bên ngoài kể cả lúc bên trong đang xáo, nên ít ai biết để đỡ.",
    pi.DIM_ENVIRONMENT:
        "Cùng một con người, bạn ở môi trường hợp và môi trường không hợp cho hai kết quả rất khác nhau.",
    pi.DIM_EXPRESSION_MODE:
        "Phần bạn nói ra thường ít hơn phần bạn nghĩ, nên bạn hay bị hiểu chậm hơn là hiểu sai.",
    pi.DIM_ENERGY_MANAGEMENT:
        "Bạn dồn được sức trong một quãng, rồi cần một quãng chùng mà lịch thường không có chỗ cho nó.",
    pi.DIM_LIFE_PHASE_TONE:
        "Cùng một cố gắng, giai đoạn này trả kết quả khác với giai đoạn trước.",
}

#: The subject of a period thesis (§19/§20). Same grammar contract as :data:`TOPIC_SUBJECT`.
PERIOD_SUBJECT: dict[str, str] = {
    ps.PERIOD_DECADE: "Giai đoạn này",
    ps.PERIOD_YEAR: "Năm nay",
}

#: Connectors. A closed set, so composition cannot smuggle in a proposition: each one asserts a
#: relation between two approved paragraphs and nothing about the chart.
_SECONDARY_LEAD_IN = "Bên cạnh trục chính đó, lá số còn cho thấy một mạch phụ."

#: §12 — the reading is about the reader, so two registers the engine legitimately writes in are
#: normalised on the way into level 2. Both are **declared transforms**, recorded in the
#: traceability audit rather than done quietly, and both are substitutions of a *reference* rather
#: than of a claim: no clause is reordered, nothing is added and nothing is dropped.
#:
#: * third person → second person, so the reading addresses the reader;
#: * *"cung đang xét"* / *"cung này"* → the topic's own words. The rule families that can land in any
#:   palace have to write scope-neutrally, and the result — *"Ở cung đang xét, đây là nhịp lắng lại
#:   sau cao điểm"* — is the palace-inventory register §12 asks the main narrative to avoid. The
#:   referent is unchanged: the palace being read **is** the topic's domain, which is why the card
#:   exists.
_PERSON_SUBSTITUTIONS: tuple[tuple[str, str], ...] = (
    ("Đương số", "Bạn"),
    ("đương số", "bạn"),
    ("Ở cung đang xét", "Ở phần này"),
    ("ở cung đang xét", "ở phần này"),
    ("Khi cung này", "Khi phần này"),
    ("khi cung này", "khi phần này"),
    ("Ở cung này", "Ở phần này"),
    ("ở cung này", "ở phần này"),
)


def _person(text: str) -> str:
    out = (text or "").strip()
    for src, dst in _PERSON_SUBSTITUTIONS:
        out = out.replace(src, dst)
    return out


def _dedupe(items) -> tuple[str, ...]:
    seen: list[str] = []
    for item in items:
        text = (item or "").strip()
        if text and text not in seen:
            seen.append(text)
    return tuple(seen)


def _reader_lines(lines) -> tuple[str, ...]:
    """Normalise, then keep only what may stand as a level-2 bullet.

    The screen matters because a modifier's risk half can be a *reading instruction* rather than a
    tendency — ``PR_VO_CHINH_DIEU_v1`` contributes *"Cần đọc kỹ cung xung chiếu và sao mượn thì mới
    thấy rõ nội dung"*, which is true, is approved, and tells a reader to go and consult a chart
    rather than telling them anything about themselves. It keeps its full form in level 3.
    """
    return tuple(line for line in (_person(x) for x in (lines or ()))
                 if line and user_copy.is_reader_ready(line))


# --- Theme selection ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class ThemeCandidate:
    """One dimension a chart's firings declared, with every reason it might lead — and no score.

    ``rank`` is a tuple rather than a number on purpose. A weighted score can be tuned until it says
    what someone wanted, and cannot be read afterwards; a lexicographic tuple is a stated order of
    precedence that a test asserts directly.
    """

    dimension: str
    discriminating: bool
    affinity: bool
    specificity: int
    support: int
    declaration_rank: int
    lead_rule_id: str
    lead_scope: str
    lead_palace: str
    rule_ids: tuple[str, ...]

    @property
    def rank(self) -> tuple:
        return (
            0 if self.discriminating else 1,
            0 if self.affinity else 1,
            -self.specificity,
            -self.support,
            self.declaration_rank,
            self.dimension,
        )

    def to_dict(self) -> dict:
        return {
            "dimension": self.dimension,
            "themeVi": ps.DIMENSION_THEME.get(self.dimension, self.dimension),
            "discriminating": self.discriminating,
            "topicAffinity": self.affinity,
            "scopeSpecificity": self.specificity,
            "support": self.support,
            "declarationRank": self.declaration_rank,
            "leadRuleId": self.lead_rule_id,
            "leadScope": self.lead_scope,
            "leadPalace": self.lead_palace,
            "ruleIds": list(self.rule_ids),
        }


def rank_themes(firings: list[pi.Firing], affinity: frozenset[str]) -> list[ThemeCandidate]:
    """Every dimension these firings declared, best first, by the tuple in the module docstring.

    ``firings`` must already exclude modifiers: a modifier tones a meaning and has no tendency of
    its own, so letting one supply the theme would make *"biểu hiện gián tiếp"* the thesis of a card
    whose actual subject it was only qualifying.
    """
    best: dict[str, dict] = {}
    for firing in sorted(firings, key=lambda f: (ps._priority(f), f.rule_id, f.palace)):  # noqa: SLF001
        specificity = _SPECIFICITY.get(firing.scope, 0)
        discriminating = firing.scope not in UNIVERSAL_SCOPES
        for index, dim in enumerate(firing.rule.dimensions):
            row = best.get(dim)
            if row is None:
                row = {
                    "support": 0, "rule_ids": [], "discriminating": False,
                    "specificity": -1, "declaration_rank": 99, "lead_rule_id": "",
                    "lead_scope": "", "lead_palace": "",
                }
                best[dim] = row
            row["support"] += 1
            if firing.rule_id not in row["rule_ids"]:
                row["rule_ids"].append(firing.rule_id)
            # The *leading* firing for a dimension is the first one that is both discriminating and
            # most specific. Comparing on the same key the candidates are ranked with keeps the two
            # from disagreeing about which rule a theme came from.
            key = (0 if discriminating else 1, -specificity, index)
            cur = (0 if row["discriminating"] else 1, -row["specificity"], row["declaration_rank"])
            if not row["lead_rule_id"] or key < cur:
                row["discriminating"] = discriminating
                row["specificity"] = specificity
                row["declaration_rank"] = index
                row["lead_rule_id"] = firing.rule_id
                row["lead_scope"] = firing.scope
                row["lead_palace"] = firing.palace

    candidates = [
        ThemeCandidate(
            dimension=dim,
            discriminating=row["discriminating"],
            affinity=dim in affinity,
            specificity=row["specificity"],
            support=row["support"],
            declaration_rank=row["declaration_rank"],
            lead_rule_id=row["lead_rule_id"],
            lead_scope=row["lead_scope"],
            lead_palace=row["lead_palace"],
            rule_ids=tuple(row["rule_ids"]),
        )
        for dim, row in best.items()
    ]
    return sorted(candidates, key=lambda c: c.rank)


# --- The plan ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TopicNarrativePlan:
    """§3's presentation synthesis plan. Selection and composition; no astrology.

    It carries both halves of the selection — what was chosen and what was set aside — because a
    plan that recorded only its winners would make §5's "move the rest to evidence" an assertion
    rather than a checkable fact.
    """

    topic_id: str

    primary_theme: str
    secondary_theme_optional: str

    primary_claim_ids: tuple[str, ...]
    secondary_claim_ids: tuple[str, ...]
    supporting_claim_ids: tuple[str, ...]
    deferred_to_evidence_claim_ids: tuple[str, ...]

    thesis: str
    explanation: tuple[str, ...]
    strengths: tuple[str, ...]
    challenges: tuple[str, ...]
    practical_expression: tuple[str, ...]
    summary_bullets: tuple[str, ...]

    bazi_crosscheck: dict

    #: Everything the selection set aside, verbatim, for the card's *Các yếu tố bổ sung* facet.
    deferred_strengths: tuple[str, ...] = ()
    deferred_challenges: tuple[str, ...] = ()
    #: Scope framing that must travel with a meaning ("đọc theo cung đang xét"). Level 3, not level
    #: 2 — see the composer. Kept on the plan so "where did it go?" has an answer in the object.
    scope_conditions: tuple[str, ...] = ()

    primary_rule_ids: tuple[str, ...] = ()
    secondary_rule_ids: tuple[str, ...] = ()
    supporting_rule_ids: tuple[str, ...] = ()
    deferred_rule_ids: tuple[str, ...] = ()
    considered_themes: tuple[dict, ...] = ()
    #: §28 — true when the only thing available to lead was a frame that fires on every chart, so
    #: this reading really could be shown to most readers. Reported, never papered over.
    generic_reading_risk: bool = False
    authority: str = AUTHORITY
    policy_ref: str = NARRATIVE_POLICY_REF

    @property
    def is_empty(self) -> bool:
        return not self.primary_theme

    @property
    def primary_theme_vi(self) -> str:
        return ps.DIMENSION_THEME.get(self.primary_theme, "")

    @property
    def secondary_theme_vi(self) -> str:
        return ps.DIMENSION_THEME.get(self.secondary_theme_optional, "")

    def reader_text(self) -> tuple[str, ...]:
        """Every string this plan can put in front of a reader. What the audits count."""
        return (self.thesis, *self.explanation, *self.strengths, *self.challenges,
                *self.practical_expression, *self.summary_bullets)

    def paragraph_trace(self) -> tuple[dict, ...]:
        """§30 — for every reader-visible block, what supports it.

        The reader never sees any of this. What it buys is that *"which rules support this
        paragraph?"* has a mechanical answer instead of an argument, including for the blocks whose
        words came from a closed vocabulary rather than from a rule: those cite the **dimension**,
        and the dimension cites the rules that declared it, so the chain still ends at approved
        claims rather than at a table someone wrote.
        """
        rows: list[dict] = []

        def row(block: str, text: str, *, rule_ids=(), claim_ids=(), dimensions=(),
                vocabulary: str = "") -> None:
            if not text:
                return
            rows.append({
                "block": block,
                "text": text,
                "ruleIds": list(rule_ids),
                "claimIds": list(claim_ids),
                "dimensions": list(dimensions),
                "vocabulary": vocabulary,
            })

        row("thesis", self.thesis, rule_ids=self.primary_rule_ids,
            claim_ids=self.primary_claim_ids,
            dimensions=tuple(d for d in (self.primary_theme, self.secondary_theme_optional) if d),
            vocabulary="TOPIC_SUBJECT+DIMENSION_THESIS")
        for index, para in enumerate(self.explanation):
            if index == 0:
                row("explanation", para, rule_ids=self.primary_rule_ids,
                    claim_ids=self.primary_claim_ids, dimensions=(self.primary_theme,),
                    vocabulary="rule.luan_giai_vi")
            elif para == DIMENSION_DEPTH.get(self.primary_theme, ""):
                row("explanation", para, rule_ids=self.primary_rule_ids,
                    claim_ids=self.primary_claim_ids, dimensions=(self.primary_theme,),
                    vocabulary="DIMENSION_DEPTH")
            else:
                row("explanation", para, rule_ids=self.secondary_rule_ids,
                    claim_ids=self.secondary_claim_ids,
                    dimensions=(self.secondary_theme_optional,), vocabulary="rule.luan_giai_vi")
        selected_rules = tuple(self.primary_rule_ids) + tuple(self.secondary_rule_ids)
        selected_claims = tuple(self.primary_claim_ids) + tuple(self.secondary_claim_ids)
        selected_dims = tuple(d for d in (self.primary_theme, self.secondary_theme_optional) if d)
        for text in self.strengths:
            row("strength", text, rule_ids=selected_rules, claim_ids=selected_claims,
                dimensions=selected_dims, vocabulary="rule.positive_expression_vi")
        for text in self.challenges:
            row("challenge", text, rule_ids=selected_rules + self.supporting_rule_ids,
                claim_ids=selected_claims + self.supporting_claim_ids,
                dimensions=selected_dims, vocabulary="rule.risk_expression_vi")
        for text in self.practical_expression:
            dim = next((d for d in selected_dims if DIMENSION_MANIFESTATION.get(d) == text), "")
            row("practical", text, rule_ids=selected_rules, claim_ids=selected_claims,
                dimensions=(dim,) if dim else selected_dims,
                vocabulary="DIMENSION_MANIFESTATION")
        for text in self.summary_bullets:
            row("summary", text, rule_ids=selected_rules, claim_ids=selected_claims,
                dimensions=selected_dims, vocabulary="rule.user_summary_vi")
        return tuple(rows)

    def to_dict(self) -> dict:
        return {
            "topicId": self.topic_id,
            "primaryTheme": self.primary_theme,
            "primaryThemeVi": self.primary_theme_vi,
            "secondaryThemeOptional": self.secondary_theme_optional,
            "secondaryThemeVi": self.secondary_theme_vi,
            "primaryClaimIds": list(self.primary_claim_ids),
            "secondaryClaimIds": list(self.secondary_claim_ids),
            "supportingClaimIds": list(self.supporting_claim_ids),
            "deferredToEvidenceClaimIds": list(self.deferred_to_evidence_claim_ids),
            "thesis": self.thesis,
            "explanation": list(self.explanation),
            "strengths": list(self.strengths),
            "challenges": list(self.challenges),
            "practicalExpression": list(self.practical_expression),
            "summaryBullets": list(self.summary_bullets),
            "baziCrosscheck": dict(self.bazi_crosscheck),
            "deferredStrengths": list(self.deferred_strengths),
            "deferredChallenges": list(self.deferred_challenges),
            "scopeConditions": list(self.scope_conditions),
            "primaryRuleIds": list(self.primary_rule_ids),
            "secondaryRuleIds": list(self.secondary_rule_ids),
            "supportingRuleIds": list(self.supporting_rule_ids),
            "deferredRuleIds": list(self.deferred_rule_ids),
            "paragraphTrace": [dict(r) for r in self.paragraph_trace()],
            "consideredThemes": [dict(t) for t in self.considered_themes],
            "genericReadingRisk": self.generic_reading_risk,
            "authority": self.authority,
            "policyRef": self.policy_ref,
        }


def _claims_for(rule_ids, claim_ids_by_rule) -> tuple[str, ...]:
    if not claim_ids_by_rule:
        return ()
    return _dedupe(cid for rid in rule_ids for cid in claim_ids_by_rule.get(rid, ()))


def _compose(subject: str, themes: list[ThemeCandidate], firings: list[pi.Firing],
             modifiers: list[pi.Firing], claim_ids_by_rule, topic_id: str,
             cross: dict, *, period: bool = False) -> TopicNarrativePlan:
    """The shared composition. Topics and periods differ only in their subject and their inputs."""
    if not themes:
        return TopicNarrativePlan(
            topic_id=topic_id, primary_theme="", secondary_theme_optional="",
            primary_claim_ids=(), secondary_claim_ids=(), supporting_claim_ids=(),
            deferred_to_evidence_claim_ids=(), thesis="", explanation=(), strengths=(),
            challenges=(), practical_expression=(), summary_bullets=(), bazi_crosscheck=cross)

    primary = themes[0]
    # §5's optional second theme is simply the next best candidate. An earlier version preferred the
    # next candidate carried by a *different* rule, which sounds like variety and is not: on the
    # fixture it pushed RELATIONSHIP past *mức gắn bó* — the second-strongest, on-topic axis — down
    # to *cách dùng nguồn lực*, and then repeated that same off-topic line on four cards. Redundancy
    # is a property of the explanation, so it is handled where it happens: the secondary paragraph
    # below is added only when the secondary's lead rule is not the primary's.
    secondary = themes[1] if len(themes) > 1 else None

    by_id = {f.rule_id: f for f in firings}
    primary_lead = by_id.get(primary.lead_rule_id)
    secondary_lead = by_id.get(secondary.lead_rule_id) if secondary else None

    selected_dims = {primary.dimension} | ({secondary.dimension} if secondary else set())
    selected = [f for f in firings if selected_dims & set(f.rule.dimensions)]
    selected_ids = {f.rule_id for f in selected}
    deferred = [f for f in firings if f.rule_id not in selected_ids]

    # -- the five blocks, each with one job (§23) ----------------------------------------------
    # §19/§20 ask a period for a statement about **emphasis**, not for a trait: "Giai đoạn này nhấn
    # mạnh việc tái tổ chức nền tảng sống…". A natal thesis in a period's mouth also reads as a
    # duplicate, because a period is read from the natal meanings of the palaces it activates — so
    # the year that activates Phu Thê was opening with the same sentence as the Tình cảm card.
    if period:
        names = [ps.DIMENSION_THEME.get(d, "") for d in
                 (primary.dimension, secondary.dimension if secondary else "") if d]
        names = [n for n in names if n]
        thesis = f"{subject} nhấn vào {' và '.join(names)}." if names else ""
    else:
        thesis = f"{subject} {DIMENSION_THESIS.get(primary.dimension, '')}".strip()

    explanation: list[str] = []
    if primary_lead is not None:
        explanation.append(_person(primary_lead.rule.luan_giai_vi))
    depth = DIMENSION_DEPTH.get(primary.dimension, "")
    if depth:
        explanation.append(depth)
    if secondary_lead is not None and secondary_lead.rule_id != primary.lead_rule_id:
        explanation.append(f"{_SECONDARY_LEAD_IN} {_person(secondary_lead.rule.luan_giai_vi)}")
    # Scope framing ("Đọc theo cung đang xét, không phải là đánh giá tốt xấu cho cả lá số") is kept
    # and carried to level 3 rather than shown here. It is identical on every chart that fires the
    # rule, so as a fourth paragraph it lengthened every card by the one thing guaranteed not to
    # distinguish it — §28's genericness risk, added by the composer itself.
    conditions = _dedupe(_person(c) for f in selected for c in f.rule.conditions_vi)

    # The selected firings are ordered so the rule that produced the thesis speaks first. Without
    # this the fixture's personality card argued for decisiveness and then opened its strengths with
    # *"Đáng tin, giữ được cái đã có"* — both approved, both selected, and the wrong one leading.
    def _selected_order(f: pi.Firing) -> tuple:
        return (
            0 if f.rule_id == primary.lead_rule_id else 1,
            0 if secondary and f.rule_id == secondary.lead_rule_id else 1,
            0 if primary.dimension in f.rule.dimensions else 1,
            ps._priority(f),  # noqa: SLF001
            f.rule_id,
        )

    ordered_selected = sorted(selected, key=_selected_order)
    strengths = _dedupe(s for f in ordered_selected
                        for s in _reader_lines(f.rule.positive_expression_vi))
    challenges = _dedupe(c for f in ordered_selected
                         for c in _reader_lines(f.rule.risk_expression_vi))
    # A modifier has no tendency to be a theme of, but it does qualify the selected one, so its
    # risk half is admitted when there is room. Its positive half is not: a modifier that reads
    # well is the selected theme reading well, which the theme's own line already says.
    challenges = _dedupe([*challenges,
                          *(c for f in modifiers for c in _reader_lines(f.rule.risk_expression_vi))])

    practical = _dedupe(
        DIMENSION_MANIFESTATION[d] for d in
        ([primary.dimension] + ([secondary.dimension] if secondary else []))
        if d in DIMENSION_MANIFESTATION
    )

    summary_candidates = [f.rule.user_summary_vi for f in
                          ([primary_lead] if primary_lead else []) +
                          ([secondary_lead] if secondary_lead else [])]
    summary_candidates += [f.rule.user_summary_vi for f in ordered_selected]
    summary = _dedupe(_person(s) for s in summary_candidates
                      if s and user_copy.is_noi_gon_ready(s))

    deferred_strengths = _dedupe(
        _person(s) for f in deferred for s in f.rule.positive_expression_vi
        if _person(s) not in strengths[:MAX_STRENGTHS])
    deferred_challenges = _dedupe(
        _person(c) for f in deferred for c in f.rule.risk_expression_vi
        if _person(c) not in challenges[:MAX_CHALLENGES])

    primary_rules = tuple(dict.fromkeys(
        f.rule_id for f in selected if primary.dimension in f.rule.dimensions))
    secondary_rules = tuple(dict.fromkeys(
        f.rule_id for f in selected
        if secondary and secondary.dimension in f.rule.dimensions and f.rule_id not in primary_rules
    )) if secondary else ()
    deferred_rules = tuple(dict.fromkeys(f.rule_id for f in deferred))
    modifier_rules = tuple(dict.fromkeys(f.rule_id for f in modifiers))

    return TopicNarrativePlan(
        topic_id=topic_id,
        primary_theme=primary.dimension,
        secondary_theme_optional=(secondary.dimension if secondary else ""),
        primary_claim_ids=_claims_for(primary_rules, claim_ids_by_rule),
        secondary_claim_ids=_claims_for(secondary_rules, claim_ids_by_rule),
        supporting_claim_ids=_claims_for(modifier_rules, claim_ids_by_rule),
        deferred_to_evidence_claim_ids=_claims_for(deferred_rules, claim_ids_by_rule),
        thesis=thesis,
        explanation=tuple(_dedupe(explanation)[:MAX_EXPLANATION_PARAGRAPHS]),
        strengths=strengths[:MAX_STRENGTHS],
        challenges=challenges[:MAX_CHALLENGES],
        practical_expression=practical[:MAX_PRACTICAL],
        summary_bullets=summary[:MAX_SUMMARY_BULLETS],
        bazi_crosscheck=cross,
        scope_conditions=conditions,
        deferred_strengths=deferred_strengths,
        deferred_challenges=deferred_challenges,
        primary_rule_ids=primary_rules,
        secondary_rule_ids=secondary_rules,
        supporting_rule_ids=modifier_rules,
        deferred_rule_ids=deferred_rules,
        considered_themes=tuple(c.to_dict() for c in themes),
        generic_reading_risk=not primary.discriminating,
    )


def _compact_crosscheck(chart: dict, topic_id: str) -> dict:
    """§21 — one sentence, whichever verdict comes back. Never a second mini-reading.

    The block this replaced appended *every* Bát Tự reading line to the card plus the verdict and
    its explanation, which on a REINFORCES verdict is a second paragraph making the same point the
    Tử Vi side had just made at length.
    """
    cross = product_crosscheck.crosscheck(chart, topic_id)
    if cross.verdict == product_crosscheck.VERDICT_NO_CLEAR_SIGNAL:
        line = "Bát Tự chưa cho tín hiệu đủ rõ để đối chiếu ở phần này."
    elif cross.verdict == product_crosscheck.VERDICT_REINFORCES:
        names = " và ".join(ps.DIMENSION_THEME.get(d, d) for d in cross.shared_dimensions[:2])
        line = f"Bát Tự đọc độc lập cũng chỉ về {names}." if names else cross.explanation_vi
    elif cross.verdict == product_crosscheck.VERDICT_DIFFERS:
        line = ("Bát Tự nghiêng về một chiều khác với Tử Vi ở phần này, nên đây là chỗ nên đọc kỹ "
                "hơn là chốt nhanh.")
    else:
        line = "Bát Tự nói về một mặt khác của cùng phần này, không mâu thuẫn."
    return {
        "verdict": cross.verdict,
        "verdictVi": cross.verdict_vi,
        "line": line,
        "baziRuleIds": list(cross.bazi_rule_ids),
        "tuviRuleIds": list(cross.tuvi_rule_ids),
        "sharedDimensions": list(cross.shared_dimensions),
    }


def plan_topic(chart: dict, topic_id: str,
               claim_ids_by_rule: dict[str, tuple[str, ...]] | None = None) -> TopicNarrativePlan:
    """One topic's narrative plan: one thesis, at most one secondary theme, the rest deferred."""
    all_firings = pi.firings_for_topic(chart, topic_id)
    firings = [f for f in all_firings if not f.rule.is_modifier]
    modifiers = [f for f in all_firings if f.rule.is_modifier]
    cross = _compact_crosscheck(chart, topic_id)
    themes = rank_themes(firings, TOPIC_DIMENSION_AFFINITY.get(topic_id, frozenset()))
    subject = TOPIC_SUBJECT.get(topic_id, "Phần này")
    return _compose(subject, themes, firings, modifiers, claim_ids_by_rule, topic_id, cross)


def plan_period(chart: dict, period_kind: str, palaces: tuple[str, ...],
                claim_ids_by_rule: dict[str, tuple[str, ...]] | None = None,
                *, lead_palace: str = "") -> TopicNarrativePlan:
    """§19/§20 — a period gets one thesis too, and the activation list stays at level 3.

    Period activation *is* the ranking input §4 asks for: only firings on the activated palaces are
    considered at all, so a decade cannot be given a theme from a palace it does not touch.

    ``lead_palace`` is the period's **own** cung — the đại vận Mệnh, the first entry of the engine's
    activation list. It re-orders the candidates; it never adds one, so §20's gate is untouched and a
    period still cannot say anything the natal reading would not.

    Why it is not optional in practice
    ----------------------------------

    A đại vận activates its own palace *and its tam phương tứ chính*, and a triad is shared by the
    palaces four apart on the board: the decade on Mệnh and the decade on Tài Bạch touch the very
    same four cung. With the palaces as an unordered set, ``plan_period`` was therefore handed
    identical input for up to four of a chart's twelve decades and returned the identical paragraph
    — measured at similarity **1.000**, sixteen colliding pairs across three charts. That was
    invisible while only the current decade had a reading; the moment every decade has one, it is
    the reader seeing the same "luận giải" word for word under three different age ranges.

    Leading with the period's own cung removes it — **0 colliding pairs across 14 charts × 12
    decades** — and it is what the doctrine already says: a đại vận is read from the palace it runs
    on, then from what that palace sees. It is a two-step preference, because one step was not
    enough: dimension affinity alone still left collisions where two palaces declared the same
    dimensions (2 pairs / 14 charts), so a theme whose *leading firing* actually fired on this
    decade's own cung is preferred outright, and affinity breaks the ties beneath it.
    """
    evaluated = pi.evaluate(chart)
    firings = [f for f in evaluated if f.palace in palaces and not f.rule.is_modifier]
    modifiers = [f for f in evaluated if f.palace in palaces and f.rule.is_modifier]

    # §25 — DOMAIN FIRST, MODIFIER SECOND. The engine emits a per-star firing only for Mệnh, so a
    # decade running on any other palace had **no** ``DOMAIN_CORE`` among its inputs at all, and the
    # most specific thing left was whatever Tứ Hóa or Tràng Sinh stage sat there. That is how the
    # current đại vận card opened "Hóa khí này đưa thêm ma sát, sự dính mắc và chi phí công sức vào
    # lĩnh vực mà nó rơi vào." — §26's rejected sentence, telling the reader how a domain is modified
    # before telling them which domain it is.
    #
    # Rebuilding the resident core from the same approved ``PR_STAR_AT_MENH_*`` content Mệnh already
    # reads gives the period a domain to lead with, and :data:`_SPECIFICITY` — which is
    # ``ps.SCOPE_PRIORITY`` — then ranks it above the transformation with no change to the ranking
    # rule. A vô chính diệu palace yields no core and is left exactly as it was.
    if not any(sr.is_domain_core(f) for f in firings):
        existing = {(f.rule_id, f.palace) for f in firings}
        rebuilt = [f for palace in palaces
                   for f in sr.domain_core_firings(chart, palace)
                   if (f.rule_id, f.palace) not in existing]
        if rebuilt:
            firings = rebuilt + firings

    own = [f for f in firings if f.palace == lead_palace] if lead_palace else []
    affinity = frozenset(ps.ordered_dimensions(own)) if own else frozenset()
    themes = rank_themes(firings, affinity)
    if lead_palace:
        # A stable sort, so everything the rank tuple decided survives underneath it and only the
        # "whose cung is this?" question is answered first.
        themes = sorted(themes, key=lambda t: 0 if t.lead_palace == lead_palace else 1)
    subject = PERIOD_SUBJECT.get(period_kind, "Giai đoạn này")
    cross = {"verdict": product_crosscheck.VERDICT_NO_CLEAR_SIGNAL, "verdictVi": "",
             "line": "", "baziRuleIds": [], "tuviRuleIds": [], "sharedDimensions": []}
    return _compose(subject, themes, firings, modifiers, claim_ids_by_rule, period_kind, cross,
                    period=True)


def plan_all(chart: dict,
             claim_ids_by_rule: dict[str, tuple[str, ...]] | None = None
             ) -> dict[str, TopicNarrativePlan]:
    return {topic: plan_topic(chart, topic, claim_ids_by_rule) for topic in pi.TOPIC_IDS}


# --- Reporting -----------------------------------------------------------------------------------


def audit(chart: dict) -> dict:
    """§27/§28's per-topic measurement, computed rather than described."""
    rows: dict[str, dict] = {}
    for topic in pi.TOPIC_IDS:
        plan = plan_topic(chart, topic)
        words = sum(len(t.split()) for t in plan.reader_text())
        rows[topic] = {
            "hasPrimaryTheme": bool(plan.primary_theme),
            "primaryTheme": plan.primary_theme,
            "secondaryTheme": plan.secondary_theme_optional,
            "strengthCount": len(plan.strengths),
            "challengeCount": len(plan.challenges),
            "practicalCount": len(plan.practical_expression),
            "summaryCount": len(plan.summary_bullets),
            "explanationParagraphs": len(plan.explanation),
            "deferredClaimCount": len(plan.deferred_to_evidence_claim_ids),
            "deferredRuleCount": len(plan.deferred_rule_ids),
            "genericReadingRisk": plan.generic_reading_risk,
            "wordCount": words,
        }
    with_theme = sum(1 for r in rows.values() if r["hasPrimaryTheme"])
    return {
        "policyRef": NARRATIVE_POLICY_REF,
        "topics": rows,
        "topicsWithPrimaryTheme": with_theme,
        "topicCount": len(pi.TOPIC_IDS),
        "genericReadingRiskCount": sum(1 for r in rows.values() if r["genericReadingRisk"]),
    }


def selftest() -> list[str]:
    """Invariants of this module's own vocabularies. Runs at import, like every policy table here."""
    problems: list[str] = []
    for topic in pi.TOPIC_IDS:
        if topic not in TOPIC_SUBJECT:
            problems.append(f"topic {topic} không có chủ ngữ luận đề")
        if topic not in TOPIC_DIMENSION_AFFINITY:
            problems.append(f"topic {topic} không khai báo chiều gần với chủ đề")
    for dim in pi.DIMENSIONS:
        if dim not in DIMENSION_THESIS:
            problems.append(f"dimension {dim} không có mệnh đề luận điểm")
        if dim not in DIMENSION_DEPTH:
            problems.append(f"dimension {dim} không có đoạn khai triển")
        if dim not in DIMENSION_MANIFESTATION:
            problems.append(f"dimension {dim} không có biểu hiện thực tế")
    for topic, dims in TOPIC_DIMENSION_AFFINITY.items():
        for dim in dims:
            if dim not in pi.DIMENSIONS:
                problems.append(f"{topic}: chiều {dim} ngoài từ vựng đã đóng")
    for source_name, source in (("THESIS", DIMENSION_THESIS), ("DEPTH", DIMENSION_DEPTH),
                                ("MANIFESTATION", DIMENSION_MANIFESTATION)):
        for key, text in source.items():
            bad = pi._scan(text, pi.FORBIDDEN_ABSOLUTES + pi.FORBIDDEN_SUBJECTS)  # noqa: SLF001
            if bad:
                problems.append(f"{source_name}/{key}: ngôn ngữ bị cấm {bad}")
    # §10's whole point: this table may not contain an instruction. Checked here rather than in a
    # test, so an edit that reintroduces advice cannot even import.
    for key, text in DIMENSION_MANIFESTATION.items():
        if not user_copy.is_descriptive(text):
            problems.append(f"MANIFESTATION/{key}: là lời khuyên chứ không phải mô tả")
    for key, text in TOPIC_SUBJECT.items():
        if re.search(r"[.!?]$", text):
            problems.append(f"SUBJECT/{key}: chủ ngữ không được là một câu hoàn chỉnh")
    return problems


_PROBLEMS = selftest()
if _PROBLEMS:  # pragma: no cover - a broken edit to this module
    raise ValueError("topic narrative policy không hợp lệ: " + "; ".join(_PROBLEMS))
del _PROBLEMS
