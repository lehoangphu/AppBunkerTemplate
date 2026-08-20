"""Route authority — the **one** place that decides which report pipeline a reader is served.

Phase 4A §27 built ``NEW_FRAMEWORK_V1`` beside the old report and put a flag in front of it. The
flag worked, and it changed nothing: ``FATE_READER_NEW_FRAMEWORK`` reached exactly one production
caller — ``/fate_reader/config`` — so it described an intention rather than selecting a pipeline. A
static audit found ``composition.build_report`` with **zero** production callers and the served
reading byte-identical with the flag on and off. A cutover switch that cannot change what is served
is not a cutover switch; it is a label, and shipping a cutover on the strength of it would have been
a cutover nobody could verify.

This module is the wiring that makes the flag authoritative, and nothing else:

* **One decision.** :func:`active_pipeline` is the only place in the app that reads the flag for
  routing purposes. Routes, templates and the client never re-derive it. Two flag checks are two
  pipelines waiting to disagree — the failure where the page comes from NEW and the PDF from OLD,
  which no reader could detect and no test that checks one path would catch.
* **The server chooses.** The client is told which framework it is being served
  (``framework``/``newFrameworkAuthoritative``) for display and debugging, and is never asked. Under
  ``NEW`` the export path rebuilds the document from the chart and **ignores the rows the client
  posted**, because a document assembled by the browser is the browser choosing the pipeline by
  another name.
* **It fails closed.** When the flag is on and the new composition raises, this module raises
  :class:`AuthorityError`. It does **not** quietly serve the old report. A hidden fallback makes
  authority unverifiable: the operator sees "NEW is live", the reader gets OLD, and nothing anywhere
  disagrees. Rollback is a flag, is instant, and is visible; a silent fallback is none of those.
* **It carries no astrology.** Routing state is not semantics, so ``semantic_snapshot_id`` and
  ``provenance_hash`` are untouched by anything here, and the flag is deliberately *not* folded into
  them. ``report_build_id`` remains the identity of a report implementation, which is what tells the
  two pipelines apart.

The old pipeline is passed in rather than reimplemented. That is the whole reason flag-off output is
provably unchanged: with the flag off this module calls the caller's own old builder and returns
what it returned, so "before wiring" and "after wiring, flag off" are the same code path with one
branch in front of it.
"""

from __future__ import annotations

import logging
import os

from . import composition, composition_registry as cr

_log = logging.getLogger(__name__)

#: Phase 4A §27 — the cutover switch. Off by default; a flag that defaults to on is a cutover nobody
#: chose. This module owns the name, and :mod:`fate_reader.api` re-exports it for compatibility.
NEW_FRAMEWORK_FLAG = "FATE_READER_NEW_FRAMEWORK"

#: The two pipelines a reader can be served, named exactly as the composition registry names them so
#: a marker in a served payload can be compared against the registry without a translation table.
PIPELINE_OLD = cr.FRAMEWORK_OLD
PIPELINE_NEW = cr.FRAMEWORK_NEW
PIPELINES = (PIPELINE_OLD, PIPELINE_NEW)

_TRUE = ("1", "true", "yes", "on")


class AuthorityError(RuntimeError):
    """The authoritative pipeline could not produce a report.

    Raised only under ``NEW``. The caller turns it into the product's ordinary controlled error;
    what it must never turn into is the old report (§10).
    """


def new_framework_authoritative() -> bool:
    """Whether ``NEW_FRAMEWORK_V1`` is authoritative for the served report.

    Read from the environment on every call rather than captured at import: the flag is an operator
    control and a rollback must not need a code change or a restart to be believed.
    """
    return (os.getenv(NEW_FRAMEWORK_FLAG) or "").strip().lower() in _TRUE


def active_pipeline() -> str:
    """The pipeline this request is served from. **The one routing decision in the app.**"""
    return PIPELINE_NEW if new_framework_authoritative() else PIPELINE_OLD


#: The **presentation** switch, and it is a different kind of thing from the one above.
#:
#: ``FATE_READER_NEW_FRAMEWORK`` chooses which pipeline computes the astrology.
#: ``FATE_READER_USER_READING_UI`` chooses only how the *result* is shown — overview-first reading
#: for a normal person, or the existing technical/audit presentation. Both presentations consume the
#: same ``NEW_FRAMEWORK_V1`` document, bind the same ``semantic_snapshot_id`` and quote the same
#: claims, so this flag cannot change a reading. That separation is the entire safety property of
#: the user-reading work, and it is why the two flags are deliberately not merged into one "mode":
#: a single switch that moved both would make "we changed the layout" and "we changed the astrology"
#: indistinguishable from outside, which is the one thing this codebase has consistently refused to
#: allow.
USER_READING_UI_FLAG = "FATE_READER_USER_READING_UI"


