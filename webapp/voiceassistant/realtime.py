"""Voice conversation through the Azure OpenAI realtime model.

The browser cannot talk to Azure directly: the realtime socket only accepts the real subscription
key, and that key must never reach a browser. So the browser captures one spoken utterance as raw
PCM and this module runs the realtime call server-side, keeping the key where it belongs.

Unlike a translator, an assistant needs *memory*. Each call opens a fresh socket, so the prior
turns are replayed into the session as conversation items before the new utterance is sent. The
caller (``store``) owns where that history lives; this module only knows how to seed it.

The single public entry point is :func:`converse`. It is written so that giving the assistant
*actions* later is an additive change: pass a ``tools`` list into :func:`_session`, and handle the
``function_call`` events the model emits inside :func:`_run` — the surrounding flow does not move.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import struct
import threading

import realtime_pool

SAMPLE_RATE = 24000
SAMPLE_WIDTH = 2

# 30s of 24 kHz mono PCM. Long enough for any single utterance, short enough to bound cost.
MAX_AUDIO_BYTES = SAMPLE_RATE * SAMPLE_WIDTH * 30
MIN_AUDIO_BYTES = SAMPLE_RATE * SAMPLE_WIDTH // 5  # 200 ms — below this there is no speech

CONNECT_TIMEOUT = 15
RESPONSE_TIMEOUT = 60
# Whisper transcribes the user's audio independently of the reply, so its event can arrive just
# after response.done. A short grace window catches it before we give up on the transcript.
TRANSCRIPT_GRACE = 5
SEND_CHUNK = 32000

TRANSCRIBE_MODEL = "whisper-1"

# How many prior turns to replay into the session. Enough for real continuity, capped so latency
# and token cost do not grow without bound as a chat gets long.
HISTORY_TURNS = 20

DEFAULT_VOICE = "alloy"
_VOICES = {"alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin", "cedar"}

_ENDPOINT_VARS = ("AZURE_OPENAI_ENDPOINT",)
_KEY_VARS = ("AZURE_OPENAI_API_KEY",)
# The general realtime deployment is the conversational one; the translate deployment is a narrow
# fallback so the assistant still answers if only that is available.
_DEPLOYMENT_VARS = (
    "AZURE_OPENAI_REALTIME_DEPLOYMENT",
    "AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT",
)

# The backup resource, tried when the primary stops answering. A separate Azure OpenAI resource in
# a separate subscription, so a key rotation or a disabled subscription on the primary does not
# take it with it.
_BACKUP_ENDPOINT_VARS = ("AZURE_OPENAI_BACKUP_ENDPOINT",)
_BACKUP_KEY_VARS = ("AZURE_OPENAI_BACKUP_KEY",)
_BACKUP_DEPLOYMENT_VARS = (
    "AZURE_OPENAI_BACKUP_REALTIME_DEPLOYMENT",
    "AZURE_OPENAI_BACKUP_REALTIME_TRANSLATE_DEPLOYMENT",
)

INSTRUCTIONS = (
    "You are a warm, helpful voice assistant having a spoken conversation. "
    "Because your replies are read aloud, keep them short and natural — a sentence or two, no "
    "lists, no markdown, no code unless asked. Speak plainly and get to the point. "
    "Use the conversation so far for context and remember what the user has told you. "
    "If you do not know something, say so briefly rather than guessing."
)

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
                "voiceassistant",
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


class RealtimeError(RuntimeError):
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
    return pool().available()


def clean_voice(value) -> str:
    """Only allow a known voice through to the model; fall back to the default otherwise."""
    if isinstance(value, str) and value.strip() in _VOICES:
        return value.strip()
    return DEFAULT_VOICE


def wav_bytes(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    """Wrap raw PCM16 mono in a WAV header so the browser can just decodeAudioData it."""
    return (
        b"RIFF"
        + struct.pack("<I", 36 + len(pcm))
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * SAMPLE_WIDTH, SAMPLE_WIDTH, 16)
        + b"data"
        + struct.pack("<I", len(pcm))
        + pcm
    )


def _session(voice: str) -> dict:
    """The realtime session for a spoken assistant turn.

    Turn detection is off: we send one complete utterance and ask for the reply ourselves, so the
    server's own endpointing would only race with us. Add a ``tools`` key here to give the
    assistant actions.
    """
    return {
        "type": "realtime",
        "instructions": INSTRUCTIONS,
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
    """One prior turn as a conversation item to seed into the session.

    The user's items carry ``input_text``; the assistant's carry ``output_text`` — the realtime API
    distinguishes what was heard from what was said.
    """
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
    """Keep reading briefly after response.done, waiting for the user's transcript to catch up."""
    try:
        async with asyncio.timeout(TRANSCRIPT_GRACE):
            async for raw in ws:
                event = json.loads(raw)
                if event.get("type", "").endswith("input_audio_transcription.completed"):
                    return event.get("transcript", "") or ""
    except Exception:  # noqa: BLE001 — best effort; the reply itself already succeeded
        pass
    return ""


async def _run(pcm: bytes, history: list[tuple[str, str]], voice: str) -> dict:
    """One utterance in, one spoken reply out. Returns heard/reply/audio."""
    import websockets  # imported lazily so the app still starts without the dependency

    session = _session(voice)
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

                async with asyncio.timeout(RESPONSE_TIMEOUT):
                    async for raw in ws:
                        event = json.loads(raw)
                        kind = event.get("type", "")

                        if kind == "error":
                            detail = (event.get("error") or {}).get("message", "")
                            raise RealtimeError(detail or "Realtime request failed.")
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
        except RealtimeError:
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

    raise RealtimeError(
        f"Could not reach the realtime service: {last_error}"
        if last_error
        else "No realtime deployment is configured."
    )


def converse(
    pcm: bytes,
    *,
    history: list[tuple[str, str]] | None = None,
    voice: str = DEFAULT_VOICE,
) -> dict:
    """Answer one spoken utterance, in context of ``history``.

    ``history`` is a list of ``(role, text)`` prior turns, oldest first. Returns the user's heard
    transcript, the assistant's reply text, and the reply as WAV audio.
    """
    if len(pcm) < MIN_AUDIO_BYTES:
        raise RealtimeError("That clip was too short to hear.")
    if len(pcm) > MAX_AUDIO_BYTES:
        raise RealtimeError("That clip was too long — keep it under 30 seconds.")

    result = asyncio.run(_run(pcm, history or [], clean_voice(voice)))
    return {
        "heard": result["heard"],
        "reply": result["reply"],
        "audio": wav_bytes(result["audio"]) if result["audio"] else b"",
        "deployment": result["deployment"],
        "resource": result.get("resource", ""),
    }
