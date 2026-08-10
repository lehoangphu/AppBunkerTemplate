/* MasterBuilder dashboard: a Task builder tab that files a task for an app, and a Queue tab that
   lists the queue and lets you claim by delete. Same-origin fetches, so no token is needed here even
   when the API requires one. */
(function () {
  "use strict";

  const BASE = "/masterbuilder";
  const list = document.getElementById("mb-list");
  const count = document.getElementById("mb-count");
  const empty = document.getElementById("mb-empty");
  const addForm = document.getElementById("mb-add");
  const addNote = document.getElementById("mb-add-note");
  const appSelect = document.getElementById("mb-app");
  const newAppField = document.getElementById("mb-newapp-field");
  const newAppInput = document.getElementById("mb-newapp");
  const instructionInput = document.getElementById("mb-instruction");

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

  // --- Queue rendering ------------------------------------------------------
  function taskItem(task) {
    const li = document.createElement("li");
    li.className = "mb-item";
    li.dataset.taskId = task.taskId;

    const prio = document.createElement("span");
    prio.className = "mb-prio";
    prio.textContent = "P" + (task.priority || 0);

    const main = document.createElement("div");
    main.className = "mb-item-main";

    const payload = task.payload || {};

    const title = document.createElement("div");
    title.className = "mb-item-title";
    // The task title is the app name; show a "new app" hint when the task asks for one.
    title.textContent = task.title || payload.app || "(untitled)";
    if (payload.createApp) {
      const badge = document.createElement("span");
      badge.className = "mb-newbadge";
      badge.textContent = "new app";
      title.appendChild(document.createTextNode(" "));
      title.appendChild(badge);
    }

    const meta = document.createElement("div");
    meta.className = "mb-item-meta";
    const when = task.createdAt ? new Date(task.createdAt).toLocaleString() : "";
    meta.textContent = task.taskId.slice(0, 8) + (when ? " · " + when : "");

    main.appendChild(title);
    main.appendChild(meta);

    const instruction = payload.instruction;
    if (instruction) {
      const pre = document.createElement("div");
      pre.className = "mb-item-payload";
      pre.textContent = instruction;
      main.appendChild(pre);
    }

    if (payload.owner) {
      const owner = document.createElement("div");
      owner.className = "mb-item-owner";
      owner.textContent = "Owner: " + payload.owner;
      main.appendChild(owner);
    }

    const claim = document.createElement("button");
    claim.className = "mb-btn mb-claim";
    claim.type = "button";
    claim.textContent = "Claim";
    claim.addEventListener("click", function () {
      claimTask(task.taskId, li);
    });

    li.appendChild(prio);
    li.appendChild(main);
    li.appendChild(claim);
    return li;
  }

  async function refresh() {
    const { ok, body } = await getJson(BASE + "/api/tasks?limit=100");
    if (!ok || !body) {
      note(empty, "The queue is unavailable right now.", true);
      empty.hidden = false;
      list.innerHTML = "";
      count.textContent = "0";
      return;
    }
    const tasks = body.tasks || [];
    count.textContent = String(tasks.length);
    list.innerHTML = "";
    tasks.forEach(function (task) {
      list.appendChild(taskItem(task));
    });
    empty.hidden = tasks.length > 0;
    if (tasks.length === 0) {
      note(empty, "The queue is empty. Add a task in the Task builder, or an agent has claimed them all.", false);
    }
  }

  async function claimTask(taskId, li) {
    const { ok, status } = await getJson(BASE + "/api/tasks/" + encodeURIComponent(taskId), {
      method: "DELETE",
    });
    if (ok) {
      li.remove();
      count.textContent = String(Math.max(0, (parseInt(count.textContent, 10) || 1) - 1));
    } else if (status === 404) {
      // Someone else claimed it first — just drop it from the view.
      li.remove();
    }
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
