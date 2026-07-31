/* The VoiceAssistant entry point — full-duplex voice chat.
 *
 * The browser holds one WebSocket to the server for the whole conversation. The microphone streams
 * continuously up it; the assistant's voice streams back down and is played gap-free. Turn-taking is
 * the model's job: its server-side VAD decides when the user is speaking, and the instant it does we
 * flush the assistant's queued audio so the user can cut in — true barge-in, both directions.
 *
 * Memory still lives on the server: the browser sends only its conversation id when the socket
 * opens, the server seeds prior turns and persists new ones, and the transcript is restored on load.
 */

import { PcmPlayer } from "./player.js";
import { startStreamCapture } from "./stream-capture.js";
import {
  base64ToBytes,
  conversationId,
  getJSON,
  newConversation,
  postJSON,
  timeLabel,
  unlockAudio,
  wsUrl,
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
let ws = null;
let capture = null;
let player = null;
let running = false;
let userTalking = false;

let userBubble = null; // the pending "…" bubble while the user speaks, filled by the transcript
let assistantBubble = null; // the current assistant bubble, grown by transcript deltas
let assistantText = "";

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

/* Incoming events ---------------------------------------------------------- */

function finishAssistant() {
  if (assistantBubble) assistantBubble.resolve(assistantText || "…");
  assistantBubble = null;
  assistantText = "";
}

function onEvent(event) {
  switch (event.t) {
    case "ready":
      setState("Listening…", "listen");
      break;

    case "audio": {
      const bytes = base64ToBytes(event.b64);
      if (bytes && bytes.byteLength) player.enqueue(new Int16Array(bytes));
      break;
    }

    case "speech_started":
      // The user cut in: silence the assistant at once and open a bubble for what they're saying.
      userTalking = true;
      player.flush();
      finishAssistant();
      if (!userBubble) userBubble = addBubble({ role: "user", text: "…", pending: true });
      setState("Hearing you…", "listen");
      break;

    case "speech_stopped":
      userTalking = false;
      setState("Thinking…", "busy");
      break;

    case "user": {
      const text = (event.text || "").trim();
      if (!userBubble) userBubble = addBubble({ role: "user", text, pending: false });
      if (text) userBubble.resolve(text);
      else userBubble.remove();
      userBubble = null;
      break;
    }

    case "assistant_delta":
      if (!assistantBubble) {
        assistantBubble = addBubble({ role: "assistant", text: "" });
        assistantText = "";
      }
      assistantText += event.text || "";
      assistantBubble.set(assistantText);
      if (!userTalking) setState("Speaking…", "speak");
      break;

    case "assistant_done":
      if (event.text) assistantText = event.text;
      finishAssistant();
      break;

    case "response_done":
      finishAssistant();
      if (running && !userTalking && !player.speaking) setState("Listening…", "listen");
      break;

    case "error":
      setState(event.error || "Something went wrong", "error");
      break;

    default:
      break;
  }
}

/* Session ------------------------------------------------------------------ */

function openSocket() {
  return new Promise((resolve, reject) => {
    const socket = new WebSocket(wsUrl("stream"));
    socket.binaryType = "arraybuffer";
    let opened = false;

    socket.onopen = () => {
      opened = true;
      socket.send(JSON.stringify({ type: "start", conversationId: convo }));
      resolve(socket);
    };
    socket.onmessage = (message) => {
      try {
        onEvent(JSON.parse(message.data));
      } catch {
        /* ignore a malformed frame */
      }
    };
    socket.onerror = () => {
      if (!opened) reject(new Error("socket error"));
    };
    socket.onclose = () => {
      if (running) stop();
    };
  });
}

async function start() {
  const context = unlockAudio();
  dom.start.disabled = true;
  setState("Connecting…", "busy");

  player = new PcmPlayer(context);
  player.onSpeakingChange = (speaking) => {
    if (speaking) {
      if (!userTalking) setState("Speaking…", "speak");
    } else if (running && !userTalking) {
      setState("Listening…", "listen");
    }
  };

  try {
    ws = await openSocket();
  } catch {
    dom.start.disabled = false;
    setState("Could not connect", "error");
    return;
  }

  try {
    capture = await startStreamCapture({
      onFrame: (buffer) => {
        if (ws && ws.readyState === WebSocket.OPEN) ws.send(buffer);
      },
    });
  } catch {
    try {
      ws.close();
    } catch {
      /* ignore */
    }
    ws = null;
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

function stop() {
  if (!running && !ws && !capture) return;
  running = false;
  userTalking = false;

  if (capture) {
    capture.stop();
    capture = null;
  }
  if (ws) {
    try {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "stop" }));
      ws.close();
    } catch {
      /* ignore */
    }
    ws = null;
  }
  if (player) {
    player.flush();
    player = null;
  }
  finishAssistant();
  if (userBubble) {
    userBubble.remove();
    userBubble = null;
  }

  dom.start.disabled = false;
  dom.start.textContent = "Start talking";
  dom.start.classList.remove("is-on");
  setState("Off", "");
}

async function clearConversation() {
  if (running) stop();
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
    dom.clear.hidden = true;
  }

  dom.start.addEventListener("click", () => (running ? stop() : start()));
  if (dom.clear) dom.clear.addEventListener("click", clearConversation);

  setState("Off", "");
}

boot();
