/*
 * Home launcher: turns the app directory into a single-page shell.
 *
 * Two jobs:
 *   1. Framing — clicking an app (or deep-linking to `#slug`) loads it in an iframe beneath the
 *      pinned masthead, instead of navigating away. The apps themselves render standalone, so the
 *      masthead only ever exists here, in the parent frame. With JS off, the cards are ordinary
 *      links to the standalone app, so nothing is lost.
 *   2. Catalog — the "Latest / Popular" toggle reorders the grid and the search box filters it,
 *      both client-side over the tiny catalog the server already rendered.
 */
(function () {
  "use strict";

  var root = document.documentElement;
  root.classList.add("js");

  var directory = document.getElementById("directory");
  var frame = document.getElementById("app-frame");
  var iframe = document.getElementById("app-iframe");
  var back = document.getElementById("app-back");
  var openFull = document.getElementById("app-open");
  var grid = document.getElementById("app-grid");
  var sort = document.getElementById("app-sort");
  var search = document.getElementById("app-search");
  var count = document.getElementById("app-count");
  var empty = document.getElementById("app-empty");
  var colophon = document.querySelector(".colophon");

  // slug -> { url, name }, built from the rendered cards so the registry stays the one source.
  var apps = {};
  var cards = grid ? Array.prototype.slice.call(grid.querySelectorAll("a.card[data-app]")) : [];
  cards.forEach(function (card) {
    apps[card.getAttribute("data-app")] = {
      url: card.getAttribute("href"),
      name: card.closest("li").getAttribute("data-name") || card.getAttribute("data-app"),
    };
  });

  /* --- Framing ---------------------------------------------------------- */

  function currentSlug() {
    return decodeURIComponent((location.hash || "").replace(/^#/, "")).trim();
  }

  function showDirectory() {
    if (frame) frame.hidden = true;
    if (iframe && iframe.getAttribute("src") !== "about:blank") {
      iframe.setAttribute("src", "about:blank");
    }
    if (directory) directory.hidden = false;
    if (back) back.hidden = true;
    if (openFull) openFull.hidden = true;
    if (colophon) colophon.hidden = false;
    document.body.classList.remove("is-app");
    document.title = "Prototype";
  }

  function showApp(slug) {
    var app = apps[slug];
    if (!app) {
      showDirectory();
      return;
    }
    if (iframe && iframe.getAttribute("src") !== app.url) {
      iframe.setAttribute("src", app.url);
    }
    if (iframe) iframe.setAttribute("title", app.name);
    if (directory) directory.hidden = true;
    if (frame) frame.hidden = false;
    if (back) back.hidden = false;
    if (openFull) {
      openFull.setAttribute("href", app.url);
      openFull.hidden = false;
    }
    if (colophon) colophon.hidden = true;
    document.body.classList.add("is-app");
    document.title = app.name + " \u2014 Prototype";
  }

  function route() {
    var slug = currentSlug();
    if (slug && apps[slug]) {
      showApp(slug);
    } else {
      showDirectory();
    }
  }

  cards.forEach(function (card) {
    card.addEventListener("click", function (event) {
      // Let modified clicks (new tab, etc.) behave normally.
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
        return;
      }
      event.preventDefault();
      location.hash = "#" + card.getAttribute("data-app");
    });
  });

  if (back) {
    back.addEventListener("click", function (event) {
      event.preventDefault();
      if (location.hash) {
        // Drop the hash without a reload, then re-render the directory.
        history.pushState("", document.title, location.pathname + location.search);
      }
      showDirectory();
    });
  }

  window.addEventListener("hashchange", route);

  /* --- Catalog: sort + search ------------------------------------------- */

  var lis = grid ? Array.prototype.slice.call(grid.querySelectorAll("li")) : [];

  function num(li, attr) {
    var v = parseInt(li.getAttribute(attr), 10);
    return isNaN(v) ? 0 : v;
  }

  function firstSeen(li) {
    return li.getAttribute("data-first-seen") || "";
  }

  function applySort(mode) {
    if (!grid) return;
    var ordered = lis.slice().sort(function (a, b) {
      if (mode === "popular") {
        var byOpens = num(b, "data-opens") - num(a, "data-opens");
        if (byOpens !== 0) return byOpens;
      }
      // Latest, and the tie-breaker for Popular: newest first_seen wins.
      return firstSeen(b).localeCompare(firstSeen(a));
    });
    ordered.forEach(function (li) {
      grid.appendChild(li);
    });
  }

  function pad(n) {
    return (n < 10 ? "0" : "") + n;
  }

  function applySearch(query) {
    var q = (query || "").trim().toLowerCase();
    var visible = 0;
    lis.forEach(function (li) {
      var hay =
        (li.getAttribute("data-name") || "").toLowerCase() +
        " " +
        (li.getAttribute("data-desc") || "").toLowerCase();
      var match = q === "" || hay.indexOf(q) !== -1;
      li.hidden = !match;
      if (match) visible++;
    });
    if (count) count.textContent = pad(visible);
    if (empty) empty.hidden = visible !== 0 || lis.length === 0;
    if (grid) grid.hidden = visible === 0 && lis.length !== 0;
  }

  if (sort) {
    var buttons = Array.prototype.slice.call(sort.querySelectorAll(".seg-btn"));
    var saved = null;
    try {
      saved = localStorage.getItem("home-sort");
    } catch (e) {
      saved = null;
    }

    var selectSort = function (mode, persist) {
      buttons.forEach(function (btn) {
        var on = btn.getAttribute("data-sort") === mode;
        btn.classList.toggle("is-on", on);
        btn.setAttribute("aria-selected", on ? "true" : "false");
      });
      applySort(mode);
      if (persist) {
        try {
          localStorage.setItem("home-sort", mode);
        } catch (e) {
          /* ignore */
        }
      }
    };

    buttons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        selectSort(btn.getAttribute("data-sort"), true);
      });
    });

    selectSort(saved === "popular" ? "popular" : "latest", false);
  }

  if (search) {
    search.addEventListener("input", function () {
      applySearch(search.value);
    });
  }

  route();
})();
