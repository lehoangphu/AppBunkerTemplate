"""Endpoints for Memorial — pages anyone can visit and only their creator can change.

Three capabilities, three failure modes, each disabling only itself (``AGENTS.md``):

* no database  -> ``persists: false``; nothing can be stored or read, the page loads and explains
  that the site has no storage configured.
* no sign-in   -> ``signIn: false``; nobody can be identified, so no memorial can be created or
  edited. Visiting an existing one and leaving a tribute still work.
* no Speech    -> ``narration: false``; nothing is read aloud. The page does not ask for a reading and
  the voice picker is hidden. An uploaded audio track still plays, and so does the slideshow.

The reading itself lives on two routes with deliberately different rules. ``POST …/narration`` is
what the *page* calls on every visit and takes no authentication, because the whole point is that a
visitor who opens a shared link hears the memorial without the family having pressed anything; it is
kept cheap by a content hash, a non-blocking per-memorial lock and a failure cooldown (see
``memorial.md`` §5). ``POST …/narrate`` is the creator choosing a voice.

Photo and audio bytes are served from :func:`store.media_bytes` with **HTTP Range support**, because
the slideshow's audio track is a media element the browser expects to be able to seek. Without a
``206`` a long track cannot be scrubbed, and Safari in particular will not play it at all.
"""

from __future__ import annotations

import re
import threading
import time

from flask import Response, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from . import access, narration, share, store
from .schema import AUDIO, IMAGE, KINDS

# get_engine() raises RuntimeError when no connection string is set, which is an ordinary state, not
# a bug. Catching only SQLAlchemyError here would turn "no database" into a 500 HTML page and break
# every JSON caller — see AGENTS.md.
STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

# How long a failed reading is remembered before another visitor is allowed to try again.
#
# This is the same reasoning as ``speech_pool``'s own cooldown, one level up. The narration route is
# open to any visitor, so a memorial whose synthesis is failing would otherwise have every arrival —
# and every refresh — spend up to ``SYNTHESIS_TIMEOUT_SECONDS`` per chunk rediscovering the same
# failure. The App Service runs one worker with 32 threads **for the whole site**, so that is not a
# slow page, it is other apps going down.
NARRATION_FAILURE_COOLDOWN_SECONDS = 60

# One lock per memorial, so two visitors arriving together produce one reading rather than two. It
# is taken *without blocking*: the loser is told to come back rather than parking a request thread
# for the length of a synthesis, for the same reason as the cooldown above. The dict is never
# pruned; a lock is a few dozen bytes and memorials are made by signed-in people, one at a time.
_narration_locks: dict[str, threading.Lock] = {}
_narration_failures: dict[str, tuple[float, str]] = {}
_narration_guard = threading.Lock()

# Per-file upload ceiling. app.py caps request bodies at 32 MB; mirrored here so an oversized file
# gets a clean JSON 413 with a human message instead of a raw Werkzeug error page.
MAX_UPLOAD_BYTES = 32 * 1024 * 1024

MAX_COMMENT_CHARS = 2000
MAX_NAME_CHARS = 120
MAX_CAPTION_CHARS = 500

_KIND_PREFIX = {IMAGE: "image/", AUDIO: "audio/"}

_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


def _kind_for(kind: str, mime: str) -> str | None:
    """Resolve image/audio, trusting an explicit valid kind, else inferring from the MIME type."""
    if kind in KINDS:
        return kind
    for candidate, prefix in _KIND_PREFIX.items():
        if mime.startswith(prefix):
            return candidate
    return None


def _unavailable():
    return jsonify(error="unavailable", message="Storage is not available."), 503


def _not_found(what="memorial"):
    return jsonify(error="not_found", message=f"No such {what}."), 404


def _forbidden():
    return (
        jsonify(
            error="forbidden",
            message="Only the person who created this memorial can change it.",
        ),
        403,
    )


def _range_response(payload: dict) -> Response:
    """Serve media bytes, honouring a Range request so the audio track can seek."""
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


