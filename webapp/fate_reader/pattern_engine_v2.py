"""Source Locking S2.6 — the V2 evaluator: four record types where V1 had one.

V1 produced ``PatternMatch`` for everything, which is precisely how a star family, a palace state and
a piece of geometry all ended up being asserted as *cách cục*. V2 keeps the detection and splits the
**output**:

============================  ==============================================================
:class:`PatternMatchV2`        …is ``patterns.PatternMatch``, reused unchanged, and only for
                               ``NAMED_PATTERN`` and ``FLANK_PATTERN``. Phase 3B.1 therefore
                               keeps working with no change to its contract.
:class:`StarFamilyMatch`       Tử Phủ Vũ Tướng, Sát Phá Tham. Members and their structural
                               relation — never a completeness verdict, because there is no
                               structure to complete.
:class:`DescriptiveConfiguration`  The two conjunctions and the six any-palace flank
                               geometries. Deterministic, reportable, unnamed.
:class:`PalaceStateRecord`     Vô chính diệu, per cung.
============================  ==============================================================

**Nothing here computes geometry a second time.** The flank records read Phase 2's canonical flank
facts, the vô chính diệu records read Phase 2's borrow facet, and the star frames read the same
resident-star index :class:`fate_reader.patterns.PatternEngine` builds — this class *is* that engine's
reader, subclassed, so there is exactly one place that turns a fact id into a star code. A second
resolver is how two parts of one app come to disagree about the same board.

The one thing V2 adds to detection is an **anchor**. V1 scanned the trine-and-opposition shape on
every axis of the board and asked no question about *where*; the classical named forms all name a
target palace (機月同梁 wants Mệnh at Dần/Thân, all six giáp cách are 夾**命**, 命無正曜 is about
Mệnh). So :func:`_menh_branch` is read once per scan, and a named concept that cannot find Mệnh does
not fall back to the old behaviour — it returns ABSENT and says why.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import (
    canon, palace_context as pc, palace_state as ps, patterns as pt,
    pattern_registry_v2 as v2, relations, sources, synthesis,
)

LAYER_NATAL = pc.LAYER_NATAL

#: S2.7 §9 — the id a new V2 descriptive claim may never cite as authoritative provenance. It is the
#: monolith S1 dismantled into scoped placement records; a configuration that still names it is
#: claiming a book that says nothing about the geometry in question.
LEGACY_UMBRELLA_SOURCE_ID = sources.LEGACY_STAR_PLACEMENT

#: Provenance is fully composed and every scoped source behind it is edition-locked.
PROVENANCE_LOCKED = "LOCKED"
#: Provenance is fully composed, but at least one scoped placement record is not page-locked yet.
#: This is today's normal state, and §9 is emphatic about *why* it is pending: the exact record is
#: named and unlocked, not missing.
PROVENANCE_SOURCE_PENDING = "SOURCE_PENDING"
#: An input fact could not be resolved to a scoped record and fell back to the umbrella. Never
#: silent — the configuration says so and the S2.7 gate fails on it.
PROVENANCE_UMBRELLA_FALLBACK = "LEGACY_UMBRELLA_FALLBACK"
PROVENANCE_STATUSES = (PROVENANCE_LOCKED, PROVENANCE_SOURCE_PENDING, PROVENANCE_UMBRELLA_FALLBACK)



class PatternEngineV2Error(pt.PatternError):
    """A V2 scan that cannot be trusted. Never downgraded to an empty result."""


# --- The non-pattern records --------------------------------------------------------------------------


@dataclass(frozen=True)
class StarFamilyMatch:
    """A group of stars with a real structural relation whose presence names nothing.

    Deliberately has **no** ``completeness`` field. A family is not a structure that can be partially
    formed — the question "is the Sát–Phá–Tham family complete?" has no doctrinal content, because
    the three always meet in tam hợp by the construction of the star system. What a reading may say
    is where the members sit, and that is all this record carries.
    """

    star_family_match_id: str
    family_id: str
    display_name_vi: str
    member_star_fact_ids: tuple[str, ...]
    member_star_codes: tuple[str, ...]
    structural_relation: str
    relevant_palace_refs: tuple[pc.PalaceRef, ...]
    layer_signature: str
    snapshot_id: str
    source_ids: tuple[str, ...] = ()
    detection_rule_id: str = ""

    @property
    def ontology_type(self) -> str:
        return v2.STAR_FAMILY

    def to_dict(self) -> dict:
        return {
            "starFamilyMatchId": self.star_family_match_id,
            "familyId": self.family_id,
            "ontologyType": self.ontology_type,
            "displayNameVi": self.display_name_vi,
            "memberStarFactIds": list(self.member_star_fact_ids),
            "memberStarCodes": list(self.member_star_codes),
            "structuralRelation": self.structural_relation,
            "relevantPalaceRefs": [ref.to_dict() for ref in self.relevant_palace_refs],
            "layerSignature": self.layer_signature,
            "snapshotId": self.snapshot_id,
            "sourceIds": list(self.source_ids),
            "detectionRuleId": self.detection_rule_id,
        }


@dataclass(frozen=True)
class ConfigurationProvenance:
    """S2.7 §8 — where a descriptive configuration's authority actually comes from.

    A descriptive configuration says a piece of deterministic geometry and nothing more: *"Kình
    Dương and Đà La stand either side of cung X."* That proposition needs no doctrinal pattern
    source, because no book has to call it anything for it to be true. What it needs is the thing it
    is actually derived from — **its input facts and its geometry rule** — and until S2.7 it cited
    neither: every configuration carried ``FR_AN_SAO_CLASSICAL_v1.0``, one umbrella id standing in
    for twenty-five different placement rules, attached to a claim about none of them.

    So ``source_ids`` is **derived, never supplied**. It is the union of the scoped placement record
    behind each input fact, in input order. A narrative layer cannot add to it, and a caller cannot
    pass one in: the only way a source id appears here is by being the source of a fact that is
    already listed in ``input_fact_ids``.

    ``provenance_status`` stays ``SOURCE_PENDING`` while any of those scoped records is not
    page-locked — which is all of them today. §9 is precise about the distinction that makes this
    worth doing: it is pending because a *named, exact* record is not yet locked, not because a
    placeholder was standing where a source should be.
    """

    configuration_id: str
    input_fact_ids: tuple[str, ...]
    derivation_rule_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    provenance_status: str
    unlocked_source_ids: tuple[str, ...] = ()
    note: str = ""

    def __post_init__(self) -> None:
        if self.provenance_status not in PROVENANCE_STATUSES:
            raise PatternEngineV2Error(
                f"{self.configuration_id}: provenance_status không hợp lệ "
                f"{self.provenance_status!r}"
            )
        if not self.input_fact_ids:
            raise PatternEngineV2Error(
                f"{self.configuration_id}: provenance không có dữ kiện đầu vào — một cấu hình mô tả "
                f"phải được suy từ dữ kiện, không được khai nguồn suông"
            )
        if not self.derivation_rule_ids:
            raise PatternEngineV2Error(
                f"{self.configuration_id}: provenance phải nêu quy tắc hình học đã dùng"
            )
        if (LEGACY_UMBRELLA_SOURCE_ID in self.source_ids
                and self.provenance_status != PROVENANCE_UMBRELLA_FALLBACK):
            raise PatternEngineV2Error(
                f"{self.configuration_id}: mang nguồn ô dù {LEGACY_UMBRELLA_SOURCE_ID} mà không "
                f"khai LEGACY_UMBRELLA_FALLBACK — S2.7 §9 cấm nguồn ô dù làm provenance có thẩm quyền"
            )

    def to_dict(self) -> dict:
        return {
            "configurationId": self.configuration_id,
            "inputFactIds": list(self.input_fact_ids),
            "derivationRuleIds": list(self.derivation_rule_ids),
            "sourceIds": list(self.source_ids),
            "provenanceStatus": self.provenance_status,
            "unlockedSourceIds": list(self.unlocked_source_ids),
            "note": self.note,
        }


def _scoped_sources_for(index: dict, fact_ids) -> tuple[tuple[str, ...], bool]:
    """The scoped placement record behind each input fact, and whether any fell back to the umbrella.

    Reads the canonical fact, not the concept: a configuration's authority is a property of the facts
    it was built from, so asking the registry "what source does this concept declare?" would be the
    same category error one level along.
    """
    out: list[str] = []
    fell_back = False

    def add(value: str) -> None:
        nonlocal fell_back
        if not value:
            return
        if value == LEGACY_UMBRELLA_SOURCE_ID:
            fell_back = True
        if value not in out:
            out.append(value)

    for fact_id in fact_ids:
        fact = index.get(fact_id) or {}
        detail = fact.get("detail") or {}
        family = str(fact.get("family") or "")
        if family == canon.FAMILY_FLANKED_BRANCH:
            # A thế giáp is two star positions and nothing else, so it inherits both and never
            # acquires a third id of its own.
            for side in ("left", "right"):
                part = detail.get(side)
                if isinstance(part, dict):
                    add(sources.source_for_star(str(part.get("star") or "")))
        elif family == canon.FAMILY_STAR_POSITION:
            add(sources.source_for_star(str(detail.get("star") or "")))
        else:
            add(str(fact.get("sourceId") or ""))
    return (tuple(out), fell_back)


def _configuration_provenance(configuration_id: str, index: dict, fact_ids,
                              derivation_rule_ids) -> ConfigurationProvenance:
    scoped, fell_back = _scoped_sources_for(index, fact_ids)
    unlocked = tuple(
        sid for sid in scoped
        if sid in sources.SOURCES and sources.SOURCES[sid].review_status != sources.REVIEW_VERIFIED
    )
    if fell_back:
        status = PROVENANCE_UMBRELLA_FALLBACK
        note = ("Có dữ kiện đầu vào không suy được về bản ghi nguồn có phạm vi, nên rơi về id ô dù. "
                "Đây là lỗi cần sửa ở lớp nguồn, không phải một trạng thái hợp lệ.")
    elif unlocked:
        status = PROVENANCE_SOURCE_PENDING
        note = ("Provenance đã ghép đủ từ dữ kiện + quy tắc hình học; còn pending vì bản ghi nguồn "
                "CHÍNH XÁC (" + ", ".join(unlocked) + ") chưa khóa được trang — không phải vì thiếu "
                "nguồn hay vì đang dùng id ô dù.")
    else:
        status = PROVENANCE_LOCKED
        note = "Mọi bản ghi nguồn có phạm vi đứng sau cấu hình này đều đã khóa ấn bản + trang."
    return ConfigurationProvenance(
        configuration_id=configuration_id,
        input_fact_ids=tuple(fact_ids),
        derivation_rule_ids=tuple(derivation_rule_ids),
        source_ids=scoped,
        provenance_status=status,
        unlocked_source_ids=unlocked,
        note=note,
    )


@dataclass(frozen=True)
class DescriptiveConfiguration:
    """A deterministic, reportable configuration that no source calls a cách.

    ``target_palace_ref`` is the flanked cung for a giáp geometry and ``None`` for a conjunction. It
    exists so a reading can say *where*, and it is exactly the field that must never be allowed to
    turn this record into a named pattern: a target here is a location, not a doctrinal anchor.

    S2.7 added ``provenance``. ``source_ids`` is now **read off it** rather than declared beside it,
    so the record cannot carry an authority its own inputs do not support.
    """

    configuration_id: str
    concept_id: str
    configuration_type: str
    display_name_vi: str
    fact_ids: tuple[str, ...]
    geometry: dict
    palace_refs: tuple[pc.PalaceRef, ...]
    target_palace_ref: pc.PalaceRef | None
    layer_signature: str
    snapshot_id: str
    source_ids: tuple[str, ...] = ()
    detection_rule_id: str = ""
    provenance: ConfigurationProvenance | None = None

    def __post_init__(self) -> None:
        if self.provenance is None:
            raise PatternEngineV2Error(
                f"{self.configuration_id}: cấu hình mô tả phải mang ConfigurationProvenance — "
                f"S2.7 §8 không cho phép khai nguồn mà không nêu dữ kiện và quy tắc đã dùng"
            )
        if tuple(self.source_ids) != tuple(self.provenance.source_ids):
            raise PatternEngineV2Error(
                f"{self.configuration_id}: source_ids không trùng với provenance đã suy ra — "
                f"nguồn phải được DERIVE từ dữ kiện đầu vào, không được điền thêm"
            )

    @property
    def ontology_type(self) -> str:
        return v2.DESCRIPTIVE_CONFIGURATION

    def to_dict(self) -> dict:
        return {
            "configurationId": self.configuration_id,
            "conceptId": self.concept_id,
            "ontologyType": self.ontology_type,
            "configurationType": self.configuration_type,
            "displayNameVi": self.display_name_vi,
            "factIds": list(self.fact_ids),
            "geometry": dict(self.geometry),
            "palaceRefs": [ref.to_dict() for ref in self.palace_refs],
            "targetPalaceRef": self.target_palace_ref.to_dict() if self.target_palace_ref else None,
            "layerSignature": self.layer_signature,
            "snapshotId": self.snapshot_id,
            "sourceIds": list(self.source_ids),
            "detectionRuleId": self.detection_rule_id,
            "provenance": self.provenance.to_dict() if self.provenance else None,
        }


@dataclass(frozen=True)
class PalaceStateRecord:
    """A property of one cung. Phase 2 already knows it; this record only types and names it.

    S2.7 gave it ``state_fact_id`` and ``main_star_count``. Before that, the only evidence a vô chính
    diệu record carried was ``fact_ids`` — **the borrowed stars**, which belong to the facing cung. So
    the proof of a statement about this cung came from a different one, and the record could not tell
    "no chính tinh here" apart from "chính tinh over there". It now points at
    :class:`fate_reader.palace_state.PalaceMainStarStateFact`, which is about this cung and nothing
    else. The loan is still recorded — as ``borrowed_star_fact_ids``, a reading procedure, kept
    where it cannot be mistaken for the state's evidence.
    """

    palace_state_id: str
    concept_id: str
    state: str
    display_name_vi: str
    palace_ref: pc.PalaceRef
    fact_ids: tuple[str, ...]
    layer_signature: str
    snapshot_id: str
    source_ids: tuple[str, ...] = ()
    detection_rule_id: str = ""
    state_fact_id: str = ""
    main_star_count: int = 0
    borrowed_star_fact_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.state_fact_id:
            raise PatternEngineV2Error(
                f"{self.palace_state_id}: PALACE_STATE phải tham chiếu thẳng một "
                f"PalaceMainStarStateFact — S2.7 §3 cấm suy trạng thái cung từ sao cung khác"
            )
        if self.state_fact_id not in self.fact_ids:
            raise PatternEngineV2Error(
                f"{self.palace_state_id}: dữ kiện trạng thái không nằm trong fact_ids, nên bằng "
                f"chứng của mệnh đề không truy được"
            )
        for fact_id in self.borrowed_star_fact_ids:
            if fact_id in self.fact_ids:
                raise PatternEngineV2Error(
                    f"{self.palace_state_id}: sao mượn {fact_id} bị đưa vào bằng chứng của trạng "
                    f"thái cung — sao mượn là thủ tục luận giải, không phải điều kiện của trạng thái"
                )

    @property
    def ontology_type(self) -> str:
        return v2.PALACE_STATE

    def to_dict(self) -> dict:
        return {
            "palaceStateId": self.palace_state_id,
            "conceptId": self.concept_id,
            "ontologyType": self.ontology_type,
            "state": self.state,
            "displayNameVi": self.display_name_vi,
            "palaceRef": self.palace_ref.to_dict(),
            "factIds": list(self.fact_ids),
            "stateFactId": self.state_fact_id,
            "mainStarCount": self.main_star_count,
            "borrowedStarFactIds": list(self.borrowed_star_fact_ids),
            "layerSignature": self.layer_signature,
            "snapshotId": self.snapshot_id,
            "sourceIds": list(self.source_ids),
            "detectionRuleId": self.detection_rule_id,
        }



# --- The set --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class NatalOntologySet:
    """Every V2 record for one chart's natal board.

    Exposes ``pattern_matches`` / ``snapshot_id`` / ``layer_signature`` with the same meaning
    :class:`fate_reader.patterns.NatalPatternSet` gives them, so Phase 3B.1's qualification pass
    consumes it untouched — the ingredients of a cách are the same ingredients whichever registry
    named it.
    """

    snapshot_id: str
    layer_signature: str
    pattern_matches: tuple[pt.PatternMatch, ...]
    star_families: tuple[StarFamilyMatch, ...]
    descriptive_configurations: tuple[DescriptiveConfiguration, ...]
    palace_states: tuple[PalaceStateRecord, ...]
    detection_version: str
    manifest: v2.RegistryV2Manifest
    source_ids: tuple[str, ...] = ()
    main_star_states: tuple[ps.PalaceMainStarStateFact, ...] = ()

    def __post_init__(self) -> None:
        seen: set[str] = set()
        for match in self.pattern_matches:
            if match.pattern_id in seen:
                raise PatternEngineV2Error(
                    f"{match.pattern_id}: hai PatternMatch trên cùng một lá số"
                )
            seen.add(match.pattern_id)
            concept = v2.CONCEPTS.get(match.pattern_id)
            if concept is None:
                raise PatternEngineV2Error(f"{match.pattern_id}: không có trong registry V2")
            if concept.ontology_type not in (v2.NAMED_PATTERN, v2.FLANK_PATTERN):
                raise PatternEngineV2Error(
                    f"{match.pattern_id}: {concept.ontology_type} không được sinh PatternMatch — "
                    f"đó chính là lỗi phạm trù mà S2.6 sửa"
                )

    @property
    def by_concept(self) -> dict[str, pt.PatternMatch]:
        return {match.pattern_id: match for match in self.pattern_matches}

    def matches_for_branch(self, branch: int) -> tuple[pt.PatternMatch, ...]:
        return tuple(
            match for match in self.pattern_matches
            if any(int(ref.branch_id) == int(branch) for ref in match.affected_palace_refs)
        )

    def to_dict(self) -> dict:
        return {
            "snapshotId": self.snapshot_id,
            "layerSignature": self.layer_signature,
            "detectionVersion": self.detection_version,
            "registryV2": v2.REGISTRY_V2_ID,
            "manifest": self.manifest.to_dict(),
            "patternMatches": [m.to_dict() for m in self.pattern_matches],
            "starFamilies": [f.to_dict() for f in self.star_families],
            "descriptiveConfigurations": [d.to_dict() for d in self.descriptive_configurations],
            "palaceStates": [p.to_dict() for p in self.palace_states],
            "mainStarStates": [s.to_dict() for s in self.main_star_states],
            "sourceIds": list(self.source_ids),
            "counts": {
                "patternMatches": {
                    state: sum(1 for m in self.pattern_matches if m.completeness == state)
                    for state in pt.COMPLETENESS_STATES
                },
                "starFamilies": len(self.star_families),
                "descriptiveConfigurations": len(self.descriptive_configurations),
                "palaceStates": len(self.palace_states),
                "mainStarStates": len(self.main_star_states),
            },
        }


# --- The engine -------------------------------------------------------------------------------------------

_SRC_STAR = pt._SRC_STAR      # noqa: SLF001 — one source registry, read not copied
_SRC_FLANK = pt._SRC_FLANK    # noqa: SLF001


class PatternEngineV2(pt.PatternEngine):
    """Scans one natal board against ``FR_PATTERN_REGISTRY@2.0``.

    Subclasses the V1 engine for its **reader**, not its registry: ``resident_ids``, ``borrowed_ids``
    and ``by_branch`` are built by the parent's ``__init__`` from the Phase 2 contexts, and this class
    never touches the chart. :meth:`scan` is replaced wholesale, because what changed is which
    questions get asked, not how a fact is read.
    """

    def scan(self) -> NatalOntologySet:  # type: ignore[override]
        matches: list[pt.PatternMatch] = []
        families: list[StarFamilyMatch] = []
        configs: list[DescriptiveConfiguration] = []
        states: list[PalaceStateRecord] = []
        source_ids: list[str] = []

        # S2.7 §4 — built first, for every cung, before any concept is asked about. A concept that
        # reads the states cannot then be the thing that decides which cung get one, which is how
        # "checked and has a chính tinh" used to be indistinguishable from "never looked".
        main_star_states = ps.natal_main_star_states(self.context_set, self.index)
        self._main_star_states = main_star_states
        self._states_by_branch = ps.by_branch(main_star_states)

        menh = self._menh_branch()
        for concept in v2.ACTIVE_CONCEPTS:
            if self.layer_signature not in concept.layer_scope:
                continue
            if concept.ontology_type in (v2.NAMED_PATTERN, v2.FLANK_PATTERN):
                matches.append(self._named(concept, menh))
            elif concept.ontology_type == v2.STAR_FAMILY:
                found = self._star_family(concept)
                if found is not None:
                    families.append(found)
            elif concept.ontology_type == v2.DESCRIPTIVE_CONFIGURATION:
                configs.extend(self._descriptive(concept))
            elif concept.ontology_type == v2.PALACE_STATE:
                states.extend(self._palace_states(concept))
            else:  # pragma: no cover — the registry refuses an ACTIVE family at construction
                raise PatternEngineV2Error(
                    f"{concept.concept_id}: {concept.ontology_type} không dò được"
                )
            for source_id in concept.source_ids:
                if source_id not in source_ids:
                    source_ids.append(source_id)

        return NatalOntologySet(
            snapshot_id=self.snapshot_id,
            layer_signature=self.layer_signature,
            pattern_matches=tuple(matches),
            star_families=tuple(families),
            descriptive_configurations=tuple(configs),
            palace_states=tuple(states),
            detection_version=v2.DETECTION_VERSION_V2,
            manifest=v2.MANIFEST,
            source_ids=tuple(source_ids),
            main_star_states=main_star_states,
        )

    # -- anchors ---------------------------------------------------------------------------------------

    def _menh_branch(self) -> int | None:
        """The branch cung Mệnh stands on, read from Phase 2's palace refs.

        Returns ``None`` rather than guessing. Every named V2 concept is anchored to Mệnh, so a board
        whose Mệnh cannot be located yields ABSENT with that as the stated reason — never a fallback
        to V1's unanchored scan, which is the behaviour being corrected.
        """
        for branch, context in self.by_branch.items():
            if str(context.palace_ref.palace_name or "") == "Mệnh":
                return int(branch)
        return None

    def _target_frame(self, branch: int) -> tuple[int, ...]:
        """Tam phương tứ chính of one cung: itself, its two trine partners, its opposite.

        Derived from :mod:`fate_reader.relations`, never arithmetic on branch indices — branch
        relations are computed in exactly one place in this repository, and a frame that does its own
        ``(x + 4) % 12`` is a second opinion about the board waiting to drift from the first.

        **Four cells, not six.** V1 scanned a trine *plus its facing trine* — the six cells of
        ``GEOM_PALACE_TRINE_WITH_OPPOSITION`` — on every axis of the chart. 三方四正 is the target
        palace, its two tam hợp partners and its 對宮. Narrowing to the doctrinal four is part of the
        approved correction, and it only ever removes matches.
        """
        return tuple(sorted({branch % 12, *relations.trine_partners(branch),
                             relations.opposite(branch)}))

    def _match_id_v2(self, concept: v2.ConceptV2) -> str:
        return f"pattern_match:{self.snapshot_id}:{self.layer_signature}:{concept.concept_id}"

    def _absent_v2(self, concept: v2.ConceptV2, reason: str, missing: list[dict]) -> pt.PatternMatch:
        return pt.PatternMatch(
            pattern_match_id=self._match_id_v2(concept),
            pattern_id=concept.concept_id,
            pattern_version=v2.REGISTRY_VERSION,
            layer_signature=self.layer_signature,
            required_stars=concept.required_stars,
            actual_star_fact_ids=(),
            required_geometry={"type": concept.geometry,
                               "targetConstraints": list(concept.target_constraints),
                               "branchConstraints": list(concept.branch_constraints)},
            actual_geometry={"type": concept.geometry, "axisId": "", "branchIds": [], "note": reason},
            resident_star_fact_ids=(),
            borrowed_star_fact_ids=(),
            affected_palace_refs=(),
            completeness=pt.ABSENT,
            missing_requirements=tuple(missing),
            fact_ids=(),
            source_ids=(_SRC_STAR,) if concept.geometry != v2.GEOM_FLANK else (_SRC_FLANK,),
            detection_rule_id=concept.detection_rule_id,
        )

    # -- named patterns ----------------------------------------------------------------------------------

    def _named(self, concept: v2.ConceptV2, menh: int | None) -> pt.PatternMatch:
        if menh is None:
            return self._absent_v2(
                concept, "không xác định được cung Mệnh trên bàn nguyên cục",
                [{"kind": pt.MISSING_GEOMETRY, "value": v2.TARGET_MENH,
                  "reason": "cách có tên phải neo cung đích, và cung Mệnh không xác định được"}],
            )
        if concept.geometry == v2.GEOM_FLANK:
            return self._named_flank(concept, menh)
        if concept.geometry == v2.GEOM_PALACE_STATE:
            return self._named_palace_state(concept, menh)
        return self._named_frame(concept, menh)

    def _named_frame(self, concept: v2.ConceptV2, menh: int) -> pt.PatternMatch:
        """The Mệnh-anchored star frame — V1's shape, with the anchor the sources actually state."""
        if concept.branch_constraints and menh not in tuple(concept.branch_constraints):
            wanted = ", ".join(synthesis.BRANCH_CODES[b % 12] for b in concept.branch_constraints)
            return self._absent_v2(
                concept,
                f"Mệnh tại {synthesis.BRANCH_CODES[menh % 12]}, ngoài điều kiện {wanted}",
                [{"kind": pt.MISSING_GEOMETRY, "value": "MENH_BRANCH",
                  "reason": f"định nghĩa đòi Mệnh tại {wanted}; lá số này Mệnh tại "
                            f"{synthesis.BRANCH_CODES[menh % 12]}"}],
            )
        branches = self._target_frame(menh)
        found: dict[str, str] = {}
        for branch in branches:
            for code in concept.required_stars:
                if code in self.resident_ids.get(branch, {}) and code not in found:
                    found[code] = self.resident_ids[branch][code]
        axis_id = f"MENH_FRAME:{synthesis.BRANCH_CODES[menh % 12]}"
        if not found:
            return self._absent_v2(
                concept, f"không sao nào của cách tọa thủ trong tam phương tứ chính của Mệnh",
                [{"kind": pt.MISSING_STAR, "value": code,
                  "reason": f"không tọa thủ trong khung {axis_id}"}
                 for code in concept.required_stars],
            )
        missing = [
            {"kind": pt.MISSING_STAR, "value": code, "reason": f"không tọa thủ trong khung {axis_id}"}
            for code in concept.required_stars if code not in found
        ]
        borrowed_here: dict[str, str] = {}
        for branch in branches:
            for code, fact_id in self.borrowed_ids.get(branch, {}).items():
                if code in concept.required_stars and code not in found:
                    borrowed_here.setdefault(code, fact_id)
        if borrowed_here and concept.borrowed_policy == pt.BORROWED_DIAGNOSTIC:
            for code in sorted(borrowed_here):
                missing.append({
                    "kind": pt.MISSING_RESIDENT, "value": code,
                    "reason": "chỉ có mặt như sao mượn; borrowed_policy=DIAGNOSTIC nên không hoàn "
                              "thành cách",
                })
        occupied = sorted({branch for branch in branches for code in found
                           if self.resident_ids.get(branch, {}).get(code) == found[code]})
        resident_ids = tuple(found[code] for code in concept.required_stars if code in found)
        return pt.PatternMatch(
            pattern_match_id=self._match_id_v2(concept),
            pattern_id=concept.concept_id,
            pattern_version=v2.REGISTRY_VERSION,
            layer_signature=self.layer_signature,
            required_stars=concept.required_stars,
            actual_star_fact_ids=resident_ids,
            required_geometry={"type": concept.geometry,
                               "targetConstraints": list(concept.target_constraints),
                               "branchConstraints": list(concept.branch_constraints)},
            actual_geometry={
                "type": concept.geometry,
                "axisId": axis_id,
                "targetPalace": "Mệnh",
                "targetBranch": synthesis.BRANCH_CODES[menh % 12],
                "branchIds": list(branches),
                "branchCodes": [synthesis.BRANCH_CODES[b % 12] for b in branches],
                "starBranches": {
                    code: synthesis.BRANCH_CODES[b % 12]
                    for code in sorted(found)
                    for b in branches
                    if self.resident_ids.get(b, {}).get(code) == found[code]
                },
            },
            resident_star_fact_ids=resident_ids,
            borrowed_star_fact_ids=tuple(borrowed_here[c] for c in sorted(borrowed_here)),
            affected_palace_refs=tuple(self._ref(b) for b in occupied),
            completeness=pt.COMPLETE if not missing else pt.PARTIAL,
            missing_requirements=tuple(missing),
            fact_ids=resident_ids,
            source_ids=(_SRC_STAR,),
            detection_rule_id=concept.detection_rule_id,
        )

    def _flank_hits(self, pair: str) -> list[tuple[int, tuple[str, ...]]]:
        """Phase 2's canonical flank facts for one pair. Never recomputed from two star positions."""
        hits: list[tuple[int, tuple[str, ...]]] = []
        for branch, context in sorted(self.by_branch.items()):
            facet = context.flank_patterns
            if facet.status != pc.STATUS_PRESENT:
                continue
            if pair not in set(facet.detail.get("pairs") or ()):
                continue
            ids = tuple(
                fact_id for fact_id in facet.fact_ids
                if str((self.index.get(fact_id) or {}).get("subject") or "") == pair
            )
            if not ids:
                raise PatternEngineV2Error(
                    f"cung {branch} khai có {pair} nhưng không mang dữ kiện giáp chuẩn nào"
                )
            hits.append((branch, ids))
        return hits

    @staticmethod
    def _pair_of(concept: v2.ConceptV2) -> str:
        for v1_id, pair, *_ in v2._FLANK_PAIRS:  # noqa: SLF001 — the pair table is the registry's
            if v1_id in concept.migration_from_v1:
                return pair
        raise PatternEngineV2Error(f"{concept.concept_id}: không suy được cặp sao giáp")

    def _named_flank(self, concept: v2.ConceptV2, menh: int) -> pt.PatternMatch:
        pair = self._pair_of(concept)
        hits = [(branch, ids) for branch, ids in self._flank_hits(pair) if branch == menh]
        if not hits:
            return self._absent_v2(
                concept, "cung Mệnh không bị cặp sao này giáp",
                [{"kind": pt.MISSING_GEOMETRY, "value": v2.TARGET_MENH,
                  "reason": f"cách có tên là 夾命: cung đích phải là Mệnh "
                            f"({synthesis.BRANCH_CODES[menh % 12]}); thế giáp {pair} ở đây không "
                            f"nhắm vào Mệnh"}],
            )
        fact_ids = tuple(sorted({fid for _, ids in hits for fid in ids}))
        return pt.PatternMatch(
            pattern_match_id=self._match_id_v2(concept),
            pattern_id=concept.concept_id,
            pattern_version=v2.REGISTRY_VERSION,
            layer_signature=self.layer_signature,
            required_stars=concept.required_stars,
            actual_star_fact_ids=(),
            required_geometry={"type": v2.GEOM_FLANK,
                               "targetConstraints": list(concept.target_constraints)},
            actual_geometry={
                "type": v2.GEOM_FLANK,
                "axisId": f"FLANK_MENH:{synthesis.BRANCH_CODES[menh % 12]}",
                "targetPalace": "Mệnh",
                "targetBranch": synthesis.BRANCH_CODES[menh % 12],
                "branchIds": [b for b, _ in hits],
                "branchCodes": [synthesis.BRANCH_CODES[b % 12] for b, _ in hits],
                "flankPair": pair,
                "flankFactIds": list(fact_ids),
            },
            resident_star_fact_ids=(),
            borrowed_star_fact_ids=(),
            affected_palace_refs=tuple(self._ref(b) for b, _ in hits),
            completeness=pt.COMPLETE,
            missing_requirements=(),
            fact_ids=fact_ids,
            source_ids=(_SRC_FLANK,),
            detection_rule_id=concept.detection_rule_id,
        )

    def _named_palace_state(self, concept: v2.ConceptV2, menh: int) -> pt.PatternMatch:
        context = self.by_branch[menh]
        state = self._states_by_branch[int(menh)]
        if not state.vo_chinh_dieu:
            return self._absent_v2(
                concept, "cung Mệnh có chính tinh tọa thủ",
                [{"kind": pt.MISSING_GEOMETRY, "value": v2.GEOM_PALACE_STATE,
                  "reason": "命無正曜 nói về cung Mệnh; cung Mệnh của lá số này có chính tinh"}],
            )
        borrowed = tuple(sorted({fact.star_fact_id for fact in context.borrowed_star_facts}))
        return pt.PatternMatch(
            pattern_match_id=self._match_id_v2(concept),
            pattern_id=concept.concept_id,
            pattern_version=v2.REGISTRY_VERSION,
            layer_signature=self.layer_signature,
            required_stars=(),
            actual_star_fact_ids=(),
            required_geometry={"type": v2.GEOM_PALACE_STATE,
                               "targetConstraints": list(concept.target_constraints)},
            actual_geometry={
                "type": v2.GEOM_PALACE_STATE,
                "axisId": f"MENH_VCD:{synthesis.BRANCH_CODES[menh % 12]}",
                "targetPalace": "Mệnh",
                "targetBranch": synthesis.BRANCH_CODES[menh % 12],
                "branchIds": [menh],
                "branchCodes": [synthesis.BRANCH_CODES[menh % 12]],
                # S2.7 §3: the named form's own evidence, about cung Mệnh, not about its 對宮.
                "mainStarStateFactId": state.fact_id,
                "mainStarCount": state.main_star_count,
            },
            resident_star_fact_ids=(),
            # Borrowed stars are a reading procedure, not a condition of formation — all three
            # sources agree — so they are recorded and never allowed to complete anything. S2.7
            # finished the job: they are no longer the *proof* either, because ``fact_ids`` is now
            # the cung's own main-star state fact.
            borrowed_star_fact_ids=borrowed,
            affected_palace_refs=(self._ref(menh),),
            completeness=pt.COMPLETE,
            missing_requirements=(),
            fact_ids=(state.fact_id,),
            source_ids=tuple(dict.fromkeys((*state.source_ids,))),
            detection_rule_id=concept.detection_rule_id,
        )

    # -- star families ------------------------------------------------------------------------------------

    def _star_family(self, concept: v2.ConceptV2) -> StarFamilyMatch | None:
        found: dict[str, tuple[str, int]] = {}
        for branch in sorted(self.by_branch):
            for code in concept.required_stars:
                if code in self.resident_ids.get(branch, {}) and code not in found:
                    found[code] = (self.resident_ids[branch][code], branch)
        if len(found) != len(concept.required_stars):
            # A family whose members are not all on the board is not reported at all. There is no
            # "partial family": the record would say nothing a reader could use.
            return None
        codes = tuple(code for code in concept.required_stars if code in found)
        member_fact_ids = tuple(found[code][0] for code in codes)
        # S2.7 §9 — the same migration the descriptive configurations got, for the same reason. A
        # family's record makes two different assertions: *these stars are here*, which the scoped
        # placement records support, and *they stand in this structural relation*, which is the
        # concept's own doctrinal source. Neither is supported by the umbrella, so it is dropped in
        # favour of both halves stated separately.
        scoped, _fell_back = _scoped_sources_for(self.index, member_fact_ids)
        return StarFamilyMatch(
            star_family_match_id=(
                f"star_family:{self.snapshot_id}:{self.layer_signature}:{concept.concept_id}"
            ),
            family_id=concept.concept_id,
            display_name_vi=concept.display_name_vi,
            member_star_fact_ids=member_fact_ids,
            member_star_codes=codes,
            structural_relation=concept.structural_relation,
            relevant_palace_refs=tuple(
                self._ref(branch) for branch in sorted({found[code][1] for code in codes})
            ),
            layer_signature=self.layer_signature,
            snapshot_id=self.snapshot_id,
            source_ids=tuple(dict.fromkeys((*concept.source_ids, *scoped))),
            detection_rule_id=concept.detection_rule_id,
        )

    # -- descriptive configurations -------------------------------------------------------------------------

    def _descriptive(self, concept: v2.ConceptV2) -> list[DescriptiveConfiguration]:
        if concept.geometry == v2.GEOM_FLANK:
            return self._descriptive_flank(concept)
        return self._descriptive_conjunction(concept)

    def _descriptive_conjunction(self, concept: v2.ConceptV2) -> list[DescriptiveConfiguration]:
        out: list[DescriptiveConfiguration] = []
        for branch in sorted(self.by_branch):
            resident = self.resident_ids.get(branch, {})
            if not all(code in resident for code in concept.required_stars):
                continue
            fact_ids = tuple(resident[code] for code in concept.required_stars)
            ref = self._ref(branch)
            configuration_id = (
                f"configuration:{self.snapshot_id}:{self.layer_signature}:"
                f"{concept.concept_id}:{synthesis.BRANCH_CODES[branch % 12]}"
            )
            provenance = _configuration_provenance(
                configuration_id, self.index, fact_ids,
                (v2.RULE_GEOMETRY_SAME_PALACE, v2.RULE_SAME_LAYER),
            )
            out.append(DescriptiveConfiguration(
                configuration_id=configuration_id,
                concept_id=concept.concept_id,
                configuration_type=v2.GEOM_SAME_PALACE,
                display_name_vi=concept.display_name_vi,
                fact_ids=fact_ids,
                geometry={"type": v2.GEOM_SAME_PALACE,
                          "branchId": branch,
                          "branchCode": synthesis.BRANCH_CODES[branch % 12]},
                palace_refs=(ref,),
                target_palace_ref=ref,
                layer_signature=self.layer_signature,
                snapshot_id=self.snapshot_id,
                source_ids=provenance.source_ids,
                detection_rule_id=concept.detection_rule_id,
                provenance=provenance,
            ))
        return out

    def _descriptive_flank(self, concept: v2.ConceptV2) -> list[DescriptiveConfiguration]:
        pair = self._pair_of(concept)
        out: list[DescriptiveConfiguration] = []
        for branch, ids in self._flank_hits(pair):
            ref = self._ref(branch)
            fact_ids = tuple(sorted(ids))
            configuration_id = (
                f"configuration:{self.snapshot_id}:{self.layer_signature}:"
                f"{concept.concept_id}:{synthesis.BRANCH_CODES[branch % 12]}"
            )
            provenance = _configuration_provenance(
                configuration_id, self.index, fact_ids,
                (v2.RULE_GEOMETRY_ADJACENCY_FLANK, v2.RULE_SAME_LAYER),
            )
            out.append(DescriptiveConfiguration(
                configuration_id=configuration_id,
                concept_id=concept.concept_id,
                configuration_type=v2.GEOM_FLANK,
                display_name_vi=concept.display_name_vi,
                fact_ids=fact_ids,
                geometry={"type": v2.GEOM_FLANK,
                          "flankPair": pair,
                          "branchId": branch,
                          "branchCode": synthesis.BRANCH_CODES[branch % 12]},
                palace_refs=(ref,),
                target_palace_ref=ref,
                layer_signature=self.layer_signature,
                snapshot_id=self.snapshot_id,
                source_ids=provenance.source_ids,
                detection_rule_id=concept.detection_rule_id,
                provenance=provenance,
            ))
        return out

    # -- palace states -------------------------------------------------------------------------------------

    def _palace_states(self, concept: v2.ConceptV2) -> list[PalaceStateRecord]:
        """One record per cung whose **own** main-star state says vô chính diệu.

        S2.7 §3: the condition is read off :class:`palace_state.PalaceMainStarStateFact`, not off the
        borrow facet. Those two agreed on every chart in the corpus, and that is exactly why the
        change is safe to make and worth making: the verdict is identical, the *evidence* is now
        about the cung the sentence is about.
        """
        out: list[PalaceStateRecord] = []
        for branch, context in sorted(self.by_branch.items()):
            state = self._states_by_branch[int(branch)]
            if not state.vo_chinh_dieu:
                continue
            borrowed = tuple(sorted({f.star_fact_id for f in context.borrowed_star_facts}))
            out.append(PalaceStateRecord(
                palace_state_id=(
                    f"palace_state:{self.snapshot_id}:{self.layer_signature}:"
                    f"{concept.concept_id}:{synthesis.BRANCH_CODES[branch % 12]}"
                ),
                concept_id=concept.concept_id,
                state=ps.STATE_VO_CHINH_DIEU,
                display_name_vi=concept.display_name_vi,
                palace_ref=self._ref(branch),
                fact_ids=(state.fact_id,),
                layer_signature=self.layer_signature,
                snapshot_id=self.snapshot_id,
                source_ids=tuple(dict.fromkeys((*concept.source_ids, *state.source_ids))),
                detection_rule_id=concept.detection_rule_id,
                state_fact_id=state.fact_id,
                main_star_count=state.main_star_count,
                borrowed_star_fact_ids=borrowed,
            ))
        return out


