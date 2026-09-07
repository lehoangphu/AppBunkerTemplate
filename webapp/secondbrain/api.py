"""Second Brain JSON API routes."""
import os
from functools import wraps
from flask import jsonify, request, session, send_file
from sqlalchemy.exc import SQLAlchemyError

from . import bp
from .access import csrf_token, require_access, require_csrf, user_identity
from .repository import Repository, SourceLimitExceeded
from .retrieval import rank_chunks, grounded_answer, ABSTAIN

repo = Repository()
DB_ERRORS = (SQLAlchemyError, OSError, RuntimeError)


def failure(exc):
    return jsonify(error="database_unavailable", message="Second Brain storage is temporarily unavailable."), 503


def db_route(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except DB_ERRORS as exc:
            return failure(exc)
    return wrapped


def body_json():
    return request.get_json(silent=True) or {}


def mutation_guard():
    # Authenticate before CSRF so anonymous callers receive the same 401 contract as reads.
    if not user_identity():
        return jsonify(error="authentication_required", message="Sign in to use Second Brain."), 401
    return require_csrf()


def context(workspace_id, roles=None, write=False):
    return require_access(repo, workspace_id, roles=roles, write=write)


@bp.get("/config")
@db_route
def config():
    identity = user_identity()
    database = bool(os.getenv("DATABASE_URL") or os.getenv("AZURE_POSTGRESQL_CONNECTIONSTRING") or os.getenv("CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING"))
    blob = bool(os.getenv("SECONDBRAIN_BLOB_CONTAINER") and os.getenv("SECONDBRAIN_BLOB_CONNECTION_STRING"))
    return jsonify(enabled=True, signedIn=bool(identity), user=(identity[2] if identity else None), csrfToken=(csrf_token() if identity else None), capabilities={"database": database, "noteIngestion": database, "lexicalSearch": database, "semanticSearch": False, "blobUploads": blob, "ocr": bool(os.getenv("SECONDBRAIN_OCR_ENDPOINT")), "transcription": bool(os.getenv("SECONDBRAIN_TRANSCRIBE_ENDPOINT")), "voice": False}, limits={"maxNoteChars": int(os.getenv("SECONDBRAIN_MAX_NOTE_CHARS", "200000")), "maxSources": int(os.getenv("SECONDBRAIN_MAX_SOURCES", "1000"))})


@bp.get("/workspaces")
@bp.get("/api/workspaces")
@db_route
def workspaces():
    identity = user_identity()
    if not identity:
        return jsonify(error="authentication_required", message="Sign in to use Second Brain."), 401
    return jsonify(workspaces=repo.list_workspaces(identity[0]))


@bp.post("/workspaces")
@bp.post("/api/workspaces")
@db_route
def create_workspace():
    if (guard := mutation_guard()): return guard
    identity = user_identity()
    if not identity: return jsonify(error="authentication_required"), 401
    name = str(body_json().get("name") or "").strip()
    if not 1 <= len(name) <= 200: return jsonify(error="invalid_name", message="Workspace name is required."), 400
    return jsonify(workspace=repo.create_workspace(identity[0], identity[1], name)), 201


@bp.post("/invitations/<token>/accept")
@bp.post("/api/invitations/<token>/accept")
@db_route
def accept_invitation(token):
    if (guard := mutation_guard()): return guard
    identity = user_identity()
    if not identity: return jsonify(error="authentication_required"), 401
    accepted = repo.accept_invitation(identity[0], identity[1], token)
    if not accepted:
        return jsonify(error="invalid_invitation"), 404
    return jsonify(membership=accepted), 200


@bp.get("/workspaces/<workspace_id>/members")
@bp.get("/api/workspaces/<workspace_id>/members")
@db_route
def members(workspace_id):
    ctx, error = context(workspace_id)
    if error: return error
    return jsonify(members=repo.list_members(ctx))


@bp.post("/workspaces/<workspace_id>/invitations")
@bp.post("/api/workspaces/<workspace_id>/invitations")
@db_route
def invite(workspace_id):
    if (guard := mutation_guard()): return guard
    ctx, error = context(workspace_id, roles={"owner"}, write=True)
    if error: return error
    data = body_json(); email = str(data.get("email") or "").strip().lower(); role = str(data.get("role") or "viewer")
    if "@" not in email or role not in {"viewer", "editor"}: return jsonify(error="invalid_invitation"), 400
    return jsonify(invitation=repo.invite(ctx, email, role)), 201


@bp.get("/workspaces/<workspace_id>/sources")
@bp.get("/api/workspaces/<workspace_id>/sources")
@db_route
def sources(workspace_id):
    ctx, error = context(workspace_id)
    if error: return error
    return jsonify(sources=repo.list_sources(ctx))


@bp.post("/workspaces/<workspace_id>/notes")
@bp.post("/api/workspaces/<workspace_id>/notes")
@db_route
def note(workspace_id):
    if (guard := mutation_guard()): return guard
    ctx, error = context(workspace_id, write=True)
    if error: return error
    data = body_json(); title = str(data.get("title") or "Untitled note").strip(); text = str(data.get("text") or "")
    max_chars = int(os.getenv("SECONDBRAIN_MAX_NOTE_CHARS", "200000"))
    if not text.strip(): return jsonify(error="invalid_note", message="Note text is required."), 400
    if len(text) > max_chars: return jsonify(error="note_too_large", message="The note exceeds the configured limit."), 413
    try:
        source = repo.create_note(ctx, title[:500], text, max_sources=int(os.getenv("SECONDBRAIN_MAX_SOURCES", "1000")))
    except SourceLimitExceeded:
        return jsonify(error="source_limit_reached", message="This workspace has reached its source limit."), 409
    return jsonify(source=source), 202


@bp.get("/workspaces/<workspace_id>/sources/<source_id>")
@bp.get("/api/workspaces/<workspace_id>/sources/<source_id>")
@db_route
def source(workspace_id, source_id):
    ctx, error = context(workspace_id)
    if error: return error
    item = repo.get_source(ctx, source_id)
    return jsonify(source=item) if item else (jsonify(error="not_found"), 404)


@bp.delete("/workspaces/<workspace_id>/sources/<source_id>")
@bp.delete("/api/workspaces/<workspace_id>/sources/<source_id>")
@db_route
def delete_source(workspace_id, source_id):
    if (guard := mutation_guard()): return guard
    ctx, error = context(workspace_id, write=True)
    if error: return error
    return ("", 204) if repo.delete_source(ctx, source_id) else (jsonify(error="not_found"), 404)


@bp.get("/workspaces/<workspace_id>/jobs")
@bp.get("/api/workspaces/<workspace_id>/jobs")
@db_route
def jobs(workspace_id):
    ctx, error = context(workspace_id)
    if error: return error
    return jsonify(jobs=repo.jobs(ctx))


@bp.post("/workspaces/<workspace_id>/uploads")
@bp.post("/api/workspaces/<workspace_id>/uploads")
@db_route
def upload(workspace_id):
    if (guard := mutation_guard()): return guard
    ctx, error = context(workspace_id, write=True)
    if error: return error
    return jsonify(error="blob_uploads_disabled", message="File uploads are not configured; create a text note instead."), 503


@bp.route("/workspaces/<workspace_id>/search", methods=["GET", "POST"])
@bp.route("/api/workspaces/<workspace_id>/search", methods=["GET", "POST"])
@db_route
def search(workspace_id):
    ctx, error = context(workspace_id)
    if error: return error
    query = str(body_json().get("query") or request.args.get("q") or "").strip()
    evidence = rank_chunks(query, repo.lexical_rows(ctx), limit=8)
    return jsonify(query=query, results=[{"chunkId": e.chunk_id, "sourceId": e.source_id, "title": e.title, "text": e.text, "score": e.score} for e in evidence], abstained=not evidence)


@bp.post("/workspaces/<workspace_id>/conversations")
@bp.post("/api/workspaces/<workspace_id>/conversations")
@db_route
def conversation(workspace_id):
    if (guard := mutation_guard()): return guard
    ctx, error = context(workspace_id, write=True)
    if error: return error
    return jsonify(conversation=repo.create_conversation(ctx, str(body_json().get("title") or "New conversation")[:300])), 201


@bp.get("/workspaces/<workspace_id>/conversations/<conversation_id>/messages")
@bp.get("/api/workspaces/<workspace_id>/conversations/<conversation_id>/messages")
@db_route
def conversation_messages(workspace_id, conversation_id):
    ctx, error = context(workspace_id)
    if error: return error
    return jsonify(messages=repo.messages(ctx, conversation_id))


@bp.post("/workspaces/<workspace_id>/conversations/<conversation_id>/messages")
@bp.post("/api/workspaces/<workspace_id>/conversations/<conversation_id>/messages")
@db_route
def message(workspace_id, conversation_id):
    if (guard := mutation_guard()): return guard
    ctx, error = context(workspace_id, write=True)
    if error: return error
    query = str(body_json().get("content") or "").strip()
    if not query: return jsonify(error="invalid_message"), 400
    user_message = repo.add_message(ctx, conversation_id, "user", query)
    if not user_message: return jsonify(error="not_found"), 404
    evidence = rank_chunks(query, repo.lexical_rows(ctx), limit=8)
    answer = grounded_answer(query, evidence)
    assistant = repo.add_message(ctx, conversation_id, "assistant", answer["answer"])
    if assistant is None:
        return jsonify(error="not_found"), 404
    repo.save_retrieval(ctx, conversation_id, query, evidence, message_id=assistant["id"])
    return jsonify(message=assistant, grounded=answer), 200


@bp.get("/workspaces/<workspace_id>/export")
@bp.get("/api/workspaces/<workspace_id>/export")
@db_route
def export_workspace(workspace_id):
    ctx, error = context(workspace_id, roles={"owner"})
    if error: return error
    return jsonify(repo.export_workspace(ctx))


@bp.get("/workspaces/<workspace_id>/remember")
@bp.get("/api/workspaces/<workspace_id>/remember")
def remember_help(workspace_id):
    return jsonify(error="method_not_allowed", message="Use POST to create a remembered note."), 405


@bp.post("/workspaces/<workspace_id>/remember")
@bp.post("/api/workspaces/<workspace_id>/remember")
@db_route
def remember(workspace_id):
    if (guard := mutation_guard()): return guard
    ctx, error = context(workspace_id, write=True)
    if error: return error
    data = body_json(); text = str(data.get("text") or "").strip()
    if not text: return jsonify(error="invalid_note"), 400
    try:
        source = repo.create_note(ctx, str(data.get("title") or "Remembered note")[:500], text, max_sources=int(os.getenv("SECONDBRAIN_MAX_SOURCES", "1000")))
    except SourceLimitExceeded:
        return jsonify(error="source_limit_reached", message="This workspace has reached its source limit."), 409
    return jsonify(source=source), 202
