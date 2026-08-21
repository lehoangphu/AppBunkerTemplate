"""§1.4's synthesis layer — what the chart's architecture *adds up to*, not what sits where.

Why this module exists
======================

:mod:`architecture` fixed the ordering complaint: 1.4 opens with the chart's chính tinh architecture
instead of with a flank at Thiên Di. It did not fix the reading, and neither did the first pass at
this module. What 1.4 rendered was an inventory, then a *symmetrical* reading of two groups — and a
reader still could not say what the chart's backbone was.

The bar this module answers is now stated in four questions a reader must be able to answer after
1.4:

    "Xương sống của lá số tôi nằm ở đâu?"
    "Những phần nào của cuộc đời gắn chặt với nhau?"
    "Có lực lớn thứ hai hoặc mâu thuẫn đáng chú ý nào không?"
    "Điều gì app biết chắc, và điều gì app cố ý chưa kết luận?"

It is a **third read model over two existing ones** — :class:`architecture.MajorChartArchitecture`
for the structure and :func:`product_interpretation.evaluate` for the approved meanings — and it
introduces no meaning of its own.

The four rules that keep it honest
==================================

**1. Prominence comes from position, never from how many rules exist.** The chart's backbone is the
Mệnh tam hợp — Mệnh, Quan Lộc, Tài Bạch — because Mệnh is where the chart is read from, and its
trine is fixed by construction. The second structural anchor is Thân, and the third is the trine
facing Mệnh. That order is geometry and is the same on every chart ever cast; what varies is which
chính tinh systems hold each and what the approved meanings on them converge on.

This replaces the previous pass's *lead by weight*, which compared how many distinct rules had fired
on each group and gave the heavier one the headline —

    ~~"Phần đã luận được của lá số dồn về phía Mệnh – Quan Lộc – Tài Bạch…"~~

— a sentence that describes **the registry's coverage, not the chart**. Two charts with identical
geometry would have swapped headlines the day a rule was added to one palace. Rule counts are
evidence and confidence; they are never importance, and nothing here ranks one architecture above
another by counting.

**2. A ``STAR_FAMILY`` name licenses nothing.** *Tử Phủ Vũ Tướng = quản trị*, *Sát Phá Tham = biến
động*: both are doctrine, neither is in this ruleset, and a set name is evidence only for **where its
stars sit**. The direction of derivation is strictly one-way:

    geometry says *where* the approved meanings are  →  the approved meanings say *what*

Every theme named below comes from :data:`product_synthesis.DIMENSION_THEME`, keyed by a dimension an
approved rule actually declared on a palace in that group. Remove the rules and the synthesis empties
out, whatever the star sets are called.

**3. A modifier may modify an architecture. It may never define one.** This is the rule the previous
pass broke, and it broke it in the exact shape the brief names. :func:`deep_interpretation._substantive`
drops brightness, Tuần/Triệt and vô chính diệu, but **Tràng Sinh and Tứ Hóa are not in
``pi.MODIFIER_SCOPES``** — they are palace-scoped, so they legitimately carry a topic — and that let
them build architecture-level theses on their own. On the reference chart the far group's entire
theme was

    "Phía Thiên Di – Phu Thê – Phúc Đức lặp lại quanh sắc thái của giai đoạn, qua Dưỡng tại Phu Thê
     và Tử tại Thiên Di."

— two Tràng Sinh stages and nothing else — and the chart's headline tension ran between *độ ổn định*
and *nhịp thay đổi* where the whole *nhịp thay đổi* half was Mộc Dục, Tuyệt and Tử. A reader was
being told the shape of their life from three stage markers.

So this module applies :data:`ARCH_MODIFIER_SCOPES` **on top of** ``_substantive``, and the thesis is
selected from what is left. The excluded firings are not deleted: they are named in
:attr:`ArchitectureSynthesis.withheld`, so "we had no basis" and "we forgot" cannot look alike.

This is deliberately a **1.4-local** definition and not an edit to ``pi.MODIFIER_SCOPES``. A Tràng
Sinh stage is a real, publishable statement about the palace it fell on, and §2.x is right to read
it. What it must not do is decide what the whole chart is shaped like.

**4. Symmetry is not owed to anybody.** The previous pass wrote a paragraph per group whether or not
the second one had anything behind it. The approved ruleset attaches substantive meaning to Mệnh
(via ``STAR_AT_MENH`` and ``MENH_CUC_RELATION``) and to Thân's palace (via ``THAN_CU``) — so on most
charts the facing trine has structural facts and no approved meaning at all. The honest reading is
to say so and stop, which is what :data:`TPL_FACING_SPARSE` does. Filling that space with modifiers
is how rule 3 got broken in the first place.

What "converge" means, precisely
================================

A dimension is a **theme of a group** when at least :data:`CONVERGENCE_MIN_RULES` *distinct* core
rules firing on that group's palaces declared it. Two rules, not two firings: the same rule landing
twice is one fact said twice. A group with no dimension declared twice is reported as having none
rather than being handed its loudest single rule.

And what a "pull" is
====================

A pull is an opposed pair from :data:`product_synthesis.OPPOSED_DIMENSIONS` that the chart declared
**on both halves, out of substantive core, independently**. All three words are load-bearing:

* *substantive core* — a tension built out of Tràng Sinh is rule 3 again, one level up;
* *both halves* — nothing is invented for a chart that declared one;
* *independently* — each half needs at least one core rule the other half does not also have, or the
  "tension" is a single rule declaring two opposed dimensions and being read as a conflict with
  itself.

Tension is **not** mandatory, and on this ruleset most charts will not qualify. That is the intended
outcome: a pull that survives these three tests is worth the reader's attention, and one that does
not is reported as withheld rather than manufactured. 1.4 still does not re-explain what a tension
*is* — §1.6 owns that — it owns only where in the frame each half sits.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import architecture as arch_mod
from . import deep_interpretation as di
from . import product_interpretation as pi
from . import product_synthesis as ps

AUTHORITY = "FR_ARCHITECTURE_SYNTHESIS_v1"
RULE_SYNTHESIS = "RULE_MAJOR_CHART_ARCHITECTURE_SYNTHESIS_v1"
RULE_VERSION = "2.0"

#: The chart's backbone and the trine facing it, as palace roles. Fixed on every chart — see rule 1
#: in the module docstring on why this is geometry rather than a choice.
SPINE_PALACES: tuple[str, ...] = ("Mệnh", "Quan Lộc", "Tài Bạch")
FACING_PALACES: tuple[str, ...] = ("Thiên Di", "Phu Thê", "Phúc Đức")

#: Retained under their previous names because :mod:`reading_v2` and the section's checks address the
#: two groups positionally. ``near`` is the backbone; ``far`` is the trine facing it.
NEAR_PALACES = SPINE_PALACES
FAR_PALACES = FACING_PALACES

SIDE_NEAR = "near"
SIDE_FAR = "far"

#: Scopes that may **modify** an architecture but never define one, on top of everything
#: :func:`deep_interpretation._substantive` already drops (brightness, Tuần/Triệt, vô chính diệu,
#: frame firings and methodology lines). Tràng Sinh and Tứ Hóa are absent from ``pi.MODIFIER_SCOPES``
#: because they are palace-scoped and carry a real topic — which is correct everywhere except here.
#: See rule 3 in the module docstring for what it cost to leave them in.
ARCH_MODIFIER_SCOPES: frozenset[str] = frozenset({pi.SCOPE_TRANG_SINH, pi.SCOPE_TU_HOA})

#: How many distinct core rules must declare a dimension before it is called a theme of a group.
CONVERGENCE_MIN_RULES = 2

#: How many distinct core rules each half of an opposed pair needs before the pair may be read as the
#: chart's pull. The same floor as a theme, for the same reason: a tension is a relation between two
#: things that each had to earn being called something.
PULL_MIN_RULES = CONVERGENCE_MIN_RULES

#: How many themes and subjects a sentence may name before it stops reading as prose and starts
#: reading as a list. ``user_copy.is_technical_list`` treats a run of delimiter-separated fragments as
#: engine output, and it is not wrong to.
MAX_THEMES = 2
MAX_SUBJECTS = 3

BUILD_ERRORS = (KeyError, TypeError, ValueError, AttributeError, IndexError)


# --- the declared templates -------------------------------------------------------------------------
#
# Every sentence this module composes, declared rather than formatted inline for the same reason
# :data:`deep_interpretation.DEEP_TEMPLATES` is: the reading-level drift checks assert that every
# composed sentence is either approved text or a declared template, which turns "no invented prose"
# from a habit into a property. Each carries a fixed, recognisable stem so the compiled regex cannot
# quietly match anything else.

# Kết luận lớn — where the backbone is, and whether the chart's centre of gravity sits on it.
TPL_SPINE = "Xương sống của lá số này là trục {spine}: {seats}."
TPL_SPINE_VCD = ("Xương sống của lá số này vẫn là trục {spine}, nhưng Mệnh không có chính tinh tọa "
                 "thủ nên trục ấy mượn cấu trúc từ các cung hội chiếu: {seats}.")
TPL_SPINE_BARE = ("Xương sống của lá số này là trục {spine}, dù không cung nào trên trục có chính "
                  "tinh tọa thủ.")
TPL_SPINE_LINK = ("Ba cung ấy là {domains}, nên điều đáng chú ý không nằm ở từng sao riêng lẻ mà ở "
                  "chỗ ba phần ấy nằm trên cùng một trục.")
TPL_THAN_ON_SPINE = "Thân cư {palace}, tức trọng tâm cuộc đời cũng đặt ngay trên trục ấy."
TPL_THAN_OFF_SPINE = ("Thân cư {palace}, nằm ngoài trục ấy, nên trọng tâm cuộc đời không trùng hoàn "
                      "toàn với phần lõi.")

# Luận giải — what the approved meanings on the backbone actually make.
TPL_SPINE_HOLDERS = "Về chính tinh, trục {spine} do {systems} giữ."
TPL_SPINE_THEMES = "Những ý nghĩa đã được phép luận trên trục này lặp lại quanh {themes}, qua {subjects}."
TPL_SPINE_MECHANISM = ("Vì trục ấy đi qua cả {others}, {themes} không dừng lại ở một nét tính cách: "
                       "khi một phần đổi nhịp, hai phần còn lại thường khó đứng hoàn toàn bên ngoài.")
TPL_SPINE_SPARSE = ("Trên trục này chưa có hướng nào được hai căn cứ khác nhau cùng nêu, nên phần "
                    "luận chung của bộ khung được để mở thay vì suy thêm.")

# Lực thứ hai / mâu thuẫn — the facing trine, Thân's own ground, and a pull only when it is earned.
TPL_FACING_HOLDERS = "Phía đối diện trục ấy là {facing}, do {systems} giữ."
TPL_FACING_PLAIN = "Phía đối diện trục ấy là {facing}."
TPL_FACING_THEMES = "Phía này lặp lại quanh {themes}, qua {subjects}."
TPL_FACING_SPARSE = ("Phía này chưa có hướng nào được hai căn cứ khác nhau cùng nêu, nên ở đây chỉ "
                     "ghi nhận cấu trúc chứ không luận thêm.")
TPL_THAN_GROUND = "Riêng {palace} — nơi Thân cư — là chỗ lá số được phép nói tới {themes}."
TPL_PULL_LOCATED = ("Lực kéo lớn nhất trong bộ khung chạy giữa {theme_a} và {theme_b}: {theme_a} "
                    "được nêu ở {palaces_a}, {theme_b} ở {palaces_b}.")
TPL_PULL_ACROSS = ("Hai đầu của lực kéo này rơi vào hai nhóm khác nhau, nên đây là chỗ trục lõi và "
                   "phía đối diện không cùng hướng.")
TPL_PULL_WITHIN = ("Cả hai đầu đều nằm gọn trong nhóm {side}, nên lực kéo này là chuyện bên trong "
                   "một phía chứ không phải giữa hai phía.")
TPL_PULL_SPREAD = ("Cả hai đầu đều có mặt ở cả hai nhóm, nên lực kéo này chạy khắp bộ khung chứ "
                   "không khu trú ở một phía.")
TPL_PULL_ECHO = ("Phần {theme_one} chỉ được nêu ở phía {side_one}, còn {theme_both} có mặt ở cả "
                 "hai phía, nên đầu kéo đó đến từ cả trong lẫn ngoài.")
TPL_PULL_COEXIST = ("Hai nhóm chiếu thẳng vào nhau qua trục Mệnh – Thiên Di, nên {theme_a} và "
                    "{theme_b} luôn nằm trong cùng một tầm nhìn chứ không thay phiên nhau.")
TPL_PULL_UNQUALIFIED = ("Có cặp kéo ngược xuất hiện trên sáu cung này, nhưng chưa đủ căn cứ độc lập "
                        "ở cả hai đầu, nên ở đây không dựng thành một mâu thuẫn lớn.")

# §2.x's one line of architecture context. Position only — see :func:`context_line`.
TPL_CONTEXT_SIDE = "Trong bộ khung của lá số, {palaces} thuộc nhóm {side}."
TPL_CONTEXT_BOTH = ("Trục này bắc qua cả hai nhóm của bộ khung: {near} ở một phía, {far} ở phía "
                    "kia.")

#: Published so :func:`fate_reader.reading_v2.structural_patterns` can compile them. Order is not
#: significant; completeness is.
ARCHITECTURE_TEMPLATES: tuple[str, ...] = (
    TPL_SPINE, TPL_SPINE_VCD, TPL_SPINE_BARE, TPL_SPINE_LINK,
    TPL_THAN_ON_SPINE, TPL_THAN_OFF_SPINE,
    TPL_SPINE_HOLDERS, TPL_SPINE_THEMES, TPL_SPINE_MECHANISM, TPL_SPINE_SPARSE,
    TPL_FACING_HOLDERS, TPL_FACING_PLAIN, TPL_FACING_THEMES, TPL_FACING_SPARSE, TPL_THAN_GROUND,
    TPL_PULL_LOCATED, TPL_PULL_ACROSS, TPL_PULL_WITHIN, TPL_PULL_SPREAD, TPL_PULL_ECHO,
    TPL_PULL_COEXIST, TPL_PULL_UNQUALIFIED,
    TPL_CONTEXT_SIDE, TPL_CONTEXT_BOTH,
)


# --- the records --------------------------------------------------------------------------------


@dataclass(frozen=True)
class SideEvidence:
    """One of the two groups, with what the **core** rules on it actually converged on."""

    key: str
    palaces: tuple[str, ...] = ()
    #: ``dimension -> the distinct core rule ids that declared it here``, so every theme below can be
    #: traced to the firings that produced it rather than asserted.
    rules_by_dimension: dict[str, tuple[str, ...]] = field(default_factory=dict)
    subjects_by_dimension: dict[str, tuple[str, ...]] = field(default_factory=dict)
    systems: tuple[str, ...] = ()
    rule_ids: tuple[str, ...] = ()
    #: What was on this group and was **excluded from thesis selection** as a modifier, as
    #: ``(subject, scope)``. Carried so the exclusion is reportable rather than invisible.
    modifiers: tuple[tuple[str, str], ...] = ()

    @property
    def label(self) -> str:
        return " – ".join(self.palaces)

    @property
    def themes(self) -> tuple[str, ...]:
        """The dimensions at least :data:`CONVERGENCE_MIN_RULES` distinct core rules declared here.

        Ordered by how many rules carry them and then by the canonical dimension order. That
        ordering is **confidence within an already-qualified set** — it decides which two of four
        equally admissible themes a sentence names, never which architecture matters. Rule 1 in the
        module docstring is what forbids the latter, and it is not weakened here: no comparison of
        counts *between* the two groups happens anywhere in this module.
        """
        order = {dim: index for index, dim in enumerate(ps.DIMENSION_THEME)}
        eligible = [d for d, r in self.rules_by_dimension.items()
                    if len(r) >= CONVERGENCE_MIN_RULES]
        return tuple(sorted(eligible,
                            key=lambda d: (-len(self.rules_by_dimension[d]), order.get(d, 99))))

    @property
    def single_rule_dimensions(self) -> tuple[str, ...]:
        """Declared once and therefore not promoted. Reported, not silently dropped."""
        order = {dim: index for index, dim in enumerate(ps.DIMENSION_THEME)}
        return tuple(sorted((d for d, r in self.rules_by_dimension.items()
                             if len(r) < CONVERGENCE_MIN_RULES),
                            key=lambda d: order.get(d, 99)))

    @property
    def weight(self) -> int:
        """How many distinct core rules landed here. Diagnostic only — never a ranking."""
        return len(self.rule_ids)

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "palaces": list(self.palaces),
            "systems": list(self.systems),
            "themes": [{"dimension": d, "theme": ps.DIMENSION_THEME.get(d, d),
                        "ruleIds": list(self.rules_by_dimension.get(d, ())),
                        "subjects": list(self.subjects_by_dimension.get(d, ()))}
                       for d in self.themes],
            "singleRuleDimensions": [{"dimension": d, "theme": ps.DIMENSION_THEME.get(d, d)}
                                     for d in self.single_rule_dimensions],
            "weight": self.weight,
            "ruleIds": list(self.rule_ids),
            "excludedModifiers": [{"subject": s, "scope": sc} for s, sc in self.modifiers],
        }


@dataclass(frozen=True)
class ArchitecturePull:
    """An opposed pair the chart declared on both halves, out of core, independently."""

    dim_a: str
    dim_b: str
    palaces_a: tuple[str, ...] = ()
    palaces_b: tuple[str, ...] = ()
    subjects_a: tuple[str, ...] = ()
    subjects_b: tuple[str, ...] = ()
    rule_ids: tuple[str, ...] = ()
    #: True when one half is declared only on the spine and the other only on the facing trine.
    split: bool = False
    #: The single side both halves land on, when they share one and neither reaches the other.
    inside: str = ""
    #: When exactly one half is declared on both sides: that half, and the side the *other* half is
    #: confined to. Expresses "this end comes at the chart from inside and outside at once", which
    #: neither :attr:`split` nor :attr:`inside` can say.
    echo_dim: str = ""
    confined_dim: str = ""
    confined_side: str = ""

    @property
    def theme_a(self) -> str:
        return ps.DIMENSION_THEME.get(self.dim_a, self.dim_a)

    @property
    def theme_b(self) -> str:
        return ps.DIMENSION_THEME.get(self.dim_b, self.dim_b)

    @property
    def spread(self) -> bool:
        """Both halves declared on both sides — the pull is everywhere in the frame."""
        return not self.split and not self.inside and not self.echo_dim

    def to_dict(self) -> dict:
        return {"dimensionA": self.dim_a, "dimensionB": self.dim_b,
                "themeA": self.theme_a, "themeB": self.theme_b,
                "palacesA": list(self.palaces_a), "palacesB": list(self.palaces_b),
                "subjectsA": list(self.subjects_a), "subjectsB": list(self.subjects_b),
                "ruleIds": list(self.rule_ids), "split": self.split, "inside": self.inside,
                "spread": self.spread, "echoDimension": self.echo_dim,
                "confinedDimension": self.confined_dim, "confinedSide": self.confined_side}


@dataclass(frozen=True)
class ArchitectureSynthesis:
    """1.4's reading: the backbone, what it carries, and what stands beside or against it."""

    near: SideEvidence
    far: SideEvidence
    than_palace: str = ""
    than_side: str = ""
    than_on_spine: bool = False
    pull: ArchitecturePull | None = None
    #: An opposed pair existed on these six palaces but failed the qualification in :func:`_pull`.
    pull_rejected: bool = False
    conclusion: tuple[str, ...] = ()
    analysis: tuple[str, ...] = ()
    tension: tuple[str, ...] = ()
    #: The architecture's own placement lines — the inventory 1.4 used to open with, kept in full and
    #: moved underneath the reading. Nothing is deleted; it stops being the headline.
    evidence: tuple[str, ...] = ()
    #: Every conclusion this module declined to draw, and why. Reported rather than left silent:
    #: "we had no basis" and "we forgot" look identical from the outside.
    withheld: tuple[str, ...] = ()
    supporting_rule_ids: tuple[str, ...] = ()
    authority: str = AUTHORITY

    @property
    def is_empty(self) -> bool:
        return not self.conclusion

    def lines(self) -> tuple[str, ...]:
        """The whole reading, in the order the brief asks for it."""
        return tuple(self.conclusion) + tuple(self.analysis) + tuple(self.tension)

    def to_dict(self) -> dict:
        return {
            "near": self.near.to_dict(),
            "far": self.far.to_dict(),
            "thanPalace": self.than_palace,
            "thanSide": self.than_side,
            "thanOnSpine": self.than_on_spine,
            "pull": self.pull.to_dict() if self.pull else None,
            "pullRejected": self.pull_rejected,
            "conclusion": list(self.conclusion),
            "analysis": list(self.analysis),
            "tension": list(self.tension),
            "evidence": list(self.evidence),
            "withheld": list(self.withheld),
            "supportingRuleIds": list(self.supporting_rule_ids),
            "authority": self.authority,
            "ruleId": RULE_SYNTHESIS,
            "ruleVersion": RULE_VERSION,
        }


