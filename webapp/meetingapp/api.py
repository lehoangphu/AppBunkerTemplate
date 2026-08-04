"""MeetingApp's JSON API.

The app is gated on the platform's Google sign-in, so every data endpoint here refuses a signed-out
caller with ``401`` rather than leaking sample content — the sign-in screen is the app's front door.
Only two things are dynamic:

* ``/api/people`` is the real feature — a live search over the tenant directory.
* ``/api/me`` reports who is signed in, so the client can greet them and draw their avatar.

``/api/chats`` and ``/api/calendar`` return the seeded sample content unchanged; they are endpoints
rather than inlined data only so the client renders both screens the same way (fetch, then paint).

Degradation follows the house rule. ``/config`` reports three independent flags and each capability
disables only itself:

* no Google credentials -> ``enabled:false``; the page shows a "sign-in unavailable" state.
* signed out            -> ``signedIn:false``; the page shows the sign-in screen.
* no database           -> ``persists:false``; real people are not remembered, but search still
  returns the seeded sample directory and both screens still render.
"""

from __future__ import annotations

from flask import jsonify, request

import db

from . import acs, directory, fixtures, identity


def _current_person() -> dict | None:
    """The signed-in user shaped for the client, or ``None`` when signed out."""
    user = identity.current_user()
    if not user:
        return None
    name = user.get("name") or user.get("email") or ""
    return {
        "sub": user.get("sub"),
        "name": name,
        "given_name": name.split(" ", 1)[0] if name else "",
        "email": user.get("email") or "",
        "picture": user.get("picture") or "",
    }


def register_api(bp) -> None:
    @bp.route("/config")
    def config():
        return jsonify(
            enabled=identity.is_enabled(),
            signedIn=identity.current_user() is not None,
            persists=db.is_configured(),
            chat=acs.is_configured(),
            calling=acs.is_configured(),
        )

    @bp.route("/api/me")
    def me():
        person = _current_person()
        if person is None:
            return jsonify(error="not signed in"), 401
        return jsonify(person)

    @bp.route("/api/people")
    def people():
        if identity.current_user() is None:
            return jsonify(error="not signed in"), 401
        query = request.args.get("q", "")
        results = directory.search(query)
        me = _current_person()
        # Never offer yourself as someone to start a chat with.
        my_sub = (me or {}).get("sub")
        results = [p for p in results if p.get("id") != (f"g-{my_sub}" if my_sub else None)]
        return jsonify(query=query, people=results)

    @bp.route("/api/chats")
    def chats():
        if identity.current_user() is None:
            return jsonify(error="not signed in"), 401
        return jsonify(pinned=fixtures.CHATS["pinned"], recent=fixtures.CHATS["recent"])

    @bp.route("/api/calendar")
    def calendar():
        if identity.current_user() is None:
            return jsonify(error="not signed in"), 401
        return jsonify(label=fixtures.CALENDAR_DAY_LABEL, events=fixtures.CALENDAR_EVENTS)

    # ---- Azure Communication Services: real chat + calling ----------------------------------
    #
    # The access key stays server-side; the browser only ever receives short-lived tokens (chat +
    # voip) and ACS user ids. Every endpoint requires a signed-in caller, and every one degrades to
    # 503 with an explanatory flag rather than 500 when ACS or the database is unavailable.

    def _require_sub():
        user = identity.current_user()
        if user is None or not user.get("sub"):
            return None
        return user["sub"]

    @bp.route("/api/acs/token")
    def acs_token():
        sub = _require_sub()
        if sub is None:
            return jsonify(error="not signed in"), 401
        if not acs.is_configured():
            return jsonify(error="chat unavailable"), 503
        try:
            return jsonify(acs.issue_token(sub))
        except acs.ACS_ERRORS:
            return jsonify(error="chat unavailable"), 503

    @bp.route("/api/acs/identity", methods=["POST"])
    def acs_identity():
        """Resolve a directory person to their ACS user id — used to place a 1:1 call to them."""
        sub = _require_sub()
        if sub is None:
            return jsonify(error="not signed in"), 401
        if not acs.is_configured():
            return jsonify(error="calling unavailable"), 503
        directory_id = (request.get_json(silent=True) or {}).get("id", "")
        target_sub = directory_id[2:] if directory_id.startswith("g-") else directory_id
        if not target_sub or target_sub == sub:
            return jsonify(error="invalid target"), 400
        try:
            return jsonify(acsUserId=acs.get_or_create_identity(target_sub))
        except acs.ACS_ERRORS:
            return jsonify(error="calling unavailable"), 503

    @bp.route("/api/threads", methods=["GET"])
    def threads_list():
        sub = _require_sub()
        if sub is None:
            return jsonify(error="not signed in"), 401
        if not acs.is_configured():
            return jsonify(threads=[])
        try:
            return jsonify(threads=acs.list_threads(sub))
        except acs.ACS_ERRORS:
            return jsonify(threads=[])

    @bp.route("/api/threads", methods=["POST"])
    def threads_create():
        sub = _require_sub()
        if sub is None:
            return jsonify(error="not signed in"), 401
        if not acs.is_configured():
            return jsonify(error="chat unavailable"), 503
        directory_id = (request.get_json(silent=True) or {}).get("id", "")
        if not directory_id:
            return jsonify(error="missing target id"), 400
        try:
            return jsonify(acs.get_or_create_thread(sub, directory_id))
        except ValueError:
            return jsonify(error="invalid target"), 400
        except acs.ACS_ERRORS:
            return jsonify(error="chat unavailable"), 503

    @bp.route("/api/threads/<path:thread_id>/messages", methods=["GET"])
    def messages_list(thread_id):
        sub = _require_sub()
        if sub is None:
            return jsonify(error="not signed in"), 401
        if not acs.is_configured():
            return jsonify(error="chat unavailable"), 503
        try:
            return jsonify(messages=acs.list_messages(sub, thread_id))
        except PermissionError:
            return jsonify(error="forbidden"), 403
        except acs.ACS_ERRORS:
            return jsonify(error="chat unavailable"), 503

    @bp.route("/api/threads/<path:thread_id>/messages", methods=["POST"])
    def messages_send(thread_id):
        sub = _require_sub()
        if sub is None:
            return jsonify(error="not signed in"), 401
        if not acs.is_configured():
            return jsonify(error="chat unavailable"), 503
        body = request.get_json(silent=True) or {}
        person = _current_person() or {}
        try:
            result = acs.send_message(
                sub, thread_id, body.get("content", ""), person.get("name", "")
            )
            return jsonify(result), 201
        except PermissionError:
            return jsonify(error="forbidden"), 403
        except ValueError:
            return jsonify(error="empty message"), 400
        except acs.ACS_ERRORS:
            return jsonify(error="chat unavailable"), 503
