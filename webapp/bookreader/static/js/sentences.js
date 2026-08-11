/* Sentences: where each one starts, and roughly when the voice reaches it.
 *
 * Narration is one MP3 per block and Azure's REST synthesis endpoint returns audio and nothing
 * else — no word boundaries, no marks. So "which sentence is being read" has to be estimated from
 * the only number the browser has: how far through the recording it is.
 *
 * **The estimate is the plain one.** A voice spends roughly a fixed time per character, so the
 * fraction of a block's characters before a sentence is the fraction of the recording before it is
 * spoken. That was measured rather than assumed, against Azure's own word-boundary events for eight
 * passages of real prose (see `bookreader.md`): it names the right sentence for **92%** of the
 * audio, never more than about 1.2s out, against **41%** for highlighting the whole paragraph.
 * Weighting sentence breaks and commas as extra characters, and allowing for trailing silence, were
 * all measured too and all landed inside the noise — so the version with no constants to defend is
 * the one that ships.
 *
 * The splitter is the other half, and it is not the one in `blocks.py`. That one splits after any
 * `.` before whitespace, which is harmless when the result is an 900-character block boundary and
 * very visible when it is a highlight: it turns "My dear Mr. Bennet" into two sentences, and one
 * Austen paragraph into ten instead of six.
 */

// Terminal punctuation, any closing quotes or brackets, then whitespace. Two things veto the split:
// an abbreviation or a lone initial in front of the stop, and a lowercase word after it — the second
// rule catches every abbreviation the list below has never heard of.
const STOP = /[.!?\u2026]+["'\u201d\u2019)\]\u00bb]*\s+/g;
const WORD_BEFORE = /[0-9A-Za-z\u00c0-\u024f\u1e00-\u1eff'\u2019]+$/;

const ABBREVIATIONS = new Set([
  "mr", "mrs", "ms", "dr", "prof", "st", "sr", "jr", "vs", "etc", "no", "vol", "ch", "fig",
  "pp", "co", "inc", "ltd", "dept", "est", "approx", "al", "ie", "eg", "cf", "am", "pm",
  "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
  "mon", "tue", "tues", "wed", "thu", "thur", "thurs", "fri", "sat", "sun",
  // Vietnamese titles and places abbreviate the same way, and books in the library use them.
  "tp", "gs", "pgs", "ts", "ths", "bs", "ks", "kts", "cn", "nxb",
]);

const isLower = (character) =>
  character.toLowerCase() === character && character.toUpperCase() !== character;

const isUpper = (character) =>
  character.toUpperCase() === character && character.toLowerCase() !== character;

/** True when the `.` at `stop` belongs to an abbreviation rather than ending a sentence. */
function abbreviated(source, stop) {
  const match = WORD_BEFORE.exec(source.slice(Math.max(0, stop - 24), stop));
  if (!match) return false;
  const token = match[0];
  // A single capital is an initial — "J. R. R. Tolkien" is one name, not three sentences.
  if (token.length === 1) return isUpper(token);
  return ABBREVIATIONS.has(token.toLowerCase());
}

/**
 * The character span of each sentence in `text`, trimmed of the whitespace between them.
 *
 * The spans are in order and never overlap, so the whitespace they leave out is exactly what
 * `fill` puts back — which is what lets a highlight be a background on a span rather than a
 * reconstruction of the paragraph.
 *
 * @returns {{start: number, end: number}[]} always at least one span, even for empty text
 */
export function split(text) {
  const source = text || "";
  const spans = [];
  let start = 0;
  for (const match of source.matchAll(STOP)) {
    const stop = match.index;
    if (source[stop] === "." && abbreviated(source, stop)) continue;
    const after = source[stop + match[0].length];
    if (after && isLower(after)) continue;
    const body = match[0].replace(/\s+$/, "");
    const end = stop + body.length;
    if (!source.slice(start, end).trim()) continue;
    spans.push({ start, end });
    start = stop + match[0].length;
  }
  const tail = source.slice(start).replace(/\s+$/, "");
  if (tail) spans.push({ start, end: start + tail.length });
  return spans.length ? spans : [{ start: 0, end: source.length }];
}

/**
 * Sentence spans plus where each one starts as a fraction of the block's narration.
 *
 * @returns {{spans: {start: number, end: number}[], starts: number[]}}
 */
export function measure(text) {
  const spans = split(text);
  const total = spans.reduce((sum, span) => sum + (span.end - span.start), 0) || 1;
  const starts = [];
  let running = 0;
  for (const span of spans) {
    starts.push(running / total);
    running += span.end - span.start;
  }
  return { spans, starts };
}

/** Which sentence is being spoken `fraction` of the way through the block. */
export function sentenceAt(measured, fraction) {
  // A block outside the loaded text window has no measurement, and "the first sentence" is the only
  // honest answer — the alternative is throwing on a position the reader is perfectly entitled to
  // hold while the text catches up.
  const starts = measured ? measured.starts : [];
  const at = Number.isFinite(fraction) ? fraction : 0;
  let found = 0;
  for (let index = 0; index < starts.length; index += 1) {
    if (starts[index] <= at) found = index;
  }
  return found;
}

/** How far through the block a sentence begins, 0..1. */
export function startOf(measured, index) {
  const starts = measured ? measured.starts : [];
  if (!starts.length) return 0;
  return starts[Math.min(starts.length - 1, Math.max(0, index || 0))];
}

/**
 * Rebuild `node` as one `<span class="br-s">` per sentence.
 *
 * Every paragraph is wrapped once, when it is rendered, rather than the current one being rewrapped
 * as narration moves: the spans carry no styling that changes metrics, so the layout is identical to
 * the bare text, and highlighting is then a class toggle that cannot reflow the page — which matters
 * a great deal in reader mode, where a reflow is a re-pagination.
 */
export function fill(node, text) {
  const source = text || "";
  const parts = [];
  let at = 0;
  split(source).forEach(({ start, end }, index) => {
    if (start > at) parts.push(source.slice(at, start));
    const span = document.createElement("span");
    span.className = "br-s";
    span.dataset.s = String(index);
    span.textContent = source.slice(start, end);
    parts.push(span);
    at = end;
  });
  if (at < source.length) parts.push(source.slice(at));
  node.replaceChildren(...parts);
}

/** Mark one sentence inside a paragraph built by `fill`, and unmark the rest. */
export function mark(node, index) {
  if (!node) return;
  for (const span of node.children) {
    span.classList.toggle("is-current", Number(span.dataset.s) === index);
  }
}
