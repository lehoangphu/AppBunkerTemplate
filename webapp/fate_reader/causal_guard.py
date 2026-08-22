"""Fate Reader — the line between *composing* two meanings and *claiming one acts on the other*.

Why this module exists
======================

Two factors landing on one domain can be written about in two very different registers, and the
engine had no way to tell them apart:

**Compositional.** Both factors have an approved meaning, both bear on the same domain, and the
sentence says only that those meanings coexist and interact logically — they point the same way,
they run in parallel, they pull against each other, or one sets a condition on how the other shows.
Nothing here is a claim about *doctrine*; it is arithmetic over meanings the chart already declared,
so it needs **no per-pair rule**. Asking for one would mean writing a table entry for every pair of
factors that can ever share a palace, which is combinatorially absurd and is why the engine composes
freely today.

**Causal modification.** The sentence says A *giải* / *cứu* / *chế* / *phá* / *làm mạnh* /
*làm yếu* / *triệt tiêu* / *thay đổi bản chất của* B. That is not arithmetic over two meanings — it
is a **third proposition**, about the mechanics of the system itself, and it is not entailed by
either factor's approved meaning. "Dưỡng nuôi nền" and "Địa Không tạo áp lực lên tính liên tục" are
both approved; "Dưỡng kìm Địa Không" follows from neither. It is doctrine, and doctrine needs a named
rule with a source behind it — the same standard :func:`fate_reader.synthesis.synthesis_licence`
already applies one layer up.

The failure this prevents is specific and quiet: a reading that is *entirely* built from approved
meanings can still ship an unapproved claim, because the claim lives in the **verb** joining them
rather than in either half. Every existing guard reads the halves.

What was already here, and what was not
=======================================

:mod:`fate_reader.synthesis` has had this idea since the ruleset shipped —
``_SYNTHESIS_VERB_RE`` is a closed lexicon of exactly these verbs, ``licensed_hoa_pairs`` is the
licence, and :func:`fate_reader.synthesis.validate_static_copy` enforces it. It is not a new idea and
this module does not reimplement it.

What it did not have is **subjects**. Its mention pattern is ``_HOA_MENTION_RE`` — the four Tứ Hóa
and nothing else — so the guard sees ``Hóa Khoa giải Hóa Kỵ`` and refuses it, and sees
``Triệt giải Hóa Kỵ``, counts one subject, and lets it through. Measured before this module existed:

===================================  =========
Sentence                             Verdict
===================================  =========
``Hóa Khoa giải Hóa Kỵ.``            refused
``Triệt giải Hóa Kỵ.``               **allowed**
``Tuần khắc chế Hóa Kỵ.``            **allowed**
``Dưỡng giải Địa Không.``            **allowed**
``Địa Không triệt tiêu Dưỡng.``      **allowed**
===================================  =========

So the guard covered one pair of factor *kinds* out of every pair the chart can produce. This module
keeps the contract identical and widens the subject vocabulary to **every factor the engine already
knows how to place** — :data:`fate_reader.star_traits.CATALOG`, which is 110 entries and includes the
lục sát, Tuần/Triệt, Lộc Tồn and all twelve vòng Trường Sinh stages — plus the four hóa. That is
deliberately not a new list: a guard whose subject vocabulary is its own invention would drift away
from what the engine actually puts on a chart, and the drift would show up as silence.

The ordering it also states
===========================

The second half of the contract is that synthesis runs

    DOMAIN CORE → supporting / pressure factors → modifiers → relationship → conclusion

and that a relationship between two **modifiers** may never stand in for the core. The engine
already enforces this and this module does not duplicate it — :data:`SYNTHESIS_ORDER` records the
order so a check can assert it, and :func:`modifier_only_relation` is the one predicate that was
missing, because "two modifiers produced the only relationship in this section" is the shape the
displacement takes.

What this module does not do
============================

It does not rewrite, and it does not decide doctrine. It reports claims, and
:func:`licensed_pairs` reports which pairs a **fired named rule** has licensed. A pair with no rule
is refused; adding the rule is an edit to the ruleset, made by a human, with a source — which is the
whole point of refusing it here rather than quietly allowing it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import star_traits as st

AUTHORITY = "FR_CAUSAL_GUARD_v1"


# --- the two classes a sentence about two factors can belong to --------------------------------------

#: Meanings coexisting and interacting. Needs no per-pair rule.
CLASS_COMPOSITIONAL = "COMPOSITIONAL"
#: One factor asserted to act on another. Needs an explicit doctrinal interaction rule.
CLASS_CAUSAL_MODIFICATION = "CAUSAL_MODIFICATION"

#: The relation kinds a reading may compose freely. ``REINFORCES``, ``COMPLEMENTS`` /
#: ``PARALLEL_EFFECT``, ``TENSION`` and ``CONDITIONS_EXPRESSION`` all describe two meanings standing
#: beside each other; none of them asserts that either factor changed the other.
COMPOSITIONAL_RELATIONS: tuple[str, ...] = (
    "REINFORCES", "COMPLEMENTS", "PARALLEL_EFFECT", "TENSION", "CONDITIONS_EXPRESSION",
)

#: How :mod:`fate_reader.deep_interpretation`'s own vocabulary maps onto the two classes.
#:
#: All of them are compositional by construction, and the reason is in their derivations rather
#: than in their names: each is emitted only when the chart declared **both** sides, and each renders
#: through a fixed template that states co-existence. ``LIMITS`` is the one worth arguing about — the
#: name sounds causal — but its template is symmetric and is about the *net* level of expression
#: ("mức biểu hiện thật thường nằm ở khoảng giữa"), not about either factor acting on the other, and
#: it fires only on a pair already declared opposed in ``product_synthesis.OPPOSED_DIMENSIONS``.
#: ``CHANGES_EXPRESSION`` is the near miss: "đổi *cách* biểu hiện" is conditioning of expression,
#: which the contract permits, and would become causal the moment it said "đổi *bản chất*".
#: ``PARALLEL_EFFECT`` is the weakest claim in the set and was added last: two cores are both here
#: and neither is said to touch the other.
DEEP_RELATION_CLASS: dict[str, str] = {
    "REINFORCES": CLASS_COMPOSITIONAL,
    "LIMITS": CLASS_COMPOSITIONAL,
    "PARALLEL_EFFECT": CLASS_COMPOSITIONAL,
    "CHANGES_EXPRESSION": CLASS_COMPOSITIONAL,
    "CONDITIONS": CLASS_COMPOSITIONAL,
    "TENSION": CLASS_COMPOSITIONAL,
    "REDIRECTS": CLASS_COMPOSITIONAL,
}

#: §the ordering half of the contract, recorded so a check can assert it rather than re-derive it.
SYNTHESIS_ORDER: tuple[str, ...] = (
    "DOMAIN_CORE", "SUPPORTING_OR_PRESSURE", "MODIFIERS", "RELATIONSHIP", "CONCLUSION",
)


# --- the closed lexicon of causal verbs, by the claim family each one makes ---------------------------
#
# Grouped by family rather than kept flat because the family is what a reviewer needs in order to
# decide whether a rule licenses it: "Triệt làm nhẹ Hóa Kỵ" and "Triệt xóa Hóa Kỵ" are both refused
# today, but they are not the same request, and a rule that licensed attenuation would not thereby
# license nullification.
#
# Every entry is a **verb phrase**, matched with non-word boundaries on a lowercased copy of the
# sentence with its diacritics intact — see :func:`_norm` for why the tones are not folded away.

FAMILY_RESOLVES = "RESOLVES"
FAMILY_RESCUES = "RESCUES"
FAMILY_CONTROLS = "CONTROLS"
FAMILY_BREAKS = "BREAKS"
FAMILY_STRENGTHENS = "STRENGTHENS"
FAMILY_WEAKENS = "WEAKENS"
FAMILY_NULLIFIES = "NULLIFIES"
FAMILY_CHANGES_NATURE = "CHANGES_NATURE"

CAUSAL_VERBS: dict[str, tuple[str, ...]] = {
    FAMILY_RESOLVES: ("hóa giải", "giải được", "giải trừ", "giải hạn", "giải"),
    FAMILY_RESCUES: ("cứu giải", "cứu được", "cứu", "đỡ được", "gánh thay", "gánh cho"),
    FAMILY_CONTROLS: ("khắc chế", "chế ngự", "chế được", "kìm hãm", "kìm giữ", "kìm",
                      "ghìm được", "át được", "lấn át", "thắng được", "khống chế",
                      "hạn chế", "cản được", "chặn được"),
    FAMILY_BREAKS: ("phá vỡ", "phá được", "làm hỏng", "phá hỏng", "đánh gãy"),
    FAMILY_STRENGTHENS: ("làm mạnh", "làm mạnh thêm", "tăng cường", "khuếch đại", "củng cố",
                         "trợ lực cho", "tiếp sức cho"),
    FAMILY_WEAKENS: ("làm yếu", "làm suy yếu", "làm nhẹ", "giảm nhẹ", "nhẹ đi", "bào mòn",
                     "làm giảm", "suy giảm vì"),
    FAMILY_NULLIFIES: ("triệt tiêu", "vô hiệu hóa", "vô hiệu", "xóa bỏ", "xóa", "khử",
                       "hóa giải hoàn toàn", "loại bỏ"),
    FAMILY_CHANGES_NATURE: ("thay đổi bản chất", "đổi bản chất", "biến chất", "hóa thành",
                            "biến thành"),
    # Kept last: these are the "net out to zero" verbs the ruleset already refused for hóa pairs.
    "NEUTRALISES": ("trung hòa", "bù đắp cho", "bù lại cho", "cân bằng lại"),
}

FAMILIES: tuple[str, ...] = tuple(CAUSAL_VERBS)

#: A negation attaches to the claim in **its own clause**. "Khoa không giải được Kỵ" is the policy
#: being stated, not broken — the same reasoning, and the same clause scoping, as
#: :data:`fate_reader.synthesis._STATIC_NEGATION_RE`.
#:
#: It is always run against a copy of the sentence with the **factor names blanked out**, and that is
#: not tidiness. ``Địa Không`` contains the word *không*, so an unmasked negation test reads the
#: star's own name as a negation and concludes that every sentence naming it states the policy
#: rather than breaking it — which switched the entire guard off for the one factor the canary was
#: written around, silently and in exactly the direction that produces no error.
_NEGATION_RE = re.compile(
    r"(?<!\w)(không|chưa|chẳng|no|not|never|without|refus\w*|forbid\w*)(?!\w)", re.I)
_CLAUSE_SPLIT_RE = re.compile(r"[,;:—–]| nhưng | song | tuy nhiên |\bbut\b|\bwhile\b", re.I)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+|\n+")


def _norm(text: str) -> str:
    """Lowercased, **diacritics kept**, and exactly as long as the input.

    Length preservation lets every match offset stay a valid index into the original string.

    Keeping the diacritics is the load-bearing decision, and it was made against a measurement.
    A tone-folded matcher is the obvious way to catch both ``hóa giải`` and ``hoa giai`` — the
    ruleset's own ``_SYNTHESIS_VERB_RE`` is written that way — but in Vietnamese the tone *is* the
    word: ``giải`` (to resolve) folds onto ``giai``, and **``giai đoạn`` means "phase"**. Measured on
    six charts and 32,433 reader-facing strings, the folded matcher reported **62 causal claims and
    every one of them was a false positive**, almost all of them the phrase *sắc thái của giai
    đoạn* — a stock line about life-phase tone that the engine prints constantly.

    A guard that cries wolf sixty-two times on correct output is not a strict guard, it is a guard
    somebody switches off. Diacritics stay, and the cost is that an unaccented sentence is not
    scanned — which costs nothing here, because every string this codebase writes and every rule it
    quotes is written with tones.
    """
    return (text or "").lower()


#: Compounds that merely *begin* with a causal verb and are not one. ``giải quyết`` (to sort out) and
#: ``giải thích`` (to explain) are ordinary prose about a person, not a claim that one factor acted on
#: another, and the reading uses both. They are scanned as tokens in their own right so that
#: longest-match-wins retires the bare verb inside them, which is the same mechanism that keeps the
#: star ``Phá Quân`` from being read as the verb *phá*.
NON_CAUSAL_PHRASES: tuple[str, ...] = (
    "giải quyết", "giải thích", "giải pháp", "giải trí", "giải trình", "giải thưởng",
    "giải tỏa", "giải toả", "giai đoạn", "cơ chế", "chế độ", "hạn chế của",
)


def _factor_names() -> tuple[str, ...]:
    """Every factor the guard can recognise as a subject, longest first.

    Sourced from the catalogue the engine already places stars from, plus the four hóa written the
    way a reading writes them. Longest-first ordering is load-bearing for the scanner below.
    """
    names = set(st.CATALOG)
    names.update(("Hóa Lộc", "Hóa Quyền", "Hóa Khoa", "Hóa Kỵ"))
    return tuple(sorted(names, key=lambda n: (-len(n), n)))


FACTOR_NAMES: tuple[str, ...] = _factor_names()

_FACTOR_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(_norm(n)) for n in FACTOR_NAMES) + r")(?!\w)")
_VERB_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(
        re.escape(_norm(v))
        for v in sorted({v for verbs in CAUSAL_VERBS.values() for v in verbs},
                        key=lambda v: (-len(v), v))) + r")(?!\w)")
_SKIP_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(
        re.escape(_norm(p))
        for p in sorted(NON_CAUSAL_PHRASES, key=lambda p: (-len(p), p))) + r")(?!\w)")

_NORMED_FACTOR = {_norm(n): n for n in FACTOR_NAMES}
_NORMED_VERB_FAMILY = {_norm(v): family for family, verbs in CAUSAL_VERBS.items() for v in verbs}


@dataclass(frozen=True)
class CausalClaim:
    """One sentence asserting that ``subject_a`` acts on ``subject_b``."""

    subject_a: str
    subject_b: str
    verb: str
    family: str
    sentence: str
    licensed: bool = False
    authority: str = AUTHORITY

    @property
    def pair(self) -> frozenset:
        return frozenset((self.subject_a, self.subject_b))

    def to_dict(self) -> dict:
        return {"subjectA": self.subject_a, "subjectB": self.subject_b, "verb": self.verb,
                "family": self.family, "sentence": self.sentence, "licensed": self.licensed,
                "authority": self.authority}


def _tokens(normed: str) -> list[tuple[int, int, str, str]]:
    """``[(start, end, kind, value)]`` — factors, verbs and skip phrases, longest match wins.

    One combined left-to-right scan rather than several independent ones, because the vocabularies
    genuinely overlap and every order of separate passes gets a real sentence wrong:

    * scanning verbs first turns the star **Phá Quân** into the verb *phá*;
    * scanning factors first turns the verb *triệt tiêu* into the star **Triệt** plus a stray "tiêu";
    * scanning either before :data:`NON_CAUSAL_PHRASES` turns *tự giải quyết* into the verb *giải*.

    Taking the longest match at each position resolves all three: ``phá quân`` (8) beats ``phá`` (3),
    ``triệt tiêu`` (10) beats ``triệt`` (5), and ``giải quyết`` (10) beats ``giải`` (4). A tie goes to
    the factor, because a star name is the more specific reading of the same characters.
    """
    out: list[tuple[int, int, str, str]] = []
    position = 0
    while position < len(normed):
        candidates = []
        skip = _SKIP_RE.match(normed, position)
        if skip is not None:
            candidates.append((len(skip.group(0)), 2, skip, "skip"))
        factor = _FACTOR_RE.match(normed, position)
        if factor is not None:
            candidates.append((len(factor.group(0)), 1, factor, "factor"))
        verb = _VERB_RE.match(normed, position)
        if verb is not None:
            candidates.append((len(verb.group(0)), 0, verb, "verb"))
        if not candidates:
            position += 1
            continue
        _length, _rank, match, kind = max(candidates, key=lambda c: (c[0], c[1]))
        if kind == "factor":
            value = _NORMED_FACTOR[match.group(0)]
        elif kind == "verb":
            value = _NORMED_VERB_FAMILY[match.group(0)]
        else:
            value = match.group(0)
        out.append((match.start(), match.end(), kind, value))
        position = match.end()
    return out


def _mask_factors(normed: str, factors) -> str:
    """``normed`` with every factor span replaced by spaces, for the negation test."""
    chars = list(normed)
    for start, end, _kind, _value in factors:
        for index in range(start, end):
            chars[index] = " "
    return "".join(chars)


def _clause_around(sentence: str, position: int) -> str:
    start, end = 0, len(sentence)
    for match in _CLAUSE_SPLIT_RE.finditer(sentence):
        if match.end() <= position:
            start = match.end()
        elif match.start() > position:
            end = match.start()
            break
    return sentence[start:end]


def claims(text: str, *, strict: bool = False) -> list[CausalClaim]:
    """Every causal-modification claim ``text`` makes, licensed or not.

    ``strict=False`` is the **directional** reading and the default: a claim needs a factor before
    the verb and a *different* factor after it, which is what "A giải B" is and what an ordinary
    sentence naming two factors around a neutral verb is not.

    ``strict=True`` is for copy **this codebase writes itself** — UI labels, card lines, exported
    strings — and takes two factors anywhere in the sentence plus an un-negated verb. The asymmetry
    is deliberate and is the one :func:`fate_reader.synthesis.validate_static_copy` already argues
    for: the passive order ("Hóa Kỵ ở đó **được làm nhẹ đi** nhờ Triệt") is the natural Vietnamese
    phrasing of exactly the claim being refused, and we have no excuse for writing it.
    """
    out: list[CausalClaim] = []
    for sentence in (s for s in _SENTENCE_SPLIT_RE.split(text or "") if s.strip()):
        normed = _norm(sentence)
        tokens = _tokens(normed)
        verbs = [t for t in tokens if t[2] == "verb"]
        factors = [t for t in tokens if t[2] == "factor"]
        if not verbs or len(factors) < 2:
            continue
        masked = _mask_factors(normed, factors)
        for start, end, _kind, family in verbs:
            if _NEGATION_RE.search(_clause_around(masked, start)):
                continue
            before = [f for f in factors if f[1] <= start]
            after = [f for f in factors if f[0] >= end]
            if strict:
                names = [f[3] for f in factors]
                if len({*names}) < 2:
                    continue
                subject_a, subject_b = names[0], next(n for n in names if n != names[0])
            else:
                if not before or not after:
                    continue
                subject_a = before[-1][3]
                subject_b = next((f[3] for f in after if f[3] != subject_a), "")
                if not subject_b:
                    continue
            out.append(CausalClaim(subject_a=subject_a, subject_b=subject_b,
                                   verb=sentence[start:end], family=family,
                                   sentence=sentence.strip()))
    return out


def licensed_pairs(chart: dict | None) -> set[frozenset]:
    """Which factor pairs a **fired named rule** has licensed to be spoken of causally.

    The licence test is the one the ruleset already uses for hóa pairs, applied to every factor a
    record names: the record must come from a named rule (not ``NO_SYNTHESIS_RULE``), must carry one
    of :data:`fate_reader.synthesis.SYNTHESIS_LICENCE_TAGS` — an *effect* tag, i.e. the rule says
    something happened to something — and must not itself forbid the cancellation claim, because a
    rule that forbids it in one breath cannot license it in another.

    ``None`` means "no chart", which yields no licences. That is the honest default for a string
    written before any chart exists, and it is why static copy is held to the whole contract.
    """
    from . import synthesis as sy  # noqa: PLC0415 — lazy: synthesis is a heavy import.

    pairs: set[frozenset] = set()
    if not chart:
        return pairs
    for record in sy.chart_records(chart):
        if record.get("ruleId") in (sy.NO_SYNTHESIS_RULE, "", None):
            continue
        tags = {str(tag).lower() for tag in record.get("resultTags") or ()}
        forbidden = {str(claim).lower() for claim in record.get("forbiddenClaims") or ()}
        if not (tags & sy.SYNTHESIS_LICENCE_TAGS) or (forbidden & sy._CANCELLATION_FORBIDDEN):
            continue
        names = {str(name) for name in record.get("stars") or () if name}
        names.update(sy.HOA_NAMES.get(code, "") for code in
                     (record.get("transformations") or {}).values() if code)
        names.update({"TUAN": "Tuần", "TRIET": "Triệt"}.get(str(code), "")
                     for code in record.get("voidModifiers") or ())
        names = {n for n in names if n}
        for first in names:
            for second in names:
                if first != second:
                    pairs.add(frozenset((first, second)))
    return pairs


def violations(text: str, chart: dict | None = None, *, strict: bool = False) -> list[CausalClaim]:
    """Every causal claim in ``text`` that no named rule licensed.

    This is the function callers want. A licensed claim is returned by :func:`claims` and filtered
    out here, so "we said it and a rule allows it" and "we said it and nothing allows it" never
    collapse into one number.
    """
    allowed = licensed_pairs(chart)
    return [claim for claim in claims(text, strict=strict) if claim.pair not in allowed]


def modifier_only_relation(relation, role_of) -> bool:
    """True when a relationship is held up by two **modifiers** and no core.

    The ordering half of the contract, as one predicate. ``role_of`` maps a subject name to a role
    from :mod:`fate_reader.synthesis_roles`; a relation both of whose subjects are modifier roles is
    an interaction standing where the domain core should be, which is the displacement
    :data:`SYNTHESIS_ORDER` forbids.

    Written as a predicate over a *rendered* relation rather than as another gate inside the
    derivation, because the derivation already prevents it structurally —
    :func:`fate_reader.deep_interpretation._relations` draws every two-sided relation from
    ``_substantive`` firings, which exclude modifiers. This exists so a check can assert that
    property still holds rather than trusting that it does.
    """
    from . import synthesis_roles as sr  # noqa: PLC0415 — lazy, to keep this module cycle-free.

    subjects = (getattr(relation, "subject_a", ""), getattr(relation, "subject_b", ""))
    roles = tuple(role_of(subject) for subject in subjects if subject)
    return len(roles) == 2 and all(role in sr.MODIFIER_ROLES for role in roles)


def summary() -> dict:
    return {
        "authority": AUTHORITY,
        "classes": [CLASS_COMPOSITIONAL, CLASS_CAUSAL_MODIFICATION],
        "compositionalRelations": list(COMPOSITIONAL_RELATIONS),
        "deepRelationClass": dict(DEEP_RELATION_CLASS),
        "synthesisOrder": list(SYNTHESIS_ORDER),
        "families": list(FAMILIES),
        "verbCount": sum(len(v) for v in CAUSAL_VERBS.values()),
        "nonCausalPhraseCount": len(NON_CAUSAL_PHRASES),
        "factorCount": len(FACTOR_NAMES),
    }
