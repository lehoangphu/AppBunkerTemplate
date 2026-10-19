"""The MasterBuilder HTTP contract.

A dashboard (human) and a small JSON API (agents). The API is the point of the app: an agent session
in another window lists ready tasks, **claims one by deleting it**, and works it — and a claim of a
task another agent already took fails with ``404 not_found`` rather than handing the same work out
twice.

Auth is a single optional token. When ``MASTERBUILDER_API_TOKEN`` is set, every ``/api`` route
requires ``Authorization: Bearer <token>`` and answers ``401`` without it; when it is unset the API
is open (dev convenience) and ``/config`` reports ``apiAuth: false``. The dashboard is same-origin
and always allowed to reach the queue, so a set token never locks the human out of their own board —
see :func:`_authorised`.

Every store call can fail three ways — no connection string (``RuntimeError``), a dropped connection
(``OSError``) or a query error (``SQLAlchemyError``) — and all three mean "the queue is simply
unavailable right now", which is a ``503`` and never a 500. ``/`` and ``/health`` stay green
regardless.
"""

from __future__ import annotations

import os

from flask import current_app, jsonify, request, url_for
from sqlalchemy.exc import SQLAlchemyError

from . import agentdoc, llm, mailer, speech, store, worker_store

# get_engine() raises RuntimeError when no connection string is set, which is an ordinary state, not
# a bug — so it is caught alongside the connectivity errors.
RUNTIME_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

TOKEN_ENV = "MASTERBUILDER_API_TOKEN"

def _admin_emails() -> frozenset[str]:
    """Return configured platform admins without embedding an account in the app package."""
    raw = os.environ.get("MASTERBUILDER_ADMIN_EMAILS", "")
    configured = {item.strip().lower() for item in raw.split(",") if item.strip()}
    if configured:
        return frozenset(configured)
    try:
        from registry import GRANDFATHER_OWNER

        return frozenset({GRANDFATHER_OWNER.strip().lower()}) if GRANDFATHER_OWNER.strip() else frozenset()
    except Exception:
        return frozenset()


def api_token() -> str:
    return os.environ.get(TOKEN_ENV, "").strip()


def is_admin(email: str | None) -> bool:
    """True when ``email`` is a platform admin (sees all apps, files tasks for any app)."""
    return bool(email) and email.strip().lower() in _admin_emails()


def _owner_of_app(name: str) -> str | None:
    """The registered owner email of the app called ``name``, or ``None`` if unknown."""
    from registry import SUB_APPS

    for sub in SUB_APPS:
        if sub.name == name:
            return sub.owner or None
    return None


def _error(code: str, message: str, status: int, **extra):
    body = {"error": code, "message": message}
    body.update(extra)
    return jsonify(body), status


def _authorised() -> bool:
    """True when this request may use the API.

    Open when no token is configured. When a token *is* set, a request is authorised if it presents
    the matching bearer token, **or** if it comes from the app's own same-origin dashboard (so the
    human UI keeps working without the operator pasting a token into the browser). The same-origin
    check trusts ``Sec-Fetch-Site: same-origin``, a header the browser sets and page script cannot
    forge cross-site.
    """
    token = api_token()
    if not token:
        return True

    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer ") and header[len("Bearer ") :].strip() == token:
        return True

    # Same-origin dashboard fetches (the human board) are allowed through without the token.
    if request.headers.get("Sec-Fetch-Site") == "same-origin":
        return True

    return False


def _queue_actions_authorised() -> bool | None:
    """Allow queue mutations to normal/admin dashboard users or direct bearer-token operators."""
    if not _authorised():
        return False
    token = api_token()
    header = request.headers.get("Authorization", "")
    if token and header.startswith("Bearer ") and header[len("Bearer ") :].strip() == token:
        return True
    if not _auth_enabled():
        return True
    owner = _current_owner()
    if not owner:
        return False
    identity = _current_identity() or {}
    try:
        account = store.user_status(owner, identity.get("sub"), identity.get("name"))
    except RUNTIME_ERRORS:
        return None
    return account.get("role") in {store.NORMAL_ROLE, store.ADMIN_ROLE}


def _current_owner() -> str | None:
    """The email of the signed-in creator, or ``None`` when nobody is signed in.

    This is read server-side from the shared auth session (never the request body), so a task's
    owner is authoritative: it is whoever is actually signed in when they file the task, and it
    becomes the ``owner`` of the app the task builds.
    """
    try:
        from auth import current_user

        user = current_user()
    except Exception:  # noqa: BLE001 — auth is optional; a missing/failed session just means no owner.
        return None
    if not user:
        return None
    email = user.get("email")
    return email or None


def _current_identity() -> dict | None:
    try:
        from auth import current_user

        user = current_user()
    except Exception:  # noqa: BLE001
        return None
    return user if isinstance(user, dict) else None


def _admin_session() -> str | None:
    """Return the signed-in admin email; bearer-token agents never gain dashboard admin access."""
    email = _current_owner()
    return email if is_admin(email) else None


def _auth_enabled() -> bool:
    """True when Google sign-in is configured, so ownership can actually be enforced.

    When it is not configured, nobody can ever be signed in, so requiring an owner would make the
    app unusable — the ownership check disables only itself and creation stays open.
    """
    try:
        from auth import is_configured

        return bool(is_configured())
    except Exception:  # noqa: BLE001
        return False


def _apps_owned_by(email: str) -> set[str]:
    from registry import SUB_APPS

    clean = email.strip().lower() if email else ""
    return {
        sub.name
        for sub in SUB_APPS
        if (hasattr(sub, "is_admin_or_owner") and sub.is_admin_or_owner(clean))
        or (sub.owner and sub.owner.strip().lower() == clean)
    }


