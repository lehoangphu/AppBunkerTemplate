"""Seeded sample data for the Chat and Calendar *visual replicas*.

Chat and Calendar have no backend in v1 — they exist to reproduce the Teams mobile screens exactly,
so the content that fills them lives here as plain Python. The one genuinely functional feature, the
people directory, is deliberately **not** seeded from this file: it contains only real signed-in
users (see :mod:`meetingapp.directory`), so nobody searching the tenant ever turns up a fabricated
colleague.

The colours and presence states below are lifted from the reference screenshots so the replica
matches: Alex is available (green), Sarah busy (red), David away (amber), and so on.
"""

from __future__ import annotations

# --- Chat ---------------------------------------------------------------------------------------
# Pinned + Recent, mirroring the Chat screenshot: avatars are coloured initials, presence dots sit on
# person avatars, group chats carry a small "people" glyph, unread counts are red badges, and a muted
# thread shows a speaker-off icon instead of a badge. `meeting` marks the threads the Meetings filter
# keeps; `mentioned` marks the ones the @Mentions filter keeps.
CHATS: dict[str, list[dict]] = {
    "pinned": [
        {
            "id": "c-alex", "kind": "person", "title": "Alex Morgan",
            "color": "#6b5bd6", "presence": "available",
            "preview": "Sounds good — talk soon!", "time": "Now",
            "unread": 2, "muted": False, "meeting": False, "mentioned": False,
        },
        {
            "id": "c-design-team", "kind": "group", "title": "Design team",
            "color": "#c74baa", "presence": None,
            "preview": "Jamie: uploaded new mockups", "time": "10:24",
            "unread": 4, "muted": False, "meeting": False, "mentioned": True,
        },
    ],
    "recent": [
        {
            "id": "c-sarah", "kind": "person", "title": "Sarah Chen",
            "color": "#2b7cd3", "presence": "busy",
            "preview": "You: let me check and get back to you", "time": "10:12",
            "unread": 0, "muted": False, "meeting": False, "mentioned": False,
        },
        {
            "id": "c-roadmap", "kind": "group", "title": "Product roadmap sync",
            "color": "#2b7cd3", "presence": None,
            "preview": "Priya: agenda for tomorrow attached", "time": "9:47",
            "unread": 1, "muted": False, "meeting": True, "mentioned": False,
            "attachment": True,
        },
        {
            "id": "c-david", "kind": "person", "title": "David Park",
            "color": "#3d8f4e", "presence": "away",
            "preview": "thanks for the review!", "time": "9:02",
            "unread": 0, "muted": False, "meeting": False, "mentioned": False,
        },
        {
            "id": "c-pms", "kind": "group", "title": "PMs weekly",
            "color": "#d3661f", "presence": None,
            "preview": "Marco: dropping the link here for later", "time": "8:35",
            "unread": 0, "muted": True, "meeting": True, "mentioned": False,
        },
        {
            "id": "c-priya", "kind": "person", "title": "Priya Ramanathan",
            "color": "#6b5bd6", "presence": "available",
            "preview": "\U0001F44D", "time": "Yesterday",
            "unread": 0, "muted": False, "meeting": False, "mentioned": False,
        },
        {
            "id": "c-kai", "kind": "person", "title": "Kai Nakamura",
            "color": "#c0392b", "presence": "offline",
            "preview": "Let's sync on the model results tomorrow", "time": "Yesterday",
            "unread": 0, "muted": False, "meeting": False, "mentioned": False,
        },
    ],
}


# --- Calendar -----------------------------------------------------------------------------------
# One sample day, mirroring the Calendar screenshot: a Day timeline of colour-coded blocks. `column`
# lets two events share a time slot side by side (the screenshot overlaps 1:1/Roadmap and
# Design review/Focus time). `tentative` renders the hatched fill Teams uses for not-yet-accepted
# invites. `subtitle` is the little "Microsoft Teams Meeting" line.
#
# Categories map to colours in the stylesheet: accent (purple), success (green), info (blue),
# warning (amber). Times are 24h "HH:MM".
CALENDAR_DAY_LABEL = "August"

CALENDAR_EVENTS: list[dict] = [
    {"id": "e-lunch", "title": "Lunch break", "start": "12:00", "end": "13:00",
     "category": "success", "column": 0, "columns": 1, "tentative": False, "subtitle": ""},
    {"id": "e-1on1", "title": "1:1 with Alex", "start": "14:00", "end": "14:30",
     "category": "accent", "column": 0, "columns": 2, "tentative": False, "subtitle": ""},
    {"id": "e-roadmap", "title": "Roadmap review", "start": "14:00", "end": "15:00",
     "category": "accent", "column": 1, "columns": 2, "tentative": True, "subtitle": ""},
    {"id": "e-sprint", "title": "Sprint planning", "start": "15:00", "end": "16:00",
     "category": "accent", "column": 0, "columns": 1, "tentative": False,
     "subtitle": "Microsoft Teams Meeting"},
    {"id": "e-design", "title": "Design review", "start": "16:00", "end": "16:45",
     "category": "info", "column": 0, "columns": 2, "tentative": False, "subtitle": ""},
    {"id": "e-focus", "title": "Focus time", "start": "16:00", "end": "17:00",
     "category": "warning", "column": 1, "columns": 2, "tentative": False, "subtitle": ""},
    {"id": "e-standup", "title": "Team standup", "start": "17:00", "end": "17:30",
     "category": "accent", "column": 0, "columns": 1, "tentative": False, "subtitle": ""},
    {"id": "e-interview", "title": "Interview — Sr Engineer", "start": "17:30", "end": "18:15",
     "category": "info", "column": 0, "columns": 1, "tentative": False, "subtitle": ""},
    {"id": "e-weekly", "title": "Weekly review", "start": "18:15", "end": "19:15",
     "category": "accent", "column": 0, "columns": 1, "tentative": True, "subtitle": ""},
]
