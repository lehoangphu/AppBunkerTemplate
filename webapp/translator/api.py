"""JSON endpoints for the voice room.

The server's job is deliberately tiny: report config, mint tokens, and relay short-lived text. It
performs no translation, no synthesis, and keeps no history.
"""

from __future__ import annotations

import json

from flask import jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from . import languages, speech, store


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


def _unavailable(exc: Exception):
    return jsonify(error="Database unavailable.", detail=type(exc).__name__), 503


def register_api(bp) -> None:
    @bp.route("/speech/config")
    def speech_config():
        """Non-secret bootstrap. The client hides its whole panel when ``enabled`` is false."""
        enabled = speech.is_enabled()
        return jsonify(
            enabled=enabled,
            region=speech.region() if enabled else None,
            languages=languages.as_client_payload(),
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
            )
        except (SQLAlchemyError, OSError) as exc:
            return _unavailable(exc)

        return jsonify(stored), 201

    @bp.route("/voice/utterances")
    def get_utterances():
        try:
            after = int(request.args.get("after", 0))
        except (TypeError, ValueError):
            after = 0

        try:
            return jsonify(store.list_utterances(after=max(after, 0)))
        except (SQLAlchemyError, OSError) as exc:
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
            )
        except (SQLAlchemyError, OSError) as exc:
            return _unavailable(exc)
        return "", 204

    @bp.route("/voice/partials")
    def get_partials():
        try:
            return jsonify(store.list_partials())
        except (SQLAlchemyError, OSError) as exc:
            return _unavailable(exc)

    @bp.route("/voice/presence", methods=["POST"])
    def post_presence():
        payload = _body()
        try:
            roster = store.heartbeat(
                client_id=payload.get("clientId", ""),
                name=payload.get("name", ""),
                lang=payload.get("lang", ""),
            )
        except (SQLAlchemyError, OSError) as exc:
            return _unavailable(exc)
        return jsonify(roster=roster)

    @bp.route("/voice/leave", methods=["POST"])
    def post_leave():
        """Called via ``sendBeacon``, so the response is never read — always answer cheaply."""
        payload = _body()
        try:
            store.leave(client_id=payload.get("clientId", ""))
        except (SQLAlchemyError, OSError):
            pass
        return "", 204
