/* Book Reader front end: the library, the player and discussion mode.
 *
 * A book belongs to whoever uploaded it and is private until they publish it, so the library has two
 * shelves: your books, and everyone else's public ones. One visibility control serves both the
 * library card and the reader header, so the two can never offer different choices. Progress and
 * discussion are keyed on a random listener id kept in localStorage rather than on the account, so a
 * saved position survives signing out — and where the site has no sign-in configured at all, there
 * is one undivided library and the page says so.
 *
 * Every card carries the bar for how far through that book you are. It comes down with the library
 * in one request rather than being fetched per book, and a book you have never opened carries no
 * position at all, so it draws nothing rather than an honest-looking 0%.
 *
 * Discussion mode and narration are mutually exclusive by design — the microphone is open the whole
 * time you are discussing, so the book must not be playing into it. Turning discussion on pauses
 * narration and remembers whether it was playing; turning it off resumes exactly where it stopped.
 * That exclusivity is also what lets the server pin the book excerpt at session start: the position
 * cannot move while the socket is open.
 *
 * The interface is bilingual (English and Vietnamese). Every visible string comes from `i18n.js`,
 * either filled into a `data-i18n` node or built through `t`/`tf` — so switching language is
 * re-applying the static text and redrawing whatever was generated, with no reload and no round
 * trip. A book's own title, author and text are never touched: they belong to the book.
 */

import { PcmPlayer, decodePcm } from "./pcm-player.js";
import { Narrator } from "./player.js";
import { startStreamCapture } from "./stream-capture.js";
import { ReaderMode } from "./reader-mode.js";
import { fill, mark, measure, sentenceAt, startOf } from "./sentences.js";
import { applyStatic, countLabel, getLang, setLang, t, tf } from "./i18n.js";

const BASE = "/bookreader";
const LISTENER_KEY = "bookreader-listener";
const VOICE_KEY = "bookreader-voice";
const SPEED_KEY = "bookreader-speed";

// How much text to keep on screen around the current block, and how close to the edge of that
// window the cursor may get before the next window is fetched.
const TEXT_WINDOW = 30;
const TEXT_MARGIN = 4;

// A chapter jump lands on the chapter *before* this many passages back, so tapping ⏮ a moment into
// a chapter restarts it rather than skipping to the previous one — the same rule a CD player uses.
const CHAPTER_RESTART_SLACK = 2;

// Past this many chapters, scanning the list beats reading it, so the contents panel grows a filter.
const TOC_FILTER_FROM = 12;

const $ = (id) => document.getElementById(id);

const el = {
  heroRow: $("br-hero-row"),
  lede: $("br-lede"),
  library: $("br-library"),
  upload: $("br-upload"),
  drop: $("br-drop"),
  file: $("br-file"),
  uploadStatus: $("br-upload-status"),
  shelf: $("br-shelf"),
  shelfEmpty: $("br-shelf-empty"),
  count: $("br-count"),
  mine: $("br-mine"),
  mineEmpty: $("br-mine-empty"),
  mineCount: $("br-mine-count"),
  mineGroup: $("br-mine-group"),
  publicGroup: $("br-public-group"),
  publicHeading: $("br-public-heading"),
  signIn: $("br-signin"),
  signInLink: $("br-signin-link"),

  reader: $("br-reader"),
  back: $("br-back"),
  title: $("br-title"),
  titleDisplay: $("br-title-display"),
  titleEditButton: $("br-title-edit-button"),
  titleForm: $("br-title-form"),
  titleInput: $("br-title-input"),
  titleSave: $("br-title-save"),
  titleCancel: $("br-title-cancel"),
  titleError: $("br-title-error"),
  readerShare: $("br-reader-share"),
  author: $("br-author"),
  readerVis: $("br-reader-vis"),
  barFill: $("br-bar-fill"),
  position: $("br-position"),
  status: $("br-status"),
  prev: $("br-prev"),
  next: $("br-next"),
  back30: $("br-back30"),
  fwd30: $("br-fwd30"),
  play: $("br-play"),
  voice: $("br-voice"),
  speed: $("br-speed"),
  speedValue: $("br-speed-value"),
  contents: $("br-contents"),
  discuss: $("br-discuss"),
  note: $("br-note"),
  text: $("br-text"),
  expand: $("br-expand"),

  uilang: $("br-uilang"),

  shareOverlay: $("br-share-overlay"),
  shareClose: $("br-share-close"),
  shareTitle: $("br-share-title"),
  shareHint: $("br-share-hint"),
  shareQr: $("br-share-qr"),
  sharePrivate: $("br-share-private"),
  shareUrl: $("br-share-url"),
  shareCopy: $("br-share-copy"),
  shareStatus: $("br-share-status"),

  rm: $("br-rm"),
  rmTop: $("br-rm-top"),
  rmTitle: $("br-rm-title"),
  rmClose: $("br-rm-close"),
  rmPlay: $("br-rm-play"),
  rmMore: $("br-rm-more"),
  rmPanel: $("br-rm-panel"),
  rmFont: $("br-rm-font"),
  rmSmaller: $("br-rm-smaller"),
  rmLarger: $("br-rm-larger"),
  rmStage: $("br-rm-stage"),
  rmFlow: $("br-rm-flow"),
  rmPrev: $("br-rm-prev"),
  rmNext: $("br-rm-next"),
  rmBarFill: $("br-rm-bar-fill"),
  rmPage: $("br-rm-page"),

  toc: $("br-toc"),
  tocTitle: $("br-toc-title"),
  tocNote: $("br-toc-note"),
  tocFilter: $("br-toc-filter"),
  tocList: $("br-toc-list"),
  tocEmpty: $("br-toc-empty"),
  tocClose: $("br-toc-close"),

  discussion: $("br-discussion"),
  dot: $("br-dot"),
  discussionState: $("br-discussion-state"),
  meterFill: $("br-meter-fill"),
  turns: $("br-turns"),
  turnsEmpty: $("br-turns-empty"),
  resume: $("br-resume"),
  forget: $("br-forget"),

  disabled: $("br-disabled"),
  disabledText: $("br-disabled-text"),
};

const state = {
  config: null,
  book: null,
  idx: 0,
  sentence: 0,
  painted: "",
  chapters: [],
  generatedOutline: false,
  window: { start: 0, blocks: [] },
  marks: new Map(),
  capture: null,
  socket: null,
  pcm: null,
  liveTurn: null,
  discussing: false,
  wasPlaying: false,
  saveTimer: null,
  share: null,
  shareFocus: null,
  statusKind: "ready",
  statusMessage: "",
};

