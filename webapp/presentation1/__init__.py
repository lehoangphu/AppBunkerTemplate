"""Presentation1: a private, voice-guided HTML presentation stage."""
import hashlib
import secrets
from flask import Blueprint, jsonify, render_template, session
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
    return render_template("presentation1/index.html", bootstrap={
        "csrf": csrf(), "configured": configured(), "deck": DEFAULT_DECK,
        "legacyDeck": LEGACY_DEMO, "legacySlideRows": LEGACY_SLIDE_ROWS,
        "scope": scope, "factNotes": FACT_NOTES, "sources": SOURCES,
    })


@bp.get("/config")
def config():
    from .live import configured
    return jsonify(enabled=True, liveConfigured=configured(), model="gpt-live-1", wakePhrase="Hey Copilot", maxSlides=40, maxDeckCharacters=24000)
