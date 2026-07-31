/* The GPT realtime engine.
 *
 * Azure only accepts the real subscription key on its realtime socket, and that key must never
 * reach a browser, so the model call happens on our server.
 *
 * In person   a live socket carries the microphone up and the translation back down, so the
 *             interpreter speaks while you do. Falls back to posting whole utterances when the
 *             streaming model is unavailable.
 * Meeting     the same, fanned out: the server holds a session per speaker per language in the
 *             room and streams each translated voice to whoever speaks that language. Falls back
 *             to the relay, where the model translates finished utterances into text and each
 *             listener reads it aloud with an Azure neural voice.
 */

import { startCapture } from "./capture.js";
import { startStreamCapture } from "./stream-capture.js";
import { PcmPlayer } from "./player.js";
import { Meeting } from "./meeting.js";
import { audioContext, base64ToBytes, playArrayBuffer, postAudio, wsUrl } from "./shared.js";
import * as ui from "./ui.js";

/** Serialises segments: the model takes a couple of seconds and clips must not interleave. */
function createPipeline(handler) {
  let chain = Promise.resolve();
  let depth = 0;
  return {
    get busy() {
      return depth > 0;
    },
    push(segment) {
      depth += 1;
      chain = chain
        .then(() => handler(segment))
        .catch(() => {})
        .finally(() => {
          depth -= 1;
        });
      return chain;
    },
    drain() {
      return chain;
    },
  };
}

/* In person, simultaneously ------------------------------------------------ */

// Long enough for a slow upgrade through a proxy, short enough that the fallback still feels
// like part of pressing the button.
const OPEN_TIMEOUT_MS = 8000;
// How long a caption line must go quiet before it is committed to the transcript.
const CAPTION_IDLE_MS = 1600;

/** Open a live socket and resolve only once the server confirms the session is running. */
function openSocket(path, hello, { onEvent, onAudio, onClosed }) {
  return new Promise((resolve, reject) => {
    let socket;
    try {
      socket = new WebSocket(wsUrl(path));
    } catch (error) {
      reject(error);
      return;
    }
    socket.binaryType = "arraybuffer";

    let settled = false;
    let ready = null;
    const finish = (action) => {
      if (settled) return false;
      settled = true;
      window.clearTimeout(timer);
      action();
      return true;
    };
    const timer = window.setTimeout(() => {
      finish(() => {
        try {
          socket.close();
        } catch {
          /* already closing */
        }
        reject(new Error("The translation stream did not answer."));
      });
    }, OPEN_TIMEOUT_MS);

    socket.onopen = () => socket.send(JSON.stringify(hello));

    // Handlers are attached before the socket opens, so no event can slip through the gap between
    // resolving and the caller wiring itself up.
    socket.onmessage = (message) => {
      if (message.data instanceof ArrayBuffer) {
        onAudio(message.data);
        return;
      }
      let event;
      try {
        event = JSON.parse(message.data);
      } catch {
        return;
      }
      if (!settled) {
        // The socket opening proves nothing: the server still has to reach the model, and a
        // refusal has to arrive in time for the caller to fall back.
        if (event.t === "ready") {
          ready = event;
          finish(() => resolve({ socket, ready }));
          return;
        }
        if (event.t === "error") {
          finish(() => {
            try {
              socket.close();
            } catch {
              /* already closing */
            }
            reject(new Error(event.error || "The translation stream refused the session."));
          });
          return;
        }
      }
      onEvent(event);
    };

    socket.onerror = () =>
      finish(() => reject(new Error("Could not open the translation stream.")));
    socket.onclose = () => {
      const alreadyRunning = settled;
      finish(() => reject(new Error("The translation stream closed.")));
      if (alreadyRunning) onClosed();
    };
  });
}

