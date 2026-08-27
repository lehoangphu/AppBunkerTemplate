"""Which HTTP routes are which user scenarios.

Instrumentation is declared **here**, in one table, rather than sprinkled through eleven apps'
route handlers. That follows the precedent ``app.py::_track_app_open`` already set for app opens,
and it is the right shape for the same reasons:

* **Apps stay unaware of tracking.** No app imports telemetry, so no app's behaviour can change
  because of it, and no future edit to an app can accidentally break or duplicate a signal.
* **The whole instrumentation is readable at once.** A map you can scroll is auditable; forty
  ``record()`` calls scattered across a repo are not, and the gaps in them are invisible.
* **Adding an app is adding rows here**, not a patch to that app.

Only **successful** requests are recorded (a 4xx/5xx is a scenario that did not happen), and only
routes that represent something a person *did*. Deliberately absent:

* polling, config and asset routes, which say nothing about intent;
* high-frequency ticks — LegalRally's GPS batches, the translators' partial phrases, MasterBuilder's
  agent heartbeats. Instrumenting those verbatim would swamp the table and drown the signal. A drive
  is one ``run_started`` and one ``run_finished``, not four hundred sample rows.

Where an app wants a richer value than a route can imply — a book's block count, a chain's timer
count — it can still call ``telemetry.record`` directly. Nothing here prevents that; this is the
floor, not the ceiling.
"""

from __future__ import annotations

import time

from flask import g, request

import telemetry

# The value recorded alongside an event.
#   None          -> the event is just "it happened"
#   "duration_ms" -> how long the server took, which is the interesting number for the AI routes
VALUE_DURATION = "duration_ms"

# (method, rule) -> (slug, event, value_kind)
#
# Rules are matched against ``request.url_rule.rule``, i.e. the *registered* pattern
# ("/timer/api/chains/<chain_id>"), not the concrete path — so a match is exact and cannot be fooled
# by a lookalike URL.
SCENARIOS: dict[tuple[str, str], tuple[str, str, str | None]] = {
    # --- BookReader ---------------------------------------------------------------------------
    ("POST", "/bookreader/upload"): ("bookreader", "book_uploaded", VALUE_DURATION),
    ("GET", "/bookreader/books/<book_id>"): ("bookreader", "book_opened", None),
    ("GET", "/bookreader/books/<book_id>/audio/<int:idx>"): ("bookreader", "narration_started", None),
    ("POST", "/bookreader/books/<book_id>/progress"): ("bookreader", "progress_saved", None),
    ("POST", "/bookreader/books/<book_id>/discuss"): ("bookreader", "discussion_turn", VALUE_DURATION),
    ("POST", "/bookreader/books/<book_id>/visibility"): ("bookreader", "visibility_changed", None),
    ("POST", "/bookreader/books/<book_id>/discussion/clear"): ("bookreader", "discussion_cleared", None),

    # --- Timer --------------------------------------------------------------------------------
    ("POST", "/timer/api/chains"): ("timer", "chain_created", None),
    ("GET", "/timer/api/chains/<chain_id>"): ("timer", "chain_opened", None),
    ("POST", "/timer/api/chains/<chain_id>/load"): ("timer", "chain_loaded", None),
    ("POST", "/timer/api/chains/<chain_id>/favourite"): ("timer", "chain_favourited", None),
    ("GET", "/timer/api/chains/<chain_id>/share"): ("timer", "chain_shared", None),
    ("GET", "/timer/api/chains/explore"): ("timer", "explore_viewed", None),
    ("GET", "/timer/api/tts"): ("timer", "voice_generated", None),

    # --- Fate Reader --------------------------------------------------------------------------
    ("POST", "/fate_reader/api/chart"): ("fate_reader", "chart_cast", None),
    ("POST", "/fate_reader/api/interpret"): ("fate_reader", "reading_generated", VALUE_DURATION),
    ("POST", "/fate_reader/api/aspect-detail"): ("fate_reader", "aspect_expanded", VALUE_DURATION),
    ("POST", "/fate_reader/api/dai-van"): ("fate_reader", "dai_van_read", VALUE_DURATION),
    ("POST", "/fate_reader/api/compare"): ("fate_reader", "chart_compared", VALUE_DURATION),
    ("POST", "/fate_reader/api/chat"): ("fate_reader", "chat_message", VALUE_DURATION),
    ("POST", "/fate_reader/api/share-email"): ("fate_reader", "reading_shared", None),
    ("POST", "/fate_reader/api/voice"): ("fate_reader", "voice_used", None),
    ("POST", "/fate_reader/api/voice/birth"): ("fate_reader", "voice_used", None),
    ("POST", "/fate_reader/api/export-pdf"): ("fate_reader", "pdf_exported", VALUE_DURATION),
    ("POST", "/fate_reader/api/saved"): ("fate_reader", "reading_saved", None),

    # --- LegalRally ---------------------------------------------------------------------------
    # Deliberately no entry for the GPS sample route: it fires continuously for a whole drive. A
    # drive is its start and its finish, which is the pair that actually answers "did people
    # complete a rally".
    ("POST", "/legalrally/api/routes"): ("legalrally", "route_offered", VALUE_DURATION),
    ("POST", "/legalrally/api/runs"): ("legalrally", "run_started", None),
    ("POST", "/legalrally/api/runs/<run_id>/finish"): ("legalrally", "run_finished", None),
    ("POST", "/legalrally/api/runs/<run_id>/reroute"): ("legalrally", "run_rerouted", None),
    ("GET", "/legalrally/api/leaderboard"): ("legalrally", "leaderboard_viewed", None),

    # --- MasterBuilder ------------------------------------------------------------------------
    # No entry for /agents/*/heartbeat or /wait: both are machine chatter on a timer, not a person
    # doing something.
    ("POST", "/masterbuilder/api/tasks"): ("masterbuilder", "task_created", None),
    ("POST", "/masterbuilder/api/tasks/claim"): ("masterbuilder", "task_claimed", None),
    ("POST", "/masterbuilder/api/tasks/<task_id>/complete"): ("masterbuilder", "task_completed", None),
    ("POST", "/masterbuilder/api/format"): ("masterbuilder", "dictation_formatted", VALUE_DURATION),
    ("POST", "/masterbuilder/api/agents/register"): ("masterbuilder", "agent_registered", None),
    ("POST", "/masterbuilder/api/tasks/reclaim-stale"): ("masterbuilder", "task_reclaimed", None),

    # --- Memorial -----------------------------------------------------------------------------
    ("POST", "/memorial/api/memorials"): ("memorial", "memorial_created", None),
    ("GET", "/memorial/api/memorials/<memorial_id>"): ("memorial", "memorial_viewed", None),
    ("POST", "/memorial/api/memorials/<memorial_id>/media"): ("memorial", "media_uploaded", None),
    ("POST", "/memorial/api/memorials/<memorial_id>/comments"): ("memorial", "tribute_posted", None),
    ("POST", "/memorial/api/memorials/<memorial_id>/narration"): ("memorial", "narration_generated", VALUE_DURATION),
    ("GET", "/memorial/api/memorials/<memorial_id>/share"): ("memorial", "memorial_shared", None),

    # --- MeetingApp ---------------------------------------------------------------------------
    ("POST", "/meetingapp/api/meetings"): ("meetingapp", "meeting_created", None),
    ("POST", "/meetingapp/api/meetings/<meeting_id>/join-requests"): ("meetingapp", "meeting_joined", None),
    ("POST", "/meetingapp/api/meetings/<meeting_id>/messages"): ("meetingapp", "message_sent", None),
    ("POST", "/meetingapp/api/meetings/<meeting_id>/reactions"): ("meetingapp", "reaction_sent", None),
    ("POST", "/meetingapp/api/threads"): ("meetingapp", "thread_opened", None),

    # --- Anle ---------------------------------------------------------------------------------
    ("POST", "/anle/api/media"): ("anle", "media_uploaded", None),
    ("DELETE", "/anle/api/media/<item_id>"): ("anle", "media_deleted", None),
    ("POST", "/anle/api/media/reorder"): ("anle", "media_reordered", None),
    ("PATCH", "/anle/api/settings"): ("anle", "settings_updated", None),

    # --- Translators and the voice assistant --------------------------------------------------
    # The GPT translate endpoints; the room/partial routes are the high-frequency ones and are left
    # out on purpose.
    ("POST", "/translatordemo/gpt/translate"): ("translatordemo", "translation_completed", VALUE_DURATION),
    ("POST", "/translatordemo/speech/token"): ("translatordemo", "speech_token_minted", None),
    ("POST", "/vietnamese/gpt/translate"): ("vietnamese", "translation_completed", VALUE_DURATION),
    ("POST", "/vietnamese/speech/token"): ("vietnamese", "speech_token_minted", None),
    ("POST", "/voiceassistant/reply"): ("voiceassistant", "reply_generated", VALUE_DURATION),
    ("POST", "/voiceassistant/clear"): ("voiceassistant", "conversation_cleared", None),
}

