"""Signed-in feedback widget and private media delivery for the whole platform."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
import uuid
from datetime import timedelta
from urllib.parse import urlparse

from flask import Blueprint, Response, abort, current_app, jsonify, request, session
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

import admins
import auth
import db
from . import github, schema, storage

bp = Blueprint(
    "feedback",
    __name__,
    url_prefix="/feedback",
    template_folder="templates",
    static_folder="static",
)

MAX_TEXT = 12_000
MAX_PAGE_URL = 2_048
MAX_ELEMENT_JSON = 4_000
MAX_ANNOTATIONS_JSON = 20_000
MAX_FILES = 8
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 25 * 1024 * 1024
IDEMPOTENCY_MAX = 80
RATE_LIMIT_COUNT = 5
RATE_LIMIT_WINDOW = 3600

_ALLOWED_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/gif",
    "video/webm",
    "video/mp4",
    "audio/webm",
    "audio/ogg",
    "audio/wav",
    "audio/mpeg",
    "application/pdf",
    "text/plain",
}
_IMAGE_SIGNATURES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a", b"RIFF")
_rate_lock = __import__("threading").Lock()
_rate: dict[str, list[float]] = {}


class FeedbackError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _json_error(code: str, message: str, status: int):
    return jsonify(error=code, message=message), status


def _user() -> dict:
    try:
        user = auth.current_user()
    except RuntimeError:
        user = None
    if not user or not user.get("sub") or not user.get("email"):
        raise FeedbackError("sign_in_required", "Sign in with Google to send feedback.", 401)
    return user


def _origin_ok() -> bool:
    """Require same-origin requests and a session-bound CSRF token for state changes."""
    origin = request.headers.get("Origin")
    if origin:
        parsed = urlparse(origin)
        expected = f"{request.scheme}://{request.host}"
        if f"{parsed.scheme}://{parsed.netloc}" != expected:
            return False
    else:
        referer = request.headers.get("Referer")
        if not referer:
            return False
        parsed = urlparse(referer)
        if f"{parsed.scheme}://{parsed.netloc}" != f"{request.scheme}://{request.host}":
            return False
    supplied = request.headers.get("X-CSRF-Token", "")
    expected = session.get("feedback_csrf", "")
    return bool(expected and supplied and secrets.compare_digest(supplied, expected))


def _payload() -> dict:
    if request.is_json:
        data = request.get_json(silent=True)
    else:
        raw = request.form.get("payload", "{}")
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            data = None
    if not isinstance(data, dict):
        raise FeedbackError("invalid_request", "Feedback payload must be an object.")
    text = data.get("text", "")
    if not isinstance(text, str):
        raise FeedbackError("invalid_text", "Feedback text must be a string.")
    text = text.strip()
    if not text or len(text) > MAX_TEXT:
        raise FeedbackError("invalid_text", f"Feedback text is required and must be at most {MAX_TEXT} characters.")
    page_url = data.get("page_url", "")
    if not isinstance(page_url, str):
        page_url = ""
    parsed = urlparse(page_url)
    # Keep only same-origin path/query-free metadata so access tokens cannot be copied into Issues.
    page_url = parsed.path[:MAX_PAGE_URL] if parsed.path.startswith("/") else request.path
    page_title = data.get("page_title", "")
    page_title = page_title if isinstance(page_title, str) else ""
    element = data.get("element", {})
    annotations = data.get("annotations", [])
    try:
        element_json = json.dumps(element, ensure_ascii=False, separators=(",", ":"))
        annotations_json = json.dumps(annotations, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise FeedbackError("invalid_metadata", "Feedback metadata is not valid JSON.") from exc
    if len(element_json) > MAX_ELEMENT_JSON or len(annotations_json) > MAX_ANNOTATIONS_JSON:
        raise FeedbackError("metadata_too_large", "Feedback annotations are too large.")
    return {
        "text": text,
        "page_url": page_url,
        "page_title": page_title[:300],
        "element": element_json,
        "annotations": annotations_json,
    }


def _idempotency_key() -> str:
    key = request.headers.get("Idempotency-Key", "").strip()
    if not key or len(key) > IDEMPOTENCY_MAX or not re.fullmatch(r"[A-Za-z0-9._:-]+", key):
        raise FeedbackError("invalid_idempotency_key", "A valid Idempotency-Key header is required.")
    return key


def _rate_allowed(identity: str) -> bool:
    now = time.monotonic()
    with _rate_lock:
        entries = [stamp for stamp in _rate.get(identity, []) if now - stamp < RATE_LIMIT_WINDOW]
        if len(entries) >= RATE_LIMIT_COUNT:
            _rate[identity] = entries
            return False
        entries.append(now)
        _rate[identity] = entries
        return True


def _verify_file(content_type: str, data: bytes) -> None:
    if content_type not in _ALLOWED_TYPES:
        raise FeedbackError("unsupported_media", "This media type is not supported.")
    if not data or len(data) > MAX_FILE_BYTES:
        raise FeedbackError("media_too_large", f"Each attachment must be between 1 byte and {MAX_FILE_BYTES} bytes.")
    if content_type.startswith("image/") and not any(data.startswith(sig) for sig in _IMAGE_SIGNATURES):
        raise FeedbackError("invalid_media", "The image content could not be verified.")
    if content_type == "application/pdf" and not data.startswith(b"%PDF"):
        raise FeedbackError("invalid_media", "The PDF content could not be verified.")


def _files() -> list[dict]:
    files = request.files.getlist("media")
    if len(files) > MAX_FILES:
        raise FeedbackError("too_many_files", f"At most {MAX_FILES} attachments are allowed.")
    total = 0
    result = []
    for file in files:
        content_type = (file.mimetype or "").lower()
        data = file.stream.read(MAX_FILE_BYTES + 1)
        _verify_file(content_type, data)
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise FeedbackError("media_too_large", f"Attachments are limited to {MAX_TOTAL_BYTES} bytes total.")
        original = (file.filename or "attachment")[:255]
        result.append({"data": data, "content_type": content_type, "original_name": original})
    return result


def _existing(user_sub: str, key: str):
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        return conn.execute(
            select(schema.submissions).where(
                schema.submissions.c.user_sub == user_sub,
                schema.submissions.c.idempotency_key == key,
            )
        ).mappings().first()


def _issue_body(row: dict, attachment_rows: list[dict]) -> str:
    lines = [
        "<!-- Submitted by the AppBunker feedback widget. -->",
        f"Feedback ID: `{row['id']}`",
        f"Page: `{row['page_url'] or '(unknown)'}`",
        f"Signed-in user: `{row['user_email']}`",
        "",
        row["text"],
    ]
    if row.get("element") and row["element"] != "{}":
        lines.extend(["", "Element metadata (sanitized):", f"```json\n{row['element'][:MAX_ELEMENT_JSON]}\n```"])
    if row.get("annotations") and row["annotations"] != "[]":
        lines.extend(["", "Annotation metadata (sanitized):", f"```json\n{row['annotations'][:MAX_ANNOTATIONS_JSON]}\n```"])
    if attachment_rows:
        lines.extend(["", "Private media (AppBunker platform admins only):"])
        lines.extend(f"- `{item['id']}` ({item['content_type']}, {item['size']} bytes)" for item in attachment_rows)
    return "\n".join(lines)


def _finish_submission(submission_id: str, status: str, *, receipt=None, error_code=None) -> None:
    values = {"status": status, "updated_at": schema.now(), "error_code": error_code}
    if receipt:
        values.update(github_issue_number=receipt.number, github_issue_url=receipt.url)
    with db.get_engine().begin() as conn:
        conn.execute(update(schema.submissions).where(schema.submissions.c.id == submission_id).values(**values))


def _submit():
    user = _user()
    if not _origin_ok():
        raise FeedbackError("csrf_failed", "The feedback request could not be verified.", 403)
    if not github.configured():
        return _json_error("setup_required", "Feedback delivery is not configured yet.", 503)
    if not _rate_allowed(str(user["sub"])):
        return _json_error("rate_limited", "Please wait before sending more feedback.", 429)
    key = _idempotency_key()
    data = _payload()
    media = _files()

    existing = _existing(str(user["sub"]), key)
    if existing:
        return jsonify(id=existing["id"], status=existing["status"], issue_url=existing["github_issue_url"]), 200

    submission_id = str(uuid.uuid4())
    now = schema.now()
    row = {"id": submission_id, "idempotency_key": key, "user_sub": str(user["sub"]), "user_email": str(user["email"])[:320], **data, "status": "pending", "created_at": now, "updated_at": now}
    attachment_rows = []
    uploaded_blobs = []
    try:
        schema.ensure_schema()
        with db.get_engine().begin() as conn:
            conn.execute(insert(schema.submissions).values(**row))
            for item in media:
                attachment_id = str(uuid.uuid4())
                blob_name = f"{submission_id}/{attachment_id}"
                uploaded_blobs.append(blob_name)
                storage.upload(blob_name, item["data"], item["content_type"])
                attachment = {"id": attachment_id, "submission_id": submission_id, "blob_name": blob_name, "original_name": item["original_name"], "content_type": item["content_type"], "size": len(item["data"]), "sha256": hashlib.sha256(item["data"]).hexdigest(), "status": "stored", "created_at": now, "expires_at": now + timedelta(days=storage.retention_days())}
                conn.execute(insert(schema.attachments).values(**attachment))
                attachment_rows.append(attachment)
    except IntegrityError:
        for blob_name in uploaded_blobs:
            try:
                storage.delete(blob_name)
            except Exception:
                current_app.logger.warning("Feedback blob cleanup failed: %s", blob_name)
        found = _existing(str(user["sub"]), key)
        if found:
            return jsonify(id=found["id"], status=found["status"], issue_url=found["github_issue_url"]), 200
        raise FeedbackError("database_unavailable", "Feedback could not be saved.", 503)
    except schema.SCHEMA_ERRORS + storage.STORAGE_ERRORS as exc:
        for blob_name in uploaded_blobs:
            try:
                storage.delete(blob_name)
            except Exception:
                current_app.logger.warning("Feedback blob cleanup failed: %s", blob_name)
        current_app.logger.warning("Feedback persistence failed: %s", type(exc).__name__)
        return _json_error("media_unavailable" if media else "database_unavailable", "Feedback could not be saved right now.", 503)

    try:
        receipt = github.create_issue(
            title=f"Feedback: {data['page_title'] or data['page_url'] or 'Prototype'}",
            body=_issue_body(row, attachment_rows),
            labels=["feedback"],
        )
    except github.DeliveryUnknown:
        _finish_submission(submission_id, "delivery_unknown", error_code="delivery_unknown")
        return jsonify(id=submission_id, status="delivery_unknown"), 202
    except github.ProviderError:
        _finish_submission(submission_id, "provider_error", error_code="provider_error")
        return _json_error("provider_unavailable", "Feedback was saved but could not be delivered yet.", 503)
    try:
        _finish_submission(submission_id, "delivered", receipt=receipt)
    except schema.SCHEMA_ERRORS:
        # The issue may already exist. Do not retry and create a duplicate; admins can reconcile the
        # saved ID against GitHub's issue list after the database recovers.
        current_app.logger.warning("Feedback receipt could not be persisted: %s", submission_id)
        return jsonify(id=submission_id, status="delivery_unknown"), 202
    return jsonify(id=submission_id, status="delivered", issue_url=receipt.url), 201


@bp.route("/config")
def config():
    """Return non-secret capability flags used by the widget."""
    try:
        authenticated = bool(_user())
    except FeedbackError:
        authenticated = False
    return jsonify(
        enabled=authenticated and github.configured(),
        authenticated=authenticated,
        media=authenticated and storage.configured(),
        maxText=MAX_TEXT,
        maxFiles=MAX_FILES,
        maxFileBytes=MAX_FILE_BYTES,
    )


@bp.route("/submit", methods=["POST"])
def submit():
    try:
        return _submit()
    except FeedbackError as exc:
        return _json_error(exc.code, exc.message, exc.status)
    except schema.SCHEMA_ERRORS as exc:
        current_app.logger.warning("Feedback request failed: %s", type(exc).__name__)
        return _json_error("database_unavailable", "Feedback is temporarily unavailable.", 503)


@bp.route("/media/<attachment_id>")
def media(attachment_id: str):
    """Read one private blob; the admin check is repeated for every request."""
    if not admins.is_admin() or not re.fullmatch(r"[0-9a-f-]{36}", attachment_id):
        abort(404)
    try:
        schema.ensure_schema()
        with db.get_engine().connect() as conn:
            row = conn.execute(select(schema.attachments).where(schema.attachments.c.id == attachment_id)).mappings().first()
        if not row or row["status"] != "stored" or row["expires_at"] <= schema.now():
            abort(404)
        payload, content_type = storage.download(row["blob_name"])
    except schema.SCHEMA_ERRORS + storage.STORAGE_ERRORS:
        abort(404)
    response = Response(payload, mimetype=content_type)
    filename = re.sub(r'[\r\n\\/\x00"]', "_", row["original_name"])[:255] or "attachment"
    response.headers["Content-Disposition"] = f'inline; filename="{filename}"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


def init_app(app) -> None:
    app.register_blueprint(bp)

    @app.context_processor
    def _inject_feedback():
        token = None
        if auth.current_user():
            token = session.get("feedback_csrf")
            if not token:
                token = secrets.token_urlsafe(32)
                session["feedback_csrf"] = token
        return {
            "feedback_csrf_token": token,
            "feedback_static_url": lambda name: __import__("flask").url_for("feedback.static", filename=name),
        }