/* Where the voice is *within* a passage.
 *
 * Azure's REST synthesis endpoint returns audio and nothing else — no word boundaries — so the
 * sentence being read has to be estimated from how far through the recording the clock is. Measured
 * against the Speech SDK's real word-boundary events over eight passages, the plain
 * character-proportional model names the right sentence for **92%** of the audio (worst passage 82%,
 * largest error 1.2s) where highlighting the whole passage is right **41%** of the time. Weighting
 * sentence breaks and commas, or allowing for trailing silence, all landed inside the noise of that,
 * so the model that ships has no tuning constants to defend or drift.
 *
 * Measuring is cheap but not free, and a block is re-rendered on every language switch and text-size
 * change, so each block's spans are worked out once and kept for as long as the book is open. */
function marksFor(idx) {
  if (state.marks.has(idx)) return state.marks.get(idx);
  const block = state.window.blocks.find((entry) => entry.idx === idx);
  const marks = block ? measure(block.text) : null;
  if (marks) state.marks.set(idx, marks);
  return marks;
}

/* The playback AudioContext is created and unlocked **synchronously inside the click handler**, and
 * then reused for every session. It cannot be created later: by the time the microphone permission
 * prompt has been answered the user activation is gone, and a context created without one starts
 * suspended on iOS Safari — its clock never advances, so scheduled audio is silent forever and
 * `onended` never fires. It is deliberately separate from the capture context for the same reason. */
let playbackContext = null;

function unlockAudio() {
  try {
    if (!playbackContext) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      playbackContext = new Ctx();
    }
    if (playbackContext.state === "suspended") playbackContext.resume();
    // A one-sample silent buffer is what actually counts as "played" and lifts the autoplay lock.
    const source = playbackContext.createBufferSource();
    source.buffer = playbackContext.createBuffer(1, 1, 22050);
    source.connect(playbackContext.destination);
    source.start(0);
  } catch {
    /* Discussion audio will be silent; nothing else should break. */
  }
  return playbackContext;
}

/* Identity ------------------------------------------------------------------ */

function listenerId() {
  try {
    let id = localStorage.getItem(LISTENER_KEY);
    if (!id) {
      id = `l${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`;
      localStorage.setItem(LISTENER_KEY, id);
    }
    return id;
  } catch {
    // Private browsing can refuse storage. Progress then lasts only for this page view, which is
    // better than the page failing.
    return `l${Math.random().toString(36).slice(2)}`;
  }
}

const LISTENER = listenerId();

function remember(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* not important enough to fail on */
  }
}

function recall(key, fallback) {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

/* Fetch helpers ------------------------------------------------------------- */

async function getJson(url) {
  const response = await fetch(url);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || tf("request.failed", { status: response.status }));
  return data;
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (response.status === 204) return {};
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || tf("request.failed", { status: response.status }));
  return data;
}

/* Library ------------------------------------------------------------------- */

function bookCard(book) {
  const item = document.createElement("li");
  const button = document.createElement("button");
  button.type = "button";
  button.className = "br-book";

  const title = document.createElement("span");
  title.className = "br-book-title";
  title.textContent = book.title;
  button.append(title);

  if (book.author) {
    const author = document.createElement("span");
    author.className = "br-book-author";
    author.textContent = book.author;
    button.append(author);
  }

  const meta = document.createElement("span");
  meta.className = "br-book-meta";
  const minutes = Math.max(1, Math.round((book.charCount || 0) / 900));
  meta.textContent = tf("book.meta", {
    format: book.format.toUpperCase(),
    passages: book.blockCount,
    minutes,
  });
  button.append(meta);

  // Only for a book you have actually started. The server omits the key entirely for one you have
  // never opened, which is why this tests for the key rather than for a truthy percent — a book you
  // opened and left at the beginning is genuinely 0% and still deserves its bar.
  const bar = progressBar(book);
  if (bar) button.append(bar);

  button.addEventListener("click", () => openBook(book.id));
  item.append(button);

  const shareButton = document.createElement("button");
  shareButton.type = "button";
  shareButton.className = "br-share br-card-share";
  shareButton.textContent = t("share.button");
  shareButton.setAttribute("aria-label", tf("share.aria", { title: book.title }));
  shareButton.addEventListener("click", () => openShare(book, shareButton));
  item.append(shareButton);

  // Only your own books carry the badge and the control — on someone else's public book the state
  // is not yours to see or change, and saying "Public" on a shelf titled "Public books" is noise.
  if (book.mine) item.append(visibilityRow(book, () => loadLibrary()));

  return item;
}

/* Sharing ------------------------------------------------------------------ */

function renderShare() {
  const current = state.share;
  if (!current) return;
  const data = current.data;
  el.shareTitle.textContent = tf("share.title", { title: current.book.title });
  el.shareClose.setAttribute("aria-label", t("share.close"));
  el.shareHint.textContent = data ? t("share.hint") : t("share.loading");
  el.sharePrivate.hidden = !data || data.public;
  el.sharePrivate.textContent = t("share.private");
  el.shareQr.hidden = !data;
  el.shareUrl.hidden = !data;
  el.shareCopy.disabled = !data;
  el.shareCopy.textContent = t("share.copy");
  if (data) {
    el.shareQr.src = data.qr;
    el.shareUrl.value = data.url;
  } else {
    el.shareQr.removeAttribute("src");
    el.shareUrl.value = "";
  }
}

async function openShare(book, source) {
  state.share = { book, data: null };
  state.shareFocus = source || document.activeElement;
  el.shareStatus.textContent = "";
  renderShare();
  el.shareOverlay.hidden = false;
  document.body.classList.add("br-share-open");
  el.shareClose.focus();

  try {
    const data = await getJson(`${BASE}/books/${book.id}/share`);
    if (!state.share || state.share.book.id !== book.id) return;
    state.share.data = data;
    renderShare();
  } catch (error) {
    if (!state.share || state.share.book.id !== book.id) return;
    el.shareHint.textContent = error.message;
  }
}

function closeShare() {
  if (el.shareOverlay.hidden) return;
  const restore = state.shareFocus;
  state.share = null;
  state.shareFocus = null;
  el.shareOverlay.hidden = true;
  document.body.classList.remove("br-share-open");
  if (restore && restore.isConnected) restore.focus();
}

function trapShareFocus(event) {
  if (event.key !== "Tab" || el.shareOverlay.hidden) return false;
  const focusable = [...el.shareOverlay.querySelectorAll(
    "button:not([disabled]), input:not([disabled]), [href], [tabindex]:not([tabindex='-1'])",
  )].filter((node) => !node.hidden && node.getClientRects().length);
  if (!focusable.length) return false;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
  return true;
}

async function copyShareLink() {
  if (!state.share?.data) return;
  const link = state.share.data.url;
  let copied = false;
  try {
    await navigator.clipboard.writeText(link);
    copied = true;
  } catch {
    const fallback = document.createElement("textarea");
    fallback.value = link;
    fallback.setAttribute("readonly", "");
    fallback.style.position = "fixed";
    fallback.style.opacity = "0";
    document.body.append(fallback);
    fallback.select();
    try {
      copied = document.execCommand("copy");
    } catch {
      copied = false;
    }
    fallback.remove();
  }
  el.shareStatus.textContent = t(copied ? "share.copied" : "share.copyFailed");
  if (!copied) {
    el.shareUrl.focus();
    el.shareUrl.select();
  }
}

