/* MasterBuilder dashboard: a Task builder tab that files a task for an app, and a Queue tab that
   lists the queue and lets you claim by delete. Same-origin fetches, so no token is needed here even
   when the API requires one. */
(function () {
  "use strict";

  const BASE = "/masterbuilder";

  // --- Internationalisation (English / Vietnamese) --------------------------
  // A language toggle at the top of the page switches all UI text. Static text carries
  // data-i18n / data-i18n-placeholder / data-i18n-html attributes; dynamic strings built in JS go
  // through t(). The choice is remembered in localStorage so it survives a reload.
  const I18N = {
    en: {
      "lede": "A task queue that agent sessions pull work from. Add tasks here; an agent claims each one by removing it, so two agents never do the same work.",
      "tab.builder": "Task builder",
      "tab.queue": "Queue",
      "builder.heading": "Task builder",
      "builder.signinWarn": "Sign in to see the apps you own and file tasks for them.",
      "field.appName": "App name",
      "option.newApp": "Create a new app…",
      "field.newAppName": "New app name",
      "placeholder.newApp": "Name of the new app to build",
      "field.instruction": "Task instruction",
      "placeholder.instruction": "Describe the work the agent should do",
      "field.pictures": "Pictures",
      "pictures.add": "Add pictures",
      "pictures.hint": "Attach one or more images (optional).",
      "pictures.remove": "Remove",
      "pictures.count": "{count} picture(s) attached",
      "confirm.pictures": "Pictures",
      "err.pictureType": "Only image files can be attached.",
      "err.pictureTooBig": "Each picture must be under 8 MB.",
      "err.pictureCount": "At most 12 pictures may be attached.",
      "err.pictureRead": "A picture could not be read.",
      "btn.addTask": "Add task",
      "queue.heading": "Queue",
      "btn.refresh": "Refresh",
      "col.task": "Task",
      "col.owner": "Owner",
      "col.added": "Added",
      "col.claimed": "Claimed",
      "col.completed": "Completed",
      "col.runDur": "Running",
      "col.waitDur": "Waiting",
      "board.pending": "Pending",
      "board.running": "Running",
      "board.completed": "Completed",
      "confirm.title": "Confirm task",
      "confirm.lede": "Please confirm that you want to add this task.",
      "confirm.app": "App",
      "confirm.instruction": "Task instruction",
      "btn.back": "Back to edit",
      "btn.submit": "Submit",
      "badge.newApp": "new app",
      "task.untitled": "(untitled)",
      "btn.claim": "Claim",
      "btn.markDone": "Mark done",
      "table.empty": "Nothing here.",
      "board.unavailable": "The queue is unavailable right now.",
      "err.chooseApp": "Choose an app, or name the new app to create.",
      "err.instructionRequired": "A task instruction is required.",
      "add.success": "Added to the queue.",
      "add.failure": "Could not add the task ({status}).",
      "talk.prep": "Preparing microphone…",
      "talk.listeningStart": "Listening… speak now, then press “Stop & format”.",
      "talk.listeningPrefix": "Listening… ",
      "talk.recognitionStopped": "Recognition stopped",
      "talk.couldNotStart": "Could not start listening: ",
      "talk.noSpeech": "No speech was recognised. Try again.",
      "talk.formatting": "Formatting your instruction…",
      "talk.updated": "Instruction updated from your dictation.",
      "talk.unavailable": "Speech is unavailable right now.",
      "talk.couldNotFormat": "Could not format the instruction.",
      "fs.open": "Maximize",
      "fs.close": "Minimize",
      "fs.title": "Task instruction",
    },
    vi: {
      "lede": "Hàng đợi công việc để các phiên tác nhân lấy việc. Thêm công việc tại đây; mỗi tác nhân nhận một việc bằng cách gỡ nó khỏi hàng đợi, nên hai tác nhân không bao giờ làm trùng việc.",
      "tab.builder": "Trình tạo công việc",
      "tab.queue": "Hàng đợi",
      "builder.heading": "Trình tạo công việc",
      "builder.signinWarn": "Đăng nhập để xem các ứng dụng bạn sở hữu và tạo công việc cho chúng.",
      "field.appName": "Tên ứng dụng",
      "option.newApp": "Tạo ứng dụng mới…",
      "field.newAppName": "Tên ứng dụng mới",
      "placeholder.newApp": "Tên của ứng dụng mới cần xây dựng",
      "field.instruction": "Nội dung công việc",
      "placeholder.instruction": "Mô tả công việc mà tác nhân cần thực hiện",
      "field.pictures": "Hình ảnh",
      "pictures.add": "Thêm hình ảnh",
      "pictures.hint": "Đính kèm một hoặc nhiều hình ảnh (không bắt buộc).",
      "pictures.remove": "Gỡ bỏ",
      "pictures.count": "Đã đính kèm {count} hình ảnh",
      "confirm.pictures": "Hình ảnh",
      "err.pictureType": "Chỉ có thể đính kèm tệp hình ảnh.",
      "err.pictureTooBig": "Mỗi hình ảnh phải nhỏ hơn 8 MB.",
      "err.pictureCount": "Chỉ có thể đính kèm tối đa 12 hình ảnh.",
      "err.pictureRead": "Không thể đọc một hình ảnh.",
      "btn.addTask": "Thêm công việc",
      "queue.heading": "Hàng đợi",
      "btn.refresh": "Làm mới",
      "col.task": "Công việc",
      "col.owner": "Chủ sở hữu",
      "col.added": "Đã thêm",
      "col.claimed": "Đã nhận",
      "col.completed": "Hoàn thành",
      "col.runDur": "Chạy",
      "col.waitDur": "Chờ",
      "board.pending": "Đang chờ",
      "board.running": "Đang chạy",
      "board.completed": "Đã hoàn thành",
      "confirm.title": "Xác nhận công việc",
      "confirm.lede": "Vui lòng xác nhận rằng bạn muốn thêm công việc này.",
      "confirm.app": "Ứng dụng",
      "confirm.instruction": "Nội dung công việc",
      "btn.back": "Quay lại chỉnh sửa",
      "btn.submit": "Gửi",
      "badge.newApp": "ứng dụng mới",
      "task.untitled": "(chưa có tiêu đề)",
      "btn.claim": "Nhận",
      "btn.markDone": "Đánh dấu xong",
      "table.empty": "Không có gì ở đây.",
      "board.unavailable": "Hàng đợi hiện không khả dụng.",
      "err.chooseApp": "Hãy chọn một ứng dụng, hoặc đặt tên cho ứng dụng mới cần tạo.",
      "err.instructionRequired": "Cần có nội dung công việc.",
      "add.success": "Đã thêm vào hàng đợi.",
      "add.failure": "Không thể thêm công việc ({status}).",
      "talk.prep": "Đang chuẩn bị micro…",
      "talk.listeningStart": "Đang nghe… hãy nói, rồi nhấn “Dừng & định dạng”.",
      "talk.listeningPrefix": "Đang nghe… ",
      "talk.recognitionStopped": "Nhận dạng đã dừng",
      "talk.couldNotStart": "Không thể bắt đầu nghe: ",
      "talk.noSpeech": "Không nhận được giọng nói. Hãy thử lại.",
      "talk.formatting": "Đang định dạng nội dung của bạn…",
      "talk.updated": "Đã cập nhật nội dung từ giọng nói của bạn.",
      "talk.unavailable": "Dịch vụ giọng nói hiện không khả dụng.",
      "talk.couldNotFormat": "Không thể định dạng nội dung.",
      "fs.open": "Phóng to",
      "fs.close": "Thu nhỏ",
      "fs.title": "Nội dung công việc",
    },
  };

  const LANG_KEY = "mb-lang";
  let lang = "en";
  try {
    const saved = window.localStorage.getItem(LANG_KEY);
    if (saved === "en" || saved === "vi") {
      lang = saved;
    }
  } catch (_e) {
    /* localStorage may be unavailable */
  }

  function t(key, vars) {
    const table = I18N[lang] || I18N.en;
    let s = table[key];
    if (s === undefined) {
      s = (I18N.en[key] !== undefined) ? I18N.en[key] : key;
    }
    if (vars) {
      Object.keys(vars).forEach(function (name) {
        s = s.replace("{" + name + "}", vars[name]);
      });
    }
    return s;
  }

  function applyStaticI18n() {
    document.documentElement.setAttribute("lang", lang);
    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      el.textContent = t(el.getAttribute("data-i18n"));
    });
    document.querySelectorAll("[data-i18n-html]").forEach(function (el) {
      el.innerHTML = t(el.getAttribute("data-i18n-html"));
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
      el.setAttribute("placeholder", t(el.getAttribute("data-i18n-placeholder")));
    });
    document.querySelectorAll("[data-i18n-title]").forEach(function (el) {
      el.setAttribute("title", t(el.getAttribute("data-i18n-title")));
    });
    document.querySelectorAll("[data-i18n-aria]").forEach(function (el) {
      el.setAttribute("aria-label", t(el.getAttribute("data-i18n-aria")));
    });
  }

  const count = document.getElementById("mb-count");
  const boardError = document.getElementById("mb-board-error");
  const addForm = document.getElementById("mb-add");
  const addNote = document.getElementById("mb-add-note");
  const appSelect = document.getElementById("mb-app");
  const newAppField = document.getElementById("mb-newapp-field");
  const newAppInput = document.getElementById("mb-newapp");
  const instructionInput = document.getElementById("mb-instruction");

  // Attached pictures. Each entry: { name, mimeType, dataUrl }. Kept in DOM-independent state so
  // the same list survives re-renders (language toggle) and is what gets posted with the task.
  const pictureInput = document.getElementById("mb-pictures");
  const pictureList = document.getElementById("mb-pictures-list");
  const pictureCount = document.getElementById("mb-pictures-count");
  const pictureError = document.getElementById("mb-pictures-error");
  const confirmPicsWrap = document.getElementById("mb-confirm-pics-wrap");
  const confirmPics = document.getElementById("mb-confirm-pics");
  const MAX_PICTURES = 12;
  const MAX_PICTURE_BYTES = 8 * 1024 * 1024;
  let attachedPictures = [];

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

    // Show only the task title, prefixed with the target app name in bold. The app name comes from
    // the payload (falling back to the task's title, which is conventionally the app name); the
    // task title is the auto-generated short summary. Older tasks with no taskTitle show just the
    // bold app name.
    const title = document.createElement("div");
    title.className = "mb-cell-title";

    const appName = payload.app || task.title;
    if (appName) {
      const app = document.createElement("strong");
      app.className = "mb-cell-appname";
      app.textContent = appName;
      title.appendChild(app);
    }

    const taskTitle = payload.taskTitle;
    if (taskTitle) {
      if (appName) {
        title.appendChild(document.createTextNode(" "));
      }
      title.appendChild(document.createTextNode(taskTitle));
    } else if (!appName) {
      title.appendChild(document.createTextNode(t("task.untitled")));
    }

    if (payload.createApp) {
      const badge = document.createElement("span");
      badge.className = "mb-newbadge";
      badge.textContent = t("badge.newApp");
      title.appendChild(document.createTextNode(" "));
      title.appendChild(badge);
    }
    wrap.appendChild(title);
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
      btn.textContent = t("btn.claim");
      btn.addEventListener("click", function () {
        claimTask(task.taskId);
      });
      return btn;
    }
    if (board === "running") {
      const btn = document.createElement("button");
      btn.className = "mb-btn mb-done";
      btn.type = "button";
      btn.textContent = t("btn.markDone");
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
      td.textContent = t("table.empty");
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
      boardError.textContent = t("board.unavailable");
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

  // --- Attached pictures ----------------------------------------------------
  // Pictures are read in the browser to base64 data URLs and posted alongside the instruction, so
  // a task carries both a description and any number of images. They are kept in `attachedPictures`
  // and re-rendered as a thumbnail list with per-item remove buttons.
  function readFileAsDataUrl(file) {
    return new Promise(function (resolve, reject) {
      const reader = new FileReader();
      reader.onload = function () { resolve(reader.result); };
      reader.onerror = function () { reject(reader.error); };
      reader.readAsDataURL(file);
    });
  }

  function renderPictures() {
    pictureList.innerHTML = "";
    attachedPictures.forEach(function (pic, index) {
      const li = document.createElement("li");
      li.className = "mb-pic";

      const img = document.createElement("img");
      img.className = "mb-pic-thumb";
      img.src = pic.dataUrl;
      img.alt = pic.name || "";
      li.appendChild(img);

      const name = document.createElement("span");
      name.className = "mb-pic-name";
      name.textContent = pic.name || "";
      li.appendChild(name);

      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "mb-btn mb-btn-icon mb-pic-remove";
      remove.textContent = "×";
      remove.setAttribute("aria-label", t("pictures.remove"));
      remove.title = t("pictures.remove");
      remove.addEventListener("click", function () {
        attachedPictures.splice(index, 1);
        renderPictures();
      });
      li.appendChild(remove);

      pictureList.appendChild(li);
    });

    if (attachedPictures.length) {
      note(pictureCount, t("pictures.count", { count: attachedPictures.length }), false);
    } else {
      note(pictureCount, "", false);
    }
  }

  async function onPicturesChosen(files) {
    note(pictureError, "", true);
    const chosen = Array.from(files || []);
    for (let i = 0; i < chosen.length; i += 1) {
      const file = chosen[i];
      if (!file.type || file.type.indexOf("image/") !== 0) {
        note(pictureError, t("err.pictureType"), true);
        continue;
      }
      if (file.size > MAX_PICTURE_BYTES) {
        note(pictureError, t("err.pictureTooBig"), true);
        continue;
      }
      if (attachedPictures.length >= MAX_PICTURES) {
        note(pictureError, t("err.pictureCount"), true);
        break;
      }
      try {
        const dataUrl = await readFileAsDataUrl(file);
        attachedPictures.push({ name: file.name, mimeType: file.type, dataUrl: dataUrl });
      } catch (_e) {
        note(pictureError, t("err.pictureRead"), true);
      }
    }
    renderPictures();
    // Reset the input so choosing the same file again still fires a change event.
    pictureInput.value = "";
  }

  if (pictureInput) {
    pictureInput.addEventListener("change", function (event) {
      onPicturesChosen(event.target.files);
    });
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
      note(addNote, t("err.chooseApp"), true);
      return;
    }
    if (!instruction) {
      note(addNote, t("err.instructionRequired"), true);
      return;
    }

    // The app name is the task title (so the queue reads at a glance); the instruction and the
    // new-app flag ride along in the payload the worker acts on. Attached pictures are posted as a
    // top-level `pictures` array of data URLs, stored separately from the payload.
    const payload = { app: app.name, instruction: instruction };
    if (app.isNew) {
      payload.createApp = true;
    }
    pendingTask = { title: app.name, payload: payload, priority: 0 };
    if (attachedPictures.length) {
      pendingTask.pictures = attachedPictures.map(function (pic) {
        return { dataUrl: pic.dataUrl, filename: pic.name };
      });
    }

    openConfirm(app.name, instruction);
  });

  function openConfirm(appName, instruction) {
    confirmApp.textContent = appName;
    confirmInstruction.textContent = instruction;
    confirmPics.innerHTML = "";
    if (attachedPictures.length) {
      attachedPictures.forEach(function (pic) {
        const img = document.createElement("img");
        img.className = "mb-confirm-pic";
        img.src = pic.dataUrl;
        img.alt = pic.name || "";
        confirmPics.appendChild(img);
      });
      confirmPicsWrap.hidden = false;
    } else {
      confirmPicsWrap.hidden = true;
    }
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
      note(addNote, t("add.success"), false);
      instructionInput.value = "";
      appSelect.selectedIndex = 0;
      newAppInput.value = "";
      attachedPictures = [];
      renderPictures();
      note(pictureError, "", true);
      syncNewAppField();
      pendingTask = null;
      refresh();
    } else {
      const message = (body && body.message) || t("add.failure", { status: status });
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

  // The Azure Speech authorization token lives ~10 minutes and is minted once, when listening
  // starts. Continuous recognition that outlives it — a long dictation, or even a short one begun a
  // while after the token was minted (the mic-permission prompt, thinking pauses) — is dropped with
  // an authentication error on the SDK's next internal reconnect, which is what broke "Talk to edit"
  // on long (multi-minute) input. Re-mint well before expiry and hand the recognizer the fresh
  // token, so a recording of any length — five minutes and beyond — keeps going.
  const TOKEN_REFRESH_MS = 4 * 60 * 1000; // 4 min, comfortably inside the 10-min token lifetime.

  const talk = {
    supported: false,
    sdk: null,
    recognizer: null,
    listening: false,
    busy: false,
    chunks: [],
    langCounts: {},
    refreshTimer: null,
  };

  function stopTokenRefresh() {
    if (talk.refreshTimer) {
      clearInterval(talk.refreshTimer);
      talk.refreshTimer = null;
    }
  }

  // Periodically mint a fresh Speech token and hand it to the live recognizer so its connection
  // never lapses mid-recording. A failed tick is non-fatal — the current token is still valid and
  // the next tick retries before it expires.
  function startTokenRefresh(recognizer) {
    stopTokenRefresh();
    talk.refreshTimer = setInterval(async function () {
      if (talk.recognizer !== recognizer) {
        stopTokenRefresh();
        return;
      }
      try {
        const res = await getJson(BASE + "/speech/token", { method: "POST" });
        if (res.ok && res.body && res.body.token && talk.recognizer === recognizer) {
          recognizer.authorizationToken = res.body.token;
        }
      } catch (_e) {
        /* transient; the still-valid token carries us to the next attempt */
      }
    }, TOKEN_REFRESH_MS);
  }

  function talkNote(message, isError) {
    talkStatus.textContent = message || "";
    talkStatus.hidden = !message;
    talkStatus.classList.toggle("mb-note-warn", !!isError);
  }

  function setTalkState(listening) {
    talk.listening = listening;
    talkBtn.classList.toggle("is-listening", listening);
    talkBtn.setAttribute("aria-pressed", listening ? "true" : "false");
    talkBtn.querySelector(".mb-talk-label").textContent = listening ? t("talk.stop") : t("talk.label");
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
    talkNote(t("talk.prep"), false);
    try {
      const tokenRes = await getJson(BASE + "/speech/token", { method: "POST" });
      if (!tokenRes.ok || !tokenRes.body || !tokenRes.body.token) {
        const msg = (tokenRes.body && tokenRes.body.message) || t("talk.unavailable");
        talkNote(msg, true);
        talk.busy = false;
        return;
      }
      const sdk = await loadSdk();
      const config = sdk.SpeechConfig.fromAuthorizationToken(
        tokenRes.body.token,
        tokenRes.body.region
      );
      // Recognise both English and Vietnamese automatically, rather than a single fixed language.
      // Continuous language identification lets the speaker switch between the two mid-dictation;
      // Azure allows up to four candidate languages in this mode and we use two.
      config.setProperty(
        sdk.PropertyId.SpeechServiceConnection_LanguageIdMode,
        "Continuous"
      );
      const autoDetect = sdk.AutoDetectSourceLanguageConfig.fromLanguages([
        "en-US",
        "vi-VN",
      ]);
      const audio = sdk.AudioConfig.fromDefaultMicrophoneInput();
      const recognizer = sdk.SpeechRecognizer.FromConfig(config, autoDetect, audio);

      talk.chunks = [];
      talk.langCounts = {};
      recognizer.recognized = function (_s, e) {
        if (e.result && e.result.reason === sdk.ResultReason.RecognizedSpeech && e.result.text) {
          talk.chunks.push(e.result.text);
          // Remember which language each chunk was recognised in, weighted by its length, so we can
          // tell the server the dominant language and have the formatted instruction match it
          // (Vietnamese speech -> a Vietnamese instruction).
          try {
            const detected = sdk.AutoDetectSourceLanguageResult.fromResult(e.result);
            const detectedLang = detected && detected.language ? detected.language : "";
            if (detectedLang) {
              const weight = e.result.text.length || 1;
              talk.langCounts[detectedLang] = (talk.langCounts[detectedLang] || 0) + weight;
            }
          } catch (_e) {
            /* language identification is best-effort */
          }
          talkNote(t("talk.listeningPrefix") + "“" + talk.chunks.join(" ").slice(-80) + "”", false);
        }
      };
      recognizer.canceled = function (_s, e) {
        stopTokenRefresh();
        talkNote(t("talk.recognitionStopped") + (e && e.errorDetails ? ": " + e.errorDetails : "."), true);
      };

      recognizer.startContinuousRecognitionAsync(
        function () {
          talk.recognizer = recognizer;
          startTokenRefresh(recognizer);
          setTalkState(true);
          talkNote(t("talk.listeningStart"), false);
          talk.busy = false;
        },
        function (err) {
          talkNote(t("talk.couldNotStart") + err, true);
          talk.busy = false;
        }
      );
    } catch (err) {
      talkNote(t("talk.couldNotStart") + (err && err.message ? err.message : err), true);
      talk.busy = false;
    }
  }

  function stopListening() {
    stopTokenRefresh();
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
    // Resolve the dominant recognised language (weighted by how much was said in each) so the
    // formatter writes the instruction in the same language the speaker used.
    let detectedLang = "";
    let bestWeight = -1;
    Object.keys(talk.langCounts).forEach(function (code) {
      if (talk.langCounts[code] > bestWeight) {
        bestWeight = talk.langCounts[code];
        detectedLang = code;
      }
    });
    talk.langCounts = {};
    const language = /^vi/i.test(detectedLang) ? "vi" : (detectedLang ? "en" : "");
    if (!transcript) {
      talkNote(t("talk.noSpeech"), true);
      talk.busy = false;
      return;
    }

    talkNote(t("talk.formatting"), false);
    const existing = instructionInput.value.trim();
    const res = await getJson(BASE + "/api/format", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({ transcript: transcript, existing: existing, language: language }),
    });

    if (res.ok && res.body && res.body.instruction) {
      instructionInput.value = res.body.instruction;
      talkNote(t("talk.updated"), false);
    } else {
      const msg = (res.body && res.body.message) || t("talk.couldNotFormat");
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
  // --- Full-screen instruction editor --------------------------------------
  // A maximize button grows the instruction editor to fill the screen for easier review of a long
  // instruction. To avoid duplicating the textarea (and re-wiring Talk-to-edit), we physically move
  // the whole instruction group — the textarea and the Talk-to-edit row — into the overlay while
  // maximized, then move it back to its home in the form when minimized.
  const fsOverlay = document.getElementById("mb-fs");
  const fsBody = document.getElementById("mb-fs-body");
  const fsOpenBtn = document.getElementById("mb-fs-open");
  const fsCloseBtn = document.getElementById("mb-fs-close");
  const instructionGroup = document.getElementById("mb-instruction-group");
  const groupHome = instructionGroup.parentNode;
  const groupAnchor = instructionGroup.nextSibling;

  function openFullscreen() {
    if (!fsOverlay.hidden) {
      return;
    }
    fsBody.appendChild(instructionGroup);
    fsOverlay.hidden = false;
    document.body.classList.add("mb-modal-open");
    instructionInput.focus();
  }

  function closeFullscreen() {
    if (fsOverlay.hidden) {
      return;
    }
    groupHome.insertBefore(instructionGroup, groupAnchor);
    fsOverlay.hidden = true;
    if (confirmOverlay.hidden) {
      document.body.classList.remove("mb-modal-open");
    }
    instructionInput.focus();
  }

  fsOpenBtn.addEventListener("click", openFullscreen);
  fsCloseBtn.addEventListener("click", closeFullscreen);
  fsOverlay.addEventListener("click", function (event) {
    if (event.target === fsOverlay) {
      closeFullscreen();
    }
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !fsOverlay.hidden) {
      closeFullscreen();
    }
  });

  // --- Language toggle ------------------------------------------------------
  const langButtons = Array.prototype.slice.call(document.querySelectorAll(".mb-lang-btn"));

  function reflectLangButtons() {
    langButtons.forEach(function (btn) {
      const active = btn.getAttribute("data-lang") === lang;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  function setLang(next) {
    if (next !== "en" && next !== "vi") {
      return;
    }
    lang = next;
    try {
      window.localStorage.setItem(LANG_KEY, lang);
    } catch (_e) {
      /* ignore */
    }
    applyStaticI18n();
    reflectLangButtons();
    // Keep the talk button label in sync with its listening state, and re-render the board so the
    // dynamically built cells (Claim / Mark done / empty-state) pick up the new language.
    if (talk.listening !== undefined) {
      setTalkState(talk.listening);
    }
    if (!tabs.queue.panel.hidden) {
      refresh();
    }
    // Re-render the attached-pictures list so its remove labels and count pick up the new language.
    renderPictures();
  }

  langButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      setLang(btn.getAttribute("data-lang"));
    });
  });

  applyStaticI18n();
  reflectLangButtons();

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