# --- Wiring the named matches back onto the contexts ----------------------------------------------------


def _registry_coverage_status() -> str:
    """``SOURCE_PENDING`` while any declared V2 concept cannot be evaluated. Never rounded up."""
    if v2.PENDING_CONCEPTS:
        return pt.COVERAGE_SOURCE_PENDING
    return pt.COVERAGE_COMPLETE


def _pattern_facet_v2(context: pc.PalaceReadingContext, ontology_set: NatalOntologySet
                      ) -> pc.PalaceFacet:
    """This cung's ``pattern_matches`` facet under V2.

    Strictly the **cách cục** facet, so only ``NAMED_PATTERN`` and ``FLANK_PATTERN`` records reach
    it. A palace state or a descriptive configuration on this facet is the category error S2.6
    exists to remove — those records live on the set, where a consumer has to ask for them by their
    own name.
    """
    branch = int(context.palace_ref.branch_id)
    related = ontology_set.matches_for_branch(branch)
    resident_codes = set()
    for fact_id in context.resident_star_fact_ids:
        subject = str(fact_id).split(":", 1)[-1].split("=", 1)[0]
        resident_codes.add(subject[5:] if subject.startswith("LUU_") else subject)
    pending_here = tuple(
        concept.concept_id for concept in v2.PENDING_CONCEPTS
        if set(concept.required_stars) & resident_codes
    )
    coverage = _registry_coverage_status()
    detail = {
        "patternsChecked": True,
        "detectionVersion": ontology_set.detection_version,
        "registryId": ontology_set.manifest.registry_id,
        "registryVersion": ontology_set.manifest.version,
        "registryHash": ontology_set.manifest.hash,
        "registryCoverageStatus": coverage,
        "patternMatchIds": [match.pattern_match_id for match in related],
        "patternIds": [match.pattern_id for match in related],
        "completeness": {match.pattern_id: match.completeness for match in related},
        "scannedPatternIds": [c.concept_id for c in v2.ACTIVE_CONCEPTS
                              if c.ontology_type in (v2.NAMED_PATTERN, v2.FLANK_PATTERN)],
        "sourcePendingPatternIds": list(ontology_set.manifest.pending_concept_ids),
        "relevantSourcePendingPatternIds": list(pending_here),
    }
    provenance = (pc.PROVENANCE_SOURCE_PENDING if coverage == pt.COVERAGE_SOURCE_PENDING
                  else pc.PROVENANCE_LOCKED)
    if related:
        return pc.PalaceFacet(
            name="pattern_matches",
            status=pc.STATUS_PRESENT,
            fact_ids=tuple(sorted({fid for match in related for fid in match.fact_ids})),
            provenance=provenance,
            palace_refs=(context.palace_ref,),
            detail=detail,
        )
    if pending_here:
        return pc.PalaceFacet(
            name="pattern_matches",
            status=pc.STATUS_SOURCE_PENDING,
            provenance=provenance,
            palace_refs=(context.palace_ref,),
            detail={**detail,
                    "note": "Không khớp cách nào trong registry V2, nhưng cung này có sao thuộc một "
                            "concept chưa dựng được."},
        )
    return pc.PalaceFacet(
        name="pattern_matches",
        status=pc.STATUS_ABSENT,
        provenance=provenance,
        palace_refs=(context.palace_ref,),
        detail={**detail,
                "note": "Đã quét toàn bộ concept ACTIVE của registry V2 và không khớp cách CÓ TÊN "
                        "nào. Đây KHÔNG phải là 'lá số không có cách cục nào', và cũng không nói gì "
                        "về bộ sao / cấu hình mô tả / trạng thái cung của cung này."},
    )


