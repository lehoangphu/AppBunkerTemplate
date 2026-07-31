/* Continuous microphone streaming for simultaneous translation.
 *
 * The one-shot capture in `capture.js` cuts the microphone into whole utterances, which is exactly
 * what makes the translation wait for you to stop talking. This streams instead: every frame goes
 * up the socket as it is produced, and the model decides where the sentences are — that is what
 * lets the translation start while the person is still speaking.
 *
 * The AudioContext is pinned to 24 kHz so frames arrive at the rate the model wants and no
 * per-frame resampling is needed. Browser echo cancellation is requested because the translation
 * plays out of the same speakers the microphone is listening to, and without it the model would
 * hear its own voice and start translating that.
 */

const TARGET_RATE = 24000;

/**
 * Start streaming. Calls `onFrame(ArrayBuffer)` with each PCM16 frame and `onLevel(rms)` for the UI.
 * Returns a handle with `setPaused()` and `stop()`.
 */
export async function startStreamCapture({ onFrame, onLevel }) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });

  let context = null;
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    context = new Ctx({ sampleRate: TARGET_RATE });
    await context.audioWorklet.addModule(new URL("./pcm-worklet.js", import.meta.url));
    return wire({ stream, context, onFrame, onLevel });
  } catch (error) {
    // Loading the worklet is a network fetch and can throw. Without this the microphone stays open
    // with no handle to close it and the tab's recording light never goes out.
    for (const track of stream.getTracks()) track.stop();
    if (context) {
      try {
        await context.close();
      } catch {
        /* already closing */
      }
    }
    throw error;
  }
}

function wire({ stream, context, onFrame, onLevel }) {
  const source = context.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(context, "pcm-collector");
  // A worklet only runs while connected to the destination, but routing the microphone to the
  // speakers would howl — so the graph terminates in a muted gain node.
  const silence = context.createGain();
  silence.gain.value = 0;
  source.connect(node);
  node.connect(silence);
  silence.connect(context.destination);

  const resampling = context.sampleRate !== TARGET_RATE; // browser ignored the rate hint
  let paused = false;
  let stopped = false;

  node.port.onmessage = (event) => {
    if (stopped) return;
    const { rms, frame } = event.data;
    if (onLevel) onLevel(rms);
    if (paused) return;

    const samples = resampling ? downsample(frame, context.sampleRate, TARGET_RATE) : frame;
    const pcm = new Int16Array(samples.length);
    for (let i = 0; i < samples.length; i += 1) {
      const value = Math.max(-1, Math.min(1, samples[i]));
      pcm[i] = value < 0 ? value * 0x8000 : value * 0x7fff;
    }
    onFrame(pcm.buffer);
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

/* Linear-interpolation downsample, only used when the browser refused a 24 kHz context. */
function downsample(frame, from, to) {
  const ratio = from / to;
  const outLength = Math.max(1, Math.round(frame.length / ratio));
  const out = new Float32Array(outLength);
  for (let i = 0; i < outLength; i += 1) {
    const pos = i * ratio;
    const low = Math.floor(pos);
    const high = Math.min(low + 1, frame.length - 1);
    const t = pos - low;
    out[i] = frame[low] * (1 - t) + frame[high] * t;
  }
  return out;
}
