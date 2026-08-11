"""Endpoints for Anle — a personal media wall anyone can view and only the admin can edit.

Two capabilities, two failure modes, each disabling only itself:

* no database -> ``persists: false``; the wall and every edit are unavailable, the page still loads
  and explains the site has no storage configured.
* no sign-in  -> ``signIn: false``; nobody can be identified as the admin, so the site is read-only.
  Viewing is unaffected.

Every mutating route is gated on :func:`access.is_admin`, checked server-side against the signed-in
Google account — the front end hides the controls for a guest, but the server is what actually
enforces it, so a hand-made request from a non-admin is refused with 403.

Media bytes are served from :func:`store.media_bytes` with **HTTP Range support**, so a browser can
seek within a video or scrub audio instead of downloading the whole file first. Everything else is
JSON.
"""

from __future__ import annotations

import re

from flask import Response, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from . import access, store
from .schema import IMAGE, AUDIO, VIDEO, KINDS

# get_engine() raises RuntimeError when no connection string is set, which is an ordinary state.
STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

# Per-item upload ceiling. The whole app config caps request bodies at 32 MB (see app.py); we mirror
# that here so a too-large upload gets a clean JSON 413 with a human message rather than a raw error.
MAX_UPLOAD_BYTES = 32 * 1024 * 1024

# Which MIME prefix belongs to which wall kind, used to sanity-check an upload's declared kind.
_KIND_PREFIX = {IMAGE: "image/", AUDIO: "audio/", VIDEO: "video/"}

_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


def _admin_or_403():
    """Return a 403 JSON response when the caller isn't the admin, else ``None``."""
    if not access.is_admin():
        return jsonify(error="forbidden", message="Only the site admin can do that."), 403
    return None


def _kind_for(kind: str, mime: str) -> str | None:
    """Resolve the wall kind, trusting an explicit valid kind, else inferring from the MIME type."""
    if kind in KINDS:
        return kind
    for candidate, prefix in _KIND_PREFIX.items():
        if mime.startswith(prefix):
            return candidate
    return None


def _range_response(payload: dict) -> Response:
    """Serve media bytes, honouring a Range request so audio/video can seek."""
    data = payload["data"]
    mime = payload["mime"]
    total = len(data)
    range_header = request.headers.get("Range", "")
    match = _RANGE_RE.match(range_header) if range_header else None

    if not match:
        response = Response(data, mimetype=mime)
        response.headers["Content-Length"] = str(total)
        response.headers["Accept-Ranges"] = "bytes"
        response.headers["Cache-Control"] = "private, max-age=86400"
        return response

    start_raw, end_raw = match.group(1), match.group(2)
    if start_raw == "":
        # A suffix range: the last N bytes.
        length = int(end_raw or 0)
        start = max(0, total - length)
        end = total - 1
    else:
        start = int(start_raw)
        end = int(end_raw) if end_raw else total - 1
    start = max(0, start)
    end = min(end, total - 1)

    if start > end or start >= total:
        response = Response(status=416)
        response.headers["Content-Range"] = f"bytes */{total}"
        return response

    chunk = data[start : end + 1]
    response = Response(chunk, status=206, mimetype=mime)
    response.headers["Content-Range"] = f"bytes {start}-{end}/{total}"
    response.headers["Content-Length"] = str(len(chunk))
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Cache-Control"] = "private, max-age=86400"
    return response


