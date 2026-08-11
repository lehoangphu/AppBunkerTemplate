/*
 * MeetingApp client.
 *
 * The page arrives already decided by the server: `.ma-root` carries whether Google sign-in is
 * configured and whether someone is signed in, so this script only reveals the right surface (the
 * sign-in gate or the app) with no flash, then hydrates the two real screens.
 *
 * Chat and Calendar are painted from the JSON API rather than inlined, so both render the same way:
 * fetch, then draw. They start empty — no fabricated conversations or events — and the Calendar
 * shows the real current week and month. The one genuinely live data source is the search box, which
 * queries the tenant directory (`/meetingapp/api/people`) of real signed-in users.
 */

const root = document.querySelector(".ma-root");
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => Array.from(el.querySelectorAll(sel));

const BASE = "/meetingapp";

const AVATAR_PALETTE = [
  "#6b5bd6", "#2b7cd3", "#3d8f4e", "#d3661f",
  "#c74baa", "#c0392b", "#0f7b8a", "#7a5901",
];

function initials(name) {
  const parts = (name || "").trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function colorFor(seed) {
  let hash = 0;
  for (const ch of seed || "") hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return AVATAR_PALETTE[hash % AVATAR_PALETTE.length];
}

function useSvg(id, cls) {
  return `<svg viewBox="0 0 24 24"${cls ? ` class="${cls}"` : ""}><use href="#${id}"/></svg>`;
}

async function getJSON(path) {
  const res = await fetch(BASE + path, { headers: { Accept: "application/json" } });
  if (!res.ok) throw await apiError(res, path);
  return res.json();
}

/*
 * The meetings API answers failures with a typed body — `{error: {code, message, retryable}}` —
 * so the UI can branch on a stable code instead of parsing prose. Anything that predates that
 * (or an HTML error page) still yields a usable Error, just without a code.
 */
async function apiError(res, path) {
  let payload = null;
  try {
    payload = await res.json();
  } catch {
    /* not JSON — fall through to a status-only error */
  }
  const info = payload && payload.error ? payload.error : null;
  const err = new Error(info ? info.message : `${path} -> ${res.status}`);
  err.status = res.status;
  err.code = info ? info.code : "";
  err.retryable = info ? !!info.retryable : false;
  return err;
}

/* ---- Boot: gate vs app ---------------------------------------------------------------------- */
function boot() {
  const configured = root.dataset.configured === "true";
  const signedIn = root.dataset.signedIn === "true";
  const gate = $("#ma-gate");
  const app = $("#ma-app");

  if (!configured || !signedIn) {
    gate.hidden = false;
    app.hidden = true;
    $("#ma-gate-unavailable").hidden = configured;
    $("#ma-gate-signin").hidden = !configured;
    return;
  }

  gate.hidden = true;
  app.hidden = false;
  hydrateMe();
  wireTabs();
  wireChat();
  wireConversation();
  wireCalendar();
  wireMeetings();
  loadConfigThenAcs();
  loadThreads();
  // Calendar data is fetched now but laid out lazily (it needs a visible width to measure).
  loadCalendar();
  loadMeetings();
  applyInitialTab();
  applyDeepLink();
}

/* ---- The signed-in user --------------------------------------------------------------------- */
function meAvatarHTML() {
  const name = root.dataset.name || "";
  const picture = root.dataset.picture || "";
  const bg = colorFor(name || root.dataset.email || "me");
  const inner = picture
    ? `<img src="${picture}" alt="" referrerpolicy="no-referrer" />`
    : initials(name);
  return { inner, bg };
}

function hydrateMe() {
  const { inner, bg } = meAvatarHTML();
  $$(".ma-me").forEach((el) => {
    el.style.background = bg;
    el.innerHTML = inner + `<span class="ma-presence is-available"></span>`;
  });
  const moreList = $("#ma-more-list");
  if (moreList) {
    const name = root.dataset.name || "";
    const email = root.dataset.email || "";
    moreList.innerHTML =
      `<div class="ma-more-me">` +
      `<span class="ma-avatar" style="background:${bg}">` +
      (root.dataset.picture ? `<img src="${root.dataset.picture}" alt="" referrerpolicy="no-referrer" />` : initials(name)) +
      `<span class="ma-presence is-available"></span></span>` +
      `<span><div class="ma-more-name">${escapeHtml(name)}</div>` +
      `<div class="ma-more-email">${escapeHtml(email)}</div></span></div>`;
  }
}

function escapeHtml(s) {
  return (s || "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* ---- Tabs ----------------------------------------------------------------------------------- */
const VIEWS = ["activity", "chat", "calendar", "calls", "files", "more"];
let currentTab = "chat";

function wireTabs() {
  $$(".ma-tab").forEach((tab) => {
    tab.addEventListener("click", () => selectTab(tab.dataset.tab));
  });
  window.addEventListener("hashchange", applyInitialTab);
}

function applyInitialTab() {
  const hash = (location.hash || "").replace("#", "");
  const tab = hash.split("/")[0];
  selectTab(VIEWS.includes(tab) ? tab : "chat", true);
}

/*
 * `#join/<code>` is the shareable form of a meeting invitation. It is handled once at boot rather
 * than on every hashchange, so returning from a meeting doesn't drop the person straight back into
 * the prejoin screen they just left.
 */
function applyDeepLink() {
  const hash = (location.hash || "").replace("#", "");
  if (!hash.startsWith("join/")) return;
  const code = hash.slice(5).trim();
  history.replaceState(null, "", "#calls");
  if (code) joinByCode(code);
}

function selectTab(name, silent) {
  if (!VIEWS.includes(name)) name = "chat";
  currentTab = name;
  $$(".ma-tab").forEach((t) => t.classList.toggle("is-active", t.dataset.tab === name));
  $$(".ma-view").forEach((v) => (v.hidden = v.id !== `ma-view-${name}`));
  if (!silent && location.hash !== `#${name}`) {
    history.replaceState(null, "", `#${name}`);
  }
  if (name === "calendar" && calMode === "day") layoutCalendar();
  if (name === "calls") loadMeetings();
  if (name === "activity") renderActivity();
}

/* ---- Chat: real ACS threads ----------------------------------------------------------------- */
let threadData = [];
let activeFilter = "all";
let searchTimer = null;

function wireChat() {
  $$(".ma-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      activeFilter = chip.dataset.filter;
      $$(".ma-chip").forEach((c) => c.classList.toggle("is-active", c === chip));
      renderChatList();
    });
  });

  const search = $("#ma-search");
  search.addEventListener("input", () => {
    const q = search.value.trim();
    clearTimeout(searchTimer);
    if (!q) {
      showPeople(false);
      return;
    }
    searchTimer = setTimeout(() => runPeopleSearch(q), 180);
  });
  $("#ma-chat-search-btn").addEventListener("click", () => search.focus());
}

async function loadThreads() {
  try {
    const d = await getJSON("/api/threads");
    threadData = d.threads || [];
  } catch {
    threadData = [];
  }
  renderChatList();
}

function threadRowHTML(t) {
  const other = t.other || {};
  const name = other.name || other.email || t.topic || "Chat";
  const bg = colorFor(name || other.email);
  const avatarInner = other.picture
    ? `<img src="${other.picture}" alt="" referrerpolicy="no-referrer" />`
    : initials(name);
  return (
    `<div class="ma-row" data-thread="${t.threadId}">` +
    `<span class="ma-avatar" style="background:${bg}">${avatarInner}</span>` +
    `<span class="ma-row-main">` +
    `<span class="ma-row-top"><span class="ma-name">${escapeHtml(name)}</span></span>` +
    `<span class="ma-row-bot"><span class="ma-preview">${escapeHtml(other.email || "")}</span></span>` +
    `</span></div>`
  );
}

function renderChatList() {
  showPeople(false);
  const list = $("#ma-chat-list");
  if (activeFilter !== "all") {
    // Unread / @Mentions / Meetings aren't tracked yet — show an honest empty state.
    list.innerHTML = `<div class="ma-coming">Nothing here.</div>`;
    return;
  }
  if (!threadData.length) {
    list.innerHTML = `<div class="ma-coming">No chats yet. Search for someone above to start a conversation.</div>`;
    return;
  }
  list.innerHTML = threadData.map(threadRowHTML).join("");
  $$("#ma-chat-list .ma-row").forEach((row) => {
    const t = threadData.find((x) => x.threadId === row.dataset.thread);
    if (t) row.addEventListener("click", () => openConversation(t));
  });
}

function showPeople(on) {
  $("#ma-people").hidden = !on;
  $("#ma-chat-list").hidden = on;
}

async function runPeopleSearch(query) {
  try {
    const data = await getJSON("/api/people?q=" + encodeURIComponent(query));
    const listEl = $("#ma-people-list");
    const people = data.people || [];
    listEl.innerHTML = people.map(personHTML).join("");
    people.forEach((p) => {
      const el = listEl.querySelector(`.ma-person[data-id="${cssEscape(p.id)}"]`);
      if (!el) return;
      const msgBtn = el.querySelector(".ma-act-message");
      const callBtn = el.querySelector(".ma-act-call");
      if (msgBtn) msgBtn.addEventListener("click", (e) => { e.stopPropagation(); startThreadWith(p); });
      if (callBtn) callBtn.addEventListener("click", (e) => { e.stopPropagation(); startCall(p); });
    });
    $("#ma-people-empty").hidden = people.length > 0;
    showPeople(true);
  } catch {
    showPeople(false);
  }
}

