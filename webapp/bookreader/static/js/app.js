/* Book Reader front end: the library, the player and discussion mode.
 *
 * There is no login, so a listener is a random id kept in localStorage. Books are public and shared;
 * progress and discussion are private to that id.
 *
 * Discussion mode and narration are mutually exclusive by design — the microphone is open while you
 * are talking, so the book must not be playing into it. Turning discussion on pauses narration and
 * remembers whether it was playing; turning it off resumes exactly where it stopped.
 */

import { startCapture } from "./capture.js";
import { Narrator } from "./player.js";

const BASE = "/bookreader";
const LISTENER_KEY = "bookreader-listener";
const VOICE_KEY = "bookreader-voice";
const SPEED_KEY = "bookreader-speed";

// How much text to keep on screen around the current block, and how close to the edge of that
// window the cursor may get before the next window is fetched.
const TEXT_WINDOW = 30;
const TEXT_MARGIN = 4;

const $ = (id) => document.getElementById(id);

const el = {
  library: $("br-library"),
  upload: $("br-upload"),
  drop: $("br-drop"),
  file: $("br-file"),
  uploadStatus: $("br-upload-status"),
  shelf: $("br-shelf"),
  shelfEmpty: $("br-shelf-empty"),
  count: $("br-count"),

  reader: $("br-reader"),
  back: $("br-back"),
  title: $("br-title"),
  author: $("br-author"),
  barFill: $("br-bar-fill"),
  position: $("br-position"),
  status: $("br-status"),
  prev: $("br-prev"),
  next: $("br-next"),
  back10: $("br-back10"),
  fwd10: $("br-fwd10"),
  play: $("br-play"),
  voice: $("br-voice"),
  speed: $("br-speed"),
  speedValue: $("br-speed-value"),
  discuss: $("br-discuss"),
  note: $("br-note"),
  text: $("br-text"),

  discussion: $("br-discussion"),
  dot: $("br-dot"),
  discussionState: $("br-discussion-state"),
  turns: $("br-turns"),
  turnsEmpty: $("br-turns-empty"),
  resume: $("br-resume"),
  forget: $("br-forget"),

  disabled: $("br-disabled"),
  disabledText: $("br-disabled-text"),
};

const state = {
  config: null,
  book: null,
  idx: 0,
  window: { start: 0, blocks: [] },
  capture: null,
  discussing: false,
  wasPlaying: false,
  replyAudio: null,
  saveTimer: null,
};

/* Identity ------------------------------------------------------------------ */

function listenerId() {
  try {
    let id = localStorage.getItem(LISTENER_KEY);
    if (!id) {
      id = `l${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`;
      localStorage.setItem(LISTENER_KEY, id);
    }
    return id;
  } catch {
    // Private browsing can refuse storage. Progress then lasts only for this page view, which is
    // better than the page failing.
    return `l${Math.random().toString(36).slice(2)}`;
  }
}

const LISTENER = listenerId();

function remember(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* not important enough to fail on */
  }
}

