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
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
  return res.json();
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
  loadConfigThenAcs();
  loadThreads();
  // Calendar data is fetched now but laid out lazily (it needs a visible width to measure).
  loadCalendar();
  applyInitialTab();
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
  selectTab(VIEWS.includes(hash) ? hash : "chat", true);
}

function selectTab(name, silent) {
  if (!VIEWS.includes(name)) name = "chat";
  currentTab = name;
  $$(".ma-tab").forEach((t) => t.classList.toggle("is-active", t.dataset.tab === name));
  $$(".ma-view").forEach((v) => (v.hidden = v.id !== `ma-view-${name}`));
  if (!silent && location.hash !== `#${name}`) {
    history.replaceState(null, "", `#${name}`);
  }
  if (name === "calendar") layoutCalendar();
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

function buildWeek() {
  const today = new Date();
  const sunday = new Date(today);
  sunday.setDate(today.getDate() - today.getDay());
  const week = [];
  for (let i = 0; i < 7; i++) {
    const d = new Date(sunday);
    d.setDate(sunday.getDate() + i);
    week.push({ dow: DOW_LETTERS[i], num: d.getDate() });
  }
  return { week, todayIdx: today.getDay(), month: today.toLocaleString(undefined, { month: "long" }) };
}

const { week: WEEK, todayIdx: WEEK_TODAY, month: CAL_MONTH } = buildWeek();
const WEEK_SELECTED = WEEK_TODAY;

let calData = { label: CAL_MONTH, events: [] };

async function loadCalendar() {
  try {
    calData = await getJSON("/api/calendar");
  } catch {
    calData = { label: CAL_MONTH, events: [] };
  }
  // Always show the real current month, regardless of any server fallback label.
  $("#ma-cal-title").textContent = CAL_MONTH;
  renderWeek();
}

function renderWeek() {
  $("#ma-week").innerHTML = WEEK.map((d, i) => {
    const cls =
      (i === WEEK_SELECTED ? " is-selected" : "") + (i === WEEK_TODAY ? " is-today" : "");
    return (
      `<button class="ma-day${cls}" type="button">` +
      `<span class="ma-day-dow">${d.dow}</span>` +
      `<span class="ma-day-num">${d.num}</span></button>`
    );
  }).join("");
  $$("#ma-week .ma-day").forEach((day, i) => {
    day.addEventListener("click", () => {
      $$("#ma-week .ma-day").forEach((d) => d.classList.remove("is-selected"));
      day.classList.add("is-selected");
    });
  });
}

function minutesOf(hhmm) {
  const [h, m] = (hhmm || "0:0").split(":").map(Number);
  return h * 60 + m;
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
    html +=
      `<div class="ma-event cat-${ev.category}${ev.tentative ? " is-tentative" : ""}" ` +
      `style="top:${top}px;height:${height}px;left:${left}px;width:${w}px" data-id="${ev.id}">` +
      `<div class="ma-event-title">${escapeHtml(ev.title)}</div>` +
      (ev.subtitle ? `<div class="ma-event-sub">${escapeHtml(ev.subtitle)}</div>` : "") +
      `</div>`;
  }
  timeline.innerHTML = html;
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

async function postJSON(path, body) {
  const res = await fetch(BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body || {}),
  });
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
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

boot();
