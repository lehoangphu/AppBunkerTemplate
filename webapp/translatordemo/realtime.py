"""Speech translation through the Azure OpenAI realtime models.

The browser cannot talk to Azure directly here: ephemeral client secrets are refused by the
WebRTC hosts for this resource, and the WebSocket endpoint only accepts the real subscription
key — which must never reach a browser. So the browser POSTs one captured utterance and this
module does the realtime call server-side, which keeps the key where it belongs.

Two shapes are offered, because the two modes genuinely need different things:

``translate_to_speech``  one target language, audio and text back — used face to face.
``translate_to_texts``   many target languages, text only — fanned out to a meeting room.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import struct

SAMPLE_RATE = 24000
SAMPLE_WIDTH = 2

# 30s of 24 kHz mono PCM. Long enough for any single utterance, short enough to bound cost.
MAX_AUDIO_BYTES = SAMPLE_RATE * SAMPLE_WIDTH * 30
MIN_AUDIO_BYTES = SAMPLE_RATE * SAMPLE_WIDTH // 5  # 200 ms — below this there is no speech

CONNECT_TIMEOUT = 15
RESPONSE_TIMEOUT = 60
# Whisper transcribes independently of the response, so its event can arrive just after
# response.done. Short replies routinely win that race, which would otherwise report a clip as
# unrecognisable when it was heard perfectly.
TRANSCRIPT_GRACE = 5
SEND_CHUNK = 32000

TRANSCRIBE_MODEL = "whisper-1"

_ENDPOINT_VARS = ("AZURE_OPENAI_ENDPOINT",)
_KEY_VARS = ("AZURE_OPENAI_API_KEY",)
# The translate deployment is tried first and the general realtime deployment is the fallback,
# so this starts working the moment gpt-realtime-translate accepts a realtime session.
_DEPLOYMENT_VARS = (
    "AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT",
    "AZURE_OPENAI_REALTIME_DEPLOYMENT",
)

# Which deployment actually answered, cached so we stop paying for the failed attempt.
_chosen: str | None = None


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
    return _first(_ENDPOINT_VARS).rstrip("/")


def api_key() -> str:
    return _first(_KEY_VARS)


def deployments() -> list[str]:
    """Preferred first. Duplicates collapse so a shared value is not tried twice."""
    out: list[str] = []
    for name in _DEPLOYMENT_VARS:
        value = _env(name)
        if value and value not in out:
            out.append(value)
    return out


def is_enabled() -> bool:
    return bool(endpoint() and api_key() and deployments())


def active_deployment() -> str | None:
    """The deployment last known to work, if any call has succeeded yet."""
    return _chosen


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


def _speech_instructions(source_label: str | None, target_label: str) -> str:
    heard = f"The speaker is talking in {source_label}. " if source_label else ""
    return (
        "You are a simultaneous interpreter. "
        f"{heard}"
        f"Say what you hear in {target_label}, and nothing else. "
        "Do not answer questions, do not react, do not greet, do not explain. "
        "Translate only. Keep the speaker's tone and register. "
        f"If the speech is already in {target_label}, repeat it unchanged."
    )


def _pair_instructions(label_a: str, label_b: str) -> str:
    return (
        "You are a simultaneous interpreter between two people. "
        f"When you hear {label_a}, say the {label_b} translation. "
        f"When you hear {label_b}, say the {label_a} translation. "
        "Say only the translation. Never answer, react, greet, or explain."
    )


def _transcribe_instructions() -> str:
    return (
        "You transcribe one spoken utterance. "
        "Reply with an empty JSON object: {}. "
        "Never answer, react, greet, or explain."
    )


def _texts_instructions(targets: list[tuple[str, str]]) -> str:
    lines = "\n".join(f"{code}: the {label} translation" for code, label in targets)
    return (
        "You translate one spoken utterance into other languages. "
        "Reply with exactly one line per language, in this form and nothing else:\n"
        f"{lines}\n"
        "Keep each translation on one line. No commentary, no quotes, no code fences. "
        "Translate faithfully; never answer or react to the content."
    )


def _parse_translations(text: str, targets: list[tuple[str, str]]) -> dict[str, str]:
    """Pull one translation per target out of the model's reply.

    This model is speech-first and does not reliably emit well-formed structured text. Observed
    over repeated calls to the same prompt: it sometimes wraps its JSON in parentheses, and
    sometimes drops the opening characters entirely — roughly a quarter of replies arrived as
    ``vi":"…`` with no brace to find. So we ask for lines, accept JSON when it does arrive
    intact, and salvage a reply whose leading token went missing.
    """
    wanted = [code for code, _ in targets]
    found: dict[str, str] = {}

    for code, value in _loads_object(text).items():
        if code in wanted and isinstance(value, str) and value.strip():
            found[code] = value.strip()
    if len(found) == len(wanted):
        return found

    unclaimed: list[str] = []
    for line in text.splitlines():
        head, sep, rest = line.partition(":")
        key = re.sub(r"[^a-z]", "", head.lower())
        if sep and key in wanted and rest.strip():
            found.setdefault(key, _clean_value(rest))
        elif sep and 1 <= len(key) <= 3 and len(head) <= 8:
            continue  # a language code we did not ask for — deliberate, not mangled
        elif line.strip():
            unclaimed.append(line)

    # A dropped leading token costs a line its language code. When exactly one target and one
    # stray line are left over, they can only belong to each other.
    missing = [code for code in wanted if code not in found]
    if len(missing) == 1 and len(unclaimed) == 1:
        salvaged = _strip_fragment(unclaimed[0])
        if salvaged:
            found[missing[0]] = salvaged

    return found


def _clean_value(value: str) -> str:
    """Strip the quoting and bracketing left over when the model half-emits JSON."""
    return value.strip().strip("{}()[]\"'`, \t")


def _strip_fragment(line: str) -> str:
    """Recover a translation from a line that lost its leading characters."""
    head, sep, rest = line.strip().partition(":")
    # A short head before the first colon is a mangled language code, not part of the sentence.
    return _clean_value(rest if sep and len(head) <= 8 else line)


def _session(instructions: str, *, audio_out: bool, voice: str, transcribe: bool) -> dict:
    audio: dict = {
        "input": {
            "format": {"type": "audio/pcm", "rate": SAMPLE_RATE},
            # We send one complete utterance and ask for the response ourselves, so the
            # server's own turn detection would only race with us.
            "turn_detection": None,
        }
    }
    if transcribe:
        audio["input"]["transcription"] = {"model": TRANSCRIBE_MODEL}
    if audio_out:
        audio["output"] = {"format": {"type": "audio/pcm", "rate": SAMPLE_RATE}, "voice": voice}

    return {
        "type": "realtime",
        "instructions": instructions,
        "output_modalities": ["audio"] if audio_out else ["text"],
        "audio": audio,
    }


def _wants_transcript(session: dict) -> bool:
    return bool(((session.get("audio") or {}).get("input") or {}).get("transcription"))


async def _await_transcript(ws) -> str:
    """Keep reading briefly after response.done, waiting for the transcript to catch up.

    Bounded, because a genuinely silent clip never produces the event at all.
    """
    try:
        async with asyncio.timeout(TRANSCRIPT_GRACE):
            async for raw in ws:
                event = json.loads(raw)
                if event.get("type", "").endswith("input_audio_transcription.completed"):
                    return event.get("transcript", "") or ""
    except Exception:  # noqa: BLE001 — best effort; the response itself already succeeded
        pass
    return ""


async def _converse(pcm: bytes, session: dict) -> dict:
    """One utterance in, one response out. Returns heard/text/audio."""
    import websockets  # imported lazily so the app still starts without the dependency

    host = endpoint().split("://", 1)[-1]
    key = api_key()
    last_error: Exception | None = None

    global _chosen
    order = deployments()
    if _chosen in order:
        order = [_chosen] + [d for d in order if d != _chosen]

    for deployment in order:
        url = f"wss://{host}/openai/v1/realtime?model={deployment}"
        try:
            async with websockets.connect(
                url,
                additional_headers={"api-key": key},
                open_timeout=CONNECT_TIMEOUT,
                max_size=None,
            ) as ws:
                await ws.send(json.dumps({"type": "session.update", "session": session}))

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
                text_parts: list[str] = []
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
                            text_parts.append(event.get("delta", ""))
                        elif kind.endswith("text.done"):
                            done_text = event.get("text", "") or done_text
                        elif kind == "response.done":
                            break

                if not heard and _wants_transcript(session):
                    heard = await _await_transcript(ws)

                _chosen = deployment
                return {
                    "heard": heard.strip(),
                    "text": (done_text or "".join(text_parts)).strip(),
                    "audio": b"".join(audio_chunks),
                    "deployment": deployment,
                }
        except RealtimeError:
            raise
        except (asyncio.TimeoutError, TimeoutError) as exc:
            last_error = exc
            break
        except Exception as exc:  # noqa: BLE001 — try the next deployment, then report
            last_error = exc
            continue

    raise RealtimeError(
        f"Could not reach the realtime service: {last_error}"
        if last_error
        else "No realtime deployment is configured."
    )


def _check_audio(pcm: bytes) -> None:
    if len(pcm) < MIN_AUDIO_BYTES:
        raise RealtimeError("That clip was too short to translate.")
    if len(pcm) > MAX_AUDIO_BYTES:
        raise RealtimeError("That clip was too long — keep utterances under 30 seconds.")


def translate_to_speech(
    pcm: bytes,
    *,
    target_label: str,
    source_label: str | None = None,
    pair_label: str | None = None,
    voice: str = "alloy",
) -> dict:
    """Translate one utterance and speak it. Returns heard text, translation and WAV audio.

    ``pair_label`` switches to bidirectional mode, which is what two people sharing a device
    need: whichever of the two languages is spoken, the other one comes back.
    """
    _check_audio(pcm)
    instructions = (
        _pair_instructions(source_label or "", pair_label)
        if pair_label and source_label
        else _speech_instructions(source_label, target_label)
    )
    session = _session(instructions, audio_out=True, voice=voice, transcribe=True)
    result = asyncio.run(_converse(pcm, session))
    return {
        "heard": result["heard"],
        "text": result["text"],
        "audio": wav_bytes(result["audio"]) if result["audio"] else b"",
        "deployment": result["deployment"],
    }


def translate_to_texts(pcm: bytes, *, targets: list[tuple[str, str]]) -> dict:
    """Translate one utterance into every target language. Text only, for the meeting relay.

    With no targets — the speaker is alone, or everyone in the room shares their language —
    we still transcribe, so the utterance reaches the relay and same-language listeners read
    the original. Returning nothing here would make a lone speaker's every phrase fail.
    """
    _check_audio(pcm)
    translating = bool(targets)
    session = _session(
        _texts_instructions(targets) if translating else _transcribe_instructions(),
        audio_out=False,
        voice="alloy",
        transcribe=True,
    )
    result = asyncio.run(_converse(pcm, session))

    translations: dict[str, str] = {}
    if translating:
        translations = _parse_translations(result["text"], targets)

    return {
        "heard": result["heard"],
        "translations": translations,
        "deployment": result["deployment"],
    }


def _loads_object(text: str) -> dict:
    """Parse the model's JSON, tolerating a code fence or stray prose around it."""
    if not text:
        return {}
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.strip("`")
        _, _, candidate = candidate.partition("\n")
    start, end = candidate.find("{"), candidate.rfind("}")
    if start == -1 or end <= start:
        return {}
    try:
        loaded = json.loads(candidate[start : end + 1])
    except ValueError:
        return {}
    return loaded if isinstance(loaded, dict) else {}
