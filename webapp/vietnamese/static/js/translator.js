/*
 * Translator for Vietnamese — GPT realtime only, with a Vietnamese-first bilingual interface.
 *
 * A trimmed sibling of the TranslatorDemo app: the Azure Speech *engine* choice is gone, so every
 * session runs on the GPT realtime model. (Azure neural voices are still used under the hood to
 * read meeting translations aloud — that is a capability, not a user-facing engine.) A Vietnamese/
 * English toggle localises the interface; see i18n.js.
 *
 * This module owns boot, the mode tabs, the language toggle, and the session lifecycle.
 */

import * as gpt from "./gpt-engine.js";
import { SpeechSession } from "./speech.js";
import { DEFAULT_VOICE, detectVoice } from "./voice.js";
import { BASE, getCookie, setCookie, unlockAudio } from "./shared.js";
import * as ui from "./ui.js";
import * as i18n from "./i18n.js";

const CONFIG_RETRIES = 3;
const CONFIG_RETRY_MS = 1500;

// Only one engine now. Kept as a map so the session dispatch below stays identical to the sibling
// app, which makes the two easy to diff.
const ENGINES = {
  gpt: { run: gpt },
};

const uilangTabs = document.getElementById("vi-uilang");

const state = {
  config: null,
  byCode: new Map(),
  clientId: "",
  engine: "gpt",
  mode: "inperson",
  session: null,
  speech: null,
  voice: { ...DEFAULT_VOICE },
  autoRun: 0,
  starting: false,
  wired: false,
};

/* Capability ---------------------------------------------------------------- */

// GPT face to face is the one combination that needs no Azure Speech at all: the model both
// hears and answers. Everything else needs a token for playback.
function needsSpeech(engine, mode) {
  return !(engine === "gpt" && mode === "inperson");
}

function unavailableReason(engine, mode) {
  const speechOff = !state.config.enabled;
  const realtimeOff = !state.config.realtime;

  if (realtimeOff) {
    return i18n.t("note.gptOff");
  }
  if (needsSpeech(engine, mode) && speechOff) {
    return i18n.t("note.meetingNeedsSpeech");
  }
  // Face to face never touches the relay, so a missing database only rules out meetings.
  if (mode === "meeting" && !state.config.relay) {
    return i18n.t("note.meetingNeedsDb");
  }
  return "";
}

/* Tabs ---------------------------------------------------------------------- */

function paintTabs() {
  for (const tab of ui.dom.modes.querySelectorAll("[data-mode]")) {
    const on = tab.dataset.mode === state.mode;
    tab.classList.toggle("is-on", on);
    tab.setAttribute("aria-selected", String(on));
  }

  ui.dom.paneInPerson.hidden = state.mode !== "inperson";
  ui.dom.paneMeeting.hidden = state.mode !== "meeting";

  if (state.mode === "meeting") {
    ui.showShare(roomCode());
  } else {
    ui.hideShare();
  }

  const reason = unavailableReason(state.engine, state.mode);
  ui.dom.start.disabled = Boolean(reason);
  ui.dom.join.disabled = Boolean(reason);
  ui.note(reason);
}

async function switchTo(mode) {
  // A start in flight has already captured the current mode; letting the tabs move now would
  // leave the page describing one mode while another streams the microphone.
  if (state.starting) return;
  if (mode === state.mode) return;
  await stopSession();
  ui.clearCaptions();
  state.mode = mode;
  setCookie("tr_mode", mode);
  paintTabs();
}

function setTabsDisabled(disabled) {
  for (const tab of ui.dom.modes.children) {
    tab.disabled = disabled;
  }
}

/* Interface language -------------------------------------------------------- */

function paintUiLang() {
  if (!uilangTabs) return;
  for (const tab of uilangTabs.querySelectorAll("[data-uilang]")) {
    const on = tab.dataset.uilang === i18n.getLang();
    tab.classList.toggle("is-on", on);
    tab.setAttribute("aria-selected", String(on));
  }
}