function cssEscape(s) {
  return (s || "").replace(/["\\]/g, "\\$&");
}

function personHTML(person) {
  const bg = colorFor(person.name || person.email);
  const avatarInner = person.picture
    ? `<img src="${person.picture}" alt="" referrerpolicy="no-referrer" />`
    : initials(person.name);
  const callBtn = acsCfg.calling
    ? `<button class="ma-person-act ma-act-call" type="button" aria-label="Call ${escapeHtml(person.name)}">${useSvg("ma-i-phone")}</button>`
    : "";
  const msgBtn = acsCfg.chat
    ? `<button class="ma-person-act ma-act-message" type="button" aria-label="Message ${escapeHtml(person.name)}">${useSvg("ma-i-chat")}</button>`
    : "";
  const actions = (msgBtn || callBtn)
    ? `<span class="ma-person-actions">${msgBtn}${callBtn}</span>`
    : "";
  return (
    `<div class="ma-person" data-id="${escapeHtml(person.id)}">` +
    `<span class="ma-avatar" style="background:${bg}">${avatarInner}</span>` +
    `<span class="ma-person-main">` +
    `<div class="ma-person-name">${escapeHtml(person.name)}</div>` +
    `<div class="ma-person-sub">${escapeHtml(person.email)}</div>` +
    `</span>${actions}</div>`
  );
}

/* ---- Calendar ------------------------------------------------------------------------------- */
const CAL_START_HOUR = 8;
const CAL_END_HOUR = 20;
const CAL_HOUR_H = 60;
const CAL_GUTTER = 52;
const CAL_RIGHT_PAD = 12;

// The real current week (Sunday–Saturday containing today), with today marked and selected. No
// fabricated dates — the calendar reflects the actual date it is opened on.
const DOW_LETTERS = ["S", "M", "T", "W", "T", "F", "S"];

function ymd(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function buildWeek(anchor) {
  const today = anchor || new Date();
  const sunday = new Date(today);
  sunday.setDate(today.getDate() - today.getDay());
  const week = [];
  for (let i = 0; i < 7; i++) {
    const d = new Date(sunday);
    d.setDate(sunday.getDate() + i);
    week.push({ dow: DOW_LETTERS[i], num: d.getDate(), date: ymd(d) });
  }
  return { week, month: today.toLocaleString(undefined, { month: "long" }) };
}

const TODAY_YMD = ymd(new Date());
let weekAnchor = new Date();
let WEEK = buildWeek(weekAnchor).week;
let selectedDate = TODAY_YMD;

let calData = { label: "", events: [] };
let calMode = "day";

function wireCalendar() {
  $("#ma-cal-today").addEventListener("click", () => {
    weekAnchor = new Date();
    WEEK = buildWeek(weekAnchor).week;
    selectedDate = TODAY_YMD;
    renderWeek();
    loadCalendar();
  });
  $("#ma-cal-join").addEventListener("click", () => openJoinSheet());
  $("#ma-cal-fab").addEventListener("click", () => openScheduleSheet());
  $$("#ma-cal-segment .ma-seg").forEach((seg) => {
    seg.addEventListener("click", () => {
      calMode = seg.dataset.mode;
      $$("#ma-cal-segment .ma-seg").forEach((s) => s.classList.toggle("is-active", s === seg));
      $("#ma-cal-day").hidden = calMode !== "day";
      $("#ma-cal-agenda").hidden = calMode !== "agenda";
      if (calMode === "day") layoutCalendar();
      else renderAgenda();
    });
  });
}

async function loadCalendar() {
  const offset = new Date().getTimezoneOffset();
  try {
    calData = await getJSON(
      `/api/calendar?date=${encodeURIComponent(selectedDate)}&offset=${offset}`
    );
  } catch {
    calData = { label: "", events: [] };
  }
  const shown = new Date(selectedDate + "T12:00:00");
  $("#ma-cal-title").textContent = shown.toLocaleString(undefined, { month: "long" });
  renderWeek();
  if (calMode === "day") layoutCalendar();
  else renderAgenda();
}

function renderWeek() {
  $("#ma-week").innerHTML = WEEK.map((d) => {
    const cls =
      (d.date === selectedDate ? " is-selected" : "") + (d.date === TODAY_YMD ? " is-today" : "");
    return (
      `<button class="ma-day${cls}" type="button" data-date="${d.date}">` +
      `<span class="ma-day-dow">${d.dow}</span>` +
      `<span class="ma-day-num">${d.num}</span></button>`
    );
  }).join("");
  $$("#ma-week .ma-day").forEach((day) => {
    day.addEventListener("click", () => {
      selectedDate = day.dataset.date;
      renderWeek();
      loadCalendar();
    });
  });
}

function minutesOf(hhmm) {
  const [h, m] = (hhmm || "0:0").split(":").map(Number);
  return h * 60 + m;
}

function renderAgenda() {
  const list = $("#ma-agenda-list");
  const events = calData.events || [];
  if (!events.length) {
    list.innerHTML = `<div class="ma-coming">Nothing scheduled. Tap + to create a meeting.</div>`;
    return;
  }
  list.innerHTML = events.map((ev) => meetingRowHTML(eventToMeeting(ev))).join("");
  wireMeetingRows(list, events.map(eventToMeeting));
}

// The calendar payload is the timeline's shape; the row renderer wants a meeting's shape.
function eventToMeeting(ev) {
  return {
    id: ev.meetingId || ev.id,
    code: ev.code,
    title: ev.title,
    status: ev.status,
    open: ev.open,
    _time: fmtHM(ev.start),
    _dayLabel: "",
    organizer: { name: ev.subtitle },
  };
}

/* The calendar sends "H:MM" on a 24-hour clock. Every other surface shows a locale-formatted
   12/24-hour time, so convert rather than printing "15:30" next to "03:30 PM" elsewhere. */
function fmtHM(hm) {
  const [h, m] = String(hm || "").split(":").map(Number);
  if (!Number.isFinite(h) || !Number.isFinite(m)) return hm || "";
  const d = new Date();
  d.setHours(h, m, 0, 0);
  return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}

let calendarLaidOut = false;
function layoutCalendar() {
  const timeline = $("#ma-timeline");
  const width = timeline.clientWidth;
  if (!width) return; // still hidden; will lay out when shown
  calendarLaidOut = true;

  const totalHeight = (CAL_END_HOUR - CAL_START_HOUR) * CAL_HOUR_H;
  timeline.style.height = totalHeight + 24 + "px";

  let html = "";
  for (let h = CAL_START_HOUR; h <= CAL_END_HOUR; h++) {
    const top = (h - CAL_START_HOUR) * CAL_HOUR_H;
    html +=
      `<div class="ma-hour" style="top:${top}px">` +
      `<span class="ma-hour-label">${String(h).padStart(2, "0")}:00</span></div>`;
  }

  const contentW = width - CAL_GUTTER - CAL_RIGHT_PAD;
  for (const ev of calData.events || []) {
    const start = minutesOf(ev.start);
    const end = minutesOf(ev.end);
    const top = ((start - CAL_START_HOUR * 60) / 60) * CAL_HOUR_H;
    const height = Math.max(24, ((end - start) / 60) * CAL_HOUR_H - 3);
    const cols = ev.columns || 1;
    const col = ev.column || 0;
    const colW = contentW / cols;
    const left = CAL_GUTTER + col * colW;
    const w = colW - 4;
    const cancelled = ev.status === "cancelled" ? " is-cancelled" : "";
    html +=
      `<div class="ma-event cat-${ev.category}${ev.tentative ? " is-tentative" : ""}${cancelled}" ` +
      `style="top:${top}px;height:${height}px;left:${left}px;width:${w}px" ` +
      `data-id="${escapeHtml(ev.meetingId || ev.id)}">` +
      `<div class="ma-event-title">${escapeHtml(ev.title)}</div>` +
      (ev.subtitle ? `<div class="ma-event-sub">${escapeHtml(ev.subtitle)}</div>` : "") +
      `</div>`;
  }
  timeline.innerHTML = html;
  $$("#ma-timeline .ma-event").forEach((el) => {
    el.addEventListener("click", () => openMeetingSheet(el.dataset.id));
  });
}

let resizeTimer = null;
window.addEventListener("resize", () => {
  if (currentTab !== "calendar") return;
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(layoutCalendar, 120);
});

/* ============================================================================================= */
/* ACS: real chat (server-proxied) + 1:1 voice calling (browser SDK).                            */
/* ============================================================================================= */

const ACS_COMMON_URL = "https://esm.sh/@azure/communication-common@2.3.1";
const ACS_CALLING_URL = "https://esm.sh/@azure/communication-calling@1.34.1";

let acsCfg = { chat: false, calling: false };
let acsToken = null; // {userId, token, expiresOn, endpoint}
let myAcsId = null;

async function postJSON(path, body, method) {
  const res = await fetch(BASE + path, {
    method: method || "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body || {}),
  });
  if (!res.ok) throw await apiError(res, path);
  return res.json();
}

async function loadConfigThenAcs() {
  try {
    const cfg = await getJSON("/config");
    acsCfg = { chat: !!cfg.chat, calling: !!cfg.calling };
  } catch {
    acsCfg = { chat: false, calling: false };
  }
  // Bring up the call agent shortly after paint so incoming calls are received, without blocking
  // first render or prompting for the microphone until a call is actually placed or answered.
  if (acsCfg.calling) setTimeout(() => ensureCallAgent().catch(() => {}), 1200);
}

async function fetchToken() {
  const tok = await getJSON("/api/acs/token");
  acsToken = tok;
  myAcsId = tok.userId;
  return tok;
}

async function ensureToken() {
  if (acsToken && new Date(acsToken.expiresOn).getTime() - Date.now() > 60000) return acsToken;
  return fetchToken();
}

/* ---- Conversation (chat) -------------------------------------------------------------------- */
let activeThread = null;
let pollTimer = null;
let lastMsgIds = "";

function wireConversation() {
  $("#ma-conv-back").addEventListener("click", closeConversation);
  $("#ma-conv-call").addEventListener("click", () => {
    if (activeThread) startCall(activeThread.other);
  });
  $("#ma-composer").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#ma-composer-input");
    const text = input.value.trim();
    if (!text || !activeThread) return;
    input.value = "";
    sendMessage(text);
  });
}

async function startThreadWith(person) {
  try {
    const thread = await postJSON("/api/threads", { id: person.id });
    thread.other = thread.other || person;
    openConversation(thread);
  } catch {
    alert("Couldn't start the conversation. Chat may be unavailable.");
  }
}

function openConversation(thread) {
  activeThread = thread;
  lastMsgIds = "";
  const other = thread.other || {};
  const name = other.name || other.email || thread.topic || "Chat";
  const bg = colorFor(name || other.email);
  const av = $("#ma-conv-avatar");
  av.style.background = bg;
  av.innerHTML = other.picture
    ? `<img src="${other.picture}" alt="" referrerpolicy="no-referrer" />`
    : initials(name);
  $("#ma-conv-name").textContent = name;
  $("#ma-conv-sub").textContent = other.email || "";
  $("#ma-conv-call").hidden = !acsCfg.calling;
  $("#ma-msgs").innerHTML = `<div class="ma-msg-empty">Loading…</div>`;
  const conv = $("#ma-conv");
  conv.hidden = false;
  conv.setAttribute("aria-hidden", "false");
  refreshMessages(true);
  clearInterval(pollTimer);
  pollTimer = setInterval(() => refreshMessages(false), 2500);
  setTimeout(() => $("#ma-composer-input").focus(), 50);
}

function closeConversation() {
  clearInterval(pollTimer);
  pollTimer = null;
  activeThread = null;
  const conv = $("#ma-conv");
  conv.hidden = true;
  conv.setAttribute("aria-hidden", "true");
  loadThreads();
}

async function refreshMessages(force) {
  if (!activeThread) return;
  try {
    const d = await getJSON(
      "/api/threads/" + encodeURIComponent(activeThread.threadId) + "/messages"
    );
    const msgs = d.messages || [];
    const sig = msgs.map((m) => m.id).join(",");
    if (!force && sig === lastMsgIds) return;
    lastMsgIds = sig;
    renderMessages(msgs);
  } catch {
    /* transient — keep the current view */
  }
}

function renderMessages(msgs) {
  const box = $("#ma-msgs");
  if (!msgs.length) {
    box.innerHTML = `<div class="ma-msg-empty">No messages yet. Say hello 👋</div>`;
    return;
  }
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  box.innerHTML = msgs
    .map(
      (m) =>
        `<div class="ma-msg ${m.mine ? "ma-msg-mine" : "ma-msg-theirs"}">${escapeHtml(m.content)}</div>`
    )
    .join("");
  if (nearBottom) box.scrollTop = box.scrollHeight;
}

async function sendMessage(text) {
  if (!activeThread) return;
  try {
    await postJSON(
      "/api/threads/" + encodeURIComponent(activeThread.threadId) + "/messages",
      { content: text }
    );
    await refreshMessages(true);
  } catch {
    alert("Message failed to send.");
  }
}

/* ---- Calling -------------------------------------------------------------------------------- */
let callClient = null;
let callAgent = null;
let currentCall = null;
let pendingIncoming = null;
let isMuted = false;

async function ensureCallAgent() {
  if (callAgent) return callAgent;
  const [{ CallClient }, { AzureCommunicationTokenCredential }] = await Promise.all([
    import(ACS_CALLING_URL),
    import(ACS_COMMON_URL),
  ]);
  await ensureToken();
  const credential = new AzureCommunicationTokenCredential({
    token: acsToken.token,
    tokenRefresher: async () => (await fetchToken()).token,
    refreshProactively: true,
  });
  callClient = new CallClient();
  callAgent = await callClient.createCallAgent(credential, {
    displayName: root.dataset.name || "MeetingApp user",
  });
  callAgent.on("incomingCall", onIncomingCall);
  return callAgent;
}

async function startCall(person) {
  if (!person || !acsCfg.calling) return;
  try {
    const { acsUserId } = await postJSON("/api/acs/identity", { id: person.id });
    showCallUI(person.name || person.email || "", "Calling…", false);
    await ensureCallAgent();
    await ensureMicPermission();
    currentCall = callAgent.startCall([{ communicationUserId: acsUserId }], {
      audioOptions: { muted: false },
    });
    wireCall(currentCall);
  } catch (e) {
    setCallStatus("Call failed");
    setTimeout(closeCallUI, 1500);
  }
}

async function ensureMicPermission() {
  try {
    const dm = await callClient.getDeviceManager();
    await dm.askDevicePermission({ audio: true, video: false });
  } catch {
    /* the call will surface a clearer error if the mic is truly unavailable */
  }
}

function onIncomingCall(e) {
  if (currentCall) {
    e.incomingCall.reject().catch(() => {});
    return;
  }
  pendingIncoming = e.incomingCall;
  showCallUI("Incoming call", "wants to talk to you", true);
  pendingIncoming.on("callEnded", () => {
    pendingIncoming = null;
    closeCallUI();
  });
}

async function acceptIncoming() {
  if (!pendingIncoming) return;
  try {
    await ensureMicPermission();
    currentCall = await pendingIncoming.accept();
    pendingIncoming = null;
    $("#ma-call-accept").hidden = true;
    wireCall(currentCall);
  } catch {
    closeCallUI();
  }
}

function wireCall(call) {
  isMuted = false;
  updateMuteButton();
  const sync = () => {
    const state = call.state;
    if (state === "Connected") setCallStatus("Connected", true);
    else if (state === "Connecting" || state === "Ringing") setCallStatus("Ringing…");
    else if (state === "Disconnected") {
      currentCall = null;
      closeCallUI();
    }
  };
  call.on("stateChanged", sync);
  sync();
}

function updateMuteButton() {
  const btn = $("#ma-call-mute");
  btn.classList.toggle("is-muted", isMuted);
  btn.querySelector("use").setAttribute("href", isMuted ? "#ma-i-mic-off" : "#ma-i-mic");
}

/* ---- Call UI -------------------------------------------------------------------------------- */
function showCallUI(name, status, incoming) {
  const av = $("#ma-call-avatar");
  av.style.background = colorFor(name || "call");
  av.innerHTML = initials(name);
  $("#ma-call-name").textContent = name;
  setCallStatus(status);
  $("#ma-call-accept").hidden = !incoming;
  const overlay = $("#ma-call");
  overlay.hidden = false;
  overlay.setAttribute("aria-hidden", "false");
}

function setCallStatus(text, connected) {
  const el = $("#ma-call-status");
  el.textContent = text;
  el.classList.toggle("is-connected", !!connected);
}

function closeCallUI() {
  const overlay = $("#ma-call");
  overlay.hidden = true;
  overlay.setAttribute("aria-hidden", "true");
  isMuted = false;
}

async function hangUp() {
  try {
    if (currentCall) await currentCall.hangUp();
    else if (pendingIncoming) await pendingIncoming.reject();
  } catch {
    /* ignore */
  }
  currentCall = null;
  pendingIncoming = null;
  closeCallUI();
}

async function toggleMute() {
  if (!currentCall) return;
  try {
    if (isMuted) await currentCall.unmute();
    else await currentCall.mute();
    isMuted = !isMuted;
    updateMuteButton();
  } catch {
    /* ignore */
  }
}

document.addEventListener("DOMContentLoaded", () => {});
$("#ma-call-hangup") && $("#ma-call-hangup").addEventListener("click", hangUp);
$("#ma-call-mute") && $("#ma-call-mute").addEventListener("click", toggleMute);
$("#ma-call-accept") && $("#ma-call-accept").addEventListener("click", acceptIncoming);

/* Size *and position* the phone column to the *visual* viewport. On mobile the on-screen keyboard
   shrinks the visual viewport (→ `--ma-vh`) and shifts its top down (→ `--ma-vtop`, the offset iOS
   introduces when it scrolls the document to lift the focused field above the keyboard). The CSS
   anchors `.ma-root` with `position:fixed` and `translateY(--ma-vtop)`, so tracking both keeps the
   whole app — header included — aligned to the visible area instead of scrolling off the top. Falls
   back to a static full-height layout when the API is absent. */
function syncViewportHeight() {
  const vv = window.visualViewport;
  const el = document.documentElement.style;
  if (vv) {
    el.setProperty("--ma-vh", vv.height + "px");
    el.setProperty("--ma-vtop", vv.offsetTop + "px");
  } else {
    el.setProperty("--ma-vh", window.innerHeight + "px");
    el.setProperty("--ma-vtop", "0px");
  }
}
if (window.visualViewport) {
  window.visualViewport.addEventListener("resize", syncViewportHeight);
  window.visualViewport.addEventListener("scroll", syncViewportHeight);
}
window.addEventListener("orientationchange", () => setTimeout(syncViewportHeight, 200));
/* iOS settles visualViewport.offsetTop a beat after focus/resize, so re-sync a few times when a
   field gains focus to catch the final position. */
document.addEventListener("focusin", (e) => {
  const t = e.target;
  if (t && (t.matches("input, textarea") || t.isContentEditable)) {
    [50, 150, 350, 600].forEach((ms) => setTimeout(syncViewportHeight, ms));
  }
});
document.addEventListener("focusout", () => setTimeout(syncViewportHeight, 100));
syncViewportHeight();

/* boot() is called at the very bottom of this file: it touches module state declared in the
   meetings section below, which would be in the temporal dead zone if it ran from here. */

/* ============================================================================================= */
/* Meetings: list, schedule, join by code, prejoin, lobby and the in-meeting stage.               */
/*                                                                                               */
/* Everything the meeting screen shows comes from a single poll of `/api/meetings/<id>/state`,    */
/* resumed with two independent cursors (`since` for events, `msgSince` for chat) because they    */
/* come from two separate sequences and are not comparable. The server decides what the viewer is */
/* allowed to see — this file never filters for privacy, it only draws what it was given.         */
/* ============================================================================================= */

const REACTIONS = ["like", "love", "applause", "laugh", "surprised", "sad"];
const REACTION_EMOJI = {
  like: "👍", love: "❤️", applause: "👏", laugh: "😂", surprised: "😮", sad: "😢",
};
const ROLE_LABEL = {
  organizer: "Organiser", coorganizer: "Co-organiser", presenter: "Presenter", attendee: "",
};
const STATE_POLL_MS = 2500;

let meetingList = [];
let meetingsEnabled = true;

/* ---- Small helpers -------------------------------------------------------------------------- */
function toast(text, isError) {
  const el = $("#ma-toast");
  el.textContent = text;
  el.classList.toggle("is-error", !!isError);
  el.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { el.hidden = true; }, 3200);
}

