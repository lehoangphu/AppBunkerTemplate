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
   "lr-locate", "lr-dest", "lr-suggest", "lr-origin-suggest", "lr-find", "lr-plan-note",
   "lr-options", "lr-clock",
   "lr-pace", "lr-target", "lr-maneuver-icon", "lr-maneuver-text", "lr-maneuver-dist", "lr-speed",
   "lr-limit", "lr-limit-gauge", "lr-left", "lr-progress-fill", "lr-warn", "lr-mute", "lr-stop",
   "lr-back", "lr-restart", "lr-drive-dest",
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
  var config = { enabled: false, relay: false, voice: false, signedIn: false };
  var origin = null;
  var destination = null;
  var offers = [];
  var selectedOffer = 0;
  var run = null;
  /* Which `begin()` the drive screen belongs to. `run` alone cannot answer that: between
     `abandonQuietly()` nulling it and `POST /runs` resolving, `run` is null and every other guard in
     this file reads as "no drive in progress" — so ← Plan takes its no-run branch and leaves, and
     the reply then hauls the driver back into a brand new, server-side-live, scored run they walked
     away from. Every departure bumps this, so a reply can tell whether it is still wanted. Same
     defect class as the `var mine = run` guards in `flush()` and `requestReroute()`, in the one
     callback that creates `run` rather than reading it. */
  var beginGeneration = 0;
  var timer = null;
  var watchId = null;
  var simTimer = null;
  var wakeLock = null;
  var muted = localStorage.getItem("lr-muted") === "1";

  /* The last destination, remembered across visits. Rallying is a commute app: the same three or
     four places account for nearly every run, and re-typing one of them on a phone in a car park is
     the worst moment to ask anybody to type. Stored rather than merely held in a variable so it also
     survives the tab being closed — and restored into the *field* only, never auto-driven, so the
     driver still chooses. */
  var DEST_KEY = "lr-dest-last";

  function rememberDestination() {
    if (!destination || !destination.label) return;
    try {
      localStorage.setItem(DEST_KEY, JSON.stringify(destination));
    } catch (error) {
      /* Private mode, or a full quota. Losing the memory is not worth an error. */
    }
  }

  function recallDestination() {
    var raw = null;
    try {
      raw = localStorage.getItem(DEST_KEY);
    } catch (error) {
      return null;
    }
    if (!raw) return null;
    try {
      var place = JSON.parse(raw);
      if (place && typeof place.lat === "number" && typeof place.lng === "number" && place.label) {
        return place;
      }
    } catch (error) {
      /* Corrupt or from an older shape — ignore it. */
    }
    return null;
  }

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
      el["lr-origin"].placeholder = "Type an address to start from";
      el["lr-plan-note"].textContent =
        "This browser has no location support, so type where you are starting from.";
      return;
    }
    if (!el["lr-origin"].value) el["lr-origin"].placeholder = "Finding you…";
    navigator.geolocation.getCurrentPosition(
      function (position) {
        origin = { lat: position.coords.latitude, lng: position.coords.longitude, label: "" };
        el["lr-origin"].value =
          origin.lat.toFixed(4) + ", " + origin.lng.toFixed(4);
        el["lr-origin-suggest"].hidden = true;
        el["lr-plan-note"].textContent = config.enabled
          ? ""
          : "Live routing is not configured, so these are demo roads — the game plays exactly the same.";
      },
      function (error) {
        // Never leave the driver with a dead end: the field is typeable, so say so rather than
        // just reporting the failure. A denied permission used to end the app here.
        el["lr-origin"].placeholder = "Type an address to start from";
        el["lr-plan-note"].textContent =
          (error.code === 1 ? "Location permission is denied. " : "I could not find you. ")
          + "Type where you are starting from, or tap ◎ to try again.";
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 }
    );
  }

  el["lr-locate"].addEventListener("click", startLocating);

  // ── Place search, shared by both fields ─────────────────────────────────────────────────────
  /* "47.62, -122.35" is a legitimate way to name a place, and it is also exactly what this app
     puts in the origin box after a successful fix — so a driver who edits that value and retypes
     it must not be told it is not a place. Accepts an optional N/S/E/W suffix. */
  var COORD = /^\s*(-?\d+(?:\.\d+)?)\s*°?\s*([NnSs])?\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*°?\s*([EeWw])?\s*$/;

  function parseCoords(text) {
    var match = COORD.exec(text || "");
    if (!match) return null;
    var lat = parseFloat(match[1]);
    var lng = parseFloat(match[3]);
    if (match[2] && match[2].toLowerCase() === "s") lat = -Math.abs(lat);
    if (match[4] && match[4].toLowerCase() === "w") lng = -Math.abs(lng);
    if (!isFinite(lat) || !isFinite(lng)) return null;
    if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return null;
    return { lat: lat, lng: lng, label: lat.toFixed(4) + ", " + lng.toFixed(4) };
  }

  /* The motion lock. `.is-moving` greys out and un-taps every text field, but CSS alone is not a
     lock: `pointer-events: none` cannot stop a field that is *already* focused from receiving
     keystrokes, and on a phone the on-screen keyboard stays up. Both address boxes are typeable
     now — the origin used to be permanently `readonly`, which locked it by accident — so make the
     lock real by setting `readOnly` as well, and drop focus so the keyboard goes away. */
  function setMoving(moving) {
    el["lr"].classList.toggle("is-moving", moving);
    ["lr-origin", "lr-dest"].forEach(function (id) {
      var input = el[id];
      if (!input) return;
      input.readOnly = moving;
      if (moving && document.activeElement === input) input.blur();
    });
    if (moving) {
      // Cancel rather than merely hide: a search that was already in flight when the car started
      // moving would otherwise land and re-open the list over the drive screen.
      originSearch.cancel();
      destSearch.cancel();
    }
  }

  function searchPlaces(query, near) {
    var url = API + "/suggest?q=" + encodeURIComponent(query);
    if (near) url += "&lat=" + near.lat + "&lng=" + near.lng;
    return fetch(url).then(function (r) { return r.json(); });
  }

  /* Wire one text field to one suggestion list. Both ends of the journey behave identically, so
     they are the same code — the only difference is which variable the chosen place lands in.

     Returns a `cancel()`, because a debounce timer that nobody can stop is a bug: pressing Find
     within the debounce window would otherwise fire a search whose results pop open on top of the
     freshly rendered route cards, with nothing left to close them. */
  function wireSearch(inputId, listId, onPick, nearFn, afterPick) {
    var input = el[inputId];
    var list = el[listId];
    var timer = null;
    // Every request carries the generation it was issued in. Anything that makes an in-flight
    // reply irrelevant — a new keystroke, a pick, pressing Find — bumps this, and a reply from an
    // older generation is dropped. Without it a slow response lands after the driver has already
    // chosen a place and re-opens the list under a field that is no longer focused, so no `blur`
    // will ever close it and its only entries are answers to a query that has moved on.
    var generation = 0;

    function cancel() {
      clearTimeout(timer);
      timer = null;
      generation += 1;
      list.hidden = true;
    }

    input.addEventListener("input", function () {
      onPick(null);
      clearTimeout(timer);
      generation += 1;
      var mine = generation;
      var query = input.value.trim();
      var coords = parseCoords(query);
      if (coords) {
        // Typed coordinates need no lookup, and offering a suggestion list for them is noise.
        list.hidden = true;
        onPick(coords);
        return;
      }
      if (query.length < 2) {
        list.hidden = true;
        return;
      }
      timer = setTimeout(function () {
        searchPlaces(query, nearFn())
          .then(function (data) {
            if (mine !== generation) return;
            renderSuggestions(list, input, data, onPick, cancel, afterPick);
          })
          .catch(function () {
            if (mine === generation) list.hidden = true;
          });
      }, 260);
    });

    /* Clicking away should not leave a suggestion list floating over the page — but the list is
       *made of buttons*, so focus moving into it is a blur too. Hiding unconditionally would set
       `display: none` on the element that just took focus: tabbing to a suggestion and pressing
       Enter becomes impossible, and a mouse click held longer than the delay dies before `click`
       dispatches. So only hide once focus has genuinely left the whole widget. */
    input.addEventListener("blur", function () {
      setTimeout(function () {
        if (!list.contains(document.activeElement)) list.hidden = true;
      }, 180);
    });

    return { cancel: cancel };
  }

  function renderSuggestions(list, input, data, onPick, cancel, afterPick) {
    var items = data.items || [];
    list.innerHTML = "";
    if (!items.length) {
      list.hidden = true;
      if (!data.live) {
        el["lr-plan-note"].textContent =
          "Place search needs a routing key. Tap Find routes for a demo commute from here.";
      }
      return;
    }
    items.forEach(function (item) {
      var li = document.createElement("li");
      var button = document.createElement("button");
      button.type = "button";
      button.appendChild(document.createTextNode(item.title));
      if (item.label) {
        var small = document.createElement("small");
        small.textContent = item.label;
        button.appendChild(small);
      }
      button.addEventListener("click", function () {
        onPick({ lat: item.lat, lng: item.lng, label: item.title });
        input.value = item.title;
        // Retires any request still in flight as well as closing the list: one that lands after
        // this would re-open the list and offer to replace the place just chosen.
        cancel();
        // Blur first, or a phone keeps its keyboard up over the route cards that are about to
        // render. `afterPick` is only supplied for the destination — picking an *origin* is not a
        // statement that the plan is complete.
        input.blur();
        if (afterPick) afterPick();
      });
      li.appendChild(button);
      list.appendChild(li);
    });
    list.hidden = false;
  }

  var originSearch = wireSearch("lr-origin", "lr-origin-suggest",
    function (place) { origin = place; },
    function () { return destination; });

  var destSearch = wireSearch("lr-dest", "lr-suggest",
    function (place) { destination = place; },
    function () { return origin; },
    // Picking a destination is the whole of the plan, so ask for routes there and then. Deferred a
    // tick so the click that chose it has finished and `destination` is definitely set.
    function () { setTimeout(findRoutes, 0); });

  /* What a field holds when the driver never picked from the list. Typing an address and pressing
     Find is the obvious thing to do, so resolve it rather than refusing — the alternative is an
     error message telling somebody to do what they just did. */
  function resolve(inputId, current, near) {
    if (current) return Promise.resolve(current);
    var text = el[inputId].value.trim();
    if (!text) return Promise.resolve(null);
    var coords = parseCoords(text);
    if (coords) return Promise.resolve(coords);
    return searchPlaces(text, near)
      .then(function (data) {
        var first = (data.items || [])[0];
        if (!first) return null;
        el[inputId].value = first.title;
        return { lat: first.lat, lng: first.lng, label: first.title };
      })
      .catch(function () { return null; });
  }

  // ── Planning ────────────────────────────────────────────────────────────────────────────────

  /* The body of Find routes, as a function, because two things ask for routes: the button, and
     picking a destination from the suggestion list. Picking a place *is* saying where you are
     going, so making the driver then hunt for a second button was a step that carried no
     information. */
  function findRoutes() {
    if (el["lr-find"].disabled) return;
    // Cancels the pending debounce as well as hiding the lists. Pressing Find within 260 ms of a
    // keystroke would otherwise let a search fire, land on top of the route cards, and overwrite
    // the plan note with a message about place search.
    originSearch.cancel();
    destSearch.cancel();
    el["lr-find"].disabled = true;
    el["lr-plan-note"].textContent = "Looking that up…";

    return resolve("lr-origin", origin, destination)
      .then(function (from) {
        origin = from;
        if (!origin) {
          throw new Error(
            "I need to know where you are starting from — type an address, or tap ◎ to use your location."
          );
        }
        return resolve("lr-dest", destination, origin);
      })
      .then(function (to) {
        destination = to;
        el["lr-plan-note"].textContent = "Asking for live traffic…";
        return post("/routes", { origin: origin, destination: destination });
      })
      .then(function (data) {
        offers = data.options || [];
        destination = data.destination || destination;
        rememberDestination();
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
  }

  el["lr-find"].addEventListener("click", findRoutes);

  /* Emptying the option list means disposing the maps inside it first, or each one leaks an
     `H.Map`, its resize listener and its tile requests. There is more than one way to clear the
     list — a new search and "Drive again" — so both go through here rather than trusting each
     call site to remember. */
  function clearOptions() {
    if (window.LRMap) LRMap.clearCards();
    el["lr-options"].innerHTML = "";
  }

  function renderOptions(data) {
    clearOptions();

    selectedOffer = 0;

    offers.forEach(function (option, index) {
      var card = document.createElement("article");
      card.className = "lr-option";
      card.setAttribute("data-index", String(index));
      // The three facts a check needs to prove the personas were picked correctly, exposed as data
      // rather than left to be scraped back out of localised display text ("12.4 mi" / "20 km").
      card.setAttribute("data-persona", option.persona || "");
      card.setAttribute("data-distance", String(option.distanceM || 0));
      card.setAttribute("data-junctions", String(option.junctions || 0));
      if (index === selectedOffer) card.classList.add("is-selected");

      card.addEventListener("click", function (event) {
        if (event.target.closest("button")) return;
        selectOffer(index);
      });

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
        // `also` holds display names, and every one of them already begins with "The" -- prefixing
        // another article gave "Also the The Rally and the The Expressway" on the one screen a
        // driver reads before committing.
        tag.textContent += " Also " + option.also.join(" and ") + ".";
      }
      card.appendChild(tag);

      // Every route gets its own map. "81% motorway" and "backroads" are abstractions; the line on
      // the map is the actual choice being made, and it belongs next to the route it describes.
      var points = decodePolyline(option.polyline || "");
      var mapBox = null;
      if (window.LRMap && points.length > 1) {
        mapBox = document.createElement("div");
        mapBox.className = "lr-map lr-map-card";
        card.appendChild(mapBox);
      }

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
        start.addEventListener("click", function () { unlockAudio(); begin(option, false); });
        card.appendChild(start);
      }

      var sim = document.createElement("button");
      sim.className = "lr-btn lr-btn-block" + (option.demo ? " lr-btn-primary" : "");
      sim.type = "button";
      sim.textContent = "Test drive (simulated)";
      sim.title = "Replays this route at 20× so you can see the game without driving. Never scored.";
      sim.addEventListener("click", function () { unlockAudio(); begin(option, true); });
      card.appendChild(sim);

      el["lr-options"].appendChild(card);

      // Built only once the card is in the document: a HERE map measures its container when it is
      // created and renders nothing at all if that container is not laid out yet.
      if (mapBox) LRMap.card(mapBox, points, option.persona);
    });
  }

  function selectOffer(index) {
    selectedOffer = index;
    var cards = el["lr-options"].querySelectorAll(".lr-option");
    for (var i = 0; i < cards.length; i++) {
      cards[i].classList.toggle("is-selected", i === index);
    }
  }

  function addChip(parent, text, extra) {
    var chip = document.createElement("span");
    chip.className = "lr-chip" + (extra ? " " + extra : "");
    chip.textContent = text;
    parent.appendChild(chip);
  }

  // ── The challenge ───────────────────────────────────────────────────────────────────────────
  function begin(option, simulated, done) {
    var mine = ++beginGeneration;
    post("/runs", {
      offerId: option.offerId,
      simulated: simulated,
      speedFactor: simulated ? 20 : 1
    })
      .then(function (data) {
        // The driver left while this was in flight. Do not show them a drive screen they did not
        // ask for — and do not leave the server holding a live clock for it either, because
        // `abandonQuietly()` could not have finished a run that did not exist yet.
        if (mine !== beginGeneration) {
          post("/runs/" + data.runId + "/finish", { abandoned: true }).catch(function () {});
          if (done) done();
          return;
        }
        run = {
          id: data.runId,
          target: data.targetSeconds,
          factor: data.speedFactor || 1,
          simulated: !!simulated,
          recorded: !!data.recorded,
          // Kept so Reset timer can lock a fresh clock on the same route without going back to the
          // plan screen and asking for it all over again.
          option: option,
          signature: null,
          startedAt: Date.now(),
          route: buildRoute(data.route),
          hint: 0,
          alongM: 0,
          bankedM: 0,
          totalM: data.distanceM,
          maneuver: 0,
          upcoming: 0,
          painted: -1,
          spoken: -1,
          offRouteStreak: 0,
          announcedOff: false,
          rerouting: false,
          lastRerouteAt: 0,
          rerouteWait: REROUTE_MIN_MS,
          pending: [],
          inflight: null,
          lastPost: Date.now(),
          status: "running",
          voidReason: "",
          speedWarned: false,
          lastSpeed: 0,
          limit: 0,
          finished: false,
          telemetry: [],
          telemetryPost: Date.now(),
          telemetryOff: false,
          lastAccepted: Date.now(),
          lastFixAt: 0,
          lastFix: null
        };
        el["lr-target"].textContent = clock(run.target);
        el["lr-drive-dest"].textContent = (destination && destination.label) || "";
        clearWarn();
        el["lr-drive-note"].textContent = run.simulated
          ? "Simulated drive at " + run.factor + "×. Never scored, never on a leaderboard."
          : run.recorded
            ? ""
            : "No database, so this run will not be recorded. The drive still counts for you.";
        setMuted(muted);
        show("drive");
        startClock();
        acquireWakeLock();
        logEnvironment(simulated);
        if (window.LRMap) LRMap.nav(run.route.points, run.route.maneuvers);
        primeVoice(run.route.maneuvers);
        if (simulated) startSimulation();
        else startWatching();
        speak("Target locked. " + clock(run.target) + ". Drive safely and stay within the limit.");
        if (done) done();
      })
      .catch(function (error) {
        // A restart lands here too — most likely the 30-minute offer expired while the driver sat
        // there. Say so on the screen they are actually looking at, and put them back on the plan.
        if (done) done();
        if (mine !== beginGeneration) return;
        el["lr-plan-note"].textContent = error.message;
        el["lr-drive-note"].textContent = error.message;
        if (!run) show("plan");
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
    /* Warn, do not void. Speeding is between the driver and the law; a run that silently
       disappears teaches nothing and just makes people stop looking at the gauge. The seconds are
       counted and reported either way — the server raises `speedWarning` once they add up, and this
       is the immediate, at-a-glance version. */
    if (over && run.status === "running") {
      warn("Over the limit — " + speed(limit) + " here. The clock will not thank you for it.", false);
    } else if (run.speedWarned && run.status === "running") {
      warn("You have been over the limit for a while. The run still counts — the law still applies.",
           false);
    }
    paintManeuver();
  }

  // How far past a maneuver's own point we must be before it counts as performed. Small, because
  // the only thing it has to absorb is map-matching jitter at the junction itself.
  var MANEUVER_PASSED_M = 12;

  // Where a maneuver sits along the route, in metres. Explicitly `undefined`-checked rather than
  // `|| fallback`, because the first maneuver's distance is legitimately **0** — and `0` is falsy,
  // so the idiomatic short-circuit silently turns "at the start of the route" into "unreachable"
  // and pins the card to the depart instruction for the whole drive.
  function maneuverAt(list, index) {
    if (index < 0 || index >= list.length) return Infinity;
    var value = run.route.cumDistance[list[index].offset];
    return value === undefined ? Infinity : value;
  }

  function paintManeuver() {
    var list = run.route.maneuvers;
    if (!list.length) return;

    // `run.upcoming` is the maneuver **not yet performed** — the thing the driver is about to do.
    // It advances only once we are genuinely *past* the junction.
    //
    // This used to advance 15 m **before** the maneuver and then display the one after it, so the
    // instruction for the turn you were entering was replaced, a car's length short of it, by the
    // instruction for a turn several hundred metres further on. Reproduced with maneuvers at
    // 0/500/1200 m: at 484 m the card read "Turn right onto Main St · in 16 m", and at 486 m it
    // read "Turn left onto Oak Ave · in 714 m" — the right turn was never mentioned again. The
    // simulator could not show it, because a simulated drive follows the line whatever the card
    // says. Only a real driver, at a real junction, ever saw it.
    while (
      run.upcoming < list.length - 1 &&
      run.alongM >= maneuverAt(list, run.upcoming) + MANEUVER_PASSED_M
    ) {
      run.upcoming += 1;
    }

    var target = list[run.upcoming];
    var at = maneuverAt(list, run.upcoming);
    if (at === Infinity) at = run.totalM;
    var away = Math.max(0, at - run.alongM);

    if (run.painted !== run.upcoming) {
      run.painted = run.upcoming;
      logEvent("maneuver", {
        maneuverIndex: run.upcoming,
        maneuverText: target.text,
        along: run.alongM,
        detail: { atM: Math.round(at), awayM: Math.round(away), of: list.length },
      });
    }

    el["lr-maneuver-icon"].textContent = iconFor(target.action + " " + target.text);
    el["lr-maneuver-text"].textContent = target.text;
    el["lr-maneuver-dist"].textContent =
      (away < 20 ? "now" : "in " + distance(away)) + (target.road ? " · " + target.road : "");

    if (window.LRMap) LRMap.maneuver(target, run.upcoming);

    // Speak once, early enough to act on: about 15 seconds out, or 250 m if we have no speed yet.
    var lead = run.lastSpeed > 3 ? run.lastSpeed * 15 : 250;
    if (away <= lead && run.spoken !== run.upcoming) {
      run.spoken = run.upcoming;
      speak(target.text);
      logEvent("spoke", { maneuverIndex: run.upcoming, maneuverText: target.text, along: run.alongM });
    }

    // Warm the one after this, so the next junction never waits on the network. Free: it happens
    // while the driver is still travelling towards the instruction we just gave them.
    var next = list[run.upcoming + 1];
    if (next && next.text && voiceEnabled && audioCtx && !muted && !voiceBuffers[next.text]) {
      fetchVoice(next.text).catch(function () {});
    }
  }

  /* `#lr-warn` is one line of screen shared by three kinds of message, and they are not equal:

       void   — the run is over; nothing else matters
       route  — off route, or a reroute that failed. The *only* sign that guidance has been lost
                and something is being done about it
       speed  — advisory, and since `speedWarned` latches for the rest of the run, permanent

     Without a precedence the speeding line wins by sheer repetition: `paint()` runs every 250 ms,
     so from the first sustained-speeding warning onwards it overwrites every reroute banner within
     a quarter of a second and the driver never learns they are off route. So the banner remembers
     what put it there and refuses anything lower until that clears. */
  var WARN_SPEED = 1;
  var WARN_ROUTE = 2;
  var WARN_VOID = 3;
  var warnLevel = 0;

  function warn(text, isVoid, level) {
    var priority = level || (isVoid ? WARN_VOID : WARN_SPEED);
    if (priority < warnLevel) return;
    warnLevel = priority;
    el["lr-warn"].textContent = text;
    el["lr-warn"].hidden = false;
    el["lr-warn"].classList.toggle("is-void", !!isVoid);
  }

  function clearWarn() {
    warnLevel = 0;
    el["lr-warn"].hidden = true;
    el["lr-warn"].classList.remove("is-void");
  }

  // ── Position handling ───────────────────────────────────────────────────────────────────────

  // A fix this coarse cannot tell one road from the one beside it, so it must not be allowed to
  // move us along the route. Typical phone GPS outdoors is 5–20 m; 50 m is a wi-fi/cell fix.
  var MAX_MATCH_ACCURACY_M = 50;
  // …but a phone that only ever reports coarse fixes must still be able to drive. If nothing has
  // been accepted for this long, take what we can get rather than freeze the guidance entirely.
  var ACCURACY_GRACE_MS = 15000;
  // No car covers ground this fast, so a fix implying it is a glitch rather than a driver.
  //
  // Scaled by `run.factor`, because a simulated drive deliberately covers 20× the ground per
  // wall-clock second — comparing its distances against real-time seconds condemned a quarter of
  // its own fixes as impossible (measured: 17 of 62 rejected as "jump" on a clean 20× test drive).
  // The cap belongs in the drive's own time frame; for a real drive `factor` is 1 and nothing
  // changes.
  var MAX_JUMP_MPS = 60;

  // Consecutive off-route fixes before we accept that the driver has actually left the route
  // rather than the GPS having wandered. Three at ~1 Hz is a couple of seconds of being wrong.
  var OFF_ROUTE_FIXES = 3;
  // The floor and ceiling on how often we may ask HERE for a new way. See `requestReroute`.
  var REROUTE_MIN_MS = 6000;
  var REROUTE_MAX_MS = 60000;

  function startWatching() {
    if (!navigator.geolocation) return;
    watchId = navigator.geolocation.watchPosition(
      function (position) {
        var c = position.coords;
        onFix(c.latitude, c.longitude, Math.max(0, c.speed || 0), c.accuracy, c.heading);
      },
      function (err) {
        el["lr-drive-note"].textContent = "Lost the GPS signal. The clock keeps running.";
        logEvent("note", { reason: "geo_error", detail: { code: err && err.code } });
      },
      { enableHighAccuracy: true, maximumAge: 1000, timeout: 20000 }
    );
  }

  function onFix(lat, lng, mps, accuracy, heading) {
    if (!run || run.finished) return;
    var now = Date.now();

    // Whether we *match* this fix onto the route is a judgement call. Whether the clock, the speed
    // trace and the void rules see it is not — they always do. Only guidance is gated, because a
    // bad fix that moves you down the line is worse than no fix at all: `alongM` only ever
    // increases, so one wild reading permanently skips every instruction in between, with nothing
    // that can bring it back.
    var reject = "";
    var stale = now - run.lastAccepted > ACCURACY_GRACE_MS;
    if (accuracy != null && accuracy > MAX_MATCH_ACCURACY_M && !stale) {
      reject = "accuracy";
    } else if (run.lastFix && run.lastFixAt) {
      var dt = (now - run.lastFixAt) / 1000;
      var travelled = metresBetween([run.lastFix.lat, run.lastFix.lng], [lat, lng]);
      if (dt > 0.5 && travelled / dt > MAX_JUMP_MPS * run.factor) {
        reject = "jump";
      }
    }

    var hit = null;
    if (!reject) {
      hit = locate(run.route, lat, lng, run.hint);
      if (hit.offset <= OFF_ROUTE_M) {
        run.hint = hit.index;
        run.alongM = Math.max(run.alongM, hit.along);
        run.offRouteStreak = 0;
        run.announcedOff = false;
        /* Back on the line, so retire the off-route banner. This has to be explicit now that the
           banner has a precedence: a *failed* reroute leaves "trying again shortly" up at
           `WARN_ROUTE`, and nothing lower may replace it — so without this it would outlive the
           episode it describes and sit there for the rest of the drive. Scoped to `WARN_ROUTE` so
           it cannot wipe a void. */
        if (warnLevel === WARN_ROUTE) clearWarn();
        run.lastAccepted = now;
        setMoving(mps > 1.5);
      } else {
        run.offRouteStreak += 1;
        logEvent("offroute", {
          lat: lat, lng: lng, accuracy: accuracy, speed: mps,
          matchOffset: hit.offset, along: run.alongM,
          detail: { streak: run.offRouteStreak }
        });
        // `>=`, not `===`. Strict equality made this a **one-shot**: any reroute that did not
        // reset the streak — a failed request, or one skipped because another was in flight —
        // left it at 4 and it could never be 3 again, so guidance died silently for the rest of
        // the drive. Measured before the fix: one provoked 502, then 29 further off-route fixes
        // produced 0 reroute attempts, the map line was never redrawn and the turn card stayed
        // frozen on the instruction it was showing when the driver left the route. That is
        // exactly the reported fault, and it is one character wide. `requestReroute` owns how
        // *often* we may ask; this only decides that we should.
        if (run.offRouteStreak >= OFF_ROUTE_FIXES) requestReroute(lat, lng);
      }
    }

    logEvent("fix", {
      lat: lat, lng: lng, accuracy: accuracy, heading: heading, speed: mps,
      matchOffset: hit ? hit.offset : null,
      along: run.alongM,
      accepted: !reject && hit != null && hit.offset <= OFF_ROUTE_M,
      reason: reject,
      maneuverIndex: run.upcoming,
      detail: reject === "accuracy" ? { limitM: MAX_MATCH_ACCURACY_M } : undefined
    });

    run.lastFix = { lat: lat, lng: lng };
    run.lastFixAt = now;
    run.lastSpeed = mps;
    run.limit = limitAt(run.route, run.alongM);
    run.pending.push({
      t: Math.round(elapsedSeconds()),
      lat: lat,
      lng: lng,
      speed: mps,
      limit: run.limit
    });
    if (window.LRMap) LRMap.follow(lat, lng, heading, run.alongM, run.route.cumDistance);
    paint();

    if (run.bankedM + run.alongM >= run.totalM - ARRIVAL_M) {
      finish(false);
      return;
    }
    if (run.pending.length >= 10 || Date.now() - run.lastPost > 8000) flush();
    if (run.telemetry.length >= 40 || Date.now() - run.telemetryPost > 20000) flushTelemetry();
  }

  // ── Telemetry ───────────────────────────────────────────────────────────────────────────────
  // Turn-by-turn either feels right on a real road or it doesn't, and a simulator cannot tell you
  // which — it follows the polyline no matter what the card says. This is the instrument for the
  // real world: every fix with the accuracy that came with it, every instruction change, every
  // rejection and reroute. It is strictly best-effort. Nothing here may ever interrupt a drive, so
  // a single failed POST turns it off for the rest of the run and says nothing.

  var MAX_TELEMETRY_QUEUE = 400;

  function logEvent(kind, fields) {
    if (!run || run.telemetryOff || !run.recorded) return;
    if (run.telemetry.length >= MAX_TELEMETRY_QUEUE) return;
    var event = { kind: kind, t: Math.round(Date.now() - run.startedAt) };
    for (var key in fields) {
      if (Object.prototype.hasOwnProperty.call(fields, key) && fields[key] !== undefined) {
        event[key] = fields[key];
      }
    }
    run.telemetry.push(event);
  }

  function flushTelemetry(useBeacon) {
    if (!run || run.telemetryOff || !run.telemetry.length) return;
    var batch = run.telemetry;
    run.telemetry = [];
    run.telemetryPost = Date.now();
    var url = API + "/runs/" + run.id + "/telemetry";
    var body = JSON.stringify({ events: batch });

    // On the way out of the page a normal fetch is cancelled, and the end of a drive is exactly
    // when the trace matters most.
    if (useBeacon && navigator.sendBeacon) {
      try {
        navigator.sendBeacon(url, new Blob([body], { type: "application/json" }));
        return;
      } catch (err) {
        /* fall through to fetch */
      }
    }
    fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body,
      keepalive: true
    }).catch(function () {
      run && (run.telemetryOff = true);
    });
  }

  /* One row per run describing the machine it ran on. Half of "the directions were wrong" turns out
     to be the device: an iPhone in low-power mode, a browser without wake lock that slept mid-drive,
     or a run inside the launcher iframe where geolocation is delegated. Recorded once, up front, so
     the trace can be read without having to ask the driver what they were holding. */
  function logEnvironment(simulated) {
    logEvent("env", {
      detail: {
        ua: (navigator.userAgent || "").slice(0, 300),
        lang: navigator.language,
        simulated: !!simulated,
        framed: window.top !== window.self,
        screen: window.innerWidth + "x" + window.innerHeight,
        dpr: window.devicePixelRatio || 1,
        wakeLock: "wakeLock" in navigator,
        speech: "speechSynthesis" in window,
        voice: voiceEnabled && audioCtx ? "azure" : "speechSynthesis",
        audioState: audioCtx ? audioCtx.state : "none",
        map: !!(window.LRMap && LRMap.available()),
        persona: run.route.persona || "",
        targetSeconds: run.target,
        distanceM: run.totalM,
        maneuvers: run.route.maneuvers.length
      }
    });
  }

  // A backgrounded tab is throttled: `watchPosition` slows or stops, so the driver gets stale turn
  // distances and blames the guidance. Recording it is what separates "the app is wrong" from
  // "the phone locked".
  document.addEventListener("visibilitychange", function () {
    if (!run || run.finished) return;
    logEvent("visibility", { detail: { state: document.visibilityState } });
    if (document.visibilityState === "hidden") flushTelemetry(true);
  });

  window.addEventListener("pagehide", function () {
    flushTelemetry(true);
  });

  function flush() {
    if (!run || !run.pending.length || run.finished) return;
    var batch = run.pending;
    var mine = run;
    run.pending = [];
    run.lastPost = Date.now();
    var sent = post("/runs/" + run.id + "/samples", { samples: batch });
    /* Publish the *raw* POST, not the promise that includes the handler below. The handler can
       call `finish()` on arrival, and `finish()` waits on `inflight` — so chaining the handled
       promise here would make a run that arrives wait for itself, forever. */
    mine.inflight = sent.catch(function () {});
    sent
      .then(function (data) {
        /* The reply must belong to the run that is still on screen. Leaving, restarting or
           finishing all replace or clear `run` while this POST is in flight, and re-anchoring a
           *new* run's clock to the old run's elapsed seconds would silently steal minutes from
           it — the one thing the app must never do. */
        if (mine !== run || mine.finished) return;
        // Re-anchor the local clock to the server's, which is the authority.
        run.startedAt = Date.now() - (data.elapsedSeconds * 1000) / run.factor;
        if (data.speedWarning && !run.speedWarned) {
          run.speedWarned = true;
          speak("You have been over the limit. The run still counts, but please slow down.");
        }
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

  /* Everything still owed to the server for a run that is ending, in the only order the server can
     accept it. `POST /finish` **pops** the run, so any sample POST that lands after it gets a 410
     and the batch is discarded — the breadcrumbs for the final seconds, which is precisely what
     `legalrally_run_samples` exists to keep. `finish()` always chained them for that reason;
     `abandonQuietly()` fired both at once and got away with it only on a 2 ms loopback. Against
     appbunker.org it lost the race roughly half the time. Chaining behind `inflight` closes the
     other half of the same window — a `flush()` already in the air when the driver walks out. */
  function drainSamples(mine) {
    var pending = mine.pending;
    mine.pending = [];
    var inflight = mine.inflight || Promise.resolve();
    if (!pending.length) return inflight;
    return inflight.then(function () {
      return post("/runs/" + mine.id + "/samples", { samples: pending }).catch(function () {});
    });
  }

  function voidText(reason) {
    // `over_limit` is retired — speeding warns now, it does not void — but runs voided under the
    // old rule are still in the database, and a blank verdict on one would be worse than the truth.
    if (reason === "over_limit") return "Run void: sustained speeding (under the old rules).";
    if (reason === "impossible_speed") return "Run void: that speed is not possible legally.";
    if (reason === "abandoned") return "Run void: ended before the finish.";
    return "Run void.";
  }

  /* Off course. New guidance, same clock — this is the promise the whole app is built on.

     Two things have to be true at once, and they pull against each other. Guidance must survive a
     failure, because a phone in a tunnel or a momentary HERE error is ordinary and must not end
     turn-by-turn for the rest of the drive. But we must not hammer the router either: parked off
     route, the trigger fires every third fix, which measured at **9 requests in 45 seconds** — one
     every five seconds, forever, for a driver who has simply pulled over.

     So the streak decides *that* we are lost, and the timer below decides *when* we may ask. On
     failure the wait doubles, capped, so a transient blip costs one interval and a sustained
     outage settles into a slow retry instead of a flood. Success returns it to the floor. */
  function requestReroute(lat, lng) {
    if (!run || run.rerouting) return;
    if (Date.now() - run.lastRerouteAt < run.rerouteWait) return;
    run.rerouting = true;
    run.lastRerouteAt = Date.now();
    run.offRouteStreak = 0;
    warn("Off route — finding a new way. The clock does not stop.", false, WARN_ROUTE);
    // Once per off-route episode, not once per attempt. Now that a failure retries, announcing
    // every attempt would talk over the driver every few seconds while they are already lost. The
    // banner still updates each time, and the new route's first instruction is spoken on arrival.
    if (!run.announcedOff) {
      run.announcedOff = true;
      speak("Off route. Recalculating. The clock keeps running.");
    }
    logEvent("reroute", { lat: lat, lng: lng, along: run.alongM, detail: { phase: "request" } });
    // Whose reroute this is. A POST in flight outlives the run that asked for it: `finish()` sets
    // `run.finished` but leaves `run` non-null across two more POSTs, and the driver can be back on
    // the plan screen and started again before this resolves. Without this the reply would bank
    // distance onto a finished run, rebuild the map `LRMap.destroy()` just tore down (leaking the
    // resize listener with it), and — worst — overwrite a *live* new run's route, turn card and
    // progress with a stale one. `onFix` has always checked `run.finished`; these callbacks did not,
    // and the fix above makes many more reroutes fly per drive, so it matters much more now.
    var mine = run;
    post("/runs/" + run.id + "/reroute", { position: { lat: lat, lng: lng } })
      .then(function (data) {
        if (mine !== run || mine.finished) return;
        run.bankedM += run.alongM;
        run.route = buildRoute(data.route);
        run.alongM = 0;
        run.hint = 0;
        run.maneuver = 0;
        run.upcoming = 0;
        run.painted = -1;
        run.spoken = -1;
        run.totalM = run.bankedM + (data.route.distanceM || 0);
        run.offRouteStreak = 0;
        run.rerouteWait = REROUTE_MIN_MS;
        run.lastAccepted = Date.now();
        clearWarn();
        if (window.LRMap) LRMap.setRoute(run.route.points);
        primeVoice(run.route.maneuvers);
        logEvent("reroute", {
          along: 0,
          detail: { phase: "applied", newDistanceM: data.route.distanceM || 0, count: data.rerouteCount }
        });
        paint();
      })
      .catch(function () {
        if (mine !== run || mine.finished) return;
        // Back off, but stay armed. The old code left the streak where it was and never tried
        // again; the whole point of this branch is that the next attempt still happens.
        run.rerouteWait = Math.min(run.rerouteWait * 2, REROUTE_MAX_MS);
        warn("Could not find a new route — trying again shortly. The clock is still running.",
             false, WARN_ROUTE);
        logEvent("reroute", { detail: { phase: "failed", nextInMs: run.rerouteWait } });
      })
      .then(function () {
        // Always the run that set it — clearing the flag on whatever `run` happens to be now would
        // let a fresh run fire a second overlapping reroute.
        mine.rerouting = false;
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
  /* Guidance is spoken by Azure AI Speech, not by the browser.
     `speechSynthesis` was the original implementation and it has two faults that only show up in
     a car. It **stops**: mobile engines suspend synthesis on backgrounding, screen lock, or after
     a long idle stretch, and they do it without throwing, so the driver simply stops being told
     things. And it **sounds** like whatever the phone shipped with, which over road noise is
     often unintelligible.

     Fetched audio has neither problem. A decoded buffer played through an AudioContext that a
     user gesture unlocked keeps working for the whole drive, and every driver gets the same
     neural voice. `speechSynthesis` stays as the fallback for a server with no Speech key — worse
     is much better than silent. */

  var audioCtx = null;
  var VOICE_CACHE_MAX = 40;
  var voiceBuffers = {};   // text -> decoded AudioBuffer
  var voiceFetching = {};  // text -> in-flight promise, so a prefetch and a speak never race
  var voiceSource = null;
  var voiceEnabled = false;  // server-side Speech is configured

  /* Must be called *synchronously* from a real user gesture or iOS will hand back a context that
     is permanently suspended. The Start button is that gesture: by the time guidance has anything
     to say, audio has been unlocked for minutes. */
  function unlockAudio() {
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!audioCtx) audioCtx = new Ctx();
      if (audioCtx.state === "suspended") audioCtx.resume();
      // A single silent sample. Cheap, and it is what actually marks the context as unlocked.
      var buffer = audioCtx.createBuffer(1, 1, 22050);
      var source = audioCtx.createBufferSource();
      source.buffer = buffer;
      source.connect(audioCtx.destination);
      source.start(0);
    } catch (error) {
      audioCtx = null;
    }
  }

  function fetchVoice(text) {
    if (voiceBuffers[text]) return Promise.resolve(voiceBuffers[text]);
    if (voiceFetching[text]) return voiceFetching[text];
    var promise = fetch(API + "/say?text=" + encodeURIComponent(text))
      .then(function (response) {
        if (!response.ok) throw new Error("no audio");
        return response.arrayBuffer();
      })
      .then(function (bytes) {
        return new Promise(function (resolve, reject) {
          // The callback form, not the promise form: Safari still only implements that one.
          audioCtx.decodeAudioData(bytes, resolve, reject);
        });
      })
      .then(function (buffer) {
        // Decoded audio is far bigger than the MP3 it came from, and a long drive has a lot of
        // instructions. Keep a working set, not a transcript of the whole journey.
        var keys = Object.keys(voiceBuffers);
        if (keys.length >= VOICE_CACHE_MAX) delete voiceBuffers[keys[0]];
        voiceBuffers[text] = buffer;
        delete voiceFetching[text];
        return buffer;
      })
      .catch(function (error) {
        delete voiceFetching[text];
        throw error;
      });
    voiceFetching[text] = promise;
    return promise;
  }

  /* Warm the cache for the instructions we know are coming. The whole list is known the moment a
     route is chosen, so the driver should never wait on a network round trip at a junction. Only
     a few ahead, because a reroute throws the rest away. */
  function primeVoice(maneuvers) {
    if (!voiceEnabled || !audioCtx || muted || !maneuvers) return;
    maneuvers.slice(0, 3).forEach(function (item) {
      if (item && item.text) fetchVoice(item.text).catch(function () {});
    });
  }

  function play(buffer) {
    if (audioCtx.state === "suspended") audioCtx.resume();
    // Nav is not a queue. The newest instruction is the only one worth hearing, so anything still
    // playing is cut off rather than made to wait behind stale guidance.
    if (voiceSource) {
      try { voiceSource.stop(); } catch (error) {}
      voiceSource = null;
    }
    var source = audioCtx.createBufferSource();
    source.buffer = buffer;
    source.connect(audioCtx.destination);
    source.onended = function () { if (voiceSource === source) voiceSource = null; };
    source.start(0);
    voiceSource = source;
  }

  function fallbackSpeak(text) {
    if (muted || !("speechSynthesis" in window) || !text) return;
    try {
      var utterance = new SpeechSynthesisUtterance(text);
      utterance.rate = 1.05;
      utterance.lang = navigator.language || "en-US";
      // Some engines cancel an utterance that is queued behind a stalled one, so clear first.
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(utterance);
    } catch (error) {
      /* Voice is a nicety; never let it break the drive. */
    }
  }

  function speak(text) {
    if (muted || !text) return;
    if (!voiceEnabled || !audioCtx) {
      fallbackSpeak(text);
      return;
    }
    var buffered = voiceBuffers[text];
    if (buffered) {
      try { play(buffered); return; } catch (error) { /* fall through to a fetch */ }
    }
    var owner = run;
    fetchVoice(text)
      .then(function (buffer) {
        // Muting during the fetch must not produce a late blurt — and neither must arriving or
        // rerouting. Audio that lands after its run has ended would talk over the results screen,
        // or over the first instruction of the *next* drive. Same lifecycle rule as the reroute
        // callbacks; a null run at call time and still null now compares equal, so it still plays.
        if (muted || owner !== run || (owner && owner.finished)) return;
        play(buffer);
      })
      .catch(function () {
        if (muted || owner !== run || (owner && owner.finished)) return;
        fallbackSpeak(text);
      });
  }

  /* A context can still be suspended by the OS when the phone locks. Resuming on the way back is
     what stops the voice from going quiet for the rest of the drive. */
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible" && audioCtx && audioCtx.state === "suspended") {
      audioCtx.resume().catch(function () {});
    }
  });

  function setMuted(value) {
    muted = value;
    localStorage.setItem("lr-muted", value ? "1" : "0");
    el["lr-mute"].textContent = value ? "Voice off" : "Voice on";
    if (value) {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
      if (voiceSource) {
        try { voiceSource.stop(); } catch (error) {}
        voiceSource = null;
      }
    }
  }

  el["lr-mute"].addEventListener("click", function () { setMuted(!muted); });
  el["lr-stop"].addEventListener("click", function () { finish(true); });

  /* Leave the drive without scoring it. The run is abandoned server-side exactly as End run does —
     a run that simply vanishes would leave the server holding a live clock nobody is watching — but
     the driver lands back on the plan screen with their destination still in the box, not on a
     result card they did not ask for. */
  el["lr-back"].addEventListener("click", function () {
    if (!run || run.finished) {
      backToPlan();
      return;
    }
    abandonQuietly();
    backToPlan();
  });

  /* Reset the timer. **This does not move a clock** — see the top of this file: `target_seconds` is
     written once and never updated, and bending that here would make every leaderboard entry a
     guess. It abandons the current run and locks a brand new one on the same route, which is the
     honest version of what the driver is asking for: they sat in the car park, they want to start
     again. The new run gets a fresh ETA from the offer, so it is a real start, not a rewind. */
  el["lr-restart"].addEventListener("click", function () {
    if (!run || run.finished) return;
    var option = run.option;
    var simulated = run.simulated;
    if (!option) return;
    /* All three of the drive screen's exits are disabled for the round trip, not just this one.
       `abandonQuietly()` below nulls `run`, and both of the others read `!run` as "nothing is
       running": ← Plan would leave (and be dragged back by the reply), End run would silently do
       nothing at all. The generation guard in `begin()` makes either safe; this stops the driver
       being offered a control that cannot mean what it says. */
    setDriveExits(true);
    abandonQuietly();
    el["lr-drive-note"].textContent = "Locking a fresh clock…";
    begin(option, simulated, function () { setDriveExits(false); });
  });

  function setDriveExits(busy) {
    el["lr-restart"].disabled = busy;
    el["lr-back"].disabled = busy;
    el["lr-stop"].disabled = busy;
  }

  /* Tear the drive down locally and tell the server, without waiting for it and without showing a
     result. Failures are swallowed on purpose: the driver has already left, and an error about a
     run they abandoned is noise. */
  function abandonQuietly() {
    beginGeneration += 1;
    if (!run || run.finished) return;
    var mine = run;
    var id = run.id;
    run.finished = true;
    stopDriving();
    drainSamples(mine)
      .then(function () {
        return post("/runs/" + id + "/finish", { abandoned: true });
      })
      .catch(function () {});
    run = null;
  }

  /* Everything `finish` does to stop the drive, minus the reporting. Extracted so leaving and
     restarting cannot drift from ending — a forgotten `clearWatch` here would leave the GPS on for
     the rest of the session. */
  function stopDriving() {
    clearInterval(timer);
    clearInterval(simTimer);
    if (watchId !== null && navigator.geolocation) navigator.geolocation.clearWatch(watchId);
    watchId = null;
    releaseWakeLock();
    if (window.LRMap) LRMap.destroy();
    setMoving(false);
  }

  /* Back to planning with the destination intact. The field is filled but nothing is searched: the
     driver may well be going somewhere else, and tapping the box is how they say so. */
  function backToPlan() {
    beginGeneration += 1;
    var last = destination || recallDestination();
    if (last) {
      destination = last;
      el["lr-dest"].value = last.label || "";
    }
    show("plan");
    el["lr-plan-note"].textContent = last
      ? "Still going to " + (last.label || "your last destination") + ". Tap it to change."
      : "";
  }

  // ── Finish ──────────────────────────────────────────────────────────────────────────────────
  function finish(abandoned) {
    beginGeneration += 1;
    if (!run || run.finished) return;
    logEvent("arrive", {
      along: run.alongM,
      maneuverIndex: run.upcoming,
      detail: {
        abandoned: !!abandoned,
        travelledM: Math.round(run.bankedM + run.alongM),
        totalM: Math.round(run.totalM)
      }
    });
    run.finished = true;
    stopDriving();

    // The last batch is the most valuable one — it holds the arrival and whatever went wrong just
    // before it. Sent while `run` still exists, since `showResult` clears it.
    flushTelemetry(false);

    var mine = run;
    var id = run.id;

    drainSamples(mine)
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
      notes.push(
        Math.round(data.overLimitSeconds) +
          "s over the limit. It did not cost you the run — but none of it was needed."
      );
    }
    el["lr-result-note"].textContent = notes.join(" ");

    lastSignature = data.signature;
    renderBoard(data.leaderboard || [], "global");
    loadProfile();
  }

  el["lr-again"].addEventListener("click", function () {
    show("plan");
    clearOptions();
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

  /* Restore the last destination into the field, but never into a search. Filling the box saves the
     typing; running the routes for it would be the app deciding where somebody is going. */
  (function restoreDestination() {
    var last = recallDestination();
    if (!last) return;
    destination = last;
    el["lr-dest"].value = last.label;
  })();

  fetch("/legalrally/config")
    .then(function (r) { return r.json(); })
    .then(function (data) {
      config = data;
      voiceEnabled = !!data.voice;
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
