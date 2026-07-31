/* Guessing whether the microphone sounds male or female, so the synthesised voice roughly
 * matches the person speaking.
 *
 * This is a convenience, never a gate: if the estimate is unclear the language default stands.
 */

const SAMPLE_INTERVAL_MS = 80;
const SAMPLE_FRAMES = 25;
const MIN_VOICED = 5;
const MALE_MAX_HZ = 165;
const PITCH_CLAMP = 15;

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

export const DEFAULT_VOICE = { gender: "female", pitchPct: 0 };

/**
 * Listen briefly on a throwaway stream and resolve with a voice descriptor, or null when the
 * sample was inconclusive. `isCurrent()` lets a newer request cancel this one mid-flight.
 */
export async function detectVoice(isCurrent) {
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

    for (let i = 0; i < SAMPLE_FRAMES; i += 1) {
      if (!isCurrent()) return null;
      analyser.getFloatTimeDomainData(frame);
      const f0 = estimateF0(frame, context.sampleRate);
      if (f0 > 0) voiced.push(f0);
      await new Promise((resolve) => setTimeout(resolve, SAMPLE_INTERVAL_MS));
    }

    if (!isCurrent() || voiced.length < MIN_VOICED) return null;

    const centre = median(voiced);
    const gender = centre < MALE_MAX_HZ ? "male" : "female";
    const reference = gender === "male" ? 120 : 210;
    const pitch = Math.round(((centre - reference) / reference) * 100);

    return { gender, pitchPct: Math.max(-PITCH_CLAMP, Math.min(PITCH_CLAMP, pitch)) };
  } catch {
    return null;
  } finally {
    if (stream) stream.getTracks().forEach((track) => track.stop());
    if (context) await context.close().catch(() => {});
  }
}