function setBookUrl(bookId) {
  const url = new URL(window.location.href);
  if (bookId) url.searchParams.set("book", bookId);
  else url.searchParams.delete("book");
  history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
}

/** How far through this book you are, or null if you have never opened it.
 *
 * Everything inside a card is phrasing content because the card itself is a `<button>`, and a
 * `<div>` there is invalid and gets reparented by the browser.
 */
function progressBar(book) {
  if (typeof book.percent !== "number") return null;

  const wrap = document.createElement("span");
  wrap.className = "br-book-progress";

  const track = document.createElement("span");
  track.className = "br-book-bar";
  const fill = document.createElement("span");
  fill.className = "br-book-bar-fill";
  fill.style.width = `${book.percent}%`;
  track.append(fill);

  const label = document.createElement("span");
  label.className = "br-book-percent";
  label.textContent = `${book.percent}%`;

  wrap.append(track, label);
  wrap.setAttribute("aria-label", tf("book.readAria", { percent: book.percent }));
  return wrap;
}

/** The "Private / Public" badge and the button that flips it, for a book you own.
 *
 * Shared by the library card and the reader header so the two can never offer different controls or
 * disagree about what the book's state is. ``onChanged`` receives the book as the server returns it
 * after the write, which is the authority on what actually happened.
 */
function visibilityRow(book, onChanged) {
  const row = document.createElement("div");
  row.className = "br-vis";

  const isPublic = book.visibility === "public";

  const badge = document.createElement("span");
  badge.className = `br-badge ${isPublic ? "is-public" : "is-private"}`;
  badge.textContent = isPublic ? t("vis.public") : t("vis.private");
  row.append(badge);

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "br-vis-toggle";
  toggle.textContent = isPublic ? t("vis.makePrivate") : t("vis.makePublic");
  toggle.title = isPublic ? t("vis.makePrivateHint") : t("vis.makePublicHint");

  toggle.addEventListener("click", async (event) => {
    // On a card the control sits inside a clickable tile, so without this the click would also open
    // the book. Harmless in the reader, where the book is already open.
    event.stopPropagation();
    toggle.disabled = true;
    try {
      const data = await postJson(`${BASE}/books/${book.id}/visibility`, {
        visibility: isPublic ? "private" : "public",
      });
      await onChanged(data.book || book);
    } catch (error) {
      toggle.disabled = false;
      uploadStatus(error.message, true);
    }
  });

  row.append(toggle);
  return row;
}

async function loadLibrary() {
  let shelves = { public: [], mine: [] };
  try {
    // The listener id is what the progress bars are keyed on, so it has to go up with the request.
    const data = await getJson(`${BASE}/books?listenerId=${encodeURIComponent(LISTENER)}`);
    shelves = { public: data.public || [], mine: data.mine || [] };
  } catch {
    shelves = { public: [], mine: [] };
  }

  const signedIn = Boolean(state.config && state.config.signedIn);
  const signInOffered = Boolean(state.config && state.config.signIn);

  el.shelf.replaceChildren(...shelves.public.map(bookCard));
  el.shelfEmpty.hidden = shelves.public.length > 0;
  el.count.textContent = countLabel(shelves.public.length);

  // With no accounts there is one undivided library, so the second shelf would always be empty and
  // "Public books" would be a distinction without a difference.
  el.mineGroup.hidden = !signedIn;
  el.publicHeading.textContent = signInOffered ? t("shelf.public") : t("shelf.library");
  if (signedIn) {
    el.mine.replaceChildren(...shelves.mine.map(bookCard));
    el.mineEmpty.hidden = shelves.mine.length > 0;
    el.mineCount.textContent = countLabel(shelves.mine.length);
  }

  // Uploading needs an owner, so the drop zone is replaced by an invitation to sign in.
  const canUpload = signedIn || !signInOffered;
  el.upload.hidden = !canUpload;
  el.signIn.hidden = canUpload;
  if (!canUpload) el.signInLink.href = `/auth/login?next=${encodeURIComponent(location.pathname)}`;
}

function uploadStatus(message, isError = false) {
  el.uploadStatus.textContent = message;
  el.uploadStatus.classList.toggle("is-error", isError);
  el.uploadStatus.hidden = !message;
}

async function upload(file) {
  if (!file) return;
  el.drop.classList.add("is-busy");
  uploadStatus(tf("upload.reading", { name: file.name }));

  const body = new FormData();
  body.append("file", file);

  try {
    const response = await fetch(`${BASE}/upload`, { method: "POST", body });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || tf("upload.failed", { status: response.status }));
    uploadStatus(tf("upload.added", { title: data.book.title }));
    await loadLibrary();
    openBook(data.book.id);
  } catch (error) {
    uploadStatus(error.message, true);
  } finally {
    el.drop.classList.remove("is-busy");
    el.file.value = "";
  }
}

/* Reader -------------------------------------------------------------------- */

const narrator = new Narrator({
  base: BASE,
  onBlock: (idx, moved) => {
    state.idx = idx;
    renderPosition();
    ensureText(idx);
    if (moved) saveProgressSoon();
  },
  onState: (kind, message) => {
    const labels = {
      playing: t("status.playing"),
      paused: t("status.paused"),
      loading: t("status.loading"),
      finished: t("status.finished"),
    };
    // Remembered so a language switch can re-render the label the player last set, which is
    // otherwise stuck in the old language until the next state change.
    state.statusKind = kind;
    state.statusMessage = message || "";
    el.status.textContent = message || labels[kind] || "";
    el.status.classList.toggle("is-error", kind === "error");
    renderPlayState(kind === "playing");
  },
  onTick: () => renderPosition(),
});

/* Both play buttons say the same thing, because they are one control.
 *
 * The transport's Play and reader mode's are the same `narrator.toggle()`, so a state written to
 * only one of them is a lie on the other — enter reader mode while the book is being read and a
 * stale ▶ invites you to press play on something already playing. Reader mode's is a round icon
 * button rather than a labelled one, so it also owns its `aria-label`: that is what a screen reader
 * has instead of the glyph, and it has to change with it. */
function renderPlayState(playing) {
  el.play.textContent = playing ? t("ctl.pause") : t("ctl.play");
  el.rmPlay.textContent = playing ? "❚❚" : "▶";
  el.rmPlay.setAttribute("aria-label", playing ? t("rm.pause") : t("rm.play"));
}

