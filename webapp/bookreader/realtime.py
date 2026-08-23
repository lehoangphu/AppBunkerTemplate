"""Discussion mode: a spoken conversation *about the book*, over Azure OpenAI GPT-realtime.

Narration and discussion are deliberately different engines. Narration must reproduce the author's
words exactly, which is a job for neural TTS. Discussion is the opposite — the listener asks "why did
she do that?" and wants an answer, which is a job for a generative model. See ``tts.py`` for the
other half.

Two things make this different from the plain voice assistant in ``webapp/voiceassistant/``:

* **It is grounded in the book.** The session instructions carry the actual text the listener has
  heard, so answers quote the book rather than the model's vague memory of it — which matters most
  for a book it was never trained on.
* **It is spoiler-free.** The excerpt stops at the listener's current position, and the model is told
  that everything beyond it does not exist yet. Withholding the later text is the real protection;
  the instruction only covers what it might infer from outside knowledge of a famous book.

The browser cannot call realtime directly — the socket only accepts the real subscription key — so
the browser posts one PCM utterance here and gets audio back.

**Calls run against a pool of resources, not one endpoint.** :mod:`realtime_pool` holds a primary
and a backup Azure OpenAI resource and remembers which have recently failed, so a dead primary
costs one request its connect time rather than every request, and recovery needs no deploy.
"""

from __future__ import annotations

import asyncio
import base64
import importlib.util
import json
import os
import struct
import threading

import realtime_pool

SAMPLE_RATE = 24000
SAMPLE_WIDTH = 2

MAX_AUDIO_BYTES = SAMPLE_RATE * SAMPLE_WIDTH * 30  # 30s — long enough for any question
MIN_AUDIO_BYTES = SAMPLE_RATE * SAMPLE_WIDTH // 5  # 200 ms — below this there is no speech

CONNECT_TIMEOUT = 15
RESPONSE_TIMEOUT = 60
TRANSCRIPT_GRACE = 5
SEND_CHUNK = 32000

TRANSCRIBE_MODEL = "whisper-1"

# How much of the book to put in front of the model. Large enough to cover the current chapter and
# then some, bounded because instructions are re-sent on every call — this is the single biggest
# lever on both latency and cost per question.
CONTEXT_CHARS = 12000

# Prior discussion turns replayed for continuity ("what did you just say about him?").
HISTORY_TURNS = 12

DEFAULT_VOICE = "alloy"
_VOICES = {"alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin", "cedar"}

_ENDPOINT_VARS = ("AZURE_OPENAI_ENDPOINT",)
_KEY_VARS = ("AZURE_OPENAI_API_KEY",)
_DEPLOYMENT_VARS = (
    "AZURE_OPENAI_REALTIME_DEPLOYMENT",
    "AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT",
)

# The backup resource, tried when the primary stops answering. A separate Azure OpenAI resource in
# a separate subscription, so a key rotation or a disabled subscription on the primary does not
# take it with it. Only the conversational deployment is listed: discussion never uses the
# translation path, and a backup need not carry that model at all.
_BACKUP_ENDPOINT_VARS = ("AZURE_OPENAI_BACKUP_ENDPOINT",)
_BACKUP_KEY_VARS = ("AZURE_OPENAI_BACKUP_KEY",)
_BACKUP_DEPLOYMENT_VARS = (
    "AZURE_OPENAI_BACKUP_REALTIME_DEPLOYMENT",
    "AZURE_OPENAI_BACKUP_REALTIME_TRANSLATE_DEPLOYMENT",
)

BASE_INSTRUCTIONS = (
    "You are a thoughtful book companion, discussing a book aloud with someone who is listening to "
    "it as an audiobook. They have paused the narration to talk to you.\n"
    "Because your replies are read aloud, keep them short and conversational — two or three "
    "sentences, no lists, no markdown, no headings. Speak plainly.\n"
    "Ground every answer in the excerpt below, and quote a phrase from it when it helps. If the "
    "answer is not in the excerpt, say briefly that it has not come up yet.\n"
    "CRITICAL: the excerpt ends exactly where the listener has reached. Never reveal, hint at or "
    "foreshadow anything that happens later in the book, even if you know the book. If asked what "
    "happens next, say warmly that you will not spoil it and invite them to keep listening."
)

# Whether the websockets library is importable, resolved once.
_websockets_ok: bool | None = None

_pool_lock = threading.Lock()
_pool: realtime_pool.Pool | None = None


