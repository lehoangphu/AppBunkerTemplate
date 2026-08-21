"""§1.4's synthesis layer — what the chart's architecture *adds up to*, not what sits where.

Why this module exists
======================

:mod:`architecture` fixed the ordering complaint: 1.4 now opens with the chart's chính tinh
architecture instead of with a flank at Thiên Di. It did not fix the reading. What 1.4 rendered was
still an inventory —

    Cung Mệnh (Tý) do Thiên Phủ – Vũ Khúc tọa thủ…
    Cùng tam hợp với Mệnh: Quan Lộc có Thiên Tướng – Tử Vi; Tài Bạch có Liêm Trinh…
    Trên toàn lá số, bộ Tử Phủ Vũ Tướng nằm ở Mệnh và Quan Lộc…

— seven true sentences that leave a reader knowing where the stars are and not what the chart is
*shaped like*. The reported bar is exactly that: after 1.4 a reader should be able to answer

    "Bộ khung lớn của lá số tôi là gì, hai lực lớn nhất trong bộ khung đó tương tác thế nào, và
     điều đó tạo ra nét gì đáng nhớ trong cách cuộc đời vận hành?"

This module answers those three questions and nothing else. It is a **third read model over two
existing ones** — :class:`architecture.MajorChartArchitecture` for the structure and
:func:`product_interpretation.evaluate` for the approved meanings — and it introduces no meaning of
its own.

The rule that keeps it honest
=============================

**A ``STAR_FAMILY`` name licenses nothing.** This is the one failure mode the brief singles out, and
it is the easy one to fall into: *Tử Phủ Vũ Tướng = quản trị*, *Sát Phá Tham = biến động*. Both are
doctrine, neither is in this ruleset, and a set name is not evidence for anything except **where its
stars sit**. So the direction of derivation here is strictly one-way:

    geometry says *where* the approved meanings are  →  the approved meanings say *what*

Every theme this module names comes from :data:`product_synthesis.DIMENSION_THEME`, keyed by a
dimension that an **approved rule actually declared on a palace in that group**. Remove the rules and
the synthesis empties out, whatever the star sets are called. Nothing reads a family name and
concludes from it.

The frame is geometry, and it is the same frame on every chart
==============================================================

The two groups are the Mệnh tam hợp and the tam hợp facing it:

    near = Mệnh, Quan Lộc, Tài Bạch          far = Thiên Di, Phu Thê, Phúc Đức

That is not a choice and not a doctrine — Thiên Di is the palace opposed to Mệnh by construction, so
its trine is opposed to Mệnh's member by member, and the two sets are the same *roles* on every chart
ever cast. What varies, and what the reading is about, is **which chính tinh systems hold each group
and what the approved meanings on them converge on**. That is the module's founding principle
restated: position, not presence.

What "converge" means, precisely
================================

A dimension is a **theme of a group** when at least two *distinct rules* firing on that group's
palaces declared it. Two rules, not two firings: the same rule landing twice is one fact about the
chart said twice, and counting it would let a single rule manufacture a repetition. A group with no
dimension declared twice is reported as having none (:data:`TPL_SIDE_SPARSE`) rather than being given
its loudest single rule as a theme — that sentence is one of this module's deliverables, not a gap.

And what a "pull" is
====================

The pull is the strongest :data:`product_synthesis.OPPOSED_DIMENSIONS` pair the chart declared among
these six palaces, ranked by how many rules support it. 1.4 does **not** re-explain it: §1.6 owns
what a tension *is* and how its two sides work together, and this module owns the one thing §1.6
cannot say — **where in the frame each half sits**, and therefore whether the chart's main pull runs
between the two groups or inside one of them. One idea, one home.

A pair is reported only when the chart declared both halves. Nothing is invented for a chart that
declared one, and a chart that declared no pair at all is told so.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import architecture as arch_mod
from . import deep_interpretation as di
from . import product_interpretation as pi
from . import product_synthesis as ps

AUTHORITY = "FR_ARCHITECTURE_SYNTHESIS_v1"
RULE_SYNTHESIS = "RULE_MAJOR_CHART_ARCHITECTURE_SYNTHESIS_v1"
RULE_VERSION = "1.0"

#: The two groups, as palace roles. Fixed on every chart — see the module docstring on why this is
#: geometry rather than a choice. Named here rather than derived per chart so the pairing cannot
#: drift from the opposition :mod:`architecture` already reads off the board.
NEAR_PALACES: tuple[str, ...] = ("Mệnh", "Quan Lộc", "Tài Bạch")
FAR_PALACES: tuple[str, ...] = ("Thiên Di", "Phu Thê", "Phúc Đức")

SIDE_NEAR = "near"
SIDE_FAR = "far"

#: How many distinct rules must declare a dimension before it is called a theme of a group. Two, for
#: the reason the docstring gives: one rule repeating itself is not a repetition.
CONVERGENCE_MIN_RULES = 2

#: How many themes and subjects a sentence may name before it stops reading as prose and starts
#: reading as a list. ``user_copy.is_technical_list`` treats a run of delimiter-separated fragments as
#: engine output, and it is not wrong to.
MAX_THEMES = 2
MAX_SUBJECTS = 3

#: How many more distinct rules one group needs before the reading says the chart's weight is on it.
#: One rule is a rounding error, and "trọng tâm dồn về phía này" is a claim a single extra firing
#: must not be allowed to make — a chart one rule apart is reported as balanced instead.
LEAD_MIN_MARGIN = 2

BUILD_ERRORS = (KeyError, TypeError, ValueError, AttributeError, IndexError)


# --- the declared templates -------------------------------------------------------------------------
#
# Every sentence this module composes, declared rather than formatted inline for the same reason
# :data:`deep_interpretation.DEEP_TEMPLATES` is: the reading-level drift checks assert that every
# composed sentence is either approved text or a declared template, which turns "no invented prose"
# from a habit into a property. Each carries a fixed, recognisable stem so the compiled regex cannot
# quietly match anything else.

# Kết luận lớn — one or two sentences, and they must be the answer rather than the set-up.
TPL_FRAME = ("Bộ khung lớn của lá số này là hai nhóm cung nằm đối nhau: {near} ở một phía, "
             "{far} ở phía kia.")
TPL_FRAME_WEIGHT = ("Phần đã luận được của lá số dồn về phía {side}, nơi {themes} không chỉ xuất "
                    "hiện một lần mà lặp lại qua nhiều căn cứ khác nhau.")
TPL_FRAME_EVEN = ("Hai phía có sức nặng gần ngang nhau, nên bộ khung này được đọc từ cả hai chứ "
                  "không từ một phía.")

# Luận giải sâu — why the conclusion above is the conclusion.
TPL_SIDE_THEMES = "Phía {side} lặp lại quanh {themes}, qua {subjects}."
TPL_SIDE_SPARSE = ("Phía {side} chưa có hướng nào được nhắc lại đủ số lần để gọi là một mạch, nên "
                   "phần này được để mở thay vì suy thêm.")
TPL_SIDE_HOLDERS = "Về chính tinh, {side} do {systems} giữ."
TPL_THAN_SIDE = "Thân cư {palace}, tức đóng ở phía {side} chứ không ở phía {other}."

# Mâu thuẫn / động lực chính — locating it, never re-explaining it.
TPL_PULL_LOCATED = ("Lực kéo lớn nhất trong bộ khung chạy giữa {theme_a} và {theme_b}: {theme_a} "
                    "được nêu ở {palaces_a}, {theme_b} ở {palaces_b}.")
TPL_PULL_ACROSS = ("Hai đầu của lực kéo này rơi vào hai nhóm khác nhau, nên đây là chỗ hai phía "
                   "của bộ khung không cùng hướng.")
TPL_PULL_WITHIN = ("Cả hai đầu đều nằm gọn trong nhóm {side}, nên lực kéo này là chuyện bên trong "
                   "một phía chứ không phải giữa hai phía.")
TPL_PULL_SPREAD = ("Cả hai đầu đều có mặt ở cả hai nhóm, nên lực kéo này chạy khắp bộ khung chứ "
                   "không khu trú ở một phía.")
TPL_PULL_ECHO = ("Phần {theme_one} chỉ được nêu ở phía {side_one}, còn {theme_both} có mặt ở cả "
                 "hai phía, nên đầu kéo đó đến từ cả trong lẫn ngoài.")
TPL_PULL_COEXIST = ("Hai nhóm chiếu thẳng vào nhau qua trục Mệnh – Thiên Di, nên {theme_a} và "
                    "{theme_b} luôn nằm trong cùng một tầm nhìn chứ không thay phiên nhau.")
TPL_PULL_NONE = ("Trên sáu cung này, lá số chưa khai đủ hai đầu của một cặp kéo ngược nào, nên "
                 "phần mâu thuẫn không được nêu ở đây.")

# §2.x's one line of architecture context. Position only — see :func:`context_line`.
TPL_CONTEXT_SIDE = "Trong bộ khung của lá số, {palaces} thuộc nhóm {side}."
TPL_CONTEXT_BOTH = ("Trục này bắc qua cả hai nhóm của bộ khung: {near} ở một phía, {far} ở phía "
                    "kia.")

#: Published so :func:`fate_reader.reading_v2.structural_patterns` can compile them. Order is not
#: significant; completeness is.
ARCHITECTURE_TEMPLATES: tuple[str, ...] = (
    TPL_FRAME, TPL_FRAME_WEIGHT, TPL_FRAME_EVEN,
    TPL_SIDE_THEMES, TPL_SIDE_SPARSE, TPL_SIDE_HOLDERS, TPL_THAN_SIDE,
    TPL_PULL_LOCATED, TPL_PULL_ACROSS, TPL_PULL_WITHIN, TPL_PULL_SPREAD, TPL_PULL_ECHO,
    TPL_PULL_COEXIST, TPL_PULL_NONE,
    TPL_CONTEXT_SIDE, TPL_CONTEXT_BOTH,
)


# --- the records --------------------------------------------------------------------------------


@dataclass(frozen=True)
class SideEvidence:
    """One of the two groups, with what the approved rules on it actually converged on."""

    key: str
    palaces: tuple[str, ...] = ()
    #: ``dimension -> the distinct rule ids that declared it here``, so every theme below can be
    #: traced to the firings that produced it rather than asserted.
    rules_by_dimension: dict[str, tuple[str, ...]] = field(default_factory=dict)
    subjects_by_dimension: dict[str, tuple[str, ...]] = field(default_factory=dict)
    systems: tuple[str, ...] = ()
    rule_ids: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        return " – ".join(self.palaces)

    @property
    def themes(self) -> tuple[str, ...]:
        """The dimensions at least :data:`CONVERGENCE_MIN_RULES` distinct rules declared here.

        Ordered by weight and then by the canonical dimension order, so two charts that converged on
        the same themes name them in the same order — an ordering that came out of a dict would make
        every comparison between two readings unreliable for no reason.
        """
        order = {dim: index for index, dim in enumerate(ps.DIMENSION_THEME)}
        eligible = [d for d, r in self.rules_by_dimension.items()
                    if len(r) >= CONVERGENCE_MIN_RULES]
        return tuple(sorted(eligible,
                            key=lambda d: (-len(self.rules_by_dimension[d]), order.get(d, 99))))

    @property
    def weight(self) -> int:
        """How much of the reading landed here — distinct rules, not firings."""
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
            "weight": self.weight,
            "ruleIds": list(self.rule_ids),
        }


@dataclass(frozen=True)
class ArchitecturePull:
    """The strongest opposed pair the chart declared across these six palaces, and where it sits."""

    dim_a: str
    dim_b: str
    palaces_a: tuple[str, ...] = ()
    palaces_b: tuple[str, ...] = ()
    subjects_a: tuple[str, ...] = ()
    subjects_b: tuple[str, ...] = ()
    rule_ids: tuple[str, ...] = ()
    #: True when one half is declared only on ``near`` and the other only on ``far``.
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
    """1.4's reading: the frame, what each side of it carries, and where its main pull sits."""

    near: SideEvidence
    far: SideEvidence
    lead: str = ""
    than_palace: str = ""
    than_side: str = ""
    pull: ArchitecturePull | None = None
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
            "lead": self.lead,
            "thanPalace": self.than_palace,
            "thanSide": self.than_side,
            "pull": self.pull.to_dict() if self.pull else None,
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


