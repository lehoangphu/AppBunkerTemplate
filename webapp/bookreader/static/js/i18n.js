/* Bilingual interface for the Book Reader — English and Vietnamese.
 *
 * The app narrates Vietnamese books, so the people using it most are reading a Vietnamese interface
 * everywhere else. This translates the *chrome*: headings, buttons, status lines, notes and empty
 * states. It deliberately does not touch a book's own title, author or text, which belong to the
 * book and are not the app's to rewrite.
 *
 * Static text carries a `data-i18n` key (or `data-i18n-ph` for a placeholder, `data-i18n-title` for
 * a tooltip, `data-i18n-aria` for an accessible label) that `applyStatic` fills in; strings built at
 * runtime go through `t(key)` or `tf(key, params)`. `applyStatic` is idempotent, so switching
 * language is: set it, re-apply, redraw whatever was generated.
 *
 * The first visit defaults to Vietnamese. An explicit choice is remembered in a cookie and always
 * wins, so returning English readers stay in English.
 */

const COOKIE = "br_uilang";
const DEFAULT_LANG = "vi";
export const LANGS = ["en", "vi"];

const STRINGS = {
  en: {
    "hero.title": "Book Reader",
    "hero.lede":
      "Upload a book and listen to it read aloud — then pause any time to talk about it with an AI "
      + "that knows exactly how far you have got, and never spoils what comes next.",

    "uilang.aria": "Interface language",

    "drop.title": "Add a book",
    "drop.hint": "Drop an EPUB, PDF, Word or text file here, or click to choose one. Up to 32 MB.",
    "signin.link": "Sign in",
    "signin.rest": "to add books of your own and choose who can see them.",

    "shelf.mine": "Your books",
    "shelf.mineEmpty":
      "You haven't added a book yet. Anything you add starts private — only you can see it until "
      + "you make it public.",
    "shelf.public": "Public books",
    "shelf.library": "Library",
    "shelf.publicEmpty": "No public books yet.",
    "shelf.count": "{n} book",
    "shelf.countPlural": "{n} books",

    "book.meta": "{format} · {passages} passages · about {minutes} min",
    "book.readAria": "{percent}% read",
    "share.button": "Share",
    "share.aria": "Share “{title}”",
    "share.title": "Share “{title}”",
    "share.close": "Close sharing",
    "share.loading": "Preparing the link…",
    "share.copy": "Copy link",
    "share.copied": "Link copied",
    "share.copyFailed": "Select and copy the link below.",
    "share.hint": "Scan the QR code or send this link to open the book directly.",
    "share.private":
      "This book is private. Only you can open this link until you make the book public.",

    "vis.public": "Public",
    "vis.private": "Private",
    "vis.makePublic": "Make public",
    "vis.makePrivate": "Make private",
    "vis.makePublicHint": "Let everyone see and listen to this book",
    "vis.makePrivateHint": "Stop sharing this book with everyone",

    "upload.reading": "Reading “{name}” — this can take a moment for a long book…",
    "upload.added": "Added “{title}”.",
    "upload.failed": "Upload failed ({status}).",
    "request.failed": "Request failed ({status}).",

    "reader.back": "← Library",
    "reader.enter": "Reader mode",
    "reader.enterHint": "Read full screen, a page at a time",
    "title.edit": "Edit title",
    "title.editAria": "Edit the title of “{title}”",
    "title.label": "Book title",
    "title.save": "Save",
    "title.cancel": "Cancel",
    "title.required": "Enter a title.",

    "ctl.chapter": "Chapter",
    "ctl.prevChapterHint": "Previous chapter",
    "ctl.nextChapterHint": "Next chapter",
    "ctl.back30Hint": "Back 30 passages",
    "ctl.fwd30Hint": "Forward 30 passages",
    "ctl.play": "▶ Play",
    "ctl.pause": "❚❚ Pause",

    "speed.label": "Speed",
    "option.voice": "Voice",
    "btn.contents": "☰ Contents",
    "btn.outline": "☰ Outline",
    "btn.discuss": "Discuss with AI",

    "toc.contents": "Contents",
    "toc.outline": "Outline",
    "toc.close": "Close contents",
    "toc.filter": "Find a chapter",
    "toc.empty": "No chapter matches that.",
    "toc.generated":
      "This book carries no chapters of its own, so these are evenly spaced marks labelled with "
      + "the words they start on.",
    "toc.section": "Section {n}",

    "status.ready": "Ready",
    "status.resumed": "Resuming where you left off",
    "status.playing": "Playing",
    "status.paused": "Paused",
    "status.loading": "Loading…",
    "status.finished": "Finished",
    "status.position": "Passage {idx} of {total} · {percent}%",
    "status.none": "—",

    "block.jump": "Jump here",

    "discussion.label": "Discussion mode",
    "discussion.empty":
      "Narration is paused. Just talk — ask anything about the book so far, and interrupt any "
      + "time. It only knows what you have already heard.",
    "btn.resume": "Resume listening",
    "btn.forget": "Forget this discussion",

    "turn.you": "You",
    "turn.companion": "Companion",
    "live.off": "Off",
    "live.connecting": "Connecting…",
    "live.listening": "Listening…",
    "live.thinking": "Thinking…",
    "live.speaking": "Speaking…",
    "live.error": "Error",
    "live.disconnected": "Disconnected",
    "live.unavailable": "Unavailable",
    "live.wentWrong": "Something went wrong.",
    "live.needMic": "I need permission to use the microphone before we can talk.",
    "live.failed": "The discussion could not be started.",
    "live.connFailed": "The discussion connection failed.",
    "live.connClosed": "The discussion connection closed.",

    "note.noNarration":
      "Narration is unavailable because Azure Speech is not configured on this server — you can "
      + "still read along below.",
    "note.noDiscussion":
      "Discussion mode is unavailable because the Azure OpenAI realtime model is not configured "
      + "on this server.",
    "note.noLibrary":
      "The library is unavailable because the database is not reachable, so books cannot be "
      + "uploaded or listed right now. Everything else on the site still works.",

    "rm.exit": "Leave reader mode",
    "rm.more": "Reading options",
    "rm.fontSize": "Text size",
    "rm.smaller": "Smaller text",
    "rm.larger": "Larger text",
    "rm.prev": "Previous page",
    "rm.next": "Next page",
    "rm.play": "Play",
    "rm.pause": "Pause",
    "rm.page": "Page {page} of {pages}",
    "rm.hint": "Tap the edges or swipe to turn the page.",
  },

  vi: {
    "hero.title": "Trình đọc sách",
    "hero.lede":
      "Tải sách lên và nghe đọc thành tiếng — có thể dừng bất cứ lúc nào để trò chuyện với AI, "
      + "vốn biết chính xác bạn đã đọc tới đâu và không bao giờ tiết lộ nội dung phía trước.",

    "uilang.aria": "Ngôn ngữ giao diện",

    "drop.title": "Thêm sách",
    "drop.hint": "Kéo thả tệp EPUB, PDF, Word hoặc văn bản vào đây, hoặc bấm để chọn. Tối đa 32 MB.",
    "signin.link": "Đăng nhập",
    "signin.rest": "để thêm sách của riêng bạn và chọn ai được xem.",

    "shelf.mine": "Sách của bạn",
    "shelf.mineEmpty":
      "Bạn chưa thêm cuốn sách nào. Mọi cuốn bạn thêm đều ở chế độ riêng tư — chỉ mình bạn thấy "
      + "cho tới khi bạn công khai nó.",
    "shelf.public": "Sách công khai",
    "shelf.library": "Thư viện",
    "shelf.publicEmpty": "Chưa có sách công khai nào.",
    "shelf.count": "{n} cuốn sách",
    "shelf.countPlural": "{n} cuốn sách",

    "book.meta": "{format} · {passages} đoạn · khoảng {minutes} phút",
    "book.readAria": "đã đọc {percent}%",
    "share.button": "Chia sẻ",
    "share.aria": "Chia sẻ “{title}”",
    "share.title": "Chia sẻ “{title}”",
    "share.close": "Đóng cửa sổ chia sẻ",
    "share.loading": "Đang chuẩn bị liên kết…",
    "share.copy": "Sao chép liên kết",
    "share.copied": "Đã sao chép liên kết",
    "share.copyFailed": "Hãy chọn và sao chép liên kết bên dưới.",
    "share.hint": "Quét mã QR hoặc gửi liên kết này để mở sách trực tiếp.",
    "share.private":
      "Sách này đang ở chế độ riêng tư. Chỉ bạn mở được liên kết cho đến khi công khai sách.",

    "vis.public": "Công khai",
    "vis.private": "Riêng tư",
    "vis.makePublic": "Công khai",
    "vis.makePrivate": "Chuyển riêng tư",
    "vis.makePublicHint": "Cho mọi người xem và nghe cuốn sách này",
    "vis.makePrivateHint": "Ngừng chia sẻ cuốn sách này với mọi người",

    "upload.reading": "Đang đọc “{name}” — sách dài có thể mất một lát…",
    "upload.added": "Đã thêm “{title}”.",
    "upload.failed": "Tải lên thất bại ({status}).",
    "request.failed": "Yêu cầu thất bại ({status}).",

    "reader.back": "← Thư viện",
    "reader.enter": "Chế độ đọc",
    "reader.enterHint": "Đọc toàn màn hình, từng trang một",
    "title.edit": "Sửa tiêu đề",
    "title.editAria": "Sửa tiêu đề “{title}”",
    "title.label": "Tiêu đề sách",
    "title.save": "Lưu",
    "title.cancel": "Huỷ",
    "title.required": "Hãy nhập tiêu đề.",

    "ctl.chapter": "Chương",
    "ctl.prevChapterHint": "Chương trước",
    "ctl.nextChapterHint": "Chương sau",
    "ctl.back30Hint": "Lùi 30 đoạn",
    "ctl.fwd30Hint": "Tiến 30 đoạn",
    "ctl.play": "▶ Phát",
    "ctl.pause": "❚❚ Tạm dừng",

    "speed.label": "Tốc độ",
    "option.voice": "Giọng đọc",
    "btn.contents": "☰ Mục lục",
    "btn.outline": "☰ Dàn ý",
    "btn.discuss": "Trò chuyện với AI",

    "toc.contents": "Mục lục",
    "toc.outline": "Dàn ý",
    "toc.close": "Đóng mục lục",
    "toc.filter": "Tìm một chương",
    "toc.empty": "Không có chương nào khớp.",
    "toc.generated":
      "Cuốn sách này không có sẵn mục lục, nên đây là các mốc chia đều, đặt tên theo những từ mở "
      + "đầu của mỗi mốc.",
    "toc.section": "Phần {n}",

    "status.ready": "Sẵn sàng",
    "status.resumed": "Tiếp tục từ chỗ bạn dừng lại",
    "status.playing": "Đang phát",
    "status.paused": "Đã tạm dừng",
    "status.loading": "Đang tải…",
    "status.finished": "Đã xong",
    "status.position": "Đoạn {idx} trên {total} · {percent}%",
    "status.none": "—",

    "block.jump": "Nhảy tới đây",

    "discussion.label": "Chế độ trò chuyện",
    "discussion.empty":
      "Đã tạm dừng đọc. Cứ nói tự nhiên — hỏi bất cứ điều gì về phần sách đã nghe, và có thể ngắt "
      + "lời bất cứ lúc nào. AI chỉ biết những gì bạn đã nghe qua.",
    "btn.resume": "Nghe tiếp",
    "btn.forget": "Xoá cuộc trò chuyện này",

    "turn.you": "Bạn",
    "turn.companion": "Người bạn đọc",
    "live.off": "Tắt",
    "live.connecting": "Đang kết nối…",
    "live.listening": "Đang nghe…",
    "live.thinking": "Đang suy nghĩ…",
    "live.speaking": "Đang nói…",
    "live.error": "Lỗi",
    "live.disconnected": "Đã ngắt kết nối",
    "live.unavailable": "Không khả dụng",
    "live.wentWrong": "Đã có lỗi xảy ra.",
    "live.needMic": "Tôi cần quyền dùng micrô trước khi chúng ta có thể trò chuyện.",
    "live.failed": "Không bắt đầu được cuộc trò chuyện.",
    "live.connFailed": "Kết nối trò chuyện thất bại.",
    "live.connClosed": "Kết nối trò chuyện đã đóng.",

    "note.noNarration":
      "Không đọc thành tiếng được vì máy chủ chưa cấu hình Azure Speech — bạn vẫn có thể đọc chữ "
      + "bên dưới.",
    "note.noDiscussion":
      "Không dùng được chế độ trò chuyện vì máy chủ chưa cấu hình mô hình realtime của Azure "
      + "OpenAI.",
    "note.noLibrary":
      "Không dùng được thư viện vì không kết nối được cơ sở dữ liệu, nên hiện chưa thể tải lên "
      + "hay liệt kê sách. Mọi thứ khác trên trang vẫn hoạt động.",

    "rm.exit": "Thoát chế độ đọc",
    "rm.more": "Tuỳ chọn đọc",
    "rm.fontSize": "Cỡ chữ",
    "rm.smaller": "Chữ nhỏ hơn",
    "rm.larger": "Chữ lớn hơn",
    "rm.prev": "Trang trước",
    "rm.next": "Trang sau",
    "rm.play": "Phát",
    "rm.pause": "Tạm dừng",
    "rm.page": "Trang {page} trên {pages}",
    "rm.hint": "Chạm vào mép màn hình hoặc vuốt để lật trang.",
  },
};

