"""The one semantic identity a reading has — and the two other identities it must not be confused with.

Every layer of this app already knew how to say *which* snapshot it belonged to. Not one of them
helped decide *what* that snapshot was. ``canon.report_snapshot`` hashed the canonical facts, the
ruleset and the registries, and then :mod:`fate_reader.foundation`,
:mod:`fate_reader.palace_context`, :mod:`fate_reader.palace_state`,
:mod:`fate_reader.pattern_engine_v2`, :mod:`fate_reader.qualification` and
:mod:`fate_reader.periods` each stamped that id onto their own records — a reference, never a
contribution. So a reading could change its pattern results, its palace states, its qualification
observations or its Bát Tự entirely and keep the **same** snapshot id, and every consistency check
in the app would have gone on passing.

Phase 3C closes that. One aggregate, :class:`UnifiedSemanticSnapshot`, composes every deterministic
report-relevant layer, and ``semantic_snapshot_id`` is derived from all of them.

    RAW INPUT → DETERMINISTIC CALCULATION → UnifiedSemanticSnapshot → snapshot_id → ALL CONSUMERS

**Three identities, never one.** Overloading a single hash is how a source getting a page number
becomes indistinguishable from a star moving palace:

============================  ==========================================================
``semantic_snapshot_id``      What the chart *means*. Deterministic astrology only.
``provenance_hash``           What evidence supports it — source ids, status, edition, page.
``report_build_id``           The exact report build: semantics + provenance + composition.
============================  ==========================================================

A star that stays at Mão across a page-lock keeps its ``semantic_snapshot_id``; only the other two
move. An astrology fact that moves changes all three. That asymmetry is the whole design, and
:func:`identity_policy` states the field lists rather than leaving them to be read off the code.

**What participates is declared, not dumped.** Each component is an explicit *projection* — see
``_component_*`` below. Blindly hashing ``to_dict()`` would have pulled display wording
(``labelVi``, ``spanVi``, ``participantsVi``), audit notes and the registry's **metadata** hash into
the semantic identity, which is precisely the confusion this module exists to remove. Prose is
excluded on purpose and the exclusions are listed in the policy.

**The identity is not part of what it identifies.** Component hashing strips every identity key
(``snapshotId`` and friends) at any depth, so the snapshot can be built from layers that carry a
placeholder and then rebound to the real id without a single component hash moving. That is a
circularity that would otherwise be unsolvable, and :func:`build` asserts the invariant rather than
trusting it: the components computed before binding must equal the ones computed after.

**Backward compatibility.** ``canon.report_snapshot``'s ``snapshotId`` keeps its exact old meaning
and value — external consumers hold it — and is published alongside the new one as
``legacySnapshotId``. Nothing is silently redefined; :func:`migration_map` says which field replaced
which.
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from dataclasses import dataclass, field
from typing import Any

from . import canon, foundation, layers as fr_layers, palace_state as ps, periods as pr, relations
from . import composition_registry as _cr
from . import palace_context as pc
from . import pattern_engine_v2 as e2
from . import pattern_registry_v2 as v2
from . import patterns as pt
from . import qualification as ql
from . import sources as src
from . import strength, synthesis, ten_gods

# --- Versions -------------------------------------------------------------------------------------
#
# ``SCHEMA_VERSION`` is 2 because version 1 is the shape ``canon.report_snapshot`` publishes and that
# shape is still served. A consumer reads the version to know which contract it is holding.

SCHEMA_ID = "FR_UNIFIED_SEMANTIC_SNAPSHOT"
SCHEMA_VERSION = 2
SCHEMA_STATUS = "ACTIVE"

#: Which fields sit in which identity. Bumped when the *policy* changes, independently of the schema,
#: because "we started including period boundaries" is a different event from "the object grew a key".
IDENTITY_POLICY_VERSION = "1.0"

#: The report-composition side of :data:`report_build_id`. These are deliberately *not* part of the
#: semantic identity: changing how a reading is composed or worded cannot change what the chart means.
#:
#: Phase 4A moves all three, and that asymmetry is the whole point of §26 — the report is composed
#: and worded differently, so ``report_build_id`` must change, while ``semantic_snapshot_id`` and
#: ``provenance_hash`` are untouched because no astrology fact and no source moved. They are read
#: from :mod:`fate_reader.composition_registry`, which is a leaf module precisely so this one can
#: import it: the composition's *content* (its section list) has to reach ``report_build_id`` too,
#: not just its version string, or a section could be added without the build id noticing.
REPORT_COMPOSITION_VERSION = _cr.COMPOSITION_VERSION_ID
NARRATIVE_POLICY_VERSION = _cr.NARRATIVE_POLICY_VERSION
CLAIM_RENDERER_VERSION = _cr.RENDERER_VERSION

#: The placeholder a layer is built with before the identity exists. It never survives :func:`build`.
PENDING_IDENTITY = "PENDING_SEMANTIC_IDENTITY"

#: Keys that name an identity rather than carry semantic content. Stripped at every depth before a
#: component is hashed — without this the snapshot id would be an input to itself.
IDENTITY_KEYS = frozenset(
    {"snapshotId", "snapshot_id", "semanticSnapshotId", "semantic_snapshot_id",
     "reportBuildId", "report_build_id", "provenanceHash", "provenance_hash",
     "legacySnapshotId", "legacy_snapshot_id"}
)

#: The record ids that are **snapshot-scoped addresses**, not content — every one of them is built as
#: ``<kind>:<snapshot_id>:<layer>:<concept>[:<branch>]``, so it necessarily moves when the identity
#: moves. They are deliberately absent from every semantic projection below.
#:
#: Nothing is lost by omitting them: each is fully determined by parts the projection already
#: carries (the layer signature, the concept id, the branch, the fact ids). Including them would
#: make the identity an input to its own derivation, which is the one circularity this module cannot
#: tolerate — and :func:`build` with ``verify_binding`` is what proves none has crept back in.
SCOPED_ID_FIELDS = (
    "context_id", "pattern_match_id", "star_family_match_id", "configuration_id",
    "palace_state_id", "qualification_id", "ingredient_id", "observed_ingredient_id",
    "effect_id", "palace_main_star_state fact_id",
)

#: Every semantic component, in the order the policy lists them. ``semantic_snapshot_id`` is a hash
#: over exactly these hashes plus the schema/ruleset identity — so "the snapshot changed" always
#: reduces to "*this* component changed" instead of an opaque failure.
SEMANTIC_COMPONENTS = (
    "input_identity",
    "chart_facts",
    "foundation",
    "palace_contexts",
    "palace_states",
    "patterns",
    "star_families",
    "descriptive_configurations",
    "qualifications",
    "bazi",
    "periods",
)

#: Components of :data:`provenance_hash`. Evidence, never meaning.
PROVENANCE_COMPONENTS = ("source_registry", "pattern_source_evidence", "relation_source_registry")

#: Float precision for canonical serialisation. Ages carry two decimals; six is well clear of them
#: and well clear of binary representation noise, so the same input cannot hash two ways.
FLOAT_PRECISION = 6


class SnapshotError(RuntimeError):
    """Raised when two objects that must share a semantic identity do not."""


class StaleSnapshotReference(SnapshotError):
    """Raised when a record built for one snapshot is used with another. §26's hard fail."""


