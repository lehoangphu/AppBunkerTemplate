"""MeetingApp's JSON API.

The app is gated on the platform's Google sign-in, so every data endpoint here refuses a signed-out
caller with ``401`` rather than leaking content — the sign-in screen is the app's front door.

Three feature areas hang off this module:

* **Directory** — ``/api/people``, a live search over the one shared tenant.
* **1:1 chat and calling** — the ``/api/acs/*`` and ``/api/threads*`` endpoints.
* **Meetings** — the ``/api/meetings*`` endpoints, which are the meeting lifecycle, the lobby, the
  media join grant and in-meeting collaboration. These raise :class:`~meetingapp.errors.AppError`
  and let the blueprint's error handler render the typed body, so the browser branches on a stable
  ``code`` and never on a humanised string.

Degradation follows the house rule: ``/config`` reports independent flags and each capability
disables only itself.

* no Google credentials -> ``enabled:false``; the page shows a "sign-in unavailable" state.
* signed out            -> ``signedIn:false``; the page shows the sign-in screen.
* no database           -> ``persists:false``; people are not remembered, and meetings report
  ``DEPENDENCY_UNAVAILABLE`` rather than 500 — the rest of the app still renders.
* no ACS                -> ``chat``/``calling``/``meetings.media`` false; a meeting can still be
  scheduled and its lobby run, but the join grant reports ``ACS_TOKEN_FAILED``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flask import jsonify, request

import db

from . import acs, directory, fixtures, identity, meetings
from .errors import AppError, register_error_handler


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


def _require_user() -> dict:
    """The signed-in caller, or a typed ``AUTH_REQUIRED`` — never a bare 401 string."""
    user = identity.current_user()
    if user is None or not user.get("sub"):
        raise AppError("AUTH_REQUIRED")
    return user


def _body() -> dict:
    return request.get_json(silent=True) or {}


def _int_arg(name: str, default: int = 0) -> int:
    try:
        return int(request.args.get(name, default))
    except (TypeError, ValueError):
        return default


def register_api(bp) -> None:
    register_error_handler(bp)

    @bp.route("/config")
    def config():
        return jsonify(
            enabled=identity.is_enabled(),
            signedIn=identity.current_user() is not None,
            persists=db.is_configured(),
            chat=acs.is_configured(),
            calling=acs.is_configured(),
            # Which ACS resources back chat/calling and whether each is currently answering. A
            # failover otherwise succeeds silently, which is exactly how a primary that has been
            # dead for weeks goes unnoticed — the feature works, so nobody looks. Endpoints are not
            # secret (the browser already receives one alongside every minted token) and no key is
            # ever exposed.
            acsResources=acs.resource_status(),
            # Meetings need the database to exist at all; they additionally need ACS before anyone
            # can be put into media. Reported separately so the UI can explain precisely what is
            # missing instead of failing at the join button.
            meetings=db.is_configured(),
            meetingMedia=db.is_configured() and acs.is_configured(),
            # Declared false rather than omitted: the client renders an explicit "not available"
            # state for these, and a stale client must not infer that silence means yes.
            captions=False,
            recording=False,
            assistant=False,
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
        """The caller's real meetings for one local day, in the timeline's event shape."""
        user = _require_user()
        try:
            return jsonify(
                meetings.calendar_day(
                    user,
                    request.args.get("date", ""),
                    _int_arg("offset", 0),
                )
            )
        except meetings.MEETING_ERRORS:
            # No database is a supported state: an empty day is the honest answer, and the shell
            # still renders. `/config.persists` is what tells the UI why it is empty.
            return jsonify(date=request.args.get("date", ""), label="", events=[])

    # ---- Meetings ---------------------------------------------------------------------------
    #
    # Every route below is thin on purpose: authorization, the state machine and the viewer
    # projection all live in `meetings.py`, so there is exactly one place that decides who may do
    # what. The only job here is to translate HTTP into that call and let AppError render itself.

    def _guard(call, *args, **kwargs):
        """Run a domain call, turning an unreachable dependency into a typed 503."""
        try:
            return call(*args, **kwargs)
        except AppError:
            raise
        except meetings.MEETING_ERRORS as exc:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Meetings are unavailable right now.",
                detail=str(exc),
            ) from exc

    @bp.route("/api/meetings", methods=["GET"])
    def meetings_list():
        """Meetings overlapping a window, defaulting to yesterday through the next seven days."""
        user = _require_user()
        now = datetime.now(timezone.utc)
        days = max(1, min(60, _int_arg("days", 7)))
        try:
            found = meetings.list_range(user, now - timedelta(days=1), now + timedelta(days=days))
        except meetings.MEETING_ERRORS:
            # An unreachable database means "no meetings to show", not a broken screen.
            return jsonify(meetings=[])
        return jsonify(meetings=found)

    @bp.route("/api/meetings", methods=["POST"])
    def meetings_create():
        user = _require_user()
        body = _body()
        created = _guard(
            meetings.create,
            user,
            title=body.get("title", ""),
            starts_at=body.get("startsAt"),
            ends_at=body.get("endsAt"),
            admission=body.get("admission", "invited"),
            invitees=[
                (person[2:] if str(person).startswith("g-") else str(person))
                for person in (body.get("invitees") or [])
            ],
            instant=bool(body.get("instant")),
        )
        return jsonify(created), 201

    @bp.route("/api/meetings/resolve", methods=["POST"])
    def meetings_resolve():
        """Turn a human-entered join code into a meeting, without joining it."""
        _require_user()
        return jsonify(_guard(meetings.resolve_code, _body().get("code", "")))

    @bp.route("/api/meetings/<meeting_id>", methods=["GET"])
    def meetings_get(meeting_id):
        return jsonify(_guard(meetings.get, _require_user(), meeting_id))

    @bp.route("/api/meetings/<meeting_id>", methods=["PATCH"])
    def meetings_patch(meeting_id):
        body = _body()
        return jsonify(
            _guard(
                meetings.update_meeting,
                _require_user(),
                meeting_id,
                version=body.get("version"),
                **{
                    key: body[alias]
                    for key, alias in (
                        ("title", "title"),
                        ("admission", "admission"),
                        ("starts_at", "startsAt"),
                        ("ends_at", "endsAt"),
                    )
                    if alias in body
                },
            )
        )

    @bp.route("/api/meetings/<meeting_id>/cancel", methods=["POST"])
    def meetings_cancel(meeting_id):
        return jsonify(_guard(meetings.cancel, _require_user(), meeting_id))

    @bp.route("/api/meetings/<meeting_id>/end", methods=["POST"])
    def meetings_end(meeting_id):
        return jsonify(_guard(meetings.end, _require_user(), meeting_id))

    @bp.route("/api/meetings/<meeting_id>/state", methods=["GET"])
    def meetings_state(meeting_id):
        """One poll for the whole screen: lifecycle, roster, lobby, events and chat."""
        return jsonify(
            _guard(
                meetings.state,
                _require_user(),
                meeting_id,
                since=_int_arg("since", 0),
                message_since=_int_arg("msgSince", 0),
            )
        )

    @bp.route("/api/meetings/<meeting_id>/join-requests", methods=["POST"])
    def meetings_join_request(meeting_id):
        """Ask to join. Answers ``admitted``, ``waiting`` or ``denied`` — never a token."""
        return jsonify(_guard(meetings.request_join, _require_user(), meeting_id))

    @bp.route("/api/meetings/<meeting_id>/join-grants", methods=["POST"])
    def meetings_join_grant(meeting_id):
        """The only route that releases the ACS group id, and only to an admitted member."""
        return jsonify(_guard(meetings.join_grant, _require_user(), meeting_id))

    @bp.route("/api/meetings/<meeting_id>/lobby/<target_sub>", methods=["POST"])
    def meetings_lobby_decide(meeting_id, target_sub):
        decision = _body().get("decision", "")
        if decision not in ("admit", "deny"):
            raise AppError("VALIDATION_FAILED", "decision must be admit or deny.")
        return jsonify(
            _guard(
                meetings.decide,
                _require_user(),
                meeting_id,
                target_sub,
                admit=decision == "admit",
            )
        )

    @bp.route("/api/meetings/<meeting_id>/leave", methods=["POST"])
    def meetings_leave(meeting_id):
        return jsonify(_guard(meetings.leave, _require_user(), meeting_id))

    @bp.route("/api/meetings/<meeting_id>/hand", methods=["PUT"])
    def meetings_hand(meeting_id):
        return jsonify(
            _guard(meetings.set_hand, _require_user(), meeting_id, bool(_body().get("raised")))
        )

    @bp.route("/api/meetings/<meeting_id>/reactions", methods=["POST"])
    def meetings_react(meeting_id):
        return jsonify(
            _guard(meetings.react, _require_user(), meeting_id, _body().get("reaction", ""))
        )

    @bp.route("/api/meetings/<meeting_id>/messages", methods=["POST"])
    def meetings_message(meeting_id):
        body = _body()
        return (
            jsonify(
                _guard(
                    meetings.post_message,
                    _require_user(),
                    meeting_id,
                    body.get("body", ""),
                    body.get("clientKey", ""),
                )
            ),
            201,
        )

    @bp.route("/api/meetings/<meeting_id>/members/<target_sub>", methods=["PATCH"])
    def meetings_member_role(meeting_id, target_sub):
        return jsonify(
            _guard(
                meetings.set_role,
                _require_user(),
                meeting_id,
                target_sub,
                _body().get("role", ""),
            )
        )

    @bp.route("/api/meetings/<meeting_id>/members/<target_sub>", methods=["DELETE"])
    def meetings_member_remove(meeting_id, target_sub):
        return jsonify(_guard(meetings.remove_member, _require_user(), meeting_id, target_sub))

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
