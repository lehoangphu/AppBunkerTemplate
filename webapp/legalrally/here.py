"""The server-side HERE client.

Everything that costs a HERE transaction happens here, on the server, with ``HERE_API_KEY`` never
leaving the process — the browser talks only to our own ``/legalrally/api/*`` endpoints. The one
unavoidable exception is the map tile key (``HERE_MAPS_JS_KEY``), which the Maps API for JavaScript
fetches directly; it is a separate, domain-restricted key precisely so the routing key stays safe.

**Why HERE and not Google.** Google's Maps Platform terms §3.2.3(d) ("No Re-Creating Google Products
or Features") restrict building navigation substantially similar to Google Maps, and there is no web
Navigation SDK at all. HERE's Platform Terms §6.3(a) prohibit integrating into a *vehicle* system but
state in terms that "a mobile device that is connected to a vehicle for the purpose of projecting …
is not an integration" — which is exactly a phone in a windscreen mount. HERE also exposes
per-segment legal speed limits (``spans=maxSpeed``), without which LegalRally's central anti-speeding
rule would be decoration rather than enforcement.

Parameter notes that are easy to get wrong, verified against the live OpenAPI spec (v8):

* Traffic is **on by default** and there is no ``departureTime=now`` — *omitting* ``departureTime``
  means depart now with live traffic. Passing ``any`` would disable time-aware routing entirely.
* ``spans`` requires ``return=polyline``; ``instructions`` requires ``actions``; ``turnByTurnActions``
  requires ``polyline``.
* Speed limits come from ``maxSpeed`` (``speedLimit`` is deprecated) and are in **metres per second**.
* The highway avoidance value is ``controlledAccessHighway`` — there is no ``motorway`` value.
* **Autosuggest needs a spatial focus and ``400``s without one.** ``at``, ``in=bbox`` and
  ``in=circle`` are accepted; ``in=countryCode:…`` on its own and a bare ``?q=`` are not. Use
  :func:`search`, which falls back to the geocoder — that one does answer bare.

**A restricted key needs a ``Referer``, and a server-side call has none.** HERE keys can be locked to
an allowlist of referrers in the console, and the check is purely on that header — a request without
one is rejected with ``401 "The request is not from an authorized source"``, which is easy to
misread as a bad key. ``requests`` sends no ``Referer``, so every call here declares
:data:`REFERER` (``HERE_REFERER``, default ``https://appbunker.org/``): the backend of that site is
genuinely what is calling. An unrestricted key ignores the header entirely, so this is safe either
way, and it is what lets local development share one key with production without adding
``localhost`` to the allowlist of a key that reaches the browser.
"""

from __future__ import annotations

import os

import requests

ROUTER_URL = "https://router.hereapi.com/v8/routes"
AUTOSUGGEST_URL = "https://autosuggest.search.hereapi.com/v1/autosuggest"
GEOCODE_URL = "https://geocode.search.hereapi.com/v1/geocode"
REVGEOCODE_URL = "https://revgeocode.search.hereapi.com/v1/revgeocode"

# The attribution HERE's terms §13.1 require wherever their data is shown.
ATTRIBUTION = "© HERE"

# Live routing blocks a request thread, so it must fail fast rather than hang the worker.
TIMEOUT_SECONDS = 12.0

# HERE caps this at 6. Asking for the maximum is what lets one call cover all three personas.
MAX_ALTERNATIVES = 6

_RETURN = "polyline,actions,instructions,turnByTurnActions,summary,typicalDuration"
_SPANS = "maxSpeed,functionalClass,streetAttributes,length,duration"


def referer() -> str:
    """The origin this server claims when calling HERE. See the module docstring."""
    return os.environ.get("HERE_REFERER", "").strip() or "https://appbunker.org/"


class HereError(RuntimeError):
    """A HERE request failed. Carries a message safe to show a driver."""

    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.status = status


def api_key() -> str:
    return os.environ.get("HERE_API_KEY", "").strip()


def maps_key() -> str:
    """The domain-restricted key used by the browser for map tiles only."""
    return os.environ.get("HERE_MAPS_JS_KEY", "").strip()


def is_enabled() -> bool:
    """True when live routing is configured. False means the app falls back to the demo route."""
    return bool(api_key())