def register_api(bp) -> None:
    @bp.route("/config")
    def config():
        """Non-secret bootstrap the dashboard reads to explain what is available."""
        # Whether anything is actually listening. This is deliberately on the public, tokenless
        # endpoint: the failure it exists to expose is an agent dying while parked, and in that
        # state there is nobody left holding a token to ask on the queue's behalf. It degrades to
        # nulls rather than raising, because /config must answer even with the database down.
        try:
            snapshot = store.queue_snapshot(None)
            queue = {
                "ready": snapshot["ready"],
                "readyModels": snapshot["readyModels"],
                "readyOldestAgeSeconds": snapshot["readyOldestAgeSeconds"],
                "unservedModels": snapshot["unservedModels"],
                "stalled": snapshot["stalled"],
                "managedPaused": snapshot["managedPaused"],
            }
        except RUNTIME_ERRORS:
            queue = {
                "ready": None,
                "readyModels": [],
                "readyOldestAgeSeconds": None,
                "unservedModels": [],
                "stalled": False,
                "managedPaused": None,
            }
        # Which models are still being served, and which have stopped. Every alarm in `queue` above
        # is conditioned on ready work existing, so with an empty queue they are quiet by
        # construction and a dead worker is invisible — which is exactly how two of five scheduled
        # workers stayed dead for days behind a "Queue healthy" watchdog. This is the fleet's own
        # liveness, independent of whether there is anything to do. Tokenless for the same reason as
        # `queue`: the failure it reports is one where nobody is left holding a token.
        try:
            fleet = store.fleet_snapshot()
        except RUNTIME_ERRORS:
            # Degrade to "nothing known" rather than "nothing dormant" — a database outage must not
            # be able to read as a healthy fleet.
            fleet = {"live": [], "dormant": [], "dormantAfterSeconds": None}
        identity = _current_identity()
        account = None
        if identity and identity.get("email"):
            try:
                account = store.user_status(
                    identity["email"], identity.get("sub"), identity.get("name")
                )
            except RUNTIME_ERRORS:
                account = None
        return jsonify(
            apiAuth=bool(api_token()),
            persists=_db_configured(),
            talkToEdit=speech.is_enabled() and llm.is_enabled(),
            # Speech runs on a pool too (primary + backup), for the same reason as the two below:
            # a recogniser that quietly moved to the backup still works, so a dead primary is
            # invisible without this. No probe is made here — it is what the pool has learned.
            speechResources=speech.resources_status(),
            # Whether a failover copy of the text model is configured. Surfaced so an operator can
            # tell "the formatter is running on its backup" from "the formatter is fine" — the two
            # look identical from the outside, and the first one means a resource needs attention.
            aiBackup=llm.has_backup(),
            # The owner notification (docs/agent.md §6) is sent by this app, over a pool of ACS
            # resources that prefers the primary and falls back to the backup on its own. The same
            # argument as aiBackup applies, only harder: a send that quietly moved to the backup
            # still arrives, so nothing at all would betray a primary that has been dead for weeks.
            # `emailResources` is what the pool has learned from real sends — no probe is made here.
            email=mailer.is_configured(),
            emailBackup=mailer.has_backup(),
            emailResources=mailer.resource_status(),
            agentHeartbeatTimeoutSeconds=store.HEARTBEAT_TIMEOUT_SECONDS,
            # The version stamped in docs/agent.md. A parked agent re-checks this and re-reads its
            # instructions when the number moves. Published here (outside /api, no token) so the
            # check costs nothing and works even for an agent whose token is misconfigured.
            agentDocVersion=agentdoc.version(),
            agentDocUrl=url_for("masterbuilder.docs_named", name="agent.md", _external=True),
            workerProtocolVersion=worker_store.PROTOCOL_VERSION,
            workerInstructionsUrl=url_for("masterbuilder.docs_named", name="execute.md", _external=True),
            # How a worker is expected to keep a claimed task alive: ping this often, and a task
            # silent for longer than the timeout is requeued for someone else.
            taskHeartbeatIntervalSeconds=store.TASK_HEARTBEAT_INTERVAL_SECONDS,
            taskStaleTimeoutSeconds=store.task_stale_timeout_seconds(),
            # Long poll: how long an agent may park on /wait, and how many may park at once.
            waitMaxSeconds=store.WAIT_MAX_SECONDS,
            waitDefaultSeconds=store.WAIT_DEFAULT_SECONDS,
            maxWaiters=store.MAX_WAITERS,
            waiting=store.waiting_count(),
            # What the Task builder may attach to a task. Published so the browser enforces the
            # same limits the server does, and reports them in its own words instead of letting a
            # user upload a 40 MB file only to be told 400 after the upload.
            maxFiles=store.MAX_FILES,
            maxFileBytes=store.MAX_FILE_BYTES,
            maxTotalFileBytes=store.MAX_TOTAL_FILE_BYTES,
            queue=queue,
            fleet=fleet,
            account=account,
            admin=bool(_admin_session()),
        )

    @bp.route("/api/account", methods=["GET"])
    def account():
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        identity = _current_identity()
        if not _auth_enabled() or not identity or not identity.get("email"):
            return jsonify(authenticated=False, account=None)
        try:
            result = store.user_status(
                identity["email"], identity.get("sub"), identity.get("name")
            )
        except RUNTIME_ERRORS:
            return _error("unavailable", "Account information is unavailable.", 503)
        return jsonify(authenticated=True, account=result)

    @bp.route("/api/upgrade-requests", methods=["POST"])
    def upgrade_request():
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        if not _auth_enabled():
            return _error("unavailable", "Google sign-in is not configured.", 503)
        identity = _current_identity()
        email = (identity or {}).get("email")
        if not email:
            return _error("forbidden", "Sign in to request an upgrade.", 403)
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        message = data.get("message", "")
        if not isinstance(message, str) or len(message) > 2000:
            return _error("invalid_request", "'message' must be at most 2000 characters.", 400)
        try:
            result = store.submit_upgrade_request(email, message)
        except RUNTIME_ERRORS:
            return _error("unavailable", "Account information is unavailable.", 503)
        return jsonify(result), 201 if result.get("created") else 200

    @bp.route("/api/admin/users", methods=["GET"])
    def admin_users():
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        admin = _admin_session()
        if not admin:
            return _error("forbidden", "Administrator access is required.", 403)
        try:
            return jsonify(store.list_users())
        except RUNTIME_ERRORS:
            return _error("unavailable", "User administration is unavailable.", 503)

    @bp.route("/api/admin/upgrade-requests/<request_id>/approve", methods=["POST"])
    def approve_upgrade(request_id):
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        admin = _admin_session()
        if not admin:
            return _error("forbidden", "Administrator access is required.", 403)
        if not request_id or len(request_id) > 64:
            return _error("invalid_request", "A valid request id is required.", 400)
        try:
            result = store.approve_upgrade_request(request_id, admin)
        except RUNTIME_ERRORS:
            return _error("unavailable", "User administration is unavailable.", 503)
        if result is None:
            return _error("not_found", "No such upgrade request.", 404, requestId=request_id)
        return jsonify(result)

    @bp.route("/api/agents", methods=["GET"])
    def list_agents():
        """List registrations and the currently available model choices for the Task builder."""
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        try:
            return jsonify(store.list_agents())
        except RUNTIME_ERRORS:
            return _error("unavailable", "The agent directory is unavailable.", 503)

    @bp.route("/api/agents/register", methods=["POST"])
    def register_agent():
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        agent_id = data.get("agentId", data.get("id"))
        name = data.get("name")
        model = data.get("model")
        if not isinstance(agent_id, str) or not agent_id.strip() or len(agent_id.strip()) > 128:
            return _error("invalid_request", "'agentId' must be a non-empty string of at most 128 characters.", 400)
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 200:
            return _error("invalid_request", "'name' must be a non-empty string of at most 200 characters.", 400)
        if not isinstance(model, str) or not model.strip() or len(model.strip()) > 200:
            return _error("invalid_request", "'model' must be a non-empty string of at most 200 characters.", 400)
        available = data.get("available", True)
        if not isinstance(available, bool):
            return _error("invalid_request", "'available' must be a boolean.", 400)
        try:
            agent = store.register_agent(agent_id.strip(), name.strip(), model.strip(), available)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The agent directory is unavailable.", 503)
        return jsonify(agent=agent), 200

    @bp.route("/api/agents/heartbeat", methods=["POST"])
    def heartbeat_agent_body():
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        agent_id = data.get("agentId", data.get("id"))
        if not isinstance(agent_id, str) or not agent_id.strip() or len(agent_id.strip()) > 128:
            return _error("invalid_request", "'agentId' must be a non-empty string of at most 128 characters.", 400)
        try:
            model = data.get("model")
            name = data.get("name")
            if model is not None and (not isinstance(model, str) or not model.strip() or len(model.strip()) > 200):
                return _error("invalid_request", "'model' must be a non-empty string of at most 200 characters.", 400)
            if name is not None and (not isinstance(name, str) or not name.strip() or len(name.strip()) > 200):
                return _error("invalid_request", "'name' must be a non-empty string of at most 200 characters.", 400)
            available = data.get("available")
            if available is not None and not isinstance(available, bool):
                return _error("invalid_request", "'available' must be a boolean.", 400)
            agent = store.heartbeat_agent(
                agent_id.strip(),
                available=available,
                name=name.strip() if isinstance(name, str) else None,
                model=model.strip() if isinstance(model, str) else None,
            )
        except RUNTIME_ERRORS:
            return _error("unavailable", "The agent directory is unavailable.", 503)
        if agent is None:
            return _error("not_found", "No such registered agent.", 404, agentId=agent_id.strip())
        return jsonify(agent=agent)

    @bp.route("/api/agents/<agent_id>/heartbeat", methods=["POST"])
    def heartbeat_agent_path(agent_id):
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        data["agentId"] = agent_id
        try:
            available = data.get("available")
            model = data.get("model")
            name = data.get("name")
            if available is not None and not isinstance(available, bool):
                return _error("invalid_request", "'available' must be a boolean.", 400)
            if model is not None and (not isinstance(model, str) or not model.strip() or len(model.strip()) > 200):
                return _error("invalid_request", "'model' must be a non-empty string of at most 200 characters.", 400)
            if name is not None and (not isinstance(name, str) or not name.strip() or len(name.strip()) > 200):
                return _error("invalid_request", "'name' must be a non-empty string of at most 200 characters.", 400)
            agent = store.heartbeat_agent(
                agent_id, available=available,
                name=name.strip() if isinstance(name, str) else None,
                model=model.strip() if isinstance(model, str) else None,
            )
        except RUNTIME_ERRORS:
            return _error("unavailable", "The agent directory is unavailable.", 503)
        if agent is None:
            return _error("not_found", "No such registered agent.", 404, agentId=agent_id)
        return jsonify(agent=agent)

    # ------------------------------------------------------------------ Talk to edit
    # The Task builder can dictate an instruction: the browser recognises speech with a short-lived
    # Azure Speech token, then posts the transcript here for luna to shape into a task instruction.
    # Both halves are same-origin dashboard fetches, so ``_authorised`` lets them through without a
    # bearer token; they still 401 for a tokenless cross-origin caller.

    @bp.route("/speech/token", methods=["POST"])
    def speech_token():
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        if not speech.is_enabled():
            return _error("unavailable", "Speech is not configured on the server.", 503)
        try:
            token, region = speech.mint_token()
        except speech.SpeechError as exc:
            return _error("unavailable", str(exc), 502)
        return jsonify(token=token, region=region)

    @bp.route("/api/format", methods=["POST"])
    def format_instruction():
        """Turn a dictated transcript into a polished task instruction with the LLM.

        Body: ``{ "transcript": "...", "existing": "...", "language": "vi"|"en" }``. When ``existing``
        is present the model builds on top of it (the current instruction is context); otherwise it
        summarises the transcript into a fresh instruction. ``language`` (optional) is the dominant
        language the browser detected in the dictation, so a Vietnamese dictation yields a Vietnamese
        instruction; anything else defaults to English.
        """
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        if not llm.is_enabled():
            return _error("unavailable", "The instruction formatter is not configured.", 503)

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)

        transcript = data.get("transcript", "")
        existing = data.get("existing", "")
        language = data.get("language", "")
        if not isinstance(transcript, str) or not transcript.strip():
            return _error("invalid_request", "A non-empty 'transcript' is required.", 400)
        if existing is not None and not isinstance(existing, str):
            return _error("invalid_request", "'existing' must be a string.", 400)
        if language is not None and not isinstance(language, str):
            return _error("invalid_request", "'language' must be a string.", 400)

        try:
            instruction = llm.format_instruction(transcript, existing or "", language or "")
        except llm.LLMError as exc:
            return _error("unavailable", str(exc), 502)
        return jsonify(instruction=instruction)

    @bp.route("/api/tasks", methods=["GET"])
    def list_tasks():
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        limit = request.args.get("limit", default=50, type=int) or 50
        status = request.args.get("status", default="ready", type=str) or "ready"
        try:
            model = _model_from_request()
            items = store.list_tasks(limit=limit, status=status, model=model)
        except ValueError as exc:
            return _error("invalid_request", str(exc), 400)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        return jsonify(tasks=items, count=len(items))

    @bp.route("/api/board", methods=["GET"])
    def board():
        """Everything the dashboard's Queue view needs in one call: the count in each lifecycle
        state, plus a page of the pending, running and completed tables (newest first)."""
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        per_page = request.args.get("perPage", default=5, type=int) or 5

        def page_of(name: str) -> int:
            return request.args.get(name, default=1, type=int) or 1

        try:
            data = {
                "counts": store.counts(),
                "pending": store.page_tasks(store.READY, page_of("pendingPage"), per_page),
                "running": store.page_tasks(store.RUNNING, page_of("runningPage"), per_page),
                "completed": store.page_tasks(store.DONE, page_of("completedPage"), per_page),
                # Whether anything is listening. Carried on the call the dashboard already makes
                # every 5 seconds, so a stranded queue turns into a visible banner rather than a
                # table of pending rows that looks completely normal.
                "queue": store.queue_snapshot(None),
                "waiting": store.waiting_count(),
                # Email resource health, carried on the same 5-second poll for the same reason as
                # `queue`: a failover is invisible from the outside because the mail still goes out,
                # so the only way a dead primary becomes visible is if something says so unprompted.
                # It makes no network call — it is what the pool learned from the sends it did.
                "email": _email_health(),
            }
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        return jsonify(data)

    @bp.route("/api/stats", methods=["GET"])
    def stats():
        """Aggregated statistics for the Stat tab: overall usage plus breakdowns by app, user, day
        and week. Read-only; degrades to 503 exactly like the board when the database is down."""
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        try:
            data = store.stats()
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        return jsonify(data)

    @bp.route("/api/tasks", methods=["POST"])
    def create_task():
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)

        title = data.get("title", "")
        if not isinstance(title, str) or not title.strip():
            return _error("invalid_request", "A non-empty 'title' is required.", 400)

        payload = data.get("payload", {})
        if payload is not None and not isinstance(payload, dict):
            return _error("invalid_request", "'payload' must be a JSON object.", 400)

        payload = dict(payload or {})
        requested_model = data.get("model")
        if requested_model is not None and "model" in payload and payload.get("model") != requested_model:
            return _error("invalid_request", "'model' conflicts with 'payload.model'.", 400)
        if requested_model is not None:
            payload["model"] = requested_model
        try:
            task_model = _model_from_request(payload)
        except ValueError as exc:
            return _error("invalid_request", str(exc), 400)
        if task_model is not None:
            payload["model"] = task_model
        elif "model" in payload:
            # Empty/null model is the explicit any-model choice; do not store a misleading empty
            # routing key in either the JSON payload or the denormalised column.
            payload.pop("model", None)

        # Owner enforcement. When Google sign-in is configured, a task must have a matching owner:
        #   * nobody signed in            -> 403, there is no owner to attribute the task to;
        #   * an existing registry app    -> the signed-in user must own it, else 403 (you cannot
        #                                    file work against someone else's app);
        #   * a brand-new app (createApp) -> allowed, and the signer becomes its owner.
        # The owner is read from the session, never the body, so it cannot be spoofed. When sign-in
        # is not configured at all, ownership cannot be enforced, so creation stays open.
        identity = _current_identity()
        owner = (identity or {}).get("email") or _current_owner()
        if _auth_enabled():
            if not owner:
                return _error("forbidden", "Sign in to add a task.", 403)
            target_app = payload.get("app")
            is_new_app = bool(payload.get("createApp"))
            if is_admin(owner):
                # Admins may file work against any app. For an existing app, attribute the task to
                # that app's real owner (so the owner is notified/credited); for a brand-new app or
                # an unknown one, the admin becomes the owner.
                if not is_new_app:
                    payload["owner"] = _owner_of_app(target_app) or owner
                else:
                    payload["owner"] = owner
            else:
                if not is_new_app and target_app not in _apps_owned_by(owner):
                    return _error(
                        "forbidden",
                        "You can only add tasks for apps you own.",
                        403,
                        app=target_app,
                    )
                payload["owner"] = owner
        elif owner:
            # Sign-in unconfigured but a session somehow exists — still record the owner if present.
            payload["owner"] = owner

        priority = data.get("priority", 0)
        if not isinstance(priority, int) or isinstance(priority, bool):
            return _error("invalid_request", "'priority' must be an integer.", 400)

        # Auto-generate a short task title from the instruction so every table in the Queue tab can
        # represent a task at a glance. luna summarises it into a <10 word line; if it is
        # unconfigured or fails, a plain-text fallback derives one from the instruction, so this
        # never blocks task creation (the capability disables only itself).
        instruction = payload.get("instruction")
        if isinstance(instruction, str) and instruction.strip():
            payload["taskTitle"] = llm.generate_title(instruction)

        # Optional files attached alongside the description — pictures, an mp3, a PDF, anything.
        # Validated and normalised here (bad input is a 400, never a 500); stored in the child
        # table, not the payload, so the queue's list/board/claim responses stay small and only the
        # retrieval endpoint returns the blobs. `pictures` is the older name for the same field and
        # is still accepted, so a client written before this stays working.
        try:
            attachments = store.normalise_files(
                data["files"] if "files" in data else data.get("pictures")
            )
        except store.FileError as exc:
            return _error("invalid_request", str(exc), 400)

        try:
            task = store.add_task(
                title=title.strip(),
                payload=payload,
                priority=priority,
                files=attachments,
                owner_email=owner if _auth_enabled() else None,
                owner_sub=(identity or {}).get("sub"),
                owner_name=(identity or {}).get("name"),
            )
        except store.DemoLimitError as exc:
            return _error(
                "upgrade_required",
                str(exc),
                403,
                account=exc.account,
            )
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        return jsonify(task), 201

    @bp.route("/api/tasks/bulk", methods=["POST"])
    def bulk_update_tasks():
        """Apply a dashboard action to several tasks atomically."""
        queue_auth = _queue_actions_authorised()
        if queue_auth is None:
            return _error("unavailable", "Account information is unavailable.", 503)
        if not queue_auth:
            return _error("forbidden", "Queue actions require a signed-in dashboard user.", 403)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        action = data.get("action")
        task_ids = data.get("taskIds")
        if action not in {"requeue", "complete", "remove"}:
            return _error("invalid_request", "'action' must be 'requeue', 'complete', or 'remove'.", 400)
        if not isinstance(task_ids, list) or not task_ids:
            return _error("invalid_request", "'taskIds' must be a non-empty array.", 400)
        if len(task_ids) > 200:
            return _error("invalid_request", "'taskIds' must contain at most 200 items.", 400)
        if any(not isinstance(task_id, str) or not task_id.strip() for task_id in task_ids):
            return _error("invalid_request", "Every task id must be a non-empty string.", 400)
        task_ids = list(dict.fromkeys(task_id.strip() for task_id in task_ids))
        try:
            tasks = store.bulk_update_tasks(task_ids, action)
        except ValueError as exc:
            return _error("invalid_request", str(exc), 400)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        return jsonify(action=action, count=len(tasks), tasks=tasks)

    # ------------------------------------------------------------------ The agent's one call
    #
    # `/wait` exists so a worker's whole contract is a single idempotent call it can repeat forever.
    # It registers (upsert), proves liveness, refreshes any task it already holds, and blocks until
    # work arrives — then hands back a task. Everything a previous agent had to orchestrate from a
    # background process is now the server's job, which is the point: a background poller that dies
    # takes the agent offline *silently*, whereas a blocking call that fails returns, and the agent
    # is holding the answer.
    #
    # It always answers 200 with a body. There is no status code here that an agent can mistake for
    # "nothing to do" — an empty answer names its own reason.

    @bp.route("/api/agents/<agent_id>/wait", methods=["POST"])
    def wait_for_work(agent_id):
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        if not agent_id or len(agent_id) > 128:
            return _error("invalid_request", "'agentId' must be at most 128 characters.", 400)

        name = data.get("name")
        model = data.get("model")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 200:
            return _error("invalid_request", "'name' must be a non-empty string of at most 200 characters.", 400)
        if not isinstance(model, str) or not model.strip() or len(model.strip()) > 200:
            return _error("invalid_request", "'model' must be a non-empty string of at most 200 characters.", 400)

        wait = data.get("waitSeconds", store.WAIT_DEFAULT_SECONDS)
        if isinstance(wait, bool) or not isinstance(wait, (int, float)):
            return _error("invalid_request", "'waitSeconds' must be a number.", 400)
        # Clamped rather than rejected: an agent asking to wait an hour wants to wait as long as it
        # can, and the ceiling is infrastructure (Azure drops an idle connection at ~230s), not a
        # preference worth arguing with. It loops instead, and the response says what it got.
        wait = max(0.0, min(float(wait), store.WAIT_MAX_SECONDS))

        try:
            # Upsert first, so the registration exists before anything depends on it and a forgotten
            # agent heals itself simply by asking for work.
            agent = store.register_agent(agent_id, name.strip(), model.strip(), True)
            store.heartbeat_agent_tasks(agent_id)
            task, reason = store.wait_for_task(
                model=model.strip(), agent_id=agent_id, wait_seconds=wait
            )
            snapshot = store.queue_snapshot(model.strip())
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)

        body = {
            "agent": agent,
            "task": task,
            "taskId": task["taskId"] if task else None,
            "reason": reason,
            "waitedSeconds": round(wait, 3) if reason == "timeout" else None,
            "waiting": store.waiting_count(),
            "heartbeatEverySeconds": store.TASK_HEARTBEAT_INTERVAL_SECONDS,
            "taskStaleTimeoutSeconds": store.task_stale_timeout_seconds(),
            # Carried on every answer so a parked agent learns its instructions changed without an
            # extra request — the hourly check is the guarantee, this makes it usually free.
            "agentDocVersion": agentdoc.version(),
            **snapshot,
        }
        # The one diagnosis worth making loudly: work is queued that this agent cannot claim. It is
        # always a model mismatch, it is invisible from the client, and it looks exactly like an
        # idle queue — which is how a full queue once sat untouched while the agent reported no work.
        if task is None and snapshot["ready"] > snapshot["claimable"]:
            age = snapshot.get("readyOldestAgeSeconds")
            waited = f" Oldest ready task has waited {int(age) // 60} min." if age else ""
            body["warning"] = (
                f"{snapshot['ready'] - snapshot['claimable']} ready task(s) target a different "
                f"model and cannot be claimed by '{model.strip()}'. Ready models: "
                f"{', '.join(snapshot['readyModels']) or 'none'}.{waited}"
            )
            if snapshot["unservedModels"]:
                body["warning"] += (
                    " No live agent is registered for: "
                    f"{', '.join(snapshot['unservedModels'])} — that work is stranded."
                )
        return jsonify(body), 200

    @bp.route("/api/agents/<agent_id>/queue", methods=["GET"])
    def agent_queue(agent_id):
        """What this agent could claim right now, without claiming anything.

        The read-only half of ``/wait``: it answers "is the queue empty, or is it just empty *for
        me*" without side effects, which is what you want when something looks wrong and you do not
        want to consume a task to find out.
        """
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        try:
            model = store.agent_model(agent_id)
            if model is None:
                return _error("not_found", "No such registered agent.", 404, agentId=agent_id)
            snapshot = store.queue_snapshot(model)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        return jsonify(agentId=agent_id, model=model, waiting=store.waiting_count(), **snapshot)

    @bp.route("/api/tasks/claim", methods=["POST"])
    def claim_next():
        """Atomic 'give me the next task' — the server picks and removes one in a single statement."""
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        data = request.get_json(silent=True)
        try:
            model = _claim_model(data)
            agent_id = _claim_agent_id(data)
        except ValueError as exc:
            return _error("invalid_request", str(exc), 400)
        except LookupError as exc:
            return _error("not_found", str(exc), 404)
        except PermissionError as exc:
            return _error("forbidden", str(exc), 403)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The agent directory is unavailable.", 503)
        # Optional long poll on the legacy endpoint too, so an existing client gets instant dispatch
        # by adding one field rather than moving to /wait.
        wait = (data or {}).get("waitSeconds") if isinstance(data, dict) else None
        if wait is None:
            wait = request.args.get("waitSeconds", type=float)
        try:
            if wait is None:
                task = store.claim_next(model=model, agent_id=agent_id)
            else:
                wait = max(0.0, min(float(wait), store.WAIT_MAX_SECONDS))
                task, _ = store.wait_for_task(model=model, agent_id=agent_id, wait_seconds=wait)
        except (TypeError, ValueError):
            return _error("invalid_request", "'waitSeconds' must be a number.", 400)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        if task is None:
            return ("", 204)
        return jsonify(taskId=task["taskId"], task=task)

    @bp.route("/api/tasks/<task_id>", methods=["GET"])
    def inspect_task(task_id):
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        try:
            task = store.get_task(task_id)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        if task is None:
            return _error("not_found", "No such task.", 404, taskId=task_id)
        return jsonify(taskId=task_id, task=task)

    @bp.route("/api/tasks/<task_id>", methods=["DELETE"])
    def claim_task(task_id):
        """Claim by id — moves the task from ready to running. Returns it, or 404 if another agent
        already claimed it (it is no longer ready)."""
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        data = request.get_json(silent=True)
        try:
            model = _claim_model(data)
            agent_id = _claim_agent_id(data)
        except ValueError as exc:
            return _error("invalid_request", str(exc), 400)
        except LookupError as exc:
            return _error("not_found", str(exc), 404)
        except PermissionError as exc:
            return _error("forbidden", str(exc), 403)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The agent directory is unavailable.", 503)
        try:
            task = store.claim_by_id(task_id, model=model, agent_id=agent_id)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        if task is None:
            return _error("not_found", "That task is already claimed or gone.", 404, taskId=task_id)
        return jsonify(taskId=task_id, task=task)

    @bp.route("/api/tasks/<task_id>/heartbeat", methods=["POST"])
    def heartbeat_task(task_id):
        """Keep a claimed task alive — "I am still working this".

        A worker calls this every ``taskHeartbeatIntervalSeconds`` (10 minutes) while it holds a
        running task. A task that goes ``taskStaleTimeoutSeconds`` (30 minutes) without one is
        assumed abandoned and swept back to the pending queue for another agent, so a dead agent no
        longer parks work in ``running`` forever.

        Body (optional): ``{"agentId": "..."}`` — recorded on the task, which also lets the agent's
        own ``/api/agents/<id>/heartbeat`` keep it alive from then on.

        A ``404`` means the task is not running any more (already completed, or already requeued
        because this worker went quiet): stop working it.
        """
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        agent_id = data.get("agentId", data.get("id"))
        if agent_id is None:
            agent_id = request.headers.get("X-MasterBuilder-Agent-ID")
        if agent_id is not None and (
            not isinstance(agent_id, str) or not agent_id.strip() or len(agent_id.strip()) > 128
        ):
            return _error(
                "invalid_request",
                "'agentId' must be a non-empty string of at most 128 characters.",
                400,
            )
        try:
            task = store.heartbeat_task(task_id, agent_id.strip() if agent_id else None)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        if task is None:
            return _error(
                "not_found",
                "That task is not running (completed, never claimed, or requeued as stale).",
                404,
                taskId=task_id,
            )
        return jsonify(taskId=task_id, task=task)

    @bp.route("/api/tasks/reclaim-stale", methods=["POST"])
    def reclaim_stale():
        """Requeue every running task whose agent has gone silent, now.

        The same sweep runs automatically off ordinary queue traffic; this is the explicit lever for
        an operator or a starting worker that wants abandoned work back in the queue immediately.
        Optional body ``{"timeoutSeconds": <n>}`` overrides how much silence counts as dead (never
        below one heartbeat interval, so a healthy worker cannot be reclaimed between its pings).
        """
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        timeout = data.get("timeoutSeconds")
        if timeout is not None:
            if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
                return _error("invalid_request", "'timeoutSeconds' must be a number.", 400)
            if timeout < store.TASK_HEARTBEAT_INTERVAL_SECONDS:
                return _error(
                    "invalid_request",
                    "'timeoutSeconds' must be at least "
                    f"{store.TASK_HEARTBEAT_INTERVAL_SECONDS} seconds.",
                    400,
                )
            timeout = int(timeout)
        try:
            reclaimed = store.reclaim_stale_tasks(timeout_seconds=timeout)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        return jsonify(
            reclaimed=reclaimed,
            count=len(reclaimed),
            timeoutSeconds=timeout or store.task_stale_timeout_seconds(),
        )

    @bp.route("/api/tasks/<task_id>/complete", methods=["POST"])
    def complete_task(task_id):
        """Finish a running task — moves it from running to done.

        Optionally accepts ``{"creditsUsed": <number>, "tokensUsed": <integer>}``: the Azure AI credit spend and
        total LLM token count the worker
        measured for this task (1 credit = 1 cent). It is optional so an existing worker that sends
        no body keeps working unchanged; when reported it becomes the task's real cost on the Stat
        tab instead of the runtime estimate. A worker may also send ``{"model": "..."}``, or identify
        itself with ``agentId``/``X-MasterBuilder-Agent-ID`` so the exact registered model used to
        finish the task is recorded even when the task was originally queued as "any model".

        It also accepts ``{"report": "..."}`` — the worker's account of what it did, the same text
        it emails the owner. Storing it is what lets the dashboard show that account to someone who
        would rather not open their inbox; until it was stored, the email was the only copy.
        """
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)

        credits_used = None
        tokens_used = None
        data = request.get_json(silent=True)
        completed_model = None
        if data is not None and not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        if isinstance(data, dict) and data.get("creditsUsed") is not None:
            raw = data.get("creditsUsed")
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                return _error("invalid_request", "'creditsUsed' must be a number.", 400)
            if raw < 0:
                return _error("invalid_request", "'creditsUsed' must not be negative.", 400)
            credits_used = float(raw)
        if isinstance(data, dict) and data.get("tokensUsed") is not None:
            raw_tokens = data.get("tokensUsed")
            if isinstance(raw_tokens, bool) or not isinstance(raw_tokens, int):
                return _error("invalid_request", "'tokensUsed' must be an integer.", 400)
            if raw_tokens < 0:
                return _error("invalid_request", "'tokensUsed' must not be negative.", 400)
            tokens_used = raw_tokens
        report = None
        if isinstance(data, dict) and data.get("report") is not None:
            raw_report = data.get("report")
            if not isinstance(raw_report, str):
                return _error("invalid_request", "'report' must be a string.", 400)
            report = raw_report
        try:
            completed_model = _claim_model(data)
        except ValueError as exc:
            return _error("invalid_request", str(exc), 400)
        except LookupError as exc:
            return _error("not_found", str(exc), 404)
        except PermissionError as exc:
            return _error("forbidden", str(exc), 403)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The agent directory is unavailable.", 503)

        try:
            task = store.complete_task(
                task_id,
                credits_used=credits_used,
                tokens_used=tokens_used,
                completed_model=completed_model,
                report=report,
            )
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        if task is None:
            return _error(
                "not_found",
                "That task is not running (already completed, gone, or requeued as stale).",
                404,
                taskId=task_id,
            )
        return jsonify(taskId=task_id, task=task)

    @bp.route("/api/tasks/<task_id>/notify", methods=["POST"])
    def notify_owner(task_id):
        """Email the task's owner the worker's report — through the ACS pool, primary first.

        ``docs/agent.md`` §6 has always required the worker to email the owner when a task finishes.
        It used to do that with the machine's ``send-email`` skill, which knows one ACS resource and
        has no idea a backup exists: when that resource was unhealthy the notification simply did
        not happen, and because it is the last step of a task, nothing noticed.

        So the send lives here now. :mod:`mailer` puts it on :mod:`acs_pool`, which tries the
        resources in declared order on **every** send — the primary is preferred whenever it is
        working, and a failure is remembered for a minute rather than paid for by every subsequent
        caller. The response says which resource actually took the message, so a failover is
        reported rather than being invisible.

        Body: ``{"report": "...", "subject": "...", "to": "...", "agentId": "..."}``. Only ``report``
        is required — the recipient defaults to the task's ``payload.owner``, which is the account
        that filed it, and the subject to the task's title.

        The reply is deliberately worded ``status: "accepted"``: ACS taking a message is not a
        statement that anyone received it (§6.1). ``messageId`` is the handle that can be traced
        later in Log Analytics, where it appears as ``CorrelationId``.
        """
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)

        try:
            if worker_store.is_managed(task_id):
                return _error("claim_conflict", "Use the fenced managed-worker notification endpoint.", 409)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)

        data = request.get_json(silent=True)
        if data is not None and not isinstance(data, dict):
            return _error("invalid_request", "A JSON object body is required.", 400)
        data = data or {}

        report = data.get("report")
        if not isinstance(report, str) or not report.strip():
            return _error("invalid_request", "'report' must be a non-empty string.", 400)
        for field in ("subject", "to"):
            if data.get(field) is not None and not isinstance(data.get(field), str):
                return _error("invalid_request", f"'{field}' must be a string.", 400)

        try:
            task = store.task_report(task_id)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        if task is None:
            return _error("not_found", "No such task.", 404, taskId=task_id)

        recipient = (data.get("to") or task.get("owner") or "").strip()
        if not recipient:
            # The one failure the worker must not paper over by inventing an address: agent.md tells
            # it to say so in its completion report instead.
            return _error(
                "no_recipient",
                "That task has no owner, and no 'to' address was given.",
                400,
                taskId=task_id,
            )

        subject = (data.get("subject") or "").strip() or _default_subject(task)

        # Checked before entering the pool so an unconfigured deployment is reported as "the
        # capability is off", never as "both resources failed" — the worker's fallback differs.
        if not mailer.is_configured():
            return _error(
                "email_unavailable",
                "No ACS email resource is configured for this deployment.",
                503,
                taskId=task_id,
                email=_email_health(),
            )

        try:
            notification_stamp = worker_store.reserve_legacy_notification(task_id)
        except worker_store.ConflictError as exc:
            return _error("claim_conflict", str(exc), 409)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        try:
            message_id, resource = mailer.send(recipient, subject, report)
        except mailer.MAIL_ERRORS as exc:
            # Every configured resource has now been tried and none of them answered. That is an
            # upstream outage, not a bad request and not an unconfigured app, so it gets its own
            # status and names the resources it tried — the worker is expected to report that the
            # mail did not go out rather than quietly claim it did.
            return _error(
                "email_failed",
                f"Every configured ACS email resource failed: {type(exc).__name__}: {exc}"[:500],
                502,
                taskId=task_id,
                to=recipient,
                email=_email_health(),
            )
        finally:
            try:
                worker_store.finish_legacy_notification(task_id, notification_stamp)
            except RUNTIME_ERRORS:
                # Keeping the reservation is safer than inviting a duplicate send.
                current_app.logger.warning("Could not clear owner-notification reservation for %s", task_id)

        return jsonify(
            taskId=task_id,
            to=recipient,
            subject=subject,
            # "accepted", never "sent" or "delivered": ACS has taken the message, and that is all
            # this call can honestly claim. See docs/agent.md §6.1.
            status="accepted",
            messageId=message_id,
            resource=resource.name,
            role=resource.role,
            failedOver=resource.role != "primary",
            email=_email_health(),
        )

    @bp.route("/api/tasks/<task_id>/report", methods=["GET"])
    def task_report(task_id):
        """The worker's completion report for one task.

        Its own endpoint rather than reusing ``GET /api/tasks/{id}``, because that hydrates every
        attached picture as a base64 data URL — megabytes of image to read a page of prose. This
        returns just the report and the few fields needed to head it.

        ``report`` is ``null`` when the task has none: completed before reports existed, or finished
        by a worker that did not send one. That is a normal state the UI explains, not an error.
        """
        if not _authorised():
            return _error("unauthorized", "A valid bearer token is required.", 401)
        try:
            report = store.task_report(task_id)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The task queue is unavailable.", 503)
        if report is None:
            return _error("not_found", "No such task.", 404, taskId=task_id)
        return jsonify(report)


