"""Platform-wide Apple and Google sign-in, shared by every app.

Every app in this repo runs inside the one Flask process on the one origin, so a single signed
session cookie set at ``/`` is sent to every app path automatically. That is the whole mechanism
behind "log in once, stay logged in across all apps": there is no per-app login, just one cookie.

The login control itself lives in the shared ``base.html`` (and the home masthead), so it appears on
every app without each app knowing anything about auth. Apps read the signed-in user through the
``current_user`` template global injected here.

Degradation follows the house rule: when the configured provider credentials are unset, that
provider disables itself and the other provider can still be used. If both are unset, the button is
hidden, the provider endpoints return a tidy 503, and every app still loads exactly as before.
"""

from __future__ import annotations

import os
import secrets
import time
from urllib.parse import urlparse

import requests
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
import accounts

# Google's OpenID Connect discovery document — Authlib pulls the authorize/token/jwks URLs from it,
# so we never hardcode endpoints that Google may move.
_GOOGLE_METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"

# Google's token verification endpoint. It validates an ID token's signature and expiry upstream and
# returns its claims, so the native-app login (POST /auth/native) can trust a token without us
# carrying Google's public keys. We still check audience and issuer ourselves below.
_GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
_GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
_APPLE_JWKS_URL = "https://appleid.apple.com/auth/keys"
_APPLE_ISSUER = "https://appleid.apple.com"
_apple_jwks_cache: tuple[float, dict] | None = None

# The key under which the signed-in user is kept in the Flask session.
_SESSION_KEY = "user"

oauth = OAuth()
bp = Blueprint("auth", __name__, url_prefix="/auth")


def is_configured() -> bool:
    """True when Google credentials are present, so sign-in can actually work."""
    return bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"))


def is_apple_configured() -> bool:
    """True when the native Apple login audience is configured for this app."""
    return bool(os.environ.get("APPLE_CLIENT_ID", "").strip())


def _native_audiences() -> set[str]:
    """Every OAuth client id a native app's ID token may legitimately be addressed to.

    Google's own guidance is to check that ``aud`` is **one of your app's client ids** (plural), and
    the reason is that the platforms do not agree on which one they use:

    * **Android** (Credential Manager, ``setServerClientId``) addresses the token to the **web**
      client, which is why ``GOOGLE_CLIENT_ID`` alone was enough while AppBunker was the only
      native app.
    * **iOS** (``GIDSignIn``) addresses it to whichever client the sign-in was configured against:
      with a ``serverClientID`` set it is the web client, and without one it is the **iOS** client.

    So the audience an iOS build presents depends on its own configuration, and a backend pinned to
    a single id fails whenever that configuration differs from what it assumed — as a 401 that reads
    like a bad credential and is really a mismatched audience.

    Accepting a *set* is therefore the documented rule rather than a loosening of it. Every entry is
    a client of this same Google Cloud project, so a token addressed to any of them was still issued
    to us; a token minted for somebody else's client is still refused, and that refusal is the whole
    point of the check — it is what stops a token obtained by an unrelated app being replayed here
    to mint a session.
    """
    return {
        value for value in (
            os.environ.get("GOOGLE_CLIENT_ID"),
            os.environ.get("GOOGLE_IOS_CLIENT_ID"),
        ) if value
    }
    return {
        value for value in (
            os.environ.get("GOOGLE_CLIENT_ID"),
            os.environ.get("GOOGLE_IOS_CLIENT_ID"),
        ) if value
    }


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
        return {"current_user": current_user(), "auth_enabled": is_configured() or is_apple_configured()}


@bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate a local username/password account."""
    if request.method == "POST":
        supplied = request.form
        user = accounts.authenticate(
            supplied.get("username", "").strip(), supplied.get("password", "")
        )
        if user is None:
            return jsonify(error="invalid username or password"), 401
        session[_SESSION_KEY] = user
        return redirect(_safe_next(supplied.get("next")))
    return jsonify(error="use POST with username and password"), 405


@bp.route("/signup", methods=["POST"])
def signup():
    """Create a local account with a recovery email."""
    supplied = request.form
    username = supplied.get("username", "").strip()
    password = supplied.get("password", "")
    email = supplied.get("email", "").strip()
    if len(username) < 3 or len(password) < 8 or "@" not in email:
        return jsonify(error="username, password, and recovery email are required"), 400
    if not accounts.create_user(username, password, email):
        return jsonify(error="username already exists"), 409
    session[_SESSION_KEY] = {
        "sub": f"local:{username}", "email": email, "name": username, "picture": None
    }
    return redirect(_safe_next(supplied.get("next")))


def google_login_legacy():
    """Retained below for provider migration; local login is the public flow."""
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


def _verify_google_id_token(token: str) -> dict | None:
    """Return the verified claims of a Google OIDC ID token, or ``None`` if it cannot be trusted.

    Used by the native-app login. We ask Google's tokeninfo endpoint to validate the signature and
    expiry (so we never ship Google's public keys), then enforce the two claims that make the token
    *ours*: the audience must be one of this project's OAuth clients (:func:`_native_audiences` — the
    web client for Android, the iOS client for iOS), and the issuer must be Google. An unverified
    email is rejected so a spoofed address can never seed a session.
    """
    audiences = _native_audiences()
    if not audiences:
        return None
    try:
        resp = requests.get(_GOOGLE_TOKENINFO_URL, params={"id_token": token}, timeout=10)
    except requests.RequestException:
        current_app.logger.warning("Google tokeninfo request failed", exc_info=True)
        return None
    if resp.status_code != 200:
        return None
    try:
        info = resp.json()
    except ValueError:
        return None
    if info.get("aud") not in audiences:
        return None
    if info.get("iss") not in _GOOGLE_ISSUERS:
        return None
    if not info.get("sub"):
        return None
    if info.get("email") and info.get("email_verified") in ("false", False):
        return None
    return info


@bp.route("/native", methods=["POST"])
def native():
    """Establish the shared session from a native app's Google ID token.

    Android and iOS cannot run Google's web OAuth inside an embedded WebView — Google rejects it as a
    disallowed user agent — so the ``/auth/login`` dance can never complete there. The native app
    instead signs in with Google natively, obtains an OpenID Connect ID token, and posts it here. We
    verify it and set exactly the same ``session["user"]`` the web callback sets, so the app's WebView
    shares one signed-in session with the rest of the site.

    The audience it must match is any of this project's own OAuth clients — the web
    ``GOOGLE_CLIENT_ID`` and, when a native build is configured against its own client instead,
    ``GOOGLE_IOS_CLIENT_ID``. See :func:`_native_audiences` for why that is a set rather than one
    value. Neither adds a secret: a client id is public by construction.
    """
    if not is_configured():
        return jsonify(error="Google sign-in is not configured"), 503

    token = (request.get_json(silent=True) or {}).get("id_token")
    if not token:
        return jsonify(error="missing id_token"), 400

    info = _verify_google_id_token(token)
    if info is None:
        return jsonify(error="invalid id_token"), 401

    session[_SESSION_KEY] = {
        "sub": info.get("sub"),
        "email": info.get("email"),
        "name": info.get("name") or info.get("email"),
        "picture": info.get("picture"),
    }
    return jsonify(ok=True, user=session[_SESSION_KEY])


def _apple_client_id() -> str:
    return os.environ.get("APPLE_CLIENT_ID", "").strip()


def _apple_signing_key(token: str):
    """Return Apple's RSA key for a token header, refreshing the short-lived JWKS cache."""
    import jwt

    global _apple_jwks_cache
    header = jwt.get_unverified_header(token)
    kid = header.get("kid")
    if not kid or header.get("alg") != "RS256":
        return None
    now = time.time()
    if _apple_jwks_cache is None or now - _apple_jwks_cache[0] >= 3600:
        try:
            response = requests.get(_APPLE_JWKS_URL, timeout=10)
            response.raise_for_status()
            _apple_jwks_cache = (now, response.json())
        except (requests.RequestException, ValueError):
            current_app.logger.warning("Apple signing-key fetch failed", exc_info=True)
            return None
    for key in (_apple_jwks_cache[1].get("keys") or []):
        if key.get("kid") == kid and key.get("kty") == "RSA":
            return jwt.algorithms.RSAAlgorithm.from_jwk(key)
    return None


def _verify_apple_identity_token(token: str) -> dict | None:
    """Verify a native Sign in with Apple identity token and return its claims."""
    import jwt

    try:
        key = _apple_signing_key(token)
        if key is None:
            return None
        claims = jwt.decode(
            token, key=key, algorithms=["RS256"],
            audience=_apple_client_id(), issuer=_APPLE_ISSUER,
        )
    except (jwt.PyJWTError, TypeError, ValueError):
        current_app.logger.warning("Apple identity-token verification failed", exc_info=True)
        return None
    return claims if claims.get("sub") else None


@bp.route("/apple/native", methods=["POST"])
def apple_native():
    """Establish the shared session from a native Sign in with Apple identity token."""
    if not is_apple_configured():
        return jsonify(error="Sign in with Apple is not configured"), 503
    supplied = request.get_json(silent=True) or {}
    token = supplied.get("identity_token")
    if not token:
        return jsonify(error="missing identity_token"), 400
    claims = _verify_apple_identity_token(token)
    if claims is None:
        return jsonify(error="invalid identity_token"), 401
    email = claims.get("email") or supplied.get("email")
    name = supplied.get("name") or email or "Apple user"
    session[_SESSION_KEY] = {
        "sub": "apple:" + claims["sub"], "email": email,
        "name": name, "picture": None,
    }
    return jsonify(ok=True, user=session[_SESSION_KEY])


@bp.route("/logout", methods=["POST", "GET"])
def logout():
    """Sign out everywhere by dropping the shared session, then return to the current page."""
    session.pop(_SESSION_KEY, None)
    target = request.form.get("next") or request.args.get("next")
    return redirect(_safe_next(target))


@bp.route("/me")
def me():
    """JSON view of the auth state, for any app that wants to react to it client-side."""
    return jsonify(
        enabled=is_configured() or is_apple_configured(),
        authenticated=current_user() is not None, user=current_user(),
    )