function renderPosition() {
  const total = state.book ? state.book.blockCount || 1 : 1;
  const withinBlock = narrator.fraction;
  const done = Math.min(1, (state.idx + withinBlock) / total);
  el.barFill.style.width = `${(done * 100).toFixed(1)}%`;

  const sentence = sentenceAt(marksFor(state.idx), withinBlock);
  state.sentence = sentence;
  // Repaint when *either* number moves. Comparing only the sentence would miss a jump to the same
  // sentence index of a different passage — which is exactly what turning onto the first sentence
  // of the next one is.
  if (state.painted !== `${state.idx}.${sentence}`) highlightText();

  const chapter = currentChapter();
  const where = chapter ? ` · ${chapterTitle(chapter)}` : "";
  el.position.textContent = state.book
    ? tf("status.position", {
        idx: state.idx + 1,
        total,
        percent: Math.round(done * 100),
      }) + where
    : t("status.none");

  const atStart = state.idx <= 0;
  const atEnd = state.idx >= total - 1;
  el.back30.disabled = atStart;
  el.fwd30.disabled = atEnd;
  el.prev.disabled = atStart;
  el.next.disabled = nextChapterStart() === null;

  highlightChapter();
  readerMode.follow(state.idx, state.sentence);
}

/** Move narration — and therefore everything that follows it — to a sentence of a passage. */
function seekTo(idx, sentence = 0) {
  const at = startOf(marksFor(idx), sentence);
  state.sentence = sentence;
  // Staying in the same passage does not go through `seek`: that resets `src`, throwing away audio
  // already downloaded and buffered to move a few seconds. Turning a page inside a long passage is
  // exactly that move, and it happens constantly.
  if (idx === state.idx) {
    narrator.seekFraction(at);
    highlightText();
    renderPosition();
    return;
  }
  narrator.seek(idx, at);
}

/** A chapter's own title, or a numbered stand-in for a generated outline mark that has none. */
function chapterTitle(chapter) {
  return chapter.title || tf("toc.section", { n: chapter.idx + 1 });
}

/* Reader mode ---------------------------------------------------------------
 *
 * Full screen, paginated, and driven by the *same* position as the player: `currentIdx`,
 * `currentSentence` and `seek` are the narrator's, and the text is the same window the follow-along
 * pane shows. Two positions would be two books — read three pages and pressing play would jump back
 * to where the audio was. The position is a **sentence** because a passage is routinely taller than
 * a page: paging by passage alone leaves the page still while the voice reads down and off it.
 */
const readerMode = new ReaderMode({
  el,
  loadWindow: () => state.window,
  currentIdx: () => state.idx,
  currentSentence: () => state.sentence,
  seek: seekTo,
  remember,
  recall,
  tf,
});

/* Chapters ------------------------------------------------------------------- */

function currentChapter() {
  let found = null;
  for (const chapter of state.chapters) {
    if (chapter.startBlock <= state.idx) found = chapter;
    else break;
  }
  return found;
}

/** Where ⏮ should go: the start of this chapter, or the previous one if we just started this one. */
function prevChapterStart() {
  if (!state.chapters.length) return Math.max(0, state.idx - 1);
  const chapter = currentChapter();
  if (!chapter) return 0;
  if (state.idx - chapter.startBlock > CHAPTER_RESTART_SLACK) return chapter.startBlock;
  const earlier = state.chapters[chapter.idx - 1];
  return earlier ? earlier.startBlock : 0;
}

/** Where ⏭ should go, or null when this is the last chapter. */
function nextChapterStart() {
  if (!state.chapters.length) {
    const total = state.book ? state.book.blockCount || 1 : 1;
    return state.idx < total - 1 ? state.idx + 1 : null;
  }
  const chapter = currentChapter();
  const next = state.chapters[(chapter ? chapter.idx : -1) + 1];
  return next ? next.startBlock : null;
}

function renderChapters() {
  const generated = state.generatedOutline;
  el.tocTitle.textContent = generated ? t("toc.outline") : t("toc.contents");
  el.tocNote.textContent = generated ? t("toc.generated") : "";
  el.tocNote.hidden = !generated;
  el.tocFilter.hidden = state.chapters.length < TOC_FILTER_FROM;
  el.tocFilter.value = "";

  const total = state.book ? state.book.blockCount || 1 : 1;
  el.tocList.replaceChildren(
    ...state.chapters.map((chapter) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "br-toc-entry";
      button.dataset.idx = String(chapter.idx);

      const number = document.createElement("span");
      number.className = "br-toc-num";
      number.textContent = String(chapter.idx + 1);

      const label = document.createElement("span");
      label.className = "br-toc-label";
      label.textContent = chapterTitle(chapter);

      const at = document.createElement("span");
      at.className = "br-toc-at";
      at.textContent = `${Math.round((chapter.startBlock / total) * 100)}%`;

      button.append(number, label, at);
      item.dataset.search = `${chapter.idx + 1} ${chapter.title || ""}`.toLowerCase();
      button.addEventListener("click", () => {
        narrator.seek(chapter.startBlock);
        closeContents();
      });
      item.append(button);
      return item;
    })
  );
  filterChapters();
  highlightChapter();
}

function filterChapters() {
  const term = el.tocFilter.hidden ? "" : el.tocFilter.value.trim().toLowerCase();
  let shown = 0;
  for (const item of el.tocList.children) {
    const hit = !term || (item.dataset.search || "").includes(term);
    item.hidden = !hit;
    if (hit) shown += 1;
  }
  el.tocEmpty.hidden = shown > 0;
}

function highlightChapter() {
  const chapter = currentChapter();
  for (const node of el.tocList.querySelectorAll(".br-toc-entry")) {
    node.classList.toggle("is-current", chapter !== null && Number(node.dataset.idx) === chapter.idx);
  }
}

function openContents() {
  if (!state.chapters.length) return;
  el.toc.hidden = false;
  el.contents.setAttribute("aria-expanded", "true");
  const current = el.tocList.querySelector(".br-toc-entry.is-current");
  if (current) scrollWithin(el.tocList, current);
  // Focus the filter on a mouse, never on a touch screen: `preventScroll` stops the scroll that
  // `focus()` itself causes, but it cannot stop the browser scrolling the document to keep the
  // field above the software keyboard it just raised. On a phone the panel is exactly where that
  // keyboard lands, so auto-focusing there would move the page — the thing this must never do.
  const pointerIsFine = window.matchMedia && window.matchMedia("(pointer: fine)").matches;
  if (!el.tocFilter.hidden && pointerIsFine) el.tocFilter.focus({ preventScroll: true });
}

function closeContents() {
  el.toc.hidden = true;
  el.contents.setAttribute("aria-expanded", "false");
}

function toggleContents() {
  if (el.toc.hidden) openContents();
  else closeContents();
}

async function ensureText(idx) {
  const { start, blocks } = state.window;
  const inWindow =
    blocks.length &&
    idx >= start + (start === 0 ? 0 : TEXT_MARGIN) &&
    idx < start + blocks.length - TEXT_MARGIN;
  if (inWindow) {
    highlightText();
    return state.window;
  }

  const nextStart = Math.max(0, idx - Math.floor(TEXT_WINDOW / 3));
  try {
    const data = await getJson(
      `${BASE}/books/${state.book.id}/blocks?start=${nextStart}&count=${TEXT_WINDOW}`
    );
    state.window = { start: nextStart, blocks: data.blocks || [] };
  } catch {
    state.window = { start: 0, blocks: [] };
  }
  renderText();
  // Reader mode reads the same window, so a refetch has to reach it — otherwise paging past the
  // edge of the loaded text lands on a page that is still showing the text it just left.
  await readerMode.render();
  return state.window;
}