function setUiLang(lang) {
  i18n.setLang(lang);
  i18n.applyStatic();
  paintUiLang();
  // Re-render the strings that are built at runtime rather than declared in the markup.
  if (state.session) {
    ui.setStatus(statusLabel(ui.dom.lang.value, roomCode()));
  } else if (state.config) {
    paintTabs();
  }
}

/* Session ------------------------------------------------------------------- */

// Face to face runs simultaneously when the server has the streaming translation model: the
// interpreter speaks while you do, instead of waiting for you to finish. It is one more thing that
// can fail, though — a blocked WebSocket upgrade, a proxy that drops it, a model that is briefly
// unreachable — so a failure quietly drops back to posting whole utterances rather than leaving
// the button dead.
const MIC_REFUSALS = ["NotAllowedError", "NotFoundError", "NotReadableError", "SecurityError"];

/** Try the live path, fall back to the batch one — unless the microphone itself was refused. */
async function startLive(live, batch, context, fallbackNote) {
  if (state.config.simultaneous && live) {
    try {
      return await live(context);
    } catch (error) {
      // A refused or missing microphone will refuse the fallback too, and retrying only prompts
      // the person twice for the same thing.
      if (error && MIC_REFUSALS.includes(error.name)) throw error;
      ui.note(fallbackNote);
    }
  }
  return batch(context);
}

function startInPerson(engine, context) {
  return startLive(
    engine.simultaneous,
    engine.inPerson,
    context,
    i18n.t("note.liveFallback")
  );
}

function startMeeting(engine, context) {
  return startLive(
    engine.meetingLive,
    engine.meeting,
    context,
    i18n.t("note.liveMeetingFallback")
  );
}

function roomCode() {
  // Must fold exactly like clean_room() on the server, or the share link and the room the
  // request actually lands in disagree.
  const raw = (ui.dom.roomCode.value || "").trim().toLowerCase();
  const code = raw.replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  return code.slice(0, 24).replace(/-+$/, "") || state.config.defaultRoom;
}

function setRunningUI(running) {
  ui.setLive(running);
  const meeting = state.mode === "meeting";
  const canMute = running && meeting && state.session && state.session.supportsMute;

  ui.dom.start.hidden = running;
  ui.dom.stop.hidden = !running;
  ui.dom.join.hidden = running;
  ui.dom.mute.hidden = !canMute;
  ui.dom.leave.hidden = !running;

  // Changing any of these mid-session would desync the room.
  for (const field of [ui.dom.name, ui.dom.lang, ui.dom.roomCode, ui.dom.sideA, ui.dom.sideB]) {
    field.disabled = running;
  }
  setTabsDisabled(running);
}

function applyVoiceChoice(active) {
  const choice = ui.dom.voice.value;
  state.autoRun += 1; // cancels any sampling already in flight

  // Mutated in place, never reassigned: a running session captured this object when it
  // started, so replacing it would strand the session on the old value and make both
  // auto-detection and mid-session voice changes silently do nothing.
  if (choice === "male" || choice === "female") {
    Object.assign(state.voice, { gender: choice, pitchPct: 0 });
    return;
  }

  Object.assign(state.voice, DEFAULT_VOICE);
  if (!active) return;
  const run = state.autoRun;
  detectVoice(() => state.autoRun === run).then((detected) => {
    if (detected && state.autoRun === run) Object.assign(state.voice, detected);
  });
}