// A typed error is worth showing verbatim; anything else gets a generic line so a stack trace or
// a raw status code never reaches the screen.
function showError(err, fallback) {
  const known = err && err.code;
  toast(known ? err.message : fallback || "Something went wrong.", true);
}

function fmtTime(iso) {
  return new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}

function fmtDayLabel(iso) {
  const d = new Date(iso);
  const today = new Date();
  const tomorrow = new Date(today);
  tomorrow.setDate(today.getDate() + 1);
  if (ymd(d) === ymd(today)) return "Today";
  if (ymd(d) === ymd(tomorrow)) return "Tomorrow";
  return d.toLocaleDateString(undefined, { weekday: "short", day: "numeric" });
}

function fmtRelative(iso) {
  const secs = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (secs < 60) return "just now";
  if (secs < 3600) return `${Math.floor(secs / 60)}m ago`;
  if (secs < 86400) return `${Math.floor(secs / 3600)}h ago`;
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

// `datetime-local` has no timezone, so it must be read as *local* wall-clock and converted here.
function localInputValue(date) {
  const d = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return d.toISOString().slice(0, 16);
}

function avatarHTML(person, cls) {
  const name = person.name || person.email || "?";
  const bg = colorFor(name);
  const inner = person.picture
    ? `<img src="${escapeHtml(person.picture)}" alt="" referrerpolicy="no-referrer" />`
    : initials(name);
  return `<span class="ma-avatar ${cls || ""}" style="background:${bg}">${inner}</span>`;
}

/* ---- The Meet tab ---------------------------------------------------------------------------- */
function wireMeetings() {
  $("#ma-meet-now").addEventListener("click", meetNow);
  $("#ma-meet-join").addEventListener("click", () => openJoinSheet());
  $("#ma-meet-schedule").addEventListener("click", () => openScheduleSheet());
  $("#ma-meet-refresh").addEventListener("click", () => loadMeetings());
  wireSheet();
  wirePrejoin();
  wireStage();
}

async function loadMeetings() {
  try {
    const d = await getJSON("/api/meetings?days=14");
    meetingList = d.meetings || [];
    meetingsEnabled = true;
  } catch (err) {
    meetingList = [];
    meetingsEnabled = !(err && err.code === "DEPENDENCY_UNAVAILABLE");
  }
  renderMeetings();
  renderActivity();
  updateActivityBadge();
}

function meetingRowHTML(m) {
  const time = m._time || fmtTime(m.startsAt);
  const day = m._dayLabel !== undefined ? m._dayLabel : fmtDayLabel(m.startsAt);
  const past = m.status === "ended" || m.status === "cancelled";
  let pill = "";
  if (m.status === "in_progress") pill = `<span class="ma-pill ma-pill-live">Live</span>`;
  else if (m.status === "cancelled") pill = `<span class="ma-pill ma-pill-cancelled">Cancelled</span>`;
  else if (m.status === "ended") pill = `<span class="ma-pill ma-pill-ended">Ended</span>`;
  const org = (m.organizer && m.organizer.name) || "";
  const joinable = m.open && m.status !== "cancelled";
  return (
    `<div class="ma-mrow${past ? " is-past" : ""}" data-id="${escapeHtml(m.id)}">` +
    `<span class="ma-mrow-when"><span class="ma-mrow-time">${escapeHtml(time)}</span>` +
    (day ? `<span class="ma-mrow-day">${escapeHtml(day)}</span>` : "") + `</span>` +
    `<span class="ma-mrow-main">` +
    `<span class="ma-mrow-title">${pill}${escapeHtml(m.title)}</span>` +
    `<span class="ma-mrow-sub">${escapeHtml(org)}</span></span>` +
    (joinable ? `<button class="ma-mrow-join" type="button" data-join="${escapeHtml(m.id)}">Join</button>` : "") +
    `</div>`
  );
}

function wireMeetingRows(container, items) {
  $$(".ma-mrow", container).forEach((row) => {
    const id = row.dataset.id;
    row.addEventListener("click", (e) => {
      if (e.target.closest("[data-join]")) return;
      openMeetingSheet(id);
    });
    const joinBtn = row.querySelector("[data-join]");
    if (joinBtn) {
      joinBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        const m = (items || []).find((x) => x.id === id);
        openPrejoin(m || { id, title: "Meeting" });
      });
    }
  });
}

