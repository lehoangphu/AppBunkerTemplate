"""Speech translation through the Azure OpenAI realtime models.

The browser cannot talk to Azure directly here: ephemeral client secrets are refused by the
WebRTC hosts for this resource, and the WebSocket endpoint only accepts the real subscription
key — which must never reach a browser. So the browser POSTs one captured utterance and this
module does the realtime call server-side, which keeps the key where it belongs.

Two shapes are offered, because the two modes genuinely need different things:

``translate_to_speech``  one target language, audio and text back — used face to face.
``translate_to_texts``   many target languages, text only — fanned out to a meeting room.

Both prefer the purpose-built **``gpt-realtime-translate``** model, which is reached over its own
WebSocket path and speaks a protocol of its own (see ``_translate_once``). The general
conversational realtime model remains as a fallback, so the app keeps working unchanged if the
translation deployment goes away.

**Every call runs against a pool of resources, not one endpoint.** :mod:`realtime_pool` holds a
primary and a backup Azure OpenAI resource and remembers which have recently failed, so a dead
primary costs one request its connect time rather than every request. The unit it hands out is a
*(resource, deployment)* pair, because a backup resource is not obliged to carry both realtime
models — today's carries only the conversational one. The translation path therefore asks the pool
for translation-capable pairings and gets a shorter list, rather than trying a resource that would
refuse it.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import struct
import threading

import realtime_pool

logger = logging.getLogger(__name__)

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

# gpt-realtime-translate answers on a path of its own. The ordinary realtime path rejects it
# outright with "The realtime operation does not work with the specified model", which is what
# made it look undeployable for so long.
TRANSLATE_PATH = "/openai/v1/realtime/translations"

# 100 ms of 24 kHz mono PCM16 — the unit the translation session is fed in.
FRAME_BYTES = SAMPLE_RATE * SAMPLE_WIDTH // 10
FRAME_SECONDS = 0.1

# The translation session is a continuous stream: there is no response.done to wait for, and no
# way to ask for the turn to end. It works off the *audio timeline*, so it only flushes its last
# segment once it has heard silence past the end of the utterance. Measured against a 7.8s clip:
# 2.5s of trailing silence completed the sentence 1 time in 3, 4s completed it 3 times in 3 —
# and waiting longer on our side made no difference whatever (8s of idle was still truncated).
# Short clips need far less, so the tail is scaled and clamped rather than fixed.
TAIL_MAX_SECONDS = 4.0
TAIL_MIN_SECONDS = 1.5
TAIL_RATIO = 0.5

# Once the model has consumed everything we sent, a brief silence means it has finished.
TRANSLATE_IDLE = 1.0
# A clip with no speech in it produces no output events at all, so the idle test never arms.
TRANSLATE_SILENT_IDLE = TRANSLATE_IDLE + 2.5

_ENDPOINT_VARS = ("AZURE_OPENAI_ENDPOINT",)
_KEY_VARS = ("AZURE_OPENAI_API_KEY",)
# The general conversational deployment, used when the translation model is unavailable.
_DEPLOYMENT_VARS = ("AZURE_OPENAI_REALTIME_DEPLOYMENT",)
_TRANSLATE_DEPLOYMENT_VARS = ("AZURE_OPENAI_REALTIME_TRANSLATE_DEPLOYMENT",)

# The backup resource, tried when the primary stops answering. It is a *separate* Azure OpenAI
# resource in a separate subscription, so a key rotation, a quota exhaustion or a disabled
# subscription on the primary does not take it with it.
_BACKUP_ENDPOINT_VARS = ("AZURE_OPENAI_BACKUP_ENDPOINT",)
_BACKUP_KEY_VARS = ("AZURE_OPENAI_BACKUP_KEY",)
_BACKUP_DEPLOYMENT_VARS = ("AZURE_OPENAI_BACKUP_REALTIME_DEPLOYMENT",)
# Deliberately its own variable rather than a reuse of the primary's: a backup resource need not
# carry the translation model, and today's does not. Left unset, the translation path simply is not
# offered there — see realtime_pool for why that is better than trying and being refused.
_BACKUP_TRANSLATE_DEPLOYMENT_VARS = ("AZURE_OPENAI_BACKUP_REALTIME_TRANSLATE_DEPLOYMENT",)

_pool_lock = threading.Lock()
_pool: realtime_pool.Pool | None = None


def pool() -> realtime_pool.Pool:
    """The process-wide realtime pool, built once.

    Cached deliberately: the pool remembers which resources have recently failed, and one rebuilt
    per request would forget that and re-probe a dead resource on every call.
    """
    global _pool
    if _pool is not None:
        return _pool
    with _pool_lock:
        if _pool is None:
            _pool = realtime_pool.Pool(
                __name__.split(".")[0],
                realtime_pool.from_env(
                    endpoint_vars=_ENDPOINT_VARS,
                    key_vars=_KEY_VARS,
                    deployment_vars=_DEPLOYMENT_VARS,
                    translate_vars=_TRANSLATE_DEPLOYMENT_VARS,
                    backup_endpoint_vars=_BACKUP_ENDPOINT_VARS,
                    backup_key_vars=_BACKUP_KEY_VARS,
                    backup_deployment_vars=_BACKUP_DEPLOYMENT_VARS,
                    backup_translate_vars=_BACKUP_TRANSLATE_DEPLOYMENT_VARS,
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
    """The primary endpoint. Kept for display and for callers that only want a name.

    Prefer :func:`pool` for anything that actually opens a socket — the endpoint a request lands on
    depends on which resource is answering, and is carried by the attempt.
    """
    resource = pool().preferred_resource()
    return resource.endpoint if resource else ""


def api_key() -> str:
    """The primary key. Same caveat as :func:`endpoint` — a key belongs to one resource."""
    resource = pool().preferred_resource()
    return resource.key if resource else ""


def deployments() -> list[str]:
    """Every conversational deployment that could serve a request, preferred first."""
    return pool().deployment_names()


def translate_deployment() -> str:
    """The translation deployment on whichever resource can currently serve that path."""
    names = pool().deployment_names(translate=True)
    return names[0] if names else ""


def translates() -> bool:
    """Whether the dedicated translation model can be used for this request."""
    return pool().available(translate=True)


def is_enabled() -> bool:
    return pool().enabled()


def resource_status() -> list[dict]:
    """Per-resource health and capability, for the app's config endpoint."""
    return realtime_pool.status(pool())