def with_ontology_matches(context_set: pc.NatalPalaceContextSet, ontology_set: NatalOntologySet
                          ) -> pc.NatalPalaceContextSet:
    """The same twelve contexts, now referencing chart-level V2 named matches by id."""
    if context_set.snapshot_id != ontology_set.snapshot_id:
        raise PatternEngineV2Error(
            f"bộ ontology thuộc snapshot {ontology_set.snapshot_id} nhưng bàn cung thuộc "
            f"{context_set.snapshot_id}"
        )
    if context_set.layer_signature != ontology_set.layer_signature:
        raise PatternEngineV2Error(
            f"bộ ontology ở lớp {ontology_set.layer_signature} nhưng bàn cung ở "
            f"{context_set.layer_signature}"
        )
    contexts: dict[str, pc.PalaceReadingContext] = {}
    for palace_id, context in context_set.contexts_by_palace_id.items():
        facet = _pattern_facet_v2(context, ontology_set)
        checked = {
            "self_checked": context.completeness.self_checked,
            "tam_hop_checked": context.completeness.tam_hop_checked,
            "opposition_checked": context.completeness.opposition_checked,
            "adjacency_checked": context.completeness.adjacency_checked,
            "flank_checked": context.completeness.flank_checked,
            "transformations_checked": context.completeness.transformations_checked,
            "void_checked": context.completeness.void_checked,
            "borrowed_stars_checked": context.completeness.borrowed_stars_checked,
            "patterns_checked": facet.checked,
        }
        facets = [context.facet(name) for name in pc.FACET_NAMES if name != "pattern_matches"]
        facets.append(facet)
        completeness = pc.PalaceContextCompleteness(
            **checked,
            status=pc.overall_status(
                pc.PalaceContextCompleteness(**checked), [f.provenance for f in facets]
            ),
        )
        contexts[palace_id] = replace(context, pattern_matches=facet, completeness=completeness)
    return pc.NatalPalaceContextSet(
        snapshot_id=context_set.snapshot_id,
        layer_signature=context_set.layer_signature,
        contexts_by_palace_id=contexts,
    )


