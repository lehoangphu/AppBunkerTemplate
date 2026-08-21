"""§57 — a build that takes seconds says which part of the reading it is on, while it is on it.

The reader's complaint this exists for is precise: the loading checklist named *"Dựng bản đọc"* as
one entry, sat on it for five to eight seconds, and then showed the whole reading at once. Every
other entry in that checklist moves because a request or a render moved; that one covered a single
``POST`` whose insides nothing could see, so for most of the wait the only thing on screen that
could move, didn't.

**This module is the seam that lets the insides be seen, and it is deliberately the smallest one
that works.**

* A **reporter** is installed for the duration of one build (:func:`reporting`) and is
  **context-local**, so it belongs to the request that installed it. Nothing is passed down through
  ``build_report`` → section builder signatures, and no module below has to know a stream exists.
* With no reporter installed, :func:`stage` is a ``try/finally`` around a function call and
  :func:`report` is one ``ContextVar.get``. That is what makes it safe to leave instrumentation in
  the deterministic pipeline permanently: the non-streaming route, every check, every test and every
  offline caller pay nothing and behave identically.

Two rules carried in from the checklist's own contract, because this is where they are now enforced:

* **A stage is reported because it ran, never because time passed.** :func:`stage` brackets real
  work; there is no timer anywhere in this file and nothing here may ever advance a step on its own.
* **A stage is named after what the reader is getting, not after the machinery.** The labels come
  from :data:`fate_reader.composition_registry.SLOTS`' own ``title_vi`` — the same titles the
  composition declares — so the checklist cannot describe a report the server no longer builds, and
  it cannot start narrating the engine at a reader.

The reporter is installed by the streaming branch of ``POST /api/user-reading/v2`` and by nothing
else. A failure inside a sink must never cost a reader their reading, so :func:`report` swallows it:
progress is decoration over work that is already happening, and the one outcome that is not
acceptable is a checklist taking down the thing it is describing.
"""

from __future__ import annotations

import contextlib
import logging
from contextvars import ContextVar
from typing import Callable, Iterator

_log = logging.getLogger(__name__)

#: ``(stage_id, label, state)`` — the whole protocol. ``state`` is ``"running"`` or ``"done"``.
Sink = Callable[[str, str, str], None]

STATE_RUNNING = "running"
STATE_DONE = "done"

_sink: ContextVar[Sink | None] = ContextVar("fate_reader_progress_sink", default=None)


@contextlib.contextmanager
def reporting(sink: Sink | None) -> Iterator[None]:
    """Install *sink* for the calling context, and take it out again afterwards.

    ``None`` is a legitimate argument and means "report nothing", so a caller does not have to
    branch on whether it has a listener.
    """
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)


def active() -> bool:
    """Whether anything is listening. Only useful to skip work done *solely* to report."""
    return _sink.get() is not None


def report(stage_id: str, label: str, state: str) -> None:
    """Tell the listener, if there is one. Never raises."""
    sink = _sink.get()
    if sink is None:
        return
    try:
        sink(stage_id, label, state)
    except Exception:  # noqa: BLE001 — see the module docstring; progress may not break a build
        _log.exception("fate_reader: progress sink failed")


@contextlib.contextmanager
def stage(stage_id: str, label: str) -> Iterator[None]:
    """Bracket one genuine unit of work: ``running`` on the way in, ``done`` on the way out.

    Nothing is emitted on the way out of a *failed* stage. The reading is about to fail, and the
    client marks the step it was on rather than being told it finished — the same rule the whole
    checklist follows.
    """
    report(stage_id, label, STATE_RUNNING)
    yield
    report(stage_id, label, STATE_DONE)