function readCookie(name) {
  try {
    const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
    return match ? decodeURIComponent(match[1]) : "";
  } catch {
    return "";
  }
}

/** The language to start in: an explicit past choice, otherwise Vietnamese. */
function initialLang() {
  const chosen = readCookie(COOKIE);
  if (LANGS.includes(chosen)) return chosen;
  return DEFAULT_LANG;
}

let current = initialLang();

export function getLang() {
  return current;
}

export function setLang(lang) {
  current = LANGS.includes(lang) ? lang : DEFAULT_LANG;
  try {
    document.cookie = `${COOKIE}=${current}; max-age=31536000; path=/; SameSite=Lax`;
  } catch {
    /* The choice then lasts for this page view only, which is better than failing. */
  }
  document.documentElement.lang = current;
}

export function t(key) {
  const table = STRINGS[current] || STRINGS[DEFAULT_LANG];
  if (key in table) return table[key];
  // Falling back to the default table rather than to the key itself: a string added in English and
  // not yet translated should read as English, not as "shelf.publicEmpty".
  const fallback = STRINGS[DEFAULT_LANG];
  return key in fallback ? fallback[key] : key;
}

/** Like t(), but substitutes {name} placeholders from params. */
export function tf(key, params = {}) {
  return t(key).replace(/\{(\w+)\}/g, (whole, name) =>
    name in params ? params[name] : whole,
  );
}

/** Fill every static node that declared a key. Safe to call repeatedly (on every toggle). */
export function applyStatic(root = document) {
  for (const node of root.querySelectorAll("[data-i18n]")) {
    node.textContent = t(node.getAttribute("data-i18n"));
  }
  for (const node of root.querySelectorAll("[data-i18n-ph]")) {
    node.setAttribute("placeholder", t(node.getAttribute("data-i18n-ph")));
  }
  for (const node of root.querySelectorAll("[data-i18n-title]")) {
    node.setAttribute("title", t(node.getAttribute("data-i18n-title")));
  }
  for (const node of root.querySelectorAll("[data-i18n-aria]")) {
    node.setAttribute("aria-label", t(node.getAttribute("data-i18n-aria")));
  }
  document.documentElement.lang = current;
}

/** "3 books" / "1 book", with the plural rule the language actually has.
 *
 * Vietnamese has no plural inflection, so both keys carry the same string — the point is that the
 * *English* rule lives in the English table instead of in a ternary in the caller, which is what
 * makes adding a third language a data change rather than a code change. */
export function countLabel(total) {
  if (!total) return "";
  return tf(total === 1 ? "shelf.count" : "shelf.countPlural", { n: total });
}
