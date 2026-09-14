"""What each app's telemetry events *mean*, in human terms.

The admin console renders whatever events it finds, and looks up the label here. Keeping this in one
declarative place is what stops the console needing a code change every time an app is instrumented
— otherwise the detail view drifts out of step with the apps one by one, and the drift is invisible
until someone opens a panel and sees raw ``lower_snake_case``.

An event with **no entry here still renders**, falling back to its own name prettified. That is
deliberate: a missing label must never hide a real signal. The catalogue improves the display; it
does not gate it.

Adding telemetry to an app means two things, and the second is not optional:

1. call ``telemetry.record("<slug>", "<event>", ...)`` at the point the scenario *completes*;
2. add the event here with a label, and a unit if its ``value`` means something.

**Record shape, never content.** A ``value`` is a count, a duration or a size. A ``meta`` dimension
is a category or a flag. Neither is ever the user's own data — see ``telemetry.py``.
"""

from __future__ import annotations

# slug -> {event: (label, unit)}. ``unit`` describes what ``value`` counts, or "" when the event
# carries no value.
#
# **The unit must match what is actually recorded.** Today every value comes from
# ``scenarios.VALUE_DURATION``, i.e. server time in **milliseconds** — so a unit of "blocks" or
# "seconds" on one of those would put a wrong word next to a real number, which is worse than no
# word at all. ``check_telemetry.py`` compares this table against ``scenarios.SCENARIOS`` and fails
# on any mismatch, because this is exactly the kind of drift nobody notices by reading.
CATALOGUE: dict[str, dict[str, tuple[str, str]]] = {}
"""
    "bookreader": {
        "book_uploaded": ("Book uploaded", "ms"),
        "book_opened": ("Book opened", ""),
        "narration_started": ("Narration played", ""),
        "progress_saved": ("Reading progress saved", ""),
        "discussion_turn": ("Discussed with the AI", "ms"),
        "discussion_cleared": ("Discussion cleared", ""),
        "visibility_changed": ("Sharing changed", ""),
    },
    "timer": {
        "chain_created": ("Chain created", ""),
        "chain_opened": ("Chain opened", ""),
        "chain_loaded": ("Chain loaded from Explore", ""),
        "chain_favourited": ("Chain favourited", ""),
        "chain_shared": ("Chain shared", ""),
        "explore_viewed": ("Explore browsed", ""),
        "voice_generated": ("Spoken cue generated", ""),
        "intro_trace": ("Installed introduction diagnostic", "ms"),
    },
    "fate_reader": {
        "chart_cast": ("Chart cast", ""),
        "reading_generated": ("Reading generated", "ms"),
        "aspect_expanded": ("Aspect read in depth", "ms"),
        "dai_van_read": ("Đại vận read", "ms"),
        "chart_compared": ("Charts compared", "ms"),
        "reading_saved": ("Reading saved", ""),
        "reading_shared": ("Reading emailed", ""),
        "pdf_exported": ("PDF exported", "ms"),
        "chat_message": ("Asked the AI about a chart", "ms"),
        "voice_used": ("Spoke instead of typing", ""),
    },
    "legalrally": {
        "route_offered": ("Routes offered", "ms"),
        "run_started": ("Drive started", ""),
        "run_finished": ("Drive finished", ""),
        "run_rerouted": ("Rerouted mid-drive", ""),
        "leaderboard_viewed": ("Leaderboard viewed", ""),
    },
    "masterbuilder": {
        "task_created": ("Task filed", ""),
        "task_claimed": ("Task claimed by an agent", ""),
        "task_completed": ("Task completed", ""),
        "task_reclaimed": ("Stale tasks requeued", ""),
        "agent_registered": ("Agent registered", ""),
        "dictation_formatted": ("Instruction dictated", "ms"),
    },
    "memorial": {
        "memorial_created": ("Memorial created", ""),
        "memorial_viewed": ("Memorial viewed", ""),
        "media_uploaded": ("Photo or audio added", ""),
        "narration_generated": ("Story narrated", "ms"),
        "tribute_posted": ("Tribute left", ""),
        "memorial_shared": ("Memorial shared", ""),
    },
    "meetingapp": {
        "meeting_created": ("Meeting created", ""),
        "meeting_joined": ("Meeting joined", ""),
        "message_sent": ("Message sent", ""),
        "reaction_sent": ("Reaction sent", ""),
        "thread_opened": ("Direct thread opened", ""),
    },
    "anle": {
        "media_uploaded": ("Media uploaded", ""),
        "media_deleted": ("Media deleted", ""),
        "media_reordered": ("Wall rearranged", ""),
        "settings_updated": ("Settings changed", ""),
    },
    # The translators' room and partial-phrase paths are deliberately **not** instrumented — they
    # fire continuously during a session and would drown everything else — so they are not
    # catalogued either. A catalogue entry that can never fire would show up in the console as a
    # scenario nobody ever used, which is a false statement rather than a missing one.
    "translatordemo": {
        "translation_completed": ("Phrase translated", "ms"),
        "speech_token_minted": ("Speech session started", ""),
    },
    "vietnamese": {
        "translation_completed": ("Phrase translated", "ms"),
        "speech_token_minted": ("Speech session started", ""),
    },
    "voiceassistant": {
        "reply_generated": ("Assistant replied", "ms"),
        "conversation_cleared": ("Conversation cleared", ""),
    },
}
"""


def label_for(slug: str, event: str) -> str:
    """A human label for an event, falling back to the event name prettified.

    The fallback matters: an app that records something not yet catalogued must still show up in the
    console. A label is presentation; the signal is the data.
    """
    entry = CATALOGUE.get(slug, {}).get(event)
    if entry:
        return entry[0]
    return event.replace("_", " ").strip().capitalize() or event


def unit_for(slug: str, event: str) -> str:
    """What this event's ``value`` counts, or ``""`` when it carries none."""
    entry = CATALOGUE.get(slug, {}).get(event)
    return entry[1] if entry else ""


def describe(slug: str, rows: list[dict]) -> list[dict]:
    """Attach labels and units to the rows :func:`telemetry.summary` returned."""
    return [
        {**row, "label": label_for(slug, row["event"]), "unit": unit_for(slug, row["event"])}
        for row in rows
    ]


def declared_events(slug: str) -> list[str]:
    """Every event an app says it emits, whether or not any have been recorded yet."""
    return sorted(CATALOGUE.get(slug, {}))
