/* Narration playback.
 *
 * A book is a list of blocks, and each block is one MP3 fetched from the server. The player walks
 * them in order, so "jump forward" and "jump back" are just moves of the block cursor, and the
 * saved position is a block index.
 *
 * Two details matter more than they look:
 *
 * * **One <audio> element for the whole session.** Swapping `src` on a single element keeps the
 *   user activation that the first Play click granted, so chaining to the next block never trips
 *   the browser's autoplay block. Creating a fresh element per block would break after block one.
 * * **The next block is prefetched while the current one plays.** That covers the 2–4s the server
 *   needs to synthesize a block it has not seen before, which is the difference between seamless
 *   narration and a gap at every boundary. It also warms the server's shared cache for whoever
 *   reads the book next.
 */

const PREFETCH_AHEAD = 1;

export class Narrator {
  constructor({ base, onBlock, onState, onTick }) {
    this.base = base;
    this.onBlock = onBlock || (() => {});
    this.onState = onState || (() => {});
    this.onTick = onTick || (() => {});

    this.audio = new Audio();
    this.audio.preload = "auto";

    this.bookId = null;
    this.blockCount = 0;
    this.idx = 0;
    this.voice = "";
    this.speed = 1;
    this.wantsPlay = false;
    this.prefetched = new Set();

    this.audio.addEventListener("ended", () => this._advance());
    this.audio.addEventListener("playing", () => {
      this.onState("playing");
      this._prefetch();
    });
    this.audio.addEventListener("waiting", () => this.onState("loading"));
    this.audio.addEventListener("pause", () => {
      if (this.wantsPlay) return; // a stall, not a user pause
      this.onState("paused");
    });
    this.audio.addEventListener("timeupdate", () => {
      this.onTick(this.audio.currentTime, this.audio.duration || 0);
    });
    this.audio.addEventListener("error", () => {
      if (!this.bookId) return;
      this.wantsPlay = false;
      this.onState("error", "That passage could not be narrated. Try again, or skip it.");
    });
  }

  load({ bookId, blockCount, idx = 0, voice }) {
    this.stop();
    this.bookId = bookId;
    this.blockCount = Math.max(0, blockCount);
    this.voice = voice || this.voice;
    this.prefetched.clear();
    this.idx = this._clamp(idx);
    this.onBlock(this.idx, false);
  }

  url(idx) {
    const voice = encodeURIComponent(this.voice || "");
    return `${this.base}/books/${this.bookId}/audio/${idx}?voice=${voice}`;
  }

  _clamp(idx) {
    if (!this.blockCount) return 0;
    return Math.max(0, Math.min(this.blockCount - 1, idx));
  }

  get atEnd() {
    return this.blockCount > 0 && this.idx >= this.blockCount - 1;
  }

  get playing() {
    return this.wantsPlay && !this.audio.paused;
  }

  async play() {
    if (!this.bookId || !this.blockCount) return;
    this.wantsPlay = true;
    if (!this.audio.src) this._loadCurrent();
    this.onState("loading");
    try {
      await this.audio.play();
    } catch (error) {
      this.wantsPlay = false;
      // A rejected play() is nearly always the autoplay policy, which only a click can clear.
      this.onState("error", "Playback was blocked. Press Play again.");
    }
  }

  pause() {
    this.wantsPlay = false;
    this.audio.pause();
    this.onState("paused");
  }

  toggle() {
    return this.playing ? this.pause() : this.play();
  }

  stop() {
    this.wantsPlay = false;
    this.audio.pause();
    this.audio.removeAttribute("src");
    this.audio.load();
  }

  /** Move the cursor by `delta` blocks and keep playing if we were. */
  nudge(delta) {
    this.seek(this.idx + delta);
  }

  seek(idx) {
    if (!this.bookId || !this.blockCount) return;
    const next = this._clamp(idx);
    const same = next === this.idx;
    this.idx = next;
    // Re-seeking the current block restarts it, which is what "back" means when you are 30s in.
    if (same) this.audio.currentTime = 0;
    this._loadCurrent();
    this.onBlock(this.idx, true);
    if (this.wantsPlay) this.play();
  }

  setVoice(voice) {
    if (!voice || voice === this.voice) return;
    this.voice = voice;
    this.prefetched.clear();
    if (!this.bookId) return;
    const resume = this.wantsPlay;
    this._loadCurrent();
    if (resume) this.play();
  }

  setSpeed(speed) {
    // Speed is the browser's own time-stretch, not a property of the recording — so one cached
    // narration serves every listener at whatever speed they like. It has to be set on
    // defaultPlaybackRate as well: the media element's load algorithm resets playbackRate to
    // defaultPlaybackRate every time, so without this the speed would reset at each block.
    this.speed = speed;
    this.audio.defaultPlaybackRate = speed;
    this.audio.playbackRate = speed;
  }

  _loadCurrent() {
    this.audio.src = this.url(this.idx);
    this.audio.defaultPlaybackRate = this.speed;
    this.audio.load();
    // After load(), never before — load() overwrites playbackRate with defaultPlaybackRate.
    this.audio.playbackRate = this.speed;
  }

  _advance() {
    if (this.atEnd) {
      this.wantsPlay = false;
      this.onState("finished");
      return;
    }
    this.idx += 1;
    this._loadCurrent();
    this.onBlock(this.idx, true);
    if (this.wantsPlay) this.play();
  }

  _prefetch() {
    for (let ahead = 1; ahead <= PREFETCH_AHEAD; ahead += 1) {
      const next = this.idx + ahead;
      if (next >= this.blockCount) return;
      const url = this.url(next);
      if (this.prefetched.has(url)) continue;
      this.prefetched.add(url);
      // Fire and forget: this warms both the server's shared audio cache and the browser's HTTP
      // cache, so the <audio> element finds it ready. A failure here is silent by design — the
      // real request will surface the error properly.
      fetch(url).catch(() => this.prefetched.delete(url));
    }
  }
}
