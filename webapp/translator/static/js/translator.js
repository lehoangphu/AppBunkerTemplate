/*
 * Translator — real-time multilingual voice room.
 *
 * Each browser recognises its own microphone locally, receives translated text for every other
 * language, POSTs only text, and synthesises speech locally. No audio ever crosses the server.
 */

const BASE = new URL("../../", import.meta.url).pathname;
const SDK_URL = "https://cdn.jsdelivr.net/npm/microsoft-cognitiveservices-speech-sdk@1.51.0/+esm";

const POLL_MS = 250;
const HEARTBEAT_MS = 3000;
const TOKEN_REFRESH_MS = 8 * 60 * 1000;
const PARTIAL_THROTTLE_MS = 300;
// The recognizer's ~2s default makes the room feel dead; this finalises at natural micro-pauses.
const SEGMENTATION_SILENCE_MS = 350;

const CONFIG_RETRIES = 3;
const CONFIG_RETRY_MS = 1500;

const AUTO_SAMPLE_INTERVAL_MS = 80;
const AUTO_SAMPLE_FRAMES = 25;
const AUTO_MIN_VOICED = 5;
const AUTO_MALE_MAX_HZ = 165;
const AUTO_PITCH_CLAMP = 15;

const el = (id) => document.getElementById(id);

const dom = {
  room: el("tr-room"),
  disabled: el("tr-disabled"),
  offline: el("tr-offline"),
  retry: el("tr-retry"),
  dot: el("tr-dot"),
  state: el("tr-state"),
  name: el("tr-name"),
  lang: el("tr-lang"),
  voice: el("tr-voice"),
  join: el("tr-join"),
  mute: el("tr-mute"),
  leave: el("tr-leave"),
  note: el("tr-note"),
  roster: el("tr-roster"),
  rosterList: el("tr-roster-list"),
  selfline: el("tr-selfline"),
  captions: el("tr-captions"),
  live: el("tr-live"),
  final: el("tr-final"),
};

const state = {
  config: null,
  byCode: new Map(),
  clientId: "",
  myCode: "en",
  myName: "Guest",
  joined: false,
  muted: false,
  sdk: null,
  token: null,
  region: null,
  recognizer: null,
  audioCtx: null,
  cursor: 0,
  mine: new Set(),
  queue: [],
  playing: false,
  tick: 0,
  timers: { poll: 0, heartbeat: 0, token: 0 },
  partialTimer: 0,
  partialPending: null,
  liveRows: new Map(),
  voice: { gender: "female", pitchPct: 0 },
  autoRun: 0,
  wired: false,
};

/* Small helpers ------------------------------------------------------------ */

function setCookie(name, value) {
  document.cookie = `${name}=${encodeURIComponent(value)}; max-age=31536000; path=/; SameSite=Lax`;
}

function getCookie(name) {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : "";
}

function note(message) {
  dom.note.textContent = message || "";
  dom.note.hidden = !message;
}

function setStatus(word) {
  dom.state.textContent = word;
}