function renderMeetings() {
  const list = $("#ma-meet-list");
  if (!meetingsEnabled) {
    list.innerHTML = `<div class="ma-coming">Meetings need the database, which isn't reachable right now.</div>`;
    return;
  }
  const upcoming = meetingList.filter((m) => m.status !== "cancelled");
  if (!upcoming.length) {
    list.innerHTML = `<div class="ma-coming">No meetings in the next two weeks.</div>`;
    return;
  }
  list.innerHTML = upcoming.map((m) => meetingRowHTML(m)).join("");
  wireMeetingRows(list, upcoming);
}

/* ---- Activity: derived from meetings, not invented -------------------------------------------- */
function renderActivity() {
  const list = $("#ma-activity-list");
  if (!list) return;
  const items = [];
  for (const m of meetingList) {
    if (m.status === "in_progress") {
      items.push({ icon: "ma-i-video", text: `<strong>${escapeHtml(m.title)}</strong> is happening now`, when: m.startsAt, id: m.id });
    } else if (m.status === "cancelled") {
      items.push({ icon: "ma-i-x", text: `<strong>${escapeHtml(m.title)}</strong> was cancelled`, when: m.startsAt, id: m.id });
    } else if (new Date(m.startsAt).getTime() - Date.now() < 36e5 && new Date(m.startsAt) > new Date()) {
      items.push({ icon: "ma-i-calendar", text: `<strong>${escapeHtml(m.title)}</strong> starts at ${fmtTime(m.startsAt)}`, when: m.startsAt, id: m.id });
    }
  }
  if (!items.length) {
    list.innerHTML = `<div class="ma-coming">You're all caught up.</div>`;
    return;
  }
  list.innerHTML = items.map((it) =>
    `<div class="ma-act-row" data-id="${escapeHtml(it.id)}">` +
    `<span class="ma-act-ico">${useSvg(it.icon)}</span>` +
    `<span class="ma-act-main"><div class="ma-act-text">${it.text}</div>` +
    `<div class="ma-act-when">${escapeHtml(fmtRelative(it.when))}</div></span></div>`
  ).join("");
  $$(".ma-act-row", list).forEach((row) => {
    row.addEventListener("click", () => openMeetingSheet(row.dataset.id));
  });
}

// The badge counts things that are actually actionable, so it is empty when nothing needs you.
function updateActivityBadge() {
  const live = meetingList.filter((m) => m.status === "in_progress").length;
  const badge = $("#ma-activity-badge");
  if (!badge) return;
  badge.textContent = String(live);
  badge.hidden = live === 0;
}

/* ---- Sheets ---------------------------------------------------------------------------------- */
let sheetSubmit = null;

function wireSheet() {
  $("#ma-sheet-close").addEventListener("click", closeSheet);
  $("#ma-sheet-scrim").addEventListener("click", closeSheet);
  $("#ma-sheet-done").addEventListener("click", () => sheetSubmit && sheetSubmit());
}

function openSheet(title, bodyHTML, doneLabel, onSubmit) {
  $("#ma-sheet-title").textContent = title;
  $("#ma-sheet-body").innerHTML = bodyHTML;
  const done = $("#ma-sheet-done");
  done.textContent = doneLabel || "";
  done.hidden = !doneLabel;
  done.disabled = false;
  sheetSubmit = onSubmit || null;
  const sheet = $("#ma-sheet");
  sheet.hidden = false;
  sheet.setAttribute("aria-hidden", "false");
}

function closeSheet() {
  const sheet = $("#ma-sheet");
  sheet.hidden = true;
  sheet.setAttribute("aria-hidden", "true");
  sheetSubmit = null;
}

/* ---- Schedule a meeting ----------------------------------------------------------------------- */
let inviteePicks = [];

