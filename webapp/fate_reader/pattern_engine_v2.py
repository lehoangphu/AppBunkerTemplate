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
    canon, palace_context as pc, patterns as pt, pattern_registry_v2 as v2, relations, synthesis,
)

LAYER_NATAL = pc.LAYER_NATAL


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
class DescriptiveConfiguration:
    """A deterministic, reportable configuration that no source calls a cách.

    ``target_palace_ref`` is the flanked cung for a giáp geometry and ``None`` for a conjunction. It
    exists so a reading can say *where*, and it is exactly the field that must never be allowed to
    turn this record into a named pattern: a target here is a location, not a doctrinal anchor.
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
        }


@dataclass(frozen=True)
class PalaceStateRecord:
    """A property of one cung. Phase 2 already knows it; this record only types and names it."""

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
            "sourceIds": list(self.source_ids),
            "counts": {
                "patternMatches": {
                    state: sum(1 for m in self.pattern_matches if m.completeness == state)
                    for state in pt.COMPLETENESS_STATES
                },
                "starFamilies": len(self.star_families),
                "descriptiveConfigurations": len(self.descriptive_configurations),
                "palaceStates": len(self.palace_states),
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
        if not context.borrowed_stars.detail.get("voChinhDieu"):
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
            },
            resident_star_fact_ids=(),
            # Borrowed stars are a reading procedure, not a condition of formation — all three
            # sources agree — so they are recorded and never allowed to complete anything.
            borrowed_star_fact_ids=borrowed,
            affected_palace_refs=(self._ref(menh),),
            completeness=pt.COMPLETE,
            missing_requirements=(),
            fact_ids=borrowed,
            source_ids=(_SRC_STAR,),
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
        return StarFamilyMatch(
            star_family_match_id=(
                f"star_family:{self.snapshot_id}:{self.layer_signature}:{concept.concept_id}"
            ),
            family_id=concept.concept_id,
            display_name_vi=concept.display_name_vi,
            member_star_fact_ids=tuple(found[code][0] for code in codes),
            member_star_codes=codes,
            structural_relation=concept.structural_relation,
            relevant_palace_refs=tuple(
                self._ref(branch) for branch in sorted({found[code][1] for code in codes})
            ),
            layer_signature=self.layer_signature,
            snapshot_id=self.snapshot_id,
            source_ids=tuple(dict.fromkeys((*concept.source_ids, _SRC_STAR))),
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
            out.append(DescriptiveConfiguration(
                configuration_id=(
                    f"configuration:{self.snapshot_id}:{self.layer_signature}:"
                    f"{concept.concept_id}:{synthesis.BRANCH_CODES[branch % 12]}"
                ),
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
                source_ids=tuple(dict.fromkeys((*concept.source_ids, _SRC_STAR))),
                detection_rule_id=concept.detection_rule_id,
            ))
        return out

    def _descriptive_flank(self, concept: v2.ConceptV2) -> list[DescriptiveConfiguration]:
        pair = self._pair_of(concept)
        out: list[DescriptiveConfiguration] = []
        for branch, ids in self._flank_hits(pair):
            ref = self._ref(branch)
            out.append(DescriptiveConfiguration(
                configuration_id=(
                    f"configuration:{self.snapshot_id}:{self.layer_signature}:"
                    f"{concept.concept_id}:{synthesis.BRANCH_CODES[branch % 12]}"
                ),
                concept_id=concept.concept_id,
                configuration_type=v2.GEOM_FLANK,
                display_name_vi=concept.display_name_vi,
                fact_ids=tuple(sorted(ids)),
                geometry={"type": v2.GEOM_FLANK,
                          "flankPair": pair,
                          "branchId": branch,
                          "branchCode": synthesis.BRANCH_CODES[branch % 12]},
                palace_refs=(ref,),
                target_palace_ref=ref,
                layer_signature=self.layer_signature,
                snapshot_id=self.snapshot_id,
                source_ids=tuple(dict.fromkeys((*concept.source_ids, _SRC_FLANK))),
                detection_rule_id=concept.detection_rule_id,
            ))
        return out

    # -- palace states -------------------------------------------------------------------------------------

    def _palace_states(self, concept: v2.ConceptV2) -> list[PalaceStateRecord]:
        out: list[PalaceStateRecord] = []
        for branch, context in sorted(self.by_branch.items()):
            if not context.borrowed_stars.detail.get("voChinhDieu"):
                continue
            out.append(PalaceStateRecord(
                palace_state_id=(
                    f"palace_state:{self.snapshot_id}:{self.layer_signature}:"
                    f"{concept.concept_id}:{synthesis.BRANCH_CODES[branch % 12]}"
                ),
                concept_id=concept.concept_id,
                state="VO_CHINH_DIEU",
                display_name_vi=concept.display_name_vi,
                palace_ref=self._ref(branch),
                fact_ids=tuple(sorted({f.star_fact_id for f in context.borrowed_star_facts})),
                layer_signature=self.layer_signature,
                snapshot_id=self.snapshot_id,
                source_ids=tuple(dict.fromkeys((*concept.source_ids, _SRC_STAR))),
                detection_rule_id=concept.detection_rule_id,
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
    """What the S2.6 acceptance report is built from."""
    by_state: dict[str, list[str]] = {state: [] for state in pt.COMPLETENESS_STATES}
    for match in ontology_set.pattern_matches:
        by_state[match.completeness].append(match.pattern_id)
    return {
        "detectionVersion": ontology_set.detection_version,
        "registryV2": v2.REGISTRY_V2_ID,
        "registryV2Hash": ontology_set.manifest.hash,
        "registryCoverageStatus": _registry_coverage_status(),
        "namedPatternCount": len(ontology_set.pattern_matches),
        "byCompleteness": {state: sorted(ids) for state, ids in by_state.items()},
        "starFamilyIds": [f.family_id for f in ontology_set.star_families],
        "descriptiveConfigurationIds": sorted(
            {c.concept_id for c in ontology_set.descriptive_configurations}
        ),
        "palaceStateIds": sorted({p.concept_id for p in ontology_set.palace_states}),
        "pendingConceptIds": list(ontology_set.manifest.pending_concept_ids),
        "qualificationStatuses": sorted(
            {match.qualification_status for match in ontology_set.pattern_matches}
        ),
    }