def _side(key: str, palaces: tuple[str, ...], firings, arch) -> SideEvidence:
    """One group's approved meanings, indexed by the dimension they declared.

    ``_substantive`` is :mod:`deep_interpretation`'s, not a second copy: a modifier, a frame firing
    and a methodology line are excluded there for reasons that apply identically here, and two
    definitions of "a rule that says something about this chart" would eventually disagree about
    whether a theme exists.
    """
    on_side = [f for f in firings if f.palace in palaces]
    substantive = di._substantive(on_side)                                   # noqa: SLF001
    rules_by_dim: dict[str, list[str]] = {}
    subjects_by_dim: dict[str, list[str]] = {}
    for firing in substantive:
        for dim in tuple(firing.rule.dimensions):
            rules = rules_by_dim.setdefault(dim, [])
            if firing.rule_id not in rules:
                rules.append(firing.rule_id)
            subjects = subjects_by_dim.setdefault(dim, [])
            if firing.subject_vi and firing.subject_vi not in subjects:
                subjects.append(firing.subject_vi)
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
        rule_ids=tuple(dict.fromkeys(f.rule_id for f in substantive)),
    )


def _palaces_declaring(dim: str, sides, firings) -> tuple[str, ...]:
    """Which of the six palaces actually declared ``dim``. The traceable half of a pull.

    Ordered near-group-then-far-group rather than in firing order, so the sentence reads along the
    frame the paragraph above it just described instead of along the engine's evaluation order.
    """
    order = {palace: index for index, palace in enumerate(NEAR_PALACES + FAR_PALACES)}
    wanted = tuple(p for side in sides for p in side.palaces)
    found: set[str] = set()
    for firing in di._substantive([f for f in firings if f.palace in wanted]):   # noqa: SLF001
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


