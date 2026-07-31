/* Bilingual UI for the Vietnamese translator — Vietnamese by default, English on demand.
 *
 * Only the interface chrome is translated; the languages people translate between are unchanged.
 * Static text carries a `data-i18n` (or `data-i18n-ph` for a placeholder) key that `applyStatic`
 * fills in; strings built at runtime go through `t(key)`. The choice is remembered in a cookie so
 * a returning visitor keeps their language.
 */

const COOKIE = "vi_uilang";
const DEFAULT_LANG = "vi";
export const LANGS = ["vi", "en"];

const STRINGS = {
  vi: {
    "hero.title": "Trình dịch cho tiếng Việt",
    "hero.lede": "Nói bằng ngôn ngữ của bạn. Người khác nghe bằng ngôn ngữ của họ.",
    "toggle.aria": "Ngôn ngữ giao diện",
    "head.voice": "Dịch giọng nói",
    "powered": "Được cung cấp bởi mô hình LLM GPT realtime.",
    "mode.aria": "Cách bạn gặp nhau",
    "mode.inperson": "Trực tiếp",
    "mode.meeting": "Cuộc họp trực tuyến",
    "label.yourLanguage": "Ngôn ngữ của bạn",
    "label.theOther": "Người kia nói",
    "btn.start": "Bắt đầu nghe",
    "btn.stop": "Dừng",
    "label.yourName": "Tên của bạn",
    "ph.name": "Khách",
    "label.yourVoice": "Giọng nói của bạn",
    "voice.auto": "Tự động (phát hiện)",
    "voice.female": "Nữ",
    "voice.male": "Nam",
    "label.room": "Phòng",
    "btn.join": "Tham gia cuộc họp",
    "btn.mute": "Tắt tiếng",
    "btn.unmute": "Bật tiếng",
    "btn.leave": "Rời khỏi",
    "share.invite": "Mời người khác",
    "btn.copy": "Sao chép",
    "btn.copied": "Đã sao chép",
    "roster.inRoom": "Trong phòng",
    "caption.heard": "Đã nghe",
    "caption.interpreter": "Phiên dịch",
    "you": "bạn",
    "self.prefix": "Bạn:",
    "status.off": "Tắt",
    "status.connecting": "Đang kết nối…",
    "status.live": "Trực tiếp",
    "status.listening": "Đang nghe…",
    "status.speaking": "Đang dịch…",
    "status.muted": "Đã tắt tiếng",
    "empty.disabledTitle": "Chưa cấu hình dịch giọng nói",
    "empty.disabledNote.before": "Đặt ",
    "empty.disabledNote.and": " và ",
    "empty.disabledNote.after": " trên máy chủ để bật tính năng này.",
    "empty.offlineTitle": "Không thể kết nối máy chủ",
    "empty.offlineNote": "Trang không tải được cấu hình — máy chủ có thể đang khởi động lại.",
    "btn.retry": "Thử lại",
    "note.gptOff": "Mô hình GPT realtime chưa được cấu hình trên máy chủ.",
    "note.meetingNeedsSpeech":
      "Cuộc họp cần Azure Speech để đọc bản dịch, nhưng nó chưa được cấu hình.",
    "note.meetingNeedsDb": "Cuộc họp trực tuyến cần cơ sở dữ liệu, và máy chủ chưa cấu hình.",
    "note.couldNotStart": "Không thể bắt đầu.",
    "note.copyManually": "Hãy sao chép liên kết từ thanh địa chỉ.",
    "note.liveFallback":
      "Không mở được luồng dịch trực tiếp — chuyển sang dịch từng câu một.",
    "note.liveMeetingFallback":
      "Không mở được cuộc họp trực tiếp — chuyển sang dịch từng câu một.",
    "note.streamEnded": "Luồng dịch trực tiếp đã kết thúc.",
    "note.meetingEnded": "Luồng cuộc họp trực tiếp đã kết thúc.",
    "caption.someone": "Ai đó",
    "engine.pickEach": "Hãy chọn ngôn ngữ cho mỗi người.",
    "engine.pickFirst": "Hãy chọn một ngôn ngữ trước.",
    "engine.speakLive":
      "Cứ nói tự nhiên bằng {a} hoặc {b} — bản dịch phát ngay khi bạn còn đang nói. "
      + "Hãy dùng tai nghe để bản dịch không bị nghe lại thành lời mới.",
    "engine.speakLiveRoom":
      "Cứ nói tự nhiên — mọi người nghe bằng ngôn ngữ của họ ngay khi bạn còn đang nói. "
      + "Hãy dùng tai nghe để giọng của họ không bị nghe lại thành lời mới.",
    "engine.aloneLive":
      "Hiện chỉ có mình bạn ở đây. Hãy chia sẻ liên kết rồi nói {lang}.",
    "engine.speakPair": "Nói {a} hoặc {b} — dừng lại khi bạn nói xong và câu trả lời sẽ phát.",
    "engine.speakSolo":
      "Nói {lang} — dừng lại khi bạn nói xong và mọi người trong phòng nghe bằng ngôn ngữ của họ.",
    "engine.noToken": "Không lấy được mã thông báo giọng nói.",
    "engine.noPlay": "Không thể phát bản dịch.",
  },
  en: {
    "hero.title": "Translator for Vietnamese",
    "hero.lede": "Talk in your language. Everyone else hears theirs.",
    "toggle.aria": "Interface language",
    "head.voice": "Voice translation",
    "powered": "Powered by the GPT realtime LLM model.",
    "mode.aria": "How you are meeting",
    "mode.inperson": "In person",
    "mode.meeting": "Online meeting",
    "label.yourLanguage": "Your language",
    "label.theOther": "The other speaks",
    "btn.start": "Start listening",
    "btn.stop": "Stop",
    "label.yourName": "Your name",
    "ph.name": "Guest",
    "label.yourVoice": "Your voice",
    "voice.auto": "Auto (detect)",
    "voice.female": "Female",
    "voice.male": "Male",
    "label.room": "Room",
    "btn.join": "Join meeting",
    "btn.mute": "Mute",
    "btn.unmute": "Unmute",
    "btn.leave": "Leave",
    "share.invite": "Invite others",
    "btn.copy": "Copy",
    "btn.copied": "Copied",
    "roster.inRoom": "In the room",
    "caption.heard": "Heard",
    "caption.interpreter": "Interpreter",
    "you": "you",
    "self.prefix": "You:",
    "status.off": "Off",
    "status.connecting": "Connecting…",
    "status.live": "Live",
    "status.listening": "Listening…",
    "status.speaking": "Interpreting…",
    "status.muted": "Muted",
    "empty.disabledTitle": "Voice translation isn’t configured",
    "empty.disabledNote.before": "Set ",
    "empty.disabledNote.and": " and ",
    "empty.disabledNote.after": " on the server to enable it.",
    "empty.offlineTitle": "Can’t reach the server",
    "empty.offlineNote": "The page couldn’t load its settings — the server may be restarting.",
    "btn.retry": "Try again",
    "note.gptOff": "The GPT realtime model isn't configured on the server.",
    "note.meetingNeedsSpeech":
      "Meetings need Azure Speech to read translations aloud, and it isn't configured.",
    "note.meetingNeedsDb": "Online meetings need a database, and none is configured on this server.",
    "note.couldNotStart": "Could not start.",
    "note.copyManually": "Copy the link from the address bar instead.",
    "note.liveFallback":
      "Couldn't open the live stream — falling back to translating one utterance at a time.",
    "note.liveMeetingFallback":
      "Couldn't open the live meeting — falling back to translating one utterance at a time.",
    "note.streamEnded": "The live translation stream ended.",
    "note.meetingEnded": "The live meeting stream ended.",
    "caption.someone": "Someone",
    "engine.pickEach": "Pick a language for each person.",
    "engine.pickFirst": "Pick a language first.",
    "engine.speakLive":
      "Just talk, in {a} or {b} — the translation plays while you're still speaking. "
      + "Use headphones so it isn't heard as new speech.",
    "engine.speakLiveRoom":
      "Just talk — the room hears you in their language while you're still speaking. "
      + "Use headphones so their voices aren't heard as new speech.",
    "engine.aloneLive": "You're the only one here. Share the link and speak {lang}.",
    "engine.speakPair": "Speak {a} or {b} — pause when you finish and the reply will play.",
    "engine.speakSolo": "Speak {lang} — pause when you finish and the room hears it in their language.",
    "engine.noToken": "Could not get a speech token.",
    "engine.noPlay": "Could not play a translation.",
  },
};

function readCookie(name) {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : "";
}

let current = LANGS.includes(readCookie(COOKIE)) ? readCookie(COOKIE) : DEFAULT_LANG;

export function getLang() {
  return current;
}

export function setLang(lang) {
  current = LANGS.includes(lang) ? lang : DEFAULT_LANG;
  document.cookie = `${COOKIE}=${current}; max-age=31536000; path=/; SameSite=Lax`;
  document.documentElement.lang = current;
}

export function t(key) {
  const table = STRINGS[current] || STRINGS[DEFAULT_LANG];
  return key in table ? table[key] : key;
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
  document.documentElement.lang = current;
}