def active_deployment() -> str | None:
    """The deployment last known to work, if any call has succeeded yet."""
    return pool().active(translate=True) or pool().active() or None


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
    """One utterance in, one response out. Returns heard/text/audio.

    Walks every (resource, deployment) pairing the pool offers, so a dead primary resource falls
    through to the backup exactly as a dead deployment falls through to the next one — the two
    failure modes are indistinguishable from here and deserve the same treatment.
    """
    import websockets  # imported lazily so the app still starts without the dependency

    last_error: Exception | None = None

    for attempt in pool().attempts():
        try:
            async with websockets.connect(
                attempt.url,
                additional_headers=attempt.headers,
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

                pool().note_ok(attempt)
                return {
                    "heard": heard.strip(),
                    "text": (done_text or "".join(text_parts)).strip(),
                    "audio": b"".join(audio_chunks),
                    "deployment": attempt.deployment,
                    "resource": attempt.resource.name,
                }
        except RealtimeError:
            # The service answered and refused the request itself — a different resource would
            # refuse it the same way, so this is reported rather than retried.
            raise
        except (asyncio.TimeoutError, TimeoutError) as exc:
            # A timeout mid-response is not evidence the resource is down, but it is evidence this
            # request is not going to finish. Give up rather than replay the audio elsewhere.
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


def _check_audio(pcm: bytes) -> None:
    if len(pcm) < MIN_AUDIO_BYTES:
        raise RealtimeError("That clip was too short to translate.")
    if len(pcm) > MAX_AUDIO_BYTES:
        raise RealtimeError("That clip was too long — keep utterances under 30 seconds.")


# ---------------------------------------------------------------- gpt-realtime-translate


def _tail_seconds(pcm: bytes) -> float:
    """How much silence to append so the model flushes its final segment."""
    spoken = len(pcm) / (SAMPLE_RATE * SAMPLE_WIDTH)
    return min(TAIL_MAX_SECONDS, max(TAIL_MIN_SECONDS, spoken * TAIL_RATIO))


def _advance(state: dict, key: str, event: dict) -> None:
    """Record how far along the input timeline one output stream has reached.

    Keyed off the payload rather than the event name: only output events carry
    ``elapsed_ms``, so this survives the prefix changes that the realtime API is prone to.
    """
    position = event.get("elapsed_ms")
    if position is not None:
        state[key] = max(state[key], position)


async def _translate_once(pcm: bytes, target_code: str) -> dict:
    """Stream one utterance through a translation session and read the result back.

    The protocol is not the conversational one: the session takes only a target language,
    detects the source itself, and streams ``session.output_transcript`` and
    ``session.output_audio`` as it goes. There are no ``.done`` events and no way to end a turn,
    so the end is inferred — see ``TAIL_MAX_SECONDS``.

    When the speaker is already talking in ``target_code`` the model returns the transcript and
    **no translation at all**. That is what makes two-way in-person mode possible without ever
    having to guess which language was spoken.
    """
    import websockets  # imported lazily so the app still starts without the dependency

    # Only resources that actually carry the translation deployment appear here, so this never
    # spends a connect timeout discovering that a backup does not have the model.
    attempts = pool().attempts(translate=True)
    if not attempts:
        raise RealtimeError("No translation deployment is configured.")
    attempt = attempts[0]
    url = attempt.url

    heard: list[str] = []
    text: list[str] = []
    audio: list[bytes] = []
    refusal: list[str] = []

    tail_frames = int(_tail_seconds(pcm) / FRAME_SECONDS)
    sent_ms = (len(pcm) / FRAME_BYTES + tail_frames) * FRAME_SECONDS * 1000
    loop = asyncio.get_running_loop()
    # Text and audio are independent streams with their own positions on the input timeline.
    # Tracking one number for both lets a finished transcript end the turn while the audio is
    # still in flight, which silently returns a translation with nothing to play.
    state = {"last": loop.time(), "text_ms": 0, "audio_ms": 0}

    async with websockets.connect(
        url,
        additional_headers=attempt.headers,
        open_timeout=CONNECT_TIMEOUT,
        max_size=None,
    ) as ws:
        # A connect failure is recorded by the caller (_translate_all), which is the only place
        # that knows the whole fan-out failed rather than one language of it.
        await ws.send(
            json.dumps(
                {
                    "type": "session.update",
                    "session": {
                        "audio": {
                            "input": {"transcription": {"model": TRANSCRIBE_MODEL}},
                            "output": {"language": target_code},
                        }
                    },
                }
            )
        )

        async def read() -> None:
            async for raw in ws:
                event = json.loads(raw)
                kind = event.get("type", "")
                state["last"] = loop.time()

                if kind.endswith("error"):
                    refusal.append((event.get("error") or {}).get("message", ""))
                elif kind.endswith("output_transcript.delta"):
                    text.append(event.get("delta") or "")
                    _advance(state, "text_ms", event)
                elif kind.endswith("input_transcript.delta"):
                    heard.append(event.get("delta") or "")
                elif kind.endswith("output_audio.delta"):
                    audio.append(base64.b64decode(event.get("delta") or ""))
                    _advance(state, "audio_ms", event)

        reader = asyncio.create_task(read())
        try:
            async def append(chunk: bytes) -> None:
                await ws.send(
                    json.dumps(
                        {
                            "type": "session.input_audio_buffer.append",
                            "audio": base64.b64encode(chunk).decode(),
                        }
                    )
                )

            for offset in range(0, len(pcm), FRAME_BYTES):
                await append(pcm[offset : offset + FRAME_BYTES])
            for _ in range(tail_frames):
                await append(b"\x00" * FRAME_BYTES)

            deadline = loop.time() + RESPONSE_TIMEOUT
            while loop.time() < deadline:
                await asyncio.sleep(0.05)
                if refusal:
                    break
                quiet = loop.time() - state["last"]
                # Only trust a gap once *every* stream that has started has worked through
                # what we sent — the slowest one decides, or the faster one ends the turn
                # early and truncates the other.
                started = [state[k] for k in ("text_ms", "audio_ms") if state[k]]
                if started and min(started) >= sent_ms * 0.9 and quiet > TRANSLATE_IDLE:
                    break
                if quiet > TRANSLATE_SILENT_IDLE:
                    break
        finally:
            reader.cancel()
            try:
                await reader
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass

    if refusal and not text:
        raise RealtimeError(refusal[0] or "The translation service refused that request.")

    pool().note_ok(attempt)
    return {
        "heard": "".join(heard).strip(),
        "text": "".join(text).strip(),
        "audio": b"".join(audio),
        "deployment": attempt.deployment,
        "resource": attempt.resource.name,
    }


async def _translate_all(pcm: bytes, codes: list[str]) -> dict[str, dict]:
    """One session per target language, all at once.

    Fanning out concurrently is what keeps a four-language meeting as quick as a two-language
    one — measured at 3.8s wall clock for four targets against 3.3s for one.
    """
    settled = await asyncio.gather(
        *(_translate_once(pcm, code) for code in codes), return_exceptions=True
    )
    out: dict[str, dict] = {}
    for code, result in zip(codes, settled):
        if isinstance(result, dict):
            out[code] = result
    if not out:
        first = next((r for r in settled if isinstance(r, BaseException)), None)
        # Every language failed, so this is the resource and not the request. Record it, or the
        # translation path would re-probe a dead resource on every utterance.
        attempts = pool().attempts(translate=True)
        if attempts and first is not None:
            pool().note_failed(attempts[0], first)
        raise RealtimeError(f"Could not reach the translation model: {first}")
    return out


def _best_heard(results: dict[str, dict]) -> str:
    """The source transcript, taken from whichever session heard the most of it."""
    return max((r["heard"] for r in results.values()), key=len, default="")


def translate_to_speech(
    pcm: bytes,
    *,
    target_label: str,
    source_label: str | None = None,
    pair_label: str | None = None,
    voice: str = "alloy",
    target_code: str = "",
    source_code: str = "",
) -> dict:
    """Translate one utterance and speak it. Returns heard text, translation and WAV audio.

    ``pair_label`` switches to bidirectional mode, which is what two people sharing a device
    need: whichever of the two languages is spoken, the other one comes back.
    """
    _check_audio(pcm)

    if translates() and target_code:
        try:
            return _speech_by_translation(pcm, target_code, source_code, bool(pair_label))
        except Exception as exc:  # noqa: BLE001 — fall back to the conversational model
            if not deployments():
                raise
            # The fallback answers, so the caller sees no error — but it translates less well
            # and, face to face, sometimes replies in the wrong language. Log it, or a
            # transient blip degrades quality with nothing to show for it.
            logger.warning("translation model failed, falling back: %s", exc)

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
        "resource": result.get("resource", ""),
    }


