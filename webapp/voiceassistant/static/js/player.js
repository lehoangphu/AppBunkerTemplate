/* Gap-free playback of the assistant's voice as it streams in.
 *
 * The model sends its reply as a run of small PCM16 chunks. Playing each one with a fresh
 * `start()` at "now" would leave audible seams, so instead every chunk is scheduled back-to-back on
 * a moving cursor along the AudioContext clock. When the user interrupts (`flush`), every scheduled
 * chunk is stopped at once and the cursor is reset, so the assistant goes silent the instant the
 * person starts talking — the other half of barge-in.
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
    const startAt = this.sources.size === 0 ? Math.max(now + 0.05, this.cursor) : Math.max(now, this.cursor);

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

  /** Stop everything immediately — used on barge-in when the user starts speaking. */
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