function renderText() {
  const nodes = state.window.blocks.map((block) => {
    const paragraph = document.createElement("p");
    paragraph.className = "br-block";
    paragraph.dataset.idx = String(block.idx);
    fill(paragraph, block.text);
    paragraph.title = t("block.jump");
    paragraph.addEventListener("click", () => seekTo(block.idx, 0));
    return paragraph;
  });
  el.text.replaceChildren(...nodes);
  highlightText();
}

/* The pane keeps *both* cues, and they answer different questions.
 *
 * The passage stays lit because it is the thing a click jumps to and the unit the position readout
 * counts; the sentence is lit inside it because that is what is being said right now. The sentence
 * is also what gets scrolled to — a passage taller than the pane scrolls once when it starts and
 * then sits still while the voice reads off the bottom of it, which is the same fault reader mode
 * had with pages. */
function highlightText() {
  // What the pane is currently showing, so the tick loop can tell a repaint it needs from one it
  // does not without re-deriving the whole thing.
  state.painted = `${state.idx}.${state.sentence}`;
  let current = null;
  for (const node of el.text.children) {
    const isCurrent = Number(node.dataset.idx) === state.idx;
    node.classList.toggle("is-current", isCurrent);
    mark(node, isCurrent ? state.sentence : -1);
    if (isCurrent) current = node;
  }
  if (current) scrollWithin(el.text, current.querySelector(".br-s.is-current") || current);
}

/** Bring `node` into view inside `box` without ever moving the window.
 *
 * `scrollIntoView` walks every scrollable ancestor, so following the narration or jumping to a
 * chapter would drag the whole page around under the reader. Setting `scrollTop` directly touches
 * one element and nothing else. */
function scrollWithin(box, node) {
  if (!box || !node) return;
  const top = node.getBoundingClientRect().top - box.getBoundingClientRect().top;
  const bottom = top + node.offsetHeight;
  const margin = 8;
  if (top < 0) box.scrollTop += top - margin;
  else if (bottom > box.clientHeight) box.scrollTop += bottom - box.clientHeight + margin;
}

function saveProgressSoon() {
  // Coalesced: a burst of "+10" taps should end in one write, not ten.
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveProgress, 800);
}

async function saveProgress() {
  if (!state.book) return;
  try {
    await postJson(`${BASE}/books/${state.book.id}/progress`, {
      listenerId: LISTENER,
      blockIdx: state.idx,
    });
  } catch {
    /* Losing a position write is not worth interrupting playback for. */
  }
}

async function openBook(bookId) {
  let data;
  try {
    data = await getJson(`${BASE}/books/${bookId}?listenerId=${encodeURIComponent(LISTENER)}`);
  } catch (error) {
    uploadStatus(error.message, true);
    return;
  }

  state.book = data.book;
  state.idx = data.blockIdx || 0;
  state.sentence = 0;
  state.painted = "";
  state.chapters = data.chapters || [];
  state.generatedOutline = Boolean(data.generatedOutline);
  state.window = { start: 0, blocks: [] };
  // Sentence spans are cached by block index, and a different book's block 7 is different text.
  state.marks.clear();

  renderBookTitle();
  el.author.textContent = data.book.author || "";
  el.author.hidden = !data.book.author;
  renderReaderVisibility();
  showReader(true);
  setBookUrl(data.book.id);

  closeContents();
  el.contents.hidden = state.chapters.length === 0;
  el.contents.textContent = state.generatedOutline ? t("btn.outline") : t("btn.contents");
  renderChapters();

  // The book's own voices, chosen for the language it is written in — and set *before* the narrator
  // loads, so the first passage is fetched with the right voice rather than re-fetched with it. An
  // English voice reading Vietnamese is slower and measurably less accurate, and a Vietnamese voice
  // reading English is unusable.
  applyBookVoices(data);

  narrator.load({
    bookId: data.book.id,
    blockCount: data.book.blockCount,
    idx: state.idx,
    voice: el.voice.value,
  });
  narrator.setSpeed(Number(el.speed.value));

  const resumed = data.resumed && state.idx > 0;
  state.statusKind = resumed ? "resumed" : "ready";
  state.statusMessage = "";
  el.status.textContent = resumed ? t("status.resumed") : t("status.ready");
  el.status.classList.remove("is-error");
  renderPosition();
  ensureText(state.idx);
  // The library is replaced by the reader, so start at the top of it. This is the only place the
  // window is ever scrolled — while reading, only the passage pane and the contents list move.
  if (window.scrollY > 0) window.scrollTo({ top: 0 });
}

function closeBook() {
  stopDiscussion(false);
  readerMode.close();
  narrator.stop();
  state.book = null;
  state.chapters = [];
  state.window = { start: 0, blocks: [] };
  closeContents();
  showReader(false);
  setBookUrl("");
  el.readerVis.hidden = true;
  el.readerVis.replaceChildren();
  closeTitleEditor();
  loadLibrary();
}

/** Flip the page between the library and the open book.
 *
 * Five things change together and three of them live outside the reader section: the banner's lede,
 * which explains the app to someone who has not chosen a book yet and is only noise once they have;
 * the back control, which shares the banner's line so the book's title can have a row to itself;
 * and the banner's own size, which drops once a book is open so both fit on that line on a narrow
 * phone. They are switched here rather than at each call site because a view assembled in two
 * places is a view that eventually disagrees with itself.
 */
function showReader(open) {
  el.heroRow.classList.toggle("is-reading", open);
  el.lede.hidden = open;
  el.back.hidden = !open;
  el.library.hidden = open;
  el.reader.hidden = !open;
}

/** Show who can see the open book, for its owner, using the same control as the library card.
 *
 * Without this the only way to publish a book is to go back to the library, which is exactly the
 * moment you stop thinking about the book you were reading.
 */
function renderReaderVisibility() {
  const book = state.book;
  const mine = Boolean(book && book.mine);
  el.readerVis.hidden = !mine;
  if (!mine) {
    el.readerVis.replaceChildren();
    return;
  }
  el.readerVis.replaceChildren(
    visibilityRow(book, (updated) => {
      // Re-read from the server's copy rather than assuming the flip landed, then redraw so the
      // badge and the button both describe the state that now exists.
      state.book = { ...book, ...updated };
      renderReaderVisibility();
    })
  );
}

