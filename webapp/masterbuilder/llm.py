"""Turn dictated speech into a polished task instruction with a text LLM.

The Task builder's "Talk to edit" flow captures speech in the browser, then posts the raw
transcript here. The server asks **gpt-5.6-terra** (Azure OpenAI, v1 Responses API) to shape it
into a crisp task instruction and returns the text, which the page drops back into the
"Task instruction" box.

terra is chosen deliberately: it is one of the few models whose credentials are set on the App
Service, so this works in production with no extra configuration. The key never leaves the server.

Degradation follows the platform rule: with the endpoint or key unset, :func:`is_enabled` is false,
the page hides the control, and the route reports it rather than 500-ing.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

_ENDPOINT_VAR = "AZURE_OPENAI_TERRA_ENDPOINT"
_KEY_VAR = "AZURE_OPENAI_TERRA_KEY"
_DEPLOYMENT_VAR = "AZURE_OPENAI_TERRA_DEPLOYMENT"

_TIMEOUT_SECONDS = 30
# terra spends output tokens on reasoning before it emits text, so give it real room.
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


class LLMError(RuntimeError):
    """Raised when the model cannot be reached or returns nothing usable."""


def endpoint() -> str | None:
    value = os.environ.get(_ENDPOINT_VAR, "").strip()
    return value or None


def _key() -> str | None:
    value = os.environ.get(_KEY_VAR, "").strip()
    return value or None


def deployment() -> str | None:
    value = os.environ.get(_DEPLOYMENT_VAR, "").strip()
    return value or None


def is_enabled() -> bool:
    """The formatter needs an endpoint, a key and a deployment name to work at all."""
    return bool(endpoint() and _key() and deployment())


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


def format_instruction(transcript: str, existing: str = "") -> str:
    """Ask terra to shape ``transcript`` into a task instruction, using ``existing`` as context.

    Raises :class:`LLMError` on any failure so the route can return a clean 502/503.
    """
    if not (transcript or "").strip():
        raise LLMError("Nothing was dictated.")

    url = endpoint()
    key = _key()
    model = deployment()
    if not url or not key or not model:
        raise LLMError("The instruction formatter is not configured on the server.")

    body = json.dumps(
        {
            "model": model,
            "instructions": _SYSTEM_PROMPT,
            "input": _build_user_prompt(transcript, existing),
            "max_output_tokens": _MAX_OUTPUT_TOKENS,
        }
    ).encode("utf-8")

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
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8")[:300]
        except Exception:  # noqa: BLE001 — best-effort diagnostics only.
            detail = ""
        raise LLMError(f"The model returned HTTP {exc.code}. {detail}".strip()) from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise LLMError(f"Could not reach the model: {exc}") from exc

    text = _extract_text(raw)
    if not text:
        raise LLMError("The model returned no usable text.")
    return text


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
