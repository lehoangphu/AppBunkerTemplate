/* Microphone capture for discussion mode.
 *
 * The realtime model wants whole utterances as raw 24 kHz PCM, so this cuts the stream at natural
 * pauses and hands back one clip at a time. Hands-free on purpose: you are listening to a book,
 * quite possibly while doing something else, so holding a button to talk would be the wrong shape.
 *
 * The threshold adapts to the room. A fixed one either clips quiet speakers in a silent room or
 * triggers constantly in a noisy one, and neither is recoverable from the UI.
 */

const TARGET_RATE = 24000;

const FLOOR_START = 0.02;
const FLOOR_STOP = 0.012;
const START_OVER_NOISE = 4;
const STOP_OVER_NOISE = 2.5;

const PREROLL_FRAMES = 6; // ~250 ms, so the first syllable is never clipped
// A little longer than a chat assistant would use: a question about a book tends to be a wandering
// sentence with a thinking pause in the middle, and cutting on the pause would send half of it.
const HANG_MS = 900;
const MIN_SEGMENT_MS = 400;
// Below the server's 30s ceiling, so a long question is cut here with the front intact rather than
// rejected there in full.
const MAX_SEGMENT_MS = 20000;

async function toPcm24k(frames, sourceRate) {
  const length = frames.reduce((total, frame) => total + frame.length, 0);
  const merged = new Float32Array(length);
  let offset = 0;
  for (const frame of frames) {
    merged.set(frame, offset);
    offset += frame.length;
  }

  let samples = merged;
  if (sourceRate !== TARGET_RATE) {
    const outLength = Math.max(1, Math.round((length * TARGET_RATE) / sourceRate));
    const offline = new OfflineAudioContext(1, outLength, TARGET_RATE);
    const buffer = offline.createBuffer(1, length, sourceRate);
    buffer.copyToChannel(merged, 0);
    const source = offline.createBufferSource();
    source.buffer = buffer;
    source.connect(offline.destination);
    source.start();
    samples = (await offline.startRendering()).getChannelData(0);
  }

  const pcm = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i += 1) {
    const value = Math.max(-1, Math.min(1, samples[i]));
    pcm[i] = value < 0 ? value * 0x8000 : value * 0x7fff;
  }
  return pcm.buffer;
}

/**
 * Start listening. Calls `onSegment(ArrayBuffer)` with 24 kHz mono PCM16 once per utterance.
 * Returns a handle with `stop()` and `setPaused()`.
 */
export async function startCapture({ onSegment, onLevel }) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });

  let context = null;
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    context = new Ctx();
    await context.audioWorklet.addModule(new URL("./pcm-worklet.js", import.meta.url));
    return await wireCapture({ stream, context, onSegment, onLevel });
  } catch (error) {
    // Everything above can throw — loading the worklet is a network fetch. Without this the
    // microphone stays open with no handle to close it, the tab keeps its recording light on,
    // and each retry strands another AudioContext until the browser refuses to make more.
    for (const track of stream.getTracks()) track.stop();
    if (context) {
      try {
        await context.close();
      } catch {
        /* Already closing. */
      }
    }
    throw error;
  }
}

async function wireCapture({ stream, context, onSegment, onLevel }) {
  const source = context.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(context, "pcm-collector");
  // A worklet only runs while it is connected to the destination, but routing the microphone
  // to the speakers would howl — so the graph terminates in a muted gain node.
  const silence = context.createGain();
  silence.gain.value = 0;
  source.connect(node);
  node.connect(silence);
  silence.connect(context.destination);

  const frameMs = (2048 / context.sampleRate) * 1000;
  let preroll = [];
  let frames = [];
  let speaking = false;
  let quietMs = 0;
  let noise = null;
  let paused = false;
  let stopped = false;

  const emit = async () => {
    const collected = frames;
    frames = [];
    speaking = false;
    quietMs = 0;
    if (collected.length * frameMs < MIN_SEGMENT_MS) return;
    try {
      const pcm = await toPcm24k(collected, context.sampleRate);
      if (!stopped) onSegment(pcm);
    } catch {
      /* One unconvertible clip must not end the session. */
    }
  };

  node.port.onmessage = (event) => {
    if (stopped) return;
    const { rms, frame } = event.data;

    if (paused) {
      preroll = [];
      frames = [];
      speaking = false;
      quietMs = 0;
      return;
    }

    // Falls to a quiet room quickly, rises to a noisy one slowly, so a passing truck does not
    // permanently deafen the detector.
    noise = noise === null ? rms : Math.min(rms, noise * 1.02 + 0.0005);
    const startAt = Math.max(FLOOR_START, noise * START_OVER_NOISE);
    const stopAt = Math.max(FLOOR_STOP, noise * STOP_OVER_NOISE);

    if (onLevel) onLevel(rms, speaking);

    if (!speaking) {
      preroll.push(frame);
      if (preroll.length > PREROLL_FRAMES) preroll.shift();
      if (rms >= startAt) {
        frames = preroll;
        preroll = [];
        speaking = true;
        quietMs = 0;
      }
      return;
    }

    frames.push(frame);
    quietMs = rms < stopAt ? quietMs + frameMs : 0;
    if (quietMs >= HANG_MS || frames.length * frameMs >= MAX_SEGMENT_MS) emit();
  };

  return {
    setPaused(value) {
      paused = Boolean(value);
    },
    stop() {
      stopped = true;
      try {
        node.port.onmessage = null;
        node.disconnect();
        source.disconnect();
        silence.disconnect();
      } catch {
        /* already torn down */
      }
      stream.getTracks().forEach((track) => track.stop());
      context.close().catch(() => {});
    },
  };
}