def _owner_guard(memorial_id: str):
    """``(None, owner)`` when the caller may edit this memorial, else ``(error_response, None)``."""
    try:
        owner = store.page_owner(memorial_id)
    except STORE_ERRORS:
        return _unavailable(), None
    if owner is None:
        return _not_found(), None
    if not access.owns(owner):
        return _forbidden(), None
    return None, owner


def _narration_lock(memorial_id: str) -> threading.Lock:
    with _narration_guard:
        lock = _narration_locks.get(memorial_id)
        if lock is None:
            lock = threading.Lock()
            _narration_locks[memorial_id] = lock
        return lock


def _narration_cooling(memorial_id: str) -> str | None:
    """The message from a recent failure while it is still being remembered, else ``None``."""
    with _narration_guard:
        failed = _narration_failures.get(memorial_id)
        if not failed:
            return None
        when, message = failed
        if time.monotonic() - when < NARRATION_FAILURE_COOLDOWN_SECONDS:
            return message
        _narration_failures.pop(memorial_id, None)
        return None


def _remember_narration_failure(memorial_id: str, message: str) -> None:
    with _narration_guard:
        _narration_failures[memorial_id] = (time.monotonic(), message)


def _forget_narration_failure(memorial_id: str) -> None:
    with _narration_guard:
        _narration_failures.pop(memorial_id, None)


def _narration_unavailable():
    return (
        jsonify(
            error="narration_unavailable",
            message="Narration is not configured on this server.",
        ),
        503,
    )


def _store_reading(memorial_id: str, text: str, voice_wanted: str | None):
    """Synthesize one reading and store it.

    Returns ``(item, voice, None)`` on success, or ``(None, None, (payload, status))`` — so each
    route can name the result whatever its own callers already expect while the work, the error
    mapping and the failure cooldown stay in one place.
    """
    try:
        audio, mime, voice = narration.narrate(text, voice_wanted)
    except narration.NarrationError as exc:
        # 400 is the caller's own doing (nothing to read, or too much of it) and will fail the same
        # way next time, so it is not worth remembering. Anything else is the service, and both
        # Speech resources have already been tried by the pool.
        if exc.status is None:
            return None, None, (jsonify(error="narration_failed", message=str(exc)), 400)
        _remember_narration_failure(memorial_id, str(exc))
        return None, None, (jsonify(error="narration_failed", message=str(exc)), 502)

    try:
        item = store.replace_narration(
            memorial_id=memorial_id,
            data=audio,
            mime=mime,
            caption=f"Read aloud by {narration.voice_label(voice)}",
            key=narration.reading_key(text),
            voice=voice,
        )
    except STORE_ERRORS:
        return None, None, _unavailable()
    _forget_narration_failure(memorial_id)
    return item, voice, None