def _pull(near: SideEvidence, far: SideEvidence, firings) -> ArchitecturePull | None:
    """The strongest opposed pair declared across the six palaces, or ``None``.

    Ranked by **total supporting rules**, which is the only ranking that cannot be argued with: a
    pair held up by five rules is more of this chart's structure than one held up by two, regardless
    of which is geometrically tidier. Ranking split-across-the-two-groups first was the tempting
    alternative and it is wrong — it would promote a two-rule pair over a five-rule one because the
    two-rule one made a neater sentence, which is manufacturing prominence.

    Where the pair sits is then read off the two sides, and it has **three** shapes, not two. The
    first cut of this had only *split* and *inside*, and it mislabelled a chart whose two halves were
    each declared on both groups as "nằm gọn trong nhóm Mệnh – Quan Lộc – Tài Bạch" — a sentence the
    evidence printed beside it plainly contradicted. Every combination is enumerated below, so there
    is no residual case to be silently wrong about.
    """
    candidates: list[tuple[int, int, ArchitecturePull]] = []
    for order, (dim_a, dim_b, _text) in enumerate(ps.OPPOSED_DIMENSIONS):
        rules_a = set(near.rules_by_dimension.get(dim_a, ())) | set(
            far.rules_by_dimension.get(dim_a, ()))
        rules_b = set(near.rules_by_dimension.get(dim_b, ())) | set(
            far.rules_by_dimension.get(dim_b, ()))
        if not rules_a or not rules_b:
            continue          # the chart declared one half. Nothing is invented for the other.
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
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[0][2]


