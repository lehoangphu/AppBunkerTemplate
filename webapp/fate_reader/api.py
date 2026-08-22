"""JSON API for Fate Reader.

Three concerns, all stateless: cast a chart from birth data (``/chart``), read the chart with the AI
(``/interpret`` for the seven aspects, ``/dai-van`` for the đại vận overview and ``/dai-van/detail``
for one period's year-by-year reading), and answer questions about it
(``/chat``). The chart maths never needs the network, so ``/chart`` always works; the AI routes report
``enabled: false`` and a clean 503 when luna is unconfigured, per the platform degradation rule.

The client is the source of truth for the chart: it holds the ``birth`` object and posts it back on
every AI call, so the server keeps no per-user state and any worker can serve any request.
"""

from __future__ import annotations

import base64
import json
import logging
import queue
import re
import threading

from flask import Response, jsonify, request

import auth

from . import (
    authority, bazi_states, bazi_synthesis, birth_speech, cache, canon, claims, compare,
    composition_registry,
    llm, mailer, pattern_engine_v2,
    pattern_registry_v2 as v2, patterns, pdf, progress, qualification, reading_v2, speech, store,
    synthesis, ten_gods, translate, tuvi, user_pdf, user_reading,
)

_log = logging.getLogger(__name__)

#: Phase 4A §27 — the cutover switch. The new framework is built and tested on every run; this only
#: decides whether it is *authoritative* for the served reading. Off by default, because §27 wants
#: both pipelines generated for corpus comparison before Sections 1–4 change under readers, and a
#: flag that defaults to on is a cutover nobody chose.
#:
#: The flag itself now lives in :mod:`fate_reader.authority`, which owns the single routing decision.
#: These two names stay here because callers and audit tools already import them, but they are
#: aliases — there is deliberately no second copy of the rule that reads the environment, because two
#: readers of one flag is how a page and its PDF end up on different pipelines.
NEW_FRAMEWORK_FLAG = authority.NEW_FRAMEWORK_FLAG
new_framework_authoritative = authority.new_framework_authoritative

_MIN_YEAR = 1900
_MAX_YEAR = 2100

# A deliberately permissive check — the recipient is a human-typed address, so this only guards
# against obvious mistakes; ACS is the real authority on deliverability.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Cap an attached chart image at 8 MB decoded, matching ACS's per-attachment ceiling.
_MAX_ATTACH_BYTES = 8 * 1024 * 1024

# User-facing API messages in both supported languages. The client sends ``lang`` ("vi" default,
# "en" when the reader has switched the UI to English) so error text matches the interface.
_MSG = {
    "vi": {
        "no_chart": "Thiếu dữ liệu lá số.",
        "ai_off_read": "Luận giải AI chưa được cấu hình.",
        "ai_off_chat": "Đối thoại AI chưa được cấu hình.",
    "voice_off": "Ghi âm bằng giọng nói chưa được cấu hình.",
    "no_transcript": "Chưa nghe thấy nội dung nào. Hãy thử lại.",
        "bad_period": "Thiếu hoặc sai chỉ số đại vận.",
        "bad_group": "Thiếu hoặc sai nhóm khía cạnh.",
        "bad_part": "Thiếu hoặc sai phần luận giải đại vận.",
        "birth_nan": "Ngày, tháng, năm và giờ sinh phải là số.",
        "gender": "Giới tính phải là 'nam' hoặc 'nữ'.",
        "month": "Tháng sinh phải từ 1 đến 12.",
        "day": "Ngày sinh phải từ 1 đến 31.",
        "year": f"Năm sinh phải từ {_MIN_YEAR} đến {_MAX_YEAR}.",
        "hour": "Giờ sinh phải từ 0 đến 23.",
        "minute": "Phút sinh phải từ 0 đến 59.",
        "need_login": "Vui lòng đăng nhập để lưu lá số.",
        "need_name": "Vui lòng đặt tên cho bộ lá số.",
        "save_off": "Chức năng lưu chưa sẵn sàng.",
        "not_found": "Không tìm thấy lá số đã lưu.",
        "no_other": "Vui lòng chọn một lá số của người khác để so sánh.",
        "other_not_found": "Không tìm thấy lá số của người khác để so sánh.",
        "email_off": "Gửi email chưa được cấu hình.",
        "email_bad": "Địa chỉ email người nhận không hợp lệ.",
        "email_empty": "Chưa chọn nội dung nào để gửi.",
        "email_fail": "Không gửi được email. Vui lòng thử lại.",
        "email_subject": "Lá số tử vi từ Fate Reader",
        "pdf_off": "Xuất PDF chưa sẵn sàng.",
        "pdf_empty": "Chưa chọn nội dung nào để xuất PDF.",
        "pdf_fail": "Không tạo được file PDF. Vui lòng thử lại.",
        # §10 — the flag is on and the new framework could not build. The old report is deliberately
        # NOT served here: a hidden fallback would make the cutover unverifiable.
        "report_fail": "Bản báo cáo theo khung mới không dựng được. Vui lòng thử lại sau.",
    },
    "en": {
        "no_chart": "Chart data is missing.",
        "ai_off_read": "AI interpretation is not configured.",
        "ai_off_chat": "AI dialogue is not configured.",
    "voice_off": "Voice recording is not configured.",
    "no_transcript": "Nothing was heard. Please try again.",
        "bad_period": "The major-period index is missing or invalid.",
        "bad_group": "The aspect group is missing or invalid.",
        "bad_part": "That part of the major-period reading is missing or invalid.",
        "birth_nan": "Day, month, year and birth hour must be numbers.",
        "gender": "Gender must be 'male' or 'female'.",
        "month": "Birth month must be between 1 and 12.",
        "day": "Birth day must be between 1 and 31.",
        "year": f"Birth year must be between {_MIN_YEAR} and {_MAX_YEAR}.",
        "hour": "Birth hour must be between 0 and 23.",
        "minute": "Birth minute must be between 0 and 59.",
        "need_login": "Please sign in to save your chart.",
        "need_name": "Please give this chart a name.",
        "save_off": "Saving is not available right now.",
        "not_found": "Saved chart not found.",
        "no_other": "Please choose another person's chart to compare with.",
        "other_not_found": "That other person's chart could not be found.",
        "email_off": "Email sharing is not configured.",
        "email_bad": "The recipient email address is not valid.",
        "email_empty": "No content was selected to send.",
        "email_fail": "The email could not be sent. Please try again.",
        "email_subject": "A Tử Vi chart from Fate Reader",
        "pdf_off": "PDF export is not available.",
        "pdf_empty": "No content was selected to export.",
        "pdf_fail": "The PDF could not be created. Please try again.",
        "report_fail": "The new-framework report could not be built. Please try again later.",
    },
}


# Everything a malformed chart can throw on its way through the pure-maths helpers. `AttributeError`
# is in there because a hand-posted `daiVan` of non-dicts reaches `p.get(...)` — and a bare 500 with
# a traceback is exactly what the platform rule says a bad request must never produce.
_CHART_ERRORS = (AttributeError, IndexError, KeyError, TypeError, ValueError)


class _PipelineOff(RuntimeError):
    """``OLD`` is authoritative, so there is no server-side document to present.

    A private signal rather than a return value because it has to travel out of the builder the V2
    cache calls — and "the old pipeline has no document" is a normal state, so it must not be
    reported as a build failure.
    """


def _lang(data: dict) -> str:
    """The reader's chosen UI language, normalised to 'en' or (default) 'vi'."""
    return "en" if str((data or {}).get("lang", "")).strip().lower().startswith("en") else "vi"


def _wants_refresh(data: dict) -> bool:
    """True when the client asked for the reading to be regenerated rather than served from cache.

    Accepts the JSON ``true`` the app sends and the string forms a hand-made request might, so a
    ``"refresh": "true"`` never silently returns the cached reading it was meant to replace.
    """
    value = (data or {}).get("refresh")
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return bool(value)


def _wants_analysis(data: dict) -> bool:
    """Did the client ask for the AI narrative alongside the deterministic result?

    Defaults to **true**, so a caller that says nothing gets exactly what it always got. Only the
    page's own two-step comparison sends ``false``, and it does so to get the fast half on screen
    without waiting for the slow one.
    """
    value = (data or {}).get("analysis")
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return bool(value)


def _speech_sdk_url() -> str:
    """URL of the vendored Speech SDK bundle the client loads on demand for Azure recognition."""
    from flask import url_for

    return url_for("fate_reader.static", filename="vendor/speech.sdk.bundle-min.js")


def _document_gate(doc: dict) -> dict:
    """Repair the fact tokens of a whole assembled document, and log what it still disagrees on.

    Each section was validated when it was generated, one section at a time, which is the only
    question a generator can answer: *is this sentence true?* The defect that reached a reader was a
    different one — page 20 said Kỷ is Thiên Tài and page 29 said Chính Tài, and **both sentences
    were well-formed**. A contradiction between two pages exists only in the document, so the
    document is where it has to be caught, and export is the one moment the whole document exists in
    one place on the server.

    Needs ``chartData`` (the chart object the client already holds) to know which of two readings is
    the right one; without it the document is passed through untouched, exactly as before, because a
    PDF that fails to export is a worse outcome than one carrying a label this pass would have
    tidied.
    """
    chart = doc.get("chartData")
    if not isinstance(chart, dict) or not doc.get("sections"):
        return doc
    try:
        sections = [
            {"title": str((raw or {}).get("title") or ""),
             "text": "\n".join(str(line) for line in ((raw or {}).get("lines") or []))}
            for raw in doc.get("sections") or []
            if isinstance(raw, dict)
        ]
        fixed, repairs = synthesis.repair_document(sections, chart)
        remaining = synthesis.validate_document(fixed, chart)
    except _CHART_ERRORS + (AttributeError, re.error):
        _log.exception("fate_reader: document gate failed")
        return doc
    if repairs:
        _log.warning(
            "fate_reader: document export repaired %d fact token(s) %s",
            len(repairs),
            [f"{r.get('section')}: {r.get('from')} → {r.get('to')}" for r in repairs],
        )
    if remaining:
        # Reported, not removed: an inconsistency the engine cannot arbitrate is a finding for a
        # human, and deleting half a reader's document to hide it would be the wrong trade.
        _log.warning(
            "fate_reader: document export still inconsistent: %s",
            [v.get("message") for v in remaining],
        )
    fixed = _pattern_gate(fixed, chart)
    out = dict(doc)
    out["sections"] = [
        {**raw, "lines": (fixed[index]["text"].split("\n") if index < len(fixed)
                          else (raw.get("lines") or []))}
        for index, raw in enumerate(
            [s for s in (doc.get("sections") or []) if isinstance(s, dict)]
        )
    ]
    return out


