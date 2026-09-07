"""Authentication, tenancy, and request integrity helpers for Second Brain."""
from dataclasses import dataclass
from functools import wraps
from urllib.parse import urlparse

from flask import abort, jsonify, request, session

import auth


@dataclass(frozen=True)
class AccessContext:
    workspace_id: str
    subject: str
    role: str
    email: str = ""

    @property
    def is_owner(self):
        return self.role == "owner"

    @property
    def can_write(self):
        return self.role in {"owner", "editor"}


def user_identity():
    user = auth.current_user()
    if not user:
        return None
    subject = str(user.get("sub") or "").strip()
    if not subject:
        return None
    return subject, str(user.get("email") or ""), user


def unauthorized():
    return jsonify(error="authentication_required", message="Sign in to use Second Brain."), 401


def require_csrf():
    token = session.get("secondbrain_csrf")
    supplied = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
    if not token or supplied != token:
        return jsonify(error="csrf_required", message="A valid CSRF token is required."), 403
    origin = request.headers.get("Origin")
    if origin:
        parsed = urlparse(origin)
        if parsed.netloc != request.host or parsed.scheme != request.scheme:
            return jsonify(error="cross_origin", message="Cross-origin mutation rejected."), 403
    return None


def csrf_token():
    from secrets import token_urlsafe

    token = session.get("secondbrain_csrf")
    if not token:
        token = token_urlsafe(32)
        session["secondbrain_csrf"] = token
    return token


def require_access(repo, workspace_id, roles=None, write=False):
    identity = user_identity()
    if not identity:
        return None, unauthorized()
    subject, email, _ = identity
    ctx = repo.member_context(subject, workspace_id, email=email)
    if ctx is None:
        return None, (jsonify(error="workspace_forbidden", message="You are not a member of this workspace."), 403)
    if roles and ctx.role not in set(roles):
        return None, (jsonify(error="workspace_forbidden", message="Your workspace role cannot perform this action."), 403)
    if write and not ctx.can_write:
        return None, (jsonify(error="workspace_forbidden", message="Editor access is required."), 403)
    return ctx, None


def api_login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not user_identity():
            return unauthorized()
        return view(*args, **kwargs)

    return wrapped