def _themes_phrase(side: SideEvidence) -> str:
    return arch_mod._join_vi(                                                # noqa: SLF001
        ps.DIMENSION_THEME.get(d, d) for d in side.themes[:MAX_THEMES])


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


def build(chart: dict, arch=None) -> ArchitectureSynthesis:
    """Read 1.4's synthesis. Pure function over ``chart``; nothing is cached.

    ``arch`` is accepted so a caller that already built the architecture does not build it twice —
    and so the reading and its evidence provably come from the same read model rather than from two
    independent reads of the same chart.
    """
    if arch is None:
        arch = arch_mod.build(chart)
    firings = list(pi.evaluate(chart))
    near = _side(SIDE_NEAR, NEAR_PALACES, firings, arch)
    far = _side(SIDE_FAR, FAR_PALACES, firings, arch)

    withheld: list[str] = []
    conclusion: list[str] = []
    analysis: list[str] = []
    tension: list[str] = []

    conclusion.append(TPL_FRAME.format(near=near.label, far=far.label))

    # Which side carries more of the reading. Distinct rules, and a genuine tie is reported as a tie
    # rather than resolved by falling back to Mệnh: "the weight is on the Mệnh side" is a claim, and
    # it must be earned by the evidence like every other claim here.
    lead = ""
    if abs(near.weight - far.weight) >= LEAD_MIN_MARGIN:
        lead = SIDE_NEAR if near.weight > far.weight else SIDE_FAR
    leader = near if lead == SIDE_NEAR else far if lead == SIDE_FAR else None
    if leader is not None and leader.themes:
        conclusion.append(TPL_FRAME_WEIGHT.format(side=leader.label,
                                                  themes=_themes_phrase(leader)))
    elif leader is None:
        conclusion.append(TPL_FRAME_EVEN)
    else:
        # A side can carry the most rules and still have nothing that repeats. Saying it leads while
        # naming no theme would be a headline with no content behind it.
        withheld.append(f"Phía {leader.label} nặng hơn về số căn cứ nhưng không có hướng nào lặp "
                        f"lại, nên không được nêu là trọng tâm.")

    for side in (near, far):
        if side.themes:
            analysis.append(TPL_SIDE_THEMES.format(side=side.label, themes=_themes_phrase(side),
                                                   subjects=_subjects_phrase(side)))
        else:
            analysis.append(TPL_SIDE_SPARSE.format(side=side.label))
            withheld.append(f"Phía {side.label} không có dimension nào được hai luật khác nhau "
                            f"cùng khai, nên không được gán một mạch chung.")
        if side.systems:
            analysis.append(TPL_SIDE_HOLDERS.format(side=side.label,
                                                    systems=_systems_phrase(side)))

    than_palace = arch.than.palace_vi
    than_side = (SIDE_NEAR if than_palace in NEAR_PALACES
                 else SIDE_FAR if than_palace in FAR_PALACES else "")
    if than_side:
        other = far if than_side == SIDE_NEAR else near
        this = near if than_side == SIDE_NEAR else far
        analysis.append(TPL_THAN_SIDE.format(palace=than_palace, side=this.label,
                                             other=other.label))
    elif than_palace:
        withheld.append(f"Thân cư {than_palace}, không thuộc một trong hai nhóm của bộ khung, nên "
                        f"không được xếp về phía nào.")

    pull = _pull(near, far, firings)
    if pull is None:
        tension.append(TPL_PULL_NONE)
        withheld.append("Không cặp kéo ngược nào được khai đủ hai đầu trên sáu cung này, nên "
                        "không có mâu thuẫn nào được dựng.")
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

    return ArchitectureSynthesis(
        near=near, far=far, lead=lead,
        than_palace=than_palace, than_side=than_side, pull=pull,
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
    this axis on the side the chart's weight sits on, or on the side facing it?** One clause, no
    themes, no meaning — those belong to 1.4 and to the axis's own reading respectively.
    """
    wanted = [str(p) for p in (palace_names or ())]
    near = [p for p in wanted if p in NEAR_PALACES]
    far = [p for p in wanted if p in FAR_PALACES]
    if not near and not far:
        return ""
    if near and far:
        return TPL_CONTEXT_BOTH.format(near=arch_mod._join_vi(near),          # noqa: SLF001
                                       far=arch_mod._join_vi(far))
    side = near or far
    label = " – ".join(NEAR_PALACES if near else FAR_PALACES)
    return TPL_CONTEXT_SIDE.format(palaces=arch_mod._join_vi(side), side=label)  # noqa: SLF001
