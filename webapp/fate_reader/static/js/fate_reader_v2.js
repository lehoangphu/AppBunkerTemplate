/* READING_STRUCTURE_V2 — the life-axis reading.
 *
 * Two rules shape this file, and both come from what the structure is for:
 *
 *   1. Nothing is fetched before a reader asks for it. The overview is one request; every "Xem
 *      luận giải chi tiết", "Chi tiết cung …", "Xem phân tích Bát Tự" and "Xem cơ sở kỹ thuật" is
 *      one more, for one node, cached per reading. A node is never prefetched "while idle" — that
 *      would restore exactly the cost the structure removes, invisibly.
 *   2. The browser renders; it never composes. Every sentence on screen came from the server in the
 *      payload it is rendered from. There is no summariser here, no reordering of approved text and
 *      no client-side interpretation of any kind.
 *
 * Snapshot safety: every node request carries `readingId`, and the server refuses a mismatch with
 * 409. The client treats that as an error rather than retrying without it — a detail from another
 * reading is worse than no detail.
 */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const BASE = "/fate_reader";
  const API = BASE + "/api";
  const LANG_KEY = "fate_reader.lang";

  function initialLanguage() {
    try {
      const saved = window.localStorage.getItem(LANG_KEY);
      if (saved === "en" || saved === "vi") return saved;
    } catch (error) { /* localStorage may be unavailable */ }
    return "vi";
  }

  const state = {
    language: initialLanguage(),
    chart: null,
    birth: null,        // what the chart on screen was cast from — a save needs both
    viewYear: 0,
    readingId: "",
    pdfEnabled: false,  // /fate_reader/config `pdf`: the server-side renderer is available
    aiEnabled: false,   // /fate_reader/config `ai`: luna is configured, so a narrative step is real
    voiceEnabled: false, // /fate_reader/config `voice`: Speech *and* luna — dictation needs both
    // /fate_reader/config `voiceBirth`: Speech alone. Filling the form by voice reads the
    // transcript with a deterministic parser and only asks luna for what the rules missed, so it
    // is available on a deployment that has no model at all.
    voiceBirthEnabled: false,
    chatHistory: [],    // the Hỏi đáp turns, sent back as context and reset with the chart
    chatKey: "",        // which chart the conversation on screen belongs to
    chatBusy: false,
    pdfFile: null,      // {file, key} — a generated PDF, and the chart it belongs to
    nodes: new Map(),   // nodeId -> payload, per reading
    pending: new Map(), // nodeId -> in-flight promise, so a double tap is one request
    sectionPlan: null,  // §57 — server-owned, read once at boot; see loadSectionPlan()
    buildPlan: null,    // §57 — the stages inside "Dựng bản đọc"; same payload, same reason
    // --- saved profiles ---
    saveEnabled: false, // /fate_reader/config `save`: sign-in *and* a database are configured
    authed: false,
    savedCharts: [],
    savedFilter: "",
    savedId: null,      // the saved profile the reading on screen came from, if any
    savedName: "",
    // --- độ phù hợp (compare) — gated on the same `saveEnabled` / `authed` as saved profiles ---
    compareTargets: [], // the reader's own saved charts, offered as compare targets
    compareId: "",      // the target the comparison on screen was run against
    compareDetail: "",  // the đại-vận-based deep reading, cached until the pair changes
  };

  function recognitionLanguages() {
    return state.language === "en" ? ["en-US"] : ["vi-VN"];
  }

  function applyLanguage() {
    const group = $("fru-lang");
    if (!group) return;
    group.querySelectorAll(".fru-lang-btn").forEach((button) => {
      const active = button.dataset.lang === state.language;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
    document.documentElement.lang = state.language;
  }

  function setLanguage(language) {
    if (language !== "en" && language !== "vi") return;
    state.language = language;
    try { window.localStorage.setItem(LANG_KEY, language); } catch (error) { /* ignore */ }
    applyLanguage();
  }

  // Stashed across the sign-in round trip: signing in reloads the page, so without this a reader who
  // pressed "Đăng nhập" from the save panel comes back to an empty form and must cast the same chart
  // again before they can keep it.
  const PENDING_KEY = "fate-reader-v2-pending-save";

  // --- the reading store: fast on the second visit, and never stale ---------------------------------
  //
  // `state.nodes` makes a section instant for the rest of *this* visit and is gone on reload, so
  // coming back to a reading meant paying for the whole thing again — several seconds before
  // anything appears, for text that had not changed.
  //
  // So a loaded reading is also written to localStorage, under a key carrying `logicVersion`: the
  // server's digest of the modules that decide what a reading says (`reading_v2.LOGIC_VERSION`). A
  // deploy that changes the logic changes the digest, so every stored reading is orphaned at once
  // and rebuilt from the server; a deploy that changes nothing leaves it alone and the visit stays
  // instant. That is the requirement in one line, and it is why the version is a source digest
  // rather than a constant somebody has to remember to bump.
  //
  // The key also carries `readingId` (the semantic snapshot). A stored entry therefore belongs to
  // one chart *and* one snapshot, which is the same guarantee the server's 409 gives — a cached
  // node can never be shown beside an overview built from a different snapshot.
  const STORE_PREFIX = "frv2-read:";
  const STORE_MAX = 24;            // entries; a reading is tens of KB and quota is ~5 MB
  const storeState = { version: "", ok: true };

  function storage() {
    if (!storeState.ok) return null;
    try {
      const ls = window.localStorage;
      if (!ls) { storeState.ok = false; return null; }
      return ls;
    } catch (err) {
      // Private mode / disabled storage. Cache off, everything else unchanged.
      storeState.ok = false;
      return null;
    }
  }

  function storeKey(kind, id) {
    return `${STORE_PREFIX}${storeState.version}:${kind}:${id}`;
  }

  /**
   * Drop every stored reading that is not from this deploy.
   *
   * Called the moment a `logicVersion` is known. Without it the old entries are merely unreachable
   * (the key changed) and sit there consuming the quota that the new ones need — which shows up
   * later as writes silently failing, i.e. a cache that quietly stops caching.
   */
  function storePrune(version) {
    storeState.version = version || "";
    const ls = storage();
    if (!ls || !storeState.version) return;
    const keep = `${STORE_PREFIX}${storeState.version}:`;
    const doomed = [];
    try {
      for (let i = 0; i < ls.length; i += 1) {
        const key = ls.key(i);
        if (key && key.startsWith(STORE_PREFIX) && !key.startsWith(keep)) doomed.push(key);
      }
      doomed.forEach((key) => ls.removeItem(key));
    } catch (err) { /* a prune that fails must never stop the reading rendering */ }
  }

  function storeGet(kind, id) {
    const ls = storage();
    if (!ls || !storeState.version) return null;
    try {
      const raw = ls.getItem(storeKey(kind, id));
      if (!raw) return null;
      const entry = JSON.parse(raw);
      return entry && entry.payload ? entry.payload : null;
    } catch (err) {
      return null;
    }
  }

  /**
   * Drop every stored entry belonging to one reading — its overview and all of its nodes.
   *
   * The recovery path in `recoverStaleReading` needs this. A stale overview is served *because* its
   * key still looks current, so purging is the only way to make the next read miss; deleting the
   * overview alone would leave the node entries filed under the dead `readingId`, consuming the
   * quota that the replacement needs.
   */
  function storeDropReading(readingId, chart, year) {
    const ls = storage();
    if (!ls || !storeState.version) return;
    try {
      ls.removeItem(storeKey("overview", overviewId(chart, year)));
      const prefix = storeKey("node", `${readingId}:`);
      const doomed = [];
      for (let i = 0; i < ls.length; i += 1) {
        const key = ls.key(i);
        if (key && key.startsWith(prefix)) doomed.push(key);
      }
      doomed.forEach((key) => ls.removeItem(key));
    } catch (err) { /* a purge that fails must never stop the recovery it precedes */ }
  }

  function storeSet(kind, id, payload) {
    const ls = storage();
    if (!ls || !storeState.version) return;
    const key = storeKey(kind, id);
    const body = JSON.stringify({ at: Date.now(), payload });
    try {
      ls.setItem(key, body);
    } catch (err) {
      // Quota. Evict the oldest entries of this version and try once more; if it still will not
      // fit, give up quietly — a cache is an optimisation and must never break the page.
      try {
        const mine = [];
        for (let i = 0; i < ls.length; i += 1) {
          const other = ls.key(i);
          if (!other || !other.startsWith(STORE_PREFIX)) continue;
          let at = 0;
          try { at = (JSON.parse(ls.getItem(other)) || {}).at || 0; } catch (e) { at = 0; }
          mine.push({ key: other, at });
        }
        mine.sort((a, b) => a.at - b.at);
        mine.slice(0, Math.max(1, mine.length - STORE_MAX + 1))
          .forEach((row) => ls.removeItem(row.key));
        ls.setItem(key, body);
      } catch (e) { /* full and unprunable — carry on without a stored copy */ }
    }
  }

  /** The stored identity of one chart+year overview. Not the chart itself — it is far too big. */
  function overviewId(chart, year) {
    const lunar = (chart && chart.lunar) || {};
    const view = (chart && chart.viewYear) || {};
    return [lunar.day, lunar.month, lunar.year, lunar.leap ? "n" : "-",
            (chart && chart.gender) || "", (chart && chart.hourBranch),
            view.year || year, year].join("|");
  }

  // --- small DOM helpers -------------------------------------------------------------------------

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function list(className, items) {
    const ul = el("ul", className);
    (items || []).forEach((item) => {
      if (!item) return;
      ul.appendChild(el("li", null, item));
    });
    return ul;
  }

  // --- named loading steps ------------------------------------------------------------------------
  //
  // The same component the technical presentation and the V1 user reading use, on the same markup
  // and the same `.fru-steps*` stylesheet, because this structure went back to the single spinner
  // both of them were written to replace:
  //
  //   A single spinner collapses everything into "something is happening". You cannot tell a part
  //   that is nearly done from one that has not started, and a wait with no visible movement reads
  //   as a hang. Measured against production, casting and building a reading is ~12s, and each
  //   level-2 node and level-3 basis is several seconds more.
  //
  // **Nothing here invents progress.** A step moves only because the request or the render it stands
  // for moved. There is no timer advancing a bar and no step for work the client does not do — a
  // fabricated step is worse than a spinner, because it is a spinner the reader cannot tell is lying.

  function makeSteps(target) {
    target.textContent = "";
    const box = el("div", "fru-steps");
    box.setAttribute("role", "status");
    box.setAttribute("aria-live", "polite");
    const items = el("ol", "fru-steps-list");
    box.appendChild(items);
    const note = el("p", "fru-steps-note");
    note.hidden = true;
    box.appendChild(note);
    target.appendChild(box);

    const api = {
      el: box,
      // Declared up front, so the list doubles as a table of contents for what is about to appear.
      add(id, label) {
        const li = el("li", "fru-steps-item is-waiting");
        li.setAttribute("data-step", id);
        const icon = el("span", "fru-steps-icon");
        icon.setAttribute("aria-hidden", "true");
        li.appendChild(icon);
        li.appendChild(el("span", "fru-steps-label", label));
        items.appendChild(li);
        return li;
      },
      find(id) {
        return items.querySelector(`.fru-steps-item[data-step="${cssEscape(id)}"]`);
      },
      set(id, statename, label) {
        const li = api.find(id);
        if (!li) return null;
        li.className = "fru-steps-item is-" + statename;
        if (label) li.querySelector(".fru-steps-label").textContent = label;
        return li;
      },
      // One line under the steps: how much of this load is already done.
      note(message) {
        note.textContent = message || "";
        note.hidden = !message;
      },
      count(done, total, detail) {
        api.note(`Đã xong ${done}/${total} mục…` + (detail ? ` (${detail})` : ""));
      },
      /**
       * The named stages *inside* one entry, for a step whose work is not one indivisible wait.
       *
       * `Dựng bản đọc` is one request and eleven real stages behind it, and for the five to eight
       * seconds it takes it was the only thing on screen that could move — and it didn't. These sit
       * inside its `<li>` rather than beside it, which is what keeps the top-level list a list of
       * the load's parts: exactly one top-level entry is ever in progress, the readiness count is
       * still out of the same total, and nothing above has to know this entry has an inside.
       *
       * They carry `data-substep`, not `data-step`, so a sub-stage can never be mistaken for one of
       * the load's own parts by anything that walks the checklist.
       */
      sub(parentId) {
        const parent = api.find(parentId);
        if (!parent) return null;
        let sublist = parent.querySelector(".fru-steps-sub");
        if (!sublist) {
          sublist = el("ol", "fru-steps-sub");
          parent.appendChild(sublist);
        }
        const subApi = {
          add(id, label) {
            const li = el("li", "fru-steps-substep is-waiting");
            li.setAttribute("data-substep", id);
            const icon = el("span", "fru-steps-subicon");
            icon.setAttribute("aria-hidden", "true");
            li.appendChild(icon);
            li.appendChild(el("span", "fru-steps-sublabel", label));
            sublist.appendChild(li);
            return li;
          },
          set(id, statename) {
            const li = sublist.querySelector(
              `.fru-steps-substep[data-substep="${cssEscape(id)}"]`);
            if (!li) return null;
            li.className = "fru-steps-substep is-" + statename;
            return li;
          },
          // Which stage, if any, is still claimed to be running — what a failure has to mark.
          running() {
            const li = sublist.querySelector(".fru-steps-substep.is-running");
            return li ? li.getAttribute("data-substep") : null;
          },
          clear() {
            if (sublist.parentNode) sublist.parentNode.removeChild(sublist);
          },
        };
        return subApi;
      },
      remove() {
        if (box.parentNode) box.parentNode.removeChild(box);
      },
    };
    return api;
  }

  // Attribute-selector-safe ids. Node ids carry colons ("axis:self"), so this is load-bearing here
  // rather than defensive: an unescaped one makes every `find` throw and freezes the whole list.
  function cssEscape(value) {
    const s = String(value);
    if (window.CSS && CSS.escape) return CSS.escape(s);
    return s.replace(/[^a-zA-Z0-9_-]/g, (c) => "\\" + c);
  }

  function stepRunning(steps, id) { if (steps) steps.set(id, "running"); }
  function stepDone(steps, id, label) { if (steps) steps.set(id, "done", label); }
  function stepFailed(steps, id) { if (steps) steps.set(id, "failed"); }

  function screen(name) {
    document.querySelector("main.fru").dataset.screen = name;
    // A maximised Hỏi đáp holds the conversation group in an overlay; leaving the reading with it
    // still open would strand the group there and show it over the form.
    closeChatFullscreen();
    $("fru-gate").hidden = name !== "form";
    $("fru-loading").hidden = name !== "loading";
    $("fru-error").hidden = name !== "error";
    $("fru-reading").hidden = name !== "reading";
    // The saved-profile list belongs to the doorway, so it moves with the form rather than being
    // left visible under a reading. `renderSaved` re-reads the screen it is called from.
    renderSaved();
    updateSaveUI();
  }

  function fail(message) {
    $("fru-error-text").textContent = message || "Không dựng được bản đọc.";
    screen("error");
  }

  function httpError(data, status) {
    const error = new Error((data && data.message) || "request failed");
    error.status = status;
    error.payload = data || {};
    return error;
  }

  async function postJSON(path, body) {
    const response = await fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw httpError(data, response.status);
    return data;
  }

  /**
   * The same POST, watched while it runs: `{stage, label, state}` lines, then one final object.
   *
   * This exists for one wait in the whole app — the reading build — and for one reason: it is the
   * only wait that is a single request long enough to have an inside worth showing. The reader who
   * asked for this watched *Dựng bản đọc* sit still for five to eight seconds and then hand them
   * the whole reading at once, and asked whether that step could say where it had got to.
   *
   * **Every ending is the ending `postJSON` would have given**, which is what makes this safe to
   * put on the load path:
   *
   *  - a server that has never heard of progress, or a browser with no readable body, answers or is
   *    read as ordinary JSON — the old path exactly, a working load with a quieter checklist;
   *  - an error arrives *in the stream*, because the status line is long gone by the time a stage
   *    can fail, and is raised with the same `.status` and `.payload` a non-2xx body would carry.
   *    Anything less would turn a 409 into a silent success;
   *  - a stream that ends without a final object is an error, never an empty reading.
   *
   * `onStage` is decoration over work that is happening anyway, so it is never allowed to be the
   * thing that fails the load.
   */
  async function postStream(path, body, onStage) {
    const response = await fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/x-ndjson" },
      body: JSON.stringify(body),
    });
    const type = response.headers.get("Content-Type") || "";
    if (!response.body || !response.body.getReader || type.indexOf("ndjson") < 0) {
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw httpError(data, response.status);
      return data;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let last = null;

    function take(line) {
      const text = line.trim();
      if (!text) return;
      let event = null;
      try { event = JSON.parse(text); } catch (e) { return; }
      if (event && event.stage) {
        if (onStage) { try { onStage(event); } catch (e) { /* never fatal */ } }
        return;
      }
      last = event;
    }

    for (;;) {
      const chunk = await reader.read();
      if (chunk.value) buffer += decoder.decode(chunk.value, { stream: true });
      let cut = buffer.indexOf("\n");
      while (cut >= 0) {
        take(buffer.slice(0, cut));
        buffer = buffer.slice(cut + 1);
        cut = buffer.indexOf("\n");
      }
      if (chunk.done) break;
    }
    take(buffer);

    if (!last) throw httpError({ message: "Không dựng được bản đọc." }, 502);
    if (last.error) throw httpError(last.error, last.error.status || 502);
    return last.payload;
  }

  // --- saved profiles ------------------------------------------------------------------------------
  //
  // The reader's own charts, kept on their account and queried back by it. Every call here is one of
  // the owner-scoped /api/saved endpoints that have existed the whole time, so a profile is only ever
  // listed, opened, renamed or deleted for the account that saved it. Nothing in this block computes
  // or interprets anything: opening a profile re-casts from its stored birth data and then requests
  // the same reading the form would have produced.

  /** Like `postJSON` but status-preserving — these calls treat 401/404 as answers, not failures. */
  async function request(method, path, body) {
    const init = { method, credentials: "same-origin" };
    if (body !== undefined) {
      init.headers = { "Content-Type": "application/json" };
      init.body = JSON.stringify(body);
    }
    const response = await fetch(API + path, init);
    const data = await response.json().catch(() => ({}));
    return { ok: response.ok, status: response.status, data: data || {} };
  }

  function show(node, visible) { if (node) node.hidden = !visible; }

  function status(node, message, isError) {
    if (!node) return;
    if (!message) { node.hidden = true; node.textContent = ""; return; }
    node.textContent = message;
    node.hidden = false;
    node.classList.toggle("fru-status-err", !!isError);
  }

  /** Which status line the reader can actually see — rename and delete are offered from both. */
  function activeStatus() {
    const root = document.querySelector("main.fru");
    return root && root.dataset.screen === "reading" ? $("fru-save-status") : $("fru-saved-status");
  }

  // Diacritic- and case-insensitive, because Vietnamese names are routinely searched without their
  // tone marks — a filter that only matches "Hằng" for a typed "Hang" is a filter nobody uses.
  function fold(value) {
    let s = String(value == null ? "" : value).toLowerCase();
    try { s = s.normalize("NFD").replace(/[\u0300-\u036f]/g, ""); } catch (err) { /* older engine */ }
    return s.replace(/đ/g, "d");
  }

  function savedDate(iso) {
    try {
      const d = new Date(iso);
      return isNaN(d.getTime()) ? "" : d.toLocaleDateString("vi-VN");
    } catch (err) {
      return "";
    }
  }

  /** Show the right half of the doorway's saved section: nothing, a sign-in prompt, or the list. */
  function renderSaved() {
    const root = document.querySelector("main.fru");
    if (!root || !$("fru-saved")) return;
    const onForm = root.dataset.screen === "form";
    show($("fru-saved"), state.saveEnabled && onForm);
    if (!state.saveEnabled) return;
    show($("fru-saved-signin"), !state.authed);
    show($("fru-saved-panel"), state.authed);
    if (!state.authed) return;

    const total = state.savedCharts.length;
    show($("fru-saved-empty"), total === 0);
    show($("fru-saved-filter"), total > 1);
    if (total === 0) {
      $("fru-saved-list").textContent = "";
      show($("fru-saved-nomatch"), false);
      return;
    }

    const query = fold(state.savedFilter).trim();
    const items = query
      ? state.savedCharts.filter((item) => fold(item.name).indexOf(query) !== -1)
      : state.savedCharts;
    renderSavedList(items);
    // "Nothing matches your search" and "you have saved nothing" are different facts, so they get
    // different lines rather than one ambiguous empty list.
    show($("fru-saved-nomatch"), items.length === 0);
  }

  function renderSavedList(items) {
    const host = $("fru-saved-list");
    host.textContent = "";
    items.forEach((item) => {
      const li = el("li", "fru-saved-item");

      const meta = el("div", "fru-saved-meta");
      meta.appendChild(el("span", "fru-saved-name", item.name || "—"));
      const when = savedDate(item.createdAt);
      if (when) meta.appendChild(el("span", "fru-saved-date", when));
      li.appendChild(meta);

      const actions = el("div", "fru-saved-actions");
      const open = el("button", "fru-btn fru-btn-primary fru-btn-sm", "Mở");
      open.type = "button";
      open.addEventListener("click", () => openSavedProfile(item.id));
      actions.appendChild(open);

      const rename = el("button", "fru-btn fru-btn-sm", "Đổi tên");
      rename.type = "button";
      rename.addEventListener("click", () => renameSavedProfile(item.id, item.name));
      actions.appendChild(rename);

      const remove = el("button", "fru-btn fru-btn-sm", "Xoá");
      remove.type = "button";
      remove.addEventListener("click", () => deleteSavedProfile(item.id));
      actions.appendChild(remove);

      li.appendChild(actions);
      host.appendChild(li);
    });
  }

  async function loadSavedList() {
    if (!state.saveEnabled || !state.authed) {
      state.savedCharts = [];
      state.compareTargets = [];
      renderSaved();
      updateMatchUI();
      return;
    }
    try {
      const res = await request("GET", "/saved?lang=vi");
      state.savedCharts = (res.ok && res.data.charts) ? res.data.charts : [];
      status($("fru-saved-status"),
             res.ok ? "" : (res.data.message || "Chưa tải được danh sách hồ sơ."), true);
    } catch (err) {
      state.savedCharts = [];
      status($("fru-saved-status"), "Chưa tải được danh sách hồ sơ.", true);
    }
    renderSaved();
    // The compare picker is the same set of charts seen through a different endpoint (it carries
    // birth year and gender, to tell two similarly named profiles apart). Refreshing it here means
    // every path that changes the list — save, rename, delete, back to the doorway — keeps the
    // picker true without any of them having to know the comparison exists.
    await loadMatchTargets();
    updateMatchUI();
  }

  /**
   * Open a saved profile.
   *
   * The stored chart is re-cast from its birth data rather than replayed, so a profile saved months
   * ago is read under the *current* engine instead of the snapshot taken when it was saved. Casting
   * is pure, server-side and normally sub-second; if it fails for any reason the stored snapshot is
   * used, so a saved profile still opens when the cast call does not answer. Replaying a stale
   * snapshot silently would serve a current interpretation of old figures with nothing saying so.
   */
  async function openSavedProfile(id) {
    screen("loading");
    // Opening a profile is three calls, not one, and §57 applies to it exactly as it applies to a
    // cast: a wait with no visible movement reads as a hang. The steps are worth naming separately
    // because they say something true — the chart is being cast *again* rather than replayed.
    const steps = makeSteps($("fru-loading-steps"));
    steps.add("profile", "Mở hồ sơ đã lưu");
    steps.add("chart", "Lập lại lá số từ ngày sinh đã lưu");
    steps.add("reading", "Dựng bản đọc");
    const total = 3 + addSectionSteps(steps);
    steps.count(0, total);
    stepRunning(steps, "profile");

    let res;
    try {
      res = await request("GET", "/saved/" + encodeURIComponent(id) + "?lang=vi");
    } catch (err) {
      stepFailed(steps, "profile");
      fail("Chưa mở được hồ sơ này.");
      return;
    }
    if (!res.ok || !res.data.birth || !res.data.chart) {
      stepFailed(steps, "profile");
      fail(res.data.message || "Chưa mở được hồ sơ này.");
      return;
    }
    stepDone(steps, "profile");
    steps.count(1, total);

    const birth = res.data.birth;
    // A profile saved before this layout existed may carry no viewing year; this year is the right
    // answer then, and it never overrides a stored one.
    if (!birth.viewYear) birth.viewYear = new Date().getFullYear();

    let chart = res.data.chart;
    stepRunning(steps, "chart");
    try {
      const recast = await postJSON("/chart", birth);
      chart = (recast && recast.chart) || chart;
      stepDone(steps, "chart");
    } catch (err) {
      // The saved snapshot is a real answer, not a failure — say so rather than showing a cross
      // against a step the reader still got the result of.
      stepDone(steps, "chart", "Dùng lá số đã lưu (không lập lại được)");
    }
    steps.count(2, total);

    state.chart = chart;
    state.birth = birth;
    state.viewYear = birth.viewYear;
    state.savedId = id;
    state.savedName = res.data.name || "";
    fillForm(birth);

    try {
      stepRunning(steps, "reading");
      const build = beginBuildSteps(steps, 2, total);
      let payload;
      try {
        payload = await loadOverview(chart, birth.viewYear, false, build.onStage);
      } catch (error) {
        build.fail();
        throw error;
      }
      build.finish();
      stepDone(steps, "reading");
      steps.count(3, total);
      renderReading(payload, steps, 3, total);
    } catch (error) {
      stepFailed(steps, "reading");
      fail(error.message);
    }
  }

  async function deleteSavedProfile(id) {
    let ok = true;
    try { ok = window.confirm("Xoá hồ sơ này?"); } catch (err) { ok = true; }
    if (!ok) return;
    let res;
    try {
      res = await request("DELETE", "/saved/" + encodeURIComponent(id) + "?lang=vi");
    } catch (err) {
      status(activeStatus(), "Chưa xoá được hồ sơ.", true);
      return;
    }
    if (!res.ok) {
      status(activeStatus(), res.data.message || "Chưa xoá được hồ sơ.", true);
      return;
    }
    if (id === state.savedId) {
      // The reading on screen is no longer a saved profile — it is an unsaved chart again.
      state.savedId = null;
      state.savedName = "";
      updateSaveUI();
    }
    await loadSavedList();
    status(activeStatus(), "Đã xoá hồ sơ.", false);
  }

  async function renameSavedProfile(id, current) {
    let next = null;
    try { next = window.prompt("Tên mới cho hồ sơ này:", current || ""); } catch (err) { next = null; }
    if (next === null) return;                      // cancelled
    next = String(next).trim();
    if (!next || next === (current || "")) return;  // empty or unchanged: nothing to do
    let res;
    try {
      res = await request("PATCH", "/saved/" + encodeURIComponent(id), { name: next, lang: "vi" });
    } catch (err) {
      status(activeStatus(), "Chưa đổi được tên hồ sơ.", true);
      return;
    }
    if (!res.ok) {
      status(activeStatus(), res.data.message || "Chưa đổi được tên hồ sơ.", true);
      return;
    }
    if (id === state.savedId) {
      state.savedName = next;
      updateSaveUI();
    }
    await loadSavedList();
    status(activeStatus(), "Đã đổi tên hồ sơ.", false);
  }

  /** The save block on the reading screen: hidden, sign-in, name form, or the saved profile. */
  function updateSaveUI() {
    if (!$("fru-save")) return;
    const haveChart = !!(state.chart && state.birth);
    show($("fru-save"), state.saveEnabled && haveChart);
    if (!state.saveEnabled || !haveChart) return;
    const isSaved = !!(state.authed && state.savedId);
    show($("fru-save-signin"), !state.authed);
    show($("fru-save-form"), state.authed && !isSaved);
    show($("fru-save-current"), isSaved);
    $("fru-save-title").textContent = isSaved ? "Hồ sơ của lá số này" : "Lưu hồ sơ";
    if (isSaved) $("fru-save-current-name").textContent = state.savedName || "";
    if (!isSaved) status($("fru-save-status"), "");
  }

  async function saveCurrentProfile(event) {
    if (event) event.preventDefault();
    if (!state.chart || !state.birth) return;
    const field = $("fru-save-name");
    const name = (field.value || "").trim();
    if (!name) {
      status($("fru-save-status"), "Hãy đặt tên cho hồ sơ.", true);
      if (field.focus) field.focus();
      return;
    }
    $("fru-save-btn").disabled = true;
    status($("fru-save-status"), "Đang lưu…", false);
    let res;
    try {
      res = await request("POST", "/saved",
                          { name, birth: state.birth, chart: state.chart, lang: "vi" });
    } catch (err) {
      $("fru-save-btn").disabled = false;
      status($("fru-save-status"), "Chưa lưu được hồ sơ.", true);
      return;
    }
    $("fru-save-btn").disabled = false;
    if (!res.ok) {
      status($("fru-save-status"), res.data.message || "Chưa lưu được hồ sơ.", true);
      return;
    }
    field.value = "";
    state.savedId = res.data.id || null;
    state.savedName = name;
    updateSaveUI();
    status($("fru-save-status"), "Đã lưu hồ sơ.", false);
    loadSavedList();
  }

  /**
   * Stash the chart on screen, then break out of the home launcher's iframe to Google.
   *
   * Both halves matter: sign-in reloads this page, so without the stash the reader returns to an
   * empty form and must cast the same chart again before they can save it; and Google's sign-in page
   * refuses to render in a frame, so a navigation that stays in the iframe simply fails.
   */
  function signInToSave(event) {
    if (event) event.preventDefault();
    if (state.birth) {
      try {
        window.localStorage.setItem(PENDING_KEY, JSON.stringify({
          birth: state.birth,
          name: $("fru-save-name") ? $("fru-save-name").value : "",
        }));
      } catch (err) { /* a full or disabled store must not block signing in */ }
    }
    const url = "/auth/login?next=" + encodeURIComponent("/fate_reader/");
    try { window.top.location.href = url; } catch (err) { window.location.href = url; }
  }

  /** After sign-in, re-open the chart the reader was about to save and prefill its name. */
  function restorePending() {
    if (!state.authed) return false;
    let raw = null;
    try { raw = window.localStorage.getItem(PENDING_KEY); } catch (err) { raw = null; }
    if (!raw) return false;
    try { window.localStorage.removeItem(PENDING_KEY); } catch (err) { /* ignore */ }
    let pending = null;
    try { pending = JSON.parse(raw); } catch (err) { return false; }
    if (!pending || !pending.birth) return false;
    fillForm(pending.birth);
    if (pending.name && $("fru-save-name")) $("fru-save-name").value = pending.name;
    cast(pending.birth);
    return true;
  }

  function fillForm(birth) {
    if (!birth) return;
    const set = (id, value) => { if (value !== undefined && value !== null) $(id).value = value; };
    set("fru-day", birth.day);
    set("fru-month", birth.month);
    set("fru-year", birth.year);
    set("fru-hour", birth.hour);
    // A profile saved before the minute existed has no `minute`, so it must land on 00 rather than
    // keep whatever the previous chart left in the select — a stale 30 here would silently change
    // the birth time of a chart the reader only opened.
    set("fru-minute", birth.minute || 0);
    set("fru-view-year", birth.viewYear);
    if (birth.gender) $("fru-gender").value = birth.gender;
  }

  /** Learn whether saving is possible here, and whether this visitor is signed in. */
  async function bootAccount() {
    let cfg = null;
    try {
      cfg = await (await fetch(BASE + "/config", { credentials: "same-origin" })).json();
      state.saveEnabled = !!(cfg && cfg.save);
    } catch (err) {
      state.saveEnabled = false;
    }
    // One /config call, four readers: saving, the export capability, the checklist's section plan
    // and the reading store's deploy version. Each keeps its own fetch as a fallback, and none of
    // them makes a second request here.
    //
    // The store is settled *before* any reading is asked for, which is the whole point: until it
    // knows which deploy it is on it cannot safely read a stored entry, so learning the version
    // only from the first reading's payload would mean the first visit of every page load paid full
    // price. `loadOverview` still corrects it from the payload, for a `/config` that did not answer.
    storePrune(((cfg || {}).readingStructure || {}).logicVersion || "");
    await loadCapabilities(cfg);
    await loadSectionPlan(cfg);
    if (state.saveEnabled) {
      try {
        const me = await (await fetch("/auth/me", { credentials: "same-origin" })).json();
        state.authed = !!(me && me.authenticated);
      } catch (err) {
        state.authed = false;
      }
    }
    renderSaved();
    updateSaveUI();
    await loadSavedList();
    restorePending();
  }

  // --- level 2: one node, fetched once ------------------------------------------------------------

  /**
   * One node, fetched once per visit and remembered across visits.
   *
   * Three layers, in order: `state.nodes` (this visit), the reading store (previous visits, dropped
   * automatically when a deploy changes the logic — see `storePrune`), then the server.
   *
   * `refresh` is the "Làm mới" button. It skips both caches *and* tells the server to rebuild, so
   * the reader gets a genuinely regenerated reading rather than the same bytes from one layer down —
   * which is the only thing that would make the button worth having.
   */
  function loadNode(nodeId, refresh) {
    if (!refresh) {
      if (state.nodes.has(nodeId)) return Promise.resolve(state.nodes.get(nodeId));
      if (state.pending.has(nodeId)) return state.pending.get(nodeId);
      const stored = storeGet("node", `${state.readingId}:${nodeId}`);
      if (stored) {
        state.nodes.set(nodeId, stored);
        return Promise.resolve(stored);
      }
    }
    const promise = postJSON("/user-reading/v2/section", {
      chart: state.chart,
      year: state.viewYear,
      nodeId,
      readingId: state.readingId,
      refresh: !!refresh,
    }).then((payload) => {
      state.nodes.set(nodeId, payload);
      state.pending.delete(nodeId);
      storeSet("node", `${state.readingId}:${nodeId}`, payload);
      return payload;
    }).catch((error) => {
      state.pending.delete(nodeId);
      throw error;
    });
    if (!refresh) state.pending.set(nodeId, promise);
    return promise;
  }

  /**
   * Run one named piece of work into `host`, behind the same checklist the load screen uses.
   *
   * Every "Xem luận giải chi tiết", đại vận tick, palace/Bát Tự disclosure and technical basis was a
   * bare "Đang tải…" — the single spinner again, one level down, and the worst place for it: several
   * cards can be open at once, so an unnamed wait does not even say *which* of them is still
   * working. Naming the entry after the card is the whole fix.
   *
   * `render` is called only after the step is marked done, so the one state a reader can catch
   * mid-blink says the right thing — this was the only entry in the V1 checklist that used to go
   * from "being fetched" straight to gone without ever recording that it had finished.
   *
   * A failure marks that entry and offers its own retry rather than replacing the list with a dead
   * sentence: one card's detail failing must not read like the reading failing.
   *
   * A `409` is the one failure that is not about this card at all: the overview on screen was built
   * from a different semantic snapshot than the one the server holds now, so *every* detail on the
   * page is refused, not just this one. Retrying the same call cannot help, which is why there is no
   * retry button — but neither could the advice that used to stand in for one. "Hãy lập lại lá số"
   * was unactionable: the browser's store is keyed on birth data, so recasting handed back the very
   * overview that was causing the 409, forever. `recoverStaleReading` is the button that sentence
   * was pretending to be — it throws the stale reading away and rebuilds from the server.
   */
  function loadNamed(host, label, run, render, failText) {
    const steps = makeSteps(host);
    steps.add("node", label);
    stepRunning(steps, "node");
    return run().then((payload) => {
      stepDone(steps, "node");
      render(payload, steps);
      return true;
    }).catch(async (error) => {
      if (error && error.status === 409) {
        // Repaints the whole reading on success, which detaches `host` — so nothing may be rendered
        // into it afterwards. That is the point: a detail may never be shown beside an overview
        // built from a different snapshot (§23), so the overview has to go first.
        const healed = await recoverStaleReading();
        if (healed) return false;
      }
      stepFailed(steps, "node");
      steps.note(failText(error));
      if (error && error.status !== 409) {
        const retry = el("button", "fru-btn fru-btn-sm fru-steps-retry", "Thử lại phần này");
        retry.type = "button";
        retry.addEventListener("click", () => loadNamed(host, label, run, render, failText));
        steps.el.appendChild(retry);
      }
      return false;
    });
  }

  /**
   * Throw away a reading the server no longer recognises, rebuild it, and put it on screen.
   *
   * A `409 stale_reading` means the `readingId` this page is holding is not the one the server now
   * builds for this chart. Ordinarily that cannot happen — the store is keyed on a digest of every
   * module that decides either what a reading says *or* what its `readingId` is
   * (`reading_v2.CACHE_KEY_MODULES`), so a deploy that can move the id orphans every stored reading.
   * It is still reachable in one case the key cannot cover: a deploy landing between the overview
   * call and a section call, minutes apart, in one visit.
   *
   * Rare is not the same as recoverable, and before this the reader had no way out at all. So:
   * purge, rebuild with `refresh` (no cache anywhere may answer with the thing being replaced), and
   * re-render. `renderReading` resets `state.readingId` and every node map, so the page ends up
   * wholly consistent rather than a fresh detail beside a stale overview.
   *
   * Returns false when it could not help — the rebuild failed, or came back with the same id, which
   * means the mismatch was never staleness and the reader should see the real error instead of a
   * silent no-op. One recovery at a time, and never a second for the same id, so a server that
   * answers 409 unconditionally cannot become a rebuild loop.
   */
  let recovering = null;
  let recoveredFrom = "";

  function recoverStaleReading() {
    if (recovering) return recovering;
    const staleId = state.readingId;
    const chart = state.chart;
    const year = state.viewYear;
    if (!staleId || !chart || staleId === recoveredFrom) return Promise.resolve(false);
    recoveredFrom = staleId;
    recovering = (async () => {
      try {
        storeDropReading(staleId, chart, year);
        const fresh = await loadOverview(chart, year, true, null);
        if (!fresh || !fresh.readingId || fresh.readingId === staleId) return false;
        renderReading(fresh);
        const parts = $("frv2-parts");
        if (parts) {
          const note = el("p", "frv2-status",
            "Bản đọc đã được cập nhật theo lá số mới nhất. Hãy mở lại phần bạn vừa chọn.");
          parts.insertBefore(note, parts.firstChild);
        }
        return true;
      } catch (err) {
        return false;
      }
    })();
    const done = recovering;
    done.then(() => { recovering = null; }, () => { recovering = null; });
    return done;
  }

  /** What to call a node in a checklist entry: what it is, never how it is fetched (§57). */
  function nodeLabel(fallbackTitle, cardEl) {
    if (fallbackTitle) return fallbackTitle;
    const title = cardEl && cardEl.querySelector(".frv2-card-title, .frv2-palace-title");
    return (title && title.textContent) || "mục này";
  }

  function nodeFailText(error) {
    // Only reached when `recoverStaleReading` has already tried and could not help, so the advice
    // has to be something that is actually left to do. It used to say "hãy lập lại lá số", which
    // could not work: recasting re-read the same stored overview. The store has been purged by the
    // time this is shown, so a reload genuinely rebuilds from the server.
    return error && error.status === 409
      ? "Bản đọc đã thay đổi và không tự cập nhật được. Hãy tải lại trang."
      : "Không tải được phần này.";
  }

  // --- rendering ---------------------------------------------------------------------------------

  function renderKhoi0(khoi0) {
    const host = $("frv2-khoi0-body");
    host.textContent = "";

    const birth = khoi0.birth || {};
    const b = el("section", "frv2-block");
    b.appendChild(el("h3", "frv2-sub", `${birth.number} ${birth.title}`));
    const facts = el("dl", "frv2-facts");
    [
      ["Giới tính", birth.genderLabel],
      // Both calendars, each on its own row. One "Ngày sinh" row carrying both ran them together
      // into a single string a reader has to parse; two labelled rows say which is which.
      ["Ngày sinh (dương lịch)", birth.solarDate],
      ["Ngày sinh (âm lịch)", birth.lunarDate],
      // Only when the two above are unavailable — an older payload, or a lunar date whose solar
      // date could not be recovered. Never both, or the dates appear twice.
      ["Ngày sinh", (birth.solarDate || birth.lunarDate) ? "" : birth.birthLine],
      ["Giờ sinh", hourText(birth.hourLine)],
      ["Năm đang xem", birth.viewingYearLabel],
    ].forEach(([label, value]) => {
      if (!value) return;
      facts.appendChild(el("dt", null, label));
      facts.appendChild(el("dd", null, value));
    });
    b.appendChild(facts);
    if (birth.confidenceNote) b.appendChild(el("p", "frv2-note", birth.confidenceNote));
    host.appendChild(b);

    const configuration = khoi0.configuration || {};
    if (configuration.steps && configuration.steps.length) {
      const a = el("section", "frv2-block");
      a.appendChild(el("h3", "frv2-sub", `${configuration.number} ${configuration.title}`));
      if (configuration.summary) a.appendChild(el("p", "frv2-note", configuration.summary));
      const steps = el("dl", "frv2-facts");
      configuration.steps.forEach((step) => {
        steps.appendChild(el("dt", null, step.label));
        steps.appendChild(el("dd", null, step.value));
      });
      a.appendChild(steps);
      host.appendChild(a);
    }

    const structure = khoi0.structure || {};
    const s = el("section", "frv2-block");
    s.appendChild(el("h3", "frv2-sub", `${structure.number} ${structure.title}`));
    const rows = el("dl", "frv2-facts");
    (structure.rows || []).forEach((row) => {
      rows.appendChild(el("dt", null, row.label));
      rows.appendChild(el("dd", null, row.value));
    });
    s.appendChild(rows);
    host.appendChild(s);

    const chart = khoi0.chart || {};
    const c = el("section", "frv2-block");
    const summary = el("details", "frv2-chart");
    summary.appendChild(el("summary", "frv2-chart-open",
      `${chart.number} ${chart.title}`));
    // The board is the presentation a Vietnamese reader expects; the flat list stays as the
    // fallback for a payload built before `board` existed, so an old cached reading still renders.
    summary.appendChild(chart.board ? renderBoard(chart.board) : renderPalaceList(chart.palaces));
    c.appendChild(summary);
    host.appendChild(c);
  }

  function renderPalaceList(palaces) {
    const grid = el("div", "frv2-grid");
    (palaces || []).forEach((palace) => {
      const cell = el("div", "frv2-cell" + (palace.isMenh ? " is-menh" : ""));
      cell.appendChild(el("p", "frv2-cell-name", palace.name));
      cell.appendChild(el("p", "frv2-cell-branch", `${palace.can} ${palace.branch}`));
      if ((palace.mainStars || []).length) {
        cell.appendChild(el("p", "frv2-cell-main", palace.mainStars.join(", ")));
      }
      if ((palace.supportStars || []).length) {
        cell.appendChild(el("p", "frv2-cell-support", palace.supportStars.join(", ")));
      }
      grid.appendChild(cell);
    });
    return grid;
  }

  /**
   * §0.3 — the twelve palaces as a **lá số**, in the conventional layout.
   *
   * The form is the content here. A lá số is read spatially: the cell opposite Mệnh is its xung
   * chiếu and the two at 120° are its tam hợp, so a list of twelve boxes silently removes every
   * relationship a reader would check the reading against. The grid is 4×4 with the middle four
   * cells given over to the thiên bàn, and each cell is placed by its *branch* — never by its
   * palace order — which is what makes those geometries true.
   *
   * Nothing is composed here. Every string, every position, every colour and which of a cung's two
   * columns a star stands in comes from `khoi0.chart.board`, which `fate_reader/board.py` built
   * from what the engine published and from the stored star catalogue.
   *
   * The board keeps its printed proportions and scrolls rather than reflowing. Reflowing it into
   * one column on a phone would produce exactly the list this replaced, and pinch-zoom is disabled
   * platform-wide, so a shrunk-to-fit board would be unreadable with no way to enlarge it.
   */
  function renderBoard(board) {
    const wrap = el("div", "frv2-board-wrap");
    const grid = el("div", "frv2-board");

    (board.cells || []).forEach((cell) => {
      const box = el("div", "frv2-pal"
        + (cell.isMenh ? " is-menh" : "")
        + (cell.isThan ? " is-than" : ""));
      box.style.gridRow = String(cell.row);
      box.style.gridColumn = String(cell.column);

      const head = el("div", "frv2-pal-head");
      head.appendChild(el("span", "frv2-pal-canchi", cell.canChi));
      // The palace name is coloured by the cung's own ngũ hành, on the same scale as the star
      // names and the element label below it. A reader of a lá số weighs a cung by its element
      // before anything else — sinh/khắc against bản mệnh is the first question asked of Nô Bộc,
      // Quan Lộc or Điền Trạch — and while the board did print that element, it printed it as a
      // two-character label in the dimmed sub-line, so the fact had to be looked up per cell. The
      // name itself carrying the colour makes the ring's elements readable at a glance.
      const nameEl = el("span", "frv2-pal-name"
        + (cell.elementName ? ` frv2-el-${elementClass(cell.elementName)}` : ""), cell.name);
      // Same courtesy the star names get: the reason for the colour, spelled out, so nobody has to
      // infer an element from a hue.
      if (cell.elementName) nameEl.title = `${cell.name} — ngũ hành cung: ${cell.elementName}`;
      head.appendChild(nameEl);
      if (cell.startAge !== null && cell.startAge !== undefined) {
        head.appendChild(el("span", "frv2-pal-age", String(cell.startAge)));
      }
      box.appendChild(head);

      const sub = el("div", "frv2-pal-sub");
      // The cung's own ngũ hành, coloured by it — the same colour scale the star names use, so
      // "cung Mệnh is Thủy" is legible at a glance instead of being a two-character label.
      sub.appendChild(el("span", "frv2-pal-el"
        + (cell.elementName ? ` frv2-el-${elementClass(cell.elementName)}` : ""), cell.element));
      // Thân is a second reading position, not a thirteenth palace, so it is marked beside the
      // palace rather than folded into its name — where it pushed the đại vận age off the cell.
      if (cell.isThan) sub.appendChild(el("span", "frv2-pal-than", "THÂN"));
      sub.appendChild(el("span", "frv2-pal-ord", cell.ordinalLabel));
      box.appendChild(sub);

      // Chính tinh, in caps with their brightness — the line a reader looks at first.
      if ((cell.mainStars || []).length) {
        const main = el("p", "frv2-pal-main");
        cell.mainStars.forEach((star) => {
          const span = el("span", "frv2-star frv2-star-main"
            + (star.element ? ` frv2-el-${elementClass(star.element)}` : ""));
          span.textContent = star.brightCode ? `${star.name} (${star.brightCode})` : star.name;
          main.appendChild(span);
        });
        box.appendChild(main);
      } else if (cell.voChinhDieu) {
        // A palace with no chính tinh says so, rather than showing a blank line the reader has to
        // interpret. Where the stars are borrowed from is the next thing they would ask.
        box.appendChild(el("p", "frv2-pal-vcd", cell.borrowedFrom
          ? `Vô chính diệu · mượn ${cell.borrowedFrom}`
          : "Vô chính diệu"));
      }

      // The rest of the cung in two columns — cát on the left, hung on the right — because that is
      // how a chart is set and how it is scanned: a reader counts the right-hand column to weigh a
      // palace. Both are drawn even when empty, so the split is a fixed geometry rather than
      // something that shifts sideways when a cung happens to hold no malefic.
      const good = cell.goodStars || [];
      const bad = cell.badStars || [];
      if (good.length || bad.length) {
        const cols = el("div", "frv2-pal-cols");
        cols.appendChild(starColumn("frv2-pal-col-good", good));
        cols.appendChild(starColumn("frv2-pal-col-bad", bad));
        box.appendChild(cols);
      }

      (cell.marks || []).forEach((mark) => box.appendChild(el("span", "frv2-pal-mark", mark)));

      // The foot strip: this cell's đại vận palace, its vòng Tràng Sinh position, its lưu niên
      // palace. Absent labels are left out rather than drawn empty.
      const foot = el("div", "frv2-pal-foot");
      foot.appendChild(el("span", "frv2-pal-dv", cell.daiVanLabel || ""));
      foot.appendChild(el("span", "frv2-pal-cycle", cell.cycleLabel || ""));
      foot.appendChild(el("span", "frv2-pal-ln", cell.luuNienLabel || ""));
      box.appendChild(foot);

      grid.appendChild(box);
    });

    // The thiên bàn: the four middle cells, as one panel.
    const centre = board.centre || {};
    const mid = el("div", "frv2-board-mid");
    mid.appendChild(el("h4", "frv2-board-title", centre.title || "Lá số Tử Vi"));
    const dl = el("dl", "frv2-board-facts");
    (centre.rows || []).forEach((row) => {
      dl.appendChild(el("dt", null, row.label));
      dl.appendChild(el("dd", null, row.value));
    });
    mid.appendChild(dl);
    grid.appendChild(mid);

    wrap.appendChild(grid);

    const legend = board.legend || {};
    const key = el("div", "frv2-board-legend");
    (legend.brightness || []).forEach((entry) => {
      const item = el("span", "frv2-legend-item");
      item.appendChild(el("b", null, entry.code + ":"));
      item.appendChild(document.createTextNode(entry.label));
      key.appendChild(item);
    });
    (legend.elements || []).forEach((name) => {
      const item = el("span", "frv2-legend-item");
      item.appendChild(el("i", `frv2-swatch frv2-el-${elementClass(name)}`));
      item.appendChild(document.createTextNode(name));
      key.appendChild(item);
    });
    // Which column is which. Without it the split is a layout a reader has to reverse-engineer,
    // and getting it backwards inverts every cung on the board.
    (legend.columns || []).forEach((entry) => {
      const item = el("span", `frv2-legend-item frv2-legend-col-${entry.side}`);
      item.appendChild(el("i", "frv2-swatch frv2-swatch-col"));
      item.appendChild(document.createTextNode(entry.label));
      key.appendChild(item);
    });
    wrap.appendChild(key);
    if (legend.note) wrap.appendChild(el("p", "frv2-note frv2-board-note", legend.note));
    return wrap;
  }

  /**
   * One column of a cung's stars, drawn as stacked lines rather than a wrapped run.
   *
   * A wrapped run would let a long name from the left column push into the space the right one
   * occupies, and the two columns *are* the meaning here — a name that drifts across the middle
   * says the opposite of what it should. One name per line keeps the sides honest, and matches how
   * a printed lá số sets a cung.
   */
  function starColumn(className, stars) {
    const col = el("div", `frv2-pal-col ${className}`);
    (stars || []).forEach((star) => {
      const span = el("span", "frv2-star"
        + (star.element ? ` frv2-el-${elementClass(star.element)}` : ""), star.name);
      // The element and the nature are the reason for the colour and the side; a reader who wants
      // to check either should not have to guess from a hue.
      const parts = [star.element, star.nature].filter(Boolean);
      if (parts.length) span.title = `${star.name} — ${parts.join(", ")}`;
      col.appendChild(span);
    });
    return col;
  }

  /** Element name -> class suffix. Ascii, because the diacritics are not selector-safe. */
  function elementClass(name) {
    return { "Kim": "kim", "Mộc": "moc", "Thủy": "thuy", "Hỏa": "hoa", "Thổ": "tho" }[name] || "na";
  }

  // A body that carries an ordered `blocks` list renders *that*, and its flat keys are ignored.
  // The palace drill-down is the one body whose sections do different jobs — cơ chế nền, what
  // reinforces it, what pulls against it, how it expresses — and the six fixed keys below can only
  // draw those as one undifferentiated block. The flat keys are still sent, because the PDF, the
  // review packages and the layout audit read them; drawing both would simply show every sentence
  // twice.
  function renderOrderedBlocks(blocks) {
    const wrap = el("div", "frv2-deep");
    (blocks || []).forEach((block) => {
      const items = (block || {}).items || [];
      if (!items.length) return;
      if (block.title) wrap.appendChild(el("h4", "frv2-deep-title", block.title));
      if (block.kind === "list") {
        wrap.appendChild(list("frv2-list", items));
      } else {
        items.forEach((text) => wrap.appendChild(el("p", "frv2-p", text)));
      }
    });
    return wrap;
  }

  function renderDeepBody(body) {
    if (((body || {}).blocks || []).length) return renderOrderedBlocks(body.blocks);
    const wrap = el("div", "frv2-deep");
    const blocks = [
      ["luanGiaiTitle", "luanGiai"],
      // The synthesis block reads as prose, like luanGiai — it is paragraphs of mechanism and
      // tension, not a list of traits, and rendering it as bullets would undo exactly the
      // "endless bullet lists" the content brief rejects.
      ["chieuSauTitle", "chieuSau"],
      ["matThuanTitle", "matThuan"],
      ["diemCanLuuYTitle", "diemCanLuuY"],
      ["thucHanhTitle", "thucHanh"],
      ["noiGonTitle", "noiGon"],
    ];
    blocks.forEach(([titleKey, itemsKey]) => {
      const items = (body || {})[itemsKey] || [];
      if (!items.length) return;
      wrap.appendChild(el("h4", "frv2-deep-title", body[titleKey]));
      if (itemsKey === "luanGiai" || itemsKey === "chieuSau") {
        items.forEach((text) => wrap.appendChild(el("p", "frv2-p", text)));
      } else {
        wrap.appendChild(list("frv2-list", items));
      }
    });
    const bazi = (body || {}).bazi || {};
    if (bazi.note || (bazi.lines || []).length) {
      wrap.appendChild(el("h4", "frv2-deep-title", bazi.title));
      if (bazi.note) wrap.appendChild(el("p", "frv2-p", bazi.note));
      if ((bazi.lines || []).length) wrap.appendChild(list("frv2-list", bazi.lines));
    }
    if ((body || {}).statusNote) {
      wrap.appendChild(el("p", "frv2-status", body.statusNote));
    }
    return wrap;
  }

  function renderPalaceNode(payload) {
    const wrap = el("div", "frv2-palace");
    wrap.appendChild(el("h4", "frv2-palace-title", payload.title));
    if (payload.about) wrap.appendChild(el("p", "frv2-note", payload.about));
    const ordered = (((payload || {}).body || {}).blocks || []).length > 0;
    wrap.appendChild(renderDeepBody(payload.body));
    // A palace drill-down is given the half of the axis's tension that *this* palace produces, and
    // until now the server built that block and nothing ever drew it — so the one thing §29 asks a
    // drill-down for beyond its own reading, the local mechanism under the axis conclusion, was
    // invisible on every chart. Rendered here exactly as every other node kind renders it.
    //
    // When the body is ordered, both of these have already been folded into it — the tension into
    // "Mâu thuẫn chính" and the conditions into "Cơ sở luận giải" — so drawing them again would
    // give the reader the same lines under a second heading a few pixels lower.
    if (!ordered && (payload.tensions || []).length) {
      wrap.appendChild(el("h4", "frv2-deep-title", payload.tensionsTitle));
      wrap.appendChild(list("frv2-list", payload.tensions));
    }
    if (!ordered && (payload.conditions || []).length) {
      wrap.appendChild(list("frv2-list frv2-conditions", payload.conditions));
    }
    return wrap;
  }

  function renderBaziNode(payload) {
    const wrap = el("div", "frv2-bazi-detail");
    (payload.blocks || []).forEach((block) => {
      wrap.appendChild(el("h4", "frv2-deep-title", block.title));
      if (block.eyebrow) wrap.appendChild(el("p", "frv2-note", block.eyebrow));
      wrap.appendChild(renderDeepBody(block.deep));
    });
    if ((payload.comparisons || []).length) {
      wrap.appendChild(el("h4", "frv2-deep-title", payload.comparisonTitle));
      (payload.comparisons || []).forEach((row) => {
        const item = el("div", "frv2-compare");
        const badge = el("span", "frv2-badge", row.badge);
        item.appendChild(badge);
        item.appendChild(el("p", "frv2-p", row.explanation));
        if ((row.baziLines || []).length) item.appendChild(list("frv2-list", row.baziLines));
        wrap.appendChild(item);
      });
    }
    if (payload.note) wrap.appendChild(el("p", "frv2-status", payload.note));
    return wrap;
  }

  function renderConfiguration(configuration) {
    if (!configuration || !(configuration.steps || []).length) return null;
    const block = el("section", "frv2-block");
    block.appendChild(el("h4", "frv2-deep-title",
      `${configuration.number} ${configuration.title}`));
    if (configuration.summary) block.appendChild(el("p", "frv2-note", configuration.summary));
    const steps = el("dl", "frv2-facts");
    configuration.steps.forEach((step) => {
      steps.appendChild(el("dt", null, step.label));
      steps.appendChild(el("dd", null, step.value));
    });
    block.appendChild(steps);
    return block;
  }

  /**
   * "Làm mới" — rebuild this section's reading, ignoring every cache between here and the engine.
   *
   * One control, added by `renderNode`, so it appears on every section that has a reading rather
   * than on whichever ones somebody remembered to wire it into. It is the escape hatch the store
   * above needs: caching is only comfortable when the reader can always overrule it.
   */
  function refreshControl(nodeId, host, card) {
    const wrap = el("div", "frv2-refresh");
    const button = el("button", "frv2-refresh-btn", "↻ Làm mới");
    button.type = "button";
    button.title = "Tạo lại luận giải mới, không dùng bản đã lưu";
    button.addEventListener("click", async () => {
      button.disabled = true;
      const previous = button.textContent;
      button.textContent = "Đang tạo lại…";
      try {
        const payload = await loadNode(nodeId, true);
        renderNode(payload, host, card);
      } catch (error) {
        // Same 409 as every other node path, and the same escape from it. On success the reading is
        // repainted and `wrap` is detached, so there is nothing left to re-enable or to write to.
        if (error && error.status === 409 && await recoverStaleReading()) return;
        button.disabled = false;
        button.textContent = previous;
        const note = el("p", "frv2-status", nodeFailText(error));
        wrap.appendChild(note);
      }
    });
    wrap.appendChild(button);
    return wrap;
  }

  function renderNode(payload, host, card) {
    host.textContent = "";
    const nodeId = payload && payload.nodeId;
    // Appended after the content in every branch, so "làm mới" sits at the end of the reading it
    // regenerates rather than above it competing with the heading.
    const withRefresh = (node) => {
      if (node) host.appendChild(node);
      if (nodeId) host.appendChild(refreshControl(nodeId, host, card));
    };
    if (payload.kind === "palace") { withRefresh(renderPalaceNode(payload)); return; }
    if (payload.kind === "bazi") { withRefresh(renderBaziNode(payload)); return; }

    // §19/§30 — the period's own argument goes *above* the reading, because the reading is the
    // natal evidence it was argued from. A đại vận node opened on paragraphs about the person and
    // left the reader to work out what the decade had to do with them; this is the sentence that
    // answers that, so it cannot sit under three screens of support.
    if ((payload.projection || []).length) {
      host.appendChild(el("h4", "frv2-deep-title", payload.projectionTitle));
      host.appendChild(list("frv2-list frv2-projection", payload.projection));
    }
    // The same, one layer down: where this year sits inside the đại vận it belongs to.
    if ((payload.yearLayer || []).length) {
      host.appendChild(el("h4", "frv2-deep-title", payload.yearLayerTitle));
      host.appendChild(list("frv2-list frv2-projection", payload.yearLayer));
    }

    host.appendChild(renderDeepBody(payload.body));
    const configuration = renderConfiguration(payload.configuration);
    if (configuration) host.appendChild(configuration);

    // §2.x's one line of architecture context — where this axis's palaces sit in the frame 1.4
    // described. The server has built this since the architecture read model existed and nothing
    // ever drew it, so the seam was real and the reader saw none of it. It sits directly under the
    // reading because it frames what was just read; it is one clause and it is never 1.4's content.
    if (payload.architectureContext) {
      host.appendChild(el("h4", "frv2-deep-title", payload.architectureContextTitle));
      host.appendChild(el("p", "frv2-note", payload.architectureContext));
    }

    // §19/§20 — the layer chain and the period transition sit directly under the reading, because
    // they are what turns "this year activates these palaces" into a statement about the year.
    if ((payload.layers || []).length) {
      host.appendChild(el("h4", "frv2-deep-title", payload.layersTitle));
      host.appendChild(list("frv2-list frv2-layers", payload.layers));
    }
    if ((payload.transition || []).length) {
      host.appendChild(el("h4", "frv2-deep-title", payload.transitionTitle));
      host.appendChild(list("frv2-list frv2-transition", payload.transition));
    }

    if ((payload.tensions || []).length) {
      host.appendChild(el("h4", "frv2-deep-title", payload.tensionsTitle));
      host.appendChild(list("frv2-list", payload.tensions));
    }
    if ((payload.activated || []).length) {
      host.appendChild(el("h4", "frv2-deep-title", payload.activatedTitle));
      host.appendChild(list("frv2-list", payload.activated));
    }

    // 1.4's placement facts. Last, under their own heading, because they are the evidence for the
    // reading above rather than the reading itself — which is the whole point of the section being
    // reordered. Nothing is hidden: every sentence 1.4 used to open with is in this list.
    if ((payload.architecture || []).length) {
      host.appendChild(el("h4", "frv2-deep-title", payload.evidenceTitle));
      host.appendChild(list("frv2-list frv2-architecture", payload.architecture));
    }

    // The three onward routes an axis offers. Each is one more request, and only if tapped.
    if ((payload.palaces || []).length) {
      const group = el("div", "frv2-children");
      group.appendChild(el("h4", "frv2-deep-title", payload.palacesTitle));
      (payload.palaces || []).forEach((child) => {
        group.appendChild(disclosure(child.label, child.nodeId, child.role));
      });
      host.appendChild(group);
    }
    if (payload.bazi && payload.bazi.available) {
      const group = el("div", "frv2-children");
      const badge = payload.bazi.badge ? ` · ${payload.bazi.badge}` : "";
      group.appendChild(el("h4", "frv2-deep-title", payload.bazi.title + badge));
      (payload.bazi.conclusion || []).forEach((line) => {
        group.appendChild(el("p", "frv2-p", line));
      });
      group.appendChild(disclosure(payload.bazi.cta, payload.bazi.nodeId, ""));
      host.appendChild(group);
    }
    if (payload.evidence && payload.evidence.available) {
      host.appendChild(evidenceControl(payload.evidence, card, payload.title));
    }
    withRefresh(null);
  }

  /** A closed row that fetches its node the first time it is opened, and never again. */
  function disclosure(label, nodeId, note) {
    const wrap = el("div", "frv2-disclosure");
    const button = el("button", "frv2-cta");
    button.type = "button";
    button.textContent = label;
    const body = el("div", "frv2-disclosure-body");
    body.hidden = true;
    if (note) wrap.appendChild(el("p", "frv2-role", note));
    wrap.appendChild(button);
    wrap.appendChild(body);

    button.addEventListener("click", async () => {
      if (!body.hidden) { body.hidden = true; button.setAttribute("aria-expanded", "false"); return; }
      button.setAttribute("aria-expanded", "true");
      if (!body.dataset.loaded) {
        button.disabled = true;
        body.hidden = false;
        await loadNamed(
          body,
          `Dựng ${label}`,
          () => loadNode(nodeId),
          (payload) => {
            renderNode(payload, body, wrap);
            // The export reads these two attributes and nothing else — see `openNodeIds`.
            body.dataset.nodeId = nodeId;
            body.dataset.loaded = "1";
          },
          nodeFailText,
        );
        button.disabled = false;
        return;
      }
      body.hidden = false;
    });
    return wrap;
  }

  /** Level 3 — the technical basis, from the endpoint V1 already owns. Never bundled. */
  function evidenceControl(evidence, card, ownerLabel) {
    const wrap = el("div", "frv2-disclosure");
    const button = el("button", "frv2-cta frv2-cta-tech");
    button.type = "button";
    button.textContent = evidence.title;
    const body = el("div", "frv2-disclosure-body");
    body.hidden = true;
    wrap.appendChild(button);
    wrap.appendChild(body);

    button.addEventListener("click", async () => {
      if (!body.hidden) { body.hidden = true; button.setAttribute("aria-expanded", "false"); return; }
      body.hidden = false;
      button.setAttribute("aria-expanded", "true");
      if (body.dataset.loaded) return;
      button.disabled = true;
      await loadEvidence(body, evidence, nodeLabel(ownerLabel, card));
      button.disabled = false;
    });
    return wrap;
  }

  /**
   * The technical basis, behind one checklist entry per request it actually makes.
   *
   * This is the longest wait in the reading — ~9.5s per basis on production, and a card can ask for
   * several — and it was the least described: one "Đang tải…" for the lot, with no way to tell a
   * basis that had landed from one that had not started. So each topic is its own entry, named
   * after the card it belongs to, and **relabelled with the real section title when that lands** —
   * the title is only knowable from the answer, so promising it up front would be a fabricated step.
   *
   * One topic failing marks only its own entry and the rest still render. The reader is offered a
   * retry only when nothing landed at all; otherwise a retry would refetch what is already on screen.
   */
  async function loadEvidence(body, evidence, ownerLabel) {
    const topicIds = evidence.topicIds || [];
    const steps = makeSteps(body);
    const stepId = (topicId) => "evidence:" + topicId;
    topicIds.forEach((topicId, index) => {
      steps.add(stepId(topicId), topicIds.length > 1
        ? `Tìm cơ sở kỹ thuật cho ${ownerLabel} (${index + 1}/${topicIds.length})`
        : `Tìm cơ sở kỹ thuật cho ${ownerLabel}`);
    });
    steps.count(0, topicIds.length);

    const blocks = [];
    const landed = [];
    let failed = 0;
    for (const topicId of topicIds) {
      stepRunning(steps, stepId(topicId));
      try {
        const payload = await postJSON("/user-reading/evidence", {
          chart: state.chart, year: state.viewYear, topicId, readingId: state.readingId,
        });
        stepDone(steps, stepId(topicId), payload.title || payload.topicTitle);
        blocks.push(payload);
        landed.push(topicId);
      } catch (error) {
        stepFailed(steps, stepId(topicId));
        failed += 1;
      }
      steps.count(blocks.length + failed, topicIds.length);
    }

    if (!blocks.length) {
      steps.note("Chưa tải được phần cơ sở kỹ thuật.");
      const retry = el("button", "fru-btn fru-btn-sm fru-steps-retry", "Thử lại phần này");
      retry.type = "button";
      retry.addEventListener("click", () => loadEvidence(body, evidence, ownerLabel));
      steps.el.appendChild(retry);
      return;
    }

    body.textContent = "";
    blocks.forEach((payload) => {
      body.appendChild(el("h4", "frv2-deep-title", payload.title || payload.topicTitle));
      if (payload.intro) body.appendChild(el("p", "frv2-note", payload.intro));
      (payload.groups || []).forEach((group) => {
        body.appendChild(el("h5", "frv2-evidence-title", group.title));
        body.appendChild(list("frv2-list frv2-evidence", group.lines || group.items || []));
      });
      if ((payload.method || []).length) {
        body.appendChild(el("h5", "frv2-evidence-title", payload.methodTitle));
        body.appendChild(list("frv2-list frv2-evidence", payload.method));
      }
    });
    if (failed) {
      body.appendChild(el("p", "frv2-status", "Một phần cơ sở kỹ thuật chưa tải được."));
    }
    // Only the topics that actually rendered. A panel the reader cannot see must not be exported,
    // and one that failed to land is exactly that.
    body.dataset.topicIds = landed.join(",");
    body.dataset.loaded = "1";
  }

  /** A đại vận's section number — "3.1.4" — as opposed to 3.0/3.2/3.3, which are whole sections. */
  function isPeriodNumber(number) {
    return /^3\.1\.\d+$/.test(String(number || ""));
  }

  /** One collapsed card. Level 2 replaces the short reading; it is never stacked on top of it. */
  function renderCard(card) {
    // §6 — hierarchy has to be legible without reading the text, so the section a card belongs to
    // is a class rather than a font size chosen at the call site.
    const number = card.number || "";
    const level = number.startsWith("2.") ? "axis"
      : number.startsWith("3.") ? "period"
        : "overview";
    const article = el("article", `frv2-card frv2-card-${level}`);
    article.id = `frv2-card-${card.id}`;
    const head = el("header", "frv2-card-head");
    const eyebrow = el("p", "frv2-eyebrow");
    eyebrow.textContent = `${card.number} · ${card.eyebrow}`;
    head.appendChild(eyebrow);
    const title = el("h3", "frv2-card-title", card.title);
    head.appendChild(title);
    if (card.badge) head.appendChild(el("span", "frv2-badge", card.badge));
    article.appendChild(head);

    const collapsed = card.collapsed || {};
    const face = el("div", "frv2-face");
    if (collapsed.headline) face.appendChild(el("p", "frv2-headline", collapsed.headline));
    (collapsed.shortReading || []).forEach((text) => face.appendChild(el("p", "frv2-p", text)));
    if (collapsed.strength) {
      const row = el("p", "frv2-row frv2-strength");
      row.appendChild(el("span", "frv2-row-label", collapsed.strengthLabel));
      row.appendChild(el("span", null, collapsed.strength));
      face.appendChild(row);
    }
    if (collapsed.watchout) {
      const row = el("p", "frv2-row frv2-watchout");
      row.appendChild(el("span", "frv2-row-label", collapsed.watchoutLabel));
      row.appendChild(el("span", null, collapsed.watchout));
      face.appendChild(row);
    }
    article.appendChild(face);

    const detail = card.detail || {};
    if (!detail.available) return article;

    const body = el("div", "frv2-card-body");
    body.hidden = true;
    const button = el("button", "frv2-cta");
    button.type = "button";
    button.textContent = detail.label;
    button.setAttribute("aria-expanded", "false");
    article.appendChild(button);
    article.appendChild(body);

    button.addEventListener("click", async () => {
      const opening = body.hidden;
      button.setAttribute("aria-expanded", String(opening));
      if (!opening) {
        body.hidden = true;
        face.hidden = false;
        button.textContent = detail.label;
        return;
      }
      if (!body.dataset.loaded) {
        button.disabled = true;
        body.hidden = false;
        const ok = await loadNamed(
          body,
          `Dựng luận giải chi tiết cho ${nodeLabel(card.title, article)}`,
          () => loadNode(detail.nodeId),
          (payload) => {
            renderNode(payload, body, article);
            body.dataset.nodeId = detail.nodeId;
            body.dataset.loaded = "1";
          },
          nodeFailText,
        );
        button.disabled = false;
        if (!ok) return;
      }
      body.hidden = false;
      // Level 2 is the whole reading, so the short face is swapped out rather than stacked on.
      face.hidden = true;
      button.textContent = "Thu gọn";
    });
    return article;
  }

  function renderTimeline(timeline, host) {
    const section = el("section", "frv2-timeline");
    section.appendChild(el("h3", "frv2-sub", `${timeline.number} ${timeline.title}`));
    if (timeline.lede) section.appendChild(el("p", "frv2-note", timeline.lede));
    // §24 — 3.0's own reading, above the ticks. Without it the section was navigation with a
    // caption: eight periods and no statement anywhere about what moves between them.
    if ((timeline.trajectory || []).length) {
      section.appendChild(el("h4", "frv2-deep-title", timeline.trajectoryTitle));
      section.appendChild(list("frv2-list frv2-projection", timeline.trajectory));
    }

    // The slot the selected đại vận renders into. One at a time, replacing whatever was there —
    // the point of the reset is that selecting 43–52 does not stack it under 33–42.
    const slot = el("div", "frv2-period-slot");
    slot.hidden = true;

    const track = el("ol", "frv2-track");
    (timeline.entries || []).forEach((entry) => {
      const item = el("li", "frv2-tick" + (entry.isCurrent ? " is-current" : ""));
      const button = el("button", "frv2-tick-btn");
      button.type = "button";
      button.setAttribute("aria-pressed", "false");
      // §3.1 — the tick *shows* an age range and a year range, because that is what a reader
      // navigates by; the subsection number is spoken rather than printed, so a screen reader can
      // still say which đại vận of how many this is without the number competing with the ages.
      button.setAttribute("aria-label", [
        entry.number ? `Đại vận ${entry.number}` : "Đại vận",
        `${entry.ageLabel} tuổi`,
        entry.yearLabel,
        entry.isCurrent ? (entry.currentMark || "Hiện tại") : "",
        // Where this tick sits in the movement 3.0 describes. Spoken, not printed: the track is a
        // row of ages and a sentence per tick would turn the navigation into the reading. It is
        // printed in full at the head of the period this tick opens.
        entry.move || "",
      ].filter(Boolean).join(" · "));
      button.appendChild(el("span", "frv2-tick-age", `${entry.ageLabel} tuổi`));
      button.appendChild(el("span", "frv2-tick-year", entry.yearLabel));
      if (entry.isCurrent) {
        button.appendChild(el("span", "frv2-badge", entry.currentMark || "Hiện tại"));
      }
      button.addEventListener("click", () => selectPeriod(entry, slot, track, button));
      item.appendChild(button);
      track.appendChild(item);
    });
    section.appendChild(track);
    section.appendChild(slot);
    host.appendChild(section);
    return section;
  }

  /** §13 — one tap shows this đại vận's collapsed card; its reading is a second tap inside it. */
  async function selectPeriod(entry, slot, track, button) {
    track.querySelectorAll(".frv2-tick-btn").forEach((other) => {
      other.setAttribute("aria-pressed", String(other === button));
      other.classList.toggle("is-selected", other === button);
    });
    if (entry.isCurrent) {
      // The current decade is already on the page — never fetched, never duplicated beneath itself.
      slot.hidden = true;
      slot.textContent = "";
      slot.dataset.nodeId = "";
      delete slot.dataset.loaded;
      const card = document.getElementById("frv2-card-period-" + entry.index);
      if (card) card.scrollIntoView({ block: "nearest" });
      return;
    }
    slot.hidden = false;
    slot.dataset.nodeId = "";
    delete slot.dataset.loaded;
    button.disabled = true;
    await loadNamed(
      slot,
      `Dựng luận giải đại vận ${entry.ageLabel} tuổi (${entry.yearLabel})`,
      () => loadNode(entry.cardNodeId),
      (payload) => {
        slot.textContent = "";
        slot.appendChild(renderCard(payload.card || {}));
        // One đại vận at a time: the slot replaces whatever was in it, so the export sees exactly
        // the one on screen rather than every one the reader has ever tapped.
        slot.dataset.nodeId = entry.cardNodeId;
        slot.dataset.loaded = "1";
      },
      (error) => (error && error.status === 409
        ? "Bản đọc đã thay đổi và không tự cập nhật được. Hãy tải lại trang."
        : "Không tải được đại vận này."),
    );
    button.disabled = false;
  }

  /** §9A — a directory into the Bát Tự nodes each life axis already owns. Never a second report. */
  function renderBaziExplore(explore, host) {
    if (!explore || !(explore.entries || []).length) return;
    const section = el("section", "frv2-explore");
    section.appendChild(el("h2", "frv2-part-title", explore.title));
    if (explore.lede) section.appendChild(el("p", "frv2-note", explore.lede));
    (explore.entries || []).forEach((entry) => {
      const row = el("div", "frv2-explore-row");
      const label = el("p", "frv2-explore-label", `${entry.number} · ${entry.title}`);
      if (entry.badge) label.appendChild(el("span", "frv2-badge", entry.badge));
      row.appendChild(label);
      row.appendChild(disclosure(entry.label, entry.nodeId, ""));
      section.appendChild(row);
    });
    host.appendChild(section);
  }

  /** §18 — method and sources, behind one info control, never appended to the reading. */
  function renderMethod(method) {
    const button = $("frv2-method-open");
    const sheet = $("frv2-method");
    if (!button || !sheet) return;
    if (!method || !(method.rows || []).length) {
      button.hidden = true;
      return;
    }
    button.hidden = false;
    const body = $("frv2-method-body");
    body.textContent = "";
    body.appendChild(el("h2", "frv2-method-title", method.title || "Phương pháp & nguồn"));
    if (method.lede) body.appendChild(el("p", "frv2-note", method.lede));
    const rows = el("dl", "frv2-facts");
    (method.rows || []).forEach((row) => {
      rows.appendChild(el("dt", null, row.label));
      rows.appendChild(el("dd", null, row.value));
    });
    body.appendChild(rows);
    if ((method.notes || []).length) body.appendChild(list("frv2-list", method.notes));
    button.onclick = () => { sheet.hidden = false; };
    $("frv2-method-close").onclick = () => { sheet.hidden = true; };
  }

  function renderPart(part, host) {
    const section = el("section", "frv2-part");
    section.appendChild(el("h2", "frv2-part-title",
      `${part.number} ${part.title}`));
    if (part.timeline) renderTimeline(part.timeline, section);
    // §3.1 — the đại vận cards are children of a section (3.1), so that section's own heading is
    // rendered once, ahead of them. Without it a card eyebrow reading "3.1.4 · Đại vận" names a
    // parent that appears nowhere. Only 3.1 gets a heading: 3.2 and 3.3 are a single card each and
    // carry their number in their own eyebrow, so a heading there would be the same number twice.
    if (part.periods && (part.cards || []).some((c) => isPeriodNumber(c.number))) {
      section.appendChild(el("h3", "frv2-sub",
        `${part.periods.number} ${part.periods.title}`));
    }
    (part.cards || []).forEach((card) => section.appendChild(renderCard(card)));
    if (part.luuNguyet) {
      const slot = el("div", "frv2-card frv2-disabled");
      slot.appendChild(el("p", "frv2-eyebrow", `${part.luuNguyet.number} · Chưa mở`));
      slot.appendChild(el("h3", "frv2-card-title", part.luuNguyet.title));
      slot.appendChild(el("p", "frv2-p", part.luuNguyet.note));
      section.appendChild(slot);
    }
    host.appendChild(section);
    return (part.cards || []).length + (part.timeline ? 1 : 0) + (part.luuNguyet ? 1 : 0);
  }

  /**
   * Paint the reading one section at a time, ticking each off as it actually lands on the page.
   *
   * The sections render in milliseconds — this is not a way to make a fast thing look slow, and
   * there is no artificial delay anywhere in it. It is what makes those entries *true*: a step goes
   * green because its cards are in the DOM, and a section this chart produced nothing for is struck
   * through rather than reported as ready.
   *
   * `setTimeout`, never `requestAnimationFrame`: rAF does not fire in a background tab, so a reader
   * who switched away mid-load would come back to a reading frozen half-built, with no error.
   */
  function paintSections(payload, steps, jobs, index, done, total) {
    if (index >= jobs.length) {
      // The Bát Tự directory and the method sheet are not sections of the reading and are not on
      // the checklist; they go on once the parts they point into exist.
      renderBaziExplore(payload.baziExplore, $("frv2-parts"));
      renderMethod(payload.method);
      steps.note("");
      steps.remove();
      return;
    }
    const job = jobs[index];
    const stepId = "section:" + job.id;
    if (!steps.find(stepId)) steps.add(stepId, job.title);
    stepRunning(steps, stepId);

    window.setTimeout(() => {
      let placed = 0;
      let broke = false;
      try {
        placed = job.run();
      } catch (error) {
        // One section that cannot render must not cost the reader the other three, and it must not
        // leave its entry sitting on "being prepared" for ever — the state a reader reads as a hang,
        // and the one this list exists to remove.
        broke = true;
      }
      steps.set(stepId, broke ? "failed" : (placed > 0 ? "done" : "skipped"));
      const next = done + 1;
      steps.count(Math.min(next, total), total);
      paintSections(payload, steps, jobs, index + 1, next, total);
    }, 0);
  }

  /**
   * Show the reading.
   *
   * With `steps`, the *same* checklist box is re-parented from the loading screen to the head of the
   * reading rather than rebuilt, so "Lập lá số" and "Dựng bản đọc" stay ticked across the screen
   * switch — the moment the reader has most reason to want them — and the sections then fill in
   * beneath it. Without one (nothing to report against) it renders in a single pass.
   */
  function renderReading(payload, steps, done, total) {
    state.readingId = payload.readingId;
    state.nodes = new Map();
    state.pending = new Map();
    // The export and comparison blocks depend only on the chart and on deployment capability, so
    // both are settled here rather than at the end of a paint that has two shapes (checklist and
    // single-pass).
    updateExportUI();
    updateMatchUI();
    // A conversation is about one chart. Opening a different reading starts a new one rather than
    // carrying somebody else's questions — and their answers — into it.
    if (state.chatKey !== exportKey()) {
      state.chatKey = exportKey();
      resetChat();
    }
    updateChatUI();

    const identity = (payload.khoi0 || {}).birth || {};
    $("fru-identity-sub").textContent =
      [identity.birthLine, hourText(identity.hourLine), identity.genderLabel]
        .filter(Boolean).join(" · ");

    const host = $("frv2-parts");
    host.textContent = "";

    // One job per checklist section entry, in the order the page shows them. The ids are the
    // server's (`khoi-0`, `phan-1`…), which is what lets an entry declared before the first call
    // answers be the same entry this ticks.
    const khoi0 = payload.khoi0 || {};
    const jobs = [{
      id: khoi0.id || "khoi-0",
      title: [khoi0.number, khoi0.title].filter(Boolean).join(" "),
      run: () => { renderKhoi0(khoi0); return 1; },
    }];
    (payload.parts || []).forEach((part) => jobs.push({
      id: part.id,
      title: `${part.number} ${part.title}`,
      run: () => renderPart(part, host),
    }));

    if (!steps) {
      jobs.forEach((job) => job.run());
      renderBaziExplore(payload.baziExplore, host);
      renderMethod(payload.method);
      screen("reading");
      window.scrollTo(0, 0);
      return;
    }

    const main = $("frv2-main");
    main.insertBefore(steps.el, main.firstChild);
    screen("reading");
    window.scrollTo(0, 0);
    paintSections(payload, steps, jobs, 0, done, total);
  }

  // --- độ phù hợp: save this chart, compare it with a saved one -----------------------------------
  //
  // Restored, not rebuilt. `compare.py` and the four routes behind this block never stopped working;
  // the controls that called them lived only on `fate_reader/index.html`, which nobody is served
  // while READING_STRUCTURE_V2 is on. Everything here is presentation — no comparison is computed in
  // the browser, and the verdict, the reasons and both narratives arrive from the server as text.

  const LANG = "vi";

  async function getJSON(url) {
    const response = await fetch(url, { headers: { Accept: "application/json" } });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.message || "request failed");
      error.status = response.status;
      error.payload = data;
      throw error;
    }
    return data;
  }

  function matchStatus(id, message, isError) {
    const el0 = $(id);
    if (!el0) return;
    el0.textContent = message || "";
    el0.hidden = !message;
    el0.classList.toggle("fru-status-err", !!isError);
  }

  function busy(button, on, label) {
    if (!button) return;
    if (on) {
      button.dataset.label = button.dataset.label || button.textContent;
      button.textContent = label || button.dataset.label;
    } else if (button.dataset.label) {
      button.textContent = button.dataset.label;
    }
    button.disabled = !!on;
  }

  /**
   * Show the section, and only the blocks that can currently do something.
   *
   * Three independent gates, in the order a reader meets them: no database at all (the section never
   * appears), signed out (only the sign-in prompt), signed in (the picker). A capability that is
   * unavailable disables only itself — losing the model still leaves the deterministic comparison,
   * because `/api/compare` returns the breakdown with an empty `analysis` rather than failing.
   *
   * Saving is deliberately *not* here: `#fru-save` under Khối 0 owns it, and duplicating it would
   * give the reader two places to name the same chart and two places for a save to fail.
   */
  function updateMatchUI() {
    const panel = $("frv2-match");
    if (!panel) return;
    const usable = state.saveEnabled && !!state.chart;
    panel.hidden = !usable;
    if (!usable) return;
    $("frv2-match-signin").hidden = state.authed;
    $("frv2-match-compare").hidden = !state.authed;
    if (state.authed) renderMatchOptions();
  }

  /** A target's label: its name, plus enough birth data to tell two similar ones apart. */
  function matchOptionLabel(item) {
    const bits = [];
    if (item.birthYear) bits.push(String(item.birthYear));
    if (item.gender) bits.push(item.gender === "nam" ? "nam" : "nữ");
    return (item.name || "Lá số không tên") + (bits.length ? ` (${bits.join(", ")})` : "");
  }

  function renderMatchOptions() {
    const select = $("frv2-match-select");
    const empty = $("frv2-match-empty");
    const lede = $("frv2-match-lede");
    const button = $("frv2-match-btn");
    if (!select) return;
    const previous = select.value;
    select.textContent = "";
    // The profile the reading on screen came from is excluded: comparing a chart with itself is a
    // guaranteed, meaningless "Rất hợp". `state.savedId` is the saved-profile module's own record of
    // which profile is open, so the two cannot drift.
    const items = (state.compareTargets || []).filter((it) => it && it.id && it.id !== state.savedId);
    items.forEach((item) => {
      const option = el("option", null, matchOptionLabel(item));
      option.value = item.id;
      select.appendChild(option);
    });
    const has = items.length > 0;
    select.hidden = !has;
    if (button) button.hidden = !has;
    if (lede) lede.hidden = !has;
    if (empty) empty.hidden = has;
    if (has && previous && items.some((it) => it.id === previous)) select.value = previous;
  }

  async function loadMatchTargets() {
    if (!state.saveEnabled || !state.authed) { state.compareTargets = []; renderMatchOptions(); return; }
    try {
      const data = await getJSON(`${API}/compare-targets?lang=${LANG}`);
      state.compareTargets = (data && data.charts) || [];
    } catch (error) {
      state.compareTargets = [];
    }
    renderMatchOptions();
  }

  function matchGroup(title, items, className) {
    const wrap = el("div", `frv2-match-group ${className}`);
    if (!items || !items.length) return null;
    wrap.appendChild(el("h4", "frv2-deep-title", title));
    wrap.appendChild(list("frv2-list", items));
    return wrap;
  }

  /**
   * The đại-vận-based deep reading, fetched the first time it is opened and never again.
   *
   * It needs the model, so it is offered only when the short narrative arrived — with luna off there
   * is nothing deeper to ask for, and a control that can only ever fail is worse than no control.
   */
  function matchDetailControl() {
    const wrap = el("div", "frv2-disclosure");
    const button = el("button", "frv2-cta", "Xem luận giải chi tiết");
    button.type = "button";
    button.setAttribute("aria-expanded", "false");
    const body = el("div", "frv2-disclosure-body");
    body.hidden = true;
    wrap.appendChild(button);
    wrap.appendChild(body);

    button.addEventListener("click", async () => {
      if (!body.hidden) {
        body.hidden = true;
        button.setAttribute("aria-expanded", "false");
        return;
      }
      body.hidden = false;
      button.setAttribute("aria-expanded", "true");
      if (body.dataset.loaded) return;
      if (state.compareDetail) {
        renderMatchText(body, state.compareDetail);
        body.dataset.loaded = "1";
        return;
      }
      button.disabled = true;
      await loadNamed(
        body,
        "Dựng luận giải chi tiết",
        () => postJSON("/compare/detail", {
          chart: state.chart, otherId: state.compareId, lang: LANG,
        }),
        (payload) => {
          state.compareDetail = payload.detail || "";
          renderMatchText(body, state.compareDetail);
          body.dataset.loaded = "1";
        },
        (error) => (error && error.message) || "Không tải được luận giải chi tiết.",
      );
      button.disabled = false;
    });
    return wrap;
  }

  /** Server text, rendered as the paragraphs it was written as. Never reflowed or summarised. */
  function renderMatchText(host, text) {
    host.textContent = "";
    String(text || "")
      .split(/\n{2,}/)
      .map((part) => part.trim())
      .filter(Boolean)
      .forEach((part) => host.appendChild(el("p", "frv2-p", part)));
  }

  function renderMatchResult(data) {
    const host = $("frv2-match-result");
    host.textContent = "";
    host.hidden = false;
    const comparison = data.comparison || {};

    if (data.other && data.other.name) {
      host.appendChild(el("p", "frv2-role", `So với: ${data.other.name}`));
    }
    // A qualitative band with the named relationships under it — deliberately no percentage; the
    // reasons are the answer and the verdict is checkable against them.
    const head = el("div", "frv2-match-verdict");
    head.appendChild(el("span", "frv2-match-verdict-label", "Tổng quan"));
    head.appendChild(el("b", "frv2-match-verdict-val", comparison.verdict || ""));
    host.appendChild(head);
    if (comparison.summary) host.appendChild(el("p", "frv2-p", comparison.summary));

    [
      matchGroup("Điểm tương hợp", comparison.harmonies, "frv2-match-hop"),
      matchGroup("Điểm xung khắc", comparison.conflicts, "frv2-match-xung"),
      matchGroup("Ghi chú", comparison.neutral, "frv2-match-trung"),
    ].forEach((group) => { if (group) host.appendChild(group); });

    if (data.analysis) renderMatchAnalysis(data.analysis);
  }

  /**
   * Append the model's narrative under the breakdown already on screen.
   *
   * Split out of `renderMatchResult` because the two halves now arrive in two requests: the
   * deterministic breakdown paints immediately and this lands seconds later, into the same host,
   * rather than both waiting for the slower one.
   */
  function renderMatchAnalysis(analysis) {
    const host = $("frv2-match-result");
    if (!host || !analysis) return;
    host.appendChild(el("h4", "frv2-deep-title", "Luận giải của AI"));
    renderMatchText(host.appendChild(el("div", "frv2-match-analysis")), analysis);
    host.appendChild(matchDetailControl());
    // Only worth offering once there is a narrative to re-roll: the breakdown is deterministic and
    // identical every time.
    $("frv2-match-refresh").hidden = false;
  }

  /**
   * Compare the chart on screen with a saved one, as a **named checklist of two real requests**.
   *
   * What this replaced was one request behind one line of text — "Đang so sánh…" — for the whole
   * wait. That is the single spinner the rest of this app was written to get rid of, and it was the
   * worst place left for one: the two halves of a comparison have wildly different costs. The
   * classical breakdown is pure Python over two cast charts and answers in milliseconds; the
   * narrative is a luna call of several seconds. Bundled, the reader waited for the slow half to
   * see the fast one, with nothing on screen able to say which half it was on.
   *
   * So the breakdown is asked for on its own (`analysis: false`) and painted the moment it lands,
   * and the narrative is a second request and a second checklist entry. Both steps stand for a real
   * request — nothing here advances on a timer — and the narrative step is only *named* when
   * `/config` says luna is configured, because a step for work that will never happen is a spinner
   * the reader cannot tell is lying.
   *
   * A failed narrative leaves the breakdown standing and offers a retry for that half alone: the
   * comparison itself is complete without it, which is the same degradation rule `/api/compare`
   * has always followed on the server.
   */
  async function runCompare(refresh) {
    const select = $("frv2-match-select");
    const otherId = select ? select.value : "";
    if (!otherId) { matchStatus("frv2-match-status", "Vui lòng chọn một lá số để so sánh.", true); return; }
    if (!state.chart) return;
    const button = $("frv2-match-btn");
    const host = $("frv2-match-result");
    host.hidden = true;
    host.textContent = "";
    $("frv2-match-refresh").hidden = true;
    // A refreshed comparison must not redisplay the deep reading it just asked to be redone.
    if (refresh || otherId !== state.compareId) state.compareDetail = "";
    matchStatus("frv2-match-status", "", false);
    busy(button, true, refresh ? "Đang tạo lại…" : "Đang so sánh…");

    const steps = makeSteps($("frv2-match-steps"));
    steps.add("compare", "Đối chiếu hai lá số");
    if (state.aiEnabled) steps.add("analysis", "Luận giải của AI");
    const total = state.aiEnabled ? 2 : 1;
    steps.count(0, total);

    stepRunning(steps, "compare");
    let data;
    try {
      data = await postJSON("/compare", {
        chart: state.chart, otherId, lang: LANG, refresh: !!refresh, analysis: false,
      });
    } catch (error) {
      stepFailed(steps, "compare");
      steps.note(error.message || "Không so sánh được. Vui lòng thử lại.");
      busy(button, false);
      return;
    }
    state.compareId = otherId;
    stepDone(steps, "compare");
    steps.count(1, total);
    renderMatchResult(data);

    // The server answers whether a narrative is possible at all, so a deployment with luna off
    // finishes here with a complete comparison rather than a step nothing will ever settle.
    if (!data.analysisAvailable) {
      steps.remove();
      busy(button, false);
      return;
    }
    if (!steps.find("analysis")) steps.add("analysis", "Luận giải của AI");
    stepRunning(steps, "analysis");
    try {
      const more = await postJSON("/compare/analysis", {
        chart: state.chart, otherId, lang: LANG, refresh: !!refresh,
      });
      stepDone(steps, "analysis");
      steps.count(total, total);
      steps.remove();
      renderMatchAnalysis(more.analysis);
    } catch (error) {
      stepFailed(steps, "analysis");
      steps.note(error.message || "Chưa dựng được luận giải của AI. Phần đối chiếu ở trên vẫn đầy đủ.");
      const retry = el("button", "fru-btn fru-btn-sm fru-steps-retry", "Thử lại phần này");
      retry.addEventListener("click", () => runCompare(refresh));
      steps.el.appendChild(retry);
    } finally {
      busy(button, false);
    }
  }

  function bindMatch() {
    const compare = $("frv2-match-btn");
    const refresh = $("frv2-match-refresh");
    if (compare) compare.addEventListener("click", () => runCompare(false));
    if (refresh) refresh.addEventListener("click", () => runCompare(true));
  }

  /** A new cast invalidates any comparison on screen — it was run against a different chart. */
  function resetMatch() {
    state.compareId = "";
    state.compareDetail = "";
    const host = $("frv2-match-result");
    if (host) { host.hidden = true; host.textContent = ""; }
    const steps = $("frv2-match-steps");
    if (steps) steps.textContent = "";
    const refresh = $("frv2-match-refresh");
    if (refresh) refresh.hidden = true;
    matchStatus("frv2-match-status", "", false);
  }

  // --- take the reading away: the PDF export ------------------------------------------------------
  //
  // The control was on V1's reading and did not survive the cutover to this structure — the fourth
  // capability a presentation change has removed without removing any code. `/api/export-pdf` and
  // the renderer kept working the whole time; this page simply had no button that called them.
  //
  // What is different here, and it is the point of the task: this page does not hold the whole
  // reading. It arrives with level 1 and fetches a node at a time, so exporting "the reading" would
  // hand the reader pages they have never seen. Instead the file is **what is open right now**, and
  // this file's only job in deciding that is to say which node ids are on screen. Every word in the
  // document is still composed on the server from the chart — the browser chooses the subset, never
  // the content, exactly as `sections: []` has always said.

  /** True while every ancestor up to the reading is unhidden — i.e. the reader can see this. */
  function onScreen(node) {
    for (let el = node; el && el !== document.body; el = el.parentElement) {
      if (el.hidden) return false;
    }
    return true;
  }

  /**
   * The nodes the reader currently has open, in the order the page shows them.
   *
   * Read off the DOM rather than off `state.nodes`, and the difference matters: `state.nodes` is a
   * cache of everything ever fetched, including a card the reader has since collapsed and a đại vận
   * the timeline slot has replaced. Neither is on screen, so neither belongs in the file.
   */
  function openNodeIds() {
    const out = [];
    document.querySelectorAll("#frv2-main [data-node-id]").forEach((node) => {
      const id = node.dataset.nodeId;
      if (!id || node.dataset.loaded !== "1" || !onScreen(node)) return;
      if (out.indexOf(id) === -1) out.push(id);
    });
    return out;
  }

  /** The level-3 evidence panels that are open, by topic id. Same rule, different endpoint. */
  function openTopicIds() {
    const out = [];
    document.querySelectorAll("#frv2-main [data-topic-ids]").forEach((node) => {
      if (node.dataset.loaded !== "1" || !onScreen(node)) return;
      (node.dataset.topicIds || "").split(",").forEach((id) => {
        const value = id.trim();
        if (value && out.indexOf(value) === -1) out.push(value);
      });
    });
    return out;
  }

  function exportKey() {
    const b = state.birth;
    if (!b) return "";
    return [b.year, b.month, b.day, b.hour, b.minute || 0, b.gender, b.viewYear].join("|");
  }

  function pad2(n) { return (n < 10 ? "0" : "") + n; }

  /**
   * The birth time as the reader entered it — "10:30".
   *
   * The cast chart carries only the giờ (the two-hour branch), because that is all the astrology
   * uses: a branch boundary falls on a whole hour, so no minute can move it. The reader's own clock
   * time is therefore not recoverable from the chart, and printing only "Giờ Tỵ" back at someone
   * who typed 10:30 reads as the app having discarded what they entered. Empty when there is no
   * birth on screen yet, so every caller can join it away.
   */
  function clockLabel() {
    const b = state.birth;
    if (!b || typeof b.hour !== "number" || isNaN(b.hour)) return "";
    return pad2(b.hour) + ":" + pad2(Number(b.minute) || 0);
  }

  /** "10:30 · Giờ Tỵ" — the entered time and the branch it falls in, either alone if only one. */
  function hourText(hourLine) {
    return [clockLabel(), hourLine].filter(Boolean).join(" · ");
  }

  function pdfFileName() {
    const b = state.birth || {};
    if (!b.year) return "fate-reader.pdf";
    return "fate-reader-" + b.year + "-" + pad2(b.month) + "-" + pad2(b.day) + ".pdf";
  }

  function pdfStatus(message, isError) {
    const node = $("frv2-pdf-status");
    if (!node) return;
    node.textContent = message || "";
    node.hidden = !message;
    node.classList.toggle("fru-status-err", !!isError);
  }

  function showPdfActions(on) {
    const share = $("frv2-pdf-share");
    const download = $("frv2-pdf-download");
    if (share) share.hidden = !on;
    if (download) download.hidden = !on;
  }

  function updateExportUI() {
    const section = $("frv2-export");
    if (!section) return;
    section.hidden = !(state.pdfEnabled && state.chart);
    // A generated file belongs to the reading it was made from; once a different chart is showing it
    // is somebody else's document, so it is dropped rather than offered.
    if (state.pdfFile && state.pdfFile.key !== exportKey()) {
      state.pdfFile = null;
      showPdfActions(false);
      pdfStatus("");
    }
  }

  // --- Hỏi đáp với AI ------------------------------------------------------------------------------
  //
  // The conversation about the chart on screen. `/fate_reader/api/chat` has always existed and always
  // worked; what was missing on this page was a control that called it, exactly as saved profiles,
  // the PDF export and the comparison were missing before it.
  //
  // Two rules, both from what this box is:
  //
  //   1. **Every answer is the server's.** Nothing here summarises, trims or re-orders a reply — the
  //      page renders the text `llm.answer_question` returned, paragraph for paragraph. That is rule 2
  //      at the top of this file, and a chat is the easiest place to break it.
  //   2. **Typing and speaking put the same thing in the same box.** Dictation does not send: it
  //      fills the textarea, so what is about to be asked is on screen and editable either way. A
  //      voice path that sent straight to the model would make a misheard word unrecoverable.

  const CHAT_MAX_HISTORY = 12; // turns kept for context — the model gets the chart on every call

  function chatStatus(message, isError) {
    const node = $("frv2-chat-status");
    if (!node) return;
    node.textContent = message || "";
    node.hidden = !message;
    node.classList.toggle("fru-status-err", !!isError);
  }

  /**
   * The section is offered when a model is configured *and* there is a chart to ask about.
   *
   * The voice control is gated separately on `voice` (Speech **and** the model), because dictation
   * without the model has nothing to tidy the transcript into a question — so a deployment with
   * Speech alone shows a working chat with no microphone rather than a microphone that fails.
   */
  function updateChatUI() {
    const section = $("frv2-chat");
    if (!section) return;
    section.hidden = !(state.aiEnabled && state.chart);
    const talk = $("frv2-chat-talk");
    if (talk) talk.hidden = !(state.voiceEnabled && state.aiEnabled);
  }

  /** A new chart is a new conversation: the previous one was about somebody else's reading. */
  function resetChat() {
    state.chatHistory = [];
    const log = $("frv2-chat-log");
    if (log) log.textContent = "";
    const input = $("frv2-chat-input");
    if (input) input.value = "";
    chatStatus("");
  }

  /**
   * One paragraph of an answer, with `**bold**` rendered as bold rather than shown as asterisks.
   *
   * Built from `createTextNode` and `<strong>` — never `innerHTML` — so this stays inside rule 2 at
   * the top of this file: model output is *displayed*, never executed. The model writes light
   * markdown whether or not it is asked to, and a reader who was promised an easier read should not
   * have to look past its punctuation to find the sentence. An unbalanced run of `**` is left
   * exactly as it arrived: guessing where an unclosed emphasis was meant to end would silently
   * restyle text the model did not mark.
   */
  function chatParagraph(text) {
    const p = el("p", "frv2-chat-p");
    const parts = String(text).split("**");
    if (parts.length % 2 === 0) {          // an odd number of markers — not emphasis, just text
      p.textContent = String(text);
      return p;
    }
    parts.forEach((part, index) => {
      if (!part) return;
      if (index % 2) {
        const strong = document.createElement("strong");
        strong.textContent = part;
        p.appendChild(strong);
      } else {
        p.appendChild(document.createTextNode(part));
      }
    });
    return p;
  }

  /** Fill a message body with one paragraph per blank-line-separated block. */
  function renderChatBody(body, content) {
    body.textContent = "";
    const blocks = String(content == null ? "" : content)
      .split(/\n{2,}/)
      .map((part) => part.trim())
      .filter(Boolean);
    (blocks.length ? blocks : [String(content == null ? "" : content)])
      .forEach((block) => body.appendChild(chatParagraph(block)));
  }

  /**
   * One message in the log.
   *
   * The answer is split on blank lines and each paragraph is built from text nodes, so model output
   * can never be interpreted as markup — the reply is displayed, never executed.
   */
  function appendChatMessage(role, content) {
    const log = $("frv2-chat-log");
    if (!log) return null;
    const item = el("div", "frv2-chat-msg frv2-chat-msg-" + role);
    const body = el("div", "frv2-chat-msg-body");
    renderChatBody(body, content);
    item.appendChild(body);
    log.appendChild(item);
    // Pin to the newest message: an answer arrives at the end, and a log that stayed where the reader
    // left it would show the question while the reply scrolled out of sight.
    log.scrollTop = log.scrollHeight;
    return body;
  }

  async function sendChat() {
    if (state.chatBusy || !state.chart) return;
    const input = $("frv2-chat-input");
    const question = input ? input.value.trim() : "";
    if (!question) {
      chatStatus("Hãy nhập câu hỏi, hoặc bấm “Nói” để hỏi bằng giọng nói.", true);
      if (input) input.focus();
      return;
    }
    state.chatBusy = true;
    const send = $("frv2-chat-send");
    if (send) send.disabled = true;
    chatStatus("");
    appendChatMessage("me", question);
    if (input) input.value = "";
    const pending = appendChatMessage("ai", "…");

    const history = state.chatHistory.slice(-CHAT_MAX_HISTORY);
    state.chatHistory.push({ role: "user", content: question });
    try {
      const data = await postJSON("/chat", {
        chart: state.chart,
        question,
        history,
        lang: "vi",
      });
      const answer = (data && data.answer) || "";
      if (pending) renderChatBody(pending, answer);
      state.chatHistory.push({ role: "assistant", content: answer });
    } catch (error) {
      // The question stays in the history-free state it was asked in: a failed turn is not context
      // for the next one, and the reader can see exactly what did not get answered.
      state.chatHistory.pop();
      const message = (error && error.message) || "Chưa trả lời được câu hỏi này.";
      if (pending) pending.textContent = message;
      if (pending) pending.parentElement.classList.add("frv2-chat-msg-failed");
      chatStatus(message, true);
    } finally {
      state.chatBusy = false;
      if (send) send.disabled = false;
    }
  }

  // --- the maximised view --------------------------------------------------------------------------
  //
  // The whole conversation group is **moved** into the overlay and moved back on close, rather than a
  // second copy being rendered into it. A duplicate would need its own textarea, its own log and its
  // own dictation wiring, and the two would disagree the moment either was used — which is the same
  // reason MasterBuilder's full-screen editor moves its instruction group instead of cloning it.

  const chatFs = { home: null, anchor: null };

  function openChatFullscreen() {
    const overlay = $("frv2-chat-fs");
    const body = $("frv2-chat-fs-body");
    const group = $("frv2-chat-group");
    if (!overlay || !body || !group || !overlay.hidden) return;
    chatFs.home = group.parentNode;
    chatFs.anchor = group.nextSibling;
    body.appendChild(group);
    overlay.hidden = false;
    document.body.classList.add("frv2-chat-fs-open");
    const input = $("frv2-chat-input");
    if (input) input.focus();
    const log = $("frv2-chat-log");
    if (log) log.scrollTop = log.scrollHeight;
  }

  function closeChatFullscreen() {
    const overlay = $("frv2-chat-fs");
    const group = $("frv2-chat-group");
    if (!overlay || overlay.hidden || !group) return;
    if (chatFs.home) chatFs.home.insertBefore(group, chatFs.anchor || null);
    overlay.hidden = true;
    document.body.classList.remove("frv2-chat-fs-open");
    const log = $("frv2-chat-log");
    if (log) log.scrollTop = log.scrollHeight;
  }

  // --- voice: the platform dictation engine --------------------------------------------------------
  //
  // `static/js/dictation.js` is MasterBuilder's "Talk to edit" recogniser, shared. Everything hard
  // about in-browser dictation lives there — the ~10-minute token re-minted mid-recording, continuous
  // Vietnamese/English identification, the headset preferred over the handset microphone and switched
  // mid-sentence, the live transcript, the waveform. This file only says what the words are *for*.

  const CHAT_VOICE_TEXT = {
    "talk.prep": "Đang chuẩn bị micro…",
    "talk.listeningStart": "Đang nghe… hãy nói, rồi bấm “Dừng”.",
    "talk.listeningStartMic": "Đang nghe qua {device}… hãy nói, rồi bấm “Dừng”.",
    "talk.micIndicator": "Đang dùng micro: {device}",
    "talk.micSwitched": "Đã chuyển sang micro {device}.",
    "talk.micSwitchedBack": "Đã chuyển về micro mặc định.",
    "talk.recognitionStopped": "Nhận dạng đã dừng",
    "talk.couldNotStart": "Chưa bật được micro. ",
    "talk.unavailable": "Tính năng giọng nói hiện chưa dùng được.",
    "talk.noSpeech": "Chưa nghe thấy giọng nói. Hãy thử lại.",
    "talk.waveAria": "Mức âm thanh của micro",
  };

  function chatVoiceText(key, vars) {
    let out = CHAT_VOICE_TEXT[key] || "";
    if (vars) {
      Object.keys(vars).forEach((name) => {
        out = out.replace("{" + name + "}", vars[name]);
      });
    }
    return out;
  }

  /**
   * Put the dictated question in the box.
   *
   * Written through `execCommand("insertText")` over a full selection so it lands on the browser's
   * native undo stack: a dictation that overwrites something typed is then one ctrl/cmd-Z (or an iOS
   * shake) away from being restored. Assigning `value` wipes the undo history, so it is the fallback.
   */
  function fillChatInput(text) {
    const input = $("frv2-chat-input");
    if (!input) return;
    input.focus();
    input.select();
    let undoable = false;
    try {
      undoable = document.execCommand("insertText", false, text);
    } catch (error) {
      undoable = false;
    }
    if (!undoable || input.value !== text) input.value = text;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.focus();
    // Caret at the end, so a small correction can be typed straight on.
    try { input.setSelectionRange(input.value.length, input.value.length); } catch (error) { /* ok */ }
  }

  function bindChat() {
    const section = $("frv2-chat");
    if (!section) return;

    const send = $("frv2-chat-send");
    if (send) send.addEventListener("click", sendChat);

    const input = $("frv2-chat-input");
    if (input) {
      // Enter sends on a keyboard, where Shift+Enter is the obvious way to ask for a new line. On a
      // touch keyboard Enter *is* the new-line key and there is no Shift to hold, so there it types a
      // line break and the Gửi button sends — a phone that submitted on Enter could not write the
      // second line of a question at all.
      const coarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey && !coarse) {
          event.preventDefault();
          sendChat();
        }
      });
    }

    const expand = $("frv2-chat-expand");
    if (expand) expand.addEventListener("click", openChatFullscreen);
    const close = $("frv2-chat-fs-close");
    if (close) close.addEventListener("click", closeChatFullscreen);
    const overlay = $("frv2-chat-fs");
    if (overlay) {
      // The backdrop closes it, but a click inside the card must not — the card is where the reader is
      // typing.
      overlay.addEventListener("click", (event) => {
        if (event.target === overlay) closeChatFullscreen();
      });
    }
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeChatFullscreen();
    });

    bindChatVoice();
  }

  function bindChatVoice() {
    const button = $("frv2-chat-talk");
    if (!button || !window.Dictation) return;

    const label = $("frv2-chat-talk-label");
    const dictation = window.Dictation.create({
      tokenUrl: BASE + "/speech/token",
      languages: recognitionLanguages,
      barClass: "frv2-chat-wave-bar",
      elements: {
        button,
        wave: $("frv2-chat-wave"),
        waveBars: $("frv2-chat-wave-bars"),
        transcript: $("frv2-chat-transcript"),
        transcriptFinal: $("frv2-chat-transcript-final"),
        transcriptPartial: $("frv2-chat-transcript-partial"),
        transcriptEmpty: $("frv2-chat-transcript-empty"),
        airpods: $("frv2-chat-airpods"),
      },
      text: chatVoiceText,
      onStatus: (message, isError) => chatStatus(message, isError),
      onListening: (listening) => {
        if (label) label.textContent = listening ? "Dừng" : "Nói";
      },
      onFinal: async ({ transcript, language }) => {
        // The raw transcript is one long spoken run; `/api/voice` turns it into one clear question.
        // A failure here must not lose the words, so the transcript panel stays on screen and the
        // raw text goes in the box — a slightly untidy question the reader can edit beats none.
        chatStatus("Đang xử lý câu nói…");
        try {
          const data = await postJSON("/voice", { transcript, lang: language === "en" ? "en" : "vi" });
          const text = (data && data.text) || transcript;
          fillChatInput(text);
          dictation.hideTranscript();
          dictation.clearTranscript();
          chatStatus("Đã điền câu hỏi từ giọng nói của bạn. Xem lại rồi bấm “Gửi”.");
        } catch (error) {
          fillChatInput(transcript);
          chatStatus((error && error.message)
            || "Chưa xử lý được câu nói — đã điền nguyên văn, bạn có thể sửa lại.", true);
        }
      },
    });

    button.addEventListener("click", () => { dictation.toggle(); });
    dictation.prepare();
  }

  // --- voice: filling the birth form by speaking ---------------------------------------------------
  //
  // The same shared engine as the chat above, pointed at a different job. What is worth keeping in
  // mind about this one is that it is gated on *less*: `voiceBirth` is Speech alone, because the
  // transcript is read by a deterministic parser server-side and the model is only asked for the
  // fields the rules could not see. A deployment with Speech and no model fills this form by voice
  // perfectly, so folding it into the chat's `voice` flag would hide a working feature.

  const BIRTH_VOICE_TEXT = Object.assign({}, CHAT_VOICE_TEXT, {
    "talk.listeningStart": "Đang nghe… hãy đọc ngày sinh, rồi bấm “Dừng”.",
    "talk.listeningStartMic": "Đang nghe qua {device}… hãy đọc ngày sinh, rồi bấm “Dừng”.",
  });

  function birthVoiceText(key, vars) {
    let out = BIRTH_VOICE_TEXT[key] || "";
    if (vars) {
      Object.keys(vars).forEach((name) => {
        out = out.replace("{" + name + "}", vars[name]);
      });
    }
    return out;
  }

  function birthVoiceStatus(message, isError) {
    const node = $("fru-voice-status");
    if (!node) return;
    node.textContent = message || "";
    node.hidden = !message;
    node.classList.toggle("fru-status-err", !!isError);
  }

  /** Reveal the control only when Speech is configured — a microphone that cannot work is worse
   *  than an absent one, which is the same rule the export and chat panels follow. */
  function updateBirthVoiceUI() {
    const block = $("fru-voice");
    if (block) block.hidden = !state.voiceBirthEnabled;
  }

  const BIRTH_FIELD_IDS = {
    day: "fru-day",
    month: "fru-month",
    year: "fru-year",
    hour: "fru-hour",
    minute: "fru-minute",
    gender: "fru-gender",
  };

  const BIRTH_FIELD_LABELS = {
    day: "ngày", month: "tháng", year: "năm",
    hour: "giờ", minute: "phút", gender: "giới tính",
  };

  /**
   * Write the parsed fields into the form — and *only* the fields that were parsed.
   *
   * Two rules here, both deliberate. A field the speaker did not mention keeps whatever is in the
   * box, so saying only "năm 1990" corrects the year and leaves a day already typed alone. And
   * nothing is submitted: the values are filled for review, because a misheard digit that cast a
   * chart on its own would be discovered several minutes and one wrong reading later.
   */
  function fillBirthFields(fields) {
    const filled = [];
    Object.keys(BIRTH_FIELD_IDS).forEach((key) => {
      const value = fields[key];
      if (value === undefined || value === null || value === "") return;
      const el = $(BIRTH_FIELD_IDS[key]);
      if (!el) return;
      el.value = String(value);
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      el.classList.add("fru-field-voiced");
      setTimeout(() => el.classList.remove("fru-field-voiced"), 1600);
      filled.push(key);
    });
    return filled;
  }

  function bindBirthVoice() {
    const button = $("fru-voice-btn");
    if (!button || !window.Dictation) return;

    const label = $("fru-voice-btn-label");
    const dictation = window.Dictation.create({
      tokenUrl: BASE + "/speech/token",
      languages: recognitionLanguages,
      barClass: "frv2-chat-wave-bar",
      elements: {
        button,
        wave: $("fru-voice-wave"),
        waveBars: $("fru-voice-wave-bars"),
        transcript: $("fru-voice-transcript"),
        transcriptFinal: $("fru-voice-transcript-final"),
        transcriptPartial: $("fru-voice-transcript-partial"),
        transcriptEmpty: $("fru-voice-transcript-empty"),
        airpods: $("fru-voice-airpods"),
      },
      text: birthVoiceText,
      onStatus: (message, isError) => birthVoiceStatus(message, isError),
      onListening: (listening) => {
        if (label) label.textContent = listening ? "Dừng" : "Nói ngày sinh";
      },
      onFinal: async ({ transcript, language }) => {
        birthVoiceStatus("Đang đọc ngày sinh bạn vừa nói…");
        let fields = {};
        try {
          const data = await postJSON("/voice/birth",
            { transcript, lang: language === "en" ? "en" : "vi" });
          fields = (data && data.fields) || {};
        } catch (error) {
          // The words must survive a failed parse: the transcript panel stays on screen so the
          // reader can read what was heard and type it, which beats an empty form and an apology.
          birthVoiceStatus((error && error.message)
            || "Chưa đọc được ngày sinh từ lời nói — bạn có thể nhập tay.", true);
          return;
        }
        const filled = fillBirthFields(fields);
        if (!filled.length) {
          birthVoiceStatus("Chưa nhận ra ngày tháng năm sinh trong câu vừa nói. "
            + "Hãy thử: “mùng 6 tháng 5 năm 1987”.", true);
          return;
        }
        const missing = ["day", "month", "year"].filter((key) => filled.indexOf(key) === -1);
        const named = filled.map((key) => BIRTH_FIELD_LABELS[key]).join(", ");
        if (missing.length) {
          birthVoiceStatus("Đã điền " + named + ". Còn thiếu "
            + missing.map((key) => BIRTH_FIELD_LABELS[key]).join(", ")
            + " — hãy nói lại hoặc nhập tay.", true);
          return;
        }
        dictation.hideTranscript();
        dictation.clearTranscript();
        birthVoiceStatus("Đã điền " + named + " từ giọng nói của bạn. "
          + "Xem lại rồi bấm “Lập lá số”.");
      },
    });

    button.addEventListener("click", () => { dictation.toggle(); });
    dictation.prepare();
  }

  function saveBlob(blob, name) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // Sharing the *file*, not a link to it: `a.download` on a `blob:` URL leaves iOS holding a URL
  // that means nothing outside the tab that minted it, so a recipient opens a blank page.
  function makePdfFile(blob, name) {
    try {
      return new File([blob], name, { type: "application/pdf" });
    } catch (error) {
      return null; // no File constructor — the download fallback still works
    }
  }

  function canSharePdf(file) {
    if (!file || !navigator.share || !navigator.canShare) return false;
    try {
      return !!navigator.canShare({ files: [file] });
    } catch (error) {
      return false;
    }
  }

  function sharePdf(auto) {
    const entry = state.pdfFile;
    if (!entry || !entry.file) return;
    let attempt;
    try {
      attempt = navigator.share({ files: [entry.file] });
    } catch (error) {
      attempt = Promise.reject(error);
    }
    attempt.then(() => pdfStatus("Đã chia sẻ file PDF.")).catch((error) => {
      // `auto` is the attempt made straight after generating, which iOS may refuse because the tap
      // that started it is a round trip ago. Not worth showing: the Share button is on screen.
      if (auto || (error && error.name === "AbortError")) {
        pdfStatus("File PDF đã sẵn sàng.");
        return;
      }
      saveBlob(entry.file, entry.file.name || pdfFileName());
      pdfStatus("Không chia sẻ được, đã tải file về máy.", true);
    });
  }

  async function exportPdf() {
    if (!state.chart) return;
    const button = $("frv2-pdf-export");
    const note = $("frv2-pdf-note");
    if (button) button.disabled = true;
    state.pdfFile = null;
    showPdfActions(false);
    pdfStatus("Đang tạo file PDF… việc này mất khoảng 10–20 giây.");

    const request = {
      title: "Lá số của bạn",
      subtitle: $("fru-identity-sub") ? $("fru-identity-sub").textContent : "",
      note: note ? note.value : "",
      noteLabel: "Lời nhắn",
      chartCaption: "Lá số",
      // Never rows. The server composes the document; this only names the subset on screen.
      sections: [],
      chartData: state.chart,
      year: state.viewYear,
      openNodeIds: openNodeIds(),
      openTopicIds: openTopicIds(),
      lang: "vi",
    };

    try {
      // A binary response, so this cannot go through `postJSON`: the body is the file itself, while
      // an error still arrives as JSON — which is what the ok check separates.
      const response = await fetch(API + "/export-pdf", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(request),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.message || "Chưa tạo được file PDF.");
      }
      const blob = await response.blob();
      const name = pdfFileName();
      const file = makePdfFile(blob, name);
      if (canSharePdf(file)) {
        state.pdfFile = { file, key: exportKey() };
        showPdfActions(true);
        pdfStatus("File PDF đã sẵn sàng.");
        sharePdf(true); // while the browser still counts the export tap as the gesture
      } else {
        saveBlob(blob, name);
        pdfStatus("Đã tải file PDF về máy.");
      }
    } catch (error) {
      pdfStatus((error && error.message) || "Chưa tạo được file PDF.", true);
    } finally {
      if (button) button.disabled = false;
    }
  }

  /**
   * The deployment capabilities this page's foot depends on, settled from one `/config` payload.
   *
   * `pdf` is the server-side renderer and `save` is the saved-chart store; they are independent, so
   * losing one leaves the other working. A capability that cannot be confirmed stays off rather than
   * being guessed — a control that cannot work is worse than an absent one.
   *
   * `ai` is read here for one reason: the comparison checklist must not name a "Luận giải của AI"
   * step on a deployment where luna is unconfigured. A step for work that will never happen is the
   * fabricated progress `makeSteps` is written not to do.
   */
  async function loadCapabilities(config) {
    try {
      // Normally handed the payload `bootAccount` already fetched; the fetch here is the fallback
      // for a caller that has none. Three readers each fetching /config is how they drift apart.
      const cfg = config || await (await fetch(BASE + "/config",
        { credentials: "same-origin" })).json();
      state.pdfEnabled = !!(cfg && cfg.pdf);
      state.saveEnabled = !!(cfg && cfg.save);
      state.aiEnabled = !!(cfg && cfg.ai);
      state.voiceEnabled = !!(cfg && cfg.voice);
      state.voiceBirthEnabled = !!(cfg && cfg.voiceBirth);
    } catch (error) {
      state.pdfEnabled = false;
      state.saveEnabled = false;
      state.aiEnabled = false;
      state.voiceEnabled = false;
      state.voiceBirthEnabled = false;
    }
    updateExportUI();
    updateMatchUI();
    updateChatUI();
    updateBirthVoiceUI();
  }

  // --- boot ---------------------------------------------------------------------------------------

  /**
   * Read the section plan once, so the whole checklist is on screen before the first call answers.
   *
   * Server-owned (`readingStructure.sectionPlan` on `/fate_reader/config`, built from the same
   * `PART_TITLES` the payload is built from), and the client keeps no copy of the titles — a second
   * copy here is how the checklist and the page it describes drift apart. Unreachable `/config`
   * simply leaves `sectionPlan` null and the checklist is the two-entry one, which is a shorter
   * list rather than a wrong one.
   */
  async function loadSectionPlan(config) {
    try {
      // The config is normally handed in by `bootAccount`, which has already fetched it for the
      // `save` flag. Two requests for one payload is how two readers of it drift apart, so the
      // fetch here is the fallback for a caller that has none, not the usual path.
      const payload = config || await (await fetch("/fate_reader/config",
        { headers: { Accept: "application/json" } })).json();
      const plan = ((payload || {}).readingStructure || {}).sectionPlan;
      if (plan && plan.length) state.sectionPlan = plan;
      // §57 — the stages inside `Dựng bản đọc`. Read from the same payload for the same reason the
      // section plan is: two fetches of one config is how two readers of it drift apart.
      const build = ((payload || {}).readingStructure || {}).buildPlan;
      if (build && build.length) state.buildPlan = build;
    } catch (error) {
      /* No plan is a shorter checklist, never a broken load. */
    }
  }

  function addSectionSteps(steps) {
    const plan = state.sectionPlan || [];
    plan.forEach((item) => steps.add("section:" + item.id, item.label));
    return plan.length;
  }

  /**
   * Open the inside of the `reading` entry and return the handle both load paths drive it with.
   *
   * The stages are declared here, all of them, before the call goes out — the same rule the
   * top-level checklist follows. A list that grew an entry each time one finished would only ever
   * be telling the reader about work that was already over, which is the failure this whole
   * checklist exists to fix, one level down.
   *
   * With no `buildPlan` (an unreachable `/config`) there is no sub-list and nothing else changes:
   * the load is the one that shipped before, which is a quieter checklist rather than a wrong one.
   */
  function beginBuildSteps(steps, done, total) {
    const plan = state.buildPlan || [];
    const sub = (steps && plan.length) ? steps.sub("reading") : null;
    if (!sub) return { onStage() {}, finish() {}, fail() {} };
    plan.forEach((item) => sub.add(item.id, item.label));
    let settled = 0;
    return {
      onStage(event) {
        if (!event || !event.stage) return;
        // A stage the plan does not name is ignored rather than appended: the server is the one
        // that knows what it builds, and a list that can grow mid-load is not a declared list.
        sub.set(event.stage, event.state === "done" ? "done" : "running");
        if (event.state === "done") {
          settled += 1;
          steps.count(done, total, `dựng bản đọc ${settled}/${plan.length}`);
        }
      },
      // The entry has settled, so its inside is history — the tick on the parent is the record.
      // Leaving eleven ticked sub-lines behind would also follow the box into the reading, where
      // the reader is being shown their reading rather than how it was made.
      finish() { sub.clear(); },
      // A failure keeps the list and marks the stage it stopped on, for the same reason the
      // top-level checklist marks whichever part was running: the error screen should not be the
      // first hint of *where* it stopped.
      fail() {
        const running = sub.running();
        if (running) sub.set(running, "failed");
      },
    };
  }

  async function submit(event) {
    event.preventDefault();
    const birth = {
      day: Number($("fru-day").value),
      month: Number($("fru-month").value),
      year: Number($("fru-year").value),
      hour: Number($("fru-hour").value),
      minute: Number(($("fru-minute") || {}).value || 0),
      gender: $("fru-gender").value,
      viewYear: Number($("fru-view-year").value) || new Date().getFullYear(),
    };
    return cast(birth);
  }

  /** Cast a chart and render its reading. Shared by the form and by the post-sign-in restore. */
  async function cast(birth) {
    screen("loading");
    // A chart cast from the form is not a saved profile until the reader saves it. Clearing this
    // here is what stops a new chart appearing under the previous profile's name, with that
    // profile's rename and delete buttons pointed at it.
    state.savedId = null;
    state.savedName = "";

    // The two parts a cast actually has, named by what each produces. Both are real network calls
    // and the second cannot start until the first lands, so the list is also their true order —
    // then one entry per section of the reading they are going to produce.
    const steps = makeSteps($("fru-loading-steps"));
    steps.add("chart", "Lập lá số");
    steps.add("reading", "Dựng bản đọc");
    const total = 2 + addSectionSteps(steps);
    steps.count(0, total);

    let stage = "chart";
    try {
      stepRunning(steps, "chart");
      const chartResponse = await postJSON("/chart", birth);
      state.chart = chartResponse.chart || chartResponse;
      state.birth = birth;
      state.viewYear = birth.viewYear;
      resetMatch();
      stepDone(steps, "chart");
      steps.count(1, total);

      stage = "reading";
      stepRunning(steps, "reading");
      const build = beginBuildSteps(steps, 1, total);
      let payload;
      try {
        payload = await loadOverview(state.chart, birth.viewYear, false, build.onStage);
      } catch (error) {
        build.fail();
        throw error;
      }
      build.finish();
      stepDone(steps, "reading");
      steps.count(2, total);
      renderReading(payload, steps, 2, total);
    } catch (error) {
      // Mark whichever part was still running, so the error screen is not the first hint that
      // something stopped — the reader can already see *where* it stopped.
      stepFailed(steps, stage);
      fail(error.message);
    }
  }

  /**
   * The arrival payload, from the store when this deploy already built it for this chart.
   *
   * This is the half of the requirement that a reader actually feels: the overview is the several
   * seconds between pressing "Xem" and seeing anything, and on a second visit to the same chart
   * none of it is new work. The stored copy is keyed on `logicVersion`, so it survives an ordinary
   * deploy and is dropped by one that changes what a reading says.
   *
   * `logicVersion` is read *out of the payload* rather than from `/config`, because the payload is
   * the thing being stored — keying it on a version fetched at some other moment is how an entry
   * ends up filed under a deploy that did not build it.
   *
   * `onStage` is how the caller watches the build happen (§57). A stored copy answers with no call
   * at all and therefore reports no stages, which is correct: nothing was built.
   */
  async function loadOverview(chart, year, refresh, onStage) {
    const id = overviewId(chart, year);
    if (!refresh && storeState.version) {
      const stored = storeGet("overview", id);
      if (stored) return stored;
    }
    const payload = await postStream("/user-reading/v2", {
      chart, year, refresh: !!refresh,
    }, onStage);
    // First answer of the visit teaches the store which deploy it is on, and evicts every entry
    // from any other.
    if (payload && payload.logicVersion && payload.logicVersion !== storeState.version) {
      storePrune(payload.logicVersion);
    }
    storeSet("overview", id, payload);
    return payload;
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("fru-form").addEventListener("submit", submit);
    $("fru-error-back").addEventListener("click", () => screen("form"));
    // Back to the doorway, refreshing the list on the way so a profile saved or renamed from the
    // reading is already correct when the reader gets there.
    $("fru-back").addEventListener("click", () => { screen("form"); loadSavedList(); });
    bindMatch();
    applyLanguage();
    const languageGroup = $("fru-lang");
    if (languageGroup) {
      languageGroup.addEventListener("click", (event) => {
        const button = event.target.closest(".fru-lang-btn");
        if (button) setLanguage(button.dataset.lang);
      });
    }
    bindChat();
    bindBirthVoice();
    const exportButton = $("frv2-pdf-export");
    if (exportButton) exportButton.addEventListener("click", exportPdf);
    const shareButton = $("frv2-pdf-share");
    if (shareButton) shareButton.addEventListener("click", () => sharePdf(false));
    const downloadButton = $("frv2-pdf-download");
    if (downloadButton) {
      downloadButton.addEventListener("click", () => {
        const entry = state.pdfFile;
        if (!entry || !entry.file) return;
        saveBlob(entry.file, entry.file.name || pdfFileName());
        pdfStatus("Đã tải file PDF về máy.");
      });
    }

    // --- saved profiles ---
    $("fru-saved-search").addEventListener("input", () => {
      state.savedFilter = $("fru-saved-search").value || "";
      renderSaved();
    });
    $("fru-save-form").addEventListener("submit", saveCurrentProfile);
    [$("fru-save-login"), $("fru-saved-login")].forEach((link) => {
      if (link) link.addEventListener("click", signInToSave);
    });
    $("fru-save-rename").addEventListener("click", () => {
      if (state.savedId) renameSavedProfile(state.savedId, state.savedName);
    });
    $("fru-save-delete").addEventListener("click", () => {
      if (state.savedId) deleteSavedProfile(state.savedId);
    });

    // One boot call. It reads /fate_reader/config once and hands the same payload to the export
    // capability and to the checklist's section plan, so the three readers cannot disagree.
    bootAccount();
  });
})();
