/* The VoiceAssistant entry point.
 *
 * A hands-free spoken chat: the microphone is cut into whole utterances by the shared capture
 * pipeline, each one is posted to the server, and the assistant's reply is shown and played back.
 * Memory lives on the server — the browser sends only its conversation id and restores the
 * transcript on load.
 *
 * The reply arrives as the model speaks it, so while it plays the microphone is paused: otherwise
 * the assistant would hear itself and answer its own voice.
 */

import { startCapture } from "./capture.js";
import {
  base64ToBytes,
  bytesToBase64,
  conversationId,
  getJSON,
  newConversation,
  playArrayBuffer,
  postJSON,
  timeLabel,
  unlockAudio,
} from "./shared.js";

const dom = {
  panel: document.getElementById("va-panel"),
  disabled: document.getElementById("va-disabled"),
  transcript: document.getElementById("va-transcript"),
  empty: document.getElementById("va-empty"),
  start: document.getElementById("va-start"),
  clear: document.getElementById("va-clear"),
  state: document.getElementById("va-state"),
  dot: document.getElementById("va-dot"),
};

let convo = conversationId();
let capture = null;
let running = false;
let busy = false; // a reply is being fetched or played — hold new utterances until it clears
let queue = Promise.resolve();

/* Transcript --------------------------------------------------------------- */

function clearEmpty() {
  if (dom.empty) dom.empty.remove();
  dom.empty = null;
}

function addBubble({ role, text, iso, pending }) {
  clearEmpty();
  const row = document.createElement("div");
  row.className = `va-msg va-msg-${role}${pending ? " is-pending" : ""}`;

  const who = document.createElement("span");
  who.className = "va-who";
  who.textContent = role === "assistant" ? "Assistant" : "You";

  const body = document.createElement("p");
  body.className = "va-text";
  body.textContent = text;

  const time = document.createElement("span");
  time.className = "va-time";
  time.textContent = timeLabel(iso);

  row.append(who, body, time);
  dom.transcript.append(row);
  dom.transcript.scrollTop = dom.transcript.scrollHeight;

  return {
    set(value) {
      body.textContent = value;
      dom.transcript.scrollTop = dom.transcript.scrollHeight;
    },
    resolve(value) {
      row.classList.remove("is-pending");
      if (value !== undefined) body.textContent = value;
      dom.transcript.scrollTop = dom.transcript.scrollHeight;
    },
    fail(value) {
      row.classList.remove("is-pending");
      row.classList.add("is-error");
      body.textContent = value;
    },
    remove() {
      row.remove();
    },
  };
}

function renderHistory(messages) {
  dom.transcript.querySelectorAll(".va-msg").forEach((node) => node.remove());
  for (const message of messages) {
    addBubble({ role: message.role, text: message.text, iso: message.created_at });
  }
}

/* Status ------------------------------------------------------------------- */

function setState(label, mode) {
  if (dom.state) dom.state.textContent = label;
  if (dom.dot) dom.dot.dataset.mode = mode || "";
}

/* Session ------------------------------------------------------------------ */

async function handleSegment(pcm) {
  // One turn at a time: the model takes a couple of seconds and clips must not interleave.
  if (busy) return;
  busy = true;
  if (capture) capture.setPaused(true);
  setState("Thinking…", "busy");

  const heardBubble = addBubble({ role: "user", text: "…", pending: true });

  try {
    const result = await postJSON("reply", {
      audio: bytesToBase64(pcm),
      conversationId: convo,
    });

    if (!result || result.error) {
      heardBubble.fail(result && result.error ? result.error : "Something went wrong.");
      return;
    }
    if (result.skipped || !result.heard) {
      heardBubble.remove();
      return;
    }

    heardBubble.resolve(result.heard);

    if (result.reply) {
      addBubble({
        role: "assistant",
        text: result.reply,
        iso: result.replyMessage && result.replyMessage.created_at,
      });
    }

    if (result.audio) {
      setState("Speaking…", "speak");
      try {
        await playArrayBuffer(base64ToBytes(result.audio));
      } catch {
        /* A single undecodable reply must not stall the session. */
      }
    }
  } finally {
    busy = false;
    if (running) {
      if (capture) capture.setPaused(false);
      setState("Listening…", "listen");
    }
  }
}

async function start() {
  unlockAudio();
  dom.start.disabled = true;
  setState("Starting…", "busy");

  try {
    capture = await startCapture({
      onSegment: (pcm) => {
        queue = queue.then(() => handleSegment(pcm)).catch(() => {});
      },
      onLevel: (_rms, speaking) => {
        if (running && !busy) setState(speaking ? "Hearing you…" : "Listening…", "listen");
      },
    });
  } catch (error) {
    dom.start.disabled = false;
    setState("Microphone blocked", "error");
    return;
  }

  running = true;
  dom.start.disabled = false;
  dom.start.textContent = "Stop";
  dom.start.classList.add("is-on");
  setState("Listening…", "listen");
}

async function stop() {
  running = false;
  dom.start.disabled = true;
  if (capture) {
    capture.stop();
    capture = null;
  }
  await queue.catch(() => {});
  dom.start.disabled = false;
  dom.start.textContent = "Start talking";
  dom.start.classList.remove("is-on");
  setState("Off", "");
}

async function clearConversation() {
  await postJSON("clear", { conversationId: convo });
  convo = newConversation();
  renderHistory([]);
  if (!dom.empty) {
    const note = document.createElement("p");
    note.className = "va-empty";
    note.id = "va-empty";
    note.textContent = "New conversation. Press start and say hello.";
    dom.transcript.append(note);
    dom.empty = note;
  }
}

/* Boot --------------------------------------------------------------------- */

async function boot() {
  const config = await getJSON("config");

  if (!config || !config.enabled) {
    if (dom.panel) dom.panel.hidden = true;
    if (dom.disabled) dom.disabled.hidden = false;
    return;
  }

  if (dom.panel) dom.panel.hidden = false;

  if (config.persists) {
    const history = await getJSON(`history?conversationId=${encodeURIComponent(convo)}`);
    if (history && Array.isArray(history.messages) && history.messages.length) {
      renderHistory(history.messages);
    }
  } else if (dom.clear) {
    // Nothing to clear when nothing is stored.
    dom.clear.hidden = true;
  }

  dom.start.addEventListener("click", () => (running ? stop() : start()));
  if (dom.clear) dom.clear.addEventListener("click", clearConversation);

  setState("Off", "");
}

boot();
