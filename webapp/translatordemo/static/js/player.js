/* Gap-free playback of a translation as it streams in.
 *
 * The model sends its voice as a run of small PCM16 chunks. Playing each with a fresh `start()` at
 * "now" would leave audible seams, so every chunk is scheduled back-to-back along a moving cursor
 * on the AudioContext clock.
 *
 * The server strips the silence between phrases — most of a translation session is silence — and
 * sends a `gap` in its place, which advances the cursor without any bytes. That keeps the interpreter
 * breathing where the speaker did, without paying to transmit the pause or replaying the long dead
 * stretches while the other person is talking.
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
  }

  /** Leave a pause of `ms` before the next chunk, standing in for silence nobody had to send. */
  gap(ms) {
    // With nothing queued the cursor is already behind the clock, so a pause here would only add
    // latency to the next word.
    if (!this.context || this.sources.size === 0 || !(ms > 0)) return;
    this.cursor = Math.max(this.cursor, this.context.currentTime) + ms / 1000;
  }

  /** Stop everything immediately. */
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