function openScheduleSheet() {
  inviteePicks = [];
  const start = new Date(Math.ceil(Date.now() / 9e5) * 9e5); // next quarter hour
  const end = new Date(start.getTime() + 36e5);
  openSheet(
    "New meeting",
    `<label class="ma-field"><span class="ma-field-label">Title</span>
       <input class="ma-input" id="ma-f-title" type="text" placeholder="Meeting" maxlength="200" /></label>
     <div class="ma-field-row">
       <label class="ma-field"><span class="ma-field-label">Starts</span>
         <input class="ma-input" id="ma-f-start" type="datetime-local" value="${localInputValue(start)}" /></label>
       <label class="ma-field"><span class="ma-field-label">Ends</span>
         <input class="ma-input" id="ma-f-end" type="datetime-local" value="${localInputValue(end)}" /></label>
     </div>
     <label class="ma-field"><span class="ma-field-label">Who can join without waiting</span>
       <select class="ma-select" id="ma-f-admission">
         <option value="invited">People I invite</option>
         <option value="everyone">Anyone with the code</option>
         <option value="organizer">Only me — everyone else waits</option>
       </select></label>
     <label class="ma-field"><span class="ma-field-label">Invite people</span>
       <input class="ma-input" id="ma-f-people" type="text" placeholder="Search your organisation" autocomplete="off" />
       <div class="ma-chiplist" id="ma-f-chips"></div>
       <div id="ma-f-results"></div></label>
     <div class="ma-field-error" id="ma-f-error" hidden></div>`,
    "Create",
    submitSchedule
  );
  wireInviteePicker();
}

function renderInviteeChips() {
  $("#ma-f-chips").innerHTML = inviteePicks.map((p) =>
    `<span class="ma-chip-person">${escapeHtml(p.name || p.email)}` +
    `<button type="button" data-rm="${escapeHtml(p.id)}" aria-label="Remove">${useSvg("ma-i-x")}</button></span>`
  ).join("");
  $$("#ma-f-chips [data-rm]").forEach((btn) => {
    btn.addEventListener("click", () => {
      inviteePicks = inviteePicks.filter((p) => p.id !== btn.dataset.rm);
      renderInviteeChips();
    });
  });
}

function wireInviteePicker() {
  const input = $("#ma-f-people");
  if (!input) return;
  let timer = null;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    const results = $("#ma-f-results");
    if (!q) { results.innerHTML = ""; return; }
    timer = setTimeout(async () => {
      try {
        const d = await getJSON("/api/people?q=" + encodeURIComponent(q));
        const people = (d.people || []).filter((p) => !inviteePicks.some((x) => x.id === p.id));
        results.innerHTML = people.map((p) =>
          `<div class="ma-invitee" data-add="${escapeHtml(p.id)}">` +
          avatarHTML(p) +
          `<span class="ma-invitee-main"><div class="ma-invitee-name">${escapeHtml(p.name)}</div>` +
          `<div class="ma-invitee-sub">${escapeHtml(p.email)}</div></span></div>`
        ).join("");
        $$("[data-add]", results).forEach((row) => {
          row.addEventListener("click", () => {
            const p = people.find((x) => x.id === row.dataset.add);
            if (p) { inviteePicks.push(p); renderInviteeChips(); }
            input.value = "";
            results.innerHTML = "";
          });
        });
      } catch {
        results.innerHTML = "";
      }
    }, 180);
  });
}

function fieldError(text) {
  const el = $("#ma-f-error");
  if (!el) return;
  el.textContent = text;
  el.hidden = !text;
}

async function submitSchedule() {
  const title = $("#ma-f-title").value.trim();
  const startVal = $("#ma-f-start").value;
  const endVal = $("#ma-f-end").value;
  if (!startVal || !endVal) return fieldError("Pick a start and an end time.");
  const startsAt = new Date(startVal);
  const endsAt = new Date(endVal);
  if (!(endsAt > startsAt)) return fieldError("The end time has to be after the start time.");
  fieldError("");
  $("#ma-sheet-done").disabled = true;
  try {
    const created = await postJSON("/api/meetings", {
      title,
      startsAt: startsAt.toISOString(),
      endsAt: endsAt.toISOString(),
      admission: $("#ma-f-admission").value,
      invitees: inviteePicks.map((p) => p.id),
    });
    closeSheet();
    await loadMeetings();
    await loadCalendar();
    openMeetingSheet(created.id);
  } catch (err) {
    $("#ma-sheet-done").disabled = false;
    fieldError(err && err.code ? err.message : "Couldn't create the meeting.");
  }
}

/* ---- Meet now ---------------------------------------------------------------------------------- */
async function meetNow() {
  try {
    const created = await postJSON("/api/meetings", { title: "Instant meeting", instant: true });
    await loadMeetings();
    openPrejoin(created);
  } catch (err) {
    showError(err, "Couldn't start the meeting.");
  }
}

/* ---- Join with a code -------------------------------------------------------------------------- */
function openJoinSheet() {
  openSheet(
    "Join a meeting",
    `<label class="ma-field"><span class="ma-field-label">Meeting code</span>
       <input class="ma-input ma-input-code" id="ma-f-code" type="text" inputmode="text"
              placeholder="abc-defg-hij" autocomplete="off" autocapitalize="none" spellcheck="false" /></label>
     <div class="ma-field-hint">Ask the organiser for the code, or open the link they shared.</div>
     <div class="ma-field-error" id="ma-f-error" hidden></div>`,
    "Join",
    async () => {
      const code = $("#ma-f-code").value.trim();
      if (!code) return fieldError("Enter the meeting code.");
      fieldError("");
      $("#ma-sheet-done").disabled = true;
      const ok = await joinByCode(code, (msg) => {
        $("#ma-sheet-done").disabled = false;
        fieldError(msg);
      });
      if (ok) closeSheet();
    }
  );
  setTimeout(() => { const el = $("#ma-f-code"); if (el) el.focus(); }, 60);
}

async function joinByCode(code, onError) {
  try {
    const m = await postJSON("/api/meetings/resolve", { code });
    openPrejoin(m);
    return true;
  } catch (err) {
    const msg = err && err.code === "MEETING_NOT_FOUND"
      ? "No meeting matches that code."
      : (err && err.code ? err.message : "Couldn't find that meeting.");
    if (onError) onError(msg);
    else toast(msg, true);
    return false;
  }
}

/* ---- Meeting details ---------------------------------------------------------------------------- */
async function openMeetingSheet(meetingId) {
  let m;
  try {
    m = await getJSON("/api/meetings/" + encodeURIComponent(meetingId));
  } catch (err) {
    return showError(err, "Couldn't open that meeting.");
  }
  const canManage = m.myRole === "organizer" || m.myRole === "coorganizer";
  const when = `${fmtDayLabel(m.startsAt)}, ${fmtTime(m.startsAt)} – ${fmtTime(m.endsAt)}`;
  const link = `${location.origin}${BASE}/#join/${m.code}`;
  const live = m.status === "in_progress";
  const joinable = m.open && m.status !== "cancelled";

  openSheet(
    m.title,
    `<div class="ma-code-box">
       <div class="ma-code-value">${escapeHtml(m.code)}</div>
       <div class="ma-code-label">Meeting code</div>
     </div>
     <div class="ma-detail-line">${useSvg("ma-i-calendar")}
       <span class="ma-detail-main"><div class="ma-detail-title">${escapeHtml(when)}</div>
       <div class="ma-detail-sub">${escapeHtml(statusLabel(m))}</div></span></div>
     <div class="ma-detail-line">${useSvg("ma-i-group")}
       <span class="ma-detail-main"><div class="ma-detail-title">${escapeHtml(m.organizer.name || "Organiser")}</div>
       <div class="ma-detail-sub">${escapeHtml(admissionLabel(m.admission))}</div></span></div>
     <div class="ma-detail-line">${useSvg("ma-i-link")}
       <span class="ma-detail-main"><div class="ma-detail-title">Joining link</div>
       <div class="ma-detail-sub">${escapeHtml(link)}</div></span></div>
     <div class="ma-detail-actions">
       ${joinable ? `<button class="ma-btn ma-btn-primary" data-act="join">${live ? "Join now" : "Join"}</button>` : ""}
       <button class="ma-btn" data-act="copy">Copy joining info</button>
       ${canManage && m.status === "in_progress" ? `<button class="ma-btn" data-act="end">End meeting</button>` : ""}
       ${canManage && m.status === "scheduled" ? `<button class="ma-btn ma-btn-danger" data-act="cancel">Cancel meeting</button>` : ""}
     </div>`,
    "",
    null
  );

  const body = $("#ma-sheet-body");
  const act = (name, fn) => {
    const btn = body.querySelector(`[data-act="${name}"]`);
    if (btn) btn.addEventListener("click", fn);
  };
  act("join", () => { closeSheet(); openPrejoin(m); });
  act("copy", () => copyJoinInfo(m));
  act("end", async () => {
    try { await postJSON(`/api/meetings/${encodeURIComponent(m.id)}/end`); closeSheet(); loadMeetings(); loadCalendar(); }
    catch (err) { showError(err, "Couldn't end the meeting."); }
  });
  act("cancel", async () => {
    try { await postJSON(`/api/meetings/${encodeURIComponent(m.id)}/cancel`); closeSheet(); loadMeetings(); loadCalendar(); }
    catch (err) { showError(err, "Couldn't cancel the meeting."); }
  });
}

function statusLabel(m) {
  if (m.status === "in_progress") return "Happening now";
  if (m.status === "cancelled") return "Cancelled";
  if (m.status === "ended") return "Ended";
  return m.open ? "Scheduled" : "Scheduled — join opens closer to the time";
}

function admissionLabel(a) {
  if (a === "everyone") return "Anyone with the code joins straight in";
  if (a === "organizer") return "Everyone waits in the lobby";
  return "Invited people join straight in; others wait";
}

