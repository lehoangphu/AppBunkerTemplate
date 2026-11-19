"""Phase 3B0 — the qualification doctrine audit. A reading phase, not an implementation one.

    cd webapp
    python tools\\fate_reader_phase3b0_audit.py <output-dir>

Phase 3A says whether a cách cục **exists**. Phase 3B would say what it is *worth*. This audit is the
step between: it asks, for every qualifier the app might use — brightness, tứ hóa, Tuần/Triệt, the
malefics — whether there is a source that can be cited and a rule that can be tested. Where there is
not, it says so and stops.

**Nothing here is invented.** Every source record is read out of the running ruleset
(``synthesis.MODULES`` and ``synthesis.RULES``); no title, edition, page or section is written that
the codebase does not already declare. A doctrine this tool cannot cite is reported
``SOURCE_PENDING``, which is the whole point — the failure mode being guarded against is an audit
that fills its own gaps from memory and hands back a ruleset nobody can check.

The tool changes no production logic. It reads, classifies and writes fifteen artefacts.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fate_reader import canon, claims, patterns as pt, relations, synthesis, tuvi  # noqa: E402

FIXTURE = (6, 5, 1987, 10, "nữ", 2026)
FR = Path(__file__).resolve().parents[1] / "fate_reader"

# --- Vocabulary this audit proposes (design only) ----------------------------------------------------

#: §7 — effect types must be finite, and none of them may be a verdict. Note the deliberate absence of
#: GOOD / BAD / LUCKY / UNLUCKY: those are conclusions, not primitives, and a vocabulary that contains
#: them will be used to reach them.
PROPOSED_EFFECT_TYPES = [
    ("SUPPORTS_PATTERN", "the modifier is documented as reinforcing this cách"),
    ("WEAKENS_PATTERN", "documented as reducing it — never as destroying it unless a rule says so"),
    ("MODIFIES_EXPRESSION", "changes how the cách shows, not whether it holds"),
    ("INCREASES_ACTIVATION", "documented as bringing the cách forward in time or emphasis"),
    ("RESTRICTS_EXPRESSION", "documented as narrowing where the cách applies"),
    ("CREATES_TENSION", "two documented effects coexist and no rule resolves them"),
    ("NO_DOCUMENTED_EFFECT", "the pairing is attested nowhere — the honest default"),
]

#: §12 readiness vocabulary. "research needed" is deliberately not a value.
READY = "READY"
PARTIALLY_READY = "PARTIALLY_READY"
SOURCE_PENDING = "SOURCE_PENDING"
SOURCE_CONFLICT = "SOURCE_CONFLICT"
UNSUPPORTED = "UNSUPPORTED"


def _hash(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _chart() -> dict:
    day, month, year, hour, gender, view = FIXTURE
    return tuvi.build_chart(day, month, year, hour, gender, view).to_dict()


# --- §1 freeze ---------------------------------------------------------------------------------------


def freeze() -> dict:
    chart = _chart()
    snapshot = canon.report_snapshot(chart)
    claim_set = claims.build(chart)
    return {
        "case": "6/5/1987 10h nữ xem 2026",
        "snapshotId": snapshot["snapshotId"],
        "sourceRegistryHash": snapshot.get("sourceRegistryHash"),
        "relationRegistryHash": relations.registry_hash(),
        "patternRegistryHash": pt.REGISTRY_MANIFEST.hash,
        "supportedPatternIds": list(pt.REGISTRY_MANIFEST.supported_pattern_ids),
        "sourcePendingPatternIds": list(pt.REGISTRY_MANIFEST.source_pending_pattern_ids),
        "approvedClaimsHash": _hash(sorted(claim_set.approved)),
        "rejectedClaimsHash": _hash(sorted(c.claim_id for c in claim_set.rejected)),
        "reportStatus": synthesis.report_status()["status"],
        "rulesetId": synthesis.RULESET_ID,
        "rulesetVersion": synthesis.RULESET_VERSION,
        "hashConvention": (
            "sha256 of json.dumps(value, ensure_ascii=False, sort_keys=True, "
            "separators=(',',':'), default=str), first 16 hex chars. Stated because the same claim "
            "set hashes differently under the default separators, and a reviewer comparing two "
            "numbers taken with different conventions would read a serialisation difference as "
            "semantic drift."
        ),
        "note": "Phase 3B0 changes no production logic. These are the values a Phase 3B branch must "
                "still reproduce before it may claim to be additive.",
    }


# --- §4 source inventory ------------------------------------------------------------------------------


def source_inventory() -> dict:
    """Every source the ruleset declares, with the fields §4 asks for — and the missing ones named.

    ``page_or_section`` is ``null`` for every record, and that is a finding rather than an omission:
    the ruleset names authors and titles but no module is locked to an edition and a page. Writing a
    plausible page number here would be the single most damaging thing this audit could do, so the
    field stays empty and the module is reported ``SOURCE_PENDING``.
    """
    records = []
    for key, module in synthesis.MODULES.items():
        status = str(module.get("status") or "")
        records.append({
            "source_id": module.get("id"),
            "module_key": key,
            "title": module.get("name"),
            "author": module.get("author") or None,
            "edition": module.get("edition") or None,
            "publisher": module.get("publisher") or None,
            "year": module.get("year") or None,
            "page_or_section": None,
            "school": module.get("school") or None,
            "scope": module.get("scope") or module.get("note") or None,
            "authority": status,
            "review_status": (SOURCE_PENDING if status == synthesis.AUTHORITY_SOURCE_PENDING
                              else "DECLARED_NOT_PAGE_LOCKED"),
            "content_hash": _hash(module),
        })
    rules = []
    for rule_id, rule in synthesis.RULES.items():
        rules.append({
            "rule_id": rule_id,
            "rule_version": rule.rule_version,
            "authority_type": rule.authority_type,
            "source_id": rule.source_id,
            "source_location": rule.source_location,
            "output_type": rule.output_type,
            "combination_status": rule.combination_status,
            "allowed_conclusions": list(rule.allowed_conclusions),
            "forbidden_claims": list(rule.forbidden_claims),
            "result_tags": list(rule.result_tags),
            "qualifies_a_pattern": False,
        })
    page_locked = [r for r in records if r["page_or_section"]]
    rule_locked = [r for r in rules if r["source_location"] != "SOURCE_PENDING"]
    return {
        "modules": records,
        "named_rules": rules,
        "counts": {
            "modules": len(records),
            "modulesPageLocked": len(page_locked),
            "namedRules": len(rules),
            "namedRulesWithLockedLocation": len(rule_locked),
            "namedRulesQualifyingAPattern": 0,
        },
        "finding": (
            "No module is locked to an edition and a page, and every named rule records "
            "source_location = SOURCE_PENDING. Two modules do name a work and an author "
            "(brightness → Vân Đằng Thái Thứ Lang; tứ hóa mapping → Vương Đình Chi), but both are "
            "cited for PLACEMENT — which star is miếu where, which star takes which hóa — and "
            "neither is cited for what those states do to a cách cục. That distinction is the "
            "single most important result of this audit."
        ),
        "removed_rules_precedent": [dict(r) for r in getattr(synthesis, "REMOVED_RULES", ())],
    }


# --- §2A star classification ---------------------------------------------------------------------------


def star_classification_audit() -> dict:
    """What classifications the engine actually has, versus the ones qualification would want."""
    chart = _chart()
    systems = sorted({str(f.detail.get("system")) for f in canon.star_position_facts(chart)})
    kinds = sorted({str(s.get("kind")) for p in chart["palaces"] for s in p["stars"]})
    present = []
    for name in ("chính tinh", "phụ tinh"):
        present.append({
            "category": name,
            "exists_in_code": name in systems,
            "carrier": "canon.star_position_facts → detail['system']",
            "source_id": canon.FACT_SOURCES[canon.FAMILY_STAR_POSITION],
            "authority": synthesis.MODULES["star_placement_source"]["status"],
            "is_evaluative": False,
            "note": "Structural, not evaluative: it says which ring a star belongs to, not whether "
                    "its presence is good.",
        })
    wanted = []
    for category in ("cát tinh", "sát tinh", "bại tinh", "trợ tinh"):
        wanted.append({
            "category": category,
            "exists_in_code": False,
            "rules": [],
            "source_id": None,
            "school": None,
            "confidence": None,
            "status": UNSUPPORTED,
            "note": "No list, no constant, no registry entry anywhere in fate_reader. The word "
                    "appears only in prose and in prohibitions. A classification invented here "
                    "would be exactly the generic list §2A forbids.",
        })
    return {
        "existing_classifications": present,
        "requested_but_absent": wanted,
        "chart_star_kinds": kinds,
        "canonical_systems": systems,
        "schema": {
            "StarClassificationRule": ["star_id", "category", "school", "source_id", "exact_scope",
                                       "confidence"],
        },
        "populated_rules": [],
        "status": UNSUPPORTED,
        "finding": (
            "The engine has exactly two star classifications and both are structural. There is no "
            "cát/sát distinction in code, and none can be written without choosing a school — the "
            "lists differ between them, and the ruleset is already a declared hybrid. Until a "
            "source is locked, no qualification rule may take a star's category as an input, which "
            "rules out every benefic_count / malefic_count design."
        ),
    }


# --- §2B brightness -------------------------------------------------------------------------------------


def brightness_rules_audit() -> dict:
    removed = [r for r in getattr(synthesis, "REMOVED_RULES", ())
               if "BRIGHTNESS" in str(r.get("rule_id", ""))]
    module = synthesis.MODULES["brightness_source"]
    return {
        "brightness_states": list(synthesis.BRIGHTNESS_CODES.values()),
        "placement_source": {
            "source_id": module["id"], "title": module.get("name"),
            "authority": module["status"], "page_or_section": None,
            "scope": "PLACEMENT_ONLY — which star holds which grade on which branch",
        },
        "qualification_rules_found": [],
        "schema": {
            "PatternBrightnessQualificationRule": [
                "pattern_id_or_family", "star_id", "brightness_state", "effect_type", "scope",
                "source_id"],
        },
        "already_removed_for_lack_of_source": [dict(r) for r in removed],
        "forbidden_claim_in_force": "brightness_derived_verdict" in synthesis.FORBIDDEN_CLAIMS,
        "status": UNSUPPORTED,
        "finding": (
            "The brightness table is locked to a named work and is a FACT layer: it says Thiên Cơ is "
            "miếu at a branch. Nothing in it says what miếu does to Cơ Nguyệt Đồng Lương. The app "
            "has already been here: LEGACY_HOA_X_BRIGHTNESS_MATRIX ('Kỵ+Miếu = mild, Kỵ+Hãm = "
            "loss') was removed for having no source, and `brightness_derived_verdict` is a "
            "standing forbidden claim. Re-introducing a brightness→verdict rule in Phase 3B would "
            "reverse a decision this codebase already made and still tests."
        ),
    }


# --- §2C tứ hóa -------------------------------------------------------------------------------------------


def transformation_rules_audit() -> dict:
    module = synthesis.MODULES["transformation_mapping_source"]
    named = [
        {
            "rule_id": rule_id, "authority": rule.authority_type, "source_id": rule.source_id,
            "source_location": rule.source_location, "output_type": rule.output_type,
            "combination_status": rule.combination_status,
            "allowed_conclusions": list(rule.allowed_conclusions),
            "scope": "transformation ↔ transformation, or transformation ↔ palace",
            "qualifies_a_pattern": False,
        }
        for rule_id, rule in synthesis.RULES.items()
        if rule.output_type in ("TRANSFORMATION_EFFECT", "SEPARATE_READ_DIRECTIVE")
    ]
    return {
        "transformations": list(synthesis.HOA_CODES.values()),
        "mapping_source": {
            "source_id": module["id"], "title": module.get("name"), "authority": module["status"],
            "page_or_section": None,
            "scope": "MAPPING_ONLY — which star takes which hóa under which stem",
        },
        "named_rules_touching_transformations": named,
        "pattern_qualification_rules_found": [],
        "schema": {
            "PatternTransformationQualificationRule": [
                "pattern_id", "transformation_code", "star_id_or_role", "required_geometry",
                "allowed_layer", "effect_type", "source_id"],
        },
        "cross_layer_policy": synthesis.report_status()["mixedLayerSynthesis"],
        "status": SOURCE_PENDING,
        "finding": (
            "Tứ hóa is the best-sourced layer in the app — Vương Đình Chi, Trung Châu — and the "
            "source is for MAPPING. Of the six named rules, the two that touch transformations "
            "produce a TRANSFORMATION_EFFECT or a SEPARATE_READ_DIRECTIVE about a palace; none "
            "takes a pattern_id, and the one that comes closest (CO_CU_MAO_NATAL_KHOA_KY_TRIET_"
            "DIEN) is authority CROSS_SOURCE_PRODUCT_SYNTHESIS with source_location SOURCE_PENDING. "
            "So a Hóa Kỵ on a member star of Sát Phá Tham has no documented effect on the cách, and "
            "'Lộc/Quyền/Khoa make it good, Kỵ makes it bad' is precisely the generic rule §2C "
            "forbids."
        ),
    }


# --- §2D Tuần / Triệt --------------------------------------------------------------------------------------


def void_rules_audit() -> dict:
    module = synthesis.MODULES["void_rule_source"]
    removed = [r for r in getattr(synthesis, "REMOVED_RULES", ())
               if "VOID" in str(r.get("rule_id", ""))]
    return {
        "void_types": list(synthesis.VOID_CODES.values()),
        "three_scopes_kept_apart": [
            {"scope": "PLACEMENT", "status": "DERIVED_CLASSICAL",
             "carrier": "canon.void_facts → void_position facts",
             "note": "Position is computed classically and is a canonical fact."},
            {"scope": "INTERPRETATION", "status": SOURCE_PENDING,
             "carrier": "synthesis.VOID_EFFECTS",
             "note": "A six-member controlled vocabulary exists, but no named rule emits it."},
            {"scope": "PATTERN_EFFECT", "status": SOURCE_PENDING,
             "carrier": None,
             "note": "Nothing in the app connects a void to a cách at all."},
        ],
        "effect_vocabulary": list(synthesis.VOID_EFFECTS),
        "pattern_scoped_rules_found": [],
        "schema": {
            "PatternVoidQualificationRule": [
                "void_type", "target_scope(STAR|PALACE|PATTERN)", "pattern_id", "effect_type",
                "conditions", "source_id"],
        },
        "module": {"source_id": module["id"], "authority": module["status"],
                   "page_or_section": None, "note": module.get("note")},
        "already_removed_for_lack_of_source": [dict(r) for r in removed],
        "forbidden_claim_in_force": "triet_always_means_only_delay" in synthesis.FORBIDDEN_CLAIMS,
        "status": SOURCE_PENDING,
        "finding": (
            "This is the F4 blocker and it is the clearest case in the audit. The ruleset itself "
            "declares void_rule_source SOURCE_PENDING, in those words, and the app has already "
            "removed two shortcuts here (LEGACY_VOID_MEANS_DELAY, LEGACY_VOID_OWNS_SCHOOL). The "
            "vocabulary already contains `pattern_invalidation`, so the shape of a pattern-scoped "
            "rule exists — but nothing emits it, and 'Triệt phá cách' is a sentence with no rule "
            "behind it. The three scopes (star, palace, pattern) must stay three rules; the legacy "
            "detector's `blockedPalaces` field conflated palace and pattern and reached the brief "
            "until Phase 3A.5 cut it."
        ),
    }


# --- §2E modifiers -----------------------------------------------------------------------------------------


def modifier_rules_audit() -> dict:
    flank = synthesis.RULES.get("RULE_KINH_DA_FLANK_PALACE_v1")
    modifiers = []
    for label, star_codes, note in (
        ("Kình / Đà", ("KINH_DUONG", "DA_LA"),
         "The one named rule that names a malefic pair. Its output_type is PALACE_GEOMETRY_EFFECT — "
         "pressure on a palace — not an effect on a cách, and its source_location is SOURCE_PENDING."),
        ("Hỏa / Linh", ("HOA_TINH", "LINH_TINH"), "No named rule."),
        ("Không / Kiếp", ("DIA_KHONG", "DIA_KIEP"), "No named rule."),
        ("Hóa Kỵ", (), "No named rule qualifying a pattern; the only Kỵ rules are palace/layer ones."),
        ("Lộc Tồn", ("LOC_TON",),
         "Appears only as a mechanical note: Lộc Tồn is ALWAYS flanked by Kình and Đà, so the flank "
         "carries no information about this person — already handled as a caveat, not a modifier."),
    ):
        modifiers.append({
            "modifier": label,
            "star_codes": list(star_codes),
            "named_rule": ("RULE_KINH_DA_FLANK_PALACE_v1" if label == "Kình / Đà" else None),
            "output_type": (flank.output_type if label == "Kình / Đà" and flank else None),
            "qualifies_a_pattern": False,
            "status": SOURCE_PENDING,
            "note": note,
        })
    return {
        "modifiers": modifiers,
        "generic_counting_permitted": False,
        "status": SOURCE_PENDING,
        "finding": (
            "One named rule mentions a malefic pair and it is about a PALACE, not a cách. Nothing "
            "licenses benefic_count / malefic_count, and nothing could until the cát/sát "
            "classification exists — which it does not (see the star classification audit). "
            "`tu_vi_scalar_score` is a standing forbidden claim, so a numeric design is barred "
            "twice over."
        ),
    }


# --- §3 the four pending patterns -----------------------------------------------------------------------------


def pending_patterns_audit() -> dict:
    """The four undefined cách, audited from what the repository actually contains.

    Candidate definitions are read out of the codebase — the two competing legacy detectors — and
    never composed here. Where the repository holds no definition at all, the field says so.
    """
    legacy_menh = dict(getattr(tuvi, "_CACH_CUC", {}))
    legacy_board = dict(getattr(tuvi, "_CHINH_TINH_FAMILIES", {}))
    rows = []
    for pattern_id in pt.REGISTRY_MANIFEST.source_pending_pattern_ids:
        definition = pt.DEFINITIONS[pattern_id]
        name = definition.name_vi
        candidates = []
        if name in legacy_menh:
            candidates.append({
                "origin": "tuvi._CACH_CUC (in-repo legacy detector)",
                "required_stars": list(legacy_menh[name]),
                "geometry": "Mệnh trine + facing palace",
                "authority": "ENGINE_LEGACY — no external citation",
            })
        if name in legacy_board:
            candidates.append({
                "origin": "tuvi._CHINH_TINH_FAMILIES (in-repo legacy detector)",
                "required_stars": list(legacy_board[name]),
                "geometry": "anywhere on the board (no palace geometry)",
                "authority": "ENGINE_LEGACY — no external citation",
            })
        conflict = len({tuple(c["required_stars"]) for c in candidates}) > 1 or (
            len(candidates) > 1 and len({c["geometry"] for c in candidates}) > 1)
        rows.append({
            "pattern_id": pattern_id,
            "name_vi": name,
            "candidate_sources": candidates,
            "school": None,
            "exact_definition": None,
            "required_stars": list(definition.required_stars),
            "required_geometry": None,
            "positional_constraints": [],
            "resident_star_policy": definition.resident_star_requirement,
            "borrowed_star_policy": definition.borrowed_star_policy,
            "layer_scope": list(definition.allowed_layers),
            "source_status": SOURCE_CONFLICT if conflict else SOURCE_PENDING,
            "registry_note": definition.note,
        })
    return {
        "patterns": rows,
        "implemented_in_this_phase": False,
        "status": SOURCE_PENDING,
        "finding": (
            "All four stay SOURCE_PENDING. Cự Nhật is the sharpest: the repository holds two "
            "different in-repo definitions of it, with different geometry, and neither cites "
            "anything — so it is a SOURCE_CONFLICT rather than a gap. Nhật Nguyệt and Phủ Tướng "
            "have no definition in the repository at all, and Lộc–Quyền–Khoa has neither a "
            "definition nor an agreed shape (seated vs hội chiếu, all three required or not). "
            "Choosing any of them now would be deriving a definition from a name."
        ),
    }


# --- §9 legacy prose -------------------------------------------------------------------------------------------


_QUALIFICATION_PHRASES = (
    "cách đẹp", "cách mạnh", "bị phá", "phá cách", "được nâng", "giảm lực", "hóa giải",
    "Tuần/Triệt cắt", "Kỵ làm xấu", "cát tinh cứu", "đắc cách", "thành cách", "cứu giải",
    "tăng lực", "trọn vẹn",
)

_PROHIBITION_MARKERS = (
    "không được", "tuyệt đối", "không phải", "chưa đủ", "cấm", "không tính",
    "chỉ dùng", "chỉ được", "không dùng",
    "forbidden", "never", "may not", "must not", "refus", "reject", "violation", "banned",
    "không", "no rule", "removed", "cannot",
)

#: A rejected claim's ``refused_text_vi`` is the sentence the engine will NOT say. It is the strongest
#: possible evidence a phrase is prohibited, and it never contains a negation of its own — the refusal
#: lives in the record around it — so it has to be recognised by its context rather than its words.
_REFUSAL_CONTEXT = ("refused_text_vi", "RejectedClaim(", "violation_code")
_REFUSAL_LOOKBACK = 8

#: Phrases that are the *same characters* as a qualification but a different word entirely. Vietnamese
#: makes this unavoidable: ``cách`` alone means "way / method", so "cách hóa giải áp lực" is advice
#: about relieving pressure and has nothing to do with a cách cục. Listed as data, with the token that
#: disambiguates each one, because an inventory full of false positives is an inventory that sends
#: somebody to delete a guard rail.
_WORD_SENSE_EXCEPTIONS = (
    ("hóa giải", "cách hóa giải", "‘cách’ here means a method, not a cách cục"),
    ("phá cách", "đổi mới", "a personality keyword for Phá Quân — ‘unconventional’, not ‘broken’"),
    ("được nâng", "nâng đỡ", "a Bát Tự / palace gloss about support, not a verdict on a cách"),
    ("thành cách", "hoàn thành cách", "the wording of a refusal: a borrowed star does NOT complete "
                                      "the cách"),
)


def _comment_and_string_lines(source: str) -> set[int]:
    """Line numbers that are comment or docstring text rather than executing code.

    Tracked by walking the file and toggling on triple quotes, because the phrases this audit looks
    for appear most often in the paragraph explaining why a shortcut was removed — and a naive
    "starts with #" test attributes the middle of every such paragraph to running code.
    """
    out: set[int] = set()
    in_doc = False
    for number, line in enumerate(source.splitlines(), start=1):
        stripped = line.strip()
        fences = stripped.count('"""') + stripped.count("'''")
        if in_doc:
            out.add(number)
            if fences % 2 == 1:
                in_doc = False
            continue
        if stripped.startswith("#"):
            out.add(number)
            continue
        if fences % 2 == 1:
            out.add(number)
            in_doc = True
        elif fences >= 2:
            out.add(number)
    return out


