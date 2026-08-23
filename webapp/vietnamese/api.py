"""JSON endpoints for the Translator.

Two engines sit behind these routes.

*Azure Speech* keeps the server almost idle: it reports config, mints short-lived tokens, and
relays short-lived text. Recognition and synthesis both happen in the browser.

*GPT realtime* cannot work that way — Azure only accepts the real subscription key on its
realtime socket, and that key must never reach a browser. So the browser posts one captured
utterance as raw PCM and the server makes the model call on its behalf.

Every relay route is scoped to a room, so independent meetings never see each other.
"""

from __future__ import annotations

import base64
import json

from flask import jsonify, request
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import RequestEntityTooLarge

import db

from . import languages, realtime, speech, store

# get_engine() raises RuntimeError when no connection string is set, which is a perfectly
# ordinary state for this app — the relay is optional and everything else must keep working.
RELAY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)


def _body() -> dict:
    """Read a JSON body, tolerating the content types ``navigator.sendBeacon`` may use."""
    payload = request.get_json(silent=True)
    if isinstance(payload, dict):
        return payload
    raw = request.get_data(cache=False, as_text=True) or ""
    try:
        payload = json.loads(raw)
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _room_from(payload: dict) -> str:
    """A room may arrive in the body or the query string, depending on the verb."""
    return store.clean_room(payload.get("room") or request.args.get("room", ""))


def _unavailable(exc: Exception):
    message = (
        "The meeting relay needs a database, and none is configured."
        if not db.is_configured()
        else "Database unavailable."
    )
    return jsonify(error=message, detail=type(exc).__name__), 503


