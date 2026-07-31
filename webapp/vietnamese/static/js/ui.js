/* Everything that touches the DOM. Engines call into this and never reach for elements
 * themselves, so there is exactly one place where markup and code have to agree.
 */

import { timeLabel } from "./shared.js";
import * as i18n from "./i18n.js";

const el = (id) => document.getElementById(id);

export const dom = {
  room: el("tr-room"),
  disabled: el("tr-disabled"),
  offline: el("tr-offline"),
  retry: el("tr-retry"),
  dot: el("tr-dot"),
  state: el("tr-state"),
  modes: el("tr-modes"),
  paneInPerson: el("tr-pane-inperson"),
  paneMeeting: el("tr-pane-meeting"),
  sideA: el("tr-side-a"),
  sideB: el("tr-side-b"),
  start: el("tr-start"),
  stop: el("tr-stop"),
  name: el("tr-name"),
  lang: el("tr-lang"),
  voice: el("tr-voice"),
  roomCode: el("tr-room-code"),
  join: el("tr-join"),
  mute: el("tr-mute"),
  leave: el("tr-leave"),
  share: el("tr-share"),
  shareLink: el("tr-share-link"),
  copy: el("tr-copy"),
  note: el("tr-note"),
  roster: el("tr-roster"),
  rosterList: el("tr-roster-list"),
  selfline: el("tr-selfline"),
  captions: el("tr-captions"),
  live: el("tr-live"),
  final: el("tr-final"),
};

const liveRows = new Map();

export function note(message) {
  dom.note.textContent = message || "";
  dom.note.hidden = !message;
}

export function setStatus(word) {
  dom.state.textContent = word;
}

export function setLive(live) {
  dom.room.classList.toggle("is-live", Boolean(live));
}

export function fillLanguages(select, languages, selected) {
  select.replaceChildren();
  for (const language of languages) {
    const option = document.createElement("option");
    option.value = language.code;
    option.textContent = language.label;
    select.append(option);
  }
  if (selected && languages.some((language) => language.code === selected)) {
    select.value = selected;
  }
}

/* Captions ----------------------------------------------------------------- */

function buildCaption({ who, text, source, iso, self, partial, badge }) {
  const card = document.createElement("article");
  card.className = "tr-caption";
  if (self) card.classList.add("is-self");
  if (partial) card.classList.add("is-partial");

  const head = document.createElement("header");
  head.className = "tr-caption-head";

  const name = document.createElement("span");
  name.className = "tr-caption-who";
  name.textContent = self ? `${who} (${i18n.t("you")})` : who;
  head.append(name);

  if (badge) {
    const tag = document.createElement("span");
    tag.className = "tr-caption-badge";
    tag.textContent = badge;
    head.append(tag);
  }

  const stamp = document.createElement("span");
  stamp.className = "tr-caption-time";
  stamp.textContent = partial ? "…" : timeLabel(iso);
  head.append(stamp);

  const body = document.createElement("p");
  body.className = "tr-caption-text";
  body.textContent = text;

  card.append(head, body);

  if (source && source !== text) {
    const original = document.createElement("p");
    original.className = "tr-caption-source";
    original.textContent = source;
    card.append(original);
  }

  return card;
}

export function showCaptions() {
  dom.captions.hidden = false;
}

export function addCaption(options) {
  showCaptions();
  // Only follow the newest if the reader is already at the top — never yank them back up.
  const nearTop = dom.captions.scrollTop < 40;
  const card = buildCaption({ ...options, partial: false });
  dom.final.prepend(card);
  if (nearTop) dom.captions.scrollTop = 0;
  return card;
}

/** A caption that is still being produced; replaced in place when the real one lands. */
export function addPendingCaption(options) {
  const card = addCaption(options);
  card.classList.add("is-pending");
  return {
    resolve(next) {
      card.replaceWith(buildCaption({ ...next, partial: false }));
    },
    fail(message) {
      card.classList.remove("is-pending");
      card.classList.add("is-failed");
      const body = card.querySelector(".tr-caption-text");
      if (body) body.textContent = message;
    },
  };
}

export function renderLiveRow(clientId, options) {
  showCaptions();
  const card = buildCaption({ ...options, partial: true });
  const existing = liveRows.get(clientId);
  if (existing) {
    existing.replaceWith(card);
  } else {
    dom.live.prepend(card);
  }
  liveRows.set(clientId, card);
}

export function removeLiveRow(clientId) {
  const existing = liveRows.get(clientId);
  if (existing) {
    existing.remove();
    liveRows.delete(clientId);
  }
}

export function clearLiveRows() {
  for (const clientId of [...liveRows.keys()]) removeLiveRow(clientId);
}

/** Drop rows whose partial simply expired, or ghosts pile up. */
export function clearLiveRowsExcept(keep) {
  for (const clientId of [...liveRows.keys()]) {
    if (!keep.has(clientId)) removeLiveRow(clientId);
  }
}

export function clearCaptions() {
  clearLiveRows();
  dom.final.replaceChildren();
  dom.captions.hidden = true;
}

/* Roster and self line ------------------------------------------------------ */

export function renderRoster(roster, byCode, myClientId) {
  dom.rosterList.replaceChildren();
  for (const person of roster) {
    const language = byCode.get(person.lang);
    const item = document.createElement("li");
    const who = document.createElement("span");
    who.className = "tr-who";
    who.textContent =
      person.clientId === myClientId ? `${person.name} (${i18n.t("you")})` : person.name;
    item.append(who, ` · ${language ? language.label : person.lang}`);
    dom.rosterList.append(item);
  }
  dom.roster.hidden = roster.length === 0;
}

export function hideRoster() {
  dom.roster.hidden = true;
  dom.rosterList.replaceChildren();
}

export function setSelfLine(text) {
  dom.selfline.textContent = text ? `${i18n.t("self.prefix")} ${text}` : "";
  dom.selfline.hidden = !text;
}

/* Share link ---------------------------------------------------------------- */

export function showShare(room) {
  const url = new URL(window.location.href);
  url.search = room ? `?room=${encodeURIComponent(room)}` : "";
  url.hash = "";
  dom.shareLink.textContent = url.toString();
  dom.shareLink.href = url.toString();
  dom.share.hidden = false;
}

export function hideShare() {
  dom.share.hidden = true;
}
