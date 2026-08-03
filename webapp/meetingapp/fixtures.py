"""Chat and Calendar content.

MeetingApp's Chat and Calendar are real, empty shells — there is **no fabricated content** in them.
The screens keep their Teams-mobile layout (search, filters, day timeline, week strip) but start
empty, exactly as a brand-new account would: no fake conversations, no fake meetings, no fake people.

The one genuinely functional feature is the tenant directory (see :mod:`meetingapp.directory`), which
holds only real signed-in users. When real Chat and Calendar backends are added later, this module is
where their data would surface to the API.
"""

from __future__ import annotations

# No seeded conversations. The Chat list renders its empty state until real chats exist.
CHATS: dict[str, list[dict]] = {"pinned": [], "recent": []}

# No seeded events. The client shows the real current week and month; the timeline is empty until
# real calendar events exist. `CALENDAR_DAY_LABEL` is a harmless fallback the client overrides with
# the actual current month.
CALENDAR_DAY_LABEL = ""

CALENDAR_EVENTS: list[dict] = []
