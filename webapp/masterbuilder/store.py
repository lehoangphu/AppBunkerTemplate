"""Database helpers for the MasterBuilder queue.

The one thing that matters here is that **claiming a task is atomic**. A claim is a conditional
status transition: whoever's ``UPDATE … WHERE status = 'ready' … RETURNING`` moves the row owns the
task, and everyone else's matches nothing and returns nothing. Two agents can therefore race on the
same task and exactly one wins — the database, not the application, arbitrates. Both claim paths use
``UPDATE … RETURNING`` so there is no list-then-claim window in which two callers could both believe
they own the same row.

Everything degrades: :func:`db.get_engine` raises ``RuntimeError`` when nothing is configured, and
connectivity failures surface as ``SQLAlchemyError``/``OSError``. Callers in ``api.py`` translate
those into a ``503`` rather than a 500, so a missing database never turns into an HTML error page.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, insert, or_, select, text, update

import db

from . import schema
from .schema import agents, task_pictures, tasks, upgrade_requests, users, worker_claims

READY = "ready"
RUNNING = "running"
DONE = "done"

# Ceiling on a stored completion report. A report is free-form prose written by a worker, so it
# needs a bound: without one a looping or confused agent could write an unbounded blob into a row
# the dashboard fetches on a double-click. 200k characters is far more than a summary plus the
# original task text it quotes, and still small enough to send to a browser.
REPORT_MAX_CHARS = 200_000

# Guard rails so a client cannot wedge the queue with unbounded uploads. Generous enough for a
# dozen phone photos, a voice memo or a specification PDF, while keeping any single task's storage
# bounded.
#
# MAX_TOTAL_FILE_BYTES is not decoration, and its value is not free to choose. Attachments arrive
# base64-encoded inside one JSON body, which inflates them by 4/3, and `webapp/app.py` caps a
# request at 32 MB (`MAX_CONTENT_LENGTH`) — a site-wide number this app does not own. So the real
# ceiling on *decoded* bytes in one task is about 24 MB, and anything above that could never be
# posted: Werkzeug would 413 the request before a single check here ran, turning a limit we state
# into one the user meets as an unexplained failure. 20 MB leaves room for the JSON around it.
#
# Without a total cap at all, a client could attach MAX_FILES files of MAX_FILE_BYTES each; the
# per-file and per-task caps together are what bound what a caller can make a gunicorn thread
# allocate, on threads shared by every app in the process (see AGENTS.md).
MAX_FILES = 12
MAX_FILE_BYTES = 16 * 1024 * 1024        # 16 MB decoded, per file.
MAX_TOTAL_FILE_BYTES = 20 * 1024 * 1024  # 20 MB decoded, across one task.

# Older name, kept so nothing that imported it breaks. Attachments are no longer images-only.
MAX_PICTURES = MAX_FILES
MAX_PICTURE_BYTES = MAX_FILE_BYTES
HEARTBEAT_TIMEOUT_SECONDS = 120
# How recently an agent must have sent a heartbeat to appear in the directory at all.
# Agents that have been silent longer than this are dropped from the listing entirely,
# so the Task Builder's registered-agents list stays short and current rather than
# accumulating every worker that ever registered.
AGENT_DISPLAY_WINDOW_SECONDS = 30 * 60  # 30 minutes

# --- Fleet liveness ------------------------------------------------------------------------------
#
# The directory above answers "who is here now". It cannot answer the question that actually goes
# wrong: **who used to be here and has stopped coming back.** Those are different failures and only
# the second one is silent.
#
# The queue's own alarms (`stalled`, `unservedModels`) are all conditioned on there being *ready
# work*. With an empty queue they are quiet by construction, so a worker can die and nothing
# anywhere says so — measured, not hypothesised: two of five scheduled workers were dead for 63 and
# 37 hours behind a queue reading `ready=0, stalled=false`, and the watchdog printed "Queue
# healthy" every 15 minutes throughout.
#
# What makes a dead worker detectable without knowing the intended fleet size is that the `agents`
# table remembers every registration. A model that was being served and has now been silent for far
# longer than any restart interval is a worker whose schedule has stopped — which is the shape of
# the failure, because a scheduled run that never terminates permanently disables its own trigger
# (see docs/agent.md §0.2).
#
# Grouped by **model**, never by `agent_id`: every run registers a fresh id, so per-id tracking would
# report every past run as a corpse. The model is the thing that is supposed to stay served.
#
# The threshold has to clear a *healthy* gap. A scheduled worker exits at a ~50-minute park budget
# and the scheduler restarts it within the hour, so a legitimate silence is ~10 minutes. Three hours
# is far outside that and still catches a stopped schedule on its third missed tick.
FLEET_DORMANT_AFTER_SECONDS = 3 * 60 * 60  # 3 hours
# Past this, treat the model as retired rather than broken. Without an upper bound every model ever
# trialled would be reported dead forever, and an alarm that lists permanent history gets muted.
FLEET_RETENTION_SECONDS = 7 * 24 * 60 * 60  # 7 days

# --- Task liveness -------------------------------------------------------------------------------
#
# A claimed task is only genuinely being worked while the agent holding it keeps saying so. The
# worker stamps `heartbeat_at` every TASK_HEARTBEAT_INTERVAL_SECONDS; if that stamp goes quiet for
# longer than TASK_STALE_TIMEOUT_SECONDS the agent is assumed dead (crashed session, killed
# process, lost machine) and the task is swept back to 'ready' so another agent can pick it up.
# Without this a dead agent parks its task in `running` forever and the work is silently lost.
TASK_HEARTBEAT_INTERVAL_SECONDS = 10 * 60  # what an agent is asked to do: ping every 10 minutes
_DEFAULT_TASK_STALE_TIMEOUT_SECONDS = 30 * 60  # when we give up on it: 30 minutes of silence
# The sweep is lazy — there is no scheduler in the process, so it runs off ordinary queue traffic
# (claiming, listing, the dashboard board). This throttle keeps that to one write attempt a minute
# however busy the dashboard is.
_STALE_SWEEP_MIN_INTERVAL_SECONDS = 60

# --- Long poll ------------------------------------------------------------------------------------
#
# An agent asks for work with a single blocking call that the server holds open until a task exists.
# That replaces a client-side poll loop, and with it the failure that motivated all of this: a poll
# loop lives in a background process, and when that process dies the agent goes deaf **silently** —
# it keeps reporting "no work" forever while tasks pile up. A blocking call cannot fail quietly,
# because failing *is* returning, and the agent is sitting on the result.
#
# WAIT_MAX_SECONDS is bounded by infrastructure, not preference: Azure App Service's front end drops
# an idle connection at ~230s, and a response that never arrives looks identical to a hung agent.
# Staying well under it means a wait always ends in a real answer the agent can act on.
WAIT_MAX_SECONDS = 170
WAIT_DEFAULT_SECONDS = 120
# Safety net. The wakeup below is an in-process signal; this re-check bounds the damage if one is
# ever missed, degrading the design to ordinary polling instead of a hang. It doubles as the cadence
# for stamping liveness while parked.
_WAIT_RECHECK_SECONDS = 30
# A parked wait holds a gunicorn thread, and those 32 threads serve **every app in the process** —
# meeting rooms included (see AGENTS.md). Capping waiters keeps an agent fleet from starving the
# platform; over the cap the call answers immediately and the agent short-polls instead, which is
# slower but never wedged.
MAX_WAITERS = 6

# Account roles and the lifetime allowance for newly signed-in demo users.  The counter is persisted
# separately from task rows so removing a task cannot be used to mint another free slot.
DEMO_ROLE = "demo"
NORMAL_ROLE = "normal"
ADMIN_ROLE = "admin"
DEMO_TASK_LIMIT = 3
try:
    from registry import GRANDFATHER_OWNER

    ADMIN_EMAIL = GRANDFATHER_OWNER.strip().lower()
except Exception:
    ADMIN_EMAIL = ""


class DemoLimitError(PermissionError):
    """A demo account has used its three free task slots."""

    def __init__(self, account: dict):
        super().__init__("Demo users may schedule three free tasks; request an upgrade to continue.")
        self.account = account


def task_stale_timeout_seconds() -> int:
    """How long a running task may go without a heartbeat before it is requeued.

    Env-overridable with ``MASTERBUILDER_TASK_STALE_TIMEOUT_SECONDS`` so an operator can loosen it
    for long single-shot tasks without a code change. Never below one heartbeat interval, or a
    perfectly healthy worker would be reclaimed between its own pings.
    """
    raw = os.environ.get("MASTERBUILDER_TASK_STALE_TIMEOUT_SECONDS", "").strip()
    if raw:
        try:
            value = int(float(raw))
            if value >= TASK_HEARTBEAT_INTERVAL_SECONDS:
                return value
        except ValueError:
            pass
    return _DEFAULT_TASK_STALE_TIMEOUT_SECONDS


class FileError(ValueError):
    """A supplied attachment was not a valid, in-limits base64 data URL."""


# Older name, kept as an alias so an existing ``except store.PictureError`` still catches this.
PictureError = FileError

DEFAULT_MIME = "application/octet-stream"

# Types the standard library does not know on every machine, so a perfectly ordinary attachment
# does not land as an anonymous blob. `mimetypes` reads the Windows registry, which means the same
# file can be identified on one host and not on another — this table removes that difference for
# the handful of extensions a task realistically carries.
_EXTRA_TYPES = {
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".log": "text/plain",
    ".srt": "application/x-subrip",
    ".vtt": "text/vtt",
    ".m4a": "audio/mp4",
    ".opus": "audio/opus",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".webp": "image/webp",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
}

# A MIME type is ``type/subtype``; anything else is refused rather than stored, so a crafted value
# can never end up in a ``Content-Type`` or a ``data:`` URL we hand back to a browser.
_MIME_RE = re.compile(r"^[\w.+-]+/[\w.+-]+$")
_B64_RE = re.compile(r"^[A-Za-z0-9+/=\s]+$")


def _split_data_url(value: str) -> tuple[str, str]:
    """Split ``data:<mime>[;param…];base64,<data>`` into its MIME type and raw base64 payload.

    Parsed rather than matched with one regular expression because real browsers produce three
    shapes that a naive pattern gets wrong: a MIME type with a parameter
    (``data:text/plain;charset=utf-8;base64,…``), and an **empty** MIME type
    (``data:;base64,…``) for a file whose type the OS could not determine — which is exactly the
    case a picture-only uploader never had to handle. Only base64 payloads are accepted; a
    percent-encoded ``data:`` URL is refused rather than silently mis-stored.
    """
    if not isinstance(value, str):
        raise FileError("Each file must be a base64 data URL.")
    text_value = value.strip()
    if not text_value.lower().startswith("data:"):
        raise FileError("Each file must be a base64 data URL.")
    head, separator, body = text_value[5:].partition(",")
    if not separator:
        raise FileError("Each file must be a base64 data URL.")
    parts = head.split(";")
    if parts[-1].strip().lower() != "base64":
        raise FileError("Each file must be base64-encoded.")
    mime = parts[0].strip().lower()
    return mime, body


def _clean_filename(value) -> str | None:
    """Keep the basename only, so a stored name can never carry a path.

    Nothing writes these to disk today, but a filename is echoed to the browser and may well be
    used to save the file later, so ``../`` and drive letters are stripped here rather than trusted
    everywhere downstream.
    """
    if not isinstance(value, str):
        return None
    name = value.replace("\\", "/").split("/")[-1].strip()
    name = name.lstrip(".") or name  # a leading dot-run is a hidden/relative name, not a basename
    return name[:255] or None


def _mime_for(mime: str, filename: str | None) -> str:
    """The MIME type to store: what the browser said, else a guess from the extension.

    A browser reports either an empty type or the generic ``application/octet-stream`` for anything
    the OS has no association for — Chromium substitutes the latter when a ``File`` is created with
    no type — so **both** are treated as "unknown" and fall through to the extension. That is what
    keeps a ``.md`` or ``.srt`` attachment identifiable instead of landing as an anonymous blob.
    """
    if mime and mime != DEFAULT_MIME:
        if _MIME_RE.match(mime):
            return mime
        raise FileError("A file had a malformed content type.")
    name = (filename or "").lower()
    for suffix, value in _EXTRA_TYPES.items():
        if name.endswith(suffix):
            return value
    guessed, _ = mimetypes.guess_type(name)
    return (guessed or DEFAULT_MIME).lower()


def normalise_files(raw) -> list[dict]:
    """Validate and normalise the client's ``files`` into rows ready to store.

    Accepts a list whose items are either a ``data:<mime>;base64,<data>`` **string**, or an
    **object** ``{"dataUrl"|"data": <data url>, "filename"?: str}``. Returns a list of
    ``{"mimeType", "filename", "data", "sizeBytes"}`` where ``data`` is the raw base64 payload (no
    ``data:`` prefix). Raises :class:`FileError` (→ ``400``) on anything malformed or over the
    limits. ``None``/empty yields ``[]``.

    **Any file type is accepted** — a picture, an mp3, a PDF, a log. This deliberately no longer
    checks for ``image/``: the queue only stores an attachment and hands it back to the worker that
    claimed the task, so the type is the worker's business, and restricting it here was the one
    thing stopping a task from carrying the recording or specification it is about. The bytes are
    never executed or rendered by the server; the size caps above are what keep it safe.
    """
    if raw is None or raw == []:
        return []
    if not isinstance(raw, list):
        raise FileError("'files' must be a list.")
    if len(raw) > MAX_FILES:
        raise FileError(f"At most {MAX_FILES} files may be attached to a task.")

    out: list[dict] = []
    total = 0
    for item in raw:
        filename = None
        if isinstance(item, str):
            data_url = item
        elif isinstance(item, dict):
            data_url = item.get("dataUrl") or item.get("data") or ""
            filename = _clean_filename(item.get("filename"))
        else:
            raise FileError("Each file must be a data URL string or an object.")

        mime, payload = _split_data_url(data_url)
        mime = _mime_for(mime, filename)

        b64 = re.sub(r"\s+", "", payload)
        if not b64 or not _B64_RE.match(b64):
            raise FileError("A file was not valid base64.")
        try:
            decoded = base64.b64decode(b64, validate=True)
        except (ValueError, TypeError) as exc:
            raise FileError("A file was not valid base64.") from exc
        if not decoded:
            raise FileError("A file was empty.")
        if len(decoded) > MAX_FILE_BYTES:
            raise FileError(f"Each file must be under {MAX_FILE_BYTES // (1024 * 1024)} MB.")
        total += len(decoded)
        if total > MAX_TOTAL_FILE_BYTES:
            raise FileError(
                f"All files together must be under {MAX_TOTAL_FILE_BYTES // (1024 * 1024)} MB."
            )

        out.append(
            {"mimeType": mime, "filename": filename, "data": b64, "sizeBytes": len(decoded)}
        )
    return out


# Older name, kept so an existing caller keeps working. Note that it no longer rejects non-images.
normalise_pictures = normalise_files


# How each table on the dashboard is ordered — always "most recent first" for the relevant moment
# in the task's life: when it was filed, claimed, or completed.
_ORDER = {
    READY: (tasks.c.created_at.desc(),),
    RUNNING: (tasks.c.claimed_at.desc(), tasks.c.created_at.desc()),
    DONE: (tasks.c.completed_at.desc(), tasks.c.created_at.desc()),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    """Treat a naive datetime as UTC so tz-aware and tz-naive rows can be subtracted safely."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _b64_size(value: str) -> int:
    """Decoded byte count of a base64 string, without decoding it.

    Rows stored before attachments carried a size have none recorded, and a task can hold tens of
    megabytes, so deriving the number arithmetically avoids allocating every blob just to describe
    it.
    """
    if not value:
        return 0
    clean = re.sub(r"\s+", "", value)
    padding = len(clean) - len(clean.rstrip("="))
    return max((len(clean) * 3) // 4 - padding, 0)


def _file_rows_to_list(rows) -> list[dict]:
    """Shape stored attachment rows as the JSON objects the API returns.

    Each becomes ``{"mimeType", "filename", "sizeBytes", "dataUrl"}``, reconstructing the
    browser-ready ``data:<mime>;base64,<data>`` URL from the stored MIME type and base64 bytes.
    """
    files = []
    for row in rows:
        mime = row.mime_type or DEFAULT_MIME
        files.append(
            {
                "mimeType": mime,
                "filename": row.filename,
                "sizeBytes": _b64_size(row.data),
                "dataUrl": f"data:{mime};base64,{row.data}",
            }
        )
    return files


def _images_only(files: list[dict]) -> list[dict]:
    """The image subset of an attachment list.

    ``pictures`` predates general file attachments and is documented as the images on a task, so it
    is still returned — narrowed to actual images. An older reader therefore keeps seeing exactly
    what it saw before rather than being handed an mp3 it will try to render in an ``<img>``.
    """
    return [f for f in files if (f.get("mimeType") or "").startswith("image/")]


# Older name, kept for callers that shape rows themselves.
_picture_rows_to_list = _file_rows_to_list


def _files_for(conn, task_id: str) -> list[dict]:
    rows = conn.execute(
        select(task_pictures)
        .where(task_pictures.c.task_id == task_id)
        .order_by(task_pictures.c.position.asc(), task_pictures.c.id.asc())
    ).all()
    return _file_rows_to_list(rows)


def _row_to_task(row, include_report: bool = False) -> dict:
    """Shape a table row as the JSON task object the API returns.

    ``include_report`` carries the worker's completion report in the body. It is off by default
    because list and board responses return many tasks at once and a report is free-form prose;
    every caller gets the ``hasReport`` flag either way, and fetches the text when it needs it.
    """
    try:
        payload = json.loads(row.payload) if row.payload else {}
    except (ValueError, TypeError):
        payload = {}
    model = getattr(row, "model", None) or (payload.get("model") if isinstance(payload, dict) else None)
    credits = getattr(row, "credits_used", None)
    tokens = getattr(row, "tokens_used", None)
    status = row.status
    claimed_at = getattr(row, "claimed_at", None)
    completed_at = getattr(row, "completed_at", None)
    # Price the task the same way the Stat tab does: measured spend wins, otherwise the runtime
    # estimate. This makes every task carry a cost the Completed table can show directly, rather
    # than only the aggregate on the Stat tab.
    cost_usd = _task_cost_usd(
        status,
        claimed_at,
        completed_at,
        datetime.now(timezone.utc),
        cost_rate_usd_per_hour(),
        credits,
    )
    task = {
        "taskId": row.task_id,
        "title": row.title or "",
        "payload": payload,
        "priority": row.priority,
        "status": status,
        "createdAt": _iso(row.created_at),
        "claimedAt": _iso(claimed_at),
        "completedAt": _iso(completed_at),
        # When the worker last said it was still alive on this task. None on a pending task, and on
        # a running one that predates heartbeats (the sweep falls back to claimedAt for those).
        "heartbeatAt": _iso(getattr(row, "heartbeat_at", None)),
        # The registered agent holding the task, when the claimer identified itself.
        "agentId": getattr(row, "agent_id", None),
        "workerState": getattr(row, "worker_state", None),
        "workerReason": getattr(row, "worker_reason", None),
        # How many times this task has been requeued after its agent went silent. 0 for a task that
        # has never gone stale.
        "staleCount": int(getattr(row, "stale_count", 0) or 0),
        "model": model,
        # Measured Azure AI spend, when the worker reported it. None means "not reported".
        "creditsUsed": float(credits) if credits is not None else None,
        "tokensUsed": int(tokens) if tokens is not None else None,
        # What this task cost in USD, computed the same way as the Stat tab total. Present on every
        # task; the Completed table renders it per row.
        #
        # Kept to four decimals rather than two. A measured 499.71 credits is $4.9971, and rounding
        # that to the cent server-side produced a Completed table of suspiciously round numbers
        # ($5.00 next to $4.00) that read as placeholders rather than as real, tracked spend — while a
        # genuinely cheap task measured at 0.32 credits came back as $0.00, indistinguishable from
        # "never recorded". The client rounds for display and can show the exact figure when it is
        # below a cent; the extra precision also stops the per-row costs drifting from the Stat tab's
        # unrounded total.
        "costUsd": round(cost_usd, 4),
        # Whether the cost above is real measured spend (True) or the runtime estimate (False), so
        # the UI can mark estimates as approximate.
        "costMeasured": credits is not None,
        # Whether a completion report exists, without carrying it. The board can list 50 rows a page
        # and a report is free-form prose, so shipping every one of them on every poll would put
        # kilobytes on the wire to render a flag. The dashboard shows the flag and fetches the text
        # only when someone opens a row.
        "hasReport": bool((getattr(row, "report", None) or "").strip()),
    }
    if include_report:
        task["report"] = (getattr(row, "report", None) or None)
    return task


def _normalise_model(value: str | None) -> str | None:
    """Fold a model name to a comparison key: ``"Claude Opus 4.5"`` -> ``"claude-opus-4.5"``.

    Model strings reach the queue from two independent places — the agent's registration and the
    model recorded on a task — and nothing forces them to be spelled the same way. Comparing them
    raw made a difference in punctuation or case an unclaimable task: the claim matched nothing and
    returned the same ``204`` as an empty queue, so a task could sit ``ready`` forever while the
    agent politely reported "no work". That is silent, permanent, and indistinguishable from
    success, which is the worst failure shape a queue can have. Folding both sides removes the
    class of bug rather than asking people to spell carefully.
    """
    if not value:
        return None
    folded = re.sub(r"[\s_]+", "-", value.strip().lower())
    folded = re.sub(r"-{2,}", "-", folded).strip("-")
    return folded or None


# SQL that applies :func:`_normalise_model` to the stored column, so matching is symmetric. Kept
# beside the Python version deliberately: if one changes and the other does not, tasks stop being
# claimable, so they must be read together.
_MODEL_KEY_SQL = "nullif(regexp_replace(lower(btrim(model)), '[[:space:]_]+', '-', 'g'), '')"


def _model_clause(model: str | None):
    """Match legacy any-model tasks only when no agent model is supplied.

    A missing model on a task means any registered model may claim it. A missing model on a caller
    is kept compatible with old clients by allowing only those legacy tasks, never model-targeted work.

    Comparison is on the *normalised* key (see :func:`_normalise_model`), so a task filed against
    ``Claude Opus 4.5`` is claimable by an agent registered as ``claude-opus-4.5``.
    """
    if model:
        key = _normalise_model(model)
        return or_(
            tasks.c.model.is_(None),
            tasks.c.model == model,
            func.nullif(
                func.regexp_replace(
                    func.lower(func.btrim(tasks.c.model)), r"[[:space:]_]+", "-", "g"
                ),
                "",
            )
            == key,
        )
    return tasks.c.model.is_(None)


def _agent_available(row, now: datetime | None = None) -> bool:
    now = now or _now()
    last_seen = getattr(row, "last_seen_at", None)
    if not row.available or not last_seen:
        return False
    return (now - _as_utc(last_seen)).total_seconds() <= HEARTBEAT_TIMEOUT_SECONDS


def _agent_dict(row, now: datetime | None = None) -> dict:
    last_seen = getattr(row, "last_seen_at", None)
    available = _agent_available(row, now)
    return {
        "agentId": row.agent_id,
        "name": row.name,
        "model": row.model,
        "available": available,
        "status": "available" if available else "busy",
        "registeredAt": _iso(row.registered_at),
        "lastSeenAt": _iso(last_seen),
    }


def _agent_recent(row, now: datetime | None = None) -> bool:
    """Whether the agent has a heartbeat within the display window (last 30 minutes)."""
    now = now or _now()
    last_seen = getattr(row, "last_seen_at", None)
    if not last_seen:
        return False
    return (now - _as_utc(last_seen)).total_seconds() <= AGENT_DISPLAY_WINDOW_SECONDS


def list_agents() -> dict:
    """Return recently-seen registrations and model choices.

    Only agents whose last heartbeat is within ``AGENT_DISPLAY_WINDOW_SECONDS`` are
    listed, so the directory does not grow stale and unbounded. Within that set,
    heartbeats older than ``HEARTBEAT_TIMEOUT_SECONDS`` are still marked unavailable.
    """
    schema.ensure_schema()
    now = _now()
    with db.get_engine().connect() as conn:
        rows = conn.execute(select(agents).order_by(agents.c.name.asc(), agents.c.agent_id.asc())).all()
    items = [_agent_dict(row, now) for row in rows if _agent_recent(row, now)]
    models = sorted({item["model"] for item in items if item["model"]})
    return {"agents": items, "models": models, "heartbeatTimeoutSeconds": HEARTBEAT_TIMEOUT_SECONDS}


def _fleet_label(value: str) -> str:
    """A model name safe to put in a log line, a shell variable and a CI step output.

    The string is whatever an agent typed at registration, and it ends up on a tokenless endpoint
    that a CI job parses into ``key=value`` step outputs and then echoes. A newline there would
    forge an extra output; a quote or ``$(...)`` reaching a shell would be worse. Neither is a
    plausible accident, but the sanitising belongs at the source rather than in every consumer —
    the workflow also passes these through the environment rather than interpolating them, so the
    two defences are independent.
    """
    collapsed = re.sub(r"[\s\x00-\x1f]+", " ", value or "").strip()
    return collapsed[:80]


def fleet_snapshot() -> dict:
    """Which models are being served right now, and which have stopped being served.

    Answers the question the queue's own alarms structurally cannot: with ``ready=0`` every
    stall signal is quiet, so a dead worker leaves no trace anywhere. This reads the one durable
    record of intent the system keeps — that a model *was* being served — and reports the models
    that have since gone quiet.

    Grouped by folded model rather than ``agent_id`` because a fresh id is minted per run; see the
    note beside :data:`FLEET_DORMANT_AFTER_SECONDS`. Returns::

        {"live": ["claude-sonnet-5", ...],
         "dormant": [{"model": "claude-haiku-4.5", "silentSeconds": 227400}, ...],
         "dormantAfterSeconds": 10800}

    ``dormant`` is sorted longest-silent first, so the worst offender leads the alert. No
    ``agent_id`` is exposed: ids embed the worker's machine name and this feeds a tokenless
    endpoint.
    """
    schema.ensure_schema()
    now = _now()
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(agents.c.model, agents.c.last_seen_at).where(agents.c.last_seen_at.isnot(None))
        ).all()

    # Most recent heartbeat per folded model, keeping the label the agent actually reported so the
    # alert names the model the way its workflow does.
    latest: dict[str, tuple[datetime, str]] = {}
    for row in rows:
        key = _normalise_model(row.model)
        if not key:
            continue
        seen = _as_utc(row.last_seen_at)
        current = latest.get(key)
        if current is None or seen > current[0]:
            latest[key] = (seen, row.model)

    live: list[str] = []
    dormant: list[dict] = []
    for key, (seen, label) in latest.items():
        silent = (now - seen).total_seconds()
        if silent <= HEARTBEAT_TIMEOUT_SECONDS:
            live.append(_fleet_label(label))
        elif FLEET_DORMANT_AFTER_SECONDS < silent <= FLEET_RETENTION_SECONDS:
            dormant.append({"model": _fleet_label(label), "silentSeconds": int(silent)})
        # Between the two windows is an ordinary restart gap, and past retention is a retired
        # model. Neither is a fault, so neither is reported.

    dormant.sort(key=lambda item: item["silentSeconds"], reverse=True)
    return {
        "live": sorted(set(live)),
        "dormant": dormant,
        "dormantAfterSeconds": FLEET_DORMANT_AFTER_SECONDS,
    }


