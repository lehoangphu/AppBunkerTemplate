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

from . import directory, fixtures, identity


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