# --- Canonical serialisation ----------------------------------------------------------------------


def _canonicalise(value: Any) -> Any:
    """Strip identity keys, normalise types, and make ordering total — at every depth.

    Content addressing is only as good as its serialisation. Everything here answers one of §8's
    requirements: stable key ordering (``sort_keys`` at dump time), stable enum representation, no
    memory addresses (``repr`` of an unknown object is refused rather than hashed), and float
    stability. ``set`` and ``frozenset`` are sorted by their canonical form, never by iteration
    order, because a set's iteration order is a hash-seed artefact and would make the id
    process-dependent — the exact opposite of a clean-room guarantee.
    """
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise SnapshotError(f"giá trị float không ổn định trong semantic state: {value!r}")
        rounded = round(value, FLOAT_PRECISION)
        # -0.0 and 0.0 are equal but serialise differently; collapse them.
        return 0.0 if rounded == 0 else rounded
    if isinstance(value, dict):
        return {
            str(key): _canonicalise(item)
            for key, item in value.items()
            if str(key) not in IDENTITY_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [_canonicalise(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted((_canonicalise(item) for item in value), key=_stable_key)
    # Enums, and anything else declaring a value/name, get their declared representation rather than
    # their identity. ``str`` subclasses (ZiWeiPalaceStem, PalaceTamHopGeometry) are already covered
    # by the ``str`` branch above, which is why they keep hashing as the plain strings they render as.
    for attribute in ("value", "name"):
        if hasattr(value, attribute) and not callable(getattr(value, attribute)):
            return _canonicalise(getattr(value, attribute))
    if hasattr(value, "to_dict"):
        return _canonicalise(value.to_dict())
    raise SnapshotError(
        f"không tuần tự hóa được {type(value).__name__} một cách ổn định — "
        "semantic state phải là dữ liệu thuần, không phải đối tượng có địa chỉ bộ nhớ"
    )


def _stable_key(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _branches(refs) -> list:
    """Branch ids from a run of palace references, whichever shape a layer stores them in.

    ``PalaceRef`` objects and their ``to_dict()`` form both appear across the layers — the
    qualification pass keeps the dict form — and a projection that handled only one of them would
    hash a chart differently depending on which layer happened to produce the reference.
    """
    out = []
    for ref in refs or ():
        raw = ref.get("branchId") if isinstance(ref, dict) else getattr(ref, "branch_id", None)
        if raw is not None:
            out.append(int(raw))
    return sorted(out)


#: What a snapshot-scoped address collapses to once its identity half is removed.
SCOPE_TOKEN = "<SNAPSHOT>"


def _scrub(value: Any, identity: str) -> Any:
    """Replace the bound identity wherever it appears **inside** a value, at any depth.

    :data:`IDENTITY_KEYS` removes the fields that *are* an identity; this removes the identity from
    fields that merely *contain* one. Both are needed, and the second is the one that is easy to
    miss: a ``PatternMatch``'s ``actual_geometry`` embeds
    ``palace_main_star_state:<snapshot>:NATAL:HOI`` deep inside a geometry blob, so the semantic
    hash of the pattern layer moved with the identity it was supposed to be independent of.

    Doing it by substitution rather than by naming the offending fields is deliberate: a future
    layer that composes a new scoped address is neutralised automatically instead of silently
    reintroducing the circularity, and ``build(verify_binding=True)`` still fails loudly if anything
    escapes.
    """
    if not identity:
        return value
    if isinstance(value, str):
        return value.replace(identity, SCOPE_TOKEN)
    if isinstance(value, dict):
        return {_scrub(k, identity): _scrub(v, identity) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(item, identity) for item in value]
    return value


def canonical_json(value: Any) -> str:
    """The one serialisation every hash in this module is taken over."""
    return json.dumps(
        _canonicalise(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def digest(value: Any) -> str:
    """A content address for ``value``. Sixteen hex chars, like every other hash in this app."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()[:16]


# --- The semantic components ----------------------------------------------------------------------
#
# Each function below answers one row of §4. They are projections, not dumps: what is *left out* is
# as load-bearing as what is included, and every omission is a display string, an audit note or a
# metadata hash that §5 says must not move the semantic identity.


def _component_input_identity(chart: dict) -> dict:
    """§4.A — the raw input, exactly as far as the calculation actually reads it.

    ``viewYear`` is in here deliberately (§16): the engine casts a lưu niên for the viewing year and
    for no other, so the 2026 reading and the 2027 reading of one birth genuinely contain different
    annual facts and must not share an identity. ``age`` is dropped — it is derived from the year.
    """
    lunar = (chart or {}).get("lunar") or {}
    view = (chart or {}).get("viewYear") or {}
    return {
        "gender": (chart or {}).get("gender"),
        "hourBranch": (chart or {}).get("hourBranch"),
        "lunar": {
            "day": lunar.get("day"), "month": lunar.get("month"),
            "year": lunar.get("year"), "leap": bool(lunar.get("leap")),
        },
        "viewYear": view.get("year"),
        "pillars": [
            {"label": p.get("label"), "canIndex": p.get("canIndex"), "chiIndex": p.get("chiIndex")}
            for p in (chart or {}).get("pillars") or []
            if isinstance(p, dict)
        ],
    }


def _component_chart_facts(facts: dict) -> dict:
    """§4.B — every canonical fact, by its content-addressed core.

    ``detail`` is excluded: it is elaboration derived from the same values (and carries ``aVi`` /
    ``labelVi`` / ``participantsVi`` display strings), while ``factId`` already spells
    ``family:subject=value`` and the layer. Stronger than the pre-3C snapshot, which hashed the ids
    alone and would not have noticed a family or layer being relabelled underneath a stable id.
    """
    index = (facts or {}).get("index") or {}
    return {
        "scope": (facts or {}).get("scope"),
        "counts": (facts or {}).get("counts") or {},
        "rulesetId": (facts or {}).get("rulesetId"),
        "facts": [
            {
                "factId": index[fid].get("factId"),
                "family": index[fid].get("family"),
                "subject": index[fid].get("subject"),
                "value": index[fid].get("value"),
                "layer": index[fid].get("layer"),
            }
            for fid in sorted(index)
        ],
    }


def _component_foundation(context: foundation.NatalFoundationContext) -> dict:
    """§4.C — YinYangProfile, MenhCucRelation, Tràng Sinh and the natal tứ hóa, by fact reference."""
    return {
        "completeness": context.completeness,
        "facets": [
            {"name": facet.name, "status": facet.status, "factIds": sorted(facet.fact_ids)}
            for facet in context.facets
        ],
        "factIds": sorted(context.fact_ids),
    }


def _component_palace_contexts(context_set: pc.NatalPalaceContextSet) -> dict:
    """§4.D — the twelve reading contexts: geometry, transformations, voids, borrowed stars.

    Facet *notes* are dropped and facet **statuses** kept: a note is prose about why a facet is in
    the state it is in, and rewording it must not move the chart's meaning.
    """
    return {
        "layerSignature": context_set.layer_signature,
        "contexts": [
            {
                "palace": {
                    "branchId": int(ctx.palace_ref.branch_id),
                    "palaceId": ctx.palace_ref.palace_id,
                    "layerSignature": ctx.palace_ref.layer_signature,
                },
                "facets": [
                    {"name": name, "status": ctx.facet(name).status,
                     "factIds": sorted(ctx.facet(name).fact_ids)}
                    for name in pc.FACET_NAMES
                ],
                "residentStarFactIds": sorted(ctx.resident_star_fact_ids),
                "borrowedStars": sorted(
                    (
                        {
                            "starFactId": b.star_fact_id,
                            "fromBranch": int(b.source_palace_ref.branch_id),
                            "toBranch": int(b.target_palace_ref.branch_id),
                            "layer": b.layer,
                            "borrowRuleId": b.borrow_rule_id,
                        }
                        for b in ctx.borrowed_star_facts
                    ),
                    key=_stable_key,
                ),
                "completeness": {
                    "status": ctx.completeness.status,
                    "checked": {
                        name: bool(getattr(ctx.completeness, f"{name}_checked"))
                        for name in (
                            "self", "tam_hop", "opposition", "adjacency", "flank",
                            "transformations", "void", "borrowed_stars", "patterns", "required",
                        )
                    },
                },
            }
            for ctx in _sorted_contexts(context_set)
        ],
    }


def _sorted_contexts(context_set: pc.NatalPalaceContextSet):
    """The contexts in branch order — never in whatever order the builder happened to emit."""
    return sorted(
        context_set.contexts_by_palace_id.values(),
        key=lambda ctx: int(ctx.palace_ref.branch_id),
    )


def _component_palace_states(states) -> dict:
    """§4.E — HAS_MAIN_STAR / VO_CHINH_DIEU for each palace, and the facts behind it."""
    return {
        "states": sorted(
            (
                {
                    "branchId": int(state.palace_ref.branch_id),
                    "palaceId": state.palace_ref.palace_id,
                    "state": state.state,
                    "voChinhDieu": bool(state.vo_chinh_dieu),
                    "mainStarCount": int(state.main_star_count),
                    "residentMainStarFactIds": sorted(state.resident_main_star_fact_ids),
                    "derivationRuleId": state.derivation_rule_id,
                }
                for state in states
            ),
            key=lambda row: row["branchId"],
        )
    }


def _component_patterns(ontology_set: e2.NatalOntologySet) -> dict:
    """§4.F — the Pattern Registry V2 **semantic** hash and every PatternMatch it produced.

    ``manifest.semanticHash`` and not ``manifest.hash``: S2.7 split those two apart precisely so a
    metadata edit could be proved not to change detection, and substituting the metadata hash here
    would undo that split at the snapshot level (mutation M13).
    """
    return {
        "registryV2Id": v2.REGISTRY_V2_ID,
        "registrySemanticHash": ontology_set.manifest.semantic_hash,
        "detectionVersion": ontology_set.detection_version,
        "layerSignature": ontology_set.layer_signature,
        "patternMatches": sorted(
            (
                {
                    "patternId": match.pattern_id,
                    "patternVersion": match.pattern_version,
                    "layerSignature": match.layer_signature,
                    "completeness": match.completeness,
                    "detectionStatus": match.detection_status,
                    "requiredStars": list(match.required_stars),
                    "requiredGeometry": _canonicalise(match.required_geometry),
                    "actualGeometry": _canonicalise(match.actual_geometry),
                    "actualStarFactIds": sorted(match.actual_star_fact_ids),
                    "residentStarFactIds": sorted(match.resident_star_fact_ids),
                    "borrowedStarFactIds": sorted(match.borrowed_star_fact_ids),
                    # Canonicalised and ordered by the module's own total-order key, exactly as the
                    # geometry two lines above and every set in _canonicalise are. A bare sorted()
                    # here compared dict with dict and raised as soon as a match missed two or more
                    # requirements — no snapshot, and therefore no report, for ~10% of charts. The
                    # key covers every semantic field the record carries, so the order is a property
                    # of the content rather than of the order the engine happened to append in.
                    "missingRequirements": sorted(
                        (_canonicalise(requirement) for requirement in match.missing_requirements),
                        key=_stable_key,
                    ),
                    "factIds": sorted(match.fact_ids),
                    "detectionRuleId": match.detection_rule_id,
                    "branches": _branches(match.affected_palace_refs),
                }
                for match in ontology_set.pattern_matches
            ),
            key=lambda row: row["patternId"],
        ),
    }


def _component_star_families(ontology_set: e2.NatalOntologySet) -> dict:
    """§4.F — star families, which are describable and are never a cách."""
    return {
        "starFamilies": sorted(
            (
                {
                    "familyId": fam.family_id,
                    "ontologyType": fam.ontology_type,
                    "structuralRelation": fam.structural_relation,
                    "layerSignature": fam.layer_signature,
                    "memberStarCodes": sorted(fam.member_star_codes),
                    "memberStarFactIds": sorted(fam.member_star_fact_ids),
                    "detectionRuleId": fam.detection_rule_id,
                    "branches": _branches(fam.relevant_palace_refs),
                }
                for fam in ontology_set.star_families
            ),
            key=lambda row: (row["familyId"], row["branches"]),
        )
    }


def _component_descriptive_configurations(ontology_set: e2.NatalOntologySet) -> dict:
    """§4.F — descriptive configurations, by id and geometry rather than by their description."""
    return {
        "descriptiveConfigurations": sorted(
            (
                {
                    "conceptId": cfg.concept_id,
                    "configurationType": cfg.configuration_type,
                    "ontologyType": cfg.ontology_type,
                    "geometry": _canonicalise(cfg.geometry),
                    "layerSignature": cfg.layer_signature,
                    "factIds": sorted(cfg.fact_ids),
                    "detectionRuleId": cfg.detection_rule_id,
                    "targetBranch": (
                        int(cfg.target_palace_ref.branch_id) if cfg.target_palace_ref else None
                    ),
                    "branches": _branches(cfg.palace_refs),
                }
                for cfg in ontology_set.descriptive_configurations
            ),
            key=lambda row: (row["conceptId"], row["branches"]),
        )
    }


def _component_qualifications(qualification_set: ql.PatternQualificationSet) -> dict:
    """§4.G — observed ingredients and what remains unresolved.

    The *effects* are included by rule id and status; the registry holds no executable rule today, so
    this component's job right now is to pin the observation surface. When a doctrine is eventually
    locked, a verified ``QualificationEffect`` changes what the chart means and this hash moves with
    it — which is the behaviour §4.G asks to be built in before there is anything to build it from.
    """
    return {
        "layerSignature": qualification_set.layer_signature,
        "observed": sorted(
            (
                {
                    "patternId": ing.pattern_id,
                    "ingredientType": ing.ingredient_type,
                    "observationStatus": ing.observation_status,
                    "layerSignature": ing.layer_signature,
                    "factIds": sorted(ing.fact_ids),
                    "branches": _branches(ing.palace_refs),
                }
                for ing in qualification_set.observed
            ),
            key=_stable_key,
        ),
        "unresolved": sorted(
            (
                {
                    "patternId": _pattern_of(qualification_set, item.pattern_match_id),
                    "reason": item.reason,
                    "candidateRuleFamily": item.candidate_rule_family,
                    "factIds": sorted(
                        _observed_facts(qualification_set, item.observed_ingredient_id)
                    ),
                }
                for item in qualification_set.unresolved
            ),
            key=_stable_key,
        ),
        "effects": sorted(
            (
                {
                    "ruleId": effect.rule_id,
                    "patternId": _pattern_of(qualification_set, effect.pattern_match_id),
                    "effectType": effect.effect_type,
                    "inputFactIds": sorted(effect.input_fact_ids),
                }
                for effect in qualification_set.effects
            ),
            key=_stable_key,
        ),
        "qualifications": sorted(
            (
                {
                    "patternId": q.pattern_id,
                    "status": q.qualification_status,
                    "accounted": bool(q.accounted),
                    "observedCount": len(q.observed_ingredient_ids),
                    "unresolvedCount": len(q.unresolved_ingredient_ids),
                    "effectCount": len(q.qualification_effect_ids),
                }
                for q in qualification_set.qualifications
            ),
            key=lambda row: row["patternId"],
        ),
    }


def _pattern_of(qualification_set: ql.PatternQualificationSet, pattern_match_id: str) -> str:
    """The concept id behind a snapshot-scoped ``pattern_match_id`` — the content half of an address."""
    for record in qualification_set.qualifications:
        if record.pattern_match_id == pattern_match_id:
            return record.pattern_id
    for ing in qualification_set.observed:
        if ing.pattern_match_id == pattern_match_id:
            return ing.pattern_id
    return ""


def _observed_facts(qualification_set: ql.PatternQualificationSet, ingredient_id: str) -> tuple:
    """The canonical facts behind an observation, so an unresolved row is identified by content."""
    for ing in qualification_set.observed:
        if ing.ingredient_id == ingredient_id:
            return tuple(ing.fact_ids)
    return ()


def bazi_snapshot(chart: dict) -> dict:
    """§4.H / §14 — the Bát Tự state **this report** used, as one addressable object.

    There was no such object before Phase 3C. Bát Tự was computed on the chart and read straight off
    it by whichever section wanted it, so nothing could prove that a Tử Vi claim and a Bát Tự fact in
    the same document came from one calculation. This does not merge the two rulesets — §14 forbids
    that and nothing here touches a Bát Tự rule — it gives them **one calculation identity**.

    Prose is excluded: ``elementBalance.notes`` and the strength verdict's evidence sentences are
    generated from the facts already here, so including them would let a rewording masquerade as a
    change of meaning.
    """
    balance = (chart or {}).get("elementBalance") or {}
    luck = (chart or {}).get("baziLuck") or {}
    verdict = balance.get("dayMasterStrength") or {}
    return {
        "pillars": [
            {
                "label": p.get("label"),
                "canIndex": p.get("canIndex"),
                "chiIndex": p.get("chiIndex"),
            }
            for p in (chart or {}).get("pillars") or []
            if isinstance(p, dict)
        ],
        "dayMaster": balance.get("dayMaster"),
        "tenGods": balance.get("tenGods"),
        "stemTenGods": balance.get("stemTenGods"),
        "tenGodCounts": balance.get("tenGodCounts"),
        "counts": balance.get("counts"),
        "strongest": balance.get("strongest"),
        "weakest": balance.get("weakest"),
        "dayMasterStrength": {
            "verdict": verdict.get("verdict"),
            "state": verdict.get("state"),
            "strengthRuleId": verdict.get("strengthRuleId") or verdict.get("strength_rule_id"),
            "gates": [
                {"gateId": g.get("gateId") or g.get("gate_id"), "passed": bool(g.get("passed"))}
                for g in (verdict.get("gates") or [])
                if isinstance(g, dict)
            ],
        },
        "tenGodStrength": balance.get("tenGodStrength"),
        "elementOccurrenceCount": balance.get("elementOccurrenceCount"),
        "tenGodOccurrenceCount": balance.get("tenGodOccurrenceCount"),
        "luckRun": {
            "layer": luck.get("layer"),
            "forward": bool(luck.get("forward")),
            "startAge": luck.get("startAge"),
            "termName": luck.get("termName"),
            "monthPillar": luck.get("monthPillar"),
            "pillars": [
                {
                    "index": p.get("index"),
                    "canIndex": p.get("canIndex"),
                    "chiIndex": p.get("chiIndex"),
                    "cell": p.get("cell"),
                    "startAge": p.get("startAge"),
                    "endAge": p.get("endAge"),
                }
                for p in (luck.get("pillars") or [])
                if isinstance(p, dict)
            ],
        },
        "rulesets": {
            "tenGods": ten_gods.RULESET_VERSION,
            "strength": strength.RULESET_VERSION,
            "layer": fr_layers.BAZI_LAYER,
        },
    }


def _component_periods(chart: dict) -> dict:
    """§4.I / §15 — every PeriodRef the report can render, on its own declared clock.

    ``label`` and ``spanVi`` are dropped: they are display, and §5 is explicit that a display label
    must not move the semantic identity. What is kept is the clock and the boundaries, which is
    exactly what stops one natal chart with two different decade mappings from sharing an id. The
    two systems stay separate rows — no timeline is merged.
    """
    def _row(ref: pr.PeriodRef) -> dict:
        return {
            "periodId": ref.period_id,
            "system": ref.system,
            "ageSystem": ref.age_system,
            "index": ref.index,
            "startAge": ref.start_age,
            "endAge": ref.end_age,
            "startYearInclusive": ref.start_year_inclusive,
            "endYearInclusive": ref.end_year_inclusive,
        }

    tuvi_rows = [_row(ref) for ref in pr.tuvi_decades(chart)]
    bazi_rows = []
    for pillar in ((chart or {}).get("baziLuck") or {}).get("pillars") or []:
        if isinstance(pillar, dict):
            bazi_rows.append(_row(pr.bazi_luck(chart, pillar)))
    return {
        pr.SYSTEM_TUVI_DECADE: sorted(tuvi_rows, key=lambda row: (row["index"], row["startAge"])),
        pr.SYSTEM_BAZI_LUCK_PILLAR: sorted(
            bazi_rows, key=lambda row: (row["index"], row["startAge"])
        ),
    }


# --- Provenance -------------------------------------------------------------------------------------
#
# Everything here is *evidence*: which book, which edition, which page, how well reviewed. §6 is the
# reason it is a separate hash. A star stays at Mão whether or not anybody has written down the page
# it is on, and a snapshot that changed because a page number was filled in would make the identity
# useless for the one job it has.


def _provenance_state() -> dict:
    """The source-evidence state, as three independent registries."""
    return {
        "source_registry": {
            "registryId": src.REGISTRY_ID,
            "registryVersion": src.REGISTRY_VERSION,
            "summary": src.summary(),
            "factSources": dict(canon.FACT_SOURCES),
        },
        "pattern_source_evidence": {
            "registryV2Id": v2.REGISTRY_V2_ID,
            # The registry's *metadata* hash belongs here and nowhere else: it moves when a note,
            # a display name or a source id moves, which is a provenance event, not a semantic one.
            "registryMetadataHash": v2.MANIFEST.hash,
            "v1RegistryId": f"{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}",
            "v1RegistryHash": pt.REGISTRY_MANIFEST.hash,
        },
        "relation_source_registry": {
            "registryVersion": relations.REGISTRY_VERSION,
            "registryHash": relations.registry_hash(),
        },
    }


# --- The aggregate ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class UnifiedSemanticSnapshot:
    """One semantic state, one identity — and the layers that produced it, bound to that identity.

    §17 asked whether a layered Natal → Period → Annual chain would be cleaner. It would not, and the
    reason is specific to this engine rather than a matter of taste: a reading casts **one** lưu niên
    (the viewing year) and renders every decade from a single board, so a three-object chain would
    manufacture eighty-odd snapshot objects per report that no consumer ever asks for, and each extra
    identity is another thing that can be quoted in the wrong place. The layering that matters is
    kept and made *visible* instead — ``layer_map`` says which component is natal, which is
    period-scoped and which is annual, and ``input_identity`` carries the viewing year so the two
    annual states of one birth can never collide. One object, explicit layers.
    """

    schema_id: str
    schema_version: int
    ruleset_id: str
    ruleset_version: str
    identity_policy_version: str

    input_identity: dict
    component_hashes: dict
    semantic_snapshot_id: str

    provenance_components: dict
    provenance_hash: str

    report_build_components: dict
    report_build_id: str

    #: ``canon.report_snapshot``'s id, unchanged in meaning and value. §18: published, never
    #: redefined, so an external consumer holding it still resolves.
    legacy_snapshot_id: str

    #: The layers themselves, rebound to :attr:`semantic_snapshot_id`. Consumers read these rather
    #: than recomputing — §10 and §11.
    canonical_facts: dict = field(repr=False, default_factory=dict)
    foundation_context: Any = field(repr=False, default=None)
    palace_context_set: Any = field(repr=False, default=None)
    palace_main_star_states: tuple = field(repr=False, default=())
    ontology_set: Any = field(repr=False, default=None)
    qualification_set: Any = field(repr=False, default=None)
    bazi: dict = field(repr=False, default_factory=dict)
    period_refs: dict = field(repr=False, default_factory=dict)

    @property
    def layer_map(self) -> dict:
        """Which components belong to which temporal layer — §17's layering, without the objects."""
        return dict(LAYER_MAP)

    def identity(self) -> dict:
        """The small block every consumer publishes. An identity, never a payload."""
        return {
            "schemaId": self.schema_id,
            "snapshotSchemaVersion": self.schema_version,
            "semanticSnapshotId": self.semantic_snapshot_id,
            "provenanceHash": self.provenance_hash,
            "reportBuildId": self.report_build_id,
            "legacySnapshotId": self.legacy_snapshot_id,
            "componentHashes": dict(self.component_hashes),
            "identityPolicyVersion": self.identity_policy_version,
        }

    def to_dict(self) -> dict:
        return {
            **self.identity(),
            "rulesetId": self.ruleset_id,
            "rulesetVersion": self.ruleset_version,
            "inputIdentity": dict(self.input_identity),
            "provenanceComponents": dict(self.provenance_components),
            "reportBuildComponents": dict(self.report_build_components),
            "layerMap": self.layer_map,
        }


#: §17's layering, stated rather than built. ``NATAL`` components depend only on the birth data;
#: ``PERIOD`` ones additionally on the decade mapping; ``ANNUAL`` ones on the viewing year.
LAYER_MAP = {
    "NATAL": (
        "input_identity", "foundation", "palace_contexts", "palace_states",
        "patterns", "star_families", "descriptive_configurations", "qualifications", "bazi",
    ),
    "PERIOD": ("periods",),
    #: ``chart_facts`` spans all three: it carries natal, DECADE- and ANNUAL-layer facts, each
    #: tagged with its own layer in the fact id. That is why the viewing year has to be in
    #: ``input_identity`` — the annual facts inside this component move with it.
    "ANNUAL": ("chart_facts",),
}


def _build_layers(chart: dict, snapshot_id: str) -> dict:
    """Compute every layer once, at one identity. The calculator producing the snapshot (§11)."""
    facts = canon.canonical_facts(chart, None, all_periods=True)
    context_set = pc.natal_palace_contexts(chart, snapshot_id)
    ontology_set = e2.natal_ontology_set(chart, context_set, facts["index"], snapshot_id)
    return {
        "facts": facts,
        "foundation": foundation.natal_foundation_context(chart, snapshot_id),
        "contexts": context_set,
        "states": ps.natal_main_star_states(context_set, facts["index"]),
        "ontology": ontology_set,
        "qualification": ql.natal_qualification_set(chart, ontology_set),
        "bazi": bazi_snapshot(chart),
        "periods": _component_periods(chart),
    }


def _components(built: dict, chart: dict, identity: str = "") -> dict:
    """The eleven semantic components of one built state, in policy order.

    ``identity`` is the id the layers were built at, and it is scrubbed out of every value — see
    :func:`_scrub`. The result is therefore identical whichever identity the layers carry, which is
    what makes deriving the identity from them well-founded rather than circular.
    """
    components = {
        "input_identity": _component_input_identity(chart),
        "chart_facts": _component_chart_facts(built["facts"]),
        "foundation": _component_foundation(built["foundation"]),
        "palace_contexts": _component_palace_contexts(built["contexts"]),
        "palace_states": _component_palace_states(built["states"]),
        "patterns": _component_patterns(built["ontology"]),
        "star_families": _component_star_families(built["ontology"]),
        "descriptive_configurations": _component_descriptive_configurations(built["ontology"]),
        "qualifications": _component_qualifications(built["qualification"]),
        "bazi": built["bazi"],
        "periods": built["periods"],
    }
    return {name: _scrub(body, identity) for name, body in components.items()}


def component_hashes(components: dict) -> dict:
    return {name: digest(components[name]) for name in SEMANTIC_COMPONENTS}


def _semantic_id(hashes: dict, ruleset_id: str, ruleset_version: str) -> str:
    """§9 — the id is a hash *of the component hashes*, plus schema and ruleset identity.

    Deriving it this way rather than from one giant blob is what turns "the snapshot changed" into
    "the foundation component changed": the same comparison that detects a difference also localises
    it, with no extra bookkeeping.
    """
    return digest(
        {
            "schemaId": SCHEMA_ID,
            "schemaVersion": SCHEMA_VERSION,
            "identityPolicyVersion": IDENTITY_POLICY_VERSION,
            "rulesetId": ruleset_id,
            "rulesetVersion": ruleset_version,
            "components": {name: hashes[name] for name in SEMANTIC_COMPONENTS},
        }
    )


_CACHE: "dict[str, UnifiedSemanticSnapshot]" = {}
_CACHE_LOCK = threading.Lock()
_CACHE_MAX = 64


def _cache_key(chart: dict) -> str:
    """Everything that can change a snapshot, so a cached one can never be the wrong one."""
    return digest(
        {
            "input": _component_input_identity(chart),
            "schema": (SCHEMA_ID, SCHEMA_VERSION, IDENTITY_POLICY_VERSION),
            "ruleset": (synthesis.RULESET_ID, synthesis.RULESET_VERSION),
            "registries": (
                relations.REGISTRY_VERSION, relations.registry_hash(),
                v2.MANIFEST.semantic_hash, v2.MANIFEST.hash,
                pt.REGISTRY_MANIFEST.hash, ql.REGISTRY_VERSION,
            ),
            "composition": (
                REPORT_COMPOSITION_VERSION, NARRATIVE_POLICY_VERSION, CLAIM_RENDERER_VERSION,
                _cr.registry_hash(),
            ),
            "sources": digest(_provenance_state()),
        }
    )


def build(chart: dict, *, verify_binding: bool = False) -> UnifiedSemanticSnapshot:
    """The one snapshot for one chart. Every consumer calls this and nothing else (§10).

    Two passes, and the second one is not waste. The layers take the identity as an *input* — they
    stamp it onto every record they emit — so the identity cannot be derived from layers that
    already carry it without either a circular hash or a lie. Pass one builds at
    :data:`PENDING_IDENTITY` and derives the id from components with every identity key stripped;
    pass two rebuilds at the real id so **no record anywhere carries a placeholder or a stale
    reference** (§13). ``verify_binding`` re-derives the components from the bound layers and
    asserts they are identical — proof that the id is genuinely not an input to itself. It is off by
    default only because it doubles an already-cached cost; the acceptance suite turns it on.
    """
    key = _cache_key(chart)
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
    if hit is not None:
        return hit

    pending = _build_layers(chart, PENDING_IDENTITY)
    components = _components(pending, chart, PENDING_IDENTITY)
    hashes = component_hashes(components)
    semantic_id = _semantic_id(hashes, synthesis.RULESET_ID, synthesis.RULESET_VERSION)

    bound = _build_layers(chart, semantic_id)
    if verify_binding:
        rebound = component_hashes(_components(bound, chart, semantic_id))
        if rebound != hashes:
            moved = [n for n in SEMANTIC_COMPONENTS if rebound[n] != hashes[n]]
            raise SnapshotError(
                "semantic_snapshot_id là đầu vào của chính nó: component "
                f"{moved} đổi hash khi gắn identity. Khóa identity phải bị loại khỏi mọi hash."
            )

    prov_components = _provenance_state()
    prov_hash = digest(
        {
            "identityPolicyVersion": IDENTITY_POLICY_VERSION,
            "components": {name: digest(prov_components[name]) for name in PROVENANCE_COMPONENTS},
        }
    )
    build_components = {
        "semanticSnapshotId": semantic_id,
        "provenanceHash": prov_hash,
        "reportCompositionVersion": REPORT_COMPOSITION_VERSION,
        "narrativePolicyVersion": NARRATIVE_POLICY_VERSION,
        "claimRendererVersion": CLAIM_RENDERER_VERSION,
    }
    # No timestamp, no locale, no PDF metadata: §20. The same logical build is the same id.
    #
    # The keys are deliberately *not* the published ones. ``_canonicalise`` strips
    # :data:`IDENTITY_KEYS` at every depth — which is exactly right when hashing semantic content,
    # and exactly wrong here, where the two identities *are* the content being combined. Hashing
    # ``build_components`` directly silently dropped both of them and produced one report_build_id
    # for every chart in the corpus.
    build_id = digest(
        {
            "semantic": semantic_id,
            "provenance": prov_hash,
            "composition": REPORT_COMPOSITION_VERSION,
            "compositionRegistry": _cr.registry_hash(),
            "narrative": NARRATIVE_POLICY_VERSION,
            "claimRenderer": CLAIM_RENDERER_VERSION,
        }
    )

    snapshot = UnifiedSemanticSnapshot(
        schema_id=SCHEMA_ID,
        schema_version=SCHEMA_VERSION,
        ruleset_id=synthesis.RULESET_ID,
        ruleset_version=synthesis.RULESET_VERSION,
        identity_policy_version=IDENTITY_POLICY_VERSION,
        input_identity=components["input_identity"],
        component_hashes=hashes,
        semantic_snapshot_id=semantic_id,
        provenance_components={
            name: digest(prov_components[name]) for name in PROVENANCE_COMPONENTS
        },
        provenance_hash=prov_hash,
        report_build_components=build_components,
        report_build_id=build_id,
        legacy_snapshot_id=canon.report_snapshot(chart)["snapshotId"],
        canonical_facts=bound["facts"],
        foundation_context=bound["foundation"],
        palace_context_set=bound["contexts"],
        palace_main_star_states=tuple(bound["states"]),
        ontology_set=bound["ontology"],
        qualification_set=bound["qualification"],
        bazi=bound["bazi"],
        period_refs=bound["periods"],
    )

    with _CACHE_LOCK:
        if len(_CACHE) >= _CACHE_MAX:
            _CACHE.clear()
        _CACHE[key] = snapshot
    return snapshot


def clear_cache() -> None:
    """Drop the memoised snapshots. For tests that mutate a registry in place."""
    with _CACHE_LOCK:
        _CACHE.clear()


# --- The consumer-facing helpers ---------------------------------------------------------------------


def identity(chart: dict) -> dict:
    """The identity block for one chart — what every consumer stamps on its output."""
    return build(chart).identity()


def semantic_snapshot_id(chart: dict) -> str:
    return build(chart).semantic_snapshot_id


def provenance_hash(chart: dict) -> str:
    return build(chart).provenance_hash


def report_build_id(chart: dict) -> str:
    return build(chart).report_build_id


def assert_same_snapshot(left: str, right: str, what: str = "") -> None:
    """§26 — two things that must be the same semantic universe. Hard fail, never a warning."""
    if not left or not right or str(left) != str(right):
        raise StaleSnapshotReference(
            f"{what or 'hai đối tượng'} không cùng một semantic snapshot: "
            f"{left!r} ≠ {right!r}. Một bản ghi dựng cho snapshot này không được dùng lại cho "
            "snapshot khác."
        )


def assert_bound(record: Any, snapshot: "UnifiedSemanticSnapshot | str", what: str = "") -> None:
    """Raise unless ``record`` was built for ``snapshot``. §12 and §13's invariant, executable.

    A record declares its binding one of two ways, and both are honoured because both are real:
    most sets carry an explicit ``snapshot_id``, while a :class:`~fate_reader.patterns.PatternMatch`
    carries it only inside its scoped address (``pattern_match:<snapshot>:<layer>:<concept>``).
    Reading just the attribute would have made every PatternMatch look unbound — which fails in the
    safe direction, but so loudly and so wrongly that the check would have been deleted rather than
    fixed.
    """
    expected = (
        snapshot.semantic_snapshot_id
        if isinstance(snapshot, UnifiedSemanticSnapshot) else str(snapshot)
    )
    if isinstance(record, dict):
        actual = record.get("snapshotId") or record.get("semanticSnapshotId") or ""
        scoped = [str(record.get(name, "")) for name in _SCOPED_ID_ATTRS]
    else:
        actual = getattr(record, "snapshot_id", "") or ""
        scoped = [str(getattr(record, name, "") or "") for name in _SCOPED_ID_ATTRS]
    if not actual:
        for address in scoped:
            if address and expected and f":{expected}:" in address:
                return
        if any(scoped) and expected:
            raise StaleSnapshotReference(
                f"{what or type(record).__name__} mang địa chỉ {next(a for a in scoped if a)!r}, "
                f"không thuộc semantic snapshot {expected!r}."
            )
    assert_same_snapshot(str(actual), expected, what or type(record).__name__)


#: Where a record keeps its snapshot-scoped address when it has no ``snapshot_id`` of its own.
_SCOPED_ID_ATTRS = (
    "pattern_match_id", "star_family_match_id", "configuration_id", "palace_state_id",
    "context_id", "ingredient_id", "qualification_id", "fact_id",
)


def identity_policy() -> dict:
    """Exactly which fields sit in which identity — §7's "define the fields", as data.

    Published so a reviewer can check the policy against the code without reading the code, and so a
    future phase that moves a field between identities has to move it *here* too.
    """
    return {
        "schemaId": SCHEMA_ID,
        "snapshotSchemaVersion": SCHEMA_VERSION,
        "schemaStatus": SCHEMA_STATUS,
        "identityPolicyVersion": IDENTITY_POLICY_VERSION,
        "identities": {
            "semantic_snapshot_id": {
                "means": "what the chart and its calculation MEAN",
                "components": list(SEMANTIC_COMPONENTS),
                "alsoIncludes": [
                    "schemaId", "snapshotSchemaVersion", "identityPolicyVersion",
                    "rulesetId", "rulesetVersion",
                ],
                "excludes": [
                    "source ids, status, edition, page and authority (→ provenance_hash)",
                    "registry V2 metadata hash (→ provenance_hash)",
                    "display names, labelVi/spanVi/participantsVi and any prose",
                    "audit notes, debug fields, reportability display labels",
                    "report composition, narrative policy and claim renderer versions",
                    "timestamps, PDF metadata, locale",
                ],
            },
            "provenance_hash": {
                "means": "what EVIDENCE supports the semantic state",
                "components": list(PROVENANCE_COMPONENTS),
                "excludes": ["anything the calculation computes"],
            },
            "report_build_id": {
                "means": "the exact report build",
                "components": [
                    "semanticSnapshotId", "provenanceHash", "reportCompositionVersion",
                    "narrativePolicyVersion", "claimRendererVersion",
                ],
                "excludes": ["PDF creation timestamp", "any wall-clock time", "random ids"],
            },
        },
        "canonicalisation": {
            "keyOrdering": "sort_keys at every level",
            "enums": "declared value, never repr",
            "sets": "sorted by canonical form, never iteration order",
            "floats": f"rounded to {FLOAT_PRECISION} dp, -0.0 collapsed, nan/inf refused",
            "identityKeysStripped": sorted(IDENTITY_KEYS),
            "timestamps": "refused — no field of any component carries one",
        },
        "layerMap": dict(LAYER_MAP),
    }


def migration_map() -> dict:
    """§18 — what replaced what, and what an old field still means. No silent redefinition."""
    return {
        "policy": "B — semantic_snapshot_id introduced; legacy snapshot_id kept and deprecated",
        "fields": [
            {
                "legacy": "provenance.snapshotId",
                "replacement": "provenance.semanticSnapshotId",
                "status": "DEPRECATED",
                "meaningChanged": False,
                "note": (
                    "Unchanged in value and meaning: canonical facts + ruleset + relation registry "
                    "+ source registry. Still published as legacySnapshotId. It is deprecated "
                    "because it mixed evidence into identity (the source registry is inside it) and "
                    "because seven deterministic layers were absent from it."
                ),
            },
            {
                "legacy": "canon.snapshot_cache_key",
                "replacement": "report_build_id",
                "status": "SUPERSEDED_FOR_RENDERED_OUTPUT",
                "meaningChanged": False,
                "note": (
                    "Still correct for semantic caches. A rendered reading additionally depends on "
                    "composition and narrative policy, which that key never carried."
                ),
            },
            {
                "legacy": "(none)",
                "replacement": "provenance.provenanceHash",
                "status": "NEW",
                "meaningChanged": False,
                "note": "Source evidence had no identity of its own; it was folded into snapshotId.",
            },
            {
                "legacy": "(none)",
                "replacement": "bazi_snapshot()",
                "status": "NEW",
                "meaningChanged": False,
                "note": (
                    "Bát Tự had no snapshot object at all — §14. Its facts are unchanged; they now "
                    "have one addressable identity shared with the Tử Vi side."
                ),
            },
        ],
    }