def pool() -> realtime_pool.Pool:
    """The process-wide realtime pool, built once so failure memory survives between requests."""
    global _pool
    if _pool is not None:
        return _pool
    with _pool_lock:
        if _pool is None:
            _pool = realtime_pool.Pool(
                "bookreader",
                realtime_pool.from_env(
                    endpoint_vars=_ENDPOINT_VARS,
                    key_vars=_KEY_VARS,
                    deployment_vars=_DEPLOYMENT_VARS,
                    backup_endpoint_vars=_BACKUP_ENDPOINT_VARS,
                    backup_key_vars=_BACKUP_KEY_VARS,
                    backup_deployment_vars=_BACKUP_DEPLOYMENT_VARS,
                ),
            )
        return _pool


class DiscussError(RuntimeError):
    """Raised when the realtime service cannot be reached or refuses the request."""


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _first(names: tuple[str, ...]) -> str:
    for name in names:
        value = _env(name)
        if value:
            return value
    return ""


def endpoint() -> str:
    """The endpoint of the resource tried first. Prefer :func:`pool` when opening a socket."""
    resource = pool().preferred_resource()
    return resource.endpoint if resource else ""


def api_key() -> str:
    """The key of the resource tried first. A key belongs to one resource — see :func:`pool`."""
    resource = pool().preferred_resource()
    return resource.key if resource else ""


def deployments() -> list[str]:
    """Every deployment that could serve a request, across every configured resource."""
    return pool().deployment_names()


def resource_status() -> list[dict]:
    """Per-resource health and capability, for the app's config endpoint."""
    return realtime_pool.status(pool())


def is_enabled() -> bool:
    """Credentials *and* the websockets library. Discussion cannot work without either.

    Checking the dependency here, rather than letting the import fail mid-question, is what turns
    "not installed" into an honest ``discussion: false`` on the page instead of a 500 the moment
    someone speaks.
    """
    return bool(pool().available() and _has_websockets())


def _has_websockets() -> bool:
    global _websockets_ok
    if _websockets_ok is None:
        _websockets_ok = importlib.util.find_spec("websockets") is not None
    return _websockets_ok


def clean_voice(value) -> str:
    if isinstance(value, str) and value.strip() in _VOICES:
        return value.strip()
    return DEFAULT_VOICE


def wav_bytes(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    """Wrap raw PCM16 mono in a WAV header so the browser can just play it."""
    return (
        b"RIFF"
        + struct.pack("<I", 36 + len(pcm))
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * SAMPLE_WIDTH, SAMPLE_WIDTH, 16)
        + b"data"
        + struct.pack("<I", len(pcm))
        + pcm
    )


def build_instructions(
    *, title: str, author: str, excerpt: str, position: str = ""
) -> str:
    """Assemble the system prompt: the rules, then the book, then where the listener is."""
    header = f'The book is "{title or "Untitled"}"'
    if author:
        header += f" by {author}"
    header += "."

    where = f"\nThe listener is {position} of the way through." if position else ""
    body = excerpt.strip() or "(The listener has not started the book yet.)"

    return (
        f"{BASE_INSTRUCTIONS}\n\n{header}{where}\n\n"
        f"--- BOOK SO FAR (ends at the listener's current position) ---\n{body}\n--- END ---"
    )


def _session(voice: str, instructions: str) -> dict:
    """The realtime session for one spoken question.

    Turn detection is off: we send one complete utterance and ask for the reply ourselves, so the
    server's own endpointing would only race with us.
    """
    return {
        "type": "realtime",
        "instructions": instructions,
        "output_modalities": ["audio"],
        "audio": {
            "input": {
                "format": {"type": "audio/pcm", "rate": SAMPLE_RATE},
                "turn_detection": None,
                "transcription": {"model": TRANSCRIBE_MODEL},
            },
            "output": {"format": {"type": "audio/pcm", "rate": SAMPLE_RATE}, "voice": voice},
        },
    }


def _history_item(role: str, text: str) -> dict:
    """One prior turn as a conversation item. The API distinguishes heard from said."""
    content_type = "output_text" if role == "assistant" else "input_text"
    return {
        "type": "conversation.item.create",
        "item": {
            "type": "message",
            "role": "assistant" if role == "assistant" else "user",
            "content": [{"type": content_type, "text": text}],
        },
    }


async def _await_transcript(ws) -> str:
    """Keep reading briefly after response.done, waiting for the user's transcript to catch up.

    Whisper runs independently of the reply, so its event can land after ``response.done`` — most
    often on a fast answer. Bounded, because a silent clip never produces the event at all.
    """
    try:
        async with asyncio.timeout(TRANSCRIPT_GRACE):
            async for raw in ws:
                event = json.loads(raw)
                if event.get("type", "").endswith("input_audio_transcription.completed"):
                    return event.get("transcript", "") or ""
    except Exception:  # noqa: BLE001 — best effort; the reply itself already succeeded
        pass
    return ""


