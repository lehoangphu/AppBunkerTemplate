/* Continuous microphone streaming for full-duplex discussion.
 *
 * The one-shot capture in `capture.js` cut the microphone into whole utterances: hold, speak,
 * release, wait. This streams the microphone without pause instead, because turn-taking and
 * interruption are handled by GPT-Live — the mic must keep flowing even while the
 * answer is being spoken, and that is exactly what lets the listener cut in mid-sentence.
 *
 * The AudioContext is pinned to 24 kHz so the worklet's frames arrive at the rate the model wants;
 * each frame is converted to PCM16 and handed to `onFrame` for the socket. Browser echo cancellation
 * is requested so the reply, coming out of the speakers, does not feed straight back into the model
 * as if the listener were talking — without it the model interrupts itself continuously.
 */

const TARGET_RATE = 24000;

/**
 * Start streaming. Calls `onFrame(ArrayBuffer)` with each PCM16 frame and `onLevel(rms)` for the UI.
 * Returns a handle with `stop()`.
 */
export async function startStreamCapture({ onFrame, onLevel, signal }) {
  if (navigator.audioSession) navigator.audioSession.type = "auto";
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });

  let context = null;
  // Abort must release hardware even if resume() or addModule() never settles.
  const cancel = () => {
    stream.getTracks().forEach(track => track.stop());
    if (context) context.close().catch(() => {});
  };
  signal?.addEventListener("abort", cancel, { once: true });
  try {
    if (signal?.aborted) throw new DOMException("Microphone start cancelled", "AbortError");
    const Ctx = window.AudioContext || window.webkitAudioContext;
    // Ask for 24 kHz so no per-frame resampling is needed. Browsers that honour this hand the
    // worklet frames already at the model's rate.
    context = new Ctx({ sampleRate: TARGET_RATE });
    // Permission prompts can leave a newly created iOS capture context suspended.
    await context.resume();
    if (signal?.aborted) throw new DOMException("Microphone start cancelled", "AbortError");
    await context.audioWorklet.addModule(new URL("./pcm-worklet.js", import.meta.url));
    if (signal?.aborted) throw new DOMException("Microphone start cancelled", "AbortError");
    const handle = wire({ stream, context, onFrame, onLevel });
    return { ...handle, stop() { signal?.removeEventListener("abort", cancel); handle.stop(); } };
  } catch (error) {
    // Resuming audio or loading the worklet can throw; without this the mic would stay open
    // with no handle to close it and the tab's recording light would never go out.
    signal?.removeEventListener("abort", cancel);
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
  // A worklet only runs while connected to the destination, but routing the mic to the speakers
  // would howl — so the graph terminates in a muted gain node.
  const silence = context.createGain();
  silence.gain.value = 0;
  source.connect(node);
  node.connect(silence);
  silence.connect(context.destination);

  const resampling = context.sampleRate !== TARGET_RATE; // browser ignored the rate hint

  node.port.onmessage = (event) => {
    const { rms, frame } = event.data;
    if (onLevel) onLevel(rms);

    const samples = resampling ? downsample(frame, context.sampleRate, TARGET_RATE) : frame;
    const pcm = new Int16Array(samples.length);
    for (let i = 0; i < samples.length; i += 1) {
      const value = Math.max(-1, Math.min(1, samples[i]));
      pcm[i] = value < 0 ? value * 0x8000 : value * 0x7fff;
    }
    onFrame(pcm.buffer);
  };

  return {
    context,
    stream,
    mute(value) { stream.getAudioTracks().forEach(track => { track.enabled = !value; }); },
    stop() {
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
