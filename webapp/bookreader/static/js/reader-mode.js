/* Reader mode: the book, full screen, a page at a time.
 *
 * **The browser does the typesetting.** The text goes into one tall box styled as CSS multi-column
 * with a column exactly the width of the stage; the browser then flows the prose into columns, and a
 * "page" *is* a column. Turning a page is one `translateX`. Nothing measures a line, nothing counts
 * a character, and a font-size change re-paginates for free — which is the whole reason the size
 * control can be a slider rather than a rebuild.
 *
 * Three things this has to get right, all learned from how the rest of the app behaves:
 *
 * * **It shares the narrator's position.** The page you are on and the passage being read aloud are
 *   the same place in the same book, so opening reader mode lands on the current passage, turning
 *   pages moves the narrator, and narration turning a passage turns the page. Two positions would
 *   be two books.
 * * **It never scrolls the document.** The rest of the reader is deliberate about this (see
 *   `scrollWithin`), and an overlay that moves the page underneath it is worse, because you cannot
 *   see it happen.
 * * **A tap is not a swipe.** The edge zones and the swipe gesture overlap by definition, so a
 *   gesture that moved is a swipe and one that did not is a tap, and only one of them may act.
 */

const FONT_STEPS = [0.95, 1.05, 1.15, 1.3, 1.5, 1.75, 2.0];
const DEFAULT_STEP = 2;

// A drag shorter than this is a tap that wobbled, not a swipe. Fingers always move a little.
const SWIPE_MIN_PX = 40;
// A drag more vertical than horizontal is a scroll attempt, not a page turn.
const SWIPE_MAX_SLOPE = 0.8;

// Re-paginating on every resize event is wasteful and janky on a phone rotating; one settle is
// enough because column layout is recomputed by the browser either way.
const RESIZE_SETTLE_MS = 120;

export class ReaderMode {
  /**
   * @param {object} opts
   * @param {Record<string, HTMLElement>} opts.el       the overlay's elements
   * @param {() => Promise<{blocks: {idx: number, text: string}[]}>} opts.loadWindow
   *        fetches the text around the current position and returns the shared window
   * @param {() => number} opts.currentIdx  the block being narrated
   * @param {(idx: number) => void} opts.seek  move the narrator (and everything else) to a block
   * @param {(key: string, value: string) => void} opts.remember
   * @param {(key: string, fallback: string) => string} opts.recall
   * @param {(key: string, params?: object) => string} opts.tf
   */
  constructor({ el, loadWindow, currentIdx, seek, remember, recall, tf }) {
    this.el = el;
    this.loadWindow = loadWindow;
    this.currentIdx = currentIdx;
    this.seek = seek;
    this.remember = remember;
    this.recall = recall;
    this.tf = tf;

    this.open = false;
    this.page = 0;
    this.pages = 1;
    this.followed = -1;
    this.step = this.readStep();
    this.resizeTimer = null;
    this.touch = null;

    this.bind();
  }

  readStep() {
    const saved = Number(this.recall("bookreader-fontstep", String(DEFAULT_STEP)));
    return Number.isFinite(saved) ? this.clampStep(saved) : DEFAULT_STEP;
  }

  clampStep(value) {
    return Math.min(FONT_STEPS.length - 1, Math.max(0, Math.round(value)));
  }

