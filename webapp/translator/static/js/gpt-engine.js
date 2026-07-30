/* The GPT realtime engine.
 *
 * Azure only accepts the real subscription key on its realtime socket, and that key must never
 * reach a browser, so the model call happens on our server. The browser's job is to cut the
 * microphone into whole utterances and post them.
 *
 * In person   the model hears either language and speaks the other, in its own voice.
 * Meeting     the model translates into every language in the room; the relay carries the text
 *             and each listener reads it aloud with an Azure neural voice.
 */

import { startCapture } from "./capture.js";
import { Meeting } from "./meeting.js";
import { base64ToBytes, playArrayBuffer, postAudio } from "./shared.js";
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

/* In person ---------------------------------------------------------------- */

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

/* Meeting ------------------------------------------------------------------ */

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