def user_reading_ui_enabled() -> bool:
    """Whether the progressive-disclosure reading UI is offered. **Presentation only.**

    Read from the environment on every call, for the same reason as the pipeline flag: it is an
    operator control, and an operator who turns it off expects the next request to obey.

    Default **off**. This flag ships dark: the code is deployed, the endpoint answers, and the live
    page is untouched until a human has reviewed the screenshots and chosen to enable it.
    """
    return (os.getenv(USER_READING_UI_FLAG) or "").strip().lower() in _TRUE


def presentation_mode() -> str:
    """Which presentation a page should render. Never which astrology it should contain."""
    return "USER_READING_MODE" if user_reading_ui_enabled() else "AUDIT_TECHNICAL_MODE"


#: The **structure** switch — a third kind of thing again, and deliberately a third flag.
#:
#: ``FATE_READER_NEW_FRAMEWORK`` chooses which pipeline computes the astrology.
#: ``FATE_READER_USER_READING_UI`` chooses whether the reader gets the reading UI or the audit view.
#: ``FATE_READER_READING_STRUCTURE_V2`` chooses, *within* the reading UI, whether the reading is
#: arranged as V1's topic feed or as V2's life axes with lazily-loaded detail. It selects a
#: composition of the same document — same ``semantic_snapshot_id``, same approved claims, same
#: product rules — so like the presentation flag it cannot change a reading, only its shape and the
#: moment each part of it is sent.
#:
#: Merging it into the presentation flag would have been cheaper and is exactly the mistake the
#: comment above warns about: "we rearranged the reading" and "we switched readers to the new
#: reading experience" would become one indistinguishable event, and the second is a decision a
#: human takes once the first has been reviewed.
READING_STRUCTURE_V2_FLAG = "FATE_READER_READING_STRUCTURE_V2"


def reading_structure_v2_enabled() -> bool:
    """Whether the life-axis reading structure is offered. **Composition and delivery only.**

    Default **off**, and it ships dark: the endpoints answer, the review URL renders, and every
    reader keeps the reading they have until a human has reviewed V2 and chosen to enable it. Read
    from the environment on every call, so a rollback needs no restart.
    """
    return (os.getenv(READING_STRUCTURE_V2_FLAG) or "").strip().lower() in _TRUE


def reading_structure() -> str:
    """Which reading structure a page should render. Never which astrology it should contain."""
    return "READING_STRUCTURE_V2" if reading_structure_v2_enabled() else "READING_STRUCTURE_V1"


def pipeline_cache_token() -> str:
    """The cache discriminator for the active pipeline (§12).

    ``OLD`` is the empty token on purpose. Both directions are still separated — a ``NEW`` entry is
    written under a key no ``OLD`` lookup can form, and vice versa — so a report cached under one
    pipeline can never be returned under the other. Leaving ``OLD`` empty additionally means merely
    *shipping* this wiring does not invalidate every reading already cached in production, which
    would have been a cache flush charged to real model calls for a change that is supposed to be
    invisible while the flag is off.
    """
    return "" if active_pipeline() == PIPELINE_OLD else PIPELINE_NEW


def build_authoritative_composition(chart: dict, *, decade_index: int | None = None,
                                    year: int | None = None,
                                    requested_sections=None, requested_topics=None) -> dict | None:
    """The raw ``NEW_FRAMEWORK_V1`` composition, or ``None`` when ``OLD`` is authoritative.

    :func:`_new_document` turns a composed report into the *served* document shape, which
    deliberately drops ``_sectionObjects`` — a JSON response has no business carrying live builder
    objects. The user-reading presentation needs exactly those objects, so this is the one accessor
    that hands them out, and it is here rather than in the presentation module for the reason the
    whole file exists: routing is one decision, taken once. A presentation layer that called
    ``composition.build_report`` directly would be a second place that decides which pipeline a
    reader is served, and the two would eventually disagree.

    ``None`` rather than an exception for ``OLD``, because "the old pipeline has no server-side
    document" is a normal, expected state and not a failure — the caller turns it into an honest
    answer instead of a 502.
    """
    if active_pipeline() != PIPELINE_NEW:
        return None
    try:
        return composition.build_report(
            chart,
            requested_sections=requested_sections,
            requested_topics=requested_topics,
            decade_index=decade_index,
            year=year,
        )
    except Exception as exc:  # noqa: BLE001 — deliberately wide, and deliberately fatal (§10)
        raise AuthorityError(str(exc)) from exc