def _pattern_gate(sections: list[dict], chart: dict) -> list[dict]:
    """Remove any sentence naming a cách cục that no PatternClaim licenses.

    **Removed, not merely reported** — and that is a deliberate departure from the line above, which
    leaves an inconsistency for a human. The two cases are not alike. A contradiction between two
    pages is something the engine cannot arbitrate; an unlicensed cách is something it can decide
    completely: either a `PatternMatch` says the structure is there, or nothing does. Leaving it in
    would keep exactly the defect Phase 3A.5 exists to end, where a reader is told "Tử Phủ Vũ Tướng"
    by a detector nobody can point at.

    In practice this should never fire: the brief no longer contains a cách name the claim layer did
    not author, and the persona forbids inventing one. It is the gate behind that, on the one
    artefact the reader keeps.
    """
    try:
        claim_set = claims.build(chart)
    except _CHART_ERRORS + (AttributeError, KeyError, TypeError):
        _log.exception("fate_reader: pattern gate could not build claims")
        return sections
    out: list[dict] = []
    dropped: list[str] = []
    incidents: list[dict] = []
    for section in sections:
        kept: list[str] = []
        for line in str(section.get("text") or "").split("\n"):
            problems = claims.audit_document([line], claim_set)
            pattern_problems = [
                p for p in problems
                if p.get("code") in (claims.VIOLATION_PATTERN_UNCLAIMED,
                                     claims.VIOLATION_PATTERN_QUALITY,
                                     claims.VIOLATION_ONTOLOGY_TYPE,
                                     claims.VIOLATION_DEPRECATED_CONCEPT)
            ]
            if pattern_problems:
                dropped.append(f"{section.get('title', '')}: {pattern_problems[0].get('message')}")
                incidents.extend(
                    qualification.narrative_incidents(line)
                    if any(p.get("code") == claims.VIOLATION_PATTERN_QUALITY
                           for p in pattern_problems) else []
                )
                continue
            kept.append(line)
        out.append({**section, "text": "\n".join(kept)})
    if incidents:
        # Phase 3B.1 §20 — recorded, not relied upon. The line above already removed the sentence;
        # what this adds is the evidence that a generator produced an unlicensed *judgement* at all,
        # which deletion otherwise erases along with the sentence. Sentence removal must not become
        # the correctness mechanism, and an incident nobody counted is a migration nobody plans.
        _log.warning(
            "fate_reader: %d %s incident(s): %s",
            len(incidents), qualification.INCIDENT_UNLICENSED_QUALIFICATION,
            [i.get("message") for i in incidents],
        )
    if dropped:
        _log.warning(
            "fate_reader: %d unlicensed cách cục assertion(s) removed from export: %s",
            len(dropped), dropped,
        )
    return out


def _basis_section(doc: dict, lang: str) -> dict | None:
    """The exported reading's appendix: which rules produced it, on what, and from where.

    Built here rather than taken from the client for the same reason the ruleset stamp is
    server-owned: an exported reading is the artefact people argue over months later, and the trail
    behind it must be the engine's answer, not whatever the page happened to be holding. It is
    emitted in the ordinary ``{title, lines}`` section shape, so the PDF renders it as an appendix
    with the machinery it already has.
    """
    chart = doc.get("chartData")
    if not isinstance(chart, dict):
        return None
    try:
        basis = synthesis.reading_basis(chart)
    except _CHART_ERRORS + (AttributeError, KeyError):
        _log.exception("fate_reader: basis appendix failed")
        return None
    if not basis.get("rules"):
        return None

    title = basis["titleEn"] if lang == "en" else basis["titleVi"]
    en = lang == "en"
    label = {
        "note": basis["noteVi"] if not en else (
            "This reading states only conclusions the engine licensed. Every rule below carries an "
            "id, a version and a source; a combination with no sourced rule is read fact by fact "
            "rather than merged."
        ),
        "rules": "Rules applied" if en else "Quy tắc đã áp dụng",
        "appliedTo": "Applied to" if en else "Áp dụng cho",
        "allowed": "Conclusions licensed" if en else "Phạm vi được phép kết luận",
        "exceptions": "Exceptions" if en else "Ngoại lệ",
        "school": "School choice" if en else "Lựa chọn trường phái",
        "source": "Source" if en else "Nguồn",
        "authority": "authority" if en else "thẩm quyền",
        "status": "combination status" if en else "trạng thái tổ hợp",
        "ruleset": "Ruleset and sources" if en else "Bộ quy tắc và nguồn",
        "pipeline": "Processing pipeline" if en else "Dây chuyền xử lý",
        "open": (
            "Combinations with no sourced rule" if en
            else "Tổ hợp chưa có quy tắc được dẫn nguồn"
        ),
        "openTail": (
            " — those facts are read separately rather than merged into a conclusion." if en
            else " — các dữ kiện đó được đọc riêng, không ghép thành kết luận."
        ),
    }

    lines = [label["note"], f"{pdf.HEADING}{label['rules']}"]
    for rule in basis["rules"]:
        lines.append(f"{pdf.SUBHEADING}{rule['titleVi']} — {rule['ruleId']} v{rule['ruleVersion']}")
        if rule["appliedTo"]:
            lines.append(f"{label['appliedTo']}: " + "; ".join(rule["appliedTo"]))
        if rule["allowedConclusions"]:
            lines.append(f"{label['allowed']}: " + "; ".join(rule["allowedConclusions"]))
        if rule["exceptions"]:
            lines.append(f"{label['exceptions']}: " + "; ".join(rule["exceptions"]))
        if rule["schoolChoice"]:
            lines.append(f"{label['school']}: " + rule["schoolChoice"])
        lines.append(
            f"{label['source']}: {rule['sourceId']} · {label['authority']}: "
            f"{rule['authorityType']} · {label['status']}: {rule['combinationStatus']}"
        )
    lines.append(f"{pdf.HEADING}{label['ruleset']}")
    lines.append(f"{basis['rulesetId']} v{basis['rulesetVersion']}")
    # §4 — the exported PDF's appendix names the snapshot it was rendered from, so a printed reading
    # and a live page can be shown to be the same body rather than assumed to be.
    stamp = basis.get("provenance") or {}
    if stamp:
        lines.append(
            f"snapshot {stamp.get('snapshotId')} · registry "
            f"{stamp.get('relationRegistryVersion')}/{stamp.get('relationRegistryHash')} · "
            f"sources {stamp.get('sourceRegistryHash')} · {stamp.get('reportStatus')}"
        )
        # Phase 3C §21 — the three identities, in the audit appendix and nowhere near the narrative.
        # A printed reading can now be shown to share a *semantic* state with a live page even when
        # the sources behind it have been re-evidenced since, which the single id above could not
        # distinguish from a chart that had genuinely changed.
        if stamp.get("semanticSnapshotId"):
            lines.append(
                f"semantic snapshot {stamp.get('semanticSnapshotId')} "
                f"(schema v{stamp.get('snapshotSchemaVersion')}) · "
                f"provenance {stamp.get('provenanceHash')} · "
                f"build {stamp.get('reportBuildId')}"
            )
            components = stamp.get("componentHashes") or {}
            if components:
                lines.append(
                    "components: "
                    + " · ".join(f"{name} {components[name]}" for name in sorted(components))
                )
    lines.append(f"{label['pipeline']}: " + " → ".join(basis["pipeline"]))
    for module in basis["modules"]:
        lines.append(f"{module['name']} — {module['id']} [{module['status']}]")
    if basis["noRuleCount"]:
        lines.append(f"{label['open']}: {basis['noRuleCount']}{label['openTail']}")
    return {"title": title, "lines": lines}


def _with_basis(doc: dict, lang: str) -> dict:
    """``doc`` with the basis appendix added as its last section, when a chart is available."""
    section = _basis_section(doc, lang)
    if section is None:
        return doc
    out = dict(doc)
    out["sections"] = list(doc.get("sections") or []) + [section]
    return out


#: Chart fields written by the **legacy** pattern detectors. Phase 3A.5 cut them out of the brief and
#: out of the persona prompt, but `/api/chart` was still publishing them verbatim — and a cách cục
#: verdict a client can read is a production assertion whether or not a sentence was built from it.
#: They stay on the computed chart (the regression comparison needs them) and leave at the boundary.
#: The path is ``(container key, field)``; an empty container means the chart root.
_LEGACY_PATTERN_FIELDS = (
    ("highlights", "cachCuc"),
    ("highlights", "chinhTinhFamilies"),
    ("", "cachCucSatTinh"),
    ("luuNien", "cachCucSatTinh"),
)


def _pattern_payload(chart: dict) -> dict:
    """The chart's V2 concepts, as the claim layer licenses them.

    Built from :func:`claims.build`, so a client reads exactly what a sentence is allowed to say.
    S2.6 splits the payload by ontology type for the same reason the claims are split: a client that
    receives a star family in the ``claims`` array will render it as a cách, and then the correction
    has been undone at the boundary. There is deliberately no "absent" list — a reading does not tell
    you which cách you do not have, and neither does its API.

    ``deprecated`` is how a legacy consumer is answered: the retired V1 ids with what replaced them,
    never the old semantics (§13).
    """
    claim_set = claims.build(chart)
    return {
        "registryId": v2.REGISTRY_ID,
        "registryVersion": v2.REGISTRY_VERSION,
        "registryHash": v2.MANIFEST.hash,
        "registryV1Id": f"{patterns.REGISTRY_ID}@{patterns.REGISTRY_VERSION}",
        "registryV1Hash": patterns.REGISTRY_MANIFEST.hash,
        "coverageStatus": pattern_engine_v2._registry_coverage_status(),  # noqa: SLF001
        "snapshotId": claim_set.snapshot_id,
        "claims": [claim.to_dict() for claim in claim_set.by_kind(claims.KIND_PATTERN)],
        "starFamilies": [claim.to_dict() for claim in claim_set.by_kind(claims.KIND_STAR_FAMILY)],
        "descriptiveConfigurations": [
            claim.to_dict() for claim in claim_set.by_kind(claims.KIND_DESCRIPTIVE)
        ],
        "palaceStates": [claim.to_dict() for claim in claim_set.by_kind(claims.KIND_PALACE_STATE)],
        "sourcePending": [
            record.to_dict() for record in claim_set.rejected
            if record.violation_code == claims.VIOLATION_PATTERN_SOURCE_PENDING
        ],
        "deprecated": [v2.deprecation_metadata(old_id) for old_id in sorted(v2.LEGACY_MIGRATION)],
    }


def _public_chart(chart: dict) -> dict:
    """One chart as the API may publish it — legacy pattern verdicts out, licensed claims in.

    Mutating in place would corrupt the computed body every other consumer keys its snapshot off, so
    the two containers that change are copied and everything else is shared.

    The pattern block is best-effort; the strip is not. If the claim layer cannot build, the client
    gets a chart with no cách cục at all rather than the old unlicensed answer as a fallback — losing
    the data is recoverable, and re-publishing an unattributable verdict is the defect this removes.
    """
    out = dict(chart)
    for container, key in _LEGACY_PATTERN_FIELDS:
        if not container:
            out.pop(key, None)
            continue
        holder = out.get(container)
        if isinstance(holder, dict) and key in holder:
            holder = dict(holder)
            holder.pop(key, None)
            out[container] = holder
    periods = out.get("daiVan")
    if isinstance(periods, list):
        out["daiVan"] = [
            {k: v for k, v in period.items() if k != "cachCucSatTinh"}
            if isinstance(period, dict) else period
            for period in periods
        ]
    try:
        out["patterns"] = _pattern_payload(chart)
    except _CHART_ERRORS + (AttributeError, KeyError, TypeError):
        _log.exception("fate_reader: pattern payload failed")
    return out