def register_agent(agent_id: str, name: str, model: str, available: bool = True) -> dict:
    """Create or refresh an agent registration without requiring a separate migration."""
    schema.ensure_schema()
    now = _now()
    with db.get_engine().begin() as conn:
        row = conn.execute(select(agents).where(agents.c.agent_id == agent_id)).first()
        if row is None:
            conn.execute(
                insert(agents).values(
                    agent_id=agent_id,
                    name=name,
                    model=model,
                    available=bool(available),
                    registered_at=now,
                    last_seen_at=now,
                )
            )
        else:
            conn.execute(
                update(agents)
                .where(agents.c.agent_id == agent_id)
                .values(name=name, model=model, available=bool(available), last_seen_at=now)
            )
        row = conn.execute(select(agents).where(agents.c.agent_id == agent_id)).first()
    return _agent_dict(row, now)


def touch_agent(agent_id: str) -> None:
    """Stamp ``last_seen_at`` and nothing else — the cheapest possible proof of life.

    Used by the long poll to keep a *parked* agent fresh. An agent blocked in
    :func:`wait_for_task` is demonstrably alive — the server is holding its connection open — so it
    should never need a second process to say so. This is what lets the agent protocol drop the
    background heartbeat daemon while idle, and with it every way that daemon could die unnoticed.
    """
    if not agent_id:
        return
    try:
        with db.get_engine().begin() as conn:
            conn.execute(
                update(agents).where(agents.c.agent_id == agent_id).values(last_seen_at=_now())
            )
    except Exception:  # noqa: BLE001 — liveness upkeep must never break the wait it serves.
        pass