# --- derivation ---------------------------------------------------------------------------------


def core_firings(firings) -> list:
    """The firings a thesis about the whole chart may be built from.

    ``di._substantive`` is the shared definition of "a rule that says something about this chart",
    and it is used rather than copied so the two cannot drift. :data:`ARCH_MODIFIER_SCOPES` is then
    applied on top, for the reason rule 3 of the module docstring gives at length: a Tràng Sinh stage
    is a true statement about the palace it landed on and a terrible foundation for a claim about the
    shape of a life.
    """
    return [f for f in di._substantive(firings)                              # noqa: SLF001
            if f.rule.scope not in ARCH_MODIFIER_SCOPES]


def _side(key: str, palaces: tuple[str, ...], firings, arch) -> SideEvidence:
    """One group's approved core meanings, indexed by the dimension they declared."""
    on_side = [f for f in firings if f.palace in palaces]
    core = core_firings(on_side)
    kept = {id(f) for f in core}
    rules_by_dim: dict[str, list[str]] = {}
    subjects_by_dim: dict[str, list[str]] = {}
    for firing in core:
        for dim in tuple(firing.rule.dimensions):
            rules = rules_by_dim.setdefault(dim, [])
            if firing.rule_id not in rules:
                rules.append(firing.rule_id)
            subjects = subjects_by_dim.setdefault(dim, [])
            if firing.subject_vi and firing.subject_vi not in subjects:
                subjects.append(firing.subject_vi)
    modifiers: list[tuple[str, str]] = []
    for firing in di._substantive(on_side):                                  # noqa: SLF001
        if id(firing) in kept or not firing.subject_vi:
            continue
        entry = (firing.subject_vi, firing.rule.scope)
        if entry not in modifiers:
            modifiers.append(entry)
    systems: list[str] = []
    for system_id, reach in arch.reach:
        if any(palace in palaces for palace in reach) and system_id not in systems:
            systems.append(system_id)
    return SideEvidence(
        key=key,
        palaces=palaces,
        rules_by_dimension={d: tuple(r) for d, r in rules_by_dim.items()},
        subjects_by_dimension={d: tuple(s) for d, s in subjects_by_dim.items()},
        systems=tuple(systems),
        rule_ids=tuple(dict.fromkeys(f.rule_id for f in core)),
        modifiers=tuple(modifiers),
    )


