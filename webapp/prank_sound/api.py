"""Authenticated CRUD, CSRF protection, and owner-only recording delivery."""

import hashlib
import hmac
from io import BytesIO
import secrets

from flask import g, jsonify, request, send_file, session, url_for, current_app
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge

import auth
from . import bp, commons, store

DB_ERRORS = (SQLAlchemyError, RuntimeError, OSError)
_CSRF_KEY = "prank_sound_csrf"


class InvalidInput(Exception):
    pass


def _error(message, status):
    response = jsonify(error=message)
    response.status_code = status
    if status == 429:
        response.headers["Retry-After"] = "60"
    return response


def _user():
    user = auth.current_user()
    sub = user.get("sub") if isinstance(user, dict) else None
    return sub if isinstance(sub, str) and 0 < len(sub) <= 255 else None


def _token(owner):
    saved = session.get(_CSRF_KEY)
    if (not isinstance(saved, dict) or saved.get("owner") != owner
            or not isinstance(saved.get("token"), str)):
        saved = {"owner": owner, "token": secrets.token_urlsafe(32)}
        session[_CSRF_KEY] = saved
    return saved["token"]


@bp.before_request
def private_api():
    if not request.path.startswith("/prank_sound/api/"):
        return None
    g.prank_sound_owner = _user()
    if not g.prank_sound_owner:
        return _error("Sign in with Google to use your private sounds.", 401)
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        saved = session.get(_CSRF_KEY, {})
        provided = request.headers.get("X-CSRF-Token", "")
        if (not isinstance(saved, dict) or saved.get("owner") != g.prank_sound_owner
                or not isinstance(saved.get("token"), str)
                or not hmac.compare_digest(provided.encode(), saved["token"].encode())):
            return _error("Refresh the page and try again (invalid CSRF token).", 403)
        request.max_content_length = store.MAX_RECORDING_BYTES + 64 * 1024
        request.max_form_memory_size = 128 * 1024
        request.max_form_parts = 8
    return None


@bp.errorhandler(InvalidInput)
@bp.errorhandler(store.InvalidInput)
@bp.errorhandler(BadRequest)
def invalid_input(exc):
    return _error(str(exc) if isinstance(exc, (InvalidInput, store.InvalidInput)) else "Invalid request body.", 400)


@bp.errorhandler(RequestEntityTooLarge)
def upload_too_large(exc):
    return _error("Recordings must be no larger than 5 MiB.", 413)


@bp.errorhandler(store.MissingSound)
def missing_sound(exc):
    return _error("Sound not found.", 404)


@bp.errorhandler(store.SoundLimit)
def sound_limit(exc):
    return _error("Your list can contain up to 40 sounds. Remove one first.", 400)


@bp.errorhandler(commons.CommonsError)
def commons_error(exc):
    if exc.status >= 500:
        current_app.logger.warning("Prank Sound Wikimedia request failed: %s", exc)
    return _error(str(exc), exc.status)


def database_error(exc):
    current_app.logger.warning("Prank Sound database unavailable: %s", type(exc).__name__)
    return _error("Private sound storage is temporarily unavailable. Try again later.", 503)


for _exception in DB_ERRORS:
    bp.register_error_handler(_exception, database_error)


@bp.get("/config")
def config():
    owner = _user()
    storage = False
    if owner:
        try:
            storage = store.available()
        except DB_ERRORS as exc:
            current_app.logger.warning(
                "Prank Sound storage probe failed: %s", type(exc).__name__,
            )
    payload = dict(
        authEnabled=auth.is_configured(), authenticated=bool(owner),
        storageEnabled=storage, searchEnabled=True,
        maxSounds=store.MAX_SOUNDS, maxRecordingBytes=store.MAX_RECORDING_BYTES,
        maxRecordingSeconds=store.MAX_RECORDING_SECONDS,
    )
    if owner:
        payload["csrfToken"] = _token(owner)
    return jsonify(payload)


def _serialize(row):
    return {
        "id": row["id"], "name": row["name"], "kind": row["kind"],
        "builtin": row["builtin"],
        "audioUrl": url_for("prank_sound.sound_audio", sound_id=row["id"])
        if row["kind"] == "recording" else row["audio_url"],
        "attribution": row["attribution"],
    }