def _speech_by_translation(
    pcm: bytes, target_code: str, source_code: str, bidirectional: bool
) -> dict:
    """Face to face, through the translation model.

    Two people share the device, so either language may be spoken and we cannot know which in
    advance. Both directions are therefore run at once and the winner is simply the one that
    produced a translation: a session whose target *is* the language being spoken returns the
    transcript and nothing else, which makes the choice unambiguous rather than a guess.
    """
    codes = [target_code]
    if bidirectional and source_code and source_code != target_code:
        codes.append(source_code)

    results = asyncio.run(_translate_all(pcm, codes))
    winner = next((results[c] for c in codes if results.get(c, {}).get("text")), None)

    return {
        "heard": _best_heard(results),
        "text": winner["text"] if winner else "",
        "audio": wav_bytes(winner["audio"]) if winner and winner["audio"] else b"",
        "deployment": pool().active(translate=True) or translate_deployment(),
    }


def translate_to_texts(
    pcm: bytes, *, targets: list[tuple[str, str]], source_code: str = ""
) -> dict:
    """Translate one utterance into every target language. Text only, for the meeting relay.

    With no targets — the speaker is alone, or everyone in the room shares their language —
    we still transcribe, so the utterance reaches the relay and same-language listeners read
    the original. Returning nothing here would make a lone speaker's every phrase fail.
    """
    _check_audio(pcm)
    translating = bool(targets)

    if translates():
        try:
            return _texts_by_translation(pcm, targets, source_code)
        except Exception as exc:  # noqa: BLE001 — fall back to the conversational model
            if not deployments():
                raise
            logger.warning("translation model failed, falling back: %s", exc)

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
        "resource": result.get("resource", ""),
    }


def _texts_by_translation(
    pcm: bytes, targets: list[tuple[str, str]], source_code: str
) -> dict:
    """Meeting fan-out, through the translation model.

    One session per language replaces asking a conversational model for several translations in
    one reply — which was the single least reliable thing in this app, because that model does
    not emit dependable structured text. Each session returns one language and nothing to parse.

    With no targets, a session pointed at the speaker's own language transcribes without
    translating, which is exactly what a lone speaker needs.
    """
    codes = [code for code, _ in targets] or [source_code or "en"]
    results = asyncio.run(_translate_all(pcm, codes))

    wanted = {code for code, _ in targets}
    return {
        "heard": _best_heard(results),
        "translations": {
            code: result["text"]
            for code, result in results.items()
            if code in wanted and result["text"]
        },
        "deployment": pool().active(translate=True) or translate_deployment(),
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