async function startSession() {
  if (state.starting || state.session) return;
  const reason = unavailableReason(state.engine, state.mode);
  if (reason) {
    ui.note(reason);
    return;
  }

  state.starting = true;
  ui.note("");
  ui.setStatus(i18n.t("status.connecting"));
  ui.dom.start.disabled = true;
  ui.dom.join.disabled = true;
  // Starting spans an SDK import, a token mint and the microphone prompt. The tabs have to
  // lock for all of it, not just once the session exists.
  setTabsDisabled(true);

  const meeting = state.mode === "meeting";
  const myName = (ui.dom.name.value || "").trim().slice(0, 40) || "Guest";
  const myCode = ui.dom.lang.value;
  const room = roomCode();

  if (meeting) {
    setCookie("tr_name", myName);
    setCookie("tr_lang", myCode);
    setCookie("tr_voice", ui.dom.voice.value);
    setCookie("tr_room", room);
    ui.dom.roomCode.value = room;
    ui.showShare(room);
    applyVoiceChoice(true);
  } else {
    setCookie("tr_side_a", ui.dom.sideA.value);
    setCookie("tr_side_b", ui.dom.sideB.value);
  }

  try {
    if (needsSpeech(state.engine, state.mode)) {
      state.speech = state.speech || new SpeechSession(state.byCode);
      state.speech.onNote = ui.note;
      await state.speech.init();
    }

    const context = {
      config: state.config,
      byCode: state.byCode,
      speech: state.speech,
      clientId: state.clientId,
      myCode,
      myName,
      room,
      voice: state.voice,
      sideA: ui.dom.sideA.value,
      sideB: ui.dom.sideB.value,
      onNote: ui.note,
      onStatus: (word) => ui.setStatus(word || statusLabel(myCode, room)),
    };

    const engine = ENGINES[state.engine].run;
    state.session = meeting
      ? await startMeeting(engine, context)
      : await startInPerson(engine, context);

    setRunningUI(true);
    ui.setStatus(statusLabel(myCode, room));
  } catch (error) {
    ui.note(error && error.message ? error.message : i18n.t("note.couldNotStart"));
    ui.setStatus(i18n.t("status.off"));
    await stopSession();
  } finally {
    state.starting = false;
    ui.dom.start.disabled = false;
    ui.dom.join.disabled = false;
    setTabsDisabled(Boolean(state.session));
  }
}

function statusLabel(myCode, room) {
  const live = i18n.t("status.live");
  if (state.mode === "meeting") {
    const mine = state.byCode.get(myCode);
    return `${live} · ${mine ? mine.label : ""} · ${room}`;
  }
  const a = state.byCode.get(ui.dom.sideA.value);
  const b = state.byCode.get(ui.dom.sideB.value);
  return `${live} · ${a ? a.label : ""} ⇄ ${b ? b.label : ""}`;
}

async function stopSession() {
  const session = state.session;
  state.session = null;
  state.autoRun += 1;
  if (session) {
    try {
      await session.stop();
    } catch {
      /* Nothing useful to do; the UI must reset either way. */
    }
  }
  ui.dom.mute.textContent = i18n.t("btn.mute");
  ui.dom.mute.classList.remove("is-active");
  setRunningUI(false);
  ui.setStatus(i18n.t("status.off"));
  paintTabs();
}

async function toggleMute() {
  if (!state.session || !state.session.setMuted) return;
  const muting = !ui.dom.mute.classList.contains("is-active");
  await state.session.setMuted(muting);
  ui.dom.mute.textContent = muting ? i18n.t("btn.unmute") : i18n.t("btn.mute");
  ui.dom.mute.classList.toggle("is-active", muting);
  ui.setLive(!muting);
  ui.setStatus(muting ? i18n.t("status.muted") : statusLabel(ui.dom.lang.value, roomCode()));
}

/* Boot ---------------------------------------------------------------------- */

// Deliberately does NOT reuse getJSON: that folds a failed request and a negative
// answer into the same null, which is exactly the ambiguity this page must not have.
async function loadConfig() {
  for (let attempt = 0; attempt < CONFIG_RETRIES; attempt += 1) {
    try {
      const response = await fetch(BASE + "speech/config");
      if (response.ok) return { config: await response.json() };
    } catch {
      /* retry below */
    }
    if (attempt < CONFIG_RETRIES - 1) {
      // A dev server coming back up is usually gone for seconds, not minutes.
      await new Promise((resolve) => setTimeout(resolve, CONFIG_RETRY_MS));
    }
  }
  return { unreachable: true };
}

