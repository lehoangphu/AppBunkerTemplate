"""Timer's JSON endpoints.

The countdown itself is entirely client-side — a chain of timers needs no server to tick — so the
server's only jobs are to hand out the built-in chains and to store the ones a signed-in user saves.

Two capabilities, each disabling only itself, following the platform rule:

* no database -> ``persists: false``. Saving and the saved list are unavailable; the built-in
  chains and every timer still work, because they never touch the database.
* no sign-in  -> ``signIn: false``. There is nobody to attribute a saved chain to, so saving is
  closed; everything else is unaffected.

``get_engine()`` raises ``RuntimeError`` when no connection string is configured, which is an
ordinary state rather than a bug, so it is caught alongside the SQLAlchemy errors — a narrower
except would turn "no database" into a 500 HTML page for a JSON client.
"""

from __future__ import annotations

from flask import jsonify, request
from sqlalchemy.exc import SQLAlchemyError

import auth
import db

from . import presets, store

STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)


def _error(code: str, message: str, status: int):
    return jsonify(error=code, message=message), status


def _owner() -> str:
    """The signed-in address, normalised, or ``""`` when nobody is signed in."""
    user = auth.current_user() or {}
    email = user.get("email", "")
    if not isinstance(email, str):
        return ""
    return email.strip().lower()[:320]


def _can_persist() -> bool:
    return db.is_configured()


def register_api(bp) -> None:
    @bp.route("/config")
    def config():
        """Non-secret bootstrap: which capabilities are live, plus the built-in chains.

        The presets ride along with the config so a cold start is one request rather than two, and
        so the page can render its purpose list before any storage call has been attempted.
        """
        owner = _owner()
        return jsonify(
            persists=_can_persist(),
            signIn=auth.is_configured(),
            signedIn=bool(owner),
            maxSteps=store.MAX_STEPS,
            maxSeconds=store.MAX_SECONDS,
            maxIntro=store.MAX_INTRO,
            maxStepIntro=store.MAX_STEP_INTRO,
            presets=presets.as_payload(),
        )

    @bp.route("/api/chains")
    def list_chains():
        """The signed-in user's saved chains, newest first.

        A signed-out visitor gets an empty list rather than a 401: having nothing saved and not
        being able to save are the same empty state to the page, and it is not an error to look.
        """
        owner = _owner()
        if not owner or not _can_persist():
            return jsonify(chains=[], canSave=bool(owner) and _can_persist())
        try:
            return jsonify(chains=store.list_chains(owner), canSave=True)
        except STORE_ERRORS:
            return _error("unavailable", "Saved chains are unavailable right now.", 503)

    @bp.route("/api/chains", methods=["POST"])
    def create_chain():
        owner = _owner()
        if not owner:
            return _error("forbidden", "Sign in to save a chain.", 403)
        if not _can_persist():
            return _error("unavailable", "Saved chains are unavailable right now.", 503)

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object is required.", 400)

        name = (data.get("name") or "").strip()[: store.MAX_NAME] if isinstance(data.get("name"), str) else ""
        if not name:
            return _error("invalid_request", "A non-empty 'name' is required.", 400)
        purpose = (data.get("purpose") or "").strip()[: store.MAX_NAME] if isinstance(data.get("purpose"), str) else ""
        # The spoken introduction is optional: a chain with nothing to say simply starts.
        intro = store.clean_intro(data.get("intro"))
        steps = store.clean_steps(data.get("steps"))
        if not steps:
            return _error("invalid_request", "At least one step with a positive duration is required.", 400)

        try:
            chain = store.save_chain(owner, name, purpose, steps, intro)
        except STORE_ERRORS:
            return _error("unavailable", "The chain could not be saved right now.", 503)
        return jsonify(chain=chain), 201

    @bp.route("/api/chains/<chain_id>", methods=["DELETE"])
    def remove_chain(chain_id):
        owner = _owner()
        if not owner:
            return _error("forbidden", "Sign in to delete a chain.", 403)
        if not _can_persist():
            return _error("unavailable", "Saved chains are unavailable right now.", 503)
        try:
            deleted = store.delete_chain(owner, chain_id)
        except STORE_ERRORS:
            return _error("unavailable", "The chain could not be deleted right now.", 503)
        if not deleted:
            return _error("not_found", "No such chain.", 404)
        return jsonify(deleted=chain_id)