# --- Module-level entry points -----------------------------------------------------------------------------


def natal_ontology_set(chart: dict, context_set: pc.NatalPalaceContextSet | None = None,
                       index: dict | None = None, snapshot_id: str = "") -> NatalOntologySet:
    """Scan one chart's natal board against V2. Exactly the inputs the V1 engine takes."""
    if context_set is None:
        context_set = pc.natal_palace_contexts(chart, snapshot_id)
    if index is None:
        index = canon.canonical_facts(chart, None, all_periods=True)["index"]
    return PatternEngineV2(context_set, index).scan()


def natal_reading_model_v2(chart: dict, snapshot_id: str = ""
                           ) -> tuple[pc.NatalPalaceContextSet, NatalOntologySet]:
    """The pair a reading needs: Phase 2's contexts, and every V2 record scanned from them.

    The contexts come back **joined** to the named matches, so a cung's ``pattern_matches`` facet
    stops saying ``NOT_EVALUATED`` for V2 exactly as it did for V1.
    """
    context_set = pc.natal_palace_contexts(chart, snapshot_id)
    index = canon.canonical_facts(chart, None, all_periods=True)["index"]
    ontology_set = PatternEngineV2(context_set, index).scan()
    return with_ontology_matches(context_set, ontology_set), ontology_set


