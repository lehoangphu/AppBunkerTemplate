"""LegalRally's JSON API.

Two ideas shape this module.

**The routing key never leaves the server.** Every HERE call is made here and the browser only ever
talks to ``/legalrally/api/*``. When ``HERE_API_KEY`` is unset the endpoints do not fail — they fall
back to :mod:`legalrally.demo`, which synthesises routes in HERE's own shape, so the whole game stays
playable and the only thing lost is real roads.

**The challenge is fixed at the start line, and the server is what makes that true.** A route offer
is held server-side and referenced by an opaque ``offerId``; the browser never gets to state what the
target is. ``target_seconds`` is written once, by ``store.create_run``, and nothing updates it. A
re-route replaces the *guidance* geometry only — the snapshot, the target and the countdown are
untouched, and ``elapsed`` is always measured from the server's own clock.
"""

from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from flask import current_app, jsonify, request, session
from sqlalchemy.exc import SQLAlchemyError

import auth
import db

from . import demo, here, pace, route, scoring, store, voice

# get_engine() raises RuntimeError when nothing is configured, which is an ordinary state here:
# leaderboards are a bonus, driving is the app.
RELAY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

# How long a planned route stays startable. Beyond this its traffic estimate is fiction.
OFFER_TTL_SECONDS = 30 * 60
MAX_OFFERS = 400

# An abandoned run is dropped from memory after this long.
RUN_TTL_SECONDS = 6 * 60 * 60
MAX_RUNS = 200

# Within this distance of the final vertex the drive counts as finished.
ARRIVAL_METRES = 70.0

# Sample deltas are clamped before they can accumulate into an over-limit total.
MAX_SAMPLE_GAP_SECONDS = 30.0

# Alternatives asked for on the two optional routing calls. Alternatives ride back inside the same
# response, so raising these costs no extra request — only parsing — and a picker that has to cast
# three different personas is only ever as good as the pool it chooses from.
SHORT_ALTERNATIVES = 3
BACKROAD_ALTERNATIVES = 3

# Telemetry events accepted in one POST. The client batches on a timer, so this only ever bites a
# device that has been offline for a long stretch — and dropping the overflow is the right answer
# there, since the run is capped in the database anyway.
MAX_TELEMETRY_BATCH = 500

_offers: dict[str, dict] = {}
_runs: dict[str, dict] = {}
_lock = threading.Lock()


def _prune(store_dict: dict, ttl: float, cap: int) -> None:
    now = time.time()
    stale = [key for key, value in store_dict.items() if now - value["created"] > ttl]
    for key in stale:
        store_dict.pop(key, None)
    if len(store_dict) > cap:
        for key in sorted(store_dict, key=lambda k: store_dict[k]["created"])[
            : len(store_dict) - cap
        ]:
            store_dict.pop(key, None)


def _coords(payload: dict, key: str) -> tuple[float, float] | None:
    value = payload.get(key)
    if not isinstance(value, dict):
        return None
    try:
        return float(value["lat"]), float(value["lng"])
    except (KeyError, TypeError, ValueError):
        return None


def _user() -> dict | None:
    return auth.current_user()


def _sub() -> str | None:
    user = _user()
    return user.get("sub") if user else None