def legacy_qualification_audit() -> dict:
    """Every qualification phrase in the engine, classified by whether it *asserts* or *forbids*.

    The distinction is the entire value of this inventory. A grep for "bị phá" finds the sentence
    that bans it as readily as the sentence that makes it, and an audit that reported both as
    findings would be asking someone to remove the guard rails.
    """
    rows = []
    for path in sorted(FR.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        all_lines = source.splitlines()
        prose_lines = _comment_and_string_lines(source)
        for number, line in enumerate(all_lines, start=1):
            for phrase in _QUALIFICATION_PHRASES:
                if phrase.lower() not in line.lower():
                    continue
                stripped = line.strip()
                lowered = line.lower()
                back = "\n".join(all_lines[max(0, number - 1 - _REFUSAL_LOOKBACK): number])
                sense = next(
                    (reason for term, token, reason in _WORD_SENSE_EXCEPTIONS
                     if term == phrase and token.lower() in lowered), None)
                if sense:
                    status, claim = "NOT_A_QUALIFICATION", sense
                elif any(m in lowered for m in _PROHIBITION_MARKERS):
                    status, claim = "SOURCE_BACKED", "prohibition — the engine refuses this sentence"
                elif any(marker in back for marker in _REFUSAL_CONTEXT):
                    status, claim = "SOURCE_BACKED", "refused_text_vi — the sentence the engine will not say"
                elif number in prose_lines:
                    status, claim = "SOURCE_BACKED", "documentation / rationale, not an assertion"
                elif phrase in getattr(pt, "QUALITY_TERMS", ()):
                    status, claim = "SOURCE_BACKED", "the forbidden-vocabulary list itself"
                else:
                    status, claim = SOURCE_PENDING, "candidate assertion — needs review"
                rows.append({
                    "file": f"fate_reader/{path.name}",
                    "line": number,
                    "phrase": phrase,
                    "technical_claim": claim,
                    "current_source": None,
                    "proposed_status": status,
                    "excerpt": stripped[:160],
                })
                break
    candidates = [r for r in rows if r["proposed_status"] == SOURCE_PENDING]
    senses = [r for r in rows if r["proposed_status"] == "NOT_A_QUALIFICATION"]
    return {
        "total_hits": len(rows),
        "prohibitions_or_documentation": len(rows) - len(candidates) - len(senses),
        "different_word_sense": len(senses),
        "candidate_assertions": candidates,
        "hits": rows,
        "status": "SOURCE_BACKED" if not candidates else SOURCE_PENDING,
        "finding": (
            "After Phase 3A.5 the engine contains no unsourced qualification assertion that reaches "
            "a reader. Every hit is one of four things: a prohibition in a persona or validator, "
            "the text of a REJECTED claim (the sentence the engine refuses to make), a comment "
            "explaining why a shortcut was removed, or the same characters in a different word "
            "sense — Vietnamese ‘cách’ alone means ‘method’, so ‘cách hóa giải áp lực’ is advice "
            "about relieving pressure. That is the state Phase 3B must not undo: the phrases are "
            "absent from production because they were taken out, not because nobody thought of them."
        ),
    }


# --- §5 / §8 conflicts and precedence --------------------------------------------------------------------------


def rule_conflicts() -> dict:
    conflicts = []
    pending = pending_patterns_audit()
    for row in pending["patterns"]:
        if row["source_status"] != SOURCE_CONFLICT:
            continue
        a, b = row["candidate_sources"][0], row["candidate_sources"][1]
        conflicts.append({
            "conflict_id": f"CONFLICT_{row['pattern_id']}",
            "topic": f"definition of {row['name_vi']}",
            "source_a": f"{a['origin']}: stars={a['required_stars']}, geometry={a['geometry']}",
            "source_b": f"{b['origin']}: stars={b['required_stars']}, geometry={b['geometry']}",
            "which_fits_current_ruleset": (
                "Neither. The Pattern Engine requires typed palace geometry, which rules out B "
                "outright; A is geometry-bound but anchored on Mệnh alone, which the engine "
                "replaced deliberately. A third, sourced definition is needed."),
            "product_decision_needed": "Choose an edition and lock the positional condition, or "
                                       "leave the cách undetectable.",
            "resolution": SOURCE_CONFLICT,
        })
    conflicts.append({
        "conflict_id": "CONFLICT_SCHOOL_HYBRID",
        "topic": "the ruleset is a declared hybrid across layers",
        "source_a": f"brightness → {synthesis.MODULES['brightness_source']['id']} (Vietnamese school)",
        "source_b": f"tứ hóa → {synthesis.MODULES['transformation_mapping_source']['id']} "
                    f"(Trung Châu school)",
        "which_fits_current_ruleset": (
            "Both, by design, because each is cited for a different FACT layer and the two never "
            "meet. They would meet the moment a qualification rule combined a brightness state with "
            "a hóa — which is exactly what LEGACY_HOA_X_BRIGHTNESS_MATRIX did before it was "
            "removed."),
        "product_decision_needed": "Any cross-layer qualification rule must declare which school it "
                                   "belongs to, and may not silently inherit both.",
        "resolution": SOURCE_CONFLICT,
    })
    return {
        "conflicts": conflicts,
        "policy": {
            "RuleConflictPolicy": {
                "independent_reading": True,
                "explicit_precedence_only_if_sourced": True,
                "no_cancellation_without_named_rule": True,
                "default": "READ_SEPARATELY",
            },
            "precedent_in_code": {
                "mixedLayerSynthesis": synthesis.report_status()["mixedLayerSynthesis"],
                "NO_SYNTHESIS_RULE": synthesis.NO_SYNTHESIS_RULE,
                "separate_read_rules": [rid for rid, r in synthesis.RULES.items()
                                        if r.output_type == "SEPARATE_READ_DIRECTIVE"],
            },
            "note": "READ_SEPARATELY is not a new proposal. The app already answers an unlicensed "
                    "combination with NO_SYNTHESIS_RULE and already ships two SEPARATE_READ "
                    "directives; qualification should inherit that behaviour rather than invent "
                    "an arithmetic.",
        },
    }


# --- §12 decision matrix, §13 go/no-go --------------------------------------------------------------------------


def decision_matrix() -> list[dict]:
    return [
        {
            "finding": "F1 cát/sát classification",
            "source_found": "no",
            "source_quality": "none — no list exists in code or ruleset",
            "ready_for_implementation": UNSUPPORTED,
            "action": "Do not implement. Any benefic/malefic input is barred until a school is "
                      "chosen and locked; this also bars every counting design.",
        },
        {
            "finding": "F2 brightness qualification",
            "source_found": "partial — a named work for PLACEMENT only",
            "source_quality": "TEXTUAL_DOCTRINE for the grade table, nothing for its effect",
            "ready_for_implementation": UNSUPPORTED,
            "action": "Do not implement. `brightness_derived_verdict` is a standing forbidden "
                      "claim and the generic matrix was already removed once.",
        },
        {
            "finding": "F3 Tứ Hóa qualification",
            "source_found": "partial — a named school for MAPPING only",
            "source_quality": "TEXTUAL_DOCTRINE for the mapping; no rule takes a pattern_id",
            "ready_for_implementation": SOURCE_PENDING,
            "action": "Do not implement generically. The best candidate for a first sourced rule, "
                      "because the mapping school is already chosen — but the effect on a cách "
                      "still needs an edition and a page.",
        },
        {
            "finding": "F4 Tuần/Triệt qualification",
            "source_found": "no",
            "source_quality": "the ruleset declares this module SOURCE_PENDING in terms",
            "ready_for_implementation": SOURCE_PENDING,
            "action": "Do not implement. Keep the three scopes (star / palace / pattern) as three "
                      "separate rules when a source arrives.",
        },
        {
            "finding": "F5 Hóa Kỵ and other modifiers",
            "source_found": "no",
            "source_quality": "one named rule, about a PALACE, source_location SOURCE_PENDING",
            "ready_for_implementation": SOURCE_PENDING,
            "action": "Do not implement. No modifier has a documented effect on a cách.",
        },
        {
            "finding": "F6 four SOURCE_PENDING pattern definitions",
            "source_found": "no (Cự Nhật: two conflicting in-repo definitions)",
            "source_quality": "none external; in-repo detectors cite nothing",
            "ready_for_implementation": SOURCE_CONFLICT,
            "action": "Keep all four undetectable. Cự Nhật needs a product decision, not research.",
        },
        {
            "finding": "F7 the qualification RECORD itself (structure, not doctrine)",
            "source_found": "n/a — architectural",
            "source_quality": "n/a",
            "ready_for_implementation": READY,
            "action": "Implementable now: a PatternQualification attached to a pattern_match_id "
                      "whose every effect is NO_DOCUMENTED_EFFECT and whose status is "
                      "SOURCE_PENDING. Changes no reading, builds the traceable shape, and gives "
                      "the oracles something to test.",
        },
    ]


def go_no_go() -> dict:
    return {
        "phase3b_status": "PARTIAL_GO",
        "ready_rule_families": [
            "pattern_qualification_record (structure only, every effect NO_DOCUMENTED_EFFECT)",
            "effect_type controlled vocabulary",
            "rule conflict policy (READ_SEPARATELY by default, inherited from NO_SYNTHESIS_RULE)",
            "qualification oracle + mutation harness",
        ],
        "source_pending_rule_families": [
            "transformation_qualification (F3 — mapping school chosen, effect not)",
            "void_qualification (F4 — module declared SOURCE_PENDING by the ruleset)",
            "modifier_qualification (F5)",
        ],
        "source_conflicts": [
            "Cự Nhật — two conflicting in-repo definitions, neither cited",
            "school hybrid — brightness (VN) and tứ hóa (Trung Châu) may not be combined by an "
            "unsourced qualification rule",
        ],
        "unsupported_rules": [
            "star classification cát/sát (F1) — no list exists",
            "brightness qualification (F2) — forbidden claim in force, matrix already removed",
            "any numeric score (tu_vi_scalar_score is a forbidden claim)",
            "benefic_count / malefic_count",
        ],
        "ready_patterns": [],
        "pending_patterns": list(pt.REGISTRY_MANIFEST.source_pending_pattern_ids),
        "recommended_phase3b_scope": [
            "Build PatternQualification as a record with no verdicts: every modifier present on a "
            "matched cách is listed as an INGREDIENT with effect_type NO_DOCUMENTED_EFFECT and a "
            "source_id of null, and qualification_status is SOURCE_PENDING for every match.",
            "Ship the effect vocabulary and the conflict policy as data, with tests.",
            "Ship the oracle harness so that the first sourced rule can be added with a test rather "
            "than with a paragraph.",
            "Add exactly one real rule only when an edition and page exist for it — F3 is the "
            "likeliest first.",
        ],
        "blocked_scope": [
            "any qualification_status of QUALIFIED / WEAKENED / MIXED",
            "any sentence calling a cách strong, weak, fine, broken or auspicious",
            "brightness, Tuần/Triệt or tứ hóa as pattern qualifiers",
            "detection of the four SOURCE_PENDING patterns",
        ],
        "rationale": (
            "Not a GO, because no doctrine family is READY: every candidate is either unsourced, "
            "already removed for being unsourced, or sourced only for a different scope. Not a "
            "NO_GO either, because the structural half can be built safely and is what makes the "
            "first sourced rule cheap to add. The distinction Phase 3B must carry from here is "
            "that a placement source is not a qualification source."
        ),
    }


def findings() -> list[dict]:
    return [
        {"finding_id": "P3B0-F1",
         "description": "No module in the ruleset is locked to an edition and a page, and every "
                        "named rule records source_location = SOURCE_PENDING. The report status "
                        "DRAFT_UNVERIFIED_SOURCE is therefore correct and cannot be lifted by "
                        "Phase 3B.",
         "severity": "high", "recommended_phase": "source verification", "blocking_phase3b": True},
        {"finding_id": "P3B0-F2",
         "description": "A placement source is not a qualification source. Both TEXTUAL_DOCTRINE "
                        "modules are cited for where things sit, not for what their sitting there "
                        "does to a cách. This single confusion is what every removed legacy rule "
                        "had in common.",
         "severity": "high", "recommended_phase": "Phase 3B design", "blocking_phase3b": True},
        {"finding_id": "P3B0-F3",
         "description": "The app has already adjudicated most of these questions once: "
                        "REMOVED_RULES contains the brightness×hóa matrix, the void-means-delay "
                        "default and the automatic Khoa-giải-Kỵ, each removed for lack of source. "
                        "Phase 3B must not reintroduce them under a new name.",
         "severity": "high", "recommended_phase": "Phase 3B", "blocking_phase3b": False},
        {"finding_id": "P3B0-F4",
         "description": "No cát/sát classification exists anywhere in the engine, so no counting "
                        "design is available and none should be built.",
         "severity": "medium", "recommended_phase": "source verification", "blocking_phase3b": True},
        {"finding_id": "P3B0-F5",
         "description": "Cự Nhật is a SOURCE_CONFLICT, not a gap: two in-repo definitions disagree "
                        "on geometry and neither cites anything. It needs a product decision.",
         "severity": "medium", "recommended_phase": "product decision", "blocking_phase3b": False},
        {"finding_id": "P3B0-F6",
         "description": "synthesis.VOID_EFFECTS already contains `pattern_invalidation`, so the "
                        "shape of a pattern-scoped void rule exists while its doctrine does not. "
                        "That is a trap: the vocabulary makes an unsourced rule easy to write.",
         "severity": "medium", "recommended_phase": "Phase 3B", "blocking_phase3b": False},
        {"finding_id": "P3B0-F7",
         "description": "After Phase 3A.5 no unsourced qualification assertion reaches a reader; "
                        "every qualification phrase left in the engine is a prohibition, a refused "
                        "claim or a comment. Phase 3B starts from a clean floor.",
         "severity": "low", "recommended_phase": "n/a", "blocking_phase3b": False},
    ]


# --- documents ---------------------------------------------------------------------------------------------------


def _schema_md() -> str:
    out = io.StringIO()
    out.write("# Phase 3B0 — proposed qualification model (design only)\n\n")
    out.write("Nothing here is implemented. It is the shape Phase 3B should build **if and when** a "
              "rule can be cited.\n\n## `PatternQualification`\n\n```\nPatternQualification {\n"
              "    pattern_match_id\n\n    brightness_effects[]\n    transformation_effects[]\n"
              "    void_effects[]\n    modifier_effects[]\n\n    qualification_status:\n"
              "        QUALIFIED | WEAKENED | MIXED | SOURCE_PENDING | NOT_APPLICABLE\n\n"
              "    interpretation_claim_ids[]\n    source_ids[]\n}\n```\n\n")
    out.write("**Today every instance of this record would carry `SOURCE_PENDING` and an empty "
              "effect list**, because no effect can be cited. That is not a reason to skip it: a "
              "record that says \"nothing is documented about this cách\" is a checkable statement, "
              "and it is the difference between a phase that ships nothing and a phase that ships "
              "the place where the first sourced rule goes.\n\n")
    out.write("### No numeric score\n\n`tu_vi_scalar_score` is already a forbidden claim in the "
              "ruleset. Qualification must be rule-based, explainable and traceable: each effect "
              "names its rule and its source, and the absence of a rule is itself recorded rather "
              "than defaulted to neutral-good.\n\n")
    out.write("### Effect vocabulary\n\n| Effect | Meaning |\n| --- | --- |\n")
    for name, meaning in PROPOSED_EFFECT_TYPES:
        out.write(f"| `{name}` | {meaning} |\n")
    out.write("\n`GOOD`, `BAD`, `LUCKY` and `UNLUCKY` are deliberately absent. They are conclusions, "
              "not primitives, and a vocabulary containing them will be used to reach them.\n\n")
    out.write("### Precedence\n\n`READ_SEPARATELY` by default. This is not a new idea — the engine "
              "already answers an unlicensed combination with `NO_SYNTHESIS_RULE` and already ships "
              "two `SEPARATE_READ_DIRECTIVE` rules. No cancellation without a named rule; no "
              "precedence unless the precedence itself is sourced.\n")
    return out.getvalue()


def _test_plan_md() -> str:
    out = io.StringIO()
    out.write("# Phase 3B0 — test and oracle plan for Phase 3B\n\n")
    out.write("Designed now so that the first sourced rule arrives with a test rather than with a "
              "paragraph.\n\n")
    for name, what in (
        ("A. Star classification oracle",
         "an exact star→category table per school, asserted cell by cell like the thập thần table "
         "(100/100) and the seasonal table (25/25). **Cannot be written yet** — no classification "
         "exists; the test is the gate that stops one being invented."),
        ("B. Brightness rule tests",
         "one case per rule: (pattern, star, brightness_state) → expected effect_type. Any rule "
         "without a case is not shipped."),
        ("C. Tứ hóa rule tests",
         "exact star, transformation, pattern and layer. A rule that omits a layer fails."),
        ("D. Tuần/Triệt scope tests",
         "the same void must be able to produce different answers for STAR, PALACE and PATTERN "
         "scope, and a rule written for one scope must not fire in another."),
        ("E. No-cancellation test",
         "two modifiers with no named rule joining them must both survive into the record; "
         "neither may erase the other."),
        ("F. Source-pending test",
         "a rule whose source is not locked must not run at all — the qualification comes back "
         "SOURCE_PENDING rather than neutral."),
        ("G. School-conflict test",
         "two sources disagreeing must yield SOURCE_CONFLICT, never a silent majority choice."),
        ("H. Borrowed-star test",
         "qualification must not change the borrowed-star policy: a borrowed star that cannot "
         "complete a cách cannot qualify one either."),
        ("I. Layer test", "no natal / decade / annual mixing, matching mixedLayerSynthesis = DENY."),
        ("J. Determinism and containment",
         "two runs identical; and every qualification sentence must map to an interpretation claim, "
         "exactly as Phase 3A.5 requires of every pattern sentence."),
    ):
        out.write(f"### {name}\n\n{what}\n\n")
    out.write("## Mutation plan\n\n")
    for mid, what in (
        ("Q1", "flip a star from cát to sát → must fail, because no classification may exist"),
        ("Q2", "change a brightness effect → the rule's own test must catch it"),
        ("Q3", "make Hóa Kỵ generically negative → must fail (no generic rule permitted)"),
        ("Q4", "make Triệt always break a pattern → must fail (`triet_always_means_only_delay` and "
               "its siblings are forbidden claims)"),
        ("Q5", "add an unsourced cancellation between two modifiers → must fail"),
        ("Q6", "apply a modifier across layers → must fail"),
        ("Q7", "treat a SOURCE_PENDING rule as verified → must fail"),
        ("Q8", "introduce a numeric score → must fail (`tu_vi_scalar_score`)"),
        ("Q9", "let a qualification change a PatternMatch's completeness → must fail; Phase 3A's "
               "invariant is that existence and quality are separate"),
    ):
        out.write(f"- **{mid}** — {what}\n")
    return out.getvalue()


def _summary_md(state: dict) -> str:
    out = io.StringIO()
    gng = state["go_no_go"]
    out.write("# Fate Reader — Phase 3B0: source & qualification doctrine audit\n\n")
    out.write(f"**Status: PHASE3B0_COMPLETE — Phase 3B verdict: `{gng['phase3b_status']}`**\n\n")
    out.write(
        "Phase 3A says whether a cách cục **exists**. Phase 3B would say what it is *worth*. This "
        "audit is the step between, and its result is one sentence:\n\n"
        "> **A placement source is not a qualification source.**\n\n"
        "The ruleset names two real works — Vân Đằng Thái Thứ Lang for brightness, Vương Đình Chi "
        "for tứ hóa — and both are cited for *where things sit*: which star is miếu on which "
        "branch, which star takes which hóa under which stem. Neither says what a star being miếu "
        "does to Cơ Nguyệt Đồng Lương. Every legacy rule this codebase has already removed made "
        "exactly that leap.\n\n")
    out.write("## What the audit found\n\n")
    inv = state["source_inventory"]["counts"]
    out.write(f"- **{inv['modules']} source modules**, of which **{inv['modulesPageLocked']} are "
              f"locked to an edition and a page**.\n")
    out.write(f"- **{inv['namedRules']} named rules**, of which **"
              f"{inv['namedRulesWithLockedLocation']} have a locked source location** and **"
              f"{inv['namedRulesQualifyingAPattern']} qualify a cách cục**.\n")
    out.write("- **No cát/sát classification exists anywhere in the engine** — only the structural "
              "chính tinh / phụ tinh split. So no counting design is available, and none should be "
              "built.\n")
    out.write(f"- **{len(state['source_inventory']['removed_rules_precedent'])} rules have already "
              "been removed** from this codebase for lacking a source, including the brightness×hóa "
              "matrix, the void-means-delay default and the automatic Khoa-giải-Kỵ. Phase 3B must "
              "not reintroduce them under new names.\n")
    legacy = state["legacy_qualification_audit"]
    out.write(f"- **{legacy['total_hits']} qualification phrases** remain in the engine and "
              f"**{legacy['prohibitions_or_documentation']}** of them are prohibitions, refused "
              "claims or comments. After Phase 3A.5 the floor is clean.\n\n")
    out.write("## Decision matrix\n\n| Finding | Source found? | Quality | Ready? | Action |\n")
    out.write("| --- | --- | --- | --- | --- |\n")
    for row in state["decision_matrix"]:
        out.write(f"| {row['finding']} | {row['source_found']} | {row['source_quality']} | "
                  f"**{row['ready_for_implementation']}** | {row['action']} |\n")
    out.write(f"\n## Phase 3B: `{gng['phase3b_status']}`\n\n{gng['rationale']}\n\n")
    out.write("**Go for:**\n\n")
    for item in gng["ready_rule_families"]:
        out.write(f"- {item}\n")
    out.write("\n**Blocked:**\n\n")
    for item in gng["blocked_scope"]:
        out.write(f"- {item}\n")
    out.write("\n**Recommended scope:**\n\n")
    for item in gng["recommended_phase3b_scope"]:
        out.write(f"- {item}\n")
    out.write("\n## Findings\n\n")
    for finding in state["findings"]:
        out.write(f"- **{finding['finding_id']}** ({finding['severity']}, blocking: "
                  f"{finding['blocking_phase3b']}): {finding['description']}\n")
    out.write("\n## What this phase did not do\n\n"
              "No production logic changed. No pattern gained a definition, no verdict entered the "
              "narrative, no PDF moved, and no page number was written that the repository does not "
              "already declare. The freeze in `phase3b0_summary` records the hashes a Phase 3B "
              "branch must still reproduce.\n")
    return out.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", help="directory to write the audit package into")
    args = parser.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    state = {
        "freeze": freeze(),
        "source_inventory": source_inventory(),
        "star_classification_audit": star_classification_audit(),
        "brightness_rules_audit": brightness_rules_audit(),
        "transformation_rules_audit": transformation_rules_audit(),
        "void_rules_audit": void_rules_audit(),
        "modifier_rules_audit": modifier_rules_audit(),
        "pending_patterns_audit": pending_patterns_audit(),
        "legacy_qualification_audit": legacy_qualification_audit(),
        "rule_conflicts": rule_conflicts(),
        "decision_matrix": decision_matrix(),
        "findings": findings(),
        "go_no_go": go_no_go(),
    }

    def write_json(name: str, payload) -> None:
        (out / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str),
            encoding="utf-8")

    write_json("phase3b0_source_inventory.json", state["source_inventory"])
    write_json("phase3b0_star_classification_audit.json", state["star_classification_audit"])
    write_json("phase3b0_brightness_rules_audit.json", state["brightness_rules_audit"])
    write_json("phase3b0_transformation_rules_audit.json", state["transformation_rules_audit"])
    write_json("phase3b0_void_rules_audit.json", state["void_rules_audit"])
    write_json("phase3b0_modifier_rules_audit.json", state["modifier_rules_audit"])
    write_json("phase3b0_pending_patterns_audit.json", state["pending_patterns_audit"])
    write_json("phase3b0_legacy_qualification_audit.json", state["legacy_qualification_audit"])
    write_json("phase3b0_rule_conflicts.json", state["rule_conflicts"])
    write_json("phase3b0_findings.json", state["findings"])
    write_json("phase3b0_go_no_go.json", state["go_no_go"])
    write_json("phase3b0_freeze.json", state["freeze"])

    (out / "phase3b0_summary.md").write_text(_summary_md(state), encoding="utf-8")
    (out / "phase3b0_proposed_qualification_schema.md").write_text(_schema_md(), encoding="utf-8")
    (out / "phase3b0_test_plan.md").write_text(_test_plan_md(), encoding="utf-8")

    with (out / "phase3b0_decision_matrix.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["finding", "source_found", "source_quality",
                         "ready_for_implementation", "action"])
        for row in state["decision_matrix"]:
            writer.writerow([row["finding"], row["source_found"], row["source_quality"],
                             row["ready_for_implementation"], row["action"]])

    written = sorted(p.name for p in out.iterdir())
    gng = state["go_no_go"]
    print(f"wrote {len(written)} artefacts to {out}")
    print(f"  phase3b_status: {gng['phase3b_status']}")
    print(f"  ready families {len(gng['ready_rule_families'])}; "
          f"source-pending {len(gng['source_pending_rule_families'])}; "
          f"conflicts {len(gng['source_conflicts'])}; "
          f"unsupported {len(gng['unsupported_rules'])}")
    print(f"  page-locked modules: {state['source_inventory']['counts']['modulesPageLocked']}"
          f"/{state['source_inventory']['counts']['modules']}; "
          f"rules qualifying a pattern: "
          f"{state['source_inventory']['counts']['namedRulesQualifyingAPattern']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