  bind() {
    const { el } = this;

    el.rmClose.addEventListener("click", () => this.close());
    el.rmMore.addEventListener("click", () => this.togglePanel());
    el.rmPrev.addEventListener("click", () => this.turn(-1));
    el.rmNext.addEventListener("click", () => this.turn(1));
    el.rmSmaller.addEventListener("click", () => this.setStep(this.step - 1));
    el.rmLarger.addEventListener("click", () => this.setStep(this.step + 1));
    el.rmFont.addEventListener("input", () => this.setStep(Number(el.rmFont.value)));

    // The options panel is a popover over the page, so anything else that is clicked closes it —
    // including a page turn, which would otherwise leave it hanging over the text you just turned to.
    el.rm.addEventListener("click", (event) => {
      if (el.rmPanel.hidden) return;
      if (el.rmPanel.contains(event.target) || el.rmMore.contains(event.target)) return;
      this.closePanel();
    });

    // Keys, for a laptop: arrows and space page, Escape leaves. Registered on the overlay's own
    // document listener rather than the app's, and it returns early unless the overlay is open, so
    // it can never steal a key from the page behind it.
    document.addEventListener("keydown", (event) => {
      if (!this.open) return;
      if (event.key === "Escape") {
        if (!el.rmPanel.hidden) this.closePanel();
        else this.close();
        event.preventDefault();
        return;
      }
      if (event.key === "ArrowRight" || event.key === "PageDown" || event.code === "Space") {
        this.turn(1);
        event.preventDefault();
      } else if (event.key === "ArrowLeft" || event.key === "PageUp") {
        this.turn(-1);
        event.preventDefault();
      }
    });

    // Swipe. `passive: true` throughout — nothing here calls preventDefault, and saying so lets the
    // browser keep its scrolling on the compositor instead of waiting to find out.
    el.rmStage.addEventListener(
      "touchstart",
      (event) => {
        if (event.touches.length !== 1) return;
        const touch = event.touches[0];
        this.touch = { x: touch.clientX, y: touch.clientY, moved: false };
      },
      { passive: true },
    );
    el.rmStage.addEventListener(
      "touchmove",
      (event) => {
        if (!this.touch || event.touches.length !== 1) return;
        const touch = event.touches[0];
        if (Math.abs(touch.clientX - this.touch.x) > 10) this.touch.moved = true;
      },
      { passive: true },
    );
    el.rmStage.addEventListener(
      "touchend",
      (event) => {
        const start = this.touch;
        this.touch = null;
        if (!start || !start.moved) return;
        const touch = event.changedTouches[0];
        if (!touch) return;
        const dx = touch.clientX - start.x;
        const dy = touch.clientY - start.y;
        if (Math.abs(dx) < SWIPE_MIN_PX) return;
        if (Math.abs(dy) > Math.abs(dx) * SWIPE_MAX_SLOPE) return;
        // Swiping left drags the page leftwards, which reveals the page to its right — forwards.
        this.turn(dx < 0 ? 1 : -1);
      },
      { passive: true },
    );

    window.addEventListener("resize", () => {
      if (!this.open) return;
      clearTimeout(this.resizeTimer);
      // Re-derive the page from the block being read rather than keeping the page number: the
      // column count changes with the width, so page 7 of 12 is not page 7 of 20.
      this.resizeTimer = setTimeout(() => this.paginate(this.currentIdx()), RESIZE_SETTLE_MS);
    });
  }

  /* Opening and closing ----------------------------------------------------- */

  async show() {
    this.open = true;
    this.followed = -1;
    this.el.rm.hidden = false;
    // The document behind must not scroll while a full-screen overlay is up: on iOS a scroll that
    // starts on the overlay otherwise moves the page underneath and the overlay drifts with it.
    document.body.classList.add("br-rm-on");
    this.applyStep();
    await this.render();
  }

  close() {
    this.open = false;
    this.closePanel();
    this.el.rm.hidden = true;
    document.body.classList.remove("br-rm-on");
  }

  togglePanel() {
    if (this.el.rmPanel.hidden) this.openPanel();
    else this.closePanel();
  }

  openPanel() {
    this.el.rmPanel.hidden = false;
    this.el.rmMore.setAttribute("aria-expanded", "true");
  }

  closePanel() {
    this.el.rmPanel.hidden = true;
    this.el.rmMore.setAttribute("aria-expanded", "false");
  }

  /* Text -------------------------------------------------------------------- */

  /** Rebuild the flow from the shared text window and land on the current passage. */
  async render() {
    if (!this.open) return;
    const { blocks } = await this.loadWindow();
    const nodes = (blocks || []).map((block) => {
      const paragraph = document.createElement("p");
      paragraph.className = "br-rm-block";
      paragraph.dataset.idx = String(block.idx);
      paragraph.textContent = block.text;
      return paragraph;
    });
    this.el.rmFlow.replaceChildren(...nodes);
    this.paginate(this.currentIdx());
  }

  /** Recompute the column count and go to the page holding `idx`, marking it as the passage read. */
  /**
   * The width of one page.
   *
   * The flow's own content box — which is also the column width and exactly what a page turn
   * translates by. Not the stage's `clientWidth`: the stage is padded and `clientWidth` includes
   * padding, so mixing the two puts every page boundary ~45px out. Everything that converts between
   * an x-position and a page number goes through here so the three call sites cannot drift apart.
   */
  pageWidth() {
    return this.el.rmFlow.clientWidth || 1;
  }