def register_api(bp) -> None:
    @bp.app_errorhandler(RequestEntityTooLarge)
    def too_large(exc):
        """Keep 413 as JSON — the PCM endpoints are the only routes that can trigger it, and
        their callers parse JSON. Flask's default HTML page would surface as a parse error."""
        return jsonify(error="That clip was too large to send."), 413

    @bp.route("/speech/config")
    def speech_config():
        """Non-secret bootstrap. The client hides its whole panel when ``enabled`` is false."""
        enabled = speech.is_enabled()
        return jsonify(
            enabled=enabled,
            region=speech.region() if enabled else None,
            # Which Speech resources exist and whether each is answering. A failover is invisible to
            # the page (the token reply carries its own region), so without this a dead primary
            # leaves no trace at all.
            speechResources=speech.resources_status(),
            languages=languages.as_client_payload(),
            realtime=realtime.is_enabled(),
            simultaneous=realtime.translates(),
            # Which realtime resources exist, whether each is answering, and what each one
            # carries. The last part matters: the backup has no translation deployment, so
            # `simultaneous` can be true while only one resource can actually serve it — which
            # this makes visible instead of leaving it to be inferred from a quiet fallback.
            realtimeResources=realtime.resource_status(),
            relay=db.is_configured(),
            defaultRoom=store.DEFAULT_ROOM,
        )

    @bp.route("/speech/token", methods=["POST"])
    def speech_token():
        if not speech.is_enabled():
            return jsonify(error="Speech is not configured on the server."), 503
        try:
            token, region = speech.mint_token()
        except speech.SpeechError as exc:
            return jsonify(error=str(exc)), 502
        return jsonify(token=token, region=region)

    # ------------------------------------------------------------------ GPT realtime

    @bp.route("/gpt/config")
    def gpt_config():
        """``speaks`` is false when the meeting fan-out would have no voice to read text with.

        ``simultaneous`` is separate again: only ``gpt-realtime-translate`` streams a translation
        while someone is still talking, so without it face-to-face mode falls back to answering a
        whole utterance at a time rather than losing the feature.
        """
        return jsonify(
            enabled=realtime.is_enabled(),
            speaks=speech.is_enabled(),
            simultaneous=realtime.translates(),
            languages=languages.as_client_payload(),
            relay=db.is_configured(),
            defaultRoom=store.DEFAULT_ROOM,
        )

    @bp.route("/gpt/translate", methods=["POST"])
    def gpt_translate():
        """Face to face: one utterance in, the other language spoken back out.

        The body is raw 24 kHz mono PCM16 — the format the model wants — so no transcoding
        happens on either side.
        """
        if not realtime.is_enabled():
            return jsonify(error="The GPT realtime model is not configured on the server."), 503

        pcm = request.get_data(cache=False)
        target = languages.get(request.args.get("target", ""))
        source = languages.get(request.args.get("source", ""))
        if target is None:
            return jsonify(error="Unknown target language."), 400

        # Naming both languages makes the model interpret in whichever direction it hears,
        # which is exactly what two people sharing one device need.
        bidirectional = bool(source) and source["code"] != target["code"]

        try:
            result = realtime.translate_to_speech(
                pcm,
                target_label=target["label"],
                source_label=source["label"] if source else None,
                pair_label=target["label"] if bidirectional else None,
                voice=request.args.get("voice", "alloy"),
                target_code=target["code"],
                source_code=source["code"] if source else "",
            )
        except realtime.RealtimeError as exc:
            return jsonify(error=str(exc)), 502

        return jsonify(
            heard=result["heard"],
            text=result["text"],
            audio=base64.b64encode(result["audio"]).decode() if result["audio"] else "",
            mime="audio/wav",
            # Which resource and deployment actually answered. With a pool behind this, a
            # reply served by the backup is otherwise indistinguishable from one that was not.
            deployment=result["deployment"],
            resource=result.get("resource", ""),
        )

    @bp.route("/gpt/utterance", methods=["POST"])
    def gpt_utterance():
        """Meeting: translate one utterance into every language present, then relay the text."""
        if not realtime.is_enabled():
            return jsonify(error="The GPT realtime model is not configured on the server."), 503

        pcm = request.get_data(cache=False)
        room = _room_from({})
        client_id = request.args.get("clientId", "")
        name = request.args.get("name", "")
        speaker = languages.get(request.args.get("lang", ""))
        speaker_code = speaker["code"] if speaker else ""

        # The heartbeat doubles as the roster read, so a speaker never drops out of presence
        # while the model is thinking.
        try:
            roster = store.heartbeat(
                client_id=client_id, name=name, lang=speaker_code, room=room
            )
        except RELAY_ERRORS as exc:
            return _unavailable(exc)

        targets = languages.targets_for(
            [entry["lang"] for entry in roster], exclude=speaker_code
        )

        try:
            result = realtime.translate_to_texts(
                pcm, targets=targets, source_code=speaker_code
            )
        except realtime.RealtimeError as exc:
            return jsonify(error=str(exc)), 502

        if not result["heard"]:
            return jsonify(skipped=True, roster=roster), 200

        try:
            stored = store.add_utterance(
                client_id=client_id,
                from_name=name,
                source_lang=speaker_code,
                source_text=result["heard"],
                translations=result["translations"],
                voice_gender=request.args.get("voiceGender"),
                pitch_pct=request.args.get("pitchPct"),
                room=room,
            )
        except RELAY_ERRORS as exc:
            return _unavailable(exc)

        stored["roster"] = roster
        return jsonify(stored), 201

    # ------------------------------------------------------------------ shared relay

    @bp.route("/voice/utterances", methods=["POST"])
    def post_utterance():
        payload = _body()
        if not store.clean_text(payload.get("sourceText"), store.MAX_TEXT):
            return jsonify(error="sourceText is required."), 400

        try:
            stored = store.add_utterance(
                client_id=payload.get("clientId", ""),
                from_name=payload.get("fromName", ""),
                source_lang=payload.get("sourceLang", ""),
                source_text=payload.get("sourceText", ""),
                translations=payload.get("translations", {}),
                voice_gender=payload.get("voiceGender"),
                pitch_pct=payload.get("pitchPct"),
                room=_room_from(payload),
            )
        except RELAY_ERRORS as exc:
            return _unavailable(exc)

        return jsonify(stored), 201

    @bp.route("/voice/utterances")
    def get_utterances():
        try:
            after = int(request.args.get("after", 0))
        except (TypeError, ValueError):
            after = 0

        try:
            return jsonify(store.list_utterances(after=max(after, 0), room=_room_from({})))
        except RELAY_ERRORS as exc:
            return _unavailable(exc)

    @bp.route("/voice/partial", methods=["POST"])
    def post_partial():
        payload = _body()
        try:
            store.upsert_partial(
                client_id=payload.get("clientId", ""),
                from_name=payload.get("fromName", ""),
                source_lang=payload.get("sourceLang", ""),
                source_text=payload.get("sourceText", ""),
                translations=payload.get("translations", {}),
                room=_room_from(payload),
            )
        except RELAY_ERRORS as exc:
            return _unavailable(exc)
        return "", 204

    @bp.route("/voice/partials")
    def get_partials():
        try:
            return jsonify(store.list_partials(room=_room_from({})))
        except RELAY_ERRORS as exc:
            return _unavailable(exc)

    @bp.route("/voice/presence", methods=["POST"])
    def post_presence():
        payload = _body()
        try:
            roster = store.heartbeat(
                client_id=payload.get("clientId", ""),
                name=payload.get("name", ""),
                lang=payload.get("lang", ""),
                room=_room_from(payload),
            )
        except RELAY_ERRORS as exc:
            return _unavailable(exc)
        return jsonify(roster=roster)

    @bp.route("/voice/leave", methods=["POST"])
    def post_leave():
        """Called via ``sendBeacon``, so the response is never read — always answer cheaply."""
        payload = _body()
        try:
            store.leave(client_id=payload.get("clientId", ""), room=_room_from(payload))
        except RELAY_ERRORS:
            pass
        return "", 204
