/* Fate Reader — client logic.
 *
 * Four things: capture birth data (typed or spoken), confirm/edit it, render the computed chart the
 * server casts, and drive the AI readings + chat. The chart is held in `state` and posted back on
 * every AI call so the server stays stateless. Voice uses the browser's Web Speech API (vi-VN); it
 * is progressive — when unsupported the mic buttons hide and typing still works.
 */
(function () {
  "use strict";

  var BASE = "/fate_reader";
  var $ = function (id) { return document.getElementById(id); };

  var state = {
    birth: null, // { day, month, year, hour, gender }
    chart: null,
    aiEnabled: false,
    chatHistory: [],
  };

  var BRANCHES = ["Tý", "Sửu", "Dần", "Mão", "Thìn", "Tỵ", "Ngọ", "Mùi", "Thân", "Dậu", "Tuất", "Hợi"];
  var HOURS = [
    "Tý (23–1h)", "Sửu (1–3h)", "Dần (3–5h)", "Mão (5–7h)",
    "Thìn (7–9h)", "Tỵ (9–11h)", "Ngọ (11–13h)", "Mùi (13–15h)",
    "Thân (15–17h)", "Dậu (17–19h)", "Tuất (19–21h)", "Hợi (21–23h)",
  ];
  // Grid placement of each branch on the traditional 4×4 địa bàn (col/row, 1-indexed).
  var GRID = {
    5: [1, 1], 6: [2, 1], 7: [3, 1], 8: [4, 1],
    9: [4, 2], 10: [4, 3], 11: [4, 4],
    0: [3, 4], 1: [2, 4], 2: [1, 4],
    3: [1, 3], 4: [1, 2],
  };

  // --- Small helpers -----------------------------------------------------

  function show(step) {
    ["input", "confirm", "chart"].forEach(function (name) {
      var el = $("fr-step-" + name);
      if (el) el.hidden = name !== step;
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function postJSON(path, body) {
    return fetch(BASE + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(function (r) {
      return r.json().then(function (data) {
        return { ok: r.ok, status: r.status, data: data };
      });
    });
  }

  function pad(n) { return String(n).padStart(2, "0"); }

  // --- Voice recognition -------------------------------------------------

  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;

  function listen(onResult, btn) {
    if (!SR) return null;
    var rec = new SR();
    rec.lang = "vi-VN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    if (btn) btn.setAttribute("aria-pressed", "true");
    rec.onresult = function (e) {
      var text = e.results[0][0].transcript || "";
      onResult(text);
    };
    rec.onend = function () { if (btn) btn.setAttribute("aria-pressed", "false"); };
    rec.onerror = function () { if (btn) btn.setAttribute("aria-pressed", "false"); };
    try { rec.start(); } catch (err) { return null; }
    return rec;
  }

  // Word-numbers commonly spoken; the recogniser usually returns digits, but cover words too.
  var WORD_NUM = {
    "một": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "sáu": 6, "bảy": 7,
    "bẩy": 7, "tám": 8, "chín": 9, "mười": 10, "mười một": 11, "mười hai": 12,
  };

  function grabNumber(text, keyword) {
    // Find a number (digits or a simple word) following the keyword.
    var re = new RegExp(keyword + "\\s*(?:là|:)?\\s*([0-9]{1,4})", "i");
    var m = text.match(re);
    if (m) return parseInt(m[1], 10);
    var wre = new RegExp(keyword + "\\s+([a-zàáâãèéêìíòóôõùúýăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềể ễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]+)", "i");
    var wm = text.match(wre);
    if (wm) {
      var word = wm[1].trim().toLowerCase();
      for (var key in WORD_NUM) {
        if (word.indexOf(key) === 0) return WORD_NUM[key];
      }
    }
    return null;
  }

  function parseSpeech(raw) {
    var text = " " + raw.toLowerCase().replace(/,/g, " ") + " ";
    var out = {};
    var day = grabNumber(text, "ngày");
    var month = grabNumber(text, "tháng");
    var year = grabNumber(text, "năm");
    var hour = grabNumber(text, "giờ");
    if (day) out.day = day;
    if (month) out.month = month;
    if (year && year > 100) out.year = year;
    if (hour != null) {
      if (/chiều|tối/.test(text) && hour < 12) hour += 12;
      if (/đêm|khuya/.test(text) && hour < 12) hour += 12;
      out.hour = hour % 24;
    }
    if (/\bnữ\b|\bgái\b|con gái/.test(text)) out.gender = "nữ";
    else if (/\bnam\b|\btrai\b|con trai/.test(text)) out.gender = "nam";
    return out;
  }

  // --- Step 1: input -----------------------------------------------------

  function populateHours(select, includeLabel) {
    select.innerHTML = "";
    HOURS.forEach(function (label, i) {
      var opt = document.createElement("option");
      opt.value = String(i);
      opt.textContent = includeLabel ? label : label;
      select.appendChild(opt);
    });
  }

  function initInput() {
    populateHours($("fr-hour"), true);

    var voiceBtn = $("fr-voice-btn");
    if (!SR) {
      voiceBtn.hidden = true;
      $("fr-voice-hint").textContent = "Trình duyệt này không hỗ trợ nhập bằng giọng nói — hãy gõ thông tin bên dưới.";
    }
    voiceBtn.addEventListener("click", function () {
      var t = $("fr-voice-transcript");
      listen(function (text) {
        t.hidden = false;
        t.textContent = "“" + text + "”";
        var parsed = parseSpeech(text);
        applyParsedToInput(parsed);
      }, voiceBtn);
    });

    $("fr-submit").addEventListener("click", submitInput);
  }

  function applyParsedToInput(p) {
    var dateEl = $("fr-date");
    var cur = dateEl.value ? dateEl.value.split("-") : ["", "", ""];
    var y = p.year || parseInt(cur[0], 10) || null;
    var m = p.month || parseInt(cur[1], 10) || null;
    var d = p.day || parseInt(cur[2], 10) || null;
    if (y && m && d) {
      dateEl.value = y + "-" + pad(m) + "-" + pad(d);
    }
    if (p.hour != null) $("fr-hour").value = String(hourToBranch(p.hour));
    if (p.gender) $("fr-gender").value = p.gender;
  }

  function hourToBranch(h) {
    return Math.floor((h + 1) / 2) % 12;
  }

  function submitInput() {
    var err = $("fr-input-error");
    err.hidden = true;
    var dateVal = $("fr-date").value;
    if (!dateVal) {
      err.textContent = "Vui lòng chọn ngày sinh.";
      err.hidden = false;
      return;
    }
    var parts = dateVal.split("-");
    var birth = {
      year: parseInt(parts[0], 10),
      month: parseInt(parts[1], 10),
      day: parseInt(parts[2], 10),
      // The hour select stores a branch index; send a representative clock hour for that branch.
      hour: branchToHour(parseInt($("fr-hour").value, 10)),
      gender: $("fr-gender").value,
    };
    state.birth = birth;
    renderConfirm();
    show("confirm");
  }

  function branchToHour(branch) {
    // Inverse of hourToBranch: a representative hour inside the 2-hour branch window.
    // Tý(0) -> 0 (covers 23–1); others -> branch*2 - 1.
    if (branch === 0) return 0;
    return branch * 2 - 1;
  }

  // --- Step 2: confirm/edit ---------------------------------------------

  function initConfirm() {
    var daySel = $("fr-edit-day");
    for (var d = 1; d <= 31; d++) daySel.add(new Option(String(d), String(d)));
    var monthSel = $("fr-edit-month");
    for (var m = 1; m <= 12; m++) monthSel.add(new Option(String(m), String(m)));
    populateHours($("fr-edit-hour"), true);

    $("fr-confirm-edit").addEventListener("click", function () {
      var fields = $("fr-edit-fields");
      var showing = !fields.hidden;
      if (showing) {
        // "Chỉnh sửa" pressed while editing -> apply the edits.
        applyEdits();
        fields.hidden = true;
        renderConfirm();
      } else {
        loadEditFields();
        fields.hidden = false;
        $("fr-confirm-voice").hidden = !SR;
      }
    });

    $("fr-confirm-voice").addEventListener("click", function () {
      listen(function (text) {
        var parsed = parseSpeech(text);
        var b = state.birth;
        if (parsed.day) b.day = parsed.day;
        if (parsed.month) b.month = parsed.month;
        if (parsed.year) b.year = parsed.year;
        if (parsed.hour != null) b.hour = parsed.hour;
        if (parsed.gender) b.gender = parsed.gender;
        loadEditFields();
      }, $("fr-confirm-voice"));
    });

    $("fr-confirm-ok").addEventListener("click", function () {
      if (!$("fr-edit-fields").hidden) applyEdits();
      castChart();
    });
  }

  function loadEditFields() {
    var b = state.birth;
    $("fr-edit-day").value = String(b.day);
    $("fr-edit-month").value = String(b.month);
    $("fr-edit-year").value = String(b.year);
    $("fr-edit-hour").value = String(hourToBranch(b.hour));
    $("fr-edit-gender").value = b.gender;
  }

  function applyEdits() {
    var b = state.birth;
    b.day = parseInt($("fr-edit-day").value, 10);
    b.month = parseInt($("fr-edit-month").value, 10);
    b.year = parseInt($("fr-edit-year").value, 10) || b.year;
    b.hour = branchToHour(parseInt($("fr-edit-hour").value, 10));
    b.gender = $("fr-edit-gender").value;
  }

  function renderConfirm() {
    var b = state.birth;
    var line =
      "Ngày <b>" + b.day + "/" + b.month + "/" + b.year + "</b> (dương lịch), " +
      "giờ <b>" + HOURS[hourToBranch(b.hour)] + "</b>, giới tính <b>" +
      (b.gender === "nam" ? "Nam" : "Nữ") + "</b>.";
    $("fr-confirm-line").innerHTML = line;
  }

  // --- Step 3: cast & render chart --------------------------------------

  function castChart() {
    var err = $("fr-confirm-error");
    err.hidden = true;
    postJSON("/api/chart", state.birth).then(function (res) {
      if (!res.ok) {
        err.textContent = (res.data && res.data.message) || "Không lập được lá số.";
        err.hidden = false;
        return;
      }
      state.chart = res.data.chart;
      state.chatHistory = [];
      renderChart();
      show("chart");
    }).catch(function () {
      err.textContent = "Có lỗi kết nối. Vui lòng thử lại.";
      err.hidden = false;
    });
  }

  function renderChart() {
    var c = state.chart;
    renderSummary(c);
    renderBoard(c);
    // Reset readings each time a new chart is cast.
    $("fr-aspects").innerHTML = "";
    $("fr-daivan").innerHTML = "";
    $("fr-chat-log").innerHTML = "";
    $("fr-load-aspects").disabled = false;
    $("fr-load-daivan").disabled = false;
    toggleAiControls();
  }

  function renderSummary(c) {
    var h = c.highlights;
    var lunar = c.lunar;
    var wrap = $("fr-summary");
    var elCounts = c.elementBalance.counts;
    var strong = c.elementBalance.strongest;
    var els = Object.keys(elCounts).map(function (k) {
      return '<span class="fr-el" data-strong="' + (k === strong ? 1 : 0) + '">' +
        k + " " + elCounts[k] + "</span>";
    }).join("");

    wrap.innerHTML =
      card("Âm lịch",
        lunar.day + "/" + lunar.month + "/" + lunar.year +
        (lunar.leap ? " (nhuận)" : "") + " — năm <b>" + lunar.yearName + "</b>") +
      card("Cục & Mệnh – Thân",
        "<b>" + c.cucName + "</b>. Mệnh tại <b>" + c.menh.branchName +
        "</b>, Thân tại <b>" + c.than.branchName + "</b>.") +
      card("Ngũ hành",
        '<span>' + (h.elementNote || "") + '</span><div class="fr-elements">' + els + "</div>") +
      card("Nét tính cách nổi bật", h.personality || "");

    // A verify hint to catch a wrong birth hour.
    var hint = document.createElement("div");
    hint.className = "fr-sum-card";
    hint.style.gridColumn = "1 / -1";
    hint.innerHTML = "<h3>Kiểm chứng giờ sinh</h3><p>Cung Mệnh có <b>" +
      (h.menhStars.length ? h.menhStars.join(", ") : "vô chính diệu") +
      "</b>. Nếu các nét trên không giống bạn, rất có thể giờ sinh chưa đúng — hãy quay lại chỉnh sửa giờ.</p>";
    wrap.appendChild(hint);
  }

  function card(title, body) {
    return '<div class="fr-sum-card"><h3>' + title + "</h3><p>" + body + "</p></div>";
  }

  function renderBoard(c) {
    var board = $("fr-chart");
    board.innerHTML = "";
    c.palaces.forEach(function (p) {
      var cell = document.createElement("div");
      cell.className = "fr-cell";
      var pos = GRID[p.branch];
      cell.style.gridColumn = String(pos[0]);
      cell.style.gridRow = String(pos[1]);
      if (p.branch === c.menh.branch) cell.setAttribute("data-menh", "1");

      var stars = p.stars.map(function (s) {
        return '<span class="fr-star" data-kind="' + s.kind + '">' + s.name + "</span>";
      }).join("");

      cell.innerHTML =
        '<div class="fr-cell-head"><span class="fr-cell-name">' + p.name +
        '</span><span class="fr-cell-branch">' + p.branchName + " · " + p.can + "</span></div>" +
        (p.isThan ? '<span class="fr-cell-than">Thân</span>' : "") +
        '<div class="fr-stars">' + (stars || '<span class="fr-star" data-kind="phụ">—</span>') + "</div>";
      board.appendChild(cell);
    });

    var center = document.createElement("div");
    center.className = "fr-center";
    center.innerHTML =
      "<h3>" + (state.birth.gender === "nam" ? "Nam mệnh" : "Nữ mệnh") + "</h3>" +
      "<p>" + c.lunar.day + "/" + c.lunar.month + "/" + c.lunar.year +
      " ÂL · " + c.lunar.yearName + "</p>" +
      "<p>" + c.cucName + " · Mệnh " + c.menh.branchName + "</p>" +
      "<p>Giờ " + c.hourName + "</p>";
    board.appendChild(center);
  }

  // --- AI readings & chat ------------------------------------------------

  function loadConfig() {
    fetch(BASE + "/config").then(function (r) { return r.json(); }).then(function (cfg) {
      state.aiEnabled = !!cfg.ai;
      toggleAiControls();
    }).catch(function () {});
  }

  function toggleAiControls() {
    var on = state.aiEnabled;
    ["fr-load-aspects", "fr-load-daivan"].forEach(function (id) {
      var el = $(id);
      if (el) el.style.display = on ? "" : "none";
    });
    var chat = $("fr-chat-form");
    if (chat) chat.style.display = on ? "flex" : "none";
    if (!on) {
      var intro = document.querySelector(".fr-chat-intro");
      if (intro) intro.textContent = "Tính năng luận giải bằng AI hiện chưa được bật trên máy chủ. Lá số phía trên vẫn đầy đủ.";
    }
  }

  function initReadings() {
    $("fr-load-aspects").addEventListener("click", function () {
      var btn = this;
      btn.disabled = true;
      var target = $("fr-aspects");
      target.innerHTML = '<p class="fr-spinner">Đang luận giải…</p>';
      postJSON("/api/interpret", { chart: state.chart }).then(function (res) {
        if (!res.ok) {
          target.innerHTML = '<p class="fr-note">' + ((res.data && res.data.message) || "Không luận giải được.") + "</p>";
          btn.disabled = false;
          return;
        }
        renderAspects(res.data.aspects);
      }).catch(function () {
        target.innerHTML = '<p class="fr-note">Lỗi kết nối.</p>';
        btn.disabled = false;
      });
    });

    $("fr-load-daivan").addEventListener("click", function () {
      var btn = this;
      btn.disabled = true;
      var target = $("fr-daivan");
      target.innerHTML = '<p class="fr-spinner">Đang luận giải đại vận…</p>';
      postJSON("/api/dai-van", { chart: state.chart }).then(function (res) {
        if (!res.ok) {
          target.innerHTML = '<p class="fr-note">' + ((res.data && res.data.message) || "Không luận giải được.") + "</p>";
          btn.disabled = false;
          return;
        }
        renderDaiVan(res.data.text);
      }).catch(function () {
        target.innerHTML = '<p class="fr-note">Lỗi kết nối.</p>';
        btn.disabled = false;
      });
    });

    var form = $("fr-chat-form");
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      sendChat();
    });
    var cv = $("fr-chat-voice");
    if (!SR) cv.hidden = true;
    cv.addEventListener("click", function () {
      listen(function (text) {
        $("fr-chat-input").value = text;
      }, cv);
    });
  }

  var ASPECT_LABELS = {
    tong_quan: "Tính cách tổng quan",
    cong_viec: "Công việc & sự nghiệp",
    suc_khoe: "Sức khỏe",
    hon_nhan: "Hôn nhân & tình duyên",
    ban_be: "Bạn bè & giao tiếp",
    gia_dinh: "Gia đình",
  };

  function renderAspects(aspects) {
    var target = $("fr-aspects");
    target.innerHTML = "";
    var order = ["tong_quan", "cong_viec", "suc_khoe", "hon_nhan", "ban_be", "gia_dinh"];
    var any = false;
    order.forEach(function (key) {
      var text = aspects[key];
      if (!text) return;
      any = true;
      var el = document.createElement("div");
      el.className = "fr-aspect";
      el.innerHTML = "<h4>" + (ASPECT_LABELS[key] || key) + "</h4><p></p>";
      el.querySelector("p").textContent = text;
      target.appendChild(el);
    });
    if (!any) target.innerHTML = '<p class="fr-note">Chưa có nội dung luận giải.</p>';
  }

  function renderDaiVan(text) {
    var target = $("fr-daivan");
    target.innerHTML = "";
    var lines = text.split(/\n+/).filter(function (l) { return l.trim(); });
    lines.forEach(function (line) {
      var item = document.createElement("div");
      item.className = "fr-daivan-item";
      // Bold a leading "x-y tuổi:" age marker when present.
      var m = line.match(/^\s*[-•*]?\s*([0-9]{1,3}\s*[-–]\s*[0-9]{1,3}\s*tuổi)\s*[:：]?\s*(.*)$/i);
      if (m) {
        item.innerHTML = '<span class="fr-daivan-age">' + m[1] + "</span>: ";
        item.appendChild(document.createTextNode(m[2]));
      } else {
        item.textContent = line.replace(/^\s*[-•*]\s*/, "");
      }
      target.appendChild(item);
    });
    if (!lines.length) target.textContent = text;
  }

  function sendChat() {
    var input = $("fr-chat-input");
    var q = input.value.trim();
    if (!q) return;
    input.value = "";
    appendMsg("user", q);
    state.chatHistory.push({ role: "user", content: q });

    var thinking = appendMsg("ai", "…");
    postJSON("/api/chat", {
      chart: state.chart,
      question: q,
      history: state.chatHistory.slice(0, -1),
    }).then(function (res) {
      var answer = res.ok ? res.data.answer : ((res.data && res.data.message) || "Xin lỗi, chưa trả lời được.");
      thinking.textContent = answer;
      if (res.ok) state.chatHistory.push({ role: "assistant", content: answer });
    }).catch(function () {
      thinking.textContent = "Lỗi kết nối. Vui lòng thử lại.";
    });
  }

  function appendMsg(role, text) {
    var log = $("fr-chat-log");
    var msg = document.createElement("div");
    msg.className = "fr-msg " + (role === "user" ? "fr-msg-user" : "fr-msg-ai");
    msg.textContent = text;
    log.appendChild(msg);
    log.scrollTop = log.scrollHeight;
    return msg;
  }

  // --- Boot --------------------------------------------------------------

  function init() {
    initInput();
    initConfirm();
    initReadings();
    loadConfig();
    $("fr-restart").addEventListener("click", function () {
      show("input");
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