def register_api(bp) -> None:
    """Attach every route to the app's blueprint."""

    @bp.route("/config")
    def config():
        """Non-secret bootstrap the page reads on load.

        Each capability is reported separately so the page can explain precisely what is missing
        rather than going blank.
        """
        return jsonify(
            persists=_db_ok(),
            signIn=access.sign_in_enabled(),
            signedIn=access.is_signed_in(),
            viewerEmail=access.viewer_email(),
            viewerName=access.viewer_name(),
            narration=narration.is_enabled(),
            voices=list(narration.VOICES),
            defaultVoice=narration.DEFAULT_VOICE,
            narrationResources=narration.resources_status(),
            tokens=list(store.TOKENS),
            maxUploadBytes=MAX_UPLOAD_BYTES,
            maxCommentChars=MAX_COMMENT_CHARS,
            slideSeconds={
                "default": store.DEFAULT_SLIDE_SECONDS,
                "min": store.MIN_SLIDE_SECONDS,
                "max": store.MAX_SLIDE_SECONDS,
            },
        )

    # ── Memorials ────────────────────────────────────────────────────────────────────────────────

    @bp.route("/api/memorials")
    def list_memorials():
        try:
            return jsonify(memorials=[_with_permission(page) for page in store.list_pages()])
        except STORE_ERRORS:
            return jsonify(memorials=[], persists=False)

    @bp.route("/api/memorials", methods=["POST"])
    def create_memorial():
        if not access.can_create():
            return (
                jsonify(
                    error="sign_in_required",
                    message="Sign in with Google to create a memorial.",
                ),
                401,
            )
        body = request.get_json(silent=True) or {}
        name = (body.get("name") or "").strip()[:200]
        if not name:
            return jsonify(error="invalid_request", message="A name is required."), 400
        try:
            page = store.create_page(
                name=name,
                headline=(body.get("headline") or "").strip()[:200],
                born=(body.get("born") or "").strip()[:60],
                died=(body.get("died") or "").strip()[:60],
                story=(body.get("story") or "").strip(),
                accent=(body.get("accent") or "").strip()[:16],
                slide_seconds=body.get("slideSeconds"),
                created_by=access.viewer_email(),
            )
        except STORE_ERRORS:
            return _unavailable()
        return jsonify(memorial=_with_permission(page)), 201

    @bp.route("/api/memorials/<memorial_id>")
    def get_memorial(memorial_id):
        try:
            page = store.get_page(memorial_id)
        except STORE_ERRORS:
            return _unavailable()
        if page is None:
            return _not_found()
        return jsonify(memorial=_with_permission(page))

    @bp.route("/api/memorials/<memorial_id>", methods=["PATCH"])
    def edit_memorial(memorial_id):
        denied, _owner = _owner_guard(memorial_id)
        if denied:
            return denied
        body = request.get_json(silent=True) or {}
        if "name" in body and not (body.get("name") or "").strip():
            return jsonify(error="invalid_request", message="A name is required."), 400
        try:
            page = store.update_page(memorial_id, body)
        except STORE_ERRORS:
            return _unavailable()
        if page is None:
            return _not_found()
        return jsonify(memorial=_with_permission(page))

    @bp.route("/api/memorials/<memorial_id>", methods=["DELETE"])
    def remove_memorial(memorial_id):
        denied, _owner = _owner_guard(memorial_id)
        if denied:
            return denied
        try:
            removed = store.delete_page(memorial_id)
        except STORE_ERRORS:
            return _unavailable()
        if not removed:
            return _not_found()
        return jsonify(ok=True)

    @bp.route("/api/memorials/<memorial_id>/share")
    def share_memorial(memorial_id):
        """The absolute link to this memorial, and the same link as a QR code.

        Anyone who can read the memorial can share it — there is no owner guard, because a memorial
        exists to be passed around, and the family is rarely the person holding the phone.

        The link is built server-side (see :mod:`share`) rather than by the page, so the picture and
        the text beside it are generated from one string and cannot drift apart. It also means the
        link is right when the page is being viewed **inside the home launcher's iframe**, where
        ``location.href`` is the launcher's URL and not this memorial's at all.
        """
        try:
            page = store.get_page(memorial_id)
        except STORE_ERRORS:
            return _unavailable()
        if page is None:
            return _not_found()
        url = share.share_url(memorial_id)
        return jsonify(url=url, qr=share.qr_data_uri(url), name=page["name"])

    # ── Photos and audio ─────────────────────────────────────────────────────────────────────────

    @bp.route("/api/memorials/<memorial_id>/media", methods=["POST"])
    def upload_media(memorial_id):
        denied, _owner = _owner_guard(memorial_id)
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
                    message="Only photographs and audio files can be added.",
                ),
                400,
            )

        try:
            item = store.add_media(
                memorial_id=memorial_id,
                kind=kind,
                data=data,
                mime=mime or "application/octet-stream",
                source_name=upload.filename[:300],
                caption=(request.form.get("caption") or "").strip()[:MAX_CAPTION_CHARS],
            )
        except STORE_ERRORS:
            return _unavailable()
        return jsonify(item=item), 201

    @bp.route("/api/memorials/<memorial_id>/media/reorder", methods=["POST"])
    def reorder_media(memorial_id):
        denied, _owner = _owner_guard(memorial_id)
        if denied:
            return denied
        body = request.get_json(silent=True) or {}
        order = body.get("order")
        if not isinstance(order, list) or not all(isinstance(x, str) for x in order):
            return jsonify(error="invalid_request", message="order must be a list of ids."), 400
        try:
            return jsonify(media=store.reorder_media(memorial_id, order))
        except STORE_ERRORS:
            return _unavailable()

    @bp.route("/api/media/<item_id>/raw")
    def media_raw(item_id):
        try:
            payload = store.media_bytes(item_id)
        except STORE_ERRORS:
            return _unavailable()
        if payload is None:
            return _not_found("file")
        return _range_response(payload)

    @bp.route("/api/media/<item_id>", methods=["PATCH"])
    def edit_media(item_id):
        try:
            owned = store.media_owner(item_id)
        except STORE_ERRORS:
            return _unavailable()
        if owned is None:
            return _not_found("file")
        if not access.owns(owned[1]):
            return _forbidden()
        body = request.get_json(silent=True) or {}
        caption = body.get("caption")
        if caption is None:
            return jsonify(error="invalid_request", message="Nothing to update."), 400
        try:
            item = store.update_media(item_id, caption=str(caption)[:MAX_CAPTION_CHARS])
        except STORE_ERRORS:
            return _unavailable()
        if item is None:
            return _not_found("file")
        return jsonify(item=item)

    @bp.route("/api/media/<item_id>", methods=["DELETE"])
    def remove_media(item_id):
        try:
            owned = store.media_owner(item_id)
        except STORE_ERRORS:
            return _unavailable()
        if owned is None:
            return _not_found("file")
        if not access.owns(owned[1]):
            return _forbidden()
        try:
            removed = store.delete_media(item_id)
        except STORE_ERRORS:
            return _unavailable()
        if not removed:
            return _not_found("file")
        return jsonify(ok=True)

    # ── Narration ────────────────────────────────────────────────────────────────────────────────

    @bp.route("/api/memorials/<memorial_id>/narration", methods=["POST"])
    def ensure_narration(memorial_id):
        """The reading the slideshow starts with — returned if it exists, made once if it does not.

        **Deliberately open to any visitor.** The whole request is that a visitor who opens a shared
        link *hears* who this is, and a reading that only appears once the family remembers to press
        a button is exactly the feature not working for most of them. What keeps that from being an
        open invitation to spend money is that it is a cache: a reading is made once per wording, and
        the wording can only be changed by the one account allowed to edit the memorial.

        It is a POST, not a GET, because the first call for a new wording creates something.
        """
        try:
            page = store.get_page(memorial_id)
        except STORE_ERRORS:
            return _unavailable()
        if page is None:
            return _not_found()

        text = narration.reading_text(page)
        key = narration.reading_key(text)

        try:
            held = store.narration_track(memorial_id)
        except STORE_ERRORS:
            return _unavailable()
        # The ordinary case, and the only one that must be fast: a reading already matches the words
        # on the page. Answered from the database, with nothing sent to Azure.
        if held and held["key"] == key:
            return jsonify(narration=held["item"], voice=held["voice"], generated=False)

        if not narration.is_enabled():
            return _narration_unavailable()
        if not text:
            return jsonify(error="narration_failed", message="There is nothing to read yet."), 400

        cooling = _narration_cooling(memorial_id)
        if cooling:
            return jsonify(error="narration_failed", message=cooling), 502

        lock = _narration_lock(memorial_id)
        if not lock.acquire(blocking=False):
            # Someone else is already reading this memorial aloud. Say so and let the caller come
            # back for it, rather than holding a second request thread open for the same work.
            return jsonify(status="generating", narration=None), 202
        try:
            # Re-read under the lock: the thread that just released it may have stored exactly the
            # reading being asked for, and paying for it twice is the thing the lock is here to stop.
            try:
                held = store.narration_track(memorial_id)
            except STORE_ERRORS:
                return _unavailable()
            if held and held["key"] == key:
                return jsonify(narration=held["item"], voice=held["voice"], generated=False)
            # An edited story keeps the voice the family chose, rather than resetting to the default.
            item, voice, failure = _store_reading(
                memorial_id, text, held["voice"] if held else None
            )
            if failure:
                return failure
            return jsonify(narration=item, voice=voice, generated=True), 201
        finally:
            lock.release()

    @bp.route("/api/memorials/<memorial_id>/narrate", methods=["POST"])
    def narrate(memorial_id):
        """Re-read the memorial in a voice the creator picked. The automatic reading is the default;
        this is how it is changed."""
        denied, _owner = _owner_guard(memorial_id)
        if denied:
            return denied
        if not narration.is_enabled():
            return _narration_unavailable()
        body = request.get_json(silent=True) or {}
        try:
            page = store.get_page(memorial_id)
        except STORE_ERRORS:
            return _unavailable()
        if page is None:
            return _not_found()

        lock = _narration_lock(memorial_id)
        # The creator asked for a specific voice, so unlike the automatic route this waits its turn
        # instead of declining: there is one of them, they are watching, and coming back with
        # "somebody else is reading it" would be an answer to a question they did not ask.
        with lock:
            item, voice, failure = _store_reading(
                memorial_id, narration.reading_text(page), body.get("voice")
            )
            if failure:
                return failure
            return jsonify(item=item, voice=voice), 201

    # ── Tributes ─────────────────────────────────────────────────────────────────────────────────

    @bp.route("/api/memorials/<memorial_id>/comments")
    def list_comments(memorial_id):
        try:
            return jsonify(comments=store.list_comments(memorial_id))
        except STORE_ERRORS:
            return jsonify(comments=[], persists=False)

    @bp.route("/api/memorials/<memorial_id>/comments", methods=["POST"])
    def add_comment(memorial_id):
        body = request.get_json(silent=True) or {}
        message = (body.get("body") or "").strip()[:MAX_COMMENT_CHARS]
        token = (body.get("token") or "").strip().lower()
        if token and token not in store.TOKENS:
            token = ""
        if not message and not token:
            return (
                jsonify(
                    error="invalid_request",
                    message="Leave a few words, or choose a candle to light.",
                ),
                400,
            )
        # A signed-in visitor is named by their account, so their tribute cannot be posted under
        # somebody else's name. Only an anonymous visitor supplies their own.
        if access.is_signed_in():
            author = access.viewer_name() or access.viewer_email()
            email = access.viewer_email()
        else:
            author = (body.get("author") or "").strip()[:MAX_NAME_CHARS]
            email = ""
        if not author:
            return jsonify(error="invalid_request", message="Please add your name."), 400

        try:
            if store.page_owner(memorial_id) is None:
                return _not_found()
            comment = store.add_comment(
                memorial_id=memorial_id,
                author_name=author,
                author_email=email,
                token=token,
                body=message,
            )
        except STORE_ERRORS:
            return _unavailable()
        return jsonify(comment=comment), 201

    @bp.route("/api/comments/<comment_id>", methods=["DELETE"])
    def remove_comment(comment_id):
        try:
            actors = store.comment_actors(comment_id)
        except STORE_ERRORS:
            return _unavailable()
        if actors is None:
            return _not_found("tribute")
        _memorial_id, creator, author = actors
        # The memorial's creator moderates their own page; an author may withdraw their own words.
        if not (access.owns(creator) or (author and access.owns(author))):
            return (
                jsonify(
                    error="forbidden",
                    message="Only the memorial's creator or the person who wrote it can remove it.",
                ),
                403,
            )
        try:
            removed = store.delete_comment(comment_id)
        except STORE_ERRORS:
            return _unavailable()
        if not removed:
            return _not_found("tribute")
        return jsonify(ok=True)


def _with_permission(page: dict) -> dict:
    """Tag a memorial with whether *this* caller may edit it, so the page never has to guess."""
    page = dict(page)
    page["canEdit"] = access.owns(page.get("createdBy", ""))
    # The creator's address is the permission model, not public information: a memorial is a public
    # page, and publishing the family's email on it is how it collects spam.
    page.pop("createdBy", None)
    return page


def _db_ok() -> bool:
    try:
        store.list_pages()
        return True
    except STORE_ERRORS:
        return False
