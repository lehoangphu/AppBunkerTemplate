"""Platform-wide Google sign-in, shared by every app.

Every app in this repo runs inside the one Flask process on the one origin, so a single signed
session cookie set at ``/`` is sent to every app path automatically. That is the whole mechanism
behind "log in once, stay logged in across all apps": there is no per-app login, just one cookie.

The login control itself lives in the shared ``base.html`` (and the home masthead), so it appears on
every app without each app knowing anything about auth. Apps read the signed-in user through the
``current_user`` template global injected here.

Degradation follows the house rule: when ``GOOGLE_CLIENT_ID`` / ``GOOGLE_CLIENT_SECRET`` are unset
the whole capability disables itself — the button is hidden, ``/auth/*`` returns a tidy 503, and
every app still loads exactly as before. Nothing else in the site depends on being signed in.
"""

from __future__ import annotations

import os
import secrets
from urllib.parse import urlparse

from authlib.integrations.flask_client import OAuth
from flask import (
    Blueprint,
    current_app,
    jsonify,
    redirect,
    request,
    session,
    url_for,
)
from werkzeug.middleware.proxy_fix import ProxyFix

# Google's OpenID Connect discovery document — Authlib pulls the authorize/token/jwks URLs from it,
# so we never hardcode endpoints that Google may move.
_GOOGLE_METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"

# The key under which the signed-in user is kept in the Flask session.
_SESSION_KEY = "user"

oauth = OAuth()
bp = Blueprint("auth", __name__, url_prefix="/auth")


def is_configured() -> bool:
    """True when Google credentials are present, so sign-in can actually work."""
    return bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"))


def current_user() -> dict | None:
    """The signed-in user (``sub``/``email``/``name``/``picture``) or ``None``."""
    return session.get(_SESSION_KEY)


def _safe_next(raw: str | None) -> str:
    """Return a same-site relative path to redirect back to, or ``/`` — never an open redirect.

    ``next`` comes from a query string, so an attacker could pass ``https://evil.example`` to bounce
    the user off-site after login. Accept only a path on this site: it must start with a single ``/``
    (not ``//host``) and carry no scheme or network location.
    """
    if not raw:
        return "/"
    parsed = urlparse(raw)
    if parsed.scheme or parsed.netloc:
        return "/"
    if not raw.startswith("/") or raw.startswith("//"):
        return "/"
    return raw


def init_app(app) -> None:
    """Wire session cookies, the OAuth client and the ``/auth`` blueprint into the app."""
    # App Service terminates TLS at a front-end proxy and forwards the original scheme/host in
    # X-Forwarded-*. Without this, url_for(_external=True) builds an http:// redirect_uri that no
    # longer matches the https:// one registered with Google, and the callback fails.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

    # The session cookie is signed with this. It must stay stable across the login->callback round
    # trip (Authlib keeps the OAuth state in the session) and across restarts in production, or
    # everyone is silently logged out on every deploy. Set FLASK_SECRET_KEY in prod; the random
    # fallback keeps local dev working within a single process run.
    app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)

    # In production (App Service always sets WEBSITE_HOSTNAME, and httpsOnly is on) the cookie must
    # be Secure. Locally we serve plain http, so Secure would drop the cookie entirely. SameSite=Lax
    # is deliberate: the cookie must ride the top-level redirect back from Google, which Strict would
    # block; Lax still defends against CSRF for the POST logout.
    in_production = bool(os.environ.get("WEBSITE_HOSTNAME"))
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=in_production,
    )

    oauth.init_app(app)
    if is_configured():
        oauth.register(
            name="google",
            server_metadata_url=_GOOGLE_METADATA_URL,
            client_id=os.environ["GOOGLE_CLIENT_ID"],
            client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
            client_kwargs={"scope": "openid email profile"},
        )

    app.register_blueprint(bp)

    @app.context_processor
    def _inject_user():
        # Available to every template, so base.html can render the button on every app.
        return {"current_user": current_user(), "auth_enabled": is_configured()}


@bp.route("/login")
def login():
    """Kick off the Google OAuth dance, remembering where to land afterwards."""
    if not is_configured():
        return jsonify(error="Google sign-in is not configured"), 503
    session["next"] = _safe_next(request.args.get("next"))
    redirect_uri = url_for("auth.callback", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@bp.route("/callback")
def callback():
    """Handle Google's redirect: exchange the code, store the user, return to where they were."""
    if not is_configured():
        return jsonify(error="Google sign-in is not configured"), 503
    try:
        token = oauth.google.authorize_access_token()
    except Exception:  # noqa: BLE001 — any failure here means "not signed in", never a 500 page.
        current_app.logger.warning("Google OAuth callback failed", exc_info=True)
        return redirect(_safe_next(session.pop("next", "/")))

    info = token.get("userinfo") or {}
    if info.get("sub"):
        session[_SESSION_KEY] = {
            "sub": info.get("sub"),
            "email": info.get("email"),
            "name": info.get("name") or info.get("email"),
            "picture": info.get("picture"),
        }
    return redirect(_safe_next(session.pop("next", "/")))


@bp.route("/logout", methods=["POST", "GET"])
def logout():
    """Sign out everywhere by dropping the shared session, then return to the current page."""
    session.pop(_SESSION_KEY, None)
    target = request.form.get("next") or request.args.get("next")
    return redirect(_safe_next(target))


@bp.route("/me")
def me():
    """JSON view of the auth state, for any app that wants to react to it client-side."""
    return jsonify(enabled=is_configured(), authenticated=current_user() is not None, user=current_user())