function restoreChoices() {
  const languages = state.config.languages;
  const savedLang = getCookie("tr_lang");
  const savedA = getCookie("tr_side_a");
  const savedB = getCookie("tr_side_b");

  // This app is Vietnamese-first: default the speaker to Vietnamese and the other side to English,
  // unless this browser previously chose otherwise.
  const has = (code) => languages.some((language) => language.code === code);
  const defaultA = has("vi") ? "vi" : languages[0].code;
  const defaultB = has("en") ? "en" : (languages.find((l) => l.code !== defaultA) || {}).code;

  ui.fillLanguages(ui.dom.lang, languages, savedLang || defaultA);
  ui.fillLanguages(ui.dom.sideA, languages, savedA || defaultA);
  ui.fillLanguages(ui.dom.sideB, languages, savedB || defaultB);

  const savedName = getCookie("tr_name");
  if (savedName) ui.dom.name.value = savedName;
  const savedVoice = getCookie("tr_voice");
  if (savedVoice) ui.dom.voice.value = savedVoice;

  // A shared link wins over whatever this browser used last — that is the point of the link.
  const fromLink = new URLSearchParams(window.location.search).get("room");
  ui.dom.roomCode.value = fromLink || getCookie("tr_room") || state.config.defaultRoom;

  const savedMode = getCookie("tr_mode");
  if (savedMode === "inperson" || savedMode === "meeting") state.mode = savedMode;
  // Arriving on a shared link means someone is waiting in that room.
  if (fromLink) state.mode = "meeting";
}

function wire() {
  ui.dom.modes.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-mode]");
    if (tab) switchTo(tab.dataset.mode);
  });

  if (uilangTabs) {
    uilangTabs.addEventListener("click", (event) => {
      const tab = event.target.closest("[data-uilang]");
      if (tab) setUiLang(tab.dataset.uilang);
    });
  }

  // unlockAudio must run synchronously inside the gesture — that is what lets audio play
  // on mobile at all.
  ui.dom.start.addEventListener("click", () => {
    unlockAudio();
    startSession();
  });
  ui.dom.join.addEventListener("click", () => {
    unlockAudio();
    startSession();
  });
  ui.dom.stop.addEventListener("click", stopSession);
  ui.dom.leave.addEventListener("click", stopSession);
  ui.dom.mute.addEventListener("click", toggleMute);

  ui.dom.voice.addEventListener("change", () => {
    setCookie("tr_voice", ui.dom.voice.value);
    applyVoiceChoice(Boolean(state.session));
  });
  ui.dom.roomCode.addEventListener("input", () => {
    if (state.mode === "meeting") ui.showShare(roomCode());
  });
  ui.dom.copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(ui.dom.shareLink.href);
      ui.dom.copy.textContent = i18n.t("btn.copied");
      window.setTimeout(() => {
        ui.dom.copy.textContent = i18n.t("btn.copy");
      }, 1500);
    } catch {
      ui.note(i18n.t("note.copyManually"));
    }
  });

  window.addEventListener("beforeunload", () => {
    if (state.session && state.session.stop) state.session.stop();
  });
}

async function boot() {
  const result = await loadConfig();

  if (result.unreachable) {
    // A restarting server is the usual cause, and it is nothing like a missing key —
    // saying "not configured" here would send you off editing environment variables.
    ui.dom.offline.hidden = false;
    return;
  }
  if (!result.config.enabled && !result.config.realtime) {
    // Nothing broken, just nothing to run.
    ui.dom.disabled.hidden = false;
    return;
  }

  state.config = result.config;
  state.byCode = new Map(result.config.languages.map((language) => [language.code, language]));
  state.clientId = `c-${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`;

  restoreChoices();

  // boot() runs again on retry, so wiring must happen exactly once.
  if (!state.wired) {
    wire();
    state.wired = true;
  }

  paintTabs();
  ui.dom.room.hidden = false;
}

// Paint the interface in the saved language (Vietnamese by default) before anything shows.
i18n.applyStatic();
paintUiLang();

ui.dom.retry.addEventListener("click", () => {
  ui.dom.offline.hidden = true;
  ui.dom.retry.disabled = true;
  boot().finally(() => {
    ui.dom.retry.disabled = false;
  });
});

boot();
