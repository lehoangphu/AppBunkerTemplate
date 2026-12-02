/* Gap-free playback of the answer as it streams in.
 *
 * The model sends its reply as a run of small PCM16 chunks. Playing each one with a fresh `start()`
 * at "now" would leave audible seams, so every chunk is scheduled back-to-back on a moving cursor
 * along the AudioContext clock instead. When the listener interrupts (`flush`), every scheduled
 * chunk is stopped at once and the cursor is reset, so the answer goes silent the instant they start
 * talking. Presentation1 also flushes on gate closure and mode/microphone changes;
 * without this flush already-buffered speech could outlive its authorization.
 *
 * Distinct from `player.js`, which plays whole narration blocks as MP3s through an <audio> element.
 * That is a file player; this is a live stream.
 */

const RATE = 24000;

export class PcmPlayer {
  constructor(context) {
    this.context = context;
    this.cursor = 0; // AudioContext time the next chunk should start at
    this.sources = new Set();
    this.onSpeakingChange = null; // (speaking: boolean) => void
  }

  /** Schedule one chunk of PCM16 samples (an Int16Array) after whatever is already queued. */
  enqueue(int16) {
    if (!this.context || !int16 || !int16.length) return;
    // A context can be suspended out from under a live conversation — a locked screen, a
    // backgrounded tab. Its clock stops, so anything scheduled would never be heard.
    if (this.context.state === "suspended") this.context.resume();

    const samples = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i += 1) samples[i] = int16[i] / 0x8000;

    const buffer = this.context.createBuffer(1, samples.length, RATE);
    buffer.copyToChannel(samples, 0);

    const source = this.context.createBufferSource();
    source.buffer = buffer;
    source.connect(this.context.destination);

    const now = this.context.currentTime;
    // A little lead time on the very first chunk absorbs network jitter without an audible gap.
    const startAt =
      this.sources.size === 0 ? Math.max(now + 0.05, this.cursor) : Math.max(now, this.cursor);

    const wasSilent = this.sources.size === 0;
    source.start(startAt);
    this.cursor = startAt + buffer.duration;
    this.sources.add(source);
    if (wasSilent && this.onSpeakingChange) this.onSpeakingChange(true);

    source.onended = () => {
      this.sources.delete(source);
      if (this.sources.size === 0) {
        this.cursor = 0;
        if (this.onSpeakingChange) this.onSpeakingChange(false);
      }
    };
    return Math.max(0, startAt - now) * 1000;
  }

  /** Stop everything immediately — used on barge-in when the listener starts speaking. */
  flush() {
    const had = this.sources.size > 0;
    for (const source of this.sources) {
      try {
        source.onended = null;
        source.stop();
      } catch {
        /* already stopped */
      }
    }
    this.sources.clear();
    this.cursor = 0;
    if (had && this.onSpeakingChange) this.onSpeakingChange(false);
  }

  get speaking() {
    return this.sources.size > 0;
  }
}

/** Decode a base64 PCM16 payload from the socket into an Int16Array. */
export function decodePcm(b64) {
  const binary = atob(b64 || "");
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  // The byte length can be odd if a frame was truncated in transit; drop the stray byte rather than
  // letting the Int16Array constructor throw and kill the whole reply.
  const usable = bytes.byteLength - (bytes.byteLength % 2);
  return new Int16Array(bytes.buffer, 0, usable / 2);
}