def register_api(bp) -> None:
    @bp.route("/config", strict_slashes=False)
    def config():
        return jsonify(
            {
                "ai": llm.is_enabled(),
                # Whether a failover copy of luna is configured. The reading layer works either way —
                # this is the difference between an outage of luna's shared Azure resource costing
                # every reading and costing nothing, so it is worth being able to see from outside.
                "aiBackup": llm.has_backup(),
                "aspects": llm.aspects(),
                # How the summary layer is split into progressively-loaded groups, in request order.
                # The client renders one group per response, so it needs to know how many there are
                # (to show "3/11 sections read") and which keys each holds (to place a card in the
                # canonical order however the groups arrive) without hardcoding a copy of the plan.
                "aspectGroups": llm.summary_groups(),
                # Server-token voice dictation for the chat: needs Azure Speech (to recognise) and
                # luna (to tidy the transcript). When off the client falls back to the browser's own
                # recogniser where available, per the platform degradation rule.
                "voice": speech.is_enabled() and llm.is_enabled(),
                # Voice entry of the birth data on the form, reported separately from ``voice``
                # above because it needs strictly less: the transcript is read by the deterministic
                # parser in ``birth_speech``, and luna is only asked for the fields the rules could
                # not see. Folding the two together would hide the whole feature on a deployment
                # that has Speech and no model, where it works perfectly.
                "voiceBirth": speech.is_enabled(),
                # Which Speech resources exist and whether each is answering. Same reasoning as
                # emailResources below: dictation that quietly moved to the backup still works, so
                # a primary that has been dead for weeks leaves no other trace.
                "voiceResources": speech.resources_status(),
                # The Speech SDK bundle the client loads on demand for Azure recognition. Gated on
                # Speech alone: the form's voice entry needs the recogniser without needing the
                # model, so requiring both here would leave that control with no SDK to load.
                "speechSdk": _speech_sdk_url() if speech.is_enabled() else "",
                # The versioned ruleset every chart is cast under, so a client can show which rules
                # (Tứ Hóa table, day boundary, time basis, timezone assumption) produced a chart.
                "ruleset": tuvi.ruleset(),
                # Whether accounts + saving are available: sign-in must be configured (so a user can
                # own charts) and a database must be configured (so there is somewhere to keep them).
                "auth": auth.is_configured(),
                "save": auth.is_configured() and store.is_configured(),
                # Whether the reader can email selected sections of the result to someone. Needs the
                # ACS email resource (its own connection string + verified sender), independent of
                # everything else — losing it hides only the share panel.
                "email": mailer.is_configured(),
                # Which ACS email resources exist and whether each is answering. Same reasoning as
                # MeetingApp's acsResources: a silent fallback is how a dead primary goes unnoticed.
                "emailResources": mailer.resource_status(),
                # Whether the reader can export the picked sections as a PDF file. Needs only the
                # server-side renderer (fpdf2 + its embedded Unicode font), so it is independent of
                # ACS email — losing either capability leaves the other's panel working.
                "pdf": pdf.is_available(),
                # Phase 4A §27 — the new claim-first composition, and whether it is authoritative
                # yet. ``newFramework`` is always *buildable* (it needs no configuration at all);
                # the flag says whether Sections 1–4 of a served reading come from it. Reported so a
                # cutover can be seen from outside rather than inferred from the prose, which is the
                # only way anyone would notice a half-migrated report.
                "reportComposition": {
                    "version": composition_registry.COMPOSITION_VERSION_ID,
                    "registryHash": composition_registry.registry_hash(),
                    "sections": list(composition_registry.DEFINITION.sections),
                    "futureSections": list(composition_registry.DEFINITION.future_sections),
                    "newFrameworkAuthoritative": new_framework_authoritative(),
                    "frameworks": list(composition_registry.FRAMEWORKS),
                    # Which pipeline a reading served *right now* comes from. Reported beside the
                    # flag rather than instead of it, because the two disagreeing is precisely the
                    # bug this wiring closed: for a whole phase the flag said NEW while every served
                    # report was OLD, and /config was the only place anyone could have noticed.
                    "activePipeline": authority.active_pipeline(),
                },
                # The presentation switch, reported separately from the pipeline switch and never
                # folded into it. A reader is served one astrology (``activePipeline``) in one of two
                # layouts (``presentationMode``); collapsing the two into a single "mode" is how a
                # layout change and a semantics change become indistinguishable from outside.
                "userReading": {
                    "enabled": authority.user_reading_ui_enabled(),
                    "presentationMode": authority.presentation_mode(),
                    "presentationVersion": user_reading.vocab.PRESENTATION_VERSION,
                    # Buildable regardless of the flag — the endpoint answers so the experience can
                    # be reviewed before it is switched on, which is the whole point of shipping it
                    # dark. Availability is not authority.
                    "available": True,
                    # §57 — the sections the loading checklist names while a reading is being
                    # built, so the client can show the whole list before the first call answers.
                    # Contents, never internal stages; see ``user_reading.section_plan``.
                    "sectionPlan": user_reading.section_plan(),
                },
                # The **structure** switch, reported as a third thing again for the same reason the
                # presentation switch is not folded into the pipeline switch: a reader is served one
                # astrology, in one presentation, arranged one of two ways. ``available`` is true
                # regardless of the flag — the endpoints answer so the structure can be reviewed
                # before it is switched on — and ``authoritative`` is the only line that says what a
                # reader actually gets.
                "readingStructure": {
                    "authoritative": authority.reading_structure_v2_enabled(),
                    "structure": authority.reading_structure(),
                    "flag": authority.READING_STRUCTURE_V2_FLAG,
                    "available": True,
                    "structureVersion": reading_v2.STRUCTURE_VERSION,
                    # The digest of the modules that decide what a reading says. The page keys its
                    # own stored readings on it, so a deploy that changes the logic drops them and a
                    # deploy that does not leaves them alone. See ``reading_v2._logic_version``.
                    "logicVersion": reading_v2.LOGIC_VERSION,
                    # §57 — the sections the loading checklist names while a V2 reading is being
                    # built. Reported here rather than reused from ``userReading.sectionPlan``
                    # above: that plan lists the V1 feed's sections, and a checklist naming parts
                    # of a page this structure does not build is worse than no checklist at all.
                    "sectionPlan": reading_v2.section_plan(),
                    # §57 — the stages *inside* "Dựng bản đọc". ``sectionPlan`` says what the reader
                    # is about to be shown; this says what is being worked out while they wait for
                    # it, which is the half of the wait that used to have one motionless entry over
                    # it. Served before the build starts so the whole list can be on screen while
                    # the first stage runs. See ``reading_v2.build_plan``.
                    "buildPlan": reading_v2.build_plan(),
                    # The information architecture with no chart in front of it: parts, the six
                    # overview cards, the five axes and which palaces each reads. A client renders
                    # the server's answer rather than keeping a second copy of the hierarchy.
                    "manifest": reading_v2.structure_manifest(),
                },
            }
        )

    @bp.route("/composition", strict_slashes=False)
    def composition_definition():
        """§2 — the section list, so a client can read what the server decided rather than guess."""
        return jsonify(composition_registry.manifest())

    @bp.route("/speech/token", methods=["POST"])
    def speech_token():
        """Mint a short-lived Azure Speech authorization token for in-browser recognition.

        The subscription key never leaves the server; the browser gets only a ~10-minute token, the
        same pattern MasterBuilder and the Translator use.
        """
        if not speech.is_enabled():
            return jsonify({"error": "unavailable", "message": "Speech is not configured."}), 503
        try:
            token, region = speech.mint_token()
        except speech.SpeechError as exc:
            return jsonify({"error": "unavailable", "message": str(exc)}), 502
        return jsonify({"token": token, "region": region})

    @bp.route("/api/voice", methods=["POST"])
    def voice():
        """Tidy a dictated voice transcript into one clear chat question with the LLM.

        Body: ``{ "transcript": "...", "lang": "vi"|"en" }``. Returns ``{ "text": "..." }`` — the
        cleaned-up question the client drops into the chat box. Reports a clean 503/502 when luna is
        unconfigured or unreachable, never a 500.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["voice_off"]}), 503
        transcript = data.get("transcript")
        if not isinstance(transcript, str) or not transcript.strip():
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_transcript"]}), 400
        try:
            text = llm.format_dictation(transcript, lang)
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        return jsonify({"text": text})

    @bp.route("/api/voice/birth", methods=["POST"])
    def voice_birth():
        """Read a dictated sentence into the birth fields the chart form asks for.

        Body: ``{ "transcript": "...", "lang": "vi"|"en" }``. Returns
        ``{ "fields": {...}, "source": "rules"|"rules+llm"|"llm"|"none", "complete": bool }`` —
        the form fills in whatever came back and leaves the rest alone.

        Deliberately **not** gated on the model, unlike ``/api/voice`` above: the parse is
        deterministic first (``birth_speech.parse_rules``) and only asks luna for the fields the
        rules could not see, so a deployment with Speech but no model still fills the form by
        voice. That is why ``/config`` reports this capability as ``voiceBirth`` — Speech alone —
        rather than folding it into ``voice``, which needs both.

        A sentence nothing could be read from is a `200` with empty ``fields`` and
        ``complete: false``, not an error: the client keeps the transcript on screen so the reader
        can see what was heard and correct it. Losing the words is the one outcome this must not
        have.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        transcript = data.get("transcript")
        if not isinstance(transcript, str) or not transcript.strip():
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_transcript"]}), 400
        try:
            result = birth_speech.parse(transcript, lang)
        except Exception:  # noqa: BLE001 — a parser must never cost the reader their dictation
            _log.exception("fate_reader: birth speech parse failed")
            result = {"fields": {}, "source": "none", "complete": False}
        result["transcript"] = transcript.strip()
        return jsonify(result)

    @bp.route("/api/chart", methods=["POST"])
    def chart():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        birth, error = _read_birth(data, lang)
        if error:
            return jsonify({"error": "invalid_request", "message": error}), 400
        try:
            view_year = data.get("viewYear")
            view_year = int(view_year) if view_year not in (None, "") else None
            result = tuvi.build_chart(
                birth["day"], birth["month"], birth["year"], birth["hour"], birth["gender"],
                view_year=view_year,
            )
        except (ValueError, KeyError) as exc:
            return jsonify({"error": "invalid_request", "message": str(exc)}), 400
        chart_dict = result.to_dict()
        # §4: every consumer of this chart must be demonstrably reading the same computed body, so
        # the identity of that body travels with it. Degrades to an absent key rather than a 500 —
        # a provenance stamp must never be able to cost a reader their chart.
        try:
            chart_dict["provenance"] = canon.provenance(chart_dict)
        except _CHART_ERRORS + (AttributeError, KeyError):
            _log.exception("fate_reader: provenance stamp failed")
        return jsonify({"birth": birth, "chart": _public_chart(chart_dict)})

    @bp.route("/api/translate", methods=["POST"])
    def translate_chart():
        """Translate a cast chart's Vietnamese display strings to English for the English UI.

        Returns ``{"translations": {<vi>: <en>}}``. Only meaningful for English readers; a Vietnamese
        request gets an empty map (the chart is already Vietnamese). Per the platform degradation
        rule, when luna is unconfigured the map still carries the deterministic glossary terms (the
        client falls back to the Vietnamese original for anything absent), so the page never breaks.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if lang != "en":
            return jsonify({"translations": {}})
        try:
            translations = translate.translate_chart(chart)
        except translate.TranslateError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        return jsonify({"translations": translations})

    @bp.route("/api/interpret", methods=["POST"])
    def interpret():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        # "Làm mới": the reader is telling us this reading is stale (the chart was corrected, or the
        # answer was poor). Dropping the cached keys is what makes the call below a real luna call.
        if _wants_refresh(data):
            cache.invalidate_aspects(chart, lang)
        try:
            with cache.foreground():
                aspects = cache.reading(
                    "aspects", lang, "", chart, lambda: llm.interpret_aspects(chart, lang)
                )
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        except _CHART_ERRORS:
            # A chart that is the right shape for JSON but not for the engine reaches the pure
            # helpers and throws there. That is a bad request, not a server fault, so it must
            # never be a 500 with a traceback.
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        # The reader is now looking at the summaries; warm each aspect's deep reading in the
        # background so expanding a card is instant.
        cache.warm_aspect_details(chart, lang)
        return jsonify({"aspects": aspects})

    @bp.route("/api/interpret/group", methods=["POST"])
    def interpret_group():
        """One **group** of aspect summaries, so the panel fills in as the reading is produced.

        Body: ``{chart, lang, group: <int>, refresh?}``. Returns
        ``{group, keys[], aspects{key: summary}, groups: <total>, last: bool}``.

        All eleven summaries in one call meant one long wait with nothing on screen, and one way to
        fail: a slow call timed out and the whole panel said "connection error". A group is 2-3
        aspects, answered in a few seconds, cached under its own key and rendered on arrival — so
        the reader reads the first three while the rest are still being written, and a group that
        fails costs only its own cards, with a retry of its own.

        Groups are served from a whole-panel ``aspects`` reading when one is already cached, so a
        chart read before this route existed (or warmed as a batch) costs no new model call.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        try:
            index = int(data.get("group"))
        except (TypeError, ValueError):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["bad_group"]}), 400
        groups = llm.summary_groups()
        keys = llm.summary_group(index)
        if not keys:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["bad_group"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        last = index == len(groups) - 1
        if _wants_refresh(data):
            # The first group carries the whole panel's refresh — it drops the batch reading and
            # every deep reading behind the summaries, exactly like /api/interpret does. Each group
            # additionally drops its own key, so the order the groups arrive in cannot matter.
            if index == 0:
                cache.invalidate_aspects(chart, lang)
            else:
                cache.invalidate("aspect_group", lang, index, chart)
        else:
            cached = cache.peek("aspects", lang, "", chart)
            # Only when the batch reading has *every* key of this group: a partial one is a real
            # state (the model can omit keys, and interpret_aspects_subset stores "" for those and
            # only raises when all of them are empty), and serving it would blank those cards
            # permanently — the client drops empty summaries, so nothing would render, nothing
            # would fail, and every later request would peek the same hole. Falling through
            # generates this group under its own key instead.
            if isinstance(cached, dict) and all(cached.get(k) for k in keys):
                if last:
                    cache.warm_aspect_details(chart, lang)
                return jsonify({
                    "group": index,
                    "groups": len(groups),
                    "keys": keys,
                    "last": last,
                    "aspects": {k: cached.get(k, "") for k in keys},
                })
        try:
            with cache.foreground():
                aspects = cache.reading(
                    "aspect_group", lang, index, chart,
                    lambda: llm.interpret_aspects_subset(chart, keys, lang),
                )
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        except _CHART_ERRORS:
            # A chart that is the right shape for JSON but not for the engine reaches the pure
            # helpers and throws there. That is a bad request, not a server fault, so it must
            # never be a 500 with a traceback.
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        # Only once the reader has every summary do we start speculating on the deep readings — the
        # warm pool would otherwise be racing the groups still being written for the same quota.
        if last:
            cache.warm_aspect_details(chart, lang)
        return jsonify({
            "group": index,
            "groups": len(groups),
            "keys": keys,
            "last": last,
            "aspects": aspects if isinstance(aspects, dict) else {},
        })

    @bp.route("/api/aspect-detail", methods=["POST"])
    def aspect_detail():
        """A deep, structured reading of ONE life aspect, fetched when the reader expands its card.

        The summary-first UX: ``/api/interpret`` returns short per-aspect summaries; this returns the
        in-depth reading for a single ``aspect`` key on demand, so each call stays within the model's
        token budget and only the aspects the reader opens cost a call.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        key = str(data.get("aspect") or "").strip()
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        if _wants_refresh(data):
            cache.invalidate("aspect_detail", lang, key, chart)
        try:
            with cache.foreground():
                text = cache.reading(
                    "aspect_detail", lang, key, chart,
                    lambda: llm.interpret_aspect_detail(chart, key, lang),
                )
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        except _CHART_ERRORS:
            # A chart that is the right shape for JSON but not for the engine reaches the pure
            # helpers and throws there. That is a bad request, not a server fault, so it must
            # never be a 500 with a traceback.
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        return jsonify({"aspect": key, "detail": text})

    @bp.route("/api/synthesis", methods=["POST"])
    def synthesis_records():
        """The traceability layer for a cast chart: ruleset, records, cross-layer links, open gaps.

        Pure chart maths — no model call. It exists because a reading is only defensible if the
        record behind each sentence can be fetched and read: rule id, facts, source, authority level
        and the ``narrative_span_id`` the sentence belongs to. ``report=1`` returns the dependency
        report shape instead (what the old ruleset would have said, what was removed and why, and
        every combination still answering ``NO_SYNTHESIS_RULE``). ``basis=1`` returns the
        reader-facing appendix — which named rules were applied to this chart, on what, with their
        sources and the ruleset's decision for every contested combination.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        period = data.get("periodIndex")
        try:
            index = int(period) if period is not None else None
        except (TypeError, ValueError):
            index = None
        try:
            if data.get("basis"):
                return jsonify(synthesis.reading_basis(chart, index))
            if data.get("facts"):
                # The canonical fact layer on its own: the locked answers every later stage reads.
                return jsonify(canon.canonical_facts(chart, index))
            if data.get("report"):                return jsonify(synthesis.dependency_report(chart, index))
            if data.get("trace"):
                # The §1 audit view on its own: one row per transformation span, with the cycle,
                # both stems, the branch and every layer's derived palace.
                return jsonify(
                    {
                        "cycles": [c.to_dict() for c in synthesis.cycles(chart)],
                        "trace": synthesis.provenance_trace(
                            chart, index, data.get("focusLayer"), all_periods=True
                        ),
                    }
                )
            return jsonify(synthesis.synthesize_chart(chart, index))
        except _CHART_ERRORS:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400

    @bp.route("/api/validate", methods=["POST"])
    def validate_reading():
        """Check a piece of reading text against the ruleset, without generating anything.

        The same validator the generation path runs, exposed so a reviewer can paste a paragraph
        from an old PDF and be told exactly which rule it breaks and what the right answer is.

        Two shapes are accepted. ``text`` checks one passage. ``sections`` — ``{title: text}`` or a
        list of ``{title, text}`` — checks a **whole document**: every section on its own *and* the
        cross-section question no single section can answer, which is whether the same fact is
        rendered the same way everywhere. That is the check that catches "Kỷ là Thiên Tài" on one
        page and "Kỷ là Chính Tài" on another, and it is the cheapest of the lot.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        text = data.get("text")
        sections = data.get("sections")
        if not isinstance(chart, dict) or not (
            isinstance(text, str) or isinstance(sections, (dict, list))
        ):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        period = data.get("periodIndex")
        try:
            index = int(period) if period is not None else None
        except (TypeError, ValueError):
            index = None
        focus = data.get("focusLayer")
        try:
            if isinstance(sections, (dict, list)):
                items = (
                    [{"title": str(k), "text": str(v or "")} for k, v in sections.items()]
                    if isinstance(sections, dict)
                    else [
                        raw if isinstance(raw, dict) else {"title": "", "text": str(raw or "")}
                        for raw in sections
                    ]
                )
                violations = []
                for item in items:
                    for found in synthesis.validate_narrative(
                        str(item.get("text") or ""), chart, index,
                        focus if isinstance(focus, str) else None,
                    ):
                        violations.append({**found, "section": item.get("title", "")})
                violations.extend(synthesis.validate_document(items, chart, index))
            else:
                violations = synthesis.validate_narrative(
                    text, chart, index, focus if isinstance(focus, str) else None
                )
        except _CHART_ERRORS:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        return jsonify({"ok": not violations, "violations": violations, "count": len(violations)})

    @bp.route("/api/dai-van/periods", methods=["POST"])
    def dai_van_periods():
        """The readable đại vận periods alone — pure chart maths, no model call, instant.

        The overview above them is a 20-40s reading, and rendering nothing until it arrived meant
        the reader sat in front of an empty panel even though the list of periods (and every label
        on it) was already computable from the chart they were looking at. The client asks for this
        first, draws the periods, and slots the overview in when it lands.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        try:
            periods = llm.dai_van_periods(chart)
            parts = llm.dai_van_overview_parts(chart)
        except _CHART_ERRORS:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        return jsonify({"periods": periods, "parts": parts})

    @bp.route("/api/dai-van", methods=["POST"])
    def dai_van():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        if _wants_refresh(data):
            cache.invalidate_dai_van(chart, lang)
        try:
            with cache.foreground():
                summary = cache.reading(
                    "dai_van", lang, "", chart, lambda: llm.interpret_dai_van(chart, lang)
                )
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        except _CHART_ERRORS:
            # A chart that is the right shape for JSON but not for the engine reaches the pure
            # helpers and throws there. That is a bad request, not a server fault, so it must
            # never be a 500 with a traceback.
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        # Pre-generate every period's year-by-year detail in the background so tapping a period is
        # instant instead of a fresh 6000-token call.
        cache.warm_dai_van_details(chart, lang)
        try:
            periods = llm.dai_van_periods(chart)
        except _CHART_ERRORS:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        return jsonify({"summary": summary, "periods": periods})

    @bp.route("/api/dai-van/part", methods=["POST"])
    def dai_van_part():
        """ONE part of the đại vận overview, so the section fills in decade by decade.

        Body: ``{chart, lang, part: "<id>", refresh?}``. Returns
        ``{part, kind, periods[], text, parts[], last}``, where ``parts`` is the whole plan — the
        client asks for ``/api/dai-van/periods`` first, draws the decade buttons, then walks this
        list showing each part's title as it goes.

        The whole overview is one 60-150s answer and until it landed the reader had a spinner. Each
        part is two decades' paragraphs (or the closing picture), answered in a fraction of the
        time, cached under its own key and rendered on arrival — so đại vận 1 is on screen while 7
        is still being written, and a part that fails costs only its own paragraphs.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        part_id = str(data.get("part") or "").strip()
        try:
            parts = llm.dai_van_overview_parts(chart)
        except _CHART_ERRORS:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        part = next((p for p in parts if p["id"] == part_id), None)
        if part is None:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["bad_part"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        last = part is parts[-1]
        if _wants_refresh(data):
            # The first part carries the whole section's refresh — it drops the whole-section
            # reading and every period's detail, exactly like /api/dai-van does. Each part
            # additionally drops its own key, so the order the parts arrive in cannot matter.
            if part is parts[0]:
                cache.invalidate_dai_van(chart, lang)
            else:
                cache.invalidate("dai_van_part", lang, part["id"], chart)
        # The closing picture retells the technical paragraphs, so it is shown the ones already
        # written. They are cached by the time it is asked for (the client walks the parts in
        # order); if one is missing it simply retells from the chart brief instead.
        context = ""
        if part["kind"] == "story":
            earlier = [
                cache.peek("dai_van_part", lang, p["id"], chart)
                for p in parts
                if p["kind"] != "story"
            ]
            context = "\n\n".join(t for t in earlier if isinstance(t, str) and t.strip())
        try:
            with cache.foreground():
                text = cache.reading(
                    "dai_van_part", lang, part["id"], chart,
                    lambda: llm.interpret_dai_van_part(chart, part["id"], lang, context),
                )
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        except _CHART_ERRORS:
            # A chart that is the right shape for JSON but not for the engine reaches the pure
            # helpers and throws there. That is a bad request, not a server fault, so it must
            # never be a 500 with a traceback.
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        # The reader has the whole section once the last part lands; only then do we start
        # speculating on the per-decade details, which would otherwise race the parts still being
        # written for the same quota.
        if last:
            cache.warm_dai_van_details(chart, lang)
        return jsonify({
            "part": part["id"],
            "kind": part["kind"],
            "periods": part["periods"],
            "parts": parts,
            "last": last,
            "text": text,
        })

    @bp.route("/api/dai-van/detail", methods=["POST"])
    def dai_van_detail():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        try:
            index = int(data.get("index"))
        except (TypeError, ValueError):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["bad_period"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        if _wants_refresh(data):
            cache.invalidate("dai_van_detail", lang, index, chart)
        try:
            with cache.foreground():
                text = cache.reading(
                    "dai_van_detail", lang, index, chart,
                    lambda: llm.interpret_dai_van_detail(chart, index, lang),
                )
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        except _CHART_ERRORS:
            # A chart that is the right shape for JSON but not for the engine reaches the pure
            # helpers and throws there. That is a bad request, not a server fault, so it must
            # never be a 500 with a traceback.
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        return jsonify({"text": text})

    @bp.route("/api/chat", methods=["POST"])
    def chat():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        question = data.get("question")
        history = data.get("history") if isinstance(data.get("history"), list) else []
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_chat"]}), 503
        try:
            answer = llm.answer_question(chart, question, history, lang)
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        except _CHART_ERRORS:
            # A chart that is the right shape for JSON but not for the engine reaches the pure
            # helpers and throws there. That is a bad request, not a server fault, so it must
            # never be a 500 with a traceback.
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        return jsonify({"answer": answer})

    @bp.route("/api/share-email", methods=["POST"])
    def share_email():
        """Email selected sections of a reading (and, optionally, a chart image) to someone.

        Body: ``{ to, subject?, html, text?, chart?, lang }`` where ``html``/``text`` are the
        already-formatted body the client built from the sections the reader ticked, and ``chart`` is
        an optional ``data:image/png;base64,…`` URL of the rendered chart, attached to the message.

        Reports a clean 503 when the ACS email resource is unconfigured and 400 on a bad address or
        empty body, per the platform degradation rule — never a 500.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        if not mailer.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["email_off"]}), 503

        to = str(data.get("to", "")).strip()
        if not _EMAIL_RE.match(to):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["email_bad"]}), 400

        html = data.get("html")
        if not isinstance(html, str) or not html.strip():
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["email_empty"]}), 400

        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            text = re.sub(r"<[^>]+>", " ", html)

        subject = str(data.get("subject", "")).strip() or _MSG[lang]["email_subject"]

        attachments = _chart_attachment(data.get("chart"))

        # The reading itself, as the same PDF ``/api/export-pdf`` would hand back. The email body is
        # a readable cover — headline, strengths, watch-outs — and the full report rides with it as a
        # file, because a thousand-line report pasted into an inbox is clipped by every mail client
        # that has an opinion about message size.
        #
        # It is opportunistic on purpose. A renderer that is unavailable, or a chart the composer
        # rejects, must cost the reader their attachment and nothing else: the mail still goes, and
        # ``pdfAttached`` in the reply says plainly which of the two happened, rather than leaving the
        # sender to infer it from a message that looks identical either way.
        pdf_attached = False
        pdf_error = ""
        if data.get("attachPdf") and isinstance(data.get("chartData"), dict):
            try:
                blob, _framework = _render_report_pdf(data, lang)
            except _PdfBuildError as exc:
                pdf_error = exc.message
                _log.warning("fate_reader: share-email PDF attachment skipped: %s", exc.message)
            else:
                if len(blob) <= _MAX_ATTACH_BYTES:
                    attachments.append({
                        "name": str(data.get("pdfName") or "").strip() or "fate-reader.pdf",
                        "contentType": "application/pdf",
                        "contentInBase64": base64.b64encode(blob).decode("ascii"),
                    })
                    pdf_attached = True
                else:
                    pdf_error = _MSG[lang]["pdf_fail"]
                    _log.warning("fate_reader: share-email PDF too large (%d bytes)", len(blob))

        try:
            message_id = mailer.send(to, subject, html, text, attachments or None)
        except mailer.MailError:
            return jsonify({"error": "mail", "message": _MSG[lang]["email_fail"]}), 502
        except mailer.MAIL_ERRORS:
            return jsonify({"error": "mail", "message": _MSG[lang]["email_fail"]}), 502
        return jsonify({"ok": True, "id": message_id, "pdfAttached": pdf_attached,
                        "pdfError": pdf_error})

    @bp.route("/api/report", methods=["POST"])
    def authoritative_report():
        """**The** served report document, from whichever pipeline the server says is authoritative.

        Body: ``{chart, lang, sections?, topics?, periodIndex?, year?}``. Answers
        ``{framework, newFrameworkAuthoritative, ...}`` and, under ``NEW_FRAMEWORK_V1``, the composed
        Sections 1–8 with their deterministic lines.

        This route exists so the page has one server-owned answer to "which report am I showing?".
        The client may render ``framework`` and must not reconstruct it: routing is a server
        decision, and a browser that recomputes it is a second pipeline selector that will one day
        disagree with the first (§4).

        Under ``OLD_REPORT`` this returns the marker and no sections, because the old report has no
        server-side document — it is assembled by the page from the existing reading routes, exactly
        as it was before this route existed. That is not the client choosing: the client is being
        *told* which pipeline to assemble, and under ``NEW`` it is told to render what is here.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        period = data.get("periodIndex")
        try:
            decade_index = int(period) if period not in (None, "") else None
        except (TypeError, ValueError):
            decade_index = None
        year = data.get("year")
        try:
            year = int(year) if year not in (None, "") else None
        except (TypeError, ValueError):
            year = None
        try:
            document = authority.build_authoritative_report(
                chart,
                old_document=lambda: {"sections": [], "clientAssembled": True},
                decade_index=decade_index,
                year=year,
                requested_sections=data.get("sections"),
                requested_topics=data.get("topics"),
            )
        except authority.AuthorityError:
            # §10 — fail closed. The old report is not served as a consolation prize; the operator
            # rolls the flag back and that is a decision someone took, not one this line hid.
            _log.exception("fate_reader: authoritative report build failed")
            return jsonify({"error": "report", "message": _MSG[lang]["report_fail"]}), 502
        except _CHART_ERRORS:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        document["newFrameworkAuthoritative"] = authority.new_framework_authoritative()
        return jsonify(document)

    @bp.route("/api/user-reading", methods=["POST"])
    def user_reading_view():
        """``USER_READING_MODE`` — the overview-first reading, built and owned by the server.

        Body: ``{chart, year?, periodIndex?}``. Answers the :class:`user_reading.UserReading`
        payload: identity, overview, navigation, the eight primary cards, the secondary set, the
        decade timeline, the current decade and the viewing year.

        Three things about this route are deliberate.

        **It is not a second pipeline.** The document is built by ``composition.build_report``
        through the same authority module as ``/api/report``, so the reading a normal user sees and
        the one an auditor sees are provably the same document — same ``semanticSnapshotId``, same
        claims — differing only in what is shown first.

        **It is not the technical report with fields hidden.** The response carries no subsection
        layers, no technical line arrays and no claim catalogue. Level 3 evidence is a separate
        request that most readers never make, which is what keeps first paint small (§59).

        **It answers whatever the presentation flag says.** The flag decides which experience the
        *page* offers, not whether this endpoint works: shipping the code dark is only meaningful if
        the experience can be reviewed before it is switched on. ``/config`` reports the flag, so a
        client still has one server-owned answer to "which presentation am I showing?".
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        period = data.get("periodIndex")
        try:
            decade_index = int(period) if period not in (None, "") else None
        except (TypeError, ValueError):
            decade_index = None
        year = data.get("year")
        try:
            year = int(year) if year not in (None, "") else None
        except (TypeError, ValueError):
            year = None
        try:
            document = authority.build_authoritative_composition(
                chart, decade_index=decade_index, year=year)
            if document is None:
                # Flag-off (OLD_REPORT) has no server-side document to read, so there is nothing to
                # present. §58/§70 — say so; never quietly build a second reading from somewhere
                # else, and never let the UI flag select the astrology pipeline.
                return jsonify({
                    "error": "pipeline",
                    "message": _MSG[lang]["report_fail"],
                    "activePipeline": authority.active_pipeline(),
                }), 409
            reading = user_reading.build(chart, year=year, decade_index=decade_index,
                                         report=document)
        except (authority.AuthorityError, user_reading.UserReadingError):
            _log.exception("fate_reader: user reading build failed")
            return jsonify({"error": "report", "message": _MSG[lang]["report_fail"]}), 502
        except _CHART_ERRORS:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        payload = reading.user_payload()
        payload["activePipeline"] = authority.active_pipeline()
        payload["userReadingUIAuthoritative"] = authority.user_reading_ui_enabled()
        return jsonify(payload)

    @bp.route("/api/user-reading/evidence", methods=["POST"])
    def user_reading_evidence():
        """Level 3 — the technical basis for one topic, fetched only when a reader opens it.

        Body: ``{chart, topicId, year?, readingId}``. ``readingId`` is the identity the overview was
        built under, and it is **checked**: a detail request that does not match the reading the
        page is showing is refused with ``409`` rather than answered from a freshly built one.

        That check is the whole reason this is a separate route rather than a bigger first payload.
        Lazy loading a fragment of a reading is only safe if the fragment cannot come from a
        different reading than the overview it appears beneath — §60's invariant, and the failure it
        prevents (an evidence panel quietly describing another chart) would be invisible to a reader
        and to every test that only checks status codes.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        topic_id = str(data.get("topicId") or "").strip()
        if not isinstance(chart, dict) or not topic_id:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        year = data.get("year")
        try:
            year = int(year) if year not in (None, "") else None
        except (TypeError, ValueError):
            year = None
        try:
            document = authority.build_authoritative_composition(chart, year=year)
            if document is None:
                return jsonify({"error": "pipeline", "message": _MSG[lang]["report_fail"],
                                "activePipeline": authority.active_pipeline()}), 409
            reading = user_reading.build(chart, year=year, report=document)
        except (authority.AuthorityError, user_reading.UserReadingError):
            _log.exception("fate_reader: user reading evidence build failed")
            return jsonify({"error": "report", "message": _MSG[lang]["report_fail"]}), 502
        except _CHART_ERRORS:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400

        expected = str(data.get("readingId") or "")
        if expected and expected != reading.semantic_snapshot_id:
            return jsonify({"error": "stale_reading",
                            "message": _MSG[lang]["report_fail"]}), 409
        payload = reading.evidence_payload(topic_id)
        if payload is None:
            return jsonify({"error": "not_found", "message": _MSG[lang]["report_fail"]}), 404
        return jsonify(payload)

    def _v2_reading_result(data: dict, lang: str):
        """Build the V2 reading for a posted chart. Returns ``(reading, None)`` or ``(None, error)``.

        ``error`` is a plain ``(body, status)`` pair rather than a Flask response, because this runs
        on a worker thread for the streaming branch below and ``jsonify`` needs an application
        context. :func:`_v2_reading` wraps it for the ordinary callers, so there is still exactly one
        place that decides how a V2 reading is built — the same reasoning that keeps
        ``build_authoritative_composition`` in one place.
        """
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return None, ({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}, 400)
        year = data.get("year")
        try:
            year = int(year) if year not in (None, "") else None
        except (TypeError, ValueError):
            year = None
        period = data.get("periodIndex")
        try:
            decade_index = int(period) if period not in (None, "") else None
        except (TypeError, ValueError):
            decade_index = None
        try:
            def produce():
                document = authority.build_authoritative_composition(
                    chart, decade_index=decade_index, year=year)
                if document is None:
                    raise _PipelineOff()
                # §57 — the two stages after the composition. The composition brackets its own (see
                # ``composition.build_report``); these two are bracketed here because they are the
                # route's calls, not the composition's, and between them they are ~2.6 s of the wait.
                with progress.stage(reading_v2.PROGRESS_COMPOSE_ID,
                                    reading_v2.PROGRESS_COMPOSE_LABEL):
                    base = user_reading.build(chart, year=year, decade_index=decade_index,
                                              report=document)
                with progress.stage(reading_v2.PROGRESS_STRUCTURE_ID,
                                    reading_v2.PROGRESS_STRUCTURE_LABEL):
                    return reading_v2.build(chart, year=year, decade_index=decade_index,
                                            report=document, reading=base)

            # One reading per (chart, year) per process, so the node requests this structure is
            # built around are answered from memory instead of paying a full rebuild each — the
            # difference between a tap that feels instant and one that costs several seconds.
            #
            # ``refresh`` is the reader pressing "Làm mới" on a section. It is read here rather than
            # at each route so the overview and a node cannot disagree about whether they are looking
            # at a rebuilt reading — the same reason this helper exists at all.
            reading = reading_v2.cached(chart, year=year, produce=produce,
                                        refresh=bool(data.get("refresh")))
        except _PipelineOff:
            return None, ({"error": "pipeline", "message": _MSG[lang]["report_fail"],
                           "activePipeline": authority.active_pipeline()}, 409)
        except (authority.AuthorityError, user_reading.UserReadingError,
                reading_v2.ReadingV2Error):
            _log.exception("fate_reader: reading structure V2 build failed")
            return None, ({"error": "report", "message": _MSG[lang]["report_fail"]}, 502)
        except _CHART_ERRORS:
            return None, ({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}, 400)
        return reading, None

    def _v2_reading(data: dict, lang: str):
        """:func:`_v2_reading_result` as Flask responses. ``(reading, None)`` or ``(None, response)``."""
        reading, error = _v2_reading_result(data, lang)
        if error is not None:
            body, status = error
            return None, (jsonify(body), status)
        return reading, None

    def _v2_overview_payload(reading) -> dict:
        """The overview answer for a built V2 reading. One shape for both branches of the route."""
        payload = reading.overview_payload()
        payload["activePipeline"] = authority.active_pipeline()
        payload["readingStructureV2Authoritative"] = authority.reading_structure_v2_enabled()
        # What the browser keys its own cache on. Sent with the reading rather than only from
        # ``/config`` so a payload can never be stored under a version that does not describe it —
        # the two calls can be minutes apart, and a deploy can land between them.
        payload["logicVersion"] = reading_v2.LOGIC_VERSION
        return payload

    #: §57 — the media type a client asks for when it wants to watch the build instead of waiting
    #: for it. Opt-in by ``Accept`` rather than by a body flag, so a client that has never heard of
    #: progress gets byte-identical behaviour to before and every existing caller is untouched.
    _PROGRESS_MEDIA_TYPE = "application/x-ndjson"

    def _stream_v2_reading(data: dict, lang: str):
        """``POST /api/user-reading/v2`` as NDJSON: stage events while it builds, then the answer.

        **Why the build runs on its own thread.** Progress has to leave the process while the work
        is still going, and the work is a single deep call stack — so something has to be free to
        write. The generator is the writer and the thread is the worker, with a queue between them.
        The thread is short-lived (seconds, bounded by the build itself) and the request thread
        would have been blocked for exactly that long anyway, so this costs one extra thread per
        in-flight build rather than one per request.

        **The reporter is installed inside the worker**, because :mod:`fate_reader.progress` is
        context-local: installing it out here would leave it on the request thread, where nothing
        builds anything.

        **Errors are delivered in-band.** The status line is long gone by the time a stage can fail,
        so the last object carries ``error``/``status`` and the client raises from it exactly as it
        does from a non-2xx JSON body. Anything else would turn a 409 into a silent success.
        """
        events: queue.Queue = queue.Queue()
        finished = object()
        outcome: dict = {}

        def sink(stage_id: str, label: str, state: str) -> None:
            events.put({"stage": stage_id, "label": label, "state": state})

        def work() -> None:
            try:
                with progress.reporting(sink):
                    reading, error = _v2_reading_result(data, lang)
                if error is not None:
                    body, status = error
                    outcome["error"] = dict(body, status=status)
                else:
                    outcome["payload"] = _v2_overview_payload(reading)
            except Exception as exc:  # noqa: BLE001 — a stream must end with an answer, never a hang
                _log.exception("fate_reader: streamed V2 reading failed")
                outcome["error"] = {"error": "report", "message": _MSG[lang]["report_fail"],
                                    "status": 502, "detail": str(exc)[:200]}
            finally:
                events.put(finished)

        def generate():
            worker = threading.Thread(target=work, name="fr-v2-build", daemon=True)
            worker.start()
            while True:
                item = events.get()
                if item is finished:
                    break
                yield json.dumps(item, ensure_ascii=False) + "\n"
            worker.join(timeout=1)
            yield json.dumps(outcome, ensure_ascii=False) + "\n"

        return Response(generate(), mimetype=_PROGRESS_MEDIA_TYPE, headers={
            "Cache-Control": "no-store",
            # Nothing in front of this app is nginx, but a buffering proxy is exactly the failure
            # that would turn a live checklist back into the single motionless entry this replaces —
            # and it would do it silently, since the reading still arrives.
            "X-Accel-Buffering": "no",
        })

    @bp.route("/api/user-reading/v2", methods=["POST"])
    def user_reading_v2():
        """``READING_STRUCTURE_V2`` — the life-axis overview. **Level 1 only.**

        Body: ``{chart, year?, periodIndex?}``. Answers Khối 0, the six Part 1 cards, the five life
        axes and the Part 3 timeline — every one of them collapsed. The deep reading of an axis, a
        palace drill-down, a Bát Tự dive, a decade and the year are **not** in this payload; each is
        one ``/api/user-reading/v2/section`` call, made only if a reader asks for it.

        That is the whole point of the route and it is measurable rather than asserted: on the
        reference chart this payload is ~28 KB against V1's ~248 KB, because V1 ships every card's
        level-2 body whether or not anyone opens it.

        Like ``/api/user-reading``, it answers whatever the flag says: the flag decides which
        structure the *page* renders, not whether this endpoint works, because shipping code dark is
        only meaningful if the result can be reviewed before it is switched on.

        **``Accept: application/x-ndjson`` asks to watch it build** (§57): the same work, answered as
        a stream of stage events followed by the same payload. The default is unchanged — one JSON
        object, one status code — so nothing that has ever called this route sees a difference.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        if _PROGRESS_MEDIA_TYPE in request.accept_mimetypes:
            return _stream_v2_reading(data, lang)
        reading, error = _v2_reading(data, lang)
        if error is not None:
            return error
        return jsonify(_v2_overview_payload(reading))

    @bp.route("/api/user-reading/v2/section", methods=["POST"])
    def user_reading_v2_section():
        """One lazily-loaded node of a V2 reading — level 2, and nothing above or below it.

        Body: ``{chart, nodeId, readingId, year?}``. ``readingId`` is **checked** against the
        reading this request rebuilds, and a mismatch is ``409`` rather than an answer from a fresh
        one. §23 of the brief: a detail may never be shown beside an overview built from a different
        semantic snapshot, and the failure it prevents — a palace essay describing a slightly
        different chart — is invisible to a reader and to any test that only reads status codes.

        Unknown node id is ``404``. The overview publishes ``lazy.nodeIds``, so a client never has
        to guess one, and a node that stops existing is a loud 404 rather than an empty panel.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        node_id = str(data.get("nodeId") or "").strip()
        if not node_id:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        reading, error = _v2_reading(data, lang)
        if error is not None:
            return error
        expected = str(data.get("readingId") or "")
        if expected and expected != reading.semantic_snapshot_id:
            return jsonify({"error": "stale_reading", "message": _MSG[lang]["report_fail"]}), 409
        payload = reading.node_payload(node_id)
        if payload is None:
            return jsonify({"error": "not_found", "message": _MSG[lang]["report_fail"]}), 404
        payload = dict(payload)
        payload["logicVersion"] = reading_v2.LOGIC_VERSION
        return jsonify(payload)

    @bp.route("/api/bazi-reading", methods=["POST"])
    def bazi_reading():
        """The **Bát Tự reading** for one chart — overview, topics, and the technical basis.

        Body: ``{chart}``. Everything is a pure function of that chart, so unlike the Tử Vi user
        reading there is no ``readingId`` to check and nothing to keep in step: two calls with the
        same chart return the same bytes, which is the property ``check_fate_reader_bazi.py`` pins.

        The payload is shaped for three disclosure levels, the same model the Tử Vi cards use (§24 —
        do not invent a second UX paradigm):

        * ``overview`` — Level 1. Nhật chủ, the strength verdict *in words*, a headline, a short
          reading, one strength, one watch-out, a CTA. Deliberately no ``Đắc lệnh ×`` / ``Thấu can ✓``
          / ``score``: those are true, they are not a reading, and §5 puts them at Level 3.
        * ``topics`` — Level 2, one ``BaziTopicInterpretation`` per topic that has rules behind it. A
          topic with nothing behind it is **absent**, never padded: a paragraph of general advice is
          worse than a missing card because the reader cannot tell the two apart.
        * ``states`` — Level 3. The gates, their evidence sentences, the seasonal states, the
          prominence derivations and both locked ruleset ids.

        ``overview.dungThan`` always reports ``DUNG_THAN_NOT_READY``: this deployment has no
        deterministic method for it (§10), so no Dụng/Hỷ/Kỵ conclusion is published — and the reader
        is told that rather than left to assume it was forgotten.

        No model is called on this path, so there is no ``enabled`` flag and no degraded mode: the
        reading is complete from locked canonical facts alone.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        try:
            payload = bazi_synthesis.reading(chart)
        except (bazi_states.BaziStateError, ten_gods.TenGodLookupError):
            # A chart whose locked Bát Tự facts are missing or unreadable. 422 rather than 500: the
            # request was well formed, the chart was not readable at this layer, and the rest of the
            # page must keep working — a capability disables only itself.
            _log.exception("fate_reader: bazi reading build failed")
            return jsonify({"error": "bazi_unavailable",
                            "message": _MSG[lang]["report_fail"]}), 422
        except _CHART_ERRORS:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        return jsonify(payload)

    def _reading_year(data: dict, chart) -> int | None:
        """The viewing year for the export: what the page asked for, else the chart's own.

        ``chart["viewYear"]`` is an object (``{year, age, …}``), so the plain ``int()`` fallback in
        :func:`user_reading.build` cannot read it — which is why the year is resolved here and passed
        in explicitly rather than left to be discovered.
        """
        for candidate in (data.get("year"),
                          ((chart or {}).get("viewYear") or {}).get("year")
                          if isinstance(chart, dict) else None):
            try:
                if candidate not in (None, ""):
                    return int(candidate)
            except (TypeError, ValueError):
                continue
        return None

    def _render_user_reading_pdf(data: dict, lang: str) -> tuple[bytes, str]:
        """The exported file, composed from **the reading on the reader's screen**.

        This is the whole of "the PDF must be what the website shows". The page renders
        :mod:`user_reading`; so does this, from the same ``build`` call with the same chart and the
        same viewing year, and :mod:`user_pdf` walks that payload in the order the page paints it.

        **There is no fallback to the technical report here, deliberately.** Substituting it on
        failure is what produced the defect: a reader got a document they had never seen, in a
        different order, with no indication that anything had been swapped. A failed export says so
        and can be retried; a silently different document cannot even be noticed.
        """
        chart = data.get("chartData")
        if not isinstance(chart, dict):
            raise _PdfBuildError(400, "invalid_request", _MSG[lang]["pdf_empty"])
        try:
            document = authority.build_authoritative_composition(
                chart, year=_reading_year(data, chart))
        except authority.AuthorityError as exc:
            _log.exception("fate_reader: user-reading PDF composition failed")
            raise _PdfBuildError(502, "report", _MSG[lang]["report_fail"]) from exc
        except _CHART_ERRORS as exc:
            raise _PdfBuildError(400, "invalid_request", _MSG[lang]["pdf_empty"]) from exc
        if document is None:
            # OLD is authoritative, so there is no user reading to export — and the page cannot
            # render one either (``/api/user-reading`` answers 409). The caller falls back to the
            # old document, which on that pipeline *is* what the reader is shown.
            return b"", ""
        try:
            reading = user_reading.build(chart, year=_reading_year(data, chart), report=document)
        except (authority.AuthorityError, user_reading.UserReadingError) as exc:
            _log.exception("fate_reader: user-reading PDF build failed")
            raise _PdfBuildError(502, "report", _MSG[lang]["report_fail"]) from exc
        except _CHART_ERRORS as exc:
            raise _PdfBuildError(400, "invalid_request", _MSG[lang]["pdf_empty"]) from exc
        body = user_pdf.build_document(reading.user_payload(), data)
        try:
            blob = pdf.build(body)
        except pdf.PdfError as exc:
            raise _PdfBuildError(400, "invalid_request", _MSG[lang]["pdf_empty"]) from exc
        except Exception as exc:  # noqa: BLE001 - a layout/font failure must degrade, never 500
            raise _PdfBuildError(502, "pdf", _MSG[lang]["pdf_fail"]) from exc
        return blob, str(document.get("framework") or "")

    #: How many opened nodes and evidence panels one export may name. A reader cannot open more than
    #: a few dozen; the cap is here so a malformed or hostile body cannot make the server resolve an
    #: unbounded list on a request thread the whole site shares.
    _MAX_OPEN = 200

    def _open_ids(data: dict, key: str) -> list[str]:
        """The ids the browser says are open, cleaned. Order preserved, duplicates dropped."""
        raw = data.get(key)
        if not isinstance(raw, list):
            return []
        out: list[str] = []
        seen: set[str] = set()
        for item in raw[:_MAX_OPEN]:
            value = str(item or "").strip()
            if value and value not in seen:
                seen.add(value)
                out.append(value)
        return out

    def _render_user_reading_v2_pdf(data: dict, lang: str) -> tuple[bytes, str]:
        """The exported file for ``READING_STRUCTURE_V2`` — **what the reader has open, and no more.**

        V1's export could take the whole payload because the page had the whole payload. V2's page
        does not: it arrives with level 1 and fetches a node at a time, so a file built from the
        whole reading would hand back pages the reader has never seen. The owner asked for the
        opposite — "xuất đúng content được load lên trên màn hình, những gì không được load lên thì
        không xuất" — so the body carries ``openNodeIds`` and ``openTopicIds``, the ids the page is
        currently showing.

        **Ids in, text out.** Each id is resolved against the reading this request rebuilds, so the
        browser chooses the *subset* and the server still composes every word — the same division
        that makes ``_render_report_pdf`` discard posted ``sections``. An id that does not resolve is
        skipped rather than refused: it means the page is a moment out of step with this rebuild,
        which is not worth taking a reader's document away for.

        There is no fallback to another document here, for the reason :func:`_render_user_reading_pdf`
        gives: a silently different file cannot even be noticed.
        """
        chart = data.get("chartData")
        if not isinstance(chart, dict):
            raise _PdfBuildError(400, "invalid_request", _MSG[lang]["pdf_empty"])
        year = _reading_year(data, chart)
        reading, error = _v2_reading({"chart": chart, "year": year}, lang)
        if error is not None:
            # ``_v2_reading`` answers in the shape a route returns. Here it has to become the
            # builder's own error type, so ``/api/share-email`` can swallow it exactly as it
            # swallows every other failed attachment.
            response, status = error
            payload = response.get_json(silent=True) or {}
            raise _PdfBuildError(status, str(payload.get("error") or "report"),
                                 str(payload.get("message") or _MSG[lang]["report_fail"]))

        nodes: dict[str, dict] = {}
        for node_id in _open_ids(data, "openNodeIds"):
            node = reading.node_payload(node_id)
            if node is not None:
                nodes[node_id] = node

        evidence: dict[str, dict] = {}
        topic_ids = _open_ids(data, "openTopicIds")
        if topic_ids:
            # Level 3 lives on the V1 reading, which is where ``/api/user-reading/evidence`` reads
            # it too — one evidence store, so an exported panel and an on-screen panel are the same
            # answer. Built only when a panel is actually open, because it is a second composition.
            try:
                document = authority.build_authoritative_composition(chart, year=year)
                base = (user_reading.build(chart, year=year, report=document)
                        if document is not None else None)
            except (authority.AuthorityError, user_reading.UserReadingError, *_CHART_ERRORS):
                _log.exception("fate_reader: V2 export could not build the evidence store")
                base = None
            if base is not None:
                for topic_id in topic_ids:
                    payload = base.evidence_payload(topic_id)
                    if payload is not None:
                        evidence[topic_id] = payload

        body = user_pdf.build_document_v2(reading.overview_payload(), data,
                                          nodes=nodes, evidence=evidence)
        try:
            blob = pdf.build(body)
        except pdf.PdfError as exc:
            raise _PdfBuildError(400, "invalid_request", _MSG[lang]["pdf_empty"]) from exc
        except Exception as exc:  # noqa: BLE001 - a layout/font failure must degrade, never 500
            raise _PdfBuildError(502, "pdf", _MSG[lang]["pdf_fail"]) from exc
        return blob, str(reading.framework or "")

    def _render_report_pdf(data: dict, lang: str) -> tuple[bytes, str]:
        """Compose the document for ``data`` and render it to PDF bytes.

        Shared by ``/api/export-pdf`` (which returns the file) and ``/api/share-email`` (which
        attaches it), so the downloaded file and the emailed one are the same bytes from the same
        pipeline. Two routes each doing their own compose is exactly how a page on NEW and a PDF on
        OLD ship together unnoticed (§3, §4, §9) — one builder means they cannot disagree.

        **Which document depends on which page the reader is on**, and that is the point. With
        ``READING_STRUCTURE_V2`` authoritative — production's state — the export is the V2 reading as
        the reader currently has it open (:func:`_render_user_reading_v2_pdf`). With only the
        user-reading presentation live the export is that reading, section for section
        (:func:`_render_user_reading_pdf`). With both off, the page *is* the technical presentation
        and the export stays the technical report, unchanged. One rule, read once: export what is on
        screen. The order of these three branches is the same order ``fate_reader.index()`` picks a
        template in, so the file and the page cannot land on different structures.

        Raises :class:`_PdfBuildError` carrying the HTTP shape the caller should report.
        """
        if not pdf.is_available():
            raise _PdfBuildError(503, "unavailable", _MSG[lang]["pdf_off"])
        if authority.reading_structure_v2_enabled():
            return _render_user_reading_v2_pdf(data, lang)
        if authority.user_reading_ui_enabled():
            blob, framework = _render_user_reading_pdf(data, lang)
            if blob:
                return blob, framework
        try:
            # One call, one decision. Note what this does *not* do: read the flag. It asks the
            # router and branches on the answer, so the PDF cannot end up on a different pipeline
            # from the page even if someone later changes how the flag is spelled.
            document = authority.build_authoritative_report(
                data.get("chartData"),
                old_document=lambda: _with_basis(_document_gate(data), lang),
            )
        except authority.AuthorityError as exc:
            _log.exception("fate_reader: authoritative PDF build failed")
            raise _PdfBuildError(502, "report", _MSG[lang]["report_fail"]) from exc
        except _CHART_ERRORS as exc:
            raise _PdfBuildError(400, "invalid_request", _MSG[lang]["pdf_empty"]) from exc

        framework = str(document.get("framework") or "")
        if document.get("framework") == authority.PIPELINE_NEW:
            # Keep the reader's presentation envelope (title, chart image, footer) and replace the
            # body wholesale: under NEW the document *is* Sections 1–8, in composition order, and
            # the posted rows are discarded rather than merged. A merge would be the browser's
            # assembly surviving a cutover it was never part of.
            data = {k: v for k, v in data.items() if k != "sections"}
            data["sections"] = ([{"title": composition_registry.COMPOSITION_VERSION_ID,
                                  "lines": list(document.get("legend") or [])}]
                                if document.get("legend") else [])
            data["sections"] += [
                {"title": section.get("title") or section.get("id") or "",
                 "lines": list(section.get("lines") or [])}
                for section in document.get("sections") or []
            ]
        else:
            data = document
        try:
            blob = pdf.build(data)
        except pdf.PdfError as exc:
            raise _PdfBuildError(400, "invalid_request", _MSG[lang]["pdf_empty"]) from exc
        except Exception as exc:  # noqa: BLE001 - a layout/font failure must degrade, never 500
            raise _PdfBuildError(502, "pdf", _MSG[lang]["pdf_fail"]) from exc
        return blob, framework

    @bp.route("/api/export-pdf", methods=["POST"])
    def export_pdf():
        """Render the reading the reader is looking at as a PDF file and return it as a download.

        Body: ``{ title, subtitle, note?, noteLabel?, footer?, chartCaption?, sections: [{title,
        lines: [...]}], chart?, chartData?, year?, openNodeIds?, openTopicIds?, lang }``. ``chart``
        is an optional ``data:image/png;base64,…`` URL drawn on a page of its own, ``chartData`` is
        the chart object itself — the one field the document is actually composed from — and ``year``
        is the viewing year the page is showing, so the export cannot land on a different one.

        ``openNodeIds`` and ``openTopicIds`` are how a lazily-loaded page says what it is *currently
        showing*: under ``READING_STRUCTURE_V2`` the reader has fetched only the nodes they opened,
        and the file is those and nothing else. They name ids, never content — the document's words
        are always the server's (see :func:`_render_user_reading_v2_pdf`). Sent by a V1 page they are
        simply unused.

        **The document is chosen here, by the same router the page uses**, never by the posted rows.
        With the user-reading presentation live the file is that reading, in the page's own order;
        otherwise it is the authoritative report, as before. Either way the ``sections`` in the body
        are discarded: a PDF built from rows the browser assembled would be the browser choosing the
        pipeline, and it is exactly how a page on NEW and a PDF on OLD would ship together unnoticed
        (§3, §4, §9).

        Answers 503 when the renderer is unavailable and 400 when nothing was selected, per the
        platform degradation rule — never a 500.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        try:
            blob, framework = _render_report_pdf(data, lang)
        except _PdfBuildError as exc:
            return jsonify({"error": exc.error, "message": exc.message}), exc.status
        return Response(
            blob,
            mimetype="application/pdf",
            headers={
                # The browser supplies its own name from the download link; this is the fallback for
                # anything that opens the URL directly.
                "Content-Disposition": 'attachment; filename="fate-reader.pdf"',
                "Content-Length": str(len(blob)),
                "Cache-Control": "no-store",
                # Which pipeline produced this file. In the header rather than in the PDF so that a
                # flag-off export is byte-for-byte the file the old route produced, while the served
                # pipeline is still observable from outside — the property whose absence let a flag
                # claim NEW for a whole phase while every artefact was OLD.
                "X-Fate-Reader-Framework": framework,
            },
        )



    @bp.route("/api/saved", methods=["GET"])
    def saved_list():
        lang = _lang(request.args)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        try:
            items = store.list_charts(user["sub"])
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        return jsonify({"charts": items})

    @bp.route("/api/saved", methods=["POST"])
    def saved_create():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        name = store.normalise_name(data.get("name"))
        if not name:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["need_name"]}), 400
        chart = data.get("chart")
        birth = data.get("birth")
        if not isinstance(chart, dict) or not isinstance(birth, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        try:
            saved = store.save_chart(
                user["sub"], name, {"birth": birth, "chart": chart},
                owner_name=user.get("name") or user.get("email") or "",
            )
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        # Precompute the đại vận overview, every period detail and each aspect's deep reading in the
        # background, so opening this saved chart later is instant.
        cache.warm_saved_chart(chart, lang)
        return jsonify(saved)

    @bp.route("/api/saved/<chart_id>", methods=["GET"])
    def saved_get(chart_id):
        lang = _lang(request.args)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        try:
            item = store.get_chart(user["sub"], chart_id)
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        if item is None:
            return jsonify({"error": "not_found", "message": _MSG[lang]["not_found"]}), 404
        return jsonify(item)

    @bp.route("/api/saved/<chart_id>", methods=["DELETE"])
    def saved_delete(chart_id):
        lang = _lang(request.args)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        try:
            removed = store.delete_chart(user["sub"], chart_id)
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        if not removed:
            return jsonify({"error": "not_found", "message": _MSG[lang]["not_found"]}), 404
        return jsonify({"ok": True})

    @bp.route("/api/saved/<chart_id>", methods=["PATCH"])
    def saved_rename(chart_id):
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        name = store.normalise_name(data.get("name"))
        if not name:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["need_name"]}), 400
        try:
            renamed = store.rename_chart(user["sub"], chart_id, name)
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        if renamed is None:
            return jsonify({"error": "not_found", "message": _MSG[lang]["not_found"]}), 404
        return jsonify(renamed)

    @bp.route("/api/saved/<chart_id>/progress", methods=["PUT"])
    def saved_progress(chart_id):
        # Auto-saved reading progress for a saved chart: which interpretation sections the reader has
        # opened (aspect summaries + expanded aspect details, đại vận overview + expanded periods),
        # so re-opening the chart later resumes from what they had already viewed. Owner-scoped and
        # DB-gated exactly like the rest of /api/saved; the body is sanitised in store.save_progress.
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        progress = data.get("progress")
        if not isinstance(progress, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        try:
            updated = store.save_progress(user["sub"], chart_id, progress)
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        if not updated:
            return jsonify({"error": "not_found", "message": _MSG[lang]["not_found"]}), 404
        return jsonify({"ok": True})

    # --- Compare against a saved chart (your own or another account's) ------

    @bp.route("/api/compare-targets", methods=["GET"])
    def compare_targets():
        """The saved charts offered as compare targets — the caller's own charts only."""
        lang = _lang(request.args)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        try:
            items = store.list_compare_targets(user["sub"])
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        return jsonify({"charts": items})

    @bp.route("/api/compare", methods=["POST"])
    def compare_charts():
        """Compare the posted (current) chart against one of the caller's **own** saved charts.

        Returns the deterministic tương hợp / xung khắc breakdown always, and an optional AI
        narrative (``analysis``) when luna is configured — mirroring the app's degradation rule so
        the comparison still works with the reading layer off. Another account's chart id is never a
        valid target (the load is scoped to the caller), so it resolves to a 404.

        ``analysis: false`` asks for the **breakdown alone**, and exists because the two halves have
        wildly different costs: the breakdown is pure Python over two cast charts and answers in
        milliseconds, while the narrative is a luna call of several seconds. Bundled, the reader
        waits for the slow half to see the fast one, behind a single "Đang so sánh…" that cannot say
        which half it is on. The page now asks for them separately and names each step, so the
        classical relationships are on screen almost immediately and the narrative arrives into a
        checklist entry of its own (see :func:`compare_analysis`).

        ``analysisAvailable`` is answered either way, because a client that skipped the narrative
        cannot otherwise tell "the model is off" from "you did not ask" — and a step named for work
        that will never happen is exactly the fabricated progress the loading rule forbids.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        chart = data.get("chart")
        other_id = str(data.get("otherId") or "").strip()
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not other_id:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_other"]}), 400
        try:
            other = store.get_compare_target(user["sub"], other_id)
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        if other is None or not isinstance(other.get("chart"), dict):
            return jsonify({"error": "not_found", "message": _MSG[lang]["other_not_found"]}), 404

        result = compare.compare(chart, other["chart"], lang)
        # "Làm mới": the reader wants this comparison produced again rather than served from the
        # cache — the narrative and the deep reading behind it both, since the panel is one thing.
        # Invalidating here even when the narrative is not asked for is deliberate: this is the call
        # that carries the reader's "Làm mới", and the narrative request that follows must not be
        # answered from the cache it just asked to be cleared.
        if _wants_refresh(data):
            cache.invalidate_compare(chart, other["chart"], lang)
        # The AI narrative is a bonus on top of the always-available deterministic result. A model
        # failure must not sink the comparison, so it is best-effort.
        analysis = ""
        if _wants_analysis(data) and llm.is_enabled():
            try:
                analysis = cache.compare_reading(
                    "compare", lang, chart, other["chart"],
                    lambda: llm.compare_charts(chart, other["chart"], result, lang),
                )
            except llm.LLMError:
                analysis = ""
            # The reader is now looking at this comparison; warm its deep reading in the background
            # so expanding "Luận giải chi tiết" is instant instead of another long luna call.
            cache.warm_compare_detail(chart, other["chart"], result, lang)
        return jsonify(
            {
                "comparison": result,
                "analysis": analysis,
                "analysisAvailable": llm.is_enabled(),
                "other": {
                    "id": other["id"],
                    "name": other["name"],
                    "owner": other.get("owner", ""),
                    "self": bool(other.get("self")),
                },
            }
        )

    @bp.route("/api/compare/analysis", methods=["POST"])
    def compare_analysis():
        """The AI narrative for a comparison, on its own, so the breakdown need not wait for it.

        The second half of the split described on :func:`compare_charts`. It recomputes the
        deterministic breakdown for the same pair rather than trusting one posted by the browser:
        the narrative is grounded in those classical relationships, and accepting them from the
        client would let a caller ground a model reply in relationships this engine never derived.
        Recomputing is cheap — it is the reason the split is worth making at all.

        Unlike ``/api/compare``, a model failure here is reported as a ``503`` instead of being
        swallowed: this route has nothing else to return, and a checklist entry that quietly settles
        with no narrative is the fabricated progress that the loading rule exists to prevent. It is
        the same shape ``/api/compare/detail`` already answers with for the same reason.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        chart = data.get("chart")
        other_id = str(data.get("otherId") or "").strip()
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not other_id:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_other"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        try:
            other = store.get_compare_target(user["sub"], other_id)
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        if other is None or not isinstance(other.get("chart"), dict):
            return jsonify({"error": "not_found", "message": _MSG[lang]["other_not_found"]}), 404

        result = compare.compare(chart, other["chart"], lang)
        if _wants_refresh(data):
            cache.invalidate_compare(chart, other["chart"], lang)
        try:
            analysis = cache.compare_reading(
                "compare", lang, chart, other["chart"],
                lambda: llm.compare_charts(chart, other["chart"], result, lang),
            )
        except llm.LLMError as exc:
            return jsonify({"error": "unavailable", "message": str(exc)}), 503
        cache.warm_compare_detail(chart, other["chart"], result, lang)
        return jsonify({"analysis": analysis})

    @bp.route("/api/compare/detail", methods=["POST"])
    def compare_detail():
        """A longer, reasoned deep-dive into the two charts' compatibility, fetched on demand when
        the reader expands "detailed interpretation".

        Recomputes the deterministic breakdown for the same pair (so the narrative stays grounded in
        the classical relationships) and hands it to :func:`llm.compare_charts_detail`. Requires the
        reading layer; degrades with a clear message when luna is unconfigured, like the rest.
        """
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        user = auth.current_user()
        if not user or not user.get("sub"):
            return jsonify({"error": "unauthorized", "message": _MSG[lang]["need_login"]}), 401
        if not store.is_configured():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        chart = data.get("chart")
        other_id = str(data.get("otherId") or "").strip()
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not other_id:
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_other"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        try:
            other = store.get_compare_target(user["sub"], other_id)
        except store.SAVE_ERRORS:
            return jsonify({"error": "unavailable", "message": _MSG[lang]["save_off"]}), 503
        if other is None or not isinstance(other.get("chart"), dict):
            return jsonify({"error": "not_found", "message": _MSG[lang]["other_not_found"]}), 404

        result = compare.compare(chart, other["chart"], lang)
        if _wants_refresh(data):
            cache.invalidate_compare_detail(chart, other["chart"], lang)
        try:
            detail = cache.compare_reading(
                "compare_detail", lang, chart, other["chart"],
                lambda: llm.compare_charts_detail(chart, other["chart"], result, lang),
            )
        except llm.LLMError as exc:
            return jsonify({"error": "unavailable", "message": str(exc)}), 503
        return jsonify({"detail": detail})