function timeLabel(iso) {
  const when = iso ? new Date(iso) : new Date();
  return when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function escapeXml(text) {
  return text.replace(/[<>&'"]/g, (char) =>
    ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", "'": "&apos;", '"': "&quot;" })[char],
  );
}

// Every network call is best-effort: swallow the error and let the next tick retry.
async function postJSON(path, body) {
  try {
    const response = await fetch(BASE + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) return null;
    if (response.status === 204) return {};
    return await response.json();
  } catch {
    return null;
  }
}

async function getJSON(path) {
  try {
    const response = await fetch(BASE + path);
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  }
}

/* Rendering ---------------------------------------------------------------- */

function showCaptions() {
  dom.captions.hidden = false;
}

function buildCaption({ who, text, source, iso, self, partial }) {
  const card = document.createElement("article");
  card.className = "tr-caption";
  if (self) card.classList.add("is-self");
  if (partial) card.classList.add("is-partial");

  const head = document.createElement("header");
  head.className = "tr-caption-head";

  const name = document.createElement("span");
  name.className = "tr-caption-who";
  name.textContent = self ? `${who} (you)` : who;

  const stamp = document.createElement("span");
  stamp.className = "tr-caption-time";
  stamp.textContent = partial ? "…" : timeLabel(iso);

  head.append(name, stamp);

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

function addFinalCaption(options) {
  showCaptions();
  // Only follow the newest if the reader is already at the top — never yank them back up.
  const nearTop = dom.captions.scrollTop < 40;
  dom.final.prepend(buildCaption({ ...options, partial: false }));
  if (nearTop) dom.captions.scrollTop = 0;
}

function renderLiveRow(row) {
  showCaptions();
  const text = textForMe(row) || row.sourceText;
  const card = buildCaption({
    who: row.fromName,
    text,
    source: row.sourceText,
    self: false,
    partial: true,
  });

  const existing = state.liveRows.get(row.clientId);
  if (existing) {
    existing.replaceWith(card);
  } else {
    dom.live.prepend(card);
  }
  state.liveRows.set(row.clientId, card);
}

function removeLiveRow(clientId) {
  const existing = state.liveRows.get(clientId);
  if (existing) {
    existing.remove();
    state.liveRows.delete(clientId);
  }
}

function renderRoster(roster) {
  dom.rosterList.replaceChildren();
  for (const person of roster) {
    const language = state.byCode.get(person.lang);
    const item = document.createElement("li");
    const who = document.createElement("span");
    who.className = "tr-who";
    who.textContent =
      person.clientId === state.clientId ? `${person.name} (you)` : person.name;
    item.append(who, ` · ${language ? language.label : person.lang}`);
    dom.rosterList.append(item);
  }
  dom.roster.hidden = roster.length === 0;
}

function setSelfLine(text) {
  dom.selfline.textContent = text ? `You: ${text}` : "";
  dom.selfline.hidden = !text;
}

/* Audio -------------------------------------------------------------------- */

// Must run synchronously inside the click handler: mobile browsers refuse audio started
// outside a user gesture. One shared context is reused for every playback, forever.
function unlockAudio() {
  try {
    if (!state.audioCtx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      state.audioCtx = new Ctx();
    }
    if (state.audioCtx.state === "suspended") state.audioCtx.resume();
    const buffer = state.audioCtx.createBuffer(1, 1, 22050);
    const source = state.audioCtx.createBufferSource();
    source.buffer = buffer;
    source.connect(state.audioCtx.destination);
    source.start(0);
  } catch {
    /* Playback will simply stay silent; nothing else should break. */
  }
}

function textForMe(row) {
  const translated = row.translations ? row.translations[state.myCode] : "";
  if (translated) return translated;
  // A speaker sharing my language has no translation entry.
  return row.sourceLang === state.myCode ? row.sourceText : "";
}

function voiceNameFor(row) {
  const mine = state.byCode.get(state.myCode);
  if (!mine) return "";
  const gender = row.voiceGender === "male" || row.voiceGender === "female" ? row.voiceGender : null;
  return (gender && mine.voices[gender]) || mine.voices.default;
}

function enqueueSpeak(row) {
  const text = textForMe(row);
  if (!text) return;
  state.queue.push({ text, row });
  drainQueue();
}

// Utterances must never overlap, so a single flag gates the FIFO queue.
async function drainQueue() {
  if (state.playing) return;
  state.playing = true;
  try {
    while (state.queue.length && state.joined) {
      const item = state.queue.shift();
      await speak(item);
    }
  } finally {
    state.playing = false;
  }
}

function synthesizeAudio(text, row) {
  return new Promise((resolve) => {
    const sdk = state.sdk;
    let synthesizer;
    try {
      const config = sdk.SpeechConfig.fromAuthorizationToken(state.token, state.region);
      config.speechSynthesisVoiceName = voiceNameFor(row);
      config.speechSynthesisOutputFormat =
        sdk.SpeechSynthesisOutputFormat.Riff24Khz16BitMonoPcm;
      // Explicitly null: letting the SDK play it would spin up a fresh AudioContext per
      // utterance, which mobile blocks. We want the raw bytes.
      synthesizer = new sdk.SpeechSynthesizer(config, null);
    } catch {
      resolve(null);
      return;
    }

    const finish = (result) => {
      try {
        synthesizer.close();
      } catch {
        /* already closed */
      }
      // The success callback also fires on cancellation, so "completed" alone is not enough.
      const ok =
        result &&
        result.reason === state.sdk.ResultReason.SynthesizingAudioCompleted &&
        result.audioData &&
        result.audioData.byteLength > 0;
      resolve(ok ? result.audioData : null);
    };

    const pitch = Number(row.pitchPct) || 0;
    if (pitch === 0) {
      // Plain text for the common case sidesteps XML escaping bugs entirely.
      synthesizer.speakTextAsync(text, finish, () => finish(null));
      return;
    }

    const mine = state.byCode.get(state.myCode);
    const sign = pitch > 0 ? "+" : "";
    const ssml =
      `<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="${mine.locale}">` +
      `<voice name="${voiceNameFor(row)}">` +
      `<prosody pitch="${sign}${pitch}%">${escapeXml(text)}</prosody>` +
      `</voice></speak>`;
    synthesizer.speakSsmlAsync(ssml, finish, () => finish(null));
  });
}

async function playBuffer(audioData) {
  // decodeAudioData consumes what it is given, so hand it a copy.
  const decoded = await state.audioCtx.decodeAudioData(audioData.slice(0));
  await new Promise((resolve) => {
    const source = state.audioCtx.createBufferSource();
    source.buffer = decoded;
    source.connect(state.audioCtx.destination);
    source.onended = resolve;
    source.start();
  });
}

async function speak(item, retried = false) {
  if (!state.sdk || !state.audioCtx) return;

  const audioData = await synthesizeAudio(item.text, item.row);
  if (!audioData) {
    if (retried) {
      note("Could not play a translation.");
      return;
    }
    // Most often an expired token. Refresh, then retry this item once.
    const refreshed = await refreshToken();
    if (!refreshed) return;
    await speak(item, true);
    return;
  }

  try {
    await playBuffer(audioData);
  } catch {
    /* A single undecodable buffer must not stall the queue. */
  }
}

/* Voice descriptor --------------------------------------------------------- */

function estimateF0(frame, sampleRate) {
  let rms = 0;
  for (let i = 0; i < frame.length; i += 1) rms += frame[i] * frame[i];
  rms = Math.sqrt(rms / frame.length);
  if (rms < 0.01) return 0; // unvoiced or too quiet to trust

  const minLag = Math.floor(sampleRate / 350);
  const maxLag = Math.floor(sampleRate / 70);
  let bestLag = 0;
  let best = -Infinity;

  for (let lag = minLag; lag <= maxLag; lag += 1) {
    let sum = 0;
    for (let i = 0; i < frame.length - lag; i += 1) sum += frame[i] * frame[i + lag];
    sum /= frame.length - lag;
    if (sum > best) {
      best = sum;
      bestLag = lag;
    }
  }

  return bestLag > 0 ? sampleRate / bestLag : 0;
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

// Runs in the background so it never delays the join. Uses its own short-lived stream.
async function detectVoiceGender(runId) {
  let stream;
  let context;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const Ctx = window.AudioContext || window.webkitAudioContext;
    context = new Ctx();
    const analyser = context.createAnalyser();
    analyser.fftSize = 2048;
    context.createMediaStreamSource(stream).connect(analyser);

    const frame = new Float32Array(analyser.fftSize);
    const voiced = [];

    for (let i = 0; i < AUTO_SAMPLE_FRAMES; i += 1) {
      if (state.autoRun !== runId) return;
      analyser.getFloatTimeDomainData(frame);
      const f0 = estimateF0(frame, context.sampleRate);
      if (f0 > 0) voiced.push(f0);
      await new Promise((resolve) => setTimeout(resolve, AUTO_SAMPLE_INTERVAL_MS));
    }

    if (state.autoRun !== runId || voiced.length < AUTO_MIN_VOICED) return;

    const centre = median(voiced);
    const gender = centre < AUTO_MALE_MAX_HZ ? "male" : "female";
    const reference = gender === "male" ? 120 : 210;
    const pitch = Math.round(((centre - reference) / reference) * 100);

    state.voice = {
      gender,
      pitchPct: Math.max(-AUTO_PITCH_CLAMP, Math.min(AUTO_PITCH_CLAMP, pitch)),
    };
  } catch {
    /* Keep the language default. */
  } finally {
    if (stream) stream.getTracks().forEach((track) => track.stop());
    if (context) {
      try {
        await context.close();
      } catch {
        /* already closed */
      }
    }
  }
}

function applyVoiceChoice() {
  const choice = dom.voice.value;
  state.autoRun += 1; // cancels any sampling already in flight

  if (choice === "male" || choice === "female") {
    state.voice = { gender: choice, pitchPct: 0 };
    return;
  }

  state.voice = { gender: "female", pitchPct: 0 };
  if (state.joined) detectVoiceGender(state.autoRun);
}

/* Recognition -------------------------------------------------------------- */

function collectTranslations(result) {
  const out = {};
  if (!result || !result.translations) return out;
  for (const language of state.config.languages) {
    if (language.code === state.myCode) continue;
    const text = result.translations.get(language.translation);
    // Stored under our canonical code, not the provider's target code.
    if (text) out[language.code] = text;
  }
  return out;
}

function queuePartial(text, translations) {
  state.partialPending = {
    clientId: state.clientId,
    fromName: state.myName,
    sourceLang: state.myCode,
    sourceText: text,
    translations,
  };
  if (state.partialTimer) return;
  state.partialTimer = window.setTimeout(() => {
    state.partialTimer = 0;
    const payload = state.partialPending;
    state.partialPending = null;
    if (payload) postJSON("voice/partial", payload);
  }, PARTIAL_THROTTLE_MS);
}

function clearPendingPartial() {
  if (state.partialTimer) {
    window.clearTimeout(state.partialTimer);
    state.partialTimer = 0;
  }
  state.partialPending = null;
}

function attachRecognizerEvents() {
  const sdk = state.sdk;

  state.recognizer.recognizing = (_sender, event) => {
    const text = event.result && event.result.text ? event.result.text : "";
    setSelfLine(text);
    // Partials are text only — never speak audio for one.
    queuePartial(text, collectTranslations(event.result));
  };

  state.recognizer.recognized = async (_sender, event) => {
    const result = event.result;
    if (!result || result.reason !== sdk.ResultReason.TranslatedSpeech) return;
    const text = (result.text || "").trim();
    if (!text) return;

    setSelfLine("");
    clearPendingPartial();

    const translations = collectTranslations(result);

    // Render my own caption locally; I will skip it when it comes back on the poll.
    addFinalCaption({
      who: state.myName,
      text,
      source: "",
      iso: new Date().toISOString(),
      self: true,
    });

    const stored = await postJSON("voice/utterances", {
      clientId: state.clientId,
      fromName: state.myName,
      sourceLang: state.myCode,
      sourceText: text,
      translations,
      voiceGender: state.voice.gender,
      pitchPct: state.voice.pitchPct,
    });
    if (stored && typeof stored.id === "number") state.mine.add(stored.id);
  };

  state.recognizer.canceled = (_sender, event) => {
    if (event && event.errorDetails) note(`Speech error: ${event.errorDetails}`);
  };
}

/* Polling ------------------------------------------------------------------ */

async function pollUtterances() {
  const rows = await getJSON(`voice/utterances?after=${state.cursor}`);
  if (!Array.isArray(rows)) return;

  for (const row of rows) {
    if (row.id > state.cursor) state.cursor = row.id;
    // Never speak myself back — I already rendered this caption locally.
    if (state.mine.has(row.id) || row.clientId === state.clientId) continue;

    removeLiveRow(row.clientId);
    addFinalCaption({
      who: row.fromName,
      text: textForMe(row) || row.sourceText,
      source: row.sourceText,
      iso: row.created_at,
      self: false,
    });
    enqueueSpeak(row);
  }
}

async function pollPartials() {
  const rows = await getJSON("voice/partials");
  if (!Array.isArray(rows)) return;

  const seen = new Set();
  for (const row of rows) {
    if (row.clientId === state.clientId) continue;
    seen.add(row.clientId);
    renderLiveRow(row);
  }
  // Drop rows whose partial simply expired, or ghosts pile up.
  for (const clientId of [...state.liveRows.keys()]) {
    if (!seen.has(clientId)) removeLiveRow(clientId);
  }
}

async function tick() {
  state.tick += 1;
  await pollUtterances();
  // Live text can lag slightly, so halve its request load.
  if (state.tick % 2 === 0) await pollPartials();
}

async function heartbeat() {
  const result = await postJSON("voice/presence", {
    clientId: state.clientId,
    name: state.myName,
    lang: state.myCode,
  });
  if (result && Array.isArray(result.roster)) renderRoster(result.roster);
}

async function refreshToken() {
  const result = await postJSON("speech/token", {});
  if (!result || !result.token) return false;
  state.token = result.token;
  state.region = result.region || state.region;
  if (state.recognizer) {
    try {
      state.recognizer.authorizationToken = state.token;
    } catch {
      /* Older builds refresh on their own. */
    }
  }
  return true;
}

/* Join / leave ------------------------------------------------------------- */

function setLiveUI(live) {
  dom.room.classList.toggle("is-live", live && !state.muted);
  dom.join.hidden = live;
  dom.mute.hidden = !live;
  dom.leave.hidden = !live;
  // Changing these mid-call would desync the room.
  dom.name.disabled = live;
  dom.lang.disabled = live;
}

async function join() {
  state.myName = dom.name.value.trim().slice(0, 40) || "Guest";
  state.myCode = dom.lang.value;
  setCookie("tr_name", state.myName);
  setCookie("tr_lang", state.myCode);
  setCookie("tr_voice", dom.voice.value);

  const mine = state.byCode.get(state.myCode);
  if (!mine) return;

  setStatus("Connecting…");
  note("");
  dom.join.disabled = true;

  try {
    applyVoiceChoice();

    state.sdk = state.sdk || (await import(/* @vite-ignore */ SDK_URL));

    if (!(await refreshToken())) throw new Error("Could not get a speech token.");

    const sdk = state.sdk;
    const config = sdk.SpeechTranslationConfig.fromAuthorizationToken(state.token, state.region);
    config.speechRecognitionLanguage = mine.locale;
    try {
      config.setProperty(sdk.PropertyId.Speech_SegmentationSilenceTimeoutMs, String(SEGMENTATION_SILENCE_MS));
    } catch {
      /* Older SDK builds lack the property; accept the higher latency rather than crash. */
    }
    for (const language of state.config.languages) {
      if (language.code !== state.myCode) config.addTargetLanguage(language.translation);
    }

    const audioConfig = sdk.AudioConfig.fromDefaultMicrophoneInput();
    state.recognizer = new sdk.TranslationRecognizer(config, audioConfig);
    attachRecognizerEvents();

    await new Promise((resolve, reject) => {
      state.recognizer.startContinuousRecognitionAsync(resolve, reject);
    });

    state.joined = true;
    state.muted = false;
    setLiveUI(true);
    setStatus(`Live · ${mine.label}`);

    await heartbeat();
    // Prime the cursor to the newest id, or a joiner gets 30s of backlog audio at once.
    const existing = await getJSON("voice/utterances?after=0");
    if (Array.isArray(existing) && existing.length) {
      state.cursor = existing[existing.length - 1].id;
    }

    if (dom.voice.value === "auto") detectVoiceGender(state.autoRun);

    state.timers.poll = window.setInterval(tick, POLL_MS);
    state.timers.heartbeat = window.setInterval(heartbeat, HEARTBEAT_MS);
    state.timers.token = window.setInterval(refreshToken, TOKEN_REFRESH_MS);
  } catch (error) {
    note(error && error.message ? error.message : "Could not join.");
    setStatus("Off");
    teardown();
  } finally {
    dom.join.disabled = false;
  }
}

function stopTimers() {
  for (const key of Object.keys(state.timers)) {
    if (state.timers[key]) window.clearInterval(state.timers[key]);
    state.timers[key] = 0;
  }
}

function sendLeaveBeacon() {
  const payload = JSON.stringify({ clientId: state.clientId });
  const url = BASE + "voice/leave";
  try {
    if (navigator.sendBeacon) {
      navigator.sendBeacon(url, new Blob([payload], { type: "application/json" }));
      return;
    }
  } catch {
    /* fall through */
  }
  try {
    fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: payload,
      keepalive: true,
    });
  } catch {
    /* best effort */
  }
}

function teardown() {
  stopTimers();
  clearPendingPartial();
  state.autoRun += 1;

  if (state.recognizer) {
    try {
      state.recognizer.stopContinuousRecognitionAsync(
        () => state.recognizer.close(),
        () => state.recognizer.close(),
      );
    } catch {
      /* already gone */
    }
    state.recognizer = null;
  }

  state.joined = false;
  state.muted = false;
  state.queue.length = 0;
  for (const clientId of [...state.liveRows.keys()]) removeLiveRow(clientId);
  setSelfLine("");
  dom.mute.textContent = "Mute";
  dom.mute.classList.remove("is-active");
  setLiveUI(false);
}

function leave() {
  sendLeaveBeacon();
  teardown();
  setStatus("Off");
  dom.roster.hidden = true;
}

async function toggleMute() {
  if (!state.recognizer) return;
  const mine = state.byCode.get(state.myCode);

  if (state.muted) {
    // Restart recognition rather than unmuting a track.
    await new Promise((resolve) => state.recognizer.startContinuousRecognitionAsync(resolve, resolve));
    state.muted = false;
    dom.mute.textContent = "Mute";
    dom.mute.classList.remove("is-active");
    setStatus(`Live · ${mine ? mine.label : ""}`);
  } else {
    await new Promise((resolve) => state.recognizer.stopContinuousRecognitionAsync(resolve, resolve));
    state.muted = true;
    setSelfLine("");
    clearPendingPartial();
    postJSON("voice/partial", {
      clientId: state.clientId,
      fromName: state.myName,
      sourceLang: state.myCode,
      sourceText: "",
      translations: {},
    });
    dom.mute.textContent = "Unmute";
    dom.mute.classList.add("is-active");
    setStatus("Muted");
  }
  dom.room.classList.toggle("is-live", !state.muted);
}

/* Boot --------------------------------------------------------------------- */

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

function populateLanguages() {
  dom.lang.replaceChildren();
  for (const language of state.config.languages) {
    const option = document.createElement("option");
    option.value = language.code;
    option.textContent = language.label;
    dom.lang.append(option);
  }
}

async function boot() {
  const result = await loadConfig();

  if (result.unreachable) {
    // A restarting server is the usual cause, and it is nothing like a missing key —
    // saying "not configured" here would send you off editing environment variables.
    dom.offline.hidden = false;
    return;
  }
  if (!result.config.enabled) {
    // Nothing broken, just nothing to join.
    dom.disabled.hidden = false;
    return;
  }

  const config = result.config;
  state.config = config;
  state.region = config.region;
  state.byCode = new Map(config.languages.map((language) => [language.code, language]));
  state.clientId = `c-${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`;

  populateLanguages();

  const savedName = getCookie("tr_name");
  const savedLang = getCookie("tr_lang");
  const savedVoice = getCookie("tr_voice");
  if (savedName) dom.name.value = savedName;
  if (savedLang && state.byCode.has(savedLang)) dom.lang.value = savedLang;
  if (savedVoice) dom.voice.value = savedVoice;
  state.myCode = dom.lang.value;

  // boot() runs again on retry, so wiring must happen exactly once.
  if (state.wired) {
    dom.room.hidden = false;
    return;
  }

  dom.join.addEventListener("click", () => {
    // Synchronous, before any await — this is what lets audio play on mobile.
    unlockAudio();
    join();
  });
  dom.mute.addEventListener("click", toggleMute);
  dom.leave.addEventListener("click", leave);
  dom.voice.addEventListener("change", () => {
    setCookie("tr_voice", dom.voice.value);
    applyVoiceChoice();
  });
  window.addEventListener("beforeunload", () => {
    if (state.joined) sendLeaveBeacon();
  });
  state.wired = true;

  dom.room.hidden = false;
}

dom.retry.addEventListener("click", () => {
  dom.offline.hidden = true;
  dom.retry.disabled = true;
  boot().finally(() => {
    dom.retry.disabled = false;
  });
});

boot();
