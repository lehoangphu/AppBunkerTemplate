"""The version stamped inside ``docs/agent.md``, and how it is read.

An agent fetches ``agent.md`` once at the start of a run and then spends hours parked on ``/wait``.
Without a version there is no way for it to learn that its own operating instructions changed — the
only remedy was restarting every agent by hand, which is exactly the kind of silent staleness the
rest of this app is built to avoid. So the document carries a monotonically increasing integer, the
server publishes it, and a waiting agent re-reads the document when the number moves.

The version is parsed out of the document itself rather than kept in code, because two copies of a
number drift: the doc is the thing being versioned, so it is also the source of truth. The parse is
cached on the file's mtime+size, so an edit is picked up without a redeploy (matching how the docs
are served) while a request does not re-read the file every time.
"""

from __future__ import annotations

import os
import re
import threading

DOCS_DIR = os.path.join(os.path.dirname(__file__), "docs")

AGENT_DOC = "agent.md"

# The line the version lives on, e.g. "**Instructions version: 2** — updated 2026-08-17".
# Anchored to the start of a line so a mention of the phrase in prose cannot be mistaken for it.
_VERSION_RE = re.compile(r"^\*\*Instructions version:\s*(\d+)\*\*", re.MULTILINE)

# Returned when the document is missing or carries no parseable version. Zero rather than None so a
# client can always compare numerically, and so "no version" can never look *newer* than version 1.
UNKNOWN_VERSION = 0

_lock = threading.Lock()
_cache: dict[str, tuple[tuple[float, int], int]] = {}


def read(name: str) -> str | None:
    """Read a published doc, or ``None`` if it is missing or outside the docs directory."""
    path = os.path.join(DOCS_DIR, name)
    # Guard against path traversal: only files directly inside the docs dir are readable.
    if os.path.dirname(os.path.abspath(path)) != os.path.abspath(DOCS_DIR):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return None


def parse_version(source: str | None) -> int:
    """The version stamped in a document's text, or ``UNKNOWN_VERSION`` when absent."""
    if not source:
        return UNKNOWN_VERSION
    match = _VERSION_RE.search(source)
    if not match:
        return UNKNOWN_VERSION
    try:
        return int(match.group(1))
    except ValueError:
        return UNKNOWN_VERSION


def version(name: str = AGENT_DOC) -> int:
    """The current version of a doc, cached on the file's mtime and size.

    A missing or unreadable file reports ``UNKNOWN_VERSION`` rather than raising: the version is a
    convenience for agents, and it must never be able to take the dashboard or the API down.
    """
    path = os.path.join(DOCS_DIR, name)
    try:
        stat = os.stat(path)
        stamp = (stat.st_mtime, stat.st_size)
    except OSError:
        return UNKNOWN_VERSION

    with _lock:
        cached = _cache.get(name)
        if cached and cached[0] == stamp:
            return cached[1]

    parsed = parse_version(read(name))
    with _lock:
        _cache[name] = (stamp, parsed)
    return parsed