def _email_health() -> dict:
    """A compact view of the email pool for the dashboard and for error bodies.

    ``degraded`` is the field that matters: it is true while any configured resource is inside its
    cooldown, which is the only outward sign that a send failed over. ``serving`` names the resource
    the next send would land on, and is **null when every resource has failed** — a send is still
    attempted then, but nothing is known to be working, and naming a resource there would point the
    reader at a dead one. Neither makes a network call — this reports what real sends have already
    taught the pool, so asking is free and can sit on a 5-second poll.
    """
    resources = mailer.resource_status()
    return {
        "configured": bool(resources),
        "backup": len(resources) > 1,
        "degraded": any(not resource["healthy"] for resource in resources),
        "serving": mailer.healthy_name(),
        "resources": resources,
    }


def _default_subject(task: dict) -> str:
    """The subject line for an owner notification when the worker did not supply one."""
    app = (task.get("app") or "").strip()
    title = (task.get("title") or "").strip()
    label = title if title and title != app else app
    if app and label and label != app:
        label = f"{app} — {label}"
    return f"MasterBuilder: {label or 'task'} complete"


def _db_configured() -> bool:
    import db

    return db.is_configured()


def _model_from_request(data=None) -> str | None:
    """Read the caller's model from a body, query string, or agent header."""
    value = None
    if isinstance(data, dict):
        value = data.get("model")
    if value is None:
        value = request.args.get("model")
    if value is None:
        value = request.headers.get("X-MasterBuilder-Model")
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 200:
        raise ValueError("'model' must be a non-empty string of at most 200 characters.")
    return value.strip()