async function copyJoinInfo(m) {
  const link = `${location.origin}${BASE}/#join/${m.code}`;
  const text = `${m.title}\n${fmtDayLabel(m.startsAt)}, ${fmtTime(m.startsAt)} – ${fmtTime(m.endsAt)}\n\nJoin: ${link}\nCode: ${m.code}`;
  try {
    await navigator.clipboard.writeText(text);
    toast("Joining info copied");
  } catch {
    // Clipboard access needs a secure context and can be refused; showing the code is the fallback.
    toast(`Meeting code: ${m.code}`);
  }
}
/* ---- Prejoin ----------------------------------------------------------------------------------- */
/*
 * Prejoin exists so a person sees their own camera and picks their devices *before* anyone else
 * sees them, and so the lobby wait has somewhere to live. It is also where every permission
 * problem is explained in words rather than by a call that silently has no audio.
 */
let prejoinMeeting = null;
let previewStream = null;
let wantMic = true;
let wantCam = false;
let lobbyPoll = null;

function wirePrejoin() {
  $("#ma-prejoin-back").addEventListener("click", closePrejoin);
  $("#ma-pre-mic").addEventListener("click", () => { wantMic = !wantMic; syncPrejoinToggles(); });
  $("#ma-pre-cam").addEventListener("click", togglePreviewCamera);
  $("#ma-join-btn").addEventListener("click", attemptJoin);
}

function syncPrejoinToggles() {
  const mic = $("#ma-pre-mic");
  mic.classList.toggle("is-off", !wantMic);
  mic.querySelector("use").setAttribute("href", wantMic ? "#ma-i-mic" : "#ma-i-mic-off");
  mic.setAttribute("aria-pressed", String(wantMic));
  const cam = $("#ma-pre-cam");
  cam.classList.toggle("is-off", !wantCam);
  cam.querySelector("use").setAttribute("href", wantCam ? "#ma-i-cam" : "#ma-i-cam-off");
  cam.setAttribute("aria-pressed", String(wantCam));
  $("#ma-preview").classList.toggle("is-on", wantCam && !!previewStream);
}

async function togglePreviewCamera() {
  if (wantCam) {
    stopPreview();
    wantCam = false;
    syncPrejoinToggles();
    return;
  }
  try {
    previewStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    $("#ma-preview-video").srcObject = previewStream;
    wantCam = true;
    prejoinNote("");
  } catch (err) {
    wantCam = false;
    prejoinNote(
      err && err.name === "NotAllowedError"
        ? "Camera access was blocked. You can still join with audio — allow the camera in your browser settings to turn it on."
        : "No camera is available. You can still join with audio.",
      true
    );
  }
  syncPrejoinToggles();
}

function stopPreview() {
  if (previewStream) {
    previewStream.getTracks().forEach((t) => t.stop());
    previewStream = null;
  }
  $("#ma-preview-video").srcObject = null;
}

function prejoinNote(text, isError) {
  const el = $("#ma-prejoin-note");
  el.textContent = text;
  el.classList.toggle("is-error", !!isError);
  el.hidden = !text;
}

function openPrejoin(meeting) {
  prejoinMeeting = meeting;
  wantCam = false;
  wantMic = true;
  stopPreview();
  syncPrejoinToggles();
  prejoinNote("");
  showLobbyWait(false);
  $("#ma-prejoin-name").textContent = meeting.title || "Meeting";
  $("#ma-prejoin-sub").textContent = meeting.startsAt
    ? `${fmtDayLabel(meeting.startsAt)}, ${fmtTime(meeting.startsAt)}`
    : "";
  const code = $("#ma-prejoin-code");
  code.textContent = meeting.code ? `Meeting code ${meeting.code}` : "";
  code.hidden = !meeting.code;
  $("#ma-join-btn").disabled = false;
  $("#ma-join-btn").textContent = "Join now";
  if (!acsCfg.calling) {
    prejoinNote("Calling isn't configured on this deployment, so you can join the meeting but there will be no audio.", true);
  }
  const pj = $("#ma-prejoin");
  pj.hidden = false;
  pj.setAttribute("aria-hidden", "false");
}

function closePrejoin() {
  clearInterval(lobbyPoll);
  lobbyPoll = null;
  stopPreview();
  prejoinMeeting = null;
  const pj = $("#ma-prejoin");
  pj.hidden = true;
  pj.setAttribute("aria-hidden", "true");
}

function showLobbyWait(on, text) {
  $("#ma-prejoin-lobby").hidden = !on;
  if (text) $("#ma-prejoin-lobby-text").textContent = text;
  $("#ma-join-btn").hidden = on;
}

/*
 * Two steps, deliberately separate: ask to join (which may put you in the lobby), and only once
 * admitted ask for the grant that carries the ACS group id. The group id is never handed to
 * someone who is still waiting.
 */
async function attemptJoin() {
  if (!prejoinMeeting) return;
  const id = prejoinMeeting.id;
  $("#ma-join-btn").disabled = true;
  try {
    const res = await postJSON(`/api/meetings/${encodeURIComponent(id)}/join-requests`);
    if (res.state === "admitted") return enterMeeting(id);
    if (res.state === "denied") {
      showLobbyWait(false);
      $("#ma-join-btn").disabled = false;
      return prejoinNote("You weren't admitted to this meeting.", true);
    }
    showLobbyWait(true, "Waiting for someone to let you in…");
    startLobbyPoll(id);
  } catch (err) {
    $("#ma-join-btn").disabled = false;
    if (err && err.code === "MEETING_ENDED") prejoinNote("This meeting has ended.", true);
    else if (err && err.code === "LOBBY_DENIED") prejoinNote(err.message, true);
    else prejoinNote(err && err.code ? err.message : "Couldn't join the meeting.", true);
  }
}

function startLobbyPoll(id) {
  clearInterval(lobbyPoll);
  lobbyPoll = setInterval(async () => {
    try {
      const st = await getJSON(`/api/meetings/${encodeURIComponent(id)}/state`);
      const lobbyState = st.me && st.me.lobbyState;
      if (st.me && st.me.role) {
        clearInterval(lobbyPoll);
        lobbyPoll = null;
        enterMeeting(id);
      } else if (lobbyState === "denied") {
        clearInterval(lobbyPoll);
        lobbyPoll = null;
        showLobbyWait(false);
        $("#ma-join-btn").disabled = false;
        prejoinNote("You weren't admitted to this meeting.", true);
      }
    } catch (err) {
      if (err && (err.code === "AUTH_FORBIDDEN" || err.code === "MEETING_ENDED")) {
        clearInterval(lobbyPoll);
        lobbyPoll = null;
        showLobbyWait(false);
        $("#ma-join-btn").disabled = false;
        prejoinNote(err.code === "MEETING_ENDED" ? "This meeting has ended." : "You weren't admitted to this meeting.", true);
      }
    }
  }, 2000);
}

/* ---- The in-meeting stage ------------------------------------------------------------------------ */
let meeting = null;          // the live meeting's server state
let meetingId = null;
let statePoll = null;
let eventSeq = 0;
let msgSeq = 0;
let groupCall = null;
let stageTimer = null;
let stageStarted = 0;
let micOn = true;
let camOn = false;
let handUp = false;
let unreadMeetingChat = 0;
let mchatOpen = false;
let seenMessages = [];
const remoteHandled = new WeakSet();

function wireStage() {
  $("#ma-stage-back").addEventListener("click", () => toast("Still in the meeting — tap Leave to hang up."));
  $("#ma-stage-roster-btn").addEventListener("click", () => togglePanel("#ma-roster-panel"));
  $("#ma-roster-close").addEventListener("click", () => togglePanel("#ma-roster-panel", false));
  $("#ma-mchat-close").addEventListener("click", () => togglePanel("#ma-mchat-panel", false));
  $("#ma-invite-copy").addEventListener("click", () => meeting && copyJoinInfo(meeting.meeting));
  $("#ma-st-mic").addEventListener("click", toggleMic);
  $("#ma-st-cam").addEventListener("click", toggleCam);
  $("#ma-st-hand").addEventListener("click", toggleHand);
  $("#ma-st-react").addEventListener("click", toggleReactionBar);
  $("#ma-st-chat").addEventListener("click", () => {
    const opening = $("#ma-mchat-panel").hidden;
    togglePanel("#ma-mchat-panel", opening);
    if (opening) {
      mchatOpen = true;
      unreadMeetingChat = 0;
      updateChatBadge();
      renderMeetingChat();
      setTimeout(() => $("#ma-mchat-input").focus(), 60);
    } else {
      mchatOpen = false;
    }
  });
  $("#ma-st-leave").addEventListener("click", leaveMeeting);
  $("#ma-mchat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#ma-mchat-input");
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    sendMeetingMessage(text);
  });
  $("#ma-reaction-bar").innerHTML = REACTIONS.map(
    (r) => `<button type="button" data-r="${r}" aria-label="${r}">${REACTION_EMOJI[r]}</button>`
  ).join("");
  $$("#ma-reaction-bar button").forEach((btn) => {
    btn.addEventListener("click", () => {
      sendReaction(btn.dataset.r);
      $("#ma-reaction-bar").hidden = true;
    });
  });
}

function togglePanel(sel, force) {
  const el = $(sel);
  const show = force === undefined ? el.hidden : force;
  // Only one panel at a time on a phone-sized screen.
  ["#ma-roster-panel", "#ma-mchat-panel"].forEach((other) => {
    if (other !== sel) { $(other).hidden = true; $(other).setAttribute("aria-hidden", "true"); }
  });
  el.hidden = !show;
  el.setAttribute("aria-hidden", String(!show));
  if (sel === "#ma-mchat-panel") mchatOpen = show;
}

