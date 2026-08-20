/* MasterBuilder dashboard: a Task builder tab that files a task for an app, and a Queue tab that
   lists the queue and supports signed-in bulk actions. Same-origin fetches, so no token is
   needed here even when the API requires one. */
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
      "tab.stat": "Stat",
      "builder.heading": "Task builder",
      "builder.signinWarn": "Sign in to see the apps you own and file tasks for them.",
      "field.appName": "App name",
      "field.model": "Selected LLM Model",
      "advanced.heading": "Advanced",
      "option.anyModel": "Any available model",
      "model.hint": "Choices come from registered agents with a fresh heartbeat.",
      "agents.heading": "Registered agents",
      "agents.hint": "Online agents appear here while they send heartbeats.",
      "agents.empty": "No agents are registered.",
      "agents.available": "Available",
      "agents.busy": "Busy",
      "agents.unavailable": "The agent directory is unavailable right now.",
      "option.newApp": "Create a new app…",
      "field.newAppName": "New app name",
      "placeholder.newApp": "Name of the new app to build",
      "field.instruction": "Task instruction",
      "placeholder.instruction": "Describe the work the agent should do",
      "talk.label": "Talk to edit",
      "talk.stop": "Stop & format",
      "field.files": "Files",
      "files.add": "Add files",
      "files.hint": "Attach one or more files — pictures, audio, PDFs (optional).",
      "files.remove": "Remove",
      "files.count": "{count} file(s) attached",
      "confirm.files": "Files",
      "err.fileTooBig": "Each file must be under {mb} MB.",
      "err.fileTotalTooBig": "All files together must be under {mb} MB.",
      "err.fileCount": "At most {count} files may be attached.",
      "err.fileRead": "A file could not be read.",
      "btn.addTask": "Add task",
      "btn.refresh": "Refresh",
      "col.task": "Task",
      "col.owner": "Owner",
      "col.added": "Added",
      "col.claimed": "Claimed",
      "col.completed": "Completed",
      "col.runDur": "Running",
      "col.waitDur": "Waiting",
      "col.cost": "Cost",
      "col.tokens": "tokens",
      "col.model": "Model that ran this task",
      "col.modelUnknown": "Model not recorded — the worker completed without identifying itself.",
      "report.title": "Completion report",
      "report.close": "Close",
      "report.openHint": "Double-click to read the completion report",
      "report.noneHint": "Double-click to open — this task has no completion report",
      "report.none": "This task has no completion report. It was finished either before reports were recorded, or by a worker that did not send one.",
      "report.original": "Original task",
      "report.loading": "Loading the report…",
      "report.error": "Could not load the report ({status}).",
      "board.pending": "Pending",
      "board.running": "Running",
      "board.completed": "Completed",
      "bulk.action": "Action",
      "bulk.requeue": "Requeue",
      "bulk.complete": "Mark as done",
      "bulk.remove": "Remove",
      "bulk.apply": "Apply",
      "bulk.clear": "Clear",
      "bulk.selected": "{n} selected",
      "bulk.selectTask": "Select task",
      "bulk.selectAll": "Select all visible tasks",
      "bulk.confirmRequeue": "Requeue {n} selected task(s)?",
      "bulk.confirmComplete": "Mark {n} selected task(s) as done?",
      "bulk.confirmRemove": "Remove {n} selected task(s)? This cannot be undone.",
      "bulk.failure": "Could not update tasks ({status}).",
      "confirm.title": "Confirm task",
      "confirm.lede": "Please confirm that you want to add this task.",
      "confirm.app": "App",
      "confirm.model": "Model",
      "confirm.instruction": "Task instruction",
      "btn.back": "Back to edit",
      "btn.submit": "Submit",
      "badge.newApp": "new app",
      "badge.requeued": "requeued ×{n}",
      "badge.requeuedTitle": "Requeued {n} time(s) after its agent stopped sending heartbeats.",
      "badge.silent": "no heartbeat",
      "badge.silentTitle": "No heartbeat for {mins} min — this task is requeued after {limit} min of silence.",
      "task.untitled": "(untitled)",
      "table.empty": "Nothing here.",
      "board.unavailable": "The queue is unavailable right now.",
      "board.stalledModels": "Nothing is listening. {n} task(s) queued (oldest {mins} min) for {models}, and no agent running that model is alive.",
      "board.stalledNone": "Nothing is listening. {n} task(s) queued (oldest {mins} min) and no agent is alive.",
      "board.emailDegraded": "Owner email failed over: {down} not answering, so notifications are going out through {serving}. The primary is retried automatically.",
      "board.emailDown": "Owner email is failing: no ACS resource is answering ({down}), and there is nothing left to fall back to.",
      "err.chooseApp": "Choose an app, or name the new app to create.",
      "err.instructionRequired": "A task instruction is required.",
      "add.success": "Added to the queue.",
      "add.failure": "Could not add the task ({status}).",
      "talk.prep": "Preparing microphone…",
      "talk.listeningStart": "Listening… speak now, then press “Stop & format”.",
      "talk.listeningStartMic": "Listening on {device}… speak now, then press “Stop & format”.",
      "talk.micIndicator": "Using {device} for the microphone",
      "talk.micSwitched": "Switched to {device}.",
      "talk.micSwitchedBack": "Switched back to the built-in microphone.",
      "talk.waveAria": "Live microphone waveform",
      "talk.transcriptAria": "Live transcript",
      "talk.transcriptEmpty": "Your words appear here as you speak.",
      "talk.recognitionStopped": "Recognition stopped",
      "talk.couldNotStart": "Could not start listening: ",
      "talk.noSpeech": "No speech was recognised. Try again.",
      "talk.formatting": "Formatting your instruction…",
      "talk.updated": "Instruction updated from your dictation.",
      "talk.unavailable": "Speech is unavailable right now.",
      "talk.couldNotFormat": "Could not format the instruction.",
      "fs.open": "Maximize",
      "fs.close": "Minimize",
      "clear.label": "Clear the instruction",
      "fs.title": "Task instruction",
      "stat.heading": "Statistics",
      "stat.tzNote": "Time buckets are in UTC.",
      "stat.total": "Total tasks",
      "stat.ready": "Pending",
      "stat.running": "Running",
      "stat.done": "Completed",
      "stat.apps": "Apps",
      "stat.users": "Users",
      "stat.avgComplete": "Avg. run time",
      "stat.cost": "Total cost",
      "stat.costMeasured": "measured",
      "stat.costEstimated": "estimated",
      "stat.costEstimatedRuntime": "Estimated from run time, not from model usage — this worker did not report what it spent.",
      "stat.costCredits": "{credits} credits measured",
      "stat.perApp": "Tasks per app",
      "stat.byDay": "By day",
      "stat.byWeek": "By week",
      "stat.byUser": "By user",
      "stat.doneShort": "done",
      "stat.createdN": "{n} created",
      "stat.completedN": "{n} completed",
      "stat.empty": "No data yet.",
      "stat.unavailable": "Statistics are unavailable right now.",
    },
    vi: {
      "lede": "Hàng đợi công việc để các phiên tác nhân lấy việc. Thêm công việc tại đây; mỗi tác nhân nhận một việc bằng cách gỡ nó khỏi hàng đợi, nên hai tác nhân không bao giờ làm trùng việc.",
      "tab.builder": "Trình tạo công việc",
      "tab.queue": "Hàng đợi",
      "tab.stat": "Thống kê",
      "builder.heading": "Trình tạo công việc",
      "builder.signinWarn": "Đăng nhập để xem các ứng dụng bạn sở hữu và tạo công việc cho chúng.",
      "field.appName": "Tên ứng dụng",
      "field.model": "Mô hình LLM đã chọn",
      "advanced.heading": "Nâng cao",
      "option.anyModel": "Bất kỳ mô hình khả dụng",
      "model.hint": "Lựa chọn lấy từ các tác nhân đã đăng ký còn gửi heartbeat.",
      "agents.heading": "Tác nhân đã đăng ký",
      "agents.hint": "Tác nhân trực tuyến xuất hiện khi vẫn gửi heartbeat.",
      "agents.empty": "Chưa có tác nhân nào được đăng ký.",
      "agents.available": "Đang khả dụng",
      "agents.busy": "Đang bận",
      "agents.unavailable": "Danh bạ tác nhân hiện không khả dụng.",
      "option.newApp": "Tạo ứng dụng mới…",
      "field.newAppName": "Tên ứng dụng mới",
      "placeholder.newApp": "Tên của ứng dụng mới cần xây dựng",
      "field.instruction": "Nội dung công việc",
      "placeholder.instruction": "Mô tả công việc mà tác nhân cần thực hiện",
      "talk.label": "Nói để chỉnh sửa",
      "talk.stop": "Dừng & định dạng",
      "field.files": "Tệp đính kèm",
      "files.add": "Thêm tệp",
      "files.hint": "Đính kèm một hoặc nhiều tệp — hình ảnh, âm thanh, PDF (không bắt buộc).",
      "files.remove": "Gỡ bỏ",
      "files.count": "Đã đính kèm {count} tệp",
      "confirm.files": "Tệp đính kèm",
      "err.fileTooBig": "Mỗi tệp phải nhỏ hơn {mb} MB.",
      "err.fileTotalTooBig": "Tổng dung lượng các tệp phải nhỏ hơn {mb} MB.",
      "err.fileCount": "Chỉ có thể đính kèm tối đa {count} tệp.",
      "err.fileRead": "Không thể đọc một tệp.",
      "btn.addTask": "Thêm công việc",
      "btn.refresh": "Làm mới",
      "col.task": "Công việc",
      "col.owner": "Chủ sở hữu",
      "col.added": "Đã thêm",
      "col.claimed": "Đã nhận",
      "col.completed": "Hoàn thành",
      "col.runDur": "Chạy",
      "col.waitDur": "Chờ",
      "col.cost": "Chi phí",
      "col.tokens": "token",
      "col.model": "Mô hình đã chạy công việc này",
      "col.modelUnknown": "Không ghi nhận mô hình — tác nhân hoàn thành mà không khai danh tính.",
      "report.title": "Báo cáo hoàn thành",
      "report.close": "Đóng",
      "report.openHint": "Nhấp đúp để đọc báo cáo hoàn thành",
      "report.noneHint": "Nhấp đúp để mở — công việc này không có báo cáo hoàn thành",
      "report.none": "Công việc này không có báo cáo hoàn thành. Nó được hoàn tất trước khi báo cáo được ghi lại, hoặc do một tác nhân không gửi báo cáo.",
      "report.original": "Nội dung công việc gốc",
      "report.loading": "Đang tải báo cáo…",
      "report.error": "Không tải được báo cáo ({status}).",
      "board.pending": "Đang chờ",
      "board.running": "Đang chạy",
      "board.completed": "Đã hoàn thành",
      "bulk.action": "Thao tác",
      "bulk.requeue": "Xếp lại",
      "bulk.complete": "Đánh dấu đã xong",
      "bulk.remove": "Xóa",
      "bulk.apply": "Áp dụng",
      "bulk.clear": "Bỏ chọn",
      "bulk.selected": "Đã chọn {n}",
      "bulk.selectTask": "Chọn công việc",
      "bulk.selectAll": "Chọn tất cả công việc đang hiển thị",
      "bulk.confirmRequeue": "Xếp lại {n} công việc đã chọn?",
      "bulk.confirmComplete": "Đánh dấu {n} công việc đã chọn là đã xong?",
      "bulk.confirmRemove": "Xóa {n} công việc đã chọn? Không thể hoàn tác.",
      "bulk.failure": "Không thể cập nhật công việc ({status}).",
      "confirm.title": "Xác nhận công việc",
      "confirm.lede": "Vui lòng xác nhận rằng bạn muốn thêm công việc này.",
      "confirm.app": "Ứng dụng",
      "confirm.model": "Mô hình",
      "confirm.instruction": "Nội dung công việc",
      "btn.back": "Quay lại chỉnh sửa",
      "btn.submit": "Gửi",
      "badge.newApp": "ứng dụng mới",
      "badge.requeued": "xếp lại ×{n}",
      "badge.requeuedTitle": "Đã xếp lại hàng đợi {n} lần sau khi tác nhân ngừng gửi tín hiệu.",
      "badge.silent": "mất tín hiệu",
      "badge.silentTitle": "Không có tín hiệu trong {mins} phút — công việc sẽ được xếp lại sau {limit} phút im lặng.",
      "task.untitled": "(chưa có tiêu đề)",
      "table.empty": "Không có gì ở đây.",
      "board.unavailable": "Hàng đợi hiện không khả dụng.",
      "board.stalledModels": "Không có tác nhân nào đang lắng nghe. {n} công việc đang chờ (lâu nhất {mins} phút) cho {models}, và không có tác nhân nào chạy mô hình đó còn sống.",
      "board.stalledNone": "Không có tác nhân nào đang lắng nghe. {n} công việc đang chờ (lâu nhất {mins} phút) và không có tác nhân nào còn sống.",
      "board.emailDegraded": "Email cho chủ ứng dụng đã chuyển dự phòng: {down} không phản hồi, nên thông báo đang gửi qua {serving}. Hệ thống sẽ tự thử lại tài nguyên chính.",
      "board.emailDown": "Email cho chủ ứng dụng đang lỗi: không tài nguyên ACS nào phản hồi ({down}), và không còn tài nguyên dự phòng nào.",
      "err.chooseApp": "Hãy chọn một ứng dụng, hoặc đặt tên cho ứng dụng mới cần tạo.",
      "err.instructionRequired": "Cần có nội dung công việc.",
      "add.success": "Đã thêm vào hàng đợi.",
      "add.failure": "Không thể thêm công việc ({status}).",
      "talk.prep": "Đang chuẩn bị micro…",
      "talk.listeningStart": "Đang nghe… hãy nói, rồi nhấn “Dừng & định dạng”.",
      "talk.listeningStartMic": "Đang nghe qua {device}… hãy nói, rồi nhấn “Dừng & định dạng”.",
      "talk.micIndicator": "Đang dùng micro của {device}",
      "talk.micSwitched": "Đã chuyển sang {device}.",
      "talk.micSwitchedBack": "Đã chuyển lại micro tích hợp.",
      "talk.waveAria": "Dạng sóng micro trực tiếp",
      "talk.transcriptAria": "Bản ghi trực tiếp",
      "talk.transcriptEmpty": "Lời bạn nói sẽ hiện ở đây.",
      "talk.recognitionStopped": "Nhận dạng đã dừng",
      "talk.couldNotStart": "Không thể bắt đầu nghe: ",
      "talk.noSpeech": "Không nhận được giọng nói. Hãy thử lại.",
      "talk.formatting": "Đang định dạng nội dung của bạn…",
      "talk.updated": "Đã cập nhật nội dung từ giọng nói của bạn.",
      "talk.unavailable": "Dịch vụ giọng nói hiện không khả dụng.",
      "talk.couldNotFormat": "Không thể định dạng nội dung.",
      "fs.open": "Phóng to",
      "fs.close": "Thu nhỏ",
      "clear.label": "Xoá nội dung hướng dẫn",
      "fs.title": "Nội dung công việc",
      "stat.heading": "Thống kê",
      "stat.tzNote": "Các mốc thời gian theo giờ UTC.",
      "stat.total": "Tổng công việc",
      "stat.ready": "Đang chờ",
      "stat.running": "Đang chạy",
      "stat.done": "Hoàn thành",
      "stat.apps": "Ứng dụng",
      "stat.users": "Người dùng",
      "stat.avgComplete": "TG chạy TB",
      "stat.cost": "Tổng chi phí",
      "stat.costMeasured": "đã đo",
      "stat.costEstimated": "ước tính",
      "stat.costEstimatedRuntime": "Ước tính theo thời gian chạy, không phải theo mức dùng mô hình — tác nhân này không báo chi phí thực.",
      "stat.costCredits": "đã đo {credits} tín dụng",
      "stat.perApp": "Công việc theo ứng dụng",
      "stat.byDay": "Theo ngày",
      "stat.byWeek": "Theo tuần",
      "stat.byUser": "Theo người dùng",
      "stat.doneShort": "xong",
      "stat.createdN": "{n} đã tạo",
      "stat.completedN": "{n} hoàn thành",
      "stat.empty": "Chưa có dữ liệu.",
      "stat.unavailable": "Thống kê hiện không khả dụng.",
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
  const stalledNote = document.getElementById("mb-stalled");
  const emailNote = document.getElementById("mb-email-health");
  const addForm = document.getElementById("mb-add");
  const addNote = document.getElementById("mb-add-note");
  const appSelect = document.getElementById("mb-app");
  const modelSelect = document.getElementById("mb-model");
  const newAppField = document.getElementById("mb-newapp-field");
  const newAppInput = document.getElementById("mb-newapp");
  const instructionInput = document.getElementById("mb-instruction");
  const agentsDetails = document.getElementById("mb-agents");
  const agentsList = document.getElementById("mb-agents-list");
  const agentsError = document.getElementById("mb-agents-error");
  const confirmModel = document.getElementById("mb-confirm-model");
  const advancedDetails = document.getElementById("mb-advanced");

  // Attached files. Each entry: { name, mimeType, size, dataUrl }. Kept in DOM-independent state
  // so the same list survives re-renders (language toggle) and is what gets posted with the task.
  // Any type is allowed — a screenshot, a voice memo, a PDF — so the limits below are about size,
  // never about what the file is.
  const fileInput = document.getElementById("mb-files");
  const fileList = document.getElementById("mb-files-list");
  const fileCount = document.getElementById("mb-files-count");
  const fileError = document.getElementById("mb-files-error");
  const confirmFilesWrap = document.getElementById("mb-confirm-files-wrap");
  const confirmFiles = document.getElementById("mb-confirm-files");
  // Defaults that match store.py. Overwritten from /config on load, so the browser and the server
  // never disagree about what will be accepted (see initTalkToEdit).
  let maxFiles = 12;
  let maxFileBytes = 16 * 1024 * 1024;
  let maxTotalFileBytes = 32 * 1024 * 1024;
  let attachedFiles = [];

  // Talk-to-edit controls (revealed only when the server reports the capability).
  const talkRow = document.getElementById("mb-talk-row");
  const talkBtn = document.getElementById("mb-talk");
  const talkStatus = document.getElementById("mb-talk-status");
  const talkWave = document.getElementById("mb-talk-wave");
  const talkWaveBars = document.getElementById("mb-talk-wave-bars");
  const talkTranscript = document.getElementById("mb-talk-transcript");
  const talkTranscriptFinal = document.getElementById("mb-talk-transcript-final");
  const talkTranscriptPartial = document.getElementById("mb-talk-transcript-partial");
  const talkTranscriptEmpty = document.getElementById("mb-talk-transcript-empty");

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
  const selectedTaskIds = new Set();
  const bulkActions = document.getElementById("mb-bulk-actions");
  const bulkSelectedCount = document.getElementById("mb-selected-count");
  const bulkAction = document.getElementById("mb-bulk-action");
  const bulkApply = document.getElementById("mb-bulk-apply");
  const bulkClear = document.getElementById("mb-bulk-clear");
  const canManageQueue = bulkActions && !bulkActions.hidden;
  // Mirrors the server's task stale timeout (30 minutes by default); refreshed from /config.
  let staleTimeoutSeconds = 30 * 60;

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
    stat: {
      tab: document.getElementById("mb-tab-stat"),
      panel: document.getElementById("mb-panel-stat"),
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
    if (name === "stat") {
      loadStats();
    }
  }

  tabs.builder.tab.addEventListener("click", function () {
    selectTab("builder");
  });
  tabs.queue.tab.addEventListener("click", function () {
    selectTab("queue");
  });
  tabs.stat.tab.addEventListener("click", function () {
    selectTab("stat");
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

  // Remember which app was last selected/filed so the picker defaults back to it — across a page
  // reload and a browser restart — instead of snapping to the first app every time. Persisted in
  // localStorage under APP_KEY; "__new__" is never persisted (a reload should not reopen the
  // create-a-new-app field), and a stored name is only restored when it is still a real option.
  const APP_KEY = "mb-app-selected";

  function persistApp(name) {
    if (!name || name === "__new__") {
      return;
    }
    try {
      window.localStorage.setItem(APP_KEY, name);
    } catch (_e) {
      /* localStorage may be unavailable */
    }
  }

  function selectApp(name) {
    if (!name) {
      return false;
    }
    const match = Array.prototype.slice.call(appSelect.options).some(function (opt) {
      return opt.value === name && opt.value !== "__new__";
    });
    if (match) {
      appSelect.value = name;
      return true;
    }
    return false;
  }

  function restoreApp() {
    let saved = null;
    try {
      saved = window.localStorage.getItem(APP_KEY);
    } catch (_e) {
      saved = null;
    }
    if (saved) {
      selectApp(saved);
    }
  }

  appSelect.addEventListener("change", function () {
    syncNewAppField();
    persistApp(appSelect.value);
  });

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

  function renderAgents(data) {
    if (!agentsList) {
      return;
    }
    agentsList.innerHTML = "";
    const items = (data && data.agents) || [];
    if (!items.length) {
      const empty = document.createElement("li");
      empty.className = "mb-note";
      empty.textContent = t("agents.empty");
      agentsList.appendChild(empty);
    } else {
      items.forEach(function (agent) {
        const item = document.createElement("li");
        item.className = "mb-agent";
        const main = document.createElement("span");
        main.className = "mb-agent-main";
        const name = document.createElement("strong");
        name.textContent = agent.name || agent.agentId || "—";
        main.appendChild(name);
        const model = document.createElement("span");
        model.className = "mb-agent-model";
        model.textContent = agent.model || "—";
        main.appendChild(model);
        item.appendChild(main);
        const state = document.createElement("span");
        const available = agent.status ? agent.status === "available" : !!agent.available;
        state.className = "mb-agent-state " + (available ? "is-available" : "is-busy");
        state.textContent = t(available ? "agents.available" : "agents.busy");
        item.appendChild(state);
        agentsList.appendChild(item);
      });
    }

    if (!modelSelect) {
      return;
    }
    const selected = modelSelect.value;
    modelSelect.innerHTML = "";
    const any = document.createElement("option");
    any.value = "";
    any.textContent = t("option.anyModel");
    modelSelect.appendChild(any);
    (data && data.models || []).forEach(function (model) {
      const option = document.createElement("option");
      option.value = model;
      option.textContent = model;
      modelSelect.appendChild(option);
    });
    if (selected && Array.prototype.some.call(modelSelect.options, function (opt) {
      return opt.value === selected;
    })) {
      modelSelect.value = selected;
    }
  }

  let agentsLoading = false;

  async function loadAgents() {
    if (agentsLoading) {
      return;
    }
    agentsLoading = true;
    try {
      const result = await getJson(BASE + "/api/agents");
      if (!result.ok || !result.body) {
        note(agentsError, t("agents.unavailable"), true);
        return;
      }
      note(agentsError, "", true);
      renderAgents(result.body);
    } finally {
      agentsLoading = false;
    }
  }

  if (agentsDetails) {
    agentsDetails.addEventListener("toggle", function () {
      if (agentsDetails.open) {
        loadAgents();
      }
    });
  }
  loadAgents();

  // --- Queue board rendering ------------------------------------------------
  function taskLabel(board, task) {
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

    // A task that has been requeued after its agent went silent carries that history, so a task
    // that keeps killing its worker is visible rather than quietly cycling through the queue.
    const staleCount = task.staleCount || 0;
    if (staleCount > 0) {
      const badge = document.createElement("span");
      badge.className = "mb-stalebadge";
      badge.textContent = t("badge.requeued", { n: staleCount });
      badge.title = t("badge.requeuedTitle", { n: staleCount });
      title.appendChild(document.createTextNode(" "));
      title.appendChild(badge);
    }

    // A running task whose worker has stopped heartbeating is about to be requeued — say so before
    // it happens, so the board explains itself rather than a task appearing to jump backwards.
    if (board === "running") {
      const silentSeconds = secondsSince(task.heartbeatAt || task.claimedAt);
      if (silentSeconds !== null && silentSeconds > staleTimeoutSeconds / 2) {
        const badge = document.createElement("span");
        badge.className = "mb-stalebadge";
        badge.textContent = t("badge.silent");
        badge.title = t("badge.silentTitle", {
          mins: Math.floor(silentSeconds / 60),
          limit: Math.round(staleTimeoutSeconds / 60),
        });
        title.appendChild(document.createTextNode(" "));
        title.appendChild(badge);
      }
    }
    wrap.appendChild(title);
    return wrap;
  }

  // Seconds since an ISO timestamp, or null when it is missing/unparseable.
  function secondsSince(iso) {
    if (!iso) {
      return null;
    }
    const ms = Date.now() - new Date(iso).getTime();
    if (isNaN(ms)) {
      return null;
    }
    return Math.max(0, Math.floor(ms / 1000));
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

  function syncSelectionUi() {
    const selected = selectedTaskIds.size;
    if (bulkSelectedCount) {
      bulkSelectedCount.textContent = t("bulk.selected", { n: selected });
    }
    if (bulkActions && canManageQueue) {
      bulkActions.hidden = selected === 0;
    }
    document.querySelectorAll(".mb-select-all").forEach(function (selectAll) {
      const board = selectAll.dataset.board;
      const boxes = Array.prototype.slice.call(
        document.querySelectorAll('[data-rows="' + board + '"] .mb-task-select')
      );
      const checked = boxes.filter(function (box) { return box.checked; }).length;
      selectAll.checked = boxes.length > 0 && checked === boxes.length;
      selectAll.indeterminate = checked > 0 && checked < boxes.length;
    });
  }

  function clearSelection() {
    selectedTaskIds.clear();
    document.querySelectorAll(".mb-task-select, .mb-select-all").forEach(function (box) {
      box.checked = false;
      box.indeterminate = false;
    });
    syncSelectionUi();
  }

  function selectVisible(board, checked) {
    document.querySelectorAll('[data-rows="' + board + '"] .mb-task-select').forEach(function (box) {
      box.checked = checked;
      if (checked) {
        selectedTaskIds.add(box.dataset.taskId);
      } else {
        selectedTaskIds.delete(box.dataset.taskId);
      }
    });
    syncSelectionUi();
  }

  document.querySelectorAll(".mb-select-all").forEach(function (selectAll) {
    selectAll.addEventListener("change", function () {
      selectVisible(selectAll.dataset.board, selectAll.checked);
    });
  });

  if (bulkClear) {
    bulkClear.addEventListener("click", clearSelection);
  }

  async function applyBulkAction() {
    if (!canManageQueue || selectedTaskIds.size === 0) {
      return;
    }
    const action = bulkAction.value;
    const ids = Array.from(selectedTaskIds);
    const message = action === "requeue"
      ? t("bulk.confirmRequeue", { n: ids.length })
      : action === "complete"
        ? t("bulk.confirmComplete", { n: ids.length })
        : t("bulk.confirmRemove", { n: ids.length });
    if (!window.confirm(message)) {
      return;
    }
    bulkApply.disabled = true;
    const result = await getJson(BASE + "/api/tasks/bulk", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: action, taskIds: ids }),
    });
    bulkApply.disabled = false;
    if (!result.ok) {
      boardError.textContent = (result.body && result.body.message)
        || t("bulk.failure", { status: result.status });
      boardError.hidden = false;
      return;
    }
    clearSelection();
    await refresh();
  }

  if (bulkApply) {
    bulkApply.addEventListener("click", applyBulkAction);
  }

  function rowFor(board, task) {
    const tr = document.createElement("tr");
    tr.dataset.taskId = task.taskId;

    const tdSelect = document.createElement("td");
    tdSelect.className = "mb-col-select";
    const checkbox = document.createElement("input");
    checkbox.className = "mb-task-select";
    checkbox.type = "checkbox";
    checkbox.dataset.taskId = task.taskId;
    checkbox.checked = selectedTaskIds.has(task.taskId);
    checkbox.setAttribute("aria-label", t("bulk.selectTask"));
    checkbox.addEventListener("change", function () {
      if (checkbox.checked) {
        selectedTaskIds.add(task.taskId);
      } else {
        selectedTaskIds.delete(task.taskId);
      }
      syncSelectionUi();
    });
    tdSelect.appendChild(checkbox);
    tr.appendChild(tdSelect);

    const tdTask = document.createElement("td");
    tdTask.appendChild(taskLabel(board, task));
    tr.appendChild(tdTask);

    const tdOwner = document.createElement("td");
    tdOwner.className = "mb-cell-owner";
    tdOwner.textContent = (task.payload && task.payload.owner) || "—";
    tr.appendChild(tdOwner);

    const tdWhen = document.createElement("td");
    tdWhen.className = "mb-col-when";
    const whenLabel = document.createElement("div");
    whenLabel.textContent = whenFor(board, task);
    tdWhen.appendChild(whenLabel);
    // Pending and Running show the model here because there is nowhere else for it: it says which
    // model the task is filed against, and which one is holding it. Completed does not — its cost
    // cell now carries the model beside what that model actually cost, which is where the number
    // and the name are worth reading together. Printing it twice on one row just made the row wider.
    if (board !== "completed") {
      const modelLabel = document.createElement("div");
      modelLabel.className = "mb-when-model";
      modelLabel.textContent = task.model || t("option.anyModel");
      tdWhen.appendChild(modelLabel);
    }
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

      // Per-task cost, priced the same way as the Stat tab total, with the measured credit figure
      // below it because two adjacent tasks priced $4.00 and $5.00 look like placeholders until
      // you can see that they are 400.37 and 499.71 credits of real, recorded spend.
      const tdCost = document.createElement("td");
      tdCost.className = "mb-col-cost";
      const costLabel = document.createElement("div");
      costLabel.className = "mb-cost-value";
      const costUsd = typeof task.costUsd === "number" ? task.costUsd : 0;
      const tokenLabel = typeof task.tokensUsed === "number"
        ? " · " + task.tokensUsed.toLocaleString() + " " + t("col.tokens")
        : "";
      costLabel.textContent = (task.costMeasured ? "" : "~") + fmtUsdPrecise(costUsd) + tokenLabel;
      tdCost.appendChild(costLabel);
      if (!task.costMeasured) {
        tdCost.classList.add("is-estimated");
        // Say what the estimate is *of*. It prices wall-clock time, not model usage, so on a task
        // that spent forty minutes waiting for CI it is not a small error — it is a different
        // quantity. Calling it "estimated" alone let it be read as an approximate LLM bill.
        tdCost.title = t("stat.costEstimatedRuntime");
      } else {
        const credits = typeof task.creditsUsed === "number" ? task.creditsUsed : 0;
        const creditLabel = document.createElement("div");
        creditLabel.className = "mb-cost-credits";
        creditLabel.textContent = t("stat.costCredits", { credits: fmtCredits(credits) });
        tdCost.appendChild(creditLabel);
        tdCost.title = t("stat.costMeasured");
      }
      // Which model actually ran it. Recorded server-side from the completing agent's registration,
      // so it is the model that did the work rather than the one the task was filed against — the
      // two differ whenever a task is queued as "any model".
      const modelLabel = document.createElement("div");
      modelLabel.className = "mb-cost-model";
      if (task.model) {
        modelLabel.textContent = task.model;
        modelLabel.title = t("col.model");
      } else {
        // Not "any model" — that is what a *pending* task means. On a finished one it means the
        // worker completed without identifying itself, so the row lost its audit trail.
        modelLabel.textContent = "—";
        modelLabel.title = t("col.modelUnknown");
      }
      tdCost.appendChild(modelLabel);
      tr.appendChild(tdCost);

      // Double-click opens the worker's completion report — the same account it emailed the owner,
      // for someone who would rather read it here. Only Completed rows have one, so only they get
      // the affordance. A double-click is invisible on its own, hence the cursor and the tooltip.
      tr.classList.add("mb-row-report");
      tr.title = task.hasReport ? t("report.openHint") : t("report.noneHint");
      tr.addEventListener("dblclick", function () {
        openReport(task.taskId, tr);
      });
      // Keyboard equivalent: a row reachable only by double-click cannot be opened without a mouse.
      tr.tabIndex = 0;
      tr.setAttribute("role", "button");
      tr.setAttribute("aria-label", t("report.openHint"));
      tr.addEventListener("keydown", function (event) {
        if (event.key === "Enter" || event.key === " ") {
          // Not when the focus is on the row's own checkbox — space must still toggle selection.
          if (event.target !== tr) {
            return;
          }
          event.preventDefault();
          openReport(task.taskId, tr);
        }
      });
    }

    return tr;
  }

  // Which page buttons to draw. A pager that draws one button per page is fine at three pages and
  // breaks the layout at twenty-eight: `.mb-pager` is a flex row, `.mb-tablewrap` is a flex item
  // whose automatic min-width is its content's, so an unbounded row of buttons widens the wrapper
  // past the card and — because the row is right-aligned — spills off the *left* edge, straight
  // across the card border. That is what mobile landscape showed at 28 pages.
  //
  // So the count is bounded at the source instead of being left to the stylesheet to absorb: first
  // page, last page, the current page and its immediate neighbours, with a gap marker standing in
  // for each run that is skipped. Never more than seven controls, whatever the page count.
  function pageWindow(page, pages) {
    const wanted = new Set([1, pages, page - 1, page, page + 1]);
    const shown = [];
    for (let n = 1; n <= pages; n++) {
      if (wanted.has(n)) {
        shown.push(n);
      }
    }
    const out = [];
    shown.forEach(function (n, i) {
      // A run of exactly one skipped page costs the same width as the gap marker, so draw the page.
      if (i > 0 && n - shown[i - 1] === 2) {
        out.push(shown[i - 1] + 1);
      } else if (i > 0 && n - shown[i - 1] > 2) {
        out.push(null);
      }
      out.push(n);
    });
    return out;
  }

  function renderPager(board, page, pages) {
    const pager = document.querySelector('[data-pager="' + board + '"]');
    pager.innerHTML = "";
    if (pages <= 1) {
      return;
    }
    pageWindow(page, pages).forEach(function (n) {
      if (n === null) {
        const gap = document.createElement("span");
        gap.className = "mb-page-gap";
        gap.setAttribute("aria-hidden", "true");
        gap.textContent = "…";
        pager.appendChild(gap);
        return;
      }
      const b = document.createElement("button");
      b.type = "button";
      b.className = "mb-page" + (n === page ? " is-current" : "");
      b.textContent = String(n);
      if (n === page) {
        b.setAttribute("aria-current", "page");
      } else {
        b.addEventListener("click", function () {
          pageState[board] = n;
          refresh();
        });
      }
      pager.appendChild(b);
    });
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
      td.colSpan = board === "completed" ? 7 : 4;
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
    // The server clamps the page into range; mirror that back so a bulk action off the last page settles.
    pageState[board] = (data && data.page) || 1;
    renderPager(board, pageState[board], (data && data.pages) || 1);
    syncSelectionUi();
  }

  // A queue with work in it and nothing alive to claim it is the failure this banner exists for.
  // It reads exactly like a healthy queue from the Pending table — rows sit there looking normal —
  // and the only way anyone found out was by noticing hours later that a task had never moved.
  // `stalled` is computed server-side from live agent registrations, so this is a fact, not a guess.
  function renderStalled(queue) {
    if (!stalledNote) {
      return;
    }
    if (!queue || !queue.stalled) {
      stalledNote.hidden = true;
      return;
    }
    const models = queue.unservedModels || [];
    const mins = Math.floor((queue.readyOldestAgeSeconds || 0) / 60);
    stalledNote.textContent = models.length
      ? t("board.stalledModels", { n: queue.ready, mins: mins, models: models.join(", ") })
      : t("board.stalledNone", { n: queue.ready, mins: mins });
    stalledNote.hidden = false;
  }

  // The owner notification is sent by the server over a pool of ACS resources that prefers the
  // primary and falls back to the backup on its own. That fallback is *silent by construction* —
  // the mail still goes out — so without this banner a primary could stay dead for weeks with
  // nothing anywhere to say so. `degraded` is a fact the pool learned from real sends, not a probe.
  function renderEmailHealth(email) {
    if (!emailNote) {
      return;
    }
    if (!email || !email.configured || !email.degraded) {
      emailNote.hidden = true;
      return;
    }
    const down = (email.resources || [])
      .filter(function (r) {
        return !r.healthy;
      })
      .map(function (r) {
        return r.name + " (" + r.role + ")";
      });
    emailNote.textContent = email.serving
      ? t("board.emailDegraded", { down: down.join(", "), serving: email.serving })
      : t("board.emailDown", { down: down.join(", ") });
    emailNote.hidden = false;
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
    renderStalled(body.queue);
    renderEmailHealth(body.email);
    const counts = body.counts || {};
    // The tab badge tracks pending tasks specifically.
    count.textContent = String(counts.ready || 0);
    renderTable("pending", body.pending);
    renderTable("running", body.running);
    renderTable("completed", body.completed);
  }

  // --- Stat tab -------------------------------------------------------------
  // A read-only dashboard over the whole queue: overall usage cards, a tasks-per-app table, and a
  // segmented breakdown that switches between per-day, per-week and per-user views. All data comes
  // from a single GET /api/stats; the segmented control only re-renders what is already loaded.
  const statError = document.getElementById("mb-stat-error");
  const statCards = document.getElementById("mb-stat-cards");
  const statApp = document.getElementById("mb-stat-app");
  const statViewEl = document.getElementById("mb-stat-view");
  const statSegs = Array.prototype.slice.call(document.querySelectorAll("#mb-panel-stat .mb-seg"));
  let statData = null;
  let statView = "day";

  function statCard(labelKey, value) {
    const card = document.createElement("div");
    card.className = "mb-stat-card";
    const v = document.createElement("div");
    v.className = "mb-stat-num";
    v.textContent = String(value);
    const l = document.createElement("div");
    l.className = "mb-stat-label";
    l.textContent = t(labelKey);
    card.appendChild(v);
    card.appendChild(l);
    return card;
  }

  function fmtDuration(seconds) {
    if (seconds === null || seconds === undefined) {
      return "—";
    }
    const s = Math.round(seconds);
    if (s < 60) {
      return s + "s";
    }
    const m = Math.floor(s / 60);
    if (m < 60) {
      return m + "m " + (s % 60) + "s";
    }
    const h = Math.floor(m / 60);
    return h + "h " + (m % 60) + "m";
  }

  // A labelled row with a proportional bar. `segments` is [{value, cls}], drawn stacked; the label
  // to the right shows the raw numbers.
  function barRow(label, segments, max, valueText) {
    const row = document.createElement("div");
    row.className = "mb-bar-row";

    const name = document.createElement("div");
    name.className = "mb-bar-label";
    name.textContent = label;
    name.title = label;
    row.appendChild(name);

    const track = document.createElement("div");
    track.className = "mb-bar-track";
    segments.forEach(function (seg) {
      if (seg.value > 0) {
        const fill = document.createElement("span");
        fill.className = "mb-bar-fill " + seg.cls;
        fill.style.width = (max > 0 ? (seg.value / max) * 100 : 0) + "%";
        track.appendChild(fill);
      }
    });
    row.appendChild(track);

    const val = document.createElement("div");
    val.className = "mb-bar-value";
    val.textContent = valueText;
    row.appendChild(val);
    return row;
  }

  function fmtUsd(amount) {
    const n = (typeof amount === "number" && isFinite(amount)) ? amount : 0;
    return "$" + n.toFixed(2);
  }

  // Money to the cent, except for an amount that is real but smaller than a cent: a task measured at
  // 0.32 credits genuinely cost $0.0032, and printing "$0.00" makes tracked spend look untracked.
  function fmtUsdPrecise(amount) {
    const n = (typeof amount === "number" && isFinite(amount)) ? amount : 0;
    if (n > 0 && n < 0.01) {
      return "$" + n.toFixed(4);
    }
    return "$" + n.toFixed(2);
  }

  // Credits carry two decimals (1 credit = 1 cent), dropping a trailing ".00" so whole figures stay
  // easy to scan.
  function fmtCredits(credits) {
    const n = (typeof credits === "number" && isFinite(credits)) ? credits : 0;
    return n.toFixed(2).replace(/\.00$/, "");
  }

  function renderStatCards() {
    statCards.innerHTML = "";
    const totals = (statData && statData.totals) || {};
    statCards.appendChild(statCard("stat.total", totals.total || 0));
    statCards.appendChild(statCard("stat.ready", totals.ready || 0));
    statCards.appendChild(statCard("stat.running", totals.running || 0));
    statCards.appendChild(statCard("stat.done", totals.done || 0));
    statCards.appendChild(statCard("stat.apps", totals.apps || 0));
    statCards.appendChild(statCard("stat.users", totals.users || 0));
    // Say where the cost number came from: real reported spend, or the runtime estimate. A total
    // mixing both is worth distinguishing, so the label names how many tasks were actually measured.
    const measured = totals.costMeasuredTasks || 0;
    const costLabel = measured > 0
      ? t("stat.cost") + " · " + measured + " " + t("stat.costMeasured")
      : t("stat.cost") + " · " + t("stat.costEstimated");
    const costCard = statCard("stat.cost", fmtUsd(totals.costUsd));
    costCard.querySelector(".mb-stat-label").textContent = costLabel;
    statCards.appendChild(costCard);

    const avg = document.createElement("div");
    avg.className = "mb-stat-card";
    const av = document.createElement("div");
    av.className = "mb-stat-num";
    av.textContent = fmtDuration(totals.avgCompleteSeconds);
    const al = document.createElement("div");
    al.className = "mb-stat-label";
    al.textContent = t("stat.avgComplete");
    avg.appendChild(av);
    avg.appendChild(al);
    statCards.appendChild(avg);
  }

  function emptyState(container) {
    const p = document.createElement("p");
    p.className = "mb-empty-row";
    p.textContent = t("stat.empty");
    container.appendChild(p);
  }

  function renderStatApps() {
    statApp.innerHTML = "";
    const apps = (statData && statData.byApp) || [];
    if (apps.length === 0) {
      emptyState(statApp);
      return;
    }
    const max = apps.reduce(function (m, a) { return Math.max(m, a.total); }, 0);
    apps.forEach(function (a) {
      const segs = [
        { value: a.done || 0, cls: "mb-seg-done" },
        { value: a.running || 0, cls: "mb-seg-running" },
        { value: a.ready || 0, cls: "mb-seg-ready" },
      ];
      const valueText = (a.total || 0) + " (" + (a.done || 0) + " " + t("stat.doneShort") + ") · " + fmtUsd(a.cost);
      statApp.appendChild(barRow(a.app, segs, max, valueText));
    });
  }

  function renderTimeSeries(series, keyName) {
    statViewEl.innerHTML = "";
    if (!series || series.length === 0) {
      emptyState(statViewEl);
      return;
    }
    const max = series.reduce(function (m, b) {
      return Math.max(m, (b.created || 0), (b.completed || 0));
    }, 0);
    series.forEach(function (b) {
      const segs = [
        { value: b.created || 0, cls: "mb-seg-created" },
      ];
      const row = barRow(b[keyName], segs, max,
        t("stat.createdN", { n: b.created || 0 }) + " · " + t("stat.completedN", { n: b.completed || 0 }));
      // Add a second, thinner bar for completed underneath the created bar's track.
      const track = row.querySelector(".mb-bar-track");
      if (track && (b.completed || 0) > 0) {
        const comp = document.createElement("span");
        comp.className = "mb-bar-under mb-seg-done";
        comp.style.width = (max > 0 ? (b.completed / max) * 100 : 0) + "%";
        track.appendChild(comp);
      }
      statViewEl.appendChild(row);
    });
  }

  function renderStatUsers() {
    statViewEl.innerHTML = "";
    const users = (statData && statData.byUser) || [];
    if (users.length === 0) {
      emptyState(statViewEl);
      return;
    }
    const max = users.reduce(function (m, u) { return Math.max(m, u.total); }, 0);
    users.forEach(function (u) {
      const segs = [{ value: u.total || 0, cls: "mb-seg-ready" }];
      const valueText = (u.total || 0) + " (" + (u.done || 0) + " " + t("stat.doneShort") + ") · " + fmtUsd(u.cost);
      statViewEl.appendChild(barRow(u.user, segs, max, valueText));
    });
  }

  function renderStatView() {
    if (!statData) {
      return;
    }
    if (statView === "day") {
      renderTimeSeries(statData.byDay, "date");
    } else if (statView === "week") {
      renderTimeSeries(statData.byWeek, "week");
    } else {
      renderStatUsers();
    }
  }

  function renderStats() {
    if (!statData) {
      return;
    }
    renderStatCards();
    renderStatApps();
    renderStatView();
  }

  async function loadStats() {
    const { ok, body } = await getJson(BASE + "/api/stats");
    if (!ok || !body) {
      statError.textContent = t("stat.unavailable");
      statError.hidden = false;
      statData = null;
      return;
    }
    statError.hidden = true;
    statData = body;
    renderStats();
  }

  statSegs.forEach(function (seg) {
    seg.addEventListener("click", function () {
      statView = seg.getAttribute("data-view");
      statSegs.forEach(function (s) {
        s.classList.toggle("is-active", s === seg);
      });
      renderStatView();
    });
  });

  const statRefresh = document.getElementById("mb-stat-refresh");
  if (statRefresh) {
    statRefresh.addEventListener("click", loadStats);
  }

  // --- Attached files -------------------------------------------------------
  // Files are read in the browser to base64 data URLs and posted alongside the instruction, so a
  // task carries both a description and whatever the worker needs to look at. They are kept in
  // `attachedFiles` and re-rendered as a tile list with per-item remove buttons: an image gets a
  // thumbnail of itself, anything else gets a glyph naming what it is, because a generic icon plus
  // the filename is the only honest preview of an mp3 or a PDF.
  function readFileAsDataUrl(file) {
    return new Promise(function (resolve, reject) {
      const reader = new FileReader();
      reader.onload = function () { resolve(reader.result); };
      reader.onerror = function () { reject(reader.error); };
      reader.readAsDataURL(file);
    });
  }

  function isImage(mimeType) {
    return typeof mimeType === "string" && mimeType.indexOf("image/") === 0;
  }

  // A short glyph standing in for the file. Deliberately text, not an icon font or an SVG sprite:
  // it costs nothing to load and cannot fail to paint.
  function fileGlyph(mimeType, name) {
    const mime = (mimeType || "").toLowerCase();
    const ext = (name || "").split(".").pop().toLowerCase();
    if (mime.indexOf("audio/") === 0) { return "♪"; }
    if (mime.indexOf("video/") === 0) { return "▶"; }
    if (mime === "application/pdf" || ext === "pdf") { return "PDF"; }
    if (mime.indexOf("text/") === 0 || mime.indexOf("json") >= 0) { return "TXT"; }
    if (mime.indexOf("zip") >= 0 || mime.indexOf("compressed") >= 0) { return "ZIP"; }
    return ext ? ext.slice(0, 4).toUpperCase() : "FILE";
  }

  function formatBytes(bytes) {
    if (!bytes && bytes !== 0) { return ""; }
    if (bytes < 1024) { return bytes + " B"; }
    if (bytes < 1024 * 1024) { return Math.round(bytes / 1024) + " KB"; }
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }

  function attachedBytes() {
    return attachedFiles.reduce(function (sum, item) { return sum + (item.size || 0); }, 0);
  }

  // The tile shown for one attachment, in the composer list and in the confirmation overlay alike,
  // so the two can never drift into showing different things.
  function fileTile(item, className) {
    if (isImage(item.mimeType)) {
      const img = document.createElement("img");
      img.className = className + "-thumb";
      img.src = item.dataUrl;
      img.alt = item.name || "";
      return img;
    }
    const box = document.createElement("span");
    box.className = className + "-thumb " + className + "-glyph";
    box.textContent = fileGlyph(item.mimeType, item.name);
    box.title = item.mimeType || "";
    return box;
  }

  function renderFiles() {
    fileList.innerHTML = "";
    attachedFiles.forEach(function (item, index) {
      const li = document.createElement("li");
      li.className = "mb-file";

      li.appendChild(fileTile(item, "mb-file"));

      const name = document.createElement("span");
      name.className = "mb-file-name";
      name.textContent = item.name || "";
      name.title = (item.name || "") + " · " + formatBytes(item.size);
      li.appendChild(name);

      const size = document.createElement("span");
      size.className = "mb-file-size";
      size.textContent = formatBytes(item.size);
      li.appendChild(size);

      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "mb-btn mb-btn-icon mb-file-remove";
      remove.textContent = "×";
      remove.setAttribute("aria-label", t("files.remove"));
      remove.title = t("files.remove");
      remove.addEventListener("click", function () {
        attachedFiles.splice(index, 1);
        renderFiles();
      });
      li.appendChild(remove);

      fileList.appendChild(li);
    });

    if (attachedFiles.length) {
      note(fileCount, t("files.count", { count: attachedFiles.length }), false);
    } else {
      note(fileCount, "", false);
    }
  }

  async function onFilesChosen(files) {
    note(fileError, "", true);
    const chosen = Array.from(files || []);
    for (let i = 0; i < chosen.length; i += 1) {
      const file = chosen[i];
      // No type check. Anything the user can pick, the queue can carry; the server applies the
      // same two size limits and nothing else.
      if (file.size > maxFileBytes) {
        note(fileError, t("err.fileTooBig", { mb: Math.floor(maxFileBytes / (1024 * 1024)) }), true);
        continue;
      }
      if (attachedBytes() + file.size > maxTotalFileBytes) {
        note(
          fileError,
          t("err.fileTotalTooBig", { mb: Math.floor(maxTotalFileBytes / (1024 * 1024)) }),
          true
        );
        continue;
      }
      if (attachedFiles.length >= maxFiles) {
        note(fileError, t("err.fileCount", { count: maxFiles }), true);
        break;
      }
      try {
        const dataUrl = await readFileAsDataUrl(file);
        attachedFiles.push({
          name: file.name,
          mimeType: file.type,
          size: file.size,
          dataUrl: dataUrl,
        });
      } catch (_e) {
        note(fileError, t("err.fileRead"), true);
      }
    }
    renderFiles();
    // Reset the input so choosing the same file again still fires a change event.
    fileInput.value = "";
  }

  if (fileInput) {
    fileInput.addEventListener("change", function (event) {
      onFilesChosen(event.target.files);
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
    // new-app flag ride along in the payload the worker acts on. Attached files are posted as a
    // top-level `files` array of data URLs, stored separately from the payload.
    const selectedModel = modelSelect ? modelSelect.value : "";
    const payload = { app: app.name, instruction: instruction };
    if (selectedModel) {
      payload.model = selectedModel;
    }
    if (app.isNew) {
      payload.createApp = true;
    }
    pendingTask = { title: app.name, payload: payload, priority: 0 };
    if (attachedFiles.length) {
      pendingTask.files = attachedFiles.map(function (item) {
        return { dataUrl: item.dataUrl, filename: item.name };
      });
    }

    openConfirm(app.name, instruction, selectedModel);
  });

  function openConfirm(appName, instruction, model) {
    confirmApp.textContent = appName;
    confirmModel.textContent = model || t("option.anyModel");
    confirmInstruction.textContent = instruction;
    confirmFiles.innerHTML = "";
    if (attachedFiles.length) {
      attachedFiles.forEach(function (item) {
        confirmFiles.appendChild(fileTile(item, "mb-confirm-pic"));
      });
      confirmFilesWrap.hidden = false;
    } else {
      confirmFilesWrap.hidden = true;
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
    confirmSubmit.classList.add("is-loading");
    confirmSubmit.setAttribute("aria-busy", "true");
    const { ok, status, body } = await getJson(BASE + "/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify(pendingTask),
    });
    confirmSubmit.disabled = false;
    confirmSubmit.classList.remove("is-loading");
    confirmSubmit.removeAttribute("aria-busy");
    closeConfirm();

    if (ok) {
      note(addNote, t("add.success"), false);
      const filedApp = (pendingTask && pendingTask.payload && pendingTask.payload.app) || "";
      instructionInput.value = "";
      syncClearButton();
      newAppInput.value = "";
      // Keep the picker on the app just filed (persisted so it also survives a browser restart)
      // rather than snapping back to the first app, since tasks are usually filed in batches for the
      // same app. A brand-new app is not yet an option in the list, so the picker falls back to the
      // first real app; the name is still remembered and re-selected once that app exists.
      if (!selectApp(filedApp)) {
        appSelect.selectedIndex = 0;
      }
      persistApp(appSelect.value);
      attachedFiles = [];
      renderFiles();
      note(fileError, "", true);
      syncNewAppField();
      pendingTask = null;
      refresh();
    } else {
      // A 413 comes from the platform's request cap (webapp/app.py), not from this app's own
      // checks, so its body is a bare {error} with no `message` and its wording is about a file
      // rather than a task. Name the real cause instead of showing a generic failure.
      const message = status === 413
        ? t("err.fileTotalTooBig", { mb: Math.floor(maxTotalFileBytes / (1024 * 1024)) })
        : (body && (body.message || body.error)) || t("add.failure", { status: status });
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
    switching: false,
    chunks: [],
    // The recogniser's in-flight hypothesis for the phrase currently being spoken. It is rewritten
    // on every `recognizing` event and replaced by a finalised chunk on `recognized`, so it is kept
    // apart from `chunks` and never reaches the formatter.
    partial: "",
    langCounts: {},
    refreshTimer: null,
    // The microphone currently in use: {deviceId, label, wireless, airpods}. `deviceId` empty means
    // "whatever the browser calls default", which is what iOS gives us — it routes to the AirPods
    // itself and does not offer them as a separately selectable input.
    mic: null,
    meter: null,
  };

  // The waveform is a **scrolling history**, not a level meter: each bar is one ~71ms slice of the
  // last few seconds of microphone input, oldest on the left and newest on the right, and its height
  // is how loud that slice was. A level meter only answered "is sound arriving right now"; a history
  // shows the shape of what was said, so a user can see their words being captured and can tell a
  // dead microphone (a flat line) from a working one that is simply between words.
  //
  // It is shown for the whole time the microphone is live — from the moment recording starts until
  // it stops — rather than only while speech is detected, so it doubles as proof that recording is
  // still running.
  const WAVE_BAR_COUNT = 56;
  const WAVE_HISTORY_MS = 4000;
  const WAVE_SLOT_MS = WAVE_HISTORY_MS / WAVE_BAR_COUNT; // ~71ms of audio per bar
  // The RMS that fills the strip top to bottom. Normal speech peaks around 0.2–0.3.
  const WAVE_FULL_SCALE_RMS = 0.25;
  // Silence still draws a hairline down the middle, so "live but quiet" never looks like "off".
  const WAVE_MIN_SCALE = 0.04;

  // Newest sample last, so index order is also left-to-right paint order.
  const waveSamples = new Array(WAVE_BAR_COUNT).fill(0);

  function createWaveBars() {
    if (!talkWaveBars || talkWaveBars.childElementCount) {
      return;
    }
    for (let i = 0; i < WAVE_BAR_COUNT; i += 1) {
      const bar = document.createElement("span");
      bar.className = "mb-talk-wave-bar";
      // Older slices are dimmer, which is what makes the strip read as scrolling rather than as a
      // row of independent bars. Set once — only the height changes per frame.
      bar.style.opacity = (0.4 + (0.6 * ((i + 1) / WAVE_BAR_COUNT))).toFixed(2);
      talkWaveBars.appendChild(bar);
    }
  }

  function renderWave() {
    if (!talkWaveBars) {
      return;
    }
    const bars = talkWaveBars.children;
    for (let i = 0; i < bars.length; i += 1) {
      const level = waveSamples[i] || 0;
      const scale = Math.max(WAVE_MIN_SCALE, Math.min(1, level));
      bars[i].style.transform = "scaleY(" + scale.toFixed(3) + ")";
    }
  }

  function pushWaveSample(level) {
    waveSamples.shift();
    waveSamples.push(level);
  }

  function resetWaveBars() {
    for (let i = 0; i < waveSamples.length; i += 1) {
      waveSamples[i] = 0;
    }
    renderWave();
  }

  function setWaveVisible(visible) {
    if (!talkWave || visible === !talkWave.hidden) {
      return;
    }
    if (visible) {
      talkWave.hidden = false;
      requestAnimationFrame(function () {
        talkWave.classList.add("is-visible");
      });
      return;
    }
    talkWave.classList.remove("is-visible");
    talkWave.hidden = true;
  }

  // --- Live transcript -------------------------------------------------------
  //
  // The waveform answers "is my voice being captured"; it cannot answer "are the right words being
  // heard", which is the question that actually decides whether a dictation is worth finishing.
  // Continuous recognition already emits an interim hypothesis for the phrase in flight
  // (`recognizing`) long before it settles it (`recognized`), so the words can be shown as they are
  // spoken instead of only after the whole dictation is stopped and formatted.
  //
  // Deliberately **not** an aria-live region: the interim text is rewritten several times a second,
  // so announcing it would talk over the speaker continuously. The status line beside the button
  // stays the announced surface.
  function renderTranscript() {
    if (!talkTranscript) {
      return;
    }
    const settled = talk.chunks.join(" ");
    const partial = talk.partial || "";
    talkTranscriptFinal.textContent = settled;
    // The gap between the settled text and the hypothesis belongs to the hypothesis, so an empty
    // hypothesis cannot leave a trailing space behind.
    talkTranscriptPartial.textContent = settled && partial ? " " + partial : partial;
    talkTranscriptEmpty.hidden = !!(settled || partial);
    // Pin to the newest line. Speech arrives at the end, so a transcript that stayed where the user
    // last left it would show the oldest words while the newest ones scrolled out of sight.
    talkTranscript.scrollTop = talkTranscript.scrollHeight;
  }

  function setTranscriptVisible(visible) {
    if (!talkTranscript) {
      return;
    }
    talkTranscript.hidden = !visible;
    if (visible) {
      renderTranscript();
    }
  }

  function clearTranscript() {
    talk.partial = "";
    if (talkTranscript) {
      talkTranscriptFinal.textContent = "";
      talkTranscriptPartial.textContent = "";
      talkTranscriptEmpty.hidden = false;
    }
  }

  function stopMeter() {
    if (talk.meter) {
      if (talk.meter.rafId) {
        cancelAnimationFrame(talk.meter.rafId);
      }
      if (talk.meter.stream) {
        talk.meter.stream.getTracks().forEach(function (track) {
          try { track.stop(); } catch (_e) { /* ignore */ }
        });
      }
      if (talk.meter.source) {
        try { talk.meter.source.disconnect(); } catch (_e) { /* ignore */ }
      }
      if (talk.meter.analyser) {
        try { talk.meter.analyser.disconnect(); } catch (_e) { /* ignore */ }
      }
      if (talk.meter.context) {
        try { talk.meter.context.close(); } catch (_e) { /* ignore */ }
      }
      talk.meter = null;
    }
    setWaveVisible(false);
    resetWaveBars();
  }

  async function startMeter(mic) {
    stopMeter();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !talkWave) {
      return;
    }
    const constraints = mic && mic.deviceId
      ? { audio: { deviceId: { exact: mic.deviceId } } }
      : { audio: true };
    let stream = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia(constraints);
    } catch (_e) {
      return;
    }
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) {
      stream.getTracks().forEach(function (track) { track.stop(); });
      return;
    }
    const context = new AudioCtx();
    const source = context.createMediaStreamSource(stream);
    const analyser = context.createAnalyser();
    // A 2048-sample window is ~43ms of audio, so each animation frame sees most of the slice it is
    // measuring. The 256 used by the old level meter covered ~5ms and would have sampled a scrolling
    // history far too sparsely to be a fair picture of what was said.
    analyser.fftSize = 2048;
    source.connect(analyser);
    const data = new Uint8Array(analyser.fftSize);
    const clock = (window.performance && window.performance.now)
      ? function () { return window.performance.now(); }
      : function () { return Date.now(); };
    talk.meter = {
      context: context,
      source: source,
      analyser: analyser,
      data: data,
      stream: stream,
      rafId: 0,
      slotPeak: 0,
      slotEnd: clock() + WAVE_SLOT_MS,
    };
    resetWaveBars();
    setWaveVisible(talk.listening);
    const tick = function () {
      if (!talk.meter || talk.meter.analyser !== analyser) {
        return;
      }
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i += 1) {
        const sample = (data[i] - 128) / 128;
        sum += sample * sample;
      }
      const level = Math.sqrt(sum / data.length) / WAVE_FULL_SCALE_RMS;
      // Keep the loudest reading in the slice rather than whichever frame happens to land on the
      // boundary, so a syllable cannot fall between two frames and vanish from the history.
      talk.meter.slotPeak = Math.max(talk.meter.slotPeak, level);
      const now = clock();
      if (now >= talk.meter.slotEnd) {
        // A backgrounded tab stops firing frames; advance by the real elapsed time so the strip
        // still spans WAVE_HISTORY_MS instead of silently stretching.
        const missed = Math.min(
          WAVE_BAR_COUNT - 1,
          Math.max(0, Math.floor((now - talk.meter.slotEnd) / WAVE_SLOT_MS))
        );
        for (let i = 0; i < missed; i += 1) {
          pushWaveSample(0);
        }
        pushWaveSample(talk.meter.slotPeak);
        talk.meter.slotPeak = 0;
        talk.meter.slotEnd = now + WAVE_SLOT_MS;
        renderWave();
      }
      setWaveVisible(talk.listening);
      talk.meter.rafId = requestAnimationFrame(tick);
    };
    talk.meter.rafId = requestAnimationFrame(tick);
  }

  // --- AirPods / Bluetooth microphone ---------------------------------------
  //
  // On a phone the user is very often wearing AirPods, and the mic that should be used is the one in
  // their ears, not the one at the bottom of the handset. Two different things have to happen, and
  // which one applies depends on the platform:
  //
  //   * **iOS/macOS** route audio at the system level. `enumerateDevices` reports a single
  //     "Default"-ish input already *named* after the headset, so there is nothing to switch — the
  //     job is to notice and say so.
  //   * **Android/desktop Chrome** enumerate the headset as its own `audioinput`. The default may
  //     still be the built-in mic, so the job is to pick the headset's `deviceId` explicitly.
  //
  // Both reduce to "find the wireless input, use it if it is selectable, and show it on the button".
  // Device labels are only exposed after microphone permission has been granted, so before the first
  // use there is nothing to detect and the indicator simply stays hidden.
  const WIRELESS_MIC_RE = /airpod|air pod|beats|bluetooth|hands[\s-]?free|headset|headphone|\bbt\b|wireless/i;
  const AIRPODS_RE = /airpod|air pod|beats/i;
  const airpodsIcon = document.getElementById("mb-talk-airpods");

  // Chrome prefixes its pseudo-devices ("Default - Headset (AirPods)"); the prefix is noise in a
  // tooltip, so strip it.
  function cleanDeviceLabel(label) {
    return (label || "").replace(/^\s*(default|communications)\s*-\s*/i, "").trim();
  }

  // Has the user already granted this site the microphone? Only "granted" counts: "prompt" means a
  // probe would pop the permission dialog unbidden, which is exactly what must not happen on page
  // load. Safari did not implement the microphone permission name until 16, and some browsers throw
  // on an unknown name, so anything other than a clear yes is treated as no.
  async function micPermissionStatus() {
    if (!navigator.permissions || !navigator.permissions.query) {
      return null;
    }
    try {
      return await navigator.permissions.query({ name: "microphone" });
    } catch (_e) {
      return null;
    }
  }

  // Open a capture for a moment so the device list gains its labels, then stop it immediately.
  // Returns the labelled device list, or null if we must not (or could not) look.
  let labelProbe = null;
  function probeDeviceLabels() {
    if (labelProbe) {
      return labelProbe;
    }
    labelProbe = (async function () {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        return null;
      }
      const status = await micPermissionStatus();
      if (!status || status.state !== "granted") {
        return null;
      }
      let stream = null;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        return await navigator.mediaDevices.enumerateDevices();
      } catch (_e) {
        return null;
      } finally {
        if (stream) {
          stream.getTracks().forEach(function (track) {
            try { track.stop(); } catch (_e2) { /* ignore */ }
          });
        }
        // One probe per grant is enough for the load-time indicator; a later `devicechange` (which
        // only fires once permission exists) re-reads the list without needing another capture.
        labelProbe = null;
      }
    })();
    return labelProbe;
  }

  // The microphone we would like to listen on, or null when there is no wireless input (or no
  // permission yet, so no labels to look at).
  //
  // `probe` asks for one extra step when the device list comes back unlabelled: open a stream for a
  // moment purely so the labels become readable, then stop it. That is what makes the AirPods
  // indicator correct **on page load**, before the user has pressed anything. Safari (iOS in
  // particular) only exposes device labels while a capture is live — a granted permission is not
  // enough — so without the probe `enumerateDevices()` returns a list of nameless inputs and there is
  // nothing to recognise. It is gated on the permission already being granted, so it can never raise
  // a cold permission prompt on a first visit.
  async function preferredMic(probe) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) {
      return null;
    }
    let devices = [];
    try {
      devices = await navigator.mediaDevices.enumerateDevices();
    } catch (_e) {
      return null;
    }
    let inputs = devices.filter(function (d) { return d.kind === "audioinput"; });
    if (probe && inputs.length && !inputs.some(function (d) { return d.label; })) {
      const labelled = await probeDeviceLabels();
      if (labelled) {
        inputs = labelled.filter(function (d) { return d.kind === "audioinput"; });
      }
    }
    // No labels at all means permission has never been granted; we cannot tell what is connected.
    if (!inputs.length || !inputs.some(function (d) { return d.label; })) {
      return null;
    }

    function describe(device, deviceId) {
      const label = cleanDeviceLabel(device.label);
      return { deviceId: deviceId, label: label, wireless: true, airpods: AIRPODS_RE.test(label) };
    }

    // If the browser's own default is already the headset (the iOS case, and the desktop case where
    // the user picked it in the OS), leave the selection alone and just report it. Overriding with an
    // explicit deviceId there buys nothing and risks fighting the system route.
    const fallback = inputs.find(function (d) { return d.deviceId === "default"; }) || inputs[0];
    if (fallback && WIRELESS_MIC_RE.test(fallback.label)) {
      return describe(fallback, "");
    }
    const wireless = inputs.find(function (d) {
      return d.deviceId && d.deviceId !== "default" && d.deviceId !== "communications"
        && WIRELESS_MIC_RE.test(d.label);
    });
    return wireless ? describe(wireless, wireless.deviceId) : null;
  }

  // Show (or hide) the AirPods glyph inside the Talk to edit button.
  function renderMicIndicator(mic) {
    if (!airpodsIcon) {
      return;
    }
    const on = !!(mic && mic.wireless);
    airpodsIcon.hidden = !on;
    airpodsIcon.title = on ? t("talk.micIndicator", { device: mic.label }) : "";
    if (on) {
      talkBtn.setAttribute("aria-label", t("talk.micIndicator", { device: mic.label }));
    } else {
      talkBtn.removeAttribute("aria-label");
    }
  }

  // Re-read the device list and reflect it on the button. While a dictation is in progress this also
  // **switches the live recognizer** onto a headset that has just connected, which is the whole point:
  // putting AirPods in mid-sentence should move the microphone without the user touching anything.
  async function refreshMic(probe) {
    const next = await preferredMic(probe);
    const currentId = talk.mic ? talk.mic.deviceId : null;
    const currentWireless = !!(talk.mic && talk.mic.wireless);
    if (!talk.listening) {
      talk.mic = next;
      renderMicIndicator(next);
      return;
    }
    const changed = (!!next !== currentWireless)
      || (next && currentId !== null && next.deviceId !== currentId);
    if (!changed) {
      return;
    }
    await switchMic(next);
  }

  if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) {
    navigator.mediaDevices.addEventListener("devicechange", function () {
      refreshMic();
    });
  }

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
    if (!listening) {
      stopMeter();
    }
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

  // Ask for microphone permission ourselves rather than letting the SDK do it, because device
  // *labels* — the only way to tell an AirPod from the handset mic — stay blank until permission is
  // granted. The probe stream is released immediately; the SDK opens its own.
  async function primeDeviceLabels() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      return;
    }
    let stream = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (_e) {
      return; // denied or unavailable — fall back to the default input and let the SDK report.
    }
    try {
      stream.getTracks().forEach(function (track) { track.stop(); });
    } catch (_e) {
      /* nothing to release */
    }
  }

  // Mint a token, build a recognizer on `mic`, and start it. Shared by a fresh start and by a
  // mid-dictation microphone switch, so both paths behave identically; the caller owns `talk.chunks`.
  async function beginRecognition(mic) {
    const tokenRes = await getJson(BASE + "/speech/token", { method: "POST" });
    if (!tokenRes.ok || !tokenRes.body || !tokenRes.body.token) {
      throw new Error((tokenRes.body && tokenRes.body.message) || t("talk.unavailable"));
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
    // An explicit deviceId is only used when the browser enumerates the headset separately (Android,
    // desktop Chrome). On iOS the system route already points at the AirPods, so the default input
    // *is* them and we must not try to second-guess it.
    const audio = mic && mic.deviceId
      ? sdk.AudioConfig.fromMicrophoneInput(mic.deviceId)
      : sdk.AudioConfig.fromDefaultMicrophoneInput();
    const recognizer = sdk.SpeechRecognizer.FromConfig(config, autoDetect, audio);

    // A microphone switch builds a new recognizer; whatever the old one was part-way through
    // hearing is gone, so its hypothesis must not linger in the transcript.
    talk.partial = "";

    // Interim results: the phrase currently being spoken, rewritten as the recogniser refines it.
    // Shown as the live tail of the transcript and never pushed into `talk.chunks`, so the text
    // sent for formatting is still only what the service finalised.
    recognizer.recognizing = function (_s, e) {
      if (talk.recognizer && talk.recognizer !== recognizer) {
        return;
      }
      talk.partial = (e.result && e.result.text) || "";
      renderTranscript();
    };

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
        // The phrase just settled, so the hypothesis it came from is now part of `chunks`.
        talk.partial = "";
        renderTranscript();
      }
    };
    recognizer.canceled = function (_s, e) {
      // A switch stops the old recognizer deliberately; that cancellation is not an error to report.
      if (talk.switching || talk.recognizer !== recognizer) {
        return;
      }
      stopTokenRefresh();
      talkNote(t("talk.recognitionStopped") + (e && e.errorDetails ? ": " + e.errorDetails : "."), true);
    };

    await new Promise(function (resolve, reject) {
      recognizer.startContinuousRecognitionAsync(
        function () {
          talk.recognizer = recognizer;
          talk.mic = mic;
          startTokenRefresh(recognizer);
          renderMicIndicator(mic);
          startMeter(mic);
          resolve();
        },
        function (err) {
          reject(new Error(String(err)));
        }
      );
    });
    return recognizer;
  }

  // Move a dictation already in progress onto a different microphone — AirPods connected (or
  // removed) mid-sentence. The transcript so far is kept, so the user loses nothing but the moment
  // it takes to reconnect.
  async function switchMic(next) {
    if (talk.switching || !talk.listening) {
      return;
    }
    talk.switching = true;
    const previous = talk.recognizer;
    try {
      stopTokenRefresh();
      talk.recognizer = null;
      if (previous) {
        await new Promise(function (resolve) {
          previous.stopContinuousRecognitionAsync(
            function () {
              try { previous.close(); } catch (_e) { /* already closed */ }
              resolve();
            },
            function () { resolve(); }
          );
        });
      }
      await beginRecognition(next);
      // The user may have pressed "Stop & format" while we were reconnecting; if so, the dictation
      // is over and the recognizer we just started must not be left running.
      if (!talk.listening) {
        talk.switching = false;
        await stopListening();
        return;
      }
      talkNote(
        next && next.wireless
          ? t("talk.micSwitched", { device: next.label })
          : t("talk.micSwitchedBack"),
        false
      );
    } catch (err) {
      setTalkState(false);
      renderMicIndicator(null);
      talkNote(t("talk.couldNotStart") + (err && err.message ? err.message : err), true);
    } finally {
      talk.switching = false;
    }
  }

  async function startListening() {
    if (talk.busy) {
      return;
    }
    talk.busy = true;
    talkNote(t("talk.prep"), false);
    try {
      // Permission first, so the device list carries labels and an AirPod can be told from the
      // handset mic before the recognizer is built.
      await primeDeviceLabels();
      const mic = await preferredMic();
      talk.chunks = [];
      talk.langCounts = {};
      // Show the transcript as soon as the microphone is being prepared, so the panel is already
      // in place when the first words land rather than appearing under the user's eyes mid-sentence.
      clearTranscript();
      setTranscriptVisible(true);
      await beginRecognition(mic);
      setTalkState(true);
      talkNote(
        mic && mic.wireless
          ? t("talk.listeningStartMic", { device: mic.label })
          : t("talk.listeningStart"),
        false
      );
      talk.busy = false;
    } catch (err) {
      setTranscriptVisible(false);
      clearTranscript();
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
    // The transcript panel deliberately keeps showing the captured words here — it is not
    // re-rendered from the now-empty `chunks` — so the user can read what was heard while the
    // formatter works on it. It is cleared once the instruction has been written.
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
      setTranscriptVisible(false);
      clearTranscript();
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
      syncClearButton();
      // The words now live in the instruction box, so the transcript has nothing left to add.
      setTranscriptVisible(false);
      clearTranscript();
      talkNote(t("talk.updated"), false);
    } else {
      // Formatting failed, so the instruction box is unchanged and the transcript is the only copy
      // of what was said. Leave it on screen to be read or copied rather than throwing it away.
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
      createWaveBars();
      if (talkWave) {
        talkWave.setAttribute("aria-label", t("talk.waveAria"));
      }
      // If microphone permission was granted on an earlier visit the headset can be identified
      // straight away, so the AirPods indicator is correct before the button is ever pressed. This
      // may need a momentary capture to read the device labels (see `probeDeviceLabels`).
      refreshMic(true);
      // Granting permission later — the first time the user presses Talk to edit — is the other
      // moment the indicator can become knowable, so re-read it then too.
      micPermissionStatus().then(function (status) {
        if (!status) {
          return;
        }
        status.onchange = function () {
          if (status.state === "granted") {
            refreshMic(true);
          }
        };
      });
    }
    // How long a claimed task may go without a heartbeat before it is requeued. Read from the
    // server so the "no heartbeat" warning on the Running table matches the real sweep, whatever
    // the operator has configured.
    if (ok && body && typeof body.taskStaleTimeoutSeconds === "number") {
      staleTimeoutSeconds = body.taskStaleTimeoutSeconds;
    }
    // Attachment limits, read from the server for the same reason: the browser must refuse what
    // the server would refuse, and say so before a 40 MB upload rather than after it.
    if (ok && body) {
      if (typeof body.maxFiles === "number") { maxFiles = body.maxFiles; }
      if (typeof body.maxFileBytes === "number") { maxFileBytes = body.maxFileBytes; }
      if (typeof body.maxTotalFileBytes === "number") { maxTotalFileBytes = body.maxTotalFileBytes; }
    }
  }
  // --- Clear the instruction ------------------------------------------------
  // Refilling the box with a fresh dictation meant select-all then delete, which is fiddly on a
  // phone and impossible one-handed. The clear control appears in the field header only when there
  // is something to clear, so it never sits there as dead chrome.
  //
  // It clears through `execCommand("insertText")` over a full selection rather than by assigning
  // `value`, because that keeps the deletion on the browser's native undo stack — a mistaken clear
  // is one ctrl/cmd-Z (or an iOS shake) away from being undone, instead of losing a long dictation
  // outright. Assigning `value` wipes the undo history, so it is only the fallback.
  const clearBtn = document.getElementById("mb-clear");

  function syncClearButton() {
    if (clearBtn) {
      clearBtn.hidden = !instructionInput.value;
    }
  }

  function clearInstruction() {
    if (!instructionInput.value) {
      return;
    }
    instructionInput.focus();
    instructionInput.select();
    let undoable = false;
    try {
      undoable = document.execCommand("insertText", false, "");
    } catch (_e) {
      undoable = false;
    }
    if (!undoable || instructionInput.value) {
      instructionInput.value = "";
    }
    instructionInput.dispatchEvent(new Event("input", { bubbles: true }));
    instructionInput.focus();
  }

  if (clearBtn) {
    clearBtn.addEventListener("click", clearInstruction);
  }
  instructionInput.addEventListener("input", syncClearButton);
  syncClearButton();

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

  // --- Completion report viewer ---------------------------------------------
  // A finished task's report is emailed to the owner, which is fine until you are at the dashboard
  // and would rather not go to your inbox. Double-clicking a completed row opens the same account
  // here. The report is fetched on demand — the board carries only a `hasReport` flag, because a
  // page of 50 rows should not drag 50 reports across the wire to render a cursor change.
  const reportOverlay = document.getElementById("mb-report");
  const reportBody = document.getElementById("mb-report-body");
  const reportMeta = document.getElementById("mb-report-meta");
  const reportCloseBtn = document.getElementById("mb-report-close");
  let reportLastFocus = null;

  function closeReport() {
    if (reportOverlay.hidden) {
      return;
    }
    reportOverlay.hidden = true;
    if (fsOverlay.hidden && confirmOverlay.hidden) {
      document.body.classList.remove("mb-modal-open");
    }
    // Return focus where it came from, so a keyboard user is not dumped at the top of the page.
    if (reportLastFocus && document.body.contains(reportLastFocus)) {
      reportLastFocus.focus();
    }
    reportLastFocus = null;
  }

  function metaRow(label, value) {
    const row = document.createElement("div");
    row.className = "mb-report-meta-row";
    const dt = document.createElement("span");
    dt.className = "mb-report-meta-label";
    dt.textContent = label;
    const dd = document.createElement("span");
    dd.className = "mb-report-meta-value";
    dd.textContent = value;
    row.appendChild(dt);
    row.appendChild(dd);
    return row;
  }

  function renderReport(data) {
    reportMeta.innerHTML = "";
    reportBody.innerHTML = "";

    reportMeta.appendChild(metaRow(t("confirm.app"), data.app || data.title || "—"));
    reportMeta.appendChild(metaRow(t("col.owner"), data.owner || "—"));
    reportMeta.appendChild(metaRow(t("col.model"), data.model || "—"));
    reportMeta.appendChild(
      metaRow(t("col.completed"), data.completedAt ? new Date(data.completedAt).toLocaleString() : "—")
    );
    reportMeta.appendChild(
      metaRow(t("col.runDur"), durationBetween(data.claimedAt, data.completedAt) || "—")
    );

    if (data.report) {
      // Rendered as pre-wrapped text, not HTML: the report is written by an agent, so treating it
      // as markup would be an injection path straight into the operator's dashboard.
      const pre = document.createElement("div");
      pre.className = "mb-report-text";
      pre.textContent = data.report;
      reportBody.appendChild(pre);
    } else {
      // Not an error. A task finished before reports existed, or by a worker that sent none, and
      // saying which is the difference between "nothing here" and "something is broken".
      const empty = document.createElement("p");
      empty.className = "mb-report-empty";
      empty.textContent = t("report.none");
      reportBody.appendChild(empty);
    }

    if (data.instruction) {
      const label = document.createElement("p");
      label.className = "mb-report-section";
      label.textContent = t("report.original");
      const inst = document.createElement("div");
      inst.className = "mb-report-text mb-report-instruction";
      inst.textContent = data.instruction;
      reportBody.appendChild(label);
      reportBody.appendChild(inst);
    }
  }

  async function openReport(taskId, trigger) {
    reportLastFocus = trigger || document.activeElement;
    reportMeta.innerHTML = "";
    reportBody.innerHTML = "";
    const loading = document.createElement("p");
    loading.className = "mb-report-empty";
    loading.textContent = t("report.loading");
    reportBody.appendChild(loading);
    reportOverlay.hidden = false;
    document.body.classList.add("mb-modal-open");
    reportCloseBtn.focus();

    const { ok, status, body } = await getJson(
      BASE + "/api/tasks/" + encodeURIComponent(taskId) + "/report"
    );
    if (reportOverlay.hidden) {
      return;   // closed while the request was in flight
    }
    if (!ok || !body) {
      reportBody.innerHTML = "";
      const err = document.createElement("p");
      err.className = "mb-report-empty";
      // Say what failed. A silent empty panel is indistinguishable from a task with no report.
      err.textContent = (body && body.message) || t("report.error", { status: status });
      reportBody.appendChild(err);
      return;
    }
    renderReport(body);
  }

  reportCloseBtn.addEventListener("click", closeReport);
  reportOverlay.addEventListener("click", function (event) {
    if (event.target === reportOverlay) {
      closeReport();
    }
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !reportOverlay.hidden) {
      closeReport();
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
    loadAgents();
    // Keep the talk button label in sync with its listening state, and re-render the board so the
    // dynamically built cells (empty-state) pick up the new language.
    if (talk.listening !== undefined) {
      setTalkState(talk.listening);
    }
    if (talkWave) {
      talkWave.setAttribute("aria-label", t("talk.waveAria"));
    }
    // The AirPods indicator's tooltip/aria-label is built from a translated string, so re-render it.
    renderMicIndicator(talk.mic);
    if (!tabs.queue.panel.hidden) {
      refresh();
    }
    if (!tabs.stat.panel.hidden && statData) {
      renderStats();
    }
    // Re-render the attached-files list so its remove labels and count pick up the new language.
    renderFiles();
  }

  langButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      setLang(btn.getAttribute("data-lang"));
    });
  });

  applyStaticI18n();
  reflectLangButtons();

  initTalkToEdit();

  restoreApp();
  syncNewAppField();
  refresh();
  // Keep the board fresh as other agents drain it, but only while the Queue tab is showing.
  setInterval(function () {
    if (!tabs.queue.panel.hidden) {
      refresh();
    }
  }, 5000);
  // Keep the model choices and registered-agent directory current while Advanced is visible, without
  // spending requests on a collapsed section or a background tab.
  setInterval(function () {
    if (advancedDetails && advancedDetails.open
        && !tabs.builder.panel.hidden && document.visibilityState === "visible") {
      loadAgents();
    }
  }, 5000);

  // The dashboard is up. Clear the inline loading screen (templates/masterbuilder/index.html) —
  // this is its primary dismissal; the `load` listener and the failsafe timer there only matter if
  // something above threw before reaching this line.
  if (window.mbLoading && typeof window.mbLoading.done === "function") {
    window.mbLoading.done();
  }
})();