class _PdfBuildError(Exception):
    """A PDF could not be produced, carrying the HTTP shape the route should report.

    It exists so one builder can serve two routes with different failure policies: ``/api/export-pdf``
    turns it into the response, while ``/api/share-email`` swallows it and sends the mail without the
    attachment — a capability that is unavailable must disable only itself.
    """

    def __init__(self, status: int, error: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.error = error
        self.message = message


def _chart_attachment(chart) -> list[dict]:
    """Turn a posted ``data:image/…;base64,…`` chart URL into an ACS attachment list, or ``[]``.

    Tolerant by design: an absent, malformed or oversize image simply yields no attachment rather
    than failing the send, so the reader still gets the text they selected.
    """
    if not isinstance(chart, str) or not chart.startswith("data:image/"):
        return []
    try:
        header, b64 = chart.split(",", 1)
        content_type = header[len("data:"):].split(";", 1)[0] or "image/png"
        if len(base64.b64decode(b64, validate=True)) > _MAX_ATTACH_BYTES:
            return []
    except (ValueError, TypeError):
        return []
    ext = "png" if content_type.endswith("png") else "jpg"
    return [{"name": f"la-so.{ext}", "contentType": content_type, "contentInBase64": b64}]


def _read_birth(data: dict, lang: str = "vi") -> tuple[dict, str]:
    """Validate and normalise the posted birth data into ints + a gender string.

    ``minute`` is **optional and defaults to 0**, which is what lets every caller that predates it —
    a chart saved before the field existed, the legacy ``index.html`` intake, an older cached page
    still running the previous script — keep working unchanged rather than start failing validation.

    It is carried, echoed and stored, but deliberately **not** passed to :func:`tuvi.build_chart`:
    the giờ is a two-hour branch whose boundaries fall on whole hours, so no minute inside an hour
    can move it. Feeding it to the cast would therefore change nothing in the chart while changing
    every provenance stamp and cache key that is computed from one — an invalidation with no
    astrology behind it. The minute exists so the reading can print the birth time the reader
    actually entered; see ``fate_reader.md``.
    """
    msg = _MSG.get(lang, _MSG["vi"])
    try:
        day = int(data.get("day"))
        month = int(data.get("month"))
        year = int(data.get("year"))
        hour = int(data.get("hour"))
    except (TypeError, ValueError):
        return {}, msg["birth_nan"]

    raw_minute = data.get("minute")
    try:
        minute = 0 if raw_minute in (None, "") else int(raw_minute)
    except (TypeError, ValueError):
        return {}, msg["birth_nan"]

    gender_raw = str(data.get("gender", "")).strip().lower()
    if gender_raw in ("nam", "male", "m", "trai"):
        gender = "nam"
    elif gender_raw in ("nữ", "nu", "female", "f", "gái"):
        gender = "nữ"
    else:
        return {}, msg["gender"]

    if not (1 <= month <= 12):
        return {}, msg["month"]
    if not (1 <= day <= 31):
        return {}, msg["day"]
    if not (_MIN_YEAR <= year <= _MAX_YEAR):
        return {}, msg["year"]
    if not (0 <= hour <= 23):
        return {}, msg["hour"]
    if not (0 <= minute <= 59):
        return {}, msg["minute"]

    return {
        "day": day, "month": month, "year": year,
        "hour": hour, "minute": minute, "gender": gender,
    }, ""
