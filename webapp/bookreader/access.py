"""Who is asking, and what they are therefore allowed to see.

Both the HTTP routes and the discussion WebSocket have to answer the same question before handing
over a book, and an access rule that is written twice is an access rule that will eventually differ.
It lives here once, and both import it.

The answer is deliberately small: an address to compare ownership against, and a flag saying whether
ownership means anything at all on this deployment.
"""

from __future__ import annotations

import auth

from . import store


def viewer_email() -> str:
    """The signed-in address that owns and reads books, or ``""`` when nobody is signed in."""
    user = auth.current_user() or {}
    return store.normalize_email(user.get("email", ""))


def is_open() -> bool:
    """True when the site has no accounts at all, so ownership cannot mean anything.

    Sign-in is an optional capability. With ``GOOGLE_CLIENT_ID`` unset there is no way to know who is
    asking, so a private book could never be opened by anyone — including whoever uploaded it. The
    honest behaviour is the one the app had before visibility existed: every book is listed and
    readable. Configuring sign-in is what turns the rule on.
    """
    return not auth.is_configured()


def of() -> dict:
    """The caller's access, shaped as keyword arguments for the store's read helpers."""
    return {"viewer_email": viewer_email(), "everything": is_open()}