def _claim_model(data=None) -> str | None:
    """Resolve a claimer's model, preferring the server-side registration when an agent id is sent."""
    explicit = _model_from_request(data)
    agent_id = _agent_id_from_request(data)
    if agent_id is None:
        return explicit
    registered = store.agent_model(agent_id)
    if registered is None:
        raise LookupError("No such registered agent.")
    if explicit is not None and explicit != registered:
        raise PermissionError("The requested model does not match the registered agent.")
    return registered


def _agent_id_from_request(data=None) -> str | None:
    """The caller's registered agent id, from the body or the ``X-MasterBuilder-Agent-ID`` header."""
    agent_id = data.get("agentId") if isinstance(data, dict) else None
    if agent_id is None:
        agent_id = request.headers.get("X-MasterBuilder-Agent-ID")
    if agent_id is None:
        return None
    if not isinstance(agent_id, str) or not agent_id.strip() or len(agent_id.strip()) > 128:
        raise ValueError("'agentId' must be a non-empty string of at most 128 characters.")
    return agent_id.strip()


def _claim_agent_id(data=None) -> str | None:
    """The agent id to stamp on a claimed task, so its liveness can be tracked to a worker.

    Only a *registered* id is recorded — ``_claim_model`` has already rejected an unknown one — so
    the task's ``agent_id`` always points at a row in the agent directory.
    """
    return _agent_id_from_request(data)