def _model_key(value: str | None) -> str | None:
    """Fold a model name the way ``_MODEL_KEY_SQL`` folds the **task** column, in Python.

    Deliberately *not* the same as :func:`_normalise_model`, which additionally collapses runs of
    hyphens and strips them from the ends. The two sides of a match are folded differently by
    ``claim_next`` — the task column by the SQL, the agent's model by ``_normalise_model`` — so a
    snapshot that wants to agree with claimability has to reproduce **that pairing**, not pick one
    folding and apply it to both. Doing the latter reported ``Claude  Opus 4.5`` (a doubled space)
    as an unserved model while the very same agent was happily claiming those tasks.
    """
    if not isinstance(value, str):
        return None
    key = re.sub(r"[\s_]+", "-", value.strip().lower())
    return key or None


def _live_agent_model_keys(conn) -> set[str]:
    """Task-side keys that a live agent could claim, folded exactly as ``claim_next`` compares them.

    "Live" is ``HEARTBEAT_TIMEOUT_SECONDS``, the same window the directory uses to decide an agent is
    available — so this is exactly the set of models something is actually listening for.

    The agent's model goes through :func:`_normalise_model` because that is what ``claim_next`` binds
    as ``:model_key``; the task's goes through :func:`_model_key`. Fold either side with the other's
    function and this set stops agreeing with what is claimable, which turns the stall banner into a
    false alarm — the one failure mode a "nothing is listening" warning must not have.
    """
    cutoff = _now() - timedelta(seconds=HEARTBEAT_TIMEOUT_SECONDS)
    rows = conn.execute(
        select(agents.c.model).where(
            agents.c.available.is_(True), agents.c.last_seen_at.isnot(None), agents.c.last_seen_at >= cutoff
        )
    ).all()
    return {key for key in (_normalise_model(row.model) for row in rows) if key}