function renderBookTitle() {
  if (!state.book) return;
  el.title.textContent = state.book.title;
  el.rmTitle.textContent = state.book.title;
  el.titleEditButton.hidden = !state.book.mine;
  el.titleEditButton.setAttribute("aria-label", tf("title.editAria", { title: state.book.title }));
  if (state.share?.book.id === state.book.id) {
    state.share.book = state.book;
    if (state.share.data) state.share.data.title = state.book.title;
    renderShare();
  }
}

function openTitleEditor() {
  if (!state.book?.mine) return;
  el.titleInput.value = state.book.title;
  el.titleError.textContent = "";
  el.titleSave.disabled = false;
  el.titleCancel.disabled = false;
  el.titleDisplay.hidden = true;
  el.titleForm.hidden = false;
  el.titleInput.focus();
  el.titleInput.select();
}

function closeTitleEditor() {
  el.titleForm.hidden = true;
  el.titleDisplay.hidden = false;
  el.titleError.textContent = "";
}

async function saveTitle(event) {
  event.preventDefault();
  if (!state.book?.mine) return;
  const bookId = state.book.id;
  const title = el.titleInput.value.trim();
  if (!title) {
    el.titleError.textContent = t("title.required");
    el.titleInput.focus();
    return;
  }

  el.titleSave.disabled = true;
  el.titleCancel.disabled = true;
  el.titleError.textContent = "";
  try {
    const data = await postJson(`${BASE}/books/${bookId}/title`, { title });
    if (state.book?.id !== bookId) return;
    state.book = { ...state.book, ...data.book };
    renderBookTitle();
    closeTitleEditor();
    el.titleEditButton.focus();
  } catch (error) {
    if (state.book?.id !== bookId) return;
    el.titleError.textContent = error.message;
  } finally {
    if (state.book?.id === bookId) {
      el.titleSave.disabled = false;
      el.titleCancel.disabled = false;
    }
  }
}

/* Discussion mode ------------------------------------------------------------ */

function setDiscussionState(text, mode = "") {
  el.discussionState.textContent = text;
  if (mode) el.dot.dataset.mode = mode;
  else delete el.dot.dataset.mode;
}

function revealDiscussion() {
  // Align the panel's bottom so the Resume listening action is visible on small screens.
  el.discussion.scrollIntoView({ behavior: "smooth", block: "end" });
}

function addTurn(role, text, { pending = false, error = false } = {}) {
  el.turnsEmpty.hidden = true;
  const turn = document.createElement("div");
  turn.className = `br-turn br-turn-${role}`;
  if (pending) turn.classList.add("is-pending");
  if (error) turn.classList.add("is-error");

  const who = document.createElement("span");
  who.className = "br-turn-who";
  who.textContent = role === "user" ? t("turn.you") : t("turn.companion");

  const body = document.createElement("p");
  body.textContent = text;

  turn.append(who, body);
  el.turns.append(turn);
  el.turns.scrollTop = el.turns.scrollHeight;
  return turn;
}

async function loadDiscussion() {
  try {
    const data = await getJson(
      `${BASE}/books/${state.book.id}/discussion?listenerId=${encodeURIComponent(LISTENER)}`
    );
    const messages = data.messages || [];
    el.turns.replaceChildren(el.turnsEmpty);
    el.turnsEmpty.hidden = messages.length > 0;
    for (const message of messages) addTurn(message.role, message.text);
  } catch {
    /* No prior discussion is a fine starting point. */
  }
}

/* Full-duplex discussion ------------------------------------------------------
 *
 * The microphone streams continuously to `/bookreader/stream` and the reply streams back as PCM,
 * so the listener can interrupt mid-answer. Turn-taking is decided by the model's server-side VAD;
 * this side only forwards audio, plays what comes back, and flushes the queue the instant the model
 * says the listener has started speaking — without that flush the already-buffered answer would talk
 * over them for seconds after the model had stopped generating.
 */

function socketUrl() {
  const scheme = location.protocol === "https:" ? "wss:" : "ws:";
  const path = (state.config && state.config.streamPath) || `${BASE}/stream`;
  return `${scheme}//${location.host}${path}`;
}

/** Append to the assistant's in-progress turn, creating it on the first delta. */
function streamAssistant(text) {
  if (!text) return;
  if (!state.liveTurn) state.liveTurn = addTurn("assistant", "");
  const body = state.liveTurn.querySelector("p");
  body.textContent += text;
  el.turns.scrollTop = el.turns.scrollHeight;
}

function handleEvent(event) {
  switch (event.t) {
    case "ready":
      setDiscussionState(t("live.listening"), "listen");
      break;

    case "speech_started":
      // Barge-in: drop everything queued so the answer stops the moment they speak.
      if (state.pcm) state.pcm.flush();
      state.liveTurn = null;
      setDiscussionState(t("live.listening"), "listen");
      break;

    case "speech_stopped":
      setDiscussionState(t("live.thinking"), "busy");
      break;

    case "user":
      if (event.text) addTurn("user", event.text);
      break;

    case "assistant_delta":
      setDiscussionState(t("live.speaking"), "speak");
      streamAssistant(event.text);
      break;

    case "assistant_done":
      if (state.liveTurn) {
        state.liveTurn.querySelector("p").textContent = event.text || "";
        state.liveTurn = null;
      } else if (event.text) {
        addTurn("assistant", event.text);
      }
      break;

    case "audio":
      if (state.pcm) state.pcm.enqueue(decodePcm(event.b64));
      break;

    case "response_done":
      if (!state.pcm || !state.pcm.speaking) setDiscussionState(t("live.listening"), "listen");
      break;

    case "error":
      addTurn("assistant", event.error || t("live.wentWrong"), { error: true });
      setDiscussionState(t("live.error"));
      break;

    default:
      break;
  }
}

function openSocket(bookId, blockIdx) {
  return new Promise((resolve, reject) => {
    let socket;
    try {
      socket = new WebSocket(socketUrl());
    } catch (error) {
      reject(error);
      return;
    }
    socket.binaryType = "arraybuffer";

    socket.addEventListener("open", () => {
      // The book and position are captured by the caller, not read from `state` here: closing the
      // book clears `state.book`, and a throw inside this listener would leave the promise pending
      // for ever — a live microphone with nothing able to switch it off.
      socket.send(
        JSON.stringify({
          type: "start",
          bookId,
          listenerId: LISTENER,
          blockIdx,
          voice: state.config ? state.config.discussionVoice : undefined,
        })
      );
      resolve(socket);
    });

    socket.addEventListener("message", (message) => {
      if (typeof message.data !== "string") return;
      try {
        handleEvent(JSON.parse(message.data));
      } catch {
        /* a malformed frame is not worth ending the session over */
      }
    });

    socket.addEventListener("close", () => {
      // The server closes this socket at the end of *every* session, so this is the normal path, not
      // an edge case. Without a full teardown the microphone would keep recording after the
      // conversation is over.
      if (state.socket === socket) {
        setDiscussionState(t("live.disconnected"));
        stopDiscussion(true);
      }
    });

    socket.addEventListener("error", () => reject(new Error(t("live.connFailed"))));
  });
}

