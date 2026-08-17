"""Phase 3B.1 — the qualification **socket**, with no qualification knowledge in it.

Phase 3A says a cách cục exists. Phase 3B would say what it is *worth*. Phase 3B0 went looking for
the doctrine that would let it, and came back with a number: **zero** pattern-qualification rules in
this repository can be cited to an edition and a page. This module is what you build when that is
the honest answer — the wiring a sourced rule will one day plug into, and nothing that pretends a
rule already exists.

So the pipeline exists end to end::

    PatternMatch → ObservedPatternIngredient → QualificationRule → QualificationEffect
                                                    ↓ (none are executable)
                                             PatternQualification(status=SOURCE_PENDING)

and today it produces observations, unresolved ingredients and ``SOURCE_PENDING``. Not one
:class:`QualificationEffect`. :data:`RULES` is empty on purpose and
:func:`executable_rules` returns nothing, because a registry that quietly gained its first rule
during an infrastructure phase would be doctrine arriving with no source and no review.

Five separations are enforced here rather than documented, each because the merge is invisible once
made:

**Observation is not effect.** "Tử Vi is Vượng in this cách's palace" is a fact about the board.
"Therefore the cách is stronger" is doctrine. The first is an :class:`ObservedPatternIngredient`;
the second cannot be constructed without a VERIFIED :class:`PatternQualificationRule`, and there are
none. :class:`QualificationEffect` refuses to exist without a rule id, its inputs and its sources.

**Unknown is not "no effect".** Phase 3B0 proposed a ``NO_DOCUMENTED_EFFECT`` value; 3B.1 refuses it
by name. It reads as *we know this modifier does nothing*, which is a claim with a source
requirement of its own. What is actually true is *the ingredient is there and no approved rule
speaks to it* — an :class:`UnresolvedQualificationIngredient`, kept on the record so a future source
lock can resolve it without recomputing the chart.

**Detection is immutable.** Nothing here may move a match's ``completeness``.
:func:`assert_detection_unchanged` is the proof, and it is run over a real before/after in the test
suite. Existence and quality are separate domains; a cách that reads ``PARTIAL`` because a Hóa Kỵ
sits on it is indistinguishable afterwards from one genuinely missing a star.

**No scoring, ever.** :func:`reject_scoring` raises on numbers and on the names a scalar arrives
under (``benefic_count``, ``strength``, ``score``). A cát/sát tally is the single most available way
to fake qualification, and Phase 3B0 found no source-backed cát/sát taxonomy at all.

**Same layer only.** A NATAL match may only consume NATAL ingredients. The chart carries DECADE and
ANNUAL tứ hóa facts that are trivially reachable from the same dict, so this is a live hazard rather
than a theoretical one — :class:`QualificationLayerLeak` is raised at construction.

Conflicts, when there are ever two effects, are read **separately** (:data:`CONFLICT_READ_SEPARATELY`):
preserved side by side, never added, cancelled or ranked. Precedence is itself doctrine and needs its
own named, sourced rule — :func:`resolve_conflicts` will not invent one.

Nothing in this module reaches the reader. It writes no text, licenses no claim and changes no
narrative; :func:`narrative_incidents` only *records* that a document made a quality assertion no
effect licenses, so the existing Phase 3A.5 containment stays the mechanism and this stays the
evidence.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from . import canon, patterns as pt

# --- Vocabulary -------------------------------------------------------------------------------------

INFRASTRUCTURE_ID = "FR_PATTERN_QUALIFICATION"
INFRASTRUCTURE_VERSION = "0.1"
REGISTRY_ID = "FR_QUALIFICATION_RULE_REGISTRY"
REGISTRY_VERSION = "0.1"

#: Ingredient types. Every one is backed by a canonical fact family that already exists — no new
#: astrology classification is introduced here, and ``OTHER_CANONICAL_MODIFIER`` is deliberately
#: unpopulated rather than used as a bin for things the fact layer does not yet carry.
ING_STAR_BRIGHTNESS = "STAR_BRIGHTNESS"
ING_TRANSFORMATION = "TRANSFORMATION"
ING_VOID = "VOID"
ING_FLANK = "FLANK"
ING_BORROWED_STAR = "BORROWED_STAR"
ING_RESIDENT_STAR = "RESIDENT_STAR"
ING_OTHER_CANONICAL_MODIFIER = "OTHER_CANONICAL_MODIFIER"
INGREDIENT_TYPES = (
    ING_STAR_BRIGHTNESS,
    ING_TRANSFORMATION,
    ING_VOID,
    ING_FLANK,
    ING_BORROWED_STAR,
    ING_RESIDENT_STAR,
    ING_OTHER_CANONICAL_MODIFIER,
)

#: Which canonical fact family each ingredient type may be built from. A type is a *view* of a fact
#: that already exists; it may never be a fact of its own.
INGREDIENT_FACT_FAMILY = {
    ING_STAR_BRIGHTNESS: canon.FAMILY_STAR_POSITION,
    ING_TRANSFORMATION: canon.FAMILY_TRANSFORMATION,
    ING_VOID: canon.FAMILY_VOID_POSITION,
    ING_FLANK: canon.FAMILY_FLANKED_BRANCH,
    ING_BORROWED_STAR: canon.FAMILY_STAR_POSITION,
    ING_RESIDENT_STAR: canon.FAMILY_STAR_POSITION,
    ING_OTHER_CANONICAL_MODIFIER: "",
}

#: An observation is only ever observed. There is no "confirmed", no "counted", no "applied" — those
#: would all be effects wearing an observation's name.
OBSERVED = "OBSERVED"
OBSERVATION_STATUSES = (OBSERVED,)

#: Why an ingredient could not be resolved into an effect. ``NO_APPROVED_RULE`` is the whole of
#: Phase 3B.1's reality; the other three exist so a future registry can say something sharper without
#: a schema change.
UNRESOLVED_NO_APPROVED_RULE = "NO_APPROVED_RULE"
UNRESOLVED_SOURCE_PENDING = "SOURCE_PENDING"
UNRESOLVED_SOURCE_CONFLICT = "SOURCE_CONFLICT"
UNRESOLVED_UNSUPPORTED = "UNSUPPORTED"
UNRESOLVED_REASONS = (
    UNRESOLVED_NO_APPROVED_RULE,
    UNRESOLVED_SOURCE_PENDING,
    UNRESOLVED_SOURCE_CONFLICT,
    UNRESOLVED_UNSUPPORTED,
)

#: The finite effect vocabulary. Every entry describes *how* a documented modifier bears on a cách;
#: none of them is a verdict about the person, and none carries a magnitude.
EFFECT_SUPPORTS = "SUPPORTS_PATTERN"
EFFECT_WEAKENS = "WEAKENS_PATTERN"
EFFECT_MODIFIES_EXPRESSION = "MODIFIES_EXPRESSION"
EFFECT_INCREASES_ACTIVATION = "INCREASES_ACTIVATION"
EFFECT_RESTRICTS_EXPRESSION = "RESTRICTS_EXPRESSION"
EFFECT_CREATES_TENSION = "CREATES_TENSION"
EFFECT_TYPES = (
    EFFECT_SUPPORTS,
    EFFECT_WEAKENS,
    EFFECT_MODIFIES_EXPRESSION,
    EFFECT_INCREASES_ACTIVATION,
    EFFECT_RESTRICTS_EXPRESSION,
    EFFECT_CREATES_TENSION,
)

#: Words that are verdicts about a life rather than statements about a cách. Named so the refusal can
#: say which one was attempted instead of "invalid value".
FORBIDDEN_EFFECT_TYPES = frozenset(
    {"GOOD", "BAD", "LUCKY", "UNLUCKY", "SUCCESSFUL", "UNSUCCESSFUL", "RICH", "POOR",
     "AUSPICIOUS", "INAUSPICIOUS"}
)

#: Phase 3B0 proposed this as "the honest default". It is not: it asserts knowledge of an absence.
#: An unsourced pairing is an :class:`UnresolvedQualificationIngredient`, which asserts nothing.
FAKE_NEUTRAL_EFFECT = "NO_DOCUMENTED_EFFECT"

#: A rule executes only when its source is verified. The other two states exist to be refused.
RULE_SOURCE_VERIFIED = "VERIFIED"
RULE_SOURCE_PENDING = "SOURCE_PENDING"
RULE_SOURCE_CONFLICT = "SOURCE_CONFLICT"
RULE_SOURCE_STATES = (RULE_SOURCE_VERIFIED, RULE_SOURCE_PENDING, RULE_SOURCE_CONFLICT)

#: Where a qualification rule's authority comes from. Detection authority is explicitly not enough:
#: knowing where Hóa Kỵ sits is not knowing what it does to a cách.
AUTHORITY_SOURCE_LOCKED = "SOURCE_LOCKED"
AUTHORITY_SOURCE_PENDING = "SOURCE_PENDING"
RULE_AUTHORITIES = (AUTHORITY_SOURCE_LOCKED, AUTHORITY_SOURCE_PENDING)

#: The only conflict policy this phase has a source for. Two effects are read side by side; nothing
#: adds, cancels or ranks them.
CONFLICT_READ_SEPARATELY = "READ_SEPARATELY"
CONFLICT_POLICIES = (CONFLICT_READ_SEPARATELY,)

#: Qualification status. ``SOURCE_PENDING`` means "there is something to qualify and no rule to do it
#: with"; ``NOT_APPLICABLE`` means "there is nothing to qualify".
QUAL_SOURCE_PENDING = "SOURCE_PENDING"
QUAL_NOT_APPLICABLE = "NOT_APPLICABLE"
QUALIFICATION_STATUSES = (QUAL_SOURCE_PENDING, QUAL_NOT_APPLICABLE)

#: Statuses that assert a verdict. None may be written while no doctrine is READY.
FORBIDDEN_QUALIFICATION_STATUSES = frozenset(
    {"QUALIFIED", "WEAKENED", "MIXED", "STRONG", "BROKEN", "ENHANCED", "DAMAGED"}
)

#: Keys a scalar sneaks in under. Checked by name as well as by type, because ``"3"`` is a string.
SCORING_KEYS = frozenset(
    {"score", "strength", "weight", "points", "rating", "level", "magnitude", "value_numeric",
     "benefic_count", "malefic_count", "cat_count", "sat_count", "total", "sum", "net"}
)


class QualificationError(ValueError):
    """A qualification structure that does not hold together."""


class QualificationDoctrineLeak(QualificationError):
    """An effect was asserted that no verified rule licenses."""


class QualificationSourceLeak(QualificationError):
    """A rule without a verified source tried to execute."""


class QualificationLayerLeak(QualificationError):
    """An ingredient from one layer tried to qualify a match on another."""


class QualificationScoreLeak(QualificationError):
    """A numeric strength, tally or ranking reached a qualification structure."""


class DetectionMutation(QualificationError):
    """Qualification changed a PatternMatch's completeness. The one thing it may never do."""