async def _run(
    pcm: bytes, history: list[tuple[str, str]], voice: str, instructions: str
) -> dict:
    try:
        import websockets  # imported lazily so the app still starts without the dependency
    except ImportError as exc:
        # Belt and braces: is_enabled() already gates on this, but a direct caller must still get a
        # handled error rather than an unhandled 500.
        raise DiscussError("The realtime client library is not installed on the server.") from exc

    session = _session(voice, instructions)
    seed = [_history_item(role, text) for role, text in history[-HISTORY_TURNS:] if text]
    last_error: Exception | None = None

    for attempt in pool().attempts():
        url = attempt.url
        try:
            async with websockets.connect(
                url,
                additional_headers=attempt.headers,
                open_timeout=CONNECT_TIMEOUT,
                max_size=None,
            ) as ws:
                await ws.send(json.dumps({"type": "session.update", "session": session}))

                for item in seed:
                    await ws.send(json.dumps(item))

                for offset in range(0, len(pcm), SEND_CHUNK):
                    await ws.send(
                        json.dumps(
                            {
                                "type": "input_audio_buffer.append",
                                "audio": base64.b64encode(
                                    pcm[offset : offset + SEND_CHUNK]
                                ).decode(),
                            }
                        )
                    )
                await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
                await ws.send(json.dumps({"type": "response.create"}))

                heard = ""
                reply_parts: list[str] = []
                done_text = ""
                audio_chunks: list[bytes] = []

                # Event names are matched by suffix, not equality: the prefixes change between API
                # versions, and tolerant matching is what keeps this working across them.
                async with asyncio.timeout(RESPONSE_TIMEOUT):
                    async for raw in ws:
                        event = json.loads(raw)
                        kind = event.get("type", "")

                        if kind == "error":
                            detail = (event.get("error") or {}).get("message", "")
                            raise DiscussError(detail or "Realtime request failed.")
                        if kind.endswith("input_audio_transcription.completed"):
                            heard = event.get("transcript", "") or heard
                        elif kind.endswith("audio.delta"):
                            audio_chunks.append(base64.b64decode(event.get("delta", "")))
                        elif kind.endswith("audio_transcript.done"):
                            done_text = event.get("transcript", "") or done_text
                        elif kind.endswith("text.delta"):
                            reply_parts.append(event.get("delta", ""))
                        elif kind.endswith("text.done"):
                            done_text = event.get("text", "") or done_text
                        elif kind == "response.done":
                            break

                if not heard:
                    heard = await _await_transcript(ws)

                pool().note_ok(attempt)
                return {
                    "heard": heard.strip(),
                    "reply": (done_text or "".join(reply_parts)).strip(),
                    "audio": b"".join(audio_chunks),
                    "deployment": attempt.deployment,
                    "resource": attempt.resource.name,
                }
        except DiscussError:
            # The service answered and refused the request itself — another resource would refuse
            # it the same way, so this is reported rather than retried.
            raise
        except (asyncio.TimeoutError, TimeoutError) as exc:
            pool().note_failed(attempt, exc)
            last_error = exc
            break
        except Exception as exc:  # noqa: BLE001 — try the next pairing, then report
            pool().note_failed(attempt, exc)
            last_error = exc
            continue

    raise DiscussError(
        f"Could not reach the realtime service: {last_error}"
        if last_error
        else "No realtime deployment is configured."
    )


def discuss(
    pcm: bytes,
    *,
    title: str,
    author: str = "",
    excerpt: str = "",
    position: str = "",
    history: list[tuple[str, str]] | None = None,
    voice: str = DEFAULT_VOICE,
) -> dict:
    """Answer one spoken question about the book.

    ``excerpt`` must contain only text the listener has already heard — it is the whole of the
    spoiler protection. Returns the heard transcript, the reply text, and the reply as WAV audio.
    """
    if len(pcm) < MIN_AUDIO_BYTES:
        raise DiscussError("That clip was too short to hear.")
    if len(pcm) > MAX_AUDIO_BYTES:
        raise DiscussError("That clip was too long — keep it under 30 seconds.")

    instructions = build_instructions(
        title=title, author=author, excerpt=excerpt, position=position
    )
    result = asyncio.run(_run(pcm, history or [], clean_voice(voice), instructions))
    return {
        "heard": result["heard"],
        "reply": result["reply"],
        "audio": wav_bytes(result["audio"]) if result["audio"] else b"",
        "deployment": result["deployment"],
        "resource": result.get("resource", ""),
    }