/** Growing caption lines that commit themselves once they have been quiet for a moment. */
function createCaptions() {
  const rows = new Map();

  function finalise(key) {
    const row = rows.get(key);
    if (!row) return;
    rows.delete(key);
    window.clearTimeout(row.timer);
    ui.removeLiveRow(key);
    const text = (row.text || "").trim();
    const source = (row.source || "").trim();
    if (text || source) {
      ui.addCaption({
        who: row.who,
        text: text || source,
        source: text ? source : "",
        iso: new Date().toISOString(),
        self: row.self,
        badge: row.badge,
      });
    }
  }

  return {
    /** Append to one line. `field` is "text" for the translation, "source" for what was heard. */
    feed(key, chunk, meta, field = "text") {
      if (!chunk) return;
      let row = rows.get(key);
      if (!row) {
        row = { text: "", source: "", timer: 0, ...meta };
        rows.set(key, row);
      } else {
        Object.assign(row, meta);
      }
      row[field] += chunk;
      window.clearTimeout(row.timer);
      row.timer = window.setTimeout(() => finalise(key), CAPTION_IDLE_MS);
      ui.renderLiveRow(key, {
        who: row.who,
        text: row.text || row.source,
        source: row.text ? row.source : "",
        iso: new Date().toISOString(),
        self: row.self,
        badge: row.badge,
      });
    },
    finaliseAll() {
      for (const key of [...rows.keys()]) finalise(key);
    },
  };
}

export async function simultaneous({ byCode, sideA, sideB, onNote, onStatus }) {
  const a = byCode.get(sideA);
  const b = byCode.get(sideB);
  if (!a || !b) throw new Error("Pick a language for each person.");

  // Created inside the click that started the session, which is the only way audio plays on mobile.
  const context = audioContext();
  if (!context) throw new Error("Could not play a translation.");

  const player = new PcmPlayer(context);
  const captions = createCaptions();
  let capture = null;
  let socket = null;
  let stopped = false;

  const labelFor = (code) => (byCode.get(code) || {}).label || code;

  function onEvent(event) {
    switch (event.t) {
      case "heard":
        captions.feed("heard", event.text, { who: "Heard", self: true });
        break;
      case "said":
        captions.feed(`said:${event.lang}`, event.text, {
          who: "Interpreter",
          self: false,
          badge: labelFor(event.lang),
        });
        break;
      case "gap":
        // Silence the server did not have to send, so the interpreter still breathes where the
        // speaker did.
        player.gap(event.ms);
        break;
      case "error":
        onNote(event.error);
        break;
      default:
        break;
    }
  }

  const opened = await openSocket(
    "gpt/stream",
    { type: "start", source: a.code, target: b.code },
    {
      onEvent,
      onAudio: (buffer) => player.enqueue(new Int16Array(buffer)),
      onClosed: () => {
        if (!stopped) onNote("The live translation stream ended.");
      },
    }
  );
  socket = opened.socket;

  player.onSpeakingChange = (speaking) => onStatus(speaking ? "Interpreting…" : "");

  try {
    capture = await startStreamCapture({
      // No endpointing here on purpose: cutting the microphone into utterances is exactly what
      // made the old path wait for you to stop talking.
      onFrame: (frame) => {
        if (socket.readyState === WebSocket.OPEN) socket.send(frame);
      },
    });
  } catch (error) {
    try {
      socket.close();
    } catch {
      /* already closing */
    }
    throw error;
  }

  onNote(`Just talk, in ${a.label} or ${b.label} — the translation plays while you're still speaking. Use headphones so it isn't heard as new speech.`);

  return {
    supportsMute: true,
    async setMuted(value) {
      if (capture) capture.setPaused(value);
      return value;
    },
    async stop() {
      stopped = true;
      if (capture) {
        capture.stop();
        capture = null;
      }
      if (socket) {
        try {
          if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "stop" }));
          socket.close();
        } catch {
          /* already closing */
        }
        socket = null;
      }
      player.flush();
      captions.finaliseAll();
    },
  };
}

/* In person, one utterance at a time ---------------------------------------- */