def _new_document(chart: dict, *, decade_index: int | None, year: int | None,
                  requested_sections, requested_topics) -> dict:
    """``NEW_FRAMEWORK_V1`` as a served document: Sections 1–8 with their deterministic lines.

    One :class:`composition.PresentationState` spans the whole document, exactly as
    :func:`composition.render_lines` does, so the legend is emitted once and the standing explanatory
    copy is not reprinted per section (§21). Splitting the lines per section is a presentation
    detail of the export shape and changes no semantics: the same builders, the same state, the same
    order.
    """
    report = build_authoritative_composition(
        chart,
        requested_sections=requested_sections,
        requested_topics=requested_topics,
        decade_index=decade_index,
        year=year,
    )
    if report is None:  # pragma: no cover — only reachable if a caller bypasses active_pipeline()
        raise AuthorityError("NEW_FRAMEWORK_V1 không phải pipeline đang hiệu lực")

    state = composition.PresentationState()
    legend = list(composition.presentation_legend())
    state.legend_emitted = True
    for line in legend:
        state.first_time(line, where="LEGEND")

    sections: list[dict] = []
    try:
        for section in report["_sectionObjects"]:
            lines = list(composition.deterministic_section_lines(section, state))
            sections.append({
                "id": section.section_id,
                "title": section.title_vi,
                "lines": lines,
                "completeness": section.completeness,
                "sourceStatus": section.source_status,
            })
    except Exception as exc:  # noqa: BLE001 — a half-rendered NEW document is still a NEW failure
        raise AuthorityError(str(exc)) from exc

    return {
        "framework": PIPELINE_NEW,
        "legend": legend,
        "sections": sections,
        "composition": report["composition"],
        "compositionVersion": cr.COMPOSITION_VERSION_ID,
        "compositionRegistryHash": report["compositionRegistryHash"],
        "rendererVersion": cr.RENDERER_VERSION,
        "narrativePolicyVersion": cr.NARRATIVE_POLICY_VERSION,
        "semanticSnapshotId": report["semanticSnapshotId"],
        "provenanceHash": report["provenanceHash"],
        "reportBuildId": report["reportBuildId"],
        "status": report["status"],
    }


def build_authoritative_report(chart: dict | None, *, old_document,
                               decade_index: int | None = None, year: int | None = None,
                               requested_sections=None, requested_topics=None) -> dict:
    """Return the report the reader is actually served, from the authoritative pipeline.

    ``old_document`` is the caller's existing old-report builder — a callable taking no arguments, or
    the already-built old document. It is only consulted when ``OLD`` is authoritative, so turning
    the flag on cannot leave an old build running underneath, and turning it off runs precisely the
    code that ran before this module existed.

    Raises :class:`AuthorityError` when ``NEW`` is authoritative and cannot build. There is no path
    from here back to ``OLD`` while the flag is on.
    """
    pipeline = active_pipeline()
    if pipeline == PIPELINE_NEW:
        if not isinstance(chart, dict) or not chart:
            raise AuthorityError("NEW_FRAMEWORK_V1 cần dữ liệu lá số để dựng báo cáo")
        _log.info("fate_reader: serving %s (route authority)", PIPELINE_NEW)
        return _new_document(chart, decade_index=decade_index, year=year,
                             requested_sections=requested_sections,
                             requested_topics=requested_topics)

    document = old_document() if callable(old_document) else old_document
    if not isinstance(document, dict):
        document = {}
    out = dict(document)
    # The only thing routing adds to the old document: a marker saying which pipeline produced it.
    # Everything a reader sees is byte-identical to what the old path returned (§5).
    out["framework"] = PIPELINE_OLD
    return out


def routing_state() -> dict:
    """What ``/config`` and any debug view may say about routing. Display only — never a decision."""
    return {
        "newFrameworkAuthoritative": new_framework_authoritative(),
        "activePipeline": active_pipeline(),
        "frameworks": list(PIPELINES),
        "flag": NEW_FRAMEWORK_FLAG,
        "readingStructureV2Authoritative": reading_structure_v2_enabled(),
        "readingStructure": reading_structure(),
        "readingStructureFlag": READING_STRUCTURE_V2_FLAG,
    }