  paginate(idx) {
    if (!this.open) return;
    const { rmFlow } = this.el;
    // `column-width` only accepts a *length* — a percentage is invalid and the declaration is thrown
    // away, which leaves one very long column and a book that is permanently "Page 1 of 1".
    const width = this.pageWidth();
    rmFlow.style.columnWidth = `${width}px`;

    for (const node of rmFlow.children) {
      node.classList.toggle("is-current", Number(node.dataset.idx) === idx);
    }

    // `scrollWidth` on a multi-column box is the full width of every column laid side by side, so
    // the page count falls straight out of it. Rounding rather than ceiling: a column gap on the
    // last page can push the measurement a fraction over a whole page.
    this.pages = Math.max(1, Math.round(rmFlow.scrollWidth / width));
    this.page = Math.min(this.pages - 1, Math.max(0, this.pageOf(idx, width)));
    this.followed = idx;
    this.applyPage();
  }

  /** Which page a block sits on, from where the browser actually put it. */
  pageOf(idx, width) {
    const node = this.el.rmFlow.querySelector(`[data-idx="${idx}"]`);
    if (!node) return this.page;
    // offsetLeft is relative to the offset parent, and the flow's own left edge moves as pages turn,
    // so the current translation has to be added back before dividing.
    const left = node.offsetLeft;
    return Math.floor((left + width / 2) / width);
  }

  applyPage() {
    const { rmFlow, rmPrev, rmNext, rmBarFill, rmPage } = this.el;
    rmFlow.style.transform = `translateX(-${this.page * 100}%)`;
    rmPrev.disabled = this.page <= 0;
    rmNext.disabled = this.page >= this.pages - 1;
    rmBarFill.style.width = `${((this.page + 1) / this.pages) * 100}%`;
    rmPage.textContent = this.tf("rm.page", { page: this.page + 1, pages: this.pages });
  }

  /** Turn one page. At either end of the loaded text, move the narrator instead and reflow. */
  turn(direction) {
    if (!this.open) return;
    this.closePanel();
    const next = this.page + direction;

    if (next >= 0 && next < this.pages) {
      this.page = next;
      this.applyPage();
      // Reading is what decides where narration continues from, so the first passage now visible
      // becomes the position. Without this, turning ten pages and pressing play would restart the
      // book ten pages back. `followed` is set first so the narrator's answering callback does not
      // re-paginate the page we have just turned to.
      const idx = this.firstVisibleIdx();
      if (idx !== null && idx !== this.currentIdx()) {
        this.followed = idx;
        this.seek(idx);
      }
      return;
    }

    // Off the end of the window: step the narrator, which refetches, and rebuild.
    const idx = this.currentIdx() + direction;
    if (idx < 0) return;
    this.seek(idx);
  }

  /** The first block whose text begins on the current page. */
  firstVisibleIdx() {
    const width = this.pageWidth();
    const from = this.page * width;
    const to = from + width;
    for (const node of this.el.rmFlow.children) {
      const left = node.offsetLeft;
      if (left + node.offsetWidth > from && left < to) return Number(node.dataset.idx);
    }
    return null;
  }

  /** Follow the narrator: turn to whichever page now holds the block being read. */
  follow(idx) {
    if (!this.open) return;
    // The player ticks several times a second and re-pagination measures layout, so doing this on
    // every tick would spend the whole frame budget confirming nothing had changed.
    if (idx === this.followed) return;
    this.followed = idx;
    const node = this.el.rmFlow.querySelector(`[data-idx="${idx}"]`);
    if (!node) {
      this.render();
      return;
    }
    this.paginate(idx);
  }

  /* Text size --------------------------------------------------------------- */

  setStep(value) {
    const step = this.clampStep(value);
    if (step === this.step) return;
    this.step = step;
    this.remember("bookreader-fontstep", String(step));
    this.applyStep();
    // The font size changes how much fits on a page, so the page the reader was on no longer means
    // anything — re-derive it from the passage, which does.
    this.paginate(this.currentIdx());
  }

  applyStep() {
    const { rm, rmFont, rmSmaller, rmLarger } = this.el;
    rm.style.setProperty("--br-rm-scale", String(FONT_STEPS[this.step]));
    rmFont.value = String(this.step);
    rmSmaller.disabled = this.step <= 0;
    rmLarger.disabled = this.step >= FONT_STEPS.length - 1;
  }
}

export const FONT_STEP_COUNT = FONT_STEPS.length;