def _get(url: str, params: dict) -> dict:
    key = api_key()
    if not key:
        raise HereError("Live routing is not configured.", status=503)
    try:
        response = requests.get(
            url,
            params={**params, "apiKey": key},
            headers={"Referer": referer()},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise HereError("Could not reach the routing service.") from exc

    if response.status_code == 429:
        raise HereError("The routing service is rate limiting us. Try again shortly.", status=429)
    if response.status_code in (401, 403):
        # Almost always the key's referrer allowlist rather than a bad key, and the two are
        # indistinguishable from the status alone — so say both, or this costs an hour.
        raise HereError(
            "The routing service rejected our credentials. Check HERE_API_KEY, and that "
            f"{referer()} is on that key's allowed-referrer list.",
            status=502,
        )
    if response.status_code >= 400:
        raise HereError(f"The routing service returned {response.status_code}.")
    try:
        return response.json()
    except ValueError as exc:
        raise HereError("The routing service sent a reply we could not read.") from exc


def fetch_routes(
    origin: tuple[float, float],
    destination: tuple[float, float],
    *,
    alternatives: int = MAX_ALTERNATIVES,
    avoid_highways: bool = False,
    mode: str = "fast",
    lang: str = "en-US",
) -> dict:
    """Ask HERE for traffic-aware car routes between two points.

    ``departureTime`` is deliberately absent: that is how you ask for "now, with live traffic".

    ``mode`` is HERE's ``routingMode``: ``fast`` minimises time, ``short`` minimises distance.
    ``short`` is the only way to actually get the shortest route — the least-long of the ``fast``
    alternatives is usually the fastest route over again — and it still carries live traffic in its
    duration, so the Target Time it produces is as honest as any other.
    """
    params = {
        "transportMode": "car",
        "origin": f"{origin[0]:.6f},{origin[1]:.6f}",
        "destination": f"{destination[0]:.6f},{destination[1]:.6f}",
        "alternatives": max(0, min(int(alternatives), MAX_ALTERNATIVES)),
        "routingMode": "short" if mode == "short" else "fast",
        "return": _RETURN,
        "spans": _SPANS,
        "lang": lang,
    }
    if avoid_highways:
        params["avoid[features]"] = "controlledAccessHighway"
    return _get(ROUTER_URL, params)


def _places(payload: dict) -> list[dict]:
    """The item shape both search endpoints return, reduced to what the page needs."""
    results = []
    for item in payload.get("items", []):
        position = item.get("position") or {}
        lat, lng = position.get("lat"), position.get("lng")
        if lat is None or lng is None:
            continue
        address = item.get("address") or {}
        results.append(
            {
                "title": item.get("title") or address.get("label") or "Unnamed place",
                "label": address.get("label") or "",
                "lat": float(lat),
                "lng": float(lng),
            }
        )
    return results


def autosuggest(query: str, near: tuple[float, float], limit: int = 6) -> list[dict]:
    """Type-ahead search biased towards ``near``, which is **required** — see :func:`search`."""
    params = {
        "q": query,
        "limit": max(1, min(int(limit), 20)),
        "at": f"{near[0]:.6f},{near[1]:.6f}",
    }
    return _places(_get(AUTOSUGGEST_URL, params))


def geocode(query: str, limit: int = 6) -> list[dict]:
    """Resolve free text to places with **no focus point**, which autosuggest cannot do.

    Verified against the live service: this answers bare — plain ``?q=`` with no ``at``, ``bbox``
    or ``circle`` — for place names, full street addresses and partial names, worldwide, and
    returns the same ``title``/``address.label``/``position`` shape autosuggest does.
    """
    return _places(_get(GEOCODE_URL, {"q": query, "limit": max(1, min(int(limit), 20))}))


def search(query: str, near: tuple[float, float] | None, limit: int = 6) -> list[dict]:
    """Find places, with or without somewhere to search from.

    **Autosuggest requires a spatial focus and 400s without one.** Measured against the live
    service: ``at``, ``in=bbox`` and ``in=circle`` all work, while ``in=countryCode:…`` alone and a
    bare ``?q=`` are both ``400``. That matters because the origin box is typeable precisely so a
    driver whose geolocation was *denied* can still plan a drive — and such a driver has no focus
    point by definition, so the case with no bias is not an edge case here, it is the one the
    feature exists for.

    So: bias with autosuggest when we know roughly where to look, and fall back to the geocoder,
    which is built for exactly this and needs no focus at all.
    """
    if near:
        return autosuggest(query, near, limit)
    return geocode(query, limit)


def reverse_geocode(point: tuple[float, float]) -> str:
    """A human label for a coordinate, so "from here" reads as a place rather than numbers."""
    payload = _get(REVGEOCODE_URL, {"at": f"{point[0]:.6f},{point[1]:.6f}", "limit": 1})
    for item in payload.get("items", []):
        address = item.get("address") or {}
        label = address.get("label") or item.get("title")
        if label:
            return str(label)
    return ""
