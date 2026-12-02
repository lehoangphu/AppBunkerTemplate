"""Presentation1: a private, voice-guided HTML presentation stage."""
import hashlib
import json
import secrets
from pathlib import Path
from flask import Blueprint, jsonify, render_template, request, session, url_for
import auth
from .deck import DEFAULT_DECK, LEGACY_DEMO
from .content import FACT_NOTES, LEGACY_SLIDE_ROWS, SOURCES

bp = Blueprint("presentation1", __name__, url_prefix="/presentation1", template_folder="templates", static_folder="static")


def csrf():
    if not isinstance(session.get("presentation1_csrf"), str):
        session["presentation1_csrf"] = secrets.token_urlsafe(32)
    return session["presentation1_csrf"]


@bp.get("/", strict_slashes=False)
def index():
    from .live import configured
    user = auth.current_user() or {}
    identity = user.get("sub") or user.get("email") or csrf()
    scope = hashlib.sha256(str(identity).encode()).hexdigest()[:24]
    module_imports = {
        url_for("presentation1.static", filename="js/" + path.name).split("?")[0]:
        url_for("presentation1.static", filename="js/" + path.name)
        for path in (Path(__file__).parent / "static/js").glob("*.js")
    }
    return render_template("presentation1/index.html", module_imports=module_imports, bootstrap={
        "csrf": csrf(), "configured": configured(), "deck": DEFAULT_DECK,
        "knownDefaultDecks": json.loads((Path(__file__).parent / "default-deck-versions.json").read_text()),
        "legacyDeck": LEGACY_DEMO, "legacySlideRows": LEGACY_SLIDE_ROWS,
        "scope": scope, "factNotes": FACT_NOTES, "sources": SOURCES,
    })


@bp.get("/config")
def config():
    from .live import configured
    return jsonify(enabled=True, liveConfigured=configured(), model="gpt-live-1", wakePhrase="Hey Copilot", maxSlides=40, maxDeckCharacters=24000)


@bp.post("/transcript/organize")
def organize():
    from .stream import authorized
    from .transcripts import summarize

    if not auth.current_user() or not authorized(
        request.headers.get("Origin"), request.host,
        request.headers.get("X-Presentation-CSRF"), session.get("presentation1_csrf")
    ):
        return jsonify(error="Sign in and refresh Presentation1 to use AI summaries."), 403
    if not request.content_length or request.content_length > 60000:
        return jsonify(error="Choose a shorter transcript to organize."), 413
    payload = request.get_json(silent=True)
    segments = payload.get("segments") if isinstance(payload, dict) else None
    if not isinstance(segments, list) or not 1 <= len(segments) <= 40 or any(
        not isinstance(segment, str) for segment in segments
    ) or sum(map(len, segments)) > 16000:
        return jsonify(error="Choose a shorter transcript to organize."), 400
    import time
    now = time.time()
    if now - session.get("presentation1_summary_at", 0) < 10:
        return jsonify(error="Wait a moment before trying again."), 429
    session["presentation1_summary_at"] = now
    try:
        return jsonify(topics=summarize(segments))
    except ValueError:
        return jsonify(error="AI organization is unavailable. You can still edit the talking points."), 503
