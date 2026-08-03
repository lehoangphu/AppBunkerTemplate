/* LegalRally — the whole game, client side.
 *
 * The rule that shapes this file: **once the challenge is accepted it is a race against time.** The
 * countdown is wall clock from the moment you hit Start and nothing re-estimates it — not traffic,
 * not a stop, and not going off course. Off course re-routes the *guidance*; the clock does not
 * flinch. The only thing that adapts is the pace number, and only as "will I make it":
 *
 *     delta = eta_remaining - time_remaining
 *
 * Pace is computed locally on every GPS fix so the driver gets an instant answer, and fixes are
 * batched to the server every few seconds. The server is the authority: it owns the clock, decides
 * whether a run is void, and its reply re-anchors the local one. Nothing here can invent a target.
 */
(function () {
  "use strict";

  var API = "/legalrally/api";

  // ── Flexible polyline (HERE's own format, not Google's) ─────────────────────────────────────
  var DECODING_TABLE = [
    62, -1, -1, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, -1, -1, -1, -1, -1, -1, -1,
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21,
    22, 23, 24, 25, -1, -1, -1, -1, 63, -1, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35,
    36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51
  ];

  function decodePolyline(encoded) {
    if (!encoded) return [];
    var values = [];
    var result = 0;
    var shift = 0;
    for (var i = 0; i < encoded.length; i += 1) {
      var index = encoded.charCodeAt(i) - 45;
      var value = index >= 0 && index < DECODING_TABLE.length ? DECODING_TABLE[index] : -1;
      if (value < 0) return [];
      // Multiplication rather than << : a precision-7 delta can exceed 32 bits and shifts wrap.
      result += (value & 0x1f) * Math.pow(2, shift);
      if (value & 0x20) {
        shift += 5;
      } else {
        values.push(result);
        result = 0;
        shift = 0;
      }
    }
    if (values.length < 2 || values[0] !== 1) return [];
    var header = values[1];
    var factor = Math.pow(10, header & 15);
    var thirdDim = (header >> 4) & 7;
    var stride = thirdDim ? 3 : 2;
    var points = [];
    var lat = 0;
    var lng = 0;
    for (var v = 2; v + 1 < values.length; v += stride) {
      lat += unzig(values[v]);
      lng += unzig(values[v + 1]);
      points.push([lat / factor, lng / factor]);
    }
    return points;
  }

  function unzig(value) {
    return value % 2 === 1 ? -(value + 1) / 2 : value / 2;
  }

  // ── Geometry ────────────────────────────────────────────────────────────────────────────────
  var OFF_ROUTE_M = 60;
  var ARRIVAL_M = 70;

  function metresBetween(a, b) {
    var latScale = 111320;
    var lngScale = latScale * Math.cos((a[0] * Math.PI) / 180);
    var dy = (b[0] - a[0]) * latScale;
    var dx = (b[1] - a[1]) * lngScale;
    return Math.sqrt(dx * dx + dy * dy);
  }

  function projectOnSegment(p, a, b) {
    var latScale = 111320;
    var lngScale = latScale * Math.cos((a[0] * Math.PI) / 180);
    var bx = (b[1] - a[1]) * lngScale;
    var by = (b[0] - a[0]) * latScale;
    var px = (p[1] - a[1]) * lngScale;
    var py = (p[0] - a[0]) * latScale;
    var denom = bx * bx + by * by;
    if (denom <= 0) return { t: 0, offset: Math.sqrt(px * px + py * py) };
    var t = Math.max(0, Math.min(1, (px * bx + py * by) / denom));
    var cx = bx * t;
    var cy = by * t;
    return { t: t, offset: Math.sqrt((px - cx) * (px - cx) + (py - cy) * (py - cy)) };
  }

  /* Snap a fix to the route. Searches a window around the last known vertex, then the whole line
     if that window looks wrong — which is what recovers after a re-route or a GPS jump. */
  function locate(route, lat, lng, hint) {
    var points = route.points;
    if (points.length < 2) return { index: 0, along: 0, offset: 0 };
    var best = scan(route, [lat, lng], Math.max(0, hint - 5), Math.min(points.length - 1, hint + 80));
    if (best.offset > OFF_ROUTE_M) {
      var whole = scan(route, [lat, lng], 0, points.length - 1);
      if (whole.offset < best.offset) best = whole;
    }
    return best;
  }

  function scan(route, fix, start, end) {
    var best = { index: start, along: route.cumDistance[start] || 0, offset: Infinity };
    for (var i = start; i < Math.min(end, route.points.length - 1); i += 1) {
      var hit = projectOnSegment(fix, route.points[i], route.points[i + 1]);
      if (hit.offset < best.offset) {
        var span = route.cumDistance[i + 1] - route.cumDistance[i];
        best = { index: i, along: route.cumDistance[i] + span * hit.t, offset: hit.offset };
      }
    }
    return best;
  }

  function lastNotAbove(values, target) {
    if (!values.length) return 0;
    if (target <= values[0]) return 0;
    var high = values.length - 1;
    if (target >= values[high]) return high;
    var low = 0;
    while (low < high - 1) {
      var mid = (low + high) >> 1;
      if (values[mid] <= target) low = mid;
      else high = mid;
    }
    return low;
  }

  function interpolate(xs, ys, x) {
    if (!xs.length) return 0;
    if (x <= xs[0]) return ys[0];
    if (x >= xs[xs.length - 1]) return ys[ys.length - 1];
    var i = lastNotAbove(xs, x);
    var x0 = xs[i];
    var x1 = xs[Math.min(i + 1, xs.length - 1)];
    var y0 = ys[i];
    var y1 = ys[Math.min(i + 1, ys.length - 1)];
    if (x1 <= x0) return y0;
    return y0 + ((y1 - y0) * (x - x0)) / (x1 - x0);
  }

  function buildRoute(payload) {
    var profile = payload.profile || {};
    return {
      points: decodePolyline(payload.polyline),
      cumDistance: profile.distance || [],
      cumTime: profile.time || [],
      limits: profile.limits || [],
      maneuvers: payload.maneuvers || [],
      totalDistance: payload.distanceM || 0,
      totalTime: (profile.time || [0])[(profile.time || [0]).length - 1] || 0
    };
  }

  function etaRemaining(route, along) {
    return Math.max(0, route.totalTime - interpolate(route.cumDistance, route.cumTime, along));
  }

  function limitAt(route, along) {
    if (!route.limits.length) return 0;
    var i = Math.min(lastNotAbove(route.cumDistance, along), route.limits.length - 1);
    return route.limits[i] || 0;
  }

  // ── Formatting ──────────────────────────────────────────────────────────────────────────────
  function clock(seconds) {
    var total = Math.max(0, Math.round(seconds));
    var h = Math.floor(total / 3600);
    var m = Math.floor((total % 3600) / 60);
    var s = total % 60;
    var mm = h ? String(m).padStart(2, "0") : String(m);
    return (h ? h + ":" : "") + mm + ":" + String(s).padStart(2, "0");
  }

  function signed(seconds) {
    var sign = seconds >= 0 ? "+" : "-";
    var total = Math.abs(Math.round(seconds));
    return (
      sign +
      String(Math.floor(total / 60)).padStart(2, "0") +
      ":" +
      String(total % 60).padStart(2, "0")
    );
  }

  var units = localStorage.getItem("lr-units") || (/^en-US/i.test(navigator.language || "") ? "imperial" : "metric");

  function speed(mps) {
    if (!mps) return units === "imperial" ? "0 mph" : "0 km/h";
    return units === "imperial"
      ? Math.round(mps * 2.23694) + " mph"
      : Math.round(mps * 3.6) + " km/h";
  }

  function distance(metres) {
    if (units === "imperial") {
      var miles = metres / 1609.34;
      return miles < 0.2 ? Math.round(metres * 3.28084) + " ft" : miles.toFixed(1) + " mi";
    }
    return metres < 950 ? Math.round(metres / 10) * 10 + " m" : (metres / 1000).toFixed(1) + " km";
  }

  var ICONS = {
    depart: "▲", arrive: "◉", turn: "↱", continue: "↑", roundaboutExit: "↻",
    ramp: "↗", merge: "⤳", exit: "↘", keep: "↗", uTurn: "↺"
  };

  function iconFor(action) {
    var key = String(action || "").toLowerCase();
    if (key.indexOf("left") !== -1) return "↰";
    if (key.indexOf("right") !== -1) return "↱";
    if (key.indexOf("roundabout") !== -1) return ICONS.roundaboutExit;
    if (key.indexOf("ramp") !== -1 || key.indexOf("merge") !== -1) return ICONS.merge;
    if (key.indexOf("arrive") !== -1) return ICONS.arrive;
    if (key.indexOf("depart") !== -1) return ICONS.depart;
    if (key.indexOf("uturn") !== -1) return ICONS.uTurn;
    return ICONS.continue;
  }

  // ── DOM ─────────────────────────────────────────────────────────────────────────────────────
  var el = {};
  ["lr", "lr-consent", "lr-consent-accept", "lr-plan", "lr-drive", "lr-result", "lr-origin",
   "lr-locate", "lr-dest", "lr-suggest", "lr-find", "lr-plan-note", "lr-options", "lr-clock",
   "lr-pace", "lr-target", "lr-maneuver-icon", "lr-maneuver-text", "lr-maneuver-dist", "lr-speed",
   "lr-limit", "lr-limit-gauge", "lr-left", "lr-progress-fill", "lr-warn", "lr-mute", "lr-stop",
   "lr-drive-note", "lr-verdict", "lr-actual", "lr-target-out", "lr-delta", "lr-points",
   "lr-result-note", "lr-again", "lr-board", "lr-board-note", "lr-scope", "lr-attribution",
   "lr-showrules", "lr-profile", "lr-profile-card"].forEach(function (id) {
    el[id] = document.getElementById(id);
  });

  function show(screen) {
    el["lr"].dataset.screen = screen;
    el["lr-plan"].hidden = screen !== "plan";
    el["lr-drive"].hidden = screen !== "drive";
    el["lr-result"].hidden = screen !== "result";
  }

  // ── State ───────────────────────────────────────────────────────────────────────────────────
  var config = { enabled: false, relay: false, signedIn: false };
  var origin = null;
  var destination = null;
  var offers = [];
  var run = null;
  var timer = null;
  var watchId = null;
  var simTimer = null;
  var wakeLock = null;
  var muted = localStorage.getItem("lr-muted") === "1";

  function post(path, body) {
    return fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) throw new Error(data.error || "Something went wrong.");
        return data;
      });
    });
  }

  // ── Consent ─────────────────────────────────────────────────────────────────────────────────
  function needsConsent() {
    return localStorage.getItem("lr-consent") !== "1";
  }

  el["lr-consent-accept"].addEventListener("click", function () {
    localStorage.setItem("lr-consent", "1");
    el["lr-consent"].hidden = true;
    post("/consent", {}).catch(function () {});
    startLocating();
  });

  el["lr-showrules"].addEventListener("click", function () {
    el["lr-consent"].hidden = false;
  });

  // ── Location ────────────────────────────────────────────────────────────────────────────────
  function startLocating() {
    if (!navigator.geolocation) {
      el["lr-origin"].value = "";
      el["lr-origin"].placeholder = "This browser has no location support";
      el["lr-plan-note"].textContent = "Without location the drive cannot be scored.";
      return;
    }
    el["lr-origin"].placeholder = "Finding you…";
    navigator.geolocation.getCurrentPosition(
      function (position) {
        origin = { lat: position.coords.latitude, lng: position.coords.longitude, label: "" };
        el["lr-origin"].value =
          origin.lat.toFixed(4) + ", " + origin.lng.toFixed(4);
        el["lr-plan-note"].textContent = config.enabled
          ? ""
          : "Live routing is not configured, so these are demo roads — the game plays exactly the same.";
      },
      function (error) {
        el["lr-origin"].value = "";
        el["lr-origin"].placeholder =
          error.code === 1 ? "Location permission denied" : "Could not find you";
        el["lr-plan-note"].textContent =
          "LegalRally needs your location to time a drive. Allow it and tap ◎ to try again.";
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 }
    );
  }

  el["lr-locate"].addEventListener("click", startLocating);

  // ── Destination search ──────────────────────────────────────────────────────────────────────
  var suggestTimer = null;
  el["lr-dest"].addEventListener("input", function () {
    destination = null;
    clearTimeout(suggestTimer);
    var query = el["lr-dest"].value.trim();
    if (query.length < 2) {
      el["lr-suggest"].hidden = true;
      return;
    }
    suggestTimer = setTimeout(function () {
      var url = API + "/suggest?q=" + encodeURIComponent(query);
      if (origin) url += "&lat=" + origin.lat + "&lng=" + origin.lng;
      fetch(url)
        .then(function (r) { return r.json(); })
        .then(renderSuggestions)
        .catch(function () { el["lr-suggest"].hidden = true; });
    }, 260);
  });

  function renderSuggestions(data) {
    var items = data.items || [];
    el["lr-suggest"].innerHTML = "";
    if (!items.length) {
      el["lr-suggest"].hidden = true;
      if (!data.live) {
        el["lr-plan-note"].textContent =
          "Destination search needs a routing key. Tap Find routes for a demo commute from here.";
      }
      return;
    }
    items.forEach(function (item) {
      var li = document.createElement("li");
      var button = document.createElement("button");
      button.type = "button";
      button.innerHTML = "";
      button.appendChild(document.createTextNode(item.title));
      if (item.label) {
        var small = document.createElement("small");
        small.textContent = item.label;
        button.appendChild(small);
      }
      button.addEventListener("click", function () {
        destination = { lat: item.lat, lng: item.lng, label: item.title };
        el["lr-dest"].value = item.title;
        el["lr-suggest"].hidden = true;
      });
      li.appendChild(button);
      el["lr-suggest"].appendChild(li);
    });
    el["lr-suggest"].hidden = false;
  }

  // ── Planning ────────────────────────────────────────────────────────────────────────────────
  el["lr-find"].addEventListener("click", function () {
    if (!origin) {
      el["lr-plan-note"].textContent = "I need to know where you are first — tap ◎.";
      return;
    }
    el["lr-find"].disabled = true;
    el["lr-plan-note"].textContent = "Asking for live traffic…";
    post("/routes", { origin: origin, destination: destination })
      .then(function (data) {
        offers = data.options || [];
        destination = data.destination || destination;
        renderOptions(data);
        el["lr-plan-note"].textContent = data.live
          ? "Times are live. They stop being live the second you hit Start — that is the game."
          : "Demo roads — the geometry is invented, so these can only be test driven. "
            + "Live routing needs a HERE API key.";
        el["lr-attribution"].textContent = data.attribution || "";
      })
      .catch(function (error) {
        el["lr-plan-note"].textContent = error.message;
      })
      .then(function () {
        el["lr-find"].disabled = false;
      });
  });

  function renderOptions(data) {
    el["lr-options"].innerHTML = "";
    offers.forEach(function (option) {
      var card = document.createElement("article");
      card.className = "lr-option";

      var top = document.createElement("div");
      top.className = "lr-option-top";
      var name = document.createElement("h2");
      name.className = "lr-option-name";
      name.textContent = option.name;
      var eta = document.createElement("span");
      eta.className = "lr-option-eta";
      eta.textContent = clock(option.targetSeconds);
      top.appendChild(name);
      top.appendChild(eta);
      card.appendChild(top);

      var tag = document.createElement("p");
      tag.className = "lr-option-tag";
      tag.textContent = option.tagline;
      if (option.also && option.also.length) {
        tag.textContent += " Also the " + option.also.join(" and the ") + ".";
      }
      card.appendChild(tag);

      var facts = document.createElement("div");
      facts.className = "lr-option-facts";
      addChip(facts, distance(option.distanceM));
      addChip(facts, Math.round(option.motorwayShare * 100) + "% motorway");
      if (option.trafficDelaySeconds > 30) {
        addChip(facts, "+" + clock(option.trafficDelaySeconds) + " traffic", "lr-chip-delay");
      }
      card.appendChild(facts);

      // A demo route is synthesised geometry, so it is replayable but not drivable — the Start
      // button is withheld entirely rather than offered and then refused. The server refuses it
      // too; this is only so the page never promises something it cannot safely deliver.
      if (!option.demo) {
        var start = document.createElement("button");
        start.className = "lr-btn lr-btn-primary lr-btn-block";
        start.type = "button";
        start.textContent = "Start — lock " + clock(option.targetSeconds);
        start.addEventListener("click", function () { begin(option, false); });
        card.appendChild(start);
      }

      var sim = document.createElement("button");
      sim.className = "lr-btn lr-btn-block" + (option.demo ? " lr-btn-primary" : "");
      sim.type = "button";
      sim.textContent = "Test drive (simulated)";
      sim.title = "Replays this route at 20× so you can see the game without driving. Never scored.";
      sim.addEventListener("click", function () { begin(option, true); });
      card.appendChild(sim);

      el["lr-options"].appendChild(card);
    });
  }

  function addChip(parent, text, extra) {
    var chip = document.createElement("span");
    chip.className = "lr-chip" + (extra ? " " + extra : "");
    chip.textContent = text;
    parent.appendChild(chip);
  }

  // ── The challenge ───────────────────────────────────────────────────────────────────────────
  function begin(option, simulated) {
    post("/runs", {
      offerId: option.offerId,
      simulated: simulated,
      speedFactor: simulated ? 20 : 1
    })
      .then(function (data) {
        run = {
          id: data.runId,
          target: data.targetSeconds,
          factor: data.speedFactor || 1,
          simulated: !!simulated,
          recorded: !!data.recorded,
          signature: null,
          startedAt: Date.now(),
          route: buildRoute(data.route),
          hint: 0,
          alongM: 0,
          bankedM: 0,
          totalM: data.distanceM,
          maneuver: 0,
          spoken: -1,
          offRouteStreak: 0,
          rerouting: false,
          pending: [],
          lastPost: Date.now(),
          status: "running",
          voidReason: "",
          lastSpeed: 0,
          limit: 0,
          finished: false
        };
        el["lr-target"].textContent = clock(run.target);
        el["lr-warn"].hidden = true;
        el["lr-warn"].classList.remove("is-void");
        el["lr-drive-note"].textContent = run.simulated
          ? "Simulated drive at " + run.factor + "×. Never scored, never on a leaderboard."
          : run.recorded
            ? ""
            : "No database, so this run will not be recorded. The drive still counts for you.";
        setMuted(muted);
        show("drive");
        startClock();
        acquireWakeLock();
        if (simulated) startSimulation();
        else startWatching();
        speak("Target locked. " + clock(run.target) + ". Drive safely and stay within the limit.");
      })
      .catch(function (error) {
        el["lr-plan-note"].textContent = error.message;
      });
  }

  /* The countdown. Wall clock, from Start, full stop. Nothing in this function consults traffic,
     the route, or anything else that could revise it. */
  function startClock() {
    clearInterval(timer);
    timer = setInterval(function () {
      if (!run) return;
      var elapsed = ((Date.now() - run.startedAt) / 1000) * run.factor;
      var remaining = run.target - elapsed;
      el["lr-clock"].textContent = (remaining < 0 ? "-" : "") + clock(Math.abs(remaining));
      el["lr-clock"].classList.toggle("is-out", remaining < 0);
      paint();
    }, 250);
  }

  function elapsedSeconds() {
    return ((Date.now() - run.startedAt) / 1000) * run.factor;
  }

  function paint() {
    if (!run) return;
    var eta = etaRemaining(run.route, run.alongM);
    var remaining = run.target - elapsedSeconds();
    var delta = eta - remaining;
    el["lr-pace"].textContent = signed(delta);
    el["lr-pace"].classList.toggle("is-ahead", delta < -5);
    el["lr-pace"].classList.toggle("is-behind", delta > 5);
    el["lr-pace"].title = delta < 0 ? "Ahead of the target" : "Behind the target";

    var travelled = run.bankedM + run.alongM;
    var left = Math.max(0, run.totalM - travelled);
    el["lr-left"].textContent = distance(left);
    el["lr-progress-fill"].style.width =
      (run.totalM ? Math.min(100, (travelled / run.totalM) * 100) : 0) + "%";

    var limit = run.limit;
    el["lr-limit"].textContent = limit ? speed(limit) : "–";
    el["lr-speed"].textContent = speed(run.lastSpeed);
    var over = limit > 0 && run.lastSpeed > limit + 4;
    el["lr-limit-gauge"].classList.toggle("is-over", over);
    if (over && run.status === "running") {
      warn("Over the limit — sustained, this voids the run.", false);
    }
    paintManeuver();
  }

  function paintManeuver() {
    var list = run.route.maneuvers;
    if (!list.length) return;
    while (
      run.maneuver < list.length - 1 &&
      run.alongM >= (run.route.cumDistance[list[run.maneuver + 1].offset] || Infinity) - 15
    ) {
      run.maneuver += 1;
    }
    var current = list[Math.min(run.maneuver, list.length - 1)];
    var next = list[Math.min(run.maneuver + 1, list.length - 1)];
    var target = next === current ? current : next;
    var at = run.route.cumDistance[target.offset] || run.totalM;
    var away = Math.max(0, at - run.alongM);

    el["lr-maneuver-icon"].textContent = iconFor(target.action + " " + target.text);
    el["lr-maneuver-text"].textContent = target.text;
    el["lr-maneuver-dist"].textContent =
      (away < 20 ? "now" : "in " + distance(away)) + (target.road ? " · " + target.road : "");

    // Speak once, early enough to act on: about 15 seconds out, or 250 m if we have no speed yet.
    var lead = run.lastSpeed > 3 ? run.lastSpeed * 15 : 250;
    if (away <= lead && run.spoken !== run.maneuver + 1) {
      run.spoken = run.maneuver + 1;
      speak(target.text);
    }
  }

  function warn(text, isVoid) {
    el["lr-warn"].textContent = text;
    el["lr-warn"].hidden = false;
    el["lr-warn"].classList.toggle("is-void", !!isVoid);
  }

  // ── Position handling ───────────────────────────────────────────────────────────────────────
  function startWatching() {
    if (!navigator.geolocation) return;
    watchId = navigator.geolocation.watchPosition(
      function (position) {
        onFix(
          position.coords.latitude,
          position.coords.longitude,
          Math.max(0, position.coords.speed || 0)
        );
      },
      function () {
        el["lr-drive-note"].textContent = "Lost the GPS signal. The clock keeps running.";
      },
      { enableHighAccuracy: true, maximumAge: 1000, timeout: 20000 }
    );
  }

  function onFix(lat, lng, mps) {
    if (!run || run.finished) return;
    var hit = locate(run.route, lat, lng, run.hint);
    if (hit.offset <= OFF_ROUTE_M) {
      run.hint = hit.index;
      run.alongM = Math.max(run.alongM, hit.along);
      run.offRouteStreak = 0;
      el["lr"].classList.toggle("is-moving", mps > 1.5);
    } else {
      run.offRouteStreak += 1;
      if (run.offRouteStreak === 3) requestReroute(lat, lng);
    }
    run.lastSpeed = mps;
    run.limit = limitAt(run.route, run.alongM);
    run.pending.push({
      t: Math.round(elapsedSeconds()),
      lat: lat,
      lng: lng,
      speed: mps,
      limit: run.limit
    });
    paint();

    if (run.bankedM + run.alongM >= run.totalM - ARRIVAL_M) {
      finish(false);
      return;
    }
    if (run.pending.length >= 10 || Date.now() - run.lastPost > 8000) flush();
  }

  function flush() {
    if (!run || !run.pending.length || run.finished) return;
    var batch = run.pending;
    run.pending = [];
    run.lastPost = Date.now();
    post("/runs/" + run.id + "/samples", { samples: batch })
      .then(function (data) {
        if (!run) return;
        // Re-anchor the local clock to the server's, which is the authority.
        run.startedAt = Date.now() - (data.elapsedSeconds * 1000) / run.factor;
        if (data.status === "void" && run.status !== "void") {
          run.status = "void";
          run.voidReason = data.voidReason;
          warn(voidText(data.voidReason), true);
          speak("This run is void.");
        }
        if (data.arrived) finish(false);
      })
      .catch(function () {
        /* A dropped batch is not worth interrupting a drive for; the next one carries on. */
      });
  }

  function voidText(reason) {
    if (reason === "over_limit") return "Run void: sustained speeding. It will not be scored.";
    if (reason === "impossible_speed") return "Run void: that speed is not possible legally.";
    if (reason === "abandoned") return "Run void: ended before the finish.";
    return "Run void.";
  }

  /* Off course. New guidance, same clock — this is the promise the whole app is built on. */
  function requestReroute(lat, lng) {
    if (!run || run.rerouting) return;
    run.rerouting = true;
    warn("Off route — finding a new way. The clock does not stop.", false);
    speak("Off route. Recalculating. The clock keeps running.");
    post("/runs/" + run.id + "/reroute", { position: { lat: lat, lng: lng } })
      .then(function (data) {
        if (!run) return;
        run.bankedM += run.alongM;
        run.route = buildRoute(data.route);
        run.alongM = 0;
        run.hint = 0;
        run.maneuver = 0;
        run.spoken = -1;
        run.totalM = run.bankedM + (data.route.distanceM || 0);
        run.offRouteStreak = 0;
        el["lr-warn"].hidden = true;
        paint();
      })
      .catch(function () {
        warn("Could not find a new route. Head for the destination — the clock is still running.", false);
      })
      .then(function () {
        if (run) run.rerouting = false;
      });
  }

  // ── Simulated drive ─────────────────────────────────────────────────────────────────────────
  /* Walks the route at the plan's own pace, sped up, feeding the identical code path as real GPS.
     It exists so the game can be seen and tested without a car, and so a demo route is a real game
     rather than a screenshot. Simulated runs are marked demo and never reach a leaderboard. */
  function startSimulation() {
    var tick = 500;
    simTimer = setInterval(function () {
      if (!run || run.finished) return;
      var elapsed = elapsedSeconds();
      var target = interpolate(run.route.cumTime, run.route.cumDistance, elapsed);
      var step = Math.max(0, target - run.alongM);
      var index = Math.min(
        lastNotAbove(run.route.cumDistance, target),
        run.route.points.length - 1
      );
      var point = run.route.points[index] || [0, 0];
      var mps = step / ((tick / 1000) * run.factor);
      onFix(point[0], point[1], mps);
    }, tick);
  }

  // ── Wake lock ───────────────────────────────────────────────────────────────────────────────
  function acquireWakeLock() {
    if (!("wakeLock" in navigator)) {
      el["lr-drive-note"].textContent =
        el["lr-drive-note"].textContent ||
        "This browser cannot hold the screen awake — set auto-lock to Never.";
      return;
    }
    navigator.wakeLock
      .request("screen")
      .then(function (lock) { wakeLock = lock; })
      .catch(function () {});
  }

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible" && run && !run.finished) acquireWakeLock();
  });

  function releaseWakeLock() {
    if (wakeLock) {
      wakeLock.release().catch(function () {});
      wakeLock = null;
    }
  }

  // ── Voice ───────────────────────────────────────────────────────────────────────────────────
  function speak(text) {
    if (muted || !("speechSynthesis" in window) || !text) return;
    try {
      var utterance = new SpeechSynthesisUtterance(text);
      utterance.rate = 1.05;
      utterance.lang = navigator.language || "en-US";
      window.speechSynthesis.speak(utterance);
    } catch (error) {
      /* Voice is a nicety; never let it break the drive. */
    }
  }

  function setMuted(value) {
    muted = value;
    localStorage.setItem("lr-muted", value ? "1" : "0");
    el["lr-mute"].textContent = value ? "Voice off" : "Voice on";
    if (value && "speechSynthesis" in window) window.speechSynthesis.cancel();
  }

  el["lr-mute"].addEventListener("click", function () { setMuted(!muted); });
  el["lr-stop"].addEventListener("click", function () { finish(true); });

  // ── Finish ──────────────────────────────────────────────────────────────────────────────────
  function finish(abandoned) {
    if (!run || run.finished) return;
    run.finished = true;
    clearInterval(timer);
    clearInterval(simTimer);
    if (watchId !== null && navigator.geolocation) navigator.geolocation.clearWatch(watchId);
    watchId = null;
    releaseWakeLock();
    el["lr"].classList.remove("is-moving");

    var pending = run.pending;
    run.pending = [];
    var id = run.id;
    var send = pending.length
      ? post("/runs/" + id + "/samples", { samples: pending }).catch(function () {})
      : Promise.resolve();

    send
      .then(function () { return post("/runs/" + id + "/finish", { abandoned: abandoned }); })
      .then(showResult)
      .catch(function (error) {
        el["lr-result-note"].textContent = error.message;
        show("result");
      });
  }

  function showResult(data) {
    run = null;
    show("result");
    el["lr-verdict"].textContent =
      data.status === "void" ? voidText(data.voidReason) : data.verdict;
    el["lr-actual"].textContent = clock(data.actualSeconds);
    el["lr-target-out"].textContent = clock(data.targetSeconds);
    el["lr-delta"].textContent = signed(data.deltaSeconds);
    el["lr-delta"].classList.toggle("is-ahead", data.deltaSeconds < 0);
    el["lr-delta"].classList.toggle("is-behind", data.deltaSeconds > 0);
    el["lr-points"].textContent =
      data.status === "void"
        ? "0 points."
        : data.points + " points" + (data.streak > 1 ? " · " + data.streak + " run streak" : "") + ".";

    var notes = [];
    if (data.demo) notes.push("Demo or simulated run — not scored and not on any leaderboard.");
    if (data.rerouteCount) {
      notes.push(
        data.rerouteCount +
          (data.rerouteCount === 1 ? " re-route" : " re-routes") +
          " — no penalty, and no extra time either."
      );
    }
    if (data.overLimitSeconds > 5 && data.status !== "void") {
      notes.push(Math.round(data.overLimitSeconds) + "s over the limit. Sustained, that voids a run.");
    }
    el["lr-result-note"].textContent = notes.join(" ");

    lastSignature = data.signature;
    renderBoard(data.leaderboard || [], "global");
    loadProfile();
  }

  el["lr-again"].addEventListener("click", function () {
    show("plan");
    el["lr-options"].innerHTML = "";
    startLocating();
  });

  // ── Leaderboard ─────────────────────────────────────────────────────────────────────────────
  var lastSignature = null;

  el["lr-scope"].addEventListener("click", function (event) {
    var button = event.target.closest("button[data-scope]");
    if (!button || !lastSignature) return;
    Array.prototype.forEach.call(el["lr-scope"].children, function (child) {
      child.classList.toggle("is-on", child === button);
    });
    fetch(API + "/leaderboard?signature=" + lastSignature + "&scope=" + button.dataset.scope)
      .then(function (r) { return r.json(); })
      .then(function (data) { renderBoard(data.rows || [], data.scope, data.unavailable); })
      .catch(function () {});
  });

  function renderBoard(rows, scope, unavailable) {
    el["lr-board"].innerHTML = "";
    if (unavailable) {
      el["lr-board-note"].textContent = "Leaderboards need the database, which is unavailable.";
      return;
    }
    if (!rows.length) {
      el["lr-board-note"].textContent =
        scope === "friends"
          ? "Nobody you follow has driven this one yet."
          : config.signedIn
            ? "First one on the board. Drive it again to beat yourself."
            : "Sign in to put your time on the board.";
      return;
    }
    el["lr-board-note"].textContent = "";
    rows.forEach(function (row) {
      var li = document.createElement("li");
      if (row.you) li.className = "is-you";
      var rank = document.createElement("span");
      rank.className = "lr-rank";
      rank.textContent = row.rank;
      li.appendChild(rank);
      if (row.avatar) {
        var img = document.createElement("img");
        img.src = row.avatar;
        img.alt = "";
        img.referrerPolicy = "no-referrer";
        li.appendChild(img);
      }
      var who = document.createElement("span");
      who.className = "lr-who";
      who.textContent = row.name;
      li.appendChild(who);
      var best = document.createElement("span");
      best.textContent = clock(row.bestSeconds);
      li.appendChild(best);
      el["lr-board"].appendChild(li);
    });
  }

  // ── Profile ─────────────────────────────────────────────────────────────────────────────────
  function loadProfile() {
    fetch(API + "/me")
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data.signedIn || !data.stats) {
          el["lr-profile-card"].hidden = true;
          return;
        }
        el["lr-profile-card"].hidden = false;
        el["lr-profile"].innerHTML = "";
        [
          ["runs", data.stats.runs],
          ["points", data.stats.points],
          ["targets beaten", data.stats.targetsBeaten],
          ["rallies won", data.stats.ralliesWon],
          ["streak", data.stats.streak],
          ["distance", distance(data.stats.distanceM)]
        ].forEach(function (pair) {
          var cell = document.createElement("div");
          var value = document.createElement("span");
          value.className = "lr-big";
          value.textContent = pair[1];
          var label = document.createElement("span");
          label.className = "lr-small";
          label.textContent = pair[0];
          cell.appendChild(value);
          cell.appendChild(label);
          el["lr-profile"].appendChild(cell);
        });
      })
      .catch(function () {});
  }

  // Tapping a gauge flips units — the one setting worth having, and it needs no screen of its own.
  el["lr-limit-gauge"].addEventListener("click", function () {
    units = units === "imperial" ? "metric" : "imperial";
    localStorage.setItem("lr-units", units);
    if (run) paint();
  });

  // ── Boot ────────────────────────────────────────────────────────────────────────────────────
  fetch("/legalrally/config")
    .then(function (r) { return r.json(); })
    .then(function (data) {
      config = data;
      el["lr-attribution"].textContent = data.attribution || "";
      if (needsConsent()) el["lr-consent"].hidden = false;
      else startLocating();
      loadProfile();
    })
    .catch(function () {
      if (needsConsent()) el["lr-consent"].hidden = false;
      else startLocating();
    });

  if ("serviceWorker" in navigator && location.protocol === "https:") {
    navigator.serviceWorker.register("/legalrally/sw.js", { scope: "/legalrally/" }).catch(
      function () {}
    );
  }

  window.addEventListener("beforeunload", function () {
    if (run && !run.finished) flush();
  });
})();