def queue_snapshot(model: str | None = None) -> dict:
    """How much work is ready, how much of it *this* caller could claim, and whether it is stranded.

    The first two numbers exist to separate states a bare "no task for you" cannot: an empty queue,
    and a queue full of work targeted at a different model. Those demand opposite responses — wait
    patiently, versus fix your registration — and for a long time they were the same ``204``, which
    is how tasks sat unclaimed while an agent reported that it had nothing to do.

    ``unservedModels``/``stalled``/``readyOldestAgeSeconds`` answer the question one level up, and
    the one that cost a whole afternoon: **is anything actually listening?** A worker whose parked
    wait died leaves no trace here — it simply stops heartbeating and drops out of the directory
    two minutes later — so the queue looked calm while a claimable task aged for over an hour. A
    ready model with no live agent is not a quiet queue, it is a broken one, and it now says so on
    every answer instead of being something only a human re-reading the dashboard could notice.
    """
    schema.ensure_schema()
    from . import worker_store

    worker_store.pause_expired()
    now = _now()
    with db.get_engine().connect() as conn:
        total = conn.execute(
            select(func.count()).select_from(tasks).where(tasks.c.status == READY)
        ).scalar_one()
        claimable = conn.execute(
            select(func.count())
            .select_from(tasks)
            .where(tasks.c.status == READY, tasks.c.managed_request_id.is_(None),
                   tasks.c.legacy_notification_at.is_(None), _model_clause(model))
        ).scalar_one()
        models = [
            row.model
            for row in conn.execute(
                select(tasks.c.model)
                .where(tasks.c.status == READY, tasks.c.model.isnot(None))
                .distinct()
            ).all()
        ]
        oldest = conn.execute(
            select(func.min(tasks.c.created_at)).where(tasks.c.status == READY)
        ).scalar_one_or_none()
        live_keys = _live_agent_model_keys(conn)
        managed_paused = conn.execute(
            select(func.count()).select_from(tasks).where(
                tasks.c.worker_state == "paused",
            )
        ).scalar_one()

    # A ready task carrying no model can be claimed by any agent, so it is stranded only when
    # nothing at all is alive. A targeted one is stranded when no live agent runs that model.
    unserved = sorted({name for name in models if _model_key(name) not in live_keys})
    oldest_age = None
    if oldest is not None:
        oldest_age = max(0, int((now - _as_utc(oldest)).total_seconds()))
    stalled = bool(unserved) or (int(total) > 0 and not live_keys)
    return {
        "ready": int(total),
        "claimable": int(claimable),
        "readyModels": sorted(models),
        # How long the oldest queued task has been waiting. An age that keeps climbing while
        # `waiting` is zero is the signature of every agent having quietly gone away.
        "readyOldestAgeSeconds": oldest_age,
        # Ready models that nothing alive is registered for. Non-empty is always actionable.
        "unservedModels": unserved,
        "liveAgentModels": sorted(live_keys),
        "stalled": stalled,
        "managedPaused": int(managed_paused),
    }


# --- Dispatch wakeup ------------------------------------------------------------------------------
#
# A parked long poll must learn about a new task *now*, not on its next scan. `add_task` bumps this
# generation counter and notifies, so every waiter wakes the instant work is filed. The counter
# matters as much as the notify: a waiter reads it *before* its first claim attempt, so a task filed
# during that attempt still leaves the counter changed and the waiter re-checks instead of sleeping
# through it. A plain Event has no such memory and loses exactly that race.
#
# This is an in-process signal, and it is reliable here because the platform runs **one gunicorn
# worker on one instance** (see AGENTS.md — live meeting rooms depend on the same invariant). The
# periodic re-check below is the safety net that keeps the design correct anyway: even with the
# signal lost entirely, a waiter degrades to polling every _WAIT_RECHECK_SECONDS rather than hanging.
_dispatch = threading.Condition()
_dispatch_generation = 0


def _announce_task() -> None:
    global _dispatch_generation
    with _dispatch:
        _dispatch_generation += 1
        _dispatch.notify_all()


def _dispatch_mark() -> int:
    with _dispatch:
        return _dispatch_generation


def _await_dispatch(mark: int, timeout: float) -> int:
    """Sleep until the dispatch counter moves past ``mark`` or ``timeout`` expires."""
    with _dispatch:
        if _dispatch_generation != mark:
            return _dispatch_generation
        _dispatch.wait(timeout)
        return _dispatch_generation


def heartbeat_agent(agent_id: str, available: bool | None = None, name: str | None = None,
                    model: str | None = None) -> dict | None:
    """Refresh an existing registration. ``available=false`` is an explicit graceful offline state.

    When the registration has been dropped (an agent silent past the display window is forgotten)
    **and** the caller supplied enough to rebuild it, this re-registers instead of failing. That
    closes a genuinely nasty trap: the old behaviour returned ``None`` -> ``404``, and since the
    only cure was a call the agent was not making, one late heartbeat meant every subsequent
    heartbeat failed forever. The agent stayed running, kept pinging, and was invisible the entire
    time. A heartbeat that carries its own identity can always heal itself.
    """
    schema.ensure_schema()
    values = {"last_seen_at": _now()}
    if available is not None:
        values["available"] = bool(available)
    if name is not None:
        values["name"] = name
    if model is not None:
        values["model"] = model
    with db.get_engine().begin() as conn:
        row = conn.execute(select(agents).where(agents.c.agent_id == agent_id)).first()
        if row is None:
            if not (name and model):
                return None
            revived = True
        else:
            revived = False
            conn.execute(update(agents).where(agents.c.agent_id == agent_id).values(**values))
            row = conn.execute(select(agents).where(agents.c.agent_id == agent_id)).first()
    if revived:
        agent = register_agent(
            agent_id, name, model, True if available is None else bool(available)
        )
    else:
        agent = _agent_dict(row)
    # An agent that is alive keeps its work alive: the same ping refreshes every running task this
    # agent holds, so a worker that only talks to the agent directory is never reclaimed as stale.
    # Going explicitly offline is not a sign of life for its tasks, so those are left to age out.
    if values.get("available", True):
        try:
            heartbeat_agent_tasks(agent_id)
        except Exception:  # noqa: BLE001 — the agent's own heartbeat must still succeed.
            pass
    return agent


