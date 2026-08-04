/* LegalRally — the map.
 *
 * Two jobs, deliberately in one small module that the rest of the app never depends on:
 *
 *   1. **Compare.** Before you commit to a route, see it. Three route characters described as
 *      "81% motorway" or "backroads" mean very little until they are lines on a map; one of them
 *      goes past the lake and one does not, and that is the choice being offered. Each route gets
 *      its own map, inside its own card, so the picture sits next to the numbers describing it.
 *
 *      Card maps are built **non-interactive** (`interactive: false` — no `H.mapevents.Behavior`,
 *      no UI controls) and the CSS gives them `touch-action: pan-y`. That is not a nicety: a map
 *      with a drag behaviour inside a vertically scrolling list swallows the scroll gesture, so a
 *      thumb landing on one traps the page. Both halves are needed.
 *   2. **Navigate.** During the drive, a following map with the driver on it, the road ahead
 *      highlighted and the road already travelled dimmed.
 *
 * ## Why this is a separate file behind a capability check
 *
 * The map needs `HERE_MAPS_JS_KEY` and 2.4 MB of HERE's JS from their CDN. Either can be absent:
 * no key configured, an offline phone, a blocked CDN, an ad blocker. The repo rule is that a
 * missing capability disables only itself, and here that rule has teeth — the maneuver card, the
 * pace indicator and the countdown *are* the game, and they must keep working with no map at all.
 *
 * So: `legalrally.js` only ever calls `window.LRMap` guarded by `if (window.LRMap)`, this file
 * only defines `window.LRMap` once HERE's namespace is actually present, and every method is a
 * no-op when the platform failed to initialise. Deleting this file entirely leaves a working game.
 *
 * ## Tiles, keys and the `Referer` header
 *
 * The tile key reaches the browser — unavoidable, since the browser fetches tiles straight from
 * HERE — and is restricted in the HERE console to an allowlist of referrers. Measured against the
 * live service: `https://appbunker.org/` is accepted, `http://localhost:9003/` is **401**, and a
 * request carrying **no `Referer` at all is also 401**. `Origin` is not consulted.
 *
 * So in production the browser's own referrer is what makes tiles work, and nothing may interfere
 * with it. In development it cannot work, so the server hands us `data-tile-base` pointing at its
 * own pass-through, which attaches the right `Referer`. When that attribute is empty we talk to
 * HERE directly and no proxy exists in the path. See `_tile_base()` in `webapp/legalrally/__init__.py`.
 *
 * Attribution is not optional: HERE's terms §13.1 require `© HERE` wherever their data is shown.
 * It is rendered explicitly here rather than left to `H.ui.UI.createDefault`, because the custom
 * tile layer used in development has no copyright metadata of its own — and a legal requirement
 * that silently depends on which code path you are on is not one worth relying on.
 */
