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
  loadChats();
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

/* ---- Chat ----------------------------------------------------------------------------------- */
let chatData = { pinned: [], recent: [] };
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

async function loadChats() {
  try {
    chatData = await getJSON("/api/chats");
  } catch {
    chatData = { pinned: [], recent: [] };
  }
  renderChatList();
}

function rowHTML(chat) {
  const bg = chat.color || colorFor(chat.title);
  const presence = chat.presence
    ? `<span class="ma-presence is-${chat.presence}"></span>`
    : "";
  const glyph = chat.kind === "group"
    ? `<span class="ma-group-glyph">${useSvg("ma-i-group")}</span>`
    : "";
  const avatarInner = chat.kind === "group" ? initials(chat.title) : initials(chat.title);
  const clip = chat.attachment ? useSvg("ma-i-clip", "ma-clip") : "";
  let trailing;
  if (chat.muted) trailing = useSvg("ma-i-muted", "ma-muted-ico");
  else if (chat.unread > 0) trailing = `<span class="ma-badge">${chat.unread}</span>`;
  else trailing = "";

  return (
    `<div class="ma-row${chat.unread > 0 ? " is-unread" : ""}" data-id="${chat.id}">` +
    `<span class="ma-avatar" style="background:${bg}">${avatarInner}${presence}${glyph}</span>` +
    `<span class="ma-row-main">` +
    `<span class="ma-row-top"><span class="ma-name">${escapeHtml(chat.title)}</span>` +
    `<span class="ma-time">${escapeHtml(chat.time)}</span></span>` +
    `<span class="ma-row-bot"><span class="ma-preview">${escapeHtml(chat.preview)}</span>` +
    `${clip}${trailing}</span>` +
    `</span></div>`
  );
}

function matchesFilter(chat) {
  switch (activeFilter) {
    case "unread": return chat.unread > 0;
    case "mentions": return !!chat.mentioned;
    case "meetings": return !!chat.meeting;
    default: return true;
  }
}

function renderChatList() {
  showPeople(false);
  const list = $("#ma-chat-list");
  if (activeFilter === "all") {
    const pinned = chatData.pinned || [];
    const recent = chatData.recent || [];
    let html = "";
    if (pinned.length) {
      html += `<div class="ma-section-label">Pinned</div>` + pinned.map(rowHTML).join("");
    }
    if (recent.length) {
      html += `<div class="ma-section-label">Recent</div>` + recent.map(rowHTML).join("");
    }
    if (!html) {
      html = `<div class="ma-coming">No chats yet.</div>`;
    }
    list.innerHTML = html;
  } else {
    const all = [...(chatData.pinned || []), ...(chatData.recent || [])].filter(matchesFilter);
    list.innerHTML = all.length
      ? all.map(rowHTML).join("")
      : `<div class="ma-coming">Nothing here.</div>`;
  }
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
    $("#ma-people-empty").hidden = people.length > 0;
    showPeople(true);
  } catch {
    showPeople(false);
  }
}

function personHTML(person) {
  const bg = colorFor(person.name || person.email);
  const avatarInner = person.picture
    ? `<img src="${person.picture}" alt="" referrerpolicy="no-referrer" />`
    : initials(person.name);
  return (
    `<div class="ma-person" data-id="${person.id}">` +
    `<span class="ma-avatar" style="background:${bg}">${avatarInner}</span>` +
    `<span class="ma-person-main">` +
    `<div class="ma-person-name">${escapeHtml(person.name)}</div>` +
    `<div class="ma-person-sub">${escapeHtml(person.email)}</div>` +
    `</span></div>`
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

boot();