def agent_model(agent_id: str) -> str | None:
    """Return a registered agent's model so claims can be bound to its registration."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(select(agents.c.model).where(agents.c.agent_id == agent_id)).first()
    return row.model if row else None


def list_tasks(limit: int = 50, status: str = READY, model: str | None = None) -> list[dict]:
    """Tasks in a given state, in the order a puller should try them (priority, then oldest).

    Defaults to the ready queue — the set an agent claims from.
    """
    schema.ensure_schema()
    _maybe_reclaim_stale()
    limit = max(1, min(int(limit), 200))
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(tasks)
            .where(tasks.c.status == status, _model_clause(model) if model is not None else True)
            .order_by(tasks.c.priority.desc(), tasks.c.created_at.asc())
            .limit(limit)
        ).all()
    return [_row_to_task(row) for row in rows]


def counts() -> dict:
    """How many tasks sit in each lifecycle state — powers the tab badge and the table headers."""
    schema.ensure_schema()
    _maybe_reclaim_stale()
    out = {READY: 0, RUNNING: 0, DONE: 0}
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(tasks.c.status, func.count()).group_by(tasks.c.status)
        ).all()
    for status, n in rows:
        out[status] = int(n)
    return out


def page_tasks(status: str, page: int = 1, per_page: int = 5) -> dict:
    """One page of tasks in a state, newest-first, with enough metadata to render a pager.

    Returns ``{items, total, page, pages, perPage}``. ``page`` is 1-based and clamped into range.
    """
    schema.ensure_schema()
    per_page = max(1, min(int(per_page), 50))
    order = _ORDER.get(status, (tasks.c.created_at.desc(),))
    with db.get_engine().connect() as conn:
        total = int(
            conn.execute(
                select(func.count()).select_from(tasks).where(tasks.c.status == status)
            ).scalar_one()
        )
        pages = max(1, (total + per_page - 1) // per_page)
        page = max(1, min(int(page), pages))
        rows = conn.execute(
            select(tasks)
            .where(tasks.c.status == status)
            .order_by(*order)
            .limit(per_page)
            .offset((page - 1) * per_page)
        ).all()
    return {
        "items": [_row_to_task(row) for row in rows],
        "total": total,
        "page": page,
        "pages": pages,
        "perPage": per_page,
    }


def bulk_update_tasks(task_ids: list[str], action: str) -> list[dict]:
    """Apply a human queue action to the selected task ids and return their new states."""
    if action not in {"requeue", "complete", "remove"}:
        raise ValueError("'action' must be 'requeue', 'complete', or 'remove'.")
    ids = list(dict.fromkeys(task_id.strip() for task_id in task_ids if isinstance(task_id, str)))
    if not ids:
        raise ValueError("'taskIds' must contain at least one task id.")
    if len(ids) > 200:
        raise ValueError("'taskIds' must contain at most 200 items.")

    schema.ensure_schema()
    now = _now()
    with db.get_engine().begin() as conn:
        rows = conn.execute(
            select(tasks).where(tasks.c.task_id.in_(ids)).with_for_update()
        ).all()
        found_ids = [row.task_id for row in rows]
        managed_rows = [
            row for row in rows if row.managed_request_id and row.status == RUNNING
        ]
        if managed_rows and action != "remove":
            raise ValueError("Managed tasks must be stopped and recovered through the worker's resume/requeue command.")
        if managed_rows:
            request_ids = [row.managed_request_id for row in managed_rows]
            claim_rows = conn.execute(
                select(worker_claims)
                .where(worker_claims.c.request_id.in_(request_ids))
                .with_for_update()
            ).all()
            claims_by_id = {row.request_id: row for row in claim_rows}
            removable = all(
                row.worker_state == "paused"
                and (claim := claims_by_id.get(row.managed_request_id)) is not None
                and claim.state == "paused"
                and claim.task_id == row.task_id
                and claim.agent_id == row.agent_id
                for row in managed_rows
            )
            if not removable:
                raise ValueError(
                    "Managed task removal requires a paused worker claim; stop the worker before removing its task."
                )
            # A paused managed claim still owns its task. Terminalise the server-side journal before
            # deleting the queue row so retained worker state reconciles the released tombstone and
            # can never resume the removed work. Task locks are acquired above and claim locks here,
            # matching the worker transition lock order.
            conn.execute(
                update(worker_claims)
                .where(
                    worker_claims.c.request_id.in_(request_ids),
                    worker_claims.c.state == "paused",
                )
                .values(
                    state="released",
                    reason="Removed by dashboard operator",
                    updated_at=now,
                )
            )
        if any(row.legacy_notification_at and (
            now - _as_utc(row.legacy_notification_at)
        ).total_seconds() < task_stale_timeout_seconds() for row in rows):
            raise ValueError("An owner notification is in progress; do not change its task yet.")
        if found_ids:
            if action == "remove":
                # Delete children explicitly so removal is reliable even when a backend does not
                # enforce the task-picture foreign key cascade.
                removed = [_row_to_task(row) for row in rows]
                conn.execute(delete(task_pictures).where(task_pictures.c.task_id.in_(found_ids)))
                conn.execute(delete(tasks).where(tasks.c.task_id.in_(found_ids)))
                return removed
            values = {
                "status": READY if action == "requeue" else DONE,
                "heartbeat_at": None,
                "agent_id": None,
                "managed_request_id": None,
                "worker_state": None,
                "worker_reason": None,
                "legacy_notification_at": None,
            }
            if action == "requeue":
                values.update(
                    claimed_at=None,
                    completed_at=None,
                    credits_used=None,
                    tokens_used=None,
                )
            else:
                values["completed_at"] = now
            criteria = [tasks.c.task_id.in_(found_ids)]
            if action == "complete":
                criteria.append(tasks.c.status != DONE)
            conn.execute(update(tasks).where(*criteria).values(**values))
            rows = conn.execute(select(tasks).where(tasks.c.task_id.in_(found_ids))).all()
    return [_row_to_task(row) for row in rows]


def _clean_email(email: str) -> str:
    return email.strip().lower()


def _user_dict(row, pending: bool = False) -> dict:
    return {
        "email": row.email,
        "name": row.name or "",
        "role": row.role,
        "tasksUsed": int(row.task_count or 0),
        "taskLimit": DEMO_TASK_LIMIT if row.role == DEMO_ROLE else None,
        "upgradeRequested": bool(pending),
        "createdAt": _iso(row.created_at),
        "updatedAt": _iso(row.updated_at),
    }


def _is_app_owner_or_admin(email: str) -> bool:
    try:
        from registry import SUB_APPS

        clean = email.strip().lower()
        for sub in SUB_APPS:
            if hasattr(sub, "is_admin_or_owner") and sub.is_admin_or_owner(clean):
                return True
            elif sub.owner and sub.owner.strip().lower() == clean:
                return True
            elif any(isinstance(a, str) and a.strip().lower() == clean for a in getattr(sub, "admins", ())):
                return True
    except Exception:
        pass
    return False


def _ensure_user_in_tx(conn, email: str, google_sub: str | None = None, name: str | None = None):
    """Get or create an account while holding the row lock used by task quota accounting."""
    email = _clean_email(email)
    row = conn.execute(select(users).where(users.c.email == email).with_for_update()).first()
    now = _now()
    if row is None:
        role = ADMIN_ROLE if email == ADMIN_EMAIL else (NORMAL_ROLE if _is_app_owner_or_admin(email) else DEMO_ROLE)
        conn.execute(
            text(
                f"INSERT INTO {users.name} "
                "(email, google_sub, name, role, task_count, created_at, updated_at) "
                "VALUES (:email, :google_sub, :name, :role, 0, :now, :now) "
                "ON CONFLICT (email) DO NOTHING"
            ),
            {
                "email": email,
                "google_sub": google_sub,
                "name": (name or "")[:200] or None,
                "role": role,
                "now": now,
            },
        )
        row = conn.execute(select(users).where(users.c.email == email).with_for_update()).first()
    else:
        values = {"updated_at": now}
        if google_sub:
            values["google_sub"] = google_sub[:255]
        if name:
            values["name"] = name[:200]
        # The one grandfathered admin can never be demoted by a stale session or a bad migration.
        if email == ADMIN_EMAIL and row.role != ADMIN_ROLE:
            values["role"] = ADMIN_ROLE
        elif row.role == DEMO_ROLE and _is_app_owner_or_admin(email):
            values["role"] = NORMAL_ROLE
        if values:
            conn.execute(update(users).where(users.c.email == email).values(**values))
            row = conn.execute(select(users).where(users.c.email == email).with_for_update()).first()
    return row


def user_status(email: str, google_sub: str | None = None, name: str | None = None) -> dict:
    """Return the signed-in user's role, quota and pending-request state."""
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        row = _ensure_user_in_tx(conn, email, google_sub, name)
        pending = conn.execute(
            select(func.count())
            .select_from(upgrade_requests)
            .where(upgrade_requests.c.email == row.email, upgrade_requests.c.status == "pending")
        ).scalar_one()
    return _user_dict(row, bool(pending))


def submit_upgrade_request(email: str, message: str | None = None) -> dict:
    """Create one pending upgrade request per user, idempotently."""
    schema.ensure_schema()
    email = _clean_email(email)
    now = _now()
    with db.get_engine().begin() as conn:
        user = _ensure_user_in_tx(conn, email)
        existing = conn.execute(
            select(upgrade_requests)
            .where(upgrade_requests.c.email == email, upgrade_requests.c.status == "pending")
            .order_by(upgrade_requests.c.created_at.desc())
            .with_for_update()
        ).first()
        created = False
        if existing is None and user.role == DEMO_ROLE:
            request_id = uuid.uuid4().hex
            conn.execute(
                insert(upgrade_requests).values(
                    request_id=request_id,
                    email=email,
                    message=(message or "").strip()[:2000] or None,
                    status="pending",
                    created_at=now,
                )
            )
            existing = conn.execute(
                select(upgrade_requests).where(upgrade_requests.c.request_id == request_id)
            ).first()
            created = True
        return {
            "requestId": existing.request_id if existing else None,
            "status": existing.status if existing else ("approved" if user.role != DEMO_ROLE else "pending"),
            "message": existing.message if existing else None,
            "createdAt": _iso(existing.created_at) if existing else None,
            "created": created,
            "account": _user_dict(user, bool(existing and existing.status == "pending")),
        }


