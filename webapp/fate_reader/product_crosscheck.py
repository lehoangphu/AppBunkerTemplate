"""Fate Reader — ``PRODUCT_CROSSCHECK``: what the two systems independently say about one domain.

§30 asks for a comparison, and is precise about what a comparison may be. Two conditions, and both
are load-bearing:

1. **Both systems must independently produce an approved interpretation in the same domain.** A
   cross-check is not "here is some Bát Tự data next to some Tử Vi data" — that is a juxtaposition,
   and the product already had one. It is a statement that two independent readings were made and
   then compared, which means the Bát Tự side needs approved interpretations of its own. That is
   what :data:`TEN_GOD_GROUP_RULES` is: a small, deliberately conservative product registry over the
   five ten-god groups, speaking the *same closed dimension vocabulary* as
   :mod:`fate_reader.product_interpretation`.

2. **Agreement licenses nothing new.** The four verdicts say how two readings stand to each other and
   nothing else. There is no field on :class:`CrossCheck` that could hold a conclusion, and the
   docstring of :func:`crosscheck` is not the guard — the dataclass is.

The shared dimension vocabulary is the whole mechanism. Comparing two systems by reading their
Vietnamese would be comparing two writing styles; comparing them by the dimensions each *declared*
is a set operation, and it is decidable. It also means the comparison degrades honestly: a domain
where the Bát Tự side declares nothing returns ``NO_CLEAR_SIGNAL`` rather than a manufactured
agreement, and that is the answer for most domains on most charts.

**Why the Bát Tự registry is small on purpose.** Ten-god groups are the part of Bát Tự this codebase
already computes canonically (:mod:`fate_reader.ten_gods`, ``BAZI_TEN_GODS_CANONICAL_v1.0``,
``LOCKED``). Everything richer — useful gods, strength of the day master, seasonal command — is real
doctrine that this engine does not compute, and inventing it here to make the cross-check look
better would be manufacturing the second opinion the cross-check exists to obtain.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import product_interpretation as pi
from . import synthesis_roles as sr
from . import ten_gods

AUTHORITY = pi.AUTHORITY_PRODUCT_CROSSCHECK

CROSSCHECK_POLICY_ID = "FR_PRODUCT_CROSSCHECK_POLICY"
CROSSCHECK_POLICY_VERSION = "1.0"
CROSSCHECK_POLICY_REF = f"{CROSSCHECK_POLICY_ID}_v{CROSSCHECK_POLICY_VERSION}"

# --- The four verdicts ---------------------------------------------------------------------------------

VERDICT_REINFORCES = "REINFORCES"
VERDICT_COMPLEMENTS = "COMPLEMENTS"
VERDICT_DIFFERS = "DIFFERS"
VERDICT_NO_CLEAR_SIGNAL = "NO_CLEAR_SIGNAL"

VERDICTS = (VERDICT_REINFORCES, VERDICT_COMPLEMENTS, VERDICT_DIFFERS, VERDICT_NO_CLEAR_SIGNAL)

VERDICT_VI = {
    VERDICT_REINFORCES: "Hai hệ nói cùng chiều",
    VERDICT_COMPLEMENTS: "Hai hệ bổ sung cho nhau",
    VERDICT_DIFFERS: "Hai hệ nhấn vào hai chiều khác nhau",
    VERDICT_NO_CLEAR_SIGNAL: "Chưa đủ tín hiệu để đối chiếu",
}

#: Dimension pairs that pull in opposite directions. Deliberately short: a long list would make
#: ``DIFFERS`` the common answer, and a verdict that fires everywhere carries no information. Each
#: pair is one where a reader would genuinely have to reconcile two accounts of themselves.
CONTRASTING_DIMENSIONS: tuple[tuple[str, str], ...] = (
    (pi.DIM_STABILITY, pi.DIM_CHANGE),
    (pi.DIM_SELF_DIRECTION, pi.DIM_ENVIRONMENT),
    (pi.DIM_STABILITY, pi.DIM_FRICTION),
)


# --- The Bát Tự side ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TenGodGroupRule:
    """One approved product interpretation on the Bát Tự side. Same shape of promise as a
    :class:`fate_reader.product_interpretation.ProductRule`, cut down to what a cross-check needs."""

    rule_id: str
    group_id: str
    group_vi: str
    reading_vi: str
    dimensions: tuple[str, ...]
    topic_ids: tuple[str, ...]
    authority: str = pi.AUTHORITY_PRODUCT_INTERPRETATION
    status: str = pi.STATUS_ACTIVE
    policy_ref: str = CROSSCHECK_POLICY_REF

    def __post_init__(self) -> None:
        for dim in self.dimensions:
            if dim not in pi.DIMENSIONS:
                raise ValueError(f"{self.rule_id}: dimension {dim!r} ngoài từ vựng đã đóng")
        for topic in self.topic_ids:
            if topic not in pi.TOPIC_IDS:
                raise ValueError(f"{self.rule_id}: topic {topic!r} không hợp lệ")
        bad = pi._scan(self.reading_vi, pi.FORBIDDEN_ABSOLUTES + pi.FORBIDDEN_SUBJECTS)  # noqa: SLF001
        if bad:
            raise ValueError(f"{self.rule_id}: ngôn ngữ bị cấm {bad}")

    def to_dict(self) -> dict:
        return {"ruleId": self.rule_id, "groupId": self.group_id, "groupVi": self.group_vi,
                "readingVi": self.reading_vi, "dimensions": list(self.dimensions),
                "topicIds": list(self.topic_ids), "authority": self.authority,
                "status": self.status, "policyRef": self.policy_ref}


TEN_GOD_GROUP_RULES: dict[str, TenGodGroupRule] = {
    "PEERS": TenGodGroupRule(
        rule_id="PR_BAZI_PEERS_v1", group_id="PEERS", group_vi="Tỷ Kiếp",
        reading_vi=("Bên Bát Tự, nhóm Tỷ Kiếp nổi cho thấy xu hướng tự đứng, tự quyết và làm việc "
                    "ngang hàng với người khác thay vì dựa vào một chỗ dựa cố định."),
        dimensions=(pi.DIM_SELF_DIRECTION, pi.DIM_INITIATIVE),
        topic_ids=(pi.TOPIC_PERSONALITY, pi.TOPIC_SOCIAL, pi.TOPIC_FAMILY)),
    "OUTPUT": TenGodGroupRule(
        rule_id="PR_BAZI_OUTPUT_v1", group_id="OUTPUT", group_vi="Thực Thương",
        reading_vi=("Bên Bát Tự, nhóm Thực Thương nổi cho thấy xu hướng thể hiện ra ngoài: làm, "
                    "nói, tạo ra cái mới, và thấy thoải mái hơn khi có chỗ để bộc lộ."),
        dimensions=(pi.DIM_EXPRESSION_MODE, pi.DIM_CHANGE),
        topic_ids=(pi.TOPIC_PERSONALITY, pi.TOPIC_CAREER, pi.TOPIC_CHILDREN)),
    "WEALTH": TenGodGroupRule(
        rule_id="PR_BAZI_WEALTH_v1", group_id="WEALTH", group_vi="Tài",
        reading_vi=("Bên Bát Tự, nhóm Tài nổi cho thấy sự chú ý dồn về nguồn lực và những gì nắm "
                    "giữ được: cách kiếm, cách quản và cách dùng."),
        dimensions=(pi.DIM_RESOURCE,),
        topic_ids=(pi.TOPIC_FINANCE, pi.TOPIC_PROPERTY)),
    "OFFICER": TenGodGroupRule(
        rule_id="PR_BAZI_OFFICER_v1", group_id="OFFICER", group_vi="Quan Sát",
        reading_vi=("Bên Bát Tự, nhóm Quan Sát nổi cho thấy quan hệ chặt với trách nhiệm, khuôn "
                    "khổ và áp lực từ bên ngoài — đương số thường làm việc trong một thế có ràng buộc."),
        dimensions=(pi.DIM_WORKING_STYLE, pi.DIM_FRICTION, pi.DIM_ENVIRONMENT),
        topic_ids=(pi.TOPIC_CAREER, pi.TOPIC_HEALTH)),
    "RESOURCE": TenGodGroupRule(
        rule_id="PR_BAZI_RESOURCE_v1", group_id="RESOURCE", group_vi="Ấn",
        reading_vi=("Bên Bát Tự, nhóm Ấn nổi cho thấy xu hướng dựa vào học hỏi, hiểu biết và sự "
                    "nâng đỡ từ nền tảng phía sau để đi tới."),
        dimensions=(pi.DIM_KNOWLEDGE, pi.DIM_STABILITY),
        topic_ids=(pi.TOPIC_PERSONALITY, pi.TOPIC_INNER_LIFE, pi.TOPIC_FAMILY)),
}

#: How many of the four natal stems must belong to a group before its reading is asserted. Two, not
#: one: a single stem is one quarter of the visible chart and is not a *tendency* of it, and a
#: threshold of one would make three or four groups "nổi" on almost every chart — which is how a
#: cross-check quietly becomes a horoscope that always agrees with itself.
GROUP_THRESHOLD = 2


def _day_stem(chart: dict) -> str:
    for pillar in chart.get("pillars") or ():
        if isinstance(pillar, dict) and pillar.get("label") in ("Ngày", "Day"):
            return str(pillar.get("can") or "")
    return ""


def ten_god_groups(chart: dict) -> dict[str, int]:
    """How many of the four natal stems fall in each ten-god group. Canonical, not interpreted."""
    day = _day_stem(chart)
    if not day:
        return {}
    table = ten_gods.table_for(day)
    counts: dict[str, int] = {}
    for pillar in chart.get("pillars") or ():
        can = str((pillar or {}).get("can") or "")
        row = table.get(can)
        if not row:
            continue
        gid = str(row.get("groupId") or "")
        if gid:
            counts[gid] = counts.get(gid, 0) + 1
    return counts


def bazi_rules_for_topic(chart: dict, topic_id: str) -> list[TenGodGroupRule]:
    """The Bát Tự readings this chart licenses for one topic. Empty is the normal answer."""
    counts = ten_god_groups(chart)
    out = [rule for gid, rule in TEN_GOD_GROUP_RULES.items()
           if counts.get(gid, 0) >= GROUP_THRESHOLD and topic_id in rule.topic_ids]
    return sorted(out, key=lambda r: r.rule_id)


# --- The Bát Tự side, second edition --------------------------------------------------------------------
#
# Everything above is the *first* Bát Tự side this module had: five ten-god group readings, gated on
# two visible stems, written when the engine computed ten gods and nothing else about Bát Tự product
# meaning. Its own docstring says why it was small — "everything richer … is real doctrine that this
# engine does not compute, and inventing it here to make the cross-check look better would be
# manufacturing the second opinion the cross-check exists to obtain."
#
# That is no longer true. :mod:`fate_reader.bazi_interpretation` is a full Bát Tự product
# interpretation policy over the locked canonical states and :mod:`fate_reader.bazi_synthesis`
# reduces it to one interpretation per topic, so the second opinion exists and does not have to be
# manufactured. The cross-check now reads *that*, and the registry above is kept as the fallback for
# a chart whose states cannot be built — a cross-check that raised would take the Tử Vi reading down
# with it, which is a bad trade for a comparison.
#
# §29 is why this is a swap rather than an addition: "Do not compare raw facts directly. Compare
# approved INTERPRETATION DIMENSIONS." Both sides declare dimensions from the *same* closed
# vocabulary, so the comparison stays a set operation and stays decidable.


def bazi_dimensions_for_topic(chart: dict, topic_id: str) -> tuple[tuple[str, ...], tuple[str, ...],
                                                                   tuple[str, ...]]:
    """``(dimensions, rule_ids, lines)`` the Bát Tự side declares for one topic.

    Prefers the full policy and falls back to the legacy group registry, so a chart the states layer
    cannot read still produces a comparison rather than an exception.
    """
    try:
        from . import bazi_synthesis as bzs

        synth = bzs.synthesize(chart).get(topic_id)
        if synth is not None and synth.input_interpretation_claim_ids:
            lines = tuple(line for line in (synth.thesis,) + tuple(synth.explanation) if line)
            return (tuple(synth.dimensions), tuple(synth.input_interpretation_claim_ids),
                    lines[:2])
        return (), (), ()
    except Exception:  # noqa: BLE001 — a broken comparison must never break the reading
        rules = bazi_rules_for_topic(chart, topic_id)
        return (tuple(dict.fromkeys(d for r in rules for d in r.dimensions)),
                tuple(r.rule_id for r in rules),
                tuple(r.reading_vi for r in rules))


# --- The comparison --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CrossCheck:
    """One domain, two independent readings, one verdict about how they stand.

    Every field is either a verdict, a citation or a restatement of an input. There is deliberately
    no ``conclusion`` field: §30 forbids deriving anything new from agreement, and the cheapest way
    to enforce that is to give the object nowhere to put it.
    """

    topic_id: str
    verdict: str
    verdict_vi: str
    explanation_vi: str
    tuvi_rule_ids: tuple[str, ...]
    bazi_rule_ids: tuple[str, ...]
    shared_dimensions: tuple[str, ...]
    tuvi_only_dimensions: tuple[str, ...]
    bazi_only_dimensions: tuple[str, ...]
    bazi_lines_vi: tuple[str, ...] = ()
    authority: str = AUTHORITY
    policy_ref: str = CROSSCHECK_POLICY_REF

    def __post_init__(self) -> None:
        if self.verdict not in VERDICTS:
            raise ValueError(f"verdict {self.verdict!r} không hợp lệ")
        if self.verdict != VERDICT_NO_CLEAR_SIGNAL and not (self.tuvi_rule_ids and self.bazi_rule_ids):
            raise ValueError("§30: một đối chiếu phải trích dẫn cả hai luận giải đầu vào")

    def to_dict(self) -> dict:
        return {
            "topicId": self.topic_id,
            "verdict": self.verdict,
            "verdictVi": self.verdict_vi,
            "explanationVi": self.explanation_vi,
            "tuviRuleIds": list(self.tuvi_rule_ids),
            "baziRuleIds": list(self.bazi_rule_ids),
            "sharedDimensions": list(self.shared_dimensions),
            "tuviOnlyDimensions": list(self.tuvi_only_dimensions),
            "baziOnlyDimensions": list(self.bazi_only_dimensions),
            "baziLinesVi": list(self.bazi_lines_vi),
            "authority": self.authority,
            "policyRef": self.policy_ref,
        }


def _contrasts(a: set[str], b: set[str]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for left, right in CONTRASTING_DIMENSIONS:
        if (left in a and right in b) or (right in a and left in b):
            out.append((left, right))
    return out


#: How many dimensions the two systems must independently share before the verdict is
#: ``REINFORCES``. **This number is the difference between a comparison and a rubber stamp.** When
#: the Bát Tự side was five group readings declaring one or two dimensions each, one shared
#: dimension was a real coincidence worth reporting. The full policy declares up to twelve for a
#: topic against Tử Vi's several, so an overlap of one — or two — is close to arithmetically
#: guaranteed and says nothing about the chart. §30's "do not force agreement" is the rule this
#: constant implements, and :data:`CONTRASTING_DIMENSIONS` is kept short for exactly the same
#: reason: a verdict that fires everywhere carries no information.
REINFORCE_THRESHOLD = 4


def crosscheck(chart: dict, topic_id: str) -> CrossCheck:
    """Compare the two systems on one topic. ``NO_CLEAR_SIGNAL`` whenever either side is silent."""
    tuvi_firings = [f for f in pi.firings_for_topic(chart, topic_id) if not sr.is_attached(f)]
    bazi_dims_t, bazi_rule_ids, bazi_lines = bazi_dimensions_for_topic(chart, topic_id)

    tuvi_dims = {d for f in tuvi_firings for d in f.rule.dimensions}
    bazi_dims = set(bazi_dims_t)

    if not tuvi_firings or not bazi_rule_ids:
        why = ("Bên Tử Vi chưa có luận giải được duyệt cho phần này."
               if not tuvi_firings else
               "Bên Bát Tự chưa có tín hiệu đủ rõ cho phần này, nên không đối chiếu.")
        return CrossCheck(
            topic_id=topic_id, verdict=VERDICT_NO_CLEAR_SIGNAL,
            verdict_vi=VERDICT_VI[VERDICT_NO_CLEAR_SIGNAL], explanation_vi=why,
            tuvi_rule_ids=tuple(dict.fromkeys(f.rule_id for f in tuvi_firings)),
            bazi_rule_ids=bazi_rule_ids,
            shared_dimensions=(), tuvi_only_dimensions=(), bazi_only_dimensions=(),
            bazi_lines_vi=bazi_lines)

    shared = sorted(tuvi_dims & bazi_dims)
    tuvi_only = sorted(tuvi_dims - bazi_dims)
    bazi_only = sorted(bazi_dims - tuvi_dims)
    contrasts = _contrasts(tuvi_dims, bazi_dims)

    if len(shared) >= REINFORCE_THRESHOLD:
        verdict = VERDICT_REINFORCES
        names = " và ".join(_theme(d) for d in shared[:2])
        explanation = (f"Hai hệ độc lập cùng chỉ về {names}, nên phần này có thể xem là "
                       f"tín hiệu rõ hơn mức trung bình.")
    elif contrasts:
        verdict = VERDICT_DIFFERS
        left, right = contrasts[0]
        explanation = (f"Tử Vi nhấn vào {_theme(left)} trong khi Bát Tự nhấn vào {_theme(right)}. "
                       f"Hai chiều này kéo ngược nhau, nên phần này đáng được đọc kỹ hơn là "
                       f"kết luận nhanh.")
    else:
        verdict = VERDICT_COMPLEMENTS
        # §32 — when an actual comparison is available, say what each side actually said rather than
        # the generic "two different sides" sentence. The generic form is kept for the one case where
        # neither side declared anything nameable, which is the only case where naming neither is
        # the honest answer.
        if shared:
            explanation = (f"Hai hệ gặp nhau ở {_theme(shared[0])}, còn lại mỗi hệ nói về một mặt "
                           f"khác: cộng lại rộng hơn từng hệ riêng lẻ.")
        elif tuvi_only and bazi_only:
            explanation = (f"Tử Vi nói về {_theme(tuvi_only[0])}, còn Bát Tự nói về "
                           f"{_theme(bazi_only[0])}. Hai chiều này không mâu thuẫn: cộng lại cho "
                           f"một bức tranh rộng hơn từng hệ riêng lẻ.")
        else:
            explanation = ("Hai hệ nói về hai mặt khác nhau của cùng một phần, không mâu thuẫn: "
                           "cộng lại cho một bức tranh rộng hơn từng hệ riêng lẻ.")

    # A DIFFERS verdict is a statement about two readings, never a resolution of them: nothing here
    # picks a winner, and §30 forbids deriving a third proposition from either agreement or conflict.
    return CrossCheck(
        topic_id=topic_id, verdict=verdict, verdict_vi=VERDICT_VI[verdict],
        explanation_vi=explanation,
        tuvi_rule_ids=tuple(dict.fromkeys(f.rule_id for f in tuvi_firings)),
        bazi_rule_ids=bazi_rule_ids,
        shared_dimensions=tuple(shared), tuvi_only_dimensions=tuple(tuvi_only),
        bazi_only_dimensions=tuple(bazi_only),
        bazi_lines_vi=bazi_lines)


def _theme(dimension: str) -> str:
    from . import product_synthesis as ps
    return ps.DIMENSION_THEME.get(dimension, dimension.lower())


def crosscheck_all(chart: dict) -> dict[str, CrossCheck]:
    return {topic: crosscheck(chart, topic) for topic in pi.TOPIC_IDS}


def summary() -> dict:
    return {
        "policyRef": CROSSCHECK_POLICY_REF,
        "verdicts": list(VERDICTS),
        "baziRuleCount": len(TEN_GOD_GROUP_RULES),
        "groupThreshold": GROUP_THRESHOLD,
        "contrastingDimensions": [list(p) for p in CONTRASTING_DIMENSIONS],
        "baziRules": [r.to_dict() for r in TEN_GOD_GROUP_RULES.values()],
    }
