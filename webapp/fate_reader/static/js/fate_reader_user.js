/* USER_READING_MODE — the client.
 *
 * Its entire job is to render a server-owned UserReadingViewModel. It does not know what a claim,
 * a palace, a relevance set or a semantic snapshot is, and it must never learn: §27 puts the
 * hierarchy, the summaries, the grouping, the status wording and the timeline on the server so that
 * "what does a normal user see?" has an answer a test can read without a browser.
 *
 * Two consequences show up throughout this file:
 *
 *   - Nothing here composes prose. Every string rendered comes out of the payload. Where you would
 *     expect a template literal building a sentence, there is a property read instead.
 *   - Level 3 is fetched, not hidden. The evidence panel is empty markup until the reader opens it,
 *     and the request carries `readingId` so a fragment can never be shown under an overview it
 *     does not belong to (§60).
 *
 * Interaction state (current topic, open accordions, selected decade) lives in sessionStorage.
 * Astrology never does: a refresh always rebuilds from the server (§55).
 */
(function () {
  "use strict";

  var BASE = "/fate_reader";
  var STATE_KEY = "fate-reader-user-reading";

  var state = {
    chart: null,
    birth: null,
    reading: null,
    pane: "overview",
    topicId: "",
    decadeIndex: 0,
    openEvidence: {},
    evidenceCache: {},
  };

  var el = {};

  function $(id) {
    return document.getElementById(id);
  }

  function text(node, value) {
    node.textContent = value == null ? "" : String(value);
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function make(tag, className, content) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (content != null) node.textContent = String(content);
    return node;
  }

  function show(node, on) {
    if (node) node.hidden = !on;
  }

  // --- persistence: interaction only, never content -------------------------------------------

  function saveState() {
    try {
      sessionStorage.setItem(
        STATE_KEY,
        JSON.stringify({
          birth: state.birth,
          pane: state.pane,
          topicId: state.topicId,
          decadeIndex: state.decadeIndex,
          openEvidence: state.openEvidence,
        })
      );
    } catch (err) {
      /* a full or disabled store must never cost the reader their reading */
    }
  }

  function loadState() {
    try {
      var raw = sessionStorage.getItem(STATE_KEY);
      if (!raw) return null;
      return JSON.parse(raw);
    } catch (err) {
      return null;
    }
  }

  // --- network ----------------------------------------------------------------------------------

  function post(path, body) {
    return fetch(BASE + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(function (res) {
      return res.json().then(
        function (data) {
          if (!res.ok) {
            var err = new Error((data && data.message) || "request failed");
            err.payload = data;
            err.status = res.status;
            throw err;
          }
          return data;
        },
        function () {
          throw new Error("request failed");
        }
      );
    });
  }

  // --- screens ----------------------------------------------------------------------------------

  function screen(name) {
    document.querySelector(".fru").setAttribute("data-screen", name);
    show(el.gate, name === "form");
    show(el.loading, name === "loading");
    show(el.error, name === "error");
    show(el.reading, name === "reading");
  }

  function fail(message) {
    // §58 — a controlled error. Never a half-rendered reading, never invented content.
    text(el.errorText, message || "Bản đọc chưa dựng được. Vui lòng thử lại.");
    screen("error");
  }

  // --- rendering: overview ----------------------------------------------------------------------

  /**
   * One titled block of lines, or nothing at all.
   *
   * Returns a document fragment rather than null for an empty list so every call site can append
   * unconditionally: a renderer that has to remember to null-check each optional block is a renderer
   * where one forgotten check silently drops a section of the reading.
   *
   * @param {string} cls  block class
   * @param {string} title  heading text
   * @param {Array<string>} lines  the lines; empty or missing renders nothing
   * @param {string} [as]  "p" for paragraphs, otherwise a bulleted list
   */
  function renderList(cls, title, lines, as) {
    if (!lines || !lines.length) return document.createDocumentFragment();
    var box = make("div", cls + " fru-block");
    box.appendChild(make("h3", "fru-block-title", title));
    if (as === "p") {
      lines.forEach(function (line) { box.appendChild(make("p", null, line)); });
      return box;
    }
    var list = make("ul");
    lines.forEach(function (line) { list.appendChild(make("li", null, line)); });
    box.appendChild(list);
    return box;
  }

  function renderIdentity(reading) {
    var id = reading.identity;
    text(el.identityTitle, id.title);
    var sub = [id.genderLabel, id.birthLine, id.hourLine].filter(Boolean).join(" · ");
    text(el.identitySub, sub);

    clear(el.identityFacts);
    id.facts.forEach(function (fact) {
      var wrap = make("div");
      wrap.appendChild(make("dt", null, fact.label));
      wrap.appendChild(make("dd", null, fact.value));
      el.identityFacts.appendChild(wrap);
    });

    clear(el.identityNow);
    if (id.currentDecadeLabel) {
      el.identityNow.appendChild(
        make("span", "fru-now-chip", "Đại vận hiện tại: " + id.currentDecadeLabel)
      );
    }
    if (id.viewingYearLabel) {
      el.identityNow.appendChild(
        make("span", "fru-now-chip", "Năm đang xem: " + id.viewingYearLabel)
      );
    }

    // Right-hand context panel (§25): Mệnh, Thân, current decade, viewing year. Nothing else.
    clear(el.contextList);
    var rows = id.facts.slice(0, 2).concat([
      { label: "Đại vận hiện tại", value: id.currentDecadeLabel },
      { label: "Năm đang xem", value: id.viewingYearLabel },
    ]);
    rows.filter(function (r) { return r.value; }).forEach(function (row) {
      var wrap = make("div");
      wrap.appendChild(make("dt", null, row.label));
      wrap.appendChild(make("dd", null, row.value));
      el.contextList.appendChild(wrap);
    });
  }

  function renderOverview(reading) {
    var ov = reading.overview;
    text(el.ovTakeaway, ov.takeaway);
    clear(el.ovProse);
    (ov.paragraphs || []).filter(Boolean).forEach(function (p) {
      el.ovProse.appendChild(make("p", null, p));
    });
    text(el.ovStatus, ov.statusNote);

    clear(el.cardGrid);
    (reading.primaryTopicCards || []).forEach(function (card) {
      el.cardGrid.appendChild(renderCardTile(card));
    });

    clear(el.secondaryGrid);
    var extras = (reading.secondaryTopics || []).map(function (card) {
      return { id: card.id, title: card.title };
    });
    extras.push({ id: "decades", title: "Đại vận" });
    extras.push({ id: "chart", title: reading.chartAccess.title });
    extras.push({ id: "bazi", title: reading.baziAccess.title });
    extras.push({ id: "method", title: reading.methodologyAccess.title });
    extras.forEach(function (item) {
      var li = make("li");
      var button = make("button", "fru-chip", item.title);
      button.type = "button";
      button.addEventListener("click", function () { open(item.id); });
      li.appendChild(button);
      el.secondaryGrid.appendChild(li);
    });
  }

  function renderCardTile(card) {
    var li = make("li");
    var button = make("button", "fru-card");
    button.type = "button";
    if (card.id === "current-decade" || card.id === "current-year") {
      button.setAttribute("data-now", "true");
    }

    var title = make("h3", "fru-card-title");
    title.appendChild(document.createTextNode(card.title));
    if (button.getAttribute("data-now") === "true") {
      title.appendChild(make("span", "fru-badge", "Hiện tại"));
    }
    button.appendChild(title);
    var tile = card.tile || {};
    button.appendChild(make("p", "fru-card-take", tile.purpose || card.takeaway));
    // §10 — a card carries one approved highlight *if one exists*. It used to carry the palaces the
    // topic reads and the number of facts behind it; both were true and neither helped anyone
    // choose which card to open, which is the only job this face has.
    if (tile.highlight) {
      button.appendChild(make("p", "fru-card-highlight", tile.highlight));
    }
    button.appendChild(make("span", "fru-card-more", "Xem chi tiết →"));
    button.addEventListener("click", function () { open(card.id); });
    li.appendChild(button);
    return li;
  }

  // --- rendering: navigation --------------------------------------------------------------------

  function renderNav(reading) {
    clear(el.navList);
    (reading.navigationGroups || []).forEach(function (group) {
      var li = make("li");
      if (group.items.length === 0) {
        li.appendChild(navLink(group.id === "overview" ? "overview" : group.id, group.title, true));
      } else {
        li.appendChild(make("p", "fru-nav-group-title", group.title));
        var sub = make("ul", "fru-nav-list");
        group.items.forEach(function (item) {
          var subLi = make("li");
          subLi.appendChild(navLink(item.id, item.title, false));
          sub.appendChild(subLi);
        });
        li.appendChild(sub);
      }
      el.navList.appendChild(li);
    });
  }

  function navLink(targetId, label, isTop) {
    var button = make("button", "fru-nav-link", label);
    button.type = "button";
    button.setAttribute("data-target", targetId);
    if (isTop) button.style.fontWeight = "700";
    button.addEventListener("click", function () {
      open(targetId);
      el.nav.setAttribute("data-open", "false");
      el.navToggle.setAttribute("aria-expanded", "false");
    });
    return button;
  }

  function markNav(targetId) {
    var links = el.navList.querySelectorAll(".fru-nav-link");
    Array.prototype.forEach.call(links, function (link) {
      if (link.getAttribute("data-target") === targetId) {
        link.setAttribute("aria-current", "true");
      } else {
        link.removeAttribute("aria-current");
      }
    });
  }

  // --- rendering: topic detail (§9) --------------------------------------------------------------

  function renderTopic(card) {
    var pane = el.paneTopic;
    clear(pane);

    pane.appendChild(make("h2", "fru-topic-title", card.title));
    if (card.kicker) pane.appendChild(make("p", "fru-topic-kicker", card.kicker));

    // The default hierarchy of §9: takeaway, overview, (interpretation), Nói gọn, Bát Tự, then a
    // collapsed evidence control. Nothing technical is open when this runs.
    if (card.takeaway) pane.appendChild(make("p", "fru-takeaway", card.takeaway));

    if (card.overview && card.overview.length) {
      var prose = make("div", "fru-prose fru-block");
      card.overview.forEach(function (p) { prose.appendChild(make("p", null, p)); });
      pane.appendChild(prose);
    }

    // §31 — the reader format. Luận giải carries the reading itself; Mặt thuận and Điểm cần lưu ý
    // are the two halves that make it a reading rather than a horoscope, and they are rendered as
    // separate blocks because a reader scanning a card looks for one of the two, not for both.
    // Every block is absent, not empty, when the policy has nothing approved for this topic.
    pane.appendChild(renderList("fru-luangiai", "Luận giải", card.luanGiai, "p"));
    pane.appendChild(renderList("fru-matthuan", "Mặt thuận", card.matThuan));
    pane.appendChild(renderList("fru-luuy", "Điểm cần lưu ý", card.diemCanLuuY));
    pane.appendChild(renderList("fru-thuchanh", "Trong thực tế", card.thucHanh));

    if (card.highlight) {
      // Not rendered: the structures it names already appear in the overview paragraph and again in
      // Nói gọn, and §48 is explicit that the same fact should not have its full explanation
      // repeated in one view. It stays in the payload because the card tile and the audit both use
      // it; the reading itself does not need to say it a third time.
      void card.highlight;
    }

    if (card.statusNote) {
      pane.appendChild(make("p", "fru-status", card.statusNote));
    }

    if (card.noiGon && card.noiGon.length) {
      var box = make("div", "fru-noigon fru-block");
      box.appendChild(make("h3", "fru-noigon-title", "Nói gọn"));
      var ul = make("ul");
      card.noiGon.forEach(function (b) { ul.appendChild(make("li", null, b)); });
      box.appendChild(ul);
      pane.appendChild(box);
    }

    if (card.bazi) {
      pane.appendChild(renderBazi(card.bazi));
    }

    if (card.evidence && card.evidence.available) {
      pane.appendChild(renderEvidenceControl(card.id, card.evidence.label));
    }

    if (card.related && card.related.length) {
      var rel = make("ul", "fru-related");
      card.related.forEach(function (link) {
        var li = make("li");
        var button = make("button", null, link.label);
        button.type = "button";
        button.addEventListener("click", function () { open(link.id); });
        li.appendChild(button);
        rel.appendChild(li);
      });
      pane.appendChild(rel);
    }
  }

  function renderBazi(bazi) {
    var box = make("div", "fru-bazi fru-block");
    box.appendChild(make("h3", "fru-bazi-title", bazi.title));
    if (bazi.lines && bazi.lines.length) {
      var ul = make("ul");
      bazi.lines.forEach(function (line) { ul.appendChild(make("li", null, line)); });
      box.appendChild(ul);
    }
    if (bazi.note) box.appendChild(make("p", "fru-bazi-note", bazi.note));
    return box;
  }

  // --- rendering: level 3 ------------------------------------------------------------------------

  function renderEvidenceControl(topicId, label) {
    var wrap = make("div", "fru-evidence");
    var bodyId = "fru-ev-" + topicId;

    var toggle = make("button", "fru-evidence-toggle");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", bodyId);
    toggle.appendChild(make("span", "fru-evidence-caret", "▸"));
    toggle.appendChild(make("span", null, label || "Xem cơ sở luận giải"));

    var body = make("div", "fru-evidence-body");
    body.id = bodyId;
    body.hidden = true;

    toggle.addEventListener("click", function () {
      var open = toggle.getAttribute("aria-expanded") === "true";
      toggle.setAttribute("aria-expanded", open ? "false" : "true");
      body.hidden = open;
      state.openEvidence[topicId] = !open;
      saveState();
      if (!open) loadEvidence(topicId, body);
    });

    wrap.appendChild(toggle);
    wrap.appendChild(body);

    // Restore a reader's own expansion from earlier in the session (§55) — never a default.
    if (state.openEvidence[topicId]) {
      toggle.setAttribute("aria-expanded", "true");
      body.hidden = false;
      loadEvidence(topicId, body);
    }
    return wrap;
  }

  function loadEvidence(topicId, body) {
    if (body.getAttribute("data-loaded") === "true") return;
    clear(body);
    body.appendChild(make("p", "fru-evidence-intro", "Đang tải cơ sở…"));

    var cached = state.evidenceCache[topicId];
    if (cached) {
      paintEvidence(body, cached);
      return;
    }

    post("/api/user-reading/evidence", {
      chart: state.chart,
      topicId: topicId,
      year: state.birth.viewYear,
      // §60 — the detail must prove it belongs to the reading on screen. A mismatch is refused by
      // the server rather than answered from a fresh build.
      readingId: state.reading.readingId,
    })
      .then(function (data) {
        state.evidenceCache[topicId] = data;
        paintEvidence(body, data);
      })
      .catch(function () {
        clear(body);
        body.appendChild(
          make("p", "fru-evidence-intro", "Chưa tải được phần cơ sở. Vui lòng thử lại.")
        );
      });
  }

  function paintEvidence(body, data) {
    clear(body);
    body.setAttribute("data-loaded", "true");
    if (data.intro) body.appendChild(make("p", "fru-evidence-intro", data.intro));

    if (data.facets && data.facets.length) {
      if (data.facetsTitle) {
        body.appendChild(make("h4", "fru-facets-title", data.facetsTitle));
      }
      var facets = make("div", "fru-facets");
      data.facets.forEach(function (group) {
        var block = make("div", "fru-facet-group");
        block.appendChild(make("h5", "fru-facet-scope", group.scope));
        var list = make("dl", "fru-facet-list");
        group.items.forEach(function (item) {
          var row = make("div", "fru-facet");
          row.appendChild(make("dt", null, item.facet));
          row.appendChild(make("dd", "fru-facet-state", item.state));
          list.appendChild(row);
        });
        block.appendChild(list);
        facets.appendChild(block);
      });
      body.appendChild(facets);
    }

    // §5/§30 — the approved interpretations the narrative set aside. First among the panels,
    // because a reader who opened this panel after a focused card is most likely asking "what else
    // did my chart say?", and that is the one question the rest of the evidence answers only
    // indirectly. Level 2 presents one theme; this is where the others keep their own words, so
    // "focus the narrative" never means "throw five approved readings away".
    if (data.deferred && data.deferred.length) {
      var extra = make("div", "fru-evidence-deferred");
      extra.appendChild(make("h4", null, data.deferredTitle || "Các yếu tố bổ sung"));
      if (data.deferredIntro) {
        extra.appendChild(make("p", "fru-evidence-intro", data.deferredIntro));
      }
      var extraList = make("ul");
      data.deferred.forEach(function (line) { extraList.appendChild(make("li", null, line)); });
      extra.appendChild(extraList);
      body.appendChild(extra);
    }

    (data.groups || []).forEach(function (group) {
      var block = make("div", "fru-evidence-group");
      block.appendChild(make("h4", null, group.title));
      var ul = make("ul");
      group.lines.forEach(function (line) { ul.appendChild(make("li", null, line)); });
      block.appendChild(ul);
      body.appendChild(block);
    });

    // §4/§16 — where the methodology went. Last, because it answers "why does it say so little?",
    // which is a question a reader only has after they have read the evidence above it.
    if (data.method && data.method.length) {
      var method = make("div", "fru-evidence-method");
      method.appendChild(make("h4", null, data.methodTitle || "Phương pháp & giới hạn"));
      var notes = make("ul");
      data.method.forEach(function (line) { notes.appendChild(make("li", null, line)); });
      method.appendChild(notes);
      body.appendChild(method);
    }
  }

  // --- rendering: decades (§18–§21, §50–§51) -----------------------------------------------------

  function renderDecades(reading, focusIndex) {
    var pane = el.paneDecades;
    clear(pane);
    var tl = reading.decadeTimeline;

    pane.appendChild(make("h2", "fru-topic-title", tl.title));
    pane.appendChild(make("p", "fru-topic-kicker", tl.lede));

    var strip = make("div", "fru-timeline");
    strip.setAttribute("role", "tablist");
    strip.setAttribute("aria-label", tl.title);
    var target = focusIndex || tl.currentIndex || 1;
    var focusNode = null;

    tl.entries.forEach(function (entry) {
      var button = make("button", "fru-tl-item");
      button.type = "button";
      button.setAttribute("role", "tab");
      button.setAttribute("aria-selected", entry.index === target ? "true" : "false");
      button.setAttribute("aria-current", entry.index === target ? "true" : "false");
      if (entry.isCurrent) button.setAttribute("data-now", "true");
      button.appendChild(make("span", "fru-tl-age", entry.ageLabel));
      button.appendChild(make("span", "fru-tl-years", entry.yearLabel));
      if (entry.currentMark) {
        button.appendChild(make("span", "fru-tl-now", entry.currentMark));
      }
      button.addEventListener("click", function () {
        state.decadeIndex = entry.index;
        saveState();
        renderDecades(reading, entry.index);
      });
      button.addEventListener("keydown", function (event) {
        // Roving arrow-key movement along the timeline, as a tablist should have (§56).
        var delta = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
        if (!delta) return;
        event.preventDefault();
        var next = strip.children[Array.prototype.indexOf.call(strip.children, button) + delta];
        if (next) next.focus();
      });
      if (entry.index === target) focusNode = button;
      strip.appendChild(button);
    });
    pane.appendChild(strip);

    var entry = tl.entries.filter(function (e) { return e.index === target; })[0];
    if (!entry) return;

    // The current decade is expanded with its full detail; any other decade shows its collapsed
    // summary until the reader opens it (§19/§51).
    if (entry.isCurrent && reading.currentDecade) {
      pane.appendChild(renderCurrentDecade(reading.currentDecade));
    } else {
      var box = make("div", "fru-decade-detail");
      box.appendChild(make("h3", "fru-card-title", entry.ageLabel + " tuổi · " + entry.yearLabel));
      if (entry.focus) box.appendChild(make("p", "fru-highlight", entry.focus));
      (entry.overview || []).forEach(function (p) {
        box.appendChild(make("p", null, p));
      });
      box.appendChild(renderEvidenceControl("decades", "Xem cơ sở đại vận"));
      pane.appendChild(box);
    }

    if (focusNode && focusNode.scrollIntoView) {
      focusNode.scrollIntoView({ block: "nearest", inline: "center" });
    }
  }

  function renderCurrentDecade(detail) {
    var box = make("div", "fru-decade-detail");
    box.setAttribute("data-now", "true");
    var head = make("h3", "fru-card-title");
    head.appendChild(document.createTextNode(detail.ageLabel + " · " + detail.yearLabel));
    head.appendChild(make("span", "fru-badge", "Hiện tại"));
    box.appendChild(head);

    if (detail.takeaway) box.appendChild(make("p", "fru-takeaway", detail.takeaway));
    (detail.overview || []).forEach(function (p) { box.appendChild(make("p", null, p)); });

    // §28 — the same reader format as a topic card, so a period is read the way everything else is.
    box.appendChild(renderList("fru-luangiai", "Luận giải", detail.luanGiai, "p"));
    box.appendChild(renderList("fru-matthuan", "Mặt thuận", detail.matThuan));
    box.appendChild(renderList("fru-luuy", "Điểm cần lưu ý", detail.diemCanLuuY));
    box.appendChild(renderList("fru-thuchanh", "Trong thực tế", detail.thucHanh));

    if (detail.activated && detail.activated.length) {
      box.appendChild(make("h4", "fru-bazi-title", detail.activatedTitle));
      var ul = make("ul", "fru-activated");
      detail.activated.forEach(function (a) { ul.appendChild(make("li", null, a)); });
      box.appendChild(ul);
    }

    if (detail.noiGon && detail.noiGon.length) {
      var noi = make("div", "fru-noigon fru-block");
      noi.appendChild(make("h4", "fru-noigon-title", "Nói gọn"));
      var list = make("ul");
      detail.noiGon.forEach(function (b) { list.appendChild(make("li", null, b)); });
      noi.appendChild(list);
      box.appendChild(noi);
    }

    if (detail.bazi) box.appendChild(renderBazi(detail.bazi));
    if (detail.statusNote) box.appendChild(make("p", "fru-status", detail.statusNote));
    box.appendChild(renderEvidenceControl("current-decade", detail.evidenceLabel));
    return box;
  }

  // --- rendering: method, chart, bazi ------------------------------------------------------------

  function renderMethod(reading) {
    var pane = el.paneMethod;
    clear(pane);
    var m = reading.methodologyAccess;
    pane.appendChild(make("h2", "fru-topic-title", m.title));
    pane.appendChild(make("p", "fru-topic-kicker", m.lede));

    var rows = make("dl", "fru-method-rows");
    (m.rows || []).forEach(function (row) {
      var wrap = make("div");
      wrap.appendChild(make("dt", null, row.label));
      wrap.appendChild(make("dd", null, row.value));
      rows.appendChild(wrap);
    });
    pane.appendChild(rows);

    var notes = make("ul", "fru-method-notes");
    (m.notes || []).forEach(function (note) { notes.appendChild(make("li", null, note)); });
    pane.appendChild(notes);

    var found = reading.foundationCompact;
    if (found && found.rows && found.rows.length) {
      pane.appendChild(make("h3", "fru-h2", found.title));
      var frows = make("dl", "fru-method-rows");
      found.rows.forEach(function (row) {
        var wrap = make("div");
        wrap.appendChild(make("dt", null, row.label));
        wrap.appendChild(make("dd", null, row.value));
        frows.appendChild(wrap);
      });
      pane.appendChild(frows);
    }
  }

  function renderSimple(access, extraNodes) {
    var pane = el.paneChart;
    clear(pane);
    pane.appendChild(make("h2", "fru-topic-title", access.title));
    pane.appendChild(make("p", "fru-topic-kicker", access.lede));
    if (access.note) pane.appendChild(make("p", "fru-status", access.note));
    (extraNodes || []).forEach(function (node) { pane.appendChild(node); });
  }

  // --- routing ------------------------------------------------------------------------------------

  function findCard(reading, id) {
    var all = (reading.primaryTopicCards || []).concat(reading.secondaryTopics || []);
    return all.filter(function (c) { return c.id === id; })[0];
  }

  function open(targetId) {
    var reading = state.reading;
    if (!reading) return;

    show(el.paneOverview, false);
    show(el.paneTopic, false);
    show(el.paneDecades, false);
    show(el.paneMethod, false);
    show(el.paneChart, false);

    if (!targetId || targetId === "overview") {
      state.pane = "overview";
      state.topicId = "";
      show(el.paneOverview, true);
      show(el.back, false);
    } else if (targetId === "decades") {
      state.pane = "decades";
      state.topicId = "decades";
      renderDecades(reading, state.decadeIndex || reading.decadeTimeline.currentIndex);
      show(el.paneDecades, true);
      show(el.back, true);
    } else if (targetId === "method") {
      state.pane = "method";
      state.topicId = "method";
      renderMethod(reading);
      show(el.paneMethod, true);
      show(el.back, true);
    } else if (targetId === "chart") {
      state.pane = "chart";
      state.topicId = "chart";
      renderSimple(reading.chartAccess, [renderEvidenceControl("identity", "Xem cơ sở lá số")]);
      show(el.paneChart, true);
      show(el.back, true);
    } else if (targetId === "bazi") {
      state.pane = "chart";
      state.topicId = "bazi";
      renderSimple(reading.baziAccess, []);
      show(el.paneChart, true);
      show(el.back, true);
    } else {
      var card = findCard(reading, targetId);
      if (!card) {
        show(el.paneOverview, true);
        state.pane = "overview";
        return;
      }
      state.pane = "topic";
      state.topicId = targetId;
      renderTopic(card);
      show(el.paneTopic, true);
      show(el.back, true);
    }

    markNav(state.topicId || "overview");
    saveState();
    if (el.main && el.main.scrollIntoView) {
      window.scrollTo({ top: 0, behavior: "auto" });
    }
  }

  // --- boot ---------------------------------------------------------------------------------------

  function renderReading(reading) {
    state.reading = reading;
    renderIdentity(reading);
    renderOverview(reading);
    renderNav(reading);
    screen("reading");
    open(state.pane === "overview" ? "overview" : state.topicId);
  }

  function loadReading(birth) {
    state.birth = birth;
    screen("loading");
    post("/api/chart", birth)
      .then(function (data) {
        state.chart = data.chart;
        return post("/api/user-reading", { chart: data.chart, year: birth.viewYear });
      })
      .then(renderReading)
      .catch(function (err) {
        fail(err && err.message);
      });
  }

  function readForm() {
    return {
      day: Number($("fru-day").value),
      month: Number($("fru-month").value),
      year: Number($("fru-year").value),
      hour: Number($("fru-hour").value),
      gender: $("fru-gender").value,
      viewYear: Number($("fru-view-year").value) || new Date().getFullYear(),
    };
  }

  function init() {
    el = {
      gate: $("fru-gate"),
      loading: $("fru-loading"),
      error: $("fru-error"),
      errorText: $("fru-error-text"),
      reading: $("fru-reading"),
      back: $("fru-back"),
      nav: $("fru-nav"),
      navList: $("fru-nav-list"),
      navToggle: $("fru-nav-toggle"),
      main: $("fru-main"),
      context: $("fru-context"),
      contextList: $("fru-context-list"),
      identityTitle: $("fru-identity-title"),
      identitySub: $("fru-identity-sub"),
      identityFacts: $("fru-identity-facts"),
      identityNow: $("fru-identity-now"),
      ovTakeaway: $("fru-ov-takeaway"),
      ovProse: $("fru-ov-prose"),
      ovStatus: $("fru-ov-status"),
      cardGrid: $("fru-card-grid"),
      secondaryGrid: $("fru-secondary-grid"),
      paneOverview: $("fru-pane-overview"),
      paneTopic: $("fru-pane-topic"),
      paneDecades: $("fru-pane-decades"),
      paneMethod: $("fru-pane-method"),
      paneChart: $("fru-pane-chart"),
    };

    $("fru-form").addEventListener("submit", function (event) {
      event.preventDefault();
      loadReading(readForm());
    });

    el.back.addEventListener("click", function () { open("overview"); });
    $("fru-error-back").addEventListener("click", function () { screen("form"); });

    el.navToggle.addEventListener("click", function () {
      var open = el.nav.getAttribute("data-open") === "true";
      el.nav.setAttribute("data-open", open ? "false" : "true");
      el.navToggle.setAttribute("aria-expanded", open ? "false" : "true");
    });

    // A refresh rebuilds from the server; only where the reader *was* is remembered (§55).
    var saved = loadState();
    if (saved && saved.birth) {
      state.pane = saved.pane || "overview";
      state.topicId = saved.topicId || "";
      state.decadeIndex = saved.decadeIndex || 0;
      state.openEvidence = saved.openEvidence || {};
      ["day", "month", "year", "hour", "view-year"].forEach(function (key) {
        var field = $("fru-" + key);
        var value = key === "view-year" ? saved.birth.viewYear : saved.birth[key];
        if (field && value) field.value = value;
      });
      if ($("fru-gender") && saved.birth.gender) $("fru-gender").value = saved.birth.gender;
      loadReading(saved.birth);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