async function enterMeeting(id) {
  meetingId = id;
  eventSeq = 0;
  msgSeq = 0;
  seenMessages = [];
  unreadMeetingChat = 0;
  handUp = false;
  micOn = wantMic;
  camOn = wantCam;
  closePrejoin();

  const stage = $("#ma-stage");
  stage.hidden = false;
  stage.setAttribute("aria-hidden", "false");
  $("#ma-tiles").innerHTML = "";
  stageBanner("Connecting…");
  updateChatBadge();
  syncStageToggles();

  stageStarted = Date.now();
  clearInterval(stageTimer);
  stageTimer = setInterval(tickStageTimer, 1000);
  tickStageTimer();

  await pollState(true);
  startStatePoll();
  joinMedia(id).catch(() => {});
}

function tickStageTimer() {
  const secs = Math.floor((Date.now() - stageStarted) / 1000);
  const mm = String(Math.floor(secs / 60)).padStart(2, "0");
  const ss = String(secs % 60).padStart(2, "0");
  $("#ma-stage-timer").textContent = `${mm}:${ss}`;
}

function stageBanner(text) {
  const el = $("#ma-stage-banner");
  el.textContent = text || "";
  el.hidden = !text;
}

/* ---- Media: the ACS group call -------------------------------------------------------------------- */
async function joinMedia(id) {
  if (!acsCfg.calling) {
    stageBanner("Audio isn't available — calling is not configured.");
    return;
  }
  let grant;
  try {
    grant = await postJSON(`/api/meetings/${encodeURIComponent(id)}/join-grants`);
  } catch (err) {
    stageBanner(err && err.code ? err.message : "Couldn't connect the audio.");
    return;
  }
  try {
    await ensureCallAgent();
    await ensureMediaPermissions();
    const options = { audioOptions: { muted: !micOn } };
    if (camOn) {
      const stream = await localVideoStream();
      if (stream) options.videoOptions = { localVideoStreams: [stream] };
      else camOn = false;
    }
    groupCall = callAgent.join({ groupId: grant.groupId }, options);
    wireGroupCall(groupCall);
    stageBanner("");
  } catch (err) {
    stageBanner("Couldn't connect the audio. Everything else still works.");
  }
  syncStageToggles();
}

async function ensureMediaPermissions() {
  try {
    const dm = await callClient.getDeviceManager();
    await dm.askDevicePermission({ audio: true, video: camOn });
  } catch {
    /* the call surfaces a clearer error if a device is genuinely unavailable */
  }
}

async function localVideoStream() {
  try {
    const { LocalVideoStream } = await import(ACS_CALLING_URL);
    const dm = await callClient.getDeviceManager();
    const cameras = await dm.getCameras();
    if (!cameras.length) return null;
    return new LocalVideoStream(cameras[0]);
  } catch {
    return null;
  }
}

function wireGroupCall(call) {
  call.on("stateChanged", () => {
    if (call.state === "Connected") stageBanner("");
    else if (call.state === "Disconnected" && meetingId) stageBanner("Audio disconnected.");
  });
  call.on("remoteParticipantsUpdated", () => renderTiles());
  renderTiles();
}

async function toggleMic() {
  micOn = !micOn;
  syncStageToggles();
  if (!groupCall) return;
  try {
    if (micOn) await groupCall.unmute();
    else await groupCall.mute();
  } catch {
    micOn = !micOn;
    syncStageToggles();
    toast("Couldn't change the microphone.", true);
  }
}

async function toggleCam() {
  const next = !camOn;
  if (!groupCall) { camOn = next; syncStageToggles(); return; }
  try {
    if (next) {
      const stream = await localVideoStream();
      if (!stream) throw new Error("no camera");
      await groupCall.startVideo(stream);
    } else {
      const streams = groupCall.localVideoStreams || [];
      for (const s of streams) await groupCall.stopVideo(s);
    }
    camOn = next;
  } catch {
    toast(next ? "Couldn't turn the camera on." : "Couldn't turn the camera off.", true);
  }
  syncStageToggles();
  renderTiles();
}

function syncStageToggles() {
  const mic = $("#ma-st-mic");
  mic.classList.toggle("is-off", !micOn);
  mic.querySelector("use").setAttribute("href", micOn ? "#ma-i-mic" : "#ma-i-mic-off");
  const cam = $("#ma-st-cam");
  cam.classList.toggle("is-off", !camOn);
  cam.querySelector("use").setAttribute("href", camOn ? "#ma-i-cam" : "#ma-i-cam-off");
  $("#ma-st-hand").classList.toggle("is-active", handUp);
}

/* ---- One poll drives the whole screen ------------------------------------------------------------ */
function startStatePoll() {
  clearInterval(statePoll);
  statePoll = setInterval(() => pollState(false), STATE_POLL_MS);
}

async function pollState(first) {
  if (!meetingId) return;
  try {
    const st = await getJSON(
      `/api/meetings/${encodeURIComponent(meetingId)}/state?since=${eventSeq}&msgSince=${msgSeq}`
    );
    meeting = st;
    eventSeq = st.seq || eventSeq;
    if (st.messageSeq) msgSeq = st.messageSeq;

    $("#ma-stage-name").textContent = st.meeting.title;
    $("#ma-stage-count").textContent = `${st.presentCount} in call`;
    handUp = !!(st.me && st.me.handRaised);
    syncStageToggles();
    renderTiles();
    renderRoster();
    applyEvents(st.events || []);
    appendMessages(st.messages || []);

    if (st.meeting.status === "ended" || st.meeting.status === "cancelled") {
      stageBanner(st.meeting.status === "ended" ? "This meeting has ended." : "This meeting was cancelled.");
      setTimeout(() => leaveMeeting(true), 2200);
    }
  } catch (err) {
    if (err && (err.code === "AUTH_FORBIDDEN" || err.code === "MEETING_NOT_FOUND")) {
      toast("You were removed from this meeting.", true);
      leaveMeeting(true);
    }
    // Anything else is transient: keep the last good picture on screen.
  }
}

/* ---- Tiles ---------------------------------------------------------------------------------------- */
function renderTiles() {
  if (!meeting) return;
  const roster = (meeting.roster || []).filter((p) => p.state !== "removed" && p.state !== "left");
  const tiles = $("#ma-tiles");
  const n = Math.max(1, roster.length);
  tiles.classList.toggle("cols-2", n >= 2 && n <= 4);
  tiles.classList.toggle("cols-3", n > 4);
  tiles.innerHTML = roster.map((p) => {
    const role = ROLE_LABEL[p.role] ? `<span class="ma-tile-role">${escapeHtml(ROLE_LABEL[p.role])}</span>` : "";
    const hand = p.handRaised ? `<span class="ma-tile-flag is-hand">✋</span>` : "";
    return (
      `<div class="ma-tile${p.present ? "" : " is-absent"}" data-sub="${escapeHtml(p.sub)}">` +
      avatarHTML(p, "ma-tile-avatar") +
      `<span class="ma-tile-flags">${hand}</span>` +
      `<span class="ma-tile-name">${escapeHtml(p.name || p.email || "Guest")}${role}</span>` +
      `</div>`
    );
  }).join("");
  attachRemoteVideos();
}

/*
 * ACS gives remote video as a renderer we have to create and dispose ourselves. Tiles are rebuilt
 * on every poll, so a renderer is created once per participant and its element is *moved* into the
 * current tile rather than re-created — otherwise the video restarts every 2.5 seconds.
 *
 * The tile is found by ACS user id, which the roster does not carry, so participants are matched by
 * display name. That is good enough for a tile placement and costs nothing when it misses: the
 * person still appears, with their avatar instead of their video.
 */
const videoRenderers = new Map(); // acsUserId -> {renderer, view}

async function attachRemoteVideos() {
  if (!groupCall) return;
  const mod = await import(ACS_CALLING_URL).catch(() => null);
  if (!mod || !mod.VideoStreamRenderer) return;

  const live = new Set();
  for (const p of groupCall.remoteParticipants || []) {
    const key = p.identifier && p.identifier.communicationUserId;
    if (!key) continue;
    const stream = (p.videoStreams || []).find((s) => s.isAvailable && s.mediaStreamType === "Video");
    if (!stream) continue;
    live.add(key);

    let held = videoRenderers.get(key);
    if (!held) {
      try {
        const renderer = new mod.VideoStreamRenderer(stream);
        const view = await renderer.createView({ scalingMode: "Crop" });
        held = { renderer, view };
        videoRenderers.set(key, held);
      } catch {
        continue;
      }
    }
    const tile = tileFor(p.displayName);
    if (tile && held.view.target && held.view.target.parentElement !== tile) {
      tile.classList.add("has-video");
      tile.insertBefore(held.view.target, tile.firstChild);
    }
  }

  // Anyone who stopped sending video releases their renderer, or it leaks a decoder per departure.
  for (const [key, held] of Array.from(videoRenderers.entries())) {
    if (live.has(key)) continue;
    try { held.view.dispose(); } catch { /* already gone */ }
    videoRenderers.delete(key);
  }
}

function tileFor(displayName) {
  if (!displayName || !meeting) return null;
  const match = (meeting.roster || []).find((p) => (p.name || p.email) === displayName);
  if (!match) return null;
  return $(`#ma-tiles .ma-tile[data-sub="${cssEscape(match.sub)}"]`);
}