def coverage_v2(ontology_set: NatalOntologySet) -> dict:
    """What the S2.6/S2.7 acceptance report is built from."""
    by_state: dict[str, list[str]] = {state: [] for state in pt.COMPLETENESS_STATES}
    for match in ontology_set.pattern_matches:
        by_state[match.completeness].append(match.pattern_id)
    configs = ontology_set.descriptive_configurations
    return {
        "detectionVersion": ontology_set.detection_version,
        "registryV2": v2.REGISTRY_V2_ID,
        "registryV2Hash": ontology_set.manifest.hash,
        "registryV2SemanticHash": ontology_set.manifest.semantic_hash,
        "registryCoverageStatus": _registry_coverage_status(),
        "namedPatternCount": len(ontology_set.pattern_matches),
        "byCompleteness": {state: sorted(ids) for state, ids in by_state.items()},
        "starFamilyIds": [f.family_id for f in ontology_set.star_families],
        "descriptiveConfigurationIds": sorted({c.concept_id for c in configs}),
        "palaceStateIds": sorted({p.concept_id for p in ontology_set.palace_states}),
        "pendingConceptIds": list(ontology_set.manifest.pending_concept_ids),
        "qualificationStatuses": sorted(
            {match.qualification_status for match in ontology_set.pattern_matches}
        ),
        # --- S2.7 -------------------------------------------------------------------------------
        "mainStarStates": ps.audit(ontology_set.main_star_states),
        "configurationProvenanceStatuses": sorted(
            {c.provenance.provenance_status for c in configs if c.provenance}
        ),
        "legacyUmbrellaProvenanceRemaining": sorted({
            c.configuration_id for c in configs
            if LEGACY_UMBRELLA_SOURCE_ID in (c.source_ids or ())
        }),
    }