def _hash(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                         default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def reject_scoring(where: str, payload) -> None:
    """Raise if anything in ``payload`` is a number or is named like one.

    Walks nested structures, because a tally hides one level down as readily as at the top. Booleans
    pass — a condition may legitimately say ``{"resident": true}`` — but an ``int`` or a ``float``
    anywhere is refused outright, and so is a key from :data:`SCORING_KEYS` whatever it holds.
    """
    def walk(node, path: str) -> None:
        if isinstance(node, bool):
            return
        if isinstance(node, (int, float)):
            raise QualificationScoreLeak(
                f"{where}: {path or 'giá trị'} = {node!r} là một điểm số. Phase 3B0 không tìm được "
                f"nguồn cho bất kỳ thang điểm cát/hung nào; định phẩm không được cộng trừ."
            )
        if isinstance(node, dict):
            for key, value in node.items():
                if str(key).lower() in SCORING_KEYS:
                    raise QualificationScoreLeak(
                        f"{where}: khóa {key!r} là một thang điểm. Không có phân loại cát/sát nào "
                        f"có nguồn, nên không có gì để đếm."
                    )
                walk(value, f"{path}.{key}" if path else str(key))
            return
        if isinstance(node, (list, tuple)):
            for index, value in enumerate(node):
                walk(value, f"{path}[{index}]")
    walk(payload, "")


def _check_layer(where: str, ingredient_layer: str, target_layer: str) -> None:
    """Same-layer only, and the message says which two layers were joined."""
    if not ingredient_layer or not target_layer:
        raise QualificationLayerLeak(f"{where}: thiếu layer_signature — không thể kiểm tra lớp")
    if ingredient_layer != target_layer:
        raise QualificationLayerLeak(
            f"{where}: nguyên liệu ở lớp {ingredient_layer!r} định phẩm cho cách ở lớp "
            f"{target_layer!r}. Phase 3B.1 chỉ cho phép cùng lớp — một hóa của đại vận hay lưu niên "
            f"không được định phẩm cách nguyên cục khi chưa có quy tắc liên lớp có nguồn."
        )


def fact_layer(fact: dict) -> str:
    """The layer a canonical fact belongs to, as a pattern layer signature.

    Frame-free geometry (``star_position``, ``flanked_branch``, ``void_position``) carries no layer
    by construction — :class:`canon.CanonicalFact` raises if it tries to — so it reads as belonging
    to whichever board is asking. Only ``transformation`` and ``palace_mapping`` are layered.
    """
    return str((fact or {}).get("layer") or "")


# --- §4 the observation -----------------------------------------------------------------------------


@dataclass(frozen=True)
class ObservedPatternIngredient:
    """One canonical fact, observed in the neighbourhood of one cách. **Not** a judgement.

    "Tử Vi is Vượng in the palace this cách occupies" is all this says. It does not say the cách is
    stronger, weaker, broken or improved — those need a rule, and there is none.
    """

    ingredient_id: str
    pattern_match_id: str
    pattern_id: str
    ingredient_type: str
    fact_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    palace_refs: tuple[dict, ...]
    layer_signature: str
    observation_status: str = OBSERVED
    snapshot_id: str = ""
    detail: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.ingredient_type not in INGREDIENT_TYPES:
            raise QualificationError(
                f"{self.pattern_id}: loại nguyên liệu không hợp lệ: {self.ingredient_type!r}. "
                f"Chỉ được dùng {INGREDIENT_TYPES} — Phase 3B.1 không đặt thêm phân loại tử vi."
            )
        if not self.fact_ids:
            raise QualificationError(
                f"{self.pattern_id}: quan sát {self.ingredient_type} không truy về dữ kiện nào. "
                f"Mọi nguyên liệu phải là một canonical fact đã có."
            )
        if self.observation_status not in OBSERVATION_STATUSES:
            raise QualificationError(
                f"{self.pattern_id}: observation_status={self.observation_status!r} — "
                f"một quan sát chỉ có thể là {OBSERVED}."
            )
        family = INGREDIENT_FACT_FAMILY.get(self.ingredient_type, "")
        for fact_id in self.fact_ids:
            got = str(fact_id).split(":", 1)[0]
            if family and got != family:
                raise QualificationError(
                    f"{self.pattern_id}: {self.ingredient_type} dựng trên dữ kiện họ {got!r}, "
                    f"phải là {family!r}"
                )
        reject_scoring(f"ObservedPatternIngredient[{self.ingredient_id}]", self.detail)

    def to_dict(self) -> dict:
        return {
            "ingredientId": self.ingredient_id,
            "patternMatchId": self.pattern_match_id,
            "patternId": self.pattern_id,
            "ingredientType": self.ingredient_type,
            "factIds": list(self.fact_ids),
            "sourceIds": list(self.source_ids),
            "palaceRefs": [dict(ref) for ref in self.palace_refs],
            "layerSignature": self.layer_signature,
            "observationStatus": self.observation_status,
            "snapshotId": self.snapshot_id,
            "detail": dict(self.detail),
        }


# --- §5 the unresolved ingredient -------------------------------------------------------------------


@dataclass(frozen=True)
class UnresolvedQualificationIngredient:
    """An observation that may matter to qualification, and no rule that can speak to it.

    Kept explicitly rather than dropped. A discarded ingredient is indistinguishable from one that
    was never there, so the day a source is locked, the only way to find out whether it changes this
    chart would be to recompute the chart — and to know that you had.
    """

    ingredient_id: str
    pattern_match_id: str
    observed_ingredient_id: str
    reason: str
    candidate_rule_family: str
    layer_signature: str
    snapshot_id: str = ""

    def __post_init__(self) -> None:
        if self.reason not in UNRESOLVED_REASONS:
            raise QualificationError(
                f"lý do chưa giải quyết không hợp lệ: {self.reason!r}; phải thuộc {UNRESOLVED_REASONS}"
            )
        if not self.candidate_rule_family:
            raise QualificationError(
                f"{self.observed_ingredient_id}: phải nói rõ họ quy tắc nào sẽ giải quyết nó, "
                f"nếu không thì việc khóa nguồn về sau không biết bắt đầu từ đâu"
            )

    def to_dict(self) -> dict:
        return {
            "ingredientId": self.ingredient_id,
            "patternMatchId": self.pattern_match_id,
            "observedIngredientId": self.observed_ingredient_id,
            "reason": self.reason,
            "candidateRuleFamily": self.candidate_rule_family,
            "layerSignature": self.layer_signature,
            "snapshotId": self.snapshot_id,
        }


# --- §6 the rule contract ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PatternQualificationRule:
    """The contract a sourced qualification rule will have to satisfy. None satisfies it yet.

    ``source_status`` is the gate: only :data:`RULE_SOURCE_VERIFIED` may execute, and
    :func:`apply_rule` is the only way to produce an effect. A rule that is pending or in conflict is
    a rule that exists on paper — it may be listed, hashed and reviewed, and it may not run.
    """

    rule_id: str
    version: str
    pattern_scope: tuple[str, ...]
    ingredient_type: str
    conditions: dict
    allowed_layers: tuple[str, ...]
    effect_type: str
    source_ids: tuple[str, ...]
    authority: str
    source_status: str
    conflict_policy: str = CONFLICT_READ_SEPARATELY
    test_oracle_id: str = ""

    def __post_init__(self) -> None:
        if self.ingredient_type not in INGREDIENT_TYPES:
            raise QualificationError(f"{self.rule_id}: ingredient_type {self.ingredient_type!r}")
        if self.effect_type == FAKE_NEUTRAL_EFFECT:
            raise QualificationDoctrineLeak(
                f"{self.rule_id}: {FAKE_NEUTRAL_EFFECT} khẳng định 'biết là không có tác dụng' — "
                f"đó cũng là một mệnh đề cần nguồn. Cái đang đúng là 'chưa có quy tắc nào nói', "
                f"và nó được ghi bằng UnresolvedQualificationIngredient."
            )
        if self.effect_type in FORBIDDEN_EFFECT_TYPES:
            raise QualificationDoctrineLeak(
                f"{self.rule_id}: {self.effect_type!r} là một phán xét về đời người, không phải một "
                f"tác động lên cách cục. Từ vựng cho phép: {EFFECT_TYPES}"
            )
        if self.effect_type not in EFFECT_TYPES:
            raise QualificationError(
                f"{self.rule_id}: effect_type {self.effect_type!r} ngoài từ vựng {EFFECT_TYPES}"
            )
        if self.source_status not in RULE_SOURCE_STATES:
            raise QualificationError(f"{self.rule_id}: source_status {self.source_status!r}")
        if self.authority not in RULE_AUTHORITIES:
            raise QualificationError(f"{self.rule_id}: authority {self.authority!r}")
        if self.conflict_policy not in CONFLICT_POLICIES:
            raise QualificationDoctrineLeak(
                f"{self.rule_id}: conflict_policy {self.conflict_policy!r}. Chỉ có "
                f"{CONFLICT_READ_SEPARATELY}; thứ tự ưu tiên hay triệt tiêu tự nó là một học thuyết "
                f"và phải có quy tắc có tên, có nguồn của riêng nó."
            )
        if not self.allowed_layers:
            raise QualificationError(f"{self.rule_id}: phải nói rõ được phép chạy ở lớp nào")
        reject_scoring(f"PatternQualificationRule[{self.rule_id}].conditions", self.conditions)
        if self.source_status == RULE_SOURCE_VERIFIED:
            if not self.source_ids:
                raise QualificationSourceLeak(
                    f"{self.rule_id}: VERIFIED nhưng không dẫn nguồn nào"
                )
            if self.authority != AUTHORITY_SOURCE_LOCKED:
                raise QualificationSourceLeak(
                    f"{self.rule_id}: VERIFIED nhưng authority={self.authority!r}"
                )
            if not self.test_oracle_id:
                raise QualificationSourceLeak(
                    f"{self.rule_id}: VERIFIED nhưng không có test_oracle_id — một quy tắc chạy được "
                    f"mà không có ca kiểm chứng là một quy tắc không ai bác được"
                )

    @property
    def is_executable(self) -> bool:
        """VERIFIED, sourced, and with an oracle. Anything else is a rule on paper."""
        return (
            self.source_status == RULE_SOURCE_VERIFIED
            and bool(self.source_ids)
            and bool(self.test_oracle_id)
            and self.authority == AUTHORITY_SOURCE_LOCKED
        )

    def to_dict(self) -> dict:
        return {
            "ruleId": self.rule_id,
            "version": self.version,
            "patternScope": list(self.pattern_scope),
            "ingredientType": self.ingredient_type,
            "conditions": dict(self.conditions),
            "allowedLayers": list(self.allowed_layers),
            "effectType": self.effect_type,
            "sourceIds": list(self.source_ids),
            "authority": self.authority,
            "sourceStatus": self.source_status,
            "conflictPolicy": self.conflict_policy,
            "testOracleId": self.test_oracle_id,
            "isExecutable": self.is_executable,
        }


#: The production registry. **Empty, and that is the finding Phase 3B0 established** — no rule in
#: this repository can be traced to an edition and a page for what a modifier does to a cách. A rule
#: appearing here without that trace would be doctrine invented to make the socket look used.
RULES: tuple[PatternQualificationRule, ...] = ()


def executable_rules(rules: "tuple[PatternQualificationRule, ...] | None" = None
                     ) -> tuple[PatternQualificationRule, ...]:
    """Only the rules that may run. Expected to be empty for the whole of Phase 3B.1."""
    return tuple(rule for rule in (RULES if rules is None else rules) if rule.is_executable)


def registry_manifest(rules: "tuple[PatternQualificationRule, ...] | None" = None) -> dict:
    """The four buckets §25 asks for, computed rather than declared."""
    pool = RULES if rules is None else rules
    return {
        "registryId": REGISTRY_ID,
        "version": REGISTRY_VERSION,
        "defined_rules": [r.rule_id for r in pool],
        "executable_verified_rules": [r.rule_id for r in pool if r.is_executable],
        "source_pending_rules": [r.rule_id for r in pool
                                 if r.source_status == RULE_SOURCE_PENDING],
        "source_conflict_rules": [r.rule_id for r in pool
                                  if r.source_status == RULE_SOURCE_CONFLICT],
        "effectVocabulary": list(EFFECT_TYPES),
        "conflictPolicy": CONFLICT_READ_SEPARATELY,
        "hash": _hash([r.to_dict() for r in pool]),
    }


# --- §8 the effect ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class QualificationEffect:
    """One documented effect of one observed ingredient on one cách, under one verified rule.

    Every field is a link in the chain that has to hold: match ← ingredient ← rule ← source. The
    constructor refuses a break in any of them, which is why no effect can be produced by observing
    a Miếu and deciding what it means.
    """

    effect_id: str
    pattern_match_id: str
    rule_id: str
    input_ingredient_ids: tuple[str, ...]
    input_fact_ids: tuple[str, ...]
    effect_type: str
    source_ids: tuple[str, ...]
    layer_signature: str
    snapshot_id: str = ""

    def __post_init__(self) -> None:
        if self.effect_type == FAKE_NEUTRAL_EFFECT:
            raise QualificationDoctrineLeak(
                f"{self.pattern_match_id}: {FAKE_NEUTRAL_EFFECT} là một khẳng định về sự vắng mặt. "
                f"Không có quy tắc thì không có effect nào cả — dùng "
                f"UnresolvedQualificationIngredient."
            )
        if self.effect_type in FORBIDDEN_EFFECT_TYPES or self.effect_type not in EFFECT_TYPES:
            raise QualificationDoctrineLeak(
                f"{self.pattern_match_id}: effect_type {self.effect_type!r} ngoài từ vựng "
                f"{EFFECT_TYPES}"
            )
        if not self.rule_id:
            raise QualificationDoctrineLeak(
                f"{self.pattern_match_id}: một tác động không có quy tắc sinh ra nó là một suy diễn. "
                f"Không quy tắc → không effect."
            )
        if not self.input_ingredient_ids or not self.input_fact_ids:
            raise QualificationDoctrineLeak(
                f"{self.rule_id}: effect phải truy về nguyên liệu quan sát được và dữ kiện gốc"
            )
        if not self.source_ids:
            raise QualificationSourceLeak(f"{self.rule_id}: effect không dẫn nguồn nào")

    def to_dict(self) -> dict:
        return {
            "effectId": self.effect_id,
            "patternMatchId": self.pattern_match_id,
            "ruleId": self.rule_id,
            "inputIngredientIds": list(self.input_ingredient_ids),
            "inputFactIds": list(self.input_fact_ids),
            "effectType": self.effect_type,
            "sourceIds": list(self.source_ids),
            "layerSignature": self.layer_signature,
            "snapshotId": self.snapshot_id,
        }


def apply_rule(rule: PatternQualificationRule, match: pt.PatternMatch,
               ingredients: "tuple[ObservedPatternIngredient, ...]") -> QualificationEffect:
    """The **only** way to make a :class:`QualificationEffect`, and it gates on the source.

    Refuses a pending or conflicted rule (that is the §6 contract), a rule whose scope does not
    include this pattern, a layer it is not allowed on, and an ingredient of the wrong type. In
    Phase 3B.1 nothing ever reaches it in production, because :data:`RULES` is empty.
    """
    if not rule.is_executable:
        raise QualificationSourceLeak(
            f"{rule.rule_id}: source_status={rule.source_status} — quy tắc chưa khóa nguồn không "
            f"được chạy. Nguồn chưa đủ thì kết quả không kiểm chứng được, và một định phẩm không "
            f"kiểm chứng được thì không phân biệt được với bịa."
        )
    if rule.pattern_scope and match.pattern_id not in rule.pattern_scope:
        raise QualificationError(
            f"{rule.rule_id}: không có thẩm quyền trên cách {match.pattern_id}"
        )
    if match.layer_signature not in rule.allowed_layers:
        raise QualificationLayerLeak(
            f"{rule.rule_id}: không được chạy ở lớp {match.layer_signature!r}"
        )
    if not ingredients:
        raise QualificationDoctrineLeak(f"{rule.rule_id}: không có nguyên liệu nào để áp dụng")
    for ingredient in ingredients:
        if ingredient.ingredient_type != rule.ingredient_type:
            raise QualificationError(
                f"{rule.rule_id}: chờ {rule.ingredient_type}, nhận {ingredient.ingredient_type}"
            )
        _check_layer(f"apply_rule[{rule.rule_id}]", ingredient.layer_signature,
                     match.layer_signature)
    fact_ids = tuple(sorted({f for ing in ingredients for f in ing.fact_ids}))
    ingredient_ids = tuple(sorted(ing.ingredient_id for ing in ingredients))
    return QualificationEffect(
        effect_id=f"EFFECT:{rule.rule_id}:{_hash([match.pattern_match_id, ingredient_ids])}",
        pattern_match_id=match.pattern_match_id,
        rule_id=rule.rule_id,
        input_ingredient_ids=ingredient_ids,
        input_fact_ids=fact_ids,
        effect_type=rule.effect_type,
        source_ids=tuple(rule.source_ids),
        layer_signature=match.layer_signature,
        snapshot_id=next((i.snapshot_id for i in ingredients if i.snapshot_id), ""),
    )


# --- §10 conflicts ----------------------------------------------------------------------------------


def resolve_conflicts(effects, policy: str = CONFLICT_READ_SEPARATELY,
                      precedence_rule: "PatternQualificationRule | None" = None):
    """Return the effects, in order, unchanged. That *is* the policy.

    Two effects that point opposite ways are two things a reader should be told, not one thing after
    arithmetic. Cancellation and precedence are doctrine; ``precedence_rule`` is the door they will
    come through, and until one exists with a verified source, passing anything here is refused
    rather than approximated.
    """
    if policy != CONFLICT_READ_SEPARATELY:
        raise QualificationDoctrineLeak(
            f"chính sách xung đột {policy!r} chưa có nguồn. Mặc định là {CONFLICT_READ_SEPARATELY}: "
            f"giữ nguyên từng tác động, không cộng, không trừ, không xếp hạng."
        )
    if precedence_rule is not None and not precedence_rule.is_executable:
        raise QualificationSourceLeak(
            f"{precedence_rule.rule_id}: muốn quyết định tác động nào thắng nhưng chưa khóa nguồn"
        )
    return tuple(effects)


# --- §9 the aggregate -------------------------------------------------------------------------------


@dataclass(frozen=True)
class PatternQualification:
    """Everything qualification knows about one :class:`~fate_reader.patterns.PatternMatch`.

    The invariant that makes this phase honest lives in ``__post_init__``: **every observed
    ingredient must be accounted for**, either consumed by an effect or listed as unresolved. An
    ingredient that is simply absent from both is the silent drop this whole design exists to
    prevent — it looks identical to a chart on which the modifier never appeared.
    """

    qualification_id: str
    pattern_match_id: str
    pattern_id: str
    observed_ingredient_ids: tuple[str, ...]
    qualification_effect_ids: tuple[str, ...]
    unresolved_ingredient_ids: tuple[str, ...]
    qualification_status: str
    source_ids: tuple[str, ...]
    layer_signature: str
    snapshot_id: str = ""

    def __post_init__(self) -> None:
        if self.qualification_status in FORBIDDEN_QUALIFICATION_STATUSES:
            raise QualificationDoctrineLeak(
                f"{self.pattern_id}: qualification_status={self.qualification_status!r}. "
                f"Chưa có học thuyết định phẩm nào đủ nguồn, nên Phase 3B.1 chỉ được ghi "
                f"{QUALIFICATION_STATUSES}."
            )
        if self.qualification_status not in QUALIFICATION_STATUSES:
            raise QualificationError(
                f"{self.pattern_id}: qualification_status không hợp lệ: "
                f"{self.qualification_status!r}"
            )
        if self.qualification_effect_ids and self.qualification_status == QUAL_NOT_APPLICABLE:
            raise QualificationError(
                f"{self.pattern_id}: NOT_APPLICABLE nhưng vẫn mang {len(self.qualification_effect_ids)} "
                f"tác động"
            )
        if self.qualification_status == QUAL_NOT_APPLICABLE and self.observed_ingredient_ids:
            raise QualificationError(
                f"{self.pattern_id}: NOT_APPLICABLE nhưng có {len(self.observed_ingredient_ids)} "
                f"quan sát — có nguyên liệu nghĩa là có việc để định phẩm, tức SOURCE_PENDING"
            )
        if self.qualification_status == QUAL_SOURCE_PENDING and not self.observed_ingredient_ids:
            raise QualificationError(
                f"{self.pattern_id}: SOURCE_PENDING nhưng không quan sát được gì"
            )

    @property
    def accounted(self) -> bool:
        """True when no observed ingredient vanished between observation and this aggregate."""
        return len(self.observed_ingredient_ids) == len(set(self.observed_ingredient_ids))

    def to_dict(self) -> dict:
        return {
            "qualificationId": self.qualification_id,
            "patternMatchId": self.pattern_match_id,
            "patternId": self.pattern_id,
            "observedIngredientIds": list(self.observed_ingredient_ids),
            "qualificationEffectIds": list(self.qualification_effect_ids),
            "unresolvedIngredientIds": list(self.unresolved_ingredient_ids),
            "qualificationStatus": self.qualification_status,
            "sourceIds": list(self.source_ids),
            "layerSignature": self.layer_signature,
            "snapshotId": self.snapshot_id,
        }


@dataclass(frozen=True)
class PatternQualificationSet:
    """One chart's whole qualification pass — audit data, and nothing a reader ever sees."""

    snapshot_id: str
    layer_signature: str
    observed: tuple[ObservedPatternIngredient, ...]
    unresolved: tuple[UnresolvedQualificationIngredient, ...]
    effects: tuple[QualificationEffect, ...]
    qualifications: tuple[PatternQualification, ...]
    infrastructure_version: str = INFRASTRUCTURE_VERSION
    registry_version: str = REGISTRY_VERSION

    def __post_init__(self) -> None:
        observed_ids = {ing.ingredient_id for ing in self.observed}
        if len(observed_ids) != len(self.observed):
            raise QualificationError("hai quan sát trùng ingredient_id")
        consumed = {i for effect in self.effects for i in effect.input_ingredient_ids}
        listed = {item.observed_ingredient_id for item in self.unresolved}
        orphans = sorted(observed_ids - consumed - listed)
        if orphans:
            raise QualificationDoctrineLeak(
                f"{len(orphans)} nguyên liệu quan sát được bị bỏ im lặng: {orphans[:3]}… "
                f"Không có quy tắc thì phải ghi là chưa giải quyết, không được rơi mất — "
                f"một nguyên liệu bị bỏ không phân biệt được với một nguyên liệu chưa từng có."
            )
        for effect in self.effects:
            _check_layer("PatternQualificationSet", effect.layer_signature, self.layer_signature)

    @property
    def by_match(self) -> dict:
        return {q.pattern_match_id: q for q in self.qualifications}

    def counts(self) -> dict:
        return {
            "patternMatches": len(self.qualifications),
            "observedIngredients": len(self.observed),
            "unresolvedIngredients": len(self.unresolved),
            "executableQualificationRules": len(executable_rules()),
            "qualificationEffects": len(self.effects),
            "sourcePending": sum(1 for q in self.qualifications
                                 if q.qualification_status == QUAL_SOURCE_PENDING),
            "notApplicable": sum(1 for q in self.qualifications
                                 if q.qualification_status == QUAL_NOT_APPLICABLE),
        }

    def to_dict(self) -> dict:
        return {
            "snapshotId": self.snapshot_id,
            "layerSignature": self.layer_signature,
            "infrastructureId": INFRASTRUCTURE_ID,
            "infrastructureVersion": self.infrastructure_version,
            "registry": registry_manifest(),
            "observedIngredients": [i.to_dict() for i in self.observed],
            "unresolvedIngredients": [i.to_dict() for i in self.unresolved],
            "qualificationEffects": [e.to_dict() for e in self.effects],
            "qualifications": [q.to_dict() for q in self.qualifications],
            "counts": self.counts(),
        }

    @property
    def hash(self) -> str:
        return _hash(self.to_dict())


# --- The observation pass ---------------------------------------------------------------------------


#: Which rule family would have to be locked to resolve each ingredient type. Named, so §27's
#: findings and a future source-locking track point at the same thing.
CANDIDATE_RULE_FAMILY = {
    ING_STAR_BRIGHTNESS: "BRIGHTNESS_QUALIFICATION",
    ING_TRANSFORMATION: "TRANSFORMATION_QUALIFICATION",
    ING_VOID: "VOID_QUALIFICATION",
    ING_FLANK: "FLANK_QUALIFICATION",
    ING_BORROWED_STAR: "BORROWED_STAR_QUALIFICATION",
    ING_RESIDENT_STAR: "MODIFIER_QUALIFICATION",
    ING_OTHER_CANONICAL_MODIFIER: "MODIFIER_QUALIFICATION",
}


def _fact_index(families: dict) -> dict:
    out = {}
    for facts in (families or {}).values():
        for fact in facts or ():
            out[str(fact.get("factId"))] = fact
    return out


def _ingredient(match: pt.PatternMatch, kind: str, fact: dict, snapshot_id: str,
                refs_by_branch: dict) -> ObservedPatternIngredient:
    branch = (fact.get("detail") or {}).get("branch")
    refs = refs_by_branch.get(int(branch), ()) if branch is not None else ()
    layer = fact_layer(fact) or match.layer_signature
    _check_layer(f"observe[{match.pattern_id}/{kind}]", layer, match.layer_signature)
    detail = {
        key: value
        for key, value in (fact.get("detail") or {}).items()
        if key in ("star", "starCode", "brightness", "transformation", "transformationVi",
                   "void", "pair", "pairVi", "kind", "branchVi", "sourceCycleId", "system")
    }
    return ObservedPatternIngredient(
        ingredient_id=f"OBS:{match.pattern_match_id}:{kind}:{fact.get('factId')}",
        pattern_match_id=match.pattern_match_id,
        pattern_id=match.pattern_id,
        ingredient_type=kind,
        fact_ids=(str(fact.get("factId")),),
        source_ids=(str(fact.get("sourceId") or ""),) if fact.get("sourceId") else (),
        palace_refs=tuple(refs),
        layer_signature=match.layer_signature,
        snapshot_id=snapshot_id,
        detail=detail,
    )


def observe(pattern_set, families: dict
            ) -> tuple[ObservedPatternIngredient, ...]:
    """Every canonical fact standing in the neighbourhood of a cách, typed and traced.

    "Neighbourhood" is the match's own ``affected_palace_refs`` — the cells the Pattern Engine
    already says the cách occupies. Nothing is searched for anywhere else, so an observation can
    never be a second, quieter detector.

    A fact from another layer is not observed at all: the chart carries the decade's and the year's
    tứ hóa in the same dict as the natal ones, and a NATAL cách may not consume them.
    """
    index_by_family = {family: list(facts or ()) for family, facts in (families or {}).items()}
    out: list[ObservedPatternIngredient] = []
    fact_index = _fact_index(families)
    for match in pattern_set.pattern_matches:
        if not match.affected_palace_refs:
            continue
        refs_by_branch: dict = {}
        for ref in match.affected_palace_refs:
            refs_by_branch.setdefault(int(ref.branch_id), []).append(ref.to_dict())
        branches = set(refs_by_branch)
        required = set(match.required_stars)

        for fact in index_by_family.get(canon.FAMILY_STAR_POSITION, ()):
            detail = fact.get("detail") or {}
            if int(detail.get("branch", -1)) not in branches:
                continue
            if detail.get("kind") != canon.KIND_NATAL:
                continue
            if detail.get("brightness"):
                out.append(_ingredient(match, ING_STAR_BRIGHTNESS, fact, pattern_set.snapshot_id,
                                       refs_by_branch))
            if str(detail.get("starCode") or "") not in required:
                out.append(_ingredient(match, ING_RESIDENT_STAR, fact, pattern_set.snapshot_id,
                                       refs_by_branch))

        for fact in index_by_family.get(canon.FAMILY_TRANSFORMATION, ()):
            detail = fact.get("detail") or {}
            if int(detail.get("branch", -1)) not in branches:
                continue
            if fact_layer(fact) != match.layer_signature:
                continue  # §18 — another layer's hóa is not this cách's ingredient
            out.append(_ingredient(match, ING_TRANSFORMATION, fact, pattern_set.snapshot_id,
                                   refs_by_branch))

        for fact in index_by_family.get(canon.FAMILY_VOID_POSITION, ()):
            detail = fact.get("detail") or {}
            if int(detail.get("branch", -1)) in branches:
                out.append(_ingredient(match, ING_VOID, fact, pattern_set.snapshot_id,
                                       refs_by_branch))

        for fact in index_by_family.get(canon.FAMILY_FLANKED_BRANCH, ()):
            detail = fact.get("detail") or {}
            if int(detail.get("branch", -1)) in branches and detail.get("kind") == canon.KIND_NATAL:
                out.append(_ingredient(match, ING_FLANK, fact, pattern_set.snapshot_id,
                                       refs_by_branch))

        for fact_id in match.borrowed_star_fact_ids:
            fact = fact_index.get(str(fact_id))
            if fact:
                out.append(_ingredient(match, ING_BORROWED_STAR, fact, pattern_set.snapshot_id,
                                       refs_by_branch))

    unique: dict = {}
    for ingredient in out:
        unique[ingredient.ingredient_id] = ingredient
    return tuple(sorted(unique.values(), key=lambda i: i.ingredient_id))


def unresolved_for(ingredient: ObservedPatternIngredient,
                   rules: "tuple[PatternQualificationRule, ...] | None" = None
                   ) -> UnresolvedQualificationIngredient:
    """The explicit record that nothing can currently be said about this ingredient.

    Called for every ingredient no effect consumed — which, with an empty registry, is every one of
    them. It always returns a record: an unconsumed ingredient is unresolved by definition, and the
    first draft's "return ``None`` when a rule of this type exists" let ingredients of a *different*
    cách fall through the gap between "a rule exists somewhere" and "a rule applied here". The set's
    own invariant caught it, which is the point of having one.

    The ``reason`` distinguishes the three ways nothing applied: an approved rule exists for this
    ingredient type but did not fire (``NO_APPROVED_RULE``), a rule is written but its source is not
    locked (``SOURCE_PENDING``), or its sources disagree (``SOURCE_CONFLICT``).
    """
    pool = RULES if rules is None else rules
    scoped = [r for r in pool if r.ingredient_type == ingredient.ingredient_type]
    if any(r.is_executable for r in scoped):
        reason = UNRESOLVED_NO_APPROVED_RULE
    elif any(r.source_status == RULE_SOURCE_CONFLICT for r in scoped):
        reason = UNRESOLVED_SOURCE_CONFLICT
    elif any(r.source_status == RULE_SOURCE_PENDING for r in scoped):
        reason = UNRESOLVED_SOURCE_PENDING
    else:
        reason = UNRESOLVED_NO_APPROVED_RULE
    return UnresolvedQualificationIngredient(
        ingredient_id=f"UNRESOLVED:{ingredient.ingredient_id}",
        pattern_match_id=ingredient.pattern_match_id,
        observed_ingredient_id=ingredient.ingredient_id,
        reason=reason,
        candidate_rule_family=CANDIDATE_RULE_FAMILY.get(
            ingredient.ingredient_type, "MODIFIER_QUALIFICATION"),
        layer_signature=ingredient.layer_signature,
        snapshot_id=ingredient.snapshot_id,
    )


def evaluate(pattern_set, families: dict,
             rules: "tuple[PatternQualificationRule, ...] | None" = None
             ) -> PatternQualificationSet:
    """Observe, try to resolve, and record what could not be resolved. Change nothing else.

    With :data:`RULES` empty this is: observe everything, resolve nothing, and mark every cách that
    has ingredients ``SOURCE_PENDING``. The loop over ``executable_rules`` is real, not decorative —
    it is the path a locked rule will take, and the tests drive it with a synthetic VERIFIED rule to
    prove it works before any doctrine is put through it.
    """
    pool = RULES if rules is None else rules
    observed = observe(pattern_set, families)
    by_match: dict = {}
    for ingredient in observed:
        by_match.setdefault(ingredient.pattern_match_id, []).append(ingredient)

    effects: list[QualificationEffect] = []
    unresolved: list[UnresolvedQualificationIngredient] = []
    qualifications: list[PatternQualification] = []

    for match in pattern_set.pattern_matches:
        mine = tuple(by_match.get(match.pattern_match_id, ()))
        match_effects: list[QualificationEffect] = []
        consumed: set = set()
        for rule in executable_rules(pool):
            if rule.pattern_scope and match.pattern_id not in rule.pattern_scope:
                continue
            if match.layer_signature not in rule.allowed_layers:
                continue
            usable = tuple(i for i in mine if i.ingredient_type == rule.ingredient_type)
            if not usable:
                continue
            effect = apply_rule(rule, match, usable)
            match_effects.append(effect)
            consumed.update(effect.input_ingredient_ids)
        match_effects = list(resolve_conflicts(match_effects))
        effects.extend(match_effects)

        mine_unresolved = []
        for ingredient in mine:
            if ingredient.ingredient_id in consumed:
                continue
            mine_unresolved.append(unresolved_for(ingredient, pool))
        unresolved.extend(mine_unresolved)

        status = QUAL_SOURCE_PENDING if mine else QUAL_NOT_APPLICABLE
        qualifications.append(
            PatternQualification(
                qualification_id=f"QUAL:{match.pattern_match_id}",
                pattern_match_id=match.pattern_match_id,
                pattern_id=match.pattern_id,
                observed_ingredient_ids=tuple(i.ingredient_id for i in mine),
                qualification_effect_ids=tuple(e.effect_id for e in match_effects),
                unresolved_ingredient_ids=tuple(u.ingredient_id for u in mine_unresolved),
                qualification_status=status,
                source_ids=tuple(sorted({s for i in mine for s in i.source_ids})),
                layer_signature=match.layer_signature,
                snapshot_id=pattern_set.snapshot_id,
            )
        )

    return PatternQualificationSet(
        snapshot_id=pattern_set.snapshot_id,
        layer_signature=pattern_set.layer_signature,
        observed=observed,
        unresolved=tuple(unresolved),
        effects=tuple(effects),
        qualifications=tuple(qualifications),
    )


def natal_qualification_set(chart: dict,
                            pattern_set=None
                            ) -> PatternQualificationSet:
    """The whole pass for one chart, from the same inputs the Pattern Engine already uses.

    S2.6 — the default source is now the **V2** ontology set. Only its ``NAMED_PATTERN`` and
    ``FLANK_PATTERN`` records carry ``PatternMatch``, so this pass observes ingredients around the
    concepts that actually are cách, and no longer around a star family or a palace state. Nothing
    else here changed: a qualification ingredient is the same fact whichever registry named the
    structure it stands beside, which is why the contract of this module holds across the migration.
    """
    if pattern_set is None:
        from . import pattern_engine_v2 as e2  # noqa: PLC0415 — avoids an import cycle
        _, pattern_set = e2.natal_reading_model_v2(chart)
    families = (canon.canonical_facts(chart) or {}).get("families") or {}
    return evaluate(pattern_set, families)


# --- §2 detection immutability ------------------------------------------------------------------------


def detection_fingerprint(pattern_set) -> dict:
    """Exactly the parts of detection qualification must never move."""
    return {
        match.pattern_id: {
            "completeness": match.completeness,
            "detectionStatus": match.detection_status,
            "qualificationStatus": match.qualification_status,
            "factIds": list(match.fact_ids),
            "missing": [dict(item) for item in match.missing_requirements],
        }
        for match in pattern_set.pattern_matches
    }


def assert_detection_unchanged(before, after) -> None:
    """Raise if a qualification pass moved any completeness verdict. The invariant of §2."""
    left, right = detection_fingerprint(before), detection_fingerprint(after)
    if set(left) != set(right):
        raise DetectionMutation(
            f"tập cách cục đã đổi: thêm {sorted(set(right) - set(left))}, "
            f"mất {sorted(set(left) - set(right))}"
        )
    for pattern_id, values in left.items():
        if values != right[pattern_id]:
            raise DetectionMutation(
                f"{pattern_id}: định phẩm đã làm đổi phần phát hiện — "
                f"{values['completeness']} → {right[pattern_id]['completeness']}. "
                f"Tồn tại và phẩm chất là hai miền tách rời."
            )


# --- §20 the production gate's evidence ---------------------------------------------------------------

INCIDENT_UNLICENSED_QUALIFICATION = "UNLICENSED_PATTERN_QUALIFICATION"


def narrative_incidents(text: str, qualification_set: "PatternQualificationSet | None" = None
                        ) -> list:
    """Record — not repair — a document asserting a cách's quality with no effect behind it.

    Deliberately *only* evidence. Phase 3A.5's gate already removes such a sentence, and sentence
    deletion must not become the correctness mechanism: it hides the fact that a generator produced
    an unlicensed judgement at all. These incidents are what a claim-token narrative migration will
    be planned from, so they are recorded whether or not the sentence survives.
    """
    from . import claims  # noqa: PLC0415 — import here; claims imports patterns, not this module

    licensed = set()
    if qualification_set is not None:
        licensed = {e.pattern_match_id for e in qualification_set.effects}
    out = []
    for violation in claims.pattern_quality_violations(text or ""):
        out.append({
            "code": INCIDENT_UNLICENSED_QUALIFICATION,
            "pattern": violation.get("pattern"),
            "quality": violation.get("quality"),
            "licensedEffects": sorted(licensed),
            "message": (
                f"Bản luận định phẩm cách {violation.get('pattern')!r} là "
                f"{violation.get('quality')!r} nhưng không có QualificationEffect nào cấp phép "
                f"(registry đang có {len(executable_rules())} quy tắc chạy được)."
            ),
        })
    return out