function recall(key, fallback) {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

/* Fetch helpers ------------------------------------------------------------- */

async function getJson(url) {
  const response = await fetch(url);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (response.status === 204) return {};
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}

/* Library ------------------------------------------------------------------- */

function bookCard(book) {
  const item = document.createElement("li");
  const button = document.createElement("button");
  button.type = "button";
  button.className = "br-book";

  const title = document.createElement("span");
  title.className = "br-book-title";
  title.textContent = book.title;
  button.append(title);

  if (book.author) {
    const author = document.createElement("span");
    author.className = "br-book-author";
    author.textContent = book.author;
    button.append(author);
  }

  const meta = document.createElement("span");
  meta.className = "br-book-meta";
  const minutes = Math.max(1, Math.round((book.charCount || 0) / 900));
  meta.textContent = `${book.format.toUpperCase()} · ${book.blockCount} passages · about ${minutes} min`;
  button.append(meta);

  button.addEventListener("click", () => openBook(book.id));
  item.append(button);
  return item;
}

async function loadLibrary() {
  let books = [];
  try {
    books = (await getJson(`${BASE}/books`)).books || [];
  } catch {
    books = [];
  }

  el.shelf.replaceChildren(...books.map(bookCard));
  el.shelfEmpty.hidden = books.length > 0;
  el.count.textContent = books.length ? `${books.length} book${books.length === 1 ? "" : "s"}` : "";
}

function uploadStatus(message, isError = false) {
  el.uploadStatus.textContent = message;
  el.uploadStatus.classList.toggle("is-error", isError);
  el.uploadStatus.hidden = !message;
}

async function upload(file) {
  if (!file) return;
  el.drop.classList.add("is-busy");
  uploadStatus(`Reading “${file.name}” — this can take a moment for a long book…`);

  const body = new FormData();
  body.append("file", file);

  try {
    const response = await fetch(`${BASE}/upload`, { method: "POST", body });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Upload failed (${response.status}).`);
    uploadStatus(`Added “${data.book.title}”.`);
    await loadLibrary();
    openBook(data.book.id);
  } catch (error) {
    uploadStatus(error.message, true);
  } finally {
    el.drop.classList.remove("is-busy");
    el.file.value = "";
  }
}

/* Reader -------------------------------------------------------------------- */

const narrator = new Narrator({
  base: BASE,
  onBlock: (idx, moved) => {
    state.idx = idx;
    renderPosition();
    ensureText(idx);
    if (moved) saveProgressSoon();
  },
  onState: (kind, message) => {
    const labels = {
      playing: "Playing",
      paused: "Paused",
      loading: "Loading…",
      finished: "Finished",
    };
    el.status.textContent = message || labels[kind] || "";
    el.status.classList.toggle("is-error", kind === "error");
    el.play.textContent = kind === "playing" ? "❚❚ Pause" : "▶ Play";
  },
  onTick: () => renderPosition(),
});

function renderPosition() {
  const total = state.book ? state.book.blockCount || 1 : 1;
  const withinBlock =
    narrator.audio.duration > 0 ? narrator.audio.currentTime / narrator.audio.duration : 0;
  const done = Math.min(1, (state.idx + withinBlock) / total);
  el.barFill.style.width = `${(done * 100).toFixed(1)}%`;
  el.position.textContent = state.book
    ? `Passage ${state.idx + 1} of ${total} · ${Math.round(done * 100)}%`
    : "—";

  el.prev.disabled = state.idx <= 0;
  el.back10.disabled = state.idx <= 0;
  el.next.disabled = state.idx >= total - 1;
  el.fwd10.disabled = state.idx >= total - 1;
}

async function ensureText(idx) {
  const { start, blocks } = state.window;
  const inWindow =
    blocks.length &&
    idx >= start + (start === 0 ? 0 : TEXT_MARGIN) &&
    idx < start + blocks.length - TEXT_MARGIN;
  if (inWindow) {
    highlightText();
    return;
  }

  const nextStart = Math.max(0, idx - Math.floor(TEXT_WINDOW / 3));
  try {
    const data = await getJson(
      `${BASE}/books/${state.book.id}/blocks?start=${nextStart}&count=${TEXT_WINDOW}`
    );
    state.window = { start: nextStart, blocks: data.blocks || [] };
  } catch {
    state.window = { start: 0, blocks: [] };
  }
  renderText();
}

function renderText() {
  const nodes = state.window.blocks.map((block) => {
    const paragraph = document.createElement("p");
    paragraph.className = "br-block";
    paragraph.dataset.idx = String(block.idx);
    paragraph.textContent = block.text;
    paragraph.title = "Jump here";
    paragraph.addEventListener("click", () => narrator.seek(block.idx));
    return paragraph;
  });
  el.text.replaceChildren(...nodes);
  highlightText();
}

function highlightText() {
  let current = null;
  for (const node of el.text.children) {
    const isCurrent = Number(node.dataset.idx) === state.idx;
    node.classList.toggle("is-current", isCurrent);
    if (isCurrent) current = node;
  }
  if (current) current.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function saveProgressSoon() {
  // Coalesced: a burst of "+10" taps should end in one write, not ten.
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveProgress, 800);
}

async function saveProgress() {
  if (!state.book) return;
  try {
    await postJson(`${BASE}/books/${state.book.id}/progress`, {
      listenerId: LISTENER,
      blockIdx: state.idx,
    });
  } catch {
    /* Losing a position write is not worth interrupting playback for. */
  }
}

async function openBook(bookId) {
  let data;
  try {
    data = await getJson(`${BASE}/books/${bookId}?listenerId=${encodeURIComponent(LISTENER)}`);
  } catch (error) {
    uploadStatus(error.message, true);
    return;
  }

  state.book = data.book;
  state.idx = data.blockIdx || 0;
  state.window = { start: 0, blocks: [] };

  el.title.textContent = data.book.title;
  el.author.textContent = data.book.author || "";
  el.author.hidden = !data.book.author;
  el.library.hidden = true;
  el.reader.hidden = false;

  narrator.load({
    bookId: data.book.id,
    blockCount: data.book.blockCount,
    idx: state.idx,
    voice: el.voice.value,
  });
  narrator.setSpeed(Number(el.speed.value));

  el.status.textContent = data.resumed && state.idx > 0 ? "Resuming where you left off" : "Ready";
  el.status.classList.remove("is-error");
  renderPosition();
  ensureText(state.idx);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function closeBook() {
  stopDiscussion(false);
  narrator.stop();
  state.book = null;
  el.reader.hidden = true;
  el.library.hidden = false;
  loadLibrary();
}

/* Discussion mode ------------------------------------------------------------ */

function setDiscussionState(text, mode = "") {
  el.discussionState.textContent = text;
  if (mode) el.dot.dataset.mode = mode;
  else delete el.dot.dataset.mode;
}

function addTurn(role, text, { pending = false, error = false } = {}) {
  el.turnsEmpty.hidden = true;
  const turn = document.createElement("div");
  turn.className = `br-turn br-turn-${role}`;
  if (pending) turn.classList.add("is-pending");
  if (error) turn.classList.add("is-error");

  const who = document.createElement("span");
  who.className = "br-turn-who";
  who.textContent = role === "user" ? "You" : "Companion";

  const body = document.createElement("p");
  body.textContent = text;

  turn.append(who, body);
  el.turns.append(turn);
  el.turns.scrollTop = el.turns.scrollHeight;
  return turn;
}

async function loadDiscussion() {
  try {
    const data = await getJson(
      `${BASE}/books/${state.book.id}/discussion?listenerId=${encodeURIComponent(LISTENER)}`
    );
    const messages = data.messages || [];
    el.turns.replaceChildren(el.turnsEmpty);
    el.turnsEmpty.hidden = messages.length > 0;
    for (const message of messages) addTurn(message.role, message.text);
  } catch {
    /* No prior discussion is a fine starting point. */
  }
}

/** Base64 of a PCM buffer, encoded in chunks.
 *
 * `String.fromCharCode(...bytes)` would spread every byte as a separate argument and blow the call
 * stack: capture emits 24 kHz PCM16, so three seconds of speech is already 144,000 arguments and V8
 * throws. Chunking keeps each call small, so a full 20-second question encodes fine.
 */
function bytesToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  const chunk = 0x8000;
  let binary = "";
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

function playReply(base64, mime) {
  return new Promise((resolve) => {
    if (!base64) {
      resolve();
      return;
    }
    const bytes = Uint8Array.from(atob(base64), (char) => char.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: mime || "audio/wav" }));
    const audio = new Audio(url);
    state.replyAudio = audio;
    const done = () => {
      URL.revokeObjectURL(url);
      if (state.replyAudio === audio) state.replyAudio = null;
      resolve();
    };
    audio.addEventListener("ended", done, { once: true });
    audio.addEventListener("error", done, { once: true });
    audio.play().catch(done);
  });
}

async function askQuestion(pcm) {
  if (!state.discussing) return;
  // The microphone stays shut for the whole round trip: the model is about to speak, and hearing
  // itself would start an endless conversation with nobody.
  if (state.capture) state.capture.setPaused(true);
  setDiscussionState("Thinking…", "busy");
  const pending = addTurn("assistant", "…", { pending: true });

  try {
    const data = await postJson(`${BASE}/books/${state.book.id}/discuss`, {
      listenerId: LISTENER,
      blockIdx: state.idx,
      audio: bytesToBase64(pcm),
    });

    pending.remove();
    if (data.skipped) {
      setDiscussionState("Didn't catch that — try again", "listen");
      if (state.capture) state.capture.setPaused(false);
      return;
    }

    addTurn("user", data.heard);
    if (data.reply) addTurn("assistant", data.reply);

    setDiscussionState("Speaking…", "speak");
    await playReply(data.audio, data.mime);
  } catch (error) {
    pending.remove();
    addTurn("assistant", error.message, { error: true });
  }

  if (!state.discussing) return;
  setDiscussionState("Listening…", "listen");
  if (state.capture) state.capture.setPaused(false);
}

async function startDiscussion() {
  if (state.discussing || !state.book) return;

  state.wasPlaying = narrator.playing;
  narrator.pause();

  state.discussing = true;
  el.discussion.hidden = false;
  el.discuss.disabled = true;
  setDiscussionState("Starting…", "busy");
  await loadDiscussion();

  try {
    state.capture = await startCapture({ onSegment: askQuestion });
    setDiscussionState("Listening…", "listen");
  } catch (error) {
    setDiscussionState("Microphone unavailable");
    addTurn(
      "assistant",
      error && error.name === "NotAllowedError"
        ? "I need permission to use the microphone before we can talk."
        : "The microphone could not be started.",
      { error: true }
    );
    el.discuss.disabled = false;
  }
}

function stopDiscussion(resume = true) {
  if (!state.discussing) return;
  state.discussing = false;

  if (state.capture) {
    state.capture.stop();
    state.capture = null;
  }
  if (state.replyAudio) {
    state.replyAudio.pause();
    state.replyAudio = null;
  }

  el.discussion.hidden = true;
  el.discuss.disabled = !(state.config && state.config.discussion);
  setDiscussionState("Off");

  if (resume && state.wasPlaying) narrator.play();
  state.wasPlaying = false;
}

/* Wiring --------------------------------------------------------------------- */

function applyConfig(config) {
  state.config = config;

  const voices = config.voices || [];
  const saved = recall(VOICE_KEY, config.defaultVoice);
  el.voice.replaceChildren(
    ...voices.map((voice) => {
      const option = document.createElement("option");
      option.value = voice.id;
      option.textContent = voice.label;
      option.selected = voice.id === saved;
      return option;
    })
  );
  if (!voices.some((voice) => voice.id === saved) && voices.length) {
    el.voice.value = config.defaultVoice;
  }

  const speed = Number(recall(SPEED_KEY, "1")) || 1;
  el.speed.value = String(speed);
  el.speedValue.textContent = `${speed.toFixed(1)}×`;
  narrator.setSpeed(speed);

  // Each capability disables only itself, and says why.
  const notes = [];
  if (!config.narration) {
    notes.push(
      "Narration is unavailable because Azure Speech is not configured on this server — you can still read along below."
    );
    el.play.disabled = true;
    el.voice.disabled = true;
    el.speed.disabled = true;
  }
  if (!config.discussion) {
    notes.push(
      "Discussion mode is unavailable because the Azure OpenAI realtime model is not configured on this server."
    );
    el.discuss.disabled = true;
  }
  el.note.textContent = notes.join(" ");
  el.note.hidden = notes.length === 0;

  if (!config.persists) {
    el.upload.hidden = true;
    el.disabledText.textContent =
      "The library is unavailable because the database is not reachable, so books cannot be uploaded or listed right now. Everything else on the site still works.";
    el.disabled.hidden = false;
  }
}

function bind() {
  // No click handler on the drop zone: it is a <label for="br-file">, so the browser already
  // forwards a tap to the input. Calling el.file.click() as well activated the input twice per tap
  // (the programmatic click bubbles back up to the label, which is the input's ancestor), and on
  // iOS Safari a second activation while the picker is opening dismisses it — the picker flashed
  // and vanished, and no file was ever chosen.
  el.file.addEventListener("change", () => upload(el.file.files[0]));

  for (const name of ["dragenter", "dragover"]) {
    el.drop.addEventListener(name, (event) => {
      event.preventDefault();
      el.drop.classList.add("is-over");
    });
  }
  for (const name of ["dragleave", "drop"]) {
    el.drop.addEventListener(name, () => el.drop.classList.remove("is-over"));
  }
  el.drop.addEventListener("drop", (event) => {
    event.preventDefault();
    upload(event.dataTransfer && event.dataTransfer.files[0]);
  });

  el.back.addEventListener("click", closeBook);
  el.play.addEventListener("click", () => narrator.toggle());
  el.prev.addEventListener("click", () => narrator.nudge(-1));
  el.next.addEventListener("click", () => narrator.nudge(1));
  el.back10.addEventListener("click", () => narrator.nudge(-10));
  el.fwd10.addEventListener("click", () => narrator.nudge(10));

  el.voice.addEventListener("change", () => {
    remember(VOICE_KEY, el.voice.value);
    narrator.setVoice(el.voice.value);
  });

  el.speed.addEventListener("input", () => {
    const speed = Number(el.speed.value);
    el.speedValue.textContent = `${speed.toFixed(1)}×`;
    narrator.setSpeed(speed);
    remember(SPEED_KEY, String(speed));
  });

  el.discuss.addEventListener("click", startDiscussion);
  el.resume.addEventListener("click", () => stopDiscussion(true));
  el.forget.addEventListener("click", async () => {
    try {
      await postJson(`${BASE}/books/${state.book.id}/discussion/clear`, { listenerId: LISTENER });
    } catch {
      /* Nothing to forget is the same outcome. */
    }
    el.turns.replaceChildren(el.turnsEmpty);
    el.turnsEmpty.hidden = false;
  });

  // Space is the universal play/pause, but not while typing in a control.
  document.addEventListener("keydown", (event) => {
    if (event.code !== "Space" || state.discussing || el.reader.hidden) return;
    const tag = (event.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "select" || tag === "textarea" || tag === "button") return;
    event.preventDefault();
    narrator.toggle();
  });

  // Leaving mid-passage should not lose the position.
  window.addEventListener("pagehide", () => {
    if (!state.book) return;
    navigator.sendBeacon?.(
      `${BASE}/books/${state.book.id}/progress`,
      new Blob([JSON.stringify({ listenerId: LISTENER, blockIdx: state.idx })], {
        type: "application/json",
      })
    );
  });
}

async function init() {
  bind();
  try {
    applyConfig(await getJson(`${BASE}/config`));
  } catch {
    applyConfig({ narration: false, discussion: false, persists: false, voices: [] });
  }
  await loadLibrary();
}

init();
