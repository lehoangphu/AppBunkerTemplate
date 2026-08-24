/* Admin console — client-side ranking, period switching and the per-app detail overlay.
 *
 * Progressive enhancement, the same discipline the launcher uses: the table is server-rendered and
 * already sorted, and the period filter is a set of real links. With JavaScript off the console is
 * fully usable — you just re-load to change period instead of sorting in place. */

(function () {
  "use strict";

  var table = document.getElementById("ad-table");
  var overlay = document.getElementById("ad-detail");
  var overlayBody = document.getElementById("ad-detail-body");
  var overlayTitle = document.getElementById("ad-detail-h");
  var closeBtn = document.getElementById("ad-close");

  function currentPeriod() {
    var on = document.querySelector(".ad-period.is-on");
    return (on && on.dataset.period) || "week";
  }

  /* --- Ranking ---------------------------------------------------------------------------- */

  // Missing values sort last whichever way the column is pointing. An app with no telemetry has an
  // *absent* number, not a low one, so letting it float to the top of an ascending sort would read
  // as "least used" — which is a claim the data does not make.
  function valueOf(row, key) {
    var raw = row.dataset[key];
    if (raw === undefined || raw === "") return null;
    if (key === "name") return raw.toLowerCase();
    if (key === "last") return Date.parse(raw) || null;
    var n = parseFloat(raw);
    return isNaN(n) ? null : n;
  }

  function sortBy(key, ascending) {
    var body = table.tBodies[0];
    var rows = Array.prototype.slice.call(body.rows);
    rows.sort(function (a, b) {
      var av = valueOf(a, key);
      var bv = valueOf(b, key);
      if (av === null && bv === null) return 0;
      if (av === null) return 1;
      if (bv === null) return -1;
      if (av < bv) return ascending ? -1 : 1;
      if (av > bv) return ascending ? 1 : -1;
      return 0;
    });
    rows.forEach(function (row) {
      body.appendChild(row);
    });
  }

  if (table) {
    Array.prototype.forEach.call(table.tHead.rows[0].cells, function (th) {
      th.addEventListener("click", function () {
        var key = th.dataset.sort;
        if (!key) return;
        // Text ascends first (A→Z); numbers descend first (biggest first), which is what you want
        // from a usage table nine times out of ten.
        var wasSorted = th.getAttribute("aria-sort");
        var ascending = wasSorted === "descending" ? true : wasSorted === "ascending" ? false : key === "name";
        Array.prototype.forEach.call(table.tHead.rows[0].cells, function (other) {
          other.removeAttribute("aria-sort");
        });
        th.setAttribute("aria-sort", ascending ? "ascending" : "descending");
        sortBy(key, ascending);
      });
    });
  }

  /* --- Detail overlay --------------------------------------------------------------------- */

  function esc(value) {
    return String(value === null || value === undefined ? "" : value).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function fact(label, value) {
    return (
      '<div class="ad-stat"><span class="ad-stat-n">' +
      esc(value) +
      '</span><span class="ad-stat-l">' +
      esc(label) +
      "</span></div>"
    );
  }

  function chart(series) {
    if (!series || !series.length) {
      return '<p class="ad-empty">No opens in this period.</p>';
    }
    var peak = series.reduce(function (max, point) {
      return Math.max(max, point.opens);
    }, 0);
    var bars = series
      .map(function (point) {
        // Scale against the peak, with a visible floor so a quiet-but-nonzero day is not drawn as
        // nothing — the difference between 0 and 1 is exactly what a usage chart is for.
        var pct = peak ? Math.max(2, Math.round((point.opens / peak) * 100)) : 0;
        return (
          '<div class="ad-bar" style="height:' +
          pct +
          '%" title="' +
          esc(point.date) +
          ": " +
          esc(point.opens) +
          ' opens"></div>'
        );
      })
      .join("");
    return (
      '<div class="ad-chart">' +
      bars +
      '</div><div class="ad-chart-axis"><span>' +
      esc(series[0].date) +
      "</span><span>peak " +
      esc(peak) +
      "</span><span>" +
      esc(series[series.length - 1].date) +
      "</span></div>"
    );
  }

  function events(list, declared) {
    if (!list || !list.length) {
      if (declared && declared.length) {
        // Instrumented but nothing recorded yet in this window. Say which scenarios are being
        // watched — "no data" and "no such feature" are different findings.
        return (
          '<p class="ad-empty">No scenarios recorded in this period. Watching: ' +
          declared.map(esc).join(", ") +
          ".</p>"
        );
      }
      return (
        '<p class="ad-empty">This app is not instrumented yet. Opens are counted for every app; ' +
        "per-feature scenarios are being added app by app.</p>"
      );
    }
    var seen = {};
    list.forEach(function (row) {
      seen[row.event] = true;
    });
    var rows = list
      .map(function (row) {
        var avg =
          row.avgValue === null || row.avgValue === undefined
            ? "&mdash;"
            : esc(row.avgValue) + (row.unit ? " " + esc(row.unit) : "");
        return (
          '<tr><td class="ad-app"><span class="ad-app-name">' +
          esc(row.label || row.event) +
          '</span><span class="ad-app-slug">' +
          esc(row.event) +
          '</span></td><td class="ad-num">' +
          esc(row.count) +
          '</td><td class="ad-num">' +
          (row.users === null || row.users === undefined ? "&mdash;" : esc(row.users)) +
          '</td><td class="ad-num ad-dim">' +
          avg +
          "</td></tr>"
        );
      })
      .join("");

    // Declared-but-never-fired scenarios are shown too. A feature nobody has used is exactly the
    // sort of thing a usage console should be able to tell you, and omitting it hides the finding.
    var quiet = (declared || [])
      .filter(function (name) {
        return !seen[name];
      })
      .map(function (name) {
        return (
          '<tr class="ad-quiet"><td class="ad-app"><span class="ad-app-name">' +
          esc(name.replace(/_/g, " ").replace(/^./, function (c) { return c.toUpperCase(); })) +
          '</span><span class="ad-app-slug">' +
          esc(name) +
          '</span></td><td class="ad-num"><span class="ad-nil">0</span></td>' +
          '<td class="ad-num"><span class="ad-nil">&mdash;</span></td>' +
          '<td class="ad-num"><span class="ad-nil">&mdash;</span></td></tr>'
        );
      })
      .join("");

    return (
      '<table class="ad-table"><thead><tr><th class="ad-th-text">Scenario</th><th>Count</th>' +
      "<th>Users</th><th>Avg value</th></tr></thead><tbody>" +
      rows +
      quiet +
      "</tbody></table>"
    );
  }

  function openDetail(slug, name) {
    overlayTitle.textContent = name;
    overlayBody.innerHTML = '<p class="ad-empty">Loading…</p>';
    overlay.hidden = false;

    fetch("/admin/api/apps/" + encodeURIComponent(slug) + "?period=" + encodeURIComponent(currentPeriod()), {
      headers: { Accept: "application/json" },
credentials: "same-origin",
    })
      .then(function (response) {
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.json();
      })
      .then(function (data) {
        var app = data.app || {};
        overlayBody.innerHTML =
          '<div class="ad-facts">' +
          fact("opens this " + esc(data.period), app.opens) +
          fact("all time", app.totalOpens) +
          fact("first seen", app.firstSeenAt ? app.firstSeenAt.slice(0, 10) : "—") +
          fact("last used", app.lastOpenAt ? app.lastOpenAt.slice(0, 10) : "—") +
          "</div>" +
          chart(data.series) +
          "<h3>Scenarios</h3>" +
          events(data.events, data.declared);
      })
      .catch(function (error) {
        // Say what failed. A silent empty panel is indistinguishable from an app with no usage,
        // which is the one thing this console must never blur.
        overlayBody.innerHTML = '<p class="ad-empty">Could not load detail: ' + esc(error.message) + "</p>";
      });
  }

  function closeDetail() {
    overlay.hidden = true;
    overlayBody.innerHTML = "";
  }

  if (table) {
    table.tBodies[0].addEventListener("click", function (event) {
      var row = event.target.closest("tr[data-slug]");
      if (row) openDetail(row.dataset.slug, row.dataset.name);
    });
    table.tBodies[0].addEventListener("keydown", function (event) {
      if (event.key !== "Enter" && event.key !== " ") return;
      var row = event.target.closest("tr[data-slug]");
      if (!row) return;
      event.preventDefault();
      openDetail(row.dataset.slug, row.dataset.name);
    });
  }

  if (closeBtn) closeBtn.addEventListener("click", closeDetail);
  if (overlay) {
    overlay.addEventListener("click", function (event) {
      if (event.target === overlay) closeDetail();
    });
  }
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && overlay && !overlay.hidden) closeDetail();
  });
})();
