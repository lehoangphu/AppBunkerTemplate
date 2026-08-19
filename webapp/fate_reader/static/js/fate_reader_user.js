/* USER_READING_MODE — the client.
 *
 * Its entire job is to render a server-owned UserReadingViewModel. It does not know what a claim,
 * a palace, a relevance set or a semantic snapshot is, and it must never learn: §27 puts the
 * hierarchy, the summaries, the grouping, the status wording and the timeline on the server so that
 * "what does a normal user see?" has an answer a test can read without a browser.
 *
 * The card rebuild
 * ================
 *
 * This file used to render a chooser of tiles that navigated to a full-page topic view, and that
 * page showed every level-2 block the card had at once. Two consequences, both visible in the
 * screenshot that prompted the rebuild: the reading arrived as one continuous report, and the
 * technical material carried the same visual weight as the interpretation.
 *
 * It now renders **one scrolling feed of collapsed cards**, grouped into the sections the server
 * names, where every card carries three levels in place:
 *
 *   level 1  headline, 2–3 sentences, one strength, one watch-out, one CTA
 *   level 2  the deep reading — replaces the short reading rather than stacking under it
 *   level 3  the technical basis — fetched on demand, never on load
 *
 * Two rules survive from the previous version unchanged, and they are the important ones:
 *
 *   - Nothing here composes prose. Every string rendered comes out of the payload. Where you would
 *     expect a template literal building a sentence, there is a property read instead.
 *   - Level 3 is fetched, not hidden. The request carries `readingId` so a fragment can never be
 *     shown under an overview it does not belong to (§60).
 *
 * Interaction state (which cards are open, at which level) lives in sessionStorage. Astrology never
 * does: a refresh always rebuilds from the server (§55).
 */