export async function inPerson({ byCode, sideA, sideB, onNote, onStatus }) {
  const a = byCode.get(sideA);
  const b = byCode.get(sideB);
  if (!a || !b) throw new Error("Pick a language for each person.");

  let capture = null;

  const pipeline = createPipeline(async (segment) => {
    const pending = ui.addPendingCaption({
      who: "Translating…",
      text: "…",
      iso: new Date().toISOString(),
      self: false,
      badge: `${a.label} ⇄ ${b.label}`,
    });

    const query = `source=${encodeURIComponent(a.code)}&target=${encodeURIComponent(b.code)}`;
    const result = await postAudio(`gpt/translate?${query}`, segment);

    if (!result || result.error) {
      pending.fail(result && result.error ? result.error : "Translation failed.");
      return;
    }
    if (!result.text && !result.heard) {
      pending.fail("Nothing recognisable in that clip.");
      return;
    }

    pending.resolve({
      who: "Interpreter",
      text: result.text,
      source: result.heard,
      iso: new Date().toISOString(),
      self: false,
      badge: `${a.label} ⇄ ${b.label}`,
    });

    if (!result.audio) return;
    // Deafen the microphone while the answer plays, or the reply is heard as a new utterance.
    if (capture) capture.setPaused(true);
    try {
      await playArrayBuffer(base64ToBytes(result.audio));
    } catch {
      /* A single undecodable buffer must not stall the session. */
    } finally {
      if (capture) capture.setPaused(false);
    }
  });

  capture = await startCapture({
    onSegment: (segment) => pipeline.push(segment),
    onLevel: (_rms, speaking) => onStatus(speaking ? "Listening…" : ""),
  });

  onNote(`Speak ${a.label} or ${b.label} — pause when you finish and the reply will play.`);

  return {
    supportsMute: true,
    async setMuted(value) {
      capture.setPaused(value);
      return value;
    },
    async stop() {
      capture.stop();
      capture = null;
      await pipeline.drain();
    },
  };
}

/* Meeting, simultaneously --------------------------------------------------- */

/** Everyone in the room streams continuously; the server translates and fans the voices out. */
export async function meetingLive(context) {
  const { speech, byCode, myCode, myName, clientId, room, voice, onNote, onStatus } = context;
  const mine = byCode.get(myCode);
  if (!mine) throw new Error("Pick a language first.");

  // Created inside the click that started the session, which is the only way audio plays on mobile.
  const audio = audioContext();
  if (!audio) throw new Error("Could not play a translation.");

  // One playback queue per speaker. Two people talking at once should sound like two people
  // talking at once, not like one voice spliced out of two.
  const players = new Map();
  const people = new Map();
  const captions = createCaptions();
  const room$ = new Meeting({ byCode, speech, room, myCode, myName, clientId, voice });

  let capture = null;
  let socket = null;
  let stopped = false;
  let voices = 0;

  function playerFor(id) {
    let player = players.get(id);
    if (!player) {
      player = new PcmPlayer(audio);
      player.onSpeakingChange = (on) => {
        voices += on ? 1 : -1;
        if (voices < 0) voices = 0;
        onStatus(voices > 0 ? "Interpreting…" : "");
      };
      players.set(id, player);
    }
    return player;
  }

  const whoIs = (event) =>
    event.clientId === clientId
      ? myName
      : (people.get(event.id) || {}).name || "Someone";

  function onEvent(event) {
    switch (event.t) {
      case "roster": {
        people.clear();
        // Rows from anyone on this socket arrive live, so the relay copy must not be played
        // again — that is what would make every live speaker double up.
        room$.live = new Set();
        for (const person of event.people || []) {
          people.set(person.id, person);
          room$.live.add(person.clientId);
        }
        room$.live.delete(clientId);
        if (event.people && event.people.length === 1) {
          onNote(`You're the only one here. Share the link and speak ${mine.label}.`);
        }
        break;
      }
      case "heard":
        // What a speaker said, in their own language — the source line under the translation.
        captions.feed(
          `live:${event.id}`,
          event.text,
          { who: whoIs(event), self: event.clientId === clientId },
          "source"
        );
        break;
      case "said":
        captions.feed(`live:${event.id}`, event.text, {
          who: whoIs(event),
          self: false,
          badge: mine.label,
        });
        break;
      case "gap":
        playerFor(event.id).gap(event.ms);
        break;
      case "error":
        onNote(event.error);
        break;
      default:
        break;
    }
  }

  const opened = await openSocket(
    "gpt/room",
    { type: "join", room, clientId, name: myName, lang: myCode },
    {
      onEvent,
      onAudio: (buffer) => {
        // <uint32 LE speaker stream id><PCM16>
        if (buffer.byteLength <= 4) return;
        playerFor(new DataView(buffer).getUint32(0, true)).enqueue(new Int16Array(buffer, 4));
      },
      onClosed: () => {
        if (!stopped) onNote("The live meeting stream ended.");
      },
    }
  );
  socket = opened.socket;

  try {
    capture = await startStreamCapture({
      onFrame: (frame) => {
        if (socket.readyState === WebSocket.OPEN) socket.send(frame);
      },
    });
  } catch (error) {
    try {
      socket.close();
    } catch {
      /* already closing */
    }
    throw error;
  }

  // The relay half still runs: it keeps this browser in the database roster, so anyone in the room
  // on Azure Speech still translates into this language, and it plays their utterances back.
  try {
    await room$.begin();
  } catch (error) {
    capture.stop();
    capture = null;
    try {
      socket.close();
    } catch {
      /* already closing */
    }
    room$.end();
    throw error;
  }

  onNote(
    "Just talk — the room hears you in their language while you're still speaking. " +
      "Use headphones so their voices aren't heard as new speech."
  );

  return {
    supportsMute: true,
    async setMuted(value) {
      if (capture) capture.setPaused(value);
      // Belt and braces: a paused capture sends nothing, but saying so stops the server
      // forwarding anything already in flight.
      if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: "mute", on: value }));
      }
      return value;
    },
    async stop() {
      stopped = true;
      if (capture) {
        capture.stop();
        capture = null;
      }
      if (socket) {
        try {
          if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "leave" }));
          socket.close();
        } catch {
          /* already closing */
        }
        socket = null;
      }
      for (const player of players.values()) player.flush();
      players.clear();
      captions.finaliseAll();
      room$.end();
    },
  };
}

