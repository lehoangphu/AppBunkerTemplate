"""The legacy ``/api/chats`` payload.

This module used to hold MeetingApp's Chat *and* Calendar content, both deliberately empty — there
has never been any fabricated content in this app. Both are now real: 1:1 chat comes from Azure
Communication Services (:mod:`meetingapp.acs`) and the Calendar is projected from real meetings
(:mod:`meetingapp.meetings`), so the calendar fixtures are gone.

What remains is the empty payload for the legacy ``/api/chats`` endpoint, which nothing in the UI
reads any more but which is kept so an older cached client does not break.
"""

from __future__ import annotations

# No seeded conversations, and no source of them either: the Chat list is built from ACS threads.
CHATS: dict[str, list[dict]] = {"pinned": [], "recent": []}