/* ---- Roster and lobby ------------------------------------------------------------------------------ */
function renderRoster() {
  if (!meeting) return;
  const canAdmit = (meeting.me.capabilities || []).includes("lobby.decide");
  const canManage = (meeting.me.capabilities || []).includes("member.role");
  const lobby = meeting.lobby || [];

  $("#ma-lobby-block").hidden = !(canAdmit && lobby.length);
  const badge = $("#ma-stage-lobby-badge");
  badge.textContent = String(meeting.lobbyCount || 0);
  badge.hidden = !meeting.lobbyCount;

  if (canAdmit && lobby.length) {
    $("#ma-lobby-list").innerHTML = lobby.map((p) =>
      `<div class="ma-lobby-row" data-sub="${escapeHtml(p.sub)}">` +
      avatarHTML(p) +
      `<span class="ma-roster-main"><div class="ma-roster-name">${escapeHtml(p.name || "Someone")}</div>` +
      `<div class="ma-roster-sub">${escapeHtml(p.email || "")}</div></span>` +
      `<span class="ma-roster-acts">` +
      `<button class="ma-mini ma-mini-deny" data-deny="${escapeHtml(p.sub)}" type="button">Deny</button>` +
      `<button class="ma-mini ma-mini-admit" data-admit="${escapeHtml(p.sub)}" type="button">Admit</button>` +
      `</span></div>`
    ).join("");
    $$("#ma-lobby-list [data-admit]").forEach((b) =>
      b.addEventListener("click", () => decideLobby(b.dataset.admit, "admit")));
    $$("#ma-lobby-list [data-deny]").forEach((b) =>
      b.addEventListener("click", () => decideLobby(b.dataset.deny, "deny")));
  }

  const roster = (meeting.roster || []).filter((p) => p.state !== "removed");
  const meSub = meeting.me.sub;
  $("#ma-roster-list").innerHTML = roster.length
    ? roster.map((p) => {
        const label = ROLE_LABEL[p.role];
        const isMe = p.sub === meSub;
        const acts = canManage && !isMe && p.role !== "organizer"
          ? `<span class="ma-roster-acts">` +
            `<button class="ma-mini" data-promote="${escapeHtml(p.sub)}" type="button">` +
            (p.role === "presenter" ? "Make attendee" : "Make presenter") + `</button>` +
            `<button class="ma-mini ma-mini-deny ma-mini-icon" data-remove="${escapeHtml(p.sub)}" ` +
            `type="button" aria-label="Remove">${useSvg("ma-i-x")}</button></span>`
          : "";
        return (
          `<div class="ma-roster-row">` +
          avatarHTML(p) +
          `<span class="ma-roster-main"><div class="ma-roster-name">${escapeHtml(p.name || p.email || "Guest")}` +
          (isMe ? ` <span class="ma-roster-sub">(you)</span>` : "") +
          (p.handRaised ? " ✋" : "") +
          (label ? `<span class="ma-roster-badge">${escapeHtml(label)}</span>` : "") + `</div>` +
          `<div class="ma-roster-sub">${p.present ? "In the meeting" : "Not here"}</div></span>${acts}</div>`
        );
      }).join("")
    : `<div class="ma-panel-empty">Nobody else yet.</div>`;

  $$("#ma-roster-list [data-promote]").forEach((b) =>
    b.addEventListener("click", () => {
      const p = roster.find((x) => x.sub === b.dataset.promote);
      setRole(b.dataset.promote, p && p.role === "presenter" ? "attendee" : "presenter");
    }));
  $$("#ma-roster-list [data-remove]").forEach((b) =>
    b.addEventListener("click", () => removeMember(b.dataset.remove)));
}

async function decideLobby(sub, decision) {
  try {
    await postJSON(
      `/api/meetings/${encodeURIComponent(meetingId)}/lobby/${encodeURIComponent(sub)}`,
      { decision }
    );
    pollState(false);
  } catch (err) {
    showError(err, "Couldn't update the lobby.");
  }
}

async function setRole(sub, role) {
  try {
    await postJSON(
      `/api/meetings/${encodeURIComponent(meetingId)}/members/${encodeURIComponent(sub)}`,
      { role }, "PATCH"
    );
    pollState(false);
  } catch (err) {
    showError(err, "Couldn't change that role.");
  }
}

async function removeMember(sub) {
  try {
    const res = await fetch(
      `${BASE}/api/meetings/${encodeURIComponent(meetingId)}/members/${encodeURIComponent(sub)}`,
      { method: "DELETE", headers: { Accept: "application/json" } }
    );
    if (!res.ok) throw await apiError(res, "remove");
    pollState(false);
  } catch (err) {
    showError(err, "Couldn't remove them.");
  }
}

/* ---- Hand, reactions, meeting chat ------------------------------------------------------------------ */
async function toggleHand() {
  const next = !handUp;
  handUp = next;
  syncStageToggles();
  try {
    await postJSON(`/api/meetings/${encodeURIComponent(meetingId)}/hand`, { raised: next }, "PUT");
  } catch (err) {
    handUp = !next;
    syncStageToggles();
    showError(err, "Couldn't change your hand.");
  }
}

function toggleReactionBar() {
  const bar = $("#ma-reaction-bar");
  bar.hidden = !bar.hidden;
}

async function sendReaction(kind) {
  floatReaction(kind);
  try {
    await postJSON(`/api/meetings/${encodeURIComponent(meetingId)}/reactions`, { reaction: kind });
  } catch (err) {
    // A rate limit is not worth interrupting anyone for; the local animation already played.
    if (err && err.code !== "RATE_LIMITED") showError(err, "Couldn't send that reaction.");
  }
}

function floatReaction(kind) {
  const layer = $("#ma-reactions-layer");
  const el = document.createElement("span");
  el.className = "ma-float";
  el.textContent = REACTION_EMOJI[kind] || "👍";
  el.style.left = `${10 + Math.random() * 76}%`;
  layer.appendChild(el);
  setTimeout(() => el.remove(), 2800);
}

async function sendMeetingMessage(text) {
  try {
    await postJSON(`/api/meetings/${encodeURIComponent(meetingId)}/messages`, {
      body: text,
      clientKey: `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
    });
    pollState(false);
  } catch (err) {
    showError(err, "Message failed to send.");
  }
}

function appendMessages(messages) {
  if (!messages.length) return;
  seenMessages = seenMessages.concat(messages);
  if (!mchatOpen) {
    const mine = meeting && meeting.me ? meeting.me.sub : "";
    unreadMeetingChat += messages.filter((m) => m.sub !== mine).length;
    updateChatBadge();
  }
  renderMeetingChat();
}

function renderMeetingChat() {
  const box = $("#ma-mchat-list");
  if (!seenMessages.length) {
    box.innerHTML = `<div class="ma-mmsg-system">No messages yet.</div>`;
    return;
  }
  const meSub = meeting && meeting.me ? meeting.me.sub : "";
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 90;
  box.innerHTML = seenMessages.map((m) => {
    const mine = m.sub === meSub;
    return (
      `<div class="ma-mmsg${mine ? " ma-mmsg-mine" : ""}">` +
      (mine ? "" : `<div class="ma-mmsg-who">${escapeHtml(m.name || "Someone")}</div>`) +
      `<div class="ma-mmsg-body">${escapeHtml(m.body)}</div></div>`
    );
  }).join("");
  if (nearBottom) box.scrollTop = box.scrollHeight;
}

function updateChatBadge() {
  const badge = $("#ma-mchat-badge");
  badge.textContent = String(unreadMeetingChat);
  badge.hidden = unreadMeetingChat === 0;
}

/* Events are the narration of the meeting: reactions animate, everything else is a short banner. */
function applyEvents(events) {
  for (const ev of events) {
    if (ev.type === "reaction") {
      const mine = meeting && meeting.me && ev.actorSub === meeting.me.sub;
      if (!mine) floatReaction((ev.payload && ev.payload.reaction) || "like");
    } else if (ev.type === "member.joined" && ev.actorSub !== (meeting.me && meeting.me.sub)) {
      stageBanner(`${ev.actorName || "Someone"} joined`);
      setTimeout(() => stageBanner(""), 2600);
    } else if (ev.type === "member.left") {
      stageBanner(`${ev.actorName || "Someone"} left`);
      setTimeout(() => stageBanner(""), 2600);
    } else if (ev.type === "hand.raised") {
      stageBanner(`${ev.actorName || "Someone"} raised their hand`);
      setTimeout(() => stageBanner(""), 2600);
    }
  }
}

/* ---- Leaving --------------------------------------------------------------------------------------- */
async function leaveMeeting(silent) {
  const id = meetingId;
  clearInterval(statePoll);
  clearInterval(stageTimer);
  statePoll = null;
  stageTimer = null;
  meetingId = null;
  meeting = null;

  for (const held of videoRenderers.values()) { try { held.view.dispose(); } catch {} }
  videoRenderers.clear();

  if (groupCall) {
    try { await groupCall.hangUp(); } catch { /* already gone */ }
    groupCall = null;
  }
  const stage = $("#ma-stage");
  stage.hidden = true;
  stage.setAttribute("aria-hidden", "true");
  togglePanel("#ma-roster-panel", false);
  togglePanel("#ma-mchat-panel", false);
  $("#ma-reaction-bar").hidden = true;

  if (id) {
    try { await postJSON(`/api/meetings/${encodeURIComponent(id)}/leave`); } catch { /* best effort */ }
  }
  loadMeetings();
  loadCalendar();
  if (!silent) toast("You left the meeting");
}

// Leaving the page mid-meeting should still release the seat, so presence stays honest.
window.addEventListener("pagehide", () => {
  if (!meetingId) return;
  const url = `${BASE}/api/meetings/${encodeURIComponent(meetingId)}/leave`;
  if (navigator.sendBeacon) navigator.sendBeacon(url, new Blob([], { type: "application/json" }));
});
/* Kick everything off. This must be the last statement in the file — `boot()` reaches into the
   meetings state above, which is only initialised once this module has finished evaluating. */
boot();