async function startDiscussion() {
  if (state.discussing || !state.book) return;

  const bookId = state.book.id;
  state.wasPlaying = narrator.playing;
  narrator.pause();

  state.discussing = true;
  state.liveTurn = null;
  el.discussion.hidden = false;
  revealDiscussion();
  el.discuss.disabled = true;
  setDiscussionState(t("live.connecting"), "busy");
  await loadDiscussion();
  revealDiscussion();

  // Every await below is a window in which "Resume listening" or "← Library" can be pressed. Each
  // one re-checks, and hands whatever it just acquired to `stopDiscussion` — otherwise a microphone
  // and a socket would come to life after the only thing that could close them had already run.
  if (!abandoned(bookId)) return;

  try {
    const capture = await startStreamCapture({
      onFrame: (buffer) => {
        if (state.socket && state.socket.readyState === WebSocket.OPEN) state.socket.send(buffer);
      },
      onLevel: (rms) => {
        el.meterFill.style.width = `${Math.min(100, Math.round(rms * 320))}%`;
      },
    });
    state.capture = capture;
    if (!abandoned(bookId)) return;

    state.pcm = new PcmPlayer(unlockAudio());
    state.pcm.onSpeakingChange = (speaking) => {
      if (!state.discussing) return;
      setDiscussionState(speaking ? t("live.speaking") : t("live.listening"), speaking ? "speak" : "listen");
    };

    const socket = await openSocket(bookId, state.idx);
    state.socket = socket;
    if (!abandoned(bookId)) return;
    // It can close between resolving and being assigned, in which case its own close handler saw a
    // socket that was not yet `state.socket` and did nothing.
    if (socket.readyState !== WebSocket.OPEN) throw new Error(t("live.connClosed"));
  } catch (error) {
    stopDiscussion(true);
    el.discussion.hidden = false;
    addTurn(
      "assistant",
      error && error.name === "NotAllowedError"
        ? t("live.needMic")
        : error.message || t("live.failed"),
      { error: true }
    );
    setDiscussionState(t("live.unavailable"));
  }
}

/** True while this start is still wanted. Otherwise it tears down and returns false. */
function abandoned(bookId) {
  if (state.discussing && state.book && state.book.id === bookId) return true;
  stopDiscussion(false);
  return false;
}

function stopDiscussion(resume = true) {
  // Guarded on the resources, not on the flag: a session abandoned mid-connect has already cleared
  // `discussing` while the microphone and socket were still being acquired, and returning early on
  // the flag alone would strand them with nothing left able to close them.
  if (!state.discussing && !state.socket && !state.capture && !state.pcm) return;
  state.discussing = false;
  state.liveTurn = null;

  if (state.socket) {
    const socket = state.socket;
    state.socket = null; // cleared first, so the close handler does not re-enter
    try {
      if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "stop" }));
      socket.close();
    } catch {
      /* already closed */
    }
  }
  if (state.pcm) {
    state.pcm.onSpeakingChange = null;
    state.pcm.flush();
    state.pcm = null;
  }
  if (state.capture) {
    state.capture.stop();
    state.capture = null;
  }
  el.meterFill.style.width = "0%";

  el.discussion.hidden = true;
  el.discuss.disabled = !(state.config && state.config.discussion);
  setDiscussionState(t("live.off"));

  if (resume && state.wasPlaying) narrator.play();
  state.wasPlaying = false;
}

/* Wiring --------------------------------------------------------------------- */

function applyConfig(config) {
  state.config = config;

  fillVoices(config.voices || [], config.defaultVoice, "");

  const speed = Number(recall(SPEED_KEY, "1")) || 1;
  el.speed.value = String(speed);
  el.speedValue.textContent = `${speed.toFixed(1)}×`;
  narrator.setSpeed(speed);

  renderNotes();
}

/** Where a voice choice is remembered, which is **per language, not per listener**.
 *
 * One global key was the bug: the English voice you picked for the last book was still in a
 * Vietnamese book's list — the multilingual voices are offered as its fallback tier — so it won
 * over the book's own default and the Vietnamese book was narrated by an English voice for as long
 * as that choice survived. Keying by language keeps both preferences instead of making them fight:
 * "the voice I like for English" and "the voice I like for Vietnamese" are different opinions.
 */
function voiceKeyFor(lang) {
  const code = (lang || "").trim().toLowerCase();
  return code ? `${VOICE_KEY}:${code}` : VOICE_KEY;
}

/** Offer a voice list, preferring a choice remembered *for this language* that is actually in it.
 *
 * A remembered voice the list does not contain is not an error — it is what happens when the list
 * shrinks, as it does for a non-English book, where English-only voices are withheld because they
 * cannot read it. Falling back to the list's own default is the whole point.
 */
function fillVoices(voices, defaultVoice, lang) {
  const saved = recall(voiceKeyFor(lang), defaultVoice);
  const known = voices.some((voice) => voice.id === saved);
  const chosen = known ? saved : defaultVoice;

  el.voice.replaceChildren(
    ...voices.map((voice) => {
      const option = document.createElement("option");
      option.value = voice.id;
      option.textContent = voice.label;
      option.selected = voice.id === chosen;
      return option;
    })
  );
  if (voices.length) el.voice.value = chosen;
}

/** Switch to the voices that suit the open book's language, if the server named any. */
function applyBookVoices(data) {
  const voices = data.voices || [];
  if (!voices.length) return;
  fillVoices(
    voices,
    data.defaultVoice || (state.config && state.config.defaultVoice),
    (data.book && data.book.language) || ""
  );
  narrator.setVoice(el.voice.value);
}

/** The capability notes, in the current language. Each capability disables only itself, and says
 *  why — so this is re-run on a language switch rather than being written once at startup. */
function renderNotes() {
  const config = state.config || {};
  const notes = [];

  if (!config.narration) {
    notes.push(t("note.noNarration"));
    el.play.disabled = true;
    el.rmPlay.disabled = true;
    el.voice.disabled = true;
    el.speed.disabled = true;
  }
  if (!config.discussion) {
    notes.push(t("note.noDiscussion"));
    el.discuss.disabled = true;
  }
  el.note.textContent = notes.join(" ");
  el.note.hidden = notes.length === 0;

  if (!config.persists) {
    el.upload.hidden = true;
    el.disabledText.textContent = t("note.noLibrary");
    el.disabled.hidden = false;
  }
}

/* Interface language ---------------------------------------------------------
 *
 * Switching redraws rather than reloads: static text is re-filled from the dictionaries and every
 * generated piece of DOM is rebuilt from state that was never English in the first place. A reload
 * would lose the open book, the scroll position and the player's state to change a label.
 */
function renderUiLang() {
  applyStatic();
  for (const button of el.uilang.querySelectorAll("[data-uilang]")) {
    const on = button.dataset.uilang === getLang();
    button.classList.toggle("is-on", on);
    button.setAttribute("aria-pressed", on ? "true" : "false");
  }
}