(function () {
  "use strict";

  var root = document.getElementById("lr");
  if (!root) return;

  var KEY = root.getAttribute("data-maps-key") || "";
  var TILE_BASE = root.getAttribute("data-tile-base") || "";

  // HERE's own script tags failed, the key is absent, or an extension blocked the CDN. Say nothing
  // and define nothing: `legalrally.js` checks for `window.LRMap` and simply carries on without it.
  if (!KEY || typeof H === "undefined" || !H.service || !H.service.Platform) return;

  var platform, engineType, baseLayer;
  try {
    platform = new H.service.Platform({ apikey: KEY });
    // Raster tiles. The vector engine is prettier and can rotate to heading, but it is also far
    // heavier on a mid-range phone and fails harder when WebGL is unavailable — and this map is
    // looked at in a moving car, where "renders at all" beats "renders beautifully".
    engineType = H.Map.EngineType.P2D;

    if (TILE_BASE) {
      // Development: tiles come back through our own origin so the server can attach the `Referer`
      // HERE requires. Same imagery, same z/x/y scheme — only the host differs.
      var provider = new H.map.provider.ImageTileProvider({
        min: 1,
        max: 20,
        getURL: function (column, row, level) {
          return (
            TILE_BASE + level + "/" + column + "/" + row + "/png8" +
            "?size=256&style=explore.day&ppi=" + (window.devicePixelRatio > 1.5 ? 200 : 100)
          );
        }
      });
      baseLayer = new H.map.layer.TileLayer(provider);
    } else {
      var defaults = platform.createDefaultLayers({ engineType: engineType });
      baseLayer = defaults.raster ? defaults.raster.normal.map : defaults.normal.map;
    }
  } catch (err) {
    return;
  }

  var COLOURS = {
    gridlock: "#e0a800",
    rally: "#2ea043",
    expressway: "#4c8dff",
    ahead: "#2ea043",
    done: "rgba(120,120,120,0.45)"
  };

  // ── Per-route card maps ─────────────────────────────────────────────────────────────────────
  var cards = [];

  function makeMap(element, options) {
    var map = new H.Map(element, baseLayer, {
      engineType: engineType,
      pixelRatio: window.devicePixelRatio || 1,
      zoom: options && options.zoom ? options.zoom : 12,
      center: (options && options.center) || { lat: 47.62, lng: -122.35 }
    });
    // A map inside a flex column starts at zero height and never recovers unless told. Guarded
    // like every other call into HERE here: a listener that outlives its map must not throw.
    var onResize = function () {
      try { map.getViewPort().resize(); } catch (err) {}
    };
    window.addEventListener("resize", onResize);

    var instance = { map: map, element: element, onResize: onResize };

    if (!options || options.interactive !== false) {
      instance.behavior = new H.mapevents.Behavior(new H.mapevents.MapEvents(map));
      var ui = new H.ui.UI(map);
      ui.addControl("zoom", new H.ui.ZoomControl({ alignment: "right-bottom" }));
      ui.addControl("scalebar", new H.ui.ScaleBar({ alignment: "left-bottom" }));
      instance.ui = ui;
    }

    // HERE terms §13.1. Rendered by us, not by a UI control, so it is present on both the direct
    // and proxied tile paths and cannot be lost to a layer that carries no copyright metadata.
    var credit = document.createElement("span");
    credit.className = "lr-credit";
    credit.textContent = "© HERE";
    element.appendChild(credit);

    return instance;
  }

  function lineOf(points) {
    var line = new H.geo.LineString();
    for (var i = 0; i < points.length; i++) {
      line.pushPoint({ lat: points[i][0], lng: points[i][1] });
    }
    return line;
  }

  function marker(lat, lng, className, label) {
    var icon = new H.map.DomIcon(
      '<div class="lr-pin ' + className + '">' + (label || "") + "</div>"
    );
    return new H.map.DomMarker({ lat: lat, lng: lng }, { icon: icon });
  }

  /* One map per route, drawn inside that route's own card.
   *
   * Deliberately **not interactive**. Two reasons, and the first is the important one: a map that
   * handles drag events inside a vertically scrolling list of cards swallows the scroll gesture on
   * a touchscreen, so a thumb landing on a map traps the page. The second is cost — a pannable map
   * fetches tiles for wherever it is panned to, times the number of cards, on a phone. Fixed to the
   * route it belongs to, each map fetches one screenful and stops.
   */
  function addCard(element, points, persona) {
    if (!element || !points || points.length < 2) return;

    var instance = makeMap(element, { interactive: false });
    var group = new H.map.Group();
    instance.map.addObject(group);

    group.addObject(new H.map.Polyline(lineOf(points), {
      style: {
        lineWidth: 5,
        strokeColor: COLOURS[persona] || COLOURS.gridlock,
        lineJoin: "round",
        lineCap: "round"
      }
    }));

    var first = points[0];
    var last = points[points.length - 1];
    group.addObject(marker(first[0], first[1], "lr-pin-start", "A"));
    group.addObject(marker(last[0], last[1], "lr-pin-end", "B"));

    instance.group = group;
    cards.push(instance);

    fit(instance, group);
    // The card is in the document but the browser may not have laid it out yet, and a map that
    // measured a zero-height container renders nothing at all until it is told to look again.
    setTimeout(function () { fit(instance, group); }, 60);
  }

  function clearCards() {
    cards.forEach(function (instance) {
      window.removeEventListener("resize", instance.onResize);
      try { instance.map.dispose(); } catch (err) {}
    });
    cards = [];
  }

  function fit(instance, group) {
    try {
      var box = group.getBoundingBox();
      if (!box) return;
      instance.map.getViewPort().resize();
      instance.map.getViewModel().setLookAtData({ bounds: box }, true);
      // `setLookAtData` fits the bounds exactly, so the line touches the frame edge. Back off one
      // notch for breathing room and, more practically, so the A and B pins are not half cropped.
      var zoom = instance.map.getZoom();
      if (zoom > 1) instance.map.setZoom(zoom - 0.4, true);
    } catch (err) {
      /* An un-laid-out container has no meaningful viewport yet; the next resize fixes it. */
    }
  }

  // ── Navigation ──────────────────────────────────────────────────────────────────────────────
  var nav = null;

  function startNav(points, maneuvers) {
    var element = document.getElementById("lr-nav-map");
    if (!element || !points || points.length < 2) return;

    var wrap = document.getElementById("lr-navmap");
    if (wrap) wrap.hidden = false;

    if (!nav) {
      nav = makeMap(element, { zoom: 16 });
      nav.group = new H.map.Group();
      nav.map.addObject(nav.group);
      nav.follow = true;

      // Panning the map is an explicit request to look somewhere else, so stop yanking it back.
      // The recenter button returns control. Without this the map is unusable at a red light.
      nav.map.addEventListener("dragstart", function () {
        nav.follow = false;
        var button = document.getElementById("lr-recenter");
        if (button) button.hidden = false;
      });
    }

    nav.points = points;
    nav.group.removeAll();

    nav.done = new H.map.Polyline(lineOf(points), {
      style: { lineWidth: 6, strokeColor: COLOURS.done, lineJoin: "round", lineCap: "round" }
    });
    nav.ahead = new H.map.Polyline(lineOf(points), {
      style: { lineWidth: 7, strokeColor: COLOURS.ahead, lineJoin: "round", lineCap: "round" }
    });
    nav.group.addObject(nav.done);
    nav.group.addObject(nav.ahead);

    var last = points[points.length - 1];
    nav.group.addObject(marker(last[0], last[1], "lr-pin-end", "B"));

    nav.turn = null;
    if (maneuvers && maneuvers.length) setTurn(maneuvers[0]);

    nav.car = marker(points[0][0], points[0][1], "lr-pin-car", "");
    nav.group.addObject(nav.car);

    nav.map.setCenter({ lat: points[0][0], lng: points[0][1] });
    nav.map.setZoom(16);
    setTimeout(function () { nav.map.getViewPort().resize(); }, 50);
  }

  function setTurn(maneuver) {
    if (!nav || !maneuver || maneuver.lat === undefined) return;
    if (nav.turn) {
      nav.group.removeObject(nav.turn);
      nav.turn = null;
    }
    nav.turn = marker(maneuver.lat, maneuver.lng, "lr-pin-turn", "");
    nav.group.addObject(nav.turn);
  }

  /* Split the route at the driver. Travelled road is dimmed and road ahead is bright, which is
     the single most useful thing a nav map does: it answers "am I on the right bit of this?" at a
     glance, without reading anything. */
  function splitAt(alongM, cumDistance) {
    if (!nav || !nav.points) return;
    var index = 0;
    if (cumDistance && cumDistance.length) {
      while (index < cumDistance.length - 1 && cumDistance[index + 1] <= alongM) index += 1;
    }
    index = Math.max(0, Math.min(index, nav.points.length - 2));

    var behind = nav.points.slice(0, index + 2);
    var ahead = nav.points.slice(index);
    try {
      if (behind.length >= 2) nav.done.setGeometry(lineOf(behind));
      if (ahead.length >= 2) nav.ahead.setGeometry(lineOf(ahead));
    } catch (err) {
      /* Geometry can momentarily be a single point at the very end of a route. */
    }
  }

  // ── The public surface ──────────────────────────────────────────────────────────────────────
  window.LRMap = {
    available: function () {
      return true;
    },

    card: addCard,

    clearCards: clearCards,

    nav: function (points, maneuvers) {
      startNav(points, maneuvers);
    },

    setRoute: function (points) {
      startNav(points, null);
    },

    maneuver: function (target) {
      setTurn(target);
    },

    follow: function (lat, lng, heading, alongM, cumDistance) {
      if (!nav) return;
      try {
        nav.car.setGeometry({ lat: lat, lng: lng });
        splitAt(alongM, cumDistance);
        if (nav.follow) nav.map.setCenter({ lat: lat, lng: lng }, true);
      } catch (err) {
        /* A map torn down mid-flight; the next drive rebuilds it. */
      }
    },

    recenter: function () {
      if (!nav) return;
      nav.follow = true;
      var button = document.getElementById("lr-recenter");
      if (button) button.hidden = true;
    },

    resize: function () {
      if (nav) try { nav.map.getViewPort().resize(); } catch (err) {}
      cards.forEach(function (instance) {
        try { fit(instance, instance.group); } catch (err) {}
      });
    },

    destroy: function () {
      var wrap = document.getElementById("lr-navmap");
      if (wrap) wrap.hidden = true;
      if (nav) {
        // `startNav` rebuilds `nav` for the next drive, so dropping the reference without
        // unregistering leaves one resize listener per finished drive, each holding a *disposed*
        // map alive and calling into it forever.
        window.removeEventListener("resize", nav.onResize);
        try { nav.map.dispose(); } catch (err) {}
        nav = null;
      }
    }
  };

  var recenterButton = document.getElementById("lr-recenter");
  if (recenterButton) {
    recenterButton.addEventListener("click", function () { window.LRMap.recenter(); });
  }
})();
