/* Timer — a chain of countdowns that run one after another.
 *
 * Everything here is client-side: a chain of timers needs no server to tick, so the server is only
 * asked for the built-in chains and for storing the ones a signed-in user saves. That is also what
 * makes the app work with no database and no sign-in — those two capabilities disable only
 * themselves, and the timers keep running.
 */
(function () {
  "use strict";

  const BASE = "/timer";
  const ASSET_VERSION = (function () {
    try {
      return new URL(document.currentScript.src).searchParams.get("v") || "";
    } catch (_e) {
      return "";
    }
  })();
  const LANG_KEY = "timer-lang";
  const VOICE_KEY = "timer-voice-";
  const CHAIN_KEY = "timer-chain";
  const INTRO_KEY = "timer-intro";
  const INTRO_TRANSLATIONS_KEY = "timer-intro-translations";
  const CLOSING_KEY = "timer-closing";
  const SPEED_KEY = "timer-intro-speed";
  const NAME_KEY = "timer-name";
  // Where the chain in the editor came from, when it came from somebody else's saved chain. Kept
  // beside the chain itself because the chain is restored from storage on the next visit, and a
  // chain that comes back editable when it was borrowed is the whole bug this file now prevents.
  const SOURCE_KEY = "timer-source";
  // The query parameter a shared link carries — `/timer?chain=<id>`. It is spelled once here and
  // once in `share.py`; `check_timer_share.py` fails if the two ever disagree, because a drifted
  // name makes every shared link open the app with nothing loaded and no error anywhere.
  const SHARE_PARAM = "chain";
  const SORT_KEY = "timer-explore-sort";
  // How Explore may be ordered. `latest` is the default and matches the server's own default: on a
  // system where nothing has been loaded yet every chain is equally unpopular, so a
  // popular-by-default Explore would show an order that means nothing.
  const SORTS = ["latest", "popular"];
  const DEFAULT_SORT = "latest";
  // The chain's introduction has **no length limit**, so there is no `MAX_INTRO` here any more and  // no `maxlength` on the box. Both used to exist and both were the same mistake: the browser cap
  // stopped the keyboard mid-sentence, and every read of the box `.slice()`d what was already
  // there, so text pasted in before the cap arrived was quietly shortened on the next save. What
  // someone writes to introduce their own session is their decision. `store.MAX_TEXT_ABSOLUTE` is
  // the server's safety valve, and it *refuses* a save past it rather than trimming one, so an
  // over-long introduction is an error the page can show rather than words that vanish.

  // The closing words are now **one box of the user's own text**, exactly like a timer's own
  // introduction. The ids below are what a chain saved before that change carries, and they are kept
  // for one job only: turning such a chain — or a browser copy written by the old page — into the
  // sentence that goes in the box. Nothing writes them any more.
  //
  // The wire format is unchanged (`[{id: "custom", text: "…"}]`), so an old chain still reads and a
  // deployment mid-rollout still agrees with itself. `store.CLOSING_PHRASES` is the same list.
  const CLOSING_PHRASES = ["done", "wellDone", "breathe", "stretch", "gratitude", "seeYou"];
  const CUSTOM_PHRASE = "custom";
  // What the box says before anyone touches it: the sentence the run head has always ended on, plus
  // the one that makes a session feel finished rather than merely stopped. It is *not* stored until
  // the box is edited, so it keeps following the interface language — see `closingDefaulted`.
  const DEFAULT_CLOSING = ["done", "wellDone"];
  // Still read, never written: how many lines an old chain may carry into the box. Mirrors
  // `store.MAX_CLOSING_PARTS`.
  const MAX_CLOSING_PARTS = 8;
  // One box holds the whole ending, so the ceiling is 500 — about a minute of speech, and not the
  // old per-line 200: a chain that had several lines chosen must flatten into it without losing a
  // word. Mirrors `store.MAX_CLOSING_TEXT`.
  const MAX_CLOSING_TEXT = 500;
  // How several stored lines are joined into the one box. A plain space, not the old middle dot:
  // each ready-made line is already a whole sentence, and some engines read “·” out loud as a word.
  const CLOSING_SEPARATOR = " ";

  const STRINGS = {
    vi: {
      "lede": "Xâu nhiều hẹn giờ lại với nhau và chạy liên tiếp — hết cái này tự sang cái kế tiếp.",
      "tab.chain": "Chuỗi hẹn giờ",
      "tab.yours": "Của bạn",
      "tab.explore": "Khám phá",
      "btn.start": "Bắt đầu",
      "btn.pause": "Tạm dừng",
      "btn.resume": "Tiếp tục",
      "btn.restart": "Chạy lại",
      "btn.reset": "Đặt lại",
      "btn.skipIntro": "Bỏ qua",
      "btn.fullscreen": "Toàn màn hình",
      "btn.exitFullscreen": "Thoát",
      "btn.fullscreenAria": "Mở toàn màn hình để soạn thảo",
      "btn.exitFullscreenAria": "Thoát toàn màn hình",
      "btn.add": "＋ Thêm hẹn giờ",
      "btn.new": "＋ Tạo mới",
      "btn.save": "Lưu chuỗi",
      "btn.load": "Sử dụng",
      "btn.delete": "Xoá",
      "btn.remove": "Xoá hẹn giờ",
      "now.idle": "Chưa chạy",
      "now.done": "Đã xong toàn bộ chuỗi",
      "now.paused": "Đang tạm dừng",
      "now.intro": "Đang đọc lời giới thiệu…",
      "now.step": "Bước {n}/{total}",
      "now.next": "Kế tiếp: {label}",
      "now.last": "Bước cuối",
      "intro.heading": "Lời giới thiệu",
      "intro.hint": "Nội dung này được đọc chậm rãi trước khi chuỗi bắt đầu. Để trống nếu không cần.",
      "intro.placeholder": "Ví dụ: Chào mừng bạn đến với buổi tập hôm nay…",
      "intro.unavailable": "Trình duyệt này không đọc được văn bản, nên chuỗi sẽ chạy ngay.",
      "intro.reading": "Đang đọc lời giới thiệu — nhấn “Bỏ qua” để chạy timer ngay.",
      "speed.label": "Tốc độ đọc",
      "speed.slower": "Đọc chậm hơn",
      "speed.faster": "Đọc nhanh hơn",
      "speed.hint": "Áp dụng cho lời giới thiệu chung và lời giới thiệu của từng hẹn giờ.",
      "voice.label": "Giọng đọc",
      "chain.empty": "Chưa có hẹn giờ nào. Nhấn “Thêm hẹn giờ” để bắt đầu.",
      "chain.total": "Tổng cộng: {time} · {n} hẹn giờ",
      "step.default": "Hẹn giờ {n}",
      "step.intro": "Giới thiệu hẹn giờ này",
      "step.introPlaceholder": "Nhập lời hướng dẫn — sẽ được đọc chậm rãi khi hẹn giờ này bắt đầu.",
      "step.sound": "Âm báo sắp hết giờ",
      "step.soundHint": "Phát khi còn 10 giây",
      "btn.preview": "Nghe thử",
      "sound.none": "Không có",
      "sound.temple": "Chuông chùa",
      "sound.bowl": "Chuông xoay",
      "sound.handbell": "Chuông nhỏ",
      "sound.chime": "Chuông gió",
      "sound.beep": "Tiếng bíp",
      "unit.hours": "Giờ",
      "unit.minutes": "Phút",
      "unit.seconds": "Giây",
      "speak.start": "{name}, {duration} bắt đầu.",
      "speak.hour": "{n} giờ",
      "speak.hours": "{n} giờ",
      "speak.minute": "{n} phút",
      "speak.minutes": "{n} phút",
      "speak.second": "{n} giây",
      "speak.seconds": "{n} giây",
      "name.heading": "Tên chuỗi",
      "name.saved": "Đã lưu tên.",
      "save.needName": "Hãy đặt tên cho chuỗi.",
      "save.needSteps": "Hãy thêm ít nhất một hẹn giờ.",
      "save.needSignIn": "Hãy đăng nhập để lưu chuỗi.",
      "save.unavailable": "Hiện chưa lưu được — kho lưu trữ không khả dụng.",
      "save.ok": "Đã lưu “{name}”.",
      "save.autosaved": "Đã tự động lưu.",
      "save.failed": "Không lưu được chuỗi.",
      "yours.heading": "Chuỗi của bạn",
      "yours.hint": "Chỉ bạn sửa và xoá được những chuỗi này. Người khác chỉ xem và dùng.",
      "yours.empty": "Bạn chưa lưu chuỗi nào.",
      "yours.signIn": "Hãy đăng nhập để lưu và mở lại các chuỗi của bạn.",
      "yours.unavailable": "Chuỗi đã lưu hiện không khả dụng.",
      "yours.favHeading": "Chuỗi ưa thích",
      "yours.favEmpty": "Chưa có chuỗi ưa thích. Bấm hình ngôi sao ở mục Khám phá để đánh dấu.",
      "explore.heading": "Chuỗi của mọi người",
      "explore.hint": "Tất cả các chuỗi do người dùng tạo ra. Bạn có thể sử dụng và chạy — lưu lại sẽ tạo bản sao của riêng bạn.",
      "explore.filterAria": "Lọc theo mục đích",
      "explore.sortAria": "Sắp xếp",
      "sort.latest": "Mới nhất",
      "sort.popular": "Phổ biến",
      "explore.uses": "{n} lượt dùng",
      "explore.empty": "Chưa có ai tạo chuỗi nào. Hãy là người đầu tiên.",
      "explore.unavailable": "Hiện chưa xem được các chuỗi trong hệ thống.",
      "explore.all": "Tất cả",
      "explore.by": "của {who}",
      "explore.mine": "của bạn",
      "card.meta": "{n} bước · {time}",
      "confirm.delete": "Xoá chuỗi “{name}”?",
      "confirm.unstar": "Bỏ đánh dấu ưa thích cho “{name}”?",
      "star.add": "Đánh dấu ưa thích",
      "star.remove": "Bỏ đánh dấu ưa thích",
      "star.failed": "Chưa đánh dấu được. Hãy thử lại.",
      "loaded": "Đã sử dụng “{name}”.",
      "loadedCopy": "Đã sử dụng “{name}” — lưu lại sẽ tạo bản sao của riêng bạn.",
      "share.aria": "Chia sẻ “{name}”",
      "share.title": "Chia sẻ",
      "share.heading": "Chia sẻ “{name}”",
      "share.hint": "Quét mã QR để mở chuỗi này, hoặc sao chép đường dẫn rồi gửi cho bạn bè.",
      "share.copy": "Sao chép đường dẫn",
      "share.copied": "Đã sao chép đường dẫn.",
      "share.copyFailed": "Không sao chép tự động được — hãy chọn đường dẫn ở trên và chép lại.",
      "share.close": "Đóng",
      "share.loading": "Đang tạo mã QR…",
      "share.failed": "Chưa tạo được đường dẫn chia sẻ. Hãy thử lại.",
      "share.gone": "Chuỗi này không còn nữa.",
      "share.qrAlt": "Mã QR mở chuỗi “{name}”",
      "link.loading": "Đang mở chuỗi được chia sẻ…",
      "link.failed": "Không mở được chuỗi từ đường dẫn này — có thể nó đã bị xoá.",
      "borrowed.notice": "Đây là chuỗi của {who}. Bạn chạy được nhưng không sửa được.",
      "borrowed.copy": "Tạo bản sao để sửa",
      "borrowed.copied": "Đã tạo bản sao — giờ bạn sửa được, và lưu lại sẽ thành chuỗi của riêng bạn.",
      "closing.heading": "Lời kết thúc",
      "closing.hint": "Nội dung này hiện lên và được đọc khi cả chuỗi đã xong. Để trống nếu không cần.",
      "closing.placeholder": "Ví dụ: Đã xong toàn bộ chuỗi. Bạn đã làm rất tốt.",
      "closing.phrase.done": "Đã xong toàn bộ chuỗi.",
      "closing.phrase.wellDone": "Bạn đã làm rất tốt.",
      "closing.phrase.breathe": "Hãy hít thở sâu một lần nữa.",
      "closing.phrase.stretch": "Từ từ vươn vai và thả lỏng.",
      "closing.phrase.gratitude": "Cảm ơn bạn đã dành thời gian cho chính mình.",
      "closing.phrase.seeYou": "Hẹn gặp lại buổi sau.",
    },
    en: {
      "lede": "Chain several timers together and run them back to back — each one starts the next.",
      "tab.chain": "Timer chain",
      "tab.yours": "Yours",
      "tab.explore": "Explore",
      "btn.start": "Start",
      "btn.pause": "Pause",
      "btn.resume": "Resume",
      "btn.restart": "Run again",
      "btn.reset": "Reset",
      "btn.skipIntro": "Skip",
      "btn.fullscreen": "Full screen",
      "btn.exitFullscreen": "Exit",
      "btn.fullscreenAria": "Expand to full screen for editing",
      "btn.exitFullscreenAria": "Exit full screen",
      "btn.add": "＋ Add timer",
      "btn.new": "＋ Add new",
      "btn.save": "Save chain",
      "btn.load": "Load",
      "btn.delete": "Delete",
      "btn.remove": "Remove timer",
      "now.idle": "Not running",
      "now.done": "Whole chain finished",
      "now.paused": "Paused",
      "now.intro": "Reading the introduction…",
      "now.step": "Step {n}/{total}",
      "now.next": "Next: {label}",
      "now.last": "Last step",
      "intro.heading": "Introduction",
      "intro.hint": "This is read aloud, slowly, before the chain starts. Leave it empty to skip it.",
      "intro.placeholder": "e.g. Welcome to today's session…",
      "intro.unavailable": "This browser cannot read text aloud, so the chain starts straight away.",
      "intro.reading": "Reading the introduction — press “Skip” to start the timers now.",
      "speed.label": "Reading speed",
      "speed.slower": "Read more slowly",
      "speed.faster": "Read faster",
      "speed.hint": "Applies to the chain's introduction and to each timer's own.",
      "voice.label": "Reading voice",
      "chain.empty": "No timers yet. Press “Add timer” to start.",
      "chain.total": "Total: {time} · {n} timers",
      "step.default": "Timer {n}",
      "step.intro": "This timer's introduction",
      "step.introPlaceholder": "Type the guidance — it is read aloud slowly when this timer starts.",
      "step.sound": "End-of-timer sound",
      "step.soundHint": "Plays with 10 seconds left",
      "btn.preview": "Preview",
      "sound.none": "None",
      "sound.temple": "Temple bell",
      "sound.bowl": "Singing bowl",
      "sound.handbell": "Small bell",
      "sound.chime": "Wind chime",
      "sound.beep": "Beeps",
      "unit.hours": "Hours",
      "unit.minutes": "Minutes",
      "unit.seconds": "Seconds",
      "speak.start": "{name}, {duration}, starting.",
      "speak.hour": "{n} hour",
      "speak.hours": "{n} hours",
      "speak.minute": "{n} minute",
      "speak.minutes": "{n} minutes",
      "speak.second": "{n} second",
      "speak.seconds": "{n} seconds",
      "name.heading": "Chain name",
      "name.saved": "Name saved.",
      "save.needName": "Give the chain a name.",
      "save.needSteps": "Add at least one timer.",
      "save.needSignIn": "Sign in to save a chain.",
      "save.unavailable": "Saving is unavailable right now.",
      "save.ok": "Saved “{name}”.",
      "save.autosaved": "Auto-saved.",
      "save.failed": "The chain could not be saved.",
      "yours.heading": "Your chains",
      "yours.hint": "Only you can edit or delete these. Everyone else can view and use them.",
      "yours.empty": "You have not saved any chains yet.",
      "yours.signIn": "Sign in to save chains and reopen them later.",
      "yours.unavailable": "Saved chains are unavailable right now.",
      "yours.favHeading": "Favourites",
      "yours.favEmpty": "No favourites yet. Tap the star on a chain in Explore to keep it here.",
      "explore.heading": "Everyone's chains",
      "explore.hint": "Every chain people have made. Load one and run it — saving it makes your own copy.",
      "explore.filterAria": "Filter by purpose",
      "explore.sortAria": "Sort",
      "sort.latest": "Latest",
      "sort.popular": "Popular",
      "explore.uses": "{n} uses",
      "explore.empty": "Nobody has made a chain yet. Be the first.",
      "explore.unavailable": "Chains are unavailable right now.",
      "explore.all": "All",
      "explore.by": "by {who}",
      "explore.mine": "yours",
      "card.meta": "{n} steps · {time}",
      "confirm.delete": "Delete the chain “{name}”?",
      "confirm.unstar": "Remove “{name}” from your favourites?",
      "star.add": "Add to favourites",
      "star.remove": "Remove from favourites",
      "star.failed": "That could not be saved. Try again.",
      "loaded": "Loaded “{name}”.",
      "loadedCopy": "Loaded “{name}” — saving it makes your own copy.",
      "share.aria": "Share “{name}”",
      "share.title": "Share",
      "share.heading": "Share “{name}”",
      "share.hint": "Scan the QR code to open this chain, or copy the link and send it to a friend.",
      "share.copy": "Copy link",
      "share.copied": "Link copied.",
      "share.copyFailed": "Could not copy automatically — select the link above and copy it.",
      "share.close": "Close",
      "share.loading": "Making the QR code…",
      "share.failed": "The share link could not be made. Try again.",
      "share.gone": "That chain no longer exists.",
      "share.qrAlt": "QR code that opens the chain “{name}”",
      "link.loading": "Opening the shared chain…",
      "link.failed": "That link could not be opened — the chain may have been deleted.",
      "borrowed.notice": "This chain belongs to {who}. You can run it, but not edit it.",
      "borrowed.copy": "Make a copy to edit",
      "borrowed.copied": "Copy made — you can edit it now, and saving makes it your own chain.",
      "closing.heading": "Closing words",
      "closing.hint": "Shown and read aloud once every timer has finished. Leave it empty if you don't need it.",
      "closing.placeholder": "e.g. The whole chain is finished. Well done.",
      "closing.phrase.done": "The whole chain is finished.",
      "closing.phrase.wellDone": "Well done.",
      "closing.phrase.breathe": "Take one more deep breath.",
      "closing.phrase.stretch": "Stretch slowly and let go.",
      "closing.phrase.gratitude": "Thank you for giving yourself this time.",
      "closing.phrase.seeYou": "See you next time.",
    },
  };

  let lang = "vi";
  try {
    const stored = window.localStorage.getItem(LANG_KEY);
    if (stored === "en" || stored === "vi") {
      lang = stored;
    }
  } catch (_e) {
    /* private mode: the default is fine */
  }

  function t(key, vars) {
    const table = STRINGS[lang] || STRINGS.vi;
    let value = table[key];
    if (value === undefined) {
      value = (STRINGS.vi[key] !== undefined) ? STRINGS.vi[key] : key;
    }
    if (vars) {
      Object.keys(vars).forEach(function (name) {
        value = value.split("{" + name + "}").join(String(vars[name]));
      });
    }
    return value;
  }

  function applyStaticI18n() {
    document.documentElement.setAttribute("lang", lang);
    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      el.textContent = t(el.getAttribute("data-i18n"));
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
      el.setAttribute("placeholder", t(el.getAttribute("data-i18n-placeholder")));
    });
    document.querySelectorAll("[data-i18n-aria]").forEach(function (el) {
      el.setAttribute("aria-label", t(el.getAttribute("data-i18n-aria")));
    });
    // The full-screen toggles are labelled from their own state rather than `data-i18n`, because
    // their text depends on whether the box they own is currently expanded.
    refreshFullscreenLabels();
  }

  // --- Elements --------------------------------------------------------------
  const runEl = document.getElementById("tm-run");
  const startBtn = document.getElementById("tm-start");
  const startLabel = startBtn.querySelector(".tm-btn-label");
  const resetBtn = document.getElementById("tm-reset");
  const nowLabel = document.getElementById("tm-now-label");
  const nowTime = document.getElementById("tm-now-time");
  const nowMeta = document.getElementById("tm-now-meta");
  const progress = document.getElementById("tm-progress");
  const listEl = document.getElementById("tm-list");
  const emptyEl = document.getElementById("tm-empty");
  const totalEl = document.getElementById("tm-total");
  const addBtn = document.getElementById("tm-add");
  const introEl = document.getElementById("tm-intro");
  const introPanel = document.getElementById("tm-intro-panel");
  const introNote = document.getElementById("tm-intro-note");
  const closingTextEl = document.getElementById("tm-closing-text");
  const saveName = document.getElementById("tm-save-name");
  const nameNote = document.getElementById("tm-name-note");
  const saveBtn = document.getElementById("tm-save");
  const saveNote = document.getElementById("tm-save-note");
  const exploreEl = document.getElementById("tm-explore");
  const newChainBtn = document.getElementById("tm-new-chain");
  const savedEl = document.getElementById("tm-saved");
  const savedNote = document.getElementById("tm-saved-note");
  const favEl = document.getElementById("tm-fav");
  const favHeading = document.getElementById("tm-fav-heading");
  const favNote = document.getElementById("tm-fav-note");
  const exploreNote = document.getElementById("tm-explore-note");
  const filterEl = document.getElementById("tm-purpose-filter");
  const sortEl = document.getElementById("tm-explore-sort");
  const tmRoot = document.querySelector(".tm");
  const borrowedEl = document.getElementById("tm-borrowed");
  const borrowedText = document.getElementById("tm-borrowed-text");
  const borrowedCopyBtn = document.getElementById("tm-borrowed-copy");
  const shareEl = document.getElementById("tm-share");
  const shareTitle = document.getElementById("tm-share-title");
  const shareImg = document.getElementById("tm-share-img");
  const shareUrlEl = document.getElementById("tm-share-url");
  const shareCopyBtn = document.getElementById("tm-share-copy");
  const shareCloseBtn = document.getElementById("tm-share-close");
  const shareNote = document.getElementById("tm-share-note");
  const langButtons = Array.prototype.slice.call(document.querySelectorAll(".tm-lang-btn"));
  const speedSetupBox = document.getElementById("tm-speed-setup");
  const speedSetupValue = document.getElementById("tm-speed-value");
  const speedSetupDown = document.getElementById("tm-speed-down");
  const speedSetupUp = document.getElementById("tm-speed-up");
  const speedRunBox = document.getElementById("tm-speed-run");
  const speedRunValue = document.getElementById("tm-speed-run-value");
  const speedRunDown = document.getElementById("tm-speed-run-down");
  const speedRunUp = document.getElementById("tm-speed-run-up");
  const voiceSetupBox = document.getElementById("tm-voice-setup");
  const voiceSelect = document.getElementById("tm-voice-select");

  const tabs = {
    chain: { btn: document.getElementById("tm-tab-chain"), panel: document.getElementById("tm-panel-chain") },
    yours: { btn: document.getElementById("tm-tab-yours"), panel: document.getElementById("tm-panel-yours") },
    explore: { btn: document.getElementById("tm-tab-explore"), panel: document.getElementById("tm-panel-explore") },
  };

  // The pinned "＋ Thêm hẹn giờ / Lưu chuỗi" bar. It is `position: fixed`, so it cannot live inside
  // the chain panel and cannot be hidden by that panel's `hidden` — it has to be told separately.
  // Left on, it put chain-building controls over the two library tabs: Add would append a timer to a
  // chain the reader cannot see, and Save would save a chain they are not looking at.
  const addBar = document.querySelector(".tm-addbar");

  // --- State -----------------------------------------------------------------
  const MAX_SECONDS = 24 * 3600 - 1;
  // The per-timer introduction ("Giới thiệu hẹn giờ này") has **no length limit** either, for the
  // same reason as the chain's. It used to be 500 characters — "about a minute of speech, so it is
  // not still being read when the timer it introduces has finished" — which is a real observation
  // and still a poor limit: it is guidance the user is giving themselves, and a timer long enough
  // to want three paragraphs of it is a timer they set. Mirrors `store`, which no longer caps it.

  // Hold-to-repeat on the +/- buttons: long enough that an ordinary tap is never read as a hold,
  // fast enough that a whole hour is a couple of seconds of holding.
  const HOLD_DELAY_MS = 450;
  const HOLD_REPEAT_MS = 90;
  // Text edits are persisted locally immediately, but the named chain is written to the server after
  // the user pauses briefly. This keeps a sentence-sized edit to one request instead of one request
  // per keystroke while still making the latest text durable without a Save click.
  const AUTOSAVE_DEBOUNCE_MS = 700;
  // The closing sound is a *warning*, not a segment: it is played inside the timer it belongs to,
  // when this many seconds are left, and the next timer still starts the instant the current one
  // ends. It used to be a ten-second phase of its own that ran *after* each timer, which made the
  // bell an item in the chain — a thing the run head announced and the total had to account for —
  // rather than simply a sound the timer makes as it runs out.
  const CUE_SECONDS = 10;
  const CUE_MS = CUE_SECONDS * 1000;
  let seq = 0;
  let chain = [];
  let introTranslations = {};
  let translationRevision = 0;
  let introRevision = 0;
  let closingRevision = 0;
  const TRANSLATION_DEBOUNCE_MS = 500;
  let introTranslationTimer = 0;
  let closingTranslationTimer = 0;
  let capabilities = { persists: false, signIn: false, signedIn: false };
  let autoSaveTimer = 0;
  let autoSaveInFlight = false;
  let autoSaveDirty = false;
  // Every chain in the system, which is what Explore shows. There are no built-in chains any more:
  // the app browses what people actually made, and nothing else.
  let exploreChains = [];
  let exploreState = "loading";
  let savedChains = [];
  // The chains this reader has starred in Explore, shown in Yours underneath their own. They arrive
  // in the same answer as `savedChains` on purpose: Yours draws both as one screen, and fetching
  // them separately would leave a window with half a section on it.
  let favouriteChains = [];
  let purposeFilter = "";
  // The chosen order, remembered per browser. A preference someone set once and finds reset on
  // every visit is a control they stop using; the default only applies to a first visit.
  let exploreSort = (function () {
    try {
      const stored = window.localStorage.getItem(SORT_KEY);
      return SORTS.indexOf(stored) === -1 ? DEFAULT_SORT : stored;
    } catch (_e) {
      return DEFAULT_SORT;
    }
  })();

  // `endsAt` is a wall-clock deadline, not a countdown that is decremented. A decremented counter
  // drifts with every missed frame and stops entirely in a backgrounded tab, which is exactly what
  // happens when the phone locks mid-yoga; a deadline is still correct when the tab wakes up.
  //
  // `cued` is whether this step's closing sound has already been played. It is a latch rather than
  // a "is the remaining time under ten seconds" test, because the display is repainted five times a
  // second and that test is true for fifty of those frames — the latch is what makes it one sound.
  const run = {
    status: "idle", index: 0, endsAt: 0, remainingMs: 0, timerId: 0, cued: false, serial: 0,
  };


  function uid() {
    seq += 1;
    return "s" + seq + "-" + Math.random().toString(36).slice(2, 7);
  }

  function clampSeconds(value) {
    if (!isFinite(value)) {
      return 0;
    }
    return Math.max(0, Math.min(MAX_SECONDS, Math.round(value)));
  }

  function fmtClock(totalSeconds) {
    const s = Math.max(0, Math.round(totalSeconds));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = s % 60;
    const pad = function (n) { return n < 10 ? "0" + n : String(n); };
    return pad(h) + ":" + pad(m) + ":" + pad(sec);
  }

  function fmtShort(totalSeconds) {
    const s = Math.max(0, Math.round(totalSeconds));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = s % 60;
    const parts = [];
    if (h) { parts.push(h + "h"); }
    if (m) { parts.push(m + "m"); }
    if (sec || !parts.length) { parts.push(sec + "s"); }
    return parts.join(" ");
  }

  function chainTotal() {
    return chain.reduce(function (sum, step) { return sum + step.seconds; }, 0);
  }

  function defaultLabel(index) {
    return t("step.default", { n: index + 1 });
  }

  function cleanStepTranslations(raw) {
    const result = {};
    if (!raw || typeof raw !== "object") return result;
    ["label", "intro"].forEach(function (field) {
      if (!raw[field] || typeof raw[field] !== "object") return;
      result[field] = {};
      ["vi", "en"].forEach(function (key) {
        if (typeof raw[field][key] === "string" && raw[field][key].trim()) {
          result[field][key] = raw[field][key].trim();
        }
      });
      if (!Object.keys(result[field]).length) delete result[field];
    });
    return result;
  }

  function rememberStepLanguage(step, language) {
    step.translations = cleanStepTranslations(step.translations);
    step.translations.label = step.translations.label || {};
    step.translations.intro = step.translations.intro || {};
    if (step.label.trim()) step.translations.label[language] = step.label.trim();
    else delete step.translations.label[language];
    if (step.intro.trim()) step.translations.intro[language] = step.intro.trim();
    else delete step.translations.intro[language];
  }

  async function translateStepField(step, field, target, sourceLang, source, revision, apply) {
    if (!source || target === sourceLang) return;
    const cached = step.translations && step.translations[field] && step.translations[field][target];
    if (cached) {
      if (revision !== translationRevision) return;
      if (apply !== false) step[field] = cached;
      return;
    }
    const res = await getJson(BASE + "/api/translate", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({ text: source, source: sourceLang, target: target }),
    });
    if (!res.ok || !res.body || typeof res.body.text !== "string" || !res.body.text.trim()
        || revision !== translationRevision
        || (apply === false && (step[field] || "").trim() !== source)) return;
    step.translations = cleanStepTranslations(step.translations);
    step.translations[field] = step.translations[field] || {};
    step.translations[field][target] = res.body.text.trim();
    if (apply !== false) step[field] = res.body.text.trim();
    persistChain();
  }

  function scheduleStepCounterpartTranslation(step, field) {
    if (step.translationTimers && step.translationTimers[field]) {
      window.clearTimeout(step.translationTimers[field]);
    }
    const source = (step[field] || "").trim();
    const sourceLang = lang;
    const target = sourceLang === "vi" ? "en" : "vi";
    // Editing one field must not invalidate translations already queued for the other fields.
    // Language switches still advance the shared revision and cancel work for the old language.
    const revision = translationRevision;
    if (!source) {
      return;
    }
    step.translationTimers = step.translationTimers || {};
    step.translationTimers[field] = window.setTimeout(function () {
      delete step.translationTimers[field];
      translateStepField(step, field, target, sourceLang, source, revision, false)
        .then(function () {
          if (revision === translationRevision) scheduleAutoSave();
        });
    }, TRANSLATION_DEBOUNCE_MS);
  }

  async function translateStepsFor(target, sourceLang, revision) {
    const work = [];
    chain.forEach(function (step) {
      rememberStepLanguage(step, sourceLang);
      ["label", "intro"].forEach(function (field) {
        work.push(translateStepField(step, field, target, sourceLang, step[field], revision));
      });
    });
    await Promise.all(work);
    if (revision === translationRevision && lang === target) renderList();
  }

  // --- Persistence of the working chain --------------------------------------
  // The chain being edited is kept in localStorage, so closing the tab mid-build (or a phone
  // reclaiming the page while the screen is off) does not throw the layout away. It is separate
  // from the saved chains, which are the user's deliberate, named, reopenable ones.
  function persistChain() {
    try {
      window.localStorage.setItem(CHAIN_KEY, JSON.stringify(chain.map(function (step) {
        return {
          label: step.label, seconds: step.seconds, intro: step.intro, sound: step.sound,
          translations: step.translations,
        };
      })));
    } catch (_e) {
      /* storage full or unavailable: the chain simply is not restored next time */
    }
  }

  function autoSaveEligible() {
    return capabilities.persists && capabilities.signedIn && !isReadOnly()
      && !!nameText() && chain.some(function (step) { return step.seconds > 0; });
  }

  function scheduleAutoSave() {
    autoSaveDirty = true;
    if (!autoSaveEligible()) {
      return;
    }
    if (autoSaveTimer) {
      window.clearTimeout(autoSaveTimer);
    }
    autoSaveTimer = window.setTimeout(flushAutoSave, AUTOSAVE_DEBOUNCE_MS);
  }

  async function flushAutoSave() {
    autoSaveTimer = 0;
    if (!autoSaveDirty || !autoSaveEligible()) {
      return;
    }
    if (autoSaveInFlight) {
      return;
    }
    autoSaveDirty = false;
    autoSaveInFlight = true;
    try {
      await saveChain({ automatic: true });
    } finally {
      autoSaveInFlight = false;
      if (autoSaveDirty) {
        scheduleAutoSave();
      }
    }
  }

  function restoreChain() {
    let raw = null;
    try {
      raw = window.localStorage.getItem(CHAIN_KEY);
    } catch (_e) {
      return false;
    }
    if (!raw) {
      return false;
    }
    try {
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed) || !parsed.length) {
        return false;
      }
      chain = parsed.slice(0, 60).map(function (step) {
        return {
          id: uid(),
          label: typeof step.label === "string" ? step.label.slice(0, 80) : "",
          intro: typeof step.intro === "string" ? step.intro : "",
          // A chain stored before the sound was choosable has no `sound` at all, and `soundId`
          // answers the temple bell for it — which is exactly what those chains used to do.
          sound: soundId(step.sound),
          seconds: clampSeconds(Number(step.seconds)),
          translations: cleanStepTranslations(step.translations),
        };
      }).filter(function (step) { return step.seconds > 0; });
      return chain.length > 0;
    } catch (_e) {
      return false;
    }

  }

  // The introduction is kept beside the chain for the same reason: it is part of what the user
  // built, and typing it again after a tab reload would make it not worth typing at all.
  //
  // Nothing here shortens it. These four used to `.slice()` at `MAX_INTRO`, which put the cap on
  // *every* read and write of the box rather than on typing alone — so text that arrived by paste,
  // by import, or from a browser copy written before the cap existed was trimmed the next time the
  // page merely looked at it.
  function introText() {
    return (introEl.value || "").trim();
  }

  function setIntro(value) {
    introEl.value = typeof value === "string" ? value : "";
    persistIntro();
  }

  function persistIntro() {
    try {
      window.localStorage.setItem(INTRO_KEY, introEl.value);
    } catch (_e) {
      /* storage full or unavailable: the intro simply is not restored next time */
    }
  }

  function persistIntroTranslations() {
    try {
      window.localStorage.setItem(INTRO_TRANSLATIONS_KEY, JSON.stringify(introTranslations));
    } catch (_e) {
      /* storage full or unavailable: translations are regenerated when needed */
    }
  }

  function setIntroTranslations(raw) {
    introTranslations = {};
    if (raw && typeof raw === "object") {
      ["vi", "en"].forEach(function (key) {
        if (typeof raw[key] === "string" && raw[key].trim()) {
          introTranslations[key] = raw[key].trim();
        }
      });
    }
    persistIntroTranslations();
  }

  async function translateIntroFor(target, sourceLang, source, saveAfter) {
    if (!source || target === sourceLang || introTranslations[target]) {
      if (introTranslations[target]) setIntro(introTranslations[target]);
      return;
    }
    const requestRevision = introRevision;
    const res = await getJson(BASE + "/api/translate-intro", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({ text: source, source: sourceLang, target: target }),
    });
    if (!res.ok || !res.body || typeof res.body.text !== "string" || !res.body.text.trim()) {
      return;
    }
    if (introRevision !== requestRevision) {
      return;
    }
    introTranslations[target] = res.body.text.trim();
    persistIntroTranslations();
    if (saveAfter) scheduleAutoSave();
    if (lang === target) {
      setIntro(introTranslations[target]);
      scheduleAutoSave();
    }
  }

  function prefetchEditedVoice(text) {
    if (!text || !serverVoiceReady() || !audioCtx) {
      return;
    }
    prefetchVoice({ text: text.trim(), style: "intro" });
  }

  function restoreIntro() {
    try {
      const raw = window.localStorage.getItem(INTRO_KEY);
      if (typeof raw === "string") {
        introEl.value = raw;
      }
    } catch (_e) {
      /* private mode: an empty introduction is fine */
    }
    try {
      const rawTranslations = window.localStorage.getItem(INTRO_TRANSLATIONS_KEY);
      setIntroTranslations(rawTranslations ? JSON.parse(rawTranslations) : {});
    } catch (_e) {
      introTranslations = {};
    }
  }

  // --- The chain's name ------------------------------------------------------
  // One box, and it saves itself. The name used to be typed into a labelled field that was only
  // read when "Lưu chuỗi" was pressed, so a name typed into a tab that was then closed — or
  // reclaimed by a phone with the screen off — was simply gone. It is now committed the moment
  // focus leaves the box, and kept beside the chain and the introduction in localStorage, for
  // exactly the reason those two are: it is part of what the user built.
  //
  // Committing on blur is the whole of "save", because the app has no rename endpoint: a chain is
  // written to the database by the save button, and until then the browser copy *is* the name.
  const MAX_NAME = 120;
  // The last name that was actually committed. "Did this change?" has to be asked against *that*,
  // not against the box's own value a moment ago: by the time `commitName` runs it has already
  // decided what the value is, so comparing the two can only ever answer "no".
  let committedName = "";

  function nameText() {
    return (saveName.value || "").trim().slice(0, MAX_NAME);
  }

  function persistName() {
    try {
      window.localStorage.setItem(NAME_KEY, nameText());
    } catch (_e) {
      /* storage full or unavailable: the name simply is not restored next time */
    }
  }

  function setName(value) {
    saveName.value = typeof value === "string" ? value.slice(0, MAX_NAME) : "";
    committedName = nameText();
    note(nameNote, "", false);
    persistName();
  }

  /** Commit what is in the box: normalise it, store it, and say so — but only when it actually
   *  changed. A confirmation that appears every time focus passes through an untouched field is
   *  noise, and noise is what stops people reading the line that matters. */
  function commitName() {
    const text = nameText();
    const changed = text !== committedName;
    committedName = text;
    saveName.value = text;
    persistName();
    scheduleAutoSave();
    note(nameNote, changed && text ? t("name.saved") : "", false);
  }

  function restoreName() {
    try {
      const raw = window.localStorage.getItem(NAME_KEY);
      if (typeof raw === "string") {
        saveName.value = raw.slice(0, MAX_NAME);
      }
    } catch (_e) {
      /* private mode: an unnamed chain is fine */
    }
    committedName = nameText();
  }

  // The purpose of a chain that was loaded from Explore or from Yours. There is no longer a box for
  // it — the panel is one field, the name — but a chain someone loads and saves is a *copy*, and a
  // copy that quietly loses the purpose the original was filed under would empty the Explore filter
  // one save at a time. It is carried in memory only, and never persisted: a value nobody can see
  // or edit must not outlive the chain it came from.
  let loadedPurpose = "";

  // --- Whose chain is in the editor ------------------------------------------
  // Timer has always let anyone load anyone's chain, and has always refused to let them *write* to
  // it — every write endpoint carries the owner in its own WHERE clause. What the page did not do
  // was say so: the boxes were as editable as ever, so someone could rename a borrowed chain, retime
  // every step and press Save, and the only sign that they had made a copy rather than changed the
  // original was one line of grey text.
  //
  // So a borrowed chain is now read-only on screen. Every box renders as text (`readonly`, not
  // `disabled`: read-only text stays selectable, focusable and readable by a screen reader, where a
  // disabled control is skipped by both), the dials lose their +/− buttons, and Save and Add are
  // gone. **Running it is untouched** — that is what someone opened it for.
  //
  // The one way out is deliberate and is a button: "make a copy to edit" releases the chain into the
  // editor as the user's own draft. Without it the read-only state would have removed the ability to
  // adapt somebody else's chain, which is the thing Explore is for.
  //
  // `borrowed` is `null` for your own work and `{id, name, owner}` for somebody else's. It is
  // persisted beside the chain, because the chain itself is restored on the next visit and a
  // borrowed chain that came back editable would put the whole thing back exactly as it was.
  let borrowed = null;

  function isReadOnly() {
    return borrowed !== null;
  }

  function persistSource() {
    try {
      if (borrowed) {
        window.localStorage.setItem(SOURCE_KEY, JSON.stringify(borrowed));
      } else {
        window.localStorage.removeItem(SOURCE_KEY);
      }
    } catch (_e) {
      /* private mode: the chain simply comes back as an ordinary draft */
    }
  }

  function restoreSource() {
    try {
      const raw = window.localStorage.getItem(SOURCE_KEY);
      if (!raw) {
        return;
      }
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed.id === "string" && parsed.id) {
        borrowed = {
          id: parsed.id,
          name: typeof parsed.name === "string" ? parsed.name : "",
          owner: typeof parsed.owner === "string" ? parsed.owner : "",
        };
      }
    } catch (_e) {
      /* unreadable: an ordinary editable draft is the safe answer */
    }
  }

  /** Record where the chain now in the editor came from. `item` is the chain when it is somebody
   *  else's, and `null` for the user's own work — including a copy they have just taken. */
  function setSource(item) {
    borrowed = item ? { id: item.id, name: item.name || "", owner: item.owner || "" } : null;
    persistSource();
    applyReadOnly();
  }

  function renderBorrowedNotice() {
    if (!borrowed) {
      borrowedEl.hidden = true;
      return;
    }
    borrowedEl.hidden = false;
    borrowedText.textContent = t("borrowed.notice", { who: borrowed.owner || "?" });
    borrowedCopyBtn.textContent = t("borrowed.copy");
  }

  /** Put the whole chain panel into — or out of — read-only, and redraw the parts that are built in
   *  JS. Called whenever the source changes and once at startup. */
  function applyReadOnly() {
    const ro = isReadOnly();
    if (tmRoot) {
      tmRoot.classList.toggle("is-readonly", ro);
    }
    saveName.readOnly = ro;
    introEl.readOnly = ro;
    closingTextEl.readOnly = ro;
    // Hidden *and* disabled. Hidden is what the user sees; disabled is what a keyboard sees, and a
    // control that is only visually gone is still reachable by Tab.
    addBtn.disabled = ro;
    saveBtn.disabled = ro;
    renderBorrowedNotice();
    renderList();
    // The setup pair follows the same rule as Add and Save: a borrowed chain is not the reader's
    // to configure, so both buttons are disabled rather than merely ignored.
    renderSpeed();
  }

  /** Take a copy of the borrowed chain: the same steps, now the user's own draft. Nothing is sent to
   *  the server — the copy exists when they press Save, exactly as it always has. */
  function takeCopy() {
    if (!borrowed) {
      return;
    }
    setSource(null);
    note(saveNote, t("borrowed.copied"), false);
    saveName.focus();
  }

  // --- The closing words -----------------------------------------------------
  // What is shown on the run head and read aloud once every timer has finished, and it is **one box
  // of text** — the same shape as a timer's own "lời hướng dẫn", which is what it was asked to be.
  //
  // It used to be a list of ready-made lines that were chosen from a row of chips, arranged with
  // arrows and removed with a cross: five controls, a preview and an empty-state, to say one
  // sentence. Anyone who wanted their own words had to type them into a box beside all of that
  // anyway, so the picker was a detour around the box it sat next to.
  //
  // **The wire format did not change**: the box is sent as a single `custom` part, and a chain saved
  // by the old page can still carry phrase ids. Custom parts may additionally carry a nested
  // `{vi, en}` translation cache. Keeping that cache on the part means phrase ids continue to
  // localise from the string table and existing database rows need no migration.
  //
  // Kept beside the chain in localStorage, and saved with the chain in the database. Both, on
  // purpose: the browser copy is the answer to "I set this up and closed the tab", and the chain
  // copy is the answer to "this chain ends with these words, whoever runs it".
  //
  // `closingDefaulted` is the one piece of state that is not the box's value. While it is true the
  // box holds wording *we* put there, so it still follows the language buttons and is deliberately
  // **not** persisted — writing it would freeze the default into whichever language happened to be
  // on screen the first time the page was opened. The first keystroke ends that for good.
  let closingDefaulted = true;
  let closingState = [];

  function phraseText(part) {
    if (!part) {
      return "";
    }
    if (part.id === CUSTOM_PHRASE) {
      if (part.translations && typeof part.translations[lang] === "string"
          && part.translations[lang].trim()) {
        return part.translations[lang].trim();
      }
      return (part.text || "").trim();
    }
    return CLOSING_PHRASES.indexOf(part.id) === -1 ? "" : t("closing.phrase." + part.id);
  }

  /** Normalise anything — storage, the server, a client of another version — into stored parts.
   *
   *  Only ever *read* now: the box writes a single `custom` part. `null`/absent means "not
   *  specified", which is a chain saved before the closing words existed, and answers the default.
   *  An explicit empty array is honoured: choosing to say nothing is a real choice. An unknown id is
   *  dropped rather than substituted; there is no phrase that is obviously the right stand-in, and
   *  saying the wrong thing at the end of someone's session is worse than saying one line fewer. */
  function cleanClosing(raw) {
    if (!Array.isArray(raw)) {
      return DEFAULT_CLOSING.map(function (id) { return { id: id }; });
    }
    const parts = [];
    raw.slice(0, MAX_CLOSING_PARTS).forEach(function (item) {
      const part = (typeof item === "string") ? { id: item } : item;
      if (!part || typeof part !== "object") {
        return;
      }
      if (part.id === CUSTOM_PHRASE) {
        const text = typeof part.text === "string" ? part.text.trim().slice(0, MAX_CLOSING_TEXT) : "";
        if (text) {
          const translations = {};
          if (part.translations && typeof part.translations === "object") {
            ["vi", "en"].forEach(function (key) {
              if (typeof part.translations[key] === "string" && part.translations[key].trim()) {
                translations[key] = part.translations[key].trim().slice(0, MAX_CLOSING_TEXT);
              }
            });
          }
          const cleaned = { id: CUSTOM_PHRASE, text: text };
          if (Object.keys(translations).length) cleaned.translations = translations;
          parts.push(cleaned);
        }
        return;
      }
      if (CLOSING_PHRASES.indexOf(part.id) !== -1) {
        parts.push({ id: part.id });
      }
    });
    return parts;
  }

  /** Stored parts as the one sentence that goes in the box. */
  function partsToText(parts) {
    return parts
      .map(phraseText)
      .filter(function (text) { return !!text; })
      .join(CLOSING_SEPARATOR)
      .slice(0, MAX_CLOSING_TEXT);
  }

  /** What the box says before anyone touches it, in the language currently on screen. */
  function defaultClosingText() {
    return partsToText(DEFAULT_CLOSING.map(function (id) { return { id: id }; }));
  }

  /** What is in the box: the whole closing line, shown and spoken exactly as typed. */
  function closingText() {
    return (closingTextEl.value || "").trim().slice(0, MAX_CLOSING_TEXT);
  }

  /** What goes on the wire. An empty box is an empty list — the server reads that as "say nothing",
   *  and only a *missing* key as "this client has no closing words". */
  function closingParts() {
    const text = closingText();
    if (!text) return [];
    if (closingDefaulted) {
      return closingState.map(function (part) { return { id: part.id }; });
    }
    return closingState.map(function (part) {
      if (part.id !== CUSTOM_PHRASE) return { id: part.id };
      const translations = Object.assign({}, part.translations || {});
      const current = translations[lang] || part.text;
      return {
        id: CUSTOM_PHRASE,
        text: current,
        translations: translations,
      };
    });
  }

  function persistClosing() {
    try {
      if (closingDefaulted) {
        // Nothing of the user's to keep, and storing our own default would freeze its language.
        window.localStorage.removeItem(CLOSING_KEY);
      } else {
        window.localStorage.setItem(CLOSING_KEY, JSON.stringify(closingParts()));
      }
    } catch (_e) {
      /* storage full or unavailable: the words simply are not restored next time */
    }
  }

  /** Put a chain's closing words in the box. `raw` absent means "this chain predates them", which
   *  answers the default rather than silently leaving the previous chain's ending attached. */
  function setClosing(raw) {
    if (closingTranslationTimer) {
      window.clearTimeout(closingTranslationTimer);
      closingTranslationTimer = 0;
    }
    closingRevision += 1;
    closingDefaulted = !Array.isArray(raw);
    closingState = closingDefaulted
      ? DEFAULT_CLOSING.map(function (id) { return { id: id }; })
      : cleanClosing(raw);
    closingTextEl.value = partsToText(closingState);
    persistClosing();
    renderRun();
  }

  function restoreClosing() {
    let raw = null;
    try {
      raw = window.localStorage.getItem(CLOSING_KEY);
    } catch (_e) {
      raw = null;
    }
    if (typeof raw !== "string" || !raw) {
      // Never set, or set by a page that had nothing of the user's to keep: the default stands, and
      // stays in step with the language buttons.
      closingDefaulted = true;
      closingState = DEFAULT_CLOSING.map(function (id) { return { id: id }; });
      closingTextEl.value = partsToText(closingState);
      return;
    }
    try {
      // A browser copy written by the old page is a list of phrase ids; one written by this page is
      // a single custom part. Both flatten the same way, so an upgrade keeps the user's ending.
      // An empty array read back must survive as an empty box — that is a choice someone made.
      closingDefaulted = false;
      closingState = cleanClosing(JSON.parse(raw));
      closingTextEl.value = partsToText(closingState);
    } catch (_e) {
      closingDefaulted = true;
      closingState = DEFAULT_CLOSING.map(function (id) { return { id: id }; });
      closingTextEl.value = partsToText(closingState);
    }
  }

  function renderClosingLanguage() {
    closingTextEl.value = partsToText(closingState);
  }

  async function translateClosingFor(target, fallbackSource, revision, saveAfter) {
    if (closingRevision !== revision) return;
    const work = [];
    closingState.forEach(function (part) {
      if (part.id !== CUSTOM_PHRASE || !part.text) return;
      part.translations = part.translations || {};
      let sourceLang = translationSource(part.translations, part.text);
      if (!sourceLang) {
        sourceLang = fallbackSource === "en" ? "en" : "vi";
        part.translations[sourceLang] = part.text;
      }
      if (part.translations[target] || sourceLang === target) return;
      const source = part.translations[sourceLang] || part.text;
      work.push(getJson(BASE + "/api/translate", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ text: source, source: sourceLang, target: target }),
      }).then(function (res) {
        if (closingRevision !== revision || !res.ok || !res.body
            || typeof res.body.text !== "string" || !res.body.text.trim()) return;
        part.translations[target] = res.body.text.trim().slice(0, MAX_CLOSING_TEXT);
      }));
    });
    renderClosingLanguage();
    await Promise.all(work);
    if (closingRevision !== revision) return;
    renderClosingLanguage();
    persistClosing();
    if (saveAfter) scheduleAutoSave();
    renderRun();
  }

  function closingChanged() {
    // The first keystroke makes the box the user's, whatever it happens to say at that moment.
    closingDefaulted = false;
    closingRevision += 1;
    const revision = closingRevision;
    const text = closingText();
    closingState = text
      ? [{ id: CUSTOM_PHRASE, text: text, translations: { [lang]: text } }]
      : [];
    persistClosing();
    prefetchEditedVoice(closingTextEl.value);
    scheduleAutoSave();
    if (closingTranslationTimer) window.clearTimeout(closingTranslationTimer);
    if (text) {
      const sourceLang = lang;
      const target = sourceLang === "vi" ? "en" : "vi";
      closingTranslationTimer = window.setTimeout(function () {
        closingTranslationTimer = 0;
        translateClosingFor(target, sourceLang, revision, true);
      }, TRANSLATION_DEBOUNCE_MS);
    }
    // The run head shows the closing line when a chain has finished, so editing it while looking at
    // a finished run must be visible immediately — otherwise the box appears not to work.
    renderRun();
  }

  // --- Sound and screen ------------------------------------------------------
  // A chain is watched from a mat or a desk, not held in the hand, so the end of a step has to be
  // audible. The AudioContext is created on the Start click because a browser will not let a page
  // make noise before a gesture — building it at load time yields a context stuck in "suspended"
  // and a chain that runs in total silence.
  //
  // **On an iPhone that is not the whole story, and the rest of it is why a chain ran silent there
  // while the same chain on Android was fine.** Two iOS behaviours have no Android equivalent:
  //
  // 1. **The Ring/Silent switch mutes Web Audio.** WebKit gives a page that only uses the Web Audio
  //    API the *ambient* audio session, and ambient audio is silenced by the hardware switch. A
  //    media element is not — which is why BookReader, which narrates through an `<audio>` element,
  //    was never affected, and why Timer only lost its voice when announcements moved from the
  //    device's `speechSynthesis` (also unaffected) to Azure audio played through a buffer source.
  //    A phone kept on silent is the normal state of a phone, so this was not an edge case: it was
  //    every announcement, every run. `navigator.audioSession.type = "playback"` is the supported
  //    way to say "this page *is* what the user is listening to", and playback audio ignores the
  //    switch — which is also what makes it right here rather than merely effective: a timer whose
  //    whole purpose is to be heard is playback, the same way an alarm is.
  // 2. **The session is interrupted, not merely suspended.** Locking the screen, a call arriving or
  //    another app taking the audio session stops the context, and it does **not** come back on its
  //    own. This app is used with the screen face-down, so that is its ordinary path, and every
  //    announcement afterwards was being played into a context that could not make a sound.
  //
  // Both are handled here rather than at the call sites, because every noise the app makes — the
  // bells as much as the voice — goes through this one function.
  let audioCtx = null;

  // How long a line waits for an interrupted context to come back before the device speaks it
  // instead. Polled and bounded on purpose: iOS is allowed to leave `resume()` pending for as long
  // as the session is interrupted, and a late voice is still a voice while a promise that never
  // settles is a chain that goes quiet.
  const AUDIO_RESUME_WAIT_MS = 400;

  function claimPlaybackSession() {
    // Safari 16.4+, and Safari-only today. Claimed before the context is created and again on every
    // resume, because an interruption can hand the session back as ambient.
    try {
      const session = navigator.audioSession;
      if (session && session.type !== "playback") {
        session.type = "playback";
      }
    } catch (_e) {
      /* not supported, or refused: nothing else in the app depends on it */
    }
  }

  function ensureAudio() {
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) {
        return null;
      }
      claimPlaybackSession();
      if (!audioCtx) {
        audioCtx = new Ctx();
      }
      // "anything but running", not "suspended": `interrupted` is iOS's own state and is not in the
      // specification, so testing for `suspended` alone silently skips the case this exists for.
      if (audioCtx.state !== "running") {
        const resuming = audioCtx.resume();
        if (resuming && typeof resuming.catch === "function") {
          resuming.catch(function () { /* no gesture yet; the caller falls back to the device voice */ });
        }
      }
      // Every noise the app makes comes through here, so this is where the recorded cue is made
      // ready: a context has just appeared (or come back from an iOS interruption), and the bell may
      // be due ten seconds from now.
      warmSamples(audioCtx);
      return audioCtx;
    } catch (_e) {
      return null;
    }
  }

  /** Resolves `true` when the context is genuinely running, and `false` when it will not be within
   *  `AUDIO_RESUME_WAIT_MS`. It polls the state rather than awaiting `resume()` for the reason
   *  given above, and it exists so that a line is never handed to a context that cannot play it —
   *  a source started on a stopped context is the worst kind of failure this app has: no sound, no
   *  error, and `onended` never fires either, so even the watchdog learns nothing. */
  function audioRunning() {
    const ctx = ensureAudio();
    if (!ctx) {
      return Promise.resolve(false);
    }
    if (ctx.state === "running") {
      return Promise.resolve(true);
    }
    return new Promise(function (resolve) {
      const until = Date.now() + AUDIO_RESUME_WAIT_MS;
      (function poll() {
        if (!audioCtx) {
          resolve(false);
        } else if (audioCtx.state === "running") {
          resolve(true);
        } else if (Date.now() >= until) {
          resolve(false);
        } else {
          window.setTimeout(poll, 40);
        }
      })();
    });
  }

  // --- The closing sound -----------------------------------------------------
  // Ten seconds before a timer runs out it makes a sound, so someone on a mat with their eyes shut
  // knows to start finishing. The sound is **per timer and optional** — a chain can have a temple
  // bell on the sitting and nothing at all on the rest — and there are several to choose from,
  // because one fixed sound is either right for what you are doing or an irritation for the whole
  // session.
  //
  // Every one of them is *synthesised* rather than shipped as an audio file, for the reason the
  // temple bell was: a struck bronze bell is a set of **inharmonic** partials over a long decay, so
  // one sine with a slow release sounds like a synthesiser holding a note; and a handful of
  // ten-second recordings would be a megabyte fetched over the network at exactly the moment the
  // app must not be waiting for anything. Each voice below is therefore a partial series — its
  // ratios against a fundamental, each with its own gain and its own share of the total decay, so
  // the bright partials fall away first and the low hum is what rings on.
  const SOUND_IDS = ["none", "temple", "bowl", "handbell", "chime", "beep"];
  const DEFAULT_SOUND = "temple";

  // `strikes` is how many times the voice is struck and how far apart, which is the whole
  // difference between a bell (one strike) and a wind chime (several, at different pitches).
  const SOUNDS = {
    // A đại hồng chung — the big cast-bronze bell hung in a Vietnamese temple — voiced against the
    // reference recording named in `timer.md`: one strike, ten seconds, nothing else in it. Three
    // things separate a *large* bell from the small one this used to be, and all three are audible:
    //
    //   * the hum is an octave under the prime and **outlasts everything**, so what is left after a
    //     second or two is a single low note rather than a chord;
    //   * the strike is a broad metallic clang whose upper partials are gone inside a second — a big
    //     bell is bright for an instant and dark for the rest of its ring;
    //   * the hum **blooms after** the strike rather than with it (`attack` per partial), which is
    //     the difference between a bell being hit and a sample being faded up.
    //
    // Its ten-second decay is exactly the lead time, so the tail lands on the finish.
    temple: {
      fundamental: 196,
      seconds: 10,
      strikeRatio: 3.6,
      strikeGain: 0.45,
      strikeSeconds: 0.6,
      strikeQ: 0.5,
      attack: 0.008,
      vibrate: [400, 180, 400],
      partials: [
        { ratio: 0.5, gain: 0.34, decay: 1.00, attack: 0.05, beat: 0.9, end: 0.009 },
        { ratio: 1.0, gain: 0.26, decay: 0.72, attack: 0.025, beat: 1.1, end: 0.005 },
        { ratio: 1.20, gain: 0.13, decay: 0.42, attack: 0.015, beat: 1.5, end: 0.002 },
        { ratio: 1.50, gain: 0.11, decay: 0.32, attack: 0.012, beat: 1.9, end: 0.002 },
        { ratio: 2.00, gain: 0.10, decay: 0.26, attack: 0.010, beat: 2.3, end: 0.002 },
        { ratio: 2.55, gain: 0.06, decay: 0.14, beat: 2.5 },
        { ratio: 3.40, gain: 0.05, decay: 0.09, beat: 3.5 },
        { ratio: 4.55, gain: 0.035, decay: 0.055, beat: 4.5 },
        { ratio: 6.20, gain: 0.025, decay: 0.035, beat: 6.0 },
      ],
    },
    // A rubbed rim rather than a struck one: nearly harmonic partials, almost no strike, and a
    // slow swell in. Quieter and rounder than the bell, for anything being done with eyes closed.
    bowl: {
      fundamental: 320,
      seconds: 9,
      strikeRatio: 3,
      strikeGain: 0.05,
      attack: 0.35,
      vibrate: [300, 200, 300],
      partials: [
        { ratio: 1.0, gain: 0.34, decay: 1.00 },
        { ratio: 2.0, gain: 0.16, decay: 0.72 },
        { ratio: 2.72, gain: 0.10, decay: 0.50 },
        { ratio: 4.0, gain: 0.07, decay: 0.34 },
        { ratio: 5.4, gain: 0.04, decay: 0.20 },
      ],
    },
    // A small handbell: the same inharmonic shape an octave and a half up, over in three seconds.
    // The one to pick when the timer is short and a ten-second tail would outlast it.
    handbell: {
      fundamental: 660,
      seconds: 3,
      strikeRatio: 4,
      strikeGain: 0.22,
      attack: 0.006,
      vibrate: [200, 120, 200],
      partials: [
        { ratio: 0.5, gain: 0.22, decay: 1.00 },
        { ratio: 1.0, gain: 0.30, decay: 0.80 },
        { ratio: 1.18, gain: 0.14, decay: 0.52 },
        { ratio: 1.5, gain: 0.11, decay: 0.36 },
        { ratio: 2.4, gain: 0.07, decay: 0.20 },
      ],
    },
    // Four tubes struck in turn, a pentatonic run so no two land on a dissonance. Same voice as the
    // handbell, thinner, and it is the sequence rather than the timbre that names it.
    chime: {
      fundamental: 523.25,
      seconds: 2.6,
      strikeRatio: 4,
      strikeGain: 0.14,
      attack: 0.005,
      vibrate: [140, 120, 140, 120, 140],
      strikes: [
        { at: 0.00, ratio: 1.0, gain: 1.00 },
        { at: 0.42, ratio: 1.2, gain: 0.85 },
        { at: 0.84, ratio: 1.5, gain: 0.90 },
        { at: 1.26, ratio: 2.0, gain: 0.75 },
      ],
      partials: [
        { ratio: 1.0, gain: 0.26, decay: 1.00 },
        { ratio: 2.76, gain: 0.10, decay: 0.55 },
        { ratio: 5.4, gain: 0.05, decay: 0.28 },
        { ratio: 8.9, gain: 0.03, decay: 0.14 },
      ],
    },
    // Three plain tones. No timbre to like or dislike, which is the point: it is the choice for a
    // kitchen or a workshop, where a bell reads as decoration and a beep reads as information.
    beep: {
      fundamental: 880,
      seconds: 1.1,
      strikeRatio: 0,
      strikeGain: 0,
      attack: 0.008,
      vibrate: [120, 140, 120, 140, 120],
      strikes: [
        { at: 0.00, ratio: 1.0, gain: 1.0 },
        { at: 0.32, ratio: 1.0, gain: 1.0 },
        { at: 0.64, ratio: 1.0, gain: 1.0 },
      ],
      partials: [
        { ratio: 1.0, gain: 0.28, decay: 0.22 },
        { ratio: 2.0, gain: 0.06, decay: 0.14 },
      ],
    },
  };

  function soundId(value) {
    return SOUND_IDS.indexOf(value) >= 0 ? value : DEFAULT_SOUND;
  }

  // --- The temple bell is the recording, not a model of it -------------------
  // Every other voice above is synthesised, for the reasons given there. **The temple bell is not,
  // any more.** The app's owner supplied the ten-second recording of a đại hồng chung that the
  // synthesised voice had been tuned against by ear, so the default cue is now that recording and
  // the synthesis is what plays when it cannot be.
  //
  // Three measured facts are why this is a swap rather than a trade:
  //
  //   * it is **10.008 s long** — the cue's lead time to within 8 ms — so its tail still lands on
  //     the finish, which is the property the synthesised voice's per-partial decay shares exist to
  //     produce. The strike is 200 ms into the file, so the bell is struck 200 ms after the cue;
  //     nothing is trimmed, because clipping the onset of a struck bell is audible and 200 ms is not.
  //   * it peaks at **0.48**, so `gain` lifts it to about the ceiling a synthesised strike reaches
  //     rather than leaving it the one sound anybody has to change the volume for.
  //   * it is **94 KB**. Six ten-second recordings would have been the megabyte that made
  //     synthesising all of them right; that argument was never about *one* of them.
  //
  // **The synthesised voice is kept, not replaced.** It is what plays when the recording has not
  // arrived — a first run that reaches the cue before the fetch lands, a page opened offline, a
  // browser that will not decode mp3. A cue that is a slightly different bell is still a cue; a cue
  // that is silence is the feature gone, and this is a sound someone lying on a mat is relying on.
  const SAMPLES = {
    temple: { url: BASE + "/static/audio/temple-bell.mp3", gain: 1.5 },
  };
  // Bounded for the same reason the voice fetch is: a request that never answers must never be able
  // to hold anything back. Missing the deadline only means this cue is synthesised.
  const SAMPLE_FETCH_TIMEOUT_MS = 12000;

  const sampleBytes = new Map();    // id -> ArrayBuffer; needs no AudioContext, so it can start early
  const sampleBuffers = new Map();  // id -> AudioBuffer; decoded as soon as there is a context
  const sampleFetching = new Set();
  const sampleDecoding = new Set();

  /** Decode what `fetchSample` collected, once there is a context to decode with.
   *
   *  `decodeAudioData` **detaches** the ArrayBuffer it is given, so it is handed a copy — otherwise
   *  one failed decode, or a context replaced after an iOS interruption, would leave nothing to try
   *  again with and the recording would be gone for the rest of the session. */
  function decodeSample(which, ctx) {
    const bytes = sampleBytes.get(which);
    if (!ctx || !bytes || sampleBuffers.has(which) || sampleDecoding.has(which)) {
      return;
    }
    sampleDecoding.add(which);
    const done = function (buffer) {
      sampleDecoding.delete(which);
      if (buffer) {
        sampleBuffers.set(which, buffer);
      }
    };
    try {
      // The callback form as well as the promise, exactly as the voice path does it: Safari only
      // grew the promise form recently and is a browser this app is used in.
      const out = ctx.decodeAudioData(bytes.slice(0), done, function () { done(null); });
      if (out && typeof out.then === "function") {
        out.then(done, function () { done(null); });
      }
    } catch (_e) {
      done(null);
    }
  }

  /** The bytes for one sample, fetched at most once. It never rejects into anything: a failure
   *  simply leaves the id undecoded, and every cue falls through to the synthesised voice. */
  function fetchSample(which) {
    const spec = SAMPLES[which];
    if (!spec || sampleBytes.has(which) || sampleFetching.has(which)) {
      return;
    }
    sampleFetching.add(which);
    const controller = (typeof window.AbortController === "function") ? new window.AbortController() : null;
    const timer = window.setTimeout(function () {
      if (controller) { try { controller.abort(); } catch (_e) { /* ignore */ } }
    }, SAMPLE_FETCH_TIMEOUT_MS);
    fetch(spec.url, controller ? { signal: controller.signal } : undefined)
      .then(function (res) {
        if (!res.ok) {
          throw new Error("sample " + res.status);
        }
        return res.arrayBuffer();
      })
      .then(function (bytes) {
        sampleBytes.set(which, bytes);
        // Decode straight away if a context already exists, rather than waiting for the next call
        // into `ensureAudio` — which, mid-run, may not come before the cue does.
        decodeSample(which, audioCtx);
      })
      .catch(function () { /* synthesised instead; never fatal, never silent */ })
      .then(function () {
        window.clearTimeout(timer);
        sampleFetching.delete(which);
      });
  }

  /** Get each sample as far as it can go: the bytes need no gesture, the decode needs a context.
   *  Called once the page has settled and again from `ensureAudio`, because the cue can fire within
   *  ten seconds of Start and must not be waiting on a network round trip when it does. */
  function warmSamples(ctx) {
    Object.keys(SAMPLES).forEach(function (which) {
      fetchSample(which);
      decodeSample(which, ctx);
    });
  }

  function stepSound(step) {
    return soundId(step && step.sound);
  }

  // Kept so a pause or a reset can silence a sound that is still ringing; a ten-second tail that
  // outlives the run it belongs to is the one way this could become annoying.
  let soundVoice = null;

  function stopSound() {
    const ctx = audioCtx;
    if (!soundVoice || !ctx) {
      soundVoice = null;
      return;
    }
    const voice = soundVoice;
    soundVoice = null;
    try {
      const now = ctx.currentTime;
      voice.master.gain.cancelScheduledValues(now);
      voice.master.gain.setValueAtTime(Math.max(0.0001, voice.master.gain.value), now);
      voice.master.gain.exponentialRampToValueAtTime(0.0001, now + 0.18);
      voice.nodes.forEach(function (node) {
        try { node.stop(now + 0.22); } catch (_e) { /* already stopped */ }
      });
    } catch (_e) {
      /* the sound is a nicety: never let silencing it break the run */
    }
  }

  /** One strike of `spec` at `t0`, into `master`. Appends its nodes to `nodes`. */
  function strikeVoice(ctx, spec, master, nodes, t0, frequency, level) {
    spec.partials.forEach(function (partial) {
      // Two oscillators a fraction of a hertz apart per partial: real bells beat slowly as their
      // modes drift against each other, and a single oscillator per partial sounds sterile. A
      // partial may name its own `beat`, because on a big bell the low hum warbles about once a
      // second while the bright partials are a rough cluster — one rate for both is neither.
      const beat = typeof partial.beat === "number" ? partial.beat : 0.6;
      // …and its own attack. A large bell's hum *blooms after* the strike instead of arriving with
      // it, which is the difference between a bell being hit and a recording being faded up.
      const attack = typeof partial.attack === "number" ? partial.attack : spec.attack;
      // The pair is deliberately **not** an even split. Two equal sines a beat apart cancel
      // *completely* twice per cycle, and from about seven seconds in the hum is the only partial
      // still ringing — so an even split is a bell that goes silent and comes back roughly once a
      // second for the last third of its life. Measured: the quietest 100 ms of the tail fell to a
      // twentieth of the loudest. Real modes are never that evenly matched; 72/28 leaves a warble
      // about 7 dB deep with a floor under it, which is a bell breathing rather than stuttering.
      [{ offset: -beat / 2, share: 0.72 }, { offset: beat / 2, share: 0.28 }].forEach(function (side) {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.value = (frequency * partial.ratio) + side.offset;
        // The attack is spent *out of* the partial's share of the decay, not added to it, so a
        // voice lasts exactly `seconds` however slowly its partials come in — which is what keeps
        // the temple bell's tail landing on the finish rather than a sixth of a second past it.
        const decay = Math.max(0.12, (spec.seconds * partial.decay) - attack);
        const peak = partial.gain * level * side.share;
        // Where the decay ramp *ends*, and it matters more than it looks. An exponential ramp is a
        // straight line in decibels, so running one from 0.17 down to the old fixed 0.0001 spends
        // 64 dB: two thirds of the way through its ten seconds the bell is 40 dB down and nobody
        // can hear it, which made "a ten-second bell" true only on paper. A real bell of this size
        // loses more like 35–40 dB in that time, so a partial that is meant to *ring on* names a
        // floor instead. Clamped under the peak, because a floor above it would invert the ramp.
        const floor = Math.min(peak / 2, Math.max(0.0001, (partial.end || 0) * level * side.share));
        gain.gain.setValueAtTime(0.0001, t0);
        gain.gain.exponentialRampToValueAtTime(peak, t0 + attack);
        gain.gain.exponentialRampToValueAtTime(floor, t0 + attack + decay);
        osc.connect(gain);
        gain.connect(master);
        osc.start(t0);
        osc.stop(t0 + attack + decay + 0.05);
        nodes.push(osc);
      });
    });

    // The strike itself: a short filtered noise burst. Without it a bell fades in rather than being
    // hit, which is the difference between a bell and a drone. A bowl is rubbed and a beep is not
    // struck at all, so both ask for (almost) none of it. Its length and bandwidth are per voice:
    // a temple bell's clang is broad and lasts a good half second, a handbell's is a tick.
    if (!spec.strikeGain) {
      return;
    }
    try {
      const length = Math.floor(ctx.sampleRate * (spec.strikeSeconds || 0.25));
      const buffer = ctx.createBuffer(1, length, ctx.sampleRate);
      const data = buffer.getChannelData(0);
      for (let i = 0; i < length; i += 1) {
        const fade = 1 - (i / length);
        data[i] = (Math.random() * 2 - 1) * fade * fade * fade;
      }
      const strike = ctx.createBufferSource();
      strike.buffer = buffer;
      const band = ctx.createBiquadFilter();
      band.type = "bandpass";
      band.frequency.value = frequency * (spec.strikeRatio || 4);
      band.Q.value = typeof spec.strikeQ === "number" ? spec.strikeQ : 0.8;
      const strikeGain = ctx.createGain();
      strikeGain.gain.value = spec.strikeGain * level;
      strike.connect(band);
      band.connect(strikeGain);
      strikeGain.connect(master);
      strike.start(t0);
      nodes.push(strike);
    } catch (_e) {
      /* no strike transient: the partials alone still read as a bell */
    }
  }

  /** Play the recording for `which`, if one is decoded and ready. Returns whether it did, so
   *  `playSound` can fall through to the synthesised voice when it did not. */
  function playSample(which, ctx) {
    const spec = SAMPLES[which];
    const buffer = spec && sampleBuffers.get(which);
    if (!buffer) {
      return false;
    }
    try {
      const t0 = ctx.currentTime + 0.02;
      const master = ctx.createGain();
      master.gain.setValueAtTime(spec.gain, t0);
      master.connect(ctx.destination);
      const source = ctx.createBufferSource();
      source.buffer = buffer;
      source.connect(master);
      source.start(t0);
      // The same shape the synthesised voice records, so `stopSound()` silences a recording exactly
      // as it silences a bell: pause and reset must not leave ten seconds ringing over them.
      soundVoice = { master: master, nodes: [source] };
      return true;
    } catch (_e) {
      // Never let a sample that will not start cost the cue: the synthesised voice is right here.
      return false;
    }
  }

  /** Play one of `SOUNDS`. `"none"` — and an unknown id — is silence, including no vibration. */
  function playSound(which) {
    const spec = SOUNDS[which];
    if (!spec) {
      return;
    }
    if (navigator.vibrate && spec.vibrate) {
      try { navigator.vibrate(spec.vibrate); } catch (_e) { /* ignore */ }
    }
    const ctx = ensureAudio();
    if (!ctx) {
      return;
    }
    stopSound();
    // The recording when there is one, the voice modelled on it when there is not.
    if (playSample(which, ctx)) {
      return;
    }
    const t0 = ctx.currentTime + 0.02;
    const master = ctx.createGain();
    // The partials of a strike no longer all peak at the same instant — a voice may stagger them
    // with per-partial attacks — but the sum of their gains is still the ceiling of what can reach
    // the output, and 0.5 keeps that below clipping with the transient on top of it.
    master.gain.setValueAtTime(0.5, t0);
    master.connect(ctx.destination);
    const nodes = [];
    const strikes = spec.strikes || [{ at: 0, ratio: 1, gain: 1 }];
    strikes.forEach(function (strike) {
      strikeVoice(ctx, spec, master, nodes, t0 + strike.at,
        spec.fundamental * strike.ratio, strike.gain);
    });
    soundVoice = { master: master, nodes: nodes };
  }

  // --- Speaking the start of a timer -----------------------------------------
  // A chain is watched from a mat, a kitchen or a treadmill, where the screen is often not being
  // looked at, so the start of every timer is also *said* — in whichever language the interface is
  // in, with the timer's own name and its length.
  //
  // **The voice is Azure AI Speech, synthesised on the server and played as ordinary audio.** It
  // used to be the browser's own `speechSynthesis`, chosen because it needs no network, no key and
  // no latency — but the cost of that trade was the whole feature. On most phones the default is
  // the old formant synthesiser, which reads a paragraph of Vietnamese in a flat robotic register,
  // so an introduction someone wrote to set the tone of a session was being read by the worst voice
  // on the device.
  //
  // Web Speech is kept as the **fallback**, per utterance. Speech unconfigured on the server, a
  // network that drops mid-chain or a 502 must cost the listener the timbre of the voice and
  // nothing else: a chain that stops talking is a chain someone stops trusting.
  const SPEECH_LANG = { vi: "vi-VN", en: "en-US" };

  // A fetch that never answers must not be able to hold a chain back, so it is bounded. Two
  // consecutive playback failures stand the server voice down for a minute: one failed utterance
  // remains a per-utterance fallback, so the timer that follows can still use Azure, while a real
  // outage stops adding the bound to every sentence.
  const VOICE_FETCH_TIMEOUT_MS = 12000;
  const VOICE_STANDDOWN_MS = 60000;
  const VOICE_STANDDOWN_FAILURES = 2;
  // WebKit can audibly finish a BufferSource without dispatching its `ended` event. Verify shortly
  // after the decoded clip should finish, so a lost event completes the line without replaying it
  // through the device voice.
  const VOICE_END_GRACE_MS = 750;
  // A context can enter `suspended` a few milliseconds before WebKit reports the scheduled buffer
  // duration as elapsed. Treat only an earlier transition as an interruption.
  const VOICE_INTERRUPTION_EARLY_MS = 150;
  // Decoded audio, keyed by request URL. Announcements repeat on every run of a chain, so this is
  // what makes the second run speak with no network at all — the browser's own HTTP cache backs it
  // up for a week besides.
  const VOICE_CACHE_MAX = 60;

  let serverVoice = false;
  let serverVoiceFailedAt = 0;
  let serverVoiceFailures = 0;
  let voiceSource = null;
  let voiceCompletionTimer = 0;
  let voiceStateCleanup = null;
  let voiceOptions = {};
  let voiceDefaults = {};
  let selectedVoices = {};
  const voiceCache = new Map();

  function serverVoiceReady() {
    return serverVoice
      && !!audioCtx
      && (Date.now() - serverVoiceFailedAt) > VOICE_STANDDOWN_MS;
  }

  function storedVoice(lang) {
    try {
      return window.localStorage.getItem(VOICE_KEY + lang) || "";
    } catch (_e) {
      return "";
    }
  }

  function renderVoiceSelect() {
    if (!voiceSetupBox || !voiceSelect) {
      return;
    }
    const options = Array.isArray(voiceOptions[lang]) ? voiceOptions[lang] : [];
    voiceSetupBox.hidden = !serverVoice || options.length < 2;
    voiceSelect.innerHTML = "";
    options.forEach(function (option) {
      if (!option || !option.id) {
        return;
      }
      const item = document.createElement("option");
      item.value = option.id;
      const labels = option.label || {};
      item.textContent = labels[lang] || labels.en || option.id;
      voiceSelect.appendChild(item);
    });
    if (!options.length) {
      return;
    }
    const valid = options.some(function (option) { return option.id === selectedVoices[lang]; });
    if (!valid) {
      selectedVoices[lang] = storedVoice(lang) || voiceDefaults[lang] || options[0].id;
    }
    voiceSelect.value = selectedVoices[lang];
  }

  function chooseVoice(value) {
    const options = Array.isArray(voiceOptions[lang]) ? voiceOptions[lang] : [];
    if (!options.some(function (option) { return option.id === value; })) {
      return;
    }
    selectedVoices[lang] = value;
    try {
      window.localStorage.setItem(VOICE_KEY + lang, value);
    } catch (_e) {
      /* private mode: the choice still applies for this page */
    }
    prefetchEditedVoice(introEl.value);
    prefetchEditedVoice(closingTextEl.value);
  }

  function voiceUrl(text, style) {
    const kind = style || "announce";
    // The pace applies to **introductions**, which is what the control is for and what was asked
    // for. An announcement ("Bước một, 1 phút 30 giây bắt đầu") is a cue to act on rather than
    // prose to listen to, it is two seconds long, and the device-voice path speaks it at its own
    // rate 1 regardless — so sending a speed here would make the two engines disagree about the
    // one line they both say on every timer.
    const speed = kind === "intro" ? clampSpeed(runSpeed) : 0;
    return BASE + "/api/tts?lang=" + encodeURIComponent(lang)
      + "&style=" + encodeURIComponent(kind)
      // The pace is part of the URL, so a line at two speeds is two cache entries in the browser's
      // own HTTP cache and in `voiceCache` — the same reason it is part of the server's key.
      + "&speed=" + encodeURIComponent(String(speed))
      + (selectedVoices[lang] ? "&voice=" + encodeURIComponent(selectedVoices[lang]) : "")
      + "&text=" + encodeURIComponent(text);
  }

  /** The decoded audio for one line, fetched at most once. Rejects on anything at all — every
   *  caller falls back to the device's own voice rather than going quiet. */
  function voiceBuffer(text, style) {
    const ctx = audioCtx;
    if (!ctx) {
      return Promise.reject(new Error("no audio context"));
    }
    const url = voiceUrl(text, style);
    const cached = voiceCache.get(url);
    if (cached) {
      return cached;
    }
    const controller = (typeof window.AbortController === "function") ? new window.AbortController() : null;
    const timer = window.setTimeout(function () {
      if (controller) { try { controller.abort(); } catch (_e) { /* ignore */ } }
    }, VOICE_FETCH_TIMEOUT_MS);
    const pending = fetch(url, controller ? { signal: controller.signal } : undefined)
      .then(function (res) {
        if (!res.ok) {
          throw new Error("tts " + res.status);
        }
        return res.arrayBuffer();
      })
      .then(function (bytes) {
        // The callback form as well as the promise: Safari only grew the promise form recently,
        // and this is exactly the browser whose built-in voice we are trying to get away from.
        return new Promise(function (resolve, reject) {
          try {
            const out = ctx.decodeAudioData(bytes, resolve, reject);
            if (out && typeof out.then === "function") {
              out.then(resolve, reject);
            }
          } catch (err) {
            reject(err);
          }
        });
      });
    pending.then(function () { window.clearTimeout(timer); },
                 function () { window.clearTimeout(timer); voiceCache.delete(url); });
    if (voiceCache.size >= VOICE_CACHE_MAX) {
      voiceCache.delete(voiceCache.keys().next().value);
    }
    voiceCache.set(url, pending);
    return pending;
  }

  /** Warm the cache for a line that is about to be needed. Failures are the caller's problem when
   *  it gets there, not now, so nothing is reported here. */
  function prefetchVoice(chunk) {
    if (!chunk || !serverVoiceReady()) {
      return;
    }
    voiceBuffer(chunk.text, chunk.style).catch(function () { /* handled when it is played */ });
  }

  function stopServerVoice() {
    if (voiceCompletionTimer) {
      window.clearTimeout(voiceCompletionTimer);
      voiceCompletionTimer = 0;
    }
    if (voiceStateCleanup) {
      const cleanup = voiceStateCleanup;
      voiceStateCleanup = null;
      cleanup();
    }
    const source = voiceSource;
    voiceSource = null;
    if (source) {
      try { source.onended = null; } catch (_e) { /* ignore */ }
      try { source.stop(); } catch (_e) { /* already stopped */ }
    }
  }

  /** Speak one line with the server voice. `onEnd` runs when it finishes, `onFail` when it could
   *  not be spoken at all — and `onFail` is not an error path, it is the fallback path. */
  function playServerVoice(text, style, isStale, onEnd, onFail, diagnostic, chunkIndex, chunkCount) {
    const ctx = audioCtx;
    const now = function () {
      return (window.performance && typeof window.performance.now === "function")
        ? window.performance.now()
        : Date.now();
    };
    const playback = {
      wallEndsAt: 0,
      interrupted: false,
      started: false,
      finished: function () {
        return this.started && !this.interrupted && now() >= this.wallEndsAt;
      },
    };
    if (!ctx) {
      emitIntroDiagnostic(diagnostic, "azure_fallback", {
        engine: "azure", reason: "context_unavailable", chunkIndex: chunkIndex, chunkCount: chunkCount,
      });
      onFail("context_unavailable");
      return playback;
    }
    // `onFail` hands the line to the device's own voice, so calling it twice would speak the line
    // twice. Both paths below can reach it, so it is made once-only here rather than at each.
    let failed = false;
    function fallBack(reason) {
      if (failed || isStale()) {
        return;
      }
      failed = true;
      emitIntroDiagnostic(diagnostic, "azure_fallback", {
        engine: "azure",
        reason: reason,
        chunkIndex: chunkIndex,
        chunkCount: chunkCount,
        interrupted: playback.interrupted,
        remainingMs: playback.started ? Math.round(playback.wallEndsAt - now()) : 0,
      });
      stopServerVoice();
      onFail(reason);
    }
    voiceBuffer(text, style).then(function (buffer) {
      if (isStale()) {
        return null;
      }
      serverVoiceFailures = 0;
      serverVoiceFailedAt = 0;
      emitIntroDiagnostic(diagnostic, "azure_buffer_ready", {
        engine: "azure",
        chunkIndex: chunkIndex,
        chunkCount: chunkCount,
        clipMs: Math.round(Math.max(0, buffer.duration || 0) * 1000),
      });
      // The audio is ready, but on an iPhone the context may have been interrupted since it was
      // asked for — by the screen locking, which is how this app is normally used. Check late, not
      // early: this is the last moment before a line becomes irrecoverably silent.
      return audioRunning().then(function (running) {
        if (isStale()) {
          return;
        }
        const contextDetail = {
          engine: "azure",
          chunkIndex: chunkIndex,
          chunkCount: chunkCount,
          contextState: ctx.state || "unknown",
        };
        if (!running) {
          contextDetail.reason = "context_not_running";
        }
        emitIntroDiagnostic(diagnostic, "azure_context_check", contextDetail);
        if (!running) {
          // Not a server-voice failure, so the standdown is deliberately *not* set: the device
          // speaks this line and the next one tries Azure again. On iOS the device voice is on the
          // media session rather than the muted one, so it is heard where a buffer would not be —
          // which makes this fallback the difference between a worse voice and no voice at all.
          fallBack("context_not_running");
          return;
        }
        stopServerVoice();
        const source = ctx.createBufferSource();
        source.buffer = buffer;
        source.connect(ctx.destination);
        function complete(reason) {
          if (failed || isStale() || voiceSource !== source) {
            return;
          }
          if (voiceCompletionTimer) {
            window.clearTimeout(voiceCompletionTimer);
            voiceCompletionTimer = 0;
          }
          if (voiceStateCleanup) {
            const cleanup = voiceStateCleanup;
            voiceStateCleanup = null;
            cleanup();
          }
          try { source.onended = null; } catch (_e) { /* ignore */ }
          voiceSource = null;
          emitIntroDiagnostic(diagnostic, "azure_complete", {
            engine: "azure",
            reason: reason,
            chunkIndex: chunkIndex,
            chunkCount: chunkCount,
            interrupted: playback.interrupted,
            remainingMs: Math.round(playback.wallEndsAt - now()),
          });
          onEnd(reason);
        }
        source.onended = function () { complete("audio_ended"); };
        voiceSource = source;
        playback.wallEndsAt = now() + Math.max(0, buffer.duration || 0) * 1000;
        playback.started = true;
        if (typeof ctx.addEventListener === "function") {
          const onStateChange = function () {
            if (ctx.state !== "running") {
              const remaining = Math.round(playback.wallEndsAt - now());
              if (remaining > VOICE_INTERRUPTION_EARLY_MS) {
                playback.interrupted = true;
              }
              emitIntroDiagnostic(diagnostic, "audio_state", {
                engine: "azure",
                chunkIndex: chunkIndex,
                chunkCount: chunkCount,
                contextState: ctx.state || "unknown",
                interrupted: playback.interrupted,
                remainingMs: remaining,
              });
            }
          };
          ctx.addEventListener("statechange", onStateChange);
          voiceStateCleanup = function () {
            ctx.removeEventListener("statechange", onStateChange);
          };
        }
        source.start();
        emitIntroDiagnostic(diagnostic, "azure_started", {
          engine: "azure",
          chunkIndex: chunkIndex,
          chunkCount: chunkCount,
          clipMs: Math.round(Math.max(0, buffer.duration || 0) * 1000),
        });
        voiceCompletionTimer = window.setTimeout(function () {
          voiceCompletionTimer = 0;
          if (failed || isStale() || voiceSource !== source) {
            return;
          }
          if (playback.finished()) {
            complete("duration_elapsed");
          } else {
            // The context reported an interruption before the clip should have finished. The server
            // request was healthy, so only this line falls back and the next one still tries Azure.
            fallBack("early_interruption");
          }
        }, Math.max(0, (buffer.duration || 0) * 1000) + VOICE_END_GRACE_MS);
      });
    }).catch(function () {
      if (isStale()) {
        return;
      }
      serverVoiceFailures += 1;
      if (serverVoiceFailures >= VOICE_STANDDOWN_FAILURES) {
        serverVoiceFailedAt = Date.now();
      }
      fallBack("fetch_failed");
    });
    return playback;
  }

  function speechSynth() {
    try {
      return (window.speechSynthesis && window.SpeechSynthesisUtterance) ? window.speechSynthesis : null;
    } catch (_e) {
      return null;
    }
  }

  // How good a candidate a voice is for `tag`, or -1 when it is the wrong language entirely.
  // A "Natural"/"Neural" voice is what a spoken passage wants — the older formant voices read a
  // paragraph of Vietnamese in a flat, robotic register, which is precisely what an introduction
  // must not sound like — so it outranks even an exact region match.
  function voiceScore(voice, wanted, base) {
    const code = (voice.lang || "").toLowerCase().replace("_", "-");
    if (code !== wanted && code.split("-")[0] !== base) {
      return -1;
    }
    let score = (code === wanted) ? 2 : 0;
    const name = (voice.name || "").toLowerCase();
    if (/natural|neural|premium|enhanced/.test(name)) {
      score += 6;
    } else if (voice.localService === false) {
      // Cloud voices are usually the newer, better-sounding ones even when nothing in the name
      // says so; a device voice is still perfectly acceptable, just second choice.
      score += 3;
    }
    return score;
  }

  function pickVoice(tag) {
    const synth = speechSynth();
    if (!synth) {
      return null;
    }
    let voices = [];
    try { voices = synth.getVoices() || []; } catch (_e) { return null; }
    const wanted = tag.toLowerCase();
    const base = wanted.split("-")[0];
    let best = null;
    let bestScore = -1;
    voices.forEach(function (voice) {
      const score = voiceScore(voice, wanted, base);
      if (score > bestScore) {
        bestScore = score;
        best = voice;
      }
    });
    return bestScore >= 0 ? best : null;
  }

  // Bumped by every announcement, so one whose audio is still being fetched when the next timer
  // starts is dropped on arrival instead of talking over it.
  let sayToken = 0;

  function say(text) {
    if (!text) {
      return;
    }
    sayToken += 1;
    const mine = sayToken;
    if (serverVoiceReady()) {
      stopSpeech();
      playServerVoice(text, "announce",
                      function () { return mine !== sayToken; },
                      function () { /* said */ },
                      function () { sayWithDeviceVoice(text); });
      return;
    }
    sayWithDeviceVoice(text);
  }

  function sayWithDeviceVoice(text) {
    const synth = speechSynth();
    if (!synth || !text) {
      return;
    }
    const tag = SPEECH_LANG[lang] || SPEECH_LANG.vi;

    function utter() {
      try {
        const u = new window.SpeechSynthesisUtterance(text);
        u.lang = tag;
        // A voice is only forced when one for the right language exists; assigning a wrong-language
        // voice makes the engine read Vietnamese with English phonetics, which is worse than the
        // default. With no match at all, `lang` alone still steers most engines.
        const voice = pickVoice(tag);
        if (voice) {
          u.voice = voice;
        }
        synth.speak(u);
      } catch (_e) {
        /* speech is a nicety: never let it break the run */
      }
    }

    try {
      // A step that has already been superseded must not still be talking over the current one.
      if (synth.speaking || synth.pending) {
        synth.cancel();
        // Chrome drops an utterance queued in the same tick as a cancel; a beat later it speaks.
        window.setTimeout(utter, 80);
        return;
      }
    } catch (_e) {
      /* fall through and just try to speak */
    }
    utter();
  }

  function spokenDuration(totalSeconds) {
    const s = Math.max(0, Math.round(totalSeconds));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = s % 60;
    const parts = [];
    if (h) { parts.push(t(h === 1 ? "speak.hour" : "speak.hours", { n: h })); }
    if (m) { parts.push(t(m === 1 ? "speak.minute" : "speak.minutes", { n: m })); }
    // Seconds are spoken when there are any, and when the whole thing is zero there has to be
    // something to say.
    if (sec || !parts.length) { parts.push(t(sec === 1 ? "speak.second" : "speak.seconds", { n: sec })); }
    return parts.join(" ");
  }

  function stopSpeech() {
    stopServerVoice();
    const synth = speechSynth();
    if (!synth) {
      return;
    }
    try { synth.cancel(); } catch (_e) { /* ignore */ }
  }

  // --- Reading the introduction ----------------------------------------------
  // The chain can be preceded by a spoken introduction: the user types it, and pressing Start reads
  // it out before the first countdown begins. Three things make it sound like a person rather than
  // a screen reader, and one makes it safe.
  //
  // * **Slower than the step announcements.** An introduction is listened to, not glanced at, so it
  //   is spoken at `INTRO_RATE`. Below about 0.7 most engines start to slur rather than enunciate,
  //   which is worse than a normal pace, so it is not turned down further.
  // * **Sentence by sentence, with a pause between.** One long utterance is read as one flat
  //   breathless run; separate utterances give the engine a real sentence boundary to intone, and
  //   the gap between them is the pause a person takes. A blank line is a longer pause.
  // * **Chunks are kept short.** Chrome stops speaking a single utterance after roughly 15 seconds
  //   and simply fires `onend` early, so anything long has to be split anyway. `INTRO_MAX_CHARS` at
  //   `INTRO_RATE` is comfortably inside that.
  // * **Nothing may be able to hold the timers back.** Every chunk carries a watchdog, and the whole
  //   introduction carries a hard ceiling, because `onend` is not guaranteed to arrive — an engine
  //   that goes quiet must cost the user a few seconds, never their whole session.
  const INTRO_RATE = 0.78;
  // --- Reading speed ---------------------------------------------------------
  //
  // One pace for every reading in the app: the chain's introduction, each timer's own, and the
  // closing words. It is a signed **step**, not a multiplier, because the server is what honours it
  // on the Azure path (`voice.SPEEDS`) and two independent notions of "1.15×" would drift; the
  // factor below is what the reader is shown and what the device voice is scaled by.
  //
  // `/timer/config` publishes the real table and `applyConfig` replaces this one with it. What is
  // here is the same set, so a page whose `/config` call fails still has working buttons rather
  // than none — a control that is present but inert is worse than a slower pace.
  const DEFAULT_SPEEDS = { "-2": 0.8, "-1": 0.9, "0": 1, "1": 1.15, "2": 1.3 };
  let speedFactors = DEFAULT_SPEEDS;
  // The pace in force right now. `chainSpeed` is what this chain starts at (saved with it and set
  // in the builder); `runSpeed` is what the +/− pair on the run head has moved it to for the
  // reading under way. They are separate on purpose: nudging a reading faster because this once you
  // are in a hurry must not silently rewrite what the chain is saved as.
  let chainSpeed = 0;
  let runSpeed = 0;

  function speedSteps() {
    return Object.keys(speedFactors)
      .map(function (key) { return parseInt(key, 10); })
      .filter(function (n) { return !isNaN(n); })
      .sort(function (a, b) { return a - b; });
  }

  function clampSpeed(step) {
    const steps = speedSteps();
    if (!steps.length) { return 0; }
    const n = Math.round(Number(step) || 0);
    return Math.max(steps[0], Math.min(steps[steps.length - 1], n));
  }

  function speedFactor(step) {
    const factor = Number(speedFactors[String(clampSpeed(step))]);
    return factor > 0 ? factor : 1;
  }

  /** What the reader sees: "1,0×" in Vietnamese, "1.0×" in English. */
  function speedLabel(step) {
    const factor = speedFactor(step);
    const text = (Math.round(factor * 100) / 100).toFixed(2).replace(/0$/, "").replace(/\.$/, "");
    return (lang === "vi" ? text.replace(".", ",") : text) + "×";
  }

  /** The device voice's rate for a chunk, at the pace in force.
   *
   *  Scoped to introduction chunks for the same reason `voiceUrl` scopes it: the announcement in
   *  front of a timer's introduction keeps its own pace on both engines.
   *
   *  Floored at 0.5 rather than left to the engine: `SpeechSynthesisUtterance.rate` below about
   *  0.5 is where most device voices stop enunciating and start dragging, and a few refuse the
   *  utterance outright — which is silence in the middle of a reading.
   */
  function deviceRate(chunk) {
    const base = (chunk && chunk.rate) || INTRO_RATE;
    if (!chunk || chunk.style !== "intro") {
      return base;
    }
    return Math.max(0.5, Math.min(2, base * speedFactor(runSpeed)));
  }

  const INTRO_MAX_CHARS = 120;
  const INTRO_GAP_MS = 320;
  const INTRO_PARAGRAPH_GAP_MS = 750;
  // WebKit can finish speaking without dispatching SpeechSynthesisUtterance.onend. Poll the engine
  // state with timers (not animation frames, which stop in the background) and require two idle
  // observations so a transient state change cannot cut off a line.
  const DEVICE_IDLE_POLL_MS = 100;
  const DEVICE_IDLE_CONFIRM_POLLS = 2;
  // Rough speaking speed at rate 1, used only to size the watchdogs. It is deliberately generous:
  // an over-long watchdog costs a pause after the engine has already stopped, an under-long one
  // cuts a sentence off mid-word.
  const INTRO_CHARS_PER_SECOND = 12;
  // The whole-reading watchdog is a last-resort release, not a content limit. A short introduction
  // must not inherit a 20-minute floor: if an audio completion event is lost, the user should reach
  // the first timer after a bounded delay. The per-chunk watchdog remains the normal recovery path,
  // while this floor covers a missing event before the first chunk can establish one.
  const INTRO_MIN_CEILING_MS = 45 * 1000;

  let introSession = null;
  let activeIntroDiagnostic = null;
  const INTRO_DIAGNOSTIC_MAX_EVENTS = 48;
  const INTRO_DIAGNOSTIC_RESERVED_EVENTS = 8;
  const INTRO_DIAGNOSTIC_TERMINAL_STAGES = new Set([
    "intro_session_finish",
    "intro_cancelled",
    "intro_callback",
    "intro_not_started",
    "user_skip",
    "run_reset",
    "chain_started",
    "first_timer_dispatched",
  ]);

  function installedRuntime() {
    try {
      if (window.webkit && window.webkit.messageHandlers
          && window.webkit.messageHandlers.timerNative) {
        return "native";
      }
      if (window.navigator.standalone === true
          || (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches)) {
        return "pwa";
      }
    } catch (_e) {
      /* diagnostics must never affect a run */
    }
    return "";
  }

  function newIntroDiagnostic() {
    const runtime = installedRuntime();
    if (!runtime) {
      return null;
    }
    let trace = "";
    try {
      const bytes = new Uint8Array(16);
      window.crypto.getRandomValues(bytes);
      trace = Array.prototype.map.call(bytes, function (value) {
        return value.toString(16).padStart(2, "0");
      }).join("");
    } catch (_e) {
      trace = String(Date.now()) + String(Math.random()).replace(/\D/g, "").slice(0, 16);
    }
    return {
      trace: trace.slice(0, 64),
      runtime: runtime,
      startedAt: window.performance.now(),
      seq: 0,
    };
  }

  function emitIntroDiagnostic(diagnostic, stage, detail) {
    if (!diagnostic || diagnostic.seq >= INTRO_DIAGNOSTIC_MAX_EVENTS
        || (!INTRO_DIAGNOSTIC_TERMINAL_STAGES.has(stage)
            && diagnostic.seq >= INTRO_DIAGNOSTIC_MAX_EVENTS - INTRO_DIAGNOSTIC_RESERVED_EVENTS)) {
      return;
    }
    const payload = Object.assign({
      trace: diagnostic.trace,
      runtime: diagnostic.runtime,
      asset: ASSET_VERSION || undefined,
      stage: stage,
      seq: diagnostic.seq,
      elapsedMs: Math.max(0, Math.round(window.performance.now() - diagnostic.startedAt)),
      visibility: document.visibilityState || "unknown",
      runStatus: run.status || "unknown",
      runSerial: run.serial,
      timerIndex: run.index,
      contextState: audioCtx ? (audioCtx.state || "unknown") : "none",
    }, detail || {});
    diagnostic.seq += 1;
    window.fetch(BASE + "/api/intro-diagnostics", {
      method: "POST",
      credentials: "same-origin",
      keepalive: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).catch(function () { /* telemetry must never affect the timer */ });
  }

  function splitLongChunk(text, max) {
    const out = [];
    let rest = text.trim();
    while (rest.length > max) {
      const window_ = rest.slice(0, max + 1);
      // Break where a speaker would: a clause boundary first, then any word boundary, and only as
      // a last resort mid-word (a single unbroken 120-character "word" is not real prose).
      let cut = Math.max(window_.lastIndexOf(", "), window_.lastIndexOf("; "), window_.lastIndexOf(" — "));
      if (cut < max * 0.4) {
        cut = window_.lastIndexOf(" ");
      }
      if (cut <= 0) {
        cut = max;
      }
      out.push(rest.slice(0, cut + 1).trim());
      rest = rest.slice(cut + 1).trim();
    }
    if (rest) {
      out.push(rest);
    }
    return out;
  }

  function chunkIntro(raw) {
    const chunks = [];
    const paragraphs = String(raw || "").split(/\n\s*\n|\n/);
    paragraphs.forEach(function (paragraph, index) {
      const clean = paragraph.trim();
      if (!clean) {
        return;
      }
      // Sentences, keeping their punctuation so the engine still hears a question or an ellipsis.
      const sentences = clean.match(/[^.!?…]+[.!?…]*/g) || [clean];
      sentences.forEach(function (sentence) {
        splitLongChunk(sentence, INTRO_MAX_CHARS).forEach(function (piece) {
          if (piece) {
            chunks.push({ text: piece, gap: INTRO_GAP_MS, style: "intro" });
          }
        });
      });
      if (chunks.length && index < paragraphs.length - 1) {
        chunks[chunks.length - 1].gap = INTRO_PARAGRAPH_GAP_MS;
      }
    });
    return chunks;
  }

  function speakingBudgetMs(chars) {
    // Divided by the pace in force, because a reading slowed to 0.8× genuinely takes a quarter
    // longer — and every watchdog in `speakChunks` is sized from this. Leaving it out is the
    // subtle way a speed control breaks a feature it never touches: the per-chunk watchdog would
    // fire while the engine was still mid-sentence, cut the chunk off and advance, so slowing the
    // reading down would make it skip. Nothing on screen would say why.
    return (chars / (INTRO_CHARS_PER_SECOND * INTRO_RATE * speedFactor(runSpeed))) * 1000;
  }

  /** Abandon the chunk sequencer without silencing the engine.
   *
   *  This is the half that matters when one reading **supersedes** another. A chunked reading is
   *  driven by each utterance's `onend`, and `synth.cancel()` fires `onend` on the utterance it
   *  cancels — so cancelling alone does not stop the sequence, it *advances* it, and the abandoned
   *  reading carries on arriving one sentence at a time over whatever replaced it. Marking the
   *  session cancelled and clearing its timeouts is what actually ends it.
   *
   *  Deliberately not `stopSpeech()`: both `say()` and `speakChunks()` already handle "the engine is
   *  still talking" by cancelling and re-queueing 80 ms later, because Chrome drops an utterance
   *  queued in the same tick as a cancel. Silencing the engine here would make `synth.speaking`
   *  read false, that dance never happen, and the new announcement be the one Chrome drops.
   */
  function abandonIntro(reason) {
    const session = introSession;
    introSession = null;
    if (session) {
      session.cancelled = true;
      emitIntroDiagnostic(session.diagnostic, "intro_cancelled", {
        reason: reason || "reset",
      });
      session.timeouts.forEach(function (id) { clearTimeout(id); });
      session.timeouts = [];
    }
    // The device engine is deliberately left talking (the caller's next `speak()` needs to be the
    // thing that cancels it, or Chrome drops the utterance queued behind the cancel). Audio has no
    // such quirk and nothing later would silence it, so a buffer still playing is stopped here —
    // otherwise the previous timer's introduction plays on over the new timer's announcement.
    stopServerVoice();
  }

  /** Abandon the sequencer *and* silence the engine — for pause, reset and skip, where nothing is
   *  going to be said next and the reading must simply stop. */
  function stopIntro(reason) {
    abandonIntro(reason);
    stopSpeech();
  }

  /** Read `chunks` aloud in order, then call `onDone` exactly once. Returns false when there is
   *  nothing to read or no engine to read it, in which case `onDone` is never called and the caller
   *  carries on itself — speech is a capability that may only ever disable itself.
   *
   *  Each chunk is `{text, gap, rate, style}`. The pace is per chunk because a timer's introduction
   *  is read slower than the announcement in front of it: putting them in one reading is what keeps
   *  the watchdogs honest, since a chunk's watchdog starts when that chunk is spoken, whereas two
   *  independent readings would have the second one's watchdog running while the first was still
   *  talking. `rate` steers the device voice and `style` the server one — they are the same
   *  instruction expressed in each engine's own units.
   *
   *  Each chunk is spoken by the server voice when there is one and by the device otherwise, and
   *  the choice is made per chunk rather than per reading. A reading that started on Azure and
   *  loses the network finishes in the device's voice instead of stopping mid-sentence. */
  function speakChunks(chunks, onDone, diagnostic) {
    const synth = speechSynth();
    if ((!synth && !serverVoiceReady()) || !chunks || !chunks.length) {
      return false;
    }
    const done = onDone || function () {};
    const tag = SPEECH_LANG[lang] || SPEECH_LANG.vi;
    const session = {
      cancelled: false, finished: false, timeouts: [], diagnostic: diagnostic || null,
    };
    // A pending announcement must not arrive in the middle of the reading that superseded it.
    sayToken += 1;
    introSession = session;
    emitIntroDiagnostic(session.diagnostic, "intro_session_start", {
      chunkCount: chunks.length,
      serverReady: serverVoiceReady(),
      synthReady: !!synth,
    });

    function stale() {
      return session.cancelled || session.finished;
    }

    function finish(reason) {
      if (session.cancelled || session.finished) {
        return;
      }
      session.finished = true;
      session.timeouts.forEach(function (id) { clearTimeout(id); });
      session.timeouts = [];
      if (introSession === session) {
        introSession = null;
      }
      emitIntroDiagnostic(session.diagnostic, "intro_session_finish", {
        reason: reason || "final_chunk",
      });
      done(reason || "final_chunk");
    }

    function speakChunk(index) {
      if (session.cancelled || session.finished) {
        return;
      }
      if (index >= chunks.length) {
        finish("final_chunk");
        return;
      }
      const chunk = chunks[index];
      let advanced = false;
      let fallbackStarted = false;

      emitIntroDiagnostic(session.diagnostic, "chunk_start", {
        chunkIndex: index,
        chunkCount: chunks.length,
        chars: chunk.text.length,
        engine: serverVoiceReady() ? "azure" : (synth ? "device" : "none"),
      });

      function next(reason) {
        if (advanced || session.cancelled || session.finished) {
          return;
        }
        advanced = true;
        emitIntroDiagnostic(session.diagnostic, "chunk_advance", {
          reason: reason || (index >= chunks.length - 1 ? "final_chunk" : "next_chunk"),
          chunkIndex: index,
          chunkCount: chunks.length,
        });
        if (index >= chunks.length - 1) {
          finish(reason || "final_chunk");
          return;
        }
        session.timeouts.push(window.setTimeout(function () { speakChunk(index + 1); }, chunk.gap));
      }

      function withDeviceVoice(reason) {
        if (fallbackStarted) {
          stopSpeech();
          next("device_watchdog");
          return;
        }
        fallbackStarted = true;
        if (!synth) {
          emitIntroDiagnostic(session.diagnostic, "device_complete", {
            engine: "none",
            reason: "device_unavailable",
            chunkIndex: index,
            chunkCount: chunks.length,
          });
          next("device_unavailable");
          return;
        }
        let observedSpeaking = false;
        let idlePolls = 0;
        function completeDevice(completionReason) {
          if (advanced || session.cancelled || session.finished) {
            return;
          }
          emitIntroDiagnostic(session.diagnostic, "device_complete", {
            engine: "device",
            reason: completionReason,
            chunkIndex: index,
            chunkCount: chunks.length,
          });
          next(completionReason);
        }
        function pollDevice() {
          if (advanced || session.cancelled || session.finished) {
            return;
          }
          let busy = true;
          try {
            busy = !!(synth.speaking || synth.pending);
          } catch (_e) {
            return;
          }
          if (busy) {
            observedSpeaking = true;
            idlePolls = 0;
          } else if (observedSpeaking) {
            idlePolls += 1;
            if (idlePolls >= DEVICE_IDLE_CONFIRM_POLLS) {
              completeDevice("device_idle");
              return;
            }
          }
          window.setTimeout(pollDevice, DEVICE_IDLE_POLL_MS);
        }
        try {
          const u = new window.SpeechSynthesisUtterance(chunk.text);
          u.lang = tag;
          u.rate = deviceRate(chunk);
          const voice = pickVoice(tag);
          if (voice) {
            u.voice = voice;
          }
          u.onend = function () { completeDevice("device_ended"); };
          u.onerror = function () { completeDevice("device_error"); };
          synth.speak(u);
          try {
            observedSpeaking = !!(synth.speaking || synth.pending);
          } catch (_e) {
            observedSpeaking = false;
          }
          window.setTimeout(pollDevice, DEVICE_IDLE_POLL_MS);
          emitIntroDiagnostic(session.diagnostic, "device_started", {
            engine: "device",
            reason: reason || "server_unavailable",
            chunkIndex: index,
            chunkCount: chunks.length,
          });
        } catch (_e) {
          completeDevice("device_exception");
        }
      }

      const onServerVoice = serverVoiceReady();
      let serverPlayback = null;
      if (onServerVoice) {
        serverPlayback = playServerVoice(
          chunk.text, chunk.style, stale, next, withDeviceVoice,
          session.diagnostic, index, chunks.length
        );
        // Synthesise the next sentence while this one is still being spoken, so the gap between
        // them stays the breath it is meant to be rather than a round trip to Azure.
        prefetchVoice(chunks[index + 1]);
      } else {
        withDeviceVoice("server_unavailable");
      }

      // Neither engine's `onend` is guaranteed. Device speech has the active idle poll above; this
      // larger timer remains the hard release for an engine whose state is stuck too. `advanced`
      // makes every path idempotent. If Azure audio has stalled, replay this same line through the
      // device engine before advancing; skipping it would make the voice less trustworthy.
      const allowance = 4000 + (onServerVoice ? VOICE_FETCH_TIMEOUT_MS : 0);
      session.timeouts.push(window.setTimeout(function () {
        if (advanced || session.cancelled || session.finished) {
          return;
        }
        if (onServerVoice) {
          if (serverPlayback && serverPlayback.finished()) {
            stopServerVoice();
            next("duration_elapsed");
          } else if (fallbackStarted) {
            stopSpeech();
            next("device_watchdog");
          } else {
            stopServerVoice();
            withDeviceVoice("chunk_watchdog");
          }
        } else {
          stopSpeech();
          next("device_watchdog");
        }
      }, Math.min(75000, speakingBudgetMs(chunk.text.length) * 2.5 + allowance)));
    }

    // The ceiling below the per-chunk watchdogs: if the whole reading somehow stops progressing,
    // the chain still starts. A release that can itself be held up is not a release.
    const total = chunks.reduce(function (sum, chunk) { return sum + chunk.text.length + 8; }, 0);
    session.timeouts.push(window.setTimeout(function () {
      if (session.cancelled || session.finished) {
        return;
      }
      stopServerVoice();
      stopSpeech();
      finish("reading_ceiling");
    }, Math.max(INTRO_MIN_CEILING_MS, speakingBudgetMs(total) * 3 + 20000)));

    // Whatever was talking is superseded, in either engine. This path is rare — nothing should be
    // speaking when a run starts from idle.
    stopServerVoice();
    try {
      if (synth && (synth.speaking || synth.pending)) {
        // Same Chrome quirk as `say()`: an utterance queued in the same tick as a cancel is
        // Same Chrome quirk as `say()`: an utterance queued in the same tick as a cancel is
        // dropped. This is the ordinary path when one timer's reading supersedes the previous
        // timer's, which is why `announceStart` abandons the old session without silencing the
        // engine — the cancel has to happen here, with the re-queue behind it. Only the device
        // voice needs the beat; audio is superseded by `stopServerVoice()` above.
        synth.cancel();
        session.timeouts.push(window.setTimeout(function () { speakChunk(0); }, 80));
        return true;
      }
    } catch (_e) {
      /* fall through and just try to speak */
    }
    // Started synchronously inside the Start click. For the device voice that is what unlocks
    // speech on a phone; for the server voice it is `ensureAudio()` in `startRun` that does it, and
    // the fetch begins here.
    speakChunk(0);
    return true;
  }

  /** The chain's own introduction: read `text` aloud, then call `onDone`. */
  function speakIntro(text, onDone, diagnostic) {
    return speakChunks(chunkIntro(text), onDone, diagnostic);
  }

  // What is said when a timer starts: its name and length, and then — slowly — the introduction
  // written for that timer, if it has one.
  //
  // Both go into **one** reading rather than a `say()` followed by a second one. A chunk's watchdog
  // starts when its utterance is queued, so an introduction started alongside the announcement
  // would spend the announcement's several seconds counting down its own patience and could cancel
  // itself mid-sentence. Chained here, each chunk is spoken when the one before it has ended.
  function announceStart(index) {
    const step = chain[index];
    if (!step) {
      return;
    }
    const name = (step.label && step.label.trim()) || defaultLabel(index);
    const line = t("speak.start", { name: name, duration: spokenDuration(step.seconds) });
    const intro = (step.intro || "").trim();
    // Supersede anything still being read — the previous timer's introduction, or the chain's.
    // **Unconditionally**, before the branch. A chunked reading is driven by `onend`, and a bare
    // `synth.cancel()` advances it rather than ending it, so the previous timer's guidance would
    // arrive one sentence at a time over this one. It used to be ended by the closing bell at the
    // end of every timer; the bell is no longer a phase between two timers, so a new timer starting
    // is now the only thing that ends it — which is what it should always have been.
    //
    // `abandonIntro()`, not `stopIntro()`: the engine is left talking on purpose, so that `say()`
    // and `speakChunks()` below take their "something is already speaking" path and re-queue 80 ms
    // after the cancel. Silencing it here would make Chrome drop the announcement being queued.
    abandonIntro();
    if (!intro) {
      say(line);
      return;
    }
    const chunks = [{ text: line, gap: INTRO_GAP_MS, rate: 1, style: "announce" }].concat(chunkIntro(intro));
    if (!speakChunks(chunks)) {
      say(line);
    }
  }

  // Said once, when the last timer has run out. Read at the introduction's slower pace rather than
  // the announcements' — these are words to land on, not a cue to act on — and through the same
  // chunked reader, so a long ending is spoken sentence by sentence instead of in one breath.
  //
  // `abandonIntro()` first, for exactly the reason `announceStart` does it: the last timer's own
  // introduction may still be being read, and a chunked reading is ended by marking its session
  // cancelled, not by cancelling an utterance. Silencing the engine here would make Chrome drop the
  // closing line queued behind the cancel.
  function speakClosing() {
    const text = closingText();
    if (!text) {
      return;
    }
    abandonIntro();
    if (!speakIntro(text)) {
      // No chunked reader — no engine at all, or nothing worth chunking. `say` is a no-op without
      // a voice, so a device that cannot speak simply shows the line, which is the whole of what
      // "a capability disables only itself" means here.
      say(text);
    }
  }

  let wakeLock = null;

  // The native shell (mobileapp/timer) exposes a message handler so a running chain can hold the
  // screen awake. This is not a nicety: the Screen Wake Lock API is not available inside an embedded
  // WKWebView, so in the iOS app `navigator.wakeLock` is undefined and the branch below returns
  // immediately — the screen would sleep part-way through a countdown, which for a timer is the one
  // failure that matters. The handler is absent in every browser, so this is a no-op on the web.
  function signalNativeWakeLock(on) {
    try {
      const bridge = window.webkit
        && window.webkit.messageHandlers
        && window.webkit.messageHandlers.timerNative;
      if (bridge) {
        bridge.postMessage({ type: "wakeLock", on: !!on });
      }
    } catch (_e) {
      /* the shell is optional; never let its absence break a timer */
    }
  }

  async function acquireWakeLock() {
    signalNativeWakeLock(true);
    if (!navigator.wakeLock || wakeLock) {
      return;
    }
    try {
      wakeLock = await navigator.wakeLock.request("screen");
      wakeLock.addEventListener("release", function () { wakeLock = null; });
    } catch (_e) {
      /* denied or unsupported: the chain still runs, the screen may just sleep */
    }
  }

  function releaseWakeLock() {
    signalNativeWakeLock(false);
    if (wakeLock) {
      try { wakeLock.release(); } catch (_e) { /* ignore */ }
      wakeLock = null;
    }
  }

  // --- Rendering the chain ---------------------------------------------------
  function makeDial(step, unitKey, get, set, max) {
    const dial = document.createElement("div");
    dial.className = "tm-dial";
    dial.setAttribute("role", "spinbutton");
    dial.setAttribute("aria-label", t(unitKey));
    dial.setAttribute("aria-valuemin", "0");
    dial.setAttribute("aria-valuemax", String(max));
    dial.tabIndex = 0;

    const value = document.createElement("div");
    value.className = "tm-dial-value";
    const unit = document.createElement("div");
    unit.className = "tm-dial-unit";
    unit.textContent = t(unitKey);

    const steps = document.createElement("div");
    steps.className = "tm-dial-steps";
    const minus = document.createElement("button");
    minus.type = "button";
    minus.className = "tm-dial-step";
    minus.textContent = "−";
    minus.setAttribute("aria-label", t(unitKey) + " −1");
    const plus = document.createElement("button");
    plus.type = "button";
    plus.className = "tm-dial-step";
    plus.textContent = "+";
    plus.setAttribute("aria-label", t(unitKey) + " +1");
    // Read-only is a property of the *chain*, and the chain is redrawn whenever it changes, so the
    // buttons can carry it. Running is not: a run starts without redrawing the list, which is why
    // `nudge` still asks `isLocked()` at the moment of the press rather than trusting this.
    minus.disabled = isReadOnly();
    plus.disabled = isReadOnly();
    steps.appendChild(minus);
    steps.appendChild(plus);

    // Nothing to spin when the value cannot change, so the dial leaves the tab order too — a
    // spinbutton that answers no key is worse than no spinbutton.
    if (isReadOnly()) {
      dial.tabIndex = -1;
      dial.setAttribute("aria-readonly", "true");
    }

    dial.appendChild(value);
    dial.appendChild(unit);
    dial.appendChild(steps);

    function paint() {
      const current = get();
      value.textContent = current < 10 ? "0" + current : String(current);
      dial.setAttribute("aria-valuenow", String(current));
    }

    function nudge(delta, skipPersist) {
      if (isLocked()) {
        return;
      }
      set(Math.max(0, Math.min(max, get() + delta)));
      paint();
      afterEdit(step, skipPersist);
    }

    // The +/- buttons are the only pointer way to change a value, so holding one repeats: reaching
    // 45 minutes must not cost 45 separate taps now that the finger drag is gone.
    function holdToRepeat(button, delta) {
      let delayId = 0;
      let repeatId = 0;
      let repeated = false;

      function stop() {
        if (delayId) { clearTimeout(delayId); delayId = 0; }
        if (repeatId) {
          clearInterval(repeatId);
          repeatId = 0;
          // The repeat writes nothing per tick; the chain is stored once, when the finger lifts.
          persistChain();
        }
      }

      button.addEventListener("pointerdown", function (event) {
        if (event.button !== 0 || isLocked()) {
          return;
        }
        repeated = false;
        stop();
        delayId = setTimeout(function () {
          delayId = 0;
          repeatId = setInterval(function () {
            if (isLocked()) {
              stop();
              return;
            }
            repeated = true;
            nudge(delta, true);
          }, HOLD_REPEAT_MS);
        }, HOLD_DELAY_MS);
      });

      ["pointerup", "pointercancel", "pointerleave"].forEach(function (name) {
        button.addEventListener(name, stop);
      });
      // A long press on a phone otherwise raises the text-selection/context menu mid-hold.
      button.addEventListener("contextmenu", function (event) { event.preventDefault(); });

      button.addEventListener("click", function (event) {
        event.stopPropagation();
        stop();
        // A hold has already applied its own units; the trailing click must not add one more.
        if (repeated) {
          repeated = false;
          return;
        }
        nudge(delta);
      });
    }

    holdToRepeat(minus, -1);
    holdToRepeat(plus, 1);

    dial.addEventListener("keydown", function (event) {
      if (event.key === "ArrowUp" || event.key === "ArrowRight") {
        event.preventDefault();
        nudge(1);
      } else if (event.key === "ArrowDown" || event.key === "ArrowLeft") {
        event.preventDefault();
        nudge(-1);
      }
    });

    // No pointer handling on the dial body itself. A vertical finger drag used to change the value
    // here, but it needed `touch-action: none` on a control that fills most of a timer row, which
    // swallowed the page scroll and any press-and-hold that started on it. The +/- buttons (with
    // hold-to-repeat, above) and the arrow keys are now the only ways to change a value.

    paint();
    dial.__paint = paint;
    return dial;
  }

  function isLocked() {
    // Editing a step while its chain is counting down would silently change what "Reset" restores
    // and could move the finish line under the user, so the chain is read-only while running — and
    // while the introduction is being read, because the first step is already committed by then.
    //
    // A borrowed chain is locked for a different reason and for as long as it is borrowed: it is
    // somebody else's work, and the server would refuse the write anyway. Both answers are "this
    // chain may not be edited right now", which is the only question this function is asked.
    return run.status === "running" || run.status === "intro" || isReadOnly();
  }

  function afterEdit(step, skipPersist) {
    step.seconds = clampSeconds(step.hours * 3600 + step.minutes * 60 + step.secs);
    if (step.totalEl) {
      step.totalEl.textContent = fmtClock(step.seconds);
    }
    renderTotal();
    if (run.status === "idle" || run.status === "done") {
      renderRun();
    }
    if (!skipPersist) {
      persistChain();
      scheduleAutoSave();
    }
  }

  function splitSeconds(step) {
    step.hours = Math.floor(step.seconds / 3600);
    step.minutes = Math.floor((step.seconds % 3600) / 60);
    step.secs = step.seconds % 60;
  }

  // --- Full-screen editing ---------------------------------------------------
  // Both introductions are free text — the chain's runs to 2000 characters and a timer's to 500 —
  // and both normally sit in a box a few lines tall, which is a poor place to write a paragraph on
  // a phone. Each gets a toggle that expands its own box to the whole viewport and turns into an
  // "Exit" button that puts it back.
  //
  // **It is a CSS overlay, not the Fullscreen API, and that is deliberate.** The home launcher
  // frames every app in an iframe, and a framed document may only go fullscreen if the iframe's
  // `allow` list says so — Timer's does not. `requestFullscreen()` there rejects its promise and
  // nothing happens on screen, so the button would appear broken for everyone who opened Timer from
  // the home page while working perfectly for anyone who opened `/timer` directly. A fixed overlay
  // fills whatever viewport the app was given, which is the frame when framed and the window when
  // not, and needs no permission at all.
  //
  // Only one box is expanded at a time — the overlay covers the other controls, so there is nothing
  // else to press — and `exitFullscreen()` is the single way out, shared by the button, the Escape
  // key and anything that redraws the chain.
  let fullscreenActive = null;

  function syncFullscreenButton(button, on) {
    button.textContent = on ? t("btn.exitFullscreen") : t("btn.fullscreen");
    button.setAttribute("aria-pressed", on ? "true" : "false");
    const label = on ? t("btn.exitFullscreenAria") : t("btn.fullscreenAria");
    button.setAttribute("aria-label", label);
    button.title = label;
  }

  function refreshFullscreenLabels() {
    document.querySelectorAll(".tm-fs-toggle").forEach(function (button) {
      syncFullscreenButton(button, button.getAttribute("aria-pressed") === "true");
    });
  }

  function exitFullscreen() {
    const active = fullscreenActive;
    if (!active) {
      return;
    }
    fullscreenActive = null;
    active.container.classList.remove("is-fullscreen");
    document.body.classList.remove("tm-fullscreen-open");
    syncFullscreenButton(active.button, false);
    // Focus follows the box back rather than being dropped on the document: a caret that vanishes
    // on Exit loses the place the user was editing, which is the one thing this is meant to help.
    // Guarded, because the card may have been redrawn out from under it.
    if (document.body.contains(active.box)) {
      try { active.box.focus(); } catch (_e) { /* nothing focusable: harmless */ }
    }
  }

  function enterFullscreen(container, box, button) {
    exitFullscreen();
    fullscreenActive = { container: container, box: box, button: button };
    container.classList.add("is-fullscreen");
    // The page behind must not scroll under the overlay — on a phone that is the difference between
    // a full-screen editor and one the user can drag halfway off the screen.
    document.body.classList.add("tm-fullscreen-open");
    syncFullscreenButton(button, true);
    box.focus();
    // Land the caret at the end of what is already written, which is where someone expanding a box
    // to keep writing wants it.
    try { box.setSelectionRange(box.value.length, box.value.length); } catch (_e) { /* ignore */ }
  }

  function makeFullscreenToggle(container, box) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "tm-btn tm-btn-icon tm-fs-toggle";
    syncFullscreenButton(button, false);
    button.addEventListener("click", function () {
      if (fullscreenActive && fullscreenActive.container === container) {
        exitFullscreen();
      } else {
        enterFullscreen(container, box, button);
      }
    });
    return button;
  }

  // Escape is what everyone reaches for first, and a full-screen editor with no keyboard way out is
  // a trap on a laptop. The share dialog is checked first because it is drawn on top of everything,
  // including a full-screen editor: Escape must close what is actually in front of the user.
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") {
      return;
    }
    if (!shareEl.hidden) {
      event.preventDefault();
      closeShare();
      return;
    }
    if (fullscreenActive) {
      event.preventDefault();
      exitFullscreen();
    }
  });

  function renderList() {
    // A card being redrawn takes its textarea with it, so a full-screen editor anchored to one has
    // to be closed first — otherwise `tm-fullscreen-open` is left on the body with nothing on top
    // of it, and the page is scroll-locked with no way out.
    if (fullscreenActive && listEl.contains(fullscreenActive.container)) {
      exitFullscreen();
    }
    listEl.innerHTML = "";
    chain.forEach(function (step, index) {
      splitSeconds(step);
      const li = document.createElement("li");
      li.className = "tm-item";
      li.dataset.id = step.id;

      const head = document.createElement("div");
      head.className = "tm-item-head";

      const badge = document.createElement("span");
      badge.className = "tm-item-index";
      badge.textContent = String(index + 1);

      const label = document.createElement("input");
      label.className = "tm-item-label";
      label.type = "text";
      label.maxLength = 80;
      label.value = step.label;
      label.placeholder = defaultLabel(index);
      label.readOnly = isReadOnly();
      label.addEventListener("input", function () {
        step.label = label.value;
        rememberStepLanguage(step, lang);
        delete step.translations.label[lang === "vi" ? "en" : "vi"];
        scheduleStepCounterpartTranslation(step, "label");
        persistChain();
        scheduleAutoSave();
        if (run.index === index) {
          renderRun();
        }
      });

      const actions = document.createElement("div");
      actions.className = "tm-item-actions";
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "tm-btn tm-btn-icon";
      remove.textContent = "✕";
      remove.setAttribute("aria-label", t("btn.remove"));
      // Removing a timer from somebody else's chain is not a thing to grey out, it is a thing that
      // is not offered: the card is a copy of their work, and the only edit available is to take
      // your own copy of it first.
      remove.hidden = isReadOnly();
      remove.disabled = isReadOnly();
      remove.addEventListener("click", function () {
        if (isLocked()) {
          return;
        }
        chain = chain.filter(function (item) { return item.id !== step.id; });
        if (run.index >= chain.length) {
          run.index = 0;
        }
        resetRun();
        renderList();
        persistChain();
        scheduleAutoSave();
      });
      actions.appendChild(remove);

      head.appendChild(badge);
      head.appendChild(label);
      head.appendChild(actions);

      const dials = document.createElement("div");
      dials.className = "tm-dials";
      dials.appendChild(makeDial(step, "unit.hours",
        function () { return step.hours; },
        function (v) { step.hours = v; }, 23));
      dials.appendChild(makeDial(step, "unit.minutes",
        function () { return step.minutes; },
        function (v) { step.minutes = v; }, 59));
      dials.appendChild(makeDial(step, "unit.seconds",
        function () { return step.secs; },
        function (v) { step.secs = v; }, 59));

      const total = document.createElement("p");
      total.className = "tm-item-total";
      total.textContent = fmtClock(step.seconds);
      step.totalEl = total;

      // This timer's own introduction, read aloud slowly when it starts — distinct from the
      // chain's, which is read once before anything runs. It sits at the bottom of the card
      // because it is the one field that can be several lines long, and pushing the dials down
      // would cost the control that is reached most often.
      const intro = document.createElement("div");
      intro.className = "tm-item-intro";
      const introHead = document.createElement("div");
      introHead.className = "tm-item-intro-head";
      const introName = document.createElement("label");
      introName.className = "tm-item-intro-label";
      introName.textContent = t("step.intro");
      const introBox = document.createElement("textarea");
      introBox.className = "tm-item-intro-box";
      introBox.id = "tm-step-intro-" + step.id;
      introName.setAttribute("for", introBox.id);
      introBox.rows = 2;
      introBox.value = step.intro || "";
      introBox.placeholder = t("step.introPlaceholder");
      introBox.readOnly = isReadOnly();
      introBox.addEventListener("input", function () {
        step.intro = introBox.value;
        rememberStepLanguage(step, lang);
        delete step.translations.intro[lang === "vi" ? "en" : "vi"];
        scheduleStepCounterpartTranslation(step, "intro");
        persistChain();
        prefetchEditedVoice(step.intro);
        scheduleAutoSave();
      });
      introHead.appendChild(introName);
      introHead.appendChild(makeFullscreenToggle(intro, introBox));
      intro.appendChild(introHead);
      intro.appendChild(introBox);

      // What this timer plays when it is nearly out, and a button to hear it. Choosing between
      // several sounds by name alone is guessing, and a preview is the only honest way to pick —
      // it is also a click, which is the gesture a browser needs before it will let a page make
      // any noise at all, so the AudioContext is usually already unlocked before Start is pressed.
      const sound = document.createElement("div");
      sound.className = "tm-item-sound";
      const soundName = document.createElement("label");
      soundName.className = "tm-item-sound-label";
      soundName.textContent = t("step.sound");
      soundName.title = t("step.soundHint");
      const soundSelect = document.createElement("select");
      soundSelect.className = "tm-item-sound-select";
      soundSelect.id = "tm-sound-" + step.id;
      soundName.setAttribute("for", soundSelect.id);
      SOUND_IDS.forEach(function (id) {
        const option = document.createElement("option");
        option.value = id;
        option.textContent = t("sound." + id);
        soundSelect.appendChild(option);
      });
      soundSelect.value = stepSound(step);
      // `select` has no read-only state, so this is the one control that really is disabled. It is
      // styled back to plain text in read-only, because greying it out would say "broken" where the
      // rest of the panel says "somebody else's". The preview button beside it stays live: hearing
      // the bell is not editing anything.
      soundSelect.disabled = isReadOnly();
      soundSelect.addEventListener("change", function () {
        step.sound = soundId(soundSelect.value);
        persistChain();
        scheduleAutoSave();
        // Hearing it the moment it is chosen is the whole point of the control; "none" is silence,
        // and `playSound` treats it as such rather than needing a special case here.
        playSound(step.sound);
      });
      const preview = document.createElement("button");
      preview.type = "button";
      preview.className = "tm-btn tm-btn-icon tm-item-sound-preview";
      preview.textContent = "▶";
      preview.setAttribute("aria-label", t("btn.preview"));
      preview.title = t("btn.preview");
      preview.addEventListener("click", function () { playSound(stepSound(step)); });
      sound.appendChild(soundName);
      sound.appendChild(soundSelect);
      sound.appendChild(preview);

      li.appendChild(head);
      li.appendChild(dials);
      li.appendChild(total);
      li.appendChild(sound);
      li.appendChild(intro);
      listEl.appendChild(li);
    });

    emptyEl.hidden = chain.length > 0;
    renderTotal();
    syncItemStates();
  }

  function renderTotal() {
    if (!chain.length) {
      totalEl.textContent = "";
      return;
    }
    // One number, again. The closing sound is played *inside* the timer it belongs to, so the chain
    // takes exactly as long as its timers add up to — when the bell was a phase of its own it was
    // not, and the total had to say so.
    totalEl.textContent = t("chain.total", { time: fmtClock(chainTotal()), n: chain.length });
  }

  /** The step the run is on, last brought into view. `-1` is "nothing is running". */
  let revealedIndex = -1;

  /** Breathing room between the run head and the top of the timer being revealed. */
  const REVEAL_GAP = 12;

  function syncItemStates() {
    const items = listEl.children;
    const live = run.status === "running" || run.status === "paused";
    let current = null;
    for (let i = 0; i < items.length; i += 1) {
      const active = live && i === run.index;
      const done = run.status === "done" || (live && i < run.index);
      items[i].classList.toggle("is-current", active);
      items[i].classList.toggle("is-done", done);
      if (active) { current = items[i]; }
    }
    revealCurrent(live ? run.index : -1, current);
  }

  /**
   * Keep the timer that is running on screen as the chain moves through the list.
   *
   * The run head is sticky, so the countdown itself never leaves — but the *list* is where a reader
   * sees which timer that is, what it says and what is coming next, and on any chain longer than a
   * screen the highlight walks off the bottom and stays there. The chain then advances silently
   * behind the fold and following it means scrolling by hand every few minutes, which is exactly
   * what a hands-free timer is for not doing.
   *
   * It is driven from `syncItemStates` — the one function that decides which item is current — so
   * the scroll cannot drift from the highlight it is chasing. `revealedIndex` makes it fire on a
   * *change* of step rather than on every tick: without it the page would fight any attempt to
   * scroll away, four times a second.
   *
   * It scrolls the item's **top** to just under the run head rather than centring it. Centring
   * reads well until a timer is taller than the space between the sticky head and the pinned bar —
   * one with a long introduction easily is — and then the middle of the item is centred and its
   * *start*, which is the label and the countdown a reader is looking for, sits above the fold
   * behind the head. Aligning the top is what "see the timer that is running" means, and it
   * degrades correctly: the browser clamps at the end of the page, so the last timer of a chain
   * simply lands as high as it can.
   */
  function revealCurrent(index, el) {
    if (index === revealedIndex) {
      return;
    }
    revealedIndex = index;
    if (index < 0 || !el) {
      return;
    }
    // Nothing to reveal on a tab that is not showing the chain, and scrolling a hidden element
    // still moves the page — it would scroll the library the reader is actually reading.
    if (tabs.chain.panel.hidden || !el.offsetParent) {
      return;
    }
    const head = document.querySelector(".tm-run");
    // The head is sticky, so its on-screen bottom *is* the top of the usable band.
    const clearance = head ? Math.max(0, head.getBoundingClientRect().bottom) : 0;
    const top = el.getBoundingClientRect().top + window.scrollY - clearance - REVEAL_GAP;
    let behavior = "smooth";
    try {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { behavior = "auto"; }
    } catch (_e) { /* no matchMedia: keep the default */ }
    try {
      window.scrollTo({ top: Math.max(0, top), behavior: behavior });
    } catch (_e) {
      // Older engines reject the options object rather than ignoring it, and a timer that cannot
      // scroll must still run.
      try { window.scrollTo(0, Math.max(0, top)); } catch (_e2) { /* ignore */ }
    }
  }

  // --- The run engine --------------------------------------------------------

  // --- Reading speed: the two controls ---------------------------------------
  //
  // The setup one decides where this chain's readings begin and is saved with the chain; the run
  // one moves the reading actually under way. Both draw the same value when they agree, which they
  // do until somebody nudges the run — after that the run head shows the pace being heard and the
  // builder still shows what the chain is saved as, because those really are two different facts.

  function renderSpeed() {
    if (speedSetupValue) { speedSetupValue.textContent = speedLabel(chainSpeed); }
    if (speedRunValue) { speedRunValue.textContent = speedLabel(runSpeed); }
    const steps = speedSteps();
    const lowest = steps.length ? steps[0] : 0;
    const highest = steps.length ? steps[steps.length - 1] : 0;
    if (speedSetupDown) { speedSetupDown.disabled = isReadOnly() || chainSpeed <= lowest; }
    if (speedSetupUp) { speedSetupUp.disabled = isReadOnly() || chainSpeed >= highest; }
    if (speedRunDown) { speedRunDown.disabled = runSpeed <= lowest; }
    if (speedRunUp) { speedRunUp.disabled = runSpeed >= highest; }
    if (speedRunBox) {
      // Shown while anything can be read: the introduction phase, and the run itself (each timer's
      // own introduction is read as that timer starts).
      speedRunBox.hidden = !(run.status === "intro" || run.status === "running"
                             || run.status === "paused");
    }
  }

  function persistChainSpeed() {
    try {
      window.localStorage.setItem(SPEED_KEY, String(chainSpeed));
    } catch (_e) {
      /* storage full or unavailable: the pace simply is not restored next time */
    }
  }

  function restoreChainSpeed() {
    try {
      const raw = window.localStorage.getItem(SPEED_KEY);
      if (raw !== null) { chainSpeed = clampSpeed(parseInt(raw, 10)); }
    } catch (_e) {
      /* private mode: the default pace is fine */
    }
    runSpeed = chainSpeed;
  }

  /** Move the chain's configured pace. Also moves the live one while nothing is being read, so the
   *  next run starts where the builder says — otherwise setting it up would appear to do nothing
   *  until the page was reloaded. */
  function nudgeChainSpeed(delta) {
    if (isReadOnly()) { return; }
    const next = clampSpeed(chainSpeed + delta);
    if (next === chainSpeed) { return; }
    chainSpeed = next;
    if (run.status === "idle" || run.status === "done") { runSpeed = next; }
    persistChainSpeed();
    renderSpeed();
  }

  /** Move the pace of the reading under way.
   *
   *  It takes effect on the **next chunk**, not the current one, and that is a deliberate choice
   *  rather than a limitation worth hiding. The audio for a chunk is already synthesised at its
   *  pace, and the alternative — restarting the reading at the new speed — would repeat a sentence
   *  the listener has just heard every time they pressed the button. A chunk is one sentence or
   *  about 120 characters, so the change arrives within a few seconds and the label moves at once,
   *  which is what tells them the press registered.
   */
  function nudgeRunSpeed(delta) {
    const next = clampSpeed(runSpeed + delta);
    if (next === runSpeed) { return; }
    runSpeed = next;
    renderSpeed();
  }

  function currentStep() {
    return chain[run.index] || null;
  }

  function remainingMs() {
    if (run.status === "running") {
      return Math.max(0, run.endsAt - Date.now());
    }
    return Math.max(0, run.remainingMs);
  }

  function renderRun() {
    const step = currentStep();
    const closing = run.cued && (run.status === "running" || run.status === "paused");
    runEl.classList.toggle("is-running", run.status === "running");
    runEl.classList.toggle("is-done", run.status === "done");
    runEl.classList.toggle("is-intro", run.status === "intro");
    // The last ten seconds of a timer, i.e. from the moment it enters that window — which is the
    // moment its closing sound is played, when it has one. A timer with the sound turned off still
    // gets it: it is the same fact, for anyone who has the volume down or cannot hear it.
    runEl.classList.toggle("is-closing", closing);

    // The +/− pair is offered whenever a reading can be under way: while the chain's introduction
    // is being read, and for the whole run, because each timer's own introduction is read as that
    // timer starts. Idle and done have nothing to pace.
    renderSpeed();

    if (run.status === "done") {
      startLabel.textContent = t("btn.restart");
      // The closing line the user typed, in place of the bare "finished" status. With an empty box
      // there is still a run head to label, so it falls back to that status — an empty ending means
      // nothing is *said*, not that the head goes blank.
      nowLabel.textContent = closingText() || t("now.done");
      nowTime.textContent = fmtClock(0);
      nowMeta.textContent = "";
      progress.style.width = "100%";
    } else if (run.status === "intro") {
      // The chain has not started: the big number is the first step's length, not a countdown, and
      // Start becomes Skip so the introduction is never something the user has to sit through.
      startLabel.textContent = t("btn.skipIntro");
      nowLabel.textContent = t("now.intro");
      nowTime.textContent = fmtClock(chain.length ? chain[0].seconds : 0);
      nowMeta.textContent = chain.length
        ? t("now.next", { label: chain[0].label || defaultLabel(0) })
        : "";
      progress.style.width = "0%";
    } else if (run.status === "idle") {
      startLabel.textContent = t("btn.start");
      nowLabel.textContent = t("now.idle");
      nowTime.textContent = fmtClock(step ? step.seconds : 0);
      nowMeta.textContent = chain.length ? t("chain.total", { time: fmtClock(chainTotal()), n: chain.length }) : "";
      progress.style.width = "0%";
    } else {
      startLabel.textContent = run.status === "running" ? t("btn.pause") : t("btn.resume");
      const name = (step && step.label) || defaultLabel(run.index);
      const prefix = run.status === "paused" ? t("now.paused") + " · " : "";
      nowLabel.textContent = prefix + t("now.step", { n: run.index + 1, total: chain.length })
        + " · " + name;
      const left = remainingMs();
      nowTime.textContent = fmtClock(left / 1000);
      const span = step ? step.seconds * 1000 : 0;
      progress.style.width = span > 0 ? String(Math.min(100, ((span - left) / span) * 100)) + "%" : "0%";
      const next = chain[run.index + 1];
      nowMeta.textContent = next
        ? t("now.next", { label: next.label || defaultLabel(run.index + 1) })
        : t("now.last");
    }

    startBtn.disabled = chain.length === 0;
    resetBtn.disabled = chain.length === 0 || run.status === "idle";
  }

  function stopTicking() {
    if (run.timerId) {
      clearInterval(run.timerId);
      run.timerId = 0;
    }
  }

  function startTicking() {
    stopTicking();
    // 200ms is four repaints a second: fast enough that the seconds digit never looks late, slow
    // enough to be free. Correctness does not depend on it — every frame recomputes from the
    // deadline — so a throttled background tab only means a stale display, not a stale clock.
    run.timerId = setInterval(tick, 200);
  }

  // One deadline crossing, as pure state: which boundary was passed, and nothing audible. The
  // sound is left to the caller because a tab that was throttled for a minute can cross several
  // boundaries in one tick, and only the timer it *lands* in should be heard — otherwise a phone
  // coming out of a pocket rings four bells on top of each other.
  function advanceOnce() {
    if (run.index >= chain.length - 1) {
      run.status = "done";
      run.remainingMs = 0;
      return "done";
    }
    run.index += 1;
    // The new timer has not sounded yet. Resetting the latch here rather than at the cue is what
    // makes a chain of ten timers ring ten times and a chain walked through in one throttled tick
    // ring at most once — the steps it skipped never get their latch tested.
    run.cued = false;
    run.endsAt += chain[run.index].seconds * 1000;
    return "step";
  }

  // The closing sound of the timer that is running now, played once, when CUE_MS is left.
  //
  // A timer shorter than the lead time never has ten seconds left, so it sounds at its start
  // instead of not at all: "as it runs out" is the promise, and for a five-second timer the whole
  // of it is running out.
  function maybeCue() {
    if (run.status !== "running" || run.cued) {
      return;
    }
    const step = currentStep();
    if (!step || (run.endsAt - Date.now()) > CUE_MS) {
      return;
    }
    run.cued = true;
    playSound(stepSound(step));
  }

  function tick() {
    if (run.status !== "running") {
      return;
    }
    // A while loop, not an if: a backgrounded tab can come back with several short steps already
    // elapsed, and each of them must be walked through rather than the chain resuming as if only
    // one had passed. Advancing the deadline by the next step's length (rather than from "now")
    // also keeps the whole chain drift-free.
    let landed = null;
    while (run.status === "running" && Date.now() >= run.endsAt) {
      landed = advanceOnce();
    }
    if (landed === "step") {
      announceStart(run.index);
    } else if (landed === "done") {
      stopTicking();
      releaseWakeLock();
      speakClosing();
    }
    maybeCue();
    renderRun();
    syncItemStates();
  }

  function beginChain(diagnostic, reason) {
    run.index = 0;
    run.cued = false;
    run.status = "running";
    run.endsAt = Date.now() + chain[0].seconds * 1000;
    startTicking();
    acquireWakeLock();
    emitIntroDiagnostic(diagnostic, "chain_started", {
      reason: reason || "intro_complete",
      timerIndex: 0,
    });
    // Spoken from inside the Start click when there is no introduction, which is what unlocks
    // speech on a phone; every later announcement in the chain then comes from a timer with no
    // gesture behind it. After an introduction, speech is already unlocked.
    announceStart(0);
    emitIntroDiagnostic(diagnostic, "first_timer_dispatched", {
      timerIndex: 0,
      engine: serverVoiceReady() ? "azure" : (speechSynth() ? "device" : "none"),
    });
    if (activeIntroDiagnostic === diagnostic) {
      activeIntroDiagnostic = null;
    }
    // A first timer shorter than the lead time is already inside its own closing window, and
    // waiting for the next repaint to notice would put the sound up to 200 ms late.
    maybeCue();
  }

  function startRun() {
    if (!chain.length) {
      return;
    }
    ensureAudio();
    if (run.status === "intro") {
      // Skip: stop reading and start the chain now. The introduction is a courtesy, never a gate.
      const diagnostic = activeIntroDiagnostic;
      emitIntroDiagnostic(diagnostic, "user_skip", { reason: "user_skip" });
      stopIntro("user_skip");
      note(introNote, "", false);
      beginChain(diagnostic, "user_skip");
    } else if (run.status === "running") {
      run.remainingMs = remainingMs();
      run.status = "paused";
      stopTicking();
      // stopIntro(), not stopSpeech(): a timer's introduction is read as a chunked session, and
      // cancelling only the current utterance would leave its remaining sentences to arrive one
      // by one while the chain is paused.
      stopIntro();
      stopSound();
      releaseWakeLock();
    } else if (run.status === "paused") {
      run.endsAt = Date.now() + run.remainingMs;
      run.status = "running";
      startTicking();
      acquireWakeLock();
    } else {
      const intro = introText();
      // Every run begins at the pace the chain is configured with, whatever the +/− pair was moved
      // to during the last one. "Bắt đầu ở tốc độ đọc mặc định" is the request, and it is also the
      // only arrangement that does not surprise: a nudge made once for one reading should not
      // quietly become how this chain sounds forever.
      runSpeed = clampSpeed(chainSpeed);
      // The introduction is read first and the chain waits for it. `speakIntro` answers false when
      // there is nothing to read or no engine to read it with, and then the chain starts exactly as
      // it always did — a missing capability disables only itself.
      stopSound();
      run.index = 0;
      run.cued = false;
      run.remainingMs = 0;
      run.endsAt = 0;
      run.serial += 1;
      const serial = run.serial;
      const diagnostic = intro ? newIntroDiagnostic() : null;
      activeIntroDiagnostic = diagnostic;
      // Set before speaking, never after: the callback refuses to start a chain the user has since
      // skipped, reset or replaced by testing both state and identity.
      run.status = "intro";
      emitIntroDiagnostic(diagnostic, "run_start", {
        chars: intro.length,
        serverReady: serverVoiceReady(),
        synthReady: !!speechSynth(),
      });
      const reading = intro
        ? speakIntro(intro, function (reason) {
            const serialMatch = run.serial === serial;
            emitIntroDiagnostic(diagnostic, "intro_callback", {
              reason: (run.status === "intro" && serialMatch) ? (reason || "intro_complete") : "stale_callback",
              serialMatch: serialMatch,
            });
            if (run.status !== "intro" || !serialMatch) {
              return;
            }
            note(introNote, "", false);
            beginChain(diagnostic, "intro_complete");
            renderRun();
            syncItemStates();
            renderList();
          }, diagnostic)
        : false;
      if (reading) {
        acquireWakeLock();
        note(introNote, t("intro.reading"), false);
      } else {
        emitIntroDiagnostic(diagnostic, "intro_not_started", {
          reason: (!speechSynth() && !serverVoiceReady()) ? "no_engine" : "server_unavailable",
        });
        note(introNote, (intro && !speechSynth() && !serverVoiceReady()) ? t("intro.unavailable") : "", false);
        beginChain(diagnostic, "no_engine");
      }
    }
    renderRun();
    syncItemStates();
    renderList();
  }

  function resetRun() {
    stopTicking();
    const diagnostic = activeIntroDiagnostic;
    emitIntroDiagnostic(diagnostic, "run_reset", { reason: "reset" });
    stopIntro("reset");
    if (activeIntroDiagnostic === diagnostic) {
      activeIntroDiagnostic = null;
    }
    stopSound();
    releaseWakeLock();
    run.serial += 1;
    run.status = "idle";
    run.index = 0;
    run.cued = false;
    run.remainingMs = 0;
    run.endsAt = 0;
    note(introNote, "", false);
    renderRun();
    syncItemStates();
  }

  // --- Chain editing ---------------------------------------------------------
  function addStep(seconds, label, intro, sound) {
    const step = {
      id: uid(),
      label: label || "",
      intro: intro || "",
      sound: soundId(sound),
      seconds: clampSeconds(seconds === undefined ? 60 : seconds),
      translations: {},
    };
    chain.push(step);
    resetRun();
    renderList();
    persistChain();
    return step;
  }

  function translationSource(values, current) {
    if (!values || typeof values !== "object") {
      return null;
    }
    for (const key of ["vi", "en"]) {
      if (typeof values[key] === "string" && values[key].trim() === current.trim()) {
        return key;
      }
    }
    const keys = ["vi", "en"].filter(function (key) {
      return typeof values[key] === "string" && values[key].trim();
    });
    return keys.length === 1 ? keys[0] : null;
  }

  async function translateRestoredContent(sourceLanguage) {
    const revision = ++translationRevision;
    const fallbackSource = sourceLanguage === "en" ? "en" : "vi";
    let introSource = translationSource(introTranslations, introText());
    if (!introSource && introText()) {
      introSource = fallbackSource;
      introTranslations[introSource] = introText();
      persistIntroTranslations();
    }
    if (introTranslations[lang]) {
      setIntro(introTranslations[lang]);
    } else if (introSource && introSource !== lang) {
      await translateIntroFor(lang, introSource, introTranslations[introSource]);
    }
    const work = [];
    chain.forEach(function (step) {
      ["label", "intro"].forEach(function (field) {
        let values = step.translations && step.translations[field];
        if (values && typeof values[lang] === "string" && values[lang].trim()) {
          step[field] = values[lang].trim();
          return;
        }
        let sourceLang = translationSource(values, step[field]);
        if (!sourceLang && (step[field] || "").trim()) {
          sourceLang = fallbackSource;
          step.translations = cleanStepTranslations(step.translations);
          step.translations[field] = step.translations[field] || {};
          step.translations[field][sourceLang] = step[field].trim();
          values = step.translations[field];
        }
        if (!sourceLang || sourceLang === lang) {
          return;
        }
        const source = values[sourceLang] || step[field];
        work.push(translateStepField(step, field, lang, sourceLang, source, revision));
      });
    });
    work.push(translateClosingFor(lang, fallbackSource, closingRevision, true));
    await Promise.all(work);
    if (revision === translationRevision) {
      renderList();
      persistChain();
    }
  }

  function loadSteps(steps, intro, closing, translations, sourceLanguage) {
    introRevision += 1;
    chain = (steps || []).map(function (step) {
      return {
        id: uid(),
        label: typeof step.label === "string" ? step.label : "",
        intro: typeof step.intro === "string" ? step.intro : "",
        sound: soundId(step.sound),
        seconds: clampSeconds(Number(step.seconds)),
        translations: cleanStepTranslations(step.translations),
      };
    }).filter(function (step) { return step.seconds > 0; });
    // Loading replaces the whole chain, and the introduction is part of it — a built-in chain has
    // none, so it clears, exactly as its steps replace whatever was being edited.
    setIntro(typeof intro === "string" ? intro : "");
    setIntroTranslations(translations);
    // The closing words are part of the chain too, so loading one adopts its ending. A chain saved
    // before they existed carries none, and `cleanClosing` answers the default for it rather than
    // silently leaving the previous chain's ending attached to somebody else's session.
    setClosing(closing);
    resetRun();
    renderList();
    persistChain();
    translateRestoredContent(sourceLanguage);
  }

  function newChain() {
    if (!capabilities.signIn) {
      return;
    }
    if (!capabilities.signedIn) {
      window.top.location.href = "/auth/login?next=" + encodeURIComponent("/timer");
      return;
    }
    if (autoSaveTimer) {
      window.clearTimeout(autoSaveTimer);
      autoSaveTimer = 0;
    }
    autoSaveDirty = false;
    loadedPurpose = "";
    setSource(null);
    loadSteps([{ seconds: 60 }], "", [], {}, lang);
    setName("");
    chainSpeed = 0;
    runSpeed = 0;
    persistChainSpeed();
    renderSpeed();
    showTab("chain");
    note(saveNote, "", false);
    saveName.focus();
  }

  // --- Yours and Explore -----------------------------------------------------
  function card(title, meta, actions) {
    const li = document.createElement("li");
    li.className = "tm-card";
    const h = document.createElement("h3");
    h.textContent = title;
    const m = document.createElement("p");
    m.className = "tm-card-meta";
    m.textContent = meta;
    const row = document.createElement("div");
    row.className = "tm-card-actions";
    actions.forEach(function (btn) { row.appendChild(btn); });
    li.appendChild(h);
    li.appendChild(m);
    li.appendChild(row);
    return li;
  }

  function button(label, onClick) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "tm-btn tm-btn-icon";
    btn.textContent = label;
    btn.addEventListener("click", onClick);
    return btn;
  }

  /** The star on a card. A toggle, so it is a real `aria-pressed` button rather than two buttons
   *  that swap places — a control that moves under the finger is one people mis-tap.
   *
   *  **Un-starring asks first; starring does not.** That asymmetry is the whole point of the
   *  confirm: adding a star is free to undo, while removing one destroys a list the reader built by
   *  hand and there is no way back to it. A confirm on both would be a dialog in the way of the
   *  cheap direction. */
  function starButton(item, noteEl, onChanged) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "tm-btn tm-btn-icon tm-star";
    let busy = false;

    function paint() {
      const on = !!item.starred;
      btn.classList.toggle("is-on", on);
      btn.textContent = on ? "★" : "☆";
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      const label = t(on ? "star.remove" : "star.add");
      btn.setAttribute("aria-label", label);
      btn.title = label;
    }

    btn.addEventListener("click", function () {
      // A second tap while the first is still in flight would send the opposite request and let the
      // two land in either order, leaving the star showing the loser.
      if (busy) {
        return;
      }
      const wanted = !item.starred;
      if (!wanted && !window.confirm(t("confirm.unstar", { name: item.name }))) {
        return;
      }
      busy = true;
      btn.disabled = true;
      getJson(BASE + "/api/chains/" + encodeURIComponent(item.id) + "/favourite",
              { method: wanted ? "POST" : "DELETE" })
        .then(function (res) {
          busy = false;
          btn.disabled = false;
          if (!res.ok || !res.body || typeof res.body.starred !== "boolean") {
            // The star is left exactly as it was. Showing it filled because the tap happened, when
            // the server never agreed, is how someone loses a favourite without being told.
            // The message goes to the note of the list the button is *in*: the two lists live in
            // different tabs, so writing it to the other one is the same as saying nothing.
            note(noteEl, t("star.failed"), true);
            noteEl.hidden = false;
            paint();
            return;
          }
          // The server's answer, not the wish: it is the only thing that knows.
          item.starred = res.body.starred;
          paint();
          syncStar(item);
          onChanged(item);
        });
    });

    paint();
    return btn;
  }

  function chainSeconds(item) {
    return (item.steps || []).reduce(function (sum, step) { return sum + (step.seconds || 0); }, 0);
  }

  function openChain(item, isCopy, countLoad) {
    loadSteps(item.steps, item.intro, item.closing, item.introTranslations, item.language);
    // The pace travels with the chain, like its introduction: a chain saved before this existed
    // has no `introSpeed` at all, and `clampSpeed` answers 0 — the app's own pace, which is
    // exactly how such a chain has always been read.
    chainSpeed = clampSpeed(item.introSpeed);
    runSpeed = chainSpeed;
    persistChainSpeed();
    renderSpeed();
    setName(item.name);
    loadedPurpose = (item.purpose || "").trim();
    // `isCopy` is exactly "this is not yours", which is the same question read-only asks — Explore
    // and Favourites pass `!item.mine`, Yours passes false. Recorded before the tab is shown so the
    // panel is already read-only by the time it is looked at, rather than editable for a frame.
    setSource(isCopy ? item : null);
    showTab("chain");
    note(saveNote, t(isCopy ? "loadedCopy" : "loaded", { name: item.name }), false);
    if (countLoad) {
      recordLoad(item);
    }
  }

  // --- Sharing a chain -------------------------------------------------------
  // A chain is shared as one link, shown two ways: a full-screen QR code to point a phone at, and
  // the same link as text with a button that copies it. Both come from **one** server answer
  // (`/api/chains/<id>/share`), so the picture and the text can never point at different places —
  // which is precisely what building the link in the browser would risk, and what nothing would
  // ever report.
  //
  // The dialog is a fixed overlay rather than `<dialog>`: `showModal()` is unevenly supported inside
  // an iframe, and the home launcher frames every app.
  let shareUrl = "";
  let shareToken = 0;

  // The share icon: the three-connected-dots glyph everyone already reads as "share". Drawn inline
  // rather than typed as a character because the Unicode candidates (⤴, ⧉) render as hairline
  // arrows at this size on most systems — a control nobody recognises is a control nobody presses.
  // `currentColor`, so it follows the button's own colour and the platform's dark scheme for free.
  const SHARE_ICON =
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" ' +
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' +
    '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/>' +
    '<path d="M8.6 13.5 15.4 17.5"/><path d="M15.4 6.5 8.6 10.5"/></svg>';

  function shareButton(item) {
    const btn = button("", function () { openShare(item); });
    btn.classList.add("tm-share-btn");
    // A constant string of our own, and the only markup this file writes: there is nothing here a
    // chain's name or an owner could reach.
    btn.innerHTML = SHARE_ICON;
    const label = t("share.aria", { name: item.name });
    btn.setAttribute("aria-label", label);
    btn.title = t("share.title");
    return btn;
  }

  function openShare(item) {
    const token = ++shareToken;
    shareUrl = "";
    shareEl.hidden = false;
    document.body.classList.add("tm-dialog-open");
    shareTitle.textContent = t("share.heading", { name: item.name });
    shareImg.hidden = true;
    shareImg.removeAttribute("src");
    shareImg.alt = t("share.qrAlt", { name: item.name });
    shareUrlEl.textContent = "";
    shareCopyBtn.disabled = true;
    note(shareNote, t("share.loading"), false);
    // Focus moves into the dialog, so Escape and the buttons are reachable from the keyboard and a
    // screen reader is not left reading the list behind it.
    try { shareCloseBtn.focus(); } catch (_e) { /* ignore */ }

    getJson(BASE + "/api/chains/" + encodeURIComponent(item.id) + "/share").then(function (res) {
      // A second card tapped while the first was in flight: the answers may land in either order,
      // and the loser must not overwrite the dialog the user is actually looking at.
      if (token !== shareToken) {
        return;
      }
      if (res.status === 404) {
        note(shareNote, t("share.gone"), true);
        return;
      }
      if (!res.ok || !res.body || typeof res.body.url !== "string" || typeof res.body.qr !== "string") {
        note(shareNote, t("share.failed"), true);
        return;
      }
      shareUrl = res.body.url;
      shareImg.src = res.body.qr;
      shareImg.hidden = false;
      shareUrlEl.textContent = shareUrl;
      shareCopyBtn.disabled = false;
      note(shareNote, "", false);
    });
  }

  function closeShare() {
    shareToken += 1;
    shareEl.hidden = true;
    document.body.classList.remove("tm-dialog-open");
    shareImg.removeAttribute("src");
    shareUrl = "";
  }

  /** Copy the link. `navigator.clipboard` is not always there — it needs a secure context, and it
   *  can reject outright — so the old `execCommand` path is kept as the fallback rather than left to
   *  fail silently. If both fail the note says so and the link is on screen to copy by hand, which
   *  is the one outcome that always works. */
  function copyShareUrl() {
    if (!shareUrl) {
      return;
    }
    function fallback() {
      const box = document.createElement("textarea");
      box.value = shareUrl;
      // Off-screen rather than hidden: a `display: none` element cannot be selected, so the copy
      // would quietly do nothing.
      box.setAttribute("readonly", "readonly");
      box.style.position = "fixed";
      box.style.top = "-1000px";
      box.style.opacity = "0";
      document.body.appendChild(box);
      let ok = false;
      try {
        box.select();
        ok = document.execCommand("copy");
      } catch (_e) {
        ok = false;
      }
      document.body.removeChild(box);
      note(shareNote, t(ok ? "share.copied" : "share.copyFailed"), !ok);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(shareUrl).then(function () {
        note(shareNote, t("share.copied"), false);
      }, fallback);
      return;
    }
    fallback();
  }

  // Loading a chain from Explore is the one thing the server can see somebody do with somebody
  // else's work, so it is what "popular" counts. It is fire-and-forget on purpose: the chain is
  // already open by the time this runs, so nothing the tally does — including failing — may reach
  // the person who loaded it.
  function recordLoad(item) {
    if (!capabilities.persists || !item || !item.id) {
      return;
    }
    getJson(BASE + "/api/chains/" + encodeURIComponent(item.id) + "/load", { method: "POST" })
      .then(function (res) {
        if (!res.ok || !res.body || typeof res.body.loads !== "number") {
          return;
        }
        item.loads = res.body.loads;
        // The count on the card is refreshed, but the list is deliberately not reordered under
        // somebody who is still looking at it — the new order arrives with the next load of the
        // section, which is where a reshuffle is expected rather than startling.
        renderExplore();
      });
  }

  function renderSort() {
    sortEl.innerHTML = "";
    // Nothing to order when there is nothing to show, and a dead control above an empty list reads
    // as a fault. It comes back with the chains.
    if (!capabilities.persists || exploreState !== "ready" || !exploreChains.length) {
      return;
    }
    SORTS.forEach(function (sort) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "tm-chip" + (sort === exploreSort ? " is-active" : "");
      chip.textContent = t("sort." + sort);
      chip.setAttribute("aria-pressed", sort === exploreSort ? "true" : "false");
      chip.addEventListener("click", function () { setSort(sort); });
      sortEl.appendChild(chip);
    });
  }

  function setSort(next) {
    if (SORTS.indexOf(next) === -1 || next === exploreSort) {
      return;
    }
    exploreSort = next;
    try { window.localStorage.setItem(SORT_KEY, exploreSort); } catch (_e) { /* ignore */ }
    renderSort();
    // The order is the server's — it holds the load counts, and the 200-chain cap has to be applied
    // after ordering or "popular" would only ever be the newest 200 reshuffled.
    loadExploreChains();
  }

  function renderFilter() {
    filterEl.innerHTML = "";
    const purposes = [];
    exploreChains.forEach(function (item) {
      const purpose = (item.purpose || "").trim();
      if (purpose && purposes.indexOf(purpose) === -1) {
        purposes.push(purpose);
      }
    });
    // A filter over one purpose — or none — is a control that can only ever be a no-op, so it is
    // not drawn at all rather than shown as a single dead chip.
    if (purposes.length < 2) {
      purposeFilter = "";
    } else {
      const all = [""].concat(purposes);
      all.forEach(function (purpose) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "tm-chip" + (purpose === purposeFilter ? " is-active" : "");
        chip.textContent = purpose || t("explore.all");
        chip.addEventListener("click", function () {
          purposeFilter = purpose;
          renderFilter();
          renderExplore();
        });
        filterEl.appendChild(chip);
      });
    }
  }

  function renderExplore() {
    renderSort();
    exploreEl.innerHTML = "";
    if (!capabilities.persists || exploreState === "error") {
      exploreNote.textContent = t("explore.unavailable");
      return;
    }
    if (exploreState === "loading") {
      exploreNote.textContent = "";
      return;
    }
    const visible = exploreChains.filter(function (item) {
      return !purposeFilter || (item.purpose || "").trim() === purposeFilter;
    });
    exploreNote.textContent = exploreChains.length ? "" : t("explore.empty");
    visible.forEach(function (item) {
      const who = item.mine ? t("explore.mine") : t("explore.by", { who: item.owner || "?" });
      // The use count is only shown once a chain has one. A grid of "0 uses" would say nothing
      // except that the feature is new, and it is the number the Popular order is made of, so it
      // belongs on the card wherever it exists rather than only when Popular is selected.
      const uses = item.loads > 0 ? " · " + t("explore.uses", { n: item.loads }) : "";
      // Load, then share. Editing someone else's chain is not a button that is hidden here, it is a
      // thing the server will not do: every write carries the owner in its WHERE clause.
      const actions = [button(t("btn.load"), function () { openChain(item, !item.mine, true); })];
      // Sharing needs neither an identity nor ownership — the link opens a chain anyone may already
      // see on this very list, so requiring sign-in to hand it on would protect nothing.
      actions.push(shareButton(item));
      // The star needs somewhere to keep it and somebody to keep it for, so it is offered only to a
      // signed-in reader — and never on your own chain, which is already in Yours above the
      // favourites and would otherwise appear twice on that one screen.
      if (canFavourite() && !item.mine) {
        actions.push(starButton(item, exploreNote, function () {
          // Yours is where favourites live, so it is refetched rather than patched: the un-starred
          // card has to leave that list, and a starred one has to arrive in the right position.
          loadSavedChains();
        }));
      }
      exploreEl.appendChild(card(
        item.name,
        (item.purpose ? item.purpose + " · " : "") + who + " · "
          + t("card.meta", { n: (item.steps || []).length, time: fmtShort(chainSeconds(item)) })
          + uses,
        actions
      ));
    });
  }

  function canFavourite() {
    return capabilities.persists && capabilities.signIn && capabilities.signedIn;
  }

  /** The same chain appears in more than one list, as a separate object in each. Starring it in
   *  Explore therefore has to reach the copy in Favourites, or the two stars on one screen disagree
   *  about the same chain — which reads as the app losing the change rather than as two lists. */
  function syncStar(changed) {
    [exploreChains, favouriteChains, savedChains].forEach(function (list) {
      list.forEach(function (item) {
        if (item !== changed && item.id === changed.id) {
          item.starred = changed.starred;
        }
      });
    });
  }

  function renderFavourites() {
    favEl.innerHTML = "";
    // Hidden outright rather than shown empty. A reader who has never starred anything is not
    // missing a section; on a first visit an empty "Favourites" heading reads as a fault.
    if (!canFavourite()) {
      favHeading.hidden = true;
      favNote.hidden = true;
      return;
    }
    favHeading.hidden = false;
    favHeading.textContent = t("yours.favHeading");
    if (!favouriteChains.length) {
      // The empty state says where the star is, because it is in the *other* tab — an instruction
      // nobody can follow from this screen alone is worse than no instruction.
      note(favNote, t("yours.favEmpty"), false);
      favNote.hidden = false;
      return;
    }
    favNote.hidden = true;
    favNote.textContent = "";
    favouriteChains.forEach(function (item) {
      favEl.appendChild(card(
        item.name,
        (item.purpose ? item.purpose + " · " : "")
          + t("explore.by", { who: item.owner || "?" }) + " · "
          + t("card.meta", { n: (item.steps || []).length, time: fmtShort(chainSeconds(item)) }),
        [
          // A copy, exactly as it would be from Explore: this is still somebody else's chain, and
          // starring it changed nothing about who owns it.
          button(t("btn.load"), function () { openChain(item, true, true); }),
          shareButton(item),
          starButton(item, favNote, function () {
            // Un-starred from inside the list it lives in, so it has to leave it — and Explore's
            // own star for the same chain has to stop being filled.
            loadSavedChains();
            renderExplore();
          }),
        ]
      ));
    });
  }

  function renderYours() {
    savedEl.innerHTML = "";
    if (!capabilities.signIn || !capabilities.signedIn) {
      savedNote.textContent = t("yours.signIn");
      renderFavourites();
      return;
    }
    if (!capabilities.persists) {
      savedNote.textContent = t("yours.unavailable");
      renderFavourites();
      return;
    }
    savedNote.textContent = savedChains.length ? "" : t("yours.empty");
    savedChains.forEach(function (item) {
      savedEl.appendChild(card(
        item.name,
        (item.purpose ? item.purpose + " · " : "")
          + t("card.meta", { n: (item.steps || []).length, time: fmtShort(chainSeconds(item)) }),
        [
          button(t("btn.load"), function () { openChain(item, false); }),
          shareButton(item),
          button(t("btn.delete"), function () {
            if (!window.confirm(t("confirm.delete", { name: item.name }))) {
              return;
            }
            fetch(BASE + "/api/chains/" + encodeURIComponent(item.id), {
              method: "DELETE",
              headers: { "Accept": "application/json" },
            }).then(function () {
              // Both lists move together: a chain deleted here also leaves Explore, and leaving the
              // stale card there would offer a Load that 404s the moment it is pressed. It leaves
              // everybody's favourites too — the server drops those rows with the chain — so the
              // refetch is what keeps this screen honest about it.
              loadSavedChains();
              loadExploreChains();
            }).catch(function () { /* stays listed */ });
          }),
        ]
      ));
    });
    renderFavourites();
  }

  function note(el, message, isError) {
    el.textContent = message || "";
    el.classList.toggle("tm-note-warn", !!isError);
  }

  async function getJson(url, options) {
    try {
      const res = await fetch(url, Object.assign({ headers: { "Accept": "application/json" } }, options || {}));
      let body = null;
      try { body = await res.json(); } catch (_e) { body = null; }
      return { ok: res.ok, status: res.status, body: body };
    } catch (_e) {
      return { ok: false, status: 0, body: null };
    }
  }

  async function loadConfig() {
    const { ok, body } = await getJson(BASE + "/config");
    if (ok && body) {
      capabilities = {
        persists: !!body.persists,
        signIn: !!body.signIn,
        signedIn: !!body.signedIn,
      };
      newChainBtn.hidden = !capabilities.signIn;
      // The server voice is a capability like any other: false here and the page speaks with the
      // device's own voice, exactly as it did before Azure was wired in.
      serverVoice = !!body.voice;
      voiceOptions = body.voiceOptions && typeof body.voiceOptions === "object"
        ? body.voiceOptions : {};
      voiceDefaults = body.voiceDefaults && typeof body.voiceDefaults === "object"
        ? body.voiceDefaults : {};
      // The pace table is the server's, because the server is what honours it on the Azure path.
      // Only replaced when it parses to something usable — a deployment that answers nothing here
      // leaves the built-in table in place, so the buttons still work rather than going inert.
      if (Array.isArray(body.readingSpeeds) && body.readingSpeeds.length) {
        const table = {};
        body.readingSpeeds.forEach(function (entry) {
          if (entry && typeof entry.step === "number" && Number(entry.factor) > 0) {
            table[String(entry.step)] = Number(entry.factor);
          }
        });
        if (Object.keys(table).length) {
          speedFactors = table;
          chainSpeed = clampSpeed(chainSpeed);
          runSpeed = clampSpeed(runSpeed);
        }
      }
      renderSpeed();
      renderVoiceSelect();
      renderVoiceSelect();
    }
    renderFilter();
    renderExplore();
    renderYours();
  }

  async function loadExploreChains() {
    if (!capabilities.persists) {
      exploreChains = [];
      exploreState = "ready";
      renderFilter();
      renderExplore();
      return;
    }
    const { ok, body } = await getJson(BASE + "/api/chains/explore?sort=" + encodeURIComponent(exploreSort));
    exploreChains = (ok && body && Array.isArray(body.chains)) ? body.chains : [];
    // The server names the order it actually used, so a sort it does not know cannot leave the
    // control claiming one thing while the list shows another.
    if (ok && body && SORTS.indexOf(body.sort) !== -1) {
      exploreSort = body.sort;
    }
    // A failed fetch is not an empty system, and saying "nobody has made a chain yet" when the
    // request 503'd is the one wrong answer available here.
    exploreState = ok ? "ready" : "error";
    renderFilter();
    renderExplore();
  }

  async function loadSavedChains() {
    if (!capabilities.signedIn || !capabilities.persists) {
      savedChains = [];
      favouriteChains = [];
      renderYours();
      return;
    }
    const { ok, body } = await getJson(BASE + "/api/chains");
    savedChains = (ok && body && Array.isArray(body.chains)) ? body.chains : [];
    // One answer carries both lists, so Yours can never draw half of itself. A deployment that
    // predates favourites simply sends no `favourites` key, and the section stays empty rather
    // than throwing.
    favouriteChains = (ok && body && Array.isArray(body.favourites)) ? body.favourites : [];
    renderYours();
  }

  /** `/timer?chain=<id>` — somebody followed a shared link.
   *
   *  It loads that chain into the editor exactly as pressing Load on its card would, read-only when
   *  it is not theirs, and counts a load for the same reason Explore does — a link followed is a
   *  chain used. It is deliberately allowed to replace whatever was in the editor: following a link
   *  to a chain is an unambiguous request to open *that* chain.
   *
   *  The parameter is then removed from the address bar, so a reload does not reopen the shared
   *  chain over work the reader has since started — most likely the editable copy they took from it,
   *  which is the one thing here that cannot be recovered by following the link again.
   */
  async function openSharedChain() {
    let id = "";
    try {
      id = new URLSearchParams(window.location.search).get(SHARE_PARAM) || "";
    } catch (_e) {
      id = "";
    }
    if (!id) {
      return;
    }
    showTab("chain");
    note(saveNote, t("link.loading"), false);
    const res = await getJson(BASE + "/api/chains/" + encodeURIComponent(id));
    const item = (res.ok && res.body && res.body.chain) ? res.body.chain : null;
    if (!item || !Array.isArray(item.steps)) {
      // Left in the address bar on purpose: the link did not work, and stripping it would remove
      // the only thing the reader could show somebody when asking why.
      note(saveNote, t("link.failed"), true);
      return;
    }
    openChain(item, !item.mine, !item.mine);
    clearShareParam();
  }

  function clearShareParam() {
    try {
      window.history.replaceState(null, "", window.location.pathname);
    } catch (_e) {
      /* an old browser keeps the parameter: harmless, it only reloads the same chain */
    }
  }

  async function saveChain(options) {
    const automatic = !!(options && options.automatic);
    // Saving is a click, so the name box may still hold focus and an uncommitted edit. Commit it
    // first: the name that is saved must be the name the user can see.
    if (!automatic) {
      commitName();
      if (autoSaveTimer) {
        window.clearTimeout(autoSaveTimer);
        autoSaveTimer = 0;
      }
      autoSaveDirty = false;
    }
    const name = nameText();
    // The button is disabled while a borrowed chain is open, so this is unreachable by pointer — it
    // is here for the keyboard, for a script, and because "the button was hidden" is not a rule.
    if (isReadOnly()) {
      if (!automatic) {
        note(saveNote, t("borrowed.notice", { who: borrowed.owner || "?" }), true);
      }
      return;
    }
    if (!capabilities.signedIn) {
      if (!automatic) {
        note(saveNote, t("save.needSignIn"), true);
      }
      return;
    }
    if (!capabilities.persists) {
      if (!automatic) {
        note(saveNote, t("save.unavailable"), true);
      }
      return;
    }
    if (!name) {
      if (!automatic) {
        note(saveNote, t("save.needName"), true);
        saveName.focus();
      }
      return;
    }
    chain.forEach(function (step) { rememberStepLanguage(step, lang); });
    const steps = chain
      .filter(function (step) { return step.seconds > 0; })
      .map(function (step, index) {
        return {
          label: step.label || defaultLabel(index),
          intro: step.intro || "",
          translations: cleanStepTranslations(step.translations),
          sound: stepSound(step),
          seconds: step.seconds,
        };
      });
    if (!steps.length) {
      if (!automatic) {
        note(saveNote, t("save.needSteps"), true);
      }
      return;
    }

    if (!automatic) {
      saveBtn.disabled = true;
    }
    const res = await getJson(BASE + "/api/chains", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({
        name: name,
        purpose: loadedPurpose,
        intro: introText(),
        introTranslations: introTranslations,
        language: lang,
        // Sent as one line of the user's own words. An empty box is sent as an empty list — the
        // server reads that as "say nothing", and only a *missing* key as "this client has no
        // closing words".
        closing: closingParts(),
        // The pace this chain's readings start at, so whoever loads it hears it as its author
        // meant it to sound. What the +/− pair on the run head was nudged to is deliberately NOT
        // sent: that paced one reading, it is not what the chain is.
        introSpeed: clampSpeed(chainSpeed),
        steps: steps,
      }),
    });
    if (!automatic) {
      saveBtn.disabled = false;
    }
    if (res.ok) {
      note(saveNote, automatic ? t("save.autosaved") : t("save.ok", { name: name }), false);
      if (!automatic) {
        loadSavedChains();
        // Saving publishes: the chain is in Explore for everyone the moment it exists, so the list
        // the saver is looking at must not be the last one to know.
        loadExploreChains();
      }
    } else {
      if (!automatic || autoSaveEligible()) {
        note(saveNote, (res.body && res.body.message) || t("save.failed"), true);
      }
    }
    return res.ok;
  }

  // --- Tabs, language, wiring ------------------------------------------------
  //
  // "Chuỗi hẹn giờ" is where a chain is built and is the only tab that shows timers. "Của bạn" and
  // "Khám phá" are libraries of *chains*: a card there names a chain and says how many steps it has,
  // and the steps themselves belong to the chain tab. Everything chain-shaped therefore has to go
  // away when the reader leaves it — the panel does that for what is inside it, and this does it for
  // the one control that cannot be.
  function showTab(which) {
    Object.keys(tabs).forEach(function (key) {
      const active = key === which;
      tabs[key].btn.classList.toggle("is-active", active);
      tabs[key].btn.setAttribute("aria-selected", active ? "true" : "false");
      tabs[key].panel.hidden = !active;
    });
    if (addBar) addBar.hidden = which !== "chain";
  }

  Object.keys(tabs).forEach(function (key) {
    tabs[key].btn.addEventListener("click", function () { showTab(key); });
  });

  function reflectLangButtons() {
    langButtons.forEach(function (btn) {
      const active = btn.getAttribute("data-lang") === lang;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  function setLang(next) {
    if (next !== "en" && next !== "vi") {
      return;
    }
    const previous = lang;
    const previousText = introText();
    if (previousText) {
      introTranslations[previous] = previousText;
      persistIntroTranslations();
    }
    lang = next;
    translationRevision += 1;
    closingRevision += 1;
    const currentTranslationRevision = translationRevision;
    const currentClosingRevision = closingRevision;
    try { window.localStorage.setItem(LANG_KEY, lang); } catch (_e) { /* ignore */ }
    applyStaticI18n();
    if (introTranslations[next]) {
      setIntro(introTranslations[next]);
    } else {
      translateIntroFor(next, previous, previousText);
    }
    reflectLangButtons();
    // The chain and the two lists are built in JS, so they do not follow `data-i18n` and must be
    // redrawn.
    renderList();
    translateStepsFor(next, previous, currentTranslationRevision);
    // Phrase ids localise synchronously. Authored text uses its cache immediately and fills a
    // missing counterpart asynchronously, leaving the source visible if translation is unavailable.
    renderClosingLanguage();
    translateClosingFor(next, previous, currentClosingRevision, true);
    renderRun();
    renderFilter();
    renderExplore();
    renderYours();
    // The banner over a borrowed chain is written at runtime from the owner's name, so it does not
    // follow `data-i18n` and would otherwise keep the old language until the chain was reloaded.
    renderBorrowedNotice();
    // The introduction's status line is written at runtime, so it does not follow `data-i18n`
    // either — a language switch mid-reading would otherwise leave the old language on screen.
    if (run.status === "intro") {
      note(introNote, t("intro.reading"), false);
    }
    // "1,0×" in Vietnamese and "1.0×" in English: the separator follows the language, and the
    // value is written at runtime, so it is redrawn here for the same reason as the line above.
    renderSpeed();
    renderVoiceSelect();
    renderVoiceSelect();
  }

  langButtons.forEach(function (btn) {
    btn.addEventListener("click", function () { setLang(btn.getAttribute("data-lang")); });
  });

  startBtn.addEventListener("click", startRun);
  resetBtn.addEventListener("click", function () {
    resetRun();
    renderList();
  });
  addBtn.addEventListener("click", function () {
    // Not just "not while running": a borrowed chain has no Add either, and the button is hidden and
    // disabled for it. This is the keyboard's and the script's copy of the same rule.
    if (isLocked()) {
      return;
    }
    addStep();
  });
  newChainBtn.addEventListener("click", newChain);
  introEl.addEventListener("input", function () {
    introRevision += 1;
    introTranslations[lang] = introText();
    delete introTranslations[lang === "vi" ? "en" : "vi"];
    if (introTranslationTimer) {
      window.clearTimeout(introTranslationTimer);
    }
    const source = introText();
    const sourceLang = lang;
    const target = sourceLang === "vi" ? "en" : "vi";
    if (source) {
      introTranslationTimer = window.setTimeout(function () {
        introTranslationTimer = 0;
        translateIntroFor(target, sourceLang, source, true);
      }, TRANSLATION_DEBOUNCE_MS);
    }
    persistIntroTranslations();
    persistIntro();
    prefetchEditedVoice(introEl.value);
    scheduleAutoSave();
  });
  // Reading speed. Two pairs of buttons for two different jobs, and both are plain clicks rather
  // than the hold-to-repeat the duration dials use: there are five steps, so a hold would run off
  // the end before a finger lifted.
  if (speedSetupDown) {
    speedSetupDown.addEventListener("click", function () { nudgeChainSpeed(-1); });
  }
  if (speedSetupUp) {
    speedSetupUp.addEventListener("click", function () { nudgeChainSpeed(1); });
  }
  if (speedRunDown) {
    speedRunDown.addEventListener("click", function () { nudgeRunSpeed(-1); });
  }
  if (speedRunUp) {
    speedRunUp.addEventListener("click", function () { nudgeRunSpeed(1); });
  }
  if (voiceSelect) {
    voiceSelect.addEventListener("change", function () { chooseVoice(voiceSelect.value); });
  }
  // The name saves itself when focus leaves the box — that is the only "save" it has, so nothing
  // else may be required of the user. Enter blurs rather than committing in place, because a
  // phone's "done" key is a blur and the two must not behave differently.
  saveName.addEventListener("blur", commitName);
  saveName.addEventListener("focus", function () { note(nameNote, "", false); });
  saveName.addEventListener("keydown", function (event) {
    if (event.key === "Enter") {
      event.preventDefault();
      saveName.blur();
    }
  });
  // A tab closed or hidden with the box still focused never fires `blur` on some browsers, and the
  // name typed a second earlier would be the one thing the app forgot. Cheap, and it is the case
  // the whole box exists to survive.
  window.addEventListener("pagehide", persistName);
  // The closing words save themselves as they are typed, exactly like the introduction above them:
  // there is no button to press and nothing to arrange, so a keystroke is the whole of the gesture.
  closingTextEl.addEventListener("input", closingChanged);
  // The chain's introduction gets the same toggle as each timer's own, built by the same function so
  // the two can never drift apart. It is appended rather than written into the template because its
  // label depends on state, not on `data-i18n`.
  (function () {
    const button = makeFullscreenToggle(introPanel, introEl);
    button.id = "tm-intro-fs";
    introPanel.querySelector(".tm-intro-head").appendChild(button);
  })();
  saveBtn.addEventListener("click", saveChain);
  borrowedCopyBtn.addEventListener("click", takeCopy);
  shareCopyBtn.addEventListener("click", copyShareUrl);
  shareCloseBtn.addEventListener("click", closeShare);
  // A tap on the dim area around the card closes it, which is what everyone tries first on a phone.
  // Guarded on the target, so a tap that lands *inside* the card does not.
  shareEl.addEventListener("click", function (event) {
    if (event.target === shareEl) {
      closeShare();
    }
  });

  // Coming back from a locked screen: the deadline is still right, but the display is stale and the
  // wake lock was dropped by the system, so both are put back — and on an iPhone the audio session
  // was stopped too. iOS interrupts the AudioContext when the screen locks and does not restart it,
  // so without this every announcement for the rest of the chain would be played into a context
  // that cannot make a sound. `ensureAudio()` also re-claims the playback session, which an
  // interruption can hand back as ambient — i.e. muted by the Ring/Silent switch again.
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState !== "visible") {
      // Hidden with the name box still focused may never fire `blur` — and a name typed a second
      // before the phone locked would be the one thing the app forgot.
      persistName();
      return;
    }
    if (run.status === "running") {
      ensureAudio();
      tick();
      acquireWakeLock();
    } else if (run.status === "intro") {
      // The reading is driven by speech events and timers, not by the clock, so there is nothing to
      // catch up — only the wake lock, which the system drops on every hide, and the audio session.
      ensureAudio();
      acquireWakeLock();
    }
  });

  // A tap is the one thing an iPhone always accepts as permission to restart audio, and someone who
  // cannot hear their chain will tap the screen. Only while something is actually speaking, so a
  // visitor who never starts a run is never given an AudioContext they did not ask for.
  document.addEventListener("pointerdown", function () {
    if (run.status === "running" || run.status === "intro") {
      ensureAudio();
    }
  }, true);

  applyStaticI18n();
  reflectLangButtons();
  // Most engines fill the voice list asynchronously and return an empty array until they do, so it
  // is asked for once at load — otherwise the very first announcement has no voice to choose from.
  (function warmVoices() {
    const synth = speechSynth();
    if (!synth) {
      return;
    }
    try { synth.getVoices(); } catch (_e) { /* ignore */ }
    if (typeof synth.addEventListener === "function") {
      synth.addEventListener("voiceschanged", function () {
        try { synth.getVoices(); } catch (_e) { /* ignore */ }
      });
    }
  })();
  if (!restoreChain()) {
    // A first visit gets a usable chain rather than an empty screen: two timers is the smallest
    // thing that demonstrates what "run one after another" means.
    addStep(300, "");
    addStep(60, "");
  } else {
    // Only a *restored* chain can be a borrowed one. Reading the source beside a chain that was not
    // restored would leave the editor read-only over the two starter timers it just made, with a
    // banner crediting them to a stranger.
    restoreSource();
  }
  // After the chain, because `addStep` resets the run and would otherwise clear the note; the
  // introduction itself is never touched by a reset.
  restoreIntro();
  restoreClosing();
  restoreName();
  // After the introduction, because the pace is a property of it: the chain being restored is the
  // one whose speed was saved beside it. Before `applyReadOnly`, which draws the run head.
  restoreChainSpeed();
  // Draws the list, so it stands in for the `renderList()` that used to be here: the list has to be
  // built knowing whether the chain may be edited, not corrected afterwards.
  applyReadOnly();
  renderRun();
  translateRestoredContent();
  loadConfig().then(function () {
    loadSavedChains();
    loadExploreChains();
    // Last, and after the config: a shared link replaces whatever the editor was restored with, so
    // it must not race the restore it is overriding.
    openSharedChain();
  });

  // The recorded temple bell, made ready without getting in front of anything the screen is waiting
  // for. Two separate things, in this order:
  //
  //   * **fetch it once the page has settled**, so that pressing Start on a five-second timer —
  //     whose cue fires immediately — still rings the recording instead of falling back to the
  //     synthesised voice. It is deliberately not fetched inline at load: the chain, the config and
  //     the saved lists are what the page is waiting on, and 94 KB of audio must not be ahead of
  //     them. `ensureAudio` warms it again on the Start click, which covers a page opened and left.
  //   * **ask the service worker to keep it**, because `/timer/static/**` is left to the network by
  //     design so app code is never a version behind. That is right for code and wrong for a bell:
  //     one-load-stale costs a recording nothing, and the alternative is a cue that quietly reverts
  //     to synthesis the moment the network does. The URLs come from `SAMPLES`, the same place the
  //     player reads them from, so what is cached cannot drift from what is played.
  (function readyRecordedSounds() {
    const warm = function () {
      const idle = window.requestIdleCallback;
      if (typeof idle === "function") {
        idle(function () { warmSamples(audioCtx); }, { timeout: 3000 });
      } else {
        window.setTimeout(function () { warmSamples(audioCtx); }, 800);
      }
      if (!navigator.serviceWorker) {
        return;
      }
      const urls = Object.keys(SAMPLES).map(function (which) { return SAMPLES[which].url; });
      navigator.serviceWorker.ready.then(function (reg) {
        if (reg && reg.active) {
          reg.active.postMessage({ type: "cache-boot-assets", urls: urls });
        }
      }).catch(function () { /* no worker: the HTTP cache and the synthesised voice still cover it */ });
    };
    if (document.readyState === "complete") {
      warm();
    } else {
      window.addEventListener("load", warm, { once: true });
    }
  })();
})();