(function () {
  "use strict";

  var BASE = "/fate_reader";
  var STATE_KEY = "fate-reader-user-reading";

  var LEVEL_COLLAPSED = 1;
  var LEVEL_DEEP = 2;

  var state = {
    chart: null,
    birth: null,
    reading: null,
    cardsById: {},
    open: {},          // cardId -> 2 when the deep reading is showing
    openTech: {},      // cardId -> true when the technical basis is showing
    evidenceCache: {},
    sheet: "",
  };

  var el = {};

  function $(id) {
    return document.getElementById(id);
  }

  function text(node, value) {
    if (node) node.textContent = value == null ? "" : String(value);
  }

  function clear(node) {
    while (node && node.firstChild) node.removeChild(node.firstChild);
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
          open: state.open,
          openTech: state.openTech,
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

  // --- small render helpers ---------------------------------------------------------------------

  /**
   * One titled block of lines, or nothing at all.
   *
   * Returns a document fragment rather than null for an empty list so every call site can append
   * unconditionally: a renderer that has to remember to null-check each optional block is a renderer
   * where one forgotten check silently drops a section of the reading.
   */
  function renderList(cls, title, lines, as) {
    if (!lines || !lines.length) return document.createDocumentFragment();
    var box = make("div", cls + " fru-block");
    if (title) box.appendChild(make("h4", "fru-block-title", title));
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
  }

  // --- the card ---------------------------------------------------------------------------------
  //
  // One component for every card in the feed. A second card shape would have been a second set of
  // rules about what may appear at level 1, and the one thing this rebuild cannot afford is two
  // answers to that.

  function renderCard(card) {
    var article = make("article", "fru-rc");
    article.id = "rc-" + card.id;
    article.setAttribute("data-card", card.id);
    article.setAttribute("data-level", String(LEVEL_COLLAPSED));

    if (card.eyebrow) article.appendChild(make("p", "fru-rc-eyebrow", card.eyebrow));

    var title = make("h3", "fru-rc-title");
    title.appendChild(document.createTextNode(card.title));
    if (card.badge) title.appendChild(make("span", "fru-badge", card.badge));
    article.appendChild(title);

    // A chart-information card is a short table of facts, not a reading, so it has no levels. §14
    // puts it here rather than in the reading feed precisely because it has nothing to interpret.
    if (card.rows && card.rows.length) {
      var rows = make("dl", "fru-rc-rows");
      card.rows.forEach(function (row) {
        var wrap = make("div");
        wrap.appendChild(make("dt", null, row.label));
        wrap.appendChild(make("dd", null, row.value));
        rows.appendChild(wrap);
      });
      article.appendChild(rows);
      return article;
    }

    var collapsed = card.collapsed || {};
    if (collapsed.headline) {
      article.appendChild(make("p", "fru-rc-headline", collapsed.headline));
    }

    var short = make("div", "fru-rc-short");
    (collapsed.shortReading || []).forEach(function (line) {
      short.appendChild(make("p", null, line));
    });
    article.appendChild(short);

    var signals = make("div", "fru-rc-signals");
    if (collapsed.strength) {
      signals.appendChild(renderSignal("fru-rc-strength", collapsed.strengthLabel,
                                       collapsed.strength));
    }
    if (collapsed.watchout) {
      signals.appendChild(renderSignal("fru-rc-watch", collapsed.watchoutLabel,
                                       collapsed.watchout));
    }
    if (signals.childNodes.length) article.appendChild(signals);

    var deep = card.deep || {};
    var hasDeep = (deep.luanGiai || []).length || (deep.matThuan || []).length
      || (deep.diemCanLuuY || []).length || (deep.thucHanh || []).length
      || (deep.noiGon || []).length || ((deep.bazi || {}).note)
      || (card.evidence && card.evidence.available);
    if (!hasDeep) return article;

    var body = make("div", "fru-rc-deep");
    body.id = "rc-deep-" + card.id;
    body.hidden = true;

    var cta = make("button", "fru-rc-cta");
    cta.type = "button";
    cta.setAttribute("aria-expanded", "false");
    cta.setAttribute("aria-controls", body.id);
    cta.appendChild(make("span", "fru-rc-cta-label", collapsed.cta || "Xem luận giải chi tiết"));
    cta.appendChild(make("span", "fru-rc-cta-caret", "↓"));
    article.appendChild(cta);

    body.appendChild(renderList("fru-luangiai", deep.luanGiaiTitle, deep.luanGiai, "p"));
    body.appendChild(renderList("fru-matthuan", deep.matThuanTitle, deep.matThuan));
    body.appendChild(renderList("fru-luuy", deep.diemCanLuuYTitle, deep.diemCanLuuY));
    body.appendChild(renderList("fru-thuchanh", deep.thucHanhTitle, deep.thucHanh));
    body.appendChild(renderList("fru-noigon", deep.noiGonTitle, deep.noiGon));

    // §13 — the Bát Tự cross-check is one compact reader sentence here. The strength mechanics
    // (đắc lệnh, thấu can, thông căn and the rest) are level 3 and are reached from there.
    var bazi = deep.bazi || {};
    if (bazi.note || (bazi.lines || []).length) {
      var baziBox = make("div", "fru-bazi fru-block");
      baziBox.appendChild(make("h4", "fru-block-title", bazi.title));
      if (bazi.note) baziBox.appendChild(make("p", "fru-bazi-note", bazi.note));
      if ((bazi.lines || []).length) {
        var ul = make("ul");
        bazi.lines.forEach(function (line) { ul.appendChild(make("li", null, line)); });
        baziBox.appendChild(ul);
      }
      body.appendChild(baziBox);
    }

    if (deep.statusNote) body.appendChild(make("p", "fru-status", deep.statusNote));

    if (card.evidence && card.evidence.available) {
      body.appendChild(renderTechnical(card));
    }

    if (card.related && card.related.length) {
      var rel = make("ul", "fru-related");
      card.related.forEach(function (link) {
        var li = make("li");
        var button = make("button", null, link.label);
        button.type = "button";
        button.addEventListener("click", function () { goToCard(link.id); });
        li.appendChild(button);
        rel.appendChild(li);
      });
      body.appendChild(rel);
    }

    article.appendChild(body);

    cta.addEventListener("click", function () {
      setLevel(card.id, state.open[card.id] === LEVEL_DEEP ? LEVEL_COLLAPSED : LEVEL_DEEP);
    });

    return article;
  }

  function renderSignal(cls, label, value) {
    var box = make("div", "fru-rc-signal " + cls);
    if (label) box.appendChild(make("p", "fru-rc-signal-label", label));
    box.appendChild(make("p", "fru-rc-signal-text", value));
    return box;
  }

  /**
   * Level 3 — the technical basis. Collapsed, and its content is not even fetched until asked.
   */
  function renderTechnical(card) {
    var topicId = (card.evidence && card.evidence.id) || card.id;
    var wrap = make("div", "fru-evidence");
    var bodyId = "fru-ev-" + card.id;

    var toggle = make("button", "fru-rc-cta fru-rc-cta-tech");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", bodyId);
    toggle.appendChild(make("span", "fru-rc-cta-label",
                            (card.evidence && card.evidence.label) || "Xem cơ sở Tử Vi"));
    toggle.appendChild(make("span", "fru-rc-cta-caret", "↓"));

    var body = make("div", "fru-evidence-body");
    body.id = bodyId;
    body.hidden = true;

    toggle.addEventListener("click", function () {
      var isOpen = toggle.getAttribute("aria-expanded") === "true";
      toggle.setAttribute("aria-expanded", isOpen ? "false" : "true");
      body.hidden = isOpen;
      state.openTech[card.id] = !isOpen;
      saveState();
      if (!isOpen) loadEvidence(topicId, body);
    });

    wrap.appendChild(toggle);
    wrap.appendChild(body);

    // Restore a reader's own expansion from earlier in the session (§55) — never a default.
    if (state.openTech[card.id]) {
      toggle.setAttribute("aria-expanded", "true");
      body.hidden = false;
      loadEvidence(topicId, body);
    }
    return wrap;
  }

  /**
   * Move one card between levels. Expanding *replaces* the short reading rather than stacking the
   * deep one under it, so the same sentences are never on screen twice and a reader who taps for
   * more always gets more.
   */
  function setLevel(cardId, level) {
    var article = document.getElementById("rc-" + cardId);
    if (!article) return;
    var deep = article.querySelector(".fru-rc-deep");
    var cta = article.querySelector(".fru-rc-cta");
    var label = cta ? cta.querySelector(".fru-rc-cta-label") : null;
    var card = state.cardsById[cardId] || {};
    var open = level === LEVEL_DEEP;

    article.setAttribute("data-level", String(open ? LEVEL_DEEP : LEVEL_COLLAPSED));
    show(deep, open);
    if (cta) cta.setAttribute("aria-expanded", open ? "true" : "false");
    if (label) {
      text(label, open ? "Thu gọn" : ((card.collapsed || {}).cta || "Xem luận giải chi tiết"));
    }

    if (open) state.open[cardId] = LEVEL_DEEP;
    else delete state.open[cardId];
    saveState();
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
        body.appendChild(make("h5", "fru-facets-title", data.facetsTitle));
      }
      var facets = make("div", "fru-facets");
      data.facets.forEach(function (group) {
        var block = make("div", "fru-facet-group");
        block.appendChild(make("h6", "fru-facet-scope", group.scope));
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
    // indirectly.
    if (data.deferred && data.deferred.length) {
      var extra = make("div", "fru-evidence-deferred");
      extra.appendChild(make("h5", null, data.deferredTitle || "Các yếu tố bổ sung"));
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
      block.appendChild(make("h5", null, group.title));
      var ul = make("ul");
      group.lines.forEach(function (line) { ul.appendChild(make("li", null, line)); });
      block.appendChild(ul);
      body.appendChild(block);
    });

    // §4/§16 — where the methodology went. Last, because it answers "why does it say so little?",
    // which is a question a reader only has after they have read the evidence above it.
    if (data.method && data.method.length) {
      var method = make("div", "fru-evidence-method");
      method.appendChild(make("h5", null, data.methodTitle || "Phương pháp & giới hạn"));
      var notes = make("ul");
      data.method.forEach(function (line) { notes.appendChild(make("li", null, line)); });
      method.appendChild(notes);
      body.appendChild(method);
    }
  }

  // --- the feed ---------------------------------------------------------------------------------

  function renderFeed(reading) {
    var feed = reading.feed || { sections: [], cards: [] };
    // The topic cards travel in their own payload keys and the feed ships only the cards that exist
    // nowhere else, so the by-id map is built from both. Shipping them twice would put the whole
    // reading in the payload a second time.
    state.cardsById = {};
    (reading.primaryTopicCards || []).forEach(function (card) { state.cardsById[card.id] = card; });
    (reading.secondaryTopics || []).forEach(function (card) { state.cardsById[card.id] = card; });
    (feed.cards || []).forEach(function (card) { state.cardsById[card.id] = card; });

    clear(el.feed);
    (feed.sections || []).forEach(function (section) {
      var block = make("section", "fru-sec");
      block.id = "sec-" + section.id;
      block.appendChild(make("h2", "fru-sec-title", section.title));

      // §23 — the timeline stays. It is how a reader finds a decade; the decade itself is a card.
      if (section.id === "periods" && reading.decadeTimeline) {
        block.appendChild(renderTimeline(reading.decadeTimeline));
      }

      var list = make("div", "fru-cardlist");
      (section.cardIds || []).forEach(function (cardId) {
        var card = state.cardsById[cardId];
        if (card) list.appendChild(renderCard(card));
      });
      block.appendChild(list);
      el.feed.appendChild(block);
    });

    // A reader's own expansions from earlier in this session, restored. Never a default: §21 says
    // every card arrives collapsed.
    Object.keys(state.open).forEach(function (cardId) {
      if (state.open[cardId] === LEVEL_DEEP) setLevel(cardId, LEVEL_DEEP);
    });
  }

  function renderTimeline(tl) {
    var strip = make("div", "fru-timeline");
    strip.setAttribute("role", "list");
    strip.setAttribute("aria-label", tl.title);
    (tl.entries || []).forEach(function (entry) {
      var button = make("button", "fru-tl-item");
      button.type = "button";
      button.setAttribute("role", "listitem");
      if (entry.isCurrent) button.setAttribute("data-now", "true");
      button.appendChild(make("span", "fru-tl-age", entry.ageLabel));
      button.appendChild(make("span", "fru-tl-years", entry.yearLabel));
      if (entry.currentMark) button.appendChild(make("span", "fru-tl-now", entry.currentMark));
      button.addEventListener("click", function () { goToCard("decade-" + entry.index); });
      strip.appendChild(button);
    });
    return strip;
  }

  function goToCard(cardId) {
    var article = document.getElementById("rc-" + cardId);
    if (!article) return;
    if (article.scrollIntoView) article.scrollIntoView({ block: "start", behavior: "smooth" });
    article.setAttribute("data-flash", "true");
    window.setTimeout(function () { article.removeAttribute("data-flash"); }, 1200);
  }

  // --- navigation and the method sheet -----------------------------------------------------------

  function renderNav(reading) {
    clear(el.navList);
    ((reading.feed || {}).sections || []).forEach(function (section) {
      var li = make("li");
      var button = make("button", "fru-nav-link", section.title);
      button.type = "button";
      button.setAttribute("data-target", section.id);
      button.addEventListener("click", function () {
        var target = document.getElementById("sec-" + section.id);
        if (target && target.scrollIntoView) {
          target.scrollIntoView({ block: "start", behavior: "smooth" });
        }
        el.nav.setAttribute("data-open", "false");
        el.navToggle.setAttribute("aria-expanded", "false");
      });
      li.appendChild(button);
      el.navList.appendChild(li);
    });
  }

  /**
   * §15 — method, ruleset and presentation version live here and nowhere else. A reader who never
   * opens this button never meets a version string while reading their own chart.
   */
  function renderMethodSheet(reading) {
    var pane = el.sheetBody;
    clear(pane);
    var m = reading.methodologyAccess;
    pane.appendChild(make("h2", "fru-sheet-title", m.title));
    pane.appendChild(make("p", "fru-sheet-lede", m.lede));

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

    var bazi = reading.baziAccess || {};
    if (bazi.note) {
      pane.appendChild(make("h3", "fru-sheet-h3", bazi.title));
      pane.appendChild(make("p", null, bazi.lede));
      pane.appendChild(make("p", "fru-status", bazi.note));
    }
  }

  function openSheet(on) {
    state.sheet = on ? "method" : "";
    show(el.sheet, on);
    el.infoButton.setAttribute("aria-expanded", on ? "true" : "false");
    if (on && el.sheetClose && el.sheetClose.focus) el.sheetClose.focus();
  }

  // --- boot ---------------------------------------------------------------------------------------

  function renderReading(reading) {
    state.reading = reading;
    renderIdentity(reading);
    text(el.ovTakeaway, (reading.overview || {}).takeaway);
    text(el.ovStatus, (reading.overview || {}).statusNote);
    renderFeed(reading);
    renderNav(reading);
    renderMethodSheet(reading);
    screen("reading");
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
      nav: $("fru-nav"),
      navList: $("fru-nav-list"),
      navToggle: $("fru-nav-toggle"),
      infoButton: $("fru-info"),
      infoFoot: $("fru-info-foot"),
      sheet: $("fru-sheet"),
      sheetBody: $("fru-sheet-body"),
      sheetClose: $("fru-sheet-close"),
      identityTitle: $("fru-identity-title"),
      identitySub: $("fru-identity-sub"),
      identityFacts: $("fru-identity-facts"),
      identityNow: $("fru-identity-now"),
      ovTakeaway: $("fru-ov-takeaway"),
      ovStatus: $("fru-ov-status"),
      feed: $("fru-feed"),
    };

    $("fru-form").addEventListener("submit", function (event) {
      event.preventDefault();
      loadReading(readForm());
    });

    $("fru-error-back").addEventListener("click", function () { screen("form"); });

    el.navToggle.addEventListener("click", function () {
      var open = el.nav.getAttribute("data-open") === "true";
      el.nav.setAttribute("data-open", open ? "false" : "true");
      el.navToggle.setAttribute("aria-expanded", open ? "false" : "true");
    });

    el.infoButton.addEventListener("click", function () { openSheet(state.sheet !== "method"); });
    if (el.infoFoot) {
      el.infoFoot.addEventListener("click", function () { openSheet(true); });
    }
    el.sheetClose.addEventListener("click", function () { openSheet(false); });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && state.sheet) openSheet(false);
    });

    // A refresh rebuilds from the server; only where the reader *was* is remembered (§55).
    var saved = loadState();
    if (saved && saved.birth) {
      state.open = saved.open || {};
      state.openTech = saved.openTech || {};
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