def list_users() -> dict:
    """Return all accounts and upgrade requests for the admin dashboard."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        user_rows = conn.execute(select(users).order_by(users.c.created_at.asc(), users.c.email.asc())).all()
        request_rows = conn.execute(
            select(upgrade_requests).order_by(upgrade_requests.c.created_at.desc())
        ).all()
    pending_by_email = {
        row.email for row in request_rows if row.status == "pending"
    }
    return {
        "users": [_user_dict(row, row.email in pending_by_email) for row in user_rows],
        "requests": [
            {
                "requestId": row.request_id,
                "email": row.email,
                "message": row.message or "",
                "status": row.status,
                "createdAt": _iso(row.created_at),
                "reviewedAt": _iso(row.reviewed_at),
                "reviewedBy": row.reviewed_by,
            }
            for row in request_rows
        ],
    }


def approve_upgrade_request(request_id: str, reviewed_by: str) -> dict | None:
    """Approve a pending request and promote its account atomically."""
    schema.ensure_schema()
    now = _now()
    with db.get_engine().begin() as conn:
        request_row = conn.execute(
            select(upgrade_requests).where(upgrade_requests.c.request_id == request_id).with_for_update()
        ).first()
        if request_row is None:
            return None
        if request_row.status == "pending":
            conn.execute(
                update(users)
                .where(users.c.email == request_row.email)
                .values(role=NORMAL_ROLE, updated_at=now)
            )
            conn.execute(
                update(upgrade_requests)
                .where(upgrade_requests.c.request_id == request_id)
                .values(status="approved", reviewed_at=now, reviewed_by=_clean_email(reviewed_by))
            )
        user = conn.execute(select(users).where(users.c.email == request_row.email)).first()
        updated_request = conn.execute(
            select(upgrade_requests).where(upgrade_requests.c.request_id == request_id)
        ).first()
    return {
        "requestId": updated_request.request_id,
        "email": updated_request.email,
        "status": updated_request.status,
        "reviewedAt": _iso(updated_request.reviewed_at),
        "reviewedBy": updated_request.reviewed_by,
        "account": _user_dict(user, False),
    }


def add_task(
    title: str,
    payload: dict | None,
    priority: int = 0,
    files: list[dict] | None = None,
    pictures: list[dict] | None = None,
    owner_email: str | None = None,
    owner_sub: str | None = None,
    owner_name: str | None = None,
) -> dict:
    """Create one task and return it.

    ``files`` is an optional list of normalised attachment rows
    (``{"mimeType", "filename", "data", "sizeBytes"}``, see :func:`normalise_files`); each is stored
    in the child ``masterbuilder_task_pictures`` table in the order given. Any file type is
    accepted — images, audio, PDFs. ``pictures`` is the older name for the same argument and is
    still honoured. The task and all of its attachments are written in one transaction, so a task
    never lands with a partial set. The returned task echoes them as browser-ready
    ``{"mimeType", "filename", "sizeBytes", "dataUrl"}`` objects, under both ``files`` and — for
    the images among them — ``pictures``.

    The table keeps its ``…_task_pictures`` name deliberately: renaming it would mean moving every
    existing row, and the only thing gained is a nicer name for something no caller outside this
    module ever spells.
    """
    schema.ensure_schema()
    task_id = uuid.uuid4().hex
    payload = dict(payload if payload is not None else {})
    model = payload.get("model")
    body = json.dumps(payload, ensure_ascii=False)
    now = _now()
    files = files if files is not None else (pictures or [])
    with db.get_engine().begin() as conn:
        account = None
        if owner_email:
            account = _ensure_user_in_tx(conn, owner_email, owner_sub, owner_name)
            if account.role == DEMO_ROLE and int(account.task_count or 0) >= DEMO_TASK_LIMIT:
                pending = conn.execute(
                    select(func.count())
                    .select_from(upgrade_requests)
                    .where(upgrade_requests.c.email == account.email, upgrade_requests.c.status == "pending")
                ).scalar_one()
                raise DemoLimitError(_user_dict(account, bool(pending)))
        conn.execute(
            insert(tasks).values(
                task_id=task_id,
                title=(title or "")[:200],
                payload=body,
                priority=int(priority),
                status="ready",
                created_at=now,
                model=model,
            )
        )
        # One INSERT per attachment rather than a single executemany. The engine sets a 5 s
        # `statement_timeout` (see db.py) and an attachment can now be a 16 MB mp3, so batching a
        # dozen of them into one statement would put ~40 MB of base64 under a single 5 s budget.
        # Per-file statements give each its own, at the cost of a few round trips in one
        # transaction — the atomicity that matters here is the transaction's, not the statement's.
        for index, item in enumerate(files):
            conn.execute(
                insert(task_pictures).values(
                    task_id=task_id,
                    position=index,
                    mime_type=item.get("mimeType") or DEFAULT_MIME,
                    filename=item.get("filename"),
                    data=item["data"],
                    created_at=now,
                )
            )
        if account is not None:
            conn.execute(
                update(users)
                .where(users.c.email == account.email)
                .values(task_count=func.coalesce(users.c.task_count, 0) + 1, updated_at=now)
            )
    # Wake every parked agent now, so dispatch latency is the round trip rather than a poll
    # interval. Deliberately after the transaction commits: a waiter that woke early would claim
    # against a row that is not visible yet, find nothing, and go back to sleep having spent its
    # wakeup.
    _announce_task()
    attached = [
        {
            "mimeType": item.get("mimeType") or DEFAULT_MIME,
            "filename": item.get("filename"),
            "sizeBytes": item.get("sizeBytes") or _b64_size(item["data"]),
            "dataUrl": f"data:{item.get('mimeType') or DEFAULT_MIME};base64,{item['data']}",
        }
        for item in files
    ]
    return {
        "taskId": task_id,
        "title": (title or "")[:200],
        "payload": payload,
        "priority": int(priority),
        "status": "ready",
        "createdAt": now.isoformat(),
        "files": attached,
        "pictures": _images_only(attached),
    }


def get_task(task_id: str) -> dict | None:
    """Inspect a task without claiming it, **including every file attached to it**. ``None`` if it
    is gone.

    This is the retrieval method a client uses to fetch a task with both its description (in the
    payload) and its attachments: the returned task carries a ``files`` list of browser-ready
    ``{"mimeType", "filename", "sizeBytes", "dataUrl"}`` objects, in the order they were attached,
    plus ``pictures`` — the image subset, kept for readers written before attachments could be
    anything else. It also carries the worker's completion ``report`` — this is the single-task
    read, so it is the right place to pay for the full text the list endpoints deliberately leave
    out.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(select(tasks).where(tasks.c.task_id == task_id)).first()
        if row is None:
            return None
        task = _row_to_task(row, include_report=True)
        files = _files_for(conn, task_id)
        task["files"] = files
        task["pictures"] = _images_only(files)
    return task