def _name(value):
    if (not isinstance(value, str) or not 1 <= len(value.strip()) <= 80
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise InvalidInput("Sound name must contain 1–80 characters.")
    return value.strip()


def _recording(file):
    if file is None:
        raise InvalidInput("Choose an audio recording.")
    data = file.stream.read(store.MAX_RECORDING_BYTES + 1)
    if len(data) > store.MAX_RECORDING_BYTES:
        raise RequestEntityTooLarge()
    mime = file.mimetype.lower()
    head = data[:4096]
    valid = False
    if mime == "audio/webm":
        valid = data.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in head
    elif mime in {"audio/ogg", "application/ogg"}:
        valid = data.startswith(b"OggS") and (b"OpusHead" in head or b"\x01vorbis" in head)
        mime = "audio/ogg"
    elif mime in {"audio/mp4", "audio/x-m4a"}:
        valid = (len(data) >= 24 and data[4:8] == b"ftyp"
                 and data[8:12] in {
                     b"isom", b"iso2", b"iso5", b"iso6", b"mp41", b"mp42", b"M4A ", b"qt  ",
                 })
        mime = "audio/mp4"
    elif mime in {"audio/mpeg", "audio/mp3"}:
        valid = (data.startswith(b"ID3") and len(data) > 10) or (
            len(data) > 4 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0
            and data[1] & 0x18 != 0x08 and data[1] & 0x06 != 0
            and data[2] >> 4 not in {0, 15} and data[2] & 0x0C != 0x0C
        )
        mime = "audio/mpeg"
    elif mime in {"audio/wav", "audio/x-wav", "audio/vnd.wave", "audio/wave"}:
        valid = (len(data) >= 44 and data[:4] == b"RIFF"
                 and data[8:12] == b"WAVE" and b"fmt " in head and b"data" in head)
        mime = "audio/wav"
    if not valid:
        raise InvalidInput("Use a valid WebM, Ogg, MP4, MP3, or WAV audio recording.")
    return data, mime


def _values(partial=False):
    if request.is_json:
        payload = request.get_json()
        if not isinstance(payload, dict):
            raise InvalidInput("Send a JSON object.")
        if not payload or set(payload) - {"name", "kind", "commonsTitle"}:
            raise InvalidInput("Unsupported sound fields.")
        values = {}
        if "name" in payload:
            values["name"] = _name(payload["name"])
        elif not partial:
            raise InvalidInput("Provide a sound name.")
        if partial and set(payload) == {"name"}:
            return values
        if payload.get("kind") != "commons":
            raise InvalidInput("Choose a Wikimedia Commons sound or upload a recording.")
        result = commons.resolve(g.prank_sound_owner, payload.get("commonsTitle"))
        values.update(
            kind="commons", builtin=None, audio_url=result["audioUrl"],
            attribution=result["attribution"], audio=None, mime=None,
        )
        return values
    if request.mimetype == "multipart/form-data":
        if (set(request.form) - {"name", "kind"} or set(request.files) != {"audio"}
                or any(len(request.form.getlist(key)) != 1 for key in request.form)
                or len(request.files.getlist("audio")) != 1
                or request.form.get("kind") != "recording"):
            raise InvalidInput("Upload one recording with kind=recording.")
        values = {}
        if "name" in request.form:
            values["name"] = _name(request.form["name"])
        elif not partial:
            raise InvalidInput("Provide a sound name.")
        data, mime = _recording(request.files.get("audio"))
        values.update(
            kind="recording", builtin=None, audio_url=None, attribution=None,
            audio=data, mime=mime,
        )
        return values
    raise InvalidInput("Send JSON or a multipart audio upload.")


@bp.get("/api/sounds")
def sounds():
    return jsonify(sounds=[_serialize(row) for row in store.list_sounds(g.prank_sound_owner)])


@bp.route("/api/sounds/reorder", methods=["PUT", "POST"])
def reorder_sounds():
    if not request.is_json:
        raise InvalidInput("Send a JSON object.")
    payload = request.get_json()
    if not isinstance(payload, dict):
        raise InvalidInput("Send a JSON object.")
    ids = payload.get("soundIds")
    if ids is None:
        ids = payload.get("ids")
    if not isinstance(ids, list) or not ids:
        raise InvalidInput("Provide soundIds as a non-empty list.")
    if not all(isinstance(x, str) for x in ids):
        raise InvalidInput("soundIds must contain valid ID strings.")
    ordered = store.reorder_sounds(g.prank_sound_owner, ids)
    return jsonify(ok=True, sounds=[_serialize(row) for row in ordered])


@bp.post("/api/sounds")
def create_sound():
    values = _values()
    return jsonify(sound=_serialize(store.create_sound(g.prank_sound_owner, values))), 201


@bp.patch("/api/sounds/<sound_id>")
def update_sound(sound_id):
    # Reject another account's id before doing paid-in-latency external work.
    store.get_sound(g.prank_sound_owner, sound_id)
    values = _values(partial=True)
    return jsonify(sound=_serialize(store.update_sound(g.prank_sound_owner, sound_id, values)))


@bp.delete("/api/sounds/<sound_id>")
def delete_sound(sound_id):
    store.delete_sound(g.prank_sound_owner, sound_id)
    return jsonify(ok=True)


@bp.get("/api/search")
def search():
    return jsonify(results=commons.search(g.prank_sound_owner, request.args.get("q", "")))


@bp.get("/api/sounds/<sound_id>/audio")
def sound_audio(sound_id):
    data, mime = store.get_audio(g.prank_sound_owner, sound_id)
    return send_file(
        BytesIO(data), mimetype=mime, conditional=True,
        etag=hashlib.sha256(data).hexdigest(), max_age=0,
    )
