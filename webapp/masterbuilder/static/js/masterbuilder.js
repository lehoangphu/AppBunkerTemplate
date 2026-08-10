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

  // Talk-to-edit controls (revealed only when the server reports the capability).
  const talkRow = document.getElementById("mb-talk-row");
  const talkBtn = document.getElementById("mb-talk");
  const talkStatus = document.getElementById("mb-talk-status");

  // Confirm overlay.
  const confirmOverlay = document.getElementById("mb-confirm");
  const confirmApp = document.getElementById("mb-confirm-app");
  const confirmInstruction = document.getElementById("mb-confirm-instruction");
  const confirmSubmit = document.getElementById("mb-confirm-submit");
  const confirmBack = document.getElementById("mb-confirm-back");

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

    // The auto-generated short task title represents the task at a glance; fall back to the app
    // name (older tasks filed before titles existed carry none).
    const title = document.createElement("div");
    title.className = "mb-cell-title";
    title.textContent = payload.taskTitle || task.title || payload.app || "(untitled)";
    if (payload.createApp) {
      const badge = document.createElement("span");
      badge.className = "mb-newbadge";
      badge.textContent = "new app";
      title.appendChild(document.createTextNode(" "));
      title.appendChild(badge);
    }
    wrap.appendChild(title);

    // Keep the target app visible as a secondary label whenever the title is the generated one
    // (so it isn't the same string shown twice).
    if (payload.taskTitle && payload.app) {
      const app = document.createElement("div");
      app.className = "mb-cell-app";
      app.textContent = payload.app;
      wrap.appendChild(app);
    }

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

    // Completed carries two computed duration columns: how long it ran (claimed → completed),
    // then how long it waited before running (created → claimed). Running and Pending have none.
    if (board === "completed") {
      const tdRun = document.createElement("td");
      tdRun.className = "mb-col-dur";
      tdRun.textContent = durationBetween(task.claimedAt, task.completedAt);
      tr.appendChild(tdRun);

      const tdWait = document.createElement("td");
      tdWait.className = "mb-col-dur";
      tdWait.textContent = durationBetween(task.createdAt, task.claimedAt);
      tr.appendChild(tdWait);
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
      td.colSpan = board === "completed" ? 6 : 4;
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
  // The "Add task" button does not file immediately: it opens a confirmation overlay showing the
  // final app + instruction, and only "Submit" there actually posts to the queue.
  let pendingTask = null;

  addForm.addEventListener("submit", function (event) {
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
    pendingTask = { title: app.name, payload: payload, priority: 0 };

    openConfirm(app.name, instruction);
  });

  function openConfirm(appName, instruction) {
    confirmApp.textContent = appName;
    confirmInstruction.textContent = instruction;
    confirmOverlay.hidden = false;
    document.body.classList.add("mb-modal-open");
    confirmSubmit.focus();
  }

  function closeConfirm() {
    confirmOverlay.hidden = true;
    document.body.classList.remove("mb-modal-open");
  }

  confirmBack.addEventListener("click", function () {
    closeConfirm();
    instructionInput.focus();
  });

  confirmOverlay.addEventListener("click", function (event) {
    // A click on the backdrop (outside the card) behaves like "Back to edit".
    if (event.target === confirmOverlay) {
      closeConfirm();
      instructionInput.focus();
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !confirmOverlay.hidden) {
      closeConfirm();
      instructionInput.focus();
    }
  });

  confirmSubmit.addEventListener("click", async function () {
    if (!pendingTask) {
      closeConfirm();
      return;
    }
    confirmSubmit.disabled = true;
    const { ok, status, body } = await getJson(BASE + "/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify(pendingTask),
    });
    confirmSubmit.disabled = false;
    closeConfirm();

    if (ok) {
      note(addNote, "Added to the queue.", false);
      instructionInput.value = "";
      appSelect.selectedIndex = 0;
      newAppInput.value = "";
      syncNewAppField();
      pendingTask = null;
      refresh();
    } else {
      const message = (body && body.message) || "Could not add the task (" + status + ").";
      note(addNote, message, true);
    }
  });

  document.getElementById("mb-refresh").addEventListener("click", refresh);

  // --- Talk to edit ---------------------------------------------------------
  // Dictate into the instruction box: recognise speech in the browser with a short-lived Azure
  // Speech token, then hand the transcript to the server's LLM, which shapes it into a task
  // instruction (summarising fresh, or building on top of whatever is already in the box).
  //
  // The Speech SDK is served from our own static folder rather than pulled from a third-party CDN
  // at runtime. jsdelivr's ESM (`+esm`) transform of this package is unreliable and was failing
  // with "Failed to fetch dynamically imported module", which killed the feature. The vendored
  // classic browser bundle is loaded on demand and exposes the SDK as `window.SpeechSDK`.
  const SDK_URL = talkBtn ? talkBtn.getAttribute("data-sdk-url") : "";

  const talk = {
    supported: false,
    sdk: null,
    recognizer: null,
    listening: false,
    busy: false,
    chunks: [],
  };

  function talkNote(message, isError) {
    talkStatus.textContent = message || "";
    talkStatus.hidden = !message;
    talkStatus.classList.toggle("mb-note-warn", !!isError);
  }

  function setTalkState(listening) {
    talk.listening = listening;
    talkBtn.classList.toggle("is-listening", listening);
    talkBtn.setAttribute("aria-pressed", listening ? "true" : "false");
    talkBtn.querySelector(".mb-talk-label").textContent = listening ? "Stop & format" : "Talk to edit";
  }

  async function loadSdk() {
    if (talk.sdk) {
      return talk.sdk;
    }
    // Already present (e.g. a second click)?
    if (window.SpeechSDK) {
      talk.sdk = window.SpeechSDK;
      return talk.sdk;
    }
    if (!SDK_URL) {
      throw new Error("Speech SDK URL is missing.");
    }
    talk.sdk = await new Promise(function (resolve, reject) {
      const existing = document.querySelector('script[data-mb-speech-sdk="1"]');
      if (existing) {
        existing.addEventListener("load", function () {
          window.SpeechSDK ? resolve(window.SpeechSDK) : reject(new Error("Speech SDK failed to initialise."));
        });
        existing.addEventListener("error", function () {
          reject(new Error("Failed to load the Speech SDK."));
        });
        if (window.SpeechSDK) {
          resolve(window.SpeechSDK);
        }
        return;
      }
      const script = document.createElement("script");
      script.src = SDK_URL;
      script.async = true;
      script.setAttribute("data-mb-speech-sdk", "1");
      script.onload = function () {
        window.SpeechSDK ? resolve(window.SpeechSDK) : reject(new Error("Speech SDK failed to initialise."));
      };
      script.onerror = function () {
        reject(new Error("Failed to load the Speech SDK."));
      };
      document.head.appendChild(script);
    });
    return talk.sdk;
  }

  async function startListening() {
    if (talk.busy) {
      return;
    }
    talk.busy = true;
    talkNote("Preparing microphone…", false);
    try {
      const tokenRes = await getJson(BASE + "/speech/token", { method: "POST" });
      if (!tokenRes.ok || !tokenRes.body || !tokenRes.body.token) {
        const msg = (tokenRes.body && tokenRes.body.message) || "Speech is unavailable right now.";
        talkNote(msg, true);
        talk.busy = false;
        return;
      }
      const sdk = await loadSdk();
      const config = sdk.SpeechConfig.fromAuthorizationToken(
        tokenRes.body.token,
        tokenRes.body.region
      );
      config.speechRecognitionLanguage = "en-US";
      const audio = sdk.AudioConfig.fromDefaultMicrophoneInput();
      const recognizer = new sdk.SpeechRecognizer(config, audio);

      talk.chunks = [];
      recognizer.recognized = function (_s, e) {
        if (e.result && e.result.reason === sdk.ResultReason.RecognizedSpeech && e.result.text) {
          talk.chunks.push(e.result.text);
          talkNote("Listening… “" + talk.chunks.join(" ").slice(-80) + "”", false);
        }
      };
      recognizer.canceled = function (_s, e) {
        talkNote("Recognition stopped" + (e && e.errorDetails ? ": " + e.errorDetails : "."), true);
      };

      recognizer.startContinuousRecognitionAsync(
        function () {
          talk.recognizer = recognizer;
          setTalkState(true);
          talkNote("Listening… speak now, then press “Stop & format”.", false);
          talk.busy = false;
        },
        function (err) {
          talkNote("Could not start listening: " + err, true);
          talk.busy = false;
        }
      );
    } catch (err) {
      talkNote("Could not start listening: " + (err && err.message ? err.message : err), true);
      talk.busy = false;
    }
  }

  function stopListening() {
    return new Promise(function (resolve) {
      const recognizer = talk.recognizer;
      if (!recognizer) {
        resolve();
        return;
      }
      recognizer.stopContinuousRecognitionAsync(
        function () {
          try {
            recognizer.close();
          } catch (_e) {
            /* already closed */
          }
          talk.recognizer = null;
          resolve();
        },
        function () {
          talk.recognizer = null;
          resolve();
        }
      );
    });
  }

  async function stopAndFormat() {
    if (talk.busy) {
      return;
    }
    talk.busy = true;
    setTalkState(false);
    await stopListening();

    const transcript = talk.chunks.join(" ").trim();
    talk.chunks = [];
    if (!transcript) {
      talkNote("No speech was recognised. Try again.", true);
      talk.busy = false;
      return;
    }

    talkNote("Formatting your instruction…", false);
    const existing = instructionInput.value.trim();
    const res = await getJson(BASE + "/api/format", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({ transcript: transcript, existing: existing }),
    });

    if (res.ok && res.body && res.body.instruction) {
      instructionInput.value = res.body.instruction;
      talkNote("Instruction updated from your dictation.", false);
    } else {
      const msg = (res.body && res.body.message) || "Could not format the instruction.";
      talkNote(msg, true);
    }
    talk.busy = false;
  }

  talkBtn.addEventListener("click", function () {
    if (talk.listening) {
      stopAndFormat();
    } else {
      startListening();
    }
  });

  async function initTalkToEdit() {
    const { ok, body } = await getJson(BASE + "/config");
    if (ok && body && body.talkToEdit) {
      talk.supported = true;
      talkRow.hidden = false;
    }
  }
  initTalkToEdit();

  syncNewAppField();
  refresh();
  // Keep the board fresh as other agents drain it, but only while the Queue tab is showing.
  setInterval(function () {
    if (!tabs.queue.panel.hidden) {
      refresh();
    }
  }, 5000);
})();