def task_report(task_id: str) -> dict | None:
    """The completion report for one task, plus the few fields needed to head it.

    Returns ``None`` only when the task does not exist. A task that exists but has no report comes
    back with ``report: None`` — "finished without a report" is a real, explainable state, and
    collapsing it into a 404 would make a missing task and a missing report look identical.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(
            select(
                tasks.c.task_id,
                tasks.c.title,
                tasks.c.payload,
                tasks.c.status,
                tasks.c.model,
                tasks.c.created_at,
                tasks.c.claimed_at,
                tasks.c.completed_at,
                tasks.c.report,
            ).where(tasks.c.task_id == task_id)
        ).first()
    if row is None:
        return None
    try:
        payload = json.loads(row.payload) if row.payload else {}
    except (ValueError, TypeError):
        payload = {}
    report = (row.report or "").strip() or None
    return {
        "taskId": row.task_id,
        "title": row.title or "",
        "app": payload.get("app") if isinstance(payload, dict) else None,
        "owner": payload.get("owner") if isinstance(payload, dict) else None,
        # The original instruction, so the report can be read beside what was actually asked for
        # without a second request.
        "instruction": payload.get("instruction") if isinstance(payload, dict) else None,
        "status": row.status,
        "model": row.model,
        "createdAt": _iso(row.created_at),
        "claimedAt": _iso(row.claimed_at),
        "completedAt": _iso(row.completed_at),
        "report": report,
        "hasReport": report is not None,
    }


def claim_by_id(task_id: str, model: str | None = None, agent_id: str | None = None) -> dict | None:
    """Claim a specific task by moving it from ready to running.

    An atomic conditional UPDATE: only a row that is still ``ready`` transitions, and the
    ``RETURNING`` reports whether this caller's update was the one that moved it. ``None`` means the
    row was already claimed or gone — exactly the "another agent got there first" signal the API
    turns into a ``404``. The task is *not* deleted; it lives on as ``running`` so the dashboard can
    show it, while the guarantee that only one caller ever claims it is unchanged.

    The claim also starts the task's liveness clock (``heartbeat_at``) and records the claiming
    ``agent_id``, so an abandoned task can be told apart from one still being worked.
    """
    schema.ensure_schema()
    _maybe_reclaim_stale()
    now = _now()
    with db.get_engine().begin() as conn:
        row = conn.execute(
            update(tasks)
            .where(tasks.c.task_id == task_id, tasks.c.status == READY,
                   tasks.c.managed_request_id.is_(None), tasks.c.legacy_notification_at.is_(None),
                   _model_clause(model))
            .values(status=RUNNING, claimed_at=now, heartbeat_at=now, agent_id=agent_id)
            .returning(*tasks.c)
        ).first()
    return _row_to_task(row) if row else None


def claim_next(model: str | None = None, agent_id: str | None = None) -> dict | None:
    """Atomically claim the highest-priority ready task, or ``None`` when the queue is empty.

    One statement, no list-then-claim window: it selects the next ready row with
    ``FOR UPDATE SKIP LOCKED`` and flips it to ``running`` in place. ``SKIP LOCKED`` lets concurrent
    callers each grab a *different* row instead of contending on the same one, so N agents draining
    the queue never collide and never double-work.

    Model matching folds both sides (see :func:`_normalise_model`) so a difference in case or
    punctuation between the agent's registration and the task's target cannot make a task
    permanently unclaimable while reporting an empty queue.
    """
    schema.ensure_schema()
    # Sweep first, so a task abandoned by a dead agent is back in the queue and claimable by this
    # very call rather than waiting for the next one.
    _maybe_reclaim_stale()
    table = tasks.name
    statement = text(
        f"""
        UPDATE {table}
           SET status = 'running', claimed_at = :now, heartbeat_at = :now, agent_id = :agent_id
        WHERE task_id = (
            SELECT task_id FROM {table}
            WHERE status = 'ready' AND managed_request_id IS NULL AND legacy_notification_at IS NULL
              AND (model IS NULL OR model = :model OR {_MODEL_KEY_SQL} = :model_key)
            ORDER BY priority DESC, created_at ASC
            LIMIT 1
            FOR UPDATE SKIP LOCKED
        )
        RETURNING task_id, title, payload, priority, status, created_at, claimed_at, completed_at,
                  model, credits_used, tokens_used, heartbeat_at, agent_id, stale_count
        """
    )
    with db.get_engine().begin() as conn:
        row = conn.execute(
            statement,
            {
                "now": _now(),
                "model": model,
                "model_key": _normalise_model(model),
                "agent_id": agent_id,
            },
        ).first()
    return _row_to_task(row) if row else None


_waiters_lock = threading.Lock()
_waiters = 0


def waiting_count() -> int:
    """How many agents are currently parked in a long poll (for /config and diagnostics)."""
    with _waiters_lock:
        return _waiters


def wait_for_task(
    model: str | None = None,
    agent_id: str | None = None,
    wait_seconds: float = WAIT_DEFAULT_SECONDS,
) -> tuple[dict | None, str]:
    """Claim the next task for this caller, blocking until one exists or the wait expires.

    Returns ``(task, reason)``. ``reason`` is the whole point: an empty answer must say *why* it is
    empty, because "the queue is empty" and "the queue is full of work you are not eligible for"
    look identical from the client and demand opposite responses.

    =============== ===========================================================================
    ``claimed``     A task is returned. Nothing else to interpret.
    ``timeout``     Waited the full window, queue had nothing claimable. Normal idling.
    ``busy``        Too many agents already parked; answered immediately so a thread was not
                    held. Ask again — this is backpressure, not an error.
    ``no-wait``     Caller asked for a zero wait, i.e. an ordinary non-blocking claim.
    =============== ===========================================================================

    The dispatch mark is read **before** the first claim attempt, so a task filed during that
    attempt still moves the counter and the waiter re-checks rather than sleeping through the very
    task it was waiting for. Getting that order wrong reintroduces exactly the missed-wakeup the
    long poll exists to remove.

    No database connection is held while parked: each cycle is a short claim transaction, then a
    sleep on the condition variable. Holding one across a 170-second sleep would exhaust the pool
    and take the rest of the site with it.
    """
    global _waiters

    mark = _dispatch_mark()
    task = claim_next(model=model, agent_id=agent_id)
    if task is not None:
        return task, "claimed"
    if wait_seconds <= 0:
        return None, "no-wait"

    with _waiters_lock:
        if _waiters >= MAX_WAITERS:
            return None, "busy"
        _waiters += 1
    try:
        deadline = time.monotonic() + wait_seconds
        touch_agent(agent_id)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None, "timeout"
            mark = _await_dispatch(mark, min(remaining, _WAIT_RECHECK_SECONDS))
            task = claim_next(model=model, agent_id=agent_id)
            if task is not None:
                return task, "claimed"
            # Parked and still alive: say so. This is why a waiting agent needs no heartbeat daemon.
            touch_agent(agent_id)
    finally:
        with _waiters_lock:
            _waiters -= 1


def heartbeat_task(task_id: str, agent_id: str | None = None) -> dict | None:
    """Say "I am still working this" — refresh a running task's ``heartbeat_at``.

    Only a ``running`` row is touched, so heartbeating a pending, completed or already-requeued task
    returns ``None`` (a ``404`` to the caller). That ``None`` is the signal a worker needs: its task
    was taken away because it went quiet, so it should stop rather than finish work nobody is
    waiting for. A supplied ``agent_id`` is recorded, which adopts a task claimed by an older client
    that never identified itself.
    """
    schema.ensure_schema()
    values = {"heartbeat_at": _now()}
    if agent_id:
        values["agent_id"] = agent_id
    with db.get_engine().begin() as conn:
        row = conn.execute(
            update(tasks)
            .where(tasks.c.task_id == task_id, tasks.c.status == RUNNING,
                   tasks.c.managed_request_id.is_(None))
            .values(**values)
            .returning(*tasks.c)
        ).first()
    return _row_to_task(row) if row else None


def heartbeat_agent_tasks(agent_id: str) -> int:
    """Refresh every running task held by ``agent_id``; returns how many were touched.

    An agent that pings the agent directory is by definition alive, so its tasks are alive too.
    Wiring the two together means an existing worker that only sends agent heartbeats never has its
    task reclaimed underneath it, and a worker only has to remember one call.
    """
    if not agent_id:
        return 0
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        result = conn.execute(
            update(tasks)
            .where(tasks.c.status == RUNNING, tasks.c.agent_id == agent_id,
                   tasks.c.managed_request_id.is_(None))
            .values(heartbeat_at=_now())
        )
    return int(result.rowcount or 0)


def reclaim_stale_tasks(timeout_seconds: int | None = None) -> list[dict]:
    """Move every running task whose worker has gone silent back to ``ready``.

    Staleness is measured from the most recent sign of life — ``heartbeat_at``, falling back to
    ``claimed_at`` and then ``created_at`` for rows claimed before heartbeats existed. A reclaimed
    task keeps its payload and priority but loses its claim: ``claimed_at``, ``heartbeat_at`` and
    ``agent_id`` are cleared so it looks exactly like a task that was never claimed, and
    ``stale_count`` is incremented so the dashboard can show that it was requeued.

    One statement, so several processes sweeping at once cannot reclaim the same row twice, and a
    worker completing at the same instant either wins (its ``running → done`` lands first) or finds
    its task already requeued and gets a ``404``.
    """
    schema.ensure_schema()
    from . import worker_store

    worker_store.pause_expired()
    cutoff = _now() - timedelta(seconds=timeout_seconds or task_stale_timeout_seconds())
    with db.get_engine().begin() as conn:
        rows = conn.execute(
            update(tasks)
            .where(
                tasks.c.status == RUNNING,
                tasks.c.managed_request_id.is_(None),
                tasks.c.legacy_notification_at.is_(None),
                func.coalesce(tasks.c.heartbeat_at, tasks.c.claimed_at, tasks.c.created_at) < cutoff,
            )
            .values(
                status=READY,
                claimed_at=None,
                heartbeat_at=None,
                agent_id=None,
                stale_count=func.coalesce(tasks.c.stale_count, 0) + 1,
            )
            .returning(*tasks.c)
        ).all()
    if rows:
        # A requeued task is new work as far as an idle agent is concerned, so wake the parked ones
        # rather than making the abandoned task wait for someone's next scan.
        _announce_task()
    return [_row_to_task(row) for row in rows]


_sweep_lock = threading.Lock()
_last_sweep: datetime | None = None


def _maybe_reclaim_stale() -> None:
    """Run the stale sweep off ordinary queue traffic, at most once a minute.

    There is no scheduler in the web process (one gunicorn worker, no background jobs), so the
    sweep piggybacks on the calls that care about the answer: claiming, listing, and the dashboard's
    board. It is throttled so a dashboard on a 5-second refresh does not turn into a write per
    request, and it never raises — a sweep failing must not take down a read of the queue.
    """
    global _last_sweep
    now = _now()
    with _sweep_lock:
        if _last_sweep and (now - _last_sweep).total_seconds() < _STALE_SWEEP_MIN_INTERVAL_SECONDS:
            return
        _last_sweep = now
    try:
        reclaim_stale_tasks()
    except Exception:  # noqa: BLE001 — housekeeping must never break the caller's request.
        pass


def complete_task(
    task_id: str,
    credits_used: float | None = None,
    tokens_used: int | None = None,
    completed_model: str | None = None,
    report: str | None = None,
) -> dict | None:
    """Mark a running task done. Atomic UPDATE running->done; ``None`` if it was not running.

    ``credits_used`` is the Azure AI credit spend the worker measured for the task (1 credit =
    1 cent). It is optional: a worker that does not measure simply omits it, and the task keeps a
    NULL, which the Stat tab reads as "fall back to the runtime estimate for this one".

    ``tokens_used`` is the total LLM token count the worker measured for this task. It is optional:
    workers that do not measure it leave it NULL.

    ``completed_model`` is the exact model that actually finished the task. When the task was filed
    as "any model", completion is where the queue learns which concrete model really did the work,
    so the Completed table can audit the real model instead of a generic placeholder.

    ``report`` is the worker's account of what it did — the same text it emails the owner. Storing
    it here is what lets the dashboard show that account to someone who would rather not open their
    inbox. Optional, so a worker that sends none simply leaves the task without one.
    """
    schema.ensure_schema()
    values = {"status": DONE, "completed_at": _now()}
    if credits_used is not None:
        values["credits_used"] = float(credits_used)
    if tokens_used is not None:
        values["tokens_used"] = int(tokens_used)
    if completed_model is not None:
        values["model"] = str(completed_model).strip()[:200] or None
    if report is not None:
        # Bounded so a runaway worker cannot write an unbounded blob into a row the dashboard
        # fetches. Generous enough for a full report plus the original task text it quotes.
        text_value = str(report).strip()
        values["report"] = text_value[:REPORT_MAX_CHARS] or None
    with db.get_engine().begin() as conn:
        row = conn.execute(
            update(tasks)
            .where(tasks.c.task_id == task_id, tasks.c.status == RUNNING,
                   tasks.c.managed_request_id.is_(None), tasks.c.legacy_notification_at.is_(None))
            .values(**values)
            .returning(*tasks.c)
        ).first()
    return _row_to_task(row) if row else None


# --- Statistics (powers the Stat tab) ------------------------------------------------------------
#
# The queue is small (one row per task), so the honest, backend-neutral way to compute breakdowns is
# to read every task once and aggregate in Python — no database-specific JSON operators, so it behaves
# identically on any backend, exactly like everything else here. Buckets are keyed in **UTC** (the
# stored timestamps are timezone-aware UTC); the UI labels them as such.

_MAX_DAYS = 60      # cap the day series so the response stays small on a long-lived queue
_MAX_WEEKS = 26     # ~6 months of weeks

# What a task "costs" in USD. Two sources, in order of preference:
#
#   1. **Measured spend.** If the worker reported `credits_used` when it completed the task, that is
#      the real Azure AI spend for the task (1 credit = 1 cent), and it is used verbatim. This is the
#      honest number and always wins when present.
#   2. **Runtime estimate.** Otherwise there is no per-token billing wired into the queue, so the
#      tunable proxy is **agent runtime**: an agent holds a session for as long as a task runs, and
#      that compute is what money is spent on. Cost is `running_hours * rate`, where the rate is a
#      flat USD/hour the operator can override with MASTERBUILDER_COST_USD_PER_HOUR without a code
#      change. A ready task has not run yet, so it costs nothing; a running task accrues cost from
#      when it was claimed up to now; a completed task's cost is fixed at its claimed→completed span.
_DEFAULT_COST_USD_PER_HOUR = 6.0

# 1 Azure AI Credit == 1 cent.
USD_PER_CREDIT = 0.01


def cost_rate_usd_per_hour() -> float:
    """The USD/hour rate used to price a task's runtime. Env-overridable, never negative."""
    raw = os.environ.get("MASTERBUILDER_COST_USD_PER_HOUR", "").strip()
    if raw:
        try:
            value = float(raw)
            if value >= 0:
                return value
        except ValueError:
            pass
    return _DEFAULT_COST_USD_PER_HOUR