function switchUiLang(lang) {
  if (lang === getLang()) return;
  setLang(lang);
  renderUiLang();

  // Everything built in JavaScript, redrawn from state.
  renderNotes();
  loadLibrary();
  if (state.share) renderShare();
  if (state.book) {
    el.contents.textContent = state.generatedOutline ? t("btn.outline") : t("btn.contents");
    renderChapters();
    renderText();
    renderPosition();
    renderReaderVisibility();
    renderBookTitle();
    // The player's own last words: a bare status like "Paused" is ours to translate, but a message
    // it was handed (an error from the server) is not, so that one is left exactly as it arrived.
    if (!state.statusMessage) {
      const labels = {
        playing: t("status.playing"),
        paused: t("status.paused"),
        loading: t("status.loading"),
        finished: t("status.finished"),
        resumed: t("status.resumed"),
        ready: t("status.ready"),
      };
      el.status.textContent = labels[state.statusKind] || el.status.textContent;
    }
    renderPlayState(narrator.playing);
  }
}

function bind() {
  // No click handler on the drop zone: it is a <label for="br-file">, so the browser already
  // forwards a tap to the input. Calling el.file.click() as well activated the input twice per tap
  // (the programmatic click bubbles back up to the label, which is the input's ancestor), and on
  // iOS Safari a second activation while the picker is opening dismisses it — the picker flashed
  // and vanished, and no file was ever chosen.
  el.file.addEventListener("change", () => upload(el.file.files[0]));

  for (const name of ["dragenter", "dragover"]) {
    el.drop.addEventListener(name, (event) => {
      event.preventDefault();
      el.drop.classList.add("is-over");
    });
  }
  for (const name of ["dragleave", "drop"]) {
    el.drop.addEventListener(name, () => el.drop.classList.remove("is-over"));
  }
  el.drop.addEventListener("drop", (event) => {
    event.preventDefault();
    upload(event.dataTransfer && event.dataTransfer.files[0]);
  });

  el.back.addEventListener("click", closeBook);
  el.titleEditButton.addEventListener("click", openTitleEditor);
  el.titleForm.addEventListener("submit", saveTitle);
  el.titleCancel.addEventListener("click", () => {
    closeTitleEditor();
    el.titleEditButton.focus();
  });
  el.titleInput.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    closeTitleEditor();
    el.titleEditButton.focus();
  });
  el.readerShare.addEventListener("click", () => {
    if (state.book) openShare(state.book, el.readerShare);
  });
  el.shareClose.addEventListener("click", closeShare);
  el.shareCopy.addEventListener("click", copyShareLink);
  el.shareOverlay.addEventListener("click", (event) => {
    if (event.target === el.shareOverlay) closeShare();
  });
  el.play.addEventListener("click", () => narrator.toggle());
  el.rmPlay.addEventListener("click", () => narrator.toggle());
  el.prev.addEventListener("click", () => narrator.seek(prevChapterStart()));
  el.next.addEventListener("click", () => {
    const target = nextChapterStart();
    if (target !== null) narrator.seek(target);
  });
  el.back30.addEventListener("click", () => narrator.nudge(-30));
  el.fwd30.addEventListener("click", () => narrator.nudge(30));

  el.contents.addEventListener("click", toggleContents);
  el.tocClose.addEventListener("click", closeContents);
  el.tocFilter.addEventListener("input", filterChapters);

  // Reader mode needs the text on screen before it can paginate it, so the window is guaranteed
  // loaded first — opening onto an empty flow would report "Page 1 of 1" of nothing.
  el.expand.addEventListener("click", async () => {
    if (!state.book) return;
    await ensureText(state.idx);
    await readerMode.show();
  });

  el.uilang.hidden = false;
  for (const button of el.uilang.querySelectorAll("[data-uilang]")) {
    button.addEventListener("click", () => switchUiLang(button.dataset.uilang));
  }

  el.voice.addEventListener("change", () => {
    // Remembered against the open book's language, so choosing a voice for a Vietnamese book does
    // not change which voice an English one opens with.
    remember(voiceKeyFor(state.book && state.book.language), el.voice.value);
    narrator.setVoice(el.voice.value);
  });

  el.speed.addEventListener("input", () => {
    const speed = Number(el.speed.value);
    el.speedValue.textContent = `${speed.toFixed(1)}×`;
    narrator.setSpeed(speed);
    remember(SPEED_KEY, String(speed));
  });

  el.discuss.addEventListener("click", () => {
    // Synchronously, while the click's user activation is still live — see `unlockAudio`.
    unlockAudio();
    startDiscussion();
  });
  el.resume.addEventListener("click", () => stopDiscussion(true));
  el.forget.addEventListener("click", async () => {
    try {
      await postJson(`${BASE}/books/${state.book.id}/discussion/clear`, { listenerId: LISTENER });
    } catch {
      /* Nothing to forget is the same outcome. */
    }
    el.turns.replaceChildren(el.turnsEmpty);
    el.turnsEmpty.hidden = false;
  });

  // Space is the universal play/pause, but not while typing in a control. Escape closes contents.
  // Reader mode owns both keys while it is open — it registers its own listener and returns early
  // when it is not — so this one steps aside rather than fighting it. Asked of the module rather
  // than of the overlay's `hidden` attribute: the flag is what reader mode actually acts on, and a
  // template that forgot the attribute would otherwise silently break play/pause instead.
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !el.shareOverlay.hidden) {
      closeShare();
      return;
    }
    if (trapShareFocus(event)) return;
    if (readerMode.open) return;
    if (event.key === "Escape" && !el.toc.hidden) {
      closeContents();
      return;
    }
    if (event.code !== "Space" || state.discussing || el.reader.hidden) return;
    const tag = (event.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "select" || tag === "textarea" || tag === "button") return;
    event.preventDefault();
    narrator.toggle();
  });

  // Leaving mid-passage should not lose the position, and an abandoned tab should not hold a
  // microphone and a realtime session open on the server.
  window.addEventListener("pagehide", () => {
    stopDiscussion(false);
    if (!state.book) return;
    navigator.sendBeacon?.(
      `${BASE}/books/${state.book.id}/progress`,
      new Blob([JSON.stringify({ listenerId: LISTENER, blockIdx: state.idx })], {
        type: "application/json",
      })
    );
  });
}

async function init() {
  // Language first: everything drawn below is drawn in it, so doing this second would paint the
  // page in English and then repaint it.
  setLang(getLang());
  renderUiLang();

  bind();
  try {
    applyConfig(await getJson(`${BASE}/config`));
  } catch {
    applyConfig({ narration: false, discussion: false, duplex: false, persists: false, voices: [] });
  }
  await loadLibrary();
  const requestedBook = new URLSearchParams(window.location.search).get("book");
  if (requestedBook) await openBook(requestedBook);
}

init();
