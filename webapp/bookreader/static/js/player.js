/* Narration playback.
 *
 * A book is a list of blocks, and each block is one MP3 fetched from the server. The player walks
 * them in order, so "jump forward" and "jump back" are just moves of the block cursor, and the
 * saved position is a block index.
 *
 * Three details matter more than they look:
 *
 * * **One <audio> element for the whole session.** Swapping `src` on a single element keeps the
 *   user activation that the first Play click granted, so chaining to the next block never trips
 *   the browser's autoplay block. Creating a fresh element per block would break after block one.
 * * **The next block is prefetched while the current one plays.** That covers the 2–4s the server
 *   needs to synthesize a block it has not seen before, which is the difference between seamless
 *   narration and a gap at every boundary. It also warms the server's shared cache for whoever
 *   reads the book next.
 * * **A position inside a block is a fraction, not a number of seconds.** A block's length is not
 *   known until the browser has its metadata, so "start at this sentence" is held as a fraction and
 *   landed on `loadedmetadata`. `fraction` answers with that pending value rather than the
 *   element's honest but useless "0 seconds of NaN" — and it keeps answering with it until the
 *   element's own clock reaches it, because assigning `currentTime` only *starts* a seek.
 */

const PREFETCH_AHEAD = 1;

// A seek into a sentence lands this far past its start. See `_applyPending`.
const SEEK_NUDGE_SECONDS = 0.05;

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
    // Where in the block we have been asked to start, 0..1, held until the element's clock is
    // actually there. A sentence's position is a *fraction* of the recording and nothing else — the
    // seconds it maps to are unknowable until `loadedmetadata`.
    this.pendingFraction = null;

    this.audio.addEventListener("ended", () => this._advance());
    this.audio.addEventListener("loadedmetadata", () => this._applyPending());
    this.audio.addEventListener("seeked", () => this._confirmPending());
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
      this._confirmPending();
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
    this.pendingFraction = null;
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

  /**
   * How far through the current block the voice is, 0..1.
   *
   * A pending seek wins over the clock, because the element's `currentTime` is not to be believed
   * until it has actually arrived: between `seek` and `loadedmetadata` it honestly reports "0
   * seconds of an unknown duration", and after `_applyPending` assigns a time it goes on reporting
   * the position it left until the media has the bytes for the new one. Anything reading this to
   * decide which sentence is being read would answer "the first one" and yank the page back to it.
   */
  get fraction() {
    if (this.pendingFraction !== null) return this.pendingFraction;
    const total = this.audio.duration;
    return Number.isFinite(total) && total > 0 ? this.audio.currentTime / total : 0;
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

  /**
   * Move to a block, optionally starting `at` a fraction of the way into it.
   *
   * @param {number} idx
   * @param {number} at  0..1; where a sentence begins, when reading has moved inside a passage
   */
  seek(idx, at = 0) {
    if (!this.bookId || !this.blockCount) return;
    const next = this._clamp(idx);
    const same = next === this.idx;
    this.idx = next;
    this.pendingFraction = at > 0 ? at : null;
    // Re-seeking the current block restarts it, which is what "back" means when you are 30s in.
    if (same) this.audio.currentTime = 0;
    this._loadCurrent();
    this.onBlock(this.idx, true);
    if (this.wantsPlay) this.play();
  }

  /**
   * Move *within* the block being narrated, without reloading it.
   *
   * Turning a page inside a long passage lands here. Going through `seek` would work but resets
   * `src`, which drops the buffered audio and restarts the download for a move of a few seconds.
   */
  seekFraction(at) {
    if (!this.bookId || !this.blockCount) return;
    this.pendingFraction = Math.max(0, Math.min(1, at || 0));
    this._applyPending();
  }

  /** Land a pending fraction once the browser knows how long the block is. */
  _applyPending() {
    if (this.pendingFraction === null) return;
    const total = this.audio.duration;
    if (!Number.isFinite(total) || total <= 0) return;
    const at = this.pendingFraction;
    if (at <= 0) {
      this.pendingFraction = null;
      return;
    }
    // Nudged past the boundary on purpose. `currentTime` is quantised by the media engine, so
    // landing exactly on a sentence start can read back a hair *before* it — which says the previous
    // sentence is being read, and in reader mode turns the page straight back where it came from.
    this.audio.currentTime = Math.min(total - SEEK_NUDGE_SECONDS, at * total + SEEK_NUDGE_SECONDS);
  }

  /**
   * Let go of a pending position once the element's own clock has reached it.
   *
   * Assigning `currentTime` only *starts* a seek. Until the media has the bytes for that offset the
   * getter keeps answering with the position it left — measured at `currentTime` 0 of a 42s block a
   * whole tick after the assignment — so clearing the pending value in `_applyPending` published a
   * position the voice was not at. In reader mode that reads as "the first sentence again", and
   * `follow` turns the page straight back to where the reader had just turned from: five taps on
   * Next left the book on page 1.
   *
   * The test is the clock reaching the target, not the seek merely *ending*, so a `seeked` left over
   * from the block before — or a seek the browser clamped because that part of the recording is not
   * buffered — cannot clear it either. A position that never arrives simply keeps the reader on the
   * sentence they asked for, and narration catching up to it clears it in passing.
   */
  _confirmPending() {
    if (this.pendingFraction === null) return;
    const total = this.audio.duration;
    if (!Number.isFinite(total) || total <= 0) return;
    if (this.audio.currentTime / total >= this.pendingFraction) this.pendingFraction = null;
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
    this.pendingFraction = null;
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
