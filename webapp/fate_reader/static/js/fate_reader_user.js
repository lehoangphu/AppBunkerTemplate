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
  // The chart a reader was about to save when they were sent to Google. Sign-in is a top-level
  // navigation that reloads this page and drops every in-memory state, so without this the reader
  // comes back to an empty form and has to cast the same chart again before they can save it.
  var PENDING_KEY = "fate-reader-user-pending-save";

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
    // --- saved profiles ---
    saveEnabled: false, // /fate_reader/config `save`: sign-in AND a database are both configured
    authed: false,
    savedCharts: [],
    savedFilter: "",
    savedId: null,      // the saved profile the reading on screen came from, if any
    savedName: "",
    // §57 — one entry per section of the reading, so the checklist names the parts a reader is
    // getting and not only the two calls that fetch them. Server-owned; null until /config answers.
    sectionPlan: null,
    // --- take the reading away ---
    pdfEnabled: false,   // /fate_reader/config `pdf`: the server-side renderer is available
    emailEnabled: false, // /fate_reader/config `email`: an ACS email resource is configured
    pdfFile: null,       // {file, key} — a generated PDF, and the chart it belongs to
    exportKeyShown: null, // the chart the export status messages on screen belong to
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
          savedId: state.savedId,
          savedName: state.savedName,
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

  // A status-preserving request for the saved-profile calls. `post` above throws on a non-2xx,
  // which is right for the reading (there is nothing to show without it) and wrong here: a 401 and
  // a 503 are two different, legitimate answers the panel has to distinguish and explain.
  function req(method, path, body) {
    var opts = { method: method, credentials: "same-origin", headers: {} };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(BASE + path, opts).then(function (res) {
      return res.json().then(
        function (data) { return { ok: res.ok, status: res.status, data: data || {} }; },
        function () { return { ok: res.ok, status: res.status, data: {} }; }
      );
    });
  }

  // --- named loading steps ------------------------------------------------------------------------
  //
  // Restored from the technical presentation, where it replaced exactly the spinner this page went
  // back to. The reasoning there still holds and is the whole point of the component:
  //
  //   A single spinner collapses everything into "something is happening". You cannot tell a part
  //   that is nearly done from one that has not started, and a wait with no visible movement reads
  //   as a hang. Measured against production, casting and building a reading is ~12s and one
  //   level-3 basis is ~9.5s — both far past the point where silence stops being acceptable.
  //
  // So every load declares its parts up front, by the name of what each produces, and each part
  // shows which of four states it is in: waiting its turn, being built, done, or failed.
  //
  // **Nothing here invents progress.** A step moves only because the request it stands for moved.
  // There is no timer advancing a bar, and no step for work the client does not actually do — a
  // fake step is worse than a spinner, because it is a spinner the reader cannot tell is lying.

  function makeSteps(target) {
    clear(target);
    var box = make("div", "fru-steps");
    box.setAttribute("role", "status");
    box.setAttribute("aria-live", "polite");
    var list = make("ol", "fru-steps-list");
    box.appendChild(list);
    var note = make("p", "fru-steps-note");
    note.hidden = true;
    box.appendChild(note);
    target.appendChild(box);

    var api = {
      el: box,
      // Declared up front, so the list doubles as a table of contents for what is about to appear.
      add: function (id, label) {
        var li = make("li", "fru-steps-item is-waiting");
        li.setAttribute("data-step", id);
        var icon = make("span", "fru-steps-icon");
        icon.setAttribute("aria-hidden", "true");
        li.appendChild(icon);
        li.appendChild(make("span", "fru-steps-label", label));
        list.appendChild(li);
        return li;
      },
      find: function (id) {
        return list.querySelector('.fru-steps-item[data-step="' + cssEscape(id) + '"]');
      },
      set: function (id, statename, label) {
        var li = api.find(id);
        if (!li) return null;
        li.className = "fru-steps-item is-" + statename;
        if (label) text(li.querySelector(".fru-steps-label"), label);
        return li;
      },
      // One line under the steps: how much of this load is already done.
      note: function (message) {
        text(note, message || "");
        note.hidden = !message;
      },
      count: function (done, total) {
        api.note("Đã xong " + done + "/" + total + " mục…");
      },
      remove: function () {
        if (box.parentNode) box.parentNode.removeChild(box);
      },
    };
    return api;
  }

  // Attribute-selector-safe ids. Ours are ASCII, but doing it properly costs one line and cannot be
  // got wrong later by an id that carries a colon or a dot.
  function cssEscape(value) {
    var s = String(value);
    if (window.CSS && CSS.escape) return CSS.escape(s);
    return s.replace(/[^a-zA-Z0-9_-]/g, function (c) { return "\\" + c; });
  }

  function stepRunning(steps, id) { if (steps) steps.set(id, "running"); }
  function stepDone(steps, id) { if (steps) steps.set(id, "done"); }
  function stepFailed(steps, id) { if (steps) steps.set(id, "failed"); }

  // --- screens ----------------------------------------------------------------------------------

  function screen(name) {
    document.querySelector(".fru").setAttribute("data-screen", name);
    show(el.gate, name === "form");
    show(el.loading, name === "loading");
    show(el.error, name === "error");
    show(el.reading, name === "reading");
    // The saved-profile panel belongs to the doorway, so it goes with the form. It was left visible
    // on every screen when it was restored, which put a "Hồ sơ đã lưu" card — and, signed out, a
    // sign-in prompt — directly above the loading checklist and the error message. `renderSaved`
    // still owns *whether* there is a panel at all; this only owns *where* it is shown.
    if (el.saved) show(el.saved, name === "form" && state.saveEnabled);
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
    var sub = [id.genderLabel, id.birthLine, hourText(id.hourLine)].filter(Boolean).join(" · ");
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
    // Limitations, where the reader meets them. A required part of a product interpretation that
    // renders nowhere is a field, not a limitation — so the Bát Tự cards carry theirs on the card.
    body.appendChild(renderList("fru-gioihan", deep.gioiHanTitle, deep.gioiHan));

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

    var cached = state.evidenceCache[topicId];
    if (cached) {
      paintEvidence(body, cached);
      return;
    }

    // Named after the card it belongs to, because "Đang tải cơ sở…" on a ~9.5s request is the same
    // uninformative spinner one level down: several cards can be open at once, and without the name
    // the reader cannot tell which of them is still working.
    var card = state.cardsById[topicId] || {};
    var label = (card.title || (card.collapsed || {}).headline || "mục này");
    var steps = makeSteps(body);
    steps.add("evidence", "Tìm cơ sở kỹ thuật cho " + label);
    stepRunning(steps, "evidence");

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
        // Marked ready before the panel is repainted over it. The tick is on screen for only an
        // instant, but a step that goes from "being fetched" straight to gone leaves the one state
        // a reader might catch mid-blink saying the wrong thing — and it is the only entry in the
        // whole checklist that never records having finished.
        stepDone(steps, "evidence");
        paintEvidence(body, data);
      })
      .catch(function () {
        // This part failed, and only this part. Mark it and offer its own retry rather than
        // replacing the step with a dead sentence — one card's basis failing must not read like
        // the reading failing, and must not need the whole card closing and reopening to fix.
        stepFailed(steps, "evidence");
        steps.note("Chưa tải được phần cơ sở.");
        var retry = make("button", "fru-btn fru-btn-sm fru-steps-retry", "Thử lại phần này");
        retry.type = "button";
        retry.addEventListener("click", function () { loadEvidence(topicId, body); });
        steps.el.appendChild(retry);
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

  /**
   * Build the by-id card map.
   *
   * The topic cards travel in their own payload keys and the feed ships only the cards that exist
   * nowhere else, so the map is built from both. Shipping them twice would put the whole reading in
   * the payload a second time.
   */
  function indexCards(reading) {
    var feed = reading.feed || { sections: [], cards: [] };
    state.cardsById = {};
    (reading.primaryTopicCards || []).forEach(function (card) { state.cardsById[card.id] = card; });
    (reading.secondaryTopics || []).forEach(function (card) { state.cardsById[card.id] = card; });
    (feed.cards || []).forEach(function (card) { state.cardsById[card.id] = card; });
  }

  /**
   * Render one section of the feed and append it.
   *
   * One section at a time, rather than one `renderFeed` that builds all seven, is what lets the
   * checklist tick a section off *because that section is now on the page* — the state it reports is
   * the DOM, not a guess. Returns the number of cards it placed, so a section the reading had
   * nothing for can be marked skipped instead of silently ticked as ready.
   */
  function renderFeedSection(reading, section) {
    var block = make("section", "fru-sec");
    block.id = "sec-" + section.id;
    block.appendChild(make("h2", "fru-sec-title", section.title));

    // §23 — the timeline stays. It is how a reader finds a decade; the decade itself is a card.
    if (section.id === "periods" && reading.decadeTimeline) {
      block.appendChild(renderTimeline(reading.decadeTimeline));
    }

    var list = make("div", "fru-cardlist");
    var placed = 0;
    (section.cardIds || []).forEach(function (cardId) {
      var card = state.cardsById[cardId];
      if (card) {
        list.appendChild(renderCard(card));
        placed += 1;
      }
    });
    block.appendChild(list);
    el.feed.appendChild(block);
    return placed;
  }

  /**
   * A reader's own expansions from earlier in this session, restored. Never a default: §21 says
   * every card arrives collapsed.
   *
   * Run once the whole feed is on the page rather than per section, because a card the reader had
   * open may sit in a section that has not been rendered yet.
   */
  function restoreOpenCards() {
    Object.keys(state.open).forEach(function (cardId) {
      if (state.open[cardId] === LEVEL_DEEP) setLevel(cardId, LEVEL_DEEP);
    });
  }

  function renderFeed(reading) {
    indexCards(reading);
    clear(el.feed);
    ((reading.feed || {}).sections || []).forEach(function (section) {
      renderFeedSection(reading, section);
    });
    restoreOpenCards();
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

  // --- saved profiles -----------------------------------------------------------------------------
  //
  // The reader's own charts, kept on their account and queried back by it. Every call here is one of
  // the owner-scoped /api/saved endpoints, so a profile is only ever listed, opened, renamed or
  // deleted for the account that saved it — this file never sees another user's data and never asks
  // for it. Nothing in this block computes or interprets anything: opening a profile re-casts from
  // its stored birth data and then requests the same reading the form would have produced.

  function savedStatus(node, message, isError) {
    if (!node) return;
    if (!message) { node.hidden = true; text(node, ""); return; }
    text(node, message);
    node.hidden = false;
    node.classList.toggle("fru-status-err", !!isError);
  }

  // Which status line the reader can actually see right now. Rename and delete are offered from
  // both screens, and writing an error to the hidden one is the same as not reporting it at all.
  function activeStatus() {
    var root = document.querySelector(".fru");
    var onReading = root && root.getAttribute("data-screen") === "reading";
    return onReading ? el.saveStatus : el.savedStatus;
  }

  // Diacritic- and case-insensitive, because Vietnamese names are routinely searched without their
  // tone marks — a filter that only matches "Hằng" for a typed "Hằng" is a filter nobody uses.
  function fold(value) {
    var s = String(value == null ? "" : value).toLowerCase();
    try { s = s.normalize("NFD").replace(/[\u0300-\u036f]/g, ""); } catch (err) { /* older engine */ }
    return s.replace(/đ/g, "d");
  }

  function savedDate(iso) {
    try {
      var d = new Date(iso);
      return isNaN(d.getTime()) ? "" : d.toLocaleDateString("vi-VN");
    } catch (err) {
      return "";
    }
  }

  /** Show the right half of the gate's saved section: nothing, a sign-in prompt, or the list. */
  function renderSaved() {
    if (!el.saved) return;
    // Only ever shown on the doorway — `screen()` owns that — so this must not reveal it from
    // under a reading or a loading checklist just because the profile list refreshed.
    var onForm = (document.querySelector(".fru") || {}).getAttribute
      ? document.querySelector(".fru").getAttribute("data-screen") === "form" : true;
    show(el.saved, state.saveEnabled && onForm);
    if (!state.saveEnabled) return;
    show(el.savedSignin, !state.authed);
    show(el.savedPanel, state.authed);
    if (!state.authed) return;

    var total = state.savedCharts.length;
    show(el.savedEmpty, total === 0);
    show(el.savedFilter, total > 1);
    if (total === 0) {
      clear(el.savedList);
      show(el.savedNomatch, false);
      return;
    }

    var query = fold(state.savedFilter).trim();
    var items = query
      ? state.savedCharts.filter(function (item) { return fold(item.name).indexOf(query) !== -1; })
      : state.savedCharts;
    renderSavedList(items);
    // "Nothing matches your search" and "you have saved nothing" are different facts, so they get
    // different lines rather than one ambiguous empty list.
    show(el.savedNomatch, items.length === 0);
  }

  function renderSavedList(items) {
    clear(el.savedList);
    items.forEach(function (item) {
      var li = make("li", "fru-saved-item");

      var meta = make("div", "fru-saved-meta");
      meta.appendChild(make("span", "fru-saved-name", item.name || "—"));
      var when = savedDate(item.createdAt);
      if (when) meta.appendChild(make("span", "fru-saved-date", when));
      li.appendChild(meta);

      var actions = make("div", "fru-saved-actions");

      var openBtn = make("button", "fru-btn fru-btn-primary fru-btn-sm", "Mở");
      openBtn.type = "button";
      openBtn.addEventListener("click", function () { openSavedProfile(item.id); });
      actions.appendChild(openBtn);

      var renameBtn = make("button", "fru-btn fru-btn-sm", "Đổi tên");
      renameBtn.type = "button";
      renameBtn.addEventListener("click", function () { renameSavedProfile(item.id, item.name); });
      actions.appendChild(renameBtn);

      var deleteBtn = make("button", "fru-btn fru-btn-sm", "Xoá");
      deleteBtn.type = "button";
      deleteBtn.addEventListener("click", function () { deleteSavedProfile(item.id); });
      actions.appendChild(deleteBtn);

      li.appendChild(actions);
      el.savedList.appendChild(li);
    });
  }

  function loadSavedList() {
    if (!state.saveEnabled || !state.authed) {
      state.savedCharts = [];
      renderSaved();
      return Promise.resolve();
    }
    return req("GET", "/api/saved?lang=vi").then(function (res) {
      state.savedCharts = (res.ok && res.data && res.data.charts) ? res.data.charts : [];
      if (!res.ok) {
        savedStatus(el.savedStatus, res.data.message || "Chưa tải được danh sách hồ sơ.", true);
      } else {
        savedStatus(el.savedStatus, "");
      }
      renderSaved();
    }).catch(function () {
      state.savedCharts = [];
      savedStatus(el.savedStatus, "Chưa tải được danh sách hồ sơ.", true);
      renderSaved();
    });
  }

  /**
   * Open a saved profile.
   *
   * The stored chart is re-cast from its birth data rather than replayed, so a profile saved months
   * ago is read under the *current* engine instead of the snapshot taken when it was saved. Casting
   * is pure, server-side and normally sub-second; if it fails for any reason the stored snapshot is
   * used, so a saved profile still opens when the cast call does not answer.
   */
  function openSavedProfile(id) {
    screen("loading");
    // Opening a profile has three parts, and they are worth naming separately: the reader is told
    // the chart is being cast *again* rather than replayed, which is what actually happens.
    var steps = makeSteps(el.loadingSteps);
    steps.add("profile", "Mở hồ sơ đã lưu");
    steps.add("chart", "Lập lại lá số từ ngày sinh đã lưu");
    steps.add("reading", "Dựng bản đọc");
    var total = 3 + addSectionSteps(steps);
    steps.count(0, total);
    stepRunning(steps, "profile");

    req("GET", "/api/saved/" + encodeURIComponent(id) + "?lang=vi").then(function (res) {
      if (!res.ok || !res.data || !res.data.birth || !res.data.chart) {
        stepFailed(steps, "profile");
        fail((res.data && res.data.message) || "Chưa mở được hồ sơ này.");
        return;
      }
      stepDone(steps, "profile");
      steps.count(1, total);
      var birth = res.data.birth;
      var stored = res.data.chart;
      var name = res.data.name || "";
      // A profile saved before the reading page existed may carry no viewing year; the form's own
      // default (this year) is the right answer then, and never overrides a stored one.
      if (!birth.viewYear) birth.viewYear = new Date().getFullYear();

      function render(chart) {
        state.birth = birth;
        state.chart = chart;
        state.savedId = id;
        state.savedName = name;
        // A different profile is a different reading: nothing about which cards were open carries
        // across, or the reader resumes someone else's place in their own chart.
        state.open = {};
        state.openTech = {};
        state.evidenceCache = {};
        saveState();
        fillForm(birth);
        steps.count(2, total);
        stepRunning(steps, "reading");
        post("/api/user-reading", { chart: chart, year: birth.viewYear })
          .then(function (reading) {
            stepDone(steps, "reading");
            steps.count(3, total);
            renderReading(reading, steps, 3, total);
            updateSaveUI();
          })
          .catch(function (err) { stepFailed(steps, "reading"); fail(err && err.message); });
      }

      stepRunning(steps, "chart");
      post("/api/chart", birth)
        .then(function (cast) { stepDone(steps, "chart"); render((cast && cast.chart) || stored); })
        .catch(function () {
          // The saved snapshot is a real answer, not a failure — say so rather than showing a
          // cross against a step the reader still got the result of.
          steps.set("chart", "done", "Dùng lá số đã lưu (không lập lại được)");
          render(stored);
        });
    }).catch(function () {
      stepFailed(steps, "profile");
      fail("Chưa mở được hồ sơ này.");
    });
  }

  function deleteSavedProfile(id) {
    var ok = true;
    try { ok = window.confirm("Xoá hồ sơ này?"); } catch (err) { ok = true; }
    if (!ok) return;
    req("DELETE", "/api/saved/" + encodeURIComponent(id) + "?lang=vi").then(function (res) {
      if (!res.ok) {
        savedStatus(activeStatus(), res.data.message || "Chưa xoá được hồ sơ.", true);
        return;
      }
      if (id === state.savedId) {
        // The reading on screen is no longer a saved profile — it is an unsaved chart again.
        state.savedId = null;
        state.savedName = "";
        updateSaveUI();
      }
      loadSavedList().then(function () {
        savedStatus(activeStatus(), "Đã xoá hồ sơ.", false);
      });
    }).catch(function () {
      savedStatus(activeStatus(), "Chưa xoá được hồ sơ.", true);
    });
  }

  function renameSavedProfile(id, current) {
    var next = null;
    try { next = window.prompt("Tên mới cho hồ sơ này:", current || ""); } catch (err) { next = null; }
    if (next === null) return;                      // cancelled
    next = String(next).trim();
    if (!next || next === (current || "")) return;  // empty or unchanged: nothing to do
    req("PATCH", "/api/saved/" + encodeURIComponent(id), { name: next, lang: "vi" })
      .then(function (res) {
        if (!res.ok) {
          savedStatus(activeStatus(), res.data.message || "Chưa đổi được tên hồ sơ.", true);
          return;
        }
        if (id === state.savedId) {
          state.savedName = next;
          saveState();
          updateSaveUI();
        }
        loadSavedList().then(function () {
          savedStatus(activeStatus(), "Đã đổi tên hồ sơ.", false);
        });
      })
      .catch(function () {
        savedStatus(activeStatus(), "Chưa đổi được tên hồ sơ.", true);
      });
  }

  /** The save block on the reading screen: hidden, sign-in, name form, or the saved profile. */
  function updateSaveUI() {
    if (!el.save) return;
    var haveChart = !!(state.chart && state.birth);
    show(el.save, state.saveEnabled && haveChart);
    if (!state.saveEnabled || !haveChart) return;
    var isSaved = !!(state.authed && state.savedId);
    show(el.saveSignin, !state.authed);
    show(el.saveForm, state.authed && !isSaved);
    show(el.saveCurrent, isSaved);
    text(el.saveTitle, isSaved ? "Hồ sơ của lá số này" : "Lưu hồ sơ");
    if (isSaved) text(el.saveCurrentName, state.savedName || "");
    if (!isSaved) savedStatus(el.saveStatus, "");
  }

  function saveCurrentProfile() {
    if (!state.chart || !state.birth) return;
    var name = (el.saveName.value || "").trim();
    if (!name) {
      savedStatus(el.saveStatus, "Hãy đặt tên cho hồ sơ.", true);
      if (el.saveName.focus) el.saveName.focus();
      return;
    }
    el.saveBtn.disabled = true;
    savedStatus(el.saveStatus, "Đang lưu…", false);
    req("POST", "/api/saved", {
      name: name, birth: state.birth, chart: state.chart, lang: "vi",
    }).then(function (res) {
      el.saveBtn.disabled = false;
      if (!res.ok) {
        savedStatus(el.saveStatus, res.data.message || "Chưa lưu được hồ sơ.", true);
        return;
      }
      el.saveName.value = "";
      state.savedId = (res.data && res.data.id) || null;
      state.savedName = name;
      saveState();
      updateSaveUI();
      savedStatus(el.saveStatus, "Đã lưu hồ sơ.", false);
      loadSavedList();
    }).catch(function () {
      el.saveBtn.disabled = false;
      savedStatus(el.saveStatus, "Chưa lưu được hồ sơ.", true);
    });
  }

  /**
   * Stash the chart on screen, then break out of the home launcher's iframe to Google.
   *
   * Both halves matter: sign-in reloads this page, so without the stash the reader returns to an
   * empty form and must cast the same chart again before they can save it; and Google's sign-in
   * page refuses to render in a frame, so a navigation that stays in the iframe simply fails.
   */
  function signInToSave(event) {
    if (event) event.preventDefault();
    if (state.birth) {
      try {
        window.localStorage.setItem(PENDING_KEY, JSON.stringify({
          birth: state.birth,
          name: el.saveName ? el.saveName.value : "",
        }));
      } catch (err) { /* a full or disabled store must not block signing in */ }
    }
    var url = "/auth/login?next=" + encodeURIComponent(BASE + "/");
    try { window.top.location.href = url; } catch (err) { window.location.href = url; }
  }

  /** After sign-in, re-open the chart the reader was about to save and prefill its name. */
  function restorePending() {
    if (!state.authed) return false;
    var raw = null;
    try { raw = window.localStorage.getItem(PENDING_KEY); } catch (err) { raw = null; }
    if (!raw) return false;
    try { window.localStorage.removeItem(PENDING_KEY); } catch (err) { /* ignore */ }
    var pending = null;
    try { pending = JSON.parse(raw); } catch (err) { return false; }
    if (!pending || !pending.birth) return false;
    fillForm(pending.birth);
    loadReading(pending.birth);
    if (pending.name && el.saveName) el.saveName.value = pending.name;
    return true;
  }

  /** Learn whether saving is possible here, and whether this visitor is signed in. */
  function bootAccount() {
    return fetch(BASE + "/config", { credentials: "same-origin" })
      .then(function (res) { return res.json(); })
      .then(function (cfg) {
        state.saveEnabled = !!(cfg && cfg.save);
        // Exporting is gated per capability, exactly as the technical page gated it: the PDF needs
        // only the server-side renderer, the email only the ACS email resource, so one being absent
        // must never hide the other.
        state.pdfEnabled = !!(cfg && cfg.pdf);
        state.emailEnabled = !!(cfg && cfg.email);
        // The checklist's section entries ride on this same call rather than fetching /config a
        // second time. Two requests for one payload is how the two readers of it drift apart.
        var plan = ((cfg || {}).userReading || {}).sectionPlan;
        if (plan && plan.length) state.sectionPlan = plan;
      })
      .catch(function () { state.saveEnabled = false; })
      .then(function () {
        updateExportUI();
        if (!state.saveEnabled) { renderSaved(); updateSaveUI(); return null; }
        return fetch("/auth/me", { credentials: "same-origin" })
          .then(function (res) { return res.json(); })
          .then(function (me) { state.authed = !!(me && me.authenticated); })
          .catch(function () { state.authed = false; });
      })
      .then(function () {
        renderSaved();
        updateSaveUI();
        return loadSavedList();
      });
  }

  // --- take the reading away: PDF export and email ------------------------------------------------
  //
  // Both were on the technical presentation and neither survived the move to this one, which is the
  // whole of the task that brought them back: a reader who has just read fifteen cards wants a copy,
  // and there was nowhere on the page to get one.
  //
  // The two are deliberately **one document in two skins**, and the seam is on the server, not here.
  // `/api/export-pdf` composes the authoritative report from `chartData` and renders it; the email
  // asks the *same* route's builder for the *same* bytes and attaches them, so a reading that is
  // downloaded and a reading that is emailed can never be two different documents. What this file
  // composes is only the email's covering note — headline, strength, watch-out per card — because a
  // thousand-line report pasted into a message body is clipped by every mail client with an opinion
  // about size, and the report is right there as a file.
  //
  // Nothing here writes prose. Every sentence in the email comes out of the reading payload exactly
  // as the cards render it (§27); the only strings this file owns are labels.

  var EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function pad2(n) { return (n < 10 ? "0" : "") + n; }

  /**
   * The identity of the chart on screen.
   *
   * A generated file and a status message belong to the reading they were made from. Once a
   * different chart is showing they are stale, so they are dropped rather than offered as if they
   * were the reading being looked at.
   */
  function exportKey() {
    var b = state.birth;
    if (!b) return "";
    return [b.year, b.month, b.day, b.hour, b.minute || 0, b.gender, b.viewYear].join("|");
  }

  /**
   * The birth time as the reader entered it — "10:30". Empty until a chart is on screen.
   *
   * The chart itself only carries the giờ (the two-hour branch), because that is all the astrology
   * uses; the clock time the reader typed is not recoverable from it, so it is carried here.
   */
  function clockLabel() {
    var b = state.birth;
    if (!b || typeof b.hour !== "number" || isNaN(b.hour)) return "";
    return pad2(b.hour) + ":" + pad2(Number(b.minute) || 0);
  }

  /** "10:30 · Giờ Tỵ" — the entered time and the branch it falls in, either alone if only one. */
  function hourText(hourLine) {
    return [clockLabel(), hourLine].filter(Boolean).join(" · ");
  }

  function exportStatus(node, message, isError) {
    if (!node) return;
    text(node, message || "");
    node.hidden = !message;
    node.classList.toggle("fru-status-err", !!isError);
  }

  function showPdfActions(on) {
    show(el.pdfShare, on);
    show(el.pdfDownload, on);
  }

  function dropStalePdfFile() {
    if (state.pdfFile && state.pdfFile.key !== exportKey()) {
      state.pdfFile = null;
      showPdfActions(false);
      exportStatus(el.pdfStatus, "");
    }
  }

  /**
   * Show the export block only when there is something to export and somewhere to send it.
   *
   * Each half is gated on its own capability flag, so a deployment with the PDF renderer but no ACS
   * email resource (or the reverse) keeps the half that works instead of losing both.
   */
  function updateExportUI() {
    if (!el.exportSection) return;
    var haveChart = !!(state.chart && state.birth);
    var any = haveChart && (state.pdfEnabled || state.emailEnabled);
    show(el.exportSection, any);
    show(el.pdfBlock, haveChart && state.pdfEnabled);
    show(el.shareBlock, haveChart && state.emailEnabled);
    if (!any) return;
    // A status message belongs to the reading it was produced for. Once a different chart is on
    // screen, "Đã gửi tới …" is about somebody else's reading, so it goes with the stale file.
    var key = exportKey();
    if (state.exportKeyShown !== key) {
      state.exportKeyShown = key;
      exportStatus(el.pdfStatus, "");
      exportStatus(el.shareStatus, "");
    }
    dropStalePdfFile();
    // The email cannot promise an attachment the deployment cannot render.
    text(el.shareLede, state.pdfEnabled
      ? "Gửi bản tóm tắt tới hộp thư của bạn hoặc của người khác, kèm file PDF bản đọc đầy đủ."
      : "Gửi bản tóm tắt bản đọc tới hộp thư của bạn hoặc của người khác.");
  }

  function birthLine() {
    var id = (state.reading || {}).identity || {};
    var line = [id.genderLabel, id.birthLine, hourText(id.hourLine)].filter(Boolean).join(" · ");
    if (line) return line;
    var b = state.birth || {};
    return [b.gender, b.day + "/" + b.month + "/" + b.year, clockLabel()].filter(Boolean).join(" · ");
  }

  function pdfFileName() {
    var b = state.birth || {};
    if (!b.year) return "fate-reader.pdf";
    return "fate-reader-" + b.year + "-" + pad2(b.month) + "-" + pad2(b.day) + ".pdf";
  }

  /**
   * The request body both the download and the email attachment are built from.
   *
   * `sections` is sent empty on purpose. The server composes the document itself and discards
   * posted rows, so sending rows this page assembled would be the browser choosing a pipeline it is
   * not allowed to choose. `chartData` is the one field that matters — and `year` beside it, so the
   * file is composed for the year on screen rather than for whichever one the chart defaults to.
   */
  function pdfRequest(note) {
    return {
      title: ((state.reading || {}).identity || {}).title || "Lá số của bạn",
      subtitle: birthLine(),
      note: note || "",
      noteLabel: "Lời nhắn",
      chartCaption: "Lá số",
      sections: [],
      chartData: state.chart,
      year: (state.birth || {}).viewYear,
      lang: "vi",
    };
  }

  function saveBlob(blob, name) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  // Sharing the *file*, not a link to it. `a.download` on a `blob:` URL leaves iOS holding a URL
  // that only means anything inside the tab that minted it, so a recipient opens a blank page. Web
  // Share Level 2 hands the messaging app the bytes; passing no text/url alongside means no stray
  // link travels with it. The home launcher's iframe already carries `allow="… web-share"`.
  function makePdfFile(blob, name) {
    try {
      return new File([blob], name, { type: "application/pdf" });
    } catch (err) {
      return null; // no File constructor — the download fallback still works
    }
  }

  function canSharePdf(file) {
    if (!file || !navigator.share || !navigator.canShare) return false;
    try {
      return !!navigator.canShare({ files: [file] });
    } catch (err) {
      return false;
    }
  }

  // `auto` marks the attempt made straight after generating, which iOS may refuse because the tap
  // that started it is a round trip ago. That is not a failure worth showing: the Share button is on
  // screen by then, and one deliberate tap always works.
  function sharePdf(auto) {
    dropStalePdfFile();
    var entry = state.pdfFile;
    if (!entry || !entry.file) return;
    var attempt;
    try {
      attempt = navigator.share({ files: [entry.file] });
    } catch (err) {
      attempt = Promise.reject(err);
    }
    attempt.then(function () {
      exportStatus(el.pdfStatus, "Đã chia sẻ file PDF.");
    }).catch(function (err) {
      if (auto || (err && err.name === "AbortError")) {
        exportStatus(el.pdfStatus, "File PDF đã sẵn sàng.");
        return;
      }
      saveBlob(entry.file, entry.file.name || pdfFileName());
      exportStatus(el.pdfStatus, "Không chia sẻ được, đã tải file về máy.", true);
    });
  }

  function downloadPdf() {
    dropStalePdfFile();
    var entry = state.pdfFile;
    if (!entry || !entry.file) return;
    saveBlob(entry.file, entry.file.name || pdfFileName());
    exportStatus(el.pdfStatus, "Đã tải file PDF về máy.");
  }

  function exportPdf() {
    if (!state.chart) return;
    var button = el.pdfExport;
    if (button) button.disabled = true;
    state.pdfFile = null;
    showPdfActions(false);
    exportStatus(el.pdfStatus, "Đang tạo file PDF… việc này mất khoảng 10–20 giây.");

    // A binary response, so this cannot go through `post`: the body is the file itself, and an
    // error still arrives as JSON, which is what the ok check separates.
    fetch(BASE + "/api/export-pdf", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pdfRequest(el.pdfNote ? el.pdfNote.value : "")),
    }).then(function (res) {
      if (!res.ok) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          throw new Error(data.message || "Chưa tạo được file PDF.");
        });
      }
      return res.blob();
    }).then(function (blob) {
      if (button) button.disabled = false;
      var name = pdfFileName();
      var file = makePdfFile(blob, name);
      if (canSharePdf(file)) {
        state.pdfFile = { file: file, key: exportKey() };
        showPdfActions(true);
        exportStatus(el.pdfStatus, "File PDF đã sẵn sàng.");
        sharePdf(true); // where the browser still counts the export tap as the gesture
        return;
      }
      saveBlob(blob, name);
      exportStatus(el.pdfStatus, "Đã tải file PDF về máy.");
    }).catch(function (err) {
      if (button) button.disabled = false;
      exportStatus(el.pdfStatus, (err && err.message) || "Chưa tạo được file PDF.", true);
    });
  }

  /**
   * The email's covering note, assembled from the reading already on screen.
   *
   * Level 1 only — headline, the short reading, the strength and the watch-out — because that is the
   * part of a card that reads as a message. The deep reading and the technical basis are in the
   * attached PDF, which is the same document the download button produces.
   */
  function buildEmailBody(note) {
    var reading = state.reading || {};
    var identity = reading.identity || {};
    var title = identity.title || "Lá số của bạn";
    var line = birthLine();
    var htmlParts = [];
    var textParts = [];

    htmlParts.push('<div style="font-family:\'Segoe UI\',system-ui,Arial,sans-serif;color:#1c1b22;'
      + 'max-width:640px;margin:0 auto;line-height:1.55;">');
    htmlParts.push('<h1 style="font-size:22px;color:#b8860b;margin:0 0 4px;">'
      + escapeHtml(title) + "</h1>");
    htmlParts.push('<p style="margin:0 0 16px;color:#6b6658;font-size:14px;">'
      + escapeHtml(line) + "</p>");
    textParts.push(title);
    textParts.push(line);

    if (note) {
      htmlParts.push('<div style="margin:0 0 18px;padding:10px 14px;background:#faf3e0;'
        + 'border-left:3px solid #b8860b;border-radius:4px;"><b style="color:#b8860b;">Lời nhắn</b>'
        + "<br>" + escapeHtml(note).replace(/\n/g, "<br>") + "</div>");
      textParts.push("\nLời nhắn: " + note);
    }

    var takeaway = (reading.overview || {}).takeaway;
    if (takeaway) {
      htmlParts.push('<p style="margin:0 0 18px;font-size:15px;">' + escapeHtml(takeaway) + "</p>");
      textParts.push("\n" + takeaway);
    }

    ((reading.feed || {}).sections || []).forEach(function (section) {
      var cards = (section.cardIds || []).map(function (id) { return state.cardsById[id]; })
        .filter(Boolean);
      if (!cards.length) return;
      htmlParts.push('<h2 style="font-size:18px;color:#b8860b;margin:26px 0 10px;'
        + 'padding:7px 0 7px 12px;border-left:4px solid #d4a017;background:#faf6ec;'
        + 'border-radius:0 4px 4px 0;">' + escapeHtml(section.title) + "</h2>");
      textParts.push("\n" + String(section.title || "").toUpperCase());

      cards.forEach(function (card) {
        htmlParts.push('<h3 style="font-size:15px;margin:16px 0 4px;">'
          + escapeHtml(card.title) + "</h3>");
        textParts.push("\n" + card.title);

        // A chart-information card is a short table of facts, not a reading.
        if (card.rows && card.rows.length) {
          htmlParts.push('<ul style="margin:0;padding-left:18px;color:#3c3a44;">');
          card.rows.forEach(function (row) {
            htmlParts.push("<li>" + escapeHtml(row.label) + ": " + escapeHtml(row.value) + "</li>");
            textParts.push("• " + row.label + ": " + row.value);
          });
          htmlParts.push("</ul>");
          return;
        }

        var collapsed = card.collapsed || {};
        if (collapsed.headline) {
          htmlParts.push('<p style="margin:0 0 6px;font-weight:600;">'
            + escapeHtml(collapsed.headline) + "</p>");
          textParts.push(collapsed.headline);
        }
        (collapsed.shortReading || []).forEach(function (paragraph) {
          htmlParts.push('<p style="margin:0 0 6px;">' + escapeHtml(paragraph) + "</p>");
          textParts.push(paragraph);
        });
        if (collapsed.strength) {
          htmlParts.push('<p style="margin:0 0 4px;color:#1f6b43;">'
            + "<b>" + escapeHtml(collapsed.strengthLabel || "Điểm mạnh") + ":</b> "
            + escapeHtml(collapsed.strength) + "</p>");
          textParts.push((collapsed.strengthLabel || "Điểm mạnh") + ": " + collapsed.strength);
        }
        if (collapsed.watchout) {
          htmlParts.push('<p style="margin:0 0 4px;color:#8a5b00;"><b>'
            + escapeHtml(collapsed.watchoutLabel || "Cần lưu ý") + ":</b> "
            + escapeHtml(collapsed.watchout) + "</p>");
          textParts.push((collapsed.watchoutLabel || "Cần lưu ý") + ": " + collapsed.watchout);
        }
      });
    });

    var closing = state.pdfEnabled
      ? "Bản đọc đầy đủ nằm trong file PDF đính kèm."
      : "";
    if (closing) {
      htmlParts.push('<p style="margin:22px 0 0;color:#6b6658;font-size:13px;font-style:italic;">'
        + escapeHtml(closing) + "</p>");
      textParts.push("\n" + closing);
    }
    htmlParts.push('<hr style="border:none;border-top:1px solid #ece5d3;margin:22px 0 8px;">');
    htmlParts.push('<p style="color:#a49f90;font-size:12px;margin:0;">'
      + escapeHtml("Gửi từ Fate Reader — mang tính văn hoá & tham khảo.") + "</p>");
    htmlParts.push("</div>");
    textParts.push("\n— Gửi từ Fate Reader — mang tính văn hoá & tham khảo.");

    var b = state.birth || {};
    return {
      subject: "Lá số tử vi — " + b.day + "/" + b.month + "/" + b.year,
      html: htmlParts.join("\n"),
      text: textParts.join("\n"),
    };
  }

  function sendShareEmail() {
    if (!state.chart || !state.reading) return;
    var to = ((el.shareTo || {}).value || "").trim();
    if (!EMAIL_RE.test(to)) {
      exportStatus(el.shareStatus, "Địa chỉ email chưa hợp lệ.", true);
      if (el.shareTo && el.shareTo.focus) el.shareTo.focus();
      return;
    }

    var payload = buildEmailBody(((el.shareNote || {}).value || "").trim());
    var button = el.shareSend;
    if (button) button.disabled = true;
    exportStatus(el.shareStatus, state.pdfEnabled
      ? "Đang gửi… bản đọc đang được đóng gói thành file PDF, việc này mất khoảng 10–20 giây."
      : "Đang gửi…");

    req("POST", "/api/share-email", {
      to: to,
      subject: payload.subject,
      html: payload.html,
      text: payload.text,
      // Ask the server for the same file the download button produces, and let it attach it. The
      // request carries no rows: the composition is the server's, exactly as for the download.
      attachPdf: !!state.pdfEnabled,
      chartData: state.chart,
      year: (state.birth || {}).viewYear,
      pdfName: pdfFileName(),
      title: ((state.reading || {}).identity || {}).title || "Lá số của bạn",
      subtitle: birthLine(),
      lang: "vi",
    }).then(function (res) {
      if (button) button.disabled = false;
      if (!res.ok || !res.data.ok) {
        exportStatus(el.shareStatus, res.data.message || "Chưa gửi được email.", true);
        return;
      }
      // "Accepted by the mail service" is not "arrived". Say what actually happened, and say when
      // the attachment did not make it rather than letting an email that looks the same imply it did.
      var message = "Đã gửi tới " + to + ".";
      if (state.pdfEnabled) {
        message += res.data.pdfAttached
          ? " File PDF bản đọc đầy đủ đã đính kèm."
          : " Chưa đính kèm được file PDF, email chỉ có phần tóm tắt.";
      }
      exportStatus(el.shareStatus, message, false);
    }).catch(function () {
      if (button) button.disabled = false;
      exportStatus(el.shareStatus, "Chưa gửi được email.", true);
    });
  }

  // --- boot ---------------------------------------------------------------------------------------

  /**
   * Add one checklist entry per section of the reading that is about to be built.
   *
   * The two fetch entries above name what the *server* is doing; these name what the reader is
   * going to get — "Tổng quan", "Công việc & tài chính", "Vận" — so the list doubles as a table of
   * contents for the page about to appear, and the reader can see which part is being prepared
   * rather than only that something is. That was the app owner's actual request: show the small
   * items, and say which one you are on.
   *
   * The plan is **server-owned** (`userReading.sectionPlan` on `/config`, from the same
   * `SECTION_TITLES` the feed is built from) and read at boot, so the whole list is on screen
   * before the first call answers. The client keeps no copy of the titles: a second copy here is
   * how the checklist and the page it describes drift apart. With no plan — `/config` unreachable —
   * nothing is added and the checklist is exactly the two-entry one that shipped before this.
   */
  function addSectionSteps(steps) {
    var plan = state.sectionPlan || [];
    plan.forEach(function (item) { steps.add("section:" + item.id, item.label); });
    return plan.length;
  }

  /**
   * Paint the feed one section at a time, ticking each off as it actually lands on the page.
   *
   * The sections render in milliseconds — this is not a way to make a fast thing look slow, and
   * there is no artificial delay anywhere in it. It is what makes those entries *true*: a step goes
   * green because its cards are in the DOM, and a section the reading produced nothing for is
   * struck through rather than reported as ready.
   *
   * `setTimeout`, never `requestAnimationFrame`: rAF does not fire in a background tab, so a reader
   * who switched away mid-load would come back to a reading frozen half-built, with no error.
   */
  function paintSections(reading, steps, sections, index, done, total) {
    if (index >= sections.length) {
      restoreOpenCards();
      steps.note("");
      steps.remove();
      return;
    }
    var section = sections[index];
    var stepId = "section:" + section.id;
    if (!steps.find(stepId)) steps.add(stepId, section.title);
    stepRunning(steps, stepId);

    window.setTimeout(function () {
      var placed = 0;
      try {
        placed = renderFeedSection(reading, section);
      } catch (err) {
        // One section that cannot render must not cost the reader the other six, and it must not
        // leave its entry sitting on "being prepared" for ever — which is the state a reader reads
        // as a hang, and the one this list exists to remove.
        stepFailed(steps, stepId);
        paintSections(reading, steps, sections, index + 1, done, total);
        return;
      }
      if (placed > 0) steps.set(stepId, "done");
      else steps.set(stepId, "skipped");
      done += 1;
      steps.count(Math.min(done, total), total);
      paintSections(reading, steps, sections, index + 1, done, total);
    }, 0);
  }

  /**
   * Show the reading.
   *
   * With `steps`, the *same* checklist box is re-parented from the loading screen to the head of
   * the feed rather than rebuilt, so the fetch entries stay ticked across the screen switch — the
   * moment the reader has most reason to want them — and the sections then fill in beneath it.
   * Without one (nothing to report against) it renders in a single pass, exactly as before.
   */
  function renderReading(reading, steps, done, total) {
    state.reading = reading;
    renderIdentity(reading);
    text(el.ovTakeaway, (reading.overview || {}).takeaway);
    text(el.ovStatus, (reading.overview || {}).statusNote);
    renderNav(reading);
    renderMethodSheet(reading);
    // The export block needs the reading indexed (the email is built from the cards), so it is
    // refreshed here rather than beside updateSaveUI at each call site — one place every path
    // through a rendered reading passes.
    indexCards(reading);
    updateExportUI();

    if (!steps) {
      renderFeed(reading);
      screen("reading");
      return;
    }

    indexCards(reading);
    clear(el.feed);
    el.feed.appendChild(steps.el);
    screen("reading");
    paintSections(reading, steps, ((reading.feed || {}).sections || []), 0, done, total);
  }

  function loadReading(birth) {
    state.birth = birth;
    // A chart cast from the form is not a saved profile until the reader saves it. Clearing this
    // is what stops the previous profile's name (and its rename/delete controls) from being shown
    // over a completely different chart.
    state.savedId = null;
    state.savedName = "";
    screen("loading");

    // The two parts a cast actually has, named by what each produces. Both are real network calls
    // and the second cannot start until the first lands, so the list is also their true order —
    // then one entry per section of the reading they are going to produce.
    var steps = makeSteps(el.loadingSteps);
    steps.add("chart", "Lập lá số");
    steps.add("reading", "Dựng bản đọc");
    var total = 2 + addSectionSteps(steps);
    steps.count(0, total);

    stepRunning(steps, "chart");
    post("/api/chart", birth)
      .then(function (data) {
        state.chart = data.chart;
        stepDone(steps, "chart");
        steps.count(1, total);
        stepRunning(steps, "reading");
        return post("/api/user-reading", { chart: data.chart, year: birth.viewYear });
      })
      .then(function (reading) {
        stepDone(steps, "reading");
        steps.count(2, total);
        renderReading(reading, steps, 2, total);
        updateSaveUI();
      })
      .catch(function (err) {
        // Mark whichever part was still running, so the error screen is not the first hint that
        // something stopped — the reader can already see *where* it stopped.
        stepFailed(steps, steps.find("reading") &&
          steps.find("reading").className.indexOf("is-running") !== -1 ? "reading" : "chart");
        fail(err && err.message);
      });
  }

  function readForm() {
    return {
      day: Number($("fru-day").value),
      month: Number($("fru-month").value),
      year: Number($("fru-year").value),
      hour: Number($("fru-hour").value),
      minute: Number(($("fru-minute") || {}).value || 0),
      gender: $("fru-gender").value,
      viewYear: Number($("fru-view-year").value) || new Date().getFullYear(),
    };
  }

  /** Put a birth object back into the form, so the doorway always reflects what is on screen. */
  function fillForm(birth) {
    if (!birth) return;
    ["day", "month", "year", "hour"].forEach(function (key) {
      var field = $("fru-" + key);
      if (field && birth[key]) field.value = birth[key];
    });
    // Set separately, and unconditionally: a profile saved before the minute existed carries none,
    // and it must land on 00 rather than keep the previous chart's minute in the select.
    var minute = $("fru-minute");
    if (minute) minute.value = Number(birth.minute) || 0;
    var viewYear = $("fru-view-year");
    if (viewYear && birth.viewYear) viewYear.value = birth.viewYear;
    var gender = $("fru-gender");
    if (gender && birth.gender) gender.value = birth.gender;
  }

  function init() {
    el = {
      gate: $("fru-gate"),
      loading: $("fru-loading"),
      loadingSteps: $("fru-loading-steps"),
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
      back: $("fru-back"),
      // saved profiles — the doorway list
      saved: $("fru-saved"),
      savedSignin: $("fru-saved-signin"),
      savedLogin: $("fru-saved-login"),
      savedPanel: $("fru-saved-panel"),
      savedEmpty: $("fru-saved-empty"),
      savedFilter: $("fru-saved-filter"),
      savedSearch: $("fru-saved-search"),
      savedList: $("fru-saved-list"),
      savedNomatch: $("fru-saved-nomatch"),
      savedStatus: $("fru-saved-status"),
      // saved profiles — the save block on the reading
      save: $("fru-save"),
      saveTitle: $("fru-save-title"),
      saveSignin: $("fru-save-signin"),
      saveLogin: $("fru-save-login"),
      saveForm: $("fru-save-form"),
      saveName: $("fru-save-name"),
      saveBtn: $("fru-save-btn"),
      saveCurrent: $("fru-save-current"),
      saveCurrentName: $("fru-save-current-name"),
      saveStatus: $("fru-save-status"),
      // take the reading away — PDF export and email, at the foot of the reading
      exportSection: $("fru-export"),
      pdfBlock: $("fru-pdf"),
      pdfNote: $("fru-pdf-note"),
      pdfExport: $("fru-pdf-export"),
      pdfShare: $("fru-pdf-share"),
      pdfDownload: $("fru-pdf-download"),
      pdfStatus: $("fru-pdf-status"),
      shareBlock: $("fru-share"),
      shareLede: $("fru-share-lede"),
      shareTo: $("fru-share-to"),
      shareNote: $("fru-share-note"),
      shareSend: $("fru-share-send"),
      shareStatus: $("fru-share-status"),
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

    // --- saved profiles -------------------------------------------------------------------------

    if (el.back) {
      el.back.addEventListener("click", function () {
        // Back to the doorway, and refresh the list on the way so a profile saved or renamed from
        // the reading is already correct when the reader gets there.
        screen("form");
        loadSavedList();
      });
    }

    if (el.savedSearch) {
      el.savedSearch.addEventListener("input", function () {
        state.savedFilter = el.savedSearch.value || "";
        renderSaved();
      });
    }

    if (el.saveForm) {
      el.saveForm.addEventListener("submit", function (event) {
        event.preventDefault();
        saveCurrentProfile();
      });
    }

    [el.saveLogin, el.savedLogin].forEach(function (link) {
      if (link) link.addEventListener("click", signInToSave);
    });

    var renameBtn = $("fru-save-rename");
    if (renameBtn) {
      renameBtn.addEventListener("click", function () {
        if (state.savedId) renameSavedProfile(state.savedId, state.savedName);
      });
    }

    var deleteBtn = $("fru-save-delete");
    if (deleteBtn) {
      deleteBtn.addEventListener("click", function () {
        if (state.savedId) deleteSavedProfile(state.savedId);
      });
    }

    // --- take the reading away ---------------------------------------------------------------

    if (el.pdfExport) el.pdfExport.addEventListener("click", exportPdf);
    if (el.pdfShare) el.pdfShare.addEventListener("click", function () { sharePdf(false); });
    if (el.pdfDownload) el.pdfDownload.addEventListener("click", downloadPdf);
    if (el.shareSend) el.shareSend.addEventListener("click", sendShareEmail);
    if (el.shareTo) {
      el.shareTo.addEventListener("keydown", function (event) {
        if (event.key === "Enter") { event.preventDefault(); sendShareEmail(); }
      });
    }

    // A refresh rebuilds from the server; only where the reader *was* is remembered (§55).
    var saved = loadState();
    if (saved && saved.birth) {
      state.open = saved.open || {};
      state.openTech = saved.openTech || {};
      fillForm(saved.birth);
      loadReading(saved.birth);
      if (saved.savedId) {
        // The reading is being rebuilt from the same birth data, so it is still that profile.
        state.savedId = saved.savedId;
        state.savedName = saved.savedName || "";
      }
    }

    // Saving is additive: it is discovered asynchronously and everything above already works
    // without it, so a /config or /auth/me that never answers costs the reader nothing but the
    // saved-profile panel. `restorePending` runs after sign-in is known, because a stashed chart
    // can only be restored for a reader who actually came back signed in.
    bootAccount().then(function () {
      if (!state.birth) restorePending();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
