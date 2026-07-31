/* Helpers the VoiceAssistant needs: the API base, the conversation cookie, a JSON fetch wrapper
 * and one shared AudioContext.
 *
 * A single AudioContext is deliberate. Mobile browsers only allow audio that starts inside a user
 * gesture, so the context is created during the click that starts a session and reused for every
 * reply thereafter.
 */

export const BASE = new URL("../../", import.meta.url).pathname;

/** The WebSocket URL for a path under this app, e.g. wsUrl("stream"). */
export function wsUrl(path) {
  const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${window.location.host}${BASE}${path}`;
}

export function setCookie(name, value) {
  document.cookie = `${name}=${encodeURIComponent(value)}; max-age=31536000; path=/; SameSite=Lax`;
}

export function getCookie(name) {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : "";
}

/** A stable per-browser id used only to namespace this chat from others — not a credential. */
export function conversationId() {
  let id = getCookie("va_conversation");
  if (!id) {
    id =
      (crypto.randomUUID && crypto.randomUUID()) ||
      `c-${Date.now()}-${Math.random().toString(16).slice(2)}`;
    setCookie("va_conversation", id);
  }
  return id;
}

export function newConversation() {
  const id =
    (crypto.randomUUID && crypto.randomUUID()) ||
    `c-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  setCookie("va_conversation", id);
  return id;
}

export function timeLabel(iso) {
  const when = iso ? new Date(iso) : new Date();
  return when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/* Network ------------------------------------------------------------------ */

export async function getJSON(path) {
  try {
    const response = await fetch(BASE + path);
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  }
}

// The reply call reports its failure reason, because a person is waiting on the answer and silence
// would look like the app had hung.
export async function postJSON(path, body) {
  try {
    const response = await fetch(BASE + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (response.status === 204) return {};
    const payload = await response.json().catch(() => null);
    if (!response.ok) {
      return { error: (payload && payload.error) || `Request failed (${response.status}).` };
    }
    return payload || {};
  } catch {
    return { error: "Could not reach the server." };
  }
}

/* Audio -------------------------------------------------------------------- */

let context = null;

export function unlockAudio() {
  try {
    if (!context) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      context = new Ctx();
    }
    if (context.state === "suspended") context.resume();
    const source = context.createBufferSource();
    source.buffer = context.createBuffer(1, 1, 22050);
    source.connect(context.destination);
    source.start(0);
  } catch {
    /* Playback will simply stay silent; nothing else should break. */
  }
  return context;
}

/** The one shared playback AudioContext, or null before the first unlockAudio(). */
export function audioContext() {
  return context;
}

export async function playArrayBuffer(data) {
  if (!context || !data || !data.byteLength) return;
  // decodeAudioData consumes what it is given, so hand it a copy.
  const decoded = await context.decodeAudioData(data.slice(0));
  await new Promise((resolve) => {
    const source = context.createBufferSource();
    source.buffer = decoded;
    source.connect(context.destination);
    source.onended = resolve;
    source.start();
  });
}

export function base64ToBytes(base64) {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return bytes.buffer;
}

export function bytesToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunk = 0x8000; // avoid a call-stack overflow on large buffers
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}