def register_api(bp) -> None:
    """Attach every route to the app's blueprint."""

    @bp.route("/config")
    def config():
        """Non-secret bootstrap the page reads on load."""
        persists = _db_ok()
        return jsonify(
            persists=persists,
            signIn=access.editing_enabled(),
            authEnabled=access.editing_enabled(),
            isAdmin=access.is_admin(),
            adminEmail=access.admin_email() if access.is_admin() else "",
            maxUploadBytes=MAX_UPLOAD_BYTES,
        )

    @bp.route("/api/settings")
    def get_settings():
        try:
            return jsonify(settings=store.get_settings())
        except STORE_ERRORS:
            return jsonify(settings=store.DEFAULT_SETTINGS, persists=False)

    @bp.route("/api/settings", methods=["PUT", "PATCH"])
    def put_settings():
        denied = _admin_or_403()
        if denied:
            return denied
        body = request.get_json(silent=True) or {}
        values = {k: v for k, v in body.items() if k in store.DEFAULT_SETTINGS}
        if "layout" in values and values["layout"] not in store.LAYOUTS:
            return jsonify(error="invalid_request", message="Unknown layout."), 400
        if "columns" in values:
            try:
                columns = max(1, min(6, int(values["columns"])))
            except (TypeError, ValueError):
                return jsonify(error="invalid_request", message="Columns must be a number."), 400
            values["columns"] = str(columns)
        try:
            return jsonify(settings=store.set_settings(values))
        except STORE_ERRORS:
            return jsonify(error="unavailable", message="Storage is not available."), 503

    @bp.route("/api/media")
    def list_media():
        try:
            return jsonify(media=store.list_media())
        except STORE_ERRORS:
            return jsonify(media=[], persists=False)

    @bp.route("/api/media", methods=["POST"])
    def upload_media():
        denied = _admin_or_403()
        if denied:
            return denied

        upload = request.files.get("file")
        if upload is None or not upload.filename:
            return jsonify(error="invalid_request", message="No file was uploaded."), 400

        data = upload.read()
        if not data:
            return jsonify(error="invalid_request", message="The file was empty."), 400
        if len(data) > MAX_UPLOAD_BYTES:
            return (
                jsonify(
                    error="too_large",
                    message=f"Files must be {MAX_UPLOAD_BYTES // (1024 * 1024)} MB or smaller.",
                ),
                413,
            )

        mime = (upload.mimetype or "").lower()
        kind = _kind_for((request.form.get("kind") or "").strip().lower(), mime)
        if kind is None:
            return (
                jsonify(
                    error="invalid_request",
                    message="Only image, audio and video files can be uploaded.",
                ),
                400,
            )

        try:
            item = store.add_media(
                kind=kind,
                data=data,
                mime=mime or "application/octet-stream",
                source_name=upload.filename[:300],
                title=(request.form.get("title") or "").strip()[:300],
                caption=(request.form.get("caption") or "").strip(),
                uploaded_by=access.viewer_email(),
            )
            return jsonify(item=item), 201
        except STORE_ERRORS:
            return jsonify(error="unavailable", message="Storage is not available."), 503

    @bp.route("/api/media/<item_id>/raw")
    def media_raw(item_id):
        try:
            payload = store.media_bytes(item_id)
        except STORE_ERRORS:
            return jsonify(error="unavailable", message="Storage is not available."), 503
        if payload is None:
            return jsonify(error="not_found", message="No such item."), 404
        return _range_response(payload)

    @bp.route("/api/media/<item_id>", methods=["PATCH"])
    def edit_media(item_id):
        denied = _admin_or_403()
        if denied:
            return denied
        body = request.get_json(silent=True) or {}
        title = body.get("title")
        caption = body.get("caption")
        if title is None and caption is None:
            return jsonify(error="invalid_request", message="Nothing to update."), 400
        try:
            item = store.update_media(item_id, title=title, caption=caption)
        except STORE_ERRORS:
            return jsonify(error="unavailable", message="Storage is not available."), 503
        if item is None:
            return jsonify(error="not_found", message="No such item."), 404
        return jsonify(item=item)

    @bp.route("/api/media/<item_id>", methods=["DELETE"])
    def remove_media(item_id):
        denied = _admin_or_403()
        if denied:
            return denied
        try:
            removed = store.delete_media(item_id)
        except STORE_ERRORS:
            return jsonify(error="unavailable", message="Storage is not available."), 503
        if not removed:
            return jsonify(error="not_found", message="No such item."), 404
        return jsonify(ok=True)

    @bp.route("/api/media/reorder", methods=["POST"])
    def reorder():
        denied = _admin_or_403()
        if denied:
            return denied
        body = request.get_json(silent=True) or {}
        order = body.get("order")
        if not isinstance(order, list) or not all(isinstance(x, str) for x in order):
            return jsonify(error="invalid_request", message="order must be a list of ids."), 400
        try:
            return jsonify(media=store.reorder_media(order))
        except STORE_ERRORS:
            return jsonify(error="unavailable", message="Storage is not available."), 503


def _db_ok() -> bool:
    try:
        store.get_settings()
        return True
    except STORE_ERRORS:
        return False