def _palaces_declaring(dim: str, sides, firings) -> tuple[str, ...]:
    """Which of the six palaces actually declared ``dim`` out of core. The traceable half of a pull.

    Ordered spine-then-facing rather than in firing order, so the sentence reads along the frame the
    paragraph above it just described instead of along the engine's evaluation order.
    """
    order = {palace: index for index, palace in enumerate(SPINE_PALACES + FACING_PALACES)}
    wanted = tuple(p for side in sides for p in side.palaces)
    found: set[str] = set()
    for firing in core_firings([f for f in firings if f.palace in wanted]):
        if dim in tuple(firing.rule.dimensions):
            found.add(firing.palace)
    return tuple(sorted(found, key=lambda p: order.get(p, 99)))


def _sides_declaring(dim: str, near: SideEvidence, far: SideEvidence) -> frozenset[str]:
    out = set()
    if dim in near.rules_by_dimension:
        out.add(SIDE_NEAR)
    if dim in far.rules_by_dimension:
        out.add(SIDE_FAR)
    return frozenset(out)


def _pull(near: SideEvidence, far: SideEvidence, firings) -> tuple[ArchitecturePull | None, bool]:
    """The chart's pull, or ``None`` — plus whether a pair existed and was turned down.

    Qualification, in the order a candidate fails it most often:

    1. the chart declared **both** halves out of core;
    2. each half is carried by at least :data:`PULL_MIN_RULES` distinct core rules;
    3. each half has at least one core rule the other half does not, so the pair is not one rule
       declaring two opposed dimensions and being read as an argument with itself.

    Only then is it ranked, and the ranking is over pairs that have *already* earned the right to be
    called a pull — which is why counting is admissible here and is not admissible for deciding which
    architecture leads. Ranking split-across-the-two-groups first was the tempting alternative and it
    is wrong: it would promote a barely-qualified pair over a well-supported one because it made a
    neater sentence, which is manufacturing prominence.

    Where the pair sits is then read off the two sides, and it has **three** shapes, not two. An
    earlier cut had only *split* and *inside*, and it mislabelled a chart whose two halves were each
    declared on both groups as "nằm gọn trong nhóm Mệnh – Quan Lộc – Tài Bạch" — a sentence the
    evidence printed beside it plainly contradicted. Every combination is enumerated below.
    """
    candidates: list[tuple[int, int, ArchitecturePull]] = []
    rejected = False
    for order, (dim_a, dim_b, _text) in enumerate(ps.OPPOSED_DIMENSIONS):
        rules_a = set(near.rules_by_dimension.get(dim_a, ())) | set(
            far.rules_by_dimension.get(dim_a, ()))
        rules_b = set(near.rules_by_dimension.get(dim_b, ())) | set(
            far.rules_by_dimension.get(dim_b, ()))
        if not rules_a or not rules_b:
            continue          # the chart declared one half. Nothing is invented for the other.
        if (len(rules_a) < PULL_MIN_RULES or len(rules_b) < PULL_MIN_RULES
                or not (rules_a - rules_b) or not (rules_b - rules_a)):
            rejected = True
            continue
        sides_a = _sides_declaring(dim_a, near, far)
        sides_b = _sides_declaring(dim_b, near, far)
        split = len(sides_a) == 1 and len(sides_b) == 1 and sides_a != sides_b
        inside = next(iter(sides_a)) if (sides_a == sides_b and len(sides_a) == 1) else ""
        echo_dim = confined_dim = confined_side = ""
        if not split and not inside:
            if len(sides_a) == 2 and len(sides_b) == 1:
                echo_dim, confined_dim, confined_side = dim_a, dim_b, next(iter(sides_b))
            elif len(sides_b) == 2 and len(sides_a) == 1:
                echo_dim, confined_dim, confined_side = dim_b, dim_a, next(iter(sides_a))
        pull = ArchitecturePull(
            dim_a=dim_a, dim_b=dim_b,
            palaces_a=_palaces_declaring(dim_a, (near, far), firings),
            palaces_b=_palaces_declaring(dim_b, (near, far), firings),
            subjects_a=tuple(dict.fromkeys(near.subjects_by_dimension.get(dim_a, ())
                                           + far.subjects_by_dimension.get(dim_a, ())))[:MAX_SUBJECTS],
            subjects_b=tuple(dict.fromkeys(near.subjects_by_dimension.get(dim_b, ())
                                           + far.subjects_by_dimension.get(dim_b, ())))[:MAX_SUBJECTS],
            rule_ids=tuple(sorted(rules_a | rules_b)),
            split=split, inside=inside, echo_dim=echo_dim,
            confined_dim=confined_dim, confined_side=confined_side,
        )
        candidates.append((-(len(rules_a) + len(rules_b)), order, pull))
    if not candidates:
        return None, rejected
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[0][2], rejected


