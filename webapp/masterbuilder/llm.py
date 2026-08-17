"""Turn dictated speech into a polished task instruction with a text LLM.

The Task builder's "Talk to edit" flow captures speech in the browser, then posts the raw
transcript here. The server asks **gpt-5.6-luna** (Azure OpenAI, v1 Responses API) to shape it
into a crisp task instruction and returns the text, which the page drops back into the
"Task instruction" box.

luna is chosen deliberately: it is one of the few models whose credentials are set on the App
Service, so this works in production with no extra configuration. The key never leaves the server.

Degradation follows the platform rule: with the endpoint or key unset, :func:`is_enabled` is false,
the page hides the control, and the route reports it rather than 500-ing.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request

_log = logging.getLogger(__name__)

# The model moved from gpt-5.6-terra to gpt-5.6-luna — same resource, same endpoint, same key, a
# different deployment. The old names are kept as a fallback so the switch does not have to land in
# every environment at once: a worktree or App Service still carrying only AZURE_OPENAI_TERRA_* keeps
# working instead of silently losing the capability. Delete the fallback once nothing sets the old
# names.
_ENDPOINT_VARS = ("AZURE_OPENAI_LUNA_ENDPOINT", "AZURE_OPENAI_TERRA_ENDPOINT")
_KEY_VARS = ("AZURE_OPENAI_LUNA_KEY", "AZURE_OPENAI_TERRA_KEY")
_DEPLOYMENT_VARS = ("AZURE_OPENAI_LUNA_DEPLOYMENT", "AZURE_OPENAI_TERRA_DEPLOYMENT")

# The failover copy of the same deployment, and the reason it is a *different* resource.
#
# Note that the terra names above are **not** a failover: they are the same endpoint and the same key
# on the same resource, kept only so a rename could land gradually. That distinction stopped being
# academic — main luna shares one resource and one key with both realtime deployments and FLUX, and
# when that subscription was disabled every one of them returned 401 at once. Both entries in the
# chain above were dead, and this module lost dictation formatting and task titles while a perfectly
# healthy backup sat configured and unused.
#
# The backup lives in another resource in another subscription with its own key, and speaks the
# identical v1 Responses protocol with the identical deployment name — so failing over is a swap of
# endpoint and key and nothing else.
_BACKUP_ENDPOINT_VARS = ("AZURE_OPENAI_LUNA_BACKUP_ENDPOINT",)
_BACKUP_KEY_VARS = ("AZURE_OPENAI_LUNA_BACKUP_KEY",)
_BACKUP_DEPLOYMENT_VARS = ("AZURE_OPENAI_LUNA_BACKUP_DEPLOYMENT",)

# A malformed request must NOT fail over: the backup would reject it identically, so trying it only
# doubles the caller's wait and hides our own bug behind a second failure.
_NO_FAILOVER_STATUSES = frozenset({400, 413, 422})

# Once main has failed, stop paying its timeout on every subsequent call. After a failover the order
# is reversed for this long, and one success on main clears it immediately. It is a preference and
# never an exclusion — main stays in the list, so the breaker can never be the reason a call fails.
_MAIN_COOLDOWN_SECONDS = 120.0
_failover_lock = threading.Lock()
_main_down_until = 0.0

# Named for the error messages and docs, which should say what the app actually wants configured.
_ENDPOINT_VAR = _ENDPOINT_VARS[0]
_KEY_VAR = _KEY_VARS[0]
_DEPLOYMENT_VAR = _DEPLOYMENT_VARS[0]


def _first_set(names: tuple[str, ...]) -> str | None:
    """The first of ``names`` with a non-empty value, or ``None``."""
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


_TIMEOUT_SECONDS = 30
# luna spends output tokens on reasoning before it emits text, so give it real room.
_MAX_OUTPUT_TOKENS = 2000

_SYSTEM_PROMPT = (
    "You are an assistant that turns a person's dictated, rambling speech into a single clear, "
    "well-structured software task instruction for a coding agent. "
    "Write in the imperative mood, be concrete and specific, keep it concise, and preserve every "
    "concrete detail the speaker gave (names, numbers, files, behaviours). "
    "Do not invent requirements that were not spoken. "
    "Return ONLY the task instruction text itself — no preamble, no quotes, no markdown headings, "
    "no commentary."
)

# A title is one short line, so the model needs far less room than a full instruction.
_TITLE_MAX_OUTPUT_TOKENS = 200
_TITLE_MAX_WORDS = 9

_TITLE_SYSTEM_PROMPT = (
    "You write a very short title for a software task, given its full instruction. "
    f"The title must be a single short sentence of at most {_TITLE_MAX_WORDS} words, in the "
    "imperative mood, capturing the essence of the task. "
    "Return ONLY the title text — no quotes, no trailing period, no preamble, no markdown."
)


class LLMError(RuntimeError):
    """Raised when the model cannot be reached or returns nothing usable."""


def endpoint() -> str | None:
    return _first_set(_ENDPOINT_VARS)


def _key() -> str | None:
    return _first_set(_KEY_VARS)


def deployment() -> str | None:
    return _first_set(_DEPLOYMENT_VARS)


def backup_endpoint() -> str | None:
    return _first_set(_BACKUP_ENDPOINT_VARS)


def _backup_key() -> str | None:
    return _first_set(_BACKUP_KEY_VARS)


def backup_deployment() -> str | None:
    return _first_set(_BACKUP_DEPLOYMENT_VARS)


def has_backup() -> bool:
    """Whether a failover copy is configured. A missing backup is not a broken app — the formatter
    runs on main exactly as before."""
    return bool(backup_endpoint() and _backup_key() and backup_deployment())


def _targets() -> list[tuple[str, str, str, str]]:
    """The endpoints to try, in order: ``(label, url, key, deployment)``.

    Normally main first with the backup behind it; after main has failed the order is reversed for
    ``_MAIN_COOLDOWN_SECONDS``. Both always appear, so a preference can never become an exclusion.
    """
    main = (endpoint(), _key(), deployment())
    backup = (backup_endpoint(), _backup_key(), backup_deployment())
    ordered = [("luna", main), ("luna-backup", backup)]
    if _main_in_cooldown():
        ordered.reverse()
    return [
        (label, url, key, model)
        for label, (url, key, model) in ordered
        if url and key and model
    ]


def _main_in_cooldown() -> bool:
    with _failover_lock:
        return time.monotonic() < _main_down_until


def _note_main_down() -> None:
    global _main_down_until
    with _failover_lock:
        _main_down_until = time.monotonic() + _MAIN_COOLDOWN_SECONDS


def _note_main_up() -> None:
    global _main_down_until
    with _failover_lock:
        _main_down_until = 0.0


def is_enabled() -> bool:
    """Whether the formatter can run at all — on main, or on the backup alone.

    Keyed on "is there any usable endpoint" rather than on main specifically, so an outage on the
    main resource degrades nothing while a backup is configured.
    """
    return bool(_targets())


def _build_user_prompt(transcript: str, existing: str) -> str:
    transcript = (transcript or "").strip()
    existing = (existing or "").strip()
    if existing:
        return (
            "There is already a task instruction in progress. Treat it as context and BUILD ON "
            "TOP of it: fold in what was just dictated, keeping the earlier intent unless the new "
            "dictation clearly changes it, and return the complete, updated task instruction.\n\n"
            f"CURRENT TASK INSTRUCTION:\n{existing}\n\n"
            f"NEWLY DICTATED SPEECH:\n{transcript}"
        )
    return (
        "Summarize the following dictated speech into a single clear task instruction.\n\n"
        f"DICTATED SPEECH:\n{transcript}"
    )


def _is_vietnamese(language: str) -> bool:
    """A tolerant check for a Vietnamese language hint (``vi``, ``vi-VN``, …)."""
    return (language or "").strip().lower().startswith("vi")


def _system_prompt(language: str) -> str:
    """The base instruction-shaping prompt, with a directive to write in the speaker's language.

    A Vietnamese dictation must yield a Vietnamese instruction; every other (or unknown) language
    defaults to English, preserving the previous behaviour.
    """
    if _is_vietnamese(language):
        return _SYSTEM_PROMPT + " Write the task instruction in Vietnamese (tiếng Việt)."
    return _SYSTEM_PROMPT + " Write the task instruction in English."


def format_instruction(transcript: str, existing: str = "", language: str = "") -> str:
    """Ask luna to shape ``transcript`` into a task instruction, using ``existing`` as context.

    ``language`` is the dominant language detected in the dictation; when it is Vietnamese the
    instruction is written in Vietnamese, otherwise English. Raises :class:`LLMError` on any failure
    so the route can return a clean 502/503.
    """
    if not (transcript or "").strip():
        raise LLMError("Nothing was dictated.")

    return _respond(
        _system_prompt(language),
        _build_user_prompt(transcript, existing),
        _MAX_OUTPUT_TOKENS,
    )


def fallback_title(instruction: str) -> str:
    """Derive a short title from an instruction without the model.

    A pure-Python fallback for when luna is unconfigured or unreachable: take the leading words of
    the instruction, capped at :data:`_TITLE_MAX_WORDS`, so the queue still shows something readable
    per the platform rule that a missing capability disables only itself.
    """
    words = (instruction or "").strip().split()
    if not words:
        return ""
    title = " ".join(words[:_TITLE_MAX_WORDS])
    if len(words) > _TITLE_MAX_WORDS:
        title += "…"
    return title


def generate_title(instruction: str) -> str:
    """Ask luna for a short (<10 word) title summarising a task instruction.

    Falls back to :func:`fallback_title` when the model is unconfigured or fails, so title
    generation never blocks task creation. Always returns a non-empty string for a non-empty
    instruction.
    """
    instruction = (instruction or "").strip()
    if not instruction:
        return ""

    if is_enabled():
        try:
            title = _respond(
                _TITLE_SYSTEM_PROMPT,
                f"Write the title for this task instruction:\n\n{instruction}",
                _TITLE_MAX_OUTPUT_TOKENS,
            )
        except LLMError:
            title = ""
        title = _tidy_title(title)
        if title:
            return title

    return fallback_title(instruction)


def _tidy_title(title: str) -> str:
    """Strip stray quoting/punctuation and clamp an over-long model title to the word cap."""
    title = (title or "").strip().strip('"').strip("'").strip()
    title = title.splitlines()[0].strip() if title else ""
    title = title.rstrip(".")
    words = title.split()
    if len(words) > _TITLE_MAX_WORDS:
        title = " ".join(words[:_TITLE_MAX_WORDS]) + "…"
    return title.strip()


def _respond(instructions: str, input_text: str, max_output_tokens: int) -> str:
    """POST one prompt to luna's v1 Responses API, failing over to the backup deployment.

    Both call sites in this module go through here, so the failover is the transport's property
    rather than something each of them has to remember. The two endpoints are byte compatible —
    same v1 Responses body, same deployment name — so a failover changes nothing about the request
    except which resource receives it.

    A failover is always **logged at warning level**. A backup that answers silently is worse than
    no backup at all: the caller sees a normal answer, and a main-resource outage that ought to be
    fixed becomes invisible for as long as the backup holds.

    Raises :class:`LLMError` when no endpoint can answer.
    """
    targets = _targets()
    if not targets:
        raise LLMError("The instruction formatter is not configured on the server.")
    main_configured = bool(endpoint() and _key() and deployment())

    def body_for(model: str) -> bytes:
        """The request body. Built per target because only the deployment name differs."""
        return json.dumps(
            {
                "model": model,
                "instructions": instructions,
                "input": input_text,
                "max_output_tokens": max_output_tokens,
            }
        ).encode("utf-8")

    errors: dict[str, LLMError] = {}
    first_error: LLMError | None = None
    for index, (label, url, key, model) in enumerate(targets):
        try:
            raw = _request(url, key, body_for(model))
        except _Unusable as exc:
            errors[label] = exc.error
            if first_error is None:
                first_error = exc.error
            if label == "luna":
                _note_main_down()
            if index + 1 < len(targets):
                _log.warning(
                    "masterbuilder: %s unusable (%s) — failing over to %s",
                    label, exc.summary, targets[index + 1][0],
                )
                continue
            # Nothing left to try. Report main's failure by preference: it names the endpoint the
            # app is meant to run on, and it is the one an operator has to act on.
            _log.error("masterbuilder: every luna endpoint failed — last was %s (%s)",
                       label, exc.summary)
            raise (errors.get("luna") or first_error or exc.error)

        if label == "luna":
            _note_main_up()
        elif main_configured:
            # Warn on every such call, not once: a failover that stops being reported is an outage
            # the app has quietly learnt to live with.
            _log.warning("masterbuilder: served by %s — main luna is not answering", label)

        text = _extract_text(raw)
        if not text:
            # An empty reply is a token-budget fault, not a broken resource: the backup would spend
            # the same ceiling and come back just as empty.
            raise LLMError("The model returned no usable text.")
        return text

    raise (first_error or LLMError("Could not reach the model."))


class _Unusable(Exception):
    """One endpoint could not answer. Carries the error to report if there is nothing left to try."""

    def __init__(self, error: LLMError, summary: str) -> None:
        super().__init__(summary)
        self.error = error
        self.summary = summary


def _request(url: str, key: str, body: bytes) -> str:
    """One endpoint's raw reply, or :class:`_Unusable` when that endpoint cannot serve it."""
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "api-key": key,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            return response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8")[:300]
        except Exception:  # noqa: BLE001 — best-effort diagnostics only.
            detail = ""
        error = LLMError(f"The model returned HTTP {exc.code}. {detail}".strip())
        if exc.code in _NO_FAILOVER_STATUSES:
            # Our request is wrong. Raising directly skips the remaining targets.
            raise error from exc
        raise _Unusable(error, f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise _Unusable(
            LLMError(f"Could not reach the model: {exc}"), type(exc).__name__
        ) from exc


def _extract_text(raw: str) -> str:
    """Pull the assistant's text out of a v1 Responses API reply, tolerantly.

    The convenient ``output_text`` is preferred; otherwise walk ``output[].content[].text``.
    """
    try:
        data = json.loads(raw)
    except ValueError:
        return ""

    if isinstance(data, dict):
        direct = data.get("output_text")
        if isinstance(direct, str) and direct.strip():
            return direct.strip()

        chunks: list[str] = []
        for item in data.get("output", []) or []:
            if not isinstance(item, dict):
                continue
            for piece in item.get("content", []) or []:
                if isinstance(piece, dict):
                    value = piece.get("text")
                    if isinstance(value, str) and value.strip():
                        chunks.append(value)
        if chunks:
            return "\n".join(chunks).strip()

    return ""
