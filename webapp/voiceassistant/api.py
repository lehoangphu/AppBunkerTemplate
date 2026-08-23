"""JSON endpoints for the VoiceAssistant.

The assistant runs on the Azure OpenAI realtime model, which only accepts the real subscription key
on its socket — a key that must never reach a browser. So the browser captures one spoken utterance
and posts it here, and the server makes the model call on its behalf.

Conversation memory is authoritative on the server: the browser sends only its ``conversationId``,
the server loads that conversation's recent turns, seeds them into the model, and stores the new
user + assistant turns. If the database is unreachable the assistant still answers — just without
memory or persistence — because losing storage must never take the app down.
"""

from __future__ import annotations

import base64

from flask import jsonify, request
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import RequestEntityTooLarge

import db

from . import realtime, store

# get_engine() raises RuntimeError when no connection string is set, which is an ordinary state:
# persistence is optional and the chat must keep working without it.
STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)


def _decode_audio(value) -> bytes:
    if not isinstance(value, str) or not value:
        return b""
    try:
        return base64.b64decode(value, validate=False)
    except (ValueError, TypeError):
        return b""


def _load_history(conversation_id: str) -> list[tuple[str, str]]:
    """Prior turns as (role, text), oldest first. Empty when there is no database."""
    try:
        return [
            (row["role"], row["text"])
            for row in store.list_messages(conversation_id=conversation_id)
        ]
    except STORE_ERRORS:
        return []


def register_api(bp) -> None:
    @bp.app_errorhandler(RequestEntityTooLarge)
    def too_large(exc):
        """Keep 413 as JSON — the reply endpoint carries base64 audio and its caller parses JSON."""
        return jsonify(error="That clip was too large to send."), 413

    @bp.route("/config")
    def config():
        """Non-secret bootstrap. The client hides the mic UI when ``enabled`` is false."""
        return jsonify(
            enabled=realtime.is_enabled(),
            persists=db.is_configured(),
            defaultVoice=realtime.DEFAULT_VOICE,
            # Which realtime resources exist and whether each is answering. A failover is
            # otherwise invisible, which is how a dead primary goes unnoticed for weeks.
            realtimeResources=realtime.resource_status(),
        )

    @bp.route("/history")
    def history():
        conversation_id = store.clean_conversation_id(request.args.get("conversationId", ""))
        if not conversation_id:
            return jsonify(messages=[])
        try:
            return jsonify(messages=store.list_messages(conversation_id=conversation_id))
        except STORE_ERRORS:
            # No database is not an error for the caller — there is simply nothing to restore.
            return jsonify(messages=[], persists=False)

    @bp.route("/clear", methods=["POST"])
    def clear():
        payload = request.get_json(silent=True) or {}
        conversation_id = store.clean_conversation_id(payload.get("conversationId", ""))
        try:
            store.clear(conversation_id=conversation_id)
        except STORE_ERRORS:
            pass
        return "", 204

    @bp.route("/reply", methods=["POST"])
    def reply():
        """One spoken utterance in, the assistant's spoken reply out, in conversation context."""
        if not realtime.is_enabled():
            return jsonify(error="The voice assistant is not configured on the server."), 503

        payload = request.get_json(silent=True) or {}
        pcm = _decode_audio(payload.get("audio"))
        if not pcm:
            return jsonify(error="No audio was received."), 400

        conversation_id = store.clean_conversation_id(payload.get("conversationId", ""))
        voice = realtime.clean_voice(payload.get("voice"))
        history = _load_history(conversation_id) if conversation_id else []

        try:
            result = realtime.converse(pcm, history=history, voice=voice)
        except realtime.RealtimeError as exc:
            return jsonify(error=str(exc)), 502

        if not result["heard"]:
            return jsonify(skipped=True), 200

        stored_user = None
        stored_reply = None
        if conversation_id:
            try:
                stored_user = store.add_message(
                    conversation_id=conversation_id, role="user", text=result["heard"]
                )
                if result["reply"]:
                    stored_reply = store.add_message(
                        conversation_id=conversation_id,
                        role="assistant",
                        text=result["reply"],
                    )
            except (STORE_ERRORS + (ValueError,)):
                # Persistence failed; the answer is still good, so return it unstored.
                pass

        return jsonify(
            heard=result["heard"],
            reply=result["reply"],
            audio=base64.b64encode(result["audio"]).decode() if result["audio"] else "",
            mime="audio/wav",
            userMessage=stored_user,
            replyMessage=stored_reply,
            # Which resource and deployment actually answered. Not decorative: with a pool behind
            # this, a reply that arrived from the backup is indistinguishable from one that did
            # not unless the reply says so.
            resource=result.get("resource", ""),
            deployment=result.get("deployment", ""),
        )