/* Meeting, one utterance at a time ------------------------------------------ */

export async function meeting(context) {
  const { speech, byCode, myCode, myName, clientId, room, voice, onNote, onStatus } = context;
  const mine = byCode.get(myCode);
  if (!mine) throw new Error("Pick a language first.");

  const room$ = new Meeting({ byCode, speech, room, myCode, myName, clientId, voice });
  let capture = null;
  let muted = false;

  const pipeline = createPipeline(async (segment) => {
    const pending = ui.addPendingCaption({
      who: myName,
      text: "…",
      iso: new Date().toISOString(),
      self: true,
    });

    const query = new URLSearchParams({
      room,
      clientId,
      name: myName,
      lang: myCode,
      voiceGender: voice.gender || "",
      pitchPct: String(voice.pitchPct || 0),
    });
    const stored = await postAudio(`gpt/utterance?${query}`, segment);

    if (!stored || stored.error) {
      pending.fail(stored && stored.error ? stored.error : "Translation failed.");
      return;
    }
    room$.adoptRoster(stored.roster);

    if (stored.skipped || !stored.sourceText) {
      pending.fail("Nothing recognisable in that clip.");
      return;
    }

    room$.noteMine(stored);
    pending.resolve({
      who: myName,
      text: stored.sourceText,
      iso: stored.created_at,
      self: true,
    });
  });

  capture = await startCapture({
    onSegment: (segment) => {
      if (!muted) pipeline.push(segment);
    },
    onLevel: (_rms, speaking) => {
      if (!muted) onStatus(speaking ? "Listening…" : "");
    },
  });

  // Playback goes through the shared speaker; pause capture while it talks so the room's
  // own audio never comes back around as a new utterance.
  speech.onSpeakStart = () => capture && capture.setPaused(true);
  speech.onSpeakEnd = () => capture && !muted && capture.setPaused(false);

  try {
    await room$.begin();
  } catch (error) {
    // Capture is already live at this point, so a failing relay would otherwise leave the
    // microphone open with no handle to stop it.
    speech.onSpeakStart = null;
    speech.onSpeakEnd = null;
    if (capture) capture.stop();
    capture = null;
    room$.end();
    throw error;
  }
  onNote(`Speak ${mine.label} — pause when you finish and the room hears it in their language.`);

  return {
    supportsMute: true,
    async setMuted(value) {
      muted = value;
      if (capture) capture.setPaused(value);
      return muted;
    },
    async stop() {
      speech.onSpeakStart = null;
      speech.onSpeakEnd = null;
      if (capture) capture.stop();
      capture = null;
      await pipeline.drain();
      room$.end();
    },
  };
}