# --- phrasing helpers ---------------------------------------------------------------------------


def _themes_phrase(side: SideEvidence, limit: int = MAX_THEMES) -> str:
    return arch_mod._join_vi(                                                # noqa: SLF001
        ps.DIMENSION_THEME.get(d, d) for d in side.themes[:limit])


def _subjects_phrase(side: SideEvidence) -> str:
    subjects: list[str] = []
    for dim in side.themes[:MAX_THEMES]:
        for subject in side.subjects_by_dimension.get(dim, ()):
            if subject not in subjects:
                subjects.append(subject)
    return arch_mod._join_vi(subjects[:MAX_SUBJECTS])                        # noqa: SLF001


def _systems_phrase(side: SideEvidence) -> str:
    names = arch_mod._system_names()                                         # noqa: SLF001
    return arch_mod._join_vi(                                                # noqa: SLF001
        f"{arch_mod.SYSTEM_NOUN} {names.get(sid, sid)}" for sid in side.systems)


def _seat_stars(seat) -> str:
    """A seat's chính tinh, **names only**.

    Brightness is deliberately dropped here even though :meth:`architecture._stars_phrase` carries
    it: it is a modifier, and rule 3 keeps modifiers out of the sentences that establish the frame.
    It is still printed in full in the placement evidence underneath.
    """
    return " – ".join(seat.star_names)


