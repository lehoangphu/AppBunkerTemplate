"""LegalRally — daily driving as a time-trial against a static clock.

Pick a destination, choose one of three route characters, and the traffic-aware ETA is locked in as
a Target Time that never moves again. The whole game is in that immovability: every other navigation
app quietly revises its estimate, which is exactly what makes a commute unwinnable.

Two routes here are not part of the JSON API and are deliberately served by the blueprint rather
than from ``static/``:

* ``/legalrally/manifest.webmanifest`` — installable as a home-screen app.
* ``/legalrally/sw.js`` — a service worker's default scope is the directory it is served from, so a
  worker at ``/legalrally/static/sw.js`` would only ever control ``/legalrally/static/``. Serving it
  from the app root is what gives it scope over the app itself.
"""

import re
from urllib.parse import urlparse

import requests
from flask import Blueprint, Response, jsonify, render_template, request, url_for

from . import here

bp = Blueprint(
    "legalrally",
    __name__,
    url_prefix="/legalrally",
    template_folder="templates",
    static_folder="static",
)

# HERE Maps JS 3.2. Loaded from HERE's CDN and only when a tile key exists, so a site with no key
# does not pay 2.4 MB for a map it cannot draw.
MAPS_JS_BASE = "https://js.api.here.com/v3/3.2"


@bp.route("/", strict_slashes=False)
def index():
    return render_template(
        "legalrally/index.html",
        maps_key=here.maps_key(),
        maps_js_base=MAPS_JS_BASE,
        tile_base=_tile_base(),
    )


def _tile_base() -> str:
    """Where the browser should fetch map tiles from — HERE directly, or back through us.

    The tile key is public by necessity (the browser fetches tiles itself) and is protected in the
    HERE console by a **referrer allowlist**. Measured against the live service, and worth stating
    precisely because a plausible-sounding earlier reading of it was exactly backwards:

    | `Referer` sent            | Tile response |
    | ------------------------- | ------------- |
    | `https://appbunker.org/`  | 200           |
    | `http://localhost:9003/`  | 401           |
    | *none at all*             | **401**       |

    `Origin` is **not** consulted — sending an allowlisted `Origin` with no `Referer` is still 401.
    So the header is load-bearing and must be present and allowlisted.

    Two consequences:

    1. **Never send `Referrer-Policy: no-referrer` on this page.** It looks like it would help; it
       would in fact break the map *in production*, where the browser's own referrer is the thing
       making tiles work today.
    2. In local development the browser's referrer is `http://localhost:<port>/`, which is not on
       the allowlist, so tiles 401 and the map is a grey void. That would leave the whole map
       feature unverifiable outside production.

    Hence this: when we are being served from a host HERE will accept, the browser talks to HERE
    directly and there is no proxy in the path at all — production pays nothing. When we are not
    (i.e. development), tiles are routed through ``/legalrally/tiles/…`` which attaches the correct
    ``Referer`` server-side. The condition is the real one — "will HERE accept a referrer from this
    host" — rather than a dev/prod flag, so it explains itself and switches automatically.
    """
    if not here.maps_key():
        return ""
    allowed = urlparse(here.referer()).netloc.lower()
    host = (request.host or "").lower()
    # `www.` is a separate console entry but the same site; treat it as a match either way.
    if host == allowed or host == allowed.removeprefix("www.") or f"www.{host}" == allowed:
        return ""
    return url_for("legalrally.tile", path="")


# HERE's raster tile service. Only the path shape is ours; everything after it is HERE's.
TILE_HOST = "https://maps.hereapi.com"
TILE_PREFIX = "/v3/base/mc/"
_TILE_PATH = re.compile(r"^\d+/\d+/\d+/[a-z0-9]+$")


@bp.route("/tiles/<path:path>")
def tile(path: str):
    """Development-only pass-through to HERE's tile service, adding the `Referer` they require.

    Deliberately narrow, because a proxy in front of a tile service is a liability if it is any
    wider than it needs to be:

    * **Only reachable when it is needed.** If `_tile_base()` decided the browser can talk to HERE
      directly, this returns 404 rather than offering a second path to the same bytes. Production
      therefore has no working tile proxy at all, which is the point — a following map pulls
      hundreds of tiles a minute, and this App Service is **one worker** shared by every app.
    * **Nothing is stored.** A straight pass-through, with no cache, so HERE's terms about retaining
      map content are not engaged.
    * **The path is validated** against `z/x/y/format`, so this cannot be pointed at anything else
      on HERE's host, and the query string is rebuilt from scratch rather than forwarded.
    """
    if not _tile_base():
        return jsonify(error="Tiles are served directly by HERE on this host."), 404
    if not _TILE_PATH.match(path):
        return jsonify(error="Not a tile path."), 400

    key = here.maps_key()
    if not key:
        return jsonify(error="No map key configured."), 503

    params = {
        "apiKey": key,
        "size": request.args.get("size", "256"),
        "style": request.args.get("style", "explore.day"),
        "ppi": request.args.get("ppi", "100"),
    }
    try:
        upstream = requests.get(
            f"{TILE_HOST}{TILE_PREFIX}{path}",
            params=params,
            headers={"Referer": here.referer()},
            timeout=15,
        )
    except requests.RequestException:
        return jsonify(error="Could not reach the tile service."), 502

    if upstream.status_code != 200:
        return jsonify(error="The tile service refused that request."), upstream.status_code

    response = Response(upstream.content, content_type=upstream.headers.get("Content-Type", "image/png"))
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.route("/manifest.webmanifest")
def manifest():
    icon = url_for("legalrally.static", filename="icons/icon.svg")
    return Response(
        render_template("legalrally/manifest.json", icon=icon),
        mimetype="application/manifest+json",
    )


@bp.route("/sw.js")
def service_worker():
    response = Response(
        render_template("legalrally/sw.js", shell=url_for("legalrally.index")),
        mimetype="text/javascript",
    )
    # Belt and braces: the header lets the worker claim a wider scope than its own path even if it
    # is ever moved, and no-cache stops a stale worker outliving a deploy.
    response.headers["Service-Worker-Allowed"] = "/legalrally/"
    response.headers["Cache-Control"] = "no-cache"
    return response


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
