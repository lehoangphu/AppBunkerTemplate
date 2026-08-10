/* MasterBuilder dashboard: a Task builder tab that files a task for an app, and a Queue tab that
   lists the queue and lets you claim by delete. Same-origin fetches, so no token is needed here even
   when the API requires one. */
(function () {
  "use strict";

  const BASE = "/masterbuilder";
  const count = document.getElementById("mb-count");
  const boardError = document.getElementById("mb-board-error");
  const addForm = document.getElementById("mb-add");
  const addNote = document.getElementById("mb-add-note");
  const appSelect = document.getElementById("mb-app");
  const newAppField = document.getElementById("mb-newapp-field");
  const newAppInput = document.getElementById("mb-newapp");
  const instructionInput = document.getElementById("mb-instruction");

  const PER_PAGE = 5;
  // Which page each table is showing (1-based). Reset to 1 on a full reload.
  const pageState = { pending: 1, running: 1, completed: 1 };
  const PAGE_PARAM = { pending: "pendingPage", running: "runningPage", completed: "completedPage" };

  // --- Tabs -----------------------------------------------------------------
  const tabs = {
    builder: {
      tab: document.getElementById("mb-tab-builder"),
      panel: document.getElementById("mb-panel-builder"),
    },
    queue: {
      tab: document.getElementById("mb-tab-queue"),
      panel: document.getElementById("mb-panel-queue"),
    },
  };

  function selectTab(name) {
    Object.keys(tabs).forEach(function (key) {
      const active = key === name;
      tabs[key].tab.classList.toggle("is-active", active);
      tabs[key].tab.setAttribute("aria-selected", active ? "true" : "false");
      tabs[key].panel.hidden = !active;
    });
    if (name === "queue") {
      refresh();
    }
  }

  tabs.builder.tab.addEventListener("click", function () {
    selectTab("builder");
  });
  tabs.queue.tab.addEventListener("click", function () {
    selectTab("queue");
  });

  // --- New-app field toggle -------------------------------------------------
  function syncNewAppField() {
    const isNew = appSelect.value === "__new__";
    newAppField.hidden = !isNew;
    newAppInput.required = isNew;
    if (isNew) {
      newAppInput.focus();
    }
  }
  appSelect.addEventListener("change", syncNewAppField);

  function chosenApp() {
    if (appSelect.value === "__new__") {
      return { name: newAppInput.value.trim(), isNew: true };
    }
    return { name: appSelect.value, isNew: false };
  }

  // --- Shared helpers -------------------------------------------------------
  async function getJson(url, options) {
    const res = await fetch(url, Object.assign({ headers: { "Accept": "application/json" } }, options));
    let body = null;
    try {
      body = await res.json();
    } catch (_e) {
      body = null;
    }
    return { ok: res.ok, status: res.status, body: body };
  }

  function note(el, message, isError) {
    el.textContent = message;
    el.hidden = !message;
    el.classList.toggle("mb-note-warn", !!isError);
  }

  // --- Queue board rendering ------------------------------------------------
  function taskLabel(task) {
    const payload = task.payload || {};
    const wrap = document.createElement("div");
    wrap.className = "mb-cell-task";

    const title = document.createElement("div");
    title.className = "mb-cell-title";
    title.textContent = task.title || payload.app || "(untitled)";
    if (payload.createApp) {
      const badge = document.createElement("span");
      badge.className = "mb-newbadge";
      badge.textContent = "new app";
      title.appendChild(document.createTextNode(" "));
      title.appendChild(badge);
    }
    wrap.appendChild(title);

    if (payload.instruction) {
      const inst = document.createElement("div");
      inst.className = "mb-cell-instruction";
      inst.textContent = payload.instruction;
      wrap.appendChild(inst);
    }

    const id = document.createElement("div");
    id.className = "mb-cell-id";
    id.textContent = task.taskId.slice(0, 8);
    wrap.appendChild(id);
    return wrap;
  }

  function whenFor(board, task) {
    const iso = board === "pending" ? task.createdAt
      : board === "running" ? task.claimedAt
      : task.completedAt;
    return iso ? new Date(iso).toLocaleString() : "";
  }

  // A compact human duration between two ISO timestamps, e.g. "8s", "3m 12s", "1h 5m", "2d 3h".
  function durationBetween(fromIso, toIso) {
    if (!fromIso || !toIso) {
      return "—";
    }
    let ms = new Date(toIso).getTime() - new Date(fromIso).getTime();
    if (isNaN(ms)) {
      return "—";
    }
    if (ms < 0) {
      ms = 0;
    }
    const s = Math.floor(ms / 1000);
    if (s < 60) {
      return s + "s";
    }
    const m = Math.floor(s / 60);
    if (m < 60) {
      return m + "m " + (s % 60) + "s";
    }
    const h = Math.floor(m / 60);
    if (h < 24) {
      return h + "h " + (m % 60) + "m";
    }
    const d = Math.floor(h / 24);
    return d + "d " + (h % 24) + "h";
  }

  // The lifecycle duration shown in each table: how long a task waited before being claimed
  // (Running), and how long it ran before completing (Completed).
  function durationFor(board, task) {
    if (board === "running") {
      return durationBetween(task.createdAt, task.claimedAt);
    }
    if (board === "completed") {
      return durationBetween(task.claimedAt, task.completedAt);
    }
    return "";
  }

  function actionFor(board, task) {
    if (board === "pending") {
      const btn = document.createElement("button");
      btn.className = "mb-btn mb-claim";
      btn.type = "button";
      btn.textContent = "Claim";
      btn.addEventListener("click", function () {
        claimTask(task.taskId);
      });
      return btn;
    }
    if (board === "running") {
      const btn = document.createElement("button");
      btn.className = "mb-btn mb-done";
      btn.type = "button";
      btn.textContent = "Mark done";
      btn.addEventListener("click", function () {
        completeTask(task.taskId);
      });
      return btn;
    }
    return document.createTextNode("");
  }

  function rowFor(board, task) {
    const tr = document.createElement("tr");
    tr.dataset.taskId = task.taskId;

    const tdTask = document.createElement("td");
    tdTask.appendChild(taskLabel(task));
    tr.appendChild(tdTask);

    const tdOwner = document.createElement("td");
    tdOwner.className = "mb-cell-owner";
    tdOwner.textContent = (task.payload && task.payload.owner) || "—";
    tr.appendChild(tdOwner);

    const tdWhen = document.createElement("td");
    tdWhen.className = "mb-col-when";
    tdWhen.textContent = whenFor(board, task);
    tr.appendChild(tdWhen);

    // Running and Completed carry a computed duration column (waiting time / running time).
    if (board === "running" || board === "completed") {
      const tdDur = document.createElement("td");
      tdDur.className = "mb-col-dur";
      tdDur.textContent = durationFor(board, task);
      tr.appendChild(tdDur);
    }

    const tdAct = document.createElement("td");
    tdAct.className = "mb-col-act";
    tdAct.appendChild(actionFor(board, task));
    tr.appendChild(tdAct);
    return tr;
  }

  function renderPager(board, page, pages) {
    const pager = document.querySelector('[data-pager="' + board + '"]');
    pager.innerHTML = "";
    if (pages <= 1) {
      return;
    }
    for (let n = 1; n <= pages; n++) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "mb-page" + (n === page ? " is-current" : "");
      b.textContent = String(n);
      if (n !== page) {
        b.addEventListener("click", function () {
          pageState[board] = n;
          refresh();
        });
      }
      pager.appendChild(b);
    }
  }

  function renderTable(board, data) {
    const tbody = document.querySelector('[data-rows="' + board + '"]');
    const badge = document.querySelector('[data-count="' + board + '"]');
    tbody.innerHTML = "";
    const items = (data && data.items) || [];
    if (items.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.className = "mb-empty-row";
      td.colSpan = 4;
      td.textContent = "Nothing here.";
      tr.appendChild(td);
      tbody.appendChild(tr);
    } else {
      items.forEach(function (task) {
        tbody.appendChild(rowFor(board, task));
      });
    }
    if (badge) {
      badge.textContent = String((data && data.total) || 0);
    }
    // The server clamps the page into range; mirror that back so a delete off the last page settles.
    pageState[board] = (data && data.page) || 1;
    renderPager(board, pageState[board], (data && data.pages) || 1);
  }

  async function refresh() {
    const params = new URLSearchParams({ perPage: String(PER_PAGE) });
    params.set("pendingPage", String(pageState.pending));
    params.set("runningPage", String(pageState.running));
    params.set("completedPage", String(pageState.completed));

    const { ok, body } = await getJson(BASE + "/api/board?" + params.toString());
    if (!ok || !body) {
      boardError.textContent = "The queue is unavailable right now.";
      boardError.hidden = false;
      return;
    }
    boardError.hidden = true;
    const counts = body.counts || {};
    // The tab badge tracks pending tasks specifically.
    count.textContent = String(counts.ready || 0);
    renderTable("pending", body.pending);
    renderTable("running", body.running);
    renderTable("completed", body.completed);
  }

  async function claimTask(taskId) {
    await getJson(BASE + "/api/tasks/" + encodeURIComponent(taskId), { method: "DELETE" });
    // Whether we won it (200) or another agent did (404), it is no longer pending — reload.
    refresh();
  }

  async function completeTask(taskId) {
    await getJson(BASE + "/api/tasks/" + encodeURIComponent(taskId) + "/complete", {
      method: "POST",
    });
    refresh();
  }

  // --- Task builder submit --------------------------------------------------
  addForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    const app = chosenApp();
    const instruction = instructionInput.value.trim();

    if (!app.name) {
      note(addNote, "Choose an app, or name the new app to create.", true);
      return;
    }
    if (!instruction) {
      note(addNote, "A task instruction is required.", true);
      return;
    }

    // The app name is the task title (so the queue reads at a glance); the instruction and the
    // new-app flag ride along in the payload the worker acts on.
    const payload = { app: app.name, instruction: instruction };
    if (app.isNew) {
      payload.createApp = true;
    }

    const { ok, status, body } = await getJson(BASE + "/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({ title: app.name, payload: payload, priority: 0 }),
    });

    if (ok) {
      note(addNote, "Added to the queue.", false);
      instructionInput.value = "";
      appSelect.selectedIndex = 0;
      newAppInput.value = "";
      syncNewAppField();
      refresh();
    } else {
      const message = (body && body.message) || "Could not add the task (" + status + ").";
      note(addNote, message, true);
    }
  });

  document.getElementById("mb-refresh").addEventListener("click", refresh);

  syncNewAppField();
  refresh();
  // Keep the board fresh as other agents drain it, but only while the Queue tab is showing.
  setInterval(function () {
    if (!tabs.queue.panel.hidden) {
      refresh();
    }
  }, 5000);
})();