def register_api(bp) -> None:
    # ----------------------------------------------------------------- capability + configuration

    @bp.route("/config")
    def config():
        """What works right now. A missing capability disables only itself."""
        return jsonify(
            enabled=here.is_enabled(),
            maps=bool(here.maps_key()),
            mapsApiKey=here.maps_key(),
            relay=db.is_configured(),
            voice=voice.is_enabled(),
            voiceResources=voice.resources_status(),
            signedIn=_user() is not None,
            authEnabled=auth.is_configured(),
            user=_user(),
            attribution=here.ATTRIBUTION if here.is_enabled() else "",
            # Driven from PERSONAS, not from PERSONA_COPY, so a retired persona kept for the sake
            # of old saved runs is never advertised as something you can drive today.
            personas=[
                {
                    "key": key,
                    "name": route.PERSONA_COPY[key][0],
                    "tagline": route.PERSONA_COPY[key][1],
                }
                for key in route.PERSONAS
            ],
            limits={
                "toleranceMps": scoring.SPEED_TOLERANCE_MPS,
                # Renamed from `voidAfterSeconds` because it no longer voids anything — sustained
                # speeding warns. `voidAfterSeconds` is reported as 0 so an older cached client
                # cannot read a missing key as "voids immediately".
                "warnAfterSeconds": scoring.OVER_LIMIT_WARN_SECONDS,
                "voidAfterSeconds": 0,
                "beatCapSeconds": scoring.BEAT_CAP_SECONDS,
                "targetBuffer": scoring.TARGET_BUFFER,
            },
        )

    # ---------------------------------------------------------------------------------- voice

    @bp.route("/api/say")
    def say():
        """One spoken instruction, as MP3.

        A GET rather than a POST on purpose: the text *is* the identity of the audio, so this is
        the one endpoint in the app that is safely cacheable, by the browser and by us. Guidance
        repeats constantly, and a cached instruction is one the driver hears instantly.
        """
        text = (request.args.get("text") or "").strip()
        if not text:
            return jsonify(error="Say what?"), 400
        if len(text) > voice.MAX_CHARS:
            return jsonify(error="That is longer than a driving instruction."), 400
        if not voice.is_enabled():
            return jsonify(error="Speech is not configured."), 503
        try:
            audio = voice.say(text)
        except voice.VoiceError as exc:
            return jsonify(error=str(exc)), 502
        response = current_app.response_class(audio, mimetype="audio/mpeg")
        # `private`, not `public`, and the distinction is not pedantry: the audio depends on
        # LEGALRALLY_VOICE, which is *not* in the URL, so a shared cache keyed on this URL alone
        # would keep serving the old voice for a week after an operator changes it. The driver's own
        # browser is the cache that matters anyway — that is where the instant replay comes from —
        # and `private` still gives it the full week.
        response.headers["Cache-Control"] = "private, max-age=604800"
        return response

    @bp.route("/api/consent", methods=["POST"])
    def consent():
        session["legalrally_consent"] = True
        sub = _sub()
        if sub:
            try:
                store.record_consent(sub)
            except RELAY_ERRORS:
                pass
        return jsonify(ok=True)

    # ------------------------------------------------------------------------------ planning

    @bp.route("/api/suggest")
    def suggest():
        query = (request.args.get("q") or "").strip()
        if len(query) < 2:
            return jsonify(items=[], live=here.is_enabled())
        near = None
        try:
            near = (float(request.args["lat"]), float(request.args["lng"]))
        except (KeyError, TypeError, ValueError):
            near = None

        if not here.is_enabled():
            # No search without a key. The page falls back to "somewhere about 8 km away".
            return jsonify(items=[], live=False)
        try:
            return jsonify(items=here.search(query, near), live=True)
        except here.HereError as exc:
            return jsonify(items=[], live=True, error=str(exc)), exc.status

    @bp.route("/api/routes", methods=["POST"])
    def plan():
        """Offer three route characters between two points.

        **Three** calls go out together, because three personas need three genuinely different
        roads to choose between and no single HERE request returns them:

        * ``routingMode=fast`` with the maximum alternatives — the everyday set, and the only one
          whose failure is fatal.
        * ``routingMode=short`` — the only way to actually get the shortest route; the least-long
          of the fast alternatives is usually the fastest route over again.
        * ``avoid[features]=controlledAccessHighway`` — the only way to be sure a backroad exists
          to cast as The Rally.

        They are issued **concurrently** because each blocks for up to ``here.TIMEOUT_SECONDS``.
        The backroad call used to be a conditional fourth step taken after the first two returned,
        which put a whole extra round trip on a driver standing in a car park — 2.8 s against 1.3 s
        measured — and it fired on every trip that was checked, so the condition was buying nothing.

        All three ask for alternatives, because alternatives arrive inside the same response and so
        cost no extra request. Asking ``routingMode=short`` for exactly one route was a false
        economy: it saved nothing and starved the picker of the candidates it needs to cast three
        different personas on a short town drive.
        """
        payload = request.get_json(silent=True) or {}
        origin = _coords(payload, "origin")
        if origin is None:
            return jsonify(error="Where are you starting from?"), 400

        destination = _coords(payload, "destination")
        live = here.is_enabled()
        if destination is None:
            if live:
                return jsonify(error="Where are you going?"), 400
            destination = demo.invent_destination(origin)

        if live:
            # `shutdown(wait=False)` rather than a `with` block, deliberately. The context manager's
            # __exit__ is shutdown(wait=True), so returning the `fast` failure from inside it would
            # first join the other workers — turning a 100 ms 429 into a wait of up to
            # here.TIMEOUT_SECONDS, on a gunicorn thread that serves every app in the process. The
            # error belongs to the driver now, not after the calls it no longer needs.
            pool = ThreadPoolExecutor(max_workers=3)
            try:
                calls = (
                    ("fast", pool.submit(here.fetch_routes, origin, destination)),
                    (
                        "short",
                        pool.submit(
                            here.fetch_routes,
                            origin,
                            destination,
                            alternatives=SHORT_ALTERNATIVES,
                            mode="short",
                        ),
                    ),
                    (
                        "backroad",
                        pool.submit(
                            here.fetch_routes,
                            origin,
                            destination,
                            alternatives=BACKROAD_ALTERNATIVES,
                            avoid_highways=True,
                        ),
                    ),
                )
                try:
                    options = route.parse_response(calls[0][1].result())
                except here.HereError as exc:
                    return jsonify(error=str(exc)), exc.status
                # The other two are enhancements on top of a set that is already complete. Losing
                # the whole plan because one of them failed would be a far worse outcome than a
                # Short Way that is merely the least-long of the fast alternatives, or a Rally that
                # is quiet only relative to what came back.
                #
                # Bare `Exception`, and not the usual `here.HereError`, precisely because these
                # calls are additive: `parse_response` can also raise on a malformed body (a bad
                # flexible polyline, a non-numeric summary field), and there is no failure of an
                # optional request that should be allowed to cost the driver a plan they can
                # already have.
                for label, future in calls[1:]:
                    try:
                        options += route.parse_response(future.result())
                    except Exception as exc:  # noqa: BLE001 - see above
                        current_app.logger.warning(
                            "legalrally: %s route call failed: %s", label, exc
                        )
            finally:
                pool.shutdown(wait=False)

            cards = route.classify(options)
            if route.is_thin(cards):
                # Not an error, and nothing to retry — every question HERE can be asked has been
                # asked. Logged because a screen that offers one card, or a Rally busier than the
                # card beside it, is exactly the kind of quiet degradation that survived two
                # releases here already. A rising rate of this line is the signal that the pool
                # needs another lever, and without it there is no signal at all.
                current_app.logger.warning(
                    "legalrally: thin route set - %s",
                    ", ".join(
                        f"{c.persona} {c.length_m:.0f}m mw={c.motorway_share:.2f} "
                        f"j/km={c.junctions_per_km:.2f}"
                        for c in cards
                    )
                    or "no cards",
                )
        else:
            cards = demo.options(origin, destination)

        if not cards:
            return jsonify(error="No drivable route between those two points."), 404

        origin_label = (payload.get("origin") or {}).get("label") or ""
        dest_label = (payload.get("destination") or {}).get("label") or (
            "" if live else "A demo destination nearby"
        )

        offers = []
        now = time.time()
        with _lock:
            _prune(_offers, OFFER_TTL_SECONDS, MAX_OFFERS)
            for card in cards:
                offer_id = uuid.uuid4().hex
                _offers[offer_id] = {
                    "created": now,
                    "option": card,
                    "origin": {"lat": origin[0], "lng": origin[1], "label": origin_label},
                    "destination": {
                        "lat": destination[0],
                        "lng": destination[1],
                        "label": dest_label,
                    },
                    "demo": not live,
                }
                offers.append({**card.as_json(), "offerId": offer_id, "demo": not live})

        return jsonify(
            options=offers,
            live=live,
            attribution=here.ATTRIBUTION if live else "",
            destination={"lat": destination[0], "lng": destination[1], "label": dest_label},
        )

    # ------------------------------------------------------------------------------ the challenge

    @bp.route("/api/runs", methods=["POST"])
    def start_run():
        """Accept the challenge. The target is taken from the server's own offer, never the client."""
        payload = request.get_json(silent=True) or {}
        offer_id = str(payload.get("offerId") or "")
        with _lock:
            offer = _offers.get(offer_id)
        if not offer:
            return jsonify(error="That route offer has expired. Plan again for a fresh ETA."), 409

        option: route.RouteOption = offer["option"]
        simulated = bool(payload.get("simulated"))

        # A demo route's geometry is synthesised, not surveyed — it does not follow real roads. It
        # exists to exercise the game loop, so it may only ever be replayed, never actually driven.
        # Speaking "turn left" against invented geometry to someone at a wheel is the one failure
        # this app must not have, so the refusal lives on the server rather than in the page.
        if offer["demo"] and not simulated:
            return (
                jsonify(
                    error=(
                        "This is a demo route with invented roads, so it can only be test driven. "
                        "Live routing needs a HERE API key."
                    ),
                    demoOnly=True,
                ),
                409,
            )

        try:
            factor = float(payload.get("speedFactor") or 1.0)
        except (TypeError, ValueError):
            factor = 1.0
        factor = min(60.0, max(1.0, factor)) if simulated else 1.0

        sub = _sub()
        signature = store.signature_for(
            (offer["origin"]["lat"], offer["origin"]["lng"]),
            (offer["destination"]["lat"], offer["destination"]["lng"]),
        )
        # The buffered target, from the same function that produced the number on the card the
        # driver tapped. `option.duration` is the router's raw estimate and must not be locked
        # directly — see scoring.target_for.
        target_seconds = scoring.target_for(option.duration)
        is_demo = bool(offer["demo"] or simulated)

        route_id = None
        run_id = None
        started_at = None
        if db.is_configured():
            try:
                if sub:
                    store.ensure_profile(_user())
                route_id = store.upsert_route(
                    signature=signature,
                    owner_sub=sub,
                    origin=offer["origin"],
                    destination=offer["destination"],
                )
                created = store.create_run(
                    signature=signature,
                    route_id=route_id,
                    user_sub=sub,
                    persona=option.persona,
                    target_seconds=target_seconds,
                    distance_m=int(round(option.length_m)),
                    encoded_polyline=option.encoded,
                    profile={
                        "distance": [round(v, 1) for v in option.geometry.cum_distance],
                        "time": [round(v, 1) for v in option.geometry.cum_time],
                        "limits": [round(v, 2) for v in option.geometry.limits],
                    },
                    demo=is_demo,
                )
                run_id = created["id"]
                started_at = created["started_at"]
            except RELAY_ERRORS:
                run_id = None

        if run_id is None:
            # No database is a supported state: the drive still happens, it just is not recorded.
            run_id = str(uuid.uuid4())

        state = {
            "created": time.time(),
            "started": time.monotonic(),
            "target": target_seconds,
            "snapshot": option.geometry,
            "active": option.geometry,
            "banked_m": 0.0,
            "along_m": 0.0,
            "hint": 0,
            "over_limit_s": 0.0,
            "max_speed": 0.0,
            "speed_sum": 0.0,
            "speed_n": 0,
            "last_t": None,
            "status": "running",
            "void_reason": "",
            "reroutes": 0,
            "persona": option.persona,
            "signature": signature,
            "route_id": route_id,
            "user_sub": sub,
            "demo": is_demo,
            "persisted": started_at is not None,
            "factor": factor,
            "destination": offer["destination"],
            "distance_m": option.length_m,
        }
        with _lock:
            _prune(_runs, RUN_TTL_SECONDS, MAX_RUNS)
            _runs[run_id] = state

        return jsonify(
            runId=run_id,
            targetSeconds=target_seconds,
            distanceM=int(round(option.length_m)),
            persona=option.persona,
            simulated=simulated,
            speedFactor=factor,
            demo=is_demo,
            recorded=state["persisted"],
            destination=offer["destination"],
            route=option.as_json(include_profile=True),
        )

    def _elapsed(state: dict) -> float:
        """Wall clock since Start, scaled only for an explicitly simulated run."""
        return (time.monotonic() - state["started"]) * state["factor"]

    def _snapshot(state: dict, run_id: str) -> dict:
        active: pace.RouteGeometry = state["active"]
        elapsed = _elapsed(state)
        travelled = state["banked_m"] + state["along_m"]
        eta_remaining = active.eta_remaining(state["along_m"])
        time_remaining = state["target"] - elapsed
        return {
            "runId": run_id,
            "status": state["status"],
            "voidReason": state["void_reason"],
            "elapsedSeconds": round(elapsed, 1),
            "remainingSeconds": round(time_remaining, 1),
            "etaRemainingSeconds": round(eta_remaining, 1),
            "deltaSeconds": round(pace.delta_seconds(eta_remaining, time_remaining), 1),
            "travelledM": round(travelled),
            "progress": round(min(1.0, travelled / state["distance_m"]), 4)
            if state["distance_m"]
            else 0.0,
            "overLimitSeconds": round(state["over_limit_s"]),
            # Sustained speeding is reported, not punished — see scoring.void_reason. The client
            # raises a warning off this flag, and the run carries on.
            "speedWarning": state["over_limit_s"] >= scoring.OVER_LIMIT_WARN_SECONDS,
            "rerouteCount": state["reroutes"],
        }

    @bp.route("/api/runs/<run_id>/samples", methods=["POST"])
    def samples(run_id: str):
        """Ingest GPS fixes. The server is the authority on progress, speeding and the clock."""
        with _lock:
            state = _runs.get(run_id)
        if not state:
            return jsonify(error="That run is no longer active."), 410
        if state["status"] != "running":
            return jsonify(**_snapshot(state, run_id))

        payload = request.get_json(silent=True) or {}
        fixes = payload.get("samples")
        if not isinstance(fixes, list):
            fixes = []

        active: pace.RouteGeometry = state["active"]
        stored: list[dict] = []
        off_route = False
        for fix in fixes[:120]:
            try:
                lat = float(fix["lat"])
                lng = float(fix["lng"])
            except (KeyError, TypeError, ValueError):
                continue
            try:
                speed = max(0.0, float(fix.get("speed") or 0.0))
            except (TypeError, ValueError):
                speed = 0.0
            try:
                t = float(fix.get("t") or 0.0)
            except (TypeError, ValueError):
                t = 0.0

            index, along, offset = active.locate(lat, lng, state["hint"])
            if offset <= pace.OFF_ROUTE_METRES:
                state["hint"] = index
                # Never let a noisy fix drag progress backwards along the line.
                state["along_m"] = max(state["along_m"], along)
                off_route = False
            else:
                off_route = True

            limit = active.limit_at(state["along_m"])
            gap = 0.0
            if state["last_t"] is not None:
                gap = max(0.0, min(MAX_SAMPLE_GAP_SECONDS, t - state["last_t"]))
            state["last_t"] = t

            if scoring.is_over_limit(speed, limit):
                state["over_limit_s"] += gap
            state["max_speed"] = max(state["max_speed"], speed)
            state["speed_sum"] += speed
            state["speed_n"] += 1
            stored.append({"t": t, "lat": lat, "lng": lng, "speed": speed, "limit": limit})

        reason = scoring.void_reason(state["over_limit_s"], state["max_speed"])
        if reason:
            state["status"] = "void"
            state["void_reason"] = reason

        if state["persisted"]:
            try:
                store.add_samples(run_id, stored[::4] or stored[:1])
                store.update_progress(
                    run_id,
                    travelled_m=int(state["banked_m"] + state["along_m"]),
                    over_limit_seconds=int(state["over_limit_s"]),
                    max_speed_mps=state["max_speed"],
                    avg_speed_mps=(
                        state["speed_sum"] / state["speed_n"] if state["speed_n"] else 0.0
                    ),
                )
            except RELAY_ERRORS:
                state["persisted"] = False

        snapshot = _snapshot(state, run_id)
        snapshot["offRoute"] = off_route
        snapshot["limitMps"] = active.limit_at(state["along_m"])
        snapshot["arrived"] = (
            state["banked_m"] + state["along_m"]
        ) >= state["distance_m"] - ARRIVAL_METRES
        return jsonify(**snapshot)

    @bp.route("/api/runs/<run_id>/telemetry", methods=["POST"])
    def telemetry_post(run_id: str):
        """Diagnostic events from the drive. Best-effort by design.

        Turn-by-turn either feels right on a real road or it doesn't, and there is no way to tell
        from a simulator — this is the instrument that says which. It is deliberately the least
        important request the app makes: it never blocks, never affects the run, and its failure is
        reported as `stored: 0` rather than an error, because a driver losing guidance to a
        telemetry outage would be the exact opposite of the point.
        """
        payload = request.get_json(silent=True) or {}
        events = payload.get("events")
        if not isinstance(events, list) or not events:
            return jsonify(stored=0)

        user = _user()
        try:
            stored = store.add_telemetry(
                run_id, events[:MAX_TELEMETRY_BATCH], user["sub"] if user else None
            )
        except RELAY_ERRORS:
            return jsonify(stored=0, recorded=False)
        return jsonify(stored=stored, recorded=True)

    @bp.route("/api/runs/<run_id>/telemetry", methods=["GET"])
    def telemetry_get(run_id: str):
        """The trace, and — more usefully — a diagnosis of it.

        `summary.concerns` is the reason this endpoint exists: it turns a few thousand rows into a
        short list of plain-English candidates for what went wrong, so "the directions were off"
        can be answered without reading raw fixes.
        """
        try:
            events = store.telemetry_for(run_id)
        except RELAY_ERRORS:
            return jsonify(error="Telemetry is unavailable."), 503
        summary = store.diagnose(events)
        if request.args.get("summary") == "1":
            return jsonify(runId=run_id, summary=summary)
        return jsonify(runId=run_id, summary=summary, events=events)

    @bp.route("/api/runs/<run_id>/reroute", methods=["POST"])
    def reroute(run_id: str):
        """Off course: new guidance to the same destination. **The clock does not flinch.**"""
        with _lock:
            state = _runs.get(run_id)
        if not state:
            return jsonify(error="That run is no longer active."), 410

        payload = request.get_json(silent=True) or {}
        position = _coords(payload, "position")
        if position is None:
            return jsonify(error="Where are you?"), 400

        destination = (state["destination"]["lat"], state["destination"]["lng"])
        if here.is_enabled() and not state["demo"]:
            try:
                options = route.parse_response(
                    here.fetch_routes(position, destination, alternatives=0)
                )
            except here.HereError as exc:
                return jsonify(error=str(exc)), exc.status
            leg = options[0] if options else None
        else:
            leg = demo.leg(position, destination)

        if leg is None:
            return jsonify(error="Could not find a way back."), 404

        # Everything that changes here is guidance. `state["target"]` and `state["started"]` are
        # deliberately absent from this block — that is the whole rule.
        state["banked_m"] += state["along_m"]
        state["active"] = leg.geometry
        state["along_m"] = 0.0
        state["hint"] = 0
        state["reroutes"] += 1
        state["distance_m"] = state["banked_m"] + leg.length_m

        if state["persisted"]:
            try:
                store.count_reroute(run_id)
            except RELAY_ERRORS:
                state["persisted"] = False

        snapshot = _snapshot(state, run_id)
        snapshot["route"] = leg.as_json(include_profile=True)
        snapshot["targetSeconds"] = state["target"]
        return jsonify(**snapshot)

    @bp.route("/api/runs/<run_id>/finish", methods=["POST"])
    def finish(run_id: str):
        """Cross the line. ``actual`` is server wall clock; ``delta`` is against the locked target."""
        with _lock:
            state = _runs.pop(run_id, None)
        if not state:
            return jsonify(error="That run is no longer active."), 410

        payload = request.get_json(silent=True) or {}
        abandoned = bool(payload.get("abandoned"))

        actual = _elapsed(state)
        target = state["target"]
        delta = actual - target
        reason = state["void_reason"] or scoring.void_reason(
            state["over_limit_s"], state["max_speed"]
        )
        if abandoned and not reason:
            reason = scoring.VOID_ABANDONED
        status = "void" if reason else "finished"

        streak = 0
        sub = state["user_sub"]
        if sub and db.is_configured():
            try:
                streak = store.streak_for(sub)
            except RELAY_ERRORS:
                streak = 0

        points = scoring.score(
            target_seconds=target,
            actual_seconds=actual,
            persona=state["persona"],
            streak=streak,
            voided=status == "void",
        )
        if state["demo"]:
            points = 0  # a simulated or demo drive is for learning the game, not for the board

        if state["persisted"]:
            try:
                store.finish_run(
                    run_id,
                    actual_seconds=int(round(actual)),
                    delta_seconds=int(round(delta)),
                    status=status,
                    void_reason=reason,
                    points=points,
                    travelled_m=int(state["banked_m"] + state["along_m"]),
                    over_limit_seconds=int(state["over_limit_s"]),
                    max_speed_mps=state["max_speed"],
                    avg_speed_mps=(
                        state["speed_sum"] / state["speed_n"] if state["speed_n"] else 0.0
                    ),
                )
            except RELAY_ERRORS:
                pass

        board = []
        if db.is_configured():
            try:
                board = store.leaderboard(state["signature"], viewer_sub=sub)
            except RELAY_ERRORS:
                board = []

        return jsonify(
            runId=run_id,
            status=status,
            voidReason=reason,
            targetSeconds=target,
            actualSeconds=int(round(actual)),
            deltaSeconds=int(round(delta)),
            points=points,
            streak=streak,
            demo=state["demo"],
            rerouteCount=state["reroutes"],
            overLimitSeconds=int(state["over_limit_s"]),
            maxSpeedMps=round(state["max_speed"], 1),
            distanceM=int(state["banked_m"] + state["along_m"]),
            verdict=scoring.summarise(target_seconds=target, actual_seconds=actual),
            signature=state["signature"],
            leaderboard=board,
        )

    # ------------------------------------------------------------------------------ social

    @bp.route("/api/leaderboard")
    def board():
        signature = (request.args.get("signature") or "").strip()
        scope = "friends" if request.args.get("scope") == "friends" else "global"
        if not signature:
            return jsonify(rows=[], scope=scope)
        try:
            return jsonify(
                rows=store.leaderboard(signature, viewer_sub=_sub(), scope=scope), scope=scope
            )
        except RELAY_ERRORS:
            return jsonify(rows=[], scope=scope, unavailable=True)

    @bp.route("/api/me")
    def me():
        user = _user()
        if not user:
            return jsonify(signedIn=False, authEnabled=auth.is_configured())
        try:
            profile = store.ensure_profile(user)
            return jsonify(
                signedIn=True,
                handle=profile["handle"],
                name=profile["display_name"],
                avatar=profile.get("avatar_url") or user.get("picture") or "",
                stats=store.stats(user["sub"]),
                history=store.history(user["sub"]),
                friends=store.list_friends(user["sub"]),
            )
        except RELAY_ERRORS:
            return jsonify(
                signedIn=True,
                handle="",
                name=user.get("name") or "",
                avatar=user.get("picture") or "",
                unavailable=True,
            )

    @bp.route("/api/friends", methods=["POST"])
    def add_friend():
        sub = _sub()
        if not sub:
            return jsonify(error="Sign in to follow other drivers."), 401
        handle = ((request.get_json(silent=True) or {}).get("handle") or "").strip().lower()
        if not handle:
            return jsonify(error="Which handle?"), 400
        try:
            return jsonify(friend=store.follow(sub, handle), friends=store.list_friends(sub))
        except LookupError as exc:
            return jsonify(error=str(exc)), 404
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except RELAY_ERRORS:
            return jsonify(error="Leaderboards are unavailable right now."), 503

    @bp.route("/api/friends/<handle>", methods=["DELETE"])
    def remove_friend(handle: str):
        sub = _sub()
        if not sub:
            return jsonify(error="Sign in to manage who you follow."), 401
        try:
            store.unfollow(sub, handle)
            return jsonify(friends=store.list_friends(sub))
        except RELAY_ERRORS:
            return jsonify(error="Leaderboards are unavailable right now."), 503