def _spine_seats(arch) -> str:
    parts = [f"{seat.palace_vi} có {_seat_stars(seat)}"
             for seat in (arch.menh, *arch.trine)
             if seat.palace_vi and not seat.empty and seat.star_names]
    return arch_mod._join_vi(parts)                                          # noqa: SLF001


def _spine_domains() -> str:
    """The three spine palaces named by the life areas the reading gives each of them.

    Taken from :data:`product_synthesis.AXIS_FRAME` rather than written out, so 1.4 cannot end up
    calling Tài Bạch something the section on Tài Bạch does not call it. Lower-cased at the first
    letter because these are titles being used mid-sentence, and named as areas of a life rather
    than as parts of this document — a sentence about where the reader's sections are is a section
    describing itself, which ``user_copy.METHODOLOGY_MARKERS`` is right to keep out of level 1.
    """
    titles: list[str] = []
    for palace in SPINE_PALACES:
        for axis_id in ps.AXIS_IDS:
            frame = ps.AXIS_FRAME[axis_id]
            if palace in tuple(frame.palaces):
                title = frame.title_vi or ""
                if title:
                    title = title[0].lower() + title[1:]
                if title and title not in titles:
                    titles.append(title)
                break
    return " – ".join(titles)


def build(chart: dict, arch=None) -> ArchitectureSynthesis:
    """Read 1.4's synthesis. Pure function over ``chart``; nothing is cached.

    ``arch`` is accepted so a caller that already built the architecture does not build it twice —
    and so the reading and its evidence provably come from the same read model rather than from two
    independent reads of the same chart.
    """
    if arch is None:
        arch = arch_mod.build(chart)
    firings = list(pi.evaluate(chart))
    near = _side(SIDE_NEAR, SPINE_PALACES, firings, arch)
    far = _side(SIDE_FAR, FACING_PALACES, firings, arch)

    withheld: list[str] = []
    conclusion: list[str] = []
    analysis: list[str] = []
    tension: list[str] = []

    # -- Kết luận lớn: the backbone, by position ----------------------------------------------------
    seats = _spine_seats(arch)
    if not seats:
        conclusion.append(TPL_SPINE_BARE.format(spine=near.label))
    elif arch.menh.empty:
        conclusion.append(TPL_SPINE_VCD.format(spine=near.label, seats=seats))
    else:
        conclusion.append(TPL_SPINE.format(spine=near.label, seats=seats))
    domains = _spine_domains()
    if domains:
        conclusion.append(TPL_SPINE_LINK.format(domains=domains))

    than_palace = arch.than.palace_vi
    than_side = (SIDE_NEAR if than_palace in SPINE_PALACES
                 else SIDE_FAR if than_palace in FACING_PALACES else "")
    than_on_spine = than_side == SIDE_NEAR
    if than_on_spine:
        conclusion.append(TPL_THAN_ON_SPINE.format(palace=than_palace))
    elif than_palace:
        conclusion.append(TPL_THAN_OFF_SPINE.format(palace=than_palace))

    # -- Luận giải: what the core on that backbone converges on -------------------------------------
    if near.systems:
        analysis.append(TPL_SPINE_HOLDERS.format(spine=near.label, systems=_systems_phrase(near)))
    if near.themes:
        analysis.append(TPL_SPINE_THEMES.format(themes=_themes_phrase(near),
                                                subjects=_subjects_phrase(near)))
        others = arch_mod._join_vi(SPINE_PALACES[1:])                        # noqa: SLF001
        analysis.append(TPL_SPINE_MECHANISM.format(others=others, themes=_themes_phrase(near)))
    else:
        analysis.append(TPL_SPINE_SPARSE)
        withheld.append(f"Trục {near.label} không có dimension nào được hai luật lõi khác nhau cùng "
                        f"khai, nên không được gán một mạch chung.")

    # -- Lực thứ hai / mâu thuẫn: the facing trine, Thân's ground, and a pull only if earned ---------
    #
    # No symmetry is owed here (rule 4). The facing trine gets its structural fact and, when the
    # ruleset has nothing approved on it, one plain sentence saying so — rather than a mirrored
    # paragraph built out of whatever happened to fire there.
    #
    # It is named unconditionally, because the sentence that follows says "phía này" and a chart
    # whose facing palaces hold no declared chính tinh set would otherwise open this part with a
    # pronoun that refers to nothing.
    if far.systems:
        tension.append(TPL_FACING_HOLDERS.format(facing=far.label, systems=_systems_phrase(far)))
    else:
        tension.append(TPL_FACING_PLAIN.format(facing=far.label))
    if far.themes:
        tension.append(TPL_FACING_THEMES.format(themes=_themes_phrase(far),
                                                subjects=_subjects_phrase(far)))
    else:
        tension.append(TPL_FACING_SPARSE)
        withheld.append(f"Phía {far.label} không có dimension nào được hai luật lõi khác nhau cùng "
                        f"khai, nên không được gán một mạch chung.")

    # Thân standing off the spine is the chart's second structural anchor, so what the ruleset is
    # allowed to say about its palace is named here even when it is one rule — as a statement about
    # that palace, never promoted into a theme of the whole group.
    if than_palace and not than_on_spine:
        side = far if than_side == SIDE_FAR else None
        dims: tuple[str, ...] = ()
        if side is not None:
            dims = tuple(d for d, rules in side.rules_by_dimension.items()
                         if any(r.startswith("PR_THAN_CU") for r in rules))
        if dims:
            order = {dim: index for index, dim in enumerate(ps.DIMENSION_THEME)}
            named = sorted(dims, key=lambda d: order.get(d, 99))[:MAX_THEMES + 1]
            tension.append(TPL_THAN_GROUND.format(
                palace=than_palace,
                themes=arch_mod._join_vi(                                    # noqa: SLF001
                    ps.DIMENSION_THEME.get(d, d) for d in named)))

    pull, pull_rejected = _pull(near, far, firings)
    if pull is None:
        if pull_rejected:
            tension.append(TPL_PULL_UNQUALIFIED)
            withheld.append("Có cặp kéo ngược được khai cả hai đầu nhưng không đủ căn cứ lõi độc "
                            "lập ở mỗi đầu, nên không được dựng thành mâu thuẫn của bộ khung.")
        else:
            withheld.append("Không cặp kéo ngược nào được khai đủ hai đầu bằng căn cứ lõi trên sáu "
                            "cung này, nên không có mâu thuẫn nào được dựng.")
    else:
        tension.append(TPL_PULL_LOCATED.format(
            theme_a=pull.theme_a, theme_b=pull.theme_b,
            palaces_a=arch_mod._join_vi(pull.palaces_a),                     # noqa: SLF001
            palaces_b=arch_mod._join_vi(pull.palaces_b)))                    # noqa: SLF001
        if pull.split:
            tension.append(TPL_PULL_ACROSS)
        elif pull.inside:
            tension.append(TPL_PULL_WITHIN.format(
                side=(near if pull.inside == SIDE_NEAR else far).label))
        elif pull.echo_dim:
            tension.append(TPL_PULL_ECHO.format(
                theme_one=ps.DIMENSION_THEME.get(pull.confined_dim, pull.confined_dim),
                side_one=(near if pull.confined_side == SIDE_NEAR else far).label,
                theme_both=ps.DIMENSION_THEME.get(pull.echo_dim, pull.echo_dim)))
        else:
            tension.append(TPL_PULL_SPREAD)
        tension.append(TPL_PULL_COEXIST.format(theme_a=pull.theme_a, theme_b=pull.theme_b))

    # -- what was deliberately kept out of the thesis ------------------------------------------------
    for side in (near, far):
        if side.modifiers:
            listed = ", ".join(f"{subject} ({scope})" for subject, scope in side.modifiers)
            withheld.append(f"Trên {side.label}, các yếu tố điều biến sau được ghi nhận nhưng không "
                            f"dùng để chọn luận điểm kiến trúc: {listed}.")
        extra = side.single_rule_dimensions
        if extra:
            names = ", ".join(ps.DIMENSION_THEME.get(d, d) for d in extra)
            withheld.append(f"Trên {side.label}, các hướng sau mới có một căn cứ lõi nên không được "
                            f"nâng thành mạch: {names}.")
    if than_palace and not than_side:
        withheld.append(f"Thân cư {than_palace}, không thuộc trục lõi hay phía đối diện, nên không "
                        f"được xếp về phía nào.")

    return ArchitectureSynthesis(
        near=near, far=far,
        than_palace=than_palace, than_side=than_side, than_on_spine=than_on_spine,
        pull=pull, pull_rejected=pull_rejected,
        conclusion=tuple(conclusion), analysis=tuple(analysis), tension=tuple(tension),
        evidence=tuple(arch.lines()),
        withheld=tuple(withheld),
        supporting_rule_ids=tuple(dict.fromkeys(near.rule_ids + far.rule_ids)),
    )


def context_line(arch, palace_names) -> str:
    """One short positional line for a §2.x axis — where its palaces sit in the frame.

    §2.x must not restate 1.4, and the line it used to get was a second inventory: *"Theo kiến trúc
    chung của lá số: Quan Lộc có Thiên Tướng – Tử Vi."* — the same stars 1.4 had just listed, with
    nothing said about position. This answers the only question §2.x actually needs answered: **is
    this axis on the chart's backbone, or on the trine facing it?** One clause, no themes, no
    meaning — those belong to 1.4 and to the axis's own reading respectively.
    """
    wanted = [str(p) for p in (palace_names or ())]
    near = [p for p in wanted if p in SPINE_PALACES]
    far = [p for p in wanted if p in FACING_PALACES]
    if not near and not far:
        return ""
    if near and far:
        return TPL_CONTEXT_BOTH.format(near=arch_mod._join_vi(near),          # noqa: SLF001
                                       far=arch_mod._join_vi(far))
    side = near or far
    label = " – ".join(SPINE_PALACES if near else FACING_PALACES)
    return TPL_CONTEXT_SIDE.format(palaces=arch_mod._join_vi(side), side=label)  # noqa: SLF001