# Rich client-side scenarios recorded directly rather than inferred from one successful HTTP route.
# They still live here so the catalogue and admin console can declare them before the first row
# arrives. Timer's trace endpoint validates and records this event itself; mapping that ingestion
# route above as well would write a second, empty row for every trace point.
DIRECT_EVENTS: dict[str, set[str]] = {
    "timer": {"intro_trace"},
}

_STARTED = "_telemetry_started"


def init_app(app) -> None:
    """Record a scenario whenever one of the mapped routes succeeds.

    Two hooks: one to stamp the start time (so a duration is available), one to write. Both are
    cheap and both swallow everything — instrumentation that can break a request is worse than no
    instrumentation.
    """

    @app.before_request
    def _telemetry_start():
        # A monotonic clock, because the value is an elapsed time and a wall clock can step.
        setattr(g, _STARTED, time.monotonic())

    @app.after_request
    def _telemetry_record(response):
        try:
            rule = request.url_rule
            if rule is None:
                return response
            # Only a success is a completed scenario. A 4xx is the user being refused and a 5xx is
            # the app failing; counting either as usage would overstate exactly the features that
            # are broken.
            if not (200 <= response.status_code < 300):
                return response
            entry = SCENARIOS.get((request.method, rule.rule))
            if entry is None:
                return response
            slug, event, value_kind = entry
            value = None
            if value_kind == VALUE_DURATION:
                started = getattr(g, _STARTED, None)
                if started is not None:
                    value = int((time.monotonic() - started) * 1000)
            telemetry.record(slug, event, value=value)
        except Exception:  # noqa: BLE001 — never let instrumentation affect the response.
            pass
        return response


def declared_routes() -> dict[str, list[str]]:
    """``{slug: [event, ...]}`` for everything this module instruments — used by the checks."""
    out: dict[str, list[str]] = {
        slug: list(events) for slug, events in DIRECT_EVENTS.items()
    }
    for slug, event, _ in SCENARIOS.values():
        out.setdefault(slug, [])
        if event not in out[slug]:
            out[slug].append(event)
    return {slug: sorted(events) for slug, events in out.items()}