def _task_cost_usd(status: str, claimed_at, completed_at, now: datetime, rate: float,
                   credits_used=None) -> float:
    """Price one task.

    Measured spend wins: a reported ``credits_used`` is the real bill, so it is converted straight to
    USD regardless of how long the task ran. Otherwise fall back to runtime — ready → 0;
    running → now − claimed; done → completed − claimed.
    """
    if credits_used is not None:
        try:
            credits = float(credits_used)
        except (TypeError, ValueError):
            credits = 0.0
        return max(0.0, credits) * USD_PER_CREDIT
    if not claimed_at:
        return 0.0
    if status == DONE and completed_at:
        end = completed_at
    elif status == RUNNING:
        end = now
    else:
        return 0.0
    # Postgres stores TIMESTAMPTZ (tz-aware); some backends (e.g. SQLite) return naive datetimes, so
    # coerce both sides to UTC before subtracting rather than raising on a naive/aware mismatch.
    claimed_at = _as_utc(claimed_at)
    end = _as_utc(end)
    seconds = (end - claimed_at).total_seconds()
    if seconds <= 0:
        return 0.0
    return (seconds / 3600.0) * rate


def _app_of(payload: dict, title: str) -> str:
    app = payload.get("app") if isinstance(payload, dict) else None
    return (app or title or "").strip() or "—"


def _user_of(payload: dict) -> str:
    owner = payload.get("owner") if isinstance(payload, dict) else None
    return (owner or "").strip() or "—"


def _day_key(value) -> str | None:
    return value.date().isoformat() if value else None


def _week_key(value) -> str | None:
    if not value:
        return None
    iso = value.isocalendar()
    # isocalendar() is a named tuple on 3.9+, but index access works everywhere.
    return f"{iso[0]}-W{iso[1]:02d}"


def stats() -> dict:
    """Aggregate the whole queue into the breakdowns the Stat tab renders.

    Returns overall totals plus per-app, per-user, per-day and per-week breakdowns. Each time bucket
    reports how many tasks were *created* and how many were *completed* in it, so the same series
    doubles as an activity chart. Everything is derived from a single pass over the tasks, keyed in
    UTC.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(
                tasks.c.title,
                tasks.c.payload,
                tasks.c.status,
                tasks.c.created_at,
                tasks.c.claimed_at,
                tasks.c.completed_at,
                tasks.c.credits_used,
            )
        ).all()

    totals = {READY: 0, RUNNING: 0, DONE: 0}
    by_app: dict[str, dict] = {}
    by_user: dict[str, dict] = {}
    by_day: dict[str, dict] = {}
    by_week: dict[str, dict] = {}
    complete_durations: list[float] = []
    rate = cost_rate_usd_per_hour()
    now = _now()
    total_cost = 0.0
    measured_tasks = 0  # how many tasks priced from real reported spend rather than the estimate

    def _bucket(store_: dict, key: str) -> dict:
        slot = store_.get(key)
        if slot is None:
            slot = {"created": 0, "completed": 0}
            store_[key] = slot
        return slot

    for row in rows:
        try:
            payload = json.loads(row.payload) if row.payload else {}
        except (ValueError, TypeError):
            payload = {}
        status = row.status if row.status in totals else READY
        totals[status] += 1

        cost = _task_cost_usd(
            status, row.claimed_at, row.completed_at, now, rate,
            getattr(row, "credits_used", None),
        )
        total_cost += cost
        if getattr(row, "credits_used", None) is not None:
            measured_tasks += 1

        app = _app_of(payload, row.title or "")
        app_slot = by_app.setdefault(
            app, {"app": app, "total": 0, READY: 0, RUNNING: 0, DONE: 0, "cost": 0.0}
        )
        app_slot["total"] += 1
        app_slot[status] += 1
        app_slot["cost"] += cost

        user = _user_of(payload)
        user_slot = by_user.setdefault(user, {"user": user, "total": 0, DONE: 0, "cost": 0.0})
        user_slot["total"] += 1
        user_slot["cost"] += cost
        if status == DONE:
            user_slot[DONE] += 1

        created_day = _day_key(row.created_at)
        if created_day:
            _bucket(by_day, created_day)["created"] += 1
        created_week = _week_key(row.created_at)
        if created_week:
            _bucket(by_week, created_week)["created"] += 1

        if status == DONE and row.completed_at:
            done_day = _day_key(row.completed_at)
            if done_day:
                _bucket(by_day, done_day)["completed"] += 1
            done_week = _week_key(row.completed_at)
            if done_week:
                _bucket(by_week, done_week)["completed"] += 1
            if row.claimed_at:
                delta = (row.completed_at - row.claimed_at).total_seconds()
                if delta >= 0:
                    complete_durations.append(delta)

    def _series(store_: dict, key_name: str, cap: int) -> list[dict]:
        # Newest buckets are the interesting ones; keep the last `cap`, returned oldest-first so the
        # UI can draw a left-to-right timeline.
        ordered = sorted(store_.keys())
        kept = ordered[-cap:]
        return [
            {key_name: k, "created": store_[k]["created"], "completed": store_[k]["completed"]}
            for k in kept
        ]

    by_app_list = sorted(by_app.values(), key=lambda a: (-a["total"], a["app"].lower()))
    by_user_list = sorted(by_user.values(), key=lambda u: (-u["total"], u["user"].lower()))
    # Round each aggregate to cents so the client renders exact currency, not a long float.
    for slot in by_app_list:
        slot["cost"] = round(slot["cost"], 2)
    for slot in by_user_list:
        slot["cost"] = round(slot["cost"], 2)

    avg_seconds = (sum(complete_durations) / len(complete_durations)) if complete_durations else None

    return {
        "totals": {
            READY: totals[READY],
            RUNNING: totals[RUNNING],
            DONE: totals[DONE],
            "total": totals[READY] + totals[RUNNING] + totals[DONE],
            "apps": len(by_app),
            "users": len(by_user),
            "avgCompleteSeconds": avg_seconds,
            "costUsd": round(total_cost, 2),
            "costRateUsdPerHour": rate,
            # How many tasks were priced from real measured spend. The rest use the runtime
            # estimate, so the UI can say how trustworthy the total is.
            "costMeasuredTasks": measured_tasks,
        },
        "byApp": by_app_list,
        "byUser": by_user_list,
        "byDay": _series(by_day, "date", _MAX_DAYS),
        "byWeek": _series(by_week, "week", _MAX_WEEKS),
    }